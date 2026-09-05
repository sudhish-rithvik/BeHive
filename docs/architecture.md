# BeHive Monorepo System Architecture

## Architectural Principles

The **BeHive** system is organized as a single unified monorepo while maintaining strict logical isolation and modular independence between system layers:

1. **Android Mobile Application (`mobile/android`)**
   - Independent Android Studio Gradle project.
   - Operates purely as an API client consumer.
   - Contains zero Raspberry Pi driver code and zero backend/Supabase secret keys.
   - Connects securely via `CloudConfig` base URL and API token.

2. **Cloud Backend & Supabase Database (`backend/`)**
   - Independently deployable FastAPI service (Docker, Render, Railway).
   - Serves both Gateway telemetry ingestion endpoints (`POST /api/v1/telemetry`) and Mobile APIs (`GET /api/v1/hives/...`).
   - Connects to Supabase PostgreSQL database (with SQLite local fallback).
   - Manages seed data, 30-day FIFO telemetry retention, and alert management.

3. **Raspberry Pi LoRa Gateway (`gateway/`)**
   - Independent Python daemon designed for Raspberry Pi hardware.
   - Receives 868 MHz LoRa packet bytes from ESP32-C3 sensor nodes.
   - Decodes DS18B20 brood temperature & BME688 environmental payload.
   - Attaches metadata (`gateway_id`, `rssi`, `snr`, `timestamp`, `packet_id`).
   - Retries telemetry submission with offline exponential backoff buffering.

4. **Shared Specifications & Schemas (`shared/`)**
   - Contains formal OpenAPI specifications, JSON telemetry schemas, and default thresholds.

```
+------------------------+
| BeHive ESP32 Node      |
| DS18B20 + BME688       |
+-----------+------------+
            | 868 MHz LoRa Radio
            v
+------------------------+
| Raspberry Pi Gateway   |  (gateway/src)
| Decodes & Enriches     |
+-----------+------------+
            | HTTPS POST /api/v1/telemetry
            v
+------------------------+
| FastAPI Cloud Backend  |  (backend/app)
| Buffers & Aggregates   |
+-----------+------------+
            | SQL Connection (DATABASE_URL)
            v
+------------------------+
| Supabase PostgreSQL    |  (backend/supabase)
+-----------+------------+
            ^
            | HTTPS REST API GET /api/v1/hives
+-----------+------------+
| Android Application    |  (mobile/android)
+------------------------+
```
