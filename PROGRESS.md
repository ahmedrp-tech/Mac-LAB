# Implementation checkpoint — Phase 4 release candidate

Source: exact `mac_sim_phase3.zip`. The engine and versioned API are unchanged in Phase 4. Historical phase evidence is retained. Original blueprint unavailable.

| Phase | Status |
|---|---|
| 1 — Core simulation, physics, safety | Implemented and regression-tested within model scope |
| 2 — Backend, evaluation, paired baseline, integration | Implemented and verified via real HTTP |
| 3 — Interactive lab, 3D code, results | Built; browser runtime/visual acceptance pending |
| 4 — Final verification and release delivery | Automated checks and documentation delivered; browser gate BLOCKED |

## Changes in Phase 4
- Guard stale EventSource callbacks across run selection/disposal, stop on protocol gaps, expose manual reconnect from the last accepted cursor; reconnect after failed delete.
- Hide stale canvas on reset, clear fault receipt and pending speech on reset; avoid spread argument limit for long chart ranges.
- Added 5 Python acceptance tests and 3 TypeScript lifecycle tests. Actual physical replay for live fault schedules across three seeds. Full paired trace invariants for A/B/C/F.
- Re-ran the complete 14-case paired evaluation. 3/14 arbitrated and 8/14 baseline collisions; both collide in 3, neither in 6, baseline only in 5, arbitration only in 0. All cases retained.
- Added release verification CLI and Windows wrapper, optional browser dependencies, final report, acceptance matrix and defense runbook.

## Verification
81/81 Python tests; 24/24 scenario checks; 15/15 TypeScript tests; typecheck/build and contract check passed. Actual final HTTP smoke passed with 301 aligned frames per controller and live DYN fault on both. Browser attempt failed before navigation with `ERR_BLOCKED_BY_ADMINISTRATOR`; no actual render, audio, mobile or UI click acceptance. Three.js is not installed in shipped build; native WebGL and 2D fallback source are included. See `evidence/phase4/` and `docs/final_acceptance.md`.

## Remaining gate
Run the browser tests and manual checklist on the defense laptop. Confirm optional Three.js path separately after installing its pinned package; do not substitute native WebGL for a verified Three.js requirement. Original blueprint compliance and physical validation remain outside verified scope. No certification claim.

## Stage 1 audit checkpoint · 12 December 2026

- Re-ran the 81 Python tests, 24 scenario checks, 15 TypeScript tests, typecheck, frontend build, contract check and 14 paired experiments. All passed.
- Completed the real Playwright workflow on native WebGL and separately on Three.js. Verified initial Canvas 2D fallback with WebGL disabled and captured live desktop and mobile screens.
- The unchanged HTTP release gate failed on Windows because the SPA fallback returned HTML for an unknown API path. A separate diagnostic confirmed the remaining HTTP/SSE checks.
- Review [AUDIT_REPORT.md](AUDIT_REPORT.md) and [fresh evidence](evidence/stage1/) before starting fixes. This checkpoint is dated after the incoming release manifest. The manifest records the received release.

## Stage 2 engineering checkpoint · 12 December 2026

- Resolved the Windows API fallback, stale fault receipts, overtaking mesh jump, boot heartbeat reporting and mobile navigation names. Added regressions for each.
- The full native release gate exited 0 with 83 Python tests, 24 scenario checks, 16 frontend tests, typecheck, build, contract, real HTTP/SSE, paired evaluation and Playwright passing. The optional Three.js rebuild and its separate Playwright smoke also passed with an explicit renderer check.
- All 14 paired cases matched the Stage 1 evaluation apart from host wall-clock compute timings. Preset A still measured 10.27 m minimum clearance. The comparator exposure and lateral contact limitations remain documented.
- The shipped frontend build uses native WebGL. Optional Three.js was verified in a separate build. See [audit resolution](AUDIT_REPORT.md#stage-2-resolution--12-december-2026), [native release status](evidence/stage2/native/status.json) and [Three.js results](evidence/stage2/threejs/browser.txt).

## Stage 3 cinematic UI checkpoint · 12 December 2026

- Applied the Midnight Navy, Graphite, Ice Blue, and Electric Cyan design system across the examiner landing page, viewport-first Simulation Lab, and results. The landing uses locally bundled generated concept artwork. The lab uses the existing renderer and Python telemetry.
- Added collapsible setup and monitoring, instrument-style controls, six-second live charts, event and message views, and a deep-linkable baseline comparison with engine-supplied deltas. Keyboard disclosure controls, named navigation, visible focus and reduced-motion styles are supported.
- All nine release gates passed. Results include 83 Python tests, 24 scenario checks, 17 frontend tests, typecheck, build, contract, live HTTP/SSE, paired evaluation, and Playwright. A separate Three.js build passed the same browser workflow. The lab showed no page overflow at 11 widths from 320 to 1440 px, and the mobile comparison table scrolls within its own region.
- Backend, engine, renderer and generated API source matched Stage 2 byte for byte. All 14 paired evaluations matched apart from host compute timing. Preset A minimum clearance remained 10.27 m. Stage 4 vehicle assets and environment are pending.

[Landing](evidence/stage3/landing.png) · [Simulation Lab](evidence/stage3/lab.png) · [Results](evidence/stage3/results.png) · [Baseline comparison](evidence/stage3/comparison.png) · [Mobile Lab](evidence/stage3/mobile.png) · [Release results](evidence/stage3/status.json) · [Evaluation comparison](evidence/stage3/evaluation-comparison.txt)

## Stage 4 cinematic environment checkpoint · 13 December 2026

- Bundled Three.js as the primary renderer with native WebGL and Canvas 2D fallbacks. The local CC BY 4.0 Electric Fastback was reduced from 3.64 MB to 1.99 MB. The exterior is reused for obstacle vehicles. The straight, metre-based track adds PBR asphalt, an HDR sky, barriers, lighting, vegetation, and a test facility. [Asset credits and changes](frontend/src/media/track/credits.txt)
- Python frames drive vehicle movement, wheel travel, brake and signal lamps, rain, visibility, and sensor health. Presentation interpolation stays between received samples. Sensor coverage uses the engine range policy with illustrative angles. Actor gap labels use ground truth. The API exposes neither per-object sensor detections nor raw returns.
- Chase, top-down, cockpit, orbit, fullscreen, and three graphics profiles share the same renderer. Low uses a smaller render buffer, simpler asphalt shading, and fewer rain particles. Balanced throttles the planar road reflection. High updates it on each drawn frame.
- All nine release gates passed with 83 Python tests, 24 scenario checks, 20 frontend tests, contract validation, typecheck, build, live HTTP/SSE, paired evaluation, and Playwright on the primary Three.js renderer. Playwright exercised run controls, fault injection, controller switching, live telemetry, results, exports, and the new viewport controls. [Release status](evidence/stage4/status.json) · [Browser log](evidence/stage4/browser-release.txt)
- All 14 paired evaluations matched Stage 3 after excluding host compute timings. Preset A minimum clearance was 10.27 m. The arbitrated controller collided in 3 cases and the baseline in 8. [Evaluation comparison](evidence/stage4/evaluation-comparison.txt)
- In live Scenario A on headless Chrome 159 with ANGLE SwiftShader software rendering, median draw rates were 4 FPS at 592 × 325 on Low, 2 FPS at 987 × 543 on Balanced, and 2 FPS at 987 × 543 on High. Sampled draw calls were 107 on Low, 133–277 on Balanced, and 277 on High, including reflection passes where active. Hardware-accelerated frame rates remain unmeasured. [Performance samples](evidence/stage4/performance.json)
- The visual Playwright run captured all four camera modes and fullscreen from the rain scenario at 4.07 s with a 23.6 m ground-truth gap. It verified keyboard orbit and a 390 px mobile viewport, then forced a failed GLB request and disabled WebGL to exercise both fallbacks. [Visual verification log](evidence/stage4/verification.txt)

[Lab](evidence/stage4/dashboard.png) · [Chase](evidence/stage4/chase.png) · [Top-down](evidence/stage4/top-down.png) · [Cockpit](evidence/stage4/cockpit.png) · [Orbit](evidence/stage4/orbit.png) · [Fullscreen](evidence/stage4/fullscreen.png) · [Mobile](evidence/stage4/mobile.png)

## Stage 5 graduation release · 13 December 2026

- Refined wet asphalt, the lit campus facade, paint and glass, and the sensor overlays. Simpler distant foliage, localized light spill, and a restricted reflection pass reduce draw cost. The renderer stops drawing when paused and settled, and a route transition releases its WebGL context. Stacking icons over labels fixes the five-control camera toolbar at 320 px.
- Profiled live Scenario A in Chrome 159 headless at 1536 × 1024, using real-time execution, one controller, and six seconds of samples per profile after warm-up. The RTX 3050 Laptop GPU used ANGLE/D3D11, driver 610.74. SwiftShader used ANGLE/Vulkan and CPU rasterization on the Ryzen 7 7735HS. Figures are median application draw rates from the renderer's reporting windows.

| Renderer | Low FPS, before → after | Balanced FPS, before → after | High FPS, before → after |
|---|---:|---:|---:|
| RTX 3050 Laptop GPU | 24 → 53 | 36 → 53 | 53 → 54 |
| SwiftShader software | 4 → 5 | 2 → 3 | 2 → 3 |

- Peak sampled draw calls fell from 133/279/279 to 122/239/239 in the RTX run. Balanced's buffer changed from 987 × 543 to 888 × 488. Low and High used the same backing sizes. GPU frame time was not measured. Low/Balanced fell short of 60 FPS and software rendering remains slow. [RTX before](evidence/stage5/before-hardware.json) · [RTX after](evidence/stage5/after-hardware.json) · [SwiftShader before](evidence/stage5/before-software.json) · [SwiftShader after](evidence/stage5/after-software.json)
- Playwright ran A/B/C/F/CUSTOM and all nine fault types, checking engine outcomes and trace fields. It exercised four cameras, fullscreen, keyboard orbit, widths from 320 to 1536 px, reduced motion, context disposal, loopback-only asset loading, and both forced renderer fallbacks. [Delivery acceptance](evidence/stage5/accept-delivery.txt)
- All nine release gates passed with 83 Python tests, 24 scenario checks, 20 frontend tests, typecheck, build, versioned contract, actual HTTP/SSE, paired evaluation, and the Three.js Playwright smoke. That smoke covered run lifecycle, fault injection, agent monitoring, results, paired trace downloads, reconnect, and logout. [Release status](evidence/stage5/status.json) · [Browser smoke](evidence/stage5/browser.txt)
- All 14 paired evaluations matched Stage 4 except host compute timings. The CSV is byte-identical. Preset A minimum clearance measured 10.27 m, with 3 arbitrated and 8 baseline collisions across the full evaluation. [Scientific comparison](evidence/stage5/evaluation-comparison.txt)
- `MAC-LAB-Graduation-Release.zip` includes the prebuilt UI, source, documentation, captures, evidence and in-archive SHA-256 manifest. `setup_lab.cmd` installs Python dependencies, and `run_lab.cmd` serves the local lab. [Graduation defense runbook](docs/defense_checklist.md)

[Examiner entry](evidence/stage5/login.png) · [Simulation Lab](evidence/stage5/lab.png) · [Results](evidence/stage5/results.png) · [Baseline comparison](evidence/stage5/comparison.png) · [Chase](evidence/stage5/chase.png) · [Top-down](evidence/stage5/top-down.png) · [Cockpit](evidence/stage5/cockpit.png) · [Orbit](evidence/stage5/orbit.png) · [Fullscreen](evidence/stage5/fullscreen.png) · [Mobile](evidence/stage5/mobile.png)

## Stage 6 checkpoints · 13 December 2026

- **Accounts and storage:** Added SQLite migrations, real account/session records, profile updates, and owner-scoped run and configuration storage. Python acceptance verified valid and invalid credentials, guest separation, restart persistence, archive reset and authorized exports. [Database guide](docs/database.md)
- **Landing and navigation:** Added credential screens, dashboard, history and profile. The original artwork is retained with local masked rim motion, moving road highlights, layered rain, a motion toggle and reduced-motion fallback.
- **Traffic and lab:** Added separately configured `TRAFFIC`, using real plant actors and explicit insertion and removal events. Regression tests verified shared absolute positions, motion, perception, a physical collision case and actor removal. The lab renders measured FPS, live weather and recorded playback.
- **Architecture and evaluation:** Added an observed-message view, interactive chart inspection and report downloads. Scenario A's clearance and margin were reconciled with engine traces. [Metric analysis](docs/evaluation.md#scenario-a-lane-conditioned-clearance)

### Stage 6 release verification

- All nine release gates passed with 87 Python tests, 24 original scenario checks, and 21 frontend tests. Playwright verified real account and run persistence across a Windows server restart, all six scenario options, all nine fault types, local-only assets, replay, exports, camera modes, keyboard and narrow-screen layout, and both forced graphics fallbacks. [Release gates](evidence/stage6/status.json) · [Product browser test](evidence/stage6/product.txt) · [Scenario and camera acceptance](evidence/stage6/visual.txt)
- All 14 reference pairs match Stage 5 after excluding host compute timings. The paired CSV matches byte for byte. The two new traffic examples have separate summaries. [Reference comparison](evidence/stage6/evaluation-comparison.txt) · [Default traffic](evidence/stage6/traffic-default-results.json) · [Wet traffic](evidence/stage6/traffic-wet-results.json)
- Live Scenario A on Chrome 159 at 1536 × 1024, six seconds per profile after warm-up, produced **54 / 54 / 54 FPS** on the RTX 3050 Laptop GPU using ANGLE/D3D11 and **5 / 3 / 3 FPS** under SwiftShader on Low/Balanced/High. These are application draw rates measured on one Windows host. Stage 5 measured 53 / 53 / 54 on the same GPU. [Hardware samples](evidence/stage6/hardware.json) · [Software samples](evidence/stage6/software.json)
- Landing animation uses the original image, rotated rim crops, wet-road motion layers and rain. There is no source 3D scene or moving-camera depth reconstruction. The static fallback preserves the original image and respects reduced motion.

[Landing](evidence/stage6/landing.png) · [Sign Up](evidence/stage6/signup.png) · [Sign In](evidence/stage6/signin.png) · [Dashboard](evidence/stage6/dashboard.png) · [History](evidence/stage6/history.png) · [Profile](evidence/stage6/profile.png) · [Traffic lab](evidence/stage6/traffic.png) · [Architecture](evidence/stage6/architecture.png) · [Results](evidence/stage6/results.png) · [Comparison](evidence/stage6/comparison.png) · [PDF report](evidence/stage6/traffic-report.pdf)

[Chase](evidence/stage6/chase.png) · [Top-down](evidence/stage6/top-down.png) · [Cockpit](evidence/stage6/cockpit.png) · [Orbit](evidence/stage6/orbit.png) · [Fullscreen](evidence/stage6/fullscreen.png) · [Mobile](evidence/stage6/mobile.png)

## Stage 7 checkpoint · 13 December 2026

- Reproduced the driving and capacity observations using Stage 6 Python traces and a guest-run lifecycle probe. The reference evaluation remains reproducible with `reference-v1`. [Root causes](AUDIT_REPORT.md#stage-7-user-acceptance-investigation) · [Reference comparison](evidence/stage7/reference-comparison.txt)
- Added the `footprints-v2` plant and planner, a physical urban crossing, overtaking under thermal derating, fresh traffic recovery targets, and separate observed-perception and physical-distance readouts. The browser uses the engine's actor centers for v2 and retains the previous position mapping for v1 recordings.
- Added the collapsible workspace, account menu, recent-run actions and scenario presets. The landing uses the original image with camera-matched wet-road projection, moving lane paint and reflections, local parallax and separate rain. It retains accessible pause and reduced-motion fallback. The vehicle image does not reconstruct occluded views or a fully 3D camera path.
- Terminal guest and registered runs now use chunked archives that release active capacity without discarding results. Cross-session ownership checks remain in force. [Database behavior](docs/database.md)

### Stage 7 release verification

- All nine release gates passed, including 92 Python tests, 21 frontend tests, 24 reference scenario checks, HTTP/SSE, and Three.js Playwright. The extended browser run exercised all six presets, nine fault types, all cameras, both renderer fallbacks, keyboard and narrow layouts, local-only assets, replay and matched trace exports. [Release gates](evidence/stage7/status.json) · [Browser acceptance](evidence/stage7/visual.txt) · [Product acceptance](evidence/stage7/product.txt)
- The versioned `reference-v1` result matched Stage 6. The `footprints-v2` run returned 3 arbitrated and 9 baseline collisions over the same 14 named cases, compared with 3 and 8 in v1. A's arbitrated run still stops at 10.27 m and breaches the 15 m target. B's revised run records 16.63 m minimum clearance and no contact under arbitration. C completes a pass and returns to center under its 48 kW limit. F stops on NAV heartbeat loss. The revised default TRAFFIC run exceeds 45 km/h after removal of the temporary obstruction. [Paired outcomes](evidence/stage7/paired_evaluation.csv) · [Per-case model differences](evidence/stage7/model-comparison.json)
- In live Scenario A at a 1536 × 1024 browser viewport, Chrome 159 measured median draw rates of 53 / 55 / 53 FPS on Low / Balanced / High on the RTX 3050 Laptop GPU (ANGLE/D3D11), and 6 / 4 / 3 FPS under SwiftShader. The sidebar reduces the backing sizes to 461 × 325, 692 × 488 and 769 × 543 respectively. [RTX samples](evidence/stage7/hardware.json) · [Software samples](evidence/stage7/software.json)

[Workspace](evidence/stage7/dashboard-empty.png) · [Landing](evidence/stage7/landing.png) · [Landing recording](evidence/stage7/landing-motion.webm) · [Urban crossing](evidence/stage7/urban-yield.png) · [Overtake and return recording](evidence/stage7/overtake-return.webm) · [Fault-stop explanation](evidence/stage7/navigation-fallback.png) · [Traffic recovery](evidence/stage7/traffic-recovery.png) · [Results](evidence/stage7/results.png) · [Mobile sidebar](evidence/stage7/sidebar-mobile.png)

## Chrome acceptance follow-up · 15 December 2026

- Results labels and the chart legend now distinguish measured clearance, stationary-target stopping margin, and the margin target. The definitions are visible in both results views and describe why moving-traffic control can behave differently from the recorded metric.
- The shared `footprints-v2` planner now preserves the following-speed envelope of other actors during an overtake, including while the vehicle straddles two lanes. The preset inputs, contact physics, safety thresholds, and margin formula were kept as supplied. Two regressions reproduce the old speed request and repeated TRAFFIC vetoes with the old planner logic.
- Reran all six paired presets in Chrome 159 with Three.js. Default TRAFFIC at seed 42 improved arbitrated minimum clearance from 19.71 m to 27.79 m and recorded only the initial R0 veto. Minimum stopping margin was −23.77 m, below the 15 m target. NAV held the left lane at the end with the original lead still ahead in the center lane. [Paired browser measurements](evidence/final-release/followup-pairs.json) · [TRAFFIC overview](evidence/final-release/overview-TRAFFIC.png) · [Mobile comparison](evidence/final-release/comparison-C-mobile.png)
- All nine release gates passed, including 94 Python tests, 21 frontend tests, 24 scenario checks, HTTP/SSE, and Three.js Playwright. The 14-case evaluation CSV is byte-identical to Stage 7. [Gate status](evidence/final-release/status.json) · [Release outcomes](evidence/final-release/paired_evaluation.csv)

## Responsive controls and local switch-over · 15 December 2026

- The viewport controls wrap within the scene column. Playwright clicks Results at 1280 px and verifies opening the mobile navigation with Enter and returning focus with Escape at 390 px. [Desktop evidence](evidence/final-release/results-button-1280.png) · [Mobile evidence](evidence/final-release/mobile-results-navigation.png)
- Switched port 8000 from the old Stage 7 folder to this workspace. The old database stayed in place. An integrity-checked SQLite snapshot and a JSON export preserve its archived examiner experiment. Examiner access starts a new temporary session after a server restart.
- All nine release gates passed, and all six paired scenarios were repeated in Chrome on port 8000. The 14-case release CSV still matches Stage 7 byte for byte. [Gate status](evidence/final-release/status.json) · [Live paired measurements](evidence/final-release/live-pairs.json)

## Local session isolation · 15 December 2026

- The app uses a separate session cookie name on alternate ports, with the original cookie name on port 8000. The unpacked copy on port 8001 was patched and restarted using its existing database, with an integrity-checked backup created before the restart.
- In one Chrome browser context, both local ports could be signed in simultaneously. Signing out of either port preserved the other session and its experiment. All nine release gates passed, including 95 Python tests. The 14-case evaluation CSV still matches Stage 7 byte for byte.

## Approved interface refresh · 15 December 2026

- Reused the original car-profile logo across the landing and workspace headers and added a matching browser icon. The landing uses the fixed test-track artwork with automatic rain and respects reduced motion. Account actions are in the header and the main action opens the lab.
- Rearranged the lab around a wide Three.js viewport and a single collapsible console. Four driving metrics sit below the viewport. Friction and battery temperature remain available in Vehicle state. The Results page presents the run verdict, paired comparison, trace and event shortcuts, and a grouped export menu.
- Checked all six paired scenarios in Chrome on port 8001, including mobile navigation, all four cameras, and PDF, CSV and trace downloads. Collision, minimum clearance, minimum stopping margin and stopping-time outcomes matched the preceding runs. The registered-account, saved-configuration, experiment and frame tables matched their pre-update backups on both local copies. [Verification](output/design-implementation/live/verification.json) · [Screenshots](output/design-implementation/live)
- All nine release gates passed, with a final Chrome smoke after refining the 320 px workspace header. The account browser test verified that saved configurations and archived trace frames survived a restart of the isolated test server. The fixed 14-case evaluation CSV still matches Stage 7 byte for byte. [Release gates](output/design-implementation/delivery-release/status.json)

## Simulation layout and opening drive

- Restored a three-column desktop workspace with configuration and fault injection on the left, the viewport and telemetry in the center, and arbitration and agents on the right. The Simulation heading and Start button make the prepared state explicit. Reload remembers the selected experiment and displays its configuration.
- Recorded the opening drive as a local WebM from the existing Three.js renderer in a wet CUSTOM run. It autoplays with audio muted while visible. Reduced-motion settings keep the static artwork. Browser checks covered video playback, desktop and mobile layouts, and preserving experiment selection across reload. The active TRAFFIC experiment on port 8001 remained ready throughout the static UI update. [Screenshots](output/layout-and-motion/screens) · [Release gates](output/layout-and-motion/release/status.json)

## Photographic opening sequence

- Restored the original photographic car on the landing page. The animation composites the car from `test-track.webp` over `test-track-clear.webp`, its generated empty-track continuation. The car changes position and apparent size as it drives away. Wheel rotation, contact shadows and rain are rendered with the same timing. The original still remains available when motion is reduced.
- Chrome verified the deployed version on port 8001. The taillight centroid moved across frames, the animation respected reduced motion, the 390 px viewport fit without horizontal overflow, and the simulation entry opened. [Browser verification](output/realistic-landing/live-verification.json) · [Animation recording](output/realistic-landing/realistic-car-preview.webm)

### Approved graduation build

The December 15, 2026 graduation package includes the verified UI and the complete release gate results. Its paired evaluation matches the Stage 7 reference byte for byte. The package excludes local experiment data and backups. [Approved release evidence](evidence/approved-release/README.md)
