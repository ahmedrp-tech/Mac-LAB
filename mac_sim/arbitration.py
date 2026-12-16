"""Deterministic arbitration core (10 ms cycle). Rules R0-R5 from the blueprint.

Evaluation order of the *deciding* rule: R0, R5, R1, R2, R3.
Ruling: R5 (silent agent) is a fault condition and is reported before the
planning-level rules R1-R3, because a silent agent means the inputs those
rules reason over are untrustworthy. R4 (cabin is advisory) never decides:
it only flags an ignored cabin request. All clamps still compose: the final
command always honours every rule that fired.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any, Dict, Optional, Tuple

from .config import CONF_GATE, INF, COMFORT_DECEL, EMERGENCY_BRAKE_MS2

RULE_TITLES = {
    "R0": "Safety veto",
    "R1": "Physical envelope is a hard limit",
    "R2": "Confidence gate",
    "R3": "Lowest speed wins",
    "R4": "Cabin is advisory",
    "R5": "Silence is a fault",
}
PRIORITY = ("R0", "R5", "R1", "R2", "R3")


@dataclass(frozen=True)
class ArbResult:
    v_cmd: float                      # km/h
    p_cmd: float                      # kW
    rule: str                         # deciding rule
    fired: Tuple[str, ...]            # every rule that applied
    veto: bool
    brake_ms2: float
    cabin_ignored: bool
    notes: Tuple[str, ...]
    clamp: str                        # human-readable clamp summary
    stop_requested: bool = False
    fallback_decel: float = 0.0
    lane_change_allowed: bool = False
    pull_over_requested: bool = False
    audio_only: bool = False
    p_limit_kw: float = 120.0
    decel_max: float = INF
    chiller: bool = False


def _fmt(x: float) -> str:
    return "inf" if x == INF else f"{x:.1f}"


class ArbitrationCore:
    def decide(self, *, v_nav: float, v_safety_max: float, v_thermal_max: float,
               p_demand: float, p_limit: float, veto: bool, min_conf_on_path: float,
               cabin_cmd: Optional[Dict[str, Any]], silent_agents: Tuple[str, ...],
               brake_ms2: float = 0.0, reliable_range_m: float = 40.0,
               v_mode_cap: float = INF) -> ArbResult:
        fired = set()
        notes = []

        v = min(v_nav, v_safety_max, v_thermal_max, v_mode_cap)       # R3
        fired.add("R3")

        p_cmd = min(p_demand, p_limit)                                # R1
        if p_demand > p_limit:
            fired.add("R1")
            notes.append(f"power clipped {p_demand:.0f} -> {p_limit:.0f} kW")

        v_gate = INF
        if min_conf_on_path < CONF_GATE:                              # R2
            v_gate = math.sqrt(2 * COMFORT_DECEL * reliable_range_m) * 3.6
            fired.add("R2")
            notes.append(f"track conf {min_conf_on_path:.2f} < {CONF_GATE:.2f}: "
                         f"speed gate {v_gate:.1f} km/h over {reliable_range_m:.0f} m")
            v = min(v, v_gate)

        if veto:                                                      # R0
            fired.add("R0")
            notes.append(f"veto: clamp to safe envelope, brake {brake_ms2:.1f} m/s2")

        if any(a != "CAB" for a in silent_agents):                                             # R5
            fired.add("R5")
            notes.append("silent agent(s): " + ",".join(a for a in silent_agents if a != "CAB"))

        cabin_ignored = cabin_cmd is not None                         # R4
        if cabin_ignored:
            notes.append(f"cabin request {cabin_cmd} ignored (advisory)")

        ordered = tuple(r for r in PRIORITY if r in fired)
        if cabin_ignored:
            ordered = ordered + ("R4",)
        clamp = (f"v: nav={_fmt(v_nav)} safety={_fmt(v_safety_max)} thermal={_fmt(v_thermal_max)} "
                 f"mode={_fmt(v_mode_cap)} gate={_fmt(v_gate)} -> {v:.1f} km/h | "
                 f"p: demand={p_demand:.1f} limit={p_limit:.1f} -> {p_cmd:.1f} kW")
        return ArbResult(v_cmd=v, p_cmd=p_cmd, rule=ordered[0], fired=ordered, veto=veto,
                         brake_ms2=brake_ms2 if veto else 0.0, cabin_ignored=cabin_ignored,
                         notes=tuple(notes), clamp=clamp)

    def cycle(self, inputs: ArbitrationInput) -> ArbResult:
        """Pure composition of all caps. Latch and watchdog state live outside core."""
        x=inputs
        veto=x.held_veto or x.veto
        p_limit=min(x.p_limit,x.fallback_power_cap)
        if x.stop_requested or veto:
            v_mode=min(x.fallback_speed_cap,0.)
        else:
            v_mode=x.fallback_speed_cap
        res=self.decide(v_nav=x.v_nav,v_safety_max=x.v_safety_max,v_thermal_max=x.v_thermal_max,
            p_demand=x.p_demand,p_limit=p_limit,veto=veto,min_conf_on_path=x.min_conf,
            cabin_cmd=x.cabin_cmd,silent_agents=x.silent_agents,brake_ms2=EMERGENCY_BRAKE_MS2 if veto else 0.,
            reliable_range_m=x.reliable_range_m,v_mode_cap=v_mode)
        notes=res.notes+x.notes
        if veto or x.stop_requested:
            res=replace(res,p_cmd=0.,clamp=res.clamp+" | propulsion request suppressed for stop")
        return replace(res,stop_requested=x.stop_requested or veto,fallback_decel=x.fallback_decel,
            lane_change_allowed=x.lane_change_approved and not x.lane_change_blocked and not veto and not x.stop_requested,
            pull_over_requested=x.pull_over_requested,audio_only=x.audio_only,p_limit_kw=p_limit,
            decel_max=x.decel_max,chiller=x.chiller,notes=notes)

@dataclass(frozen=True)
class ArbitrationInput:
    v_nav: float
    p_demand: float
    v_safety_max: float = INF
    v_thermal_max: float = INF
    p_limit: float = 120.
    veto: bool = False
    held_veto: bool = False
    min_conf: float = 1.
    reliable_range_m: float = 150.
    cabin_cmd: Optional[Dict[str, Any]] = None
    silent_agents: Tuple[str,...] = ()
    fallback_speed_cap: float = INF
    fallback_power_cap: float = INF
    stop_requested: bool = False
    fallback_decel: float = 0.
    lane_change_approved: bool = False
    lane_change_blocked: bool = False
    pull_over_requested: bool = False
    audio_only: bool = False
    decel_max: float = INF
    chiller: bool = False
    notes: Tuple[str,...] = ()
