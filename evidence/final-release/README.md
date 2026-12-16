# Final release verification · 15 December 2026

The release verification passed all nine gates. It ran 94 Python tests, 21 frontend tests, 24 scenario checks, the generated API contract check, TypeScript checking, the Three.js build, HTTP/SSE checks, the 14 paired evaluation cases, and Playwright in Chrome. The browser verified the Results button at 1280 px and mobile keyboard navigation at 390 px. [Gate status](status.json) · [Browser log](browser.txt)

All six presets were repeated with paired controllers at seed 42. CUSTOM used the 35 m stationary obstacle injected at 1 s. Default TRAFFIC recorded 27.79 m minimum clearance and a −23.77 m stationary-target stopping margin under arbitration, with no collision. The 15 m target applies to stopping margin. [Six live comparisons](live-pairs.json) · [TRAFFIC overview](overview-TRAFFIC.png) · [1280 px Results control](results-button-1280.png) · [Mobile navigation](mobile-results-navigation.png)

The 14-case `footprints-v2` release evaluation contained 3 arbitrated and 9 baseline collisions. Its CSV matches the Stage 7 release evaluation byte for byte. The historical `reference-v1` evaluation is included separately. [Evaluation CSV](paired_evaluation.csv) · [Counts](evaluation_counts.json) · [Reference results](../stage7/reference-paired-evaluation.csv)

The release build was extracted to a clean Windows directory with spaces in its path. `setup_lab.cmd` created a new Python environment and `run_lab.cmd` served the prebuilt UI on a separate loopback port with a fresh database. Chrome exercised all six presets, nine injected fault types, four cameras, results and the native WebGL and Canvas fallbacks. [Clean-extraction Chrome log](unpacked-chrome.txt)
