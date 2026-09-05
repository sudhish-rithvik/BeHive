-- Optional: paste this into Supabase → SQL Editor → Run.
-- The FastAPI service also creates these tables on first start.

CREATE TABLE IF NOT EXISTS nodes (
    node_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    overall_status TEXT NOT NULL,
    brood_temp FLOAT,
    ai_score FLOAT,
    battery_pct INT,
    battery_mv INT,
    signal_dbm INT,
    snr_db FLOAT,
    last_updated TIMESTAMPTZ,
    connection_status TEXT
);

CREATE TABLE IF NOT EXISTS telemetry_hourly (
    id SERIAL PRIMARY KEY,
    node_id TEXT,
    timestamp_utc TIMESTAMPTZ,
    display_time TEXT,
    brood_temp FLOAT,
    humidity FLOAT,
    ambient_temp FLOAT,
    ai_score FLOAT,
    pressure FLOAT,
    gas_resistance FLOAT,
    status TEXT
);

CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    node_id TEXT,
    severity TEXT,
    title TEXT,
    detail TEXT,
    timestamp_utc TIMESTAMPTZ,
    is_acknowledged INT DEFAULT 0,
    operator_note TEXT
);

-- Presentation-only account. app.py inserts a PBKDF2 password hash on seed.
CREATE TABLE IF NOT EXISTS demo_users (
    email TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL,
    is_active INT NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_telemetry_node_time
    ON telemetry_hourly (node_id, timestamp_utc DESC);

CREATE INDEX IF NOT EXISTS idx_alerts_node
    ON alerts (node_id, timestamp_utc DESC);
