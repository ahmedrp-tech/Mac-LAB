"""Separate deterministic traffic experiment using ordinary plant actors."""
import random
from .plant import Obj
from .scenario_catalog import ScheduledEvent


def traffic_events(config, seed):
    lanes=('ego','left','right')[:config.lanes]
    spacing={'sparse':42.,'moderate':26.,'dense':16.}[config.density]
    detect={'camera':.91,'lidar':.87,'radar':.92}
    rng=random.Random(seed)
    vehicles=[]
    for index in range(config.vehicle_count):
        lane=lanes[index%len(lanes)]
        distance=28.+(index//len(lanes))*spacing+(index%len(lanes))*6.+rng.uniform(0,3)
        speed=max(0.,config.traffic_speed_kmh*(.9+.2*rng.random()))/3.6
        vehicles.append(Obj(f'traffic-{index+1}', 'vehicle' if speed else 'stalled_vehicle', distance, lane, detect, speed_ms=speed))

    def deploy(sim):
        from copy import deepcopy
        sim.world.objs.extend(deepcopy(vehicles))

    def obstacle(sim):
        sim.world.objs.append(Obj('traffic-obstruction','stalled_vehicle',65.,'ego',detect))

    def vulnerable(sim):
        lane=lanes[-1]
        if config.pedestrians:
            sim.world.objs.append(Obj('traffic-pedestrian','pedestrian',72.,lane,detect,speed_ms=1.3))
        if config.cyclists:
            sim.world.objs.append(Obj('traffic-cyclist','cyclist',58.,lane,detect,speed_ms=5.2))

    def recover(sim):
        sim.world.objs=[actor for actor in sim.world.objs if actor.id not in {
            'traffic-obstruction','traffic-pedestrian','traffic-cyclist'}]

    events=[ScheduledEvent(0,'Traffic enters','Configured vehicles move at their assigned speeds.',deploy)]
    if config.stationary_obstacle:
        events.append(ScheduledEvent(5500,'Stationary obstruction','An additional actor enters the center lane.',obstacle))
    if config.pedestrians or config.cyclists:
        events.append(ScheduledEvent(12000,'Vulnerable road users','Configured pedestrian or cyclist actors enter the route.',vulnerable))
    if config.recovery and (config.stationary_obstacle or config.pedestrians or config.cyclists):
        events.append(ScheduledEvent(19500,'Course clearance','The course operator removes the temporary actors.',recover))
    return events
