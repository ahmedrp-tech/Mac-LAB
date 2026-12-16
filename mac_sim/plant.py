"""Simplified longitudinal / lateral plant. Only engine and plant mutate truth."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import math
from .config import *
from .footprints import EGO_HALF_LENGTH,EGO_HALF_WIDTH,actor_shape,swept_contact

@dataclass
class Obj:
    id: str
    kind: str
    dist_m: float
    lane: str = "ego"                       # ego | left | right | crosswalk
    det: Dict[str, float] = field(default_factory=dict)   # per-sensor detection likelihood
    conf: float = 0.0                       # legacy field; confidence now lives in bus observations
    lat_m: Optional[float] = None
    speed_ms: float = 0.0
    lateral_speed_ms: float = 0.0
    footprint_kind: Optional[str] = None

    def __post_init__(self):
        validate_object(self)


@dataclass
class WorldState:
    """Physical truth and environment. The plant/engine own mutable state."""
    v_ms: float
    mu: float = 0.8
    visibility_m: float = 1000.0
    health: Dict[str, float] = field(default_factory=lambda: {"camera": 0.92, "lidar": 0.95, "radar": 0.97})
    objs: List[Obj] = field(default_factory=list)
    n_background: int = 0
    v2x: List[str] = field(default_factory=list)
    rear_gap_m: float = 200.0               # adjacent (left) lane gap behind
    same_lane_rear_gap_s: float = 3.0
    lead_slow: bool = False
    temp_c: float = 44.0
    cool_c_min: float = 3.108               # cooling capacity; rate = 0.0818*P - cool
    chiller: bool = False
    ac_kw: float = 1.2
    regen_soc_cap_kw: float = 60.0
    regen_cap_kw: float = 60.0
    # actuation state (written by independent controller, integrated by the plant)
    decel_target: float = 0.0
    accel_target: float = 0.0
    jerk: float = 1.5
    decel: float = 0.0
    p_kw: float = 0.0
    regen_kw: float = 0.0
    temp_rate_c_min: float = 0.0

    position_m: float = 0.0
    lateral_m: float = 0.0
    target_lateral_m: float = 0.0
    collision: bool = False
    energy_used_kwh: float = 0.0
    energy_recovered_kwh: float = 0.0
    actual_accel_ms2: float = 0.0
    rain_intensity: float = 0.0
    footprint_model: bool = False

    def __post_init__(self):
        validate_world(self)

def validate_object(o):
    if not math.isfinite(o.dist_m) or not math.isfinite(o.speed_ms) or o.speed_ms < 0:
        raise ValueError('invalid obstacle distance/speed')
    if o.lane not in ('ego','left','right','crosswalk'):
        raise ValueError('invalid obstacle lane')
    if o.lat_m is not None and not math.isfinite(o.lat_m):
        raise ValueError('invalid lateral position')
    if not math.isfinite(o.lateral_speed_ms): raise ValueError('invalid lateral speed')
    if any(not math.isfinite(x) or not 0 <= x <= 1 for x in o.det.values()):
        raise ValueError('invalid detection likelihood')


def validate_world(w):
    for name in ('v_ms','mu','visibility_m','temp_c','rear_gap_m','same_lane_rear_gap_s','cool_c_min','regen_soc_cap_kw','ac_kw','position_m','lateral_m','target_lateral_m'):
        if not math.isfinite(getattr(w,name)):
            raise ValueError(f'nonfinite {name}')
    if w.mu <= 0 or w.v_ms < 0 or w.visibility_m < 0 or w.rear_gap_m < 0 or w.same_lane_rear_gap_s < 0 or w.cool_c_min < 0 or w.regen_soc_cap_kw < 0 or w.ac_kw < 0:
        raise ValueError('invalid physical input')
    if not math.isfinite(w.rain_intensity) or not 0 <= w.rain_intensity <= 1:
        raise ValueError('invalid rain intensity')
    if set(w.health) != {'camera','lidar','radar'} or any(not math.isfinite(x) or not 0 <= x <= 1 for x in w.health.values()):
        raise ValueError('invalid sensor health')
    for o in w.objs:
        validate_object(o)
    if len({o.id for o in w.objs}) != len(w.objs):
        raise ValueError('duplicate object ID')


def p_cruise_kw(v_ms,aux_kw=2.0):
    return K1*v_ms**3+K2*v_ms+aux_kw


def stop_dist_m(v_ms,mu):
    if not math.isfinite(mu) or mu<=0 or not math.isfinite(v_ms) or v_ms<0:
        raise ValueError('invalid friction or speed')
    a=min(EMERGENCY_BRAKE_MS2,FRICTION_UTILIZATION*mu*G)
    # Conservative allowance for controller reaction and brake ramp.
    return v_ms**2/(2*a)+REACTION_S*v_ms


def object_lateral(o):
    return o.lat_m if o.lat_m is not None else {'ego':0.,'left':-LANE_WIDTH_M,'right':LANE_WIDTH_M,'crosswalk':0.}[o.lane]


def in_path(o,lateral_m,footprints=False):
    if footprints:
        return abs(object_lateral(o)-lateral_m)<=EGO_HALF_WIDTH+actor_shape(o.footprint_kind or o.kind)[1]
    # Crosswalk actors are roadside until explicitly moved into a driving lane.
    return o.lane != 'crosswalk' and abs(object_lateral(o)-lateral_m)<VEHICLE_WIDTH_M


def ttc_s(gap,ego_v,obj_v):
    if gap<=0:
        return 0.0
    closing=ego_v-obj_v
    return gap/closing if closing>0 else INF


def update_power(w):
    base=p_cruise_kw(w.v_ms,BASE_AUX_KW+w.ac_kw)
    regen=extra=0.
    if w.decel>0.01 and w.v_ms>0.1:
        regen=min(w.regen_cap_kw,REGEN_EFFICIENCY*MASS_KG*w.decel*w.v_ms/1000.)
    elif w.accel_target>0 and w.v_ms>0:
        extra=MASS_KG*w.accel_target*w.v_ms/1000./DRIVE_EFFICIENCY
    w.regen_kw,w.p_kw=regen,base+extra-regen
    w.temp_rate_c_min=THERMAL_HEAT_C_MIN_PER_KW*max(w.p_kw,0.)-(w.cool_c_min+(CHILLER_COOLING_C_MIN if w.chiller else 0.))


def step(w,dt=PLANT_STEP_S):
    if not math.isfinite(dt) or dt<=0:
        raise ValueError('invalid dt')
    old_v=w.v_ms
    old_lat=w.lateral_m
    cap=FRICTION_UTILIZATION*w.mu*G
    target=min(max(w.decel_target,0.),cap)
    if target>w.decel:
        w.decel=min(target,w.decel+w.jerk*dt)
    else:
        w.decel=max(target,w.decel-max(w.jerk,5.)*dt)
    w.decel=min(w.decel,cap)
    if w.collision:
        w.v_ms=0.
    elif w.decel>0:
        w.v_ms=max(0.,w.v_ms-w.decel*dt)
    else:
        w.v_ms+=max(0.,w.accel_target)*dt
    travel=(old_v+w.v_ms)*0.5*dt
    if w.collision:
        travel=0.
    w.position_m+=travel
    if w.v_ms>STOP_SPEED_MS and not w.collision:
        delta=w.target_lateral_m-w.lateral_m
        w.lateral_m+=math.copysign(min(abs(delta),LANE_WIDTH_M/(LANE_CHANGE_MS/1000)*dt),delta)
    for o in w.objs:
        previous=o.dist_m
        old_actor_lateral=object_lateral(o)
        o.dist_m+=o.speed_ms*dt-travel
        if w.footprint_model:
            if o.lateral_speed_ms: o.lat_m=old_actor_lateral+o.lateral_speed_ms*dt
            half_length,half_width=actor_shape(o.footprint_kind or o.kind)
            extent=EGO_HALF_LENGTH+half_length
            if swept_contact(previous+extent,o.dist_m+extent,old_actor_lateral-old_lat,
                             object_lateral(o)-w.lateral_m,half_length,half_width):
                w.collision=True
            continue
        overlap=in_path(o,old_lat) or in_path(o,w.lateral_m)
        # Gap is bumper-to-bumper; detect a crossing in either direction.
        if overlap and (previous==0 or o.dist_m==0 or previous*o.dist_m<0):
            w.collision=True
            o.dist_m=0.
    if w.collision:
        w.v_ms=0.
        w.accel_target=0.
    w.actual_accel_ms2=(w.v_ms-old_v)/dt
    update_power(w)
    w.energy_used_kwh+=max(0.,w.p_kw)*dt/3600.
    w.energy_recovered_kwh+=w.regen_kw*dt/3600.
    w.temp_c=max(TEMPERATURE_FLOOR_C,w.temp_c+w.temp_rate_c_min/60.*dt)
