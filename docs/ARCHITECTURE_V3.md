# 架构 V3：契约门控的可验证分层具身架构

> 版本：v3.0（2026-12-23）　·　状态：**已接受（ADR-004），已入库 `main`**
> 工作名：**VHA**（Verifiable Hierarchical Architecture）。最终命名由仓库 owner 拍板；更名只做全局替换。
> 取代关系：本文取代 `docs/ARCHITECTURE_V2.md` 的"单一仲裁层主线"定位；V2 中 VAL 的设计细节保留为 **L1 动作仲裁门**的详细参考（见 [ARCHITECTURE_V2.md](ARCHITECTURE_V2.md)）。
> 配套：[ADR-004](decisions/ADR-004-contract-gated-verifiable-hierarchy.md)、[STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md)、[RESULTS.md](RESULTS.md)、[CURRENT_STATUS.md](CURRENT_STATUS.md)。

---

## 1. 为什么有 V3

10 月以来仓库里至少有三种口径并存：

1. `docs/RESEARCH.md`（10-23）：主线 = 分层 vs 单层 A/B，仲裁层降为"层间约束子研究"；
2. `docs/decisions/ADR-001`（10-23）：主线 = 可验证仲裁层；
3. 2026-12-23 重设计 README：**契约门控的可验证分层具身架构**。

V3 的裁决是：**第 3 种口径作为唯一主线**。分层 vs 单层、Oracle 归因、统计审计、跨引擎 sim2sim 不再是并列主线，而是这套架构的**证据平面**；L1 仲裁门与 L3 任务门是同一套「提案—契约—闸门—裁决—恢复—证据」元模式的两个实例。研究目标不是"再做一个更强的四足控制器"，而是回答：

> **在分层具身系统中，每一层的提案如何被独立、可验证、可追溯地门控；当门控拒绝或降级时，系统如何按权限升级恢复；以及这套设计如何被实验单位正确的证据所检验。**

---

## 2. 范围与非目标

**范围（仅仿真、全离线、单卡/仅 Mac 阶段均可推进）**

- 语言/任务层（L4/L3）到运动层（L1/L0）的**跨层契约与裁决协议**；
- 与学习策略解耦的**参考实现**：纯函数、零第三方依赖、可单测、可替换后端；
- 统一的 **Trace / 证据 schema** 与正确实验单位的评测协议；
- 在 MuJoCo / Isaac 仿真中的受控消融（Windows + RTX 阶段执行）。

**非目标**

- 不声称首创"分层""shielding""CBF""门控""恢复"中的任何一个；
- 不做真机、不做大规模 VLA 预训练、不追 SOTA 步态；
- VLA（SmolVLA/LIBERO）保持独立探索线，不作为 Go2 毕设成果；
- Go2W Phase-1 与 `rl/`、`cpp/` 轮足线冻结为历史资产，除非另立 ADR。

---

## 3. 设计原则

| # | 原则 | 含义 |
|---|---|---|
| P1 | **提案无执行权** | 任何 Planner/策略只输出 Proposal；只有通过闸门的 Proposal 才能下发。 |
| P2 | **逐层门控、向上升级** | 每层有独立 Gate；本级无法安全修复时，向上层交还控制权（replan / rollback / halt-and-ask），不得静默继续。 |
| P3 | **契约先于实现** | 层间接口由带单位、坐标帧、约束、超时的 Contract 定义；实现可替换。 |
| P4 | **纯函数优先** | 闸门是确定性的 `(Proposal, State, Contract) -> Verdict`；不依赖训练框架，Mac 可跑、CI 可测。 |
| P5 | **证据按正确单位报告** | 训练种子、评估种子、几何/扰动条件三层分开；嵌套重复测量不充当独立样本（详见 STATISTICAL_AUDIT）。 |
| P6 | **失败与负结果留档** | 失败、证伪假设、负结果与成功同样进证据索引；不静默删。 |

---

## 4. 分层栈

```mermaid
flowchart TD
    U["用户指令 / Mission JSON"]
    L4["L4 意图与任务规划<br/>RulePlanner / LLM Planner（只提案）"]
    L3["L3 任务接地门 Mission Gate<br/>accept / repaired / reject"]
    L2["L2 行为技能层<br/>S2 阶段机 + S1 PPO（vx, wz）"]
    L1["L1 动作仲裁门 VAL<br/>ALLOW / CLAMP / FALLBACK / HALT"]
    L0["L0 运动底座<br/>S0 冻结 PPO 48→12 / ONNX / PD → Go2"]
    REC["Recovery 平面<br/>continue / clamp / phase-rollback / replan / fallback / halt-and-ask"]
    EVD["Evidence 平面<br/>统一 Trace + 统计审计 + 证据索引"]

    U --> L4
    L4 -->|Mission Proposal| L3
    L3 -->|ACCEPT / REPAIRED + GroundedPlan| L2
    L2 -->|Action Proposal vx,wz| L1
    L1 -->|ALLOW / CLAMP| L0
    L3 -. REJECT / 升级 .-> REC
    L1 -. FALLBACK / HALT / 升级 .-> REC
    REC -. 重新提案 .-> L4
    REC -. 阶段回滚 .-> L2
    REC -. 保底动作 .-> L0

    L4 -.-> EVD
    L3 -.-> EVD
    L2 -.-> EVD
    L1 -.-> EVD
    L0 -.-> EVD

    classDef layer fill:#ffffff,stroke:#333333,color:#111111;
    classDef plane fill:#f4f4f4,stroke:#333333,color:#111111;
    class U,L4,L3,L2,L1,L0 layer;
    class REC,EVD plane;
```

### 4.1 各层职责与仓库现状（2026-12-23 核对）

| 层 | 职责 | 具体形态 | 仓库/本地现状 |
|---|---|---|---|
| **L4** 意图/规划 | 把指令变成 Mission Proposal | 确定性规则 Planner（中文） + 本地 ollama 适配器（LLM 只提案） | 🟡 原型在本地 `vhln-core` v0.1.0（33 测试），**尚未并入主仓**；本仓 `mora/` 为跨阶段 runtime 资产 |
| **L3** 任务接地门 | 校验 schema / 单位 / 能力包络 / 阶段顺序 / 接地几何，输出 `accept / repaired / reject` | `vhln_core.Validator/Grounder` | 🟡 本地原型已跑通（含真实 ollama 首跑 ACCEPT）；**未并入主仓** |
| **L2** 行为技能层 | 把任务切成阶段并输出 `(vx, wz)` | `S2` 规则阶段机（53→2）+ `S1` PPO（冻结 S0 上训练） | ✅ 已实现并有 5 训练种子 + Oracle 归因证据（见 RESULTS） |
| **L1** 动作仲裁门 VAL | 对动作 Proposal 做关节限位/姿态/CoM 支撑/摩擦/力矩检查，输出四态裁决 | `ARCHITECTURE_V2` 设计：C++17 guardrail + pybind；本仓提供 `vha_core.Arbiter` Python 参考 | 🟡/🧩 V2 仅有 `go2_model.json` + `cpp/guardrail/src/{model,kinematics}.cpp` + `test_kinematics.cpp`；**无 arbitration 状态机 / C++ bindings / `eval_guardrail.py`**；Python 参考见 `vha_core/`（23 单测通过） |
| **L0** 运动底座 | 输出 12 维关节动作，跨引擎迁移 | `S0` 冻结 PPO（48→12）+ ONNX + PD | ✅ 已实现并验证（S4 sim2sim、载荷/摩擦/推力轴） |
| **Recovery 平面** | 裁决失败后的恢复与升级 | 状态机：continue → clamp → phase-rollback → replan → fallback → halt-and-ask | 🧩 设计已定义，**未实现、无实验** |
| **Evidence 平面** | 记录 Trace 与统计有效性 | 统一 Trace schema + `STATISTICAL_AUDIT` + 旧 `legged-eval-rigor`（本地） | 🟡 统计审计已完成（12-22/12-23）；Trace schema 见 §7；`legged-eval-rigor` v0.1.0 在本地，未并入 |

---

## 5. 统一契约与裁决（元模式）

每一层都套同一句式：

```
Proposal_l → Contract_l → Gate_l → Verdict_l → {Forward | Repair | Clamp | Recover-upward} → Evidence_l
```

### 5.1 裁决词表

| 层 | 合法裁决 | 发布条件 |
|---|---|---|
| L3 / L4 | `ACCEPT` / `REPAIRED` / `REJECT` | `ACCEPT`/`REPAIRED` 可下发 `GroundedPlan`；`REJECT` 不得下发，交 Recovery 或向用户澄清 |
| L1 | `ALLOW` / `CLAMP` / `FALLBACK` / `HALT` | `ALLOW` 原样下发；`CLAMP` 下发夹紧后的动作；`FALLBACK` 切保底动作并上报；`HALT` 停止下发并进入安全停机 |

严重度排序：`HALT > FALLBACK > CLAMP > ALLOW`（L1）；`REJECT` 优先于 `REPAIRED`。

### 5.2 接口契约字段（语言无关）

| 结构 | 字段 | 说明 |
|---|---|---|
| `Proposal` | `layer`, `action`, `source`, `step`, `assumptions` | 谁在第几步提了什么；`assumptions` 是未验证前提（可审计） |
| `Contract` | `units`, `frame`, `limits`, `invariants`, `timeout` | 单位/帧/包络/不变式/超时；不同层有不同具体内容 |
| `Verdict` | `verdict`, `triggers[]`, `margins{}`, `action_out` | 所有拒绝/夹紧必须给出机器可读的 reason code 与余量 |
| `Evidence` | 见 §7 | 每次裁决/执行可回溯到证据 JSON |

### 5.3 L1 `vha_core.Arbiter` 参考语义（本仓实现）

- 输入：`ActionProposal(action[12])`、`RobotState`（关节位置、姿态、可选 CoM/支撑多边形/接触力/估计力矩/摔倒标志）、`SafetyLimits`。
- 依序检查（**取最严重者**）：
  1. `fall_detected` → `HALT`（`FALL_DETECTED`）；
  2. 非有限动作或状态 → `HALT`（`NON_FINITE_*`）；
  3. 姿态倾角超阈 → `HALT`（`TILT_LIMIT`）；
  4. CoM 在支撑多边形外或余量不足 → `FALLBACK`（`COM_OUTSIDE_SUPPORT` / `COM_MARGIN_LOW`）；
  5. 接触力摩擦锥违反（|t| > μ·n）→ `FALLBACK`（`FRICTION_CONE`）；
  6. 估计力矩超限 → `FALLBACK`（`TORQUE_LIMIT`）；
  7. 关节位置越界 → 夹紧到 `[lower, upper]` → `CLAMP`（`JOINT_LIMIT_CLAMP`）；
  8. 否则 `ALLOW`。
- `FALLBACK` 动作：`SafetyLimits.fallback_action`；未提供时退化为"保持当前关节位置"（参考语义，非最终策略）。
- `HALT`：`action_out = None`，禁止下发。
- **未实现**：RNID 逆动力学、完整 18/12 维 Go2 支撑多边形生成、C++ 状态机与 pybind、MuJoCo 闭环接线。`vha_core` 是 contract-level 参考，不冒充已接入闭环。

---

## 6. Recovery 平面（设计）

| 触发 | 权限 | 恢复动作 | 升级条件 |
|---|---|---|---|
| L1 `CLAMP` | 本层自动 | 执行夹紧动作，记录 trigger | 连续 N 步 clamp → 升级 phase-rollback |
| L1 `FALLBACK` | L1→L2 | 执行保底动作；请求 L2 阶段回滚或重试 | 恢复后仍未回到包络 → HALT |
| L1 `HALT` | 系统级 | 停止下发，安全停机，保留 trace | 人工/上层 replan |
| L3 `REPAIRED` | L3 自动 | 下发修复后的 GroundedPlan，留 repairs 列表 | 修复次数超限 → REJECT |
| L3 `REJECT` | L3→L4 | 带违规码反馈给 Planner 做有限次重新提案 | 超次 → halt-and-ask（向用户澄清） |
| L2 阶段超时/偏离 | L2→L4 | 阶段回滚，必要时全任务 replan | 回滚两次失败 → 安全停机 |

**待检验的 H2**：向上恢复（phase-rollback / replan）相比"只允许 HALT"在扰动任务上能否提高任务成功率，同时不增加不安全状态暴露时间。

---

## 7. Evidence 平面

### 7.1 三层实验单位（强制）

| 层级 | 独立单位 | 现有 n | 能回答 | 不能回答 |
|---|---|---|---|---|
| L-Train | 一次独立训练 run（训练种子） | 分层 5 / 单层 5 | 方法级训练可靠性 | 单个 checkpoint 的具体性能 |
| L-Eval | 选定 checkpoint × 冻结评估种子 | 每 checkpoint 20 | 该 checkpoint 的条件表现 | 不能当 20 个独立训练样本 |
| L-Gen | 同一 checkpoint 的几何/扰动条件 | 4 几何 ×20 等 | 覆盖度/敏感性 | 不是 80 个独立重复 |

**强约束**：方法级推断回到 L-Train；`STATISTICAL_AUDIT_2026-12.md` 记录了当前 L-Eval sequence 的 `n_eff≈1` 机制。

### 7.2 统一 Trace 记录字段

每次闸门裁决至少写入：

```json
{
  "trace_id": "run-...-step-...",
  "layer": "L1",
  "step": 120,
  "proposal_source": "s1_policy|stage_machine|rule_planner|llm",
  "contract_version": "vha.l1/v0.1",
  "verdict": "CLAMP",
  "triggers": ["JOINT_LIMIT_CLAMP"],
  "margins": {"tilt_margin_rad": 0.42, "com_support_margin_m": 0.03},
  "git_commit": "…",
  "git_dirty": false,
  "checkpoint_sha256": "…",
  "eval_seed_set": [0, 19],
  "unit_of_analysis": "train_seed"
}
```

证据 JSON 的 `summary` 必须自证身份：`git_commit`、`git_dirty`、`checkpoint_sha256`、`onnx_sha256`、`eval_seed_set`、`eval_protocol_version`、`unit_of_analysis`（当前证据 JSON 仅有自由文本 `label`，见审计 E3）。

### 7.3 Evolution 平面（实验性 / future work；P0 仅 synthetic_mechanism_only）

> 状态：Evolution P0 当前为**实验性/未来工作**，`rust/` 仅作为控制面与实验入口，不重定义 `vha.contract/1.0` 的核心契约对象；**no real baseline-vs-candidate yet**，不得作为机器人实验证据。

自进化不是新的控制层，而是与 **Mission Gate** 分工的第四个证据闭环：

- **内环（任务内）**：Recovery/replan，在线、可逆，不改持久策略；
- **外环（任务间）**：`EpisodeRecord → 失败聚类 → E0/E1 候选 → 离线评测 → Evolution Gate → shadow/promote/rollback`；
- **安全锁**：P0 只允许 E0 记忆（tier 0）与 E1 声明式策略（tier 1）；`risk_tier >= 2` 必须人工审批，E4 安全核/评测集禁止自动进化；
- **评测口径**：固定回归集、独立场景种子、安全路径分开报告；固定重放只算回归，不能充当独立样本；
- **已实现入口**：[`docs/EVOLUTION_P0.md`](EVOLUTION_P0.md)、[`rust/README.md`](../rust/README.md)、`vha-registry`（不可变 artifact + active/rollback）与 `vha-evolve`（挖掘/提案/Gate CLI）。

**边界**：P0 的 reference suite 是合成机制验证，**不是机器人实验证据**；active `strategy_config` 尚未被 MuJoCo/Isaac 或 Agent Runtime 消费（P1）。Evolution Gate 只回答“候选是否值得晋升”，不替代 Mission Gate 对单次任务的安全裁决。

---

## 8. 三个可检验假设

| 假设 | 陈述 | 操作化终点 | 状态 |
|---|---|---|---|
| **H1 门控收益** | 在相同 S0/S2 基础上，加入 L1 VAL 与 L3 Mission Gate 可降低"不安全/越界下发"比例，且不以显著任务成功率下降为代价 | 不安全动作下发率、任务成功率、额外时延；A/B/C 对照 | ⬜ 待 Windows/仿真实验 |
| **H2 升级恢复** | 允许 L1→L2/L4 的向上恢复比 halt-only 在扰动/几何变体下任务成功率更高，且不增加不安全时间 | 任务成功率、恢复成功率、恢复延迟、安全违规次数 | ⬜ 待实现 Recovery 状态机 |
| **H3 证据有效性** | 用错误实验单位（把 E=0..19 当独立样本）会系统性夸大结论；按三层单位报告后，方法级结论更弱但可辩护 | 已由 12-22 统计复核证实：评估层 McNemar p≈1.9e-6（伪）→ 训练种子层 Fisher p=0.0476（边缘，n=5 敏感） | ✅ 已有复核（见 STATISTICAL_AUDIT） |

---

## 9. 最小实验设计（预注册草案，未执行）

- **因子 G（门控）**：`G0` 无门（直接下发）/ `G1` 仅 L1 VAL / `G2` L3+L1 串联。
- **因子 R（恢复）**：`R0` 拒绝即 HALT / `R1` 允许 phase-rollback + replan。
- **因子 T（任务/扰动）**：名义 sequence；侧推 100 N×0.5 s；未见几何（含 −90° 右转）；地形变体（S2b）。
- **独立单位**：训练种子（每格 ≥5，建议 10）。评估种子嵌套，仅用于聚合后的条件均值/率；不得把 20 当独立 n。
- **主终点**（预注册一个）：任务成功率（训练种子级）。
- **次终点**：不安全下发率、恢复成功率、恢复延迟、步数/能耗、HALT 误触发率。
- **预计依赖**：Windows/RTX（Isaac Lab 2.7 + RTX 5060 Ti）与解锁的 D 盘日志；Mac 阶段只做实现/单测/协议与文档。

---

## 10. 新颖性边界（诚实声明）

不声称首创：分层强化学习、shielding、控制屏障函数、任务规划验证、运行时监控/恢复。

**可辩护的贡献候选（需在定题前做一次针对性文献核查）**：

1. **跨符号层到物理层的统一契约/裁决/升级协议**：L3 的 `accept/repaired/reject` 与 L1 的 `ALLOW/CLAMP/FALLBACK/HALT` 共享「Proposal→Contract→Gate→Verdict→Recovery→Evidence」元模式，并定义明确的向上升级语义；
2. **验证层与学习层解耦**：门控是纯函数、确定性、可单测、可移植（C++/Python 参考实现），不依赖训练框架或特定策略；
3. **证据协议优先**：以训练种子为独立单位、显式识别嵌套伪重复、保留负结果与失败归档；把"评测效度"作为架构的一等证据平面。

---

## 11. 实施路线

### 阶段 A：Mac（当前可做）

- [x] 架构 V3 宪章 + ADR-004（本文，已入库）；
- [x] `STATISTICAL_AUDIT_2026-12.md` + `RESULTS.md` / `CURRENT_STATUS.md` 重写；
- [x] `vha_core` L1 参考实现 + 单测（本仓 `vha_core/`，`python3 -m unittest` 通过）；
- [ ] 把本地 `vhln-core` 合入主仓（作为 L3/L4 包）并与 L1 共享 trace schema；
- [x] 把 `go2w_paired_stats.py` 入库 `scripts/`，接入 CI selftest；
- [x] 自进化 P0：`rust/` 的 `vha-registry` + `vha-evolve`（E0/E1、失败挖掘、Evolution Gate、审批/回滚）与合成 reference fixture 闭环（**未接真实仿真**，见 [EVOLUTION_P0.md](EVOLUTION_P0.md)）；
- [x] 重写 `README.en.md`、`docs/README.md`、`THESIS_OUTLINE.md`、`THESIS_EVIDENCE_REVIEW.md`（2026-12-23）；
- [x] 历史文档加时间点横幅（ROADMAP / PLAN / PROGRESS / PROJECT_FLOW / ADR-001 / ARCHITECTURE_V2）。

### 阶段 B：Windows / RTX（依赖解锁）

- [ ] 补齐五训练种子 `evaluation.json`/run_config/checkpoint sha → `reports/evidence/training-seeds-2026-12-22/`；
- [ ] 修复 sequence 评测随机源（初始关节扰动、观测/动作噪声、seed 化推力、body-frame 内连续几何）；
- [ ] 运行 G×R×T 最小矩阵；2×2 课程×DR 消融；
- [ ] S2b 地形训练/评估与五种子原始索引；
- [ ] 论文/预印本实验章节。

---

## 12. 成功判据（当前状态）

- [x] 仓库有单一架构主线文档（本文 + ADR-004）；
- [x] 统计口径有单一事实源（STATISTICAL_AUDIT + 重写 RESULTS）；
- [x] L1 VAL 有可运行、可单测的 Python 参考实现（本仓 `vha_core/`）；
- [ ] L3 Mission Gate 合入主仓并与 L1 共享 trace；
- [ ] H1/H2 仿真实验完成并入库原始证据；
- [ ] 论文定题与文献核查完成；
- [x] README.en / docs 索引 / 论文大纲全量对齐（2026-12-23 第二批）；
- [x] 自进化 P0 有可单测/可回滚的参考实现（`rust/` + `docs/EVOLUTION_P0.md`；仅机制验证，未接真实仿真）。

---

## 13. 相关文档

- [RESULTS.md](RESULTS.md) — 结果总表（2026-12-23 重写版）
- [STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md) — 统计复核与实验单位
- [CURRENT_STATUS.md](CURRENT_STATUS.md) — 当前状态快照
- [ADR-004](decisions/ADR-004-contract-gated-verifiable-hierarchy.md) — 主线裁决
- [ARCHITECTURE_V2.md](ARCHITECTURE_V2.md) — L1 VAL 详细参考（历史）
- [RESEARCH_JOURNEY.md](RESEARCH_JOURNEY.md) — 研究历程（历史叙述）
- [THESIS_EVIDENCE_REVIEW.md](THESIS_EVIDENCE_REVIEW.md) — 论文证据审查（待与本文对齐）