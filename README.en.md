<div align="center">

# Quadruped Locomotion Research

**Hierarchical Reinforcement Learning · Unitree Go2 · Sim-to-Sim**

Design and Implementation of a Quadruped Robot Locomotion Control System Based on Hierarchical Reinforcement Learning

When does hierarchical control help, what explains its gains, and where does it fail?

[中文](README.md) · [Documentation](docs/README.md) · [Protocol](docs/EXPERIMENT_DESIGN.md) · [Results](docs/RESULTS.md) · [Thesis outline](docs/THESIS_OUTLINE.md)

</div>

---

## 🎯 Research

Undergraduate thesis research; simulation only. Not a published thesis or real-robot deployment.

The project began with Go2W wheeled-quadruped navigation and moved to Go2 joint-level locomotion to study task decomposition, action abstraction and policy reuse through controlled experiments. Hierarchy is a hypothesis to test, not a conclusion to defend.

| Question | Method |
| --- | --- |
| Does hierarchy improve training reliability? | Single-policy versus hierarchical PPO, multiple training seeds, frozen evaluation |
| What explains the gains? | Trained S1, direct rule-based Oracle, zero-command control |
| Does capability transfer? | Isaac Lab → MuJoCo, task geometry and tolerance sweeps |
| Where does capability fail? | Pushes, payload, friction, terrain and failure attribution |

[Research journey (Chinese)](docs/RESEARCH_JOURNEY.md) · [Previous detailed presentation](https://github.com/Anhao1314/go2w-locomotion/blob/73ac99208d808cd5c142175cb7c05b5130bbefbe/README.en.md)

## 🧠 Architecture

```text
Task: forward 2 m → turn 90° → forward 2 m → stop and hold
                         │
                 S2 · rule-based stages
                         │
                 S1 · PPO commands (53 → 2)
                         │
                 S0 · frozen PPO locomotion (48 → 12)
                         │
                 Go2 · simulation and proprioception
```

S2 determines stages and closed-loop commands; S1 produces linear and yaw velocities; S0 produces 12 joint actions. The single-policy comparator receives the same 53-dimensional task observation and directly outputs 12 joint actions. Hierarchy also changes action abstraction, pretrained priors and the actuator interface, so gains cannot be attributed solely to network depth.

| Component | Implementation |
| --- | --- |
| Training | Isaac Lab 2.7.0 / Isaac Sim 5.1 / RSL-RL PPO |
| Transfer | MuJoCo 3.11 / ONNX |
| Main experiment | Five training seeds per arm, 20 frozen evaluation seeds per policy, 1,500 sequence iterations maximum |
| Data | Online rollouts; 240 trajectories are a planned dataset, not a verified public release |

[Implementation](locomotion/README.md) · [Protocol](docs/EXPERIMENT_DESIGN.md) · [Dataset specification](docs/DATASET.md)

## 🔬 Results & evidence

| Experiment | Recorded result | Evidence |
| --- | --- | --- |
| L3 training | Hierarchical 5/5; single-policy 1/5 successful training seeds | [Summary](docs/RESULTS.md) |
| MuJoCo sequence | Selected hierarchical checkpoint 20/20; selected single-policy 0/20 | [Hierarchical](reports/evidence/s4-sim2sim-2026-11-13/sequence_layered.json) · [Single](reports/evidence/s4-sim2sim-2026-11-13/sequence_single.json) |
| Oracle ablation | Trained 474 steps; Oracle 501; both 20/20; Zero 0/20 | [Oracle](reports/evidence/s4-attribution-2026-11-16/sequence_oracle.json) · [Zero](reports/evidence/s4-attribution-2026-11-16/sequence_zero.json) |
| Geometry transfer | Hierarchical 80/80; single 0/80 (four geometries, three unseen) | [Evaluation](reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| Velocity tracking | RMSE 0.0773 ± 0.0285 m/s | [Evaluation](reports/evidence/s4-sim2sim-2026-11-13/velocity_s0.json) |
| Disturbance | 100 N × 0.5 s lateral push: 0/20 fall-free | [Evaluation](reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| ROS 2 | Independent simulated DDS round-trip probe passed | [Receipt](reports/evidence/ros2-r1-2026-11-13/probe_receipt.json) |

**Finding:** Direct rule-based commands to frozen S0 achieve the same observed success rate in this task; trained S1 completes it in about 5.4% fewer steps. This does not establish that high-level learning is unnecessary elsewhere or isolate the individual effects of rules and action abstraction.

**Statistics and cost:** The five-seed summary still needs a complete original-run index. Independent-arm Fisher two-sided p≈0.048; paired exact McNemar p=0.125 if matching seeds define the pairs. Sequence-training budgets exclude S0 pretraining. Evaluation episodes are not independent training seeds.

**Transfer limits:** Isaac stop-hold is effectively about 0.5 s versus nominal 1 s in MuJoCo. Task semantics are not fully identical. Payload increases degrade stability; complex terrain and hardware deployment remain unverified. See [thesis evidence review](docs/THESIS_EVIDENCE_REVIEW.md) and [Sim-to-Sim notes](locomotion/sim2sim/README.md).

[Successful replay](media/training/robot_motion_l3_layered.mp4) · [Failure replay](media/training/robot_motion_l3_single_fail.mp4) · [Media index](media/README.md) · [Raw evidence](reports/evidence/INDEX.md)

## ⚙️ Repository

| Area | Responsibility |
| --- | --- |
| [locomotion/](locomotion/README.md) | Current Go2 joint-level control, Isaac, sequence task, evaluation, Sim-to-Sim |
| [mora/](mora/README.md) | Shared training runtime, TaskAdapter, memory, observability |
| [rl/](rl/README.md) · [cpp/](cpp/README.md) | Frozen Phase-1 Go2W navigation and C++ control research |
| [ros2/](ros2/go2_bridge/README.md) | Simulated DDS bridge |
| [vla/](vla/README.md) | Separate vision-language-action research, not Go2 thesis results |
| [scripts/](scripts/README.md) · [analysis/](analysis/README.md) | Training, evaluation, evidence and metrics |
| [data/](data/README.md) · [reports/](reports/README.md) · [media/](media/README.md) | Trajectories, reports and evidence |
| [models/](models/README.md) · [tests/](tests/README.md) | Model assets and engineering checks |
| [docs/](docs/README.md) | Research, protocols, thesis and historical records |

## 🚀 Reproduction

Check Python and Isaac environment requirements in the [locomotion guide](locomotion/README.md). From the repository root:

```bash
python -m pip install -r requirements-dev.txt
python scripts/eval_protocol.py --verify
python -m unittest discover -s tests -p 'test_*.py'
```

Training requires a separate Isaac Lab / Isaac Sim environment (historical Windows .venv311) and an appropriate S0 checkpoint. See the [script index](scripts/README.md). Public evidence, model assets and a specific ROS 2 ONNX fixture do not constitute a full checkpoint or training-log release. CI does not run full Isaac training.

## 🧭 Research discipline

Verify measurements before optimizing policies. Establish controls before attributing gains. Preserve negative results. Next priorities: complete the five-seed evidence index, align stage semantics, evaluate disturbance and terrain robustness, and finish the trajectory dataset.

---

<div align="center">

**Learn · Act · Verify**

[MIT License](LICENSE) · [Third-party notices](docs/THIRD_PARTY_NOTICES.md) · [Agent guidelines](AGENTS.md) · [CI](https://github.com/Anhao1314/go2w-locomotion/actions)

</div>
