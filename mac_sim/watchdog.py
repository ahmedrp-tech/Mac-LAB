"""Heartbeat watchdog, mode ladder and the fallback matrix from the blueprint."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .core import INF, Mode

from .config import *


class Watchdog:
    def __init__(self, on_transition: Optional[Callable[[int, Mode, Mode, str], None]] = None,
                 *, expected_at_start: Iterable[str] = ()):
        self.last_beat: Dict[str, int] = {}
        self.expected_at_start = frozenset(expected_at_start)
        self.mode = Mode.NOMINAL
        self.transitions: List[Tuple[int, Mode, Mode, str]] = []
        self.last_fault_ms: Optional[int] = None
        self.on_transition = on_transition

    def beat(self, agent: str, t_ms: int) -> None:
        if agent not in TIMEOUT_MS or type(t_ms) is not int or t_ms < 0 or t_ms < self.last_beat.get(agent, -1):
            raise ValueError('invalid or backwards heartbeat')
        self.last_beat[agent] = t_ms

    def _timed_out(self, agent: str, now_ms: int) -> bool:
        # Tick zero is the deadline reference for a never-started agent.
        reference = self.last_beat.get(agent, 0 if agent in self.expected_at_start else None)
        return reference is not None and now_ms - reference >= TIMEOUT_MS[agent]

    def silent(self, now_ms: int) -> Tuple[str, ...]:
        return tuple(sorted(a for a in TIMEOUT_MS if self._timed_out(a, now_ms)))

    def hw_tripped(self, now_ms: int) -> bool:
        return self._timed_out("SAF", now_ms)

    def _set(self, mode: Mode, reason: str, t_ms: int) -> None:
        old, self.mode = self.mode, mode
        self.transitions.append((t_ms, old, mode, reason))
        if self.on_transition:
            self.on_transition(t_ms, old, mode, reason)

    def escalate(self, mode: Mode, reason: str, t_ms: int) -> None:
        if mode == Mode.NOMINAL:
            return
        self.last_fault_ms = t_ms
        if mode > self.mode:
            self._set(mode, reason, t_ms)

    def try_recover(self, now_ms: int, clear_ms: int = RECOVERY_CLEAR_MS) -> bool:
        if self.mode in (Mode.NOMINAL, Mode.SAFE_STOP):
            return False                       # safe stop: service only
        if self.last_fault_ms is not None and now_ms - self.last_fault_ms >= clear_ms:
            self._set(Mode.NOMINAL, f"faults clear for {clear_ms / 1000:.0f} s", now_ms)
            return True
        return False


@dataclass
class FallbackState:
    silent: Tuple[str, ...]
    v_cap: float = INF            # km/h cap applied by the mode
    p_cap_kw: float = INF
    v_target: Optional[float] = None   # set when a stop manoeuvre is commanded
    decel: float = 0.0
    lane_change_blocked: bool = False
    pull_over_requested: bool = False
    audio_only: bool = False


class FallbackManager:
    """Maps detected faults to the blueprint's fallback matrix."""

    def __init__(self, wd: Watchdog, cruise_kmh: float):
        self.wd = wd
        self.cruise_kmh = cruise_kmh
        self.since: Dict[str, int] = {}

    def evaluate(self, now: int, health: Dict[str, float], temp_c: float) -> FallbackState:
        wd = self.wd
        silent = wd.silent(now)
        for a in list(self.since):
            if a not in silent:
                del self.since[a]
        for a in silent:
            self.since.setdefault(a, now)
        st = FallbackState(silent=tuple(a for a in silent if a != "CAB"), audio_only="CAB" in silent)
        fault = False

        bad = sorted(m for m, h in health.items() if h < SENSOR_HEALTH_MIN)
        if len(bad) == 1:                                   # single sensor loss
            st.v_cap = SINGLE_SENSOR_SPEED_FRACTION * self.cruise_kmh
            wd.escalate(Mode.DEGRADED, f"{bad[0]} confidence < 0.5 (re-weight, cap -20%)", now)
            fault = True
        elif len(bad) >= 2:                                 # radar only
            st.v_cap = MULTI_SENSOR_SPEED_KMH
            st.lane_change_blocked = True
            st.pull_over_requested = 'camera' in bad and 'lidar' in bad
            if st.pull_over_requested:
                st.v_target, st.decel = 0.0, 2.0
                wd.escalate(Mode.MINIMAL_RISK, 'camera + lidar loss: request pull-over; stop in lane if unsafe', now)
            else:
                wd.escalate(Mode.DEGRADED, f"{'+'.join(bad)} lost (cap 50 km/h, no lane changes)", now)
            fault = True

        if "SAF" in silent:                                 # watchdog takes the brake path
            wd.escalate(Mode.SAFE_STOP, "Safety agent silent: hardware watchdog brake path", now)
            st.v_target, st.decel = 0.0, 3.0
            fault = True
        if "PER" in silent:
            st.lane_change_blocked = True
            wd.escalate(Mode.DEGRADED, "Perception timeout: hold last state", now)
            fault = True
            if now - self.since["PER"] >= PER_HOLD_MS:
                wd.escalate(Mode.SAFE_STOP, "Perception timeout > 0.5 s: stop in lane", now)
                st.v_target, st.decel = 0.0, 3.0
        if "NAV" in silent:
            st.lane_change_blocked = True
            wd.escalate(Mode.DEGRADED, "Navigation timeout (3 missed heartbeats): hold last path", now)
            fault = True
            if now - self.since["NAV"] >= NAV_HOLD_MS:
                wd.escalate(Mode.MINIMAL_RISK, "Navigation hold expired: decelerate to shoulder", now)
                if st.v_target is None:
                    st.v_target, st.decel = 0.0, 2.0
        if "DYN" in silent:
            st.v_cap, st.p_cap_kw = min(st.v_cap, DYN_TIMEOUT_SPEED_KMH), min(st.p_cap_kw, DYN_TIMEOUT_POWER_FRACTION * P_NOMINAL_KW)
            st.v_target, st.decel = 0.0, max(st.decel,2.0)
            st.lane_change_blocked = True
            wd.escalate(Mode.MINIMAL_RISK, "Dynamics timeout: 30% power, 60 km/h, controlled stop", now)
            fault = True
        if temp_c >= PACK_STOP_C:
            wd.escalate(Mode.MINIMAL_RISK, f"pack {temp_c:.0f} C >= {PACK_STOP_C:.0f} C: minimal-risk stop", now)
            if st.v_target is None:
                st.v_target, st.decel = 0.0, 2.0
            fault = True
        if wd.mode >= Mode.SAFE_STOP:
            st.v_target, st.decel = 0.0, max(st.decel,3.0)
            st.lane_change_blocked = True
        if wd.mode == Mode.MINIMAL_RISK:
            st.v_target, st.decel = 0.0, max(st.decel,2.0)
            st.lane_change_blocked = True

        if not fault and wd.mode in (Mode.DEGRADED, Mode.MINIMAL_RISK):
            wd.try_recover(now)
        return st
