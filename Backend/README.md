# Backend — API, data, ML

All server processes live here. Clients in `Mobile Application/` call this service.

```
Backend/
  app.py                 FastAPI (telemetry, alerts, ingest, export)
  ml/
    beehive_forecast_ai.py   forecast stub used by the API
    beehive.ipynb            real model notebook
  supabase_schema.sql    optional table setup
  Dockerfile             container deploy
  render.yaml            Render
  railway.json           Railway
```

## Local run

```bash
cd Backend
copy .env.example .env
# set a unique BEHIVE_API_KEY in .env (DATABASE_URL is optional for local SQLite)
pip install -r requirements.txt
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

Docs: http://127.0.0.1:8000/docs

## Values to paste

**1. `DATABASE_URL` (this folder only)**  
Supabase → Project Settings → Database → Connect → URI → Session pooler, port **5432**.

```
postgresql://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD@aws-0-YOUR_REGION.pooler.supabase.com:5432/postgres?sslmode=require
```

Paste into Render/Railway env, or `Backend/.env`.

Do not put this URL in the Android app or the web demo.

## Required API security configuration

The API fails closed until `BEHIVE_API_KEY` is present. Generate a separate
long random value for each environment:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set that value as `BEHIVE_API_KEY` in `Backend/.env` locally and in the secret
environment-variable settings for Render/Railway. Paste the same value into the
Android app's **Cloud API key** field; it is encrypted at rest on the device.
Use an `https://` public API URL. For the web client, also set
`ALLOWED_ORIGINS=https://your-web-app.example` (comma-separate multiple values).

Every `/api/...` request, including telemetry sent by the hardware gateway, must
include this header:

```http
X-API-Key: your-BEHIVE_API_KEY
```

## Demo data and sign-in

On first run, the backend creates all required tables and seeds **720 hourly
records** for `BEHIVE-001`: one aggregate per hour for the preceding 30 days.
During ingest, individual 30–45 second sensor packets are averaged and only one
hourly record is stored. Records older than 30 days are deleted per node.

Default presentation login:

```text
Email: beekeeper@behive.io
Password: BeHive@2026
```

You may override `DEMO_LOGIN_EMAIL` and `DEMO_LOGIN_PASSWORD` in
`Backend/.env`; if you do, update the matching demo credentials in the Android
and web clients as well. The seeded `demo_users` table stores a PBKDF2 hash,
not the plaintext password.

**2. Cloud API URL (paste into Mobile Application)**  
After deploy, the public FastAPI origin, no trailing slash, e.g. `https://behive-cloud-api.onrender.com`.

## Endpoints

| Method | Path |
| --- | --- |
| GET | `/` |
| GET | `/api/nodes` |
| GET | `/api/nodes/{node_id}/telemetry` |
| GET | `/api/nodes/{node_id}/forecast` |
| POST | `/api/telemetry/ingest` |
| GET | `/api/alerts/{node_id}` |
| POST | `/api/alerts/{alert_id}/ack` |
| GET | `/api/export.csv` |
| POST | `/api/demo/reset` |
| POST | `/api/demo/normal` |
| POST | `/api/demo/heat` |
| POST | `/api/demo/trigger-critical` |
| GET | `/api/demo/status` |
| DELETE | `/api/demo/node/{node_id}` |

---

## IEEE Live Hive Simulation Demo

The live hive simulation engine allows deterministic control of thermal overheating demonstrations.

### Enabling Demo Controls

Demo endpoints are protected and fail closed by default. To enable demo controls, set:

```ini
DEMO_CONTROLS_ENABLED=true
```

in `Backend/.env` or deployment variables. When disabled (`false`), all `/api/demo/*` endpoints return `403 Forbidden`. All demo controls require the `X-API-Key` header.

### Python CLI Controller (`behive_demo.py`)

Set environment variables in your terminal:

```powershell
$env:BEHIVE_API_URL = "http://localhost:8000"
$env:BEHIVE_API_KEY = "your-backend-api-key"
```

Run scenarios:

```powershell
# Reset to clean 24-hour normal baseline (34.4–35.6°C, 0 alerts)
python behive_demo.py reset

# Return to stable normal telemetry
python behive_demo.py normal

# Smooth 2-hour overheating ramp to 42°C accelerated at 120x (completes in 1 minute)
python behive_demo.py heat --duration 2h --target 42 --speed 120

# Immediate trigger: jump to 15 simulated minutes before completion (critical range)
python behive_demo.py trigger-critical

# Inspect live status
python behive_demo.py status
```

### Equivalent PowerShell `Invoke-RestMethod` Examples

If running directly from PowerShell without Python:

```powershell
$headers = @{
    "X-API-Key"    = "your-backend-api-key"
    "Content-Type" = "application/json"
}

# 1. Reset node to fresh 24-hour normal baseline
Invoke-RestMethod -Uri "http://localhost:8000/api/demo/reset" `
  -Method Post -Headers $headers -Body '{"node_id":"BEHIVE-001","speed":1}'

# 2. Return to normal scenario
Invoke-RestMethod -Uri "http://localhost:8000/api/demo/normal" `
  -Method Post -Headers $headers -Body '{"node_id":"BEHIVE-001"}'

# 3. Start 120x heat ramp to 42°C over 2 simulated hours
Invoke-RestMethod -Uri "http://localhost:8000/api/demo/heat" `
  -Method Post -Headers $headers -Body '{"node_id":"BEHIVE-001","duration":"2h","target":42,"speed":120}'

# 4. Fast-forward to critical pre-alert phase (~15 simulated mins before target)
Invoke-RestMethod -Uri "http://localhost:8000/api/demo/trigger-critical" `
  -Method Post -Headers $headers -Body '{"node_id":"BEHIVE-001"}'

# 5. Query live simulation status
Invoke-RestMethod -Uri "http://localhost:8000/api/demo/status?node_id=BEHIVE-001" `
  -Method Get -Headers $headers
```

