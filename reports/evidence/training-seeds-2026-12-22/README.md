# 五训练种子索引（2026-12-22 模板）

本目录用于把 **L3 分层 vs 单层 A/B** 的 5 对训练 run 从“文档陈述”升级为“原始证据可核”。

## 当前状态（2026-12-23）

- [`seed_index.csv`](seed_index.csv) 已入库，逐种子记录 run 目录、commit、dirty 状态、文档陈述的成功标记/收敛迭代，以及证据等级。
- **重要**：`layered_success_documented` / `single_success_documented` 是来自 `docs/RESULTS.md`、`docs/THESIS_EVIDENCE_REVIEW.md` 与 `reports/training/l3_ab_comparison.md` 的**文档陈述值**，不是从原始 `evaluation.json` 核验的值。
- 9/10 份 `reports/training/*.md` 标注 `evaluation.json` 缺失；原始 `evaluation.json` 与 checkpoint 在训练机未入库的 `logs/`（Windows D 盘，当前不可达）。
- 5 对 run 横跨 4 个 commit，`single seed4` 使用不同 commit（`9e99068b` vs `e469be95`）；`paired_crn_shared` 均为 `no_independent_processes_seed_label_only`。论文中必须声明版本/配对混杂，不得把同编号种子当作 CRN 真配对。

## 补齐步骤（Windows 解锁后）

1. 按 `seed_index.csv` 的 `layered_run_dir` / `single_run_dir` 找到对应 `logs/` 目录。
2. 将每个 run 的以下文件复制/归档到本目录（建议 `runs/<run_dir_basename>/`）：
   - `evaluation.json`（逐集冻结评估，含 seed/success/steps 等）
   - `run_config.json`（依赖版本、命令行、commit、dirty）
   - checkpoint / ONNX 文件路径与 `sha256`
3. 在 CSV 新增**权威列**：`layered_success`、`single_success`、`layered_conv_iter`、`single_conv_iter`、`layered_ckpt_sha256`、`single_ckpt_sha256`；保留 `*_documented` 列以便对照审计。
4. 用统计脚本复核：

```bash
python3 scripts/go2w_paired_stats.py --repo . \
  --train-csv reports/evidence/training-seeds-2026-12-22/seed_index.csv
```

5. 若权威值与文档陈述冲突：**不覆盖旧结论**，在 `docs/STATISTICAL_AUDIT_2026-12.md` 追加更正条目，并同步 `docs/RESULTS.md` 与 `docs/THESIS_EVIDENCE_REVIEW.md`。

## 证据等级字段（`evidence_grade`）

| 等级 | 含义 |
| --- | --- |
| A | 原始 `evaluation.json` + run_config + checkpoint sha 均在库 |
| B | 部分原始（如 run md 转录评估） |
| C | 仅文档汇总陈述（当前 0–2 号种子） |
| D | 从 5 种子汇总反推（当前 3 号种子） |

禁止把 C/D 级数字标成 A 级。补齐后建议把本 README 的状态更新为“已补齐”，并记录 commit / 归档日期。