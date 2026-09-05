# BeHive Raspberry Pi LoRa Gateway

Independent Gateway component responsible for receiving 868 MHz LoRa packet telemetry from ESP32-C3 sensor nodes, validating payload integrity, adding metadata (RSSI, SNR, timestamp, gateway ID), and forwarding structured telemetry to the BeHive Backend Ingestion API.

## Gateway Architecture

```
ESP32-C3 Sensor Node
       ↓ (868 MHz LoRa Radio)
gateway/src/lora_receiver
       ↓
gateway/src/packet_decoder
       ↓
gateway/src/telemetry_processor
       ↓
gateway/src/ai_processing
       ↓
gateway/src/backend_client
       ↓ (HTTPS POST /api/v1/telemetry + X-API-Key)
BeHive Backend API
```

## Structure

- `src/lora_receiver/`: LoRa radio interface (SX1276/SX1262) & simulator.
- `src/packet_decoder/`: Decodes DS18B20 brood temperature and BME688 gas/humidity/pressure sensor readings.
- `src/telemetry_processor/`: Enriches telemetry with gateway metadata (`gateway_id`, `rssi`, `snr`, `timestamp`, `packet_id`).
- `src/ai_processing/`: Evaluates TinyML anomaly scores and status.
- `src/backend_client/`: Ingestion client supporting `X-API-Key` auth and offline exponential backoff buffering.
- `config/`: Gateway configuration parameters.
- `main.py`: Main continuous loop service runner.

## Running on Raspberry Pi

1. Clone or sync the monorepo to Raspberry Pi.
2. Install dependencies:
   ```bash
   cd gateway
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and set `BACKEND_URL` and `BEHIVE_API_KEY`:
   ```bash
   cp .env.example .env
   ```
4. Execute the gateway service:
   ```bash
   python main.py
   ```
