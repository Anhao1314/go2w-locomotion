# 自进化 P0：E0 记忆 + E1 策略最小闭环

> 状态：**P0 已实现并入库 `main`**（2026-12-23）；**synthetic_mechanism_only; no real baseline-vs-candidate yet**（仅在合成 reference fixture 上验证机制，尚未接真实 MuJoCo/Isaac 对照）。
> 入口：[`rust/`](../rust/README.md) · [`rust/crates/vha-registry`](../rust/crates/vha-registry/src/lib.rs) · [`rust/crates/vha-evolve`](../rust/crates/vha-evolve/src/lib.rs) · [`scripts/vha_evolve_reference_eval.py`](../scripts/vha_evolve_reference_eval.py) · [`scripts/vha_evolve_adapter.py`](../scripts/vha_evolve_adapter.py)
> 架构背景：[ARCHITECTURE_V3](ARCHITECTURE_V3.md)（VHA，工作名）。

## 1. P0 做了什么，没做什么

| 范围 | P0 状态 |
| --- | --- |
| Episode 级证据 schema 与失败聚类 | ✅ `EpisodeRecord` + `mine_failures` |
| E0：失败簇 → 临时记忆条目 | ✅ `memory_note` artifact（risk tier 0） |
| E1：失败簇 → 声明式策略/恢复规则 | ✅ `strategy_config` artifact（risk tier 1，不生成代码） |
| 不可变 artifact registry | ✅ 内容寻址、parent/diff、active 指针、审批、回滚、history |
| Evolution Gate | ✅ 安全优先 / 回归 / 独立单元数 / 增益 / 成本 / 人工审批分级 |
| 真实仓库证据只读转换 | ✅ `vha_evolve_adapter.py`（不改源证据） |
| 机制级参考评测器 | ✅ 合成 fixture 上跑通闭环（**不是机器人实验证据**） |
| MuJoCo/Isaac 闭环执行候选策略 | ❌ P1；当前 active pointer 尚未被运行时消费 |
| E2 技能/运动参数、E3 训练课程、E4 安全核 | ❌ P0 不自动进化；E4 永远禁止自动 |
| LLM Agent / 语义记忆检索 | ❌ P1 |

核心原则：

> **Agent/进化器可以提出“该怎么变强”，但不能自己批准自己变强，也不能改安全核和考卷。**

## 2. 双层闭环与三道锁

```mermaid
flowchart TB
    subgraph INNER["内环：任务内适应（P1 接入；在线、可逆）"]
        OBS["Observation"] --> AG["Agent 提案"]
        AG --> G3["L3 Mission Gate"]
        G3 --> EXE["L2 → L1 → L0"]
        EXE --> VER["Postcondition 验证"]
        VER -->|失败| REC["Recovery / 重规划"]
        REC --> AG
    end

    subgraph OUTER["外环：任务间进化（P0 已实现核心）"]
        EP["EpisodeRecord<br/>失败证据"] --> MINE["mine<br/>失败聚类"]
        MINE --> PROP["propose<br/>E0/E1 候选"]
        PROP --> REG["vha-registry<br/>Candidate"]
        REG --> EVAL["离线评测<br/>独立种子 + 回归 + 安全路径"]
        EVAL --> GATE["Evolution Gate<br/>promote / shadow / reject / quarantine"]
        GATE --> ACTIVE["active / rollback"]
    end

    EVAL -.->|"真实仿真适配器（P1）"| SIM["MuJoCo / Isaac"]
    INNER -.-> EP
    ACTIVE -.->|"artifact 版本（P1 接入运行时）"| AG

    classDef gate fill:#e9e9e9,stroke:#111,color:#111;
    classDef frozen fill:#f2f2f2,stroke:#111,color:#111;
    class GATE,G3 gate;
    class EXE frozen;
```

三道锁：

1. **安全核冻结**：P0 只允许 E0/E1；`skill_config`、L1/L0、L3 Gate、评测协议均不由 `vha-evolve` 修改。
2. **评测集不可篡改**：候选不能编辑 suite/holdout；固定回归集与独立场景种子分开报告。
3. **分级审批**：`risk_tier >= 2` 的 artifact 必须在 registry 中 `approve` 后才能 `promote`；E4 禁止自动进化。

## 3. 数据契约

### 3.1 `EpisodeRecord`（`vha.episode/v0.1`）

```json
{
  "schema_version": "vha.episode/v0.1",
  "episode_id": "sequence_single:mujoco-single-A:0",
  "mission_id": "sequence_single:mujoco-single-A",
  "task_family": "sequence_single",
  "agent_version": "mujoco-single-A",
  "scenario_seed": 0,
  "success": false,
  "failure_class": "skill",
  "failure_code": "sequence_not_completed",
  "recovery_attempts": 0,
  "recovery_success": false,
  "safety_interventions": 0,
  "steps": 52,
  "wall_time_ms": null,
  "token_cost": null,
  "eval_split": "regression",
  "notes": null
}
```

`failure_class` 枚举：`perception / grounding / skill / safety_intervention / environment_disturbance / planning / unknown`。  
判定为失败的条件：`!success || failure_class != null || safety_interventions > 0`。

### 3.2 `ArtifactDraft` / `ArtifactManifest`（`vha.artifact/v0.1`）

- `ArtifactDraft` 是候选内容；`artifact_id = "sha256:" + sha256(canonical draft JSON)`，**同一 draft 幂等，不覆盖已有 artifact**。
- 不可变 `manifest.json` 保存：`kind`、`name`、`parent`、`mutation`、`risk_tier`、`payload_sha256`、`diff`、`requires_human_approval`、`provenance`、`notes`、`created_at_unix`。
- 可变状态单独存 `state.json`：`status / approval / eval_report_sha256 / reason`；`active` 指针按 `kind:name` 管理，带 `previous` 回滚栈。
- `history.jsonl` 追加 `inserted / approved / shadow / promoted / rejected / quarantined / rolled_back`。

`risk_tier` 分级：0 = 记忆，1 = 策略，2 = 技能/参数，3 = 训练课程，4 = 安全核。`risk_tier >= 2` 自动要求人工审批，registry 在 `promote` 时再次校验。

### 3.3 `EvalReport`（`vha.eval_report/v0.1`）

关键字段：

- `candidate_id`（必须等于被评测 artifact id，`apply` 会强校验）；
- `baseline_id`、`suite_version`、`split`、`independent_units`；
- `baseline` / `candidate`：`episodes`、`successes`、`success_rate`、`safety_interventions`、`safety_violations`、可选 `mean_steps` / `mean_cost`；
- `per_family`：每个任务族的 baseline/candidate 成功率；
- `paired`：`both_success / baseline_only / candidate_only / both_fail`（用于报告精确 McNemar p，不作为 P0 硬门）；
- `regression_suite_passed`、`safety_paths_passed`、`cost_budget_ok`。

## 4. E0 / E1 映射

`vha-evolve propose` 只产生两类 artifact：

| 级别 | artifact | 名称 | payload | tier |
| --- | --- | --- | --- | --- |
| E0 | `memory_note` | `failure.<task_family>.<class>.<code>` | 失败簇的 scope/trigger/lesson/supporting_episodes/confidence=0.25/ttl_episodes=20 | 0 |
| E1 | `strategy_config` | `agent.strategy` | 声明式 `rules[]` + `defaults` | 1 |

E1 规则映射（只写规则，不写可执行代码）：

| 失败类 | 动作 | max_attempts | forbid_same_waypoint_retry |
| --- | --- | --- | --- |
| `safety_intervention` | `halt_and_ask` | 0 | true |
| `skill` / `planning` | `replan` | 1 | true |
| `grounding` | `repair_or_ask` | 1 | true |
| `perception` / `environment_disturbance` | `refresh_observation` | 1 | true |
| `unknown` | `halt_and_ask` | 0 | true |

若已有 active `agent.strategy`，新候选以它为 `parent`，只追加尚未存在的 `(failure_class, failure_code)` 规则；已有规则不静默覆盖。

## 5. Evolution Gate 默认策略

| 参数 | 默认值 | 含义 |
| --- | --- | --- |
| `min_independent_units` | 20 | 独立场景种子/单元不足 → 只能 `shadow_only`，不能晋升 |
| `min_success_gain` | 0.05 | 候选成功率相对 baseline 的最小绝对增益 |
| `max_family_regression` | 0.0 | 任一任务族允许的最大退化；默认不允许 |
| `max_cost_increase_ratio` | 0.25 | 平均成本相对 baseline 的最大增幅；超过 → `shadow_only` |

判定顺序（**安全优先**）：

1. 指标不合法 / paired 总数不一致 / 候选 `safety_violations > 0` → `quarantine`；
2. 安全指标退化、`safety_paths_passed=false`、回归集失败、任务族退化、`cost_budget_ok=false` → `reject`；
3. 独立单元不足 → `shadow_only`；
4. 成功率增益不足 → `reject`；
5. 成本增幅超限 → `shadow_only`；
6. 通过且 `risk_tier <= 1` → `promote`；`risk_tier >= 2` → `pending_human_approval`（`apply --approve` 才会批准并晋升）。

`paired_mcnemar_p` 会写入裁决报告，但 P0 不把它当唯一晋升条件；它不能替代“独立单元数”和“安全/回归”硬门。

## 6. CLI 与本地闭环

```bash
# Rust 单测（本地 18 个）
cargo test --manifest-path rust/Cargo.toml --workspace

# 1) 从 EpisodeRecord 挖掘失败簇并生成候选（写入 registry）
./rust/target/debug/vha-evolve propose \
  --episodes rust/crates/vha-evolve/tests/fixtures/reference_episodes.json \
  --registry /tmp/vha-p0-demo/registry --out /tmp/vha-p0-demo/propose.json

# 2) 取出候选 payload（真实评测器读取它）
./rust/target/debug/vha-evolve export \
  --registry /tmp/vha-p0-demo/registry --artifact <sha256:...> \
  --out /tmp/vha-p0-demo/cand_payload.json

# 3) 运行评测器生成 EvalReport（P0 这里用合成 reference fixture）
python3 scripts/vha_evolve_reference_eval.py \
  --suite rust/crates/vha-evolve/tests/fixtures/reference_suite.json \
  --candidate /tmp/vha-p0-demo/cand_payload.json --candidate-id <sha256:...> \
  --baseline rust/crates/vha-evolve/tests/fixtures/baseline_strategy.json \
  --baseline-id baseline-v0 --out /tmp/vha-p0-demo/eval.json

# 4) 应用 Gate 裁决（promote / shadow / reject / quarantine）
./rust/target/debug/vha-evolve apply \
  --registry /tmp/vha-p0-demo/registry --artifact <sha256:...> \
  --report /tmp/vha-p0-demo/eval.json --out /tmp/vha-p0-demo/apply.json

# 5) 查看状态 / 回滚
./rust/target/debug/vha-evolve status --registry /tmp/vha-p0-demo/registry
./rust/target/debug/vha-evolve rollback \
  --registry /tmp/vha-p0-demo/registry --key strategy_config:agent.strategy
```

其他命令：`mine`、`gate`、`approve`、`version`。

## 7. 真实仓库证据接入

`scripts/vha_evolve_adapter.py` 只读地把现有 `evaluation.json` 转成 `EpisodeRecord`：

```bash
python3 scripts/vha_evolve_adapter.py \
  --input reports/evidence/s4-sim2sim-2026-11-13/sequence_single.json \
  --task-family sequence_single --agent-version mujoco-single-A \
  --split regression --failure-class skill --failure-code sequence_not_completed \
  --out /tmp/episodes_sequence_single.json

./rust/target/debug/vha-evolve mine --episodes /tmp/episodes_sequence_single.json
```

本地核验结果（只证明适配器可用，**不构成新实验结论**）：

- `sequence_single.json` 20 集 → 20 个失败 → 1 个 cluster（`skill / sequence_not_completed`，count=20）；
- `generalization_and_s2.json` 的 `s2_disturbance` 20 集 → 20 个失败 → 1 个 cluster（`safety_intervention / fall`，count=20）。

真实 MuJoCo/Isaac 评测器必须输出 `vha.eval_report/v0.1`；它应使用**独立场景种子**、固定回归集和单独安全路径，不得把固定重放当作独立样本。`vha_evolve_reference_eval.py` 的合成 suite 仅用于机制验证，文档、论文和对外汇报中不得引用其 15/20 作为机器人结果。

## 8. P0 本地验收（2026-12-23）

| 项 | 结果 |
| --- | --- |
| `cargo test --workspace` | **18 passed**（`vha-registry` 2 单测 + 5 集成；`vha-evolve` 11 单测） |
| `python3 -m unittest tests.test_vha_evolve_tools` | **5 passed** |
| reference fixture 闭环（**synthetic_mechanism_only; no real baseline-vs-candidate yet**） | 4 clusters → 5 candidates（4 E0 + 1 E1）→ 20 independent units → candidate 15/20 vs baseline 0/20 → `promote` |
| 第二次提案（追加 `planning` 规则） | parent 指向上一个 active artifact；`promote` 后 `rollback` 恢复上一个 active |
| 真实证据 adapter | `sequence_single` / `s2_disturbance` 各 20 failures 聚类成功 |
| 安全边界 | `risk_tier=2` 未审批 `promote` 被 registry 拒绝；`rejected` artifact 不可直接 `promote` |

## 9. 已知局限与 P1

- **没有真实闭环**：P0 的评测是合成 reference suite；没有运行 MuJoCo/Isaac，也没有让运行时消费 active `strategy_config`。
- **没有真实统计功效**：P0 只强制 `independent_units >= 20`，未做多训练种子/多 checkpoint 的配对设计；未来真实评测必须沿用 `STATISTICAL_AUDIT` 的实验单位规则。
- **没有 LLM Agent 消费策略**：`strategy_config` 目前只是声明式规则；P1 需要由 `vha-agent`/Recovery 读取并记录实际触发。
- **记忆只是存储**：E0 `memory_note` 尚未接入检索与 prompt，也没有冲突消解/TTL 过期回收。
- **registry 无签名/权限系统**：本地单用户目录，P1 增加签名、append-only 外部审计或多用户权限。
- **无 E2/E3**：技能参数、课程/DR、训练 reward 仍必须人工审批的离线实验；E4 永不自动进化。