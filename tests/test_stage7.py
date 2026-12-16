from pathlib import Path
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

from backend.main import create_app
from mac_sim.evaluation import Experiment
from mac_sim.footprints import swept_contact
from mac_sim.run_config import RunConfig
from mac_sim.plant import Obj, WorldState, step


class RevisedDrivingTests(unittest.TestCase):
    def test_swept_contact_requires_the_two_axes_to_overlap_at_the_same_time(self):
        self.assertFalse(swept_contact(4.7,4.5,1.8,2.2,2.3,.95))
        self.assertTrue(swept_contact(4.7,4.4,2.1,1.8,2.3,.95))
        adjacent=WorldState(12.,objs=[Obj('same-z','vehicle',-3.,lat_m=1.9005)],
                            target_lateral_m=3.6,footprint_model=True)
        step(adjacent)
        self.assertTrue(adjacent.collision)
        clear=WorldState(12.,objs=[Obj('next-lane','vehicle',-3.,lat_m=3.6)],footprint_model=True)
        step(clear)
        self.assertFalse(clear.collision)

    def test_urban_response_precedes_clearance_and_reroute(self):
        run=Experiment(RunConfig(scenario='B',seed=42,compare_baseline=False)).run()
        frames=run.sim.trace.frames
        self.assertFalse(run.sim.metrics.collision)
        first=next(frame for frame in frames if frame['t_ms']==40)
        middle=next(frame for frame in frames if frame['t_ms']==3300)
        a=next(o for o in first['obstacles'] if o['id']=='ped-0')
        b=next(o for o in middle['obstacles'] if o['id']=='ped-0')
        self.assertGreater(a['lateral_m'],4.)
        self.assertLess(b['lateral_m'],0.)
        self.assertAlmostEqual(a['center_position_m'],b['center_position_m'])
        self.assertTrue(any(frame['decision']['veto'] for frame in frames[:560]))
        self.assertEqual(next(frame['t_ms'] for frame in frames if frame['target_lateral_m']<-.1),5700)

    def test_thermal_pass_clears_the_lead_before_returning_under_cap(self):
        run=Experiment(RunConfig(scenario='C',seed=42,duration_ms=30000,compare_baseline=False)).run()
        frames=run.sim.trace.frames
        passing=next(frame for frame in frames if frame['target_lateral_m']<-3.)
        returning=next(frame for frame in frames if frame['navigation']['maneuver']=='return_center')
        self.assertLess(passing['t_ms'],returning['t_ms'])
        lead=next(actor for actor in returning['obstacles'] if actor['id']=='lead')
        self.assertLess(lead['center_position_m']-returning['position_m'],-12.)
        self.assertAlmostEqual(frames[-1]['lateral_m'],0.,places=2)
        self.assertEqual(frames[-1]['power_cap_kw'],48.)
        self.assertFalse(run.sim.metrics.collision)

    def test_traffic_recovers_after_obstacle_removal(self):
        run=Experiment(RunConfig(scenario='TRAFFIC',seed=42,duration_ms=28000,compare_baseline=False)).run()
        frames=run.sim.trace.frames
        clear=next(frame for frame in frames if frame['t_ms']==19500)
        self.assertFalse(any(actor['id']=='traffic-obstruction' for actor in clear['obstacles']))
        self.assertGreater(frames[-1]['speed_kmh'],45.)
        self.assertFalse(run.sim.metrics.collision)


class ArchivedLifecycleTests(unittest.TestCase):
    def test_guest_completed_runs_free_slots_and_replay_across_archive_chunks(self):
        with tempfile.TemporaryDirectory() as temp, TestClient(create_app(Path(temp)/'test.sqlite3')) as client:
            self.assertEqual(client.post('/api/v1/auth/demo').status_code,200)
            completed=[]
            for duration in (5200,200,200,200):
                response=client.post('/api/v1/runs',json={'config':{'scenario':'CUSTOM','duration_ms':duration},'rate':0})
                self.assertEqual(response.status_code,201,response.text)
                run='/api/v1/runs/'+response.json()['id']
                self.assertEqual(client.post(run+'/control',json={'action':'start'}).status_code,200)
                for _ in range(300):
                    if client.get(run).json()['state']=='completed': break
                    time.sleep(.02)
                else: self.fail('run never completed')
                completed.append(run)
            self.assertEqual(len(client.get('/api/v1/runs').json()),4)
            page=client.get(completed[0]+'/frames?offset=247&limit=10').json()
            self.assertEqual([frame['t_ms'] for frame in page['frames']],list(range(2470,2570,10)))
            self.assertEqual(client.get(completed[0]+'/trace').json()['frames'][250]['t_ms'],2500)
            self.assertTrue(client.get(completed[0]+'/results').json()['complete'])
            self.assertEqual(client.post('/api/v1/auth/logout').status_code,204)
            self.assertEqual(client.post('/api/v1/auth/demo').status_code,200)
            self.assertEqual(client.get(completed[0]).status_code,404)
