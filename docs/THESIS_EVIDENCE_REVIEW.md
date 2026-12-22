# 论文级证据口径与一致性检查

**2026-12-04 初版 · 2026-12-23 增量更新（不新增实验、不修改冻结协议与原始证据）**

本页用于开题答辩、论文写作与后续独立核验。审查基于仓库公开文档、统一训练器及选定的评测 JSON，未复跑模型训练，未完整审计全部原始日志。正式论文题目目前以开题 PPT《基于分层强化学习的四足机器人运动控制系统设计与实现》为准；是否改为架构导向题目仍是未决事项。历史文件中的“设计与仿真验证”保留为旧口径。

**2026-12-23 增量**：新增 [STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md) 作为统计口径单一事实源，新增架构主线 [ARCHITECTURE_V3.md](ARCHITECTURE_V3.md) + [ADR-004](decisions/ADR-004-contract-gated-verifiable-hierarchy.md)；结果与证据索引以 [RESULTS.md](RESULTS.md) 为准。

## 1. 结论台账

| 编号 | 论文可使用的表述 | 证据入口 | 限制 / 待办 |
| --- | --- | --- | --- |
| C1 | 特定四阶段任务中，分层 5/5、单层 1/5 个训练种子成功 | [RESULTS](RESULTS.md) · [早期 A/B 报告](../reports/training/l3_ab_comparison.md) | 早期报告只有 3 种子；需汇齐五种子的 run_config、训练曲线、冻结评估及 checkpoint 对应关系 |
| C2 | 规则直连冻结 S0 在相同序列评测中达到 20/20，训练型 S1 也为 20/20 | [Oracle JSON](../reports/evidence/s4-attribution-2026-11-16/sequence_oracle.json) · [分层 JSON](../reports/evidence/s4-sim2sim-2026-11-13/sequence_layered.json) | 474 vs 501 步，(501−474)/501≈5.39%；不能单独量化 S0 与规则各自的因果效应 |
| C3 | 选定分层策略在 MuJoCo 迁移评测 20/20 | [分层 JSON](../reports/evidence/s4-sim2sim-2026-11-13/sequence_layered.json) · [迁移说明](../locomotion/sim2sim/README.md) | 单一 checkpoint、阶段机语义不同；不等同于所有种子或实机 |
| C4 | 四种任务几何合计 80/80（含三种未见变体） | [RESULTS](RESULTS.md) · [泛化 JSON](../reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) | 不应称 80 条均为未见；仅限几何变体，不是复杂地形泛化 |
| C5 | 位置容差收紧至 0.05 m 时仍 20/20 | [证据索引](../reports/evidence/INDEX.md) · [容差扫描](../media/analysis/s4_tolerance_sweep.png) | 不能以此推断真机定位精度 |
| C6 | 100 N × 0.5 s 侧推测试未过门槛，0/20 无摔倒 | [实验协议及执行表](EXPERIMENT_DESIGN.md) · [扰动 JSON](../reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) | 域随机化重训尚待验证，不能将训练分布缺失当作已证明的唯一根因 |
| C7 | ROS 2 仿真闭环已通过独立探针验收 | [验收 JSON](../reports/evidence/ros2-r1-2026-11-13/probe_receipt.json) | 无真机验证；不代表 C++ 栈已接入闭环 |
| C8 | 自建轨迹数据集已有规格与导出器冒烟记录 | [DATASET](DATASET.md) · [历史进度](PROGRESS.md) | 240 条为计划采集范围；完整数据、校验和发布状态待证据确认 |
| C9 | L1 动作仲裁门有仓内 Python 参考实现 `vha_core`（四态裁决 + Trace JSONL），23 个标准库单测通过 | [`vha_core/README.md`](../vha_core/README.md) · [`vha_core/tests/`](../vha_core/tests/) | **未接 MuJoCo/Isaac 闭环**；无 C++ 状态机/pybind；阈值非实测标定；不含 RNID 与完整支撑多边形生成。不得表述为“已实现 VAL 系统” |
| C10 | 统计复核脚本 `scripts/go2w_paired_stats.py` 入库并通过内置 selftest；五训练种子索引模板入库 | [STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md) · [`scripts/go2w_paired_stats.py`](../scripts/go2w_paired_stats.py) · [`training-seeds-2026-12-22/`](../reports/evidence/training-seeds-2026-12-22/) | 五种子快速评估原始 `evaluation.json` 与 checkpoint sha 仍在 Windows 未入库 `logs/`；CSV 中成功标记为文档陈述值（`*_documented`），不是原始校验值 |

## 2. 统计口径

独立组 Fisher 双侧检验对应列联表：分层 [成功 5，失败 0]；单层 [成功 1，失败 4]，p≈0.047619。若相同编号训练种子构成配对实验，四对仅分层成功、零对仅单层成功、一对双成功，双侧精确 McNemar p=2×(1/2)^4=0.125。两种检验假设不同，应在论文中依据实验设计预先说明采用哪种，而非挑选显著结果。

20 个评估回合不是 20 个独立训练样本。100 次迭代是统一训练器的离散早停记录：每 50 次评估、连续两次完成率≥95%，并不证明首次达到阈值恰好发生于第 100 次。

### 2.1 2026-12-23 统计复核增量（以 [STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md) 为准）

- **三层实验单位**：训练种子（方法级独立单位，n=5/组）→ 选定 checkpoint 的冻结评估种子（E=0..19，嵌套重复测量）→ 几何/扰动条件（4×20 等，嵌套）。方法级推断必须回到训练种子层。
- **训练种子层的限定**：分层 5/5 的 Clopper-Pearson 95% CI 为 [0.478, 1.000]，单层 1/5 为 [0.005, 0.716]；率差 0.80 的 95% Newcombe CI 为 [0.193, 0.964]。Fisher p=0.0476 仅勉强过线：若单层再多 1 个成功种子（2/5），p 升至 0.1667。收敛迭代是 (50,100] 区间删失。
- **sequence 评估的行为层有效样本量 n_eff≈1**：`go2_env.py` 的 sequence reset 中，随机速度指令被阶段机 `command` 覆盖且不进入观测；seed 只改变初始全局位姿 (x,y,yaw)，而观测/动作/目标航点都是 body-frame 局部量。确定性 ONNX + MuJoCo 下，E=0..19 近似同一局部轨迹的刚体变换重放（layered 步数恒 474、single 恒 52；Oracle 终点误差约 1e-8 级）。因此 20/20 vs 0/20 的 McNemar p≈1.9×10⁻⁶ 与 CP 区间会夸大证据；只能表述为“20 个初始位姿变换下结局一致”，20/20 的 CP 95% 下界为 0.832、0/20 上界为 0.168。
- **泛化两套口径并列**：MuJoCo 选定 checkpoint 为 layered 80/80、single 0/80；Isaac 侧 `generalization.json` 为 layered 80/80、single 40/80（仅 −90° 右转两几何失败）。后端、checkpoint、几何集合不同，不能合并或互相替代；checkpoint 身份链（sha256）待补。
- **归因效率差**：Oracle 501 步 vs Trained S1 474 步，差值恒为 27（sd=0），不是从样本估计的均值；相对基数为 5.39%（Oracle 为基）或 5.70%（trained 为基），不应报告为 mean±CI 或声称统计显著。
- **E1–E7 审计项**（见 [STATISTICAL_AUDIT §5](STATISTICAL_AUDIT_2026-12.md)）：E1 五种子逐 run `evaluation.json` 缺失；E2 配对跨 4 个 commit 且多为脏树；E3 checkpoint 身份链（sha256）不完整；E4 两套泛化口径未并列；E5 sequence 评估 `n_eff≈1`、iid 推断失效；E6 旧 RESULTS 元数据/链接错配；E7 同一文档内口径不一致。E1–E4 需在 Windows 侧补齐，E5 需修随机源，E6/E7 已在本次翻新中修复。

## 3. 成本与公平性

[早期 A/B 报告 §4](../reports/training/l3_ab_comparison.md) 明示 S0 预训练约 1200 s，未计入分层序列预算。当前比较支持相同序列训练上限下的增量成本/训练可靠性分析，不能直接称从零训练总预算完全相同。论文应补充分层 S0 预训练的交互步数、墙钟、复用次数与调参预算，以及单层相应成本。

两组任务观测包含同样的规则指令；分层组额外通过预训练执行器引入动作抽象与运动先验。归因消融说明 S1 在当前任务并非成功所必需，但不能证明所有分层学习任务均不需要高层策略。

## 4. 开题材料与仓库对齐

| 项目 | 当前实现 | 未来研究 |
| --- | --- | --- |
| 平台 | Isaac Lab 2.7.0 / Isaac Sim 5.1；MuJoCo 3.11 | 地形阶梯和进一步迁移验证 |
| 模型 | Unitree Go2，12 关节 | 不将 Phase-1 Go2W 轮足结果混作本任务结果 |
| 策略 | S2 规则 + S1 连续速度 PPO + S0 冻结 PPO | 显式步态模式、联合微调 |
| 数据 | 在线交互 rollout；另有轨迹数据集规格 | 正式导出、完整性校验、版本归档 |
| 地形 | 平地；轻地形冒烟通过 | 轻地形多种子训练、楼梯、鲁棒性 |
| 硬件 | 仓库记录 RTX 5060 Ti 16 GB | 不把硬件配置等同于已完成训练 |
| 论文 | 开题阶段，已有前期实验 | 相关工作系统核实、全文撰写、验收 |

## 5. 文档分层与后续修复

- 首页及英文首页为展示入口；活跃口径入口为 [CURRENT_STATUS](CURRENT_STATUS.md)、[ARCHITECTURE_V3](ARCHITECTURE_V3.md)、[STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md)、[RESULTS](RESULTS.md)；原始 JSON 与历史报告优先用于证据追溯。
- [PROGRESS](PROGRESS.md) 及三种子 A/B 报告包含历史时点记录，不直接覆盖；[THESIS_OUTLINE](THESIS_OUTLINE.md) 已于 2026-12-23 对齐五种子与统计审计口径，历史三种子报告仍只作追溯。
- 架构主线 V3 + ADR-004 + `vha_core` 已入库；`vhln-core` 与 `legged-eval-rigor` 仍未并入主仓，论文中提及须标注“独立原型/未并入”，不得写成本仓已实现。
- 冻结实验协议不得为了叙事而追溯修改；补充实验应记录新版本及偏差。
- 完整文献缺口需有可复核检索范围、纳排标准与逐篇对照；当前仅表述为本研究拟补充的受控证据。
- 核验五种子原始材料、数据集发布情况、完整链接和图表种子覆盖，再将“前期结果”升级为论文定稿结论。
