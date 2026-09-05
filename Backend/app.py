"""
BeHive Cloud Telemetry and AI Forecasting Backend Service
FastAPI REST API with Supabase PostgreSQL (cloud) or SQLite (local fallback)

Backwards compatibility entrypoint wrapper.
"""

import sys
import os

# Ensure the backend directory is in python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
