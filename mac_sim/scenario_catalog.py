"""Single schedule source for CLI, paired evaluation and live API."""
from dataclasses import dataclass
from typing import Callable
from .plant import WorldState, Obj

@dataclass(frozen=True)
class ScheduledEvent:
    t_ms: int
    title: str
    description: str
    action: Callable | None = None

@dataclass(frozen=True)
class ScenarioDefinition:
    key: str
    world: WorldState
    cruise_kmh: float
    duration_ms: int
    events: tuple[ScheduledEvent, ...]

def _a():
    world = WorldState(90 / 3.6, mu=0.4, visibility_m=40.0, rear_gap_m=14.0)
    cruise = 90.0
    def rain(s):
        s.world.rain_intensity=.8
        s.world.health.update(camera=.41,lidar=.55,radar=.70)
    def obstacle(s):
        s.world.objs.append(Obj('obj-1','unknown',95.,det={'lidar':.58,'radar':.55},footprint_kind='stalled_vehicle'))
    def classify(s):
        s.world.health['camera']=.70
        o=next(o for o in s.world.objs if o.id=="obj-1")
        o.kind='stalled_vehicle'
        o.det={'camera':.8,'lidar':.5,'radar':.9}
    events = (
        ScheduledEvent(0, 'Cruise', 'Initial conditions'),
        ScheduledEvent(1, 'Rain spike', 'Single camera degradation', rain),
        ScheduledEvent(32, 'Object appears', 'Stationary obstacle introduced at 95 m', obstacle),
        ScheduledEvent(120, 'Hazard response', 'Periodic agents have run'),
        ScheduledEvent(3600, 'Classification', 'Camera recovers; same physical obstacle', classify),
        ScheduledEvent(8700, 'Recovery window', 'Actual physics and fault recovery'),
        ScheduledEvent(16000, 'End of observation', 'No forced target values'),
    )
    return ScenarioDefinition("A", world, cruise, 16000, events)


def _b(footprints=False):
    world = WorldState(38 / 3.6, mu=0.8, visibility_m=500.0, rear_gap_m=8.4, regen_soc_cap_kw=14.0)
    cruise = 38.0
    def crowd(s):
        w=s.world
        if footprints:
            w.objs.extend(Obj(f'ped-{i}','pedestrian',40.+i,'crosswalk',{'camera':.95,'lidar':.90,'radar':.62},
                              lat_m=4.6+i*.16,lateral_speed_ms=-1.65) for i in range(3))
            w.objs.append(Obj('cyc-1','cyclist',16.,'right',{'camera':.9,'lidar':.9,'radar':.7},speed_ms=4.))
            return
        w.objs.extend(Obj(f'ped-{i}','pedestrian',25.,'crosswalk',{'camera':.9,'lidar':.9,'radar':.6}) for i in range(3))
        w.objs.append(Obj('cyc-1','cyclist',6.,'right',{'camera':.9,'lidar':.9,'radar':.7},lat_m=2.1,speed_ms=4.))
        w.n_background=37;w.v2x.append('lane_closure_300m')
    def clear(s):
        s.world.objs=[o for o in s.world.objs if o.lane!='crosswalk']
        s.world.rear_gap_m=22.
        if footprints: s.world.v2x.append('lane_closure_300m')
    if footprints:
        return ScenarioDefinition('B',world,cruise,14500,(
            ScheduledEvent(0,'Urban approach','Initial speed 38 km/h.'),
            ScheduledEvent(40,'Crossing begins','Three pedestrians cross on continuous lateral trajectories. A cyclist travels in the right lane.',crowd),
            ScheduledEvent(5600,'Crosswalk clear','The pedestrians have crossed the center and left lanes. The approach opens and the lane closure notice arrives.',clear),
            ScheduledEvent(14500,'End of observation','Recorded urban recovery and route position.'),))
    events = (
        ScheduledEvent(0, 'Cruise', 'Nominal urban drive'),
        ScheduledEvent(40, 'Crowded scene', 'Pedestrians waiting at crosswalk, cyclist and V2X notice', crowd),
        ScheduledEvent(110, 'Rear gap', 'Lane change is subject to actual safety approval'),
        ScheduledEvent(900, 'Deceleration', 'Jerk-limited braking'),
        ScheduledEvent(2300, 'Crosswalk clear', 'Pedestrians leave crossing; rear gap opens externally', clear),
        ScheduledEvent(6500, 'Reroute', 'Lateral maneuver is integrated'),
        ScheduledEvent(8500, 'End of observation', 'Physical lateral position and speed'),
    )
    return ScenarioDefinition("B", world, cruise, 8500, events)


def _c(footprints=False):
    world = WorldState(120 / 3.6, mu=0.8, visibility_m=1000.0, rear_gap_m=200.0, same_lane_rear_gap_s=1.6)
    cruise = 120.0
    def spike(s):
        s.world.temp_c+=2.6;s.world.cool_c_min=1.;s.update_power()
    def lead(s):
        s.world.lead_slow=True
        # Newly introduced physical lead; gap and speed are explicit scenario assumptions.
        s.world.objs.append(Obj('lead','vehicle',125. if footprints else 200.,det={'camera':.9,'lidar':.9,'radar':.9},speed_ms=78/3.6 if footprints else 28.))
    events = (
        ScheduledEvent(0, 'Cruise', 'Initial pack temperature 44 C'),
        ScheduledEvent(1, 'Thermal spike', 'Pack sensor step and degraded cooling', spike),
        ScheduledEvent(60, 'Slower lead', 'Moving lead vehicle appears', lead),
        ScheduledEvent(200, 'Derate', 'Observe periodic thermal and arbitration decisions'),
        ScheduledEvent(7500, 'Thermal plan', 'Observe following and passing under the persistent thermal cap' if footprints else 'Observe persistent cap and rest-area plan'),
        ScheduledEvent(90000, 'Cooling', 'End of 90 s observation'),
    )
    return ScenarioDefinition("C", world, cruise, 90000, events)


def _f():
    world = WorldState(25.0)
    cruise = 90.0
    def late(s):
        # Copy a valid payload and deliver with age 100 ms > its 66 ms TTL.
        msg=s.bus.latest('world.state',s.t_ms-1)
        if msg is not None:
            s.bus.publish('world.state','PER',msg.payload,msg.confidence,s.t_ms-100,deliver_ms=s.t_ms)
    events = (
        ScheduledEvent(0, 'Boot', 'All agents publish'),
        ScheduledEvent(10, 'Navigation failure', 'NAV stops', lambda s: setattr(s.agents['NAV'], 'alive', False)),
        ScheduledEvent(210, 'TTL expiration', 'No new navigation proposal'),
        ScheduledEvent(300, 'Heartbeat timeout', 'Three missed navigation heartbeats'),
        ScheduledEvent(1000, 'Late packet', 'Expired packet injected', late),
        ScheduledEvent(2300, 'Hold expires', 'Minimal-risk stop request'),
        ScheduledEvent(18000, 'End of observation', 'Actual stop outcome'),
    )
    return ScenarioDefinition("F", world, cruise, 18000, events)


CATALOG={'A':_a,'B':_b,'C':_c,'F':_f}

def scenario_definition(key,footprints=False):
    if key=='B': return _b(footprints)
    if key=='C': return _c(footprints)
    if key == 'TRAFFIC':
        return ScenarioDefinition('TRAFFIC',WorldState(70/3.6,visibility_m=180.),70.,45000,())
    if key == 'CUSTOM':
        return ScenarioDefinition('CUSTOM',WorldState(90/3.6),90.,20000,())
    return CATALOG[key]()
