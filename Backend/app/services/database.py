import hashlib
import math
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Optional
from fastapi import Header, HTTPException, status

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))
except ImportError:
    pass

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_POSTGRES = DATABASE_URL.startswith(("postgresql", "postgres"))

if USE_POSTGRES:
    try:
        import psycopg2
        import psycopg2.extras
        print("[BeHive Backend] Supabase PostgreSQL enabled (DATABASE_URL set)")
    except ImportError:
        print("[BeHive Backend] psycopg2 not installed, falling back to SQLite")
        USE_POSTGRES = False

SQLITE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "behive_cloud.db")
MAX_HOURS = 720  # 30 days x 24 hours
API_KEY = os.environ.get("BEHIVE_API_KEY", "").strip()
DEMO_LOGIN_EMAIL = os.environ.get("DEMO_LOGIN_EMAIL", "beekeeper@behive.io").strip().lower()
DEMO_LOGIN_PASSWORD = os.environ.get("DEMO_LOGIN_PASSWORD", "BeHive@2026")
ALLOWED_ORIGINS = [
    origin.strip() for origin in os.environ.get("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    """Protect telemetry and operator actions with a deployment secret."""
    if not API_KEY:
        # If API_KEY is not set, allow requests in dev mode or enforce key if set
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")

def demo_password_hash() -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", DEMO_LOGIN_PASSWORD.encode(), DEMO_LOGIN_EMAIL.encode(), 210_000
    ).hex()

def postgres_dsn() -> str:
    url = DATABASE_URL
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if "sslmode=" not in url:
        url += ("&" if "?" in url else "?") + "sslmode=require"
    return url

@contextmanager
def get_db():
    if USE_POSTGRES:
        conn = psycopg2.connect(
            postgres_dsn(),
            cursor_factory=psycopg2.extras.RealDictCursor,
            connect_timeout=10,
        )
        try:
            yield conn, conn.cursor()
        finally:
            conn.close()
    else:
        conn = sqlite3.connect(SQLITE_PATH)
        conn.row_factory = sqlite3.Row
        try:
            yield conn, conn.cursor()
        finally:
            conn.close()

def placeholders(n: int) -> str:
    p = "%s" if USE_POSTGRES else "?"
    return ", ".join([p] * n)

def single_p() -> str:
    return "%s" if USE_POSTGRES else "?"

def now_expr() -> str:
    return "NOW()" if USE_POSTGRES else "datetime('now')"

def since_expr(hours: int) -> str:
    if USE_POSTGRES:
        return f"NOW() - INTERVAL '{hours} hours'"
    return f"datetime('now', '-{hours} hours')"

def as_dict(row) -> dict:
    if row is None:
        return {}
    d = dict(row)
    for key, value in d.items():
        if isinstance(value, datetime):
            d[key] = value.isoformat()
    return d

def first_value(row):
    if row is None:
        return None
    if isinstance(row, dict):
        return next(iter(row.values()))
    return row[0]

def init_db():
    from ..models.database_models import CREATE_TABLES_POSTGRES, CREATE_TABLES_SQLITE
    with get_db() as (conn, cur):
        statements = CREATE_TABLES_POSTGRES if USE_POSTGRES else CREATE_TABLES_SQLITE
        for stmt in statements:
            try:
                cur.execute(stmt)
            except Exception:
                pass
        conn.commit()

        # Migrations for existing SQLite/Postgres tables
        alter_queries = [
            "ALTER TABLE telemetry_hourly ADD COLUMN session_id TEXT",
            "ALTER TABLE telemetry_hourly ADD COLUMN source TEXT DEFAULT 'demo'",
            "ALTER TABLE alerts ADD COLUMN session_id TEXT",
            "ALTER TABLE alerts ADD COLUMN source TEXT DEFAULT 'demo'"
        ]
        for query in alter_queries:
            try:
                cur.execute(query)
                conn.commit()
            except Exception:
                pass

        demo_session_alters = [
            ("scenario_mode", "TEXT DEFAULT 'normal'"),
            ("scenario_start_at", "TIMESTAMPTZ" if USE_POSTGRES else "TEXT"),
            ("duration_seconds", "FLOAT DEFAULT 7200.0" if USE_POSTGRES else "REAL DEFAULT 7200.0"),
            ("target_temp", "FLOAT DEFAULT 42.0" if USE_POSTGRES else "REAL DEFAULT 42.0"),
            ("speed_multiplier", "FLOAT DEFAULT 1.0" if USE_POSTGRES else "REAL DEFAULT 1.0"),
            ("start_temp", "FLOAT DEFAULT 35.0" if USE_POSTGRES else "REAL DEFAULT 35.0"),
            ("last_sample_at", "TIMESTAMPTZ" if USE_POSTGRES else "TEXT"),
            ("last_persisted_hourly_at", "TIMESTAMPTZ" if USE_POSTGRES else "TEXT"),
        ]
        for col, col_type in demo_session_alters:
            try:
                cur.execute(f"ALTER TABLE demo_sessions ADD COLUMN {col} {col_type}")
                conn.commit()
            except Exception:
                pass

        insert_user = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
        user_conflict = "ON CONFLICT (email) DO NOTHING" if USE_POSTGRES else ""
        cur.execute(
            f"{insert_user} INTO demo_users "
            f"(email,password_hash,display_name,role,is_active) "
            f"VALUES ({placeholders(5)}) {user_conflict}",
            (DEMO_LOGIN_EMAIL, demo_password_hash(), "BeHive Demo Beekeeper", "operator", 1),
        )
        insert_profile = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
        profile_conflict = "ON CONFLICT (email) DO NOTHING" if USE_POSTGRES else ""
        now_val = now_expr() if USE_POSTGRES else datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            f"{insert_profile} INTO user_profiles "
            f"(user_id, name, email, phone, place, profile_image_url, created_at, updated_at) "
            f"VALUES ({placeholders(8)}) {profile_conflict}",
            ("usr_demo_beekeeper", "BeHive Demo Beekeeper", DEMO_LOGIN_EMAIL, "+1 (555) 019-2834", "San Francisco, CA", "",
             now_val, now_val)
        )
        conn.commit()

        cur.execute("SELECT COUNT(*) AS n FROM telemetry_hourly WHERE node_id = 'BEHIVE-001'")
        count = first_value(cur.fetchone()) or 0
        if count == 0:
            seed_initial_node(conn, cur, "BEHIVE-001")
            conn.commit()

def seed_initial_node(conn, cur, node_id: str = "BEHIVE-001"):
    """
    Seeds a node with exactly 24 hours of normal baseline telemetry and 0 alerts.
    """
    now = datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    p = single_p()
    insert_node = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
    conflict_node = "ON CONFLICT (node_id) DO NOTHING" if USE_POSTGRES else ""
    now_ts = now if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S")

    cur.execute(
        f"{insert_node} INTO nodes "
        f"(node_id, name, overall_status, brood_temp, ai_score, battery_pct, "
        f"battery_mv, signal_dbm, snr_db, last_updated, connection_status) "
        f"VALUES ({placeholders(11)}) {conflict_node}",
        (node_id, "Main Hive", "Normal", 35.0, 0.10,
         87, 3910, -82, 9.2, now_ts, "Connected via LoRa Gateway (Demo)")
    )

    # Clean previous demo records for this node only
    cur.execute(f"DELETE FROM telemetry_hourly WHERE node_id = {p} AND source = 'demo'", [node_id])
    cur.execute(f"DELETE FROM alerts WHERE node_id = {p} AND source = 'demo'", [node_id])

    session_id = f"dsess_init_{node_id.lower().replace('-', '_')}"
    insert_sess = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
    sess_conflict = "ON CONFLICT (session_id) DO NOTHING" if USE_POSTGRES else ""
    cur.execute(
        f"{insert_sess} INTO demo_sessions "
        f"(session_id, node_id, started_at, scenario_mode, scenario_start_at, "
        f"duration_seconds, target_temp, speed_multiplier, start_temp, "
        f"last_sample_at, last_persisted_hourly_at, time_scale, status, phase, alerts_fired, mode) "
        f"VALUES ({placeholders(16)}) {sess_conflict}",
        (session_id, node_id, now_ts, "normal", now_ts, 7200.0, 42.0, 1.0, 35.0,
         now_ts, now_ts, 1.0, "active", "normal", "[]", "demo")
    )

    readings = []
    # Exactly 24 hourly records from T-23 to T (covering previous 24 hours)
    for i in range(24):
        ago = 23 - i
        dt = now - timedelta(hours=ago)
        h = dt.hour
        d = dt.day

        # Deterministic diurnal variation within strict bounds:
        # Brood temp: 34.4–35.6 °C (mean 35.0, amp 0.4)
        brood = round(35.0 + 0.38 * math.sin(2 * math.pi * (h - 6) / 24) + 0.12 * math.cos(h * 0.7), 1)
        brood = max(34.4, min(35.6, brood))

        # Humidity: 62–70% (mean 66, amp 3.5)
        humid = round(66.0 - 3.2 * math.sin(2 * math.pi * (h - 6) / 24) + 0.8 * math.cos(h * 1.1), 1)
        humid = max(62.0, min(70.0, humid))

        # Ambient temp: 25–31 °C (mild diurnal peak in mid-afternoon)
        ambient = round(28.0 + 2.8 * math.sin(2 * math.pi * (h - 8) / 24), 1)
        ambient = max(25.0, min(31.0, ambient))

        # Pressure: 1009–1016 hPa
        press = round(1012.5 + 2.2 * math.sin(2 * math.pi * (h + d) / 24), 1)
        press = max(1009.0, min(1016.0, press))

        # Gas resistance: stable realistic range ~42.0 kOhm
        gas = round(42.0 + 1.5 * math.sin(2 * math.pi * h / 24), 1)

        # AI score: 0.05–0.20
        score = round(0.10 + 0.04 * math.sin(h * 1.5) + 0.02 * math.cos(h), 2)
        score = max(0.05, min(0.20, score))

        ts = dt if USE_POSTGRES else dt.strftime("%Y-%m-%d %H:00:00")
        readings.append((
            session_id, node_id, ts, dt.strftime("%b %d, %H:00"),
            brood, humid, ambient, score, press, gas, "Normal", "demo"
        ))

    if USE_POSTGRES:
        psycopg2.extras.execute_batch(
            cur,
            f"INSERT INTO telemetry_hourly "
            f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
            f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
            f"VALUES ({placeholders(12)})",
            readings, page_size=200
        )
    else:
        cur.executemany(
            f"INSERT INTO telemetry_hourly "
            f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
            f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
            f"VALUES ({placeholders(12)})",
            readings
        )

def enforce_node_retention(node_id: str, max_records: int = 720):
    """
    Retains a rolling maximum of 30 days / 720 hourly records per node
    and deletes only expired records for the relevant node.
    """
    p = single_p()
    with get_db() as (conn, cur):
        if USE_POSTGRES:
            cur.execute(
                f"DELETE FROM telemetry_hourly WHERE id IN ("
                f"  SELECT id FROM telemetry_hourly WHERE node_id = {p} "
                f"  ORDER BY timestamp_utc DESC OFFSET {max_records}"
                f")",
                [node_id]
            )
        else:
            cur.execute(
                f"DELETE FROM telemetry_hourly WHERE node_id = {p} AND id NOT IN ("
                f"  SELECT id FROM telemetry_hourly WHERE node_id = {p} "
                f"  ORDER BY timestamp_utc DESC LIMIT {max_records}"
                f")",
                [node_id, node_id]
            )
        conn.commit()

