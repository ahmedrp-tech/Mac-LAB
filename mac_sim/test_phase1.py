"""Phase 1 regressions and invariants. Run with python -m unittest discover -v."""
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import math
import random
from .config import *
from .bus import Bus,AgentBus
from .plant import WorldState,Obj,step,stop_dist_m,ttc_s
from .engine import Sim
from .sensors import snapshot
from .arbitration import ArbitrationCore,ArbitrationInput
from .watchdog import Watchdog
from .scenarios import run_scenario
from .trace import strict,stats


def quiet(*_): pass

def hazard(id='a'):
    return {'event':'hazard.uncertain','id':id,'kind':'unknown','d':20.,'conf':.5}


def make_sim(objects=(),**kw):
    return Sim('regression',WorldState(20.,objs=list(objects)),72.,quiet,**kw)


class TestBusRegression(unittest.TestCase):
    def test_sequences_and_no_overwrite(self):
        b=Bus();a=b.publish('hazard.event','PER',hazard('a'),.5,0);c=b.publish('hazard.event','PER',hazard('b'),.5,0)
        self.assertEqual((a.seq,c.seq),(1,2));self.assertEqual([m.payload['id'] for m in b.events('hazard.event',0)],['a','b'])
        self.assertEqual(b.events('hazard.event',0,after_seq=1),(c,))
    def test_ttl_boundary_and_drop_once(self):
        b=Bus();b.publish('hazard.event','PER',hazard(),.5,0)
        self.assertIsNotNone(b.latest('hazard.event',100));self.assertIsNone(b.latest('hazard.event',101));self.assertIsNone(b.latest('hazard.event',102))
        self.assertEqual(len(b.drops),1)
    def test_future_delivery_is_not_visible(self):
        b=Bus();b.publish('hazard.event','PER',hazard(),.5,0,deliver_ms=20)
        self.assertIsNone(b.latest('hazard.event',19));self.assertIsNotNone(b.latest('hazard.event',20));self.assertEqual(b.delivery_latencies_ms,[20])
    def test_late_delivery_rejected(self):
        b=Bus();b.publish('hazard.event','PER',hazard(),.5,0,deliver_ms=101)
        self.assertIsNone(b.latest('hazard.event',101));self.assertEqual(b.drops[0].where,'on delivery')
    def test_out_of_order_latest_uses_source_timestamp(self):
        b=Bus();b.publish('hazard.event','PER',hazard('old'),.5,0,deliver_ms=25)
        b.publish('hazard.event','PER',hazard('new'),.5,10,deliver_ms=10)
        self.assertEqual(b.latest('hazard.event',25).payload['id'],'new')
        self.assertEqual(len(b.events('hazard.event',25)),2)
    def test_immutable_payload_and_snapshot_copy(self):
        b=Bus();p=hazard();m=b.publish('hazard.event','PER',p,.5,0);p['id']='altered'
        self.assertEqual(m.payload['id'],'a')
        with self.assertRaises(TypeError):m.payload['id']='x'
        w=WorldState(20.,objs=[Obj('a','vehicle',30.,det={'radar':.8})]);snap=snapshot(w)
        with self.assertRaises(FrozenInstanceError):snap.v_ms=0
        with self.assertRaises(TypeError):snap.objs[0].det['radar']=0
        with self.assertRaises(TypeError):snap.health['camera']=0
        w.objs[0].dist_m=5.;self.assertEqual(snap.objs[0].dist_m,30.)
    def test_invalid_sender_confidence_timestamp_contract(self):
        b=Bus()
        for sender,p,conf,t in [('NAV',hazard(),.5,0),('PER',hazard(),1.1,0),('PER',hazard(),float('nan'),0),('PER',hazard(),.5,-1),('PER',{},.5,0)]:
            with self.subTest(sender=sender,p=p,conf=conf,t=t),self.assertRaises(ValueError):b.publish('hazard.event',sender,p,conf,t)
        with self.assertRaises(ValueError):AgentBus(b,'NAV').publish('hazard.event','PER',hazard(),.5,0)
    def test_queue_overflow_explicit(self):
        b=Bus(capacity=1);b.publish('hazard.event','PER',hazard('a'),.5,0);b.publish('hazard.event','PER',hazard('b'),.5,0)
        self.assertEqual(b.drops[0].where,'queue overflow');self.assertEqual(b.latest('hazard.event',0).payload['id'],'b')
    def test_seeded_delay_reproducible(self):
        def run(seed):
            b=Bus(seed=seed,delay_ms=12,jitter_ms=4)
            for i in range(20):b.publish('hazard.event','PER',hazard(str(i)),.5,i)
            b.advance(40);return b.delivery_latencies_ms
        self.assertEqual(run(9),run(9));self.assertNotEqual(run(9),run(10))


class TestPhysicsRegression(unittest.TestCase):
    def test_relative_motion_stationary_and_moving(self):
        w=WorldState(20.,objs=[Obj('a','vehicle',100.),Obj('b','vehicle',100.,speed_ms=10.)])
        for _ in range(1000):step(w)
        self.assertAlmostEqual(w.position_m,20.);self.assertAlmostEqual(w.objs[0].dist_m,80.);self.assertAlmostEqual(w.objs[1].dist_m,90.)
    def test_receding_object_gap_increases(self):
        w=WorldState(10.,objs=[Obj('a','vehicle',10.,speed_ms=20.)]);step(w,.1);self.assertAlmostEqual(w.objs[0].dist_m,11.)
    def test_ttc_nonclosing_and_collision(self):
        self.assertEqual(ttc_s(10.,20.,10.),1.);self.assertEqual(ttc_s(10.,10.,20.),INF);self.assertEqual(ttc_s(0.,10.,10.),0.)
        w=WorldState(20.,objs=[Obj('a','vehicle',.01)]);step(w,.001);self.assertTrue(w.collision);self.assertEqual(w.v_ms,0.)
    def test_other_lane_not_longitudinal_collision(self):
        w=WorldState(20.,objs=[Obj('a','vehicle',.01,lane='left')]);step(w,.001);self.assertFalse(w.collision)
    def test_friction_limit_and_nonnegative_speed(self):
        w=WorldState(.1,mu=.1,decel_target=9.,jerk=20.)
        for _ in range(1000):step(w)
        self.assertLessEqual(w.decel,.97*.1*G);self.assertEqual(w.v_ms,0.)
    def test_invalid_inputs(self):
        for kw in ({'mu':0},{'mu':-1},{'mu':float('nan')},{'v_ms':-1},{'visibility_m':-2},{'temp_c':float('inf')},{'health':{'camera':2,'lidar':1,'radar':1}}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):WorldState(**({'v_ms':20.}|kw))
        with self.assertRaises(ValueError):stop_dist_m(20,0)
        with self.assertRaises(ValueError):Obj('bad','vehicle',10.,speed_ms=-1.)
    def test_stop_distance_increases_on_lower_friction(self):
        self.assertGreater(stop_dist_m(20.,.2),stop_dist_m(20.,.8))
    def test_collision_recorded_at_integration_resolution(self):
        s=make_sim([Obj('a','vehicle',.03,det={'radar':1.})]);s.advance_to(10)
        self.assertTrue(s.metrics.collision);self.assertEqual(s.metrics.min_distance_m,0.);self.assertFalse(s.metrics.stop_completed)


class TestSafetyRegression(unittest.TestCase):
    def test_independent_veto_no_lane_request(self):
        s=make_sim([Obj('a','vehicle',15.,det={'radar':.99})]);s.advance_to(0)
        self.assertEqual(s.last_plan['maneuver'],'keep_lane');self.assertTrue(s.command.veto);self.assertEqual(s.command.brake_ms2,3.8);self.assertEqual(s.command.v_cmd,0.)
    def test_veto_persists_perception_dropout(self):
        s=make_sim([Obj('a','vehicle',55.,det={'radar':.99})]);s.advance_to(20);self.assertTrue(s.command.veto)
        s.agents['PER'].alive=False;s.advance_to(150)
        self.assertTrue(s.command.veto);self.assertEqual(s.command.brake_ms2,3.8);self.assertAlmostEqual(s.world.decel_target,3.8)
        self.assertIsNone(s.bus.latest('world.state',150))
    def test_veto_persists_safety_ttl_and_watchdog(self):
        s=make_sim([Obj('a','vehicle',55.,det={'radar':.99})]);s.advance_to(20);self.assertTrue(s.command.veto)
        s.agents['SAF'].alive=False;s.advance_to(100)
        self.assertIsNone(s.bus.latest('safety.decision',100));self.assertTrue(s.command.veto);self.assertEqual(s.command.brake_ms2,3.8)
        self.assertEqual(s.watchdog.mode,Mode.SAFE_STOP)
    def test_delayed_packets_cannot_clear_veto(self):
        s=make_sim([Obj('a','vehicle',55.,det={'radar':.99})]);s.advance_to(20);s.bus.delay_ms=100;s.advance_to(200)
        self.assertTrue(s.command.veto);self.assertEqual(s.command.brake_ms2,3.8);self.assertTrue(any(d.where=='on delivery' for d in s.bus.drops))
    def test_clear_requires_fresh_safe_perception(self):
        s=make_sim([Obj('a','vehicle',55.,det={'radar':.99})]);s.advance_to(20);self.assertTrue(s.command.veto)
        s.agents['PER'].alive=False;s.world.objs.clear();s.advance_to(80);self.assertTrue(s.command.veto)
        s.agents['PER'].alive=True;s.advance_to(120);self.assertFalse(s.command.veto)
    def test_dynamics_timeout_independent_actuation(self):
        s=make_sim();s.advance_to(0);s.agents['DYN'].alive=False;s.advance_to(120)
        self.assertTrue(s.command.stop_requested);self.assertEqual(s.command.v_cmd,0.);self.assertEqual(s.command.p_limit_kw,36.)
        self.assertGreater(s.world.decel_target,0.);self.assertEqual(s.watchdog.mode,Mode.MINIMAL_RISK)
    def test_camera_lidar_loss_blocks_lateral_and_requests_pull_over(self):
        s=make_sim();s.world.v2x.append('lane_closure_300m');s.advance_to(100)
        self.assertTrue(s.command.lane_change_allowed);s.world.health.update(camera=0.,lidar=0.);s.advance_to(110)
        self.assertTrue(s.command.pull_over_requested);self.assertFalse(s.command.lane_change_allowed);self.assertTrue(s.command.stop_requested)
        lat=s.world.lateral_m;s.advance_to(300);self.assertEqual(s.world.lateral_m,lat)
    def test_cabin_failure_not_r5(self):
        s=make_sim();s.advance_to(0);s.agents['CAB'].alive=False;s.advance_to(1200)
        self.assertTrue(s.command.audio_only);self.assertNotIn('R5',s.command.fired);self.assertEqual(s.watchdog.mode,Mode.NOMINAL);self.assertFalse(s.command.stop_requested)
        self.assertIsNotNone(s.trace.frames[-1]['fallback_voice'])
    def test_combined_fault_brake_not_weakened(self):
        s=make_sim([Obj('a','vehicle',50.,det={'radar':.99})]);s.advance_to(10);s.agents['DYN'].alive=False;s.agents['PER'].alive=False;s.advance_to(130)
        self.assertEqual(s.command.brake_ms2,3.8);self.assertEqual(s.command.p_limit_kw,36.);self.assertEqual(s.command.v_cmd,0.)
    def test_never_started_safety_detected(self):
        s=make_sim();s.agents['SAF'].alive=False;s.advance_to(30);self.assertEqual(s.watchdog.mode,Mode.SAFE_STOP);self.assertTrue(s.command.stop_requested)
    def test_heartbeat_rejects_backwards_time(self):
        w=Watchdog();w.beat('NAV',100)
        with self.assertRaises(ValueError):w.beat('NAV',50)
    def test_beat_rejects_backwards_and_duplicate(self):
        s=make_sim();s.advance_to(50)
        for t in (49,50):
            with self.assertRaises(ValueError):s.beat(t,'bad','bad')
    def test_fault_injection_invalid_world_rejected(self):
        s=make_sim();s.advance_to(0)
        with self.assertRaises(ValueError):s.beat(10,'invalid','',lambda x:setattr(x.world,'mu',0.))
        self.assertEqual(s.world.mu,.8)
    def test_pure_cycle_and_cap_composition(self):
        core=ArbitrationCore();x=ArbitrationInput(90.,95.,v_safety_max=30.,v_thermal_max=60.,p_limit=48.,fallback_speed_cap=50.,fallback_power_cap=36.,held_veto=True)
        a=core.cycle(x);b=core.cycle(x);self.assertEqual(a,b);self.assertEqual(vars(core),{});self.assertEqual(x.v_nav,90.);self.assertEqual(a.v_cmd,0.);self.assertLessEqual(a.p_cmd,36.)
    def test_randomized_cap_invariants(self):
        rng=random.Random(15);core=ArbitrationCore()
        for _ in range(300):
            x=ArbitrationInput(rng.uniform(0,130),rng.uniform(0,200),v_safety_max=rng.uniform(0,130),v_thermal_max=rng.uniform(0,130),p_limit=rng.uniform(0,120),fallback_speed_cap=rng.uniform(0,130),fallback_power_cap=rng.uniform(0,120),held_veto=rng.choice([True,False]),stop_requested=rng.choice([True,False]))
            r=core.cycle(x)
            self.assertTrue(0<=r.v_cmd<=min(x.v_nav,x.v_safety_max,x.v_thermal_max,x.fallback_speed_cap));self.assertTrue(0<=r.p_cmd<=min(x.p_demand,x.p_limit,x.fallback_power_cap))
            if x.held_veto or x.stop_requested:self.assertEqual(r.v_cmd,0.)
            if x.held_veto:self.assertEqual(r.brake_ms2,3.8)


class TestTraceAndScenario(unittest.TestCase):
    def test_strict_json_and_frame_grid(self):
        s=make_sim();s.advance_to(105)
        with TemporaryDirectory() as d:
            p=Path(d)/'trace.json';s.export_trace(p)
            data=json.loads(p.read_text(),parse_constant=lambda x:self.fail(f'invalid constant {x}'))
        self.assertEqual([f['t_ms'] for f in data['frames']],list(range(0,106,10)))
        self.assertIsNone(data['metrics']['min_ttc_s']);self.assertEqual(data['timing']['budget_ms'],50.)
        self.assertEqual(strict([float('inf'),float('-inf'),float('nan')]),[None,None,None])
        self.assertGreater(data['timing']['compute_wall_clock_by_stage']['arbitration']['count'],0)
    def test_reset_and_seed_reproduce_physical_trace(self):
        s=make_sim([Obj('a','vehicle',55.,det={'radar':.99})],seed=5,delay_ms=2,jitter_ms=1)
        s.advance_to(300);frames=s.trace.frames;metrics=s.metrics.result();s.agents['PER'].alive=False;s.reset();self.assertTrue(s.agents['PER'].alive);self.assertFalse(s.held_veto)
        s.advance_to(300);self.assertEqual(s.trace.frames,frames);self.assertEqual(s.metrics.result(),metrics)
    def test_timing_stats_known_values(self):
        result=stats([1.,2.,10.,1.]);self.assertEqual(result['p99_ms'],10.);self.assertEqual(result['jitter_p99_ms'],9.)
    def test_all_four_scenarios(self):
        for key in 'ABCF':
            with self.subTest(key=key):
                result=run_scenario(key,quiet);self.assertTrue(all(p for _,p in result.checks),result.checks)
                self.assertEqual(result.simulation.trace.frames[0]['t_ms'],0)
                self.assertFalse(result.metrics['collision'])

if __name__=='__main__': unittest.main()
