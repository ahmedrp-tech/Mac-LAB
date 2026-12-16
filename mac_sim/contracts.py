"""Immutable sensor and message boundaries. TypedDict schemas document wire keys.
Payloads are recursively frozen at publication; publisher and required fields checked.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import TypedDict, NotRequired, Mapping, Any
from types import MappingProxyType
import math

class WorldPayload(TypedDict):
    n_tracks: int
    tracks: tuple
    min_conf_on_path: float
    reliable_range_m: float
    nearest_ego_m: float | None
    nearest_speed_ms: float
    plan_range_m: float | None
    crosswalk_ped_m: float | None
    health: Mapping[str, float]
    v2x: tuple
    visibility_m: float
    rear_gap_s: float
    lead_slow: bool
    path_tracks: tuple
    adjacent_tracks: tuple

class HazardPayload(TypedDict):
    event: str
    id: str
    kind: str
    d: float
    conf: float

class PlanPayload(TypedDict):
    maneuver: str
    v_kmh: float
    overtake: bool
    note: str
    p_req_kw: float
    reroute: NotRequired[str]
    eta_s: NotRequired[int]
    lane_change_in_m: NotRequired[float]
    rest_area_km: NotRequired[float]

class LimitsPayload(TypedDict):
    p_max: float
    v_thermal_max: float
    reason: str
    ac_shed_kw: float
    forecast_c: float
    chiller: bool

class SafetyPayload(TypedDict):
    veto: bool
    v_max: float
    brake_ms2: float
    decel_max: float
    lane_change: str
    reason: str
    margin_m: float
    margin_ok: bool
    defer_s: float
    constraint: bool
    fresh: bool
    ttc_s: float
    perception_seq: int

class CabinPayload(TypedDict):
    hud: str
    voice: str
    hazard_lights: bool
    soft_pref: Mapping[str, Any] | None
    ac_kw: float

Payload = WorldPayload | HazardPayload | PlanPayload | LimitsPayload | SafetyPayload | CabinPayload
SCHEMAS = {"world.state": WorldPayload, "hazard.event": HazardPayload, "plan.proposal": PlanPayload,
           "limits.envelope": LimitsPayload, "safety.decision": SafetyPayload, "cabin.advisory": CabinPayload}

def freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({k: freeze(v) for k,v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze(v) for v in value)
    if value is None or isinstance(value, (str, bool, int, float)):
        if isinstance(value, float) and math.isnan(value):
            raise ValueError('NaN payload')
        return value
    raise TypeError(f'Unsupported payload type {type(value).__name__}')

def validate_payload(topic: str, payload: Mapping) -> None:
    # TypedDict annotations under postponed evaluation can misclassify NotRequired;
    # optional plan metadata is enumerated explicitly.
    required = set(SCHEMAS[topic].__annotations__)
    if topic == 'plan.proposal':
        required -= {'reroute','eta_s','lane_change_in_m','rest_area_km'}
    missing = required - payload.keys()
    if missing:
        raise ValueError(f'{topic}: missing {sorted(missing)}')
    for key in ('v_kmh','p_req_kw','p_max','v_thermal_max','v_max','brake_ms2','reliable_range_m','decel_max'):
        if key in payload:
            v = payload[key]
            if isinstance(v,bool) or not isinstance(v,(int,float)) or v < 0 or math.isnan(v):
                raise ValueError(f'{topic}: invalid {key}')
            if key in ('v_kmh','p_req_kw','p_max','brake_ms2','reliable_range_m') and not math.isfinite(v):
                raise ValueError(f'{topic}: nonfinite {key}')
    def number(value, name, *, nonnegative=False, finite=True):
        if isinstance(value,bool) or not isinstance(value,(int,float)) or math.isnan(value) or (finite and not math.isfinite(value)) or (nonnegative and value<0):
            raise ValueError(f'{topic}: invalid {name}')
    for key in ('min_conf_on_path','conf'):
        if key in payload:
            number(payload[key],key,nonnegative=True)
            if payload[key]>1:
                raise ValueError(f'{topic}: invalid confidence')
    for key in ('nearest_ego_m','plan_range_m','crosswalk_ped_m'):
        if key in payload and payload[key] is not None:
            number(payload[key],key,nonnegative=True)
    for key in ('nearest_speed_ms','visibility_m','rear_gap_s','ac_shed_kw','ac_kw','defer_s'):
        if key in payload:
            number(payload[key],key,nonnegative=True)
    for key in ('d','forecast_c'):
        if key in payload:
            number(payload[key],key)
    for key in ('margin_m','ttc_s'):
        if key in payload:
            number(payload[key],key,finite=False,nonnegative=key=='ttc_s')
    for key in ('n_tracks','perception_seq'):
        if key in payload and (type(payload[key]) is not int or payload[key]<0):
            raise ValueError(f'{topic}: invalid {key}')
    for key in ('event','id','kind','maneuver','note','reason','lane_change','hud','voice'):
        if key in payload and not isinstance(payload[key],str):
            raise ValueError(f'{topic}: invalid {key}')
    if topic=='world.state':
        health=payload['health']
        if not isinstance(health,Mapping) or set(health)!={'camera','lidar','radar'}:
            raise ValueError('invalid sensor health mapping')
        for name,value in health.items():
            number(value,name,nonnegative=True)
            if value>1: raise ValueError('sensor health exceeds 1')
        if not isinstance(payload['v2x'],(tuple,list)) or not all(isinstance(x,str) for x in payload['v2x']):
            raise ValueError('invalid V2X messages')
        for name,width in (('tracks',4),('path_tracks',4),('adjacent_tracks',5)):
            seq=payload[name]
            if not isinstance(seq,(list,tuple)):
                raise ValueError(f'invalid {name}')
            for row in seq:
                if not isinstance(row,(tuple,list)) or len(row)!=width or not isinstance(row[0],str):
                    raise ValueError(f'invalid {name} row')
                if name=='tracks':
                    if not isinstance(row[1],str): raise ValueError('invalid track kind')
                    number(row[2],'track gap');number(row[3],'track confidence',nonnegative=True)
                else:
                    number(row[1],'track gap');number(row[2],'track speed',nonnegative=True);number(row[3],'track confidence',nonnegative=True)
                    if width==5: number(row[4],'lateral position')
                if row[3]>1: raise ValueError('track confidence exceeds 1')
    if topic=='plan.proposal' and payload['maneuver'] not in ('keep_lane','lane_change_left','overtake_left','keep_right','return_center'):
        raise ValueError('unknown maneuver')
    if topic=='safety.decision' and payload['lane_change'] not in ('none','approved','denied','deferred','blocked'):
        raise ValueError('unknown lane decision')
    if topic=='cabin.advisory' and payload['soft_pref'] is not None and not isinstance(payload['soft_pref'],Mapping):
        raise ValueError('invalid cabin advisory')
    for key in ('veto','fresh','margin_ok','constraint','chiller','overtake','hazard_lights','lead_slow'):
        if key in payload and type(payload[key]) is not bool:
            raise ValueError(f'{topic}: invalid {key}')

@dataclass(frozen=True)
class Message:
    topic: str
    sender: str
    seq: int
    t_ms: int
    confidence: float
    ttl_ms: int
    payload: Mapping[str, Any]
    deliver_ms: int = 0
    def age(self, now_ms: int) -> int:
        return now_ms - self.t_ms
    def expired(self, now_ms: int) -> bool:
        return self.age(now_ms) > self.ttl_ms

@dataclass(frozen=True)
class Drop:
    topic: str
    seq: int
    sender: str
    age_ms: int
    ttl_ms: int
    at_ms: int
    where: str
