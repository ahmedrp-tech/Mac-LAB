"""Tests for the Multi Agent Cars simulation. Written first (TDD)."""
import io
import unittest
from contextlib import redirect_stdout

from mac_sim.core import Bus, Message, Mode, WorldState, TOPICS, AGENT_SPECS
from mac_sim.arbitration import ArbitrationCore
from mac_sim.watchdog import Watchdog
from mac_sim.scenarios import run_scenario, run_fault_test, run_all


class TestBlueprintConstants(unittest.TestCase):
    def test_agent_tiers_and_rates(self):
        s = AGENT_SPECS
        self.assertEqual((s["SAF"].tier, s["SAF"].hz, s["SAF"].budget_ms), (0, 100, 8))
        self.assertEqual((s["PER"].tier, s["PER"].hz, s["PER"].budget_ms), (1, 30, 25))
        self.assertEqual((s["DYN"].tier, s["DYN"].hz, s["DYN"].budget_ms), (1, 100, 10))
        self.assertEqual((s["NAV"].tier, s["NAV"].hz, s["NAV"].budget_ms), (2, 10, 60))
        self.assertEqual((s["CAB"].tier, s["CAB"].hz, s["CAB"].budget_ms), (3, 5, 120))

    def test_topic_ttls(self):
        self.assertEqual(TOPICS["world.state"].ttl_ms, 66)
        self.assertEqual(TOPICS["hazard.event"].ttl_ms, 100)
        self.assertEqual(TOPICS["plan.proposal"].ttl_ms, 200)
        self.assertEqual(TOPICS["limits.envelope"].ttl_ms, 20)
        self.assertEqual(TOPICS["safety.decision"].ttl_ms, 20)
        self.assertEqual(TOPICS["cabin.advisory"].ttl_ms, 400)

    def test_mode_ladder_order(self):
        self.assertEqual([m.name for m in Mode],
                         ["NOMINAL", "DEGRADED", "MINIMAL_RISK", "SAFE_STOP"])


class TestArbitrationRules(unittest.TestCase):
    def setUp(self):
        self.core = ArbitrationCore()

    def base(self, **kw):
        d = dict(v_nav=90.0, v_safety_max=200.0, v_thermal_max=200.0,
                 p_demand=30.0, p_limit=120.0, veto=False,
                 min_conf_on_path=0.9, cabin_cmd=None, silent_agents=())
        d.update(kw)
        return d

    def test_r0_veto_overrides_all(self):
        r = self.core.decide(**self.base(veto=True, v_safety_max=40.0))
        self.assertEqual(r.rule, "R0")
        self.assertLessEqual(r.v_cmd, 40.0)

    def test_r1_power_clipped_to_limit(self):
        r = self.core.decide(**self.base(p_demand=95.0, p_limit=48.0))
        self.assertEqual(r.rule, "R1")
        self.assertEqual(r.p_cmd, 48.0)

    def test_r2_confidence_gate_below_060(self):
        r = self.core.decide(**self.base(min_conf_on_path=0.58))
        self.assertEqual(r.rule, "R2")
        self.assertLess(r.v_cmd, 90.0)

    def test_r2_not_triggered_at_060(self):
        r = self.core.decide(**self.base(min_conf_on_path=0.60))
        self.assertNotEqual(r.rule, "R2")

    def test_r3_lowest_speed_wins(self):
        r = self.core.decide(**self.base(v_nav=120.0, v_safety_max=112.0, v_thermal_max=100.0))
        self.assertEqual(r.rule, "R3")
        self.assertEqual(r.v_cmd, 100.0)

    def test_r3_no_clamp_when_nav_lowest(self):
        r = self.core.decide(**self.base(v_nav=60.0))
        self.assertEqual(r.v_cmd, 60.0)
        self.assertEqual(r.rule, "R3")

    def test_r4_cabin_never_changes_command(self):
        r1 = self.core.decide(**self.base(cabin_cmd=None))
        r2 = self.core.decide(**self.base(cabin_cmd={"v": 5.0, "p": 0.0}))
        self.assertEqual((r1.v_cmd, r1.p_cmd), (r2.v_cmd, r2.p_cmd))
        self.assertTrue(r2.cabin_ignored)

    def test_r5_silent_agent_flagged(self):
        r = self.core.decide(**self.base(silent_agents=("NAV",)))
        self.assertEqual(r.rule, "R5")

    def test_priority_r0_before_r1(self):
        r = self.core.decide(**self.base(veto=True, v_safety_max=30.0, p_demand=95.0, p_limit=48.0))
        self.assertEqual(r.rule, "R0")
        self.assertEqual(r.p_cmd, 48.0)

    def test_priority_r5_before_r2(self):
        r = self.core.decide(**self.base(silent_agents=("NAV",), min_conf_on_path=0.5))
        self.assertEqual(r.rule, "R5")

    def test_deterministic(self):
        kw = self.base(v_nav=120.0, v_safety_max=112.0, v_thermal_max=100.0)
        self.assertEqual(self.core.decide(**kw), self.core.decide(**kw))


class TestWatchdog(unittest.TestCase):
    def test_three_missed_heartbeats_degrade(self):
        w = Watchdog()
        for t in (0, 100, 200):
            w.beat("NAV", t)
        self.assertNotIn("NAV", w.silent(now_ms=300))
        self.assertNotIn("NAV", w.silent(now_ms=499))
        self.assertIn("NAV", w.silent(now_ms=500))  # 3 periods (300 ms) after last beat at 200

    def test_safety_silence_trips_hardware_watchdog(self):
        w = Watchdog()
        w.beat("SAF", 0)
        self.assertFalse(w.hw_tripped(now_ms=19))
        self.assertTrue(w.hw_tripped(now_ms=20))  # watchdog miss within 20 ms

    def test_mode_escalation_never_downgrades_without_recovery(self):
        w = Watchdog()
        w.escalate(Mode.DEGRADED, "x", 0)
        w.escalate(Mode.NOMINAL, "y", 1)
        self.assertEqual(w.mode, Mode.DEGRADED)

    def test_recovery_requires_clear_period(self):
        w = Watchdog()
        w.escalate(Mode.DEGRADED, "cam", 0)
        self.assertFalse(w.try_recover(now_ms=2000, clear_ms=5000))
        self.assertTrue(w.try_recover(now_ms=5000, clear_ms=5000))
        self.assertEqual(w.mode, Mode.NOMINAL)

    def test_safe_stop_has_no_auto_recovery(self):
        w = Watchdog()
        w.escalate(Mode.SAFE_STOP, "saf", 0)
        self.assertFalse(w.try_recover(now_ms=999999, clear_ms=5000))
        self.assertEqual(w.mode, Mode.SAFE_STOP)


