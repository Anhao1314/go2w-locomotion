<div align="center">

# Hierarchical Reinforcement Learning for Quadruped Locomotion

**Design and Implementation of a Quadruped Robot Locomotion Control System Based on Hierarchical Reinforcement Learning**

Undergraduate thesis research · Unitree Go2 · Simulation only

[中文主页](README.md) · [Research protocol](docs/EXPERIMENT_DESIGN.md) · [Results](docs/RESULTS.md) · [Evidence index](reports/evidence/INDEX.md)

</div>

> **Status:** thesis proposal stage, with preliminary simulation experiments. This repository is not a published thesis or evidence of real-robot deployment.

## Research overview

We investigate whether hierarchical control improves training reliability in multi-stage quadruped locomotion, which components explain the observed improvement, and how well a trained policy transfers between simulators.

| 5/5 | 1/5 | 20/20 |
| :---: | :---: | :---: |
| Successful hierarchical training seeds | Successful single-policy training seeds | Hierarchical MuJoCo evaluation episodes |

These are results for a specific flat-ground task, not universal success probabilities. The last column counts evaluation episodes for a selected checkpoint, not independent training runs.

[Successful sequence replay](media/training/robot_motion_l3_layered.mp4) · [Single-policy failure example](media/training/robot_motion_l3_single_fail.mp4)

## Research journey and philosophy

The project began as a MoRA-inspired embodied training experiment on Go2W, investigating how task intent, learned decisions and physical control could be separated and reused. Early single-policy navigation failures motivated a hierarchical interface. Successful demonstrations then exposed a harder question: which component actually contributed to the outcome?

The project moved to Go2 joint-level locomotion, froze evaluation rules, compared single and hierarchical policies across training seeds, and used the Oracle ablation to test whether learned high-level decisions were necessary. The subsequent transfer and disturbance experiments investigate where the observed capability stops generalizing.

The guiding principle is not to defend hierarchy at all costs, but to test when decomposition is useful, what needs to be learned, what can be reused, and how failures can be measured. The long-term goal of goal persistence, memory and progress-aware execution remains a research direction, not an achieved capability.

[Full research journey (Chinese)](docs/RESEARCH_JOURNEY.md)

## Method

```mermaid
flowchart TD
    T["Task goal"] --> R["S2: rule-based stage controller"]
    R --> H["S1: PPO command policy, 53 → 2"]
    H --> L["S0: frozen PPO locomotion policy, 48 → 12"]
    L --> E["Unitree Go2 simulation"]
    E --> O["Proprioceptive feedback"]
    O --> R
    O --> H
    O --> L
```

The sequence task is forward 2 m, turn 90 degrees in place, forward 2 m, then stop and hold. The single-policy comparator receives the same task-level observation (53 dimensions) and directly produces 12 joint actions. The hierarchical policy produces two velocity commands executed by a pretrained frozen S0. Both conditions receive rule-generated task information. The comparison therefore changes action abstraction and access to a learned motion prior, not simply the number of neural network layers.

Training uses online simulation rollouts rather than a fixed labeled dataset: Isaac Lab 2.7.0, Isaac Sim 5.1, RSL-RL PPO, 2,048 parallel environments, a sequence-stage cap of 1,500 iterations, and a fixed early-stop procedure (two consecutive evaluations at or above 95%, every 50 iterations). The separate [trajectory dataset specification](docs/DATASET.md) defines a planned 240-episode export; complete collection and validation have not been confirmed.

## Results

| Training seed | Single-policy success | Hierarchical success | Single-policy convergence | Hierarchical stop |
| :---: | :---: | :---: | :---: | :---: |
| 0 | 0% | 100% | Not within 1,500 | 100 |
| 1 | 0% | 100% | Not within 1,500 | 100 |
| 2 | 100% | 100% | 450 | 100 |
| 3 | 0% | 100% | Not within 1,500 | 100 |
| 4 | 0% | 100% | Not within 1,500 | 100 |

![Archived training comparison](media/training/sweep_ab_comparison.png)

The seed-level two-sided Fisher exact test is approximately p = 0.048 under an independent-groups interpretation. Under a paired-seed interpretation, exact two-sided McNemar p = 0.125. With only five seeds per group, this is preliminary evidence, not robust universal statistical significance. The hierarchical sequence-stage iteration count excludes S0 pretraining; report incremental and from-scratch costs separately.

### Attribution and transfer

| Condition | Sequence success | Mean steps |
| --- | :---: | :---: |
| Trained S1 → S0 | 20/20 | 474 |
| Oracle rule commands → S0 | 20/20 | 501 |
| Zero commands → S0 | 0/20 | — |

The rule-only command generator is sufficient to reproduce the observed success rate with the frozen S0. Learned S1 reduces completion steps by approximately 5.4% relative to Oracle in this test. The separate contributions of action abstraction and rule prior are not independently quantified.

![Cross-engine evaluation](media/training/s4_sim2sim_results.png)

In MuJoCo, the selected hierarchical checkpoint completes 20/20 sequence episodes without weight retraining. The four tested geometries (one seen and three unseen) total 80/80 hierarchical episodes. Position tolerance can be tightened from 0.30 m to 0.05 m while retaining 20/20 per setting; mean terminal error at the strictest setting is about 0.036 m. The two engines differ in stage-update frequency and stop-hold duration; this is not an identical-semantics comparison or sim-to-real validation.

### Limitations and negative results

- A 100 N lateral push for 0.5 s yielded 0/20 non-falling episodes.
- Additional payload degraded stability. Friction experiments show condition-dependent behavior.
- Light-terrain configuration passed a smoke test; complete training and evaluation are not confirmed. Stairs are not yet tested.
- Explicit gait-mode selection and joint fine-tuning remain future work.
- Checkpoints and local training logs are not distributed in the repository.
- ROS 2 simulation bridge acceptance does not establish hardware deployment.

## Reproduction and documentation

| Resource | Link |
| --- | --- |
| Environment and training | [locomotion/README.md](locomotion/README.md) |
| A/B trainer | [scripts/train_ab.py](scripts/train_ab.py) |
| Protocol | [docs/EXPERIMENT_DESIGN.md](docs/EXPERIMENT_DESIGN.md) |
| Results and evidence | [docs/RESULTS.md](docs/RESULTS.md) · [reports/evidence/INDEX.md](reports/evidence/INDEX.md) |
| Cost and early seed comparison | [reports/training/l3_ab_comparison.md](reports/training/l3_ab_comparison.md) |
| Thesis navigation and claim review | [docs/THESIS_OUTLINE.md](docs/THESIS_OUTLINE.md) · [docs/THESIS_EVIDENCE_REVIEW.md](docs/THESIS_EVIDENCE_REVIEW.md) |

The historical [Go2W navigation phase](docs/PHASE1_REPORT.md) and exploratory [VLA](vla/README.md), [MoRA](docs/MORA_RESEARCH.md), and [C++](cpp/README.md) work are separate from the core Go2 locomotion thesis evidence.

[MIT License](LICENSE) · [Third-party notices](docs/THIRD_PARTY_NOTICES.md)
