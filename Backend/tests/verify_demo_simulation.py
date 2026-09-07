import os
import sys
import unittest
from datetime import datetime, timedelta

# Ensure Backend directory is in path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

# Set test environment
os.environ["DEMO_CONTROLS_ENABLED"] = "true"
os.environ["BEHIVE_API_KEY"] = "test-secret-key-123"
os.environ["DATABASE_URL"] = ""  # Force SQLite local fallback for test

from fastapi.testclient import TestClient
from app.main import app
from app.services.database import get_db, single_p, as_dict, init_db
from app.services.demo_simulation_service import DemoSimulationEngine


class TestDemoSimulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        cls.client = TestClient(app)
        cls.headers = {
            "X-API-Key": "test-secret-key-123",
            "Content-Type": "application/json"
        }

    def test_1_fresh_node_pairing_baseline(self):
        """1. Verify fresh node pairing produces exactly 24 normal hourly readings and no alerts."""
        node_id = "TEST-NODE-001"
        res = self.client.post("/api/demo/reset", json={"node_id": node_id, "speed": 1.0}, headers=self.headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["status"], "success")

        # Check telemetry count in database
        p = single_p()
        with get_db() as (conn, cur):
            cur.execute(f"SELECT * FROM telemetry_hourly WHERE node_id = {p} ORDER BY timestamp_utc ASC", [node_id])
            rows = [as_dict(r) for r in cur.fetchall()]

            cur.execute(f"SELECT * FROM alerts WHERE node_id = {p}", [node_id])
            alerts = [as_dict(r) for r in cur.fetchall()]

        # Exactly 24 records
        self.assertEqual(len(rows), 24, f"Expected exactly 24 seeded records, got {len(rows)}")
        # 0 alerts seeded
        self.assertEqual(len(alerts), 0, f"Expected 0 alerts seeded, got {len(alerts)}")

        # Verify all seeded records meet the strict normal specifications:
        # Brood temp: 34.4–35.6 °C
        # Humidity: 62–70%
        # Ambient temp: 25–31 °C
        # Pressure: 1009–1016 hPa
        # AI score: 0.05–0.20
        # Status: Normal
        temps = [r["brood_temp"] for r in rows]
        humidities = [r["humidity"] for r in rows]
        scores = [r["ai_score"] for r in rows]

        for r in rows:
            self.assertTrue(34.4 <= r["brood_temp"] <= 35.6, f"Brood temp {r['brood_temp']} outside [34.4, 35.6]")
            self.assertTrue(62.0 <= r["humidity"] <= 70.0, f"Humidity {r['humidity']} outside [62.0, 70.0]")
            self.assertTrue(25.0 <= r["ambient_temp"] <= 31.0, f"Ambient {r['ambient_temp']} outside [25.0, 31.0]")
            self.assertTrue(1009.0 <= r["pressure"] <= 1016.0, f"Pressure {r['pressure']} outside [1009.0, 1016.0]")
            self.assertTrue(0.05 <= r["ai_score"] <= 0.20, f"AI score {r['ai_score']} outside [0.05, 0.20]")
            self.assertEqual(r["status"], "Normal", f"Status must be Normal, got {r['status']}")

        # Ensure values vary deterministically rather than all being identical
        self.assertGreater(len(set(temps)), 1, "Temperatures must vary deterministically")
        self.assertGreater(len(set(humidities)), 1, "Humidities must vary deterministically")
        self.assertGreater(len(set(scores)), 1, "AI scores must vary deterministically")

    def test_2_delete_and_readd_node(self):
        """2. Verify deleting and re-adding the node recreates the clean baseline."""
        node_id = "TEST-NODE-DEL"
        # 1. Start node
        self.client.post("/api/demo/start", json={"node_id": node_id}, headers=self.headers)

        # 2. Delete node
        del_res = self.client.delete(f"/api/demo/node/{node_id}", headers=self.headers)
        self.assertEqual(del_res.status_code, 200)

        # Check everything purged
        p = single_p()
        with get_db() as (conn, cur):
            cur.execute(f"SELECT COUNT(*) FROM telemetry_hourly WHERE node_id = {p}", [node_id])
            count = cur.fetchone()[0]
            self.assertEqual(count, 0)

            cur.execute(f"SELECT COUNT(*) FROM demo_sessions WHERE node_id = {p}", [node_id])
            sess_count = cur.fetchone()[0]
            self.assertEqual(sess_count, 0)

        # 3. Re-add node
        self.client.post("/api/demo/start", json={"node_id": node_id}, headers=self.headers)
        with get_db() as (conn, cur):
            cur.execute(f"SELECT COUNT(*) FROM telemetry_hourly WHERE node_id = {p}", [node_id])
            count = cur.fetchone()[0]
            self.assertEqual(count, 24)

    def test_3_heat_scenario_math_and_speed_scaling(self):
        """3. Verify 120x heat scenario progresses smoothly to 42°C in one real minute."""
        sess = {
            "session_id": "test_speed_sess",
            "node_id": "TEST-SPEED",
            "started_at": datetime.utcnow().isoformat(),
            "scenario_mode": "heat",
            "scenario_start_at": datetime.utcnow().isoformat(),
            "duration_seconds": 7200.0,
            "target_temp": 42.0,
            "speed_multiplier": 120.0,
            "start_temp": 35.0
        }

        # Start of scenario (t = 0 real seconds)
        now = datetime.utcnow()
        state_t0 = DemoSimulationEngine.calculate_simulated_state(sess, target_time=now)
        self.assertAlmostEqual(state_t0["brood_temp"], 35.0, delta=0.5)

        # Halfway through 120x scenario (t = 30 real seconds => 3600 simulated seconds)
        t_half = now + timedelta(seconds=30)
        state_t30 = DemoSimulationEngine.calculate_simulated_state(sess, target_time=t_half)
        # In piecewise ramp: ~37.2 °C (Warning stage)
        self.assertAlmostEqual(state_t30["brood_temp"], 37.2, delta=0.5)
        self.assertEqual(state_t30["status"], "Warning")
        self.assertTrue(0.50 <= state_t30["ai_score"] <= 0.69)

        # 15 simulated minutes before completion (t = 52.5 real seconds => 6300 simulated seconds)
        t_crit = now + timedelta(seconds=52.5)
        state_tcrit = DemoSimulationEngine.calculate_simulated_state(sess, target_time=t_crit)
        # Strictly Critical pre-alert window: 38.0 - 40.0 °C
        self.assertAlmostEqual(state_tcrit["brood_temp"], 38.8, delta=0.5)
        self.assertEqual(state_tcrit["status"], "Critical")
        self.assertTrue(0.70 <= state_tcrit["ai_score"] <= 0.89)

        # Completion of 120x scenario (t = 60 real seconds => 7200 simulated seconds)
        t_end = now + timedelta(seconds=60)
        state_t60 = DemoSimulationEngine.calculate_simulated_state(sess, target_time=t_end)
        self.assertAlmostEqual(state_t60["brood_temp"], 42.0, delta=0.5)
        self.assertEqual(state_t60["status"], "Emergency")
        self.assertGreaterEqual(state_t60["ai_score"], 0.90)

    def test_4_threshold_transitions_and_no_duplicate_alerts(self):
        """4 & 5. Verify threshold transitions and no duplicate alerts created on repeated refresh."""
        node_id = "TEST-ALERTS"
        self.client.post("/api/demo/reset", json={"node_id": node_id}, headers=self.headers)

        # Start heat scenario
        self.client.post(
            "/api/demo/heat",
            json={"node_id": node_id, "duration": "2h", "target": 42.0, "speed": 120.0},
            headers=self.headers
        )

        # Fast forward to critical (~15 sim mins before target)
        res_crit = self.client.post("/api/demo/trigger-critical", json={"node_id": node_id}, headers=self.headers)
        self.assertEqual(res_crit.status_code, 200)

        # First status check - creates alerts for thresholds crossed
        res_stat1 = self.client.get(f"/api/demo/status?node_id={node_id}", headers=self.headers)
        self.assertEqual(res_stat1.status_code, 200)

        p = single_p()
        with get_db() as (conn, cur):
            cur.execute(f"SELECT * FROM alerts WHERE node_id = {p}", [node_id])
            alerts_first = [as_dict(r) for r in cur.fetchall()]

        self.assertGreater(len(alerts_first), 0, "Alerts should be fired after trigger-critical")
        count_first = len(alerts_first)

        # Repeated refresh 1
        self.client.get(f"/api/demo/status?node_id={node_id}", headers=self.headers)
        # Repeated refresh 2
        self.client.get(f"/api/demo/status?node_id={node_id}", headers=self.headers)

        with get_db() as (conn, cur):
            cur.execute(f"SELECT * FROM alerts WHERE node_id = {p}", [node_id])
            alerts_second = [as_dict(r) for r in cur.fetchall()]

        # Must not duplicate alerts!
        self.assertEqual(len(alerts_second), count_first, "Duplicate alerts must not be created on repeated refresh")

    def test_5_rolling_retention(self):
        """6. Verify rolling retention keeps at most 720 records for that node."""
        node_id = "TEST-RETENTION"
        self.client.post("/api/demo/reset", json={"node_id": node_id}, headers=self.headers)

        # Insert extra records to exceed 720
        p = single_p()
        with get_db() as (conn, cur):
            now = datetime.utcnow()
            extra = []
            for i in range(750):
                dt = now - timedelta(hours=i)
                extra.append((
                    "test_ret_sess", node_id, dt.strftime("%Y-%m-%d %H:00:00"),
                    dt.strftime("%b %d, %H:00"), 35.0, 65.0, 28.0, 0.10, 1013.0, 42.0, "Normal", "demo"
                ))
            cur.executemany(
                f"INSERT INTO telemetry_hourly "
                f"(session_id, node_id, timestamp_utc, display_time, brood_temp, humidity, "
                f"ambient_temp, ai_score, pressure, gas_resistance, status, source) "
                f"VALUES ({','.join(['?']*12)})",
                extra
            )
            conn.commit()

        # Trigger catchup / retention
        self.client.get(f"/api/demo/status?node_id={node_id}", headers=self.headers)

        with get_db() as (conn, cur):
            cur.execute(f"SELECT COUNT(*) FROM telemetry_hourly WHERE node_id = {p}", [node_id])
            count = cur.fetchone()[0]

        self.assertLessEqual(count, 720, f"Expected rolling retention <= 720, got {count}")

    def test_6_api_security_and_disabled_controls(self):
        """7. Verify demo-control endpoints reject requests without valid API key or when controls disabled."""
        # Missing API Key
        res_unauth = self.client.post("/api/demo/reset", json={"node_id": "BEHIVE-001"})
        self.assertEqual(res_unauth.status_code, 401)

        # Invalid API Key
        res_bad_key = self.client.post("/api/demo/reset", json={"node_id": "BEHIVE-001"}, headers={"X-API-Key": "wrong-key"})
        self.assertEqual(res_bad_key.status_code, 401)

        # Disabled demo controls
        os.environ["DEMO_CONTROLS_ENABLED"] = "false"
        try:
            res_disabled = self.client.post("/api/demo/reset", json={"node_id": "BEHIVE-001"}, headers=self.headers)
            self.assertEqual(res_disabled.status_code, 403)
        finally:
            os.environ["DEMO_CONTROLS_ENABLED"] = "true"

    def test_7_cli_controller_commands(self):
        """8. Verify behive_demo.py CLI functions parse and run commands correctly."""
        from behive_demo import cmd_reset, cmd_status, cmd_heat, cmd_normal, cmd_trigger_critical
        import argparse

        # Verify CLI controller dispatches against test client or mock
        # Test CLI argument parsing
        import behive_demo
        parser = argparse.ArgumentParser()
        # Mock send_request in behive_demo
        saved_send = behive_demo.send_request
        calls = []

        def mock_send(url, method="GET", data=None, api_key=None):
            calls.append((url, method, data))
            return {
                "message": "OK",
                "current_state": {
                    "node_id": "BEHIVE-001",
                    "brood_temp": 35.0,
                    "humidity": 65.0,
                    "ai_score": 0.10,
                    "status": "Normal",
                    "scenario_mode": "normal",
                    "speed_multiplier": 1.0,
                    "display_time": "Sep 07, 10:00",
                    "alerts_fired": []
                }
            }

        behive_demo.send_request = mock_send
        try:
            args_reset = argparse.Namespace(url="http://test", node="BEHIVE-001", speed=1.0, key="key")
            cmd_reset(args_reset)
            self.assertEqual(calls[-1][0], "http://test/api/demo/reset")
            self.assertEqual(calls[-1][1], "POST")

            args_heat = argparse.Namespace(url="http://test", node="BEHIVE-001", duration="2h", target=42.0, speed=120.0, key="key")
            cmd_heat(args_heat)
            self.assertEqual(calls[-1][0], "http://test/api/demo/heat")
            self.assertEqual(calls[-1][2]["speed"], 120.0)

            args_crit = argparse.Namespace(url="http://test", node="BEHIVE-001", key="key")
            cmd_trigger_critical(args_crit)
            self.assertEqual(calls[-1][0], "http://test/api/demo/trigger-critical")

            args_status = argparse.Namespace(url="http://test", node="BEHIVE-001", key="key")
            cmd_status(args_status)
            self.assertEqual(calls[-1][0], "http://test/api/demo/status?node_id=BEHIVE-001")
        finally:
            behive_demo.send_request = saved_send

    def test_8_security_fail_closed_and_cors(self):
        """8. Verify API key authentication is fail-closed and CORS has no wildcard."""
        # A. Unset BEHIVE_API_KEY -> Must fail-close with 401 Unauthorized
        old_key = os.environ.get("BEHIVE_API_KEY")
        try:
            os.environ["BEHIVE_API_KEY"] = ""
            resp = self.client.get("/api/nodes", headers={"X-API-Key": "any_key"})
            self.assertEqual(resp.status_code, 401)
        finally:
            if old_key is not None:
                os.environ["BEHIVE_API_KEY"] = old_key

        # B. CORS check: ensure wildcard '*' is NOT returned in Access-Control-Allow-Origin
        resp_cors = self.client.options(
            "/api/nodes",
            headers={"Origin": "http://evil-attacker.com", "Access-Control-Request-Method": "GET"}
        )
        allow_origin = resp_cors.headers.get("access-control-allow-origin", "")
        self.assertNotEqual(allow_origin, "*")

    def test_9_node_lifecycle_and_time_range_filtering(self):
        """9. Verify deleted node is NOT recreated by GET, and time_range filtering works."""
        node_id = "TEST-LIFECYCLE"

        # Pair node via reset/start
        self.client.post("/api/demo/reset", json={"node_id": node_id}, headers=self.headers)

        # Delete node
        del_resp = self.client.delete(f"/api/demo/node/{node_id}", headers=self.headers)
        self.assertEqual(del_resp.status_code, 200)

        # Normal GET /api/nodes must NOT recreate the deleted node
        list_resp = self.client.get("/api/nodes", headers=self.headers)
        self.assertEqual(list_resp.status_code, 200)
        node_ids = [n["node_id"] for n in list_resp.json().get("nodes", [])]
        self.assertNotIn(node_id, node_ids)

        # GET latest for deleted node returns 404
        latest_resp = self.client.get(f"/api/v1/hives/{node_id}/latest", headers=self.headers)
        self.assertEqual(latest_resp.status_code, 404)

        # Re-pair node
        self.client.post("/api/demo/reset", json={"node_id": node_id}, headers=self.headers)

        # Verify time-range filtering on historical telemetry
        resp_1h = self.client.get(f"/api/nodes/{node_id}/telemetry?time_range=1h", headers=self.headers)
        self.assertEqual(resp_1h.status_code, 200)
        self.assertEqual(len(resp_1h.json()["telemetry"]), 1)

        resp_6h = self.client.get(f"/api/nodes/{node_id}/telemetry?time_range=6h", headers=self.headers)
        self.assertEqual(resp_6h.status_code, 200)
        self.assertEqual(len(resp_6h.json()["telemetry"]), 6)

        resp_24h = self.client.get(f"/api/nodes/{node_id}/telemetry?time_range=24h", headers=self.headers)
        self.assertEqual(resp_24h.status_code, 200)
        self.assertEqual(len(resp_24h.json()["telemetry"]), 24)


if __name__ == "__main__":
    unittest.main()
