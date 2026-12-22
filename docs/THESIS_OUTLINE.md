# 毕设论文骨架：章节 ↔ 仓库资产映射

> 用途：写作期的导航图。每章列出：本章回答什么问题、素材来源（文档/证据/图表）、当前完备度。
> 写正文时按此图取材，避免遗漏与重复。
> 数据一律以 [RESULTS.md](RESULTS.md)（单一事实源）为准；统计表述以 [STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md) 为准；
> 引用数字必须能在 `reports/evidence/` 找到原始 JSON。

**最后更新：2026-12-23（对齐架构 V3 / 统计审计 / Batch 1-2 翻新）**

> 说明：正式论文题目目前以开题《基于分层强化学习的四足机器人运动控制系统设计与实现》为准；
> 是否改为架构导向题目（如“可验证分层具身架构”）仍为**未决事项**，需与导师确认，本页不擅自改题。

---

## 论文标题（开题口径，改题待确认）

**基于分层强化学习的四足机器人运动控制系统设计与实现**

## 摘要要点（150–200 字模板，数字按 2026-12-23 口径）

端到端 RL 在四足单技能上成熟，但长程多阶段任务存在异质奖励与失败不可归因两个困难；文献缺受控对照。本文设计 S2 规则层 + S1 指令策略 + S0 运动策略的分层系统，并以同任务级观测、同序列训练上限的单层系统为对照，在预注册协议（5 训练种子 × 20 冻结评估种子）下完成：① 受控对比（分层 5/5 vs 单层 1/5，独立组 Fisher p≈0.0476，n=5 边缘且对单种子敏感；配对 McNemar p=0.125 仅作参考；收敛 100 迭代 vs 450/永不）；② 三臂归因消融（规则层直连即 100%——当前任务中高层学习并非成功所必需，动作抽象与规则先验各自贡献尚未独立分离）；③ 零改动跨引擎验证（更严语义下 20/20，但 sequence 评估 n_eff≈1，只作机制证据）与精度轴（判据收紧 6 倍不塌）；④ 鲁棒性三轴与反直觉发现。全部结论附证据链与证伪记录。

---

## 研究思想与演进素材

写作前阅读 [RESEARCH_JOURNEY.md](RESEARCH_JOURNEY.md)，将“原始问题 → 早期失败 → 分层假设 → 受控实验 → 消融修订 → 有效性边界 → 架构主线（VHA）”作为绪论和讨论章节的叙事主线。Phase-1 与 VLA 属于历史与延伸素材，不作为 Go2 主实验的直接证据。当前研究纲领见 [RESEARCH.md](RESEARCH.md)，架构宪章见 [ARCHITECTURE_V3.md](ARCHITECTURE_V3.md)。

## 第 1 章 绪论

**回答**：为什么做这个题。

| 素材 | 来源 |
|---|---|
| 背景两段（并行 RL 成熟 / 长程任务两困难） | [proposal.md](thesis/proposal.md) §1（已起草）|
| 研究缺口（文献无受控对照） | proposal §1.2 + [RESEARCH.md](RESEARCH.md) |
| 贡献列表候选与新颖性边界 | [ARCHITECTURE_V3 §10](ARCHITECTURE_V3.md) + [RESEARCH.md](RESEARCH.md) Claim Ledger |

**完备度**：🟡 80%（补：国内研究现状段落；贡献列表需按“架构主线”重写，避免与旧 C1–C5 冲突）

## 第 2 章 相关工作

**回答**：别人做到哪、缺口在哪。

| 主题线 | 素材 |
|---|---|
| 并行 RL 运动控制 | proposal §2.1（Hwangbo/Rudin/WTW，文献已列 16 篇）|
| 分层 RL 理论 | proposal §2.2（Options/Option-Critic/Feudal）|
| 具身记忆与目标条件（延伸线） | [MORA_RESEARCH.md](MORA_RESEARCH.md) §2026-11-20 |
| 安全过滤/门控与运行时验证（新增架构章需要） | [ARCHITECTURE_V3 §10](ARCHITECTURE_V3.md)、`docs/notes/`（需补针对性新颖性核查） |
| 缺口陈述 | [RESEARCH.md](RESEARCH.md) |

**完备度**：🟡 65%（补：架构/门控/恢复文献核查；MoRA 段落按 11-20 调研节重写；GIFT/Long-VLA 引用格式化）

## 第 3 章 系统设计（方法）

**回答**：系统怎么设计的、为什么这么设计。

| 小节 | 素材 |
|---|---|
| 3.1 分层架构（S2/S1/S0 + 对照单层） | [README](../README.md) 系统组成图 + [ARCHITECTURE.md](ARCHITECTURE.md) |
| 3.2 任务设计（四阶段 + 判据 + 为什么平地盲感知） | [RESEARCH.md](RESEARCH.md) + [EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) |
| 3.3 关键设计决策 | mdp/__init__.py 模块 docstring（闭环指令/漂移判据的失败修复史）|
| 3.4 评估协议（预注册/冻结种子/因子库/门禁） | [EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) + [FACTORS.md](FACTORS.md) + [METHOD.md](METHOD.md) |
| 3.5 架构 V3 契约门控（可选，若改题则前置） | [ARCHITECTURE_V3.md](ARCHITECTURE_V3.md) + [`vha_core/`](../vha_core/README.md) |

**完备度**：🟢 85%（补：把"设计决策的失败修复史"从代码注释提升为正文叙述；3.5 取决于是否改题）

## 第 4 章 受控对比实验（核心章）

**回答**：C1——分层 vs 端到端，差异多大、在何种假设下可辩护。

| 小节 | 素材 |
|---|---|
| 4.1 实验设置（5 种子 × 20 冻结种子、协议） | [EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) + 各 run 的 run_config.json |
| 4.2 主结果表（成功率/收敛迭代） | [l3_ab_comparison.md](../reports/training/l3_ab_comparison.md) §0（历史 n=3）+ [RESULTS](RESULTS.md) 五种子汇总；原始材料索引见 [seed_index.csv](../reports/evidence/training-seeds-2026-12-22/seed_index.csv) |
| 4.3 统计检验（Fisher p≈0.0476 + CP/敏感性；配对 McNemar 仅参考） | [STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md) · [THESIS_EVIDENCE_REVIEW §2](THESIS_EVIDENCE_REVIEW.md) |
| 4.4 失败归因（四种死法 + 阶段到达率） | l3_ab §2 + [RESULTS.md](RESULTS.md) 行 1 |
| 4.5 方法论注脚（只跑单种子的两个错误结论；n_eff≈1 审计） | l3_ab §0 注脚 + [STATISTICAL_AUDIT §3](STATISTICAL_AUDIT_2026-12.md) |
| 4.6 收敛迭代的删失口径（(50,100] 区间，不是首次达到阈值） | [THESIS_EVIDENCE_REVIEW §2](THESIS_EVIDENCE_REVIEW.md) |

**完备度**：🟡 80%（待核齐五种子原始训练与评估记录、checkpoint 身份链，补齐后可定稿）

## 第 5 章 归因消融（核心章之一）

**回答**：C2——收益归属哪一层。

| 小节 | 素材 |
|---|---|
| 5.1 三臂设计（Trained S1 / Oracle / Zero） | [RESULTS.md](RESULTS.md) 归因定案节 + [RESEARCH.md](RESEARCH.md) |
| 5.2 结果（规则直连 = 100%，S1 仅效率） | [RESULTS.md](RESULTS.md) 归因定案节 |
| 5.3 与 MoRA 内化主张的关系 | [MORA_RESEARCH.md](MORA_RESEARCH.md) §11–12 |
| 5.4 意义：接口设计 > 高层学习（在该任务类上） | Oracle 消融的讨论 |

**完备度**：🟢 90%（数据全齐；注意步数差恒定 27（sd=0），不能做配对 t 检验）

## 第 6 章 跨引擎验证与精度分析

**回答**：C3——结论跨引擎成立吗、判据虚不虚。

| 小节 | 素材 |
|---|---|
| 6.1 零改动迁移（ONNX + SHA-256） | [sim2sim/README.md](../locomotion/sim2sim/README.md) |
| 6.2 语义差异 caveat（0.5s vs 1s，移植更严） | sim2sim README 已知差异节 |
| 6.3 精度轴（容差 6× 扫描） | RESULTS 行 3b + [s4_tolerance_sweep.png](../media/analysis/s4_tolerance_sweep.png) |
| 6.4 评估有效性边界（sequence 20 集 n_eff≈1） | [STATISTICAL_AUDIT §3](STATISTICAL_AUDIT_2026-12.md) |

**完备度**：🟢 90%（补：明确 20/20 的条件性，不作 iid 显著性主张）

## 第 7 章 泛化与鲁棒性

**回答**：C4——没见过的场景行不行、扰动下稳不稳。

| 小节 | 素材 |
|---|---|
| 7.1 未见几何（MuJoCo 80/80 vs 0/80；Isaac 80/80 vs 40/80 并列） | RESULTS 行 5–6 + generalization_cost 图 |
| 7.2 鲁棒性三轴（推力❌/载荷⚠️/摩擦⚠️） | RESULTS 行 7–8c + s2_failure_window 图 |
| 7.3 S2b 地形阶梯（仅 smoke，训练/评估无后续证据） | [EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) 执行状态表 + s2b_terrain_preview |

**完备度**：🟡 75%（S2b 无训练结果；两套泛化口径需显式区分）

## 第 8 章 部署链路（ROS2）与延伸（VLA）

**回答**：系统能不能跑起来、思想能不能延伸。

| 小节 | 素材 |
|---|---|
| 8.1 ROS2 仿真 DDS 闭环（ROS-R1） | [go2_bridge README](../ros2/go2_bridge/README.md) + probe_receipt |
| 8.2 VLA 延伸：0.50 基线 + 七杠杆证伪 | [vla/README.md](../vla/README.md) + [RESULTS.md](RESULTS.md) §二 |
| 8.3 证伪的方法论价值 | RESULTS 未解问题节 + [METHOD.md](METHOD.md) |

**完备度**：🟢 85%（明确 ROS2 仅仿真；VLA 不作为 Go2 毕设成果）

## 第 9 章 可验证分层具身架构（V3，在研/设计章）

**回答**：如何把“分层”从模型结构提升为可验证、可恢复、可归因的架构协议；当前实现到哪一步。

| 小节 | 素材 |
|---|---|
| 9.1 元模式：Proposal→Contract→Gate→Verdict→Recovery→Evidence | [ARCHITECTURE_V3](ARCHITECTURE_V3.md) §2–5、[ADR-004](decisions/ADR-004-contract-gated-verifiable-hierarchy.md) |
| 9.2 L3 任务接地门与 L4 规划（工作名 VHLN） | ARCHITECTURE_V3 §4；本地 `vhln-core`（未并入，需标注） |
| 9.3 L1 动作仲裁门 `vha_core` 参考实现 | [`vha_core/README.md`](../vha_core/README.md)（四态、23 单测、未接闭环） |
| 9.4 Recovery 与 Evidence 平面 | ARCHITECTURE_V3 §6–7；[STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md)；[go2w_paired_stats.py](../scripts/go2w_paired_stats.py) |
| 9.5 可检验假设 H1–H3 与最小实验设计 G×R×T | ARCHITECTURE_V3 §8–9（未执行） |
| 9.6 新颖性边界与文献核查 | ARCHITECTURE_V3 §10（不声称首创分层/门控/恢复） |

**完备度**：🟡 50%（设计与 L1 参考实现可写；H1/H2 实验未做；`vhln-core` 未并入；是否作为论文主体待定题）

## 第 10 章 结论与展望

| 素材 |
|---|
| 结论三句（可靠性+效率、归因、跨引擎；附统计边界）——[RESULTS.md](RESULTS.md) 摘要改写 |
| 架构展望（V3 的 H1/H2/H3 与 Windows/RTX 实验）——[ARCHITECTURE_V3](ARCHITECTURE_V3.md) §8–11 |
| 局限六条——[RESULTS.md §三](RESULTS.md) + [THESIS_EVIDENCE_REVIEW](THESIS_EVIDENCE_REVIEW.md) |

**完备度**：🟢 85%（架构展望需按最终定题调整）

---

## 附录清单

| 附录 | 素材 |
|---|---|
| A 实验协议全文 | [EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) |
| B 因子库 | [FACTORS.md](FACTORS.md) |
| C 证据清单 | [reports/evidence/INDEX.md](../reports/evidence/INDEX.md) |
| D 超参数与版本 | 各 run 的 run_config.json（依赖版本/命令行/git SHA） |
| E 统计审计与复现命令 | [STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md)、[`scripts/go2w_paired_stats.py`](../scripts/go2w_paired_stats.py) |
| F L1 参考实现与 Trace | [`vha_core/README.md`](../vha_core/README.md)（23 单测） |
| G 五训练种子索引（模板） | [`reports/evidence/training-seeds-2026-12-22/seed_index.csv`](../reports/evidence/training-seeds-2026-12-22/seed_index.csv) |

---

## 写作纪律（从本仓库方法论直接继承）

1. **每个数字必须能溯源**到 `reports/evidence/` 的 JSON——写作时逐条对照 [RESULTS.md](RESULTS.md) 的证据列；
2. **统计表述按 [STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md)**：独立单位是训练种子；报告效应量 + 精确区间 + 敏感性；不得只报 p 值；sequence 评估（n_eff≈1）只作机制证据，不宣称 iid 显著；
3. **负结果照写**：S2 推力 0/20、技能条件化证伪、目标图像证伪——每个附机制解释；
4. **"MoRA-inspired"措辞**：对方无公开论文，不构成复现（MORA_RESEARCH.md §0 分级）；
5. **限定诚实**：平地盲感知主任务、n=5、单卡、无真机、L1 未闭环、vhln-core 未并入——写在局限章，不藏在脚注；
6. **两套泛化口径并列**：MuJoCo 0/80 与 Isaac 40/80 不是同一 checkpoint/后端，不能合并成单一数字。

## 完备度总览

| 章 | 完备度 | 缺口 |
|---|---|---|
| 1 绪论 | 🟡 80% | 国内现状段；贡献列表按架构主线重写 |
| 2 相关工作 | 🟡 65% | 门控/恢复文献核查 + MoRA 段 + 新文献格式化 |
| 3 系统设计 | 🟢 85% | 决策史叙述；3.5 取决于是否改题 |
| 4 受控对比 | 🟡 80% | 五种子原始 evidence/checkpoint 身份链 |
| 5 归因消融 | 🟢 90% | — |
| 6 跨引擎 | 🟢 90% | — |
| 7 泛化鲁棒 | 🟡 75% | S2b 无训练结果；泛化口径区分 |
| 8 部署+延伸 | 🟢 85% | — |
| 9 架构 V3（在研） | 🟡 50% | H1/H2 实验、vhln-core 合入、定题 |
| 10 结论展望 | 🟢 85% | 随定题调整 |

**结论：主实验与迁移证据可写；五种子原始索引、正式数据集验收、地形/扰动实验、架构闭环实验仍缺，不能视为全部数据就绪。**