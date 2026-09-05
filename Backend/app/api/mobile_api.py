import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from ..schemas.telemetry_schemas import AckRequest
from ..services.database import get_db, single_p, since_expr, as_dict, require_api_key, USE_POSTGRES

try:
    from ...ml.beehive_forecast_ai import beehive_ai
except ImportError:
    from ml.beehive_forecast_ai import beehive_ai

router = APIRouter(tags=["Mobile & Web APIs"])

@router.get("/api/v1/hives", dependencies=[Depends(require_api_key)])
@router.get("/api/nodes", dependencies=[Depends(require_api_key)])
def list_hives():
    """List all monitored hives/nodes."""
    with get_db() as (conn, cur):
        cur.execute("SELECT * FROM nodes")
        rows = [as_dict(r) for r in cur.fetchall()]
    return {"hives": rows, "nodes": rows}

@router.get("/api/v1/hives/{hive_id}/latest", dependencies=[Depends(require_api_key)])
def get_hive_latest(hive_id: str):
    """Get latest telemetry and status for a specific hive."""
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(f"SELECT * FROM nodes WHERE node_id = {p}", [hive_id])
        node = cur.fetchone()
        cur.execute(
            f"SELECT * FROM telemetry_hourly WHERE node_id = {p} ORDER BY id DESC LIMIT 1",
            [hive_id]
        )
        telemetry = cur.fetchone()

    if not node and not telemetry:
        raise HTTPException(status_code=404, detail=f"Hive {hive_id} not found")

    return {
        "hive_id": hive_id,
        "node": as_dict(node),
        "latest_telemetry": as_dict(telemetry),
    }

@router.get("/api/v1/hives/{hive_id}/history", dependencies=[Depends(require_api_key)])
@router.get("/api/nodes/{hive_id}/telemetry", dependencies=[Depends(require_api_key)])
def get_telemetry_history(
    hive_id: str,
    time_range: str = Query("24h", pattern="^(1h|6h|24h|7d|30d|all)$"),
    status: str = Query("All", pattern="^(All|Normal|Warning|Critical)$"),
    anomalies_only: bool = False,
    search: Optional[str] = None,
):
    """Return historical telemetry for hive. Supports filtering."""
    hours_map = {"1h": 1, "6h": 6, "24h": 24, "7d": 168, "30d": 720, "all": 720}
    limit_h = hours_map.get(time_range, 24)
    p = single_p()

    query = (
        f"SELECT * FROM telemetry_hourly "
        f"WHERE node_id = {p} AND timestamp_utc >= {since_expr(limit_h)}"
    )
    params: list = [hive_id]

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
        "hive_id": hive_id,
        "node_id": hive_id,
        "time_range": time_range,
        "database": "Supabase PostgreSQL" if USE_POSTGRES else "SQLite",
        "record_count": len(rows),
        "telemetry": rows,
    }

@router.get("/api/v1/hives/{hive_id}/anomalies", dependencies=[Depends(require_api_key)])
def get_hive_anomalies(hive_id: str):
    """Get anomaly history for a specific hive."""
    return get_telemetry_history(hive_id=hive_id, anomalies_only=True, time_range="all")

@router.get("/api/v1/hives/{hive_id}/events", dependencies=[Depends(require_api_key)])
@router.get("/api/alerts/{hive_id}", dependencies=[Depends(require_api_key)])
def get_hive_events(hive_id: str):
    """Get all alerts/events for a hive."""
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(
            f"SELECT * FROM alerts WHERE node_id = {p} ORDER BY timestamp_utc DESC",
            [hive_id]
        )
        rows = [as_dict(r) for r in cur.fetchall()]
    return {"hive_id": hive_id, "node_id": hive_id, "alerts": rows, "events": rows}

@router.get("/api/v1/hives/{hive_id}/environment", dependencies=[Depends(require_api_key)])
def get_hive_environment(hive_id: str):
    """Get environmental history (temperature, humidity, pressure, gas resistance)."""
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(
            f"SELECT display_time, timestamp_utc, brood_temp, ambient_temp, humidity, pressure, gas_resistance "
            f"FROM telemetry_hourly WHERE node_id = {p} ORDER BY id DESC LIMIT 48",
            [hive_id]
        )
        rows = [as_dict(r) for r in cur.fetchall()]
    return {"hive_id": hive_id, "environmental_history": rows}

@router.get("/api/v1/hives/{hive_id}/device", dependencies=[Depends(require_api_key)])
def get_hive_device(hive_id: str):
    """Get device hardware status (battery, voltage, last updated)."""
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(f"SELECT * FROM nodes WHERE node_id = {p}", [hive_id])
        node = cur.fetchone()

    d = as_dict(node)
    return {
        "hive_id": hive_id,
        "battery_pct": d.get("battery_pct"),
        "battery_mv": d.get("battery_mv"),
        "battery_voltage": round(d.get("battery_mv", 0) / 1000.0, 2) if d.get("battery_mv") else None,
        "connection_status": d.get("connection_status"),
        "last_updated": d.get("last_updated"),
    }

@router.get("/api/v1/hives/{hive_id}/communication", dependencies=[Depends(require_api_key)])
def get_hive_communication(hive_id: str):
    """Get communication statistics (RSSI, SNR, connection status)."""
    p = single_p()
    with get_db() as (conn, cur):
        cur.execute(f"SELECT * FROM nodes WHERE node_id = {p}", [hive_id])
        node = cur.fetchone()

    d = as_dict(node)
    return {
        "hive_id": hive_id,
        "signal_dbm": d.get("signal_dbm"),
        "rssi": d.get("signal_dbm"),
        "snr_db": d.get("snr_db"),
        "snr": d.get("snr_db"),
        "connection_status": d.get("connection_status"),
        "last_updated": d.get("last_updated"),
    }

@router.get("/api/nodes/{node_id}/forecast", dependencies=[Depends(require_api_key)])
def get_forecast(node_id: str):
    """AI temperature forecast."""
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

@router.post("/api/alerts/{alert_id}/ack", dependencies=[Depends(require_api_key)])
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

@router.get("/api/export.csv", dependencies=[Depends(require_api_key)])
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
