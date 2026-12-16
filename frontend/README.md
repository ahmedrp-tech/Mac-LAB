# MAC LAB frontend

The bundled `dist/` is served by FastAPI on the same origin (`python -m mac_sim --serve-web`). Runtime is native TypeScript DOM components compiled to ES modules; no CDN, fake API or client-side physics. React/Vite was the Phase 2 plan, but npm registry access failed in the implementation environment; using the framework-neutral foundation allowed an offline build. The Vite dev proxy remains for future adoption, not required by the current build.

- `src/api/`: generated wire types, typed REST and SSE client.
- `src/app/run-controller.ts`: run orchestration and subscriptions.
- `src/features/simulation/`: telemetry store and typed fault form helpers.
- `src/features/results/series.ts`: real frame chart data.
- `src/pages/`: login, lab and results. `src/main.ts` owns navigation/session lifecycle.
- `src/simulation/`: telemetry-to-scene coordinates, bounded interpolation, the primary Three.js environment, and native WebGL and Canvas fallbacks.
- `src/ui/`, `src/styles/`: display helpers, real SVG chart renderer and responsive design.

Rebuild with `npm ci`, `npm run typecheck`, `npm test`, and `npm run build`. The build bundles the pinned Three.js release and selected add-ons with their license. It also copies the GLB, HDR sky, and track textures. The shipped frontend runs offline. Regenerate the API types with `python -m scripts.export_contract` from the project root after an intentional API change.

## Three.js environment

- **Low** uses a smaller buffer, simpler asphalt and vegetation, and contact shadows. **Balanced** adds PBR asphalt and a 256 px planar reflection refreshed at up to about 13 Hz. **High** uses a larger buffer, a 448 px reflection refreshed at up to about 30 Hz, and a directional shadow map. Top-down uses environment reflections across all PBR profiles. Three.js stops requesting frames after a paused scene settles.
- **Chase**, **Top-down**, **Cockpit**, and **Orbit** use the same metre-based scene. Drag in Orbit or focus the viewport and use arrow keys to rotate and plus/minus to zoom. The fullscreen button expands the viewport and its controls.
- Rain intensity, visibility, health, lamps, wheel travel and actor motion come from the current Python frames. Interpolation only blends presentation between received samples. The road remains straight to match the model. The sensor envelopes use the simulator's range policy with illustrative apertures. Actor tags report ground-truth gaps. The API supplies no per-object detections or raw returns.
- The browser falls back to the native WebGL scene when Three.js or its assets fail, then to the top-down Canvas view when WebGL is unavailable.
- [Track and vehicle credits](src/media/track/credits.txt) · [Project progress and verification](../PROGRESS.md)
