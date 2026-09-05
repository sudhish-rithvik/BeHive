"""
BeHive Cloud Telemetry and AI Forecasting Backend Service
FastAPI REST API with Supabase PostgreSQL (cloud) or SQLite (local fallback)

To connect to Supabase, set this environment variable (Session pooler URI):
  DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require

Without DATABASE_URL, uses a local SQLite file (behive_cloud.db).
"""

import csv
import hashlib
import io
import math
import os
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except ImportError:
    pass

try:
    from .ml.beehive_forecast_ai import beehive_ai
except ImportError:
    from ml.beehive_forecast_ai import beehive_ai

# ---------------------------------------------------------------------------
# Database selection
# ---------------------------------------------------------------------------
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_POSTGRES = DATABASE_URL.startswith(("postgresql", "postgres"))

if USE_POSTGRES:
    try:
        import psycopg2
        import psycopg2.extras
        print("[BeHive] Supabase PostgreSQL enabled (DATABASE_URL set)")
    except ImportError:
        print("[BeHive] psycopg2 not installed, falling back to SQLite")
        USE_POSTGRES = False

SQLITE_PATH = os.path.join(os.path.dirname(__file__), "behive_cloud.db")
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
        # Fail closed: an accidentally deployed service never becomes public.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API authentication is not configured",
        )
    if not x_api_key or not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")


def demo_password_hash() -> str:
    """Derive the hash stored for the presentation-only local login account."""
    return hashlib.pbkdf2_hmac(
        "sha256", DEMO_LOGIN_PASSWORD.encode(), DEMO_LOGIN_EMAIL.encode(), 210_000
    ).hex()

if not USE_POSTGRES:
    print(f"[BeHive] Using local SQLite. Set DATABASE_URL to use Supabase.")


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

def postgres_dsn() -> str:
    """Normalize Render/Supabase URLs so psycopg2 can connect with TLS."""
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
    """Return n comma-separated placeholders for the active DB."""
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


# ---------------------------------------------------------------------------
# Schema creation and seeding
# ---------------------------------------------------------------------------

def init_db():
    with get_db() as (conn, cur):
        if USE_POSTGRES:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS nodes (
                    node_id TEXT PRIMARY KEY, name TEXT NOT NULL,
                    overall_status TEXT NOT NULL, brood_temp FLOAT,
                    ai_score FLOAT, battery_pct INT, battery_mv INT,
                    signal_dbm INT, snr_db FLOAT,
                    last_updated TIMESTAMPTZ, connection_status TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS telemetry_hourly (
                    id SERIAL PRIMARY KEY, node_id TEXT,
                    timestamp_utc TIMESTAMPTZ, display_time TEXT,
                    brood_temp FLOAT, humidity FLOAT, ambient_temp FLOAT,
                    ai_score FLOAT, pressure FLOAT, gas_resistance FLOAT, status TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS alerts (
                    id TEXT PRIMARY KEY, node_id TEXT, severity TEXT,
                    title TEXT, detail TEXT, timestamp_utc TIMESTAMPTZ,
                    is_acknowledged INT DEFAULT 0, operator_note TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS demo_users (
                    email TEXT PRIMARY KEY, password_hash TEXT NOT NULL,
                    display_name TEXT NOT NULL, role TEXT NOT NULL,
                    is_active INT NOT NULL DEFAULT 1
                )
            """)
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_telemetry_node_time "
                "ON telemetry_hourly (node_id, timestamp_utc DESC)"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_alerts_node "
                "ON alerts (node_id, timestamp_utc DESC)"
            )
        else:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS nodes (
                    node_id TEXT PRIMARY KEY, name TEXT NOT NULL,
                    overall_status TEXT NOT NULL, brood_temp REAL,
                    ai_score REAL, battery_pct INT, battery_mv INT,
                    signal_dbm INT, snr_db REAL,
                    last_updated TEXT, connection_status TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS telemetry_hourly (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, node_id TEXT,
                    timestamp_utc TEXT, display_time TEXT,
                    brood_temp REAL, humidity REAL, ambient_temp REAL,
                    ai_score REAL, pressure REAL, gas_resistance REAL, status TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS alerts (
                    id TEXT PRIMARY KEY, node_id TEXT, severity TEXT,
                    title TEXT, detail TEXT, timestamp_utc TEXT,
                    is_acknowledged INT DEFAULT 0, operator_note TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS demo_users (
                    email TEXT PRIMARY KEY, password_hash TEXT NOT NULL,
                    display_name TEXT NOT NULL, role TEXT NOT NULL,
                    is_active INT NOT NULL DEFAULT 1
                )
            """)
        conn.commit()

        cur.execute("SELECT COUNT(*) AS n FROM telemetry_hourly")
        count = first_value(cur.fetchone()) or 0
        if count < 100:
            seed_data(conn, cur)
            conn.commit()
        else:
            # Existing deployments receive the presentation account without
            # deleting their real telemetry history.
            insert_user = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            user_conflict = "ON CONFLICT (email) DO NOTHING" if USE_POSTGRES else ""
            cur.execute(
                f"{insert_user} INTO demo_users "
                f"(email,password_hash,display_name,role,is_active) "
                f"VALUES ({placeholders(5)}) {user_conflict}",
                (DEMO_LOGIN_EMAIL, demo_password_hash(), "BeHive Demo Beekeeper", "operator", 1),
            )
            conn.commit()


def seed_data(conn, cur):
    """Seed 720 hourly records (30 days) of realistic BeHive telemetry."""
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

    db_name = "Supabase PostgreSQL" if USE_POSTGRES else "SQLite"
    print(f"[BeHive] Seeded 720 hourly records into {db_name}")


try:
    init_db()
except Exception as exc:
    print(f"[BeHive] Database init failed: {exc}")
    if USE_POSTGRES:
        print("[BeHive] Check DATABASE_URL (use Session pooler + sslmode=require).")
    raise


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="BeHive Cloud Telemetry & AI Service",
    description=(
        "Honeybee thermal telemetry API. Supabase PostgreSQL in production, "
        "SQLite locally. Set DATABASE_URL to switch. Interactive docs at /docs."
    ),
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    # Native Android calls are not subject to CORS. Add only the hosted web
    # client origin(s) through ALLOWED_ORIGINS when deploying the browser demo.
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)

# Kept per node so packets from two hives can never be averaged together.
sensor_buffers: Dict[str, List[Dict[str, Any]]] = {}
last_commits: Dict[str, datetime] = {}
buffer_lock = threading.Lock()


class SensorPacket(BaseModel):
    node_id: str = "BEHIVE-001"
    brood_temp: float
    ambient_temp: Optional[float] = 30.2
    humidity: Optional[float] = 68.0
    pressure: Optional[float] = 1012.8
    gas_resistance: Optional[float] = 42.1
    battery_mv: Optional[int] = 3910
    battery_pct: Optional[int] = 87
    signal_dbm: Optional[int] = -82


class AckRequest(BaseModel):
    operator_note: str


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/")
def service_status():
    """Public, non-sensitive deployment health check."""
    return {
        "service": "BeHive Cloud Telemetry & AI Service",
        "status": "online",
        "docs": "/docs",
    }


@app.get("/api/nodes", dependencies=[Depends(require_api_key)])
def list_nodes():
    """List all monitored hive nodes."""
    with get_db() as (conn, cur):
        cur.execute("SELECT * FROM nodes")
        rows = [as_dict(r) for r in cur.fetchall()]
    return {"nodes": rows}


@app.get("/api/nodes/{node_id}/telemetry", dependencies=[Depends(require_api_key)])
def get_telemetry(
    node_id: str,
    time_range: str = Query("24h", pattern="^(1h|6h|24h|7d|30d|all)$"),
    status: str = Query("All", pattern="^(All|Normal|Warning|Critical)$"),
    anomalies_only: bool = False,
    search: Optional[str] = None,
):
    """Return historical telemetry. Supports time range and status filters."""
    hours_map = {"1h": 1, "6h": 6, "24h": 24, "7d": 168, "30d": 720, "all": 720}
    limit_h = hours_map.get(time_range, 24)
    p = single_p()

    query = (
        f"SELECT * FROM telemetry_hourly "
        f"WHERE node_id = {p} AND timestamp_utc >= {since_expr(limit_h)}"
    )
    params: list = [node_id]

    if status != "All":
        query += f" AND status = {p}"
        params.append(status)
    if anomalies_only:
        query += " AND ai_score >= 0.50"
    if search:
        query += f" AND (display_time LIKE {p} OR status LIKE {p})"
        params.extend([f"%{search}%", f"%{search}%"])

    query += " ORDER BY id DESC"

    with get_db() as (conn, cur):
        cur.execute(query, params)
        rows = [as_dict(r) for r in cur.fetchall()]

    return {
        "node_id": node_id,
        "time_range": time_range,
        "database": "Supabase PostgreSQL" if USE_POSTGRES else "SQLite",
        "record_count": len(rows),
        "telemetry": rows,
    }


@app.get("/api/nodes/{node_id}/forecast", dependencies=[Depends(require_api_key)])
def get_forecast(node_id: str):
    """
    AI temperature forecast (STUB).
    Real predictions require integrating Backend/ml/beehive.ipynb.
    """
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(
            f"SELECT brood_temp,ambient_temp,humidity,pressure,ai_score,timestamp_utc "
            f"FROM telemetry_hourly WHERE node_id = {p} ORDER BY id DESC LIMIT 24",
            [node_id]
        )
        rows = [as_dict(r) for r in cur.fetchall()]

    result = beehive_ai.predict_future_temperatures(rows[::-1])
    result["node_id"] = node_id
    return result


@app.post("/api/telemetry/ingest", dependencies=[Depends(require_api_key)])
def ingest_telemetry(packet: SensorPacket):
    """
    Ingest raw 30-45s sensor readings.
    Buffers readings and commits one hourly average.
    Auto-prunes records older than 30 days (FIFO rolling window).
    """
    now = datetime.utcnow()
    with buffer_lock:
        buffer = sensor_buffers.setdefault(packet.node_id, [])
        buffer.append({
            "brood_temp": packet.brood_temp,
            "ambient_temp": packet.ambient_temp if packet.ambient_temp is not None else 30.2,
            "humidity": packet.humidity if packet.humidity is not None else 68.0,
            "pressure": packet.pressure if packet.pressure is not None else 1012.8,
            "gas_resistance": packet.gas_resistance if packet.gas_resistance is not None else 42.1,
        })
        last_commit = last_commits.get(packet.node_id, now)
        samples_to_commit = list(buffer) if (
            (now - last_commit).total_seconds() >= 3600 or len(buffer) >= 80
        ) else None

    committed = samples_to_commit is not None
    if samples_to_commit:
        def avg(key: str) -> float:
            return round(sum(s[key] for s in samples_to_commit) / len(samples_to_commit), 1)

        ab = avg("brood_temp")
        aa = avg("ambient_temp")
        ah = avg("humidity")
        ap = avg("pressure")
        ag = avg("gas_resistance")

        score = round(abs(ab - 34.6) / 3.0, 2)
        status = "Critical" if score >= 0.70 else ("Warning" if score >= 0.50 else "Normal")
        ts = now if USE_POSTGRES else now.strftime("%Y-%m-%d %H:00:00")
        p = single_p()

        with get_db() as (conn, cur):
            cur.execute(
                f"INSERT INTO telemetry_hourly "
                f"(node_id,timestamp_utc,display_time,brood_temp,humidity,"
                f"ambient_temp,ai_score,pressure,gas_resistance,status) "
                f"VALUES ({placeholders(10)})",
                (packet.node_id, ts, now.strftime("%b %d, %H:00"),
                 ab, ah, aa, score, ap, ag, status)
            )

            # FIFO pruning (30-day rolling window)
            if USE_POSTGRES:
                cur.execute(
                    f"DELETE FROM telemetry_hourly WHERE node_id = {p} "
                    f"AND timestamp_utc < NOW() - INTERVAL '30 days'",
                    [packet.node_id],
                )
            else:
                cur.execute(
                    "DELETE FROM telemetry_hourly "
                    "WHERE node_id = ? AND (timestamp_utc < datetime('now', '-30 days') "
                    "OR id NOT IN ("
                    "  SELECT id FROM telemetry_hourly WHERE node_id = ? "
                    "  ORDER BY id DESC LIMIT ?"
                    ")",
                    [packet.node_id, packet.node_id, MAX_HOURS]
                )

            cur.execute(
                f"UPDATE nodes SET "
                f"brood_temp = {p}, ai_score = {p}, overall_status = {p}, "
                f"battery_pct = {p}, battery_mv = {p}, signal_dbm = {p}, "
                f"last_updated = {now_expr()} "
                f"WHERE node_id = {p}",
                (ab, score, status,
                 packet.battery_pct, packet.battery_mv, packet.signal_dbm,
                 packet.node_id)
            )
            conn.commit()

        with buffer_lock:
            # Preserve packets that arrived while this batch was being written.
            sensor_buffers[packet.node_id] = sensor_buffers.get(packet.node_id, [])[len(samples_to_commit):]
            last_commits[packet.node_id] = now

    return {
        "status": "ingested",
        "buffer_size": len(sensor_buffers.get(packet.node_id, [])),
        "committed_to_hourly_database": committed,
        "database": "Supabase PostgreSQL" if USE_POSTGRES else "SQLite",
        "auto_retention_policy": "FIFO — max 720 records (30 days)",
    }


@app.post("/api/alerts/{alert_id}/ack", dependencies=[Depends(require_api_key)])
def acknowledge_alert(alert_id: str, request: AckRequest):
    """Acknowledge an alert with an operator note."""
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(
            f"UPDATE alerts SET is_acknowledged = 1, operator_note = {p} WHERE id = {p}",
            (request.operator_note, alert_id)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Alert not found")
        conn.commit()
    return {"status": "acknowledged", "alert_id": alert_id, "note": request.operator_note}


@app.get("/api/alerts/{node_id}", dependencies=[Depends(require_api_key)])
def get_alerts(node_id: str):
    """Get all alerts for a node."""
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(
            f"SELECT * FROM alerts WHERE node_id = {p} ORDER BY timestamp_utc DESC",
            [node_id]
        )
        rows = [as_dict(r) for r in cur.fetchall()]
    return {"node_id": node_id, "alerts": rows}


@app.get("/api/export.csv", dependencies=[Depends(require_api_key)])
def export_csv():
    """Download full 30-day telemetry as CSV."""
    with get_db() as (conn, cur):
        cur.execute("SELECT * FROM telemetry_hourly ORDER BY id ASC")
        rows = cur.fetchall()

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([
        "Timestamp_UTC", "Display_Time", "Brood_Temp_C", "Humidity_Pct",
        "Ambient_Temp_C", "AI_Score", "Pressure_hPa", "Status", "Node_ID",
    ])
    for r in rows:
        d = as_dict(r)
        writer.writerow([
            d["timestamp_utc"], d["display_time"], d["brood_temp"],
            d["humidity"], d["ambient_temp"], d["ai_score"],
            d["pressure"], d["status"], d["node_id"],
        ])

    return PlainTextResponse(
        output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=behive_telemetry.csv"},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
