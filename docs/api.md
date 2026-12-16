# HTTP and streaming contract

Base URL: `http://127.0.0.1:8000/api/v1`. `docs/openapi.json` is the exported schema. FastAPI also serves `/openapi.json` and `/docs`. Use the frontend typed client for all browser access. JSON inputs reject extra fields, nonfinite floats, invalid durations and unknown fault types. Missing measurements are `null` (never NaN/Infinity).

## Routes

| Method | Path (relative to `/api/v1`) | Purpose |
|---|---|---|
| GET | `/health` | Public process health |
| POST | `/auth/demo` | Create or rotate examiner session; HttpOnly SameSite=Strict cookie |
| GET | `/auth/session` | Current login state |
| POST | `/auth/logout` | Remove session and owned runs |
| GET | `/catalog` | Presets, initial settings, agent/rule/mode/topic metadata, rates, physical display constants |
| POST | `/runs` | Create ready run with `{config: RunConfig, rate: 0/1/2/4}`; 201 |
| GET | `/runs` | List current session's runs |
| GET | `/runs/{id}` | State, latest actual frame(s), generation and counts |
| POST | `/runs/{id}/control` | `{action: start/pause/resume/stop/reset}` |
| POST | `/runs/{id}/faults` | `{fault: Fault, t_ms?: int}`; 202 with accepted event ID and time |
| GET | `/runs/{id}/frames?controller=arbitrated&offset=0&limit=100` | Paginated frame history; limit 1–500 |
| GET | `/runs/{id}/events` | Applied preset/injection timeline |
| GET | `/runs/{id}/stream` | SSE telemetry, events and state |
| GET | `/runs/{id}/results` | Terminal measured summary and optional paired deltas |
| GET | `/runs/{id}/trace?controller=arbitrated` | Terminal strict JSON attachment |
| DELETE | `/runs/{id}` | Dispose owned run; 204 |

Except health/auth routes, requests require the session cookie. Other-session or missing run: 404. Missing session: 401. Invalid state transition: 409. Invalid input or time outside remaining simulation: 422. Capacity: 429. Cross-origin mutation: 403. Oversized request: 413. The local server rejects foreign Host values. No real passwords or OAuth exist in this phase. Do not expose this demo publicly.

## RunConfig

`scenario`: A/B/C/F/CUSTOM; `seed`: integer 0..2^32−1; optional `duration_ms`: 100..120000, multiple of 10; optional `speed_kmh`: 0..160; `mu`: 0.05..1.5; `rain`: 0..1; `visibility_m`: 0..2000; `delay_ms`: 0..500; `jitter_ms`: 0..250; `compare_baseline` default true; `faults` list of `{t_ms,fault}` (up to 32 initial faults). Duration defaults to scenario length. Optional overrides set **initial** conditions; later preset events still run. To avoid preset events use CUSTOM. Rain health is a calibrated deterministic multiplier, and visibility is independently controllable. Explicitly failed sensors remain at zero until restored, even across preset recovery events.

Fault payload examples:

```json
{"kind":"kill_agent","agent":"PER"}
{"kind":"restore_agent","agent":"PER"}
{"kind":"sensor_loss","sensors":["camera","lidar"]}
{"kind":"sensor_restore","sensors":["camera","lidar"]}
{"kind":"thermal_spike","delta_c":4}
{"kind":"bus_delay","delay_ms":80,"jitter_ms":10}
{"kind":"stale_ttl","topic":"world.state","age_ms":500}
{"kind":"sudden_obstacle","distance_m":95,"speed_kmh":0,"lane":"ego"}
{"kind":"weather","rain":0.8,"visibility_m":40,"mu":0.4}
```

`stale_ttl` injects a backdated copy of the latest available message to test TTL; it is not arbitrary historic-data recovery. It must exceed the topic TTL. If no packet is available or the requested age precedes run start, the event records `skipped` explicitly, not a fake applied fault. Each controller's outcome appears in the event. Injecting while paused schedules for the next unprocessed tick on resume. If no `t_ms` is given, the accepted timestamp is selected under the run lock. Presets apply first, then injections in acceptance order, then both simulations advance. Each event has one shared time; new obstacle longitudinal coordinates are shared. No more than 64 total user injections per run. A stopped run may have unapplied future faults; `fault_schedule` includes accepted future events while `events` contains applied events.

## Lifecycle and SSE

`ready -> running -> paused -> running -> completed` (or `stopped` / `failed`). Stop is permitted from running/paused. Reset is permitted from ready/terminal and returns a fresh ready generation, retaining the original initial config only. Rate 0 computes offline as quickly as practical; 1, 2, 4 are best-effort pacing multipliers. The plant always integrates at 1 ms and records at 10 ms. SSE batches up to 50 frames per packet; batching does not change the simulated sample interval. There is no guarantee that the browser receives packets every 10 ms.

Event names: `packet`, `end`. Packet shape is `StreamPacket` in OpenAPI and generated TS. `generation`, `offset`, `next_offset`, `event_offset`, `next_event_offset` are cursors. `frames` and `baseline_frames` represent aligned frame indexes (baseline empty if disabled); `events` contains new event records. SSE ID format `generation:next_offset:next_event_offset`; the server accepts `Last-Event-ID` on reconnect or explicit query `generation`, `offset`, `event_offset`. A reset uses a new generation and rewinds cursors. Old packets should not update new generation state. The client closes EventSource on `end` and on unmount. A stopped run can end before a multiple-of-10 frame; `elapsed_ms` still shows the actual processed tick. Paused streams stay open with periodic heartbeat comments. Expired sessions and deleted runs close streams. Use status/results for terminal state reconciliation.

Trace v2 includes position/lateral/target lateral, speed, instantaneous distance/TTC/margin and cumulative metrics, actual/commanded power, thermal state, agents with heartbeat state, sensor health, weather, decision, navigation/cabin/safety telemetry, derived brake/turn/hazard signals, bus metadata, obstacles, fallback mode and collision. Baseline has no Tier-0 decision and no fallback mode (`null`). The summary schema v1 is separate. `position_m` and object positions use the simplified bumper-gap coordinate convention, not full mesh geometry. Scene adapter maps x=lateral and z=relative longitudinal position. UI may interpolate for visuals only. No client-side safety calculation.
