"""Typed fault injection; only trusted domain operations can mutate simulation."""
from .config import TOPICS
from .plant import Obj
from .run_config import Fault

NOMINAL_HEALTH={'camera':.92,'lidar':.95,'radar':.97}

def weather_health(rain):
    return {k: v*(1-rain*factor) for (k,v),factor in zip(NOMINAL_HEALTH.items(),(.65,.50,.20))}

def apply_weather(w,rain,visibility,mu=None):
    w.rain_intensity=rain
    w.visibility_m=visibility
    # Weather cannot revive an explicitly failed sensor.
    w.health.update({k: h if w.health[k]>0 else 0. for k,h in weather_health(rain).items()})
    if mu is not None:
        w.mu=mu

def apply_fault(sim,fault:Fault, event_id:str, *, absolute_obstacle_m=None):
    w=sim.world; k=fault.kind
    if k in ('kill_agent','restore_agent'):
        sim.agents[fault.agent].alive = k=='restore_agent'
        return 'applied'
    if k in ('sensor_loss','sensor_restore'):
        for sensor in fault.sensors:
            w.health[sensor]=0. if k=='sensor_loss' else weather_health(w.rain_intensity)[sensor]
    elif k=='thermal_spike':
        w.temp_c+=fault.delta_c; sim.update_power()
    elif k=='bus_delay':
        sim.bus.delay_ms=fault.delay_ms; sim.bus.jitter_ms=fault.jitter_ms
    elif k=='stale_ttl':
        # At tick 0 no previously published packet can be replayed.
        if sim.t_ms < fault.age_ms:
            return 'skipped: timestamp would precede run'
        msg=sim.bus.latest(fault.topic,max(0,sim.t_ms-1))
        if msg is None:
            return 'skipped: no available packet'
        if fault.age_ms<=TOPICS[fault.topic].ttl_ms:
            return 'skipped: age does not exceed topic TTL'
        sim.bus.publish(msg.topic,msg.sender,msg.payload,msg.confidence,
                        sim.t_ms-fault.age_ms,deliver_ms=sim.t_ms)
    elif k=='sudden_obstacle':
        gap=fault.distance_m if absolute_obstacle_m is None else absolute_obstacle_m-w.position_m
        w.objs.append(Obj(event_id,'stalled_vehicle' if fault.speed_kmh==0 else 'vehicle',gap,
            lane=fault.lane,det={'camera':.9,'lidar':.9,'radar':.9},speed_ms=fault.speed_kmh/3.6))
    elif k=='weather':
        apply_weather(w,fault.rain,fault.visibility_m,fault.mu)
    else:
        raise ValueError('unsupported fault')
    return 'applied'
