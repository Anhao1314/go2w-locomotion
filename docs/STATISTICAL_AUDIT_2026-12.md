# 统计复核与实验单位审计（2026-12）

> 版本：2026-12-23 合入稿（基于 2026-12-22 只读远程复核）
> 范围：对 `main`（含 README 重设计 commit `81a582f`）中 L3 训练种子、S4 冻结评估、泛化/扰动证据的统计口径复核。
> 原则：**不改动任何原始证据数值**；本文件是 `RESULTS.md` 的统计附注与实验单位单一事实源；复算脚本为 `scripts/go2w_paired_stats.py`（纯标准库）。
> 相关：`docs/RESULTS.md`、`docs/THESIS_EVIDENCE_REVIEW.md`、`reports/evidence/`、`reports/training/`。

---

## 0. 一页结论

`docs/RESULTS.md` 旧版第 1 行的「✅ 统计显著（Fisher p=0.048）」**数字可复现，但统计设计与证据完整性偏乐观**：

1. 方法级独立单位只有 **5 个训练种子/组**，Fisher 双侧 **p=0.047619** 仅贴线，对单个 run 极敏感（单层成功数从 1/5 变 2/5，p 立即变为 **0.1667**）。
2. 冻结评估的 **20/20 vs 0/20** 是**同一对选定 checkpoint** 在 E=0..19 上的条件结果；`locomotion/sim2sim/go2_env.py` 的 sequence 评测里，评估种子只改变初始全局位姿，策略/目标/观测都是 body-frame 局部量，20 集是同一条确定性局部轨迹的刚体变换重放——行为层 **n_eff≈1**，不是 20 个独立样本。
3. 泛化存在两套不同后端/checkpoint/几何集合的口径（MuJoCo `0/80` vs Isaac `40/80`），必须并列，不能择一。
4. 五训练种子的逐 run `evaluation.json`/run_config/checkpoint sha 仍在未入库的 Windows `logs/`，当前五种子成功率属"文档汇总 + 汇总数字"，不是入库原始 JSON 可独立核验。

这**不推翻**分层架构的机制性优势（分层 checkpoint 稳定完成、单层 checkpoint 在阶段 0 稳定摔倒），但要求主张改成两层表述：

> **训练种子层**是边缘、脆弱、样本量不足的方法级证据；**冻结评估层**是确定性的机制/复现证据，不是独立抽样证据。

---

## 1. 三层实验单位（不可混用）

| 层级 | 独立单位 | 当前 n | 数据形态 | 能回答 | 不能回答 |
|---|---|---|---|---|---|
| **L-Train 训练种子层** | 一次独立训练 run（训练随机种子 T） | 分层 5、单层 5（单层 1 个成功） | 每组每种子的最终成败/收敛迭代 | 训练流程的可靠性 / 方法级主张 | 单个 checkpoint 的具体性能 |
| **L-Eval 冻结评估层** | 一个选定 checkpoint × 冻结评估种子 E=0..19 | 每 checkpoint 20（sequence 下 n_eff≈1） | 逐集 success/steps/误差 | 该 checkpoint 在冻结协议与初始位姿变换下的条件表现 | 不能代表同组其他训练种子，更不能当 20 个训练样本 |
| **L-Gen 几何/扰动条件层** | 同一对 checkpoint 上的几何变体 / 推力 / 载荷 / 摩擦 | 4 几何×20=80；推力/载荷/摩擦各 20 | 嵌套在 checkpoint 内的条件 | 该 checkpoint 对这些条件的覆盖/敏感性 | 跨条件不独立；不是 80 个独立重复 |

嵌套关系：`几何/评估种子 ⊂ checkpoint ⊂ 训练种子`。方法级推断回到 L-Train；L-Eval/L-Gen 先按训练种子聚合，或用含"训练种子随机截距"的混合模型，不能把 20/80 直接当独立 n 做 Fisher/McNemar。

---

## 2. L-Train 训练种子层

### 2.1 两个 p 值都对，但对应不同设计假设

| 检验 | 列联/配对结构 | 精确值 | 适用前提 | 当前是否满足 |
|---|---|---|---|---|
| **独立组 Fisher 双侧** | 分层 `[成功5, 失败0]`；单层 `[成功1, 失败4]` → `[[5,0],[1,4]]` | **p = 0.047619** | 两组为独立样本 | **设计上更匹配**：`scripts/train_ab.py` 中 A/B 是两次独立进程，仅共用 `--seed` 编号标签与相同超参 |
| **配对精确 McNemar 双侧** | 同编号 5 对：a=1（seed2 双成）、b=4（仅分层成）、c=0、d=0 | **p = 0.125** | 同编号种子为真配对（共享初始化/采样随机数 CRN） | **前提不足**：A/B 无公共随机数机制；分层多加载冻结 S0 与 `LayeredSequenceEnv`，随机消耗不同 |

**裁决**：当前实现下，主分析用独立组 Fisher（p=0.0476）+ 每组精确区间 + 率差 CI；McNemar 0.125 作为"若未来做 CRN 真配对"的参考，不能反过来在两个检验中挑更显著者。并且 n=5 且不一致对仅 4 个时，McNemar 理论最小双侧 p 就是 0.125——这是样本量决定的天花板。

### 2.2 显著性极度脆弱

固定分层 5/5，单层成功数 m 从 0 到 5：

| 单层成功 m/5 | 0/5 | **1/5（现状）** | 2/5 | 3/5 | 4/5 | 5/5 |
|---|---|---|---|---|---|---|
| Fisher 双侧 p | 0.0079 | **0.0476** | **0.1667** | 0.4444 | 1.0000 | 1.0000 |
| p<0.05？ | 是 | 勉强是 | 否 | 否 | 否 | 否 |

历史 3 种子口径（`l3_ab_comparison.md`，2026-10-27）：`[[3,0],[1,2]]` Fisher p=0.40、McNemar 0.50；扩到 5 种子才越过 0.05，本身说明结论对补跑敏感。

### 2.3 区间估计（比 p 值更能说明不确定性）

| 量 | 点估计 | 95% 区间 | 方法 |
|---|---|---|---|
| 分层训练成功率 | 5/5 = 1.00 | **[0.478, 1.000]** | Clopper-Pearson 精确 |
| 单层训练成功率 | 1/5 = 0.20 | **[0.005, 0.716]** | Clopper-Pearson 精确 |
| 独立组率差 Δ | +0.80 | **[0.193, 0.964]** | Newcombe hybrid-score（Wilson 端点） |
| 风险比 RR（描述性） | 5.0 | 不建议作为主报告（n 太小，区间极宽） | — |

### 2.4 收敛迭代是离散早停区间

`--eval-every 50 --stop-after 2 --stop-threshold 0.95`：每 50 迭代评估一次、连续两次 ≥95% 才停。"100 迭代收敛"的准确含义是"第 100 评估点满足连续两次达标（对应第 50、100 评估点），首次越线位于 (50,100]"，是**区间删失**，不是精确首次阈值点。

---

## 3. L-Eval 冻结评估层：sequence 的 20 个 seed 是刚体变换重放

### 3.1 机制（源码确认：`locomotion/sim2sim/go2_env.py`）

`Go2Sim2SimEnv.reset()` 每个 episode 用同一个 `self.seed` 重建 RNG：

```python
self._rng = np.random.default_rng(self.seed)
x = self._rng.uniform(-0.5, 0.5)           # 初始全局 x
y = self._rng.uniform(-0.5, 0.5)           # 初始全局 y
yaw = self._rng.uniform(-math.pi, math.pi) # 初始全局航向
# qpos 设为默认姿态，仅 base 的 x/y/z 与四元数(yaw)被覆盖；qvel 清零
...
self._sample_velocity_command()            # 采样随机 vx/wz 写入 self._command
heading = self._heading()
self._stage.reset(x, y, heading)           # 阶段机基于初始位姿建立局部航点
```

sequence 任务中随机速度指令不进入策略：

- `_sample_velocity_command()` 按 seed 采样 `vx,wz`，但 sequence 的 `command` 属性直接返回 `self._stage_update.command`，覆盖/忽略 `self._command`；
- sequence 的控制来自策略输出（`_apply_action` 的 PD 力矩），`self._command` 不参与物理施加；
- 默认无推力/无载荷/无摩擦变化/无观测与动作噪声时，真正随 seed 变化并进入 episode 状态的只有初始全局位姿 `(x, y, yaw)`；
- 观测（48/53 维）为 body-frame 本体感受；目标航点由 `SequenceStageMachine.reset(x, y, heading)` 基于初始位姿生成；策略是确定性 ONNX、MuJoCo 物理确定、平地接触各向同性。

于是每个 seed 相当于把同一个局部任务解做一次全局刚体旋转+平移：body-frame 轨迹、阶段切换步数、完成步数、局部终点误差在浮点误差内应完全相同。**这不是 20 个独立随机试验，行为层有效样本量 n_eff≈1**。seed 仍有价值：检验对 20 个初始位姿的刚体等变/不变性，但不能当 20 次独立抽样估计成功率。

### 3.2 数据侧吻合（JSON 实测）

- `sequence_layered.json`：20 集 `steps` 全部 = **474**；
- `sequence_single.json`：20 集全部 = **52**（均 `fall=true, max_stage=0`）；
- `sequence_oracle.json`：20 集全部 = **501**，`terminal_miss_m` 几乎恒为 **0.25841663738409…**（仅第 8 位后浮点尾差），但全局 `target_p2` 随 seed 大幅变化（seed0≈[-1.288,-2.674]、seed1≈[0.351,-2.357]、seed2≈[-2.863,0.852]）；
- MuJoCo 泛化 `generalization_layered`：每个几何内 20 集步数恒定（训练 90°=474、3m90°=655、2m60°=447、2m120°=502）；single 对应恒定 52/53/50/52。
- 对照：有真实随机源的轴存在方差——S4 velocity `vx_rmse=0.0773±0.0285`；S2 推力（100 N×0.5 s）20 集摔倒步数 280–539 不等；载荷/摩擦轴也有方差。反证 sequence 零方差来自随机源被吸收。

### 3.3 哪些数字要降级解释

| 常见引用 | 若按 iid 计算（仅参照） | 正确解释 |
|---|---|---|
| layered 20/20 的 95% CP 区间 | [0.832, 1.000] | iid 假设失效，是虚假精确性；只能说"在 20 个初始位姿变换下全部完成" |
| single 0/20 的 95% CP 区间 | [0.000, 0.168] | 同上；该失败 checkpoint 在 20 个初始位姿下都在阶段 0 摔倒 |
| layered vs single 评估层 McNemar | b=20,c=0 → p≈1.91e-6 | 20 对是同一对照的重放，p 被严重夸大；是单一 checkpoint 对的确定性机制差异 |
| 泛化 80/80 vs 0/80 | 嵌套 4 几何×20 | 覆盖度证据，不是 n=80 的成功率推断 |

**推荐表述模板**：

> 在冻结的确定性 MuJoCo 协议（E=0..19）下，选定分层 checkpoint 在全部 20 个初始位姿与 4 类几何变体上完成四阶段任务（每几何内完成步数恒定）；选定单层失败 checkpoint 在相同条件下均于阶段 0 摔倒。由于该协议中评估种子仅随机化初始全局位姿、任务在机体局部坐标系下确定性重放，上述 20/80 个 episode 不构成独立统计样本，本文将其作为跨初始位姿与几何的可复现性/机制证据；方法级可靠性以训练种子层（n=5/组）的精确检验与区间为准。

### 3.4 与"步数无方差"及容差扫描的关系

旧 RESULTS 已诚实记录"单次 run 内步数仍无方差"，并补了终点误差/航向误差与 0.30→0.05 m 容差扫描（474→517 步、误差 0.232→0.036 m）。需补两点：

1. 零方差不是指标没选好，而是 sequence 随机源被刚体变换吸收；
2. 容差扫描恢复的是跨容差档位的分辨率，不能替代跨评估种子的抽样变异。修复方式是引入策略可见的随机源（见 §5.1）。

---

## 4. 泛化口径：MuJoCo `0/80` 与 Isaac `40/80` 并列

| 维度 | MuJoCo sim2sim：`reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json` | Isaac 训练侧：`reports/training/generalization.json` |
|---|---|---|
| checkpoint 字段 | `layered_seed0` / `single_seed0` | 结果行只有 `group`（layered/single），具体 checkpoint 待核（E3） |
| 几何集合 | `trained_2m_90deg`、`unseen_3m_90deg`、`unseen_2m_60deg`、`unseen_2m_120deg`（全为 + 转角/距离，无右转 −90°） | `baseline(+90°,2m,seen)`、`right-turn(−90°,2m,UNSEEN)`、`long-leg(+90°,3m,UNSEEN)`、`right+long(−90°,3m,UNSEEN)` |
| 分层 | 4×20 = **80/80**（步数 474/655/447/502 恒定） | 4×20 = **80/80** |
| 单层 | 4×20 = **0/80**（各几何 fall=1.0） | **合计 40/80**：+90°/2m 20/20，−90°/2m 0/20，+90°/3m 20/20，−90°/3m 0/20 |
| 回答的问题 | 选定失败代表 checkpoint 的 MuJoCo 零改动迁移 | 训练/评估域内单层在左转 +90°（含未见 3m）能成功，仅右转 −90° 两几何失败 |

这不是数据矛盾，而是两个不同问题；但必须并列呈现，并核对 checkpoint 身份（成功 seed2 vs 失败 seed0 可能性）。可能解释：(a) checkpoint 选择差异；(b) sim2sim 迁移差距；(c) 几何方向差异（−90° 右转是盲区）。

---

## 5. 证据链缺口 E1–E7

| 编号 | 缺口 | 说明 |
|---|---|---|
| **E1** | 五种子逐 run 冻结评估 JSON 缺失（最硬） | 多数 run md 明确写无 `evaluation.json`；逐 run 证据在未入库的 `logs/`（约 1.9 GB）；公开仓库只有汇总数字 + 早期三种子报告 |
| **E2** | 配对跨 commit 与脏树 | 5 对 run 横跨至少 4 个 commit：seed0 双侧 `4c1cea2d`（dirty）；seed1/2 `85b6e345`（dirty）；seed3 分层与 seed3 单层、seed4 分层 `e469be95`（仅 seed3 分层净）；single seed4 单独 `9e99068b`（净） |
| **E3** | checkpoint 身份映射链不完整 | evidence JSON 的 `summary` 只有自由文本 `label`（`layered_B_seed0`/`single_A_seed0` vs 泛化里的 `layered_seed0`/`single_seed0`）；缺 `checkpoint_sha256`/`onnx_sha256`/`git_commit`/`git_dirty` |
| **E4** | 两套泛化口径未并列 | 见 §4 |
| **E5** | sequence 评估 n_eff≈1、iid 推断失效 | 见 §3 |
| **E6** | 元数据/链接错配 | 旧 `RESULTS.md` 日期停在 11-15 却含 11-16~11-19 条目；第 1 行证据链到 `docs/EXPERIMENTS.md`（实为早期弯道/岔路口内容），不是 L3 的 `reports/training/l3_ab_comparison.md` |
| **E7** | 同一文档内口径不一致 | 旧 RESULTS 的 VLA E1 用配对 CI/p=0.57 克制表述，L3 却用贴线 p=0.048 标"✅ 统计显著"且无 CI/敏感性/嵌套单位 |

---

## 6. 下一步实验：先修测量，再做最小消融

### 6.1 阶段 0（零训练成本）：修复 sequence 评测随机源

1. 在 `Go2Sim2SimEnv` 增加 **seed 化变异轴**（默认值 0 以保持旧协议可复现；新协议显式开启并记录参数与 RNG 派生）：
   - 初始关节位姿/速度小扰动；
   - 观测噪声与偏置、动作噪声/延迟；
   - **seed 化推力**（力度/方向/起始时刻按 seed 在协议范围内采样）；
   - **body-frame 内连续采样任务几何**（距离/转角/停靠容差），不能只做全局刚体平移旋转。
2. **有效性自检**：同一 checkpoint 跑 E=0..19，`steps`/终点误差/恢复时间等应出现非零方差；若仍全同，继续修。`go2w_paired_stats.py` 的零方差诊断会自动标红。
3. **嵌套评测矩阵**：全部 10 个训练种子 checkpoint（L0–4、S0–4）跑同一冻结 E 集，形成 5×2×20（×条件）；分析以训练种子为独立单位或混合效应模型。
4. 补有方差的连续指标：分段耗时、超调量、首次进入容差步、航向误差积分、接触/打滑指标。

### 6.2 阶段 1（Windows/RTX）：2×2 课程 × 扰动 DR 消融

| 因子 | 水平 0 | 水平 1 |
|---|---|---|
| **C 课程/架构** | 端到端直接训最终四阶段任务（≈现有 single） | 冻结 S0 + S1 序列课程 + 阶段机（≈现有 layered） |
| **D 扰动域随机化** | DR off | DR on：S0 底座加推力/摩擦/载荷随机化（需在方案中明确层级） |

- 4 格：`C0D0`、`C1D0`、`C0D1`、`C1D1`；每格 ≥5 个训练种子，**建议 10**。
- 配对优先 **CRN 配对**（同 seed 编号共享初始化/采样随机数流，并在 `train_ab.py` 显式派生记录）；若维持独立进程，则按独立组报告，不使用 McNemar。
- 所有 run 在同一干净 commit、同一超参/总步数/墙钟上限下进行；分层组冻结 S0 预训练约 1200 s 未计入序列预算，需等量预算或单列成本。
- 预注册一个主终点（训练成功率），其余为次终点；多种子聚合可参考 **RLiable**（Agarwal et al., NeurIPS 2021）分层 bootstrap。
- 预算粗估：4 格×10 种子=40 序列 run，失败格多跑满时约 19 小时量级 + S0/DR 预训练与统一评测，单卡约 1–2 天（以实机为准）。

### 6.3 阶段 2（工程防回归）

- `scripts/go2w_paired_stats.py` 入库并在证据生成流程后自动运行：缺 `evaluation.json`、零方差、checkpoint sha 不一致、跨 commit 配对等给出告警；
- 评测 JSON `summary` 增加 `git_commit/git_dirty/checkpoint_sha256/onnx_sha256/eval_seed_set/eval_protocol_version/unit_of_analysis`；
- 字段命名区分 `train_seed` 与 `eval_seed`，防止再把 E=0..19 当训练重复。

---

## 7. 复算与来源

```bash
# 仓库根目录（或把脚本复制到 scripts/）
python3 scripts/go2w_paired_stats.py --selftest
python3 scripts/go2w_paired_stats.py --repo . \
  --train-csv reports/evidence/training-seeds-2026-12-22/seed_index.csv
```

**数据/blob 来源（读取时）**：`docs/RESULTS.md`（`5ecc8da43b12`）、`docs/THESIS_EVIDENCE_REVIEW.md`（`f045b921ca55`）、`reports/evidence/s4-sim2sim-2026-11-13/sequence_{layered,single}.json`、`reports/evidence/s4-attribution-2026-11-16/sequence_oracle.json`、`reports/evidence/m2-campaign-2026-11-14/generalization_and_s2.json`、`reports/training/generalization.json`、`locomotion/sim2sim/go2_env.py`（`ec994eba3482`）。

**复核结论**：`go2w_paired_stats.py --selftest` 通过；关键重算值：Fisher `[[5,0],[1,4]]` 双侧 0.047619；McNemar b=4,c=0 双侧 0.125；3 种子 Fisher 0.40；单层成功数 2/5 时 Fisher 0.1667；CP 区间分层 [0.478,1]、单层 [0.005,0.716]；率差 Newcombe 95% CI [0.193,0.964]。