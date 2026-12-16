# Historical Phase 4 acceptance matrix

This matrix records the incoming Phase 4 candidate. [Final graduation release verification](../evidence/final-release/README.md)

This file supersedes the phase status in historical checkpoints, not their recorded evidence. PASS denotes an executed gate. Implementation-only or blocked gates are never counted as a pass.

| Gate | Status | Evidence |
|---|---|---|
| Core modules, immutable snapshots, typed bus, pure arbitration | PASS | Original + regression Python suite |
| Relative movement, collision, TTC, friction/jerk, metrics and reset | PASS (simplified model) | Python suite and all paired preset trace invariants |
| Independent veto, fail-closed latch, agent/sensor fallback, input validation | PASS (tested cases) | Phase 1/2/4 regression suite |
| Strict JSON / 10 ms trace / CLI / paired replay | PASS | Phase 4 tests; exact 3-seed physical replay; HTTP smoke |
| 14-case paired evaluation with fixed conditions | PASS (execution) | `evidence/phase4/paired_evaluation.csv`, `.json`; collisions remain recorded |
| API, authentication, local run lifecycle, faults and SSE | PASS | Python tests and final actual HTTP smoke |
| Generated OpenAPI and TS contract | PASS | `evidence/phase4/final/contract.txt` |
| Frontend adapter/geometry/chart/lifecycle tests | PASS (15) | `evidence/phase4/final/frontend_tests.txt` |
| TypeScript compilation and prebuilt offline assets | PASS | `evidence/phase4/final/build_check.txt` |
| Real browser login/lab/results clicks, actual WebGL rendering, mobile layout | BLOCKED | `evidence/phase4/final/browser.txt`: policy blocked local navigation |
| Three.js renderer execution | NOT VERIFIED | Source adapter exists; optional dependency not installed in this build |
| Audio playback and visual acceptance | NOT VERIFIED | Requires actual browser/device |
| Real shoulder pull-over and vehicle validation | OUT OF SCOPE / PARTIAL | Pull-over request and controlled in-lane stop only; simplified model |
| Original blueprint compliance | NOT VERIFIED | Original blueprint unavailable |
| Documentation, defense runbook, verification and source packaging | DELIVERED | `docs/final_report.md`, `docs/defense_checklist.md`, `scripts/verify_release.py` |

## Release decision
Release candidate for local review. The automated engine/API/build gates passed; the browser gate did not pass because navigation is prohibited by the environment. No final visual or certified safety claim. Run the browser and manual checklist on the actual defense laptop before describing the project as fully ready. The 15 m target is violated in some experiments and collisions are not eliminated. A three-dimensional WebGL build is supplied; Three.js is optional and not bundled. The original plan called for React/Vite; the delivered offline UI instead uses native TypeScript DOM modules.
