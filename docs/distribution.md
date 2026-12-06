# Licensing, Protected Assets & Evaluation Integrity

---

## 1. Repository Scope & Dual Licensing Model

This repository distributes the open-source **`embodiverse-client` Python SDK**, runnable policy examples (`examples/`), documentation (`docs/`), and quickstart skills (`skills/`). Released simulation task packages (`embodiverse-core.tar.gz` and `tasks/<TaskID>.tar.gz`) distribute per-task execution logic and 3D simulation assets separately.

- **Client SDK, Examples & Documentation**: Governed by [`LICENSE`](../LICENSE) in the repository root for academic research, benchmarking, and evaluation with EmbodiVerse.
- **Task Packages, Simulation Runtime & 3D Assets**: Governed by the public `DATA_LICENSE.txt` (EmbodiVerse Task Package Terms of Use) included in `embodiverse-core.tar.gz`, together with per-task third-party attributions (`THIRD_PARTY_NOTICES/`) and NVIDIA Isaac Sim / Newton runtime terms. Non-commercial academic research, education, benchmarking, and model evaluation are permitted; extracting, decrypting, reverse-engineering, redistributing, re-hosting, or commercial use of protected 3D assets or task packages without permission is prohibited.

---

## 2. Asset Isolation Boundaries

Simulation USD scenes and step-level task verifiers are packaged separately and mounted on demand inside an isolated `0700` temporary workspace owned by the local service account. The public `LocalClient` interface exposes only task instructions, anonymous control channel bounds, sensor telemetry, rendered camera PNGs, and permitted public robot URDF/mesh files—never raw USD scene exports or private verifier tolerances. Temporary workspaces are wiped automatically when `ev_client.py stop` (or a task switch) runs. Because GPU physics and RTX rendering require in-memory asset loading on the host machine, technical isolation complements—rather than replaces—the applicable license agreements.

---

## 3. Official Evaluation Integrity & Anti-Gaming Rules

Protocol Version: `ev-eval-application-v1`

1. **Accurate System Declaration**: Submissions to the official Leaderboard must accurately declare the base model, agent harness or policy architecture, and fixed version evaluated across the benchmark run.
2. **Public Interface Only (Anti-Gaming)**: Policies and agents must rely strictly on public task instructions, declared proprioceptive sensors, public camera streams, and nominal robot URDF/mesh files where permitted. Hardcoding per-task trajectories, manual human teleoperation, or inspecting private simulation states or evaluator tolerances is prohibited.
3. **Authoritative Environment & No Episode Reset**: Official environments govern initial states, simulated time limits, control step budgets, and step-level success verification. Disconnections or restarts do not grant episode resets or extra step budgets.
4. **Reproducibility Attribution**: Committee-reproduced container/checkpoint runs and remotely connected model/policy runs are distinctly attributed on the official Leaderboard. Interrupted or incomplete episodes are excluded from official scoring.

[Tasks, Leaderboard & Evaluation](tasks.md) · [Back to README](../README.md)
