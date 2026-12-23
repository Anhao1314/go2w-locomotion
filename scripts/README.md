# Training, evaluation & evidence scripts

从仓库根目录运行。此页是导航，不是批量执行命令。训练、评估与历史工具有不同依赖与资源需求。

| 类别 | 入口 |
| --- | --- |
| Go2 训练 | [train_locomotion.py](train_locomotion.py), [train_ab.py](train_ab.py), [train_layered.py](train_layered.py) |
| 协议与证据 | [eval_protocol.py](eval_protocol.py), [run_evidence.py](run_evidence.py), [collect_run_evidence.py](collect_run_evidence.py) |
| 统计复核 | [go2w_paired_stats.py](go2w_paired_stats.py)（纯标准库；Fisher/McNemar/CP/Wilson/Newcombe；`--selftest`；在仓库根运行） |
| 自进化 P0 | [vha_evolve_adapter.py](vha_evolve_adapter.py)（只读把 `evaluation.json` 转成 `EpisodeRecord`）、[vha_evolve_reference_eval.py](vha_evolve_reference_eval.py)（合成 reference suite 的机制级评测器，**非机器人实验证据**） |
| Sim-to-Sim | [export_s4_policy.py](export_s4_policy.py), [eval_s4_sim2sim.py](eval_s4_sim2sim.py), [eval_s2_generalization.py](eval_s2_generalization.py), [eval_c0_baseline.py](eval_c0_baseline.py) |
| 轻地形 | [smoke_s2b_env.py](smoke_s2b_env.py), [preview_s2b_terrain.py](preview_s2b_terrain.py) |
| Phase-1 Go2W（冻结） | [bc_pretrain.py](bc_pretrain.py), [dagger_train.py](dagger_train.py), [evaluate_navigation.py](evaluate_navigation.py), [gen_demo_trajectory.py](gen_demo_trajectory.py) |
| VLA 独立线 | [run_libero_suite.py](run_libero_suite.py), [vla_failure_diagnosis.py](vla_failure_diagnosis.py), [probe_libero_obs.py](probe_libero_obs.py) |
| 可视化与报告 | [make_s4_charts.py](make_s4_charts.py), [render_motion_video.py](render_motion_video.py), [train_report.py](train_report.py) |
| 仓库同步 | [sync_repo.py](sync_repo.py), [install_live_sync.ps1](install_live_sync.ps1)，仅在明确授权时执行 |

统计复核（无第三方依赖，可在 Mac/Linux/Windows 直接运行）：

```bash
python3 scripts/go2w_paired_stats.py --selftest
python3 scripts/go2w_paired_stats.py --repo .
python3 scripts/go2w_paired_stats.py --repo . --train-csv reports/evidence/training-seeds-2026-12-22/seed_index.csv
```

注意：`seed_index.csv` 当前为文档陈述值模板（`*_documented` 列），补齐 Windows 原始 `evaluation.json` 后改用权威列。

## Go2 A/B 示例

```powershell
python scripts/eval_protocol.py --verify
.venv311\Scripts\python.exe scripts\train_ab.py --mode single --num_envs 2048 --max_iterations 1500 --seed 0
.venv311\Scripts\python.exe scripts\train_ab.py --mode layered --s0-checkpoint PATH_TO_S0.pt --num_envs 2048 --max_iterations 1500 --seed 0
```

以上沿用历史 Windows 环境命令；先确认 Isaac Lab、checkpoint 和预算。完整设置见 [locomotion](../locomotion/README.md)、[协议](../docs/EXPERIMENT_DESIGN.md) 与 [证据约定](../docs/EXPERIMENT_DATA.md)。Phase-1 复现见 [USAGE](../docs/USAGE.md)。不要为目录美观移动脚本或改变冻结参数。
