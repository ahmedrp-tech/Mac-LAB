"""Tier-0 monitor. Independent longitudinal hazard veto and explicit clearance."""
from .base import Agent
from ..config import *
from ..plant import stop_dist_m,ttc_s
from ..contracts import SafetyPayload
from ..driving import lane_open
import math

class SafetyAgent(Agent):
    id='SAF'
    phase_ms=0
    def __init__(self):
        super().__init__()
        self.veto=False
        self.reason=''
    def step(self,w,bus,now):
        ws=bus.latest('world.state',now)
        plan=bus.latest('plan.proposal',now)
        fresh=ws is not None and max(w.health.values())>=SENSOR_HEALTH_MIN
        ps=ws.payload if ws else None
        margin=ttc=INF
        lane_change='none'
        reason=''
        mv=plan.payload['maneuver'] if plan else 'keep_lane'
        if mv in ('lane_change_left','overtake_left','keep_right','return_center'):
            gap_s=w.rear_gap_m/max(w.v_ms,0.1)
            req_s=REAR_GAP_REFERENCE_MU/w.mu
            if not fresh or (w.health['camera']<SENSOR_HEALTH_MIN and w.health['lidar']<SENSOR_HEALTH_MIN):
                lane_change='blocked'
            elif w.footprint_model:
                target=0. if mv=='return_center' else LANE_WIDTH_M if mv=='keep_right' else -LANE_WIDTH_M
                clear=lane_open(ps['adjacent_tracks'],target,w.v_ms,w.mu)
                lane_change='approved' if clear and (target>=0 or gap_s>=req_s) else 'deferred'
                if lane_change=='deferred': reason='Waiting for a clear target-lane gap'
            elif gap_s<SENSOR_HEALTH_MIN*req_s:
                lane_change='denied';reason='unsafe adjacent rear gap'
            elif gap_s<req_s:
                lane_change='deferred'
            else:
                target=LANE_WIDTH_M if mv=='keep_right' else -LANE_WIDTH_M
                adjacent=ps['adjacent_tracks'] if ps else ()
                unsafe_adjacent=any(abs(lat-target)<VEHICLE_WIDTH_M and
                    (-max(10.,w.v_ms*req_s)<gap<max(10.,w.v_ms*req_s+max(0.,w.v_ms-lead)*LANE_CHANGE_MS/1000.))
                    for _,gap,lead,_,lat in adjacent)
                lane_change='deferred' if unsafe_adjacent else 'approved'
        if fresh:
            age=ws.age(now)/1000.
            vehicles={actor_id for actor_id,kind,_,_ in ps['tracks'] if kind=='vehicle'} if w.footprint_model else set()
            for actor_id,gap,lead,conf in ps['path_tracks']:
                predicted=max(0.,gap-max(0.,w.v_ms-lead)*age)
                # A confidently tracked moving car receives credit for its modeled stopping travel.
                lead_credit=stop_dist_m(min(lead,w.v_ms),w.mu) if actor_id in vehicles and lead>1. and conf>=CONF_GATE else 0.
                margin=min(margin,predicted-stop_dist_m(w.v_ms,w.mu)+lead_credit)
                ttc=min(ttc,ttc_s(predicted,w.v_ms,lead))
            danger=margin<MIN_MARGIN_M or ttc<TTC_TRIGGER_S or lane_change=='denied'
            clear=margin>=VETO_RELEASE_MARGIN_M and ttc>=TTC_RELEASE_S and lane_change not in ('denied','blocked') and ps['min_conf_on_path']>=CONF_GATE and w.health['camera']>=SENSOR_HEALTH_MIN and w.health['lidar']>=SENSOR_HEALTH_MIN and ps['reliable_range_m']>=stop_dist_m(w.v_ms,w.mu)+VETO_RELEASE_MARGIN_M
            if danger:
                self.veto=True
                self.reason=reason or 'unsafe longitudinal margin/TTC'
            elif self.veto and clear:
                self.veto=False;self.reason=''
        v_max=0. if self.veto or not fresh else INF
        brake=EMERGENCY_BRAKE_MS2 if self.veto else 0.
        if fresh and ps['crosswalk_ped_m'] is not None and ps['crosswalk_ped_m']<=CROSSWALK_RANGE_M:
            v_max=min(v_max,CROSSWALK_SPEED_KMH)
        decel_max=REAR_GAP_BRAKE_CAP_MS2 if fresh and ps['rear_gap_s']<REAR_GAP_COMFORT_S else INF
        payload: SafetyPayload={'veto':self.veto,'v_max':v_max,'brake_ms2':brake,'decel_max':decel_max,
            'lane_change':lane_change,'reason':self.reason or reason,'margin_m':margin,'margin_ok':margin>=MIN_MARGIN_M,
            'defer_s':1.4 if lane_change=='deferred' else 0.,'constraint':v_max<INF or lane_change=='deferred' or decel_max<INF,
            'fresh':fresh,'ttc_s':ttc,'perception_seq':ws.seq if ws else 0}
        bus.publish('safety.decision',self.id,payload,1.,now)
