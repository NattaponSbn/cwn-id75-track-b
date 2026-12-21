/**
 * ShopSnap Outbox Dispatcher (DESIGN §2.1–§2.4 · §3 · §6.3–§6.4).
 *
 * Runs inside the Next.js web process (started from instrumentation.ts) — there is no
 * separate dispatcher service. DISPATCH_CONCURRENCY workers (default 4) each loop:
 *   claim()   — one item, serialised by the dispatch_state row lock, order per G4 (rules.nextPickUrgent)
 *   process() — POST ${AI_BASE_URL}/v1/chat/completions (OpenAI chat + logprobs), at most MAX_ATTEMPTS
 *               tries (G5); conf_pct from the logprobs of the category-value tokens, then the final status
 *               via rules.classifyItemStatus with S = items.image_short_side (or ERROR).
 * A reaper returns PROCESSING rows whose picked_at is older than 200 s back to QUEUED (seq kept).
 *
 * Every business threshold comes from lib/rules.ts; this file holds only transport timings and the
 * response schema.
 */
import { classifyItemStatus, MAX_ATTEMPTS, nextPickUrgent } from './rules';
import { withTx } from './db';

const REQUEST_TIMEOUT_MS = 60_000;
const PAUSED_SLEEP_MS = 200;
const IDLE_SLEEP_MS = 150;
const ERROR_SLEEP_MS = 1_000;
const REAPER_EVERY_MS = 10_000;
const STUCK_AFTER_SECONDS = 200;
const DESC_LEN_STORE_MAX = 2000; // schema: desc_len 0–2000 (storage range, not a business rule)
const MAX_TOKENS = 160;
const DEFAULT_MODEL = 'shopsnap-vlm';

/** labels.json of the training set (spec 04 §3) — overridable as a whole via AI_SYSTEM_PROMPT. */
const LABEL_CATEGORIES = ['Apparel', 'Accessories', 'Footwear', 'Personal Care', 'Free Items', 'Sporting Goods', 'Home'];
const LABEL_GENDERS = ['Men', 'Women', 'Boys', 'Girls', 'Unisex'];
const DEFAULT_SYSTEM_PROMPT =
  'You label fashion product photos. Reply with ONE JSON object only, keys in this order: ' +
  'category, gender, colour, description. ' +
  `category must be one of ${JSON.stringify(LABEL_CATEGORIES)}; ` +
  `gender one of ${JSON.stringify(LABEL_GENDERS)}; ` +
  'colour one base colour name (e.g. "Black", "White", "Navy Blue"); ' +
  'description is one English sentence about the product.';
const USER_TEXT = 'Label this product image.';

export type ClaimedItem = {
  id: string;
  filename: string;
  urgent: boolean;
  seq: number;
  attempts: number;
  /** S — short side in px of the uploaded image (items.image_short_side, read from the JPG/PNG header) */
  shortSide: number;
};

/** What is stored / shown per item (spec 04 §5). */
export type Answer = {
  category: string;
  gender: string;
  colour: string;
  conf_pct: number; // int 0–100 from logprobs
  desc_len: number; // code points of trimmed description, 0–2000
  description: string;
};

export type LogprobToken = { token: string; logprob: number };

/** Stored in items.raw (jsonb). */
export type RawAnswer = {
  text: string;
  logprobs: LogprobToken[]; // tokens that make up the category value
  completion_tokens: number | null;
  model: string | null;
};

export type Parsed = { answer: Answer; raw: RawAnswer };

type DispatcherHandle = {
  started: true;
  stopped: boolean;
  workers: Promise<void>[];
  reaper: ReturnType<typeof setInterval>;
};

declare global {
  // eslint-disable-next-line no-var
  var __ccDispatcher: DispatcherHandle | undefined;
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

function envInt(name: string, fallback: number, min: number): number {
  const raw = process.env[name]?.trim();
  const v = raw ? Number(raw) : fallback;
  return Number.isInteger(v) && v >= min ? v : fallback;
}

function aiBaseUrl(): string {
  return (process.env.AI_BASE_URL?.trim() || 'http://nginx:8080').replace(/\/+$/, '');
}

function aiModel(): string {
  return process.env.AI_MODEL?.trim() || DEFAULT_MODEL;
}

function systemPrompt(): string {
  return process.env.AI_SYSTEM_PROMPT?.trim() || DEFAULT_SYSTEM_PROMPT;
}

function redact(msg: string): string {
  const key = process.env.AI_API_KEY;
  const s = msg.replace(/\bBearer\s+\S+/gi, 'Bearer [redacted]');
  return key ? s.split(key).join('[redacted]') : s;
}

function log(msg: string): void {
  console.error('[dispatcher]', redact(msg));
}

/** Postgres errors that mean "the item vanished underneath us" (e.g. /api/test/reset TRUNCATE). */
function isGoneError(e: unknown): boolean {
  const code = (e as { code?: string } | null)?.code;
  return code === '23503' /* foreign_key_violation */ || code === '40P01' /* deadlock with TRUNCATE */;
}

class ItemGone extends Error {
  constructor() {
    super('item no longer exists');
  }
}

class Paused extends Error {
  constructor() {
    super('dispatcher paused');
  }
}

// ---------------------------------------------------------------------------
// helpers exported for tests / other modules
// ---------------------------------------------------------------------------

/** NGINX $upstream_addr joins tries with ", " (and " : " across internal redirects) — keep the last one. */
export function lastUpstream(v: string | null): string | null {
  if (v == null) return null;
  const parts = v
    .split(/\s*,\s*|\s+:\s+/)
    .map((s) => s.trim())
    .filter(Boolean);
  return parts.length ? parts[parts.length - 1] : v.trim() || null;
}

function isLogprobToken(v: unknown): v is LogprobToken {
  if (!v || typeof v !== 'object') return false;
  const t = v as Record<string, unknown>;
  return typeof t.token === 'string' && typeof t.logprob === 'number' && Number.isFinite(t.logprob);
}

const CATEGORY_VALUE_RE = /"category"\s*:\s*"([^"]*)"/;

/**
 * DESIGN §2.4 step 2: join every token text keeping [start,end) offsets, locate the category value with
 * CATEGORY_VALUE_RE, take every token overlapping [vs,ve) and return
 * clamp(floor(exp(Σ logprob) × 100 + 1e-9), 0, 100) plus the tokens used. null when not computable.
 */
export function confFromLogprobs(tokens: LogprobToken[]): { conf_pct: number; used: LogprobToken[] } | null {
  let text = '';
  const spans: { start: number; end: number; t: LogprobToken }[] = [];
  for (const t of tokens) {
    const start = text.length;
    text += t.token;
    spans.push({ start, end: text.length, t });
  }
  const m = CATEGORY_VALUE_RE.exec(text);
  if (!m) return null;
  const vs = m.index + m[0].length - 1 - m[1].length;
  const ve = vs + m[1].length;
  if (ve <= vs) return null; // empty category value → nothing to score
  const used = spans.filter((s) => s.start < ve && s.end > vs).map((s) => ({ token: s.t.token, logprob: s.t.logprob }));
  if (!used.length) return null;
  const sum = used.reduce((acc, u) => acc + u.logprob, 0);
  const pct = Math.floor(Math.exp(sum) * 100 + 1e-9);
  return { conf_pct: Math.min(100, Math.max(0, pct)), used };
}

/**
 * Validates a 200 chat/completions body (DESIGN §2.4). Returns null when malformed:
 * content not JSON / missing string fields / no logprobs / category value not found in the tokens.
 */
export function parseAnswer(body: unknown): Parsed | null {
  if (!body || typeof body !== 'object') return null;
  const choices = (body as { choices?: unknown }).choices;
  if (!Array.isArray(choices) || !choices.length) return null;
  const ch = choices[0] as { message?: { content?: unknown }; logprobs?: { content?: unknown } } | null;
  const text = ch?.message?.content;
  if (typeof text !== 'string') return null;

  let obj: unknown;
  try {
    obj = JSON.parse(text);
  } catch {
    return null;
  }
  if (!obj || typeof obj !== 'object' || Array.isArray(obj)) return null;
  const { category, gender, colour, description } = obj as Record<string, unknown>;
  if (
    typeof category !== 'string' ||
    typeof gender !== 'string' ||
    typeof colour !== 'string' ||
    typeof description !== 'string'
  ) {
    return null;
  }

  const lp = ch?.logprobs?.content;
  if (!Array.isArray(lp) || !lp.length || !lp.every(isLogprobToken)) return null;
  const conf = confFromLogprobs(lp.map((t) => ({ token: t.token, logprob: t.logprob })));
  if (!conf) return null;

  const desc = description.trim();
  const usage = (body as { usage?: { completion_tokens?: unknown } }).usage;
  const ct = usage?.completion_tokens;
  const model = (body as { model?: unknown }).model;
  return {
    answer: {
      category: category.trim(),
      gender: gender.trim(),
      colour: colour.trim(),
      conf_pct: conf.conf_pct,
      desc_len: Math.min(DESC_LEN_STORE_MAX, Array.from(desc).length),
      description: desc,
    },
    raw: {
      text,
      logprobs: conf.used,
      completion_tokens: typeof ct === 'number' && Number.isFinite(ct) ? ct : null,
      model: typeof model === 'string' ? model : null,
    },
  };
}

/** MIME from magic bytes (PNG / JPEG); falls back to the file extension. */
function mimeOf(filename: string, data: Buffer): string {
  if (data.length >= 8 && data.readUInt32BE(0) === 0x89504e47) return 'image/png';
  if (data.length >= 3 && data[0] === 0xff && data[1] === 0xd8 && data[2] === 0xff) return 'image/jpeg';
  return /\.png$/i.test(filename) ? 'image/png' : 'image/jpeg';
}

/** OpenAI chat body (DESIGN §2.2) — exported so tests can check the contract. */
export function buildChatRequest(filename: string, data: Buffer): Record<string, unknown> {
  return {
    model: aiModel(),
    temperature: 0,
    max_tokens: MAX_TOKENS,
    stream: false,
    logprobs: true,
    top_logprobs: 1,
    messages: [
      { role: 'system', content: systemPrompt() },
      {
        role: 'user',
        content: [
          { type: 'image_url', image_url: { url: `data:${mimeOf(filename, data)};base64,${data.toString('base64')}` } },
          { type: 'text', text: USER_TEXT },
        ],
      },
    ],
  };
}

// ---------------------------------------------------------------------------
// claim — DESIGN §6.3 (serialised by SELECT … FROM dispatch_state FOR UPDATE)
// ---------------------------------------------------------------------------

/** Returns the claimed item, null when nothing is queued, or 'paused'. */
export async function claim(): Promise<ClaimedItem | null | 'paused'> {
  try {
    return await withTx(async (c) => {
      const st = await c.query(
        'SELECT paused, seq_counter, urgent_streak FROM dispatch_state WHERE id = 1 FOR UPDATE',
      );
      const state = st.rows[0] as { paused: boolean; seq_counter: number; urgent_streak: number } | undefined;
      if (!state) return null;
      if (state.paused) throw new Paused(); // → ROLLBACK by withTx

      const w = await c.query(
        `SELECT EXISTS(SELECT 1 FROM items WHERE status = 'QUEUED' AND urgent = true)  AS urgent_waiting,
                EXISTS(SELECT 1 FROM items WHERE status = 'QUEUED' AND urgent = false) AS normal_waiting`,
      );
      const { urgent_waiting, normal_waiting } = w.rows[0] as { urgent_waiting: boolean; normal_waiting: boolean };
      if (!urgent_waiting && !normal_waiting) return null;

      const want = nextPickUrgent({
        urgentWaiting: urgent_waiting,
        normalWaiting: normal_waiting,
        streak: Number(state.urgent_streak),
      });

      const pick = await c.query(
        `SELECT id, filename, urgent, seq, attempts, image_short_side FROM items
          WHERE status = 'QUEUED' AND urgent = $1
          ORDER BY enqueue_no
          LIMIT 1 FOR UPDATE SKIP LOCKED`,
        [want],
      );
      const row = pick.rows[0] as
        | {
            id: string;
            filename: string;
            urgent: boolean;
            seq: number | null;
            attempts: number;
            image_short_side: number | null;
          }
        | undefined;
      if (!row) return null;

      const upd = await c.query(
        `UPDATE items
            SET status = 'PROCESSING', seq = COALESCE(seq, $2::int + 1), picked_at = now()
          WHERE id = $1
        RETURNING seq`,
        [row.id, Number(state.seq_counter)],
      );
      // A reaped item keeps its seq, so the global counter only advances for a first pick (no gaps).
      const firstPick = row.seq == null;
      await c.query(
        `UPDATE dispatch_state
            SET seq_counter = seq_counter + $1::int,
                urgent_streak = CASE WHEN $2::boolean THEN urgent_streak + 1 ELSE 0 END
          WHERE id = 1`,
        [firstPick ? 1 : 0, want],
      );
      return {
        id: row.id,
        filename: row.filename,
        urgent: row.urgent,
        seq: Number((upd.rows[0] as { seq: number }).seq),
        attempts: Number(row.attempts),
        shortSide: row.image_short_side == null ? Number.NaN : Number(row.image_short_side),
      };
    });
  } catch (e) {
    if (e instanceof Paused) return 'paused';
    throw e;
  }
}

// ---------------------------------------------------------------------------
// process — DESIGN §6.4 (G5: at most MAX_ATTEMPTS sends, no 4th)
// ---------------------------------------------------------------------------

type SendResult = {
  ok: boolean;
  httpStatus: number; // 0 = timeout / connection failure
  requestId: string | null;
  upstream: string | null; // as received (may contain commas after failover)
  error: string | null;
  parsed: Parsed | null;
  tSend: Date;
  tRecv: Date;
};

async function send(item: ClaimedItem, data: Buffer, attempt: number): Promise<SendResult> {
  const payload = JSON.stringify(buildChatRequest(item.filename, data));
  const tSend = new Date();
  try {
    const res = await fetch(`${aiBaseUrl()}/v1/chat/completions`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${process.env.AI_API_KEY ?? ''}`,
        'X-Item-Id': item.id,
        'X-Item-Filename': encodeURIComponent(item.filename),
        'X-Item-Attempt': String(attempt),
      },
      body: payload,
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
    const requestId = res.headers.get('x-request-id');
    const upstream = res.headers.get('x-upstream');
    const text = await res.text();
    const tRecv = new Date();
    const base = { httpStatus: res.status, requestId, upstream, tSend, tRecv };
    if (res.status !== 200) {
      return { ...base, ok: false, error: `HTTP ${res.status}`, parsed: null };
    }
    let body: unknown;
    try {
      body = JSON.parse(text);
    } catch {
      return { ...base, ok: false, error: 'invalid JSON body', parsed: null };
    }
    const parsed = parseAnswer(body);
    if (!parsed) return { ...base, ok: false, error: 'invalid answer (content JSON / logprobs)', parsed: null };
    return { ...base, ok: true, error: null, parsed };
  } catch (e) {
    const name = (e as { name?: string } | null)?.name;
    const timedOut = name === 'TimeoutError' || name === 'AbortError';
    const msg = timedOut
      ? `timeout ${REQUEST_TIMEOUT_MS / 1000}s`
      : `network error: ${String((e as { cause?: { code?: string } })?.cause?.code ?? (e as Error)?.message ?? e)}`;
    return {
      ok: false,
      httpStatus: 0,
      requestId: null,
      upstream: null,
      error: msg,
      parsed: null,
      tSend,
      tRecv: new Date(),
    };
  }
}

async function loadBlob(id: string): Promise<Buffer | null> {
  return withTx(async (c) => {
    const r = await c.query('SELECT data FROM item_blobs WHERE item_id = $1', [id]);
    const row = r.rows[0] as { data: Buffer } | undefined;
    return row ? row.data : null;
  });
}

async function markAttempt(id: string, attempt: number): Promise<void> {
  await withTx(async (c) => {
    const r = await c.query(
      `UPDATE items SET attempts = $2 WHERE id = $1 AND status = 'PROCESSING'`,
      [id, attempt],
    );
    if (!r.rowCount) throw new ItemGone();
  });
}

async function recordAttempt(id: string, attempt: number, r: SendResult): Promise<void> {
  await withTx(async (c) => {
    await c.query(
      `INSERT INTO attempts (item_id, attempt_no, upstream, request_id, http_status, ok, t_send, t_recv, error)
       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)`,
      [id, attempt, r.upstream, r.requestId, r.httpStatus, r.ok, r.tSend, r.tRecv, r.error],
    );
  });
}

async function finishOk(item: ClaimedItem, r: SendResult): Promise<void> {
  const { answer: a, raw } = r.parsed!;
  const status = classifyItemStatus({
    conf_pct: a.conf_pct,
    desc_len: a.desc_len,
    category: a.category,
    shortSide: item.shortSide,
  });
  await withTx(async (c) => {
    await c.query(
      `UPDATE items
          SET status = $2,
              original_status = COALESCE(original_status, $2),
              category = $3, gender = $4, colour = $5, conf_pct = $6, desc_len = $7,
              raw_text = $8,
              raw = $9::jsonb,
              request_id = $10,
              upstream = $11,
              error = NULL,
              finished_at = now()
        WHERE id = $1 AND status = 'PROCESSING'`,
      [
        item.id,
        status,
        a.category,
        a.gender,
        a.colour,
        a.conf_pct,
        a.desc_len,
        raw.text,
        JSON.stringify(raw),
        r.requestId,
        lastUpstream(r.upstream),
      ],
    );
  });
}

async function finishError(id: string, error: string, r: SendResult | null): Promise<void> {
  await withTx(async (c) => {
    await c.query(
      `UPDATE items
          SET status = 'ERROR',
              error = $2,
              request_id = COALESCE($3, request_id),
              upstream = COALESCE($4, upstream),
              finished_at = now()
        WHERE id = $1 AND status = 'PROCESSING'`,
      [id, error, r?.requestId ?? null, lastUpstream(r?.upstream ?? null)],
    );
  });
}

/** Sends one claimed item until success or MAX_ATTEMPTS failures. Items deleted meanwhile are skipped quietly. */
export async function processItem(item: ClaimedItem): Promise<void> {
  try {
    const data = await loadBlob(item.id);
    if (!data) {
      // Blob gone: either the item was reset away (UPDATE hits 0 rows) or the row is broken.
      await finishError(item.id, 'image data missing', null);
      return;
    }
    // A reaped item continues its attempt count so there is never a 4th send.
    let last: SendResult | null = null;
    for (let attempt = item.attempts + 1; attempt <= MAX_ATTEMPTS; attempt++) {
      await markAttempt(item.id, attempt);
      const r = await send(item, data, attempt);
      last = r;
      await recordAttempt(item.id, attempt, r);
      if (r.ok) {
        await finishOk(item, r);
        return;
      }
    }
    await finishError(item.id, last?.error ?? `failed ${MAX_ATTEMPTS} attempts`, last);
  } catch (e) {
    if (e instanceof ItemGone || isGoneError(e)) return; // removed by /api/test/reset — skip silently
    throw e;
  }
}

// ---------------------------------------------------------------------------
// reaper + workers
// ---------------------------------------------------------------------------

export async function reap(): Promise<number> {
  return withTx(async (c) => {
    const r = await c.query(
      `UPDATE items SET status = 'QUEUED', picked_at = NULL
        WHERE status = 'PROCESSING' AND picked_at < now() - make_interval(secs => $1)`,
      [STUCK_AFTER_SECONDS],
    );
    return r.rowCount ?? 0;
  });
}

async function workerLoop(n: number, h: DispatcherHandle): Promise<void> {
  while (!h.stopped) {
    try {
      const item = await claim();
      if (item === 'paused') {
        await sleep(PAUSED_SLEEP_MS);
      } else if (!item) {
        await sleep(IDLE_SLEEP_MS);
      } else {
        await processItem(item);
      }
    } catch (e) {
      log(`worker ${n}: ${(e as Error)?.message ?? String(e)}`);
      await sleep(ERROR_SLEEP_MS);
    }
  }
}

/** Idempotent: a second call (hot reload, multiple route bundles) reuses the running dispatcher. */
export function start(): void {
  if (globalThis.__ccDispatcher) return;
  const concurrency = envInt('DISPATCH_CONCURRENCY', 4, 1);
  const handle: DispatcherHandle = {
    started: true,
    stopped: false,
    workers: [],
    reaper: setInterval(() => {
      reap()
        .then((k) => {
          if (k > 0) log(`reaper returned ${k} stuck item(s) to QUEUED`);
        })
        .catch((e) => log(`reaper: ${(e as Error)?.message ?? String(e)}`));
    }, REAPER_EVERY_MS),
  };
  handle.reaper.unref?.();
  globalThis.__ccDispatcher = handle;
  for (let i = 0; i < concurrency; i++) handle.workers.push(workerLoop(i + 1, handle));
  console.log(`[dispatcher] started ${concurrency} worker(s) → ${aiBaseUrl()}/v1/chat/completions`);
}

/** Stops the loops (used by tests / graceful shutdown). In-flight items finish their current attempt. */
export async function stop(): Promise<void> {
  const h = globalThis.__ccDispatcher;
  if (!h) return;
  h.stopped = true;
  clearInterval(h.reaper);
  await Promise.allSettled(h.workers);
  globalThis.__ccDispatcher = undefined;
}
