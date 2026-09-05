import threading
from datetime import datetime
from typing import Dict, List, Any
from ..schemas.telemetry_schemas import SensorPacket
from .database import get_db, single_p, placeholders, now_expr, USE_POSTGRES, MAX_HOURS

sensor_buffers: Dict[str, List[Dict[str, Any]]] = {}
last_commits: Dict[str, datetime] = {}
buffer_lock = threading.Lock()

def process_telemetry_ingestion(packet: SensorPacket) -> dict:
    now = datetime.utcnow()
    node_id = packet.get_node_id()

    with buffer_lock:
        buffer = sensor_buffers.setdefault(node_id, [])
        buffer.append({
            "brood_temp": packet.brood_temp,
            "ambient_temp": packet.ambient_temp if packet.ambient_temp is not None else 30.2,
            "humidity": packet.humidity if packet.humidity is not None else 68.0,
            "pressure": packet.pressure if packet.pressure is not None else 1012.8,
            "gas_resistance": packet.gas_resistance if packet.gas_resistance is not None else 42.1,
        })
        last_commit = last_commits.get(node_id, now)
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

        score = packet.ai_anomaly_score if packet.ai_anomaly_score is not None else (
            packet.ai_score if packet.ai_score is not None else round(abs(ab - 34.6) / 3.0, 2)
        )
        status = packet.ai_status.capitalize() if packet.ai_status else (
            "Critical" if score >= 0.70 else ("Warning" if score >= 0.50 else "Normal")
        )
        ts = now if USE_POSTGRES else now.strftime("%Y-%m-%d %H:00:00")
        p = single_p()

        with get_db() as (conn, cur):
            cur.execute(
                f"INSERT INTO telemetry_hourly "
                f"(node_id,timestamp_utc,display_time,brood_temp,humidity,"
                f"ambient_temp,ai_score,pressure,gas_resistance,status) "
                f"VALUES ({placeholders(10)})",
                (node_id, ts, now.strftime("%b %d, %H:00"),
                 ab, ah, aa, score, ap, ag, status)
            )

            # FIFO pruning (30-day rolling window)
            if USE_POSTGRES:
                cur.execute(
                    f"DELETE FROM telemetry_hourly WHERE node_id = {p} "
                    f"AND timestamp_utc < NOW() - INTERVAL '30 days'",
                    [node_id],
                )
            else:
                cur.execute(
                    "DELETE FROM telemetry_hourly "
                    "WHERE node_id = ? AND (timestamp_utc < datetime('now', '-30 days') "
                    "OR id NOT IN ("
                    "  SELECT id FROM telemetry_hourly WHERE node_id = ? "
                    "  ORDER BY id DESC LIMIT ?"
                    ")",
                    [node_id, node_id, MAX_HOURS]
                )

            cur.execute(
                f"UPDATE nodes SET "
                f"brood_temp = {p}, ai_score = {p}, overall_status = {p}, "
                f"battery_pct = {p}, battery_mv = {p}, signal_dbm = {p}, "
                f"last_updated = {now_expr()} "
                f"WHERE node_id = {p}",
                (ab, score, status,
                 packet.get_battery_pct(), packet.get_battery_mv(), packet.get_rssi(),
                 node_id)
            )
            conn.commit()

        with buffer_lock:
            sensor_buffers[node_id] = sensor_buffers.get(node_id, [])[len(samples_to_commit):]
            last_commits[node_id] = now

    return {
        "status": "ingested",
        "node_id": node_id,
        "buffer_size": len(sensor_buffers.get(node_id, [])),
        "committed_to_hourly_database": committed,
        "database": "Supabase PostgreSQL" if USE_POSTGRES else "SQLite",
        "auto_retention_policy": "FIFO — max 720 records (30 days)",
    }
