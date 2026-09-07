from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .services.database import init_db, ALLOWED_ORIGINS
from .api import gateway_api, mobile_api, auth_api

try:
    init_db()
except Exception as exc:
    print(f"[BeHive Backend] Database init warning: {exc}")

app = FastAPI(
    title="BeHive Cloud Telemetry & AI Service",
    description=(
        "Honeybee thermal telemetry API. Supabase PostgreSQL in production, "
        "SQLite locally. Set DATABASE_URL to switch. Interactive docs at /docs."
    ),
    version="2.0.0",
)

default_origins = [
    "http://localhost:3000",
    "http://localhost:8000",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8000"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS if ALLOWED_ORIGINS else default_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key", "Authorization", "X-Session-Token"],
)

app.include_router(gateway_api.router)
app.include_router(mobile_api.router)
app.include_router(auth_api.router)

@app.get("/")
def service_status():
    """Public deployment health check."""
    return {
        "service": "BeHive Cloud Telemetry & AI Service",
        "status": "online",
        "docs": "/docs",
        "version": "2.0.0"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
