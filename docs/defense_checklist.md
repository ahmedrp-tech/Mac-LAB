# Graduation defense runbook

## Before the defense
1. Check the ZIP with `Get-FileHash .\MAC-LAB-Final-Graduation-Release.zip -Algorithm SHA256` against the supplied `.sha256`. Extract the ZIP and open its root in PowerShell.
2. With Python installed, run `.\setup_lab.cmd` once. Run `.\run_lab.cmd` and open http://127.0.0.1:8000/ in Edge or Chrome. The prebuilt lab runs offline after Python setup. Press Ctrl+C to stop.
3. Click **Open simulation**, prepare Scenario A, and confirm **Three.js · 3D**. Use Balanced for the first rehearsal and switch to Low if needed. Record the active renderer when rehearsing. [Measured profiles](../PROGRESS.md)
4. For a full repeat of the release checks, follow the [verification commands](../README.md#reproduce-verification-and-packaging). The release smoke starts a separate loopback server. Run `scripts.accept_delivery` while the demo server is running to repeat the scenario/fault and screenshot checks. Set `MAC_DELIVERY_URL` to `http://127.0.0.1:8000` and optionally `CHROMIUM_EXECUTABLE` to the installed browser.

## Manual acceptance on the actual defense laptop
- Login: direct `/lab` without a session opens the entry page. Examiner access opens the lab, and examiner logout clears guest runs. Registered accounts keep their recorded history.
- Prepare A, B, C, F, TRAFFIC and CUSTOM. Confirm valid form values, controls and terminal states. Compare baseline on/off. Reset and verify that the scene waits for the new run.
- Start CUSTOM at 60 km/h for 8 s in paired mode and schedule an obstacle at 1 s (55 m). Start, pause, verify the clock holds, inject a DYN failure, then resume. Observe the agent, arbitration, fallback and event panels. Try Reconnect. Check Chase, Top-down, Cockpit, Orbit and fullscreen. In Orbit, drag or use the arrow keys. Toggle sensor coverage and use the on-screen legend to distinguish coverage from ground-truth gaps.
- Open Results; verify four charts, comparison table and both JSON downloads. Reload Results; return to lab; reset; verify a fresh generation. Test 390px-wide viewport and desktop; no page overflow or inaccessible controls. Enable speech only if suitable; verify it on a real device. Save screenshot evidence and browser console errors. Mark FAIL if any item does not work.
- Rehearse on the intended display at the intended browser zoom. Verify hardware acceleration and speak the actual renderer and measured performance if asked. Check optional spoken alerts on the demonstration laptop if you plan to use them.
- To demonstrate durable history, create a local account, save a traffic configuration, and run the Traffic course. Restart the server, sign in again, replay the recorded frames and export the PDF, CSV and JSON. Use the separate Scenario A trace to explain lane-conditioned clearance. [Scientific notes](evaluation.md#scenario-a-lane-conditioned-clearance)

## Suggested demonstration (5–7 minutes)
1. State the problem: multiple specialist agents with conflicting objectives, stale or missing information.
2. Show the five agents, tiers, R0–R5 arbitration and the fallback ladder. Explain immutable sensor snapshot -> typed bus -> pure arbitration -> independent actuator -> plant.
3. Start preset A and monitor the veto and clearance. The arbitrated run stopped without contact. Its minimum measured clearance was **10.27 m** and its minimum modeled stopping margin was **5.34 m**, below the **15 m** margin target.
4. Open preset F or a custom experiment, inject an agent or sensor failure and observe fallback. For a controlled comparison use the exact `examples/custom_run.json` fault schedule through CLI or recreate its listed settings and faults in the lab. Show both controllers and download the trace.
5. Present the 14-case `footprints-v2` evaluation. The arbitrated controller collided in 3 cases and the baseline in 9, with both colliding in 3. The historical `reference-v1` comparison recorded 3 and 8 collisions respectively. Explain the distinction between simulated latency and wall-clock compute time and state that MAC LAB is an educational model. [Final evaluation](../evidence/final-release/paired_evaluation.csv) · [Reference evaluation](../evidence/stage7/reference-paired-evaluation.csv)
6. Show tests and engineering limitations, and identify future work (validated physical model, lateral/rear collision, real perception, formal safety assessment).

## Fast recovery
- If the server cannot bind to port 8000, run `.\run_lab.cmd --port 8001` and open http://127.0.0.1:8001/.
- No scene: prepare/start, select an active run, use Reconnect, inspect the server log. WebGL may fall back to 2D; report the active renderer.
- Capacity limit: finish or stop an active experiment, or remove an unused prepared run. Registered accounts keep completed and stopped experiments. Download examiner traces before logging out or restarting.
- If the viewport is unavailable, run `.venv\Scripts\python.exe -m mac_sim --scenario A --seed 42 --compare-baseline --export-trace output/trace.json --results output/result.json` and present the completed-run screenshots and evidence from the archive.
