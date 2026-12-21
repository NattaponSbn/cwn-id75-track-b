CREATE TABLE IF NOT EXISTS users (
    id serial PRIMARY KEY,
    username text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    role text NOT NULL CHECK (role IN ('staff', 'reviewer', 'admin')),
    unit text CHECK (unit IN ('U1', 'U2') OR unit IS NULL)
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash text PRIMARY KEY,
    user_id integer NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS batches (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id integer NOT NULL REFERENCES users(id),
    unit text NOT NULL CHECK (unit IN ('U1', 'U2')),
    urgent boolean NOT NULL DEFAULT false,
    size integer NOT NULL CHECK (size BETWEEN 1 AND 30),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS items (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    enqueue_no bigserial NOT NULL UNIQUE,
    batch_id uuid NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    position integer NOT NULL CHECK (position >= 1),
    unit text NOT NULL CHECK (unit IN ('U1', 'U2')),
    filename text NOT NULL,
    size_bytes integer NOT NULL CHECK (size_bytes >= 0),
    image_short_side integer NOT NULL CHECK (image_short_side > 0),
    urgent boolean NOT NULL DEFAULT false,
    status text NOT NULL DEFAULT 'QUEUED'
        CHECK (status IN ('QUEUED', 'PROCESSING', 'OK', 'WARN', 'ALERT', 'INVALID', 'ERROR')),
    original_status text,
    seq integer UNIQUE,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
    upstream text,
    request_id text,
    category text,
    gender text,
    colour text,
    conf_pct integer CHECK (conf_pct BETWEEN 0 AND 100),
    desc_len integer CHECK (desc_len BETWEEN 0 AND 2000),
    raw_text text,
    raw jsonb,
    error text,
    submitted_at timestamptz NOT NULL DEFAULT now(),
    submitted_date date NOT NULL,
    finished_at timestamptz,
    picked_at timestamptz
);

CREATE TABLE IF NOT EXISTS item_blobs (
    item_id uuid PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
    data bytea NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    id bigserial PRIMARY KEY,
    item_id uuid NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    attempt_no integer NOT NULL CHECK (attempt_no BETWEEN 1 AND 3),
    upstream text,
    request_id text,
    http_status integer,
    ok boolean NOT NULL,
    t_send timestamptz,
    t_recv timestamptz,
    error text
);

CREATE TABLE IF NOT EXISTS overrides (
    id bigserial PRIMARY KEY,
    item_id uuid NOT NULL REFERENCES items(id) ON DELETE CASCADE,
    from_status text NOT NULL,
    to_status text NOT NULL,
    reason text NOT NULL,
    user_id integer NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS dispatch_state (
    id integer PRIMARY KEY CHECK (id = 1),
    paused boolean NOT NULL DEFAULT false,
    seq_counter integer NOT NULL DEFAULT 0,
    urgent_streak integer NOT NULL DEFAULT 0
);

INSERT INTO dispatch_state (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

CREATE INDEX IF NOT EXISTS items_status_urgent_enqueue_no_idx
    ON items (status, urgent, enqueue_no);
CREATE INDEX IF NOT EXISTS items_unit_submitted_date_idx
    ON items (unit, submitted_date);
CREATE INDEX IF NOT EXISTS items_unit_enqueue_no_desc_idx
    ON items (unit, enqueue_no DESC);
CREATE INDEX IF NOT EXISTS attempts_upstream_t_recv_idx
    ON attempts (upstream, t_recv);

CREATE OR REPLACE FUNCTION set_item_submitted_date()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.submitted_date IS NULL THEN
        NEW.submitted_date := (NEW.submitted_at AT TIME ZONE 'Asia/Bangkok')::date;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS items_set_submitted_date ON items;
CREATE TRIGGER items_set_submitted_date
    BEFORE INSERT ON items
    FOR EACH ROW EXECUTE FUNCTION set_item_submitted_date();

CREATE OR REPLACE FUNCTION reject_override_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'overrides are append-only';
END;
$$;

DROP TRIGGER IF EXISTS overrides_append_only ON overrides;
CREATE TRIGGER overrides_append_only
    BEFORE UPDATE OR DELETE ON overrides
    FOR EACH ROW EXECUTE FUNCTION reject_override_mutation();
