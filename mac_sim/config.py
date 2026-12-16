"""SI units unless named otherwise. Original prototype constants retained;
calibrated rather than vehicle-validated. See docs/physics.md.
"""
from dataclasses import dataclass
from enum import IntEnum
from typing import Dict, Optional

INF = float("inf")
G = 9.81
ARBITRATION_CYCLE_MS = 10
MIN_MARGIN_M = 15.0          # minimum safety buffer (blueprint scenario A)
CONF_GATE = 0.60             # R2 confidence gate
P_NOMINAL_KW = 120.0         # nominal pack power limit
MASS_KG = 2100.0


class Mode(IntEnum):
    """Fallback ladder, in escalation order."""
    NOMINAL = 0
    DEGRADED = 1
    MINIMAL_RISK = 2
    SAFE_STOP = 3

    @property
    def label(self) -> str:
        return {0: "Nominal", 1: "Degraded", 2: "Minimal-risk maneuver", 3: "Safe stop"}[int(self)]


@dataclass(frozen=True)
class AgentSpec:
    id: str
    name: str
    tier: int
    hz: int
    budget_ms: int


AGENT_SPECS: Dict[str, AgentSpec] = {
    "SAF": AgentSpec("SAF", "Safety & Risk Arbitration", 0, 100, 8),
    "PER": AgentSpec("PER", "Perception & Sensor Fusion", 1, 30, 25),
    "DYN": AgentSpec("DYN", "Vehicle Dynamics, Energy & Thermal", 1, 100, 10),
    "NAV": AgentSpec("NAV", "Navigation & Trajectory Planning", 2, 10, 60),
    "CAB": AgentSpec("CAB", "Cabin & Co-Pilot Experience", 3, 5, 120),
}


@dataclass(frozen=True)
class TopicSpec:
    name: str
    publisher: str
    rate_hz: Optional[int]   # None = on event
    ttl_ms: int


TOPICS: Dict[str, TopicSpec] = {
    "world.state": TopicSpec("world.state", "PER", 30, 66),
    "hazard.event": TopicSpec("hazard.event", "PER", None, 100),
    "plan.proposal": TopicSpec("plan.proposal", "NAV", 10, 200),
    "limits.envelope": TopicSpec("limits.envelope", "DYN", 100, 20),
    "safety.decision": TopicSpec("safety.decision", "SAF", 100, 20),
    "cabin.advisory": TopicSpec("cabin.advisory", "CAB", 5, 400),
}



# Original model constants (source: supplied agents.py/watchdog.py).
SENSOR_RANGE_M = 150.0
K1, K2 = 8.483e-4, 0.1375
DERATE_CONFIRM_MS = 40
DERATE_P_KW = 48.0
DERATE_V_KMH = 100.0
NAV_REPLAN_DEBOUNCE_MS = 6500
LANE_CHANGE_MS = 3500
TIMEOUT_MS = {"SAF": 20, "PER": 100, "DYN": 100, "NAV": 300, "CAB": 1000}
NAV_HOLD_MS = 2000
PER_HOLD_MS = 500
RECOVERY_CLEAR_MS = 5000
PACK_STOP_C = 58.0
COMFORT_DECEL = 3.0
EMERGENCY_BRAKE_MS2 = 3.8
# New explicit modeling assumptions, not claimed as blueprint values.
TTC_TRIGGER_S = 3.0
TTC_RELEASE_S = 4.0
VETO_RELEASE_MARGIN_M = 20.0
REACTION_S = 0.2
FRICTION_UTILIZATION = 0.97
REACTION_BUDGET_MS = 50.0
PLANT_STEP_S = 0.001
LANE_WIDTH_M = 3.6
VEHICLE_WIDTH_M = 1.9
STOP_SPEED_MS = 0.05
QUEUE_CAPACITY = 512

# Original prototype model coefficients and policy caps.
SENSOR_HEALTH_MIN = 0.5
THERMAL_FORECAST_MIN = 4.0
DERATE_FORECAST_C = 55.0
CHILLER_COOLING_C_MIN = 2.9
THERMAL_HEAT_C_MIN_PER_KW = 0.0818
TEMPERATURE_FLOOR_C = 30.0
REGEN_EFFICIENCY = 0.7
DRIVE_EFFICIENCY = 0.92
BASE_AUX_KW = 0.8
DEFAULT_AC_KW = 1.2
LOW_GRIP_MU = 0.5
LOW_GRIP_REGEN_KW = 15.0
COMFORT_JERK_MS3 = 1.5
EMERGENCY_JERK_MS3 = 20.0
COMFORT_BRAKE_MS2 = 2.0
SAFE_STOP_BRAKE_MS2 = 3.0
MAX_ACCEL_MS2 = 0.8
DYN_TIMEOUT_POWER_FRACTION = 0.3
DYN_TIMEOUT_SPEED_KMH = 60.0
SINGLE_SENSOR_SPEED_FRACTION = 0.8
MULTI_SENSOR_SPEED_KMH = 50.0
CROSSWALK_SPEED_KMH = 30.0
CROSSWALK_RANGE_M = 40.0
REAR_GAP_REFERENCE_MU = 0.8
REAR_GAP_COMFORT_S = 2.0
REAR_GAP_BRAKE_CAP_MS2 = 0.8
