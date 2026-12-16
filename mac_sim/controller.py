"""Independent actuator path. Does not call any specialist agent."""
from .config import *
from .plant import p_cruise_kw


def apply_command(w,cmd,plan,cabin=None):
    w.regen_cap_kw=min(w.regen_soc_cap_kw,LOW_GRIP_REGEN_KW if w.mu<LOW_GRIP_MU else INF)
    w.chiller=cmd.chiller
    # Cabin cannot change drive commands. Thermal shedding is authorized by DYN.
    if cmd.chiller and cabin is not None:
        w.ac_kw=min(w.ac_kw,cabin['ac_kw'])
    err=w.v_ms*3.6-cmd.v_cmd
    w.decel_target=w.accel_target=0.
    if cmd.veto:
        w.decel_target=cmd.brake_ms2
        w.jerk=EMERGENCY_JERK_MS3
    elif cmd.stop_requested:
        w.decel_target=max(cmd.fallback_decel,COMFORT_BRAKE_MS2)
        w.jerk=EMERGENCY_JERK_MS3 if cmd.fallback_decel>=SAFE_STOP_BRAKE_MS2 else COMFORT_JERK_MS3
    elif err>0.1:
        w.decel_target=min(COMFORT_BRAKE_MS2,cmd.decel_max,max(0.,err/3.6*2.))
        w.jerk=COMFORT_JERK_MS3
    elif err< -0.1:
        head=(cmd.p_limit_kw-p_cruise_kw(w.v_ms,BASE_AUX_KW+w.ac_kw))*1000.*DRIVE_EFFICIENCY
        w.accel_target=max(0.,min(MAX_ACCEL_MS2,head/(MASS_KG*max(w.v_ms,1.)),(-err/3.6)*2.))
    w.decel_target=min(w.decel_target,FRICTION_UTILIZATION*w.mu*G)
    mv=plan['maneuver'] if plan else 'keep_lane'
    if cmd.lane_change_allowed and mv in ('lane_change_left','overtake_left','keep_right','return_center'):
        w.target_lateral_m=0. if mv=='return_center' else LANE_WIDTH_M if mv=='keep_right' else -LANE_WIDTH_M
    elif cmd.veto or cmd.stop_requested or not cmd.lane_change_allowed:
        # Freeze lateral trajectory if approval is lost; do not initiate a blind pull-over.
        w.target_lateral_m=w.lateral_m
