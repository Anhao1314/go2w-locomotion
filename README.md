<div align="center">

# Quadruped Locomotion Research

### 可验证分层具身导航：从语言任务到关节动作的契约门控架构

**Verifiable Hierarchical Embodied Navigation for Quadrupeds — Contract-Gated Planning, Arbitration, Recovery and Evidence**

《基于分层强化学习的四足机器人运动控制系统设计与实现》（本科毕业设计）

> 研究分层控制**何时有效、收益从何而来、在哪些条件下失效**；并进一步把“可验证的层间约束”作为独立的架构层来研究——**分层不是预设正确的答案，而是需要被验证的假设。**

`本科毕业设计` · `仅限仿真` · `非已发表论文 / 无真机部署` · `预印本筹备中` · `MIT License`

[简体中文](README.md) · [English](README.en.md) · [当前状态](docs/CURRENT_STATUS.md) · [文档导航](docs/README.md) · [架构 V3](docs/ARCHITECTURE_V3.md) · [ADR-004](docs/decisions/ADR-004-contract-gated-verifiable-hierarchy.md) · [统计审计](docs/STATISTICAL_AUDIT_2026-12.md) · [实验协议](docs/EXPERIMENT_DESIGN.md) · [结果与证据](docs/RESULTS.md) · [论文大纲](docs/THESIS_OUTLINE.md)

</div>

---

## 📌 30 秒看懂

- **一个架构主张**：分层具身系统的可靠性不应只来自“把策略训练得更稳”，还应来自**层间显式的契约与可验证闸门**——学习型组件（规则 / PPO / 未来的 LLM·VLA）只在契约内**提案**，校验与仲裁层负责**裁决、修复、降级与留痕**，下层解决不了的失败按协议**向上升级**。
- **一个诚实的归因负结果**：在当前固定序列任务上，**规则直连冻结 S0 的 Oracle 与训练型 S1 同为 20/20**，训练型 S1 仅少约 **5.4%** 的完成步数（474 vs 501，差值恒定为 27 步）。这提示在该任务类上**接口与结构设计的贡献并不小于高层学习**，不能把收益简单归因于“网络层数更多”。
- **一次对自身评测的统计审计**：20 个冻结评估回合在当前确定性协议下近似同一局部轨迹的刚体变换重放（**行为层有效样本量 n_eff ≈ 1**）；独立组 Fisher 双侧 $p≈0.0476$，而按配对种子的精确 McNemar $p=0.125$。**评估回合数不等于独立训练种子数**，引用本仓数字时须同时阅读[统计审计](docs/STATISTICAL_AUDIT_2026-12.md)与[证据审查](docs/THESIS_EVIDENCE_REVIEW.md)。
- **一条可复现的 Sim-to-Sim 与证据链**：Isaac Lab 训练的策略经 ONNX **零策略改动**迁移到 MuJoCo 3.11；关键结论均落 `reports/evidence/` 原始 JSON，实验协议于 2026-10-22 冻结（[EXPERIMENT_DESIGN](docs/EXPERIMENT_DESIGN.md)），并通过 ROS 2 DDS 仿真闭环探针。

> **当前成熟度一句话**：S2/S1/S0 分层运动栈、归因消融、Sim-to-Sim 与证据束已在 `main` 可核查；架构主线已收敛为 [ARCHITECTURE_V3](docs/ARCHITECTURE_V3.md) + [ADR-004](docs/decisions/ADR-004-contract-gated-verifiable-hierarchy.md)，L1 动作仲裁门有仓内 [`vha_core`](vha_core/README.md) Python 参考实现（23 单测通过，未接闭环），统计复核脚本 [`scripts/go2w_paired_stats.py`](scripts/go2w_paired_stats.py) 已入库并进 CI；**自进化 P0**（[`vha-registry` + `vha-evolve`](docs/EVOLUTION_P0.md)，E0 记忆 + E1 策略 + Evolution Gate + 回滚）已入库并通过合成 reference fixture 闭环（**不是机器人实验证据**，尚未接真实仿真）；高层任务门 `vhln-core` 与 `legged-eval-rigor` 仍是**独立培育原型，尚未并入本仓**。详见 [CURRENT_STATUS](docs/CURRENT_STATUS.md)。

---

## 🎯 研究愿景与核心主张

本项目最初以 Go2W 轮足导航为实验床，随后转向 Unitree Go2 关节级运动控制，用受控实验研究**任务分解、动作抽象与策略复用**。在 Phase-2 的归因实验之后，研究主线进一步收敛为一个可署名的架构问题：

> **如何让一个分层具身系统在每一个抽象层之间都“可校验、可干预、可恢复、可归因”？**

`docs/ARCHITECTURE_V2.md`（2026-10-23 架构提案）把这一主张概括为：v0.1 的层间只有**数据契约**（`Goal` / `Action`），缺少**约束契约**——S1 的任何动作都直接进入 S0，安全性依赖训练分布与事后停机；v0.2 起在层间引入**不学习、可单元测试、可逐条说明触发条件**的验证/仲裁层。`docs/ARCHITECTURE_V3.md`（2026-12-23 宪章，ADR-004 接受）把这一思想统一为**契约门控的可验证分层具身架构（工作名 VHA）**：同一元模式覆盖 L4 意图 → L3 任务接地门 → L2 行为技能 → L1 动作仲裁门 → L0 运动底座，并把 Recovery 与 Evidence 作为一等平面；`ARCHITECTURE_V2` 保留为 L1 VAL 的详细设计参考。

**统一元模式**：每一层都是同一闭环的实例，区别只在契约内容、时间尺度与裁决动作——

$$
\text{Proposal}_{\ell}\ \rightarrow\ \text{Contract}_{\ell}\ \rightarrow\ \text{Gate}_{\ell}\ \rightarrow\ \text{Verdict}_{\ell}\ \rightarrow\ \{\text{Forward}\mid\text{Repair}\mid\text{Clamp}\mid\text{Recover-upward}\}\ \rightarrow\ \text{Evidence}_{\ell}
$$

需要明确的学术边界：**分层控制、安全过滤（shielding / CBF / MPC barrier）、学习门控与失败恢复都不是本项目首创**。本工作可辩护的差异点在于三者的**组合与受控实证**：

1. 从**高层符号/任务门**到**底层物理/动作门**的统一契约、统一裁决词汇与**跨层失败升级**；
2. 验证/仲裁层与学习层**解耦**——确定性、可单测、可移植、可离线复现，学习型策略可替换；
3. 在同一受控实验床上，用**正确实验单位与嵌套消融**回答“门与高层在何种任务复杂度/扰动下才带来真实增益，代价（过度拒绝、干预率、延迟）如何”，并保留负结果。

---

## 🧠 系统架构

### 统一分层视图（目标架构）

下图是本项目正在收敛的**目标架构**。节点状态以方括号标注：**[已实现]** 为当前 `main` 可核查；**[原型]** 为已有代码/可运行原型但未完成；**[提案]** 为已冻结设计、实现未完成；**[规划]** 为路线图内容。

```mermaid
flowchart TD
    L4["[规划] L4 意图与协作层：自然语言 / 任务目标 / 多智能体编排"]
    PL["[原型] 高层规划器：规则模板 / 本地小模型 / 可替换学习型"]
    IR["[提案] Mission IR 契约：航点 · 技能 · 约束 · 单位 · 出处"]
    G3["[原型] L3 任务接地门 Mission Gate：模式校验 · 能力包络 · 阶段前置 · 几何可达性"]
    D3{"L3 裁决"}
    L2["[已实现] L2 行为与技能层：S2 规则阶段机 / 任务图 · S1 指令策略 53→2 · 航点技能"]
    AP["[提案] ActionProposal 契约：动作 · 来源 source · 步号 step"]
    G1["[原型] L1 动作仲裁门 VAL：FK · CoM/支撑多边形 · 摩擦锥 · 力矩可行性 · 关节限位"]
    D1{"L1 裁决"}
    L0["[已实现] L0 运动控制与本体：S0 冻结 PPO 48→12 / PD / ONNX → Go2 仿真"]
    REC["[规划] 恢复平面：继续 · 裁剪 · 重规划 · 阶段回退 · 安全姿态 · 停机求助"]
    EV["[部分已实现] 证据与评测平面：证据 JSON 束 · 统一 Trace · 哈希/版本 · 实验单位审计 · 嵌套统计"]

    L4 --> PL
    PL --> IR
    IR --> G3
    G3 --> D3
    D3 -->|"接受 / 修复后接受"| L2
    D3 -->|"拒绝并反馈重规划"| PL
    L2 --> AP
    AP --> G1
    G1 --> D1
    D1 -->|"ALLOW / CLAMP"| L0
    D1 -->|"FALLBACK / HALT"| REC
    REC -->|"恢复 / 阶段回退 / 重规划"| L2
    REC -. "任务级失败向上升级" .-> G3
    L0 -. "状态/观测反馈" .-> G1
    G3 -.-> EV
    G1 -.-> EV
    L2 -.-> EV
    L0 -.-> EV

    classDef done fill:#ffffff,stroke:#111,stroke-width:1.5px,color:#111;
    classDef gate fill:#e9e9e9,stroke:#111,stroke-width:1.5px,color:#111;
    classDef decision fill:#f5f5f5,stroke:#111,color:#111;
    classDef plan fill:#fcfcfc,stroke:#888,stroke-dasharray:5 4,color:#333;
    class L2,L0 done;
    class G3,G1 gate;
    class D3,D1 decision;
    class L4,PL,IR,AP,REC,EV plan;
```

> 图例：白底实线＝`main` 已实现；灰底＝两类“门”（L3 任务门 / L1 仲裁门）；虚线框＝提案或规划中的横切组件。该图是**架构目标与导航图**，不代表所有模块均已完成；逐项状态见下表与 [CURRENT_STATUS](docs/CURRENT_STATUS.md)。

### 当前 `main` 实际运行的控制栈（现状）

```text
任务目标：直行 2 m → 转向 90° → 直行 2 m → 停止保持
                     │
             S2 · 规则阶段机（阶段判定 + 闭环速度指令）
                     │
             S1 · PPO 指令策略 (53 → 2：vx, wz)
                     │
             S0 · 冻结 PPO 运动策略 (48 → 12 维关节动作)
                     │
             Go2 · Isaac Lab / MuJoCo 仿真与本体状态反馈
```

S2 负责阶段判定及闭环指令，S1 输出线速度与偏航角速度，S0 输出 12 维关节动作。单层对照使用相同的 53 维任务级观测，直接输出 12 维关节动作。分层同时引入了**动作抽象、预训练先验与执行器结构**，因此不能把全部收益归因于网络层数。对应到统一架构，该栈是 **L2 行为层 + L0 运动层**的已实现实例。

### 层间契约与裁决词汇

| 层 / 平面 | 契约或数据结构 | 裁决 / 输出词汇 | 状态（2026-12-23 对照远程 `main`） | 入口 |
| --- | --- | --- | --- | --- |
| **L3 任务接地门** | Mission IR：航点 `(x,y,yaw)`、技能枚举、顺序/停靠约束、能力包络、单位与出处 | `accept` / `repaired` / `reject` + 违规码、修复码与接地轨迹 | **独立参考原型**（零依赖 Python：IR + 校验/物化 + 规则/本地 Ollama 规划器 + 单元测试），在独立交付线培育，**尚未并入本仓、尚未发布**；成熟后版本化回链 | 设计见 [ARCHITECTURE_V3 §4](docs/ARCHITECTURE_V3.md)（外部独立包链接待发布后补） |
| **L2 行为 / 技能层** | `Goal` / 阶段状态 / 速度指令；阶段容差与终止条件 | 阶段推进、闭环 `vx/wz`、阶段超时与终止 | **已实现**：S2 阶段机、S1 指令策略、`mora/` runtime（planner/policy/progress/memory） | [`locomotion/`](locomotion/README.md) · [`mora/`](mora/README.md) · [ARCHITECTURE](docs/ARCHITECTURE.md) |
| **L1 动作仲裁门（VAL）** | `ActionProposal(action, source, step)` → `ArbitrationDecision(verdict, action, triggers, margins)` | `ALLOW` / `CLAMP` / `FALLBACK` / `HALT`，附触发规则与余量 | **Python 参考已入库**：[`vha_core`](vha_core/README.md)（纯标准库，23 单测）实现摔倒/姿态 → CoM/支撑多边形 → 摩擦锥 → 力矩 → 关节夹紧与四态裁决；另有 `locomotion/guardrail/go2_model.json` 与 `cpp/guardrail/` 运动学骨架。**RNID、C++ 状态机/pybind、MuJoCo/Isaac 闭环 A/B/C 尚未完成** | [ARCHITECTURE_V3](docs/ARCHITECTURE_V3.md) · [ARCHITECTURE_V2](docs/ARCHITECTURE_V2.md) · [`vha_core/`](vha_core/README.md) |
| **L0 运动控制 / 本体** | 12 维关节动作、PD 增益、ONNX 策略 | 关节力矩 / 位置目标；仿真状态反馈 | **已实现**：S0 冻结策略、MuJoCo/ONNX sim2sim、Phase-1 C++/MPC 数值工件（独立验证，不在 ROS 2 闭环内） | [`locomotion/sim2sim/`](locomotion/sim2sim/README.md) · [`cpp/`](cpp/README.md) |
| **恢复平面 Recovery** | 恢复事件、阶段状态、稳定性与任务进度信号 | 继续 / 裁剪 / 重规划 / 阶段回退 / 安全姿态 / 停机求助 | **设计中**：`CLAMP/FALLBACK/HALT` 与 `REPAIRED/REJECT` 的向上升级表已定义（V3 §6）；状态机与实验未实现 | [ARCHITECTURE_V3 §6](docs/ARCHITECTURE_V3.md) · [ARCHITECTURE_V2 §11](docs/ARCHITECTURE_V2.md) |
| **证据 / 评测平面 Evidence** | 证据 JSON 束（run_config、checkpoint 标识、SHA-256、逐集结果）、冻结评估集、统一 Trace | 实验单位审计、伪重复诊断、配对 CI、敏感性分析 | **部分已实现**：`reports/evidence/` 原始 JSON；[STATISTICAL_AUDIT](docs/STATISTICAL_AUDIT_2026-12.md) 三层实验单位；[`scripts/go2w_paired_stats.py`](scripts/go2w_paired_stats.py)（Fisher/McNemar/CP/Wilson/Newcombe，`--selftest`）；`vha_core` Trace JSONL；`legged-eval-rigor` 为独立原型未并入 | [RESULTS](docs/RESULTS.md) · [STATISTICAL_AUDIT](docs/STATISTICAL_AUDIT_2026-12.md) · [EXPERIMENT_DATA](docs/EXPERIMENT_DATA.md) · [证据索引](reports/evidence/INDEX.md) |

### 架构演进线

```text
M2.1 事后物理停机（已验证：速度 0.451 → 0.056 m/s）
        │  把安全机制从“失败后停机”前移
        ▼
VAL 事前动作仲裁（Python 参考 `vha_core` 已入库 → C++ 状态机/pybind 与闭环 A/B/C 实验待做，见 ARCHITECTURE_V3 / V2）
        │  把同一“提案—裁决—留痕”思想上移到任务/语言层，并补齐恢复与证据平面
        ▼
跨层契约门控 + 恢复 + 证据的统一分层架构（本项目正在收敛的形态）
        │  远期（不在当前毕设承诺内）
        ▼
形式化安全过滤器（MPC barrier / CBF）与真机部署
```

---

## 🔬 研究问题

### 已由 Phase-2 实验回答（仓库记录，附证据）

| 研究问题 | 方法 | 当前结论 |
| --- | --- | --- |
| 分层是否改善训练可靠性？ | 单层 vs 分层 PPO，5 训练种子、冻结评估 | 分层 **5/5**、单层 **1/5** 训练种子成功；独立组 Fisher p≈0.0476（n=5 边缘、敏感到单种子；单层 2/5 时 p=0.167）；五种子索引模板已入库，原始 `evaluation.json` 待补 |
| 收益来自哪里？ | 训练型 S1 / 规则直连 Oracle / 零指令三臂归因 | Oracle 与 S1 观察成功率相同（均 20/20），S1 步数少约 5.4%；Zero 0/20 |
| 能力能否跨引擎迁移？ | Isaac Lab → MuJoCo、几何与容差扫描 | 选定 checkpoint 零策略改动通过；两侧停止保持语义不完全等价 |
| 能力何时失效？ | 推力、载荷、摩擦、几何泛化与失败归因 | 100 N×0.5 s 侧推 **0/20 无摔倒**；载荷增加恶化稳定性；复杂地形与真机未完成 |

### 架构阶段的在研问题（研究设计 / 假设，**非已得结论**）

- **RQ-A 高层与任务门的价值**：在任务复杂度轴（固定序列 → 多目标顺序 → 动态变化/重规划 → 语义约束）上，语言/任务规划与 L3 校验门相对规则机的成功率、效率、提案合法率与“过度拒绝”代价如何变化（规划中的 H×G×T 配对消融）。
- **RQ-B 动作仲裁（VAL）的有效性与权衡**：相对无仲裁基线，危险状态率是否显著下降而成功率损失可控（ARCHITECTURE_V2 假设：危险状态率降 ≥50%、成功率降 ≤5%，否则报告 Pareto 代价曲线）；固定阈值 vs 随速度/地形缩放的自适应阈值；触发是否可预判、可归因；C++ 批量仲裁在 2048 环境 / 50 Hz 下的开销（设计目标 <1 ms/step，**尚未基准测试**）。
- **RQ-C 跨层恢复与评测效度**：L1 的 `FALLBACK/HALT` 如何作为事件上抛 L2/L3 触发阶段回退或重规划；在修复实验单位与随机源后，上述结论是否仍然成立。

---

## 📊 结果与证据

### 主要实验记录（来自当前 `main`，原始 JSON 可核查）

| 实验 | 仓库记录 | 证据 |
| --- | --- | --- |
| L3 训练对照 | 分层 5/5，单层 1/5 训练种子成功（Fisher p≈0.0476；n=5 敏感） | [汇总](docs/RESULTS.md) · [统计审计](docs/STATISTICAL_AUDIT_2026-12.md) |
| MuJoCo 序列迁移 | 选定分层 20/20；选定单层 0/20 | [分层](reports/evidence/s4-sim2sim-2026-11-13/sequence_layered.json) · [单层](reports/evidence/s4-sim2sim-2026-11-13/sequence_single.json) |
| Oracle 消融 | 训练型 474 步，规则直连 501 步；均 20/20；Zero 0/20 | [Oracle](reports/evidence/s4-attribution-2026-11-16/sequence_oracle.json) · [Zero](reports/evidence/s4-attribution-2026-11-16/sequence_zero.json) |
| 几何泛化 | 分层 80/80，单层 0/80（4 种几何，含 3 种未见） | [评测](reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| 速度跟踪 | RMSE 0.0773 ± 0.0285 m/s | [评测](reports/evidence/s4-sim2sim-2026-11-13/velocity_s0.json) |
| 扰动测试 | 100 N × 0.5 s 侧推，0/20 无摔倒 | [评测](reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| ROS 2 | 仿真 DDS 指令与状态闭环探针通过 | [验收回执](reports/evidence/ros2-r1-2026-11-13/probe_receipt.json) |

**主要发现（保留负结果）**：当前任务中，规则直连冻结 S0 已能达到相同的观察成功率，训练型 S1 仅少约 5.4% 步数。这**既不证明高层学习在其他任务中无用，也不能独立分离规则、动作抽象与预训练先验各自的贡献**。

### 演示与图表

![S4 Sim-to-Sim 结果汇总](media/training/s4_sim2sim_results.png)

- 当前 Go2 序列（`media/training/`）：[分层成功回放 MP4](media/training/robot_motion_l3_layered.mp4) · [成功序列高清 GIF](media/training/s4_layered_sequence.gif) · [单层失败回放 MP4](media/training/robot_motion_l3_single_fail.mp4) · [失败序列 GIF](media/training/s4_single_fail.gif)
- 训练与扫描图：[全种子收敛曲线](media/training/convergence_all_seeds.png) · [分层速度扫描](media/training/sweep_layered.png) · [分层 vs 单层对比](media/training/sweep_ab_comparison.png)
- 完整媒体清单见 [media/README.md](media/README.md)。

<details>
<summary>历史 Phase-1（Go2W 轮足，已冻结归档，非当前 Go2 主线）演示</summary>

- [两轮平衡 GIF](media/go2w_two_wheel_balance.gif) · [C++ 控制栈 P0 演示 GIF](media/cpp_stack_p0_demo.gif)
- Phase-1 完整报告：[PHASE1_REPORT.md](docs/PHASE1_REPORT.md)（🧊 冻结，正文不随 Phase-2 回写重释）。

</details>

### ⚠️ 统计口径、伪重复与已知局限（引用前必读）

<details>
<summary>展开 2026-12 独立统计复核要点与仓库自述局限</summary>

**1. 实验单位与伪重复（重要）**

- 冻结评估集 $E=\{0,\dots,19\}$ 的 20 个回合，在当前确定性协议下**并非 20 个独立行为样本**：sequence reset 中随机速度指令会被阶段机的闭环 `command` 覆盖且不进入观测，seed 主要随机化初始全局位姿 $(x,y,\text{yaw})$；在 body-frame 观测、局部航点、确定性 ONNX 策略与 MuJoCo 共同作用下，$E=0..19$ 近似**同一条局部轨迹的刚体变换重放**（完成步数恒定为 474 / 501，Oracle 与目标的偏差约 $10^{-8}$），**行为层有效样本量 n_eff ≈ 1**。
- 因此：**评估回合数 ≠ 独立训练种子数**；跨训练种子的推断单位应是训练种子（当前分层/单层各 5 个、完整原始索引待补），固定 checkpoint 上的 20 回合只支持“该 checkpoint × 该任务分布”的条件结论。

**2. 不同检验的口径差异（不要只挑显著的 p 值）**

- 独立组 Fisher 精确检验（列联表 $[[5,0],[1,4]]$）双侧 $p≈0.0476$（仓库早期写作 $p≈0.048$）。
- 若按配对训练种子定义配对，精确 McNemar（不一致对 $b=4,c=0$）双侧 $p=0.125$；在只有 4 个不一致对时，该检验双侧可达的最小 $p$ 即为 0.125，**此样本量下无法达到 0.05**。
- 评估层若把 20 个回合按配对 McNemar 计算（$b=20,c=0$）可得 $p≈1.9\times10^{-6}$，但**不能将其解释为 20 个独立训练样本的证据**。
- 完成步数差恒定为 27 步（以 Oracle 501 步为基准约 5.4%，以训练型 474 步为基准约 5.7%），差值零方差，不适合做配对 t 检验或常规均值差置信区间。

**3. 泛化数字的跨后端口径冲突**

- 上表“几何泛化 80/80 vs 0/80”来自特定 campaign 文件 `reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json`（Isaac 侧、特定 checkpoint 与几何集合）。
- 2026-12 复核另发现：MuJoCo 选定 seed0 的泛化汇总记录为 0/80，而 Isaac 侧 `generalization.json` 的**单层合计**为 40/80；二者后端、checkpoint、几何集合与统计层级不同，**不能互相替代或直接比较**。统一冻结评估集、对齐 Isaac/MuJoCo 阶段推进频率与停止保持语义后，将在**不覆盖旧证据**的前提下重测（见 [CURRENT_STATUS](docs/CURRENT_STATUS.md) Windows 侧 P0 4–5）。

**4. 数据、环境与范围边界（仓库自述 + 复核）**

- 五种子的原始训练/评估索引、run_config 与成本仍待补齐；240 条轨迹是**计划采集规模**，完整数据集的采集、字段验收与公开发布尚未确认（[DATASET](docs/DATASET.md)）。
- 公开仓库包含评测证据 JSON、模型资产与特定 ROS 2 ONNX 夹具，**不代表完整训练 checkpoint 或 `logs/` 已公开**；CI 不运行完整 Isaac 训练。
- Isaac 停止保持约 0.5 s、MuJoCo 名义 1 s，两侧任务语义并非完全等价；载荷增加会恶化稳定性；**复杂地形、视觉感知与真机部署均未完成**。
- 完整台账见 [STATISTICAL_AUDIT](docs/STATISTICAL_AUDIT_2026-12.md)、[THESIS_EVIDENCE_REVIEW](docs/THESIS_EVIDENCE_REVIEW.md)、[RESULTS](docs/RESULTS.md) 与 [CURRENT_STATUS](docs/CURRENT_STATUS.md)。

</details>

---

## 🚀 快速开始与复现

轻量测试与 MuJoCo/Sim-to-Sim 环境（[`requirements.txt`](requirements.txt) 注明测试环境为 **Python 3.10 / 3.12**，含 `mujoco==3.11.0`、`onnxruntime`、`stable-baselines3`、`torch` 等）：

```bash
python -m pip install -r requirements-dev.txt   # -r requirements.txt + pyright
python scripts/eval_protocol.py --verify        # 校验冻结协议与证据完整性
python -m unittest discover -s tests -p 'test_*.py'
python -m unittest discover -s vha_core/tests -t .   # L1 vha_core 参考实现（23 单测，无第三方依赖）
python scripts/go2w_paired_stats.py --selftest     # 统计原语自检（Fisher/McNemar/CP 等）
cargo test --manifest-path rust/Cargo.toml --workspace # 自进化 P0：vha-registry + vha-evolve（18 单测）
```

- **Sim-to-Sim / ONNX 推理**：见 [`locomotion/sim2sim/README.md`](locomotion/sim2sim/README.md)；ROS 2 DDS 桥见 [`ros2/go2_bridge/README.md`](ros2/go2_bridge/README.md)。
- **Isaac Lab 训练**：需另行配置 Isaac Lab 2.7.0 / Isaac Sim 5.1 / RSL-RL（历史 Windows 训练环境为 `.venv311`）及有效的 S0 checkpoint；命令与评测参数见 [`scripts/README.md`](scripts/README.md)、[WINDOWS_TRAINING.md](docs/WINDOWS_TRAINING.md) 与 [WINDOWS_NATIVE.md](docs/WINDOWS_NATIVE.md)。
- **C++ 数值工件（Phase-1）**：`cpp/` 提供独立的 C++17 核心（FK/IK、质心动力学、SRBD MPC、安全状态机、pybind），其 MPC 为数值验证、**尚未与 Go2W 环境闭环集成，也不在 ROS 2 闭环内**；构建方式见 [`cpp/README.md`](cpp/README.md)。

### 仓库结构

| 区域 | 职责 |
| --- | --- |
| [`locomotion/`](locomotion/README.md) | **当前 Go2 主线**：`isaac/` 训练、`sequence/` 序列任务、`sim2sim/` 迁移、`eval/` 评测、`baselines/` 基线、`guardrail/` VAL 模型参数与原型 |
| [`mora/`](mora/README.md) | 跨阶段训练 runtime：`runtime / planner / policy / progress / memory / task / types` 与 `adapters/`、`observability/` |
| [`cpp/`](cpp/README.md) | Phase-1 Go2W C++17 控制核心（`src/include/bindings/tests/apps`）与 `guardrail/` 仲裁原型 |
| [`rl/`](rl/README.md) | 冻结的 Phase-1 Go2W 强化学习栈 |
| [`ros2/`](ros2/go2_bridge/README.md) | 仿真 DDS 双向桥（50 Hz，独立探针验收） |
| [`vla/`](vla/README.md) | **独立**视觉-语言-动作探索（SO-101/SmolVLA/LIBERO，含负结果），**不属于 Go2 毕设成果** |
| [`vha_core/`](vha_core/README.md) | **架构主线 L1 参考实现**：契约门控仲裁门 `ALLOW/CLAMP/FALLBACK/HALT`、Trace JSONL 与 23 个纯标准库单测（未接闭环） |
| [`rust/`](rust/README.md) | **自进化 P0 控制面**：`vha-registry`（内容寻址 artifact/审批/回滚）+ `vha-evolve`（E0/E1 失败挖掘/提案/Evolution Gate）；详见 [EVOLUTION_P0](docs/EVOLUTION_P0.md) |
| [`scripts/`](scripts/README.md) · [`analysis/`](analysis/README.md) · [`tools/`](tools/) | 训练、评估、取证、指标分析与辅助工具；含 [`go2w_paired_stats.py`](scripts/go2w_paired_stats.py) 统计复核 |
| [`tests/`](tests/README.md) · [`typings/`](typings/) | 工程测试与 Python 类型存根；`.githooks/` 为仓库钩子 |
| [`data/`](data/README.md) · [`reports/`](reports/README.md) · [`media/`](media/README.md) · [`models/`](models/README.md) | 轨迹数据、报告与原始证据、媒体、模型资产 |
| [`docs/`](docs/README.md) | 研究、协议、论文、架构决策（`decisions/`）、日志（`journal/`）、笔记（`notes/`）与开题底稿（`thesis/`） |
| [`mujoco_demos/`](mujoco_demos/) | MuJoCo 演示脚本与素材（详见目录内说明） |

---

## 📚 文档导航

完整且唯一的文档索引见 **[docs/README.md](docs/README.md)**（按“研究思想 / 论文入口 / 跨阶段活跃文档 / Phase-2 / Phase-1 冻结”分组，标注 🟢 活跃与 🧊 冻结）。首页常用入口：

| 主题 | 文档 |
| --- | --- |
| 现在在做什么 | [当前研究状态 CURRENT_STATUS](docs/CURRENT_STATUS.md) · [研究纲领 RESEARCH](docs/RESEARCH.md) · [研究历程 RESEARCH_JOURNEY](docs/RESEARCH_JOURNEY.md) · [项目全流程 PROJECT_FLOW](docs/PROJECT_FLOW.md)（历史） |
| 论文与证据 | [论文大纲 THESIS_OUTLINE](docs/THESIS_OUTLINE.md) · [结论-证据台账 THESIS_EVIDENCE_REVIEW](docs/THESIS_EVIDENCE_REVIEW.md) · [结果单一事实源 RESULTS](docs/RESULTS.md) · [统计审计 STATISTICAL_AUDIT](docs/STATISTICAL_AUDIT_2026-12.md) · [开题报告底稿](docs/thesis/proposal.md) |
| 架构与系统 | [**架构 V3 宪章（工作名 VHA）**](docs/ARCHITECTURE_V3.md) · [决策 ADR-004](docs/decisions/ADR-004-contract-gated-verifiable-hierarchy.md) · [L1 详细设计 ARCHITECTURE_V2（历史/参考）](docs/ARCHITECTURE_V2.md) · [L1 参考实现 vha_core](vha_core/README.md) · [分层架构与仓库契约 ARCHITECTURE](docs/ARCHITECTURE.md) · [MoRA 训练层](docs/MORA_TRAIN.md) · [MoRA 架构研究](docs/MORA_RESEARCH.md) · [C++/ROS2 架构](docs/CPP_ROS2_ARCHITECTURE.md) · [Sim-to-Sim 说明](locomotion/sim2sim/README.md) · [ROS 2 桥](ros2/go2_bridge/README.md) |
| 实验与方法 | [冻结实验协议 EXPERIMENT_DESIGN](docs/EXPERIMENT_DESIGN.md) · [八步量化方法论 METHOD](docs/METHOD.md) · [49 因子库 FACTORS](docs/FACTORS.md) · [证据束约定 EXPERIMENT_DATA](docs/EXPERIMENT_DATA.md) · [数据集规格 DATASET](docs/DATASET.md) · [路线图 ROADMAP](docs/ROADMAP.md) |
| 工程与复现 | [使用指南 USAGE](docs/USAGE.md) · [Windows 训练](docs/WINDOWS_TRAINING.md) · [Windows 原生环境](docs/WINDOWS_NATIVE.md) · [本地-远程同步机制 LIVE_SYNC](docs/LIVE_SYNC.md) · [协作规范 AGENTS](AGENTS.md) · [第三方许可](docs/THIRD_PARTY_NOTICES.md) |
| Phase-1 冻结归档 | [Phase-1 报告](docs/PHASE1_REPORT.md) · [Phase-1 实验总览](docs/EXPERIMENTS.md) · [P0 验证报告](docs/VALIDATION.md) · [完整性升级记录](docs/INTEGRITY_UPGRADE.md) · [历史 MVP（已被 V2 取代）](docs/MVP.md) |

---

## 🗺️ 路线图与当前状态

状态对齐 [CURRENT_STATUS.md](docs/CURRENT_STATUS.md)（2026-12-23 快照，基于远程 `main` 实际目录）；完整 Isaac 训练与批量仲裁实验需要 GPU 环境及完整 checkpoint/`logs`，相关证据补齐后会更新本表与 `docs/RESULTS.md`。

| 方向 | 状态 | 下一步 |
| --- | --- | --- |
| Go2 平地序列与训练对照 | ✅ 前期实验完成（5/5 vs 1/5） | 补齐五种子原始 run/评估索引与成本，明确独立/配对统计设计 |
| 高层学习归因（Oracle/Zero） | ✅ 三臂消融完成，负结果保留 | 对齐论文第 5 章归因表述，区分规则、动作抽象与预训练先验 |
| Isaac → MuJoCo Sim-to-Sim | ✅ 选定 checkpoint 零改动通过 | 对齐阶段推进频率与停止保持语义，新协议下重测且不覆盖旧证据 |
| ROS 2 DDS 闭环 | ✅ 仿真探针通过（真机未验证） | 作为外部 Planner/VLA 的软件执行总线与演示通道 |
| 鲁棒性 / 扰动恢复 | ⚠️ 100 N 侧推 0/20、载荷退化 | 受控扰动协议、阶段感知恢复基线与配对 CI（保留失败样本） |
| **L1 动作仲裁 VAL** | 🧩 Python 参考已入库（`vha_core`，23 单测，未接闭环）；另有模型 JSON+SHA 与 C++ 运动学骨架 | MuJoCo/Isaac 闭环适配器 → C++ 状态机与 pybind → RNID/真实支撑多边形 → A/B/C×场景实验与实时基准 |
| **L3 任务/语言校验门** | 🧪 独立参考原型（本地 `vhln-core`，未并入、未发布） | 与 VAL 统一跨层契约与裁决词汇（V3 元模式）；IR 驱动多段任务；成熟后并入主仓/版本化回链 |
| **评测效度审计** | ✅ 统计审计与 `scripts/go2w_paired_stats.py` 已入库并进 CI；`legged-eval-rigor` 诊断器仍为独立原型 | 统一 Trace/证据 schema；将三层实验单位检查接入 CI 与论文附表 |
| 轨迹数据集 | 📝 规格 v1 + 导出器冒烟 | 240 条正式采集、字段与 manifest 验收、发布范围确认 |
| 视觉地形 / 真机 / 复杂操作 | ⏳ 未开始 | 不在当前毕设承诺范围；`vla/` 仅为独立探索 |

---

## 🧭 研究纪律、引用与许可

**研究纪律**：先验证测量，再优化策略；先建立对照，再讨论收益；保留负结果，用证据约束结论；评估回合不冒充独立样本，未公开的数据与 checkpoint 明确标注可得性。后续重点是补齐五种子证据、修复并统一评测随机源与冻结评估集、对齐跨引擎阶段语义、推进 VAL 与跨层契约、完成轨迹数据交付。

### 引用本仓库

本项目为本科毕设与预印本筹备阶段的研究，**尚无 arXiv/DOI 或正式会议发表**；如在预印本发布前引用，可使用以下软件引用模板（作者真名与版本请在发布前替换，勿填写不存在的编号）：

```bibtex
@software{go2w_locomotion_2026,
  author  = {Anhao1314},
  title   = {Go2W-Locomotion: A Contract-Gated Verifiable Hierarchical Architecture for Quadruped Navigation},
  year    = {2026},
  url     = {https://github.com/Anhao1314/go2w-locomotion},
  note    = {Undergraduate thesis research, simulation-only, preprint in preparation. Main-branch snapshot audited 2026-12-23.}
}
```

### 许可

[MIT License](LICENSE) · 第三方组件与资产许可见 [THIRD_PARTY_NOTICES](docs/THIRD_PARTY_NOTICES.md) · 协作约定见 [AGENTS.md](AGENTS.md) · 持续集成见 [GitHub Actions](https://github.com/Anhao1314/go2w-locomotion/actions)（`ci.yml`、`ros2-live-r1.yml`；CI 不运行完整 Isaac 训练）。

---

<div align="center">

**Learn · Act · Verify**

[文档](docs/README.md) · [结果](docs/RESULTS.md) · [架构 V3](docs/ARCHITECTURE_V3.md) · [统计审计](docs/STATISTICAL_AUDIT_2026-12.md) · [证据索引](reports/evidence/INDEX.md) · [MIT](LICENSE)

</div>
