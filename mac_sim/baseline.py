"""Comparator: same plant, sensor/navigation/dynamics agents and actuator.
No SAF publisher, no R0–R5 arbitration, no TTL expiry or watchdog control.
Dynamics retains its own local thermal limits; not a straw-man cruise-only car.
"""
from time import perf_counter_ns
from .engine import Sim
from .arbitration import ArbResult
from .controller import apply_command
from .config import P_NOMINAL_KW


class BaselineSim(Sim):
    controller_id = 'baseline'
    enforce_ttl = False

    def _run(self, agent):
        if agent.id != 'SAF':
            super()._run(agent)

    def evaluate_fallback(self):
        # No watchdog intervention. Heartbeats remain diagnostic only.
        pass

    def cycle(self):
        begin = perf_counter_ns()
        plan = self.bus.latest('plan.proposal', self.t_ms)
        lim = self.bus.latest('limits.envelope', self.t_ms)
        cab = self.bus.latest('cabin.advisory', self.t_ms)
        if plan:
            self.last_plan = plan.payload
        self.last_limits = lim.payload if lim else None
        p = self.last_plan
        d = self.last_limits
        cap = d['p_max'] if d else P_NOMINAL_KW
        v = min(p['v_kmh'] if p else self.cruise_kmh,
                d['v_thermal_max'] if d else self.cruise_kmh)
        demand = p['p_req_kw'] if p else 0.0
        self.command = ArbResult(v_cmd=v, p_cmd=min(demand, cap), rule='BASELINE', fired=(),
            veto=False, brake_ms2=0., cabin_ignored=True,
            notes=('Direct navigation with local dynamics envelope; no Tier-0, TTL or watchdog protection.',),
            clamp='Local dynamics envelope only', stop_requested=v == 0,
            lane_change_allowed=True, p_limit_kw=cap, chiller=bool(d and d['chiller']))
        self.p_limit_eff = cap
        apply_command(self.world, self.command, p, cab.payload if cab else None)
        self.compute_samples['baseline_control'].append((perf_counter_ns()-begin)/1e6)
        return self.command
