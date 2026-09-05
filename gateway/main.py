"""
BeHive Raspberry Pi LoRa Gateway Daemon
Receives LoRa telemetry packets from ESP32-C3 sensor nodes, decodes payload,
attaches metadata (RSSI, SNR, timestamp, gateway ID), and forwards structured telemetry
to the backend ingestion service.
"""

import sys
import os
import time

# Ensure gateway package root is in python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.lora_receiver.receiver import LoRaReceiver
from src.packet_decoder.decoder import PacketDecoder
from src.telemetry_processor.processor import TelemetryProcessor
from src.ai_processing.anomaly_evaluator import AnomalyEvaluator
from src.backend_client.client import BackendClient
from config.config import GATEWAY_ID, BACKEND_URL, RETRY_INTERVAL_SEC

def run_gateway():
    print("=" * 65)
    print(f"BeHive Raspberry Pi LoRa Gateway Service ({GATEWAY_ID})")
    print(f"Target Backend API: {BACKEND_URL}")
    print("=" * 65)

    receiver = LoRaReceiver()
    processor = TelemetryProcessor(gateway_id=GATEWAY_ID)
    client = BackendClient(backend_url=BACKEND_URL)

    receiver.start()
    packet_count = 0

    try:
        while True:
            packet = receiver.receive_packet()
            if packet:
                try:
                    # 1. Decode packet
                    decoded = PacketDecoder.decode(packet)
                    # 2. Enrich telemetry
                    enriched = processor.process(decoded)
                    # 3. Gateway AI anomaly check
                    processed = AnomalyEvaluator.evaluate(enriched)
                    # 4. Upload to Backend API
                    sent = client.send_telemetry(processed)
                    packet_count += 1
                    status_str = "UPLOADED" if sent else "QUEUED_OFFLINE"
                    print(f"[{status_str}] Pkt #{packet_count} | Node: {processed['hive_id']} | "
                          f"Brood: {processed['brood_temp']}°C | Status: {processed['ai_status'].upper()} | "
                          f"RSSI: {processed['rssi']} dBm")
                except ValueError as val_err:
                    print(f"[Packet Skipped] {val_err}")
                except Exception as err:
                    print(f"[Processing Error] {err}")

            time.sleep(RETRY_INTERVAL_SEC)
    except KeyboardInterrupt:
        print("\nStopping BeHive Gateway service...")
    finally:
        receiver.stop()

if __name__ == "__main__":
    run_gateway()
