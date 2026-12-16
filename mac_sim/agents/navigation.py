from .base import Agent
from ..config import *
from ..plant import p_cruise_kw
from ..driving import following_speed,lane_open
from typing import Optional
import math

class NavigationAgent(Agent):
    id = "NAV"

    def __init__(self, cruise_kmh: float) -> None:
        super().__init__()
        self.cruise = cruise_kmh
        self.plan = {"maneuver": "keep_lane", "v_kmh": cruise_kmh, "overtake": False, "note": "cruise"}
        self.seen_haz = set()
        self.exec_start: Optional[int] = None
        self.rerouted = False
        self.cap_since: Optional[int] = None
        self.passing = None
        self.route_lane = 0.

    def approach_speed(self, d_m: float) -> float:
        v = math.sqrt(2 * 2.0 * max(d_m - MIN_MARGIN_M, 0.0)) * 3.6     # comfort decel 2 m/s2
        return float(min(self.cruise, max(10, round(v / 10) * 10)))     # 10 km/h speed steps

    def step(self, w, bus, now: int) -> None:
        if w.footprint_model:
            self.drive(w,bus,now)
            return
        p = self.plan
        ws = bus.latest("world.state", now)
        hazards = bus.events("hazard.event", now)
        dec = bus.latest("safety.decision", now)
        lim = bus.latest("limits.envelope", now)

        for haz in hazards:
            if haz.seq in self.seen_haz:
                continue
            self.seen_haz.add(haz.seq)
            ev = haz.payload["event"]
            if ev == "hazard.uncertain" and p["maneuver"] == "keep_lane":
                p.update(maneuver="lane_change_left", v_kmh=self.cruise, note="evade uncertain obstacle")
            elif ev == "hazard.classified":
                p.update(maneuver="keep_lane", v_kmh=self.approach_speed(haz.payload["d"]),
                         note="stalled vehicle ahead: hold lane")
        if ws:
            if "lane_closure_300m" in ws.payload["v2x"] and not self.rerouted:
                self.rerouted = True
                p.update(maneuver="lane_change_left", v_kmh=self.cruise, reroute="2nd_ave", eta_s=100,
                         lane_change_in_m=120, note="reroute via 2nd Ave (+1:40)")
            if ws.payload["lead_slow"] and p["maneuver"] == "keep_lane" and self.cap_since is None:
                p.update(maneuver="overtake_left", v_kmh=self.cruise, overtake=True, note="overtake slow lead")
        if dec:
            d = dec.payload
            if (d["veto"] or d["lane_change"] == "blocked") and p["maneuver"] in ("lane_change_left", "overtake_left"):
                rng = ws.payload["plan_range_m"] if ws and ws.payload["plan_range_m"] else 40.0
                p.update(maneuver="keep_lane", v_kmh=self.approach_speed(rng), overtake=False, note="veto: hold lane, slow")
                self.exec_start = None
            if d["lane_change"] == "approved" and p["maneuver"].startswith("lane_change") and self.exec_start is None:
                self.exec_start = now
                p["note"] = "lane change approved: executing"
        if self.exec_start is not None and abs(w.lateral_m + LANE_WIDTH_M)<0.02:
            self.exec_start = None
            p.update(maneuver="keep_lane", v_kmh=36.0, note="on 2nd Ave")
        if lim and lim.payload["reason"] == "thermal":
            self.cap_since = self.cap_since if self.cap_since is not None else now
            if now - self.cap_since >= NAV_REPLAN_DEBOUNCE_MS and p["maneuver"] != "keep_right":
                p.update(maneuver="keep_right", v_kmh=DERATE_V_KMH, overtake=False, rest_area_km=6,
                         note="thermal cap persists: slow lane, rest area 6 km")
        if ws and ws.payload['nearest_ego_m'] is not None and p['maneuver']=='keep_lane':
            gap=ws.payload['nearest_ego_m']
            lead=ws.payload['nearest_speed_ms']
            p['v_kmh']=min(self.cruise,3.6*(lead+math.sqrt(4*max(0.,gap-MIN_MARGIN_M))))
        v_ms = p["v_kmh"] / 3.6
        p_req = p_cruise_kw(v_ms)
        if p["overtake"]:
            p_req += MASS_KG * 0.75 * v_ms / 1000.0 / 0.92        # 0.75 m/s2 overtake acceleration
        p["p_req_kw"] = float(round(p_req))
        bus.publish("plan.proposal", "NAV", dict(p), 0.95, now)

    def drive(self,w,bus,now):
        message=bus.latest('world.state',now)
        limits=bus.latest('limits.envelope',now)
        cruise=min(self.cruise,limits.payload['v_thermal_max']) if limits else self.cruise
        thermal=cruise<self.cruise
        prior=self.plan
        note='Thermal speed limit; maintain lane' if thermal else 'Cruise at permitted speed'
        mv='keep_lane'
        speed=cruise
        if not message:
            speed=0.
            note='Perception unavailable: wait for a fresh roadway observation'
        else:
            state=message.payload
            tracks=state['adjacent_tracks']
            lead=min((entry for entry in tracks if entry[1]>=0 and abs(entry[4]-w.lateral_m)<VEHICLE_WIDTH_M),
                     key=lambda entry:entry[1],default=None)
            if lead:
                speed=following_speed(lead[1],lead[2],cruise,w.mu)
                note='Following slower vehicle at modeled headway' if lead[2]>.3 else 'Approaching stationary actor; leave stopping reserve'
            elif prior['v_kmh']<cruise-.2 or w.v_ms*3.6<cruise-.5:
                note='Path clear: recover to thermal speed limit' if thermal else 'Path clear: gradually recover to cruise'
            pending=prior['maneuver']
            if pending=='lane_change_left' and abs(w.lateral_m+LANE_WIDTH_M)<.06:
                self.route_lane=-LANE_WIDTH_M
                self.rerouted=True
            if pending=='return_center' and abs(w.lateral_m)<.06:
                self.passing=None
            if state['crosswalk_ped_m'] is not None:
                speed=min(speed,CROSSWALK_SPEED_KMH,following_speed(state['crosswalk_ped_m'],0.,cruise,w.mu))
                note='Yield to pedestrians crossing the road'
            elif pending=='return_center' and self.passing:
                mv,note='return_center','Return to the original lane after the pass'
            elif self.passing:
                peer=next((entry for entry in tracks if entry[0]==self.passing),None)
                established=abs(w.lateral_m+LANE_WIDTH_M)<.06
                if peer is None and abs(w.lateral_m-self.route_lane)<.08:
                    self.passing=None
                    note='Cancel pending pass: slower vehicle is no longer tracked'
                elif established and (peer is None or peer[1]<-18.) and lane_open(tracks,self.route_lane,w.v_ms,w.mu):
                    mv,note='return_center','Overtake complete; original lane has clearance'
                elif not established:
                    mv,note='overtake_left','Move left to pass the tracked slower vehicle'
                else:
                    note='Passing in the left lane; wait for clearance behind before returning'
            elif 'lane_closure_300m' in state['v2x'] and not self.rerouted:
                if lane_open(tracks,-LANE_WIDTH_M,w.v_ms,w.mu):
                    mv,note='lane_change_left','Road closure ahead; request left lane once clear'
                else:
                    note='Road closure ahead; waiting for a target-lane gap'
            elif lead and .3<lead[2]<cruise/3.6-2 and 26.<lead[1]<130. and lead[3]>=CONF_GATE \
                 and abs(w.lateral_m)<.12 and lane_open(tracks,-LANE_WIDTH_M,w.v_ms,w.mu):
                self.passing=lead[0]
                mv,note='overtake_left','Detected slower vehicle; left lane available for overtake'
            if mv=='overtake_left':
                if lead and lead[0]==self.passing and lane_open(tracks,-LANE_WIDTH_M,w.v_ms,w.mu):
                    speed=min(cruise,max(speed,3.6*(lead[2]+2.)))
                # A straddling vehicle can have leads in both lanes. The passing incentive
                # must never override the following envelope of another actor in its path.
                for actor_id,gap,actor_speed,_ in state['path_tracks']:
                    if actor_id!=self.passing:
                        speed=min(speed,following_speed(gap,actor_speed,cruise,w.mu))
        power=p_cruise_kw(speed/3.6)
        self.plan={'maneuver':mv,'v_kmh':float(speed),'overtake':mv=='overtake_left','note':note,
                   'p_req_kw':float(round(power))}
        bus.publish('plan.proposal','NAV',dict(self.plan),.95,now)


