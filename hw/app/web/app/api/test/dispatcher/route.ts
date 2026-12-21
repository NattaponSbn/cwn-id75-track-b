import { NextRequest, NextResponse } from 'next/server';
import { withTx } from '@/lib/db';

export const dynamic = 'force-dynamic';

/** Test-only control for pausing or resuming the in-process outbox dispatcher. */
export async function POST(request: NextRequest): Promise<NextResponse> {
  if (process.env.ENABLE_TEST_API !== '1') {
    return NextResponse.json({ error: 'Not found' }, { status: 404 });
  }

  const expectedKey = process.env.TEST_KEY;
  if (!expectedKey || request.headers.get('x-test-key') !== expectedKey) {
    return NextResponse.json({ error: 'Forbidden' }, { status: 403 });
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: 'Body must be JSON with a boolean paused field' }, { status: 400 });
  }

  if (!body || typeof body !== 'object' || typeof (body as { paused?: unknown }).paused !== 'boolean') {
    return NextResponse.json({ error: 'Body must be JSON with a boolean paused field' }, { status: 400 });
  }

  const paused = (body as { paused: boolean }).paused;
  await withTx(async (client) => {
    await client.query('UPDATE dispatch_state SET paused = $1 WHERE id = 1', [paused]);
  });

  return NextResponse.json({ paused });
}
