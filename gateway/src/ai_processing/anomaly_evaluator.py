from typing import Dict, Any

class AnomalyEvaluator:
    """
    Gateway-side AI evaluation layer.
    Processes TinyML anomaly score from node and performs secondary threshold verification.
    """

    @staticmethod
    def evaluate(telemetry: Dict[str, Any]) -> Dict[str, Any]:
        brood_temp = telemetry.get("brood_temp", 34.7)
        score = telemetry.get("ai_anomaly_score")

        if score is None:
            score = round(abs(brood_temp - 34.6) / 3.0, 2)
            telemetry["ai_anomaly_score"] = score
            telemetry["ai_score"] = score

        if score >= 0.70 or brood_temp < 32.0 or brood_temp > 37.0:
            status = "critical"
        elif score >= 0.50 or brood_temp < 33.5 or brood_temp > 35.8:
            status = "warning"
        else:
            status = "normal"

        telemetry["ai_status"] = status
        return telemetry
