<div align="center">

# 基于分层强化学习的四足机器人运动控制系统设计与实现

**Hierarchical Reinforcement Learning for Quadruped Locomotion**

本科毕业设计 · Unitree Go2 · 仿真运动控制 · 受控实验与失败归因

[![CI](https://github.com/Anhao1314/go2w-locomotion/actions/workflows/ci.yml/badge.svg)](https://github.com/Anhao1314/go2w-locomotion/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-lightgrey.svg)](LICENSE)
[![Research](https://img.shields.io/badge/Research-Simulation%20only-455a64.svg)](docs/RESULTS.md)

[English](README.en.md) · [论文导航](docs/THESIS_OUTLINE.md) · [实验协议](docs/EXPERIMENT_DESIGN.md) · [结果总表](docs/RESULTS.md) · [证据索引](reports/evidence/INDEX.md)

</div>

> **研究状态：开题阶段，已有平地原型及前期实验。** 当前成果限于仿真；复杂地形、抗扰动训练及最终论文仍待完善。本文不是已发表或通过答辩的论文。

## 01 · 研究概览

本课题研究长程多阶段四足运动任务中的分层控制。不同于仅追求机器人能够行走，本研究关注：**分层是否改善训练可靠性？收益来自何处？已训练策略能否迁移至另一物理仿真引擎？**

<div align="center">

| 5 / 5 | 1 / 5 | 20 / 20 |
| :---: | :---: | :---: |
| 分层组成功训练种子 | 单层组成功训练种子 | 分层策略 MuJoCo 序列评测 |

</div>

以上为特定平地四阶段任务的结果。前两项为独立训练种子数，第三项为一个分层策略的评估回合数，不能混为独立训练样本。

<table>
<tr><td align="center" width="50%"><b>分层控制：完整四阶段任务</b></td><td align="center" width="50%"><b>单层对照：失败实例</b></td></tr>
<tr><td align="center"><a href="media/training/robot_motion_l3_layered.mp4">观看真实仿真回放（MP4）</a></td><td align="center"><a href="media/training/robot_motion_l3_single_fail.mp4">观看对照回放（MP4）</a></td></tr>
</table>

## 研究思想与演进

项目起点并非训练一只会走路的机器狗，而是探索具身智能如何在长程任务中分解目标、复用运动能力、持续执行并解释失败。Go2W 是最早的实验床；Go2 关节级控制则是为隔离关键变量而选择的后续研究对象。

```mermaid
flowchart TD
    A["早期 Go2W：单层 PPO 导航失败"] --> B["分层导航：规则 / 学习 / 控制分工"]
    B --> C["工程成功，但独立贡献不清楚"]
    C --> D["Go2：冻结协议，受控 A/B"]
    D --> E["多种子验证：分层优势有边界"]
    E --> F["Oracle 消融：高层学习并非当前任务必需"]
    F --> G["跨引擎、扰动与地形：检验有效性边界"]
    G --> H["后续：目标持续性、记忆、进度与可验证执行"]
```

| 思想演进 | 为什么改变研究路线 |
| --- | --- |
| 从直接学习到分层 | 早期单层导航难以完成任务，尝试让策略专注导航调整、复用底层控制 |
| 从工程成功到科学验证 | 早期多项变量同时改变，无法证明收益来自分层，转向统一任务和多种子对照 |
| 从架构比较到机制归因 | 规则直连冻结 S0 同样成功，不能将系统成绩全部归功于高层学习 |
| 从追求成功到寻找边界 | 迁移、精度、推力和载荷实验揭示适用条件及失败模式 |

**研究原则：** 问题优先于模型；先验证测量，再优化策略；先建立对照，再讨论收益；保留负结果，用证据约束结论。分层是待验证的工程假设，而非预设正确的答案。

**[阅读完整研究历程：从最初的 Go2W 实验到当前毕业设计 →](docs/RESEARCH_JOURNEY.md)**

## 02 · 摘要与研究问题

在平地速度跟踪等单技能任务中，强化学习可以直接输出关节动作；当任务扩展为多阶段运动序列时，策略还需协调阶段转换与关节控制。本项目构建 S2 规则任务层、S1 指令策略层与 S0 运动策略层，使用 PPO 训练学习型策略，并设计单层对照、规则直连消融和跨引擎评测。

前期结果显示，在相同任务级观测和序列训练上限下，分层组的训练成功种子数高于单层组。规则直接驱动冻结底层也能完成同一任务，说明高层学习并非当前场景成功的必要条件。分层策略迁移至 MuJoCo 后保留序列完成能力，但推力扰动实验未通过，地形泛化尚不能下结论。

**关键词：** 四足机器人；分层强化学习；PPO；动作抽象；Sim-to-Sim；消融实验

| 研究问题 | 验证方法 | 当前证据 |
| --- | --- | --- |
| RQ-A：分层是否改善训练可靠性？ | 单层/分层 A/B、多训练种子 | 5/5 vs 1/5 |
| RQ-B：高层学习是否必要？ | Trained S1 / Oracle / Zero | 规则直连 20/20 |
| RQ-C：是否具有迁移和泛化能力？ | MuJoCo、几何变体、容差扫描 | 特定策略和任务内得到支持 |
| RQ-D：复杂环境下是否稳健？ | 推力、载荷、摩擦、地形阶梯 | 部分失败；地形待完善 |

上述 RQ-A 至 RQ-D 为首页阅读索引，不替代 [冻结实验协议](docs/EXPERIMENT_DESIGN.md) 的原始 RQ 编号。相关工作及研究动机见 [文献综述](docs/notes/literature-survey.md) 与 [开题底稿](docs/thesis/proposal.md)；文献缺口仍需系统核查，不主张已有工作均缺乏对照。

## 03 · 系统设计

### 3.1 分层架构

```mermaid
flowchart TD
    T["四阶段任务目标"] --> R["S2 · 规则阶段层<br/>闭环任务指令与阶段判定"]
    R --> H["S1 · PPO 指令策略<br/>53 维观测 → 2 维动作"]
    H --> L["S0 · 冻结 PPO 运动策略<br/>48 维观测 → 12 维关节动作"]
    L --> E["Unitree Go2 · 物理仿真"]
    E --> O["本体状态反馈"]
    O --> R
    O --> H
    O --> L
```

| 模块 | 输入 / 输出 | 职责 |
| --- | --- | --- |
| S2 | 任务目标、当前状态 / 阶段指令 | 阶段判定、航向修正与限速；规则实现 |
| S1 | 53 维观测 / 线速度与偏航角速度 | 学习任务级指令 |
| S0 | 48 维观测 / 12 维关节动作 | 预训练速度跟踪，序列训练时冻结复用 |
| 单层 A | 53 维观测 / 12 维关节动作 | 直接学习关节级策略 |

S2 规则指令也进入单层观测，因此对照并非把任务信息仅提供给分层组。不过动作接口、预训练运动先验及执行器结构同时改变，不能将差异解释为纯粹的网络层数效应。当前 S1 输出连续速度，不是显式离散步态分类器。

### 3.2 任务与数据

```mermaid
flowchart LR
    A["直行 2 m"] --> B["原地转向 90°"] --> C["直行 2 m"] --> D["停止并保持"]
```

任务 ID：`Go2Loco-Sequence-v0`。主实验使用平地、本体感知，不提供地形扫描或相机图像，以减少感知变量混杂。

PPO 使用在线交互轨迹训练，而不是固定的人工标注数据集。底层观测由机体线速度、角速度、投影重力、速度指令（各 3 维）、关节位置、关节速度、上一动作（各 12 维）组成，共 48 维。

另有独立的轨迹数据集交付计划：[go2-sequence-v1 数据规格](docs/DATASET.md)。规格定义 240 条目标轨迹及逐步状态、动作、奖励、关节力矩、接触力和终止标记。导出器有冒烟记录，但完整采集与校验尚未据公开记录确认，不能宣称数据集已发布。

### 3.3 实验设置与训练

| 项目 | 配置 |
| --- | --- |
| 机器人 | Unitree Go2（12 个关节） |
| 训练 | Isaac Lab 2.7.0 / Isaac Sim 5.1 / RSL-RL PPO |
| 迁移评测 | MuJoCo 3.11 / ONNX |
| 并行环境 | 2,048 |
| 序列训练上限 | 每个训练种子 1,500 迭代 |
| 提前停止 | 每 50 迭代评估一次，连续两次达到 95% 完成率 |
| 主实验 | 每组 5 个训练种子，每个策略 20 个冻结评估种子 |
| 硬件记录 | RTX 5060 Ti 16 GB |

训练流程：**S0 速度跟踪预训练 → 冻结 S0 → S1 序列任务训练 → 独立回合评测 → 消融与迁移**。联合微调及显式多步态训练属于后续方案，不列为已验证成果。

实现入口：[统一 A/B 训练器](scripts/train_ab.py) · [训练环境](locomotion/README.md) · [指标实现](locomotion/eval/metrics.py)

## 04 · 实验结果

### 4.1 单层与分层的训练对照

| 训练种子 | 单层成功率 | 单层停止/收敛 | 分层成功率 | 分层收敛 |
| :---: | :---: | :---: | :---: | :---: |
| 0 | 0% | 1,500 未收敛 | 100% | 100 |
| 1 | 0% | 1,500 未收敛 | 100% | 100 |
| 2 | 100% | 450 | 100% | 100 |
| 3 | 0% | 1,500 未收敛 | 100% | 100 |
| 4 | 0% | 1,500 未收敛 | 100% | 100 |

<div align="center">
<img src="media/training/sweep_ab_comparison.png" alt="仓库归档的单层与分层训练对照曲线" width="88%">

<sub>图 1 · 归档训练对照曲线；具体种子覆盖以图内标注为准，五种子汇总见结果总表。</sub>
</div>

**解释：** 分层组在本实验更稳定地达到停止门槛。100 次是按固定评估间隔得到的停止迭代，不是精确的首次达到成功时间。按训练种子构造 5/5 vs 1/5 的列联表，双侧 Fisher 精确检验约为 p = 0.048（将组视作独立）；样本量很小，且两组使用相同编号种子，若按配对设计分析，双侧精确 McNemar 检验 p = 0.125。统计结论不宜表述为稳健的普遍显著性。

**成本限定：** 分层组序列训练迭代不含 S0 预训练成本（早期报告约 1,200 秒）。应分别报告从零总成本与底层可复用时的增量成本，不能直接宣称从零训练快 4.5 倍。

来源：[五种子结果总表](docs/RESULTS.md) · [早期三种子对照及成本报告](reports/training/l3_ab_comparison.md)

### 4.2 消融：高层学习是否必要？

| 方法 | 序列完成 | 平均完成步数 |
| --- | :---: | :---: |
| Trained S1 → S0 | 20/20 | 474 |
| Oracle：规则指令直接驱动 S0 | 20/20 | 501 |
| Zero：零指令驱动 S0 | 0/20 | — |

在该任务及冻结 S0 条件下，规则直连足以复现观察到的成功率；高层学习主要体现为比规则直连少约 5.4% 的完成步数。这支持动作抽象与规则先验组合的有效性，但未独立量化两者各自的因果贡献，也不排除高层学习在其他任务中的价值。

原始评测：[Trained S1](reports/evidence/s4-sim2sim-2026-11-13/sequence_layered.json) · [Oracle](reports/evidence/s4-attribution-2026-11-16/sequence_oracle.json) · [Zero](reports/evidence/s4-attribution-2026-11-16/sequence_zero.json)

### 4.3 跨仿真引擎与精度分析

<div align="center">
<img src="media/training/s4_sim2sim_results.png" alt="Isaac 与 MuJoCo 迁移评测结果" width="85%">

<sub>图 2 · Isaac Sim → MuJoCo 的归档评测对照。</sub>
</div>

| 指标 | MuJoCo 评测 |
| --- | --- |
| 底层速度跟踪 RMSE | 0.0773 ± 0.0285 m/s |
| 分层序列（seed 0 策略） | 20/20 |
| 单层序列（选定策略） | 0/20 |
| 四种任务几何（含三种未见变体） | 分层 80/80；单层 0/80 |
| 位置容差从 0.30 m 收紧至 0.05 m | 各档 20/20；最严档平均终点误差约 0.036 m |

<div align="center">
<img src="media/analysis/s4_tolerance_sweep.png" alt="六档位置容差扫描结果" width="85%">

<sub>图 3 · 位置容差扫描；容差变化与任务完成步数共同报告。</sub>
</div>

迁移过程中策略权重不重新训练，但两侧阶段机推进频率存在已记录差异：Isaac 的停止保持约 0.5 s，MuJoCo 名义为 1 s。不能称为完全等价的任务语义，亦不能将 Sim-to-Sim 结果表述为真机部署验证。单层迁移结果不能代表所有训练种子的单层策略。

来源：[迁移实现与限制](locomotion/sim2sim/README.md) · [结果总表](docs/RESULTS.md) · [原始证据索引](reports/evidence/INDEX.md)

### 4.4 鲁棒性与负结果

| 测试 | 观察 | 当前状态 |
| --- | --- | --- |
| 100 N、0.5 s 侧推 | 0/20 无摔倒 | 未过门槛 |
| +3 kg 载荷 | 摔倒率 5% → 25% | 稳定性退化 |
| 摩擦下降至 0.7 / 0.5 倍 | 特定测试中零摔倒、跟踪误差下降 | 局部观察 |
| 轻地形（斜坡、低幅起伏） | 环境实现、冒烟测试通过 | 完整训练/评估待确认 |
| 台阶课程 | 尚未执行 | 计划 |

不能以平地成功率替代复杂地形通过率。负结果是后续训练与实验设计的依据，不从报告中剔除。

## 05 · 工程实现与研究边界

| 功能 | 目前状态 |
| --- | --- |
| 基础行走与速度跟踪 | 已有仿真证据 |
| 前进、转向、停止组成的序列运动 | 已有仿真证据 |
| 视频回放与量化图表 | 已有归档 |
| ROS 2 仿真指令/状态闭环 | 已有独立探针验收 |
| 显式步态模式切换、复杂地形自适应 | 后续验证 |
| 真机安全控制与部署 | 未验证 |

[ROS 2 桥接实现](ros2/go2_bridge/README.md) · [评测证据](reports/evidence/ros2-r1-2026-11-13/probe_receipt.json)

## 06 · 复现与证据链

训练与评估使用不同的 Python 环境，详见 [版本约束与安装入口](locomotion/README.md)。仓库中的报告与评测 JSON 可阅读；本地 `logs/` 与模型权重未随仓库分发，因此完整复跑需准备环境及对应 checkpoint。

```powershell
# 先核对环境及协议
python scripts/eval_protocol.py --verify

# 单层：Isaac Lab 环境
.venv311\Scripts\python.exe scripts\train_ab.py --mode single --num_envs 2048 --max_iterations 1500 --seed 0

# 分层：替换为自己的有效 S0 checkpoint 路径
.venv311\Scripts\python.exe scripts\train_ab.py --mode layered --s0-checkpoint PATH_TO_S0.pt --num_envs 2048 --max_iterations 1500 --seed 0
```

| 研究资产 | 入口 |
| --- | --- |
| 实验协议与阈值 | [EXPERIMENT_DESIGN.md](docs/EXPERIMENT_DESIGN.md) |
| 权威结果汇总 | [RESULTS.md](docs/RESULTS.md) |
| 原始评测 JSON | [证据索引](reports/evidence/INDEX.md) |
| 数据集规格 | [DATASET.md](docs/DATASET.md) |
| 量化指标与分析 | [FACTORS.md](docs/FACTORS.md) · [METHOD.md](docs/METHOD.md) |
| 论文写作导航 | [THESIS_OUTLINE.md](docs/THESIS_OUTLINE.md) |
| 论文口径与一致性检查 | [THESIS_EVIDENCE_REVIEW.md](docs/THESIS_EVIDENCE_REVIEW.md) |

## 07 · 后续研究

优先完成轻地形训练与多种子评估、推力域随机化重训、完整轨迹数据集采集和验证；补充匹配成本、独立评估与统计分析，再决定是否推进联合微调、显式步态条件化及复杂地形课程。

<details>
<summary><b>仓库布局与独立延伸研究</b></summary>

| 目录 | 职责 |
| --- | --- |
| [locomotion/](locomotion/README.md) | Go2 关节级运动控制（毕设主线） |
| [locomotion/sim2sim/](locomotion/sim2sim/README.md) | 跨引擎迁移 |
| [ros2/go2_bridge/](ros2/go2_bridge/README.md) | 仿真 ROS 2 闭环 |
| [analysis/](analysis/) | 指标与因子分析 |
| [reports/](reports/) | 训练报告与证据 |
| [docs/](docs/README.md) | 协议、研究记录、论文素材 |
| [Phase-1](docs/PHASE1_REPORT.md) | 冻结的 Go2W 轮足导航研究，不等同于当前 Go2 实验 |
| [VLA](vla/README.md) · [MoRA](docs/MORA_RESEARCH.md) · [C++](cpp/README.md) | 独立探索或数值验证，不作为本课题已完成能力 |

</details>

---

**许可：** [MIT](LICENSE) · [第三方许可登记](docs/THIRD_PARTY_NOTICES.md)

研究记录持续维护；所有数字均应结合对应实验条件和证据阅读。
