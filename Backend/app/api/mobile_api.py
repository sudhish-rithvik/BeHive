import csv
import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from ..schemas.telemetry_schemas import AckRequest
from datetime import datetime, timedelta
from ..services.database import get_db, single_p, since_expr, as_dict, require_api_key, USE_POSTGRES, first_value
from ..services.demo_simulation_service import DemoSimulationEngine, parse_iso_or_sql_time, format_db_time

try:
    from ...ml.beehive_forecast_ai import beehive_ai
except ImportError:
    from ml.beehive_forecast_ai import beehive_ai

router = APIRouter(tags=["Mobile & Web APIs"])

import os

def verify_demo_enabled():
    enabled = os.getenv("DEMO_CONTROLS_ENABLED", "false").strip().lower() in ("true", "1")
    if not enabled:
        raise HTTPException(
            status_code=403,
            detail="Demo controls disabled. Set DEMO_CONTROLS_ENABLED=true in backend environment to enable."
        )

def parse_duration_to_seconds(duration_val: Optional[str]) -> float:
    if not duration_val:
        return 7200.0
    s = str(duration_val).strip().lower()
    if s.endswith("h"):
        return float(s[:-1]) * 3600.0
    if s.endswith("m"):
        return float(s[:-1]) * 60.0
    if s.endswith("s"):
        return float(s[:-1])
    try:
        return float(s)
    except ValueError:
        return 7200.0

class DemoNodeRequest(BaseModel):
    node_id: Optional[str] = "BEHIVE-001"
    speed: Optional[float] = None
    time_scale: Optional[float] = None

class DemoHeatRequest(BaseModel):
    node_id: Optional[str] = "BEHIVE-001"
    duration: Optional[str] = "2h"
    target: Optional[float] = 42.0
    speed: Optional[float] = 1.0

@router.post("/api/demo/start", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
@router.post("/api/demo/reset", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
def reset_demo(req: DemoNodeRequest = DemoNodeRequest()):
    """Reset the selected node to a fresh 24-hour normal baseline."""
    node_id = req.node_id or "BEHIVE-001"
    speed = req.speed or req.time_scale or 1.0
    session = DemoSimulationEngine.reset_demo_session(node_id=node_id, speed_multiplier=speed)
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    return {
        "status": "success",
        "message": "Fresh demo session initialized with 24-hour normal baseline",
        "session": session,
        "current_state": state
    }

@router.post("/api/demo/normal", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
def normal_scenario(req: DemoNodeRequest = DemoNodeRequest()):
    """Return the node to stable normal telemetry."""
    node_id = req.node_id or "BEHIVE-001"
    speed = req.speed or req.time_scale or 1.0
    session = DemoSimulationEngine.set_scenario(node_id=node_id, mode="normal", speed_multiplier=speed)
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    return {
        "status": "success",
        "message": "Node returned to stable normal telemetry",
        "session": session,
        "current_state": state
    }

@router.post("/api/demo/heat", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
def heat_scenario(req: DemoHeatRequest = DemoHeatRequest()):
    """Start a smooth, continuous overheating ramp towards target temperature."""
    node_id = req.node_id or "BEHIVE-001"
    duration_sec = parse_duration_to_seconds(req.duration)
    target = req.target or 42.0
    speed = req.speed or 1.0

    session = DemoSimulationEngine.set_scenario(
        node_id=node_id,
        mode="heat",
        duration_seconds=duration_sec,
        target_temp=target,
        speed_multiplier=speed
    )
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    return {
        "status": "success",
        "message": f"Heat scenario started (duration: {req.duration}, target: {target}°C, speed: {speed}x)",
        "session": session,
        "current_state": state
    }

@router.post("/api/demo/trigger-critical", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
def trigger_critical_scenario(req: DemoNodeRequest = DemoNodeRequest()):
    """Instantly rewrites telemetry history to heat ramp and sets state to Critical warning. (No screen flash)"""
    node_id = req.node_id or "BEHIVE-001"
    session = DemoSimulationEngine.trigger_critical(node_id=node_id)
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    return {
        "status": "success",
        "message": "Instantly triggered critical warning phase — telemetry updated to critical ramp",
        "alert_flash": False,
        "session": session,
        "current_state": state
    }

@router.post("/api/demo/trigger-red-alert", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
def trigger_red_alert_scenario(req: DemoNodeRequest = DemoNodeRequest()):
    """Instantly triggers RED ALERT: temperature >40.5°C, Emergency status, and full red flashing screen."""
    node_id = req.node_id or "BEHIVE-001"
    session = DemoSimulationEngine.trigger_red_alert(node_id=node_id)
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    return {
        "status": "success",
        "message": "EMERGENCY RED ALERT TRIGGERED: Brood temp >40°C, screen flashing red",
        "alert_flash": True,
        "session": session,
        "current_state": state
    }

@router.get("/api/demo/status", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
def get_demo_status(node_id: str = Query("BEHIVE-001")):
    """Get active demo session status. Returns alert_flash=True only when an Emergency alert is active or session has alert_flash."""
    session = DemoSimulationEngine.get_or_create_active_session(node_id=node_id)
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    new_alerts = state.get("new_alerts", []) if state else []
    alert_flash = any(a.get("severity") == "Emergency" for a in new_alerts) or (session.get("phase") == "emergency")
    return {
        "session": session,
        "current_state": state,
        "alert_flash": alert_flash
    }

@router.post("/api/demo/config", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
def update_demo_config(req: DemoHeatRequest):
    """Update speed multiplier or simulation parameters."""
    node_id = req.node_id or "BEHIVE-001"
    speed = req.speed or 1.0
    sess = DemoSimulationEngine.get_or_create_active_session(node_id)
    session = DemoSimulationEngine.set_scenario(
        node_id=node_id,
        mode=sess.get("scenario_mode", "normal"),
        duration_seconds=float(sess.get("duration_seconds", 7200.0)),
        target_temp=float(sess.get("target_temp", 42.0)),
        speed_multiplier=speed
    )
    state = DemoSimulationEngine.catch_up_simulation(node_id=node_id)
    return {
        "status": "success",
        "session": session,
        "current_state": state
    }

@router.delete("/api/demo/node/{node_id}", dependencies=[Depends(require_api_key), Depends(verify_demo_enabled)])
def delete_node_demo(node_id: str):
    """Reset and delete demo telemetry, alerts, and runtime state for node_id."""
    DemoSimulationEngine.delete_node_data(node_id)
    return {
        "status": "success",
        "message": f"Demo session, telemetry, and alerts for node {node_id} have been purged"
    }

@router.get("/api/v1/hives", dependencies=[Depends(require_api_key)])
@router.get("/api/nodes", dependencies=[Depends(require_api_key)])
def list_hives():
    """List all monitored hives/nodes without side-effects."""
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
        if not node:
            raise HTTPException(status_code=404, detail=f"Hive node {hive_id} not found")

        session = DemoSimulationEngine.get_active_session(hive_id)
        if not session:
            return {
                "hive_id": hive_id,
                "node": as_dict(node),
                "latest_telemetry": None,
                "demo_session": None
            }

        state = DemoSimulationEngine.catch_up_simulation(hive_id, auto_create=False)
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
    """Return historical telemetry for hive isolated strictly to active session with time-range filtering."""
    session = DemoSimulationEngine.get_active_session(hive_id)
    if not session:
        return {
            "hive_id": hive_id,
            "node_id": hive_id,
            "session_id": None,
            "time_range": time_range,
            "database": "Supabase PostgreSQL" if USE_POSTGRES else "SQLite",
            "record_count": 0,
            "telemetry": [],
        }

    DemoSimulationEngine.catch_up_simulation(hive_id, auto_create=False)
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

    hours_map = {
        "1h": 1,
        "6h": 6,
        "24h": 24,
        "7d": 168,
        "30d": 720,
    }
    hours = hours_map.get(time_range.lower())
    limit_map = {
        "1h": 1,
        "6h": 6,
        "24h": 24,
        "7d": 168,
        "30d": 720,
        "all": 720
    }
    max_records = limit_map.get(time_range.lower(), 720)

    with get_db() as (conn, cur):
        if hours is not None:
            cur.execute(
                f"SELECT timestamp_utc FROM telemetry_hourly WHERE session_id = {p} ORDER BY id DESC LIMIT 1",
                [session_id]
            )
            latest_row = cur.fetchone()
            if latest_row:
                latest_raw = first_value(latest_row)
                latest_dt = parse_iso_or_sql_time(latest_raw)
                cutoff_dt = latest_dt - timedelta(hours=hours - 1, minutes=59)
                cutoff_str = format_db_time(cutoff_dt)
                query += f" AND timestamp_utc >= {p}"
                params.append(cutoff_str)

        query += f" ORDER BY id DESC LIMIT {max_records}"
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
