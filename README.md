# MAC LAB

A local, rule-based multi-agent driving simulation for studying automotive safety arbitration. A Python engine runs specialist agents (perception, navigation, dynamics, cabin, safety) through a supervisory arbiter and watchdog, with a paired baseline for comparison, a typed FastAPI and SSE API, and a browser lab that shows the 3D vehicle, live telemetry and per-run results.

It was built as a graduation project, and it runs entirely on your machine: one Python process serves the API and a prebuilt offline web UI, so normal use needs no cloud account, external service or Node installation. See [PROGRESS.md](PROGRESS.md) for verification evidence.

| Chase view: Scenario A, rain and a stalled vehicle ahead | Cockpit view: driver's eye with live safety metrics |
|---|---|
| ![Chase view](evidence/stage7/chase.png) | ![Cockpit view](evidence/stage7/cockpit.png) |

![Run results: paired telemetry, safety metrics and the recorded event log](evidence/stage7/results.png)

The December 15, 2026 approved build includes the animated landing page and the updated Simulation workspace. [Approved release evidence](evidence/approved-release/README.md)

## Run locally

Requires Python 3.11 or later (verified with Python 3.13). On Windows, from PowerShell:

```powershell
git clone https://github.com/ahmedrp-tech/Mac-LAB.git
Set-Location Mac-LAB
.\setup_lab.cmd
.\run_lab.cmd
```

`setup_lab.cmd` creates `.venv` and installs the pinned requirements. `run_lab.cmd` starts the local server. If you are working from the packaged release ZIP instead, extract it and run the same two commands from its root.

Open **http://127.0.0.1:8000/**. Choose **Create account** for a local account, **Sign in** to reopen it, or **Open simulation** for a temporary examiner session. On the Simulation page, configure a scenario, then select **Prepare experiment** and **Start**. Inject or schedule faults, pause, resume, stop or reset. For terminal runs, replay actual frames or open Results and use **Export results** to download CSV, JSON or a PDF report. Account history persists after sign-out and restart. Examiner history is temporary. [Database guide](docs/database.md)

If port 8000 is occupied, start the local copy with `.\run_lab.cmd --port 8001` and open **http://127.0.0.1:8001/**. On first launch the package creates a clean local database. [Release verification and measurements](evidence/final-release/README.md)

The collapsible workspace sidebar links the dashboard, simulation, experiments, and architecture. The **Traffic course** supports physical traffic, optional pedestrian and cyclist actors, and scheduled obstacle removal. New runs use `footprints-v2`. The original 14-case evaluation remains available as `reference-v1`. [Versioned evaluation and limits](docs/evaluation.md#stage-7-driving-model)

On macOS/Linux, use `python3 -m venv .venv` and `.venv/bin/python` instead. Python 3.11+ is the target. Dependency installation needs package access once; after installation the prebuilt web lab requires no external CDN. The API docs remain available at `/docs` (Swagger may fetch its own assets) and raw OpenAPI at `/openapi.json`.

## Frontend and 3D rendering choices

The frontend uses TypeScript DOM components and ES modules. The bundled Three.js primary viewport adds a licensed electric fastback, animated vehicle lights and wheels, a wet proving ground, and Chase, Top-down, Cockpit, Orbit and fullscreen inspection. Its scene consumes actual Python frames. Native WebGL and a top-down Canvas 2D view are available as fallbacks.

Choose Low, Balanced, or High in the viewport to adjust graphics cost. Scenario A exercises live rain, wet-road reflections, sensor health and safety arbitration. See the [frontend guide](frontend/README.md), [asset credits](frontend/src/media/track/credits.txt), and [defense runbook](docs/defense_checklist.md).

### Rebuild the frontend after source changes

Install Node.js (20+ recommended) and run from the project root:

```powershell
cd frontend
npm ci
npm run typecheck
npm test
npm run build
cd ..
```

The build places the pinned Three.js module and its license under `dist/assets/vendor/three/`. The vehicle and track assets are copied with the UI. The prebuilt lab runs offline after Python setup.

### Reproduce verification and packaging

After rebuilding the frontend, run these commands from the project root. Set `CHROMIUM_EXECUTABLE` to an installed Chrome or Edge executable if using that browser in place of Playwright Chromium.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-browser.txt
.\.venv\Scripts\python.exe -m playwright install chromium
$env:MAC_EXPECTED_RENDERER = 'Three.js · 3D'
.\.venv\Scripts\python.exe -m scripts.verify_release --frontend --browser --evaluate
.\.venv\Scripts\python.exe -m scripts.profile_graphics --mode hardware --output output/playwright/hardware.json
.\.venv\Scripts\python.exe -m scripts.profile_graphics --mode software --output output/playwright/software.json
.\.venv\Scripts\python.exe -m scripts.stage6_browser
.\.venv\Scripts\python.exe -m scripts.stage7_browser
.\.venv\Scripts\python.exe -m scripts.evaluate --driving-model reference-v1 --output output/reference-v1
.\.venv\Scripts\python.exe -m scripts.package_release --output output/MAC-LAB-Final-Graduation-Release.zip
```

## CLI

```powershell
python -m mac_sim
python -m mac_sim --scenario A --seed 42
python -m mac_sim --scenario A --seed 42 --compare-baseline --export-trace output/trace.json --results output/comparison.json
python -m mac_sim --config examples/custom_run.json --export-trace output/custom.json --results output/custom-results.json
python -m mac_sim --config examples/traffic_run.json --results output/traffic-results.json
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

For an automated real HTTP + SSE test with a running local server process, execute `python -m scripts.smoke_web`. The test starts and stops its own server on a free loopback port. It needs `requirements-dev.txt`.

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
  src/simulation/            Scene adapter, geometry and pluggable renderers
  src/pages/                 Login, lab, results routes
  src/ui/, src/styles/       Display helpers, SVG charts, design system
  dist/                      Ready-to-serve local web build
  tests/                     Actual frame fixture, adapter and visual-data tests
  scripts/build.mjs          Dependency-light TypeScript/ES module build
scripts/                     Evaluation, schema generation, HTTP smoke test
```

The stable API and generated contracts remain intact; the backend serves the prebuilt SPA on the same origin. The UI imports the existing API client, run controller, telemetry store, scene model and chart adapter. No frontend code changes the simulation engine or invents outcome metrics. See `docs/architecture.md`, `docs/api.md`, `docs/phase3_requirements.md`, and `frontend/README.md`.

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
python -m scripts.smoke_web
python -m unittest discover -v
```

Phase 2 measured results: 76 Python tests passed, including the 55 inherited Phase 1 tests; five TypeScript adapter tests passed; contract generation check and actual loopback HTTP/SSE smoke test passed. The fixed evaluation grid includes 14 paired experiments. Arbitrated controller collided in 3, baseline in 8; both collided in 3, neither in 6, and baseline alone in 5. These are finite simulated cases, not crash probabilities or a real-world safety claim. Scenario A remains below the 15 m buffer (10.27 m physical minimum gap); baseline A changes lanes without safety approval and does not collide under the simplified model. No scenario was rewritten to force a baseline crash.

- `evidence/phase2/`: full test logs, actual HTTP smoke evidence, JSON/CSV paired results, and counts.
- `evidence/phase1/`: historical Phase 1 evidence (not the current API contract).
- `examples/scenario_A_trace.json` and `examples/scenario_A_trace-baseline.json`: current trace schema v2 examples from actual paired run.
- `docs/evaluation.md`: exact comparator, metrics and limitations.
- `docs/physics.md`: model equations and calibrated assumptions inherited from Phase 1.
- `docs/phase2_requirements.md`: acceptance traceability.

## Historical Phase 3 verification

- 76 inherited Python tests passed, 24/24 scripted scenario checks passed, 12 TypeScript runtime/data/geometry/chart tests passed, TypeScript compilation and OpenAPI contract check passed.
- Real Uvicorn HTTP smoke: SPA direct routes and 14 JavaScript modules served with correct MIME types; prepare, pause/resume, shared live fault, 301 aligned frames per controller, results, downloads, reset, stop and logout all passed. These checks do not execute UI JavaScript.
- A Playwright browser smoke test is included (`scripts/smoke_browser.py`). It was attempted but the installed managed Chromium blocked navigation to the loopback address with `ERR_BLOCKED_BY_ADMINISTRATOR`; the actual browser workflow, visual rendering, mobile layout and audio remain unverified. No fabricated screenshots or browser PASS claims are supplied.
- For browser acceptance on a normal local machine: install test dependencies (`pip install -r requirements-dev.txt`), install Playwright (`pip install playwright`, `python -m playwright install chromium`), then `python -m scripts.smoke_browser` from the root. The script starts/stops its own loopback server, tests both controllers and downloads, and writes screenshots and logs. It can use `CHROMIUM_EXECUTABLE` to specify an approved browser. Manual visual inspection is still required.
- Historical Phase 3 evidence is in `evidence/phase3/`; Phase 4 evidence is in `evidence/phase4/`. `docs/phase3_requirements.md` distinguishes implementation from verified behavior.

## Important scope limits

This is a local educational demonstrator, not a production AV controller. Demo sessions are not real-user authentication; memory-backed runs disappear at restart and logout. Use one Uvicorn worker on loopback. Limits: at most four registered runs globally, two per session, 120 s per run, 32 pre-scheduled/64 total injected faults. Sessions expire after eight hours. The real-time mode is paced best-effort, not a hardware real-time guarantee. The 50 ms budget concerns **observed simulated reaction samples**; wall-clock compute timings and simulated bus delivery latency are separate, and missing samples do not prove the budget was met.

Sensor/weather, collision, lane geometry, thermal and power models remain simplified; there is no certified shoulder trajectory, true traffic simulator, a physical audio subsystem, or physical hardware. The original blueprint document was not supplied. Phase 3 adds examiner login UI, interactive lab, 3D rendering code, charts/results and opt-in speech. Phase 4 completed release engineering, repeated evaluation and automated verification. For current renderer and browser verification, see [PROGRESS.md](PROGRESS.md).

## Final release verification

Run `python -m scripts.verify_release --frontend --evaluate` after installing the development and frontend dependencies; add `--browser` after installing `requirements-browser.txt` and Playwright Chromium. A failing gate exits nonzero; unrequested gates are marked NOT RUN. `verify_lab.cmd` runs the verification entry point on Windows. Use the Reconnect button if telemetry cannot resume automatically. [Final evidence](evidence/final-release/README.md) · [Engineering report](docs/final_report.md) · [Defense runbook](docs/defense_checklist.md) · [Acceptance matrix](docs/final_acceptance.md)

A printable report is included as `docs/MAC_Lab_Final_Report.pdf`.

## License

Released under the [MIT License](LICENSE), © 2026 Ahmed Sameh Ibrahim.

Bundled third-party assets keep their own licenses: see the [asset credits](frontend/src/media/track/credits.txt) and the vendored Three.js license at `frontend/dist/assets/vendor/three/LICENSE`.
