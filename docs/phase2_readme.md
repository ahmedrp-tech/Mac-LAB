# MAC Simulation — Phase 2

A rule-based multi-agent vehicle simulation with a reproducible paired comparator, typed HTTP API, live telemetry and the foundation for a real Three.js lab. **This release delivers the backend and frontend integration boundary, not the finished web UI.** Phase 1 safety/physics tests remain in the repository. See `PROGRESS.md` for the current scope.

## Run locally on Windows

Extract the ZIP into a fresh directory and open PowerShell inside the directory containing `mac_sim/`, `backend/`, and `requirements.txt`.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m mac_sim --serve-web
```

Open **http://127.0.0.1:8000/docs** for Swagger UI (FastAPI's documentation viewer; its assets may require internet access). The raw API at `/openapi.json` and all Python/HTTP functionality work without fetching Swagger assets after dependencies have been installed. The API root `/` reports service status and the Phase 3 UI status. No fake login screen is included. The actual demo login endpoint is `POST /api/v1/auth/demo`; use it first in Swagger or with the PowerShell example below. It sets the examiner cookie. Use one hostname consistently (`127.0.0.1` or `localhost`). No password is needed for the local examiner session.

On macOS/Linux, use `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements-dev.txt`, and `.venv/bin/python` in the following commands. Python 3.11+ is the target; Python 3.13.5 and the pinned dependencies were tested in this release. The original four headless scenario checks need only the Python standard library; paired runs and API need the pinned dependencies.

## CLI

```powershell
python -m mac_sim
python -m mac_sim --scenario A --seed 42
python -m mac_sim --scenario A --seed 42 --compare-baseline --export-trace output/trace.json --results output/comparison.json
python -m mac_sim --config examples/custom_run.json --export-trace output/custom.json --results output/custom-results.json
python -m mac_sim --compare-baseline --results output/presets.json
python -m mac_sim --serve-web --port 8000
python -m mac_sim --help
```

Use the virtual environment's Python if it is not activated. The paired CLI writes `trace.json` and `trace-baseline.json` (or corresponding custom names). A plain preset invocation preserves the original scripted acceptance checks. A comparison invocation reports measured outcomes, not a pass/fail score based on collision. `--config` accepts the same validated RunConfig as HTTP; explicit CLI scenario/seed override the config and `--compare-baseline` enables pairing. The CLI and the server use the same `Experiment` scheduler for paired runs. `--serve-web` binds only to loopback.

## Test the live API without a frontend

PowerShell 5.1 example; keep the server running in a separate terminal:

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
Invoke-RestMethod "$base/auth/demo" -Method Post -SessionVariable mac
$payload = @{config=@{scenario='CUSTOM'; duration_ms=10000; seed=42; speed_kmh=90; mu=0.4; compare_baseline=$true}; rate=1} | ConvertTo-Json -Depth 5
$r = Invoke-RestMethod "$base/runs" -Method Post -WebSession $mac -ContentType 'application/json' -Body $payload
$url = "$base/runs/$($r.id)"
Invoke-RestMethod "$url/control" -Method Post -WebSession $mac -ContentType 'application/json' -Body '{"action":"start"}'
Invoke-RestMethod "$url/faults" -Method Post -WebSession $mac -ContentType 'application/json' -Body '{"fault":{"kind":"kill_agent","agent":"PER"}}'
Invoke-RestMethod $url -WebSession $mac
# Once state is completed/stopped, retrieve results and download both traces:
Invoke-RestMethod "$url/results" -WebSession $mac
Invoke-WebRequest "$url/trace?controller=arbitrated" -WebSession $mac -UseBasicParsing -OutFile trace.json
Invoke-WebRequest "$url/trace?controller=baseline" -WebSession $mac -UseBasicParsing -OutFile trace-baseline.json
```

For an automated real HTTP + SSE test with a running local server process, execute `python -m scripts.smoke_http`. The test starts and stops its own server on a free loopback port. It needs `requirements-dev.txt`.

## Architecture and stable frontend boundary

```text
mac_sim/                     Domain engine; no web imports
  scenario_catalog.py        One source of preset schedules
  run_config.py, faults.py   Validated input and typed mutations
  evaluation.py, baseline.py Paired scheduling and comparator
  engine.py, plant.py        Clock and physical truth
  agents/, bus.py            Specialist agents and messages
  arbitration.py, controller.py, watchdog.py
  trace.py                   Canonical 10 ms telemetry and outcome metrics
backend/
  main.py                    FastAPI composition, local security boundary
  api/routes.py              Versioned HTTP/SSE endpoints
  schemas.py                 OpenAPI response contracts
  services/runs.py           Run lifecycle, synchronized workers, registry
  services/sessions.py       Demo sessions and ownership
frontend/
  src/api/                   Generated wire types and HTTP/SSE client
  src/app/                   Run-controller orchestration
  src/features/simulation/   Telemetry store with reset/resume cursors
  src/features/results/      Chart-data adapter
  src/simulation/            Visual scene coordinate adapter
  tests/                     Actual generated-frame fixture and adapter tests
  vite.config.mjs             Same-origin dev proxy for Phase 3
scripts/                     Evaluation, schema generation, HTTP smoke test
```

The planned Phase 3 stack is React + TypeScript + Vite + Three.js. No React/Vite runtime dependencies or browser screens have been installed yet. The integration modules are framework-neutral and already compile and pass their tests. Phase 3 adds pages/components/renderers without moving the domain or changing existing routes. If a built `frontend/dist/index.html` exists, the API serves the SPA under the same origin, including client-side route fallback. See `docs/architecture.md`, `docs/api.md`, and `frontend/README.md`.

```powershell
python -m scripts.export_contract --check
cd frontend
npm install
npm run typecheck
npm test
```

`docs/openapi.json` is the exported backend contract; `frontend/src/api/types.generated.ts` is generated from it. Regenerate both with `python -m scripts.export_contract` after any intentional contract change. No mock telemetry is used in runtime adapters. The adapter unit-test fixture was generated from a real simulation.

## Evaluation and evidence

```powershell
python -m scripts.evaluate
python -m scripts.smoke_http
python -m unittest discover -v
```

Phase 2 measured results: 76 Python tests passed, including the 55 inherited Phase 1 tests; five TypeScript adapter tests passed; contract generation check and actual loopback HTTP/SSE smoke test passed. The fixed evaluation grid includes 14 paired experiments. Arbitrated controller collided in 3, baseline in 8; both collided in 3, neither in 6, and baseline alone in 5. These are finite simulated cases, not crash probabilities or a real-world safety claim. Scenario A remains below the 15 m buffer (10.27 m physical minimum gap); baseline A changes lanes without safety approval and does not collide under the simplified model. No scenario was rewritten to force a baseline crash.

- `evidence/phase2/`: full test logs, actual HTTP smoke evidence, JSON/CSV paired results, and counts.
- `evidence/phase1/`: historical Phase 1 evidence (not the current API contract).
- `examples/scenario_A_trace.json` and `examples/scenario_A_trace-baseline.json`: current trace schema v2 examples from actual paired run.
- `docs/evaluation.md`: exact comparator, metrics and limitations.
- `docs/physics.md`: model equations and calibrated assumptions inherited from Phase 1.
- `docs/phase2_requirements.md`: acceptance traceability.

## Important scope limits

This is a local educational demonstrator, not a production AV controller. Demo sessions are not real-user authentication; memory-backed runs disappear at restart and logout. Use one Uvicorn worker on loopback. Limits: at most four registered runs globally, two per session, 120 s per run, 32 pre-scheduled/64 total injected faults. Sessions expire after eight hours. The real-time mode is paced best-effort, not a hardware real-time guarantee. The 50 ms budget concerns **observed simulated reaction samples**; wall-clock compute timings and simulated bus delivery latency are separate, and missing samples do not prove the budget was met.

Sensor/weather, collision, lane geometry, thermal and power models remain simplified; there is no certified shoulder trajectory, true traffic simulator, real audio playback, or physical hardware. The original blueprint document was not supplied. Phase 3 adds examiner login UI, interactive lab, actual Three.js rendering, charts/results and audio/visual presentation. Phase 4 adds browser E2E and final delivery validation. No final graduation-readiness claim is made yet.
