# Phase 3 acceptance matrix

| Requirement | Source implementation | Verification status |
|---|---|---|
| Real UI and examiner access/session/logout | `main.ts`, `pages/login.ts`, existing auth API | Built; HTTP session test passed; browser path pending |
| A/B/C/F/custom, seed, duration, speed, mu, rain, visibility, rate | `pages/lab.ts` + catalog + `RunConfig` | Built; actual custom run HTTP test passed; browser path pending |
| Start, pause, resume, stop, reset | existing controller + lab toolbar | Actual HTTP all controls passed; browser path pending |
| Agent/sensor/thermal/bus/TTL/obstacle/weather fault controls | `features/simulation/fault-form.ts` | Built; HTTP DYN live and scheduled obstacle passed; backend all fault tests inherited |
| Live stream, paired telemetry, session history | existing typed SSE/store, lab page | 301 aligned real frames per controller over HTTP; store tests passed |
| 3D car, road, obstacles, camera views, wheels/lights, cones/rain | `simulation/geometry.ts`, `renderer.ts` | Geometry tests passed; native WebGL execution/visual acceptance pending |
| Explicit Three.js rendering | optional local pinned package renderer in `renderer.ts` | Source implemented; package unavailable, runtime untested. Shipped build uses WebGL; Canvas fallback source included |
| Agents, fallback ladder, rules, sensor/bus health, cabin, events | `pages/lab.ts` | Built; fields from actual API/trace; browser path pending |
| Speech fallback | opt-in Web Speech synthesis using server message | Implemented; voice availability/playback untested |
| Results collision, clearance, TTC, stop time, battery temp, margin, timing, TTL | `pages/results.ts` + server result | Actual results/download HTTP test passed; visual comparison pending |
| Actual time-series chart and paired overlay | `ui/charts.ts` + existing series adapter | Chart markup test passed with real frame; visual acceptance pending |
| Download strict JSON trace for both controllers | existing `/trace` endpoint, results links | Both trace downloads passed over HTTP, UI click pending |
| Offline build and stable API | `scripts/build.mjs`, `dist/`, existing FastAPI static mount | Built; 14 modules + CSS served; contract drift check passed |
| Browser E2E and responsive appearance | `scripts/smoke_browser.py`, responsive CSS | Blocked by managed Chromium policy before navigation; not claimed complete |

## Decisions and limitations

The planned React/Vite UI was replaced by native TypeScript DOM components for this release due to unavailable npm registry. The existing typed integration architecture was retained; no physical or control law change. Three.js is optional and its source adapter is not a tested runtime claim. WebGL is a real 3D graphics path, but this sandbox could not execute the browser. Graphics are low-poly/illustrative, not a validated vehicle mesh or sensor field of view. No real vehicle certification, physical shoulder trajectory, production IAM or persistent database. Phase 4 must verify actual browser paths, optional Three.js, responsive visuals, audio and final demo.
