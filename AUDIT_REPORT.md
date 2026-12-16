# MAC Lab Stage 1 engineering audit

## Stage 7 user acceptance investigation

| Observation | Reproduced cause | Change |
|---|---|---|
| B looked like a pedestrian strike | Stage 6 placed waiting pedestrians at `crosswalk` lateral 0. The renderer drew them in the center lane while the plant excluded that lane tag from physical contact. The recorded arbitrated collision flag stayed false. | Pedestrians now move from the right side across the course. Their footprints participate in contact and perception. The lane-closure request arrives after the crossing clears. |
| C made apparently purposeless lane changes | The old planner used the scripted `lead_slow` flag before an actual in-range comparison. The actor traveled at 100.8 km/h against a 100 km/h thermal limit, and a timer independently requested the right lane. | The revised preset uses a tracked 78 km/h lead. The controller uses a target-lane gap check, then returns after the lead is behind and the original lane is clear. The 48 kW cap remains active. |
| F braked with an empty roadway | NAV stops at 10 ms. After missed heartbeats and the hold period, the watchdog requests a controlled stop without requiring an obstacle. | The dashboard shows the active stop request and identifies the missing NAV heartbeat separately from the last plan. |
| Traffic stayed around 9.2 km/h | Once the stationary actor was removed, the old NAV stopped updating its final approach speed. The default case reached 9.24 km/h with R0 clear and remained there. | Every new proposal recomputes its speed from current track, thermal and cruise inputs. Modeled acceleration restores speed while fresh safety constraints permit. |
| CUSTOM reported capacity with completed runs | Guest terminal runs occupied the two active slots. Account terminal runs also retained a slot while a stream remained attached. | Terminal recordings move to owner-scoped archive storage and no longer consume active slots. Active and prepared runs retain the admission limits. |

[Stage 6 reproduction and telemetry](evidence/stage7/stage6-reproduction.json) · [Reference reproducibility](evidence/stage7/reference-comparison.txt)

On the revised model, A's arbitrated run stops at 10.27 m and the baseline records contact. B's physical crossing records no contact and the arbitrated run has 16.63 m minimum clearance. C completes the pass and return but its stationary-target margin is −37.33 m. The revised 14-case evaluation still has three arbitrated collisions. These results are conditional on simplified moving-lead stopping assumptions, axis-aligned footprints, and the scenario settings. [Per-case comparison](evidence/stage7/model-comparison.json) · [Current release verification](PROGRESS.md#stage-7-release-verification)

## Stage 6 engineering notes · 13 December 2026

- Registered accounts add an owner-scoped SQLite history and local session persistence. Examiner access remains in memory. Running and paused experiments are not crash-recoverable. [Database behavior](docs/database.md)
- Scenario A's baseline clearance minimum is lane-conditioned. The recorded gap becomes null when the baseline leaves the 1.9 m in-path band around the center-lane actor. Its minimum margin remains negative because the engine subtracts modeled stopping distance while the actor is in path. [Trace evidence](evidence/stage6/scenario-a-metric-analysis.json)
- The traffic course extends existing actor inputs and schedules. It uses the original contact and safety model with its remaining longitudinal/lateral and validation limitations. [Scientific limits](docs/evaluation.md#configurable-traffic-course)

## Stage 5 closeout · 13 December 2026

- The graduation build retains the Stage 2 engineering fixes. The comparison found 40 backend, engine, API contract and scene adapter files byte-identical to Stage 2. All 14 paired outcomes match Stage 4. [Evaluation comparison](evidence/stage5/evaluation-comparison.txt)
- All nine release gates pass, including real HTTP/SSE, the paired evaluator and Playwright on the bundled Three.js renderer. [Release status](evidence/stage5/status.json)
- **Resolved, UI:** At 320 px the camera toolbar made the page 371 px wide. The revised toolbar fits the five controls with stacked icons and labels. Playwright verified the live lab at five widths between 320 and 1536 px and comparison at 390 px. [Browser acceptance](evidence/stage5/accept-delivery.txt)
- **Open, performance:** The RTX 3050 Laptop GPU measured 53/53/54 FPS on Low/Balanced/High in live Scenario A. SwiftShader measured 5/3/3 FPS. Measurements cover one Windows host and one wet scene. [Conditions and samples](PROGRESS.md#stage-5-graduation-release--13-december-2026)
- **Open, scientific scope:** Preset A's arbitrated clearance is 10.27 m against the 15 m target. The comparator shares schedules and actor placement, and differing trajectories can change exposure. The plant simplifies tire forces, contact, weather, perception and thermal behavior. Sensor graphics show illustrative coverage and ground-truth gaps. The model has no physical validation or safety certification. [Physics assumptions](docs/physics.md) · [Evaluation limits](docs/evaluation.md)

## Original Stage 1 findings

**12 December 2026 · Audited release 0.4.0**

The engine, paired evaluator, FastAPI integration and browser lab run on Windows. The native WebGL and optional Three.js builds both passed the Playwright workflow. The release verification command exited **1** because the SPA fallback masks unknown API paths on Windows. The audit also reproduced a stale fault receipt, a vehicle mesh jump and a misleading boot heartbeat timestamp.

## Execution flow

The TypeScript lab sends run and fault commands through the typed REST client. FastAPI owns the local examiner session and run lifecycle. The run worker drives the same `Experiment` scheduler used by the paired CLI. At 1 ms ticks the scheduler applies faults, advances the bus and runs due specialists against immutable snapshots. At 10 ms intervals the engine composes SAF/PER/DYN/NAV/CAB inputs and watchdog state through R0–R5, applies commands through the independent actuator, and records authoritative frames. The plant and metrics advance at 1 ms. SSE returns frames and events to the browser store. The scene, indicators and charts map those frames while results and downloads come from Python. [Architecture](docs/architecture.md) · [Engine](mac_sim/engine.py) · [Run worker](backend/services/runs.py) · [Telemetry store](frontend/src/features/simulation/telemetry-store.ts)

## Fresh verification

Windows, Python 3.13.3, pinned Python requirements, Node 24.24.0, TypeScript 5.8.3, Playwright 1.57.0 and Chrome 159 headless. Builds ran in temporary copies. The native rebuild matched all 18 shipped frontend artifacts byte for byte. The incoming release manifest matched all 168 entries before the audit checkpoint was added.

| Check | Observed result |
|---|---|
| Python suite and CLI presets A/B/C/F | **81/81 tests and 24/24 checks passed.** Coverage includes relative motion, grip, TTC, R0–R5, veto retention, TTL, watchdogs, fault handling, seeded replay and paired trace alignment. A separate clear-road run produced 801 frames and zero stop requests. [Python](evidence/stage1/python_tests.txt) · [Presets](evidence/stage1/scenario_checks.txt) · [Probes](evidence/stage1/domain_probes.txt) |
| TypeScript and API contract | **15/15 frontend tests**, typecheck, native build and OpenAPI/generated TypeScript comparison passed. The optional build included Three.js 0.160.1 and its MIT license. [Tests](evidence/stage1/frontend_tests.txt) · [Contract](evidence/stage1/contract.txt) |
| Real HTTP/SSE | **Release smoke failed** at the unknown API route assertion. A diagnostic rerun recorded that failure and exercised the remaining assertions. It received 301 aligned frames per controller, confirmed the live DYN fault applied to both, and passed controls, result retrieval, pagination and both downloads. [Release status](evidence/stage1/status.json) · [Server log](evidence/stage1/http_server.log) · [Diagnostic](evidence/stage1/http_diagnostic.txt) |
| Browser and rendering | **Playwright smoke passed on both builds.** It exercised examiner login, run creation, scheduled obstacle, live DYN failure, pause/resume, controller switching, results, an 801-frame download, reload, reset and logout. Separate captures confirmed explicit renderer labels and different Chase, Top-down and Cockpit images. A run with WebGL disabled verified the Canvas 2D fallback. The page fit at 390 px. [WebGL](evidence/stage1/browser_webgl.txt) · [Three.js](evidence/stage1/browser_threejs.txt) · [Renderer and UI probes](evidence/stage1/webgl_capture.txt) |
| Paired evaluation | **14/14 cases executed.** Arbitration collided in 3, baseline in 8. Both collided in 3, baseline alone in 5, and neither in 6. Preset A arbitrated clearance was **10.27 m**, below 15 m. In the delayed-bus case both collided, bus p99 was 100 ms, and arbitration recorded 464 TTL drops. [Case data](evidence/stage1/paired_evaluation.csv) · [Exact configs and results](evidence/stage1/paired_evaluation.json) |

## Findings and priorities

| Severity | Finding and evidence | Recommended action after review |
|---|---|---|
| **High** | **Unknown API routes return HTML with status 200 on Windows.** GET and HEAD `/api/v1/unknown` and GET `/assets/no-such` fall through. Starlette supplies paths with backslashes and the fallback tests the first slash-delimited component. [Source](backend/main.py#L54) · [Diagnostic](evidence/stage1/http_diagnostic.txt) | Normalize path components and add GET/HEAD regressions for reserved prefixes alongside successful SPA deep links. Rerun the unchanged release smoke. |
| **Medium** | **A fault receipt survives a run switch.** After injecting DYN loss into paused A, preparing CUSTOM displayed the old “Accepted” timestamp and fault ID against the new ready experiment. [Source](frontend/src/pages/lab.ts#L27) · [Reproduction](evidence/stage1/webgl_capture.txt) · [Screenshot](evidence/stage1/stale-receipt.png) | Bind receipts and queued speech to the selected run and generation. Clear them on selection changes. Put the active run ID, scenario and seed near the transport controls. |
| **Medium** | **An overtaken vehicle jumps across the viewport.** Preset A baseline telemetry changed from +0.025 to −0.225 m between 3.830 and 3.840 s. The renderer’s sign-dependent mesh offset changed its center from −4.225 to +4.425 m. Both 3D renderers use this geometry. [Source](frontend/src/simulation/geometry.ts#L25) · [Probe](evidence/stage1/domain_probes.txt) | Define a continuous display transform for the obstacle coordinate convention and cover pass-by geometry with a regression. |
| **Medium** | **Boot grace appears as an observed heartbeat.** A SAF killed at tick 0 and a disabled baseline SAF both expose `last_beat_ms: 0` despite publishing zero safety decisions. The arbitrated fallback still requested a stop immediately and reached SAFE_STOP by 100 ms. [Engine](mac_sim/engine.py#L129) · [Trace](mac_sim/trace.py#L85) · [Probe](evidence/stage1/domain_probes.txt) | Keep the watchdog startup deadline separate from the observed heartbeat field. Use the existing nullable field until an actual beat. |
| **Medium** | **Comparator results measure a bundle of protections.** The baseline shares the plant, seed, fault schedule and absolute obstacle spawn locations, while removing arbitration, TTL and watchdog intervention together. For CUSTOM at 60 km/h, a SAF kill at 1 s and a 10 m obstacle injection at 6 s produced gaps of +10.0 m and −26.3 m at one shared location. Both runs receive the same world event with different exposure. [Scheduler](mac_sim/evaluation.py#L76) · [Comparator](mac_sim/baseline.py) · [Probe](evidence/stage1/domain_probes.txt) | Keep this comparator and document exposure. Use controller-independent spawn coordinates and protection-by-protection ablations for claims about arbitration alone. |
| **Medium** | **Lateral collision coverage is limited.** The plant requires a longitudinal zero crossing during lateral overlap. A probe entered modeled lateral overlap beside an equal-speed actor with constant signed gap −0.20 m and no collision flag. The model also lacks physical shoulder trajectories and calibrated sensing or vehicle dynamics. [Plant](mac_sim/plant.py#L155) · [Physics scope](docs/physics.md) | Define vehicle footprints and continuous overlap cases before drawing lateral safety conclusions. Keep in-lane stop and pull-over request distinct in the UI. |
| **Low** | **Mobile navigation loses its accessible name.** At 390 px the lab link’s accessibility-tree name was only “◈”. The desktop sidebar layout also pushes fault controls and monitoring well below the viewport on phones. [Probe](evidence/stage1/webgl_capture.txt) · [Mobile screenshot](evidence/stage1/mobile-live.png) | Give navigation links stable names. Review a simulation-first mobile layout and compact collapsible panels during design collaboration. |

## Stage 2 resolution · 12 December 2026

| Finding | Resolution and regression |
|---|---|
| Windows API fallback | Use native filesystem path components to protect the API and asset namespaces. GET and HEAD return 404 for missing reserved paths, and legitimate SPA deep links still serve HTML. The original HTTP smoke now passes. [Route test](tests/test_phase2.py) · [HTTP log](evidence/stage2/native/http_smoke.txt) |
| Stale fault receipt | Scope receipts and pending speech to the selected run and generation. Playwright verifies that the receipt clears on creation, attachment, local and external reset, and deletion of the selected run. [Browser log](evidence/stage2/native/browser.txt) |
| Vehicle mesh discontinuity | Keep one bumper reference on both sides of zero gap. A regression checks that a vehicle mesh follows the full 0.25 m telemetry delta across the pass. [Geometry test](frontend/tests/visual.test.cjs) |
| Tick-zero heartbeat | Start the watchdog deadline at tick zero and report null until an actual heartbeat is observed. A simulated SAF killed before startup still triggers SAFE_STOP at the existing deadline. A disabled baseline SAF has no heartbeat or timeout. [Heartbeat test](tests/test_phase4.py) |
| Mobile link accessibility | Give lab and results navigation stable accessible names. Playwright checks the lab link by name at 390 px. [Browser log](evidence/stage2/native/browser.txt) |

**Release verification exited 0.** All 83 Python tests, 24 scenario checks, 16 frontend tests, typecheck, native build, generated contract check, live HTTP/SSE smoke, paired evaluation and native WebGL Playwright smoke passed. A separate build and Playwright run asserted the exact `Three.js · 3D` renderer label and passed the same browser workflow. A targeted Playwright check also verified Canvas 2D with WebGL disabled. [Release status](evidence/stage2/native/status.json) · [Three.js build](evidence/stage2/threejs/build.txt) · [Three.js browser log](evidence/stage2/threejs/browser.txt) · [Canvas fallback](evidence/stage2/fallback/browser.txt)

The 14 paired inputs, events, simulated timing and outcomes matched Stage 1 exactly after excluding host wall-clock compute timings. The evaluation CSV was byte-identical, including Preset A’s 10.27 m minimum clearance and the collision totals of 3 arbitrated and 8 baseline. Comparator exposure and lateral contact coverage remain limitations of the declared experimental model. Its plant, comparison policy and scenario inputs were kept as supplied. [Comparison check](evidence/stage2/evaluation_comparison.txt)

## Stage 3 and 4 readiness

The current dark palette, examiner entry, telemetry panels and renderer boundary provide a base for the reference direction. The scene uses procedural low-poly cars, a straight road, cosmetic rain and sensor cones, basic fog and three fixed cameras. The reference’s detailed track, licensed GLB vehicles, lit PBR materials, reflections, realistic cockpit and orbit camera are future work. Keep the existing engine, API and rendering adapter boundaries. Before improving visual fidelity, profile the repeated geometry rebuild and 20 Hz presentation cadence, define a GPU budget, and document asset provenance and licenses. The audit verified software rendering. Hardware-GPU performance, audible speech playback, the unavailable original blueprint and real-vehicle validation remain unverified.

## Screenshots from the running application

[Live dashboard · native WebGL](evidence/stage1/dashboard-webgl.png) · [Live dashboard · Three.js](evidence/stage1/dashboard-threejs.png) · [Examiner entry](evidence/stage1/login.png) · [Paired results](evidence/stage1/results.png) · [Live mobile](evidence/stage1/mobile-live.png) · [Top-down](evidence/stage1/webgl-top.png) · [Cockpit](evidence/stage1/webgl-cockpit.png) · [Canvas fallback](evidence/stage1/canvas-fallback.png)

## Chrome acceptance follow-up · 15 December 2026

| Finding | Evidence and resolution |
|---|---|
| High · Passing speed could override following speed | During the default TRAFFIC pass, SAF deferred further lateral movement at 5.07 s while NAV still requested 67.66 km/h toward a 60.56 km/h target-lane lead. The shared v2 planner now limits the pass incentive to the original lead and caps the request using the following envelopes of other actors in the observed path. The reproduced two-lane case passes after the change, and the default Chrome run reports just one R0 onset at tick zero. [Planner and regressions](mac_sim/agents/navigation.py) · [Regression tests](tests/test_traffic.py) · [Browser measurements](evidence/final-release/followup-pairs.json) |
| Medium · Results obscured the two distance metrics | The Overview and Baseline Comparison now explain measured bumper gap, modeled stopping reserve against a stationary target, and the 15 m margin threshold. The displayed margin still uses the original observation formula. [Results in Chrome](evidence/final-release/overview-TRAFFIC.png) |

Default TRAFFIC still breaches its recorded stopping-margin target. In the paired Chrome run, minimum measured clearance was 27.79 m (arbitrated) and 25.02 m (baseline), and stopping margin was −23.77 m and −24.41 m. Neither controller collided. The arbitrated run held the left lane for traffic at the end of the 45 s window. [Comparison](evidence/final-release/comparison-TRAFFIC.png)
