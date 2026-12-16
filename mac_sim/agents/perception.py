from .base import Agent
from ..config import SENSOR_RANGE_M,CONF_GATE,VEHICLE_WIDTH_M
from ..contracts import WorldPayload,HazardPayload
from ..footprints import EGO_HALF_WIDTH

class PerceptionAgent(Agent):
    id='PER'
    def __init__(self):
        super().__init__()
        self.announced={}
    def step(self,w,bus,now):
        tracks=[]
        max_range=min(SENSOR_RANGE_M,w.visibility_m) if w.health['radar']<0.5 else SENSOR_RANGE_M
        for o in w.objs:
            if not -20<=o.dist_m<=max_range:
                continue
            miss=1.
            for m,d in o.det.items():
                # Camera is visibility-limited; radar/LiDAR simplified.
                if m=='camera' and o.dist_m>w.visibility_m:
                    continue
                miss*=1-d*w.health.get(m,0.)
            conf=round(1-miss,2)
            if conf>0:
                tracks.append((o,conf))
        if w.footprint_model:
            def overlaps(o,x):
                end=o.lateral_m+o.lateral_speed_ms*2.
                reach=EGO_HALF_WIDTH+o.half_width
                return min(o.lateral_m,end)-reach<=x<=max(o.lateral_m,end)+reach
            path=[(o,c) for o,c in tracks if o.dist_m>=-2*VEHICLE_WIDTH_M and
                  (overlaps(o,w.lateral_m) or overlaps(o,w.target_lateral_m))]
            adjacent=tuple((o.id,o.dist_m,o.speed_ms,c,o.lateral_m) for o,c in tracks)
        else:
            path=[(o,c) for o,c in tracks if o.dist_m>=0 and o.lane!='crosswalk' and (abs(o.lateral_m-w.lateral_m)<VEHICLE_WIDTH_M or abs(o.lateral_m-w.target_lateral_m)<VEHICLE_WIDTH_M)]
            adjacent=tuple((o.id,o.dist_m,o.speed_ms,c,o.lateral_m) for o,c in tracks if o.lane!='crosswalk')
        nearest=min(path,key=lambda x:x[0].dist_m,default=None)
        min_conf=min((c for o,c in path),default=1.)
        if max(w.health.values())<0.5:
            min_conf=0.
        reliable=min(w.visibility_m,SENSOR_RANGE_M) if min_conf<CONF_GATE else max_range
        distance=max(0.,nearest[0].dist_m) if nearest else None
        payload: WorldPayload={
            'n_tracks':len(tracks)+w.n_background,'tracks':tuple((o.id,o.kind,o.dist_m,c) for o,c in tracks),
            'path_tracks':tuple((o.id,max(0.,o.dist_m),o.speed_ms,c) for o,c in path),
            'adjacent_tracks':adjacent,
            'min_conf_on_path':min_conf,'reliable_range_m':reliable,'nearest_ego_m':distance,
            'nearest_speed_ms':nearest[0].speed_ms if nearest else 0.,'plan_range_m':min(distance,reliable) if distance is not None and min_conf<CONF_GATE else distance,
            'crosswalk_ped_m':min((o.dist_m for o,c in tracks if o.kind=='pedestrian' and o.lane=='crosswalk' and o.dist_m>=0),default=None),
            'health':w.health,'v2x':w.v2x,'visibility_m':w.visibility_m,'rear_gap_s':w.same_lane_rear_gap_s,'lead_slow':w.lead_slow}
        bus.publish('world.state',self.id,payload,min_conf,now)
        for o,c in path:
            state='uncertain' if c<CONF_GATE else ('classified' if o.kind=='stalled_vehicle' else None)
            if state and self.announced.get(o.id)!=state:
                self.announced[o.id]=state
                ev: HazardPayload={'event':f'hazard.{state}','id':o.id,'kind':o.kind,'d':o.dist_m,'conf':c}
                bus.publish('hazard.event',self.id,ev,c,now)
