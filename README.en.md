<div align="center">

# Quadruped Locomotion Research

### Verifiable Hierarchical Embodied Navigation: Contract-Gated Planning, Arbitration, Recovery and Evidence

**Contract-Gated Verifiable Hierarchical Embodied Architecture (working name: VHA)**

*Design and Implementation of a Quadruped Robot Locomotion Control System Based on Hierarchical Reinforcement Learning* (undergraduate thesis)

> Studying **when hierarchy helps, where its gains come from, and when it fails** — with verifiable inter-layer contracts as a first-class architectural layer. Hierarchy is a hypothesis to test, not a conclusion to defend.

`Undergraduate thesis` · `Simulation only` · `No published paper / no hardware deployment` · `Preprint in preparation` · `MIT License`

[简体中文](README.md) · [Current status](docs/CURRENT_STATUS.md) · [Docs index](docs/README.md) · [Architecture V3](docs/ARCHITECTURE_V3.md) · [ADR-004](docs/decisions/ADR-004-contract-gated-verifiable-hierarchy.md) · [Statistical audit](docs/STATISTICAL_AUDIT_2026-12.md) · [Protocol](docs/EXPERIMENT_DESIGN.md) · [Results](docs/RESULTS.md) · [Thesis outline](docs/THESIS_OUTLINE.md)

</div>

---

## 30-second summary

- **One architectural claim**: reliability in hierarchical embodied systems should come not only from training stronger policies, but from **explicit inter-layer contracts and verifiable gates**. Learned components (rules / PPO / future LLM·VLA) only **propose** within a contract; deterministic gates decide, clamp, fall back, escalate and leave a trace.
- **One honest attribution result**: on the fixed four-stage sequence task, a rule-based Oracle directly driving frozen S0 also reaches **20/20**, the same as trained S1; S1 only saves **5.4%** of steps (474 vs 501, a constant 27-step difference). On this task class, interface and action abstraction cannot be separated from the contribution of high-level learning.
- **One audit of our own evaluation**: under the current deterministic sequence evaluation protocol, the 20 frozen evaluation episodes are effectively rigid re-replays of one local trajectory, **n_eff ≈ 1** in behavior space. Independent-group Fisher $p \approx 0.0476$ (n=5, borderline); paired McNemar $p = 0.125$. **Evaluation episodes are not independent training seeds** — read the [statistical audit](docs/STATISTICAL_AUDIT_2026-12.md) before citing numbers.
- **One reproducible sim-to-sim and evidence chain**: policies trained in Isaac Lab transfer to MuJoCo 3.11 via ONNX with zero policy changes; key claims trace to raw JSON under `reports/evidence/`; the protocol was frozen on 2026-10-22 ([EXPERIMENT_DESIGN](docs/EXPERIMENT_DESIGN.md)); a simulated ROS 2 DDS probe passes.

> **Maturity in one line**: the S2/S1/S0 stack, attribution ablation, sim-to-sim and evidence bundles are on `main`. The architecture mainline is now [ARCHITECTURE_V3](docs/ARCHITECTURE_V3.md) + [ADR-004](docs/decisions/ADR-004-contract-gated-verifiable-hierarchy.md). L1 arbitration has an in-repo [`vha_core`](vha_core/README.md) Python reference (23 unit tests, not wired to a simulator), and [`scripts/go2w_paired_stats.py`](scripts/go2w_paired_stats.py) is merged and checked by CI. Self-evolution P0 ([`vha-registry` + `vha-evolve`](docs/EVOLUTION_P0.md): E0 memory, E1 strategy, Evolution Gate and rollback) is merged and passes a synthetic reference-fixture loop (**not robot evidence**; not yet wired to MuJoCo/Isaac). The L3/L4 `vhln-core` prototype and `legged-eval-rigor` remain standalone prototypes, not yet merged.

---

## Research vision

The project started on Go2W wheeled-quadruped navigation and moved to Unitree Go2 joint-level locomotion to study task decomposition, action abstraction and policy reuse through controlled experiments. After the Phase-2 attribution study, the mainline converged on an architecture question:

> **How can a hierarchical embodied system be verifiable, intervenable, recoverable and attributable at every abstraction boundary?**

[ARCHITECTURE_V2](docs/ARCHITECTURE_V2.md) (2026-10-23) framed the gap: v0.1 had **data contracts** (`Goal` / `Action`) but no **constraint contracts**. [ARCHITECTURE_V3](docs/ARCHITECTURE_V3.md) (2026-12-23, accepted in ADR-004) generalizes this into one meta-pattern across L4 intent → L3 mission grounding gate → L2 behavior/skills → L1 action arbitration gate → L0 locomotion base, with **Recovery** and **Evidence** as first-class planes:

$$
\text{Proposal}_{\ell}\ \rightarrow\ \text{Contract}_{\ell}\ \rightarrow\ \text{Gate}_{\ell}\ \rightarrow\ \text{Verdict}_{\ell}\ \rightarrow\ \{\text{Forward}\mid\text{Repair}\mid\text{Clamp}\mid\text{Recover-upward}\}\ \rightarrow\ \text{Evidence}_{\ell}
$$

Scope boundary: hierarchical control, shielding, CBF/MPC barriers, runtime monitoring and recovery are **not novel claims**. The defensible contribution candidates are the **combination and controlled evidence**:

1. unified contracts and verdict vocabulary from symbolic task gates (L3) to physical action gates (L1), with explicit **cross-layer escalation**;
2. gate layers **decoupled from learning** — deterministic, unit-testable, portable, offline-reproducible;
3. **evidence protocol first**: training seeds as the independent unit, explicit nested-pseudoreplication checks, and preserved negative results.

---

## Architecture at a glance

Status against `main` on 2026-12-23:

| Layer / plane | Contract / vocabulary | Status | Entry |
| --- | --- | --- | --- |
| **L4 intent / planning** | Mission proposal; LLM only proposes | 🧪 Prototype in local `vhln-core` (not merged) | [ARCHITECTURE_V3](docs/ARCHITECTURE_V3.md) |
| **L3 mission gate** | Mission IR → `accept / repaired / reject` + violation and repair codes | 🧪 Independent prototype (local `vhln-core`, not merged / not released) | [ARCHITECTURE_V3 §4](docs/ARCHITECTURE_V3.md) |
| **L2 behavior / skills** | `Goal`, stage state, closed-loop `(vx, wz)` commands | ✅ Implemented: S2 stage machine + S1 PPO (53→2), with 5-seed and Oracle evidence | [`locomotion/`](locomotion/README.md) · [`mora/`](mora/README.md) |
| **L1 action arbitration (VAL)** | `ActionProposal` → `ALLOW / CLAMP / FALLBACK / HALT` + triggers/margins | 🧩 In-repo Python reference [`vha_core`](vha_core/README.md) (23 tests); model JSON + C++ kinematics skeleton. RNID, C++ state machine, pybind and closed-loop A/B/C **not done** | [ARCHITECTURE_V3](docs/ARCHITECTURE_V3.md) · [ARCHITECTURE_V2](docs/ARCHITECTURE_V2.md) |
| **L0 locomotion base** | 12 joint actions, PD, ONNX; sim-to-sim | ✅ Implemented: frozen S0, MuJoCo/ONNX transfer, velocity/payload/friction axes | [`locomotion/sim2sim/`](locomotion/sim2sim/README.md) |
| **Recovery plane** | Escalation table: clamp → phase rollback → replan → safe stop | 🧩 Design defined in V3 §6; **not implemented / no experiments** | [ARCHITECTURE_V3 §6](docs/ARCHITECTURE_V3.md) |
| **Evidence plane** | Three analysis units, paired exact tests, trace JSONL | 🟡 Statistical audit + [`go2w_paired_stats.py`](scripts/go2w_paired_stats.py) merged and in CI; [`vha_core`](vha_core/README.md) Trace JSONL; `legged-eval-rigor` standalone | [STATISTICAL_AUDIT](docs/STATISTICAL_AUDIT_2026-12.md) · [RESULTS](docs/RESULTS.md) |

Current running control stack on `main`:

```text
Task: forward 2 m → turn 90° → forward 2 m → stop and hold
                     │
             S2 · rule-based stage machine
                     │
             S1 · PPO command policy (53 → 2: vx, wz)
                     │
             S0 · frozen PPO locomotion policy (48 → 12 joint actions)
                     │
             Go2 · Isaac Lab / MuJoCo simulation and proprioception
```

The single-policy comparator receives the same 53-dimensional task observation and directly outputs 12 joint actions. Hierarchy also changes action abstraction, pretrained priors and the actuator interface, so gains cannot be attributed solely to network depth.

---

## Research questions

**Answered by Phase-2 experiments (with evidence):**

| Question | Method | Recorded conclusion |
| --- | --- | --- |
| Does hierarchy improve training reliability? | Single vs hierarchical PPO, 5 training seeds, frozen evaluation | Hierarchical **5/5**, single **1/5** training seeds; independent-group Fisher $p \approx 0.0476$ (n=5, borderline, sensitive to one seed; $p=0.167$ if single reaches 2/5). Five-seed index template merged; raw `evaluation.json` still pending |
| Where do gains come from? | Trained S1 / direct-rule Oracle / zero-command arms | Oracle and S1 both 20/20; S1 uses ~5.4% fewer steps; Zero 0/20 |
| Does capability transfer? | Isaac Lab → MuJoCo, geometry and tolerance sweeps | Selected checkpoint transfers with zero policy changes; stop-hold semantics differ |
| When does capability fail? | Push, payload, friction, geometry and failure attribution | 100 N × 0.5 s lateral push **0/20 fall-free**; payload degrades stability; complex terrain and hardware not done |

**Open architecture-stage questions (hypotheses, not findings):**

- **RQ-A (L3/L4 value)**: how success, efficiency, proposal-validity and over-rejection change with task complexity (fixed sequence → ordered goals → dynamic replanning → semantic constraints).
- **RQ-B (L1 VAL trade-off)**: does arbitration reduce unsafe dispatch without unacceptable success loss (V2 targets: unsafe states ↓≥50%, success loss ≤5%, otherwise report the Pareto curve)? What are the costs of fixed vs adaptive thresholds and C++ arbitration at 2048 envs / 50 Hz (target <1 ms/step, **not benchmarked**)?
- **RQ-C (cross-layer recovery and evaluation validity)**: how L1 `FALLBACK/HALT` events escalate to L2/L3 rollback or replanning; whether conclusions survive after fixing evaluation units and random sources.

---

## Results & evidence

| Experiment | Recorded result | Evidence |
| --- | --- | --- |
| L3 training A/B | Hierarchical 5/5; single 1/5 training seeds (Fisher $p \approx 0.0476$, n=5 sensitive) | [RESULTS](docs/RESULTS.md) · [Statistical audit](docs/STATISTICAL_AUDIT_2026-12.md) |
| MuJoCo sequence | Selected hierarchical 20/20; selected single 0/20 (474 vs 52 steps, constant; **n_eff ≈ 1**) | [Hierarchical](reports/evidence/s4-sim2sim-2026-11-13/sequence_layered.json) · [Single](reports/evidence/s4-sim2sim-2026-11-13/sequence_single.json) |
| Oracle ablation | Trained 474 steps; Oracle 501; both 20/20; Zero 0/20 | [Oracle](reports/evidence/s4-attribution-2026-11-16/sequence_oracle.json) · [Zero](reports/evidence/s4-attribution-2026-11-16/sequence_zero.json) |
| Geometry generalization (MuJoCo) | Hierarchical 80/80; single 0/80 (4 geometries, 3 unseen) | [Evaluation](reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| Geometry generalization (Isaac) | Hierarchical 80/80; single 40/80 (only −90° right-turn geometries fail) — parallel, not interchangeable with MuJoCo | [Isaac report](reports/training/generalization.json) |
| Velocity tracking | RMSE 0.0773 ± 0.0285 m/s (20 seeds) | [Evaluation](reports/evidence/s4-sim2sim-2026-11-13/velocity_s0.json) |
| Disturbance | 100 N × 0.5 s lateral push: 0/20 fall-free; C0 script baseline also 0/20 | [Evaluation](reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| ROS 2 | Simulated DDS round-trip probe passed (not hardware) | [Receipt](reports/evidence/ros2-r1-2026-11-13/probe_receipt.json) |
| VLA (separate line) | SmolVLA/LIBERO exploration: 50/100 = 0.50 authoritative; negative results preserved; **not Go2 thesis results** | [VLA README](vla/README.md) · [RESULTS §2](docs/RESULTS.md) |

**Statistical caveats (read before citing):**

- The independent unit for method-level claims is the **training seed** (5 per arm), not the 20 evaluation episodes.
- Under the current sequence protocol, seeds only change the initial global pose; body-frame observations/actions make $E=0..19$ deterministic rigid re-replays ($n_{\text{eff}} \approx 1$). The 20/20 vs 0/20 numbers are mechanism/reproducibility evidence, not 20 iid samples.
- Generalization numbers from MuJoCo and Isaac use different backends, checkpoints and geometry sets; keep them side by side, do not merge.
- Five-seed raw `evaluation.json` / checkpoint hashes are still being collected on the Windows machine; see [`reports/evidence/training-seeds-2026-12-22/`](reports/evidence/training-seeds-2026-12-22/).

**Attribution finding**: direct rule-based commands to frozen S0 already achieve the same observed success rate; trained S1 only saves ~5.4% steps. This neither proves high-level learning is useless elsewhere nor isolates rules vs action abstraction vs pretraining priors.

---

## Quick start & reproduction

Lightweight tests and MuJoCo/sim-to-sim setup (see [`requirements.txt`](requirements.txt); tested on Python 3.10 / 3.12 with `mujoco==3.11.0`, `onnxruntime`, `stable-baselines3`, `torch`):

```bash
python -m pip install -r requirements-dev.txt
python scripts/eval_protocol.py --verify
python -m unittest discover -s tests -p 'test_*.py'

# L1 reference implementation (standard library only; 23 tests)
python -m unittest discover -s vha_core/tests -t .

# Paired statistics / evidence-unit audit (standard library only)
python scripts/go2w_paired_stats.py --selftest

# Self-evolution P0: vha-registry + vha-evolve (18 Rust tests)
cargo test --manifest-path rust/Cargo.toml --workspace
```

- **Sim-to-sim / ONNX**: see [`locomotion/sim2sim/README.md`](locomotion/sim2sim/README.md); ROS 2 DDS bridge: [`ros2/go2_bridge/README.md`](ros2/go2_bridge/README.md).
- **Isaac Lab training**: requires a separate Isaac Lab 2.7.0 / Isaac Sim 5.1 / RSL-RL environment and a valid S0 checkpoint; see [`scripts/README.md`](scripts/README.md) and [WINDOWS_TRAINING.md](docs/WINDOWS_TRAINING.md).
- **C++ numerical artifacts (Phase-1)**: `cpp/` provides FK/IK, centroidal dynamics, SRBD MPC and a safety state machine; not integrated with the Go2W loop. See [`cpp/README.md`](cpp/README.md).

## Repository layout

| Area | Responsibility |
| --- | --- |
| [`locomotion/`](locomotion/README.md) | Go2 mainline: `isaac/` training, `sequence/` task, `sim2sim/`, `eval/`, `baselines/`, `guardrail/` |
| [`mora/`](mora/README.md) | Cross-stage training runtime: planner / policy / progress / memory / adapters |
| [`vha_core/`](vha_core/README.md) | Architecture mainline **L1 reference**: contract-gated arbiter `ALLOW/CLAMP/FALLBACK/HALT`, Trace JSONL, 23 tests |
| [`rust/`](rust/README.md) | **Self-evolution P0 control plane**: `vha-registry` (content-addressed artifacts, approval, rollback) + `vha-evolve` (E0/E1 failure mining, proposals, Evolution Gate); see [EVOLUTION_P0](docs/EVOLUTION_P0.md) |
| [`scripts/`](scripts/README.md) | Training, evaluation, evidence and [`go2w_paired_stats.py`](scripts/go2w_paired_stats.py) |
| [`cpp/`](cpp/README.md) · [`rl/`](rl/README.md) · [`ros2/`](ros2/go2_bridge/README.md) | Phase-1 Go2W C++/RL stack and simulated ROS 2 bridge |
| [`vla/`](vla/README.md) | Separate vision-language-action exploration (not Go2 thesis results) |
| [`data/`](data/README.md) · [`reports/`](reports/README.md) · [`media/`](media/README.md) · [`models/`](models/README.md) | Data, reports/evidence, media, model assets |
| [`docs/`](docs/README.md) | Research, protocol, thesis, architecture decisions (`decisions/`), journals, notes |

## Documentation

Start with [CURRENT_STATUS](docs/CURRENT_STATUS.md), [RESULTS](docs/RESULTS.md), [STATISTICAL_AUDIT](docs/STATISTICAL_AUDIT_2026-12.md), and [THESIS_OUTLINE](docs/THESIS_OUTLINE.md). The full index is [docs/README.md](docs/README.md).

## Research discipline & license

Verify measurements before optimizing policies; establish controls before attributing gains; preserve negative results; evaluation episodes are not independent training seeds; label unavailable data and checkpoints explicitly. Next priorities: collect the five-seed raw evidence, fix the sequence random source, align cross-engine stage semantics, wire `vha_core` into MuJoCo/Isaac, and finish the trajectory dataset.

[MIT License](LICENSE) · [Third-party notices](docs/THIRD_PARTY_NOTICES.md) · [Agent guidelines](AGENTS.md) · [CI](https://github.com/Anhao1314/go2w-locomotion/actions)

---

<div align="center">

**Learn · Act · Verify**

[Docs](docs/README.md) · [Results](docs/RESULTS.md) · [Architecture V3](docs/ARCHITECTURE_V3.md) · [Statistical audit](docs/STATISTICAL_AUDIT_2026-12.md) · [Evidence index](reports/evidence/INDEX.md) · [MIT](LICENSE)

</div>