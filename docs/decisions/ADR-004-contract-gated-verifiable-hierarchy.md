# ADR-004：以「契约门控的可验证分层具身架构」为唯一研究主线（取代 ADR-001）

- 状态：**已接受（2026-12-23 入库 `main`）**
- 日期：2026-12-23
- 关联：`docs/ARCHITECTURE_V3.md`、`docs/STATISTICAL_AUDIT_2026-12.md`、`docs/RESULTS.md`、`docs/decisions/ADR-001-*`

## 背景

仓库内同时存在三种互斥的主线表述：

1. `docs/RESEARCH.md`（2026-10-23）：主线为「分层 vs 单层 A/B」，仲裁层降为层间约束子研究；
2. `docs/decisions/ADR-001`（2026-10-23）：主线改为「可验证仲裁层的架构验证」；
3. 2026-12-23 重设计 README：**契约门控的可验证分层具身架构**（工作名 VHA）。

三者并存导致：读者从 README 进入 RESEARCH/ADR，会看到相反口径；12 月统计复核（`STATISTICAL_AUDIT_2026-12.md`）未被纳入单一事实源；`ARCHITECTURE_V2` 的 L1 VAL 承诺与仓库实物（仅 kinematics/model 片段）落差大。仓库 owner 已明确：**目标是研究出自己的具身分层架构**，评测工具、统计与 `vhln-core` 应是该架构的子系统或证据平面，而非最终主线。

## 决策

1. **唯一主线**：以「契约门控的可验证分层具身架构」为研究主线。元模式为
   `Proposal_l → Contract_l → Gate_l → Verdict_l → {Forward | Repair | Clamp | Recover-upward} → Evidence_l`。
2. **层与平面**：
   - L4 意图/任务规划（只提案）→ L3 任务接地门（`accept/repaired/reject`）→ L2 行为技能（S2 阶段机 + S1）→ L1 动作仲裁门（`ALLOW/CLAMP/FALLBACK/HALT`）→ L0 冻结运动底座；
   - Recovery 平面（跨层恢复与升级）与 Evidence 平面（统一 Trace + 正确单位统计 + 证据索引）为一等公民；
   - `vhln-core` 承担 L3/L4 原型；L1 VAL 以 `ARCHITECTURE_V2.md` 为详细设计、以本仓 `vha_core` 为 Python 参考实现；评测审计归 Evidence 平面。
3. **历史文档定位**：
   - `docs/ARCHITECTURE_V2.md`：保留为 L1 详细设计参考，不再单独代表主线；
   - `docs/RESEARCH.md`、`docs/ROADMAP.md`、`docs/PLAN.md`、`docs/PROGRESS.md`、`docs/PROJECT_FLOW.md` 与 `ADR-001`：加「历史文档 / 已被 V3 取代」横幅，不再作为当前口径；
   - 旧结果数字不重写、不追溯修改；需要修订时新增更正说明并指向证据。
4. **统计口径**：采用 `STATISTICAL_AUDIT_2026-12.md` 的三层实验单位（训练种子 / 冻结评估种子 / 几何与扰动条件）；方法级推断以训练种子为单位；`RESULTS.md` 以该审计为统计附注来源。
5. **落地顺序**：
   - Mac 阶段：V3 宪章 + ADR-004 + 重写 `CURRENT_STATUS`/`RESULTS`/`STATISTICAL_AUDIT` + L1 参考实现与单测 + 合并 `vhln-core` 与统计脚本 + 英文首页/导航/论文大纲对齐；
   - Windows/RTX 阶段：五训练种子原始证据补齐、sequence 随机源修复、G×R×T 与 2×2 消融、S2b 训练评估。

## 后果

- **正面**：消除 README 与 docs 的叙事冲突；所有组件各归其位（架构 vs 证据平面）；L1 有可运行、可单测的参考实现，Mac 阶段即可推进。
- **代价**：需对旧文档批量加横幅/重写；部分旧表述（如"统计显著"、"VLA 主表"）需要更正；`ARCHITECTURE_V2` 的 VAL 交付清单被明确标记为未完成，短期看起来更"空"，但口径真实。
- **未决**：架构正式命名（VHA 为工作名）；论文/毕设题目是否改为架构导向；`vhln-core` 与 `legged-eval-rigor` 是并入主仓还是独立仓发布。

## 后续动作

- [x] 合并 `ARCHITECTURE_V3.md` 与本文（2026-12-23）；
- [x] 重写 `docs/README.md`、`README.en.md`、`THESIS_OUTLINE.md`（2026-12-23 同步）；
- [x] 给历史文档加时间点横幅（ROADMAP / PLAN / PROGRESS / PROJECT_FLOW / ADR-001 / ARCHITECTURE_V2）；
- [x] 将 `vha_core`、`go2w_paired_stats.py` 入库并接入 CI；
- [ ] 将 `vhln-core` 合入主仓（L3/L4 原型）；
- [x] 完成 `ARCHITECTURE_V2.md` §9 成功判据前，不引用其未实现交付物为"已交付"（各文档已标注未闭环）。
