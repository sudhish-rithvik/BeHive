# BeHive Developer & Setup Guide

This guide walks through setting up each isolated component of the BeHive monorepo.

---

## 1. Backend Service Setup (`Backend/`)

### Running the Backend (Supabase PostgreSQL or SQLite)
1. Navigate to the backend directory:
   ```bash
   cd Backend
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   pip install psycopg2-binary python-dotenv
   ```
3. Ensure `.env` is configured with your Supabase credentials and API key:
   ```env
   BEHIVE_API_KEY=Os8F4Z82NGRKJEuoWI4cMUFbfQJH2FXZIg8xp1rXnf8
   DEMO_LOGIN_EMAIL=beekeeper@behive.io
   DEMO_LOGIN_PASSWORD=BeHive@2026
   DATABASE_URL=postgresql://postgres.clszzaglvikarkrqlxll:SudhishRithvik%402006@aws-0-ap-northeast-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```
4. Start the server:
   ```bash
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
   *The API will start at `http://0.0.0.0:8000`. Interactive Swagger documentation is at `http://localhost:8000/docs`.*

---

## 2. Running on Your Physical Phone

### Option A: Connected via USB Cable (Recommended for testing)
1. Forward port 8000 to your device via ADB:
   ```powershell
   $env:PATH = "C:\Users\Rithu\AppData\Local\Android\Sdk\platform-tools;$env:PATH"
   adb reverse tcp:8000 tcp:8000
   ```
2. Launch the BeHive app on your phone:
   ```powershell
   adb shell am start -n "com.behive.app/.MainActivity"
   ```

### Option B: Wireless via Render Cloud (No USB Required) ✅
- The backend is deployed at **https://behive.onrender.com**
- Configure `local.properties` (not committed to git):
  ```properties
  BEHIVE_API_URL=https\://behive.onrender.com
  BEHIVE_DEMO_API_KEY=Os8F4Z82NGRKJEuoWI4cMUFbfQJH2FXZIg8xp1rXnf8
  ```
- Rebuild and install the app (see Section 3 below).
- The phone connects over WiFi/mobile data — no cable, no ADB needed.
- Run demo commands from laptop (pointing at Render):
  ```powershell
  $env:BEHIVE_API_URL="https://behive.onrender.com"
  $env:BEHIVE_API_KEY="Os8F4Z82NGRKJEuoWI4cMUFbfQJH2FXZIg8xp1rXnf8"
  python .\Backend\behive_demo.py status
  python .\Backend\behive_demo.py reset
  python .\Backend\behive_demo.py heat --duration 2h --target 42 --speed 120
  python .\Backend\behive_demo.py trigger-critical
  python .\Backend\behive_demo.py trigger-red-alert
  ```

---

## 3. Rebuilding the Android App (When code is modified)

If you modify the Kotlin app code and want to compile and reinstall:
```powershell
cd "Mobile Application\android"
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:PATH = "$env:JAVA_HOME\bin;C:\Users\Rithu\AppData\Local\Android\Sdk\platform-tools;$env:PATH"
$env:ANDROID_HOME = "C:\Users\Rithu\AppData\Local\Android\Sdk"

.\gradlew assembleDebug
adb install -r "app\build\outputs\apk\debug\app-debug.apk"
adb shell am start -n "com.behive.app/.MainActivity"
```
