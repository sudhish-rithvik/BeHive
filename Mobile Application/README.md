# Mobile Application

Android and web clients. No database password or Supabase keys live here.

```
Mobile Application/
  android/     native app (Kotlin + Compose)
  web/         interactive browser demo
```

## Android

1. Open `Mobile Application/android` in Android Studio (Ladybug or newer).
2. Sync Gradle and run the `app` configuration on an emulator or device.
3. On Sign In, paste the HTTPS Cloud API URL (your deployed `Backend/` service, no trailing slash) and its `BEHIVE_API_KEY` value. The API key is encrypted on the device.

The release application accepts HTTPS only. For a local backend, use a secure HTTPS tunnel rather than exposing cleartext HTTP.
If the API is unavailable, the app falls back to its local SQLite demo data.

## Web

Open `web/index.html` in a browser. Click the status chip in the top bar to paste the same Cloud API URL.
