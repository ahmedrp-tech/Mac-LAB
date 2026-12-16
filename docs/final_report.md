# MAC Lab | Historical Phase 4 engineering report

This report records the incoming Phase 4 candidate. [Final graduation release verification](../evidence/final-release/README.md) · [Development and performance checkpoints](../PROGRESS.md)

**Release:** 0.4.0 (local research demonstration)  
**Verification status:** automated simulation, data, API and build gates passed; browser acceptance remains blocked in the execution environment.

## Abstract
MAC Lab studies how five rule-based specialist agents coordinate vehicle control under conflicting requests, stale messages, and component faults. A Python plant integrates longitudinal and simplified lateral motion at 1 ms. A safety arbitration layer composes Navigation, Dynamics, Safety and fallback constraints every 10 ms. Immutable snapshots and typed messages separate agent logic from physical truth. The same engine powers the CLI and browser lab through a versioned FastAPI API and SSE telemetry. A paired comparator retains the navigation/dynamics/plant implementation while removing Tier-0 arbitration, TTL enforcement and watchdog intervention. This is an educational experiment, not an autonomous vehicle product or safety certification.

## Research question and contribution
Under the declared scenario and fault schedules, does the proposed arbitration layer reduce collision events relative to the defined non-arbitrated comparator? Secondary outcomes are minimum in-path clearance, TTC, stopping time, peak battery temperature, margin violations, TTL drops and measured timing. The contribution is an integrated and reproducible simulation, rather than a trained AI model or an experimentally validated new vehicle control law.

## Architecture
```mermaid
flowchart TD
  U[Local browser lab] -->|REST commands| B[FastAPI / session registry]
  B --> E[Paired experiment scheduler]
  E --> A[Arbitrated controller]
  E --> N[Non-arbitrated comparator]
  A --> P[Independent plant and trace]
  N --> Q[Independent plant and trace]
  P --> T[Results and 10 ms telemetry]
  Q --> T
  T -->|SSE and REST| U
```
Within each arbitrated controller, plant truth produces an immutable sensor snapshot; Perception, Navigation, Dynamics, Safety and Cabin exchange typed messages with bounded queues and TTLs. Pure arbitration returns a decision; an independent controller applies it to the plant. Watchdog fallback and retained veto operate separately from the navigation request. The browser has no independent physics or safety logic.

## Experimental method
Re-run `python -m scripts.evaluate --output output/evaluation` to evaluate all 14 paired cases with seed 42. Four presets, eight factorial cases (two speeds, two grip values, two gap values), one dropout case and one delayed-bus case are declared in `scripts/evaluate.py`. Each pair shares initial conditions and fault timestamps; new actors have the same absolute insertion position. Closed-loop positions and observations may differ. Wall-clock measurements are host-specific; replay tests compare physical traces, not wall-clock profiling.

## Recorded results
The final rerun reproduced the historical collision outcomes: 3/14 arbitrated, 8/14 baseline. Six cases had no collisions in either controller, five had baseline-only collisions, three had collisions in both, and none had arbitration-only collisions. These are counts for the declared cases, not statistical estimates of real-world crash risk. Scenario A had no collision but only 10.27 m minimum clearance, below 15 m; its baseline clearance was 47.12 m. Neither the no-collision outcome nor the comparator establishes safety of unmodeled rear/lateral traffic. Both 90 km/h/50 m factorial cases and the delayed-bus case collided under both controllers. Do not hide these failures. All inputs and outcomes are in `evidence/phase4/paired_evaluation.csv` and `.json`.

## Timing and safety interpretation
The normal preset observed perception-to-command p99 is 9 simulated ms. The delayed-bus experiment has 100 ms bus-delivery p99, exceeding the 50 ms target. Observed reaction p99 only covers applied matching messages; it excludes missing messages and does not certify reaction deadlines. `min_distance_m` is clearance, `min_margin_m` subtracts estimated stopping distance, and missing/undefined TTC stays null. Collision is never counted as a completed safe stop.

## Final acceptance
- 81 Python tests passed, including all preset paired trace invariants, replay across three seeds, reset and stream lifecycle, and infeasible obstacle handling.
- 24/24 scripted scenario checks; 15 TypeScript tests passed; static type check, build and OpenAPI contract check passed.
- Real HTTP integration: 301 aligned frames/controller, live Dynamics failure applied to both, pagination, both trace downloads, controls and logout passed.
- Phase 4 fixed stale stream callbacks after attach/dispose, protocol-gap recovery from the last applied cursor, reset UI state, and long-chart range scanning. New regression tests use a controlled EventSource double, not a real browser.
- Chromium navigation failed with ERR_BLOCKED_BY_ADMINISTRATOR. WebGL/Three.js actual drawing, visual quality, audio playback, mobile behavior and end-to-end UI clicks have not passed browser acceptance. Optional Three.js is not bundled in this offline build. No screenshots of a successful browser session are claimed.

## Limitations and next steps
The original blueprint document was unavailable. The 3.8 m/s² brake command is grip/jerk limited. The model uses calibrated assumptions, simplified contact detection, no true traffic micro-simulation, no realistic sensor input, no physical shoulder trajectory, no validated thermal pack or hardware, no production authentication and no certification. The package uses TypeScript DOM/WebGL because npm packages were unavailable in the development environment; the optional Three.js source adapter remains unverified. Before defense, execute the browser gates in `docs/defense_checklist.md` on the intended laptop; then compare the original blueprint line by line. Further research should expand the stress grid across seeds, model lateral/rear collisions and quantify safety/availability tradeoffs.
