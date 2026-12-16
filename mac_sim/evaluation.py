"""One deterministic tick scheduler shared by CLI and backend. Paired experiments
share initial conditions, scheduled/live faults, and absolute obstacle spawn positions.
"""
from copy import deepcopy
from collections import defaultdict
from .engine import Sim
from .baseline import BaselineSim
from .scenario_catalog import scenario_definition
from .run_config import RunConfig, Fault, TrafficConfig
from .traffic import traffic_events
from .faults import apply_fault, apply_weather
from .plant import validate_world
from .trace import strict, stats
from .config import REACTION_BUDGET_MS, LANE_WIDTH_M, MIN_MARGIN_M


def summary(sim):
    bus=stats(sim.bus.delivery_latencies_ms)
    reaction=stats(sim.reaction_samples)
    return strict({'controller':sim.controller_id,'metrics':sim.metrics.result(),
        'timing':{'bus_delivery_simulated':bus,'perception_to_command_simulated':reaction,
          'compute_wall_clock_by_stage':{k:stats(v) for k,v in sim.compute_samples.items()},
          'budget_ms':REACTION_BUDGET_MS,'bus_p99_within_budget':None if bus['p99_ms'] is None else bus['p99_ms']<=REACTION_BUDGET_MS,'observed_reaction_p99_within_budget':None if reaction['p99_ms'] is None else reaction['p99_ms']<=REACTION_BUDGET_MS,
          'perception_messages_published':sim.bus.published_by_topic['world.state'],
          'perception_messages_observed_in_command':len(sim.reaction_samples)},
        'ttl_drops':sim.bus.ttl_drop_count,'bus_drops':len(sim.bus.drops),'frames':len(sim.trace.frames),
        'final_mode':sim.watchdog.mode.name if sim.enforce_ttl else None,
        'transitions':[{'t_ms':t,'from':a.name,'to':b.name,'reason':why} for t,a,b,why in sim.watchdog.transitions]})

class Experiment:
    def __init__(self,config:RunConfig):
        self.config=config.model_copy(deep=True)
        footprints=config.driving_model=='footprints-v2'
        d=scenario_definition(config.scenario,footprints)
        self.duration_ms=config.duration_ms or d.duration_ms
        w=d.world
        w.footprint_model=footprints
        if config.speed_kmh is not None: w.v_ms=config.speed_kmh/3.6
        if config.mu is not None: w.mu=config.mu
        if config.rain is not None:
            apply_weather(w,config.rain,config.visibility_m if config.visibility_m is not None else w.visibility_m)
        elif config.visibility_m is not None: w.visibility_m=config.visibility_m
        validate_world(w)
        cruise=d.cruise_kmh if config.speed_kmh is None else config.speed_kmh
        params=dict(seed=config.seed,delay_ms=config.delay_ms,jitter_ms=config.jitter_ms,out=lambda _:None)
        self.sim=Sim(d.key,w,cruise,**params)
        self.baseline=BaselineSim(d.key,w,cruise,**params) if config.compare_baseline else None
        self.initial_world=deepcopy(w)
        self.preset=defaultdict(list)
        events=traffic_events(config.traffic or TrafficConfig(),config.seed) if d.key=='TRAFFIC' else d.events
        for e in events:
            if e.t_ms<=self.duration_ms: self.preset[e.t_ms].append(e)
        self.faults=defaultdict(list)
        self.events=[]
        self.fault_count=0
        self.fault_schedule=[]
        self.failed_sensors=set()
        self.next_ms=0
        for e in config.faults: self.schedule(e.t_ms,e.fault)

    @property
    def simulations(self):
        return [self.sim]+([self.baseline] if self.baseline else [])

    @property
    def done(self):
        return self.next_ms>self.duration_ms

    def schedule(self,t_ms:int,fault:Fault):
        if not self.next_ms<=t_ms<=self.duration_ms: raise ValueError('fault outside remaining timeline')
        if self.fault_count>=64: raise ValueError('maximum 64 faults per run')
        self.fault_count+=1
        event_id=f'fault-{self.fault_count}'
        self.faults[t_ms].append((event_id,fault.model_copy(deep=True)))
        self.fault_schedule.append({'event_id':event_id,'t_ms':t_ms,'fault':fault.model_dump()})
        return {'event_id':event_id,'t_ms':t_ms}

    def step(self):
        if self.done: return False
        t=self.next_ms
        for sim in self.simulations: sim.t_ms=t
        for e in self.preset.get(t,()):
            if e.action:
                before={o.id for o in self.sim.world.objs}
                e.action(self.sim)
                if self.baseline:
                    e.action(self.baseline)
                    # Anchor new actors to one shared absolute position at insertion.
                    inserted={o.id:self.sim.world.position_m+o.dist_m for o in self.sim.world.objs if o.id not in before}
                    for o in self.baseline.world.objs:
                        if o.id in inserted: o.dist_m=inserted[o.id]-self.baseline.world.position_m
            self.events.append({'t_ms':t,'source':'preset','title':e.title,'description':e.description})
        for sim in self.simulations:
            for sensor in self.failed_sensors: sim.world.health[sensor]=0.
        for event_id,fault in self.faults.pop(t,()):
            if fault.kind=='sensor_loss': self.failed_sensors.update(fault.sensors)
            elif fault.kind=='sensor_restore': self.failed_sensors.difference_update(fault.sensors)
            anchor=self.sim.world.position_m+fault.distance_m if fault.kind=='sudden_obstacle' else None
            outcomes={s.controller_id:apply_fault(s,fault,event_id,absolute_obstacle_m=anchor) for s in self.simulations}
            self.events.append({'t_ms':t,'source':'injection','event_id':event_id,'fault':fault.model_dump(),
                                'outcomes':outcomes,'absolute_obstacle_m':anchor})
        for sim in self.simulations:
            sim.tick(t)
        self.next_ms+=1
        return True

    def run(self):
        while self.step(): pass
        return self

    def result(self):
        a=summary(self.sim); b=summary(self.baseline) if self.baseline else None
        delta={}
        if b:
            for k in ('min_distance_m','min_ttc_s','stopping_time_s','peak_battery_temp_c','min_margin_m'):
                x,y=a['metrics'][k],b['metrics'][k]
                delta[k]=x-y if x is not None and y is not None else None
        return {'schema_version':1,'config':self.config.model_dump(),'duration_ms':self.duration_ms,
                'elapsed_ms':max(0,self.next_ms-1),'complete':self.done,'arbitrated':a,'baseline':b,
                'delta_arbitrated_minus_baseline':delta,'events':list(self.events),'fault_schedule':list(self.fault_schedule)}

    def document(self,controller='arbitrated'):
        s=self.sim if controller=='arbitrated' else self.baseline
        if s is None: raise ValueError('baseline was not enabled')
        return {**s.trace.document(s),'config':self.config.model_dump(),'events':list(self.events),'fault_schedule':list(self.fault_schedule),'complete':self.done,
                'scene':{'lane_width_m':LANE_WIDTH_M,'margin_target_m':MIN_MARGIN_M,'coordinates':'x=lateral_m, z=position_m (metres)'}}
