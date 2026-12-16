"""Deterministic following and maneuver clearances in the straight-lane model."""
import math
from .config import LANE_CHANGE_MS, MIN_MARGIN_M, VEHICLE_WIDTH_M


def lane_open(tracks,target,speed,mu):
    headway=max(10.,speed*(1.1+.35/max(mu,.2)))
    horizon=LANE_CHANGE_MS/1000
    for _,gap,actor_speed,_,lateral in tracks:
        if abs(lateral-target)>=VEHICLE_WIDTH_M: continue
        future=gap+(actor_speed-speed)*horizon
        if min(gap,future)<headway and max(gap,future)>-max(14.,actor_speed*1.2):
            return False
    return True


def following_speed(gap,lead_speed,cruise,mu):
    # A 1.6 s headway plus reserve, with a bounded closing speed as space opens.
    reserve=MIN_MARGIN_M+1.6*lead_speed
    if gap<=reserve:
        return min(cruise,max(0.,(gap-MIN_MARGIN_M)/1.6)*3.6)
    return min(cruise,3.6*(lead_speed+math.sqrt(2*min(2.,3.5*mu)*(gap-reserve))))
