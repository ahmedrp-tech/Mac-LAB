# Phase 2 acceptance traceability

| Requirement | Actual implementation | Evidence |
|---|---|---|
| Preserve Phase 1 architecture and fixes | Core modules retained; preset schedule extracted once; additive trace v2; per-topic RNG | 55 inherited tests; exact physical frame equality for legacy vs paired arbitrated presets |
| Fair non-arbitrated baseline | `baseline.py`, `evaluation.py`, TTL-disabled bus policy | Same world/spawn/time and replay tests; 14 actual pairs |
| Custom scenario/config/seed | `run_config.py`, `scenario_catalog.py` | Invalid config, seeded replay, CLI tests |
| Live agent/sensor/thermal/bus/stale/obstacle/weather injection | `faults.py`, shared scheduler and HTTP run service | All fault variants, persistent sensor loss, skipped stale replay; real HTTP DYN fault during SSE |
| Safe start/pause/resume/stop/reset | `backend/services/runs.py` | Lifecycle tests including generation reset and state isolation |
| Demo authentication/session/logout | `backend/services/sessions.py`, auth routes | Cookie, logout, ownership and invalid-origin tests; local only |
| Actual REST API and live telemetry | FastAPI, `backend/api/routes.py`, SSE | Real Uvicorn smoke test and 201 aligned frames per controller |
| Actual outcome/timing summaries and strict 10 ms traces | `trace.py`, `evaluation.py`, schemas | Schema, strict JSON, frame grid and downloads tests |
| CLI options | `mac_sim/__main__.py` | Paired exports, real CLI server smoke |
| Frontend/backend contract fixed ahead of UI | `docs/openapi.json`, generated TS, typed client, state/scene/chart adapters | Contract drift check, TypeScript compilation, five runtime adapter tests using real frame fixture |
| Full 3D browser UI/login/results pages | Not in Phase 2 | Phase 3 adds actual React/Vite/Three.js application |
| End-to-end browser UX, audio, final documentation | Not in Phase 2 | Phase 3/4; no real vehicle certification |

All current test output is `evidence/phase2/test_results.txt`. Phase 1's historical logs remain under `evidence/phase1`. Local demo decisions and limits are documented in README, architecture, API, and evaluation notes. The Phase 2 test suite was added and run during development; one ownership test initially failed because the second test client entered a second app lifespan and shut down the shared registry. It was corrected to test two independent clients against one running app, and the final suite passed. No test failure was suppressed.
