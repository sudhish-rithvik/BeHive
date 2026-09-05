import os

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
except ImportError:
    pass

GATEWAY_ID = os.environ.get("GATEWAY_ID", "RPI-GATEWAY-01")
BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000").rstrip("/")
BEHIVE_API_KEY = os.environ.get("BEHIVE_API_KEY", "Os8F4Z82NGRKJEuoWI4cMUFbfQJH2FXZIg8xp1rXnf8")
LORA_FREQUENCY_MHZ = float(os.environ.get("LORA_FREQUENCY_MHZ", "868.0"))
MAX_OFFLINE_BUFFER_SIZE = int(os.environ.get("MAX_OFFLINE_BUFFER_SIZE", "500"))
RETRY_INTERVAL_SEC = float(os.environ.get("RETRY_INTERVAL_SEC", "5.0"))
SIMULATION_MODE = os.environ.get("SIMULATION_MODE", "true").lower() in ("true", "1", "yes")
