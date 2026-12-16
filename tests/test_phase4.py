"""Release acceptance: full engine traces, deterministic fault replay and lifecycle."""
import json
import math
import unittest
from mac_sim.evaluation import Experiment
from mac_sim.run_config import RunConfig, TimedFault
from mac_sim.config import FRICTION_UTILIZATION, G, TIMEOUT_MS
from backend.schemas import Frame, RunResult
from backend.services.runs import Run, RunError

class ReleaseAcceptance(unittest.TestCase):
    def test_startup_deadline_is_not_reported_as_a_heartbeat(self):
        cfg = RunConfig(scenario='CUSTOM', duration_ms=100, faults=[
            TimedFault.model_validate({'t_ms': 0, 'fault': {'kind': 'kill_agent', 'agent': 'SAF'}}),
            TimedFault.model_validate({'t_ms': 50, 'fault': {'kind': 'restore_agent', 'agent': 'SAF'}}),
        ])
        e = Experiment(cfg).run()
        frames = e.sim.trace.frames
        self.assertIsNone(frames[0]['agents']['SAF']['last_beat_ms'])
        self.assertEqual(frames[0]['agents']['PER']['last_beat_ms'], 0)
        self.assertTrue(frames[0]['decision']['stop_requested'])
        before, deadline = frames[TIMEOUT_MS['SAF'] // 10 - 1:TIMEOUT_MS['SAF'] // 10 + 1]
        self.assertFalse(before['agents']['SAF']['timed_out'])
        self.assertTrue(deadline['agents']['SAF']['timed_out'])
        self.assertEqual(deadline['mode'], 'SAFE_STOP')
        self.assertEqual(frames[5]['agents']['SAF']['last_beat_ms'], 50)
        self.assertTrue(all(f['agents']['SAF'] == {
            'alive': False, 'last_beat_ms': None, 'timed_out': False,
        } for f in e.baseline.trace.frames))

    def test_all_presets_paired_trace_invariants(self):
        for scenario in ('A','B','C','F'):
            with self.subTest(scenario=scenario):
                e=Experiment(RunConfig(scenario=scenario,seed=42)).run()
                result=e.result(); RunResult.model_validate(result)
                self.assertTrue(result['complete'])
                for name in ('arbitrated','baseline'):
                    doc=e.document(name); fs=doc['frames']
                    self.assertEqual([f['t_ms'] for f in fs],list(range(0,e.duration_ms+1,10)))
                    self.assertEqual(doc['metrics'],result[name]['metrics'])
                    self.assertEqual(fs[-1]['metrics'],doc['metrics'])
                    self.assertEqual(doc['events'],result['events'])
                    json.dumps(doc,allow_nan=False)
                    previous=None
                    for f in fs:
                        Frame.model_validate(f)
                        self.assertGreaterEqual(f['speed_kmh'],0)
                        self.assertLessEqual(f['decel_ms2'],FRICTION_UTILIZATION*f['mu']*G+1e-8)
                        if previous:
                            self.assertGreaterEqual(f['position_m'],previous['position_m']-1e-9)
                            self.assertGreaterEqual(f['energy_used_kwh'],previous['energy_used_kwh']-1e-9)
                            self.assertGreaterEqual(f['energy_recovered_kwh'],previous['energy_recovered_kwh']-1e-9)
                            if previous['collision']: self.assertTrue(f['collision'])
                        previous=f
                self.assertEqual(e.document()['fault_schedule'],e.document('baseline')['fault_schedule'])

    def test_live_faults_replay_exact_physical_trace(self):
        for seed in (0,42,2026):
            with self.subTest(seed=seed):
                cfg=RunConfig(scenario='CUSTOM',seed=seed,duration_ms=1600,speed_kmh=60.,delay_ms=3,jitter_ms=4)
                e=Experiment(cfg)
                for _ in range(301): e.step()
                for raw in ({'t_ms':301,'fault':{'kind':'sudden_obstacle','distance_m':55.}},
                            {'t_ms':700,'fault':{'kind':'kill_agent','agent':'PER'}},
                            {'t_ms':1100,'fault':{'kind':'restore_agent','agent':'PER'}}):
                    f=TimedFault.model_validate(raw);e.schedule(f.t_ms,f.fault)
                e.run()
                replay=Experiment(cfg)
                for item in e.fault_schedule:
                    f=TimedFault.model_validate({k:v for k,v in item.items() if k!='event_id'});replay.schedule(f.t_ms,f.fault)
                replay.run()
                self.assertEqual(e.events,replay.events)
                self.assertEqual(e.sim.trace.frames,replay.sim.trace.frames)
                self.assertEqual(e.baseline.trace.frames,replay.baseline.trace.frames)

    def test_reset_generation_clears_cursors_and_live_faults(self):
        r=Run('examiner',RunConfig(scenario='CUSTOM',duration_ms=100),0)
        try:
            r.experiment.run();r.state='completed'; old=r.generation
            r.control('reset');packet,total=r.packet(old,11,4)
            self.assertEqual(packet['generation'],old+1)
            self.assertEqual((packet['offset'],packet['event_offset'],total),(0,0,0))
            self.assertEqual(packet['state'],'ready')
            self.assertEqual(r.experiment.fault_schedule,[])
            with self.assertRaises(RunError):r.result()
        finally:r.close()

    def test_stream_capacity_released(self):
        r=Run('examiner',RunConfig(scenario='CUSTOM',duration_ms=100),0)
        try:
            r.acquire_stream();r.acquire_stream()
            with self.assertRaises(RunError) as err:r.acquire_stream()
            self.assertEqual(err.exception.status,429)
            r.release_stream();r.acquire_stream();r.release_stream();r.release_stream()
            self.assertEqual(r.stream_count,0)
        finally:r.close()

    def test_infeasible_obstacle_is_not_a_safe_stop(self):
        cfg=RunConfig.model_validate({'scenario':'CUSTOM','speed_kmh':90.,'duration_ms':1000,'faults':[{'t_ms':0,'fault':{'kind':'sudden_obstacle','distance_m':1.}}]})
        e=Experiment(cfg).run()
        for k in ('arbitrated','baseline'):
            m=e.result()[k]['metrics'];self.assertTrue(m['collision']);self.assertFalse(m['stop_completed']);self.assertIsNone(m['stopping_time_s'])
