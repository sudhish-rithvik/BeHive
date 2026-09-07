# BeHive Monorepo Platfor

BeHive is an end-to-end autonomous honeybee thermal telemetry and AI anomaly detection platform.

```
BeHive Sensor Node (ESP32-C3 + DS18B20 + BME688)
       ↓ (868 MHz LoRa Radio)
Raspberry Pi Gateway (gateway/)
       ↓ (HTTPS POST /api/v1/telemetry + X-API-Key)
Backend Ingestion & API Layer (backend/)
       ↓ (DATABASE_URL PostgreSQL pooler)
Supabase Database (backend/supabase)
       ↓ (HTTPS REST GET /api/v1/hives)
Android Application (mobile/android)
```

---

## Monorepo Architecture & Directory Structure

```
BeHive/
├── mobile/                 # Mobile Application & Web Interface
│   ├── android/            # Android Studio Native Jetpack Compose App
│   ├── web/                # Standalone Web Dashboard Demo (index.html)
│   └── README.md
│
├── backend/                # Cloud Ingestion & Telemetry Service
│   ├── app/                # FastAPI Application (v1 & Legacy API Routes)
│   │   ├── api/            # Gateway & Mobile Client Endpoints
│   │   ├── services/       # Database Manager, Telemetry Buffer & Alerts
│   │   ├── models/         # SQL Table Schemas
│   │   └── schemas/        # Pydantic Telemetry Data Models
│   ├── ml/                 # AI Forecasting Model & Jupyter Notebook
│   ├── supabase/           # PostgreSQL Database Schemas & Migrations
│   ├── app.py              # Backward Compatibility Entrypoint Wrapper
│   ├── Dockerfile          # Production Containerization Specification
│   ├── requirements.txt    # Python Backend Dependencies
│   └── README.md
│
├── gateway/                # Raspberry Pi LoRa Gateway Service
│   ├── src/                # LoRa Receiver, Packet Decoder, AI & Client
│   ├── config/             # Gateway Settings & Frequency Tuning
│   ├── main.py             # RPi Gateway Continuous Execution Daemon
│   ├── requirements.txt    # Gateway Dependencies
│   └── README.md
│
├── shared/                 # System Contracts & Telemetry Schema
│   ├── api-contracts/      # OpenAPI Specification (openapi.yaml)
│   ├── telemetry-schema/   # Shared Telemetry JSON Schema (telemetry.json)
│   └── constants/          # System-wide Thresholds & Constants
│
├── docs/                   # Platform Architecture & Developer Documentation
│   ├── architecture.md     # Component Isolation & Layer Responsibilities
│   ├── data-flow.md        # End-to-End Packet Traversal Flow
│   └── setup.md            # Developer & Hardware Setup Guide
│
├── README.md               # Monorepo Master Index
├── .gitignore              # Monorepo Workspace Ignore Rules
└── .env.example            # Environment Configuration Template
```

---

## Component Quick Start

- **Backend**: `cd backend && pip install -r requirements.txt && python app.py`
- **Gateway**: `cd gateway && pip install -r requirements.txt && python main.py`
- **Mobile**: Open `mobile/android` in Android Studio and build target APK.
- **Web Demo**: Open `mobile/web/index.html` in any modern browser.
- **IEEE Live Demo Simulation**: Run `python Backend/behive_demo.py --help` (requires `DEMO_CONTROLS_ENABLED=true` on Backend). See [Backend/README.md](file:///c:/Users/nandhini/Desktop/hacks%20n%20prg/BeHive-1/Backend/README.md) for full commands and PowerShell scripts.

For complete documentation on deployment, data flow, and architecture, refer to the [docs](file:///c:/Users/nandhini/Desktop/hacks%20n%20prg/BeHive-1/docs/architecture.md) directory.

