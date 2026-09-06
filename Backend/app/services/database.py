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

        cur.execute("SELECT COUNT(*) AS n FROM telemetry_hourly")
        count = first_value(cur.fetchone()) or 0
        if count < 100:
            seed_data(conn, cur)
            conn.commit()
        else:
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
            cur.execute(
                f"{insert_profile} INTO user_profiles "
                f"(user_id, name, email, phone, place, profile_image_url, created_at, updated_at) "
                f"VALUES ({placeholders(8)}) {profile_conflict}",
                ("usr_demo_beekeeper", "BeHive Demo Beekeeper", DEMO_LOGIN_EMAIL, "+1 (555) 019-2834", "San Francisco, CA", "",
                 now_expr() if USE_POSTGRES else datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
                 now_expr() if USE_POSTGRES else datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))
            )
            conn.commit()

def seed_data(conn, cur):
    cur.execute("DELETE FROM telemetry_hourly")
    cur.execute("DELETE FROM nodes")
    cur.execute("DELETE FROM alerts")
    cur.execute("DELETE FROM demo_users")

    now = datetime.utcnow()
    p = single_p()
    insert_node = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
    conflict_node = "ON CONFLICT (node_id) DO NOTHING" if USE_POSTGRES else ""

    cur.execute(
        f"{insert_node} INTO nodes "
        f"(node_id, name, overall_status, brood_temp, ai_score, battery_pct, "
        f"battery_mv, signal_dbm, snr_db, last_updated, connection_status) "
        f"VALUES ({placeholders(9)}, {now_expr()}, {p}) {conflict_node}",
        ("BEHIVE-001", "Main Hive", "Normal", 34.7, 0.12,
         87, 3910, -82, 9.2, "Connected via LoRa Gateway")
    )

    readings = []
    for ago in range(MAX_HOURS - 1, -1, -1):
        dt = now - timedelta(hours=ago)
        h, d = dt.hour, dt.day
        ambient = round(24.0 + 7.0 * math.sin(2 * math.pi * (h - 8) / 24), 1)
        brood   = round(34.6 + 0.15 * math.sin(2 * math.pi * h / 24), 1)
        humid   = round(68.0 - 5.0 * math.sin(2 * math.pi * (h - 8) / 24), 1)
        press   = round(1012.8 + 1.5 * math.sin(2 * math.pi * (d % 7) / 7), 1)
        gas     = round(42.1 + 2.0 * math.cos(2 * math.pi * h / 24), 1)
        score   = round(0.10 + 0.05 * math.sin(h), 2)
        status  = "Normal"

        if ago == 4:    brood, score, status = 31.7, 0.94, "Critical"
        elif ago == 5:  brood, score, status = 32.2, 0.82, "Critical"
        elif ago == 26: brood, score, status = 33.8, 0.68, "Warning"
        elif ago == 72: brood, score, status = 33.9, 0.64, "Warning"

        ts = dt if USE_POSTGRES else dt.strftime("%Y-%m-%d %H:00:00")
        readings.append((
            "BEHIVE-001", ts, dt.strftime("%b %d, %H:00"),
            brood, humid, ambient, score, press, gas, status
        ))

    if USE_POSTGRES:
        psycopg2.extras.execute_batch(
            cur,
            f"INSERT INTO telemetry_hourly "
            f"(node_id,timestamp_utc,display_time,brood_temp,humidity,"
            f"ambient_temp,ai_score,pressure,gas_resistance,status) "
            f"VALUES ({placeholders(10)})",
            readings,
            page_size=200
        )
    else:
        cur.executemany(
            f"INSERT INTO telemetry_hourly "
            f"(node_id,timestamp_utc,display_time,brood_temp,humidity,"
            f"ambient_temp,ai_score,pressure,gas_resistance,status) "
            f"VALUES ({placeholders(10)})",
            readings
        )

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
    cur.execute(
        f"{insert_profile} INTO user_profiles "
        f"(user_id, name, email, phone, place, profile_image_url, created_at, updated_at) "
        f"VALUES ({placeholders(8)}) {profile_conflict}",
        ("usr_demo_beekeeper", "BeHive Demo Beekeeper", DEMO_LOGIN_EMAIL, "+1 (555) 019-2834", "San Francisco, CA", "",
         now if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S"),
         now if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S"))
    )

    insert_alert = "INSERT" if USE_POSTGRES else "INSERT OR IGNORE"
    conflict_alert = "ON CONFLICT (id) DO NOTHING" if USE_POSTGRES else ""
    cur.executemany(
        f"{insert_alert} INTO alerts "
        f"(id,node_id,severity,title,detail,timestamp_utc,is_acknowledged,operator_note) "
        f"VALUES ({placeholders(8)}) {conflict_alert}",
        [
            ("evt-1", "BEHIVE-001", "Critical", "Rapid Temperature Drop",
             "31.7C  AI:0.94  Inspect hive immediately",
             now - timedelta(hours=4) if USE_POSTGRES else (now - timedelta(hours=4)).strftime("%Y-%m-%d %H:%M:%S"),
             0, ""),
            ("evt-2", "BEHIVE-001", "Warning", "Unusual Thermal Variation",
             "33.8C  AI:0.68  Transient draft detected",
             now - timedelta(hours=26) if USE_POSTGRES else (now - timedelta(hours=26)).strftime("%Y-%m-%d %H:%M:%S"),
             0, ""),
            ("evt-3", "BEHIVE-001", "Normal", "Hive Returned to Normal",
             "34.6C  AI:0.12  Homeostasis recovered",
             now - timedelta(days=3) if USE_POSTGRES else (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),
             1, "Verified cluster active"),
        ]
    )
