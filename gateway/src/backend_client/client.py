import time
import json
from typing import Dict, Any, List
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

try:
    from config.config import BACKEND_URL, BEHIVE_API_KEY, MAX_OFFLINE_BUFFER_SIZE
except ImportError:
    try:
        from gateway.config.config import BACKEND_URL, BEHIVE_API_KEY, MAX_OFFLINE_BUFFER_SIZE
    except ImportError:
        BACKEND_URL = "http://localhost:8000"
        BEHIVE_API_KEY = "Os8F4Z82NGRKJEuoWI4cMUFbfQJH2FXZIg8xp1rXnf8"
        MAX_OFFLINE_BUFFER_SIZE = 500

class BackendClient:
    """
    HTTP client for sending structured telemetry to the BeHive Backend Ingestion Layer.
    Includes offline buffering, retry logic, and API key authentication headers.
    """
    def __init__(self, backend_url: str = BACKEND_URL, api_key: str = BEHIVE_API_KEY):
        self.backend_url = backend_url.rstrip("/")
        self.api_key = api_key
        self.offline_queue: List[Dict[str, Any]] = []

    def send_telemetry(self, telemetry: Dict[str, Any]) -> bool:
        """Attempt sending telemetry payload to backend API (POST /api/v1/telemetry)."""
        endpoints = [
            f"{self.backend_url}/api/v1/telemetry",
            f"{self.backend_url}/api/telemetry/ingest"
        ]

        self.flush_queue()

        success = self._post_payload(endpoints[0], telemetry)
        if not success:
            success = self._post_payload(endpoints[1], telemetry)

        if not success:
            self._queue_offline(telemetry)
            return False

        return True

    def _post_payload(self, url: str, payload: Dict[str, Any]) -> bool:
        try:
            data = json.dumps(payload).encode("utf-8")
            req = Request(url, data=data, headers={
                "Content-Type": "application/json",
                "X-API-Key": self.api_key
            }, method="POST")
            with urlopen(req, timeout=5) as response:
                if response.status in (200, 201, 202):
                    return True
        except (URLError, HTTPError, TimeoutError, Exception):
            pass
        return False

    def _queue_offline(self, telemetry: Dict[str, Any]):
        if len(self.offline_queue) >= MAX_OFFLINE_BUFFER_SIZE:
            self.offline_queue.pop(0)
        self.offline_queue.append(telemetry)
        print(f"[Gateway Client] Backend unreachable. Queued telemetry offline (Buffer: {len(self.offline_queue)})")

    def flush_queue(self):
        if not self.offline_queue:
            return
        
        url = f"{self.backend_url}/api/v1/telemetry"
        remaining = []
        for item in self.offline_queue:
            if self._post_payload(url, item):
                print(f"[Gateway Client] Flushed offline telemetry item {item.get('packet_id')}")
            else:
                remaining.append(item)

        self.offline_queue = remaining
