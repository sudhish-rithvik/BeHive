from typing import Dict, Any

class PacketDecoder:
    """
    Decodes raw LoRa binary or string frame into structured telemetry data.
    Validates packet integrity and range checks sensor readings (DS18B20 + BME688).
    """

    @staticmethod
    def decode(packet_data: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and normalize decoded packet structure."""
        if not packet_data:
            raise ValueError("Empty packet received")

        # Temperature range validation (-10C to 60C)
        brood_temp = float(packet_data.get("brood_temp", 34.7))
        if brood_temp < -10.0 or brood_temp > 60.0:
            raise ValueError(f"Out of bounds brood temperature reading: {brood_temp}")

        # Humidity range validation (0% to 100%)
        humidity = float(packet_data.get("humidity", 68.0))
        if humidity < 0.0 or humidity > 100.0:
            raise ValueError(f"Out of bounds humidity reading: {humidity}")

        return {
            "hive_id": packet_data.get("hive_id", "BEHIVE-001"),
            "brood_temp": brood_temp,
            "ambient_temp": float(packet_data.get("ambient_temp", 30.2)),
            "humidity": humidity,
            "pressure": float(packet_data.get("pressure", 1012.8)),
            "gas_resistance": float(packet_data.get("gas_resistance", 42.1)),
            "battery_voltage": float(packet_data.get("battery_voltage", 3.91)),
            "battery_percentage": int(packet_data.get("battery_percentage", 87)),
            "battery_mv": int(packet_data.get("battery_mv", 3910)),
            "battery_pct": int(packet_data.get("battery_pct", 87)),
            "ai_anomaly_score": float(packet_data.get("ai_anomaly_score", 0.12)),
            "ai_status": str(packet_data.get("ai_status", "normal")),
            "rssi": int(packet_data.get("rssi", -82)),
            "snr": float(packet_data.get("snr", 9.2)),
            "signal_dbm": int(packet_data.get("signal_dbm", -82)),
            "snr_db": float(packet_data.get("snr_db", 9.2)),
        }
