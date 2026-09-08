#!/usr/bin/env python3
"""
BeHive Demo Controller CLI
Used by laptop operator during IEEE hardware/software presentations.

Reads environment variables:
  BEHIVE_API_URL: Backend URL (default: http://localhost:8000)
  BEHIVE_API_KEY: Authentication key for X-API-Key header

Supports:
  python behive_demo.py reset [--node BEHIVE-001] [--speed 1]
  python behive_demo.py normal [--node BEHIVE-001]
  python behive_demo.py heat [--duration 2h] [--target 42] [--speed 120]
  python behive_demo.py trigger-critical [--node BEHIVE-001]
  python behive_demo.py status [--node BEHIVE-001]
"""

import os
import sys
import json
import argparse
import urllib.request
import urllib.error
from pathlib import Path

def _load_env_fallback():
    for p in [Path(__file__).resolve().parent / ".env", Path.cwd() / "Backend" / ".env", Path.cwd() / ".env"]:
        if p.is_file():
            try:
                for line in p.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k, v = k.strip(), v.strip().strip("'\"")
                        if k not in os.environ:
                            os.environ[k] = v
            except Exception:
                pass

_load_env_fallback()

DEFAULT_API_URL = os.getenv("BEHIVE_API_URL", "http://localhost:8000").rstrip("/")
DEFAULT_API_KEY = os.getenv("BEHIVE_API_KEY", "")


def send_request(url: str, method: str = "GET", data: dict = None, api_key: str = None) -> dict:
    key = api_key or DEFAULT_API_KEY
    if not key:
        print("[Error] BEHIVE_API_KEY is not set. Please set the BEHIVE_API_KEY environment variable or pass --key.")
        sys.exit(1)

    headers = {
        "X-API-Key": key,
        "Accept": "application/json"
    }

    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=body, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8")
            return json.loads(content)
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8", errors="replace")
        print(f"\n[HTTP Error {e.code}] {e.reason}")
        try:
            parsed = json.loads(err_msg)
            print(f"  Detail: {parsed.get('detail', err_msg)}")
        except Exception:
            print(f"  {err_msg}")
        if e.code == 403:
            print("\n  Tip: Ensure DEMO_CONTROLS_ENABLED=true is set on the backend server and your API key is valid.")
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"\n[Connection Error] Could not connect to {url}: {e.reason}")
        sys.exit(1)


def print_status_card(state: dict, session: dict = None):
    node_id = state.get("node_id", "BEHIVE-001")
    temp = state.get("brood_temp", 0.0)
    humidity = state.get("humidity", 0.0)
    ai = state.get("ai_score", 0.0)
    status = state.get("status", "Normal")
    mode = state.get("scenario_mode", "normal").upper()
    speed = state.get("speed_multiplier", 1.0)
    sim_time = state.get("display_time", "")
    alerts = state.get("alerts_fired", [])

    print("\n" + "=" * 50)
    print(f"  BEHIVE LIVE SIMULATION STATUS · {node_id}")
    if speed != 1.0:
        print(f"  ⚡ DEMO SIMULATION · {int(speed) if speed.is_integer() else speed}× SPEED")
    print("=" * 50)
    print(f"  Scenario Mode  : {mode}")
    print(f"  Simulated Time : {sim_time}")
    print(f"  Brood Temp     : {temp} °C")
    print(f"  Humidity       : {humidity} %")
    print(f"  AI Anomaly     : {ai}")
    print(f"  Status Level   : {status}")
    print(f"  Alerts Fired   : {', '.join(alerts) if alerts else 'None (Normal Baseline)'}")
    print("=" * 50 + "\n")


def cmd_reset(args):
    url = f"{args.url}/api/demo/reset"
    payload = {"node_id": args.node, "speed": args.speed}
    res = send_request(url, method="POST", data=payload, api_key=args.key)
    print(f"\n[OK] {res.get('message', 'Demo session reset.')}")
    print_status_card(res.get("current_state", {}), res.get("session", {}))


def cmd_normal(args):
    url = f"{args.url}/api/demo/normal"
    payload = {"node_id": args.node, "speed": args.speed}
    res = send_request(url, method="POST", data=payload, api_key=args.key)
    print(f"\n[OK] {res.get('message', 'Normal scenario active.')}")
    print_status_card(res.get("current_state", {}), res.get("session", {}))


def cmd_heat(args):
    url = f"{args.url}/api/demo/heat"
    payload = {
        "node_id": args.node,
        "duration": args.duration,
        "target": args.target,
        "speed": args.speed
    }
    res = send_request(url, method="POST", data=payload, api_key=args.key)
    print(f"\n[OK] {res.get('message', 'Heat scenario started.')}")
    print_status_card(res.get("current_state", {}), res.get("session", {}))


def cmd_trigger_critical(args):
    url = f"{args.url}/api/demo/trigger-critical"
    payload = {"node_id": args.node}
    res = send_request(url, method="POST", data=payload, api_key=args.key)
    print(f"\n[OK] {res.get('message', 'Triggered critical warning phase.')}")
    print_status_card(res.get("current_state", {}), res.get("session", {}))


def cmd_trigger_red_alert(args):
    url = f"{args.url}/api/demo/trigger-red-alert"
    payload = {"node_id": args.node}
    res = send_request(url, method="POST", data=payload, api_key=args.key)
    print(f"\n[ALERT] {res.get('message', 'Emergency Red Alert Triggered!')}")
    print_status_card(res.get("current_state", {}), res.get("session", {}))


def cmd_status(args):
    url = f"{args.url}/api/demo/status?node_id={args.node}"
    res = send_request(url, method="GET", api_key=args.key)
    print_status_card(res.get("current_state", {}), res.get("session", {}))


def main():
    parser = argparse.ArgumentParser(
        description="BeHive IEEE Live Simulation Demo Controller",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--url", default=DEFAULT_API_URL, help="Backend URL (default: BEHIVE_API_URL or http://localhost:8000)")
    parser.add_argument("--key", default=DEFAULT_API_KEY, help="API Key (default: BEHIVE_API_KEY env)")
    parser.add_argument("--node", default="BEHIVE-001", help="Node ID (default: BEHIVE-001)")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # reset
    p_reset = subparsers.add_parser("reset", help="Reset node to 24-hr clean normal baseline")
    p_reset.add_argument("--speed", type=float, default=1.0, help="Initial speed multiplier (default: 1.0)")
    p_reset.set_defaults(func=cmd_reset)

    # normal
    p_normal = subparsers.add_parser("normal", help="Return node to stable normal telemetry")
    p_normal.add_argument("--speed", type=float, default=1.0, help="Speed multiplier (default: 1.0)")
    p_normal.set_defaults(func=cmd_normal)

    # heat
    p_heat = subparsers.add_parser("heat", help="Start smooth overheating ramp")
    p_heat.add_argument("--duration", default="2h", help="Duration string e.g. 2h, 60m (default: 2h)")
    p_heat.add_argument("--target", type=float, default=42.0, help="Target brood temperature in °C (default: 42)")
    p_heat.add_argument("--speed", type=float, default=120.0, help="Speed multiplier e.g. 1, 60, 120 (default: 120)")
    p_heat.set_defaults(func=cmd_heat)

    # trigger-critical
    p_crit = subparsers.add_parser("trigger-critical", help="Trigger Critical Warning (38.8°C / Critical status without red flash)")
    p_crit.set_defaults(func=cmd_trigger_critical)

    # trigger-red-alert
    p_red = subparsers.add_parser("trigger-red-alert", help="Trigger Emergency Red Alert (>40.5°C with pulsating RED SCREEN FLASH)")
    p_red.set_defaults(func=cmd_trigger_red_alert)

    # status
    p_status = subparsers.add_parser("status", help="Get current simulation status")
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
