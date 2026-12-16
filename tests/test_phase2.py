"""Actual simulation, API and lifecycle regression tests; no mocked engine."""
import json
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
from io import StringIO
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from backend.main import SPAStaticFiles, create_app
from backend.schemas import Frame, RunResult, StreamPacket
from mac_sim.__main__ import main
from mac_sim.evaluation import Experiment
from mac_sim.run_config import RunConfig
from mac_sim.scenarios import run_scenario
from mac_sim.config import TOPICS


def cfg(**kwargs):
    return RunConfig.model_validate({'scenario':'CUSTOM','duration_ms':1000,**kwargs})

def reject_constant(x):
    raise ValueError(f'nonfinite JSON: {x}')

class EvaluationTests(unittest.TestCase):
    def test_shared_presets_match_legacy_arbitrated(self):
        for key in ('A','B','C','F'):
            with self.subTest(key=key):
                old=run_scenario(key,lambda _:None).simulation
                new=Experiment(RunConfig(scenario=key,compare_baseline=False,driving_model='reference-v1')).run().sim
                self.assertEqual(old.trace.frames,new.trace.frames)
                self.assertEqual(old.metrics.result(),new.metrics.result())

    def test_paired_spawn_same_world_and_time(self):
        e=Experiment(cfg(duration_ms=5000,faults=[{'t_ms':1000,'fault':{'kind':'kill_agent','agent':'DYN'}},
            {'t_ms':3000,'fault':{'kind':'sudden_obstacle','distance_m':80,'speed_kmh':20}}]))
        self.assertEqual(e.sim.world,e.baseline.world)
        self.assertIsNot(e.sim.world,e.baseline.world)
        e.run(); a,b=e.sim,e.baseline
        self.assertNotAlmostEqual(a.world.position_m,b.world.position_m)
        self.assertAlmostEqual(a.world.position_m+a.world.objs[0].dist_m,b.world.position_m+b.world.objs[0].dist_m,places=7)
        self.assertEqual(e.events[-1]['t_ms'],3000)
        self.assertEqual(set(e.events[-1]['outcomes']),{'arbitrated','baseline'})

    def test_no_safety_or_ttl_in_baseline(self):
        e=Experiment(cfg(duration_ms=1000,faults=[{'t_ms':100,'fault':{'kind':'kill_agent','agent':'NAV'}},
            {'t_ms':800,'fault':{'kind':'stale_ttl','topic':'world.state','age_ms':500}}])).run()
        b=e.baseline; a=e.sim
        self.assertFalse(b.bus.enforce_ttl)
        self.assertEqual(b.bus.published_by_topic['safety.decision'],0)
        self.assertEqual(b.bus.ttl_drop_count,0)
        self.assertIsNotNone(b.bus.latest('plan.proposal',1000))
        self.assertTrue(b.bus.latest('plan.proposal',1000).expired(1000))
        self.assertTrue(all(f['decision']['rule']=='BASELINE' and not f['decision']['veto'] and f['mode'] is None for f in b.trace.frames))
        self.assertTrue(any(f['decision']['rule']=='R5' or 'R5' in f['decision']['fired'] for f in a.trace.frames))
        self.assertGreater(a.bus.ttl_drop_count,0)
        self.assertIsNone(e.result()['baseline']['timing']['perception_to_command_simulated']['p99_ms'])

    def test_seeded_paired_replay_excludes_wall_clock_metrics(self):
        config=cfg(seed=12,delay_ms=4,jitter_ms=3, faults=[{'t_ms':100,'fault':{'kind':'sudden_obstacle','distance_m':100}}])
        a,b=[Experiment(config).run() for _ in range(2)]
        self.assertEqual(a.sim.trace.frames,b.sim.trace.frames)
        self.assertEqual(a.baseline.trace.frames,b.baseline.trace.frames)
        self.assertEqual(a.events,b.events)
        self.assertEqual(a.sim.bus.delivery_latencies_ms,b.sim.bus.delivery_latencies_ms)

    def test_fault_variants_and_persistent_sensor_loss(self):
        faults=[(10,{'kind':'sensor_loss','sensors':['camera','lidar']}),
            (40,{'kind':'weather','rain':0.5,'visibility_m':80,'mu':.4}),
            (100,{'kind':'thermal_spike','delta_c':4}),
            (200,{'kind':'kill_agent','agent':'CAB'}),
            (300,{'kind':'restore_agent','agent':'CAB'}),
            (400,{'kind':'sensor_restore','sensors':['camera','lidar']}),
            (500,{'kind':'bus_delay','delay_ms':100,'jitter_ms':5}),
            (600,{'kind':'sudden_obstacle','distance_m':80}),
            (900,{'kind':'stale_ttl','age_ms':500})]
        e=Experiment(cfg(faults=[{'t_ms':t,'fault':f} for t,f in faults])).run(); a=e.sim.trace.frames
        self.assertEqual(a[5]['health']['camera'],0)
        self.assertEqual(a[5]['health']['lidar'],0)
        self.assertGreater(a[40]['health']['camera'],0)
        self.assertGreater(a[10]['battery_temp_c'],a[0]['battery_temp_c'])
        self.assertFalse(a[20]['agents']['CAB']['alive']);self.assertTrue(a[30]['agents']['CAB']['alive'])
        self.assertEqual(e.sim.bus.delay_ms,100);self.assertEqual(e.baseline.bus.delay_ms,100)
        self.assertEqual(len(e.fault_schedule),len(faults));self.assertEqual(len(e.events),len(faults))
        self.assertEqual(a[5]['rain_intensity'],.5)

    def test_injected_sensor_failure_persists_through_preset_recovery(self):
        e=Experiment(RunConfig(scenario='A',duration_ms=3700,compare_baseline=False,
            faults=[{'t_ms':200,'fault':{'kind':'sensor_loss','sensors':['camera']}}])).run()
        self.assertEqual(e.sim.world.health['camera'],0)

    def test_fault_early_replay_reports_skip(self):
        e=Experiment(cfg(faults=[{'t_ms':0,'fault':{'kind':'stale_ttl','age_ms':500}}])).run()
        self.assertIn('skipped',e.events[0]['outcomes']['arbitrated'])

    def test_neither_controller_collision_is_legitimate(self):
        e=Experiment(cfg()).run();r=e.result()
        self.assertFalse(r['arbitrated']['metrics']['collision']);self.assertFalse(r['baseline']['metrics']['collision'])
        self.assertIsNone(r['delta_arbitrated_minus_baseline']['min_distance_m'])

    def test_collision_not_hidden_when_initial_conditions_infeasible(self):
        e=Experiment(cfg(duration_ms=1000,speed_kmh=90,faults=[{'t_ms':0,'fault':{'kind':'sudden_obstacle','distance_m':1}}])).run()
        self.assertTrue(e.sim.world.collision);self.assertTrue(e.baseline.world.collision)
        self.assertTrue(e.result()['arbitrated']['metrics']['collision'])

    def test_invalid_config(self):
        bad=[{'mu':0},{'mu':-1},{'mu':1e-300},{'seed':True},{'speed_kmh':float('nan')},{'duration_ms':111},
             {'rain':1.1},{'delay_ms':-1},{'visibility_m':-1},
             {'faults':[{'t_ms':1001,'fault':{'kind':'kill_agent','agent':'PER'}}]},
             {'faults':[{'t_ms':1,'fault':{'kind':'stale_ttl','age_ms':1}}]},
             {'faults':[{'t_ms':1,'fault':{'kind':'sensor_loss','sensors':['camera','camera']}}]},
             {'faults':[{'t_ms':1,'fault':{'kind':'arbitrary_code','code':'print(1)'}}]}]
        for item in bad:
            with self.subTest(item=item),self.assertRaises(ValidationError): cfg(**item)

    def test_export_schema_and_strict_json(self):
        e=Experiment(cfg()).run(); doc=e.document()
        json.loads(json.dumps(doc,allow_nan=False),parse_constant=reject_constant)
        for f in doc['frames']: Frame.model_validate(f)
        RunResult.model_validate(e.result())
        self.assertEqual([f['t_ms'] for f in doc['frames']],list(range(0,1001,10)))
        self.assertIsNone(doc['frames'][0]['distance_m'])
        self.assertEqual(doc['frames'][0]['controller'],'arbitrated')
        self.assertEqual(doc['schema_version'],2)

    def test_cli_paired_exports(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp);config=path/'custom.json';config.write_text('{"scenario":"CUSTOM","duration_ms":100}')
            with redirect_stdout(StringIO()):
                self.assertEqual(main(['--config',str(config),'--compare-baseline','--export-trace',str(path/'trace.json'),'--results',str(path/'results.json')]),0)
            self.assertEqual(json.loads((path/'trace.json').read_text())['controller'],'arbitrated')
            self.assertEqual(json.loads((path/'trace-baseline.json').read_text())['controller'],'baseline')
            self.assertTrue(json.loads((path/'results.json').read_text())['complete'])


class SPAFallbackTests(unittest.TestCase):
    def test_spa_fallback_preserves_reserved_404s_and_deep_links(self):
        assets = TemporaryDirectory()
        self.addCleanup(assets.cleanup)
        Path(assets.name, 'index.html').write_text('<main>SPA index</main>', encoding='utf-8')
        app = FastAPI()
        app.mount('/', SPAStaticFiles(directory=assets.name, html=True))
        client = TestClient(app)
        self.addCleanup(client.close)
        for method in ('GET', 'HEAD'):
            for path in ('/api/v1/unknown', '/assets/no-such', '/assets/no-such.js'):
                with self.subTest(method=method, path=path):
                    response = client.request(method, path)
                    self.assertEqual(response.status_code, 404)
                    self.assertNotIn('text/html', response.headers['content-type'])
            for path in ('/lab', '/results/abcdef'):
                with self.subTest(method=method, path=path):
                    response = client.request(method, path)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn('text/html', response.headers['content-type'])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.app=create_app();self.c=TestClient(self.app);self.c.__enter__();self.addCleanup(self.c.__exit__,None,None,None)
        self.base='/api/v1'

    def login(self):
        r=self.c.post(self.base+'/auth/demo'); self.assertEqual(r.status_code,200);return r

    def create(self,rate=0,**kwargs):
        config={'scenario':'CUSTOM','duration_ms':1000,**kwargs}
        r=self.c.post(self.base+'/runs',json={'config':config,'rate':rate});self.assertEqual(r.status_code,201,r.text)
        return self.base+'/runs/'+r.json()['id']

    def control(self,root,action): return self.c.post(root+'/control',json={'action':action})

    def wait_done(self,root):
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            r=self.c.get(root).json()
            if r['state'] in ('completed','stopped','failed'): return r
            time.sleep(.015)
        self.fail('run did not become terminal')

    def test_auth_cookie_logout_and_catalog(self):
        self.assertEqual(self.c.get(self.base+'/catalog').status_code,401)
        self.assertFalse(self.c.get(self.base+'/auth/session').json()['authenticated'])
        r=self.login();self.assertIn('HttpOnly',r.headers['set-cookie']);self.assertIn('SameSite=strict',r.headers['set-cookie'])
        catalog=self.c.get(self.base+'/catalog').json();self.assertEqual(catalog['sample_interval_ms'],10)
        self.assertEqual(set(catalog['rules']),{'R0','R1','R2','R3','R4','R5'})
        root=self.create();self.assertEqual(self.c.post(self.base+'/auth/logout').status_code,204)
        self.assertEqual(self.c.get(root).status_code,401);self.assertFalse(self.c.get(self.base+'/auth/session').json()['authenticated'])
        self.login();self.assertEqual(self.c.get(root).status_code,404)

    def test_owner_isolation(self):
        self.login();root=self.create()
        # A second HTTP client shares the already-running app, not a second lifespan.
        other=TestClient(self.app)
        self.addCleanup(other.close)
        other.post(self.base+'/auth/demo')
        self.assertEqual(other.get(root).status_code,404)
        self.assertEqual(other.post(root+'/control',json={'action':'start'}).status_code,404)
        self.assertEqual(self.c.get(root).status_code,200)

    def test_origin_host_and_body_limits(self):
        self.assertEqual(self.c.post(self.base+'/auth/demo',headers={'Origin':'https://evil.invalid'}).status_code,403)
        self.assertEqual(self.c.get(self.base+'/health',headers={'Host':'evil.invalid'}).status_code,400)
        self.login()
        self.assertEqual(self.c.post(self.base+'/runs',content=b'x'*65537).status_code,413)

    def test_validation_and_nonfinite_json(self):
        self.login()
        for bad in ({'mu':0},{'seed':'42'},{'unknown':True},{'duration_ms':121}):
            r=self.c.post(self.base+'/runs',json={'config':bad});self.assertEqual(r.status_code,422,r.text)
        for rate in (True,1.0):
            self.assertEqual(self.c.post(self.base+'/runs',json={'config':{},'rate':rate}).status_code,422)
        r=self.c.post(self.base+'/runs',content='{"config":{"mu":NaN}}',headers={'Content-Type':'application/json'})
        self.assertEqual(r.status_code,422);json.loads(r.text,parse_constant=reject_constant)

    def test_paired_run_results_frames_and_download(self):
        self.login();root=self.create(duration_ms=300)
        self.assertEqual(self.c.get(root+'/results').status_code,409)
        self.assertEqual(self.control(root,'start').status_code,200)
        r=self.wait_done(root);self.assertEqual(r['state'],'completed',r);self.assertEqual(r['frame_count'],31)
        results=self.c.get(root+'/results').json();self.assertTrue(results['complete']);self.assertIsNotNone(results['baseline'])
        page=self.c.get(root+'/frames',params={'offset':3,'limit':5}).json()
        self.assertEqual(page['next_offset'],8);self.assertEqual(page['frames'][0]['t_ms'],30)
        for controller in ('arbitrated','baseline'):
            r=self.c.get(root+'/trace',params={'controller':controller});self.assertEqual(r.status_code,200,r.text[:100])
            self.assertIn('attachment',r.headers['content-disposition']);doc=json.loads(r.text,parse_constant=reject_constant)
            self.assertEqual(doc['controller'],controller);self.assertEqual(len(doc['frames']),31)
        self.assertEqual(self.c.delete(root).status_code,204);self.assertEqual(self.c.get(root).status_code,404)

    def test_pause_live_inject_resume_stop_reset(self):
        self.login();root=self.create(rate=1,duration_ms=3000)
        self.assertEqual(self.control(root,'pause').status_code,409)
        self.control(root,'start');time.sleep(.07)
        r=self.control(root,'pause');self.assertEqual(r.status_code,200);elapsed=r.json()['elapsed_ms']
        time.sleep(.06);self.assertEqual(self.c.get(root).json()['elapsed_ms'],elapsed)
        r=self.c.post(root+'/faults',json={'fault':{'kind':'kill_agent','agent':'PER'}});self.assertEqual(r.status_code,202,r.text)
        receipt=r.json();self.assertEqual(receipt['t_ms'],elapsed+1)
        self.assertEqual(self.c.post(root+'/faults',json={'t_ms':0,'fault':{'kind':'kill_agent','agent':'CAB'}}).status_code,422)
        self.assertEqual(self.control(root,'resume').status_code,200);time.sleep(.08)
        self.assertEqual(self.control(root,'stop').status_code,200)
        event=self.c.get(root+'/events').json()['events'][0];self.assertEqual(event['event_id'],receipt['event_id']);self.assertEqual(event['t_ms'],receipt['t_ms'])
        r=self.c.get(root+'/results').json();self.assertFalse(r['complete']);self.assertEqual(len(r['fault_schedule']),1)
        reset=self.control(root,'reset').json();self.assertEqual(reset['generation'],2);self.assertEqual(reset['state'],'ready');self.assertEqual(reset['frame_count'],0)
        self.assertEqual(self.c.get(root+'/events').json()['events'],[])

    def test_stream_terminal_and_resume_cursor(self):
        self.login();root=self.create(duration_ms=600);self.control(root,'start');self.wait_done(root)
        r=self.c.get(root+'/stream');self.assertEqual(r.status_code,200);self.assertIn('text/event-stream',r.headers['content-type'])
        packets=[]
        for block in r.text.strip().split('\n\n'):
            if 'event: packet' in block:
                packet=json.loads(next(x[6:] for x in block.splitlines() if x.startswith('data: ')),parse_constant=reject_constant)
                StreamPacket.model_validate(packet);packets.append(packet)
        self.assertEqual(sum(len(p['frames']) for p in packets),61)
        self.assertEqual(sum(len(p['baseline_frames']) for p in packets),61)
        self.assertIn('event: end',r.text)
        resumed=self.c.get(root+'/stream',headers={'Last-Event-ID':'1:50:0'}).text
        self.assertIn('"offset":50',resumed);self.assertIn('"next_offset":61',resumed)
        self.assertEqual(self.c.get(root+'/stream',headers={'Last-Event-ID':'bad'}).status_code,400)

    def test_run_capacity_and_optional_baseline(self):
        self.login();root=self.create(compare_baseline=False,duration_ms=100)
        self.create(duration_ms=100)
        self.assertEqual(self.c.post(self.base+'/runs',json={'config':{'scenario':'CUSTOM','duration_ms':100},'rate':0}).status_code,429)
        self.control(root,'start');self.wait_done(root)
        self.assertIsNone(self.c.get(root+'/results').json()['baseline'])
        self.assertEqual(self.c.get(root+'/frames?controller=baseline').status_code,404)

    def test_openapi_contract(self):
        spec=self.c.get('/openapi.json').json();self.assertIn('StreamPacket',spec['components']['schemas'])
        self.assertIn('/api/v1/runs/{run_id}/stream',spec['paths'])

if __name__=='__main__': unittest.main()
