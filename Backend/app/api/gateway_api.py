from fastapi import APIRouter, Depends
from ..schemas.telemetry_schemas import SensorPacket
from ..services.database import require_api_key
from ..services.telemetry_service import process_telemetry_ingestion

router = APIRouter(tags=["Gateway Ingestion"])

@router.post("/api/v1/telemetry", dependencies=[Depends(require_api_key)])
def gateway_telemetry_v1(packet: SensorPacket):
    """Gateway API: Upload validated telemetry from Raspberry Pi Gateway."""
    return process_telemetry_ingestion(packet)

@router.post("/api/telemetry/ingest", dependencies=[Depends(require_api_key)])
def legacy_telemetry_ingest(packet: SensorPacket):
    """Legacy Gateway API endpoint for backwards compatibility."""
    return process_telemetry_ingestion(packet)
