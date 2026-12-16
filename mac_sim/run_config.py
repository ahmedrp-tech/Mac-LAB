"""Validated, versioned inputs shared by CLI and HTTP adapter (Pydantic v2)."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Agent = Literal['PER','NAV','SAF','DYN','CAB']
Sensor = Literal['camera','lidar','radar']
Scenario = Literal['A','B','C','F','CUSTOM','TRAFFIC']

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False, frozen=True)

class AgentFault(StrictModel):
    kind: Literal['kill_agent','restore_agent']
    agent: Agent

class SensorFault(StrictModel):
    kind: Literal['sensor_loss','sensor_restore']
    sensors: list[Sensor] = Field(min_length=1,max_length=3)

    @model_validator(mode='after')
    def unique_sensors(self):
        if len(set(self.sensors))!=len(self.sensors): raise ValueError('duplicate sensor')
        return self

class ThermalFault(StrictModel):
    kind: Literal['thermal_spike']
    delta_c: float = Field(gt=0,le=30)

class DelayFault(StrictModel):
    kind: Literal['bus_delay']
    delay_ms: int = Field(ge=0,le=500)
    jitter_ms: int = Field(default=0,ge=0,le=250)

class StaleFault(StrictModel):
    kind: Literal['stale_ttl']
    topic: Literal['world.state','plan.proposal','limits.envelope','safety.decision','cabin.advisory'] = 'world.state'
    age_ms: int = Field(default=500,ge=1,le=5000)

    @model_validator(mode='after')
    def validate_age(self):
        from .config import TOPICS
        if self.age_ms<=TOPICS[self.topic].ttl_ms: raise ValueError('age must exceed topic TTL')
        return self

class ObstacleFault(StrictModel):
    kind: Literal['sudden_obstacle']
    distance_m: float = Field(gt=0,le=500)
    speed_kmh: float = Field(default=0,ge=0,le=160)
    lane: Literal['ego','left','right'] = 'ego'

class WeatherFault(StrictModel):
    kind: Literal['weather']
    rain: float = Field(ge=0,le=1)
    visibility_m: float = Field(ge=0,le=2000)
    mu: float | None = Field(default=None,ge=0.05,le=1.5)

Fault = Annotated[AgentFault | SensorFault | ThermalFault | DelayFault | StaleFault | ObstacleFault | WeatherFault, Field(discriminator='kind')]

class TimedFault(StrictModel):
    t_ms: int = Field(ge=0,le=120000)
    fault: Fault


class TrafficConfig(StrictModel):
    vehicle_count: int = Field(default=7,ge=1,le=18)
    traffic_speed_kmh: float = Field(default=64,ge=0,le=130)
    density: Literal['sparse','moderate','dense'] = 'moderate'
    lanes: Literal[1,2,3] = 3
    stationary_obstacle: bool = True
    pedestrians: bool = False
    cyclists: bool = True
    recovery: bool = True

class RunConfig(StrictModel):
    scenario: Scenario = 'A'
    seed: int = Field(default=0,ge=0,le=2**32-1)
    duration_ms: int | None = Field(default=None,ge=100,le=120000,multiple_of=10)
    speed_kmh: float | None = Field(default=None,ge=0,le=160)
    mu: float | None = Field(default=None,ge=0.05,le=1.5)
    rain: float | None = Field(default=None,ge=0,le=1)
    visibility_m: float | None = Field(default=None,ge=0,le=2000)
    delay_ms: int = Field(default=0,ge=0,le=500)
    jitter_ms: int = Field(default=0,ge=0,le=250)
    compare_baseline: bool = True
    faults: list[TimedFault] = Field(default_factory=list,max_length=32)
    traffic: TrafficConfig | None = Field(default=None,exclude_if=lambda value: value is None)
    driving_model: Literal['reference-v1','footprints-v2'] = 'footprints-v2'

    @model_validator(mode='after')
    def validate_schedule(self):
        from .scenario_catalog import scenario_definition
        end=self.duration_ms or scenario_definition(self.scenario,self.driving_model=='footprints-v2').duration_ms
        if self.traffic is not None and self.scenario!='TRAFFIC':
            raise ValueError('traffic settings require the traffic scenario')
        if any(event.t_ms>end for event in self.faults):
            raise ValueError('scheduled fault after run end')
        return self
