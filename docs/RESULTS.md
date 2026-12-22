# 结果总表（单一事实源）

本文件是**唯一权威的结果清单**。表格里每个数字都应能在 [`reports/evidence/`](../reports/evidence/)
或 [`reports/training/`](../reports/training/) 找到对应原始文件；`logs/` 不入库，可验证证据以入库副本为准。

- 最后更新：**2026-12-23**（翻新重写版；旧版 2026-11-15 的数值全部保留，但统计口径重新表述）
- 判据来源：[EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md)（2026-10-22 预注册 v1.0）+ [STATISTICAL_AUDIT_2026-12.md](STATISTICAL_AUDIT_2026-12.md)
- 状态含义：✅ 过门槛 / 🟡 带限定通过（边缘或仅机制证据）/ ⚠️ 部分退化 / ❌ 未过门槛（负结果，留档）/ 🚧 未完成 / 🔧 工程结论
- **统计阅读约定**：方法级推断以训练种子为独立单位；冻结评估 E=0..19 是嵌套重复测量，sequence 任务下行为层 n_eff≈1（见 STATISTICAL_AUDIT §3）。20、80 不是独立训练样本数。

---

## 一、机器狗主线（Isaac Lab → MuJoCo）

| # | 实验 | 判据（预注册） | 结果 | 状态 | 证据 |
|---|---|---|---|---|---|
| 1 | **L3 分层 vs 单层 A/B**（**5 训练种子** × 冻结 E=0..19） | 分层成功率 > 单层 | **训练种子层**：分层 **5/5**（早停评估点 100 iter，区间 (50,100]）、单层 **1/5**（450 iter），4 种子跑满 1500 iter 全败。独立组 Fisher 双侧 **p=0.0476**（95% CP 区间：分层 [0.478,1.000]、单层 [0.005,0.716]；率差 0.80 的 95% CI [0.193,0.964]）；配对 McNemar **p=0.125**（不一致对仅 4 个，且 A/B 为独立进程无 CRN，配对前提不足，仅参考）。敏感性：单层再多 1 个成功种子（2/5）→ Fisher **p=0.167**。**冻结评估层**（单对选定 checkpoint）：MuJoCo **20/20 vs 0/20**（474 vs 52 步；单层阶段 0 摔倒）；sequence 评估 seed 仅改变初始全局位姿、局部轨迹确定性重放（**n_eff≈1**），该层只作机制/可复现性证据，不作 iid 显著性推断。三个失败种子三种死法（到达率可归因） | 🟡 训练层边缘显著（n=5 敏感）；评估层为机制对照 | [STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md)、[l3_ab_comparison.md](../reports/training/l3_ab_comparison.md)、[reports/training/](../reports/training/) |
| 2 | **S4 速度跟踪**（Isaac 策略零改动 → MuJoCo） | `vx_rmse ≤ 0.15` | **0.0773 ± 0.0285**（20 种子）；wz_rmse 0.1391 ± 0.0691；fall 0.05 | ✅ | [`velocity_s0.json`](../reports/evidence/s4-sim2sim-2026-11-13/velocity_s0.json) |
| 3 | **S4 四阶段序列（分层）** | 成功率 `≥ 0.90` | **20/20 = 1.00**；平均 474 步（20 集恒定）；4 阶段到达率均 1.0；fall 0 | ✅（机制/可复现性证据，非独立抽样） | [`sequence_layered.json`](../reports/evidence/s4-sim2sim-2026-11-13/sequence_layered.json) |
| 3b | **S4 序列精度轴**（位置容差 0.30 → 0.05 m，分层，20 种子） | 收紧判据后成功率不塌 | **6 档全部 20/20**；终点误差 0.232 → **0.036 m**；完成步数 474 → 517（+9%，20 集同档内仍恒定） | ✅ 判据不虚（跨档位有分辨率） | [reports/analysis/](../reports/analysis/)（见容差扫描图表） |
| 3c | **S4 归因消融**（Oracle：规则指令直连冻结 S0，跳过 S1；20 种子） | 分离"规则先验"与"S1 学习"的贡献 | Oracle **20/20 = 1.00**（501 步）vs Trained S1 **20/20**（474 步）；未见几何 Oracle **80/80**；Zero 对照 **0/20**（sanity 通过） | ✅ 定案：成功率来自规则先验 + 动作抽象；S1 学习只贡献速度（−5.4%，n_eff≈1） | [`s4-attribution-2026-11-16/`](../reports/evidence/s4-attribution-2026-11-16/) |
| 4 | **S4 四阶段序列（单层）** | 失败模式与 Isaac 一致 | **0/20**；20 集 `steps` 全部 = 52，`fall=1.0`，`max_stage=0` | ❌（预期内对照） | [`sequence_single.json`](../reports/evidence/s4-sim2sim-2026-11-13/sequence_single.json) |
| 5 | **未见几何泛化（分层，MuJoCo）** | 成功率 `≥ 0.90` | **80/80 = 1.00**（4 几何 ×20；步数 474/655/447/502 各几何内恒定） | ✅（覆盖度证据） | [`generalization_and_s2.json`](../reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json) |
| 6a | **未见几何泛化（单层，MuJoCo）** | 对照 | **0/80**；各变体 fall 1.0（步数 52/53/50/52 恒定） | ❌（预期内对照） | 同上 |
| 6b | **未见几何泛化（单层，Isaac）** | 对照（训练/评估域） | **40/80**：+90°/2m 20/20、−90°/2m 0/20、+90°/3m 20/20、−90°/3m 0/20（仅右转两几何失败） | ℹ️ 与 6a 后端/checkpoint/几何不同，**并列不矛盾** | [`generalization.json`](../reports/training/generalization.json) |
| 7 | **S2 扰动鲁棒性** | `no_fall_rate ≥ 0.90` | **0/20**；侧推 100 N × 0.5 s（第 5 秒施加）；fall 1.0，全部在推力后 1.19 s 内摔倒（1 例 10.8 s 异常晚倒）。**C0 脚本基线同推力下同样 0/20**（recovery 0.48 s） | ❌ | 同 5 |
| 8 | **C0 脚本小跑基线（RQ2 下界）** | 与 RL 同任务同指标 | 无推力：vx_rmse **0.6064**，fall 0；同一 100 N 推力：vx_rmse 0.5759，**no-fall 0/20** | ✅（下界已量化） | [`c0_baseline.json`](../reports/evidence/m2-campaign-2026-11-14/c0_baseline.json) |
| 8b | **S2 载荷轴**（+1 / +2 / +3 kg，MuJoCo，20 种子） | 摔倒率不随载荷线性恶化；跟踪误差基本不变 | 摔倒率 **0.05 → 0.20 / 0.20 / 0.25**；vx_rmse **0.0773 → 0.0780 / 0.0803 / 0.0819**（+6% @3 kg） | ⚠️ 负荷下不稳 | 同 5 |
| 8c | **S2 摩擦阶跃轴**（第 5 秒摩擦降至 0.7 / 0.5 / 0.3 倍，20 种子） | 中等降摩擦不失效 | vx_rmse **0.077 → 0.062 / 0.064 / 0.102**；摔倒率 **0.05 → 0.00 / 0.00 / 0.05**；0.3 倍时标准差从 0.028 涨到 **0.104**（实际摩擦 0.24 触底） | ⚠️ 0.24 触底 | 同 5 |
| 9 | **ROS2 真 DDS 闭环**（ROS-R1） | 独立探针验证指令→状态 | `ROS2_ROUNDTRIP_PASS`；clock/joint_states/base_pose/tf 各 **582** 条；TF 校验通过；前进 **1.238 m**；转向 **+1.585 rad**；接受 187 条指令 | ✅ | [`probe_receipt.json`](../reports/evidence/ros2-r1-2026-11-13/probe_receipt.json) |
| 9b | **S2b 地形训练（Isaac）** | 训练并独立评估地形变体 | smoke 通过（`smoke_verdict.json` + 地形预览）；**训练/评估无后续证据**（旧文档 "training in progress" 无闭环） | 🚧 | [`s2b-2026-11-20/`](../reports/evidence/s2b-2026-11-20/) |
| 9c | **S4 sim2sim 迁移** | 双门 PASS | 已实现并双门 PASS；stop-hold 语义差异：Isaac ~0.5 s vs MuJoCo 1 s（MuJoCo 更严格）；归因：被动关节阻尼 2.0→0、foot solref | ✅ | [`locomotion/sim2sim/README.md`](../locomotion/sim2sim/README.md) |

泛化矩阵逐变体（**MuJoCo，`generalization_and_s2.json`**）：

| 几何 | 是否训练时见过 | 分层成功率 | 完成步数 | 单层成功率 |
|---|---|---|---|---|
| 2 m / 90° | 见过 | 1.00 | 474 | 0.00 |
| 3 m / 90° | **未见过** | 1.00 | 655 | 0.00 |
| 2 m / 60° | **未见过** | 1.00 | 447 | 0.00 |
| 2 m / 120° | **未见过** | 1.00 | 502 | 0.00 |

泛化矩阵逐变体（**Isaac，`reports/training/generalization.json`**）：

| 几何 | 分层 | 单层 |
|---|---|---|
| baseline +90° / 2 m（seen） | 20/20 | 20/20 |
| right-turn −90° / 2 m（unseen） | 20/20 | 0/20 |
| long-leg +90° / 3 m（unseen） | 20/20 | 20/20 |
| right+long −90° / 3 m（unseen） | 20/20 | 0/20 |
| 合计 | **80/80** | **40/80** |

> 两套泛化后端、checkpoint 与几何集合不同（MuJoCo 全为 + 转角；Isaac 含两个 −90° 右转），必须并列；checkpoint 身份映射（`layered_B_seed0`/`layered_seed0` 等）尚待 sha256 凭据补齐（E3）。

**RQ2 对照**：脚本小跑 0.6064 → RL 0.0773，误差降低 **7.8×**。

**归因定案（2026-11-16 Oracle 消融）**：

| 臂 | 序列成功率 | 未见几何 | 完成步数 |
|---|---|---|---|
| Trained S1 → S0 | 20/20 | 80/80 | 474 |
| **Oracle 规则直连 → S0** | **20/20** | **80/80** | **501（+5.7%）** |
| Zero 指令 → S0 | 0/20 | — | — |

规则层**单独**就解决全部任务（含未见几何）；S1 学习的贡献是**效率**（快 5.4–5.7%），不是成功率。分层架构的收益归因：**动作抽象（S0）+ 规则任务知识（阶段机）**；S1 是规则控制器的学习近似（corr 0.84/0.93，n=1759），价值在效率微调。证据：[`s4-attribution-2026-11-16/`](../reports/evidence/s4-attribution-2026-11-16/)。

---

## 二、VLA 线（独立探索，SmolVLA 450M——**不是 Go2 毕设成果**）

| # | 实验 | 规模 | 结果 | 状态 |
|---|---|---|---|---|
| 10 | 官方真机教师数据微调 | `lerobot/svla_so101_pickplace`，20 000 步，batch 8 | final loss **0.112**（41 分钟，4.95 step/s） | ✅ |
| 11 | 跨域评测（真机策略 → 仿真孪生） | **n = 1 episode**，3 600 步 | 放置 **0/4** 个方块 | ❌（样本量 1，仅定性） |
| 12 | LIBERO 自洽微调 | 1 693 段 / 273 465 帧 / 10 Hz / 256×256；batch 32 × accum 2 | 62 000 / 100 000 步，loss **0.380** | 🚧 中断 |
| 13 | 开环复现检查（60K checkpoint） | 40 帧（8 段 × 5 帧） | MSE **0.0656** vs 基线 0.2117（比值 0.31）；七维相关 0.58–0.91；夹爪符号一致 0.93；遮图后动作偏移 L2 0.489 | ✅ 模型已学会 |
| 14 | **LIBERO 闭环（fps=20，固定种子）** | `libero_spatial` **5 任务 × 20 种子 = 100 集**，14 s 预算 | **50/100 = 0.50**（95% CI **0.40–0.60**）；逐任务 0.40–0.60（9/20、12/20、9/20、8/20、12/20） | ✅ 权威数字 |
| 15 | 控制频率 A/B | 同任务同种子 | fps=20 → **0.50（10/20）**；fps=10 → **0.00（0/10，全部超时）** → 数据集元数据 `fps=10` 不是控制契约 | ✅ |
| 16 | 测量波动（必须记录） | 同 checkpoint 同 10 种子 | 未固定策略种子时单批 **7/10**；固定种子后两批 **7/10、3/10**；逐种子不保证可复现 → 单批数字不可外推 | ⚠️ 方法学 |
| 17 | 评测耗时分解与并行 | 单集 280 步 | `env.step` **111.8 ms/步**；单集 34.4 s；2 进程 14.8 s/集（2.3×）；4 进程 WSL/EGL 卡死、6 进程 OOM | 🔧 |
| 18 | E1 执行器消融（`n_action_steps` 50→25，不重训） | 100 个 task-seed 配对 | **55/100 vs 50/100**，Δ **+0.05**（95% CI −0.09~+0.19），McNemar **p=0.57**；27 改善 / 22 恶化 / **49 集结局翻转** | ❌ 无可靠收益 |
| 18b | 夹爪锁存消融 | 门 1 冒烟：2 稳定成功 + 2 稳定失败 | 抖动被压制（22→1）但失败仍超时；且破坏 1 个稳定成功 → 抖动是搬运不足的症状，非病因 | ❌ 假设证伪 |
| 19 | 技能条件化微调（approach/transport/retreat） | task 0 ×20 配对 | 训练无害（裸跑 0.40 ≈ 基线 0.45）；推理条件化全有害（0.15/0.20/0.10） | ❌ 决定性负结果 |
| 20 | 目标图像条件化（GIFT-lite 末帧拼接，5K 步） | task 0/1 配对（40 集） | 拼接 1/40；裸跑 0.40 ≈ 基线 → 训练中性、拼接有害（视野减半 + 条件分布偏移） | ❌ 决定性负结果 |

开环检查含义：策略能复现演示动作、依赖视觉、夹爪时机正确 → "模型没学会"已排除；剩余怀疑转向评测链路（后已修复观测契约：uint8 HWC → float CHW 等，同 checkpoint 从 0/3 变为非零）。**关于 0.50**：flow matching 动作逐种子不保证跨运行一致，单批数字不可外推，表中以 20 集合并 100 集为准。证据：[`libero_suite_5tasks.json`](../reports/evidence/vla-2026-11-15/libero_suite_5tasks.json)、[`openloop_060k.json`](../reports/evidence/vla-2026-11-15/openloop_060k.json)、[`libero_seeded_a.json`](../reports/evidence/vla-2026-11-15/libero_seeded_a.json)、[`libero_seeded_b.json`](../reports/evidence/vla-2026-11-15/libero_seeded_b.json)、[`libero_ab_fps10_n10.json`](../reports/evidence/vla-2026-11-15/libero_ab_fps10_n10.json)。

---

## 三、已知局限与未解问题（2026-12-23 重写）

| 问题 | 现状 | 下一步 |
|---|---|---|
| **统计口径与实验单位** | 方法级 n=5，Fisher p=0.0476 贴线且对单种子敏感；sequence 评估 n_eff≈1；旧版"✅ 统计显著"已降级为 🟡。详见 [STATISTICAL_AUDIT](STATISTICAL_AUDIT_2026-12.md) | 预注册主检验（独立组 Fisher 或未来 CRN 配对）；报效应量+CI+敏感性 |
| **五训练种子原始证据缺失（E1）** | 5 对 run 横跨 4 个 commit、多数 dirty；逐 run `evaluation.json` 在未入库的 `logs/` | Windows 机按索引补齐 `reports/evidence/training-seeds-2026-12-22/` 并填 CSV |
| **checkpoint 身份链（E3）** | evidence `label` 为自由文本，无 sha256 自证 | 评测脚本写 `checkpoint_sha256/onnx_sha256/git_commit/git_dirty/eval_seed_set` |
| **sequence 评测随机源** | 评估 seed 只改变初始全局位姿，局部轨迹确定性重放 | 在 `go2_env.py` 增加初始关节扰动、观测/动作噪声、seed 化推力、body-frame 连续几何；有效性自检须出现非零方差 |
| **S2 扰动门禁未过** | 100 N×0.5 s 0/20；训练未启用推力 DR；C0 基线同推力 0/20 | Isaac 加推力 DR 重训（2×2 消融，每格 ≥5 种子） |
| **载荷/摩擦** | +3 kg 摔倒率 0.25、误差 +6%；0.3× 摩擦方差增至 0.104 | 作为鲁棒性轴继续跟踪；不将原因假说当定论 |
| **S2b 地形线** | 仅 smoke 通过，训练/评估无后续证据 | 补训练与独立评估，或明确标记冻结 |
| **L1 VAL / Recovery 未闭环** | `ARCHITECTURE_V2` 交付物大多未实现；本仓提供 `vha_core` Python 参考（23 单测通过，未接闭环） | Windows 侧接 MuJoCo / C++ 实现；Recovery 状态机实现 |
| **数据集** | 240 条正式采集/验收未确认 | 完整轨迹采集、字段与 manifest 验收 |
| **VLA 覆盖面与波动** | 仅 libero_spatial 5 任务；单批/逐种子波动；廉价杠杆已被证伪 | VLA 独立线；毕设不纳入 |
| **ROS 2 真机** | 仅仿真 DDS 探针 | 无真机前不宣称真机验证 |
| **论文/文档对齐** | README 新主线、旧 RESEARCH/ADR-001 未清理；THESIS_OUTLINE 引用已不存在的 README 节号；英文首页旧版 | 见翻新总纲 Wave 1/2 |

---

## 四、图表（`media/analysis/`，由证据直接生成）

全部由 `python scripts/make_factor_charts.py` 从 `reports/evidence/` 与 `reports/analysis/` 的原始数据重绘，不手填数字。核心图表：
- [VLA 五任务成功率](../media/analysis/vla_suite_tasks.png)、[VLA fps A/B](../media/analysis/vla_fps_ab.png)、[VLA E1 vs 基线](../media/analysis/vla_e1_vs_base.png)、[成败轨迹对比](../media/analysis/vla_failure_traces.png)
- [S4 容差扫描](../media/analysis/s4_tolerance_sweep.png)、[泛化几何成本](../media/analysis/generalization_cost.png)
- [S2 摩擦阶跃](../media/analysis/s2_friction_step.png)、[S2 失效时间窗](../media/analysis/s2_failure_window.png)、[因子体检](../media/analysis/factor_health.png)、[训练收敛塌陷](../media/analysis/training_plateau.png)
- 视频：[`libero_quad.mp4`](../media/training/libero_quad.mp4)、[`libero_dual.mp4`](../media/training/libero_dual.mp4)

---

## 五、复现命令

```bash
# 统计复核（纯标准库；在仓库根或任意目录）
python3 scripts/go2w_paired_stats.py --selftest

# L1 仲裁门参考实现单测（Mac/Linux/Windows 均可）
python3 -m unittest discover -s vha_core/tests -t .

# 开环复现检查（WSL vla-env，离线可跑）
HF_HUB_OFFLINE=1 python vla/openloop_check.py \
    --checkpoint logs/vla/libero_smolvla/checkpoints/060000/pretrained_model \
    --dataset-root /root/.cache/huggingface/lerobot/hub/datasets--lerobot--libero/snapshots/a1aaacb7f6cd6ee5fb43120f673cebb0cfea7dd4 \
    --episodes 8 --frames-per-episode 5

# S4 评测（Windows .venv312）
.venv312\Scripts\python.exe scripts\eval_s4_sim2sim.py --task velocity --policy s0_flat
.venv312\Scripts\python.exe scripts\eval_s4_sim2sim.py --task sequence --policy layered --label layered_B
```

> 注：`logs/` 与模型权重不入库；`reports/evidence/` 下的 JSON 是评测输出的原样副本（未改动数值）。

---

## 六、本版相对旧版（2026-11-15）的变更

1. 第 1 行加入实验单位、CI、敏感性、n_eff 限定；状态由"✅ 统计显著"改为"🟡 训练层边缘显著（n=5 敏感）"；
2. 泛化拆成 6a（MuJoCo 0/80）与 6b（Isaac 40/80）并补两套逐变体表；
3. 增补 9b（S2b 仅 smoke）、9c（sim2sim 语义差异）；
4. 第三节"已知未解问题"按 2026-12 审计重写：新增 E1/E3、sequence 随机源、L1 VAL/Recovery 未闭环、文档对齐项；
5. 修正第 1 行证据链接：由 `docs/EXPERIMENTS.md`（内容为早期弯道/岔路口）改为 `STATISTICAL_AUDIT_2026-12.md` + `reports/training/l3_ab_comparison.md`；
6. 旧 VLA 章节中过时的"仅任务 0×10（0.70）"表述删除，统一为权威 100 集 50/100；
7. 删除对 `docs/EXPERIMENTS.md` 的依赖；实验设计引用仍为 `EXPERIMENT_DESIGN.md`。