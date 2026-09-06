import json
import math
import secrets
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from .database import (
    get_db, single_p, placeholders, as_dict, first_value,
    USE_POSTGRES, now_expr
)

# Demo Configuration Constants (Default Parameters)
DEFAULT_DEMO_TIME_SCALE = 120.0         # 1 real min = 2 sim hours (20 sim hrs = 10 real mins)
NORMAL_PHASE_DURATION_HOURS = 20.0      # Phase 1: 20 simulated hours
TEMPERATURE_RAMP_DURATION_MINUTES = 60.0 # Phase 2: 60 simulated minutes
PRE_EMERGENCY_WARNING_MINUTES = 15.0    # 15 sim mins before 60-min ramp ends (at 45 mins)
SIMULATED_STEP_MINUTES = 10.0           # 1 reading generated per 10 simulated minutes

class DemoSimulationEngine:
    """
    Server-Driven BeHive Thermal Anomaly Simulation Engine.
    Computes time-scaled simulated telemetry, evaluations, and single-fire alerts.
    """

    @staticmethod
    def get_or_create_active_session(node_id: str = "BEHIVE-001", time_scale: float = DEFAULT_DEMO_TIME_SCALE) -> dict:
        p = single_p()
        with get_db() as (conn, cur):
            cur.execute(
                f"SELECT * FROM demo_sessions WHERE node_id = {p} AND status = 'active' ORDER BY started_at DESC LIMIT 1",
                [node_id]
            )
            sess = cur.fetchone()
            if sess:
                return as_dict(sess)

            # Create fresh session if none active
            session_id = f"dsess_{secrets.token_hex(8)}"
            now = datetime.utcnow()
            now_str = now.isoformat() if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S")

            insert_sql = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            cur.execute(
                f"{insert_sql} INTO demo_sessions (session_id, node_id, started_at, time_scale, status, phase, alerts_fired, mode) "
                f"VALUES ({placeholders(8)})",
                (session_id, node_id, now_str, time_scale, "active", "phase1_healthy", "[]", "demo")
            )
            conn.commit()

            cur.execute(f"SELECT * FROM demo_sessions WHERE session_id = {p}", [session_id])
            return as_dict(cur.fetchone())

    @staticmethod
    def reset_demo_session(node_id: str = "BEHIVE-001", time_scale: float = DEFAULT_DEMO_TIME_SCALE) -> dict:
        p = single_p()
        with get_db() as (conn, cur):
            # Deactivate previous sessions for this node
            cur.execute(
                f"UPDATE demo_sessions SET status = 'archived' WHERE node_id = {p}",
                [node_id]
            )
            
            # Start clean session
            session_id = f"dsess_{secrets.token_hex(8)}"
            now = datetime.utcnow()
            now_str = now.isoformat() if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S")

            insert_sql = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            cur.execute(
                f"{insert_sql} INTO demo_sessions (session_id, node_id, started_at, time_scale, status, phase, alerts_fired, mode) "
                f"VALUES ({placeholders(8)})",
                (session_id, node_id, now_str, time_scale, "active", "phase1_healthy", "[]", "demo")
            )
            conn.commit()

            cur.execute(f"SELECT * FROM demo_sessions WHERE session_id = {p}", [session_id])
            new_sess = as_dict(cur.fetchone())

        # Generate initial 0-hour reading for immediate display
        DemoSimulationEngine.catch_up_simulation(node_id=node_id)
        return new_sess

    @staticmethod
    def update_session_time_scale(node_id: str = "BEHIVE-001", time_scale: float = DEFAULT_DEMO_TIME_SCALE) -> dict:
        sess = DemoSimulationEngine.get_or_create_active_session(node_id=node_id, time_scale=time_scale)
        p = single_p()
        with get_db() as (conn, cur):
            cur.execute(
                f"UPDATE demo_sessions SET time_scale = {p} WHERE session_id = {p}",
                (time_scale, sess["session_id"])
            )
            conn.commit()
            cur.execute(f"SELECT * FROM demo_sessions WHERE session_id = {p}", [sess["session_id"]])
            return as_dict(cur.fetchone())

    @staticmethod
    def calculate_simulated_state(session: dict, target_time: Optional[datetime] = None) -> dict:
        if target_time is None:
            target_time = datetime.utcnow()

        started_at_raw = session["started_at"]
        if isinstance(started_at_raw, str):
            try:
                started_at = datetime.fromisoformat(started_at_raw.replace("Z", "+00:00"))
            except ValueError:
                started_at = datetime.strptime(started_at_raw[:19], "%Y-%m-%d %H:%M:%S")
        else:
            started_at = started_at_raw

        time_scale = float(session.get("time_scale", DEFAULT_DEMO_TIME_SCALE))
        elapsed_real_seconds = max(0.0, (target_time - started_at).total_seconds())
        elapsed_sim_seconds = elapsed_real_seconds * time_scale
        elapsed_sim_hours = elapsed_sim_seconds / 3600.0

        # Determine Phase & Values
        if elapsed_sim_hours < NORMAL_PHASE_DURATION_HOURS:
            phase = "phase1_healthy"
            progress = elapsed_sim_hours / NORMAL_PHASE_DURATION_HOURS
            
            # Phase 1: Healthy smooth fluctuations around 34.8C - 35.3C
            sin_var = 0.35 * math.sin(2 * math.pi * elapsed_sim_hours / 6.0)
            cos_var = 0.15 * math.cos(elapsed_sim_hours * 2.1)
            brood_temp = round(35.0 + sin_var + cos_var, 1)

            humidity = round(63.0 - 4.0 * math.sin(elapsed_sim_hours / 3.0), 1)
            ambient_temp = round(24.0 + 5.0 * math.sin(elapsed_sim_hours / 4.0), 1)
            ai_score = round(0.08 + 0.05 * math.sin(elapsed_sim_hours * 1.5) + 0.03 * math.cos(elapsed_sim_hours), 2)
            ai_score = max(0.05, min(0.24, ai_score))
            pressure = round(1012.8 + 1.2 * math.cos(elapsed_sim_hours / 3.0), 1)
            gas_resistance = round(42.5 + 1.8 * math.sin(elapsed_sim_hours / 5.0), 1)
        else:
            ramp_elapsed_hours = elapsed_sim_hours - NORMAL_PHASE_DURATION_HOURS
            ramp_duration_hours = TEMPERATURE_RAMP_DURATION_MINUTES / 60.0 # 1.0 hour
            ramp_progress = min(1.0, ramp_elapsed_hours / ramp_duration_hours)

            if ramp_progress < 1.0:
                phase = "phase2_ramp"
            else:
                phase = "phase2_emergency"

            # Phase 2 Ramp: 35.0C -> 42.0C over 1 simulated hour
            base_temp = 35.0
            target_temp = 42.0
            noise = 0.12 * math.sin(ramp_elapsed_hours * 18.0)
            raw_temp = base_temp + ramp_progress * (target_temp - base_temp) + noise
            brood_temp = round(min(42.3, max(34.8, raw_temp)), 1)

            humidity = round(max(45.0, 63.0 - ramp_progress * 16.0 + 1.0 * math.cos(ramp_elapsed_hours * 10)), 1)
            ambient_temp = round(28.0 + ramp_progress * 6.0, 1)

            raw_ai = 0.15 + ramp_progress * 0.82 + 0.02 * math.sin(ramp_elapsed_hours * 20)
            ai_score = round(min(1.0, max(0.12, raw_ai)), 2)

            pressure = round(1012.8 - ramp_progress * 3.5, 1)
            gas_resistance = round(max(20.0, 42.5 - ramp_progress * 18.0), 1)

        # Status & Interpretation Range Mapping (Spec section 6)
        if brood_temp >= 40.0:
            status = "EMERGENCY" if brood_temp >= 40.5 else "CRITICAL"
        elif brood_temp >= 38.0:
            status = "CRITICAL"
        elif brood_temp > 37.0:
            status = "HEAT WARNING"
        elif brood_temp >= 34.0 and brood_temp <= 36.0:
            status = "HEALTHY"
        elif brood_temp >= 32.0 and brood_temp < 34.0:
            status = "MONITOR"
        elif brood_temp >= 30.0 and brood_temp < 32.0:
            status = "WARNING"
        elif brood_temp < 30.0:
            status = "CRITICAL"
        else:
            status = "HEALTHY"

        return {
            "session_id": session["session_id"],
            "node_id": session["node_id"],
            "elapsed_real_seconds": elapsed_real_seconds,
            "elapsed_sim_seconds": elapsed_sim_seconds,
            "elapsed_sim_hours": round(elapsed_sim_hours, 2),
            "simulated_timestamp": target_time,
            "display_time": target_time.strftime("%b %d, %H:%M"),
            "phase": phase,
            "brood_temp": brood_temp,
            "humidity": humidity,
            "ambient_temp": ambient_temp,
            "ai_score": ai_score,
            "pressure": pressure,
            "gas_resistance": gas_resistance,
            "status": status,
            "battery_pct": 87,
            "signal_dbm": -82,
            "snr_db": 9.2
        }

    @staticmethod
    def catch_up_simulation(node_id: str = "BEHIVE-001") -> dict:
        """
        Calculates and records all telemetry steps up to current server time for the active session.
        Evaluates single-fire alert thresholds.
        """
        sess = DemoSimulationEngine.get_or_create_active_session(node_id=node_id)
        session_id = sess["session_id"]
        started_at_raw = sess["started_at"]

        if isinstance(started_at_raw, str):
            try:
                started_at = datetime.fromisoformat(started_at_raw.replace("Z", "+00:00"))
            except ValueError:
                started_at = datetime.strptime(started_at_raw[:19], "%Y-%m-%d %H:%M:%S")
        else:
            started_at = started_at_raw

        time_scale = float(sess.get("time_scale", DEFAULT_DEMO_TIME_SCALE))
        now = datetime.utcnow()
        elapsed_real_sec = max(0.0, (now - started_at).total_seconds())
        elapsed_sim_min = (elapsed_real_sec * time_scale) / 60.0

        p = single_p()
        with get_db() as (conn, cur):
            # Check how many readings exist for this session
            cur.execute(f"SELECT COUNT(*) FROM telemetry_hourly WHERE session_id = {p}", [session_id])
            existing_count = first_value(cur.fetchone()) or 0

            # Step interval in simulated minutes
            step_sim_min = SIMULATED_STEP_MINUTES
            target_total_steps = max(1, int(elapsed_sim_min // step_sim_min) + 1)

            # Limit catchup steps to prevent huge query bloat
            steps_to_generate = min(150, target_total_steps - existing_count)

            if steps_to_generate > 0:
                new_readings = []
                for i in range(existing_count, existing_count + steps_to_generate):
                    sim_mins_offset = i * step_sim_min
                    real_sec_offset = (sim_mins_offset * 60.0) / time_scale
                    step_time = started_at + timedelta(seconds=real_sec_offset)

                    st = DemoSimulationEngine.calculate_simulated_state(sess, target_time=step_time)
                    ts_val = step_time if USE_POSTGRES else step_time.strftime("%Y-%m-%d %H:%M:%S")

                    new_readings.append((
                        session_id, node_id, ts_val, st["display_time"],
                        st["brood_temp"], st["humidity"], st["ambient_temp"],
                        st["ai_score"], st["pressure"], st["gas_resistance"],
                        st["status"], "demo"
                    ))

                insert_sql = "INSERT" if USE_POSTGRES else "INSERT OR IGNORE"
                if USE_POSTGRES:
                    import psycopg2.extras
                    psycopg2.extras.execute_batch(
                        cur,
                        f"INSERT INTO telemetry_hourly "
                        f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
                        f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
                        f"VALUES ({placeholders(12)})",
                        new_readings, page_size=200
                    )
                else:
                    cur.executemany(
                        f"INSERT INTO telemetry_hourly "
                        f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
                        f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
                        f"VALUES ({placeholders(12)})",
                        new_readings
                    )
                conn.commit()

            # Get current instantaneous state
            current_state = DemoSimulationEngine.calculate_simulated_state(sess, target_time=now)
            
            # Update Node record in database
            insert_node = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            conflict_node = "ON CONFLICT (node_id) DO UPDATE SET brood_temp = EXCLUDED.brood_temp, ai_score = EXCLUDED.ai_score, overall_status = EXCLUDED.overall_status, last_updated = EXCLUDED.last_updated" if USE_POSTGRES else ""
            now_ts = now if USE_POSTGRES else now.strftime("%Y-%m-%d %H:%M:%S")
            cur.execute(
                f"{insert_node} INTO nodes "
                f"(node_id, name, overall_status, brood_temp, ai_score, battery_pct, battery_mv, signal_dbm, snr_db, last_updated, connection_status) "
                f"VALUES ({placeholders(11)}) {conflict_node}",
                (node_id, "Main Hive", current_state["status"], current_state["brood_temp"],
                 current_state["ai_score"], 87, 3910, -82, 9.2, now_ts, "Connected via LoRa Gateway (Demo)")
            )

            # Evaluate Alerts
            alerts_fired_raw = sess.get("alerts_fired", "[]")
            try:
                alerts_fired = set(json.loads(alerts_fired_raw) if isinstance(alerts_fired_raw, str) else alerts_fired_raw)
            except Exception:
                alerts_fired = set()

            new_alerts = []
            sim_hrs = current_state["elapsed_sim_hours"]
            temp = current_state["brood_temp"]

            # 1. Early Temperature Anomaly (> 37.0C)
            if temp > 37.0 and "early_anomaly" not in alerts_fired:
                alerts_fired.add("early_anomaly")
                new_alerts.append((
                    f"evt-{session_id[:6]}-1", session_id, node_id, "Warning",
                    "Early Temperature Anomaly",
                    f"{temp}°C • AI Score {current_state['ai_score']} • Unusual temperature rise detected above normal baseline",
                    now_ts, 0, "", "demo"
                ))

            # 2. Heat Stress Warning (>= 38.0C)
            if temp >= 38.0 and "heat_warning" not in alerts_fired:
                alerts_fired.add("heat_warning")
                new_alerts.append((
                    f"evt-{session_id[:6]}-2", session_id, node_id, "Warning",
                    "Heat Stress Warning",
                    f"{temp}°C • AI Score {current_state['ai_score']} • Hive temperature has entered heat stress range",
                    now_ts, 0, "", "demo"
                ))

            # 3. Critical Overheating (>= 40.0C)
            if temp >= 40.0 and "critical_overheating" not in alerts_fired:
                alerts_fired.add("critical_overheating")
                new_alerts.append((
                    f"evt-{session_id[:6]}-3", session_id, node_id, "Critical",
                    "Critical Overheating",
                    f"{temp}°C • AI Score {current_state['ai_score']} • Severe hive overheating detected",
                    now_ts, 0, "", "demo"
                ))

            # 4. Pre-Emergency Warning (15 sim mins before 60-min ramp completes; sim_hrs >= 20.75)
            if sim_hrs >= (NORMAL_PHASE_DURATION_HOURS + (PRE_EMERGENCY_WARNING_MINUTES / 60.0)) and "pre_emergency" not in alerts_fired:
                alerts_fired.add("pre_emergency")
                new_alerts.append((
                    f"evt-{session_id[:6]}-4", session_id, node_id, "Critical",
                    "HIVE CRITICAL: Rapid Temperature Rise",
                    f"{temp}°C • AI Score {current_state['ai_score']} • Emergency thermal stress imminent! 15 minutes lead time warning.",
                    now_ts, 0, "", "demo"
                ))

            # 5. Emergency State (42.0C or 21 sim hrs)
            if (temp >= 41.8 or sim_hrs >= (NORMAL_PHASE_DURATION_HOURS + (TEMPERATURE_RAMP_DURATION_MINUTES / 60.0))) and "emergency" not in alerts_fired:
                alerts_fired.add("emergency")
                new_alerts.append((
                    f"evt-{session_id[:6]}-5", session_id, node_id, "Emergency",
                    "🚨 HIVE EMERGENCY: Severe Overheating",
                    f"{temp}°C • AI Score {current_state['ai_score']} • Severe overheating! Immediate beekeeper intervention required.",
                    now_ts, 0, "", "demo"
                ))

            if new_alerts:
                insert_alert = "INSERT" if USE_POSTGRES else "INSERT OR IGNORE"
                cur.executemany(
                    f"{insert_alert} INTO alerts "
                    f"(id, session_id, node_id, severity, title, detail, timestamp_utc, is_acknowledged, operator_note, source) "
                    f"VALUES ({placeholders(10)})",
                    new_alerts
                )
                cur.execute(
                    f"UPDATE demo_sessions SET phase = {p}, alerts_fired = {p} WHERE session_id = {p}",
                    (current_state["phase"], json.dumps(list(alerts_fired)), session_id)
                )
                conn.commit()

        current_state["alerts_fired"] = list(alerts_fired)
        return current_state
