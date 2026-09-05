# BeHive

Two application layers:

```
Mobile Application/   Android app + web demo
Backend/              FastAPI, database, deploy config, ML
```

The applications never talk to Supabase directly. They call the API in `Backend/`.

## Mobile Application

- `Mobile Application/android` — open this folder in Android Studio
- `Mobile Application/web/index.html` — browser demo

## Backend

- `Backend/app.py` — REST API
- `Backend/ml/` — forecast stub + `beehive.ipynb`
- Deploy with `Backend/Dockerfile`, `render.yaml`, or `railway.json`

See `Mobile Application/README.md` and `Backend/README.md` for run steps and the two values to configure (`DATABASE_URL` and the Cloud API URL).
