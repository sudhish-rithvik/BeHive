from typing import Optional, List, Any
from pydantic import BaseModel, Field

class SensorPacket(BaseModel):
    hive_id: Optional[str] = Field(default=None, description="Hive identifier (alias for node_id)")
    node_id: Optional[str] = Field(default="BEHIVE-001", description="Node identifier")
    brood_temp: float = Field(..., description="Brood temperature in C")
    ambient_temp: Optional[float] = Field(default=30.2, description="Ambient temperature in C")
    humidity: Optional[float] = Field(default=68.0, description="Relative humidity %")
    pressure: Optional[float] = Field(default=1012.8, description="Atmospheric pressure hPa")
    gas_resistance: Optional[float] = Field(default=42.1, description="BME688 gas resistance kOhm")
    battery_mv: Optional[int] = Field(default=3910, description="Battery voltage in millivolts")
    battery_voltage: Optional[float] = Field(default=None, description="Battery voltage in volts")
    battery_pct: Optional[int] = Field(default=87, description="Battery percentage")
    battery_percentage: Optional[int] = Field(default=None, description="Battery percentage alias")
    signal_dbm: Optional[int] = Field(default=-82, description="RSSI signal in dBm")
    rssi: Optional[int] = Field(default=None, description="RSSI signal alias")
    snr: Optional[float] = Field(default=None, description="SNR in dB")
    snr_db: Optional[float] = Field(default=9.2, description="SNR in dB alias")
    ai_anomaly_score: Optional[float] = Field(default=None, description="TinyML anomaly score (0.0 to 1.0)")
    ai_score: Optional[float] = Field(default=None, description="AI score alias")
    ai_status: Optional[str] = Field(default=None, description="AI status (normal, warning, critical)")
    packet_id: Optional[str] = Field(default=None, description="Packet ID")
    gateway_id: Optional[str] = Field(default="GATEWAY-001", description="Gateway ID")

    def get_node_id(self) -> str:
        return self.hive_id or self.node_id or "BEHIVE-001"

    def get_battery_pct(self) -> int:
        if self.battery_percentage is not None:
            return self.battery_percentage
        return self.battery_pct if self.battery_pct is not None else 87

    def get_battery_mv(self) -> int:
        if self.battery_voltage is not None:
            return int(self.battery_voltage * 1000)
        return self.battery_mv if self.battery_mv is not None else 3910

    def get_rssi(self) -> int:
        if self.rssi is not None:
            return self.rssi
        return self.signal_dbm if self.signal_dbm is not None else -82

    def get_snr(self) -> float:
        if self.snr is not None:
            return self.snr
        return self.snr_db if self.snr_db is not None else 9.2

class AckRequest(BaseModel):
    operator_note: str
