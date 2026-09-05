# BeHive End-to-End Telemetry Data Flow

```
BeHive Sensor Node
    ↓ (ESP32-C3)
DS18B20 + BME688 sensor readings
    ↓ (Local preprocessing & TinyML anomaly index)
868 MHz LoRa Transmission
    ↓
Raspberry Pi Gateway (gateway/main.py)
    ├─► PacketDecoder: Validates payload frame & temperature range
    ├─► TelemetryProcessor: Attaches hive_id, gateway_id, timestamp, rssi, snr, packet_id
    └─► AnomalyEvaluator: Secondary threshold evaluation
    ↓ (HTTPS POST /api/v1/telemetry + X-API-Key header)
Backend API / Ingestion Layer (backend/app/main.py)
    ├─► FastAPI Gateway Router validates API Key & payload
    ├─► Telemetry Service buffers 30-45s packets & computes hourly averages
    └─► FIFO retention automatically prunes records older than 30 days
    ↓ (psycopg2 TLS / Session pooler connection)
Supabase PostgreSQL Database
    ↓ (REST GET /api/v1/hives/{hive_id}/history & /latest)
Android Application (mobile/android)
    └─► Renders real-time telemetry, thermal graphs, alerts, and AI anomaly scores
```

## Resilience Features

1. **Gateway Offline Resilience**: If the internet connection fails on the Raspberry Pi, the gateway buffers up to 500 telemetry items in memory/FIFO queue and automatically flushes them when connectivity resumes.
2. **Backend Storage Fallback**: If `DATABASE_URL` is omitted or Supabase is unavailable, backend automatically initializes a local relational SQLite database (`behive_cloud.db`).
3. **Android Offline Mode**: Android app caches node history locally in SQLite (`behive.db`) for seamless offline operation.
