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
    session_id TEXT,
    node_id TEXT,
    timestamp_utc TIMESTAMPTZ,
    display_time TEXT,
    brood_temp FLOAT,
    humidity FLOAT,
    ambient_temp FLOAT,
    ai_score FLOAT,
    pressure FLOAT,
    gas_resistance FLOAT,
    status TEXT,
    source TEXT DEFAULT 'demo'
);

CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    session_id TEXT,
    node_id TEXT,
    severity TEXT,
    title TEXT,
    detail TEXT,
    timestamp_utc TIMESTAMPTZ,
    is_acknowledged INT DEFAULT 0,
    operator_note TEXT,
    source TEXT DEFAULT 'demo'
);

CREATE TABLE IF NOT EXISTS demo_sessions (
    session_id TEXT PRIMARY KEY,
    node_id TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    scenario_mode TEXT NOT NULL DEFAULT 'normal',
    scenario_start_at TIMESTAMPTZ NOT NULL,
    duration_seconds FLOAT NOT NULL DEFAULT 7200.0,
    target_temp FLOAT NOT NULL DEFAULT 42.0,
    speed_multiplier FLOAT NOT NULL DEFAULT 1.0,
    start_temp FLOAT NOT NULL DEFAULT 35.0,
    last_sample_at TIMESTAMPTZ,
    last_persisted_hourly_at TIMESTAMPTZ,
    time_scale FLOAT NOT NULL DEFAULT 1.0,
    status TEXT NOT NULL DEFAULT 'active',
    phase TEXT NOT NULL DEFAULT 'normal',
    alerts_fired TEXT NOT NULL DEFAULT '[]',
    mode TEXT NOT NULL DEFAULT 'demo'
);

-- Presentation-only account. app.py inserts a PBKDF2 password hash on seed.
CREATE TABLE IF NOT EXISTS demo_users (
    email TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL,
    is_active INT NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS user_profiles (
    user_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    phone TEXT,
    place TEXT,
    profile_image_url TEXT,
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS user_sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    email TEXT NOT NULL,
    created_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_telemetry_node_time
    ON telemetry_hourly (node_id, timestamp_utc DESC);

CREATE INDEX IF NOT EXISTS idx_alerts_node
    ON alerts (node_id, timestamp_utc DESC);
