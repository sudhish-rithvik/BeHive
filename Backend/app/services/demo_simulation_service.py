import json
import math
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from .database import (
    get_db, single_p, placeholders, as_dict, first_value,
    USE_POSTGRES, now_expr, enforce_node_retention
)

DEFAULT_SPEED_MULTIPLIER = 1.0
DEFAULT_HEAT_DURATION_SECONDS = 7200.0  # 2 hours
DEFAULT_TARGET_TEMP = 42.0

def parse_iso_or_sql_time(ts_val) -> datetime:
    if isinstance(ts_val, datetime):
        if ts_val.tzinfo is not None:
            return ts_val.astimezone(timezone.utc).replace(tzinfo=None)
        return ts_val
    if not ts_val:
        return datetime.utcnow()
    try:
        dt = datetime.fromisoformat(str(ts_val).replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except ValueError:
        return datetime.strptime(str(ts_val)[:19], "%Y-%m-%d %H:%M:%S")

def format_db_time(dt: datetime):
    return dt if USE_POSTGRES else dt.strftime("%Y-%m-%d %H:%M:%S")


class DemoSimulationEngine:
    """
    Server-Driven BeHive Live Simulation Engine for IEEE Demo.
    Controls deterministic normal baseline, smooth heating ramps,
    speed scaling (1x, 60x, 120x), single-fire alert transitions,
    and rolling retention.
    """

    @staticmethod
    def get_active_session(node_id: str = "BEHIVE-001") -> Optional[dict]:
        p = single_p()
        with get_db() as (conn, cur):
            cur.execute(
                f"SELECT * FROM demo_sessions WHERE node_id = {p} AND status = 'active' "
                f"ORDER BY started_at DESC LIMIT 1",
                [node_id]
            )
            sess = cur.fetchone()
            if sess:
                return as_dict(sess)
        return None

    @staticmethod
    def get_or_create_active_session(node_id: str = "BEHIVE-001") -> dict:
        p = single_p()
        with get_db() as (conn, cur):
            cur.execute(
                f"SELECT * FROM demo_sessions WHERE node_id = {p} AND status = 'active' "
                f"ORDER BY started_at DESC LIMIT 1",
                [node_id]
            )
            sess = cur.fetchone()
            if sess:
                return as_dict(sess)

        # If none exists, initialize fresh session
        return DemoSimulationEngine.reset_demo_session(node_id=node_id, speed_multiplier=1.0)

    @staticmethod
    def reset_demo_session(node_id: str = "BEHIVE-001", speed_multiplier: float = 1.0) -> dict:
        """
        Creates a new demo session for node_id:
        1. Deletes previous demo telemetry, alerts, and runtime state for node_id only.
        2. Seeds exactly 24 hourly normal readings (T-23 to T) with 0 alerts.
        3. Initializes scenario mode to 'normal'.
        """
        p = single_p()
        now = datetime.utcnow()
        now_hour = now.replace(minute=0, second=0, microsecond=0)
        session_id = f"dsess_{secrets.token_hex(8)}"
        now_str = format_db_time(now)
        hour_str = format_db_time(now_hour)

        with get_db() as (conn, cur):
            # Archive previous sessions for this node
            cur.execute(
                f"UPDATE demo_sessions SET status = 'archived' WHERE node_id = {p}",
                [node_id]
            )

            # Purge previous demo data strictly for this node
            cur.execute(f"DELETE FROM telemetry_hourly WHERE node_id = {p} AND source = 'demo'", [node_id])
            cur.execute(f"DELETE FROM alerts WHERE node_id = {p} AND source = 'demo'", [node_id])

            insert_sess = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            cur.execute(
                f"{insert_sess} INTO demo_sessions ("
                f"session_id, node_id, started_at, scenario_mode, scenario_start_at, "
                f"duration_seconds, target_temp, speed_multiplier, start_temp, "
                f"last_sample_at, last_persisted_hourly_at, time_scale, status, phase, alerts_fired, mode"
                f") VALUES ({placeholders(16)})",
                (
                    session_id, node_id, now_str, "normal", now_str,
                    DEFAULT_HEAT_DURATION_SECONDS, DEFAULT_TARGET_TEMP, float(speed_multiplier), 35.0,
                    now_str, hour_str, float(speed_multiplier), "active", "normal", "[]", "demo"
                )
            )

            # Seed exactly 24 hourly telemetry records (T-23h to T)
            # All records within normal specifications:
            # Brood temp: 34.4–35.6 °C, Humidity: 62–70%, Ambient: 25–31 °C,
            # Pressure: 1009–1016 hPa, Gas: ~40–45 kΩ, AI score: 0.05–0.20, Status: Normal
            seeded_readings = []
            for i in range(24):
                ago = 23 - i
                dt = now_hour - timedelta(hours=ago)
                h = dt.hour
                d = dt.day

                brood = round(35.0 + 0.38 * math.sin(2 * math.pi * (h - 6) / 24) + 0.12 * math.cos(h * 0.7), 1)
                brood = max(34.4, min(35.6, brood))

                humid = round(66.0 - 3.2 * math.sin(2 * math.pi * (h - 6) / 24) + 0.8 * math.cos(h * 1.1), 1)
                humid = max(62.0, min(70.0, humid))

                ambient = round(28.0 + 2.8 * math.sin(2 * math.pi * (h - 8) / 24), 1)
                ambient = max(25.0, min(31.0, ambient))

                press = round(1012.5 + 2.2 * math.sin(2 * math.pi * (h + d) / 24), 1)
                press = max(1009.0, min(1016.0, press))

                gas = round(42.0 + 1.5 * math.sin(2 * math.pi * h / 24), 1)

                score = round(0.10 + 0.04 * math.sin(h * 1.5) + 0.02 * math.cos(h), 2)
                score = max(0.05, min(0.20, score))

                ts_val = format_db_time(dt)
                display_time = dt.strftime("%b %d, %H:00")

                seeded_readings.append((
                    session_id, node_id, ts_val, display_time,
                    brood, humid, ambient, score, press, gas, "Normal", "demo"
                ))

            insert_telemetry = (
                f"INSERT INTO telemetry_hourly "
                f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
                f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
                f"VALUES ({placeholders(12)})"
            )

            if USE_POSTGRES:
                import psycopg2.extras
                psycopg2.extras.execute_batch(cur, insert_telemetry, seeded_readings, page_size=200)
            else:
                cur.executemany(insert_telemetry, seeded_readings)

            # Update nodes table with current normal reading
            last_record = seeded_readings[-1]
            insert_node = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            conflict_node = (
                "ON CONFLICT (node_id) DO UPDATE SET "
                "overall_status = EXCLUDED.overall_status, brood_temp = EXCLUDED.brood_temp, "
                "ai_score = EXCLUDED.ai_score, last_updated = EXCLUDED.last_updated"
                if USE_POSTGRES else ""
            )
            cur.execute(
                f"{insert_node} INTO nodes "
                f"(node_id, name, overall_status, brood_temp, ai_score, battery_pct, battery_mv, "
                f"signal_dbm, snr_db, last_updated, connection_status) "
                f"VALUES ({placeholders(11)}) {conflict_node}",
                (
                    node_id, "Main Hive", "Normal", last_record[4], last_record[7],
                    87, 3910, -82, 9.2, now_str, "Connected via LoRa Gateway (Demo)"
                )
            )

            conn.commit()

            cur.execute(f"SELECT * FROM demo_sessions WHERE session_id = {p}", [session_id])
            session = as_dict(cur.fetchone())

        enforce_node_retention(node_id, max_records=720)
        return session

    @staticmethod
    def delete_node_data(node_id: str):
        """
        Purges all demo sessions, telemetry, alerts, and node entry for node_id.
        """
        p = single_p()
        with get_db() as (conn, cur):
            cur.execute(f"DELETE FROM demo_sessions WHERE node_id = {p}", [node_id])
            cur.execute(f"DELETE FROM telemetry_hourly WHERE node_id = {p} AND source = 'demo'", [node_id])
            cur.execute(f"DELETE FROM alerts WHERE node_id = {p} AND source = 'demo'", [node_id])
            cur.execute(f"DELETE FROM nodes WHERE node_id = {p}", [node_id])
            conn.commit()

    @staticmethod
    def set_scenario(
        node_id: str = "BEHIVE-001",
        mode: str = "normal",
        duration_seconds: float = DEFAULT_HEAT_DURATION_SECONDS,
        target_temp: float = DEFAULT_TARGET_TEMP,
        speed_multiplier: float = 1.0
    ) -> dict:
        sess = DemoSimulationEngine.get_or_create_active_session(node_id)
        current_state = DemoSimulationEngine.calculate_simulated_state(sess)
        current_temp = current_state["brood_temp"]

        now = datetime.utcnow()
        now_str = format_db_time(now)
        p = single_p()

        with get_db() as (conn, cur):
            cur.execute(
                f"UPDATE demo_sessions SET "
                f"scenario_mode = {p}, scenario_start_at = {p}, duration_seconds = {p}, "
                f"target_temp = {p}, speed_multiplier = {p}, start_temp = {p}, "
                f"time_scale = {p}, alerts_fired = '[]', phase = {p} "
                f"WHERE session_id = {p}",
                (
                    mode, now_str, float(duration_seconds), float(target_temp),
                    float(speed_multiplier), float(current_temp), float(speed_multiplier),
                    mode, sess["session_id"]
                )
            )
            conn.commit()
            cur.execute(f"SELECT * FROM demo_sessions WHERE session_id = {p}", [sess["session_id"]])
            updated_sess = as_dict(cur.fetchone())

        return updated_sess

    @staticmethod
    def trigger_critical(node_id: str = "BEHIVE-001") -> dict:
        """
        CRITICAL WARNING TRIGGER (No screen flash):
        1. Overwrites ALL past telemetry for this session with a heat escalation ramp
           (Normal → Warning → Critical), so history immediately shows the escalation.
        2. Sets current state to Critical warning phase (38.8°C, ai_score=0.78, status=Critical).
        3. Fires Warning + Critical alerts.
        4. Does NOT trigger red flash overlay (alert_flash=False).
        """
        sess = DemoSimulationEngine.get_or_create_active_session(node_id)
        session_id = sess["session_id"]
        target_temp = float(sess.get("target_temp") or DEFAULT_TARGET_TEMP)
        duration = float(sess.get("duration_seconds") or DEFAULT_HEAT_DURATION_SECONDS)
        speed = max(0.001, float(sess.get("speed_multiplier") or 1.0))

        now = datetime.utcnow()
        now_str = format_db_time(now)
        now_hour = now.replace(minute=0, second=0, microsecond=0)

        crit_lead_sec = min(900.0, duration * 0.15)
        target_sim_elapsed = max(0.0, duration - crit_lead_sec)
        real_seconds_ago = target_sim_elapsed / speed
        artificial_start = now - timedelta(seconds=real_seconds_ago)
        start_str = format_db_time(artificial_start)

        p = single_p()

        rewritten_readings = []
        for i in range(24):
            progress = i / 23.0
            dt = now_hour - timedelta(hours=23 - i)
            h = dt.hour

            if progress < 0.55:
                base = 35.0 + 0.38 * math.sin(2 * math.pi * (h - 6) / 24)
                brood = round(base + progress * 1.5, 1)
                brood = max(34.4, min(35.9, brood))
                ai = round(0.10 + progress * 0.15, 2)
                status = "Normal"
            elif progress < 0.75:
                frac = (progress - 0.55) / 0.20
                brood = round(36.0 + frac * 1.8, 1)
                ai = round(0.38 + frac * 0.22, 2)
                status = "Warning"
            else:
                frac = (progress - 0.75) / 0.25
                brood = round(37.8 + frac * 1.0, 1)
                ai = round(0.62 + frac * 0.23, 2)
                status = "Critical"

            humid = round(66.0 - 3.2 * math.sin(2 * math.pi * (h - 6) / 24) + progress * 4.0, 1)
            humid = max(58.0, min(78.0, humid))
            ambient = round(28.0 + 2.8 * math.sin(2 * math.pi * (h - 8) / 24) + progress * 3.5, 1)
            press = round(1012.5 + 2.2 * math.sin(2 * math.pi * (h) / 24), 1)
            gas = round(42.0 + 1.5 * math.sin(2 * math.pi * h / 24) - progress * 8.0, 1)

            ts_val = format_db_time(dt)
            display_time = dt.strftime("%b %d, %H:00")
            rewritten_readings.append((
                session_id, node_id, ts_val, display_time,
                brood, humid, ambient, round(ai, 2), press, gas, status, "demo"
            ))

        critical_temp = 38.8
        critical_ai = round(rewritten_readings[-1][7], 2)

        with get_db() as (conn, cur):
            cur.execute(
                f"UPDATE demo_sessions SET "
                f"scenario_mode = 'heat', scenario_start_at = {p}, "
                f"duration_seconds = {p}, target_temp = {p}, phase = 'critical', "
                f"alerts_fired = {p}, last_sample_at = {p} "
                f"WHERE session_id = {p}",
                (start_str, duration, target_temp,
                 json.dumps(["warning_threshold", "critical_threshold"]),
                 now_str, session_id)
            )

            cur.execute(
                f"DELETE FROM telemetry_hourly WHERE session_id = {p} AND source = 'demo'",
                [session_id]
            )

            insert_sql = (
                f"INSERT INTO telemetry_hourly "
                f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
                f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
                f"VALUES ({placeholders(12)})"
            )
            if USE_POSTGRES:
                import psycopg2.extras
                psycopg2.extras.execute_batch(cur, insert_sql, rewritten_readings, page_size=200)
            else:
                cur.executemany(insert_sql, rewritten_readings)

            cur.execute(
                f"UPDATE demo_sessions SET last_persisted_hourly_at = {p} WHERE session_id = {p}",
                (format_db_time(now_hour), session_id)
            )

            warn_id = f"evt-{session_id[:6]}-warn"
            crit_id = f"evt-{session_id[:6]}-crit"
            cur.execute(
                f"DELETE FROM alerts WHERE id IN ({p}, {p})",
                (warn_id, crit_id)
            )
            if USE_POSTGRES:
                insert_alert = f"INSERT INTO alerts (id, session_id, node_id, severity, title, detail, timestamp_utc, is_acknowledged, operator_note, source) VALUES ({placeholders(10)}) ON CONFLICT (id) DO NOTHING"
            else:
                insert_alert = f"INSERT OR IGNORE INTO alerts (id, session_id, node_id, severity, title, detail, timestamp_utc, is_acknowledged, operator_note, source) VALUES ({placeholders(10)})"
            cur.executemany(
                insert_alert,
                [
                    (
                        warn_id, session_id, node_id, "Warning",
                        "Heat Stress Warning",
                        f"37.2°C • AI Score 0.52 • Hive temperature entered warning range. Inspect hive ventilation.",
                        format_db_time(now - timedelta(minutes=30)), 0, "", "demo"
                    ),
                    (
                        crit_id, session_id, node_id, "Critical",
                        "CRITICAL: Hive Overheating — Immediate Action Required",
                        f"{critical_temp}°C • AI Score {critical_ai} • Brood temperature is in critical range. Inspect ventilation immediately.",
                        now_str, 0, "", "demo"
                    )
                ]
            )

            insert_node = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            conflict_node = (
                "ON CONFLICT (node_id) DO UPDATE SET "
                "overall_status = EXCLUDED.overall_status, brood_temp = EXCLUDED.brood_temp, "
                "ai_score = EXCLUDED.ai_score, last_updated = EXCLUDED.last_updated"
                if USE_POSTGRES else ""
            )
            cur.execute(
                f"{insert_node} INTO nodes "
                f"(node_id, name, overall_status, brood_temp, ai_score, battery_pct, battery_mv, "
                f"signal_dbm, snr_db, last_updated, connection_status) "
                f"VALUES ({placeholders(11)}) {conflict_node}",
                (
                    node_id, "Main Hive", "Critical", critical_temp, critical_ai,
                    87, 3910, -82, 9.2, now_str, "Connected via LoRa Gateway (Demo)"
                )
            )

            conn.commit()
            cur.execute(f"SELECT * FROM demo_sessions WHERE session_id = {p}", [session_id])
            updated_sess = as_dict(cur.fetchone())

        updated_sess["alert_flash"] = False
        return updated_sess

    @staticmethod
    def trigger_red_alert(node_id: str = "BEHIVE-001") -> dict:
        """
        RED ALERT TRIGGER (Flashes screen red):
        1. Overwrites ALL past telemetry for this session with a severe heat spike
           leading directly into Emergency levels (>40.5°C).
        2. Sets current state to Emergency phase (40.8°C, ai_score=0.96, status=Emergency).
        3. Fires Warning, Critical, and Emergency alerts immediately.
        4. Flags alert_flash=True to trigger the pulsating red screen flash in the app.
        """
        sess = DemoSimulationEngine.get_or_create_active_session(node_id)
        session_id = sess["session_id"]
        target_temp = 42.0
        duration = float(sess.get("duration_seconds") or DEFAULT_HEAT_DURATION_SECONDS)
        speed = max(0.001, float(sess.get("speed_multiplier") or 1.0))

        now = datetime.utcnow()
        now_str = format_db_time(now)
        now_hour = now.replace(minute=0, second=0, microsecond=0)

        # Back-date so elapsed time is at 100% (target reached)
        real_seconds_ago = duration / speed
        artificial_start = now - timedelta(seconds=real_seconds_ago)
        start_str = format_db_time(artificial_start)

        p = single_p()

        rewritten_readings = []
        for i in range(24):
            progress = i / 23.0
            dt = now_hour - timedelta(hours=23 - i)
            h = dt.hour

            if progress < 0.45:
                base = 35.0 + 0.38 * math.sin(2 * math.pi * (h - 6) / 24)
                brood = round(base + progress * 1.5, 1)
                ai = round(0.10 + progress * 0.15, 2)
                status = "Normal"
            elif progress < 0.70:
                frac = (progress - 0.45) / 0.25
                brood = round(36.0 + frac * 2.0, 1)
                ai = round(0.38 + frac * 0.25, 2)
                status = "Warning"
            elif progress < 0.90:
                frac = (progress - 0.70) / 0.20
                brood = round(38.0 + frac * 2.0, 1)
                ai = round(0.65 + frac * 0.22, 2)
                status = "Critical"
            else:
                frac = (progress - 0.90) / 0.10
                brood = round(40.0 + frac * 0.8, 1)
                ai = round(0.88 + frac * 0.10, 2)
                status = "Emergency"

            humid = round(max(50.0, 65.0 - progress * 14.0), 1)
            ambient = round(28.0 + progress * 7.0, 1)
            press = round(1011.0 - progress * 4.0, 1)
            gas = round(max(20.0, 42.0 - progress * 18.0), 1)

            ts_val = format_db_time(dt)
            display_time = dt.strftime("%b %d, %H:00")
            rewritten_readings.append((
                session_id, node_id, ts_val, display_time,
                brood, humid, ambient, round(ai, 2), press, gas, status, "demo"
            ))

        emergency_temp = 40.8
        emergency_ai = 0.96

        with get_db() as (conn, cur):
            cur.execute(
                f"UPDATE demo_sessions SET "
                f"scenario_mode = 'heat', scenario_start_at = {p}, "
                f"duration_seconds = {p}, target_temp = {p}, phase = 'emergency', "
                f"alerts_fired = {p}, last_sample_at = {p} "
                f"WHERE session_id = {p}",
                (start_str, duration, target_temp,
                 json.dumps(["warning_threshold", "critical_threshold", "emergency_threshold"]),
                 now_str, session_id)
            )

            cur.execute(
                f"DELETE FROM telemetry_hourly WHERE session_id = {p} AND source = 'demo'",
                [session_id]
            )

            insert_sql = (
                f"INSERT INTO telemetry_hourly "
                f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
                f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
                f"VALUES ({placeholders(12)})"
            )
            if USE_POSTGRES:
                import psycopg2.extras
                psycopg2.extras.execute_batch(cur, insert_sql, rewritten_readings, page_size=200)
            else:
                cur.executemany(insert_sql, rewritten_readings)

            cur.execute(
                f"UPDATE demo_sessions SET last_persisted_hourly_at = {p} WHERE session_id = {p}",
                (format_db_time(now_hour), session_id)
            )

            warn_id = f"evt-{session_id[:6]}-warn"
            crit_id = f"evt-{session_id[:6]}-crit"
            emerg_id = f"evt-{session_id[:6]}-emerg"
            cur.execute(
                f"DELETE FROM alerts WHERE id IN ({p}, {p}, {p})",
                (warn_id, crit_id, emerg_id)
            )
            if USE_POSTGRES:
                insert_alert = f"INSERT INTO alerts (id, session_id, node_id, severity, title, detail, timestamp_utc, is_acknowledged, operator_note, source) VALUES ({placeholders(10)}) ON CONFLICT (id) DO NOTHING"
            else:
                insert_alert = f"INSERT OR IGNORE INTO alerts (id, session_id, node_id, severity, title, detail, timestamp_utc, is_acknowledged, operator_note, source) VALUES ({placeholders(10)})"
            cur.executemany(
                insert_alert,
                [
                    (
                        warn_id, session_id, node_id, "Warning",
                        "Heat Stress Warning",
                        f"37.2°C • AI Score 0.52 • Hive temperature entered warning range. Inspect hive ventilation.",
                        format_db_time(now - timedelta(hours=1)), 0, "", "demo"
                    ),
                    (
                        crit_id, session_id, node_id, "Critical",
                        "Critical Hive Temperature",
                        f"38.8°C • AI Score 0.78 • Hive temperature reached critical range.",
                        format_db_time(now - timedelta(minutes=20)), 0, "", "demo"
                    ),
                    (
                        emerg_id, session_id, node_id, "Emergency",
                        "🚨 EMERGENCY: Hive Overheating — Immediate Inspection Required",
                        f"{emergency_temp}°C • AI Score {emergency_ai} • Brood temperature exceeded 40°C. Imminent colony collapse danger.",
                        now_str, 0, "", "demo"
                    )
                ]
            )

            insert_node = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            conflict_node = (
                "ON CONFLICT (node_id) DO UPDATE SET "
                "overall_status = EXCLUDED.overall_status, brood_temp = EXCLUDED.brood_temp, "
                "ai_score = EXCLUDED.ai_score, last_updated = EXCLUDED.last_updated"
                if USE_POSTGRES else ""
            )
            cur.execute(
                f"{insert_node} INTO nodes "
                f"(node_id, name, overall_status, brood_temp, ai_score, battery_pct, battery_mv, "
                f"signal_dbm, snr_db, last_updated, connection_status) "
                f"VALUES ({placeholders(11)}) {conflict_node}",
                (
                    node_id, "Main Hive", "Emergency", emergency_temp, emergency_ai,
                    87, 3910, -82, 9.2, now_str, "Connected via LoRa Gateway (Demo)"
                )
            )

            conn.commit()
            cur.execute(f"SELECT * FROM demo_sessions WHERE session_id = {p}", [session_id])
            updated_sess = as_dict(cur.fetchone())

        updated_sess["alert_flash"] = True
        return updated_sess


    @staticmethod
    def calculate_simulated_state(session: dict, target_time: Optional[datetime] = None) -> dict:
        if target_time is None:
            target_time = datetime.utcnow()

        start_time = parse_iso_or_sql_time(session.get("scenario_start_at") or session.get("started_at"))
        speed = float(session.get("speed_multiplier") or session.get("time_scale") or 1.0)
        scenario_mode = session.get("scenario_mode") or "normal"
        duration_sec = float(session.get("duration_seconds") or DEFAULT_HEAT_DURATION_SECONDS)
        target_temp = float(session.get("target_temp") or DEFAULT_TARGET_TEMP)
        start_temp = float(session.get("start_temp") or 35.0)

        elapsed_real_seconds = max(0.0, (target_time - start_time).total_seconds())
        elapsed_sim_seconds = elapsed_real_seconds * speed
        elapsed_sim_hours = elapsed_sim_seconds / 3600.0
        simulated_time = start_time + timedelta(seconds=elapsed_sim_seconds)

        h = simulated_time.hour

        if scenario_mode == "heat":
            # 15 minutes before completion marks the critical pre-alert milestone
            crit_lead_sec = min(900.0, duration_sec * 0.25)
            crit_time = max(1.0, duration_sec - crit_lead_sec)
            crit_prealert_temp = 38.8

            if elapsed_sim_seconds <= crit_time:
                # Phase 1: Smooth rise from start_temp (~35.0°C) to 38.8°C (Critical range)
                phase1_prog = elapsed_sim_seconds / crit_time
                raw_temp = start_temp + phase1_prog * (crit_prealert_temp - start_temp)
            else:
                # Phase 2: Final 15 minutes rising from 38.8°C to target_temp (42.0°C)
                phase2_prog = min(1.0, (elapsed_sim_seconds - crit_time) / max(1.0, (duration_sec - crit_time)))
                raw_temp = crit_prealert_temp + phase2_prog * (target_temp - crit_prealert_temp)

            progress = min(1.0, max(0.0, elapsed_sim_seconds / duration_sec))
            # Subtle smooth oscillation
            noise = 0.08 * math.sin(elapsed_sim_seconds / 180.0)
            brood_temp = round(min(target_temp + 0.5, max(34.0, raw_temp + noise)), 1)

            # Plausible humidity decline from ~68% toward 55–60%
            humidity = round(max(52.0, min(70.0, 68.0 - progress * 12.0 + 0.5 * math.cos(elapsed_sim_seconds / 120.0))), 1)

            # Ambient rises moderately, secondary to brood temp
            ambient_temp = round(27.5 + progress * 6.0 + 1.2 * math.sin(2 * math.pi * (h - 8) / 24), 1)

            # Pressure and gas
            pressure = round(1013.0 - progress * 4.0 + 0.5 * math.sin(elapsed_sim_seconds / 600.0), 1)
            gas_resistance = round(max(22.0, 42.0 - progress * 16.0), 1)

            # Anomaly score: consistent monotonic trend with temperature
            # 34-36: 0.05-0.20
            # 36-38: 0.50-0.69
            # 38-40: 0.70-0.89
            # > 40: >= 0.90
            if brood_temp <= 36.0:
                ai_score = round(0.08 + (brood_temp - 34.0) * 0.05, 2)
                ai_score = max(0.05, min(0.20, ai_score))
            elif brood_temp <= 38.0:
                fraction = (brood_temp - 36.0) / 2.0
                ai_score = round(0.50 + fraction * 0.19, 2)
            elif brood_temp <= 40.0:
                fraction = (brood_temp - 38.0) / 2.0
                ai_score = round(0.70 + fraction * 0.19, 2)
            else:
                ai_score = round(min(0.99, 0.90 + (brood_temp - 40.0) * 0.04), 2)

        else:
            # Normal mode: stable homeostasis around 35.0 °C
            sin_var = 0.35 * math.sin(2 * math.pi * (h - 6) / 24)
            cos_var = 0.12 * math.cos(elapsed_sim_seconds / 7200.0)
            brood_temp = round(35.0 + sin_var + cos_var, 1)
            brood_temp = max(34.4, min(35.6, brood_temp))

            humidity = round(66.0 - 3.0 * math.sin(2 * math.pi * (h - 6) / 24), 1)
            humidity = max(62.0, min(70.0, humidity))

            ambient_temp = round(28.0 + 2.5 * math.sin(2 * math.pi * (h - 8) / 24), 1)
            ambient_temp = max(25.0, min(31.0, ambient_temp))

            pressure = round(1012.5 + 1.8 * math.sin(2 * math.pi * h / 24), 1)
            gas_resistance = round(42.0 + 1.2 * math.sin(2 * math.pi * h / 24), 1)
            ai_score = round(0.08 + 0.04 * math.sin(h * 1.5) + 0.02 * math.cos(h), 2)
            ai_score = max(0.05, min(0.20, ai_score))

        # Temperature status mapping (Section 2)
        # 34–36 °C: Normal
        # 32–34 °C: Monitor
        # 30–32 °C: Warning
        # below 30 °C: Critical
        # 36–38 °C: Warning
        # 38–40 °C: Critical
        # above 40 °C: Emergency
        if brood_temp > 40.0:
            status = "Emergency"
        elif brood_temp >= 38.0:
            status = "Critical"
        elif brood_temp > 36.0:
            status = "Warning"
        elif brood_temp >= 34.0:
            status = "Normal"
        elif brood_temp >= 32.0:
            status = "Monitor"
        elif brood_temp >= 30.0:
            status = "Warning"
        else:
            status = "Critical"

        return {
            "session_id": session.get("session_id", ""),
            "node_id": session.get("node_id", "BEHIVE-001"),
            "scenario_mode": scenario_mode,
            "speed_multiplier": speed,
            "elapsed_real_seconds": round(elapsed_real_seconds, 1),
            "elapsed_sim_seconds": round(elapsed_sim_seconds, 1),
            "elapsed_sim_hours": round(elapsed_sim_hours, 2),
            "simulated_timestamp": simulated_time.isoformat(),
            "display_time": simulated_time.strftime("%b %d, %H:%M"),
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
    def catch_up_simulation(node_id: str = "BEHIVE-001", auto_create: bool = False) -> Optional[dict]:
        """
        Advances the simulation to the current server time:
        1. Evaluates current instantaneous state.
        2. Materializes any elapsed hourly intervals into telemetry_hourly (source='demo').
        3. Updates nodes table.
        4. Evaluates single-fire alert transitions without duplicates.
        5. Maintains 720-hour rolling retention per node.
        """
        if auto_create:
            sess = DemoSimulationEngine.get_or_create_active_session(node_id=node_id)
        else:
            sess = DemoSimulationEngine.get_active_session(node_id=node_id)
            if not sess:
                return None

        now = datetime.utcnow()
        session_id = sess["session_id"]
        speed = float(sess.get("speed_multiplier") or sess.get("time_scale") or 1.0)
        p = single_p()

        # Instantaneous reading at now
        current_state = DemoSimulationEngine.calculate_simulated_state(sess, target_time=now)
        temp = current_state["brood_temp"]
        status = current_state["status"]
        ai_score = current_state["ai_score"]
        now_ts = format_db_time(now)

        # Check hourly catchup points to persist
        last_hourly_raw = sess.get("last_persisted_hourly_at")
        last_hourly = parse_iso_or_sql_time(last_hourly_raw) if last_hourly_raw else now.replace(minute=0, second=0, microsecond=0)

        # Current simulated timestamp
        start_time = parse_iso_or_sql_time(sess.get("scenario_start_at") or sess.get("started_at"))
        elapsed_real_sec = max(0.0, (now - start_time).total_seconds())
        current_sim_time = start_time + timedelta(seconds=elapsed_real_sec * speed)

        # Generate any hourly readings between last_hourly and current_sim_time
        hourly_readings_to_add = []
        next_hour = last_hourly.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)

        # Limit to 48 catchup points in one call to keep responsiveness high
        while next_hour <= current_sim_time and len(hourly_readings_to_add) < 48:
            # Find the real time that corresponds to this simulated next_hour
            sim_sec_from_start = (next_hour - start_time).total_seconds()
            real_sec_offset = sim_sec_from_start / speed if speed > 0 else 0
            step_real_time = start_time + timedelta(seconds=real_sec_offset)

            st = DemoSimulationEngine.calculate_simulated_state(sess, target_time=step_real_time)
            ts_val = format_db_time(next_hour)
            disp_time = next_hour.strftime("%b %d, %H:00")

            hourly_readings_to_add.append((
                session_id, node_id, ts_val, disp_time,
                st["brood_temp"], st["humidity"], st["ambient_temp"],
                st["ai_score"], st["pressure"], st["gas_resistance"],
                st["status"], "demo"
            ))
            next_hour += timedelta(hours=1)

        with get_db() as (conn, cur):
            # Insert any missing hourly persisted records
            if hourly_readings_to_add:
                insert_sql = (
                    f"INSERT INTO telemetry_hourly "
                    f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
                    f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
                    f"VALUES ({placeholders(12)})"
                )
                if USE_POSTGRES:
                    import psycopg2.extras
                    psycopg2.extras.execute_batch(cur, insert_sql, hourly_readings_to_add, page_size=200)
                else:
                    cur.executemany(insert_sql, hourly_readings_to_add)

                last_persisted = format_db_time(next_hour - timedelta(hours=1))
                cur.execute(
                    f"UPDATE demo_sessions SET last_persisted_hourly_at = {p} WHERE session_id = {p}",
                    (last_persisted, session_id)
                )

            # Update nodes table with latest instantaneous sensor sample
            insert_node = "INSERT" if USE_POSTGRES else "INSERT OR REPLACE"
            conflict_node = (
                "ON CONFLICT (node_id) DO UPDATE SET "
                "overall_status = EXCLUDED.overall_status, brood_temp = EXCLUDED.brood_temp, "
                "ai_score = EXCLUDED.ai_score, last_updated = EXCLUDED.last_updated"
                if USE_POSTGRES else ""
            )
            cur.execute(
                f"{insert_node} INTO nodes "
                f"(node_id, name, overall_status, brood_temp, ai_score, battery_pct, battery_mv, "
                f"signal_dbm, snr_db, last_updated, connection_status) "
                f"VALUES ({placeholders(11)}) {conflict_node}",
                (
                    node_id, "Main Hive", status, temp, ai_score,
                    87, 3910, -82, 9.2, now_ts, "Connected via LoRa Gateway (Demo)"
                )
            )

            # Single-fire threshold alert transitions (Avoid duplicate alerts for the same state transition)
            alerts_fired_raw = sess.get("alerts_fired", "[]")
            try:
                alerts_fired = set(json.loads(alerts_fired_raw) if isinstance(alerts_fired_raw, str) else alerts_fired_raw)
            except Exception:
                alerts_fired = set()

            new_alerts = []
            scenario_mode = sess.get("scenario_mode", "normal")

            # Only evaluate scenario alerts if in heat mode or temp has risen
            if scenario_mode == "heat" or temp > 36.5:
                # 1. Warning event when threshold is crossed (> 37.0 °C)
                if temp > 37.0 and "warning_threshold" not in alerts_fired:
                    alerts_fired.add("warning_threshold")
                    new_alerts.append((
                        f"evt-{session_id[:6]}-warn", session_id, node_id, "Warning",
                        "Heat Stress Warning",
                        f"{temp}°C • AI Score {ai_score} • Hive temperature entered warning range. Inspect hive ventilation.",
                        now_ts, 0, "", "demo"
                    ))

                # 2. Critical event when critical threshold is crossed (>= 38.0 °C or pre-alert)
                if temp >= 38.0 and "critical_threshold" not in alerts_fired:
                    alerts_fired.add("critical_threshold")
                    new_alerts.append((
                        f"evt-{session_id[:6]}-crit", session_id, node_id, "Critical",
                        "Critical Hive Temperature",
                        f"{temp}°C • AI Score {ai_score} • Hive temperature is approaching emergency range. Inspect ventilation immediately.",
                        now_ts, 0, "", "demo"
                    ))

                # 3. Emergency event when temperature exceeds 40.0 °C
                if temp > 40.0 and "emergency_threshold" not in alerts_fired:
                    alerts_fired.add("emergency_threshold")
                    new_alerts.append((
                        f"evt-{session_id[:6]}-emerg", session_id, node_id, "Emergency",
                        "Emergency: Hive Overheating",
                        f"{temp}°C • AI Score {ai_score} • Brood temperature has exceeded 40°C. Immediate inspection required.",
                        now_ts, 0, "", "demo"
                    ))

            if new_alerts:
                if USE_POSTGRES:
                    insert_alert = f"INSERT INTO alerts (id, session_id, node_id, severity, title, detail, timestamp_utc, is_acknowledged, operator_note, source) VALUES ({placeholders(10)}) ON CONFLICT (id) DO NOTHING"
                else:
                    insert_alert = f"INSERT OR IGNORE INTO alerts (id, session_id, node_id, severity, title, detail, timestamp_utc, is_acknowledged, operator_note, source) VALUES ({placeholders(10)})"
                cur.executemany(insert_alert, new_alerts)

            # Update session with fired alerts list and phase
            cur.execute(
                f"UPDATE demo_sessions SET alerts_fired = {p}, phase = {p}, last_sample_at = {p} "
                f"WHERE session_id = {p}",
                (json.dumps(list(alerts_fired)), status.lower(), now_ts, session_id)
            )

            conn.commit()

        enforce_node_retention(node_id, max_records=720)

        current_state["alerts_fired"] = list(alerts_fired)
        current_state["new_alerts"] = [
            {"id": a[0], "severity": a[3], "title": a[4], "detail": a[5]} for a in new_alerts
        ]
        return current_state
