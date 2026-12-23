# 文档索引

[返回首页](../README.md) · [当前研究状态](CURRENT_STATUS.md) · [架构 V3](ARCHITECTURE_V3.md) · [协作规范](../AGENTS.md)

> 最后整理：**2026-12-23**（翻新批次 1/2 入库后）。
> 阅读顺序：当前状态 → 架构 V3 / ADR-004 → 统计审计 → 结果总表 → 论文大纲/证据审查。
> 状态标记：🟢 活跃 ｜ 🟡 参考/部分 ｜ 🧊 冻结 ｜ 📜 历史（已被取代，仅追溯）

## 一、当前主线（2026-12-23）

| 文档 | 内容 |
| --- | --- |
| [CURRENT_STATUS.md](CURRENT_STATUS.md) | **当前状态单一入口**：主线、各研究区域状态、P0–P2 优先事项、明确不声称的内容 |
| [ARCHITECTURE_V3.md](ARCHITECTURE_V3.md) | **架构宪章（工作名 VHA）**：L4→L0 五层 + Recovery/Evidence 平面、统一元模式、H1–H3、最小实验设计、新颖性边界 |
| [decisions/ADR-004](decisions/ADR-004-contract-gated-verifiable-hierarchy.md) | **主线裁决**：以契约门控的可验证分层具身架构为唯一主线，取代 ADR-001 |
| [STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md) | **统计审计**：三层实验单位、Fisher/McNemar/CP/敏感性、sequence `n_eff≈1` 机制、E1–E7 待补清单 |
| [RESULTS.md](RESULTS.md) | **结果总表（单一事实源）**：Go2 主线、VLA 独立线、已知局限与复现命令；数字可回溯 `reports/evidence/` |
| [RESEARCH.md](RESEARCH.md) | **研究纲领**：总问题、RQ1–RQ3、已有证据边界、Claim Ledger |
| [THESIS_OUTLINE.md](THESIS_OUTLINE.md) | 论文骨架：章节 ↔ 仓库资产映射，含架构主线章节草案 |
| [THESIS_EVIDENCE_REVIEW.md](THESIS_EVIDENCE_REVIEW.md) | 结论—证据台账 C1–C10、统计口径、成本、开题对齐与后续修复 |
| [EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) | **M1/M2 预注册实验协议 v1.0（2026-10-22 冻结）**：问题、冻结种子与指标、阈值、场景阶梯、基线；变更记 changelog |
| [EXPERIMENT_DATA.md](EXPERIMENT_DATA.md) | 实验数据记录与论文证据协议：一次 run 保存什么、每类数据支持什么结论 |
| [METHOD.md](METHOD.md) | 量化方法论八步流程与使用检查清单 |
| [FACTORS.md](FACTORS.md) | 49 个可计算因子的定义、层级、单位、方向、阈值与数据来源（由 `analysis/factors.py` 生成） |
| [DATASET.md](DATASET.md) | 轨迹数据集规格 v1（240 条为计划采集规模；正式验收待确认） |

## 二、核心实现与证据面

| 入口 | 内容 |
| --- | --- |
| [`vha_core/README.md`](../vha_core/README.md) | **L1 动作仲裁门参考实现**：`ALLOW/CLAMP/FALLBACK/HALT`、Trace JSONL、23 个纯标准库单测（未接 MuJoCo/Isaac） |
| [EVOLUTION_P0.md](EVOLUTION_P0.md) · [`rust/README.md`](../rust/README.md) | **自进化 P0（E0/E1）**：`vha-registry` 内容寻址/审批/回滚 + `vha-evolve` 失败挖掘/提案/Evolution Gate；合成 fixture 机制验证与真实证据适配器（**不是机器人实验证据**） |
| [`scripts/go2w_paired_stats.py`](../scripts/go2w_paired_stats.py) | **统计复核脚本**：Fisher 精确、McNemar 精确、Clopper-Pearson、Wilson、Newcombe；`--selftest`；区分训练种子 / 评估种子 / 几何条件 |
| [`reports/evidence/training-seeds-2026-12-22/`](../reports/evidence/training-seeds-2026-12-22/) | 五训练种子索引模板（文档陈述值 + 权威列待 Windows 原始 `evaluation.json` 补齐说明） |
| [`scripts/README.md`](../scripts/README.md) | 训练、评估、取证、统计与辅助脚本导航 |
| [`reports/evidence/INDEX.md`](../reports/evidence/INDEX.md) | 原始证据 JSON 索引 |
| [decisions/README.md](decisions/README.md) | ADR 索引：ADR-001（历史）→ ADR-004（当前主线） |
| [ARCHITECTURE_V2.md](ARCHITECTURE_V2.md) | 📜 L1 VAL 原始详细设计（C++17 / pybind / RNID 计划）；保留为参考，不再单独代表主线 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 🧊 Phase-1 分层控制架构与仓库布局契约 |

## 三、研究脉络与调研笔记

- [RESEARCH_JOURNEY.md](RESEARCH_JOURNEY.md)：从 Go2W 导航、MoRA 抽象、Go2 受控实验到归因与架构主线的历史叙事。
- [notes/training-efficiency.md](notes/training-efficiency.md)：训练效率调研与算力基线。
- [notes/literature-survey.md](notes/literature-survey.md)：开题文献清单（六条主题线 + 2023–2026 增补）。
- [notes/recent-papers-2023-2026-data-practices.md](notes/recent-papers-2023-2026-data-practices.md)：分层 RL、评估/记录惯例与数据集格式调研。
- [notes/deepseek-architecture-notes.md](notes/deepseek-architecture-notes.md)：DeepSeek 2026 架构调研笔记。
- [thesis/proposal.md](thesis/proposal.md)：毕业设计开题报告底稿（正式题目以开题为准；是否改题待确认）。
- [journal/](journal/)：每日日志。

## 四、历史计划与进度（📜 已被 V3 取代，仅追溯）

| 文档 | 历史定位 |
| --- | --- |
| [PLAN.md](PLAN.md) | 2026-10-24 执行计划（以“分层 vs 单层 A/B”为主线） |
| [PROGRESS.md](PROGRESS.md) | 2026-10-28 进度快照 |
| [ROADMAP.md](ROADMAP.md) | 2026 Q4 路线图 |
| [PROJECT_FLOW.md](PROJECT_FLOW.md) | 项目全流程与阶段叙事 |
| [decisions/ADR-001](decisions/ADR-001-arbitration-layer.md) | 旧主线“可验证仲裁层架构验证”，已被 ADR-004 取代 |

## 五、Phase-2：Go2 关节级 locomotion（🟢 活跃，代码在 [`locomotion/`](../locomotion/README.md)）

| 文档/区域 | 内容 |
| --- | --- |
| [`locomotion/sim2sim/README.md`](../locomotion/sim2sim/README.md) | S4 Sim-to-Sim（零策略改动 Isaac→MuJoCo，双门 PASS，stop-hold 语义差异） |
| [`ros2/go2_bridge/README.md`](../ros2/go2_bridge/README.md) | ROS 2 真 DDS 仿真闭环（ROS-R1 PASS；真机未验证） |
| [`vla/README.md`](../vla/README.md) | **独立 VLA 线**（SmolVLA/LIBERO，含负结果；不属于 Go2 毕设成果） |
| [`locomotion/baselines/convex_mpc/README.md`](../locomotion/baselines/convex_mpc/README.md) | C1 凸 MPC 接入位（待许可审查） |
| [MORA_TRAIN.md](MORA_TRAIN.md) · [MORA_RESEARCH.md](MORA_RESEARCH.md) | MoRA 训练 runtime 接口与架构调研 |

## 六、Phase-1：Go2W 轮足导航（🧊 冻结归档）

以下文档正文保持原样，不随 Phase-2 回写重释。

### 研究与结果
- [PHASE1_REPORT.md](PHASE1_REPORT.md)：Phase-1 完整研究报告（2026-10-22 归档）
- [EXPERIMENTS.md](EXPERIMENTS.md)：Phase-1 实验总览与结论
- [INTEGRITY_UPGRADE.md](INTEGRITY_UPGRADE.md)：`navigation-integrity-v1` 完整性升级
- [PORTFOLIO_VALIDATION.md](PORTFOLIO_VALIDATION.md) · [VALIDATION.md](VALIDATION.md)
- [MVP.md](MVP.md)：历史跨引擎 MVP（已被 V2 取代）

### C++ S0 控制栈
- [CONTROL_DESIGN.md](CONTROL_DESIGN.md) · [CPP_STACK_PROTOCOL.md](CPP_STACK_PROTOCOL.md) · [CPP_ROS2_ARCHITECTURE.md](CPP_ROS2_ARCHITECTURE.md) · [CALIBRATION.md](CALIBRATION.md)

### 运行与复现
- [USAGE.md](USAGE.md) · [WINDOWS_TRAINING.md](WINDOWS_TRAINING.md) · [WINDOWS_NATIVE.md](WINDOWS_NATIVE.md) · [LIVE_SYNC.md](LIVE_SYNC.md)

## 七、文件导航

[训练脚本](../scripts/README.md) · [证据与报告](../reports/README.md) · [轨迹数据](../data/README.md) · [媒体](../media/README.md) · [模型资产](../models/README.md) · [分析](../analysis/README.md) · [测试](../tests/README.md) · [MoRA](../mora/README.md) · [Phase-1 RL](../rl/README.md) · [vha_core](../vha_core/README.md)

## 八、阅读路径建议

- **5 分钟了解当前主线**：[CURRENT_STATUS](CURRENT_STATUS.md) → [ARCHITECTURE_V3](ARCHITECTURE_V3.md) → [STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md) → [RESULTS](RESULTS.md)
- **写论文/答辩**：[THESIS_OUTLINE](THESIS_OUTLINE.md) → [THESIS_EVIDENCE_REVIEW](THESIS_EVIDENCE_REVIEW.md) → [RESULTS](RESULTS.md) → 原始 JSON
- **审查证据链**：[STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md) → [EXPERIMENT_DATA](EXPERIMENT_DATA.md) → `reports/evidence/`
- **参与架构实现**：[ARCHITECTURE_V3](ARCHITECTURE_V3.md) → [`vha_core/README.md`](../vha_core/README.md) → [`locomotion/README.md`](../locomotion/README.md)
- **回放工作过程**：[journal/](journal/) → [decisions/](decisions/)