import unittest

from mac_sim.agents.navigation import NavigationAgent
from mac_sim.agents.perception import PerceptionAgent
from mac_sim.agents.safety import SafetyAgent
from mac_sim.bus import Bus
from mac_sim.config import LANE_WIDTH_M
from mac_sim.driving import following_speed
from mac_sim.evaluation import Experiment
from mac_sim.plant import Obj, WorldState
from mac_sim.run_config import RunConfig, TrafficConfig
from mac_sim.sensors import snapshot


class TrafficTests(unittest.TestCase):
    def test_default_traffic_pass_does_not_repeatedly_trigger_veto(self):
        run=Experiment(RunConfig(scenario='TRAFFIC',seed=42,compare_baseline=False)).run()
        frames=run.sim.trace.frames
        self.assertTrue(any(frame['navigation']['maneuver']=='overtake_left' for frame in frames))
        self.assertFalse(any(frame['decision']['veto'] for frame in frames if frame['t_ms']>=6000))
        self.assertFalse(run.sim.metrics.collision)

    def test_deferred_pass_respects_the_lead_in_the_entered_lane(self):
        original=Obj('original','vehicle',36.,det={'radar':1.},speed_ms=15.)
        target=Obj('target','vehicle',37.,'left',{'radar':1.},speed_ms=3.)
        world=WorldState(18.,objs=[original,target],lateral_m=-LANE_WIDTH_M/2,
                         target_lateral_m=-LANE_WIDTH_M,footprint_model=True)
        bus=Bus()
        observation=snapshot(world)
        nav=NavigationAgent(70.)
        nav.passing=original.id
        PerceptionAgent().step(observation,bus,0)
        nav.step(observation,bus,0)
        SafetyAgent().step(observation,bus,0)
        self.assertEqual(bus.latest('safety.decision',0).payload['lane_change'],'deferred')
        plan=bus.latest('plan.proposal',0).payload
        self.assertEqual(plan['maneuver'],'overtake_left')
        self.assertAlmostEqual(plan['v_kmh'],following_speed(target.dist_m,target.speed_ms,70.,world.mu))

    def test_shared_physical_actors_and_scheduled_clearance(self):
        config=RunConfig(scenario='TRAFFIC',seed=42,duration_ms=19600,speed_kmh=35.,
            traffic=TrafficConfig(vehicle_count=4,traffic_speed_kmh=48,density='dense',lanes=3,pedestrians=True))
        run=Experiment(config).run()
        a,b=[{f['t_ms']:f for f in sim.trace.frames} for sim in run.simulations]
        initial=a[0]['obstacles']
        self.assertEqual(initial,b[0]['obstacles'])
        self.assertEqual(len(initial),4)
        self.assertEqual(len({actor['lateral_m'] for actor in initial}),3)
        self.assertGreater(a[1000]['obstacles'][0]['position_m'],initial[0]['position_m']+10)
        for when,kind in ((5500,'stalled_vehicle'),(12000,'pedestrian'),(12000,'cyclist')):
            actor=next(obj for obj in a[when]['obstacles'] if obj['kind']==kind)
            peer=next(obj for obj in b[when]['obstacles'] if obj['id']==actor['id'])
            self.assertAlmostEqual(actor['position_m'],peer['position_m'])
        self.assertEqual([o['id'] for o in a[19500]['obstacles']],[o['id'] for o in initial])
        self.assertEqual([event['t_ms'] for event in run.events],[0,5500,12000,19500])
        self.assertIsNotNone(a[100]['distance_m'])
        self.assertTrue(any(message['topic']=='world.state' for message in a[100]['messages']))

    def test_stationary_vehicle_can_collide_under_existing_contact_rule(self):
        case=RunConfig(scenario='TRAFFIC',duration_ms=4500,speed_kmh=100.,compare_baseline=True,
                       traffic=TrafficConfig(vehicle_count=1,lanes=1,traffic_speed_kmh=0))
        run=Experiment(case).run()
        self.assertTrue(run.result()['baseline']['metrics']['collision'])
        self.assertTrue(any(frame['collision'] for frame in run.baseline.trace.frames))

    def test_original_serialization_keeps_original_configuration_shape(self):
        self.assertNotIn('traffic', RunConfig(scenario='A').model_dump())
        with self.assertRaises(ValueError):
            RunConfig(scenario='A',traffic=TrafficConfig())
