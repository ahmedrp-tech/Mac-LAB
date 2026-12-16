# Phase 1 — Requirements traceability and migration notes

| Requirement | Implementation | Verification/status |
|---|---|---|
| Split config, plant, observer and thin engine | `config.py`, `plant.py`, `trace.py`, `engine.py` | Implemented; `core.py`/`sim.py` compatibility shims |
| Bus isolation, immutable snapshots | `sensors.py`, `agents/`, scoped `AgentBus` | Copy/frozen payload regression |
| Typed messages and topic queues | `contracts.py`, `bus.py` | Schema, publisher, TTL, overflow, event, late/out-of-order tests |
| Pure arbitration | `ArbitrationInput`, `ArbitrationCore.cycle()` | Repeatability and 300 seeded cap combinations |
| Actual relative obstacle movement | `plant.step()` | Stationary, moving, receding obstacle tests; no teleport in A |
| Collision, TTC, minimum distance, stop time, thermal peak | `Metrics`, `plant.ttc_s()` | Analytical tests, unavoidable collision test, scenario outcomes |
| Independent Tier-0 | `agents/safety.py` | No-lane-change veto test |
| Persistent veto and 3.8 authority | Safety latch + engine-held latch + independent controller | PER dropout, SAF TTL, delay, combined fault, fresh clearance tests |
| Camera + LiDAR fault | `FallbackManager`, controller | Block lateral change + pull-over request test; in-lane stop modeled |
| CAB failure | `FallbackManager`, trace voice status | No R5, audio-only status test; actual audio playback deferred |
| DYN timeout | `FallbackManager`, independent controller | Stop request and 36 kW cap tests |
| Invalid mu and backward timestamps | `validate_world`, `Watchdog.beat`, `Sim.beat`, `Bus` | Rejection tests |
| Latency/jitter/p99 | `Bus`, `engine`, `trace.stats` | Seeded delay and known-value stats tests; measured-sample budget only |
| Fresh reset | `Sim.reset()` | Exact same-seed physical frame equality; wall timings excluded |
| Strict 10 ms trace | `TraceRecorder` | Frame grid + strict JSON parser tests |
| Headless CLI | `__main__.py` | Actual scenario/trace command executed |
| Baseline controller, paired scenarios, backend, remaining CLI flags | Not in Phase 1 | Deferred to Phase 2 |
| Login, Three.js, full web UI and charts | Not in Phase 1 | Deferred to Phase 3 |

## Preserved and changed behaviors

The 5 agent names, tiers, nominal rates, message topics and TTLs, 4 modes, rule priorities, calibrated thermal/energy values and A/B/C/F scenario concepts were retained. The applicable original constant, rule and watchdog unit tests remain. Old scenario assertions tied to hardcoded distances and forced exact blueprint timestamps were replaced with actual physics and policy invariants; this is a deliberate behavior correction, not proof of meeting the original unavailable blueprint. Original tests were rerun before the rewrite; new tests were added during implementation, not all written before changes. Direct probes on the original code reproduce several defects (see evidence). 

- A: rain occurs at 1 ms instead of duplicate t=0 `beat`, and classification changes sensor/object metadata only. R0 now triggers as soon as the scheduled Safety agent observes the hazard. End of observation extended to 16 s to observe the stop. The margin/clearance violation is reported.
- B: same crossing/V2X/rear-gap concept, scheduled instead of forced agent calls. Cyclist speed 4 m/s added; only crossing pedestrians are removed at clearance. Lateral position is integrated. End time 8.5 s allows the maneuver to complete.
- C: thermal spike at 1 ms; moving lead added at 200 m and 28 m/s (new explicit assumptions). Existing 90 s horizon and thermal cap retained. No desired target values are copied into results.
- F: late packet carries a real valid payload, rejected because 100 ms exceeds the 66 ms TTL. End time extended to 18 s to observe the completed stop.

New message contracts require complete topic payloads, so the old tests publishing empty dicts were replaced with valid contract payloads. Public Python interfaces and trace schema are ready for later integration but no external API contract has yet been finalized.
