# MAC LAB architecture

## Graduation build

Stage 7 separates the `reference-v1` course from the default `footprints-v2` driving model at the `RunConfig` boundary. The latter integrates cross-course lateral actor movement and swept axis-aligned ego contact. Navigation and SAF use reported tracks to evaluate following and lane clearance. Telemetry includes separate physical centers, in-path ground-truth gaps, and the age of the latest delivered perception summary. The same Three.js scene and replay controls read both trace versions. The authenticated workspace shell owns sidebar navigation and shows the run registry's state. [Driving model and assumptions](evaluation.md#stage-7-driving-model)

Stage 6 adds `backend/services/accounts.py` and `database.py` as local application services. The FastAPI authentication boundary resolves the cookie to an examiner-session owner or a registered-account owner. Completed/stopped account runs have immutable SQLite snapshots; the registry exposes those snapshots through the existing frame, stream, result and trace routes. A reset creates a new generation. Saved configurations use the same validated `RunConfig` as CLI and HTTP experiments. No browser route has direct database access. [Storage and sessions](database.md)

`mac_sim/traffic.py` supplies a separate `TRAFFIC` event schedule built from real `Obj` actors. The same `Experiment` scheduler anchors each insertion for both controllers. The original scenario schedules and evaluator inputs stay separate. The System Architecture route shows the static design and can subscribe to actual delivered message snapshots. Recorded replay selects the most recent received frame at or before the scrub time, with the existing renderer handling presentation.

The application uses three layers. `mac_sim/` owns simulation, faults, time, arbitration and metrics. `backend/` owns typed REST, SSE, run and session lifecycle, and serving the prebuilt UI. `frontend/` uses native TypeScript DOM modules while Three.js is the primary 3D renderer. Native WebGL and Canvas 2D are fallback viewport implementations. The lab, landing, results and comparison share the same FastAPI origin.

The run controller delivers Python frames through the telemetry store. Instruments, plots, agent and safety panels read those frames and catalog metadata. Results and downloads come from the result and trace endpoints. `scene-model.ts` maps the received coordinates into a metre-based frame of reference. `motion.ts` blends between received samples. `cinematic.ts` owns the camera and rendering loop. `track.ts`, `vehicles.ts` and `sensors.ts` configure presentation using those inputs. The sensor geometry shows illustrative apertures using engine range and health. Actor labels report ground-truth gaps because the API has no per-object sensor reports.

Rendering is demand-driven and independent of the Python tick. Camera, viewport and telemetry changes invalidate the scene. Static geometry, materials and textures are reused. The planar pass excludes overlays and near-field effects, and camera switches reuse the scene rather than reloading assets. Leaving the lab cancels drawing, releases the WebGL context, and disposes of the SSE subscription, renderer, geometries and textures. The release archive includes the prebuilt frontend, renderer, assets and licenses. See [verification](../PROGRESS.md) and [model limitations](physics.md).

## Historical integration decisions

## Design and dependency direction

Use a **modular monolith**, not multiple microservices. The existing Python domain engine is the single source of truth. FastAPI is an adapter around the application-level scheduler; no browser or HTTP code in `plant.py`, `agents/`, `arbitration.py`, `watchdog.py`, or `controller.py`. Pydantic is confined to application input/HTTP contracts. HTTP endpoint modules do not calculate physical outcomes. The application can run identically through the paired CLI and HTTP. One Uvicorn worker owns the in-memory registry. Separating processes/databases is not needed for this local defense demo.

```mermaid
flowchart TD
  UI[TypeScript DOM screens] --> UC[Run controller and API client]
  UC -->|REST: commands| API[FastAPI /api/v1]
  API --> OWN[Demo session + run ownership]
  OWN --> REG[Run lifecycle service]
  REG --> EXP[Experiment: shared tick and fault scheduler]
  CLI[CLI] --> EXP
  EXP --> A[Arbitrated Sim]
  EXP --> B[BaselineSim optional]
  A --> P[Shared plant / agents / actuator]
  B --> P
  A --> T[Trace and metrics]
  B --> T
  T --> REG
  REG -->|SSE packets and REST results| API
  API --> UC
  UC --> STORE[Telemetry store]
  STORE --> SCENE[Three.js scene adapter]
  STORE --> CHARTS[Results chart adapter]
```

## Decisions made and why

| Decision | Rationale | Tradeoff |
|---|---|---|
| FastAPI + Uvicorn | Validated input, OpenAPI, explicit service lifecycle; no duplicated physics in handlers | Extra pinned Python dependencies |
| REST commands + SSE telemetry | Commands are discrete; server-to-browser telemetry is one-way. EventSource handles reconnect and resume IDs | Not a general bidirectional socket; no WebSocket needed for current requirements |
| In-process simulation workers | Small local Python simulator, explicit pause/stop/reset and synchronized observations | No multi-worker/cloud persistence; CPU/GIL limits and memory caps apply |
| Versioned `/api/v1`, trace schema v2, result schema v1 | Stable separate contracts; new trace fields versioned versus Phase 1 | Phase 1 trace files are historical, not accepted as v2 fixtures |
| Shared Pydantic RunConfig and tagged fault union | Same validation for custom CLI and web; no arbitrary executable fault actions | Finite set of fault kinds, intentionally extendable |
| OpenAPI-generated TypeScript wire types | Contract drift detectable before new UI code is integrated | Types are static, not full client runtime validation; server validates inputs |
| React/TypeScript/Vite + Three.js planned | Standard typed components, clear rendering boundary; Vite same-origin proxy configured | Actual UI/runtime dependencies are Phase 3 scope |
| Local session cookie and demo access | Instant examiner access without external auth or DB | Not a production identity system; public deployment out of scope |

## Ownership and direction

`mac_sim/config.py` owns existing simulation constants; `scenario_catalog.py` owns preset environments and timing; `evaluation.py` owns the paired experiment clock and schedules; `faults.py` owns typed environment mutations; `baseline.py` owns the explicit comparator policy. `TraceRecorder` owns telemetry and physical outcome metrics. Bus randomness is seeded per topic, so differing activity on another topic cannot consume that topic's jitter sequence. Pair actors spawn at the same absolute longitudinal coordinate, anchored once from the arbitrated ego at the scheduled insertion time. Background rear gaps and crossing removal remain exogenous scenario events. Timing and outputs are not tuned to match desired blueprint numbers.

The backend service owns session and run lifecycle, not control laws. It executes both simulations for a tick under the same lock, exposes snapshots, and accepts injection at the next unprocessed millisecond. A run is immutable to client code except through validated commands; reset increments generation and discards runtime traces/live injections, then restores the original config and initially scheduled faults. To replay injected faults after reset, use the saved `fault_schedule`. Old stream packets are rejected by the frontend store when their generation is stale. Terminal trace downloads use a streaming encoder. Registry caps prevent unbounded creation but are not a measured worst-case RAM guarantee.

## Phase 3 frontend layout (additive, no existing files need relocating)

| Layer | Files now | Phase 3 additions |
|---|---|---|
| `src/app/` | Run controller | React root, route definitions, application providers |
| `src/api/` | Typed client, generated contracts | No separate HTTP client; use existing one |
| `src/features/auth/` | Auth methods already in API client | Examiner login and protected routes, session context |
| `src/features/simulation/` | Telemetry store | Scenario setup, lab, fault controls, agent/rule/fallback panels |
| `src/features/results/` | Chart series adapter | Comparison cards/charts, results route, downloads |
| `src/simulation/` | Scene coordinate model | Three.js car, road, sensors, lights, rain, cameras, resource management |
| `src/components/` | Shared component ownership reserved | Design system, common cards, controls, errors |
| `src/styles/` | Style ownership reserved | Design tokens, responsive layout, theme |

Planned routes: `/login`, `/lab`, `/results/:runId`. Actual routing library choice and styling may be chosen in Phase 3; existing integration is framework-independent. The run controller owns EventSource lifecycle. React can consume the store with `useSyncExternalStore`. Use a singleton controller per mounted lab; disable repeated controls while network requests are outstanding. Keep a separate render loop using actual frame timestamps and interpolation for display only. Do not overwrite authoritative frame positions, extrapolate safety outcomes, or create fake KPI values. Chart sampling/decimation may be added for performance without altering raw downloadable frames. All collision flags, metrics, speed limits, rule states, and agent health come from the backend. Missing readings stay null. Local visual cone geometry and sound playback are illustrative and should be labeled accordingly. Map actual `signals` fields onto the car lights. Use `scene-model.ts` for coordinates and `chartSeries` for chart values.

Production build target `frontend/dist` is already supported by the backend; Vite dev proxy forwards `/api` without changing Host. A different public deployment model would require explicit auth, persistence, HTTPS and resource controls; that is not part of the local architecture freeze. No promise is made that later scope changes cannot require an architecture revision, but the agreed Phase 3 requirements have a dedicated data/control boundary already in place.

## Phase 3 implementation addendum

The Phase 2 plan above anticipated React/Vite/Three.js. In the Phase 3 build environment npm registry resolution failed; modern React/Vite and Three.js packages were not locally available. The delivered UI therefore uses native TypeScript DOM components compiled by a small `tsc` build script, keeping the existing API client, generated contracts, run controller, telemetry store, scene adapter and chart-series adapter. No domain files or backend service architecture were reorganized. The three routed pages are in `frontend/src/pages/`, shared display functions in `src/ui/`, visual geometry and renderer interface in `src/simulation/`, and the fault form in `src/features/simulation/`. The bundled `dist/` is served by the existing FastAPI SPA mount. The geometry is shared by native WebGL and an optional local Three.js renderer; Canvas 2D is a fallback. The renderer status is explicit. A later React view layer can reuse the same integration modules without changing API or engine. Browser rendering verification was blocked by the managed browser policy; see `phase3_requirements.md` for verified vs pending requirements.
