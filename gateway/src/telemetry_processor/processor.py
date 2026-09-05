import uuid
import time
from datetime import datetime, timezone
from typing import Dict, Any, Set

try:
    from config.config import GATEWAY_ID
except ImportError:
    try:
        from gateway.config.config import GATEWAY_ID
    except ImportError:
        GATEWAY_ID = "RPI-GATEWAY-01"

class TelemetryProcessor:
    """
    Processes validated packet data, adds gateway metadata, tracks sequence IDs,
    and prevents duplicate uploads.
    """
    def __init__(self, gateway_id: str = GATEWAY_ID):
        self.gateway_id = gateway_id
        self.processed_signatures: Set[str] = set()

    def process(self, decoded_packet: Dict[str, Any]) -> Dict[str, Any]:
        timestamp_iso = datetime.now(timezone.utc).isoformat()
        packet_id = f"pkt-{uuid.uuid4().hex[:8]}"

        hive_id = decoded_packet.get("hive_id", "BEHIVE-001")
        brood_temp = decoded_packet.get("brood_temp")
        
        # Deduplication signature
        sig = f"{hive_id}:{brood_temp}:{int(time.time() // 5)}"
        if sig in self.processed_signatures:
            raise ValueError(f"Duplicate packet detected for signature {sig}")

        self.processed_signatures.add(sig)
        if len(self.processed_signatures) > 1000:
            self.processed_signatures.clear()

        enriched_telemetry = dict(decoded_packet)
        enriched_telemetry.update({
            "gateway_id": self.gateway_id,
            "packet_id": packet_id,
            "timestamp": timestamp_iso,
            "node_id": hive_id,
        })
        return enriched_telemetry
