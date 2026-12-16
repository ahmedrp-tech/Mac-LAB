"""10 ms observer plus independent per-integration-step safety metrics."""
from dataclasses import asdict
from collections.abc import Mapping
from pathlib import Path
import json
import math
from .config import INF, STOP_SPEED_MS, REACTION_BUDGET_MS, MIN_MARGIN_M
from .plant import in_path, ttc_s, stop_dist_m, object_lateral
from .footprints import EGO_HALF_LENGTH,actor_shape

TRACE_SCHEMA_VERSION = 2


def observations(world):
    for actor in world.objs:
        if not in_path(actor,world.lateral_m,world.footprint_model): continue
        threshold=-(EGO_HALF_LENGTH+actor_shape(actor.footprint_kind or actor.kind)[0]) if world.footprint_model else 0.
        if actor.dist_m>=threshold: yield actor,max(0.,actor.dist_m)


def strict(value):
    if isinstance(value,float):
        return value if math.isfinite(value) else None
    if isinstance(value,Mapping):
        return {k:strict(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [strict(x) for x in value]
    return value


def stats(samples):
    if not samples:
        return {'count':0,'p99_ms':None,'max_ms':None,'jitter_p99_ms':None}
    def p99(x):
        return sorted(x)[max(0,math.ceil(len(x)*.99)-1)] if x else None
    return {'count':len(samples),'p99_ms':p99(samples),'max_ms':max(samples),
            'jitter_p99_ms':p99([abs(b-a) for a,b in zip(samples,samples[1:])])}

class Metrics:
    def __init__(self):
        self.min_distance_m=INF
        self.min_ttc_s=INF
        self.min_margin_m=INF
        self.peak_battery_temp_c=-INF
        self.collision=False
        self.stop_request_ms=None
        self.stopping_time_s=None
        self.stop_completed=False
    def observe(self,w,cmd,now):
        for actor,gap in observations(w):
            self.min_distance_m=min(self.min_distance_m,gap)
            self.min_ttc_s=min(self.min_ttc_s,ttc_s(gap,w.v_ms,actor.speed_ms))
            self.min_margin_m=min(self.min_margin_m,gap-stop_dist_m(w.v_ms,w.mu))
        self.peak_battery_temp_c=max(self.peak_battery_temp_c,w.temp_c)
        self.collision|=w.collision
        if not self.stop_completed:
            if cmd and cmd.stop_requested and self.stop_request_ms is None:
                self.stop_request_ms=now
            elif cmd and not cmd.stop_requested:
                self.stop_request_ms=None
        if self.stop_request_ms is not None and w.v_ms<=STOP_SPEED_MS and not self.collision and not self.stop_completed:
            self.stopping_time_s=(now-self.stop_request_ms)/1000.
            self.stop_completed=True
    def result(self):
        data={k:v for k,v in vars(self).items()}
        data['minimum_margin_target_m']=MIN_MARGIN_M
        data['minimum_margin_breached']=None if not math.isfinite(self.min_margin_m) else self.min_margin_m<MIN_MARGIN_M
        data['minimum_clearance_below_15m']=None if not math.isfinite(self.min_distance_m) else self.min_distance_m<MIN_MARGIN_M
        return strict(data)

class TraceRecorder:
    def __init__(self):
        self.frames=[]
    def record(self,sim):
        w=sim.world; cmd=sim.command
        gaps=list(observations(w))
        distance=min((gap for _,gap in gaps),default=INF)
        cab=sim.bus.latest('cabin.advisory',sim.t_ms)
        silent=set(sim.watchdog.silent(sim.t_ms))
        direction=w.target_lateral_m-w.lateral_m
        frame={'t_ms':sim.t_ms,'controller':sim.controller_id,'distance_m':distance,
            'ttc_s':min((ttc_s(gap,w.v_ms,o.speed_ms) for o,gap in gaps),default=INF),
            'margin_m':distance-stop_dist_m(w.v_ms,w.mu),'rain_intensity':w.rain_intensity,
            'target_lateral_m':w.target_lateral_m,'position_m':w.position_m,'lateral_m':w.lateral_m,'speed_kmh':w.v_ms*3.6,
            'speed_cmd_kmh':cmd.v_cmd if cmd else None,'actual_accel_ms2':w.actual_accel_ms2,'decel_ms2':w.decel,'decel_target_ms2':w.decel_target,
            'battery_temp_c':w.temp_c,'power_kw':w.p_kw,'power_cmd_kw':cmd.p_cmd if cmd else None,
            'power_cap_kw':cmd.p_limit_kw if cmd else None,'regen_kw':w.regen_kw,'energy_used_kwh':w.energy_used_kwh,
            'energy_recovered_kwh':w.energy_recovered_kwh,'collision':w.collision,'mu':w.mu,'visibility_m':w.visibility_m,
            'health':dict(w.health),'mode':sim.watchdog.mode.name if sim.enforce_ttl else None,'cabin_fallback':'audio_only' if cmd and cmd.audio_only else 'normal',
            'signals':{'brake':w.decel_target>0 or w.decel>0.01,'turn':'left' if direction<-.02 else 'right' if direction>.02 else 'none','hazard':bool(cab and cab.payload['hazard_lights'])},
            'navigation':dict(sim.last_plan) if sim.last_plan else None,'cabin':dict(cab.payload) if cab else None,
            'fallback_voice':('Safety alert: controlled stop' if cmd.stop_requested else 'Cabin display unavailable; audio fallback') if cmd and cmd.audio_only else None,'agents':{k:{'alive':a.alive if sim.enforce_ttl or k!='SAF' else False,'last_beat_ms':sim.watchdog.last_beat.get(k),'timed_out':k in silent} for k,a in sim.agents.items()},
            'obstacles':[{'id':o.id,'kind':o.kind,'distance_m':o.dist_m,'position_m':w.position_m+o.dist_m,'lateral_m':object_lateral(o),'speed_ms':o.speed_ms} for o in w.objs],
            'decision':asdict(cmd) if cmd else None,'safety':dict(sim.last_safety),'ttl_drops':sim.bus.ttl_drop_count,'total_bus_drops':len(sim.bus.drops),
            'messages':[{'topic':m.topic,'sender':m.sender,'seq':m.seq,'age_ms':m.age(sim.t_ms),'ttl_ms':m.ttl_ms,'confidence':m.confidence,'expired':m.expired(sim.t_ms)} for m in sim.bus.active(sim.t_ms)],
            'metrics':sim.metrics.result()}
        if w.footprint_model:
            detected=sim.bus.latest('world.state',sim.t_ms)
            frame['perception']={'sample_age_ms':detected.age(sim.t_ms),'nearest_path_m':detected.payload['nearest_ego_m'],
                                 'confidence':detected.payload['min_conf_on_path']} if detected else None
            by_id={o.id:gap for o,gap in gaps}
            for actor,entry in zip(w.objs,frame['obstacles']):
                length,_=actor_shape(actor.footprint_kind or actor.kind)
                entry['center_position_m']=w.position_m+actor.dist_m+EGO_HALF_LENGTH+length
                entry['in_path_gap_m']=by_id.get(actor.id)
        if self.frames and self.frames[-1]['t_ms']==sim.t_ms:
            self.frames[-1]=strict(frame)
        else:
            self.frames.append(strict(frame))
    def document(self,sim):
        bus=stats(sim.bus.delivery_latencies_ms)
        compute={k:stats(v) for k,v in sim.compute_samples.items()}
        reaction=stats(sim.reaction_samples)
        return strict({'schema_version':TRACE_SCHEMA_VERSION,'controller':sim.controller_id,'scenario':sim.name,'seed':sim.seed,'sample_interval_ms':10,
            'metrics':sim.metrics.result(),'timing':{'bus_delivery_simulated':bus,'compute_wall_clock_by_stage':compute,
                'perception_to_command_simulated':reaction,'budget_ms':REACTION_BUDGET_MS,
                'bus_p99_within_budget':None if bus['p99_ms'] is None else bus['p99_ms']<=REACTION_BUDGET_MS,
                'perception_messages_published':sim.bus.published_by_topic['world.state'],
                'perception_messages_observed_in_command':len(sim.reaction_samples),
                'observed_reaction_p99_within_budget':None if reaction['p99_ms'] is None else reaction['p99_ms']<=REACTION_BUDGET_MS},
            'drops':[asdict(d) for d in sim.bus.drops]}) | {'frames':list(self.frames)}
    def export(self,sim,path):
        Path(path).write_text(json.dumps(self.document(sim),allow_nan=False,indent=2),encoding='utf-8')
