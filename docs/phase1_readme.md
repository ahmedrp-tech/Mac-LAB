# MAC — Multi-Agent Cars | Phase 1

A headless, reproducible **Python simulation of vehicle supervisory safety arbitration**. This release refactors the supplied `mac_sim.zip` prototype; it is not a production autonomous-driving controller or a vehicle-certified safety system. No frontend, cloud account, external package, or network connection is required for the Phase 1 engine.

## Run locally (Windows / PowerShell)

Extract the ZIP, open PowerShell in the directory containing `mac_sim/`, and use Python **3.11+** (tested here on Python 3.13.5).

```powershell
python --version
python -m unittest discover -v
python -m mac_sim
python -m mac_sim --scenario A --seed 42 --export-trace trace.json
```

Use `py -3` instead of `python` if that is how Python is installed on Windows. `python -m mac_sim --help` lists all implemented options. `--scenario` accepts `A`, `B`, `C`, and `F`. Without it, all four scenarios run. The CLI exits nonzero on failed scenario checks. `--export-trace` requires one scenario; if its path is omitted, it writes `trace.json`.

## Architecture

```text
Physical plant (mutable truth) -- value-copy --> immutable SensorSnapshot
       ^                                              |
       |                                       5 specialist agents
       |                                              |
Independent actuation <--- pure ArbitrationCore <--- typed topic queues
       ^                               ^              | TTL/delivery
       |                               |              v
       +-------------------- engine-owned veto latch / watchdog

Plant + decisions --> Metrics (1 ms) --> TraceRecorder (10 ms) --> strict JSON
```

- `config.py`: policy and model constants; `contracts.py`: topic-specific schemas and immutable payloads; `bus.py`: bounded topic queues, TTL, delayed delivery, seeded jitter and publisher-scoped ports.
- `plant.py`: longitudinal and simplified lateral kinematics, moving obstacle gaps, collision flag, energy and thermal integration; `sensors.py`: value-copy immutable observations.
- `agents/`: Safety (SAF), Perception (PER), Dynamics (DYN), Navigation (NAV), Cabin (CAB); individual local state only, no `Sim`/`WorldState` reference passed to agents.
- `arbitration.py`: pure `cycle(ArbitrationInput)` composing R0–R5 and limits; `watchdog.py`: timed fallback ladder; `controller.py`: independent actuator, not a method on the Dynamics agent.
- `engine.py`: 1 ms scheduling, 10 ms arbitration and observations, veto latching and session reset. `sim.py`/`core.py` retain import compatibility for common original types, not exact behavioral compatibility.
- `trace.py`: JSON export, outcome metrics, bus and wall-clock compute statistics. `scenarios.py`: deterministic event schedules. `test_phase1.py` and `test_sim.py`: tests, including retained applicable prototype assertions.

## Python API (no web server yet)

```python
from mac_sim.engine import Sim
from mac_sim.plant import WorldState, Obj

sim = Sim("custom", WorldState(v_ms=20.0, mu=0.5, objs=[
    Obj("lead", "vehicle", 80.0, det={"radar": 0.9}, speed_ms=5.0)
]), cruise_kmh=72.0, seed=42, delay_ms=2, jitter_ms=1)
sim.advance_to(100)
sim.beat(200, "PER dropout", "Diagnostic fault injection",
         lambda s: setattr(s.agents["PER"], "alive", False))
sim.advance_to(10000)
print(sim.metrics.result())
sim.export_trace("custom_trace.json")
sim.reset()  # restores the initial world, agents, bus, latch and metrics
```

The Python API is a trusted, in-process engineering API. `beat` applies a trusted environment event at an unprocessed timestamp. Direct external mutation of `sim.world` bypasses validation; use validated construction and `beat` for scripted changes. It is not a network-safe API. `fire` is a diagnostic forced-agent hook and is not used by the four normal scheduled scenarios.

## Evidence and interpretation

- `evidence/test_results.txt`: actual full unit/regression test run.
- `evidence/scenario_run.txt`: actual CLI scenario execution and checks.
- `evidence/original_probes.txt`: rerun of original tests and direct defect probes.
- `evidence/scenario_metrics.json`: calculated results for all scenarios plus a seeded delayed-bus diagnostic.
- `examples/scenario_A_trace.json`: actual 10 ms telemetry generated with seed 42. `null` denotes a missing/nonfinite measurement (for example, TTC when no closing object exists); no `NaN` or `Infinity` literals are exported.

The minimum 15 m policy margin is **not a guarantee**: Scenario A starts with a hazard that violates the margin and the resulting minimum clearance is also below 15 m. The supplied speed and 3.8 m/s² braking limit cannot guarantee a 15 m clearance from a stationary object inserted at 95 m. The result is explicitly retained rather than tuned away. Collision avoidance is evaluated only for each simulated run, not all possible environments.

See [physics/model assumptions](docs/physics.md), [requirements and changes](docs/requirements.md), and [progress](PROGRESS.md) before presenting results.

## Next phase

Phase 2: fair non-arbitrated baseline and paired evaluation, custom scenario schema, fault API, backend/session management, streaming and remaining CLI flags. Phase 3: actual browser application and Three.js. Phase 4: integrated validation, documentation and packaging. These components are deliberately not implemented in this release.
