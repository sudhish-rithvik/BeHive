# Mobile Application

Android and web clients. No database password or Supabase keys live here.

```
Mobile Application/
  android/     native app (Kotlin + Compose)
  web/         interactive browser demo
```

## Android Setup & Configuration

The Android application loads its backend connection properties at build time via `BuildConfig`, read directly from `local.properties`.

### 1. Configure `local.properties`
In `Mobile Application/android/`, copy `local.properties.example` to `local.properties` (or create `local.properties`):

```properties
BEHIVE_API_URL=https://your-backend.onrender.com/
BEHIVE_DEMO_API_KEY=your_demo_api_key
```

> **Security Note:** `local.properties` is included in `.gitignore` and must **never** be committed to version control.

### 2. Build & Run
1. Open `Mobile Application/android` in Android Studio (Ladybug or newer).
2. Sync Gradle. The build system injects `BuildConfig.BEHIVE_API_URL` and `BuildConfig.BEHIVE_DEMO_API_KEY`.
3. Run the `app` configuration on an emulator or connected Android device.

### 3. Connection & Offline Fallback
- `CloudConfig.isConfigured` verifies that `BEHIVE_API_URL` starts with `https://` and that `BEHIVE_DEMO_API_KEY` is non-empty.
- When configured, cloud polling, live simulation triggers, node pairing, and telemetry streaming connect automatically over HTTPS.
- If the cloud API is unconfigured or unreachable, the application seamlessly falls back to its local SQLite database archive.

## Web

Open `web/index.html` in a browser. Click the status chip in the top bar to paste the same Cloud API URL.
