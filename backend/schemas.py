"""Public HTTP contract. Only this boundary knows about HTTP/Pydantic responses."""
import re
from typing import Literal, Any
from pydantic import BaseModel, Field, field_validator
from mac_sim.run_config import StrictModel, RunConfig, Fault

Controller = Literal['arbitrated','baseline']
RunState = Literal['ready','running','paused','completed','stopped','failed']
Action = Literal['start','pause','resume','stop','reset']
Rate = Literal[0,1,2,4]  # 0 = unrestricted offline computation

class CreateRun(StrictModel):
    config: RunConfig
    rate: Rate = 1

    @field_validator('rate',mode='before')
    @classmethod
    def strict_rate(cls,value):
        if type(value) is not int: raise ValueError('rate must be an integer')
        return value

class Control(StrictModel):
    action: Action

class Inject(StrictModel):
    fault: Fault
    t_ms: int | None = Field(default=None,ge=0,le=120000)

class AuthState(BaseModel):
    authenticated: bool
    role: Literal['examiner','user'] | None = None


class Credentials(StrictModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1,max_length=128)

    @field_validator('email')
    @classmethod
    def email_address(cls,value):
        value=value.strip().lower()
        if not re.fullmatch(r'[a-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+', value):
            raise ValueError('Enter a valid email address.')
        return value


class Register(Credentials):
    password: str = Field(min_length=15,max_length=128)
    name: str = Field(min_length=1,max_length=80,pattern=r'\S')


class ProfileEdit(StrictModel):
    name: str = Field(min_length=1,max_length=80,pattern=r'\S')


class Profile(BaseModel):
    id: str
    email: str
    name: str


class SaveConfiguration(StrictModel):
    name: str = Field(min_length=1,max_length=80,pattern=r'\S')
    config: RunConfig


class SavedConfiguration(SaveConfiguration):
    id: str

class Metrics(BaseModel):
    min_distance_m: float | None
    min_ttc_s: float | None
    min_margin_m: float | None
    peak_battery_temp_c: float | None
    collision: bool
    stop_request_ms: int | None
    stopping_time_s: float | None
    stop_completed: bool
    minimum_margin_target_m: float
    minimum_margin_breached: bool | None
    minimum_clearance_below_15m: bool | None

class Decision(BaseModel):
    v_cmd: float
    p_cmd: float
    rule: str
    fired: list[str]
    veto: bool
    brake_ms2: float
    cabin_ignored: bool
    notes: list[str]
    clamp: str
    stop_requested: bool
    fallback_decel: float
    lane_change_allowed: bool
    pull_over_requested: bool
    audio_only: bool
    p_limit_kw: float
    decel_max: float | None
    chiller: bool

class Obstacle(BaseModel):
    id: str
    kind: str
    distance_m: float
    position_m: float
    lateral_m: float
    speed_ms: float
    center_position_m: float | None = None
    in_path_gap_m: float | None = None

class AgentState(BaseModel):
    alive: bool
    last_beat_ms: int | None
    timed_out: bool

class MessageState(BaseModel):
    topic: str
    sender: str
    seq: int
    age_ms: int
    ttl_ms: int
    confidence: float
    expired: bool

class Signals(BaseModel):
    brake: bool
    turn: Literal['left','right','none']
    hazard: bool

class NavigationTelemetry(BaseModel):
    maneuver: str
    v_kmh: float
    overtake: bool
    note: str
    p_req_kw: float
    reroute: str | None = None
    eta_s: int | None = None
    lane_change_in_m: float | None = None
    rest_area_km: float | None = None

class CabinTelemetry(BaseModel):
    hud: str
    voice: str
    hazard_lights: bool
    soft_pref: dict[str,Any] | None
    ac_kw: float

class SafetyTelemetry(BaseModel):
    # Empty in the baseline or before first delivered safety decision.
    veto: bool | None = None
    v_max: float | None = None
    brake_ms2: float | None = None
    decel_max: float | None = None
    lane_change: str | None = None
    reason: str | None = None
    margin_m: float | None = None
    margin_ok: bool | None = None
    defer_s: float | None = None
    constraint: bool | None = None
    fresh: bool | None = None
    ttc_s: float | None = None
    perception_seq: int | None = None

class PerceptionTelemetry(BaseModel):
    sample_age_ms: int
    nearest_path_m: float | None
    confidence: float


class Frame(BaseModel):
    t_ms: int
    controller: Controller
    position_m: float
    lateral_m: float
    target_lateral_m: float
    speed_kmh: float
    speed_cmd_kmh: float | None
    distance_m: float | None
    ttc_s: float | None
    margin_m: float | None
    actual_accel_ms2: float
    decel_ms2: float
    decel_target_ms2: float
    battery_temp_c: float
    power_kw: float
    power_cmd_kw: float | None
    power_cap_kw: float | None
    regen_kw: float
    energy_used_kwh: float
    energy_recovered_kwh: float
    collision: bool
    mu: float
    visibility_m: float
    rain_intensity: float
    health: dict[str,float]
    mode: str | None
    signals: Signals
    navigation: NavigationTelemetry | None
    cabin: CabinTelemetry | None
    cabin_fallback: str
    fallback_voice: str | None
    agents: dict[str,AgentState]
    obstacles: list[Obstacle]
    decision: Decision | None
    safety: SafetyTelemetry
    ttl_drops: int
    total_bus_drops: int
    messages: list[MessageState]
    metrics: Metrics
    perception: PerceptionTelemetry | None = None

class RunStatus(BaseModel):
    id: str
    generation: int
    state: RunState
    rate: Rate
    config: RunConfig
    duration_ms: int
    elapsed_ms: int
    frame_count: int
    event_count: int
    error: str | None
    latest: Frame | None
    baseline_latest: Frame | None

class FramePage(BaseModel):
    generation: int
    offset: int
    next_offset: int
    total: int
    frames: list[Frame]

class EventRecord(BaseModel):
    t_ms: int
    source: Literal['preset','injection']
    title: str | None = None
    description: str | None = None
    event_id: str | None = None
    fault: Fault | None = None
    outcomes: dict[str,str] | None = None
    absolute_obstacle_m: float | None = None

class EventPage(BaseModel):
    generation: int
    events: list[EventRecord]

class FaultReceipt(BaseModel):
    event_id: str
    t_ms: int

class TimingStats(BaseModel):
    count: int
    p99_ms: float | None
    max_ms: float | None
    jitter_p99_ms: float | None

class Timing(BaseModel):
    bus_delivery_simulated: TimingStats
    perception_to_command_simulated: TimingStats
    compute_wall_clock_by_stage: dict[str,TimingStats]
    budget_ms: float
    bus_p99_within_budget: bool | None
    observed_reaction_p99_within_budget: bool | None
    perception_messages_published: int
    perception_messages_observed_in_command: int

class Transition(BaseModel):
    t_ms: int
    # JSON key 'from' is a reserved Python keyword.
    from_mode: str = Field(alias='from')
    to: str
    reason: str

class ControllerSummary(BaseModel):
    controller: Controller
    metrics: Metrics
    timing: Timing
    ttl_drops: int
    bus_drops: int
    frames: int
    final_mode: str | None
    transitions: list[Transition]

class ScheduledFaultRecord(BaseModel):
    event_id: str
    t_ms: int
    fault: Fault

class RunResult(BaseModel):
    schema_version: Literal[1]
    config: RunConfig
    duration_ms: int
    elapsed_ms: int
    complete: bool
    arbitrated: ControllerSummary
    baseline: ControllerSummary | None
    delta_arbitrated_minus_baseline: dict[str,float | None]
    events: list[EventRecord]
    fault_schedule: list[ScheduledFaultRecord]

class ScenarioInfo(BaseModel):
    id: str
    duration_ms: int
    speed_kmh: float
    mu: float
    rain: float
    visibility_m: float
    title: str

class AgentInfo(BaseModel):
    id: str
    name: str
    tier: int
    hz: int
    budget_ms: int

class TopicInfo(BaseModel):
    name: str
    publisher: str
    rate_hz: int | None
    ttl_ms: int

class Catalog(BaseModel):
    api_version: Literal['v1']
    trace_schema_version: Literal[2]
    scenarios: list[ScenarioInfo]
    agents: list[AgentInfo]
    topics: list[TopicInfo]
    rules: dict[str,str]
    modes: list[str]
    fault_kinds: list[str]
    sample_interval_ms: int
    margin_target_m: float
    reaction_budget_ms: float
    lane_width_m: float
    rates: list[Rate]

class StreamPacket(BaseModel):
    generation: int
    offset: int
    next_offset: int
    state: RunState
    elapsed_ms: int
    duration_ms: int
    frames: list[Frame]
    baseline_frames: list[Frame]
    event_offset: int
    next_event_offset: int
    events: list[EventRecord]
    error: str | None
