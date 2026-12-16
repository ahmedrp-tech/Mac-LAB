"""Reproducible environment schedules; checks describe actual outcomes, not target numbers.
Original A/B/C/F concepts retained. No direct distance overrides after insertion.
"""
from .core import Mode,Obj,WorldState
from .engine import Sim,ScenarioResult
from .config import EMERGENCY_BRAKE_MS2,MIN_MARGIN_M
from .plant import object_lateral
from .scenario_catalog import scenario_definition


def _finish(s,checks):
    result=ScenarioResult(s.name,steps=s.steps,final_mode=s.watchdog.mode,ttl_drops=s.bus.ttl_drop_count,
        transitions=list(s.watchdog.transitions),checks=checks,metrics=s.metrics.result(),simulation=s)
    result.nav_degraded_at_ms=next((t for t,_,_,reason in result.transitions if 'Navigation timeout' in reason),None)
    for desc,passed in checks:
        s.out(f"[{'PASS' if passed else 'FAIL'}] {desc}")
    s.out(f'Metrics: {result.metrics}')
    return result


def scenario_a(out=print,*,seed=0):
    out('SCENARIO A — Sudden obstacle in heavy rain, 90 km/h')
    definition = scenario_definition("A")
    s = Sim(definition.key, definition.world, definition.cruise_kmh, out, seed=seed)
    for event in definition.events:
        s.beat(event.t_ms,event.title,event.description,event.action)
    frames=s.trace.frames
    return _finish(s,[('initial speed 90 km/h',s.steps[0].v_kmh==90.),
        ('Tier-0 independently intervenes',any(f['decision']['veto'] for f in frames)),
        ('emergency authority retained',all(f['decision']['brake_ms2']==EMERGENCY_BRAKE_MS2 for f in frames if f['decision']['veto'])),
        ('obstacle gap changes physically',s.world.objs[0].dist_m<95.),
        ('degraded mode observed',any(n==Mode.DEGRADED for _,_,n,_ in s.watchdog.transitions)),
        ('confidence gate observed',any('R2' in f['decision']['fired'] for f in frames)),
        ('no collision in this specific run',not s.world.collision)])


def scenario_b(out=print,*,seed=0):
    out('SCENARIO B — Urban traffic and rerouting, 38 km/h')
    definition = scenario_definition("B")
    s = Sim(definition.key, definition.world, definition.cruise_kmh, out, seed=seed)
    for event in definition.events:
        s.beat(event.t_ms,event.title,event.description,event.action)
    frames=s.trace.frames
    return _finish(s,[('crosswalk speed constrained to 30',any(f['speed_cmd_kmh']<=30 for f in frames)),
        ('lane-change deferral observed',any(f['safety'].get('lane_change')=='deferred' for f in frames)),
        ('regeneration is positive and respects 14 kW cap',0<max(f['regen_kw'] for f in frames)<=14.),
        ('leftward maneuver occurs',s.world.lateral_m<-3.5),
        ('no collision or emergency veto in this run',not s.world.collision and not any(f['decision']['veto'] for f in frames)),
        ('nominal mode retained',s.watchdog.mode==Mode.NOMINAL)])


def scenario_c(out=print,*,seed=0):
    out('SCENARIO C — Battery thermal spike, 120 km/h')
    definition = scenario_definition("C")
    s = Sim(definition.key, definition.world, definition.cruise_kmh, out, seed=seed)
    for event in definition.events:
        s.beat(event.t_ms,event.title,event.description,event.action)
    frames=s.trace.frames
    derated=[f for f in frames if f['power_cap_kw']==48.]
    return _finish(s,[('thermal power cap reached',bool(derated)),
        ('R1 clipping observed',any('R1' in f['decision']['fired'] for f in frames)),
        ('all commanded powers within caps',all(f['power_cmd_kw']<=f['power_cap_kw'] for f in frames)),
        ('thermal speed cap enforced',bool(derated) and all(f['speed_cmd_kmh']<=100. for f in derated)),
        ('pack cools below thermal spike peak',s.world.temp_c<s.metrics.peak_battery_temp_c),
        ('R4 comfort preference ignored',any('R4' in f['decision']['fired'] for f in frames)),
        ('no collision in this specific run',not s.world.collision)])


def fault_test(out=print,*,seed=0):
    out('FAULT TEST — Navigation heartbeat loss and late message')
    definition = scenario_definition("F")
    s = Sim(definition.key, definition.world, definition.cruise_kmh, out, seed=seed)
    for event in definition.events:
        s.beat(event.t_ms,event.title,event.description,event.action)
    return _finish(s,[('stale navigation and late perception packet rejected',{'plan.proposal','world.state'}<={d.topic for d in s.bus.drops}),
        ('navigation heartbeat timeout at 300 ms',any(t==300 and 'Navigation timeout' in why for t,_,_,why in s.watchdog.transitions)),
        ('minimal-risk mode at 2300 ms',any(t==2300 and n==Mode.MINIMAL_RISK for t,_,n,_ in s.watchdog.transitions)),
        ('controlled stop completed',s.metrics.stop_completed and not s.world.collision)])

RUNNERS={'A':scenario_a,'B':scenario_b,'C':scenario_c,'F':fault_test}

def run_scenario(key,out=print,*,seed=0):
    return RUNNERS[key.upper()](out,seed=seed)

def run_fault_test(out=print):
    return fault_test(out)

def run_all(out=print):
    checks=[p for key in RUNNERS for _,p in run_scenario(key,out).checks]
    out(f'RESULT: {sum(checks)}/{len(checks)} checks passed')
    return all(checks)
