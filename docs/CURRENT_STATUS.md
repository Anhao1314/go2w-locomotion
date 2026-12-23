# Current research status

> **2026-12-23 快照** · 基于远程 `main`（翻新 Batch 1 已入库：架构 V3 / ADR-004 / 重写版 RESULTS / 统计审计 / `vha_core` / `go2w_paired_stats.py`）。
> 本页只描述**当前主线与待验证事项**，不替代冻结协议和原始证据；旧快照（2026-12-09，基于 `73ac9920`）见 git 历史。

## 主线一句话

研究自己的具身分层架构：**契约门控的可验证分层具身架构（工作名 VHA）**——每一层只提案、独立闸门裁决、失败向上升级恢复、所有裁决进证据平面。架构见 [ARCHITECTURE_V3](ARCHITECTURE_V3.md)；主线裁决见 [ADR-004](decisions/ADR-004-contract-gated-verifiable-hierarchy.md)。

## 研究区域状态

| 研究区域 | 状态与入口 |
| --- | --- |
| **架构主线** | V3 宪章 + ADR-004 已入库（`docs/ARCHITECTURE_V3.md`、`docs/decisions/ADR-004-*`）。L4/L3 原型在本地 `vhln-core`（待合入）；L1 参考实现为本仓 `vha_core`（23 单测通过）；L2/L0 已有实验证据。 |
| **结果总表** | 已重写：[RESULTS.md](RESULTS.md)（2026-12-23 版，含统计口径与局限）。 |
| **统计口径** | 已建立单一事实源：[STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md)。核心：分层 vs 单层 Fisher p=0.0476（n=5，边缘、对单种子敏感）；sequence 评估 n_eff≈1；泛化口径 MuJoCo 0/80 与 Isaac 40/80 并列。 |
| **Go2 平地序列** | 前期实验：5/5 vs 1/5 训练种子汇总；五种子逐 run 原始证据索引仍待补（Windows `logs/`）。 |
| **高层学习归因** | Oracle 与训练型 S1 均 20/20；不能独立归因规则与动作抽象；S1 的贡献是效率（步数 −5.4%）。 |
| **跨引擎 sim2sim** | 选定策略零改动迁移通过；阶段机 stop-hold 语义差异已记录（Isaac ~0.5 s vs MuJoCo 1 s，MuJoCo 更严格）。 |
| **鲁棒性与地形** | S2 侧推 100 N×0.5 s 0/20；载荷下退化；摩擦 0.3× 时方差增大；S2b 仅 smoke，训练无后续证据。 |
| **ROS 2** | 仿真 DDS 独立探针通过（582 条/流，前进 1.238 m，转向 +1.585 rad）；真机未验证。 |
| **数据集** | 规格、导出器冒烟；240 条正式采集/验收未确认。 |
| **Go2W Phase-1** | 冻结历史实验，不作为当前主线。 |
| **VLA（独立线）** | SmolVLA/LIBERO 探索，含负结果与测量波动（权威 50/100=0.50）；**不作为 Go2 毕设成果**。 |
| **证据面工具** | `go2w_paired_stats.py` 已入库 `scripts/`（纯标准库，`--selftest` 通过）；`vha_core` Trace JSONL 已入库；`legged-eval-rigor` v0.1.0 在本地未合并。 |
| **自进化 P0（Evolution 平面）** | ✅ 已入库 `docs/EVOLUTION_P0.md` + `rust/`（`vha-registry` + `vha-evolve`）：E0 记忆/E1 策略候选、失败聚类、Evolution Gate、审批/回滚；Rust 18 tests + Python 5 tests 通过；**仅在合成 reference fixture 上跑通机制，no real baseline-vs-candidate run yet；未接 MuJoCo/Isaac，也未让运行时消费 active artifact**。 |

## 当前优先事项（按 P0→P2）

### P0（Mac 可做，本周）

1. ✅ 已完成：架构 V3 + ADR-004 + 重写版 RESULTS / CURRENT_STATUS / STATISTICAL_AUDIT 入库。
2. ✅ 已完成：`vha_core` L1 参考实现 + 23 单测入库；`go2w_paired_stats.py` 入 `scripts/` 并接入 CI（selftest）。
3. ⏳ 待办：合入本地 `vhln-core`（L3/L4 原型）并与 L1 共享 Trace schema。
4. ✅ 已完成（2026-12-23）：自进化 P0 —— `rust/`（`vha-registry` + `vha-evolve`）实现 E0/E1 候选、失败挖掘、Evolution Gate、审批/回滚；真实证据只读适配器与合成 reference fixture 闭环。**未接真实仿真，不声称机器人结果**；详见 [`EVOLUTION_P0.md`](EVOLUTION_P0.md)。
5. ⏳ 待办（自进化 P1）：让 `vha-agent`/Recovery 读取 active `strategy_config`；真实 MuJoCo/Isaac 独立种子评测器输出 `vha.eval_report/v0.1`；记忆检索与 TTL；统计功效与多训练种子配对。

### P0（Windows 机，解锁后）

4. 补五训练种子 `evaluation.json`/run_config/checkpoint sha → `reports/evidence/training-seeds-2026-12-22/`。
5. 修 `locomotion/sim2sim/go2_env.py` sequence 随机源（初始关节扰动、观测/动作噪声、seed 化推力、body-frame 内连续几何），重测而不覆盖旧证据。
6. 跑 2×2 课程×DR 消融（每格 ≥5、建议 10 训练种子）与 G×R×T 门控/恢复实验；S2b 地形训练/评估。

### P1（文档对齐）

7. 重写 `README.en.md`、`docs/README.md`、`THESIS_OUTLINE.md`、`THESIS_EVIDENCE_REVIEW.md`。
8. 给历史文档（RESEARCH / ROADMAP / PLAN / PROGRESS / PROJECT_FLOW / ADR-001 / ARCHITECTURE_V2）加时间点横幅。

### P2（后续）

9. 论文/预印本骨架与文献核查；架构正式命名（VHA 为工作名）。
10. 统一 Trace schema 接入评测输出；恢复平面状态机实现。

## 本文件不声称

- 不声称五个训练种子已有入库原始 JSON 可核（待 E1 补齐）；
- 不声称 L1 VAL 已接入 MuJoCo/Isaac 闭环（当前只有 Python 参考 + 单测）；
- 不声称架构或分层/门控概念为首创（见 ARCHITECTURE_V3 §10）。