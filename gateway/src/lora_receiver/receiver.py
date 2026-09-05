import random
import time
from typing import Dict, Any, Optional

try:
    from config.config import LORA_FREQUENCY_MHZ, SIMULATION_MODE
except ImportError:
    try:
        from gateway.config.config import LORA_FREQUENCY_MHZ, SIMULATION_MODE
    except ImportError:
        LORA_FREQUENCY_MHZ = 868.0
        SIMULATION_MODE = True

class LoRaReceiver:
    """
    Hardware interface and simulator for SX1276/SX1262 LoRa receivers on Raspberry Pi.
    Operates at 868 MHz band receiving frames from ESP32-C3 sensor nodes.
    """
    def __init__(self, frequency_mhz: float = LORA_FREQUENCY_MHZ, simulation: bool = SIMULATION_MODE):
        self.frequency_mhz = frequency_mhz
        self.simulation = simulation
        self.running = False
        print(f"[Gateway LoRa] Listening on {self.frequency_mhz} MHz (Simulation Mode: {self.simulation})")

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def receive_packet(self) -> Optional[Dict[str, Any]]:
        """Fetch raw radio frame with signal RSSI and SNR metadata."""
        if not self.running:
            return None

        if self.simulation:
            # Simulate ESP32-C3 node transmission with DS18B20 and BME688 telemetry
            node_id = "BEHIVE-001"
            brood_temp = round(34.7 + random.uniform(-0.4, 0.4), 2)
            ambient_temp = round(24.5 + random.uniform(-1.0, 1.0), 1)
            humidity = round(68.0 + random.uniform(-2.0, 2.0), 1)
            pressure = round(1012.8 + random.uniform(-0.5, 0.5), 1)
            gas_res = round(42.1 + random.uniform(-0.8, 0.8), 1)
            battery_mv = 3910 + random.randint(-20, 20)
            battery_pct = min(100, max(0, int((battery_mv - 3300) / 9.0)))
            ai_score = round(0.10 + random.uniform(0.0, 0.05), 2)
            ai_status = "normal" if ai_score < 0.50 else "warning"

            rssi = random.randint(-92, -75)
            snr = round(random.uniform(8.0, 12.0), 1)

            payload = {
                "raw_bytes": f"BEHIVE;{node_id};{brood_temp};{ambient_temp};{humidity};{pressure};{gas_res};{ai_score};{battery_mv}",
                "hive_id": node_id,
                "brood_temp": brood_temp,
                "ambient_temp": ambient_temp,
                "humidity": humidity,
                "pressure": pressure,
                "gas_resistance": gas_res,
                "ai_anomaly_score": ai_score,
                "ai_status": ai_status,
                "battery_voltage": round(battery_mv / 1000.0, 2),
                "battery_percentage": battery_pct,
                "battery_mv": battery_mv,
                "battery_pct": battery_pct,
                "rssi": rssi,
                "snr": snr,
                "signal_dbm": rssi,
                "snr_db": snr,
            }
            return payload

        return None
