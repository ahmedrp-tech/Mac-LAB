# Paired evaluation — Phase 2

## Comparator and fairness

`BaselineSim` uses the same plant, Perception, Navigation, Dynamics and Cabin implementations, physical friction and jerk constraints, and local Dynamics thermal envelope. It removes the Safety Agent publisher (therefore Navigation cannot receive Tier-0 approval/veto), R0–R5 composition, confidence gating, TTL enforcement and watchdog-driven control. It applies Navigation directly with the latest local Dynamics caps; when no plan has arrived it uses the initial cruise target. It permits lateral proposals without Tier-0 approval. Periodic bus state is coalesced to its latest timestamp and retained without expiry; bounded hazard event queues remain. Timestamp order is preserved, so an older delivered packet does not overwrite newer state. It is a defined comparator, not a production vehicle or an intentionally crippled constant-speed baseline.

Both run on the same initial deep-copied world, speed/friction/visibility, seed, duration, exogenous preset schedule and user fault timestamps. Per-topic seeded jitter uses the same sequence for common publications; message existence and event counts may differ as controllers affect motion. New actors spawn at one shared absolute longitudinal position, anchored once to the arbitrated vehicle at the scheduled insertion, not at two different world positions. Injected thermal deltas and sensor/agent failures apply to both; preset rear gap changes are external assumptions. Fault events and accepted schedules are recorded in both traces. Baseline cannot execute a nonexistent SAF message replay; a skipped result is reported. This controls inputs without falsely claiming identical closed-loop sensor readings. Wall-clock compute latency is not deterministic and excluded from physical replay equality.

## Recorded experiment (seed 42)

`python -m scripts.evaluate` runs all four presets, a fixed full factorial grid (speed 60/90 km/h × mu 0.4/0.8 × initial obstacle gap 50/100 m), the documented custom dropout example and a delayed-bus case. All 14 pairs are retained, including failures. Logs and full inputs are under `evidence/phase2`.

| Outcome | Cases |
|---|---:|
| Total paired runs | 14 |
| Arbitrated collision | 3 |
| Baseline collision | 8 |
| Both collide | 3 |
| Neither collides | 6 |
| Baseline only collides | 5 |
| Arbitrated only collides | 0 |

Presets A/B/C/F: neither controller collided in these four runs. A arbitrated minimum gap 10.27 m, baseline 47.12 m; this is not proof baseline A is safer because it permits a lateral maneuver that the arbitration policy denies and the model does not fully simulate rear traffic. F arbitrated completes a controlled stop, while the baseline retains a stale navigation proposal. The custom dropout example yields 9.66 m minimum clearance for arbitration and 0 m/collision for baseline. The 90 km/h / 50 m cases collide for both grip values. The delayed-bus case also collides in both. Do not present the 14 cases as a population collision rate, statistical significance, or a guarantee that arbitration prevents all collisions.

## Timing and metric interpretation

- All physical safety outcomes computed at 1 ms from the simplified truth model; trace recorded at 10 ms. `distance_m`, `ttc_s`, `margin_m` are instantaneous in-path measurements. `min_distance_m`, `min_ttc_s`, and `min_margin_m` are cumulative. No in-path observations or no finite closing TTC is null. `stopping_time_s` is measured from uninterrupted stop request to the stop threshold, not from the beginning of the scenario; null if no completed safe stop. A collision does not count as a safe stop. Peak temperature includes the initial value and thermal injection. Margin target and gap target are distinct quantities.

## Scenario A lane-conditioned clearance

Seed 42's baseline remained at 90 km/h while moving toward the left lane. At 1.940 s its recorded lateral coordinate was −1.894 m and clearance was 47.275 m. At 1.950 s its lateral coordinate reached −1.904 m, outside the plant's 1.9 m in-path threshold. The center-lane obstacle was still in the trace with a signed gap of 47.025 m, but the in-path clearance and margin were null. The 1 ms engine recorded a smaller in-path minimum of **47.125 m** before the lane exit. Its minimum margin of **−40.112 m** reflects the stopping-distance estimate while still approaching at 90 km/h. Arbitration stayed in the center lane and stopped at **10.267 m** clearance, with a distinct minimum margin of **5.337 m**. Neither controller collided in this case and both breached the 15 m margin target. Use the clearance metric together with speed, exposure, margin and contact outcome. [Recorded samples and summaries](../evidence/stage6/scenario-a-metric-analysis.json)

## Configurable traffic course

`TRAFFIC` is a separate experiment and does not add cases to the 14-case reference evaluator. The seed determines initial gaps and speeds. Traffic density controls spacing, count is independent, and traffic is distributed across the selected lane centers. Both controllers share absolute actor positions at insertion. Optional stationary obstruction and vulnerable road users enter at explicit times and optional course clearance removes those actors. Pedestrians and cyclists use specified longitudinal speeds. The same existing perception, lane filtering, metrics, and ego-contact rules apply. This mode does not model actor-to-actor contact, behavior planning for background drivers, or swept vehicle body geometry.

## Stage 7 driving model

The original suite is reproducible with `python -m scripts.evaluate --driving-model reference-v1 --output output/reference-v1`. The default evaluator now repeats the complete grid with `footprints-v2` and records that model in every configuration. The Scenario A interpretation above applies to the **reference-v1** trace. Reproduction matched the Stage 6 paired CSV byte for byte and its JSON after excluding only host timing. [Reference verification](../evidence/stage7/reference-comparison.txt)

`footprints-v2` uses axis-aligned longitudinal and lateral rectangles for the ego vehicle and each actor. Contact requires overlap on both axes during the same integration step. Pedestrians in B travel laterally, and time-aligned telemetry drives their rendered centers. The model does not yet sweep rotated bodies, handle contact dynamics, or simulate collisions between two background actors. In-path distance uses physical overlap across the lane and clips a forward contact gap at zero. Raw position and actor-center coordinates are available in the trace. Perception estimates and their age are recorded separately.

The navigation planner computes a new following speed each cycle, checks current and projected target-lane clearance, and requests a return after an overtake once spacing permits. SAF still independently arbitrates lateral clearance, reaction and stopping limits. Its moving-vehicle envelope accounts for lead stopping travel under the same grip assumption for confident vehicle tracks. Stationary actors, vulnerable road users and uncertain detections retain the stationary-target estimate. Recorded safety-margin metrics keep the stationary-target formula across versions. A moving vehicle can therefore be safe within the modeled following envelope while the recorded stationary-target margin breaches 15 m.
- Measured observed perception-to-command p99 in normal presets: 9 simulated ms. Delayed-bus case: observed reaction p99 24 ms, bus delivery p99 100 ms (over budget), 464 TTL drops, both collide. Low observed reaction p99 can coexist with missing messages, long outages and failure; inspect sample counts and drops. The 50 ms budget is not a guaranteed worst-case response bound. No equivalent Tier-0 reaction metric for baseline (null). Compute wall time is measured separately on this host.
- Original safety buffer target 15 m is not always attained. A 3.8 m/s² command is subject to grip and jerk. Neither initial scenario geometry nor physics parameters are claimed vehicle-validated. Collision is a simplified in-lane gap-crossing event, not rear/side crash simulation. Camera, lidar, radar and rainfall are calibrated abstractions. The original blueprint document is unavailable, so full formal compliance cannot be certified. See `docs/physics.md` for prior-model assumptions.
