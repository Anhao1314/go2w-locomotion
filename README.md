<div align="center">

# Quadruped Locomotion Research

**Hierarchical Reinforcement Learning · Unitree Go2 · Sim-to-Sim**

基于分层强化学习的四足机器人运动控制系统设计与实现

研究分层控制何时有效、收益从何而来，以及能力在哪些条件下失效。

[English](README.en.md) · [文档导航](docs/README.md) · [实验协议](docs/EXPERIMENT_DESIGN.md) · [结果与证据](docs/RESULTS.md) · [论文导航](docs/THESIS_OUTLINE.md)

</div>

---

## 🎯 Research

本科毕业设计研究，当前成果限于仿真，并非已发表论文或真机部署。

本项目最初以 Go2W 轮足导航为实验床，随后转向 Go2 关节级运动控制，以受控实验研究任务分解、动作抽象与策略复用。**分层不是预设正确的答案，而是需要被验证的假设。**

| 研究问题 | 方法 |
| --- | --- |
| 分层是否改善训练可靠性？ | 单层与分层 PPO、多训练种子、冻结评估 |
| 收益来自哪里？ | 训练型 S1、规则直连 Oracle、零指令对照 |
| 能力能否迁移？ | Isaac Lab → MuJoCo、任务几何与容差扫描 |
| 能力何时失效？ | 推力、载荷、摩擦、地形与失败归因 |

[研究历程](docs/RESEARCH_JOURNEY.md) · [完整历史展示（2026-12-06 基线）](https://github.com/Anhao1314/go2w-locomotion/blob/73ac99208d808cd5c142175cb7c05b5130bbefbe/README.md)

## 🧠 Architecture

```text
任务目标：直行 2 m → 转向 90° → 直行 2 m → 停止保持
                     │
             S2 · 规则阶段机
                     │
             S1 · PPO 指令策略 (53 → 2)
                     │
             S0 · 冻结 PPO 运动策略 (48 → 12)
                     │
             Go2 · 仿真与本体状态反馈
```

S2 负责阶段判定及闭环指令，S1 输出线速度与偏航角速度，S0 输出 12 维关节动作。单层对照使用同任务级观测（53 维），直接输出 12 维关节动作。分层同时引入动作抽象、预训练先验与执行器结构，不能把全部收益归因于网络层数。

| 组件 | 实现 |
| --- | --- |
| 训练 | Isaac Lab 2.7.0 / Isaac Sim 5.1 / RSL-RL PPO |
| 迁移 | MuJoCo 3.11 / ONNX |
| 主实验 | 每组 5 个训练种子，每策略 20 个冻结评估种子；序列训练上限 1,500 迭代 |
| 数据 | 在线 rollout；240 条轨迹为计划采集规模，完整数据集发布未确认 |

[源码地图](locomotion/README.md) · [实验设计](docs/EXPERIMENT_DESIGN.md) · [数据规格](docs/DATASET.md)

## 🔬 Results & Evidence

| 实验 | 仓库记录 | 证据 |
| --- | --- | --- |
| L3 训练对照 | 分层 5/5，单层 1/5 训练种子成功 | [汇总](docs/RESULTS.md) |
| MuJoCo 序列迁移 | 选定分层 20/20；选定单层 0/20 | [分层](reports/evidence/s4-sim2sim-2026-11-13/sequence_layered.json) · [单层](reports/evidence/s4-sim2sim-2026-11-13/sequence_single.json) |
| Oracle 消融 | 训练型 474 步，规则直连 501 步；均 20/20；Zero 0/20 | [Oracle](reports/evidence/s4-attribution-2026-11-16/sequence_oracle.json) · [Zero](reports/evidence/s4-attribution-2026-11-16/sequence_zero.json) |
| 几何泛化 | 分层 80/80，单层 0/80（4 种几何，含 3 种未见） | [评测](reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| 速度跟踪 | RMSE 0.0773 ± 0.0285 m/s | [评测](reports/evidence/s4-sim2sim-2026-11-13/velocity_s0.json) |
| 扰动测试 | 100 N × 0.5 s 侧推，0/20 无摔倒 | [评测](reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| ROS 2 | 仿真 DDS 指令与状态闭环探针通过 | [验收](reports/evidence/ros2-r1-2026-11-13/probe_receipt.json) |

**主要发现：** 当前任务中，规则直连冻结 S0 已能达到相同的观察成功率，训练型 S1 的完成步数少约 5.4%。这不证明高层学习在其他任务中无用，也不能独立分离规则和动作抽象的贡献。

**统计与成本：** 五种子汇总仍需补齐原始训练索引。独立组 Fisher 双侧 p≈0.048；若按配对种子分析，精确 McNemar 双侧 p=0.125。分层序列预算不含 S0 预训练成本。评估回合数不等于独立训练种子数。

**迁移边界：** Isaac 停止保持约 0.5 s，MuJoCo 名义 1 s；两侧任务语义并非完全等价。载荷增加会恶化稳定性，复杂地形及真机验证未完成。详见 [论文证据审查](docs/THESIS_EVIDENCE_REVIEW.md) 与 [迁移说明](locomotion/sim2sim/README.md)。

[完整成功回放](media/training/robot_motion_l3_layered.mp4) · [单层失败回放](media/training/robot_motion_l3_single_fail.mp4) · [归档曲线与图表](media/README.md) · [原始证据索引](reports/evidence/INDEX.md)

## ⚙️ Repository

| 区域 | 职责 |
| --- | --- |
| [locomotion/](locomotion/README.md) | 当前 Go2 关节级控制：Isaac、序列任务、评估、Sim-to-Sim |
| [mora/](mora/README.md) | 跨阶段训练 runtime、TaskAdapter、记忆与可观测性 |
| [rl/](rl/README.md) · [cpp/](cpp/README.md) | 冻结的 Phase-1 Go2W 导航与 C++ 控制研究 |
| [ros2/](ros2/go2_bridge/README.md) | 仿真 DDS 桥接 |
| [vla/](vla/README.md) | 独立视觉语言动作研究；非 Go2 毕设成果 |
| [scripts/](scripts/README.md) · [analysis/](analysis/README.md) | 训练、评估、取证与指标分析 |
| [data/](data/README.md) · [reports/](reports/README.md) · [media/](media/README.md) | 轨迹、报告与原始证据 |
| [models/](models/README.md) · [tests/](tests/README.md) | 模型资产与工程验证 |
| [docs/](docs/README.md) | 研究、协议、论文与历史文档 |

## 🚀 Reproduction

Python 版本与 Isaac 环境分别参见 [环境说明](locomotion/README.md)。以下命令从仓库根目录运行，先验证协议及本地测试：

```bash
python -m pip install -r requirements-dev.txt
python scripts/eval_protocol.py --verify
python -m unittest discover -s tests -p 'test_*.py'
```

训练需独立配置 Isaac Lab / Isaac Sim（历史 Windows 环境为 .venv311）及有效 S0 checkpoint。命令和评测参数见 [训练与复现入口](scripts/README.md)。公开仓库含评测证据、模型资产和特定 ROS 2 ONNX 夹具，不代表完整训练 checkpoint 或 logs 已公开。CI 不运行完整 Isaac 训练。

## 🧭 Research discipline

先验证测量，再优化策略；先建立对照，再讨论收益；保留负结果，用证据约束结论。后续重点是补齐五种子证据、对齐跨引擎阶段语义、抗扰动及地形评估、完成轨迹数据交付。

---

<div align="center">

**Learn · Act · Verify**

[MIT License](LICENSE) · [第三方许可](docs/THIRD_PARTY_NOTICES.md) · [协作规范](AGENTS.md) · [CI](https://github.com/Anhao1314/go2w-locomotion/actions)

</div>
