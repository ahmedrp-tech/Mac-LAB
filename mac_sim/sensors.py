"""Value-copy sensor observations, no mutable aliases to plant truth."""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
from .plant import object_lateral

@dataclass(frozen=True)
class Observation:
    id: str
    kind: str
    dist_m: float
    lane: str
    det: Mapping[str,float]
    speed_ms: float
    lateral_m: float
    half_width: float
    lateral_speed_ms: float

@dataclass(frozen=True)
class SensorSnapshot:
    v_ms: float
    mu: float
    visibility_m: float
    health: Mapping[str,float]
    objs: tuple[Observation,...]
    n_background: int
    v2x: tuple[str,...]
    rear_gap_m: float
    same_lane_rear_gap_s: float
    lead_slow: bool
    temp_c: float
    temp_rate_c_min: float
    ac_kw: float
    lateral_m: float
    target_lateral_m: float
    footprint_model: bool


def snapshot(w):
    from .footprints import actor_shape
    return SensorSnapshot(w.v_ms,w.mu,w.visibility_m,MappingProxyType(dict(w.health)),
        tuple(Observation(o.id,o.kind,o.dist_m,o.lane,MappingProxyType(dict(o.det)),o.speed_ms,object_lateral(o),
                          actor_shape(o.footprint_kind or o.kind)[1],o.lateral_speed_ms) for o in w.objs),
        w.n_background,tuple(w.v2x),w.rear_gap_m,w.same_lane_rear_gap_s,w.lead_slow,w.temp_c,w.temp_rate_c_min,w.ac_kw,w.lateral_m,w.target_lateral_m,w.footprint_model)
