"""Simulation engine: 1 ms clock, periodic agents, 10 ms arbitration, plant, trace."""
from __future__ import annotations

from dataclasses import dataclass, field
from copy import deepcopy
from time import perf_counter_ns
from collections import defaultdict
import math
from typing import Callable, Dict, List, Optional, Tuple

from .agents import (CabinAgent, DynamicsAgent, NavigationAgent, PerceptionAgent, SafetyAgent,
                     p_cruise_kw)
from .arbitration import RULE_TITLES, ArbitrationCore, ArbitrationInput
from .config import P_NOMINAL_KW, DYN_TIMEOUT_SPEED_KMH, DYN_TIMEOUT_POWER_FRACTION
from .bus import AgentBus
from .plant import step as plant_step, update_power, validate_world
from .sensors import snapshot
from .controller import apply_command
from .trace import TraceRecorder, Metrics
from .core import (ARBITRATION_CYCLE_MS, INF, MASS_KG, MIN_MARGIN_M, Bus, Drop, Message, Mode,
                   WorldState)
from .watchdog import FallbackManager, Watchdog


@dataclass
class StepRecord:
    t_ms: int
    title: str
    rule: str
    fired: Tuple[str, ...]
    v_kmh: float
    v_cmd: float
    margin_m: float
    veto: bool
    brake_ms2: float
    p_kw: float
    p_demand_kw: float
    p_cmd_kw: float
    p_limit_kw: float
    regen_kw: float
    temp_c: float
    mode: Mode


@dataclass
class ScenarioResult:
    name: str
    steps: List[StepRecord] = field(default_factory=list)
    final_mode: Mode = Mode.NOMINAL
    ttl_drops: int = 0
    nav_degraded_at_ms: Optional[int] = None
    transitions: List[Tuple[int, Mode, Mode, str]] = field(default_factory=list)
    checks: List[Tuple[str, bool]] = field(default_factory=list)
    metrics: Dict = field(default_factory=dict)
    simulation: Optional["Sim"] = field(default=None, repr=False)


def stamp(t_ms: int) -> str:
    return f"T+{t_ms} ms" if t_ms < 1000 else f"T+{t_ms / 1000:.3f} s"


def _brief(msg: Message) -> str:
    p = msg.payload
    keys = {
        "world.state": ("n_tracks", "min_conf_on_path", "reliable_range_m", "nearest_ego_m", "v2x"),
        "hazard.event": ("event", "id", "d", "conf"),
        "plan.proposal": ("maneuver", "v_kmh", "p_req_kw", "note"),
        "limits.envelope": ("p_max", "v_thermal_max", "reason", "ac_shed_kw"),
        "safety.decision": ("veto", "v_max", "brake_ms2", "lane_change", "decel_max", "margin_m"),
        "cabin.advisory": ("hud", "voice", "soft_pref"),
    }[msg.topic]
    out = []
    for k in keys:
        v = p.get(k)
        if v in (None, "", [], False) and k not in ("veto",):
            continue
        if v == INF:
            out.append(f"{k}=inf")
        elif isinstance(v, float):
            out.append(f"{k}={v:.2f}" if "conf" in k else f"{k}={v:.1f}")
        else:
            out.append(f"{k}={v}")
    return " ".join(out)


class Sim:
    controller_id = "arbitrated"
    enforce_ttl = True

    def evaluate_fallback(self):
        self.fallback.evaluate(self.t_ms,self.world.health,self.world.temp_c)

    def __init__(self, name: str, world: WorldState, cruise_kmh: float,
                 out: Callable[[str], None] = print, *, seed: int = 0, delay_ms: int = 0, jitter_ms: int = 0):
        validate_world(world)
        if type(seed) is not int:
            raise ValueError('seed must be an integer')
        if not math.isfinite(cruise_kmh) or cruise_kmh < 0:
            raise ValueError('invalid cruise speed')
        self._initial_world=deepcopy(world)
        self.seed,self.delay_ms,self.jitter_ms=seed,delay_ms,jitter_ms
        self.name, self.world, self.cruise_kmh, self.out = name, deepcopy(world), cruise_kmh, out
        self.t_ms = 0
        self._ticked = -1
        self.verbose = False
        self.bus = Bus(on_publish=self._on_pub, on_drop=self._on_drop, seed=seed, delay_ms=delay_ms, jitter_ms=jitter_ms,enforce_ttl=self.enforce_ttl)
        self.core = ArbitrationCore()
        self.agents: Dict[str, object] = {
            "PER": PerceptionAgent(), "NAV": NavigationAgent(cruise_kmh), "SAF": SafetyAgent(),
            "DYN": DynamicsAgent(), "CAB": CabinAgent()}
        expected = (agent for agent in self.agents if self.enforce_ttl or agent != "SAF")
        self.watchdog = Watchdog(on_transition=self._on_transition, expected_at_start=expected)
        self.fallback = FallbackManager(self.watchdog, cruise_kmh)
        self.command = None
        self.held_veto = False
        self._last_veto_perception_seq = 0
        self._last_seen_safety_seq = 0
        self.compute_samples = defaultdict(list)
        self.reaction_samples = []
        self._last_reaction_seq = 0
        self.trace = TraceRecorder()
        self.metrics = Metrics()
        self.ports = {k:AgentBus(self.bus,k) for k in self.agents}
        self.last_plan = None
        self.last_safety: Dict = {}
        self.last_limits: Optional[Dict] = None
        self.fb_decel = 0.0
        self.p_limit_eff = 120.0
        self.steps: List[StepRecord] = []
        self.update_power()

    # ---- trace helpers -------------------------------------------------
    def line(self, text: str, t: Optional[int] = None) -> None:
        self.out(f"[{stamp(self.t_ms if t is None else t):>12}] {text}")

    def event(self, text: str) -> None:
        self.line(text)

    def _on_pub(self, m: Message) -> None:
        if self.verbose:
            self.out(f"{'':14}MSG  {m.topic:<16} #{m.seq:<4} {m.sender} conf={m.confidence:.2f} "
                     f"ttl={m.ttl_ms}ms  {_brief(m)}")

    def _on_drop(self, d: Drop) -> None:
        label="TTL DROP" if d.where in ("on delivery","on expiry") else "QUEUE DROP"
        self.line(f"{label} {d.topic} #{d.seq} from {d.sender}: age {d.age_ms} ms > ttl {d.ttl_ms} ms "
                  f"({d.where})", d.at_ms)

    def _on_transition(self, t: int, old: Mode, new: Mode, reason: str) -> None:
        self.line(f"MODE {old.label} -> {new.label}  ({reason})", t)

    # ---- clock ----------------------------------------------------------
    def reset(self):
        """Restore the initial world, agents, bus, latch and all observations."""
        self.__init__(self.name,self._initial_world,self.cruise_kmh,self.out,
            seed=self.seed,delay_ms=self.delay_ms,jitter_ms=self.jitter_ms)

    def _run(self, a):
        if a.alive:
            begin=perf_counter_ns()
            a.step(snapshot(self.world),self.ports[a.id],self.t_ms)
            self.compute_samples[a.id].append((perf_counter_ns()-begin)/1e6)
            self.watchdog.beat(a.id,self.t_ms)

    def tick(self, ms: int) -> None:
        if type(ms) is not int or ms < 0 or ms != self._ticked+1:
            raise ValueError('tick must advance by exactly 1 ms')
        begin=perf_counter_ns()
        self._ticked,self.t_ms=ms,ms
        self.bus.advance(ms)
        for a in self.agents.values():
            if a.due(ms) or ms==0:
                self._run(a)
        self.evaluate_fallback()
        if ms % ARBITRATION_CYCLE_MS == 0:
            self.cycle()
        if ms>0:
            self.plant_step()
        self.metrics.observe(self.world,self.command,ms)
        if ms % ARBITRATION_CYCLE_MS == 0:
            self.trace.record(self)
        self.compute_samples["engine_tick"].append((perf_counter_ns()-begin)/1e6)

    def advance_to(self,t_ms: int):
        if type(t_ms) is not int or t_ms < self._ticked:
            raise ValueError('backwards simulation time')
        for ms in range(self._ticked+1,t_ms+1):
            self.tick(ms)

    def cycle(self):
        now=self.t_ms
        ws,plan,dec,lim,cab=(self.bus.latest(t,now) for t in ('world.state','plan.proposal','safety.decision','limits.envelope','cabin.advisory'))
        if plan:
            self.last_plan=plan.payload
        self.last_limits=lim.payload if lim else None
        d=dec.payload if dec else None
        if d:
            self.last_safety=dict(d)
        fb=self.fallback.evaluate(now,self.world.health,self.world.temp_c)
        valid_safety=bool(d and d['fresh'] and ws and d['perception_seq'] == ws.seq and 'PER' not in fb.silent and 'SAF' not in fb.silent)
        # Assert a veto on any valid delivered emergency decision; only a new,
        # explicitly clear decision grounded in current perception can release it.
        if d and d['veto']:
            self.held_veto=True
            self._last_veto_perception_seq=max(self._last_veto_perception_seq,d['perception_seq'])
        elif valid_safety and dec.seq>self._last_seen_safety_seq and d['perception_seq']>self._last_veto_perception_seq:
            self.held_veto=False
        if dec:
            self._last_seen_safety_seq=max(self._last_seen_safety_seq,dec.seq)
        p=self.last_plan
        safety_fresh=valid_safety
        # A stale safety decision cannot grant lateral movement or acceleration.
        missing_safety=not safety_fresh
        missing_dynamics=lim is None
        x=ArbitrationInput(v_nav=p['v_kmh'] if p else 0.,p_demand=p['p_req_kw'] if p else 0.,
            v_safety_max=d['v_max'] if d else 0.,v_thermal_max=lim.payload['v_thermal_max'] if lim else DYN_TIMEOUT_SPEED_KMH,
            p_limit=lim.payload['p_max'] if lim else DYN_TIMEOUT_POWER_FRACTION*P_NOMINAL_KW,veto=bool(d and d['veto']),held_veto=self.held_veto,
            min_conf=ws.payload['min_conf_on_path'] if ws else 0.,reliable_range_m=ws.payload['reliable_range_m'] if ws else 0.,
            cabin_cmd=cab.payload['soft_pref'] if cab else None,silent_agents=tuple(sorted(set(fb.silent) | ({'SAF'} if missing_safety else set()) | ({'DYN'} if missing_dynamics else set()))),
            fallback_speed_cap=fb.v_cap,fallback_power_cap=fb.p_cap_kw,
            stop_requested=fb.v_target is not None or missing_safety or missing_dynamics,
            fallback_decel=max(fb.decel,2. if missing_safety or missing_dynamics else 0.),
            lane_change_approved=bool(valid_safety and d['lane_change']=='approved'),
            lane_change_blocked=fb.lane_change_blocked or not valid_safety,
            pull_over_requested=fb.pull_over_requested,audio_only=fb.audio_only,
            decel_max=d['decel_max'] if d else INF,chiller=bool(lim and lim.payload['chiller']),
            notes=tuple(n for condition,n in ((missing_safety,'missing safety/perception: conservative stop'),(missing_dynamics,'missing dynamics envelope: controlled stop'),(plan is None,'stale plan: hold validated path')) if condition))
        begin=perf_counter_ns()
        self.command=self.core.cycle(x)
        self.compute_samples['arbitration'].append((perf_counter_ns()-begin)/1e6)
        self.p_limit_eff=self.command.p_limit_kw
        self.fb_decel=self.command.fallback_decel
        if valid_safety and ws.seq>self._last_reaction_seq:
            self.reaction_samples.append(now-ws.t_ms)
            self._last_reaction_seq=ws.seq
        apply_command(self.world,self.command,plan.payload if plan else None,cab.payload if cab else None)
        return self.command

    def fire(self,*ids):
        """Explicit diagnostic trigger (not used by normal scenario scheduler)."""
        for i in ids:
            self._run(self.agents[i])

    def update_power(self):
        update_power(self.world)

    def plant_step(self,dt=0.001):
        plant_step(self.world,dt)

    def export_trace(self,path):
        self.trace.export(self,path)

    # ---- beats ----------------------------------------------------------
    def beat(self, t_ms: int, title: str, text: str, action: Optional[Callable[["Sim"], None]] = None,
             fire: Tuple[str, ...] = ()) -> StepRecord:
        if type(t_ms) is not int or t_ms < 0 or t_ms <= self._ticked:
            raise ValueError('beat must target an unprocessed timestamp')
        self.advance_to(t_ms-1)
        self.t_ms=t_ms
        self.out("")
        self.line(f"STEP {len(self.steps)+1}  {title}")
        self.out(text)
        if action:
            candidate=deepcopy(self.world)
            # Scenario hooks are trusted environment/fault injection code.
            try:
                action(self)
                validate_world(self.world)
            except Exception:
                self.world=candidate
                self.t_ms=self._ticked
                raise
        self.tick(t_ms)
        if fire:
            self.fire(*fire)
            self.cycle()
            self.metrics.observe(self.world,self.command,t_ms)
            if t_ms%ARBITRATION_CYCLE_MS==0:
                self.trace.record(self)
        return self.record(title)

    def record(self, title: str) -> StepRecord:
        w, res, ls = self.world, self.command, self.last_safety
        lim = self.last_limits or {"p_max": 120.0}
        plan = self.last_plan or {"p_req_kw": 0.0}
        rec = StepRecord(
            t_ms=self.t_ms, title=title, rule=res.rule, fired=res.fired, v_kmh=round(w.v_ms * 3.6, 1),
            v_cmd=round(res.v_cmd, 1), margin_m=float(ls.get("margin_m", 0.0)), veto=res.veto,
            brake_ms2=res.brake_ms2, p_kw=round(w.p_kw, 1), p_demand_kw=plan["p_req_kw"],
            p_cmd_kw=round(res.p_cmd, 1), p_limit_kw=res.p_limit_kw, regen_kw=round(w.regen_kw, 1),
            temp_c=round(w.temp_c, 1), mode=self.watchdog.mode)
        self.steps.append(rec)
        live = " | ".join(f"{m.topic}#{m.seq} {m.age(self.t_ms)}/{m.ttl_ms}ms"
                          for m in sorted(self.bus.active(self.t_ms), key=lambda m: m.topic))
        pad = " " * 14
        self.out(f"{pad}LIVE {live}")
        self.out(f"{pad}RULE {res.rule} '{RULE_TITLES[res.rule]}'  (applied: {', '.join(res.fired)})")
        for n in res.notes:
            self.out(f"{pad}     - {n}")
        if ls.get("lane_change", "none") != "none":
            self.out(f"{pad}SAFE lane_change={ls['lane_change']} {ls['reason']}"
                     + (f" (defer {ls['defer_s']} s)" if ls.get("defer_s") else ""))
        self.out(f"{pad}CLAMP {res.clamp}")
        self.out(f"{pad}STATE v={rec.v_kmh} km/h  margin={rec.margin_m:.0f} m (min {MIN_MARGIN_M:.0f})  "
                 f"P={rec.p_kw} kW (limit {rec.p_limit_kw:.0f})  regen={rec.regen_kw} kW  "
                 f"pack={rec.temp_c} C  mode={rec.mode.label}")
        return rec
