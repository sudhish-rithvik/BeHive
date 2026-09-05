# BeHive Developer & Setup Guide

This guide walks through setting up each isolated component of the BeHive monorepo.

---

## 1. Backend Service Setup (`backend/`)

### Local Development (SQLite mode)
```bash
cd backend
pip install -r requirements.txt
python app.py
```
API server starts at `http://localhost:8000`. Interactive documentation is available at `http://localhost:8000/docs`.

### Production Deployment (Supabase PostgreSQL)
1. Set environment variables in `backend/.env`:
   ```env
   DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
   BEHIVE_API_KEY=your_secure_api_key
   ```
2. Deploy using Docker, Render, or Railway:
   ```bash
   docker build -t behive-backend .
   docker run -p 8000:8000 --env-file .env behive-backend
   ```

---

## 2. Raspberry Pi Gateway Setup (`gateway/`)

1. Connect SX1276/SX1262 LoRa module to Raspberry Pi SPI interface.
2. Install Python dependencies:
   ```bash
   cd gateway
   pip install -r requirements.txt
   ```
3. Configure `gateway/.env`:
   ```env
   BACKEND_URL=http://<backend-host>:8000
   BEHIVE_API_KEY=your_secure_api_key
   GATEWAY_ID=RPI-GATEWAY-01
   SIMULATION_MODE=true
   ```
4. Run gateway continuous service:
   ```bash
   python main.py
   ```

---

## 3. Android Mobile Application Setup (`mobile/android/`)

1. Open `mobile/android` in Android Studio.
2. Ensure Android SDK 35 is installed.
3. Build and launch on emulator or physical device.
4. Set Backend API Endpoint URL and API key in the app Settings screen or `CloudConfig.kt`.
