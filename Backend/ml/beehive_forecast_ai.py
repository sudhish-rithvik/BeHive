"""
BeHive AI Forecast Model — PLACEHOLDER / STUB

The real trained model lives in Backend/ml/beehive.ipynb.
This stub keeps the API runnable for demos. Replace
predict_future_temperatures() with the exported notebook model
when you are ready for real forecasts.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Any


class BeehiveForecastAI:
    """Dummy forecast so the API stays runnable without the notebook weights."""

    def __init__(self):
        self.model_version = "BeHive AI v1.0 (STUB — see Backend/ml/beehive.ipynb)"

    def predict_future_temperatures(
        self, history: List[Dict[str, Any]], horizons_hours: List[int] = None
    ) -> Dict[str, Any]:
        if horizons_hours is None:
            horizons_hours = [1, 3, 6, 12, 24]

        now = datetime.utcnow()
        dummy_temps = {1: 34.7, 3: 34.7, 6: 34.7, 12: 34.7, 24: 34.7}

        predictions = []
        for h in horizons_hours:
            target_time = now + timedelta(hours=h)
            temp = dummy_temps.get(h, 34.7)
            predictions.append({
                "horizon_hours": h,
                "forecast_time": target_time.strftime("%Y-%m-%d %H:00 UTC"),
                "predicted_temp_c": temp,
                "confidence_lower_c": round(temp - 0.5, 2),
                "confidence_upper_c": round(temp + 0.5, 2),
                "trend": "Stub — not real",
                "note": "DUMMY VALUE — real model in Backend/ml/beehive.ipynb",
            })

        return {
            "model_version": self.model_version,
            "is_stub": True,
            "stub_notice": "Placeholder. Real AI predictions come from Backend/ml/beehive.ipynb.",
            "current_brood_temp": history[-1]["brood_temp"] if history else 34.7,
            "colony_health_score": None,
            "predicted_status": "Stub",
            "forecast_horizons": predictions,
            "recommendation": "Placeholder — integrate Backend/ml/beehive.ipynb for real forecasts.",
        }


beehive_ai = BeehiveForecastAI()
