import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from ..schemas.telemetry_schemas import AckRequest
from ..services.database import get_db, single_p, since_expr, as_dict, require_api_key, USE_POSTGRES
from ..services.demo_simulation_service import DemoSimulationEngine

try:
    from ...ml.beehive_forecast_ai import beehive_ai
except ImportError:
    from ml.beehive_forecast_ai import beehive_ai

router = APIRouter(tags=["Mobile & Web APIs"])

class DemoStartRequest(BaseModel):
    node_id: Optional[str] = "BEHIVE-001"
    time_scale: Optional[float] = 120.0

class DemoConfigRequest(BaseModel):
    node_id: Optional[str] = "BEHIVE-001"
    time_scale: float

@router.post("/api/demo/start")
def start_demo(req: DemoStartRequest = DemoStartRequest()):
    """Start a fresh demo session for a newly paired node."""
    node_id = req.node_id or "BEHIVE-001"
    time_scale = req.time_scale or 120.0
    session = DemoSimulationEngine.reset_demo_session(node_id=node_id, time_scale=time_scale)
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    return {
        "status": "success",
        "message": "Fresh demo session initialized",
        "session": session,
        "current_state": state
    }

@router.post("/api/demo/reset")
def reset_demo(req: DemoStartRequest = DemoStartRequest()):
    """Reset active demo session and start clean timeline."""
    return start_demo(req)

@router.get("/api/demo/status")
def get_demo_status(node_id: str = Query("BEHIVE-001")):
    """Get active demo session status, time progression, and current readings."""
    session = DemoSimulationEngine.get_or_create_active_session(node_id=node_id)
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    return {
        "session": session,
        "current_state": state
    }

@router.post("/api/demo/config")
def update_demo_config(req: DemoConfigRequest):
    """Update time scale or simulation parameters."""
    session = DemoSimulationEngine.update_session_time_scale(node_id=req.node_id or "BEHIVE-001", time_scale=req.time_scale)
    state = DemoSimulationEngine.catch_up_simulation(node_id=req.node_id or "BEHIVE-001")
    return {
        "status": "success",
        "session": session,
        "current_state": state
    }

@router.get("/api/v1/hives", dependencies=[Depends(require_api_key)])
@router.get("/api/nodes", dependencies=[Depends(require_api_key)])
def list_hives():
    """List all monitored hives/nodes."""
    DemoSimulationEngine.catch_up_simulation("BEHIVE-001")
    with get_db() as (conn, cur):
        cur.execute("SELECT * FROM nodes")
        rows = [as_dict(r) for r in cur.fetchall()]
    return {"hives": rows, "nodes": rows}

@router.get("/api/v1/hives/{hive_id}/latest", dependencies=[Depends(require_api_key)])
def get_hive_latest(hive_id: str):
    """Get latest telemetry and status for a specific hive."""
    p = single_p()
    state = DemoSimulationEngine.catch_up_simulation(hive_id)
    session = DemoSimulationEngine.get_or_create_active_session(hive_id)

    with get_db() as (conn, cur):
        cur.execute(f"SELECT * FROM nodes WHERE node_id = {p}", [hive_id])
        node = cur.fetchone()
        cur.execute(
            f"SELECT * FROM telemetry_hourly WHERE session_id = {p} ORDER BY id DESC LIMIT 1",
            [session["session_id"]]
        )
        telemetry = cur.fetchone()

    return {
        "hive_id": hive_id,
        "node": as_dict(node),
        "latest_telemetry": as_dict(telemetry) or state,
        "demo_session": session
    }

@router.get("/api/v1/hives/{hive_id}/history", dependencies=[Depends(require_api_key)])
@router.get("/api/nodes/{hive_id}/telemetry", dependencies=[Depends(require_api_key)])
def get_telemetry_history(
    hive_id: str,
    time_range: str = Query("24h", pattern="^(1h|6h|24h|7d|30d|all)$"),
    status: str = Query("All", pattern="^(All|Normal|Warning|Critical|HEALTHY|MONITOR|EMERGENCY)$"),
    anomalies_only: bool = False,
    search: Optional[str] = None,
):
    """Return historical telemetry for hive isolated strictly to active session."""
    DemoSimulationEngine.catch_up_simulation(hive_id)
    session = DemoSimulationEngine.get_or_create_active_session(hive_id)
    session_id = session["session_id"]
    p = single_p()

    query = f"SELECT * FROM telemetry_hourly WHERE session_id = {p}"
    params: list = [session_id]

    if status != "All":
        query += f" AND (status = {p} OR status = {p})"
        params.extend([status, status])
    if anomalies_only:
        query += " AND ai_score >= 0.40"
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
        "session_id": session_id,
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
    """Get all alerts/events for active hive session."""
    DemoSimulationEngine.catch_up_simulation(hive_id)
    session = DemoSimulationEngine.get_or_create_active_session(hive_id)
    session_id = session["session_id"]
    p = single_p()

    with get_db() as (conn, cur):
        cur.execute(
            f"SELECT * FROM alerts WHERE session_id = {p} ORDER BY timestamp_utc DESC",
            [session_id]
        )
        rows = [as_dict(r) for r in cur.fetchall()]
    return {"hive_id": hive_id, "node_id": hive_id, "session_id": session_id, "alerts": rows, "events": rows}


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
