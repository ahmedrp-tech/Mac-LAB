# Implementation checkpoint — Phase 1

Source: original `mac_sim.zip`, not Claude's unverified workspace.

Completed implementation: separated configuration, contracts, queues, snapshot boundary, agents, plant, controller, pure arbitration, fallback logic, held veto, physical metrics, deterministic reset, 10 ms strict trace, basic scenario/seed/export CLI. Retained A/B/C/F concept and valid original rules/tests; added regression tests and verification evidence. No web server or frontend implemented.

Acceptance: full test suite and four scenario checks are recorded in `evidence/`. Scenario A avoids collision but violates the requested 15 m margin and clearance. Treat this as a known design/initial-condition limitation; it is not a real-world safety guarantee. Sensor, lateral, thermal, timing and audio limitations are documented in `docs/physics.md`.

Next: implement a fair non-arbitrated baseline using identical initial conditions and event schedules; paired evaluation (including cases where neither or both controllers collide), stress sweeps and reporting; custom scenario/fault schemas; validated API, sessions, real-time streaming, and CLI `--compare-baseline` / `--serve-web`. Do not tune scenarios to manufacture a favorable baseline result. Then Phase 3 web UI and Phase 4 final integration/verification.
