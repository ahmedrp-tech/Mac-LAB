from .base import Agent
from ..config import *
from typing import Optional

class DynamicsAgent(Agent):
    id = "DYN"

    def __init__(self) -> None:
        super().__init__()
        self.derated = False
        self.hot_since: Optional[int] = None

    def step(self, w, bus, now: int) -> None:
        forecast = w.temp_c + w.temp_rate_c_min * THERMAL_FORECAST_MIN         # four-minute forecast
        if not self.derated:
            if forecast >= DERATE_FORECAST_C:
                self.hot_since = now if self.hot_since is None else self.hot_since
                if now - self.hot_since >= DERATE_CONFIRM_MS:
                    self.derated = True
            else:
                self.hot_since = None
        bus.publish("limits.envelope", "DYN", {
            "p_max": DERATE_P_KW if self.derated else P_NOMINAL_KW,
            "v_thermal_max": DERATE_V_KMH if self.derated else INF,
            "reason": "thermal" if self.derated else "nominal",
            "ac_shed_kw": DEFAULT_AC_KW if self.derated else 0.0, "forecast_c": round(forecast, 1), "chiller": self.derated,
        }, 1.0, now)

