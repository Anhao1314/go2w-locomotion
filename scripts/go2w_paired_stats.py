#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
go2w_paired_stats.py — go2w-locomotion 分层 vs 单层：配对统计 / 精确检验 / 证据层级复核

设计目标（对应 docs/RESULTS.md 与 docs/THESIS_EVIDENCE_REVIEW.md 的统计口径修订）
--------------------------------------------------------------------------------
1. 纯 Python 标准库实现，无需 numpy/scipy/pandas，可直接在仓库根运行：
       python scripts/go2w_paired_stats.py --repo .
       python scripts/go2w_paired_stats.py --evidence-dir reports/evidence
       python scripts/go2w_paired_stats.py --train-csv reports/training/seed_index.csv
       python scripts/go2w_paired_stats.py --selftest
2. 只读 reports/evidence 下的原始评测 JSON 与可选的训练种子 CSV，不修改任何文件、
   不访问网络、不执行 git 写操作。
3. 严格区分三个实验单位（最容易被混为一谈的地方）：
   (A) 训练种子层 n=5/组：方法级可靠性推断的唯一独立重复单位；
   (B) 选定 checkpoint 的冻结评估种子 E=0..19：嵌套于“一个训练产物”内的重复测量，
       20 个 episode 不是 20 个独立训练样本，不能替代 (A)；
   (C) 几何×种子（4×20=80）：同一 checkpoint 上的嵌套条件，跨几何不独立，
       不能把 80 当独立 n。
4. 所有精确检验：Fisher 双侧（超几何枚举，概率法）、McNemar 精确双侧（二项尾）、
   Clopper-Pearson 精确区间（二分求 Beta 分位）、Wilson 区间、配对率差 Newcombe-10 CI。

注意：本脚本不替你判断“该用 Fisher 还是 McNemar”。检验选择取决于实验设计
（同编号种子是否构成共享随机数的真配对 / common random numbers），见报告与脚本末尾说明。
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import pathlib
import sys
from typing import Any, Iterable

# Windows 控制台默认 GBK 时保证中文输出不崩
try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass


# ============================================================================ #
# 一、精确统计原语（纯标准库；--selftest 会校验已知答案）
# ============================================================================ #
def fisher_exact_2sided(a: int, b: int, c: int, d: int) -> float:
    """对 2x2 表 [[a,b],[c,d]] 做 Fisher 精确双侧检验（概率法：累加所有概率<=观测表的表）。"""
    n = a + b + c + d
    k_success = a + c          # 列联表中“成功”总数
    row1 = a + b               # 第一行（组1）样本量
    lo = max(0, row1 - (n - k_success))
    hi = min(row1, k_success)

    def pmf(x: int) -> float:
        return (math.comb(k_success, x) * math.comb(n - k_success, row1 - x)
                / math.comb(n, row1))

    p_obs = pmf(a)
    p = sum(pmf(x) for x in range(lo, hi + 1) if pmf(x) <= p_obs + 1e-12)
    return min(1.0, p)


def mcnemar_exact(b: int, c: int) -> float:
    """配对二分类 McNemar 精确双侧。b=仅组1成功，c=仅组2成功；在 b+c 条件下 X~Bin(b+c,0.5)。"""
    nd = b + c
    if nd == 0:
        return 1.0
    k = min(b, c)
    # 双侧 = 2 * 较小尾（对称分布下两尾相等），截断到 1
    p_le = sum(math.comb(nd, i) for i in range(0, k + 1)) / (2 ** nd)
    p_ge = sum(math.comb(nd, i) for i in range(max(b, c), nd + 1)) / (2 ** nd)
    return min(1.0, 2.0 * min(p_le, p_ge))


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """单组二项比例的 Clopper-Pearson 精确区间，用二分法解二项尾（不依赖 Beta 反函数）。"""
    if n <= 0:
        return (float("nan"), float("nan"))
    if k == 0:
        lo = 0.0
    else:
        low, high = 0.0, 1.0
        for _ in range(300):
            mid = (low + high) / 2.0
            tail = sum(math.comb(n, i) * mid ** i * (1 - mid) ** (n - i)
                       for i in range(k, n + 1))  # P_p(X >= k)，随 p 递增
            if tail > alpha / 2:
                high = mid
            else:
                low = mid
        lo = (low + high) / 2.0
    if k == n:
        hi = 1.0
    else:
        low, high = 0.0, 1.0
        for _ in range(300):
            mid = (low + high) / 2.0
            cdf = sum(math.comb(n, i) * mid ** i * (1 - mid) ** (n - i)
                      for i in range(0, k + 1))  # P_p(X <= k)，随 p 递减
            if cdf > alpha / 2:
                low = mid
            else:
                high = mid
        hi = (low + high) / 2.0
    return (lo, hi)


def wilson_interval(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def paired_rd_newcombe(a: int, b: int, c: int, d: int) -> tuple[float, float] | None:
    """
    配对率差 delta=p1-p2=(b-c)/n 的 Newcombe (1998) 方法 10 置信区间。
    a=双成功, b=仅1成功, c=仅2成功, d=双失败。极端表 phi 分母为 0 时按 phi=0 保守处理。
    """
    n = a + b + c + d
    if n == 0:
        return None
    p1 = (a + b) / n
    p2 = (a + c) / n
    l1, u1 = wilson_interval(a + b, n)
    l2, u2 = wilson_interval(a + c, n)
    denom = math.sqrt((a + b) * (c + d) * (a + c) * (b + d))
    phi = (a * d - b * c) / denom if denom > 0 else 0.0
    phi = max(-1.0, min(1.0, phi))
    delta = (b - c) / n
    lower = delta - math.sqrt(max(0.0,
        (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    upper = delta + math.sqrt(max(0.0,
        (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2))
    return (max(-1.0, lower), min(1.0, upper))


def paired_continuous(diffs: list[float]) -> dict[str, Any]:
    """配对连续差值 d_i 的描述统计与正态近似 CI；零方差时明确不给区间（差值是常数）。"""
    n = len(diffs)
    if n == 0:
        return {"n": 0}
    mean = sum(diffs) / n
    if n > 1:
        var = sum((x - mean) ** 2 for x in diffs) / (n - 1)
        sd = math.sqrt(var)
    else:
        sd = 0.0
    out: dict[str, Any] = {"n": n, "mean": mean, "sd": sd,
                           "min": min(diffs), "max": max(diffs),
                           "zero_variance": sd < 1e-12}
    if sd > 1e-12 and n > 1:
        se = sd / math.sqrt(n)
        h = 1.959964 * se  # 大样本正态近似；n 很小时应换配对 t 临界值
        out["ci95_normal"] = (mean - h, mean + h)
    else:
        out["ci95_normal"] = (mean, mean)  # 退化：所有差值相同
    return out


# ============================================================================ #
# 二、Evidence JSON 读取与配对
# ============================================================================ #
def load_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def episode_collections(data: Any) -> list[tuple[str, list[dict[str, Any]]]]:
    """
    从多种 schema 中找出 episode 列表：
      - 顶层 {"episodes":[...]}
      - 嵌套 {"generalization_layered": {"episodes":[...]}, ...}
      - c0_baseline 的 {"c0_flat": {"episodes":[...]}, "c0_push": {...}}
    """
    out: list[tuple[str, list[dict[str, Any]]]] = []
    if isinstance(data, dict):
        eps = data.get("episodes")
        if isinstance(eps, list) and eps and isinstance(eps[0], dict):
            out.append(("root", eps))
        for key, val in data.items():
            if key == "episodes":
                continue
            if isinstance(val, dict) and isinstance(val.get("episodes"), list):
                sub = val["episodes"]
                if sub and isinstance(sub[0], dict):
                    out.append((str(key), sub))
    return out


def _key(ep: dict[str, Any], with_variant: bool) -> tuple[str, Any]:
    if with_variant and ep.get("variant") is not None:
        return (str(ep.get("variant")), ep.get("seed"))
    return ("", ep.get("seed"))


def pair_binary(rows_a: list[dict[str, Any]], rows_b: list[dict[str, Any]],
                with_variant: bool = False) -> dict[str, Any]:
    da = {_key(e, with_variant): e for e in rows_a}
    db = {_key(e, with_variant): e for e in rows_b}
    keys = sorted(set(da) & set(db), key=lambda k: (k[0], k[1] if k[1] is not None else -1))
    a = b = c = d = 0
    table_rows = []
    for k in keys:
        sa = bool(da[k].get("success"))
        sb = bool(db[k].get("success"))
        if sa and sb:
            a += 1; cell = "both_ok"
        elif sa and not sb:
            b += 1; cell = "only_A"
        elif not sa and sb:
            c += 1; cell = "only_B"
        else:
            d += 1; cell = "both_fail"
        table_rows.append({"key": k, "A": sa, "B": sb, "cell": cell,
                           "steps_A": da[k].get("steps"), "steps_B": db[k].get("steps")})
    return {"n": len(keys), "a": a, "b": b, "c": c, "d": d,
            "rows": table_rows,
            "only_in_A": sorted(set(da) - set(db)),
            "only_in_B": sorted(set(db) - set(da))}


def pair_steps(rows_a: list[dict[str, Any]], rows_b: list[dict[str, Any]],
               with_variant: bool = False, field: str = "steps") -> list[float]:
    da = {_key(e, with_variant): e for e in rows_a}
    db = {_key(e, with_variant): e for e in rows_b}
    diffs = []
    for k in sorted(set(da) & set(db), key=lambda k: (k[0], k[1] if k[1] is not None else -1)):
        va, vb = da[k].get(field), db[k].get(field)
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            diffs.append(float(va) - float(vb))
    return diffs


def miss_of(ep: dict[str, Any]) -> float | None:
    """优先用显式 terminal_miss_m；否则由 terminal_pos/target_p2 现算（与 analyze_results 同口径）。"""
    m = ep.get("terminal_miss_m")
    if isinstance(m, (int, float)):
        return float(m)
    pos, tgt = ep.get("terminal_pos"), ep.get("target_p2")
    if isinstance(pos, list) and isinstance(tgt, list) and len(pos) >= 2 and len(tgt) >= 2:
        return math.dist([float(pos[0]), float(pos[1])], [float(tgt[0]), float(tgt[1])])
    return None


def diagnose_constant(rows: list[dict[str, Any]], field: str = "steps") -> dict[str, Any]:
    vals: list[float] = []
    for e in rows:
        v = e.get(field)
        if isinstance(v, (int, float)):
            vals.append(float(v))
    if not vals:
        return {"field": field, "n": 0}
    uniq: list[float] = sorted(set(vals))
    return {"field": field, "n": len(vals), "n_unique": len(uniq),
            "unique_values": uniq[:8], "min": min(vals), "max": max(vals),
            "constant": len(uniq) == 1}


def _fmt_ci(ci: tuple[float, float] | None, nd: int = 4) -> str:
    if ci is None:
        return "NA"
    return f"[{ci[0]:.{nd}f}, {ci[1]:.{nd}f}]"


def print_binary_block(title: str, pair: dict[str, Any], label_a: str, label_b: str,
                       unit_note: str) -> None:
    a, b, c, d, n = pair["a"], pair["b"], pair["c"], pair["d"], pair["n"]
    print(f"\n### {title}")
    print(f"配对键对齐：n={n}（{label_a} vs {label_b}）；"
          f"双成 a={a}，仅A成 b={b}，仅B成 c={c}，双败 d={d}")
    if pair["only_in_A"] or pair["only_in_B"]:
        print(f"  ⚠️ 未对齐键：仅A {pair['only_in_A'][:5]}；仅B {pair['only_in_B'][:5]}")
    if n:
        print(f"  配对成功率差 Δ=(b-c)/n = {(b-c)/n:+.4f}")
        print(f"  McNemar 精确双侧 p = {mcnemar_exact(b, c):.6g}")
        ci = paired_rd_newcombe(a, b, c, d)
        print(f"  Δ 的 Newcombe-10 95% CI = {_fmt_ci(ci)}")
        # 两组各自的精确区间（描述“该 checkpoint 条件性能”，不含训练种子间方差）
        ka, kb = a + b, a + c
        print(f"  {label_a}: {ka}/{n}，Clopper-Pearson 95% CI = {_fmt_ci(clopper_pearson(ka, n))}")
        print(f"  {label_b}: {kb}/{n}，Clopper-Pearson 95% CI = {_fmt_ci(clopper_pearson(kb, n))}")
    print(f"  推断单位提醒：{unit_note}")


# ============================================================================ #
# 三、训练种子层（n=5/组）——文档陈述表 + 可选 CSV 原始配对
# ============================================================================ #
# 以下两个列联表直接来自仓库文档的明确陈述（脚本不臆造逐种子评估值）：
#  - 5 种子：docs/RESULTS.md 第1行 + docs/THESIS_EVIDENCE_REVIEW.md §2：
#    分层 [5,0]，单层 [1,4]；THESIS 给出配对结构 b=4,c=0,a=1。
#  - 3 种子：reports/training/l3_ab_comparison.md §0（2026-10-27）：3/3 vs 1/3。
DOC_TABLE_5 = ((5, 0), (1, 4))
DOC_PAIRED_5 = {"a": 1, "b": 4, "c": 0, "d": 0}
DOC_TABLE_3 = ((3, 0), (1, 2))
DOC_PAIRED_3 = {"a": 1, "b": 2, "c": 0, "d": 0}


def training_layer_report(train_csv: pathlib.Path | None) -> None:
    print("\n" + "=" * 78)
    print("A. 训练种子层（方法级可靠性；独立重复单位 = 训练种子，不是评估 episode）")
    print("=" * 78)

    for name, table, paired, src in [
        ("5 种子（RESULTS/THESIS 现口径）", DOC_TABLE_5, DOC_PAIRED_5,
         "docs/RESULTS.md 第1行；docs/THESIS_EVIDENCE_REVIEW.md §2"),
        ("3 种子（l3_ab_comparison 历史口径）", DOC_TABLE_3, DOC_PAIRED_3,
         "reports/training/l3_ab_comparison.md §0（2026-10-27，仅3种子）"),
    ]:
        (a, b), (c, d) = table  # [[分层成,分层败],[单层成,单层败]]
        print(f"\n-- {name}  来源：{src}")
        print(f"   独立组 2x2：分层 [{a},{b}]；单层 [{c},{d}]")
        print(f"   Fisher 精确双侧 p = {fisher_exact_2sided(a,b,c,d):.6f}")
        print(f"   配对结构（若同编号种子构成配对）：a={paired['a']} b={paired['b']} "
              f"c={paired['c']} d={paired['d']}")
        print(f"   McNemar 精确双侧 p = "
              f"{mcnemar_exact(paired['b'], paired['c']):.6f}")

    print("\n-- 敏感性：分层固定 5/5，单层成功数 m 从 0 到 5（Fisher 双侧）")
    print("   m(单层成功/5) | Fisher p | 是否<0.05")
    for m in range(0, 6):
        p = fisher_exact_2sided(5, 0, m, 5 - m)
        print(f"        {m}/5       | {p:7.4f} | {'是' if p < 0.05 else '否'}")
    print("   解读：现状 m=1 时 p=0.0476 仅勉强过线；单层只要多 1 个成功种子(m=2)，"
          "p 即升至 0.1667，结论翻转。n=5 下该显著性对单个 run 高度敏感。")

    if train_csv is not None:
        print(f"\n-- 从 CSV 读取逐种子配对：{train_csv}")
        rows = list(csv.DictReader(train_csv.open(encoding="utf-8-sig")))

        def pick(r: dict[str, str], *names: str) -> str:
            for nm in names:
                v = r.get(nm)
                if v is not None and str(v).strip() != "":
                    return str(v).strip()
            return ""

        uses_documented = any(
            not pick(r, "layered_success", "single_success")
            and (pick(r, "layered_success_documented", "single_success_documented"))
            for r in rows
        )
        if uses_documented:
            print("   注意：未发现权威 layered_success/single_success 列，改用 *_documented 列"
                  "（来自 RESULTS/THESIS/l3_ab 的文档陈述，非入库 evaluation.json 核验值）；"
                  "证据等级见 evidence_grade 列，补齐原始 JSON 后请改用权威列。")
        a = b = c = d = 0
        used = 0
        for r in rows:
            ls = pick(r, "layered_success", "layered_success_documented")
            ss = pick(r, "single_success", "single_success_documented")
            if ls not in ("0", "1") or ss not in ("0", "1"):
                print(f"   跳过 seed={r.get('seed')}：成功标记缺失/非0-1（{ls!r},{ss!r}）")
                continue
            ls_i, ss_i = int(ls), int(ss)
            used += 1
            if ls_i and ss_i: a += 1; cell = "双成"
            elif ls_i and not ss_i: b += 1; cell = "仅分层"
            elif not ls_i and ss_i: c += 1; cell = "仅单层"
            else: d += 1; cell = "双败"
            grade = pick(r, "evidence_grade")
            print(f"   seed={r.get('seed'):>2}  L={ls_i} S={ss_i}  {cell}  证据等级={grade or 'NA'}")
        print(f"   有效配对 {used}：a={a} b={b} c={c} d={d}")
        if used:
            print(f"   配对率差 Δ={(b-c)/used:+.4f}；McNemar p={mcnemar_exact(b,c):.6g}；"
                  f"Newcombe CI={_fmt_ci(paired_rd_newcombe(a,b,c,d))}")
            # 还原独立 2x2
            l_ok, l_fail = a + b, c + d
            s_ok, s_fail = a + c, b + d
            print(f"   独立表：分层 [{l_ok},{l_fail}]；单层 [{s_ok},{s_fail}]；"
                  f"Fisher p={fisher_exact_2sided(l_ok,l_fail,s_ok,s_fail):.6f}")
    else:
        print("\n   （未提供 --train-csv；逐种子评估值在公开仓库缺 evaluation.json 凭据，"
              "见修订报告“五种子索引待补清单”。补齐 CSV 后本脚本可直接重算。）")


# ============================================================================ #
# 四、Evidence 层（选定 checkpoint 的冻结评估）
# ============================================================================ #
def find_evidence(root: pathlib.Path) -> dict[str, pathlib.Path]:
    found: dict[str, pathlib.Path] = {}
    if not root.exists():
        return found
    patterns = {
        "sequence_layered": "**/sequence_layered.json",
        "sequence_single": "**/sequence_single.json",
        "sequence_oracle": "**/sequence_oracle.json",
        "sequence_zero": "**/sequence_zero.json",
        "generalization": "**/generalization_and_s2.json",
        "velocity": "**/velocity_s0.json",
    }
    for key, pat in patterns.items():
        hits = sorted(root.rglob(pat))
        if hits:
            found[key] = hits[0]
    return found


def evidence_layer_report(evid_dir: pathlib.Path | None, repo: pathlib.Path | None) -> None:
    print("\n" + "=" * 78)
    print("B. 冻结评估层（选定 checkpoint × E=0..19；嵌套重复测量，非独立训练样本）")
    print("=" * 78)

    root = evid_dir if evid_dir is not None else (repo / "reports" / "evidence" if repo else None)
    if root is None or not root.exists():
        print("未找到 evidence 目录。请在 go2w 仓库根运行：python scripts/go2w_paired_stats.py --repo .")
        print("以下仅给出远程已核实的聚合结果（完整逐集配对请在本地仓库运行）：")
        print("  - sequence layered 20/20 (steps 恒 474) vs single 0/20 (steps 恒 52, fall=1)")
        print("    配对 b=20,c=0：McNemar 精确双侧 p≈1.907e-6；但仅对应 layered_B_seed0 与 single_A_seed0 两个具名 checkpoint。")
        print("  - oracle 20/20 (steps 恒 501) vs trained S1 20/20 (steps 恒 474)：成功率无差异；步数差恒为 27。")
        print("  - 泛化 MuJoCo：layered 80/80 vs single 0/80（4 几何×20，同一对 checkpoint，嵌套）。")
        return

    files = find_evidence(root)
    print(f"evidence 根目录：{root}")
    for k, p in files.items():
        print(f"  发现 {k:18s}: {p.relative_to(root) if p.is_relative_to(root) else p}")

    def eps_of(key: str, collection: str = "root") -> list[dict[str, Any]] | None:
        if key not in files:
            return None
        cols = episode_collections(load_json(files[key]))
        if collection == "root":
            for name, eps in cols:
                if name == "root":
                    return eps
        for name, eps in cols:
            if name == collection:
                return eps
        return cols[0][1] if cols else None

    # B1. sequence layered vs single（同一冻结种子，但两个不同 checkpoint）
    if "sequence_layered" in files and "sequence_single" in files:
        la = eps_of("sequence_layered"); sb = eps_of("sequence_single")
        if la and sb:
            meta_l = load_json(files["sequence_layered"]).get("summary", {})
            meta_s = load_json(files["sequence_single"]).get("summary", {})
            pair = pair_binary(la, sb)
            print_binary_block(
                "B1. 四阶段序列：layered vs single（按评估种子 seed 配对）",
                pair, f"layered[{meta_l.get('checkpoint')}]", f"single[{meta_s.get('checkpoint')}]",
                "这是两个“选定 checkpoint”在同一组 E=0..19 上的条件对比；single 侧是失败代表 "
                "single_A_seed0，不能代表单层 5 个训练种子（其中 seed2 训练成功）。")
            for nm, rows in [("layered", la), ("single", sb)]:
                diag = diagnose_constant(rows, "steps")
                if diag.get("constant"):
                    print(f"  ⚠️ {nm} steps 零方差：{diag['n']} 集全部 = {diag['unique_values']}；"
                          f"该步数是确定性终止长度，不是带抽样分布的完成时间，勿做配对 t/CI。")
                misses = [m for m in (miss_of(e) for e in rows) if m is not None]
                if misses and (max(misses) - min(misses) < 1e-6):
                    print(f"  ⚠️ {nm} 终点误差近恒定：range=[{min(misses):.4f}, {max(misses):.4f}] m。")
            print("  ⚠️ 独立性/有效样本量（已由 locomotion/sim2sim/go2_env.py reset 确认机制）：")
            print("     sequence 任务里 _sample_velocity_command 的随机指令流被阶段机 "
                  "stage_update.command 覆盖、不进入观测；seed 仅改变初始全局位姿 (x,y,yaw)，")
            print("     而观测/动作/目标航点均为 body-frame 局部量，确定性 ONNX+MuJoCo 下 20 集是")
            print("     同一条局部轨迹的刚体变换重放（行为层 n_eff≈1，非 20 个 iid Bernoulli）。")
            print("     → 此处 McNemar p≈1.9e-6 与 CP 区间建立在 iid 假设上，会显著夸大证据强度；")
            print("       只能表述为‘20 个初始位姿变换下结局一致’，频率派推断回到 A 节训练种子层。")
            print("     对照：velocity 任务随机指令流真正入观测（vx_rmse 有 SD）、s2 推力有变异，")
            print("           那两类轴的跨种子方差是真实的；默认 sequence 轴在修复随机源前无判别力。")

    # B2. oracle vs trained S1（同一 S0、同 20 种子，都成功；比较连续步数/误差）
    if "sequence_oracle" in files and "sequence_layered" in files:
        oa = eps_of("sequence_oracle"); tr = eps_of("sequence_layered")
        if oa and tr:
            pair = pair_binary(tr, oa)  # A=trained, B=oracle
            print_binary_block(
                "B2. 归因消融：Trained S1 vs Oracle 规则直连 S0（同 S0、同种子）",
                pair, "trained_S1", "oracle",
                "两者成功率都饱和（20/20），成功率差无信息量；应比较步数/终点误差等连续量，"
                "但需先确认其是否有跨种子方差。")
            d_steps = pair_steps(oa, tr, field="steps")  # oracle - trained
            ds = paired_continuous(d_steps)
            print(f"  步数差(oracle−trained)：n={ds['n']} mean={ds['mean']:.3f} sd={ds['sd']:.4g} "
                  f"range=[{ds['min']:.0f},{ds['max']:.0f}]")
            if ds["zero_variance"]:
                print("  ⚠️ 差值恒定（sd=0）：27 步是两套确定性阶段配置的固定长度差，"
                      "不是从样本估计的平均效率增益；不应报告为 mean±CI 或声称统计显著。"
                      "相对基准：27/501=5.39%（oracle 为基，即 S1 快 5.4%）；"
                      "27/474=5.70%（trained 为基，即 oracle 慢 5.7%）。")
            # 终点误差配对（坐标现算）
            mo = {e.get("seed"): miss_of(e) for e in oa}
            mt = {e.get("seed"): miss_of(e) for e in tr}
            common = sorted((k for k in set(mo) & set(mt) if k is not None), key=str)
            d_miss: list[float] = []
            for k in common:
                va, vb = mo[k], mt[k]
                if va is not None and vb is not None:
                    d_miss.append(va - vb)
            if common and len(d_miss) == len(common):
                dm = paired_continuous(d_miss)
                print(f"  终点误差差(oracle−trained, m)：mean={dm['mean']:.4f} sd={dm['sd']:.4g} "
                      f"range=[{dm['min']:.4f},{dm['max']:.4f}]"
                      + ("（近恒定，疑似确定性等价重放）" if dm["zero_variance"] or dm["sd"] < 1e-6 else ""))

    # B3. 泛化矩阵（4 几何 × 20；按 (variant,seed) 配对，逐几何给检验，整体仅描述）
    if "generalization" in files:
        data = load_json(files["generalization"])
        gl = data.get("generalization_layered", {}).get("episodes")
        gs = data.get("generalization_single", {}).get("episodes")
        if isinstance(gl, list) and isinstance(gs, list):
            print("\n### B3. 未见几何泛化：layered vs single（逐 variant 配对；整体 80 对为嵌套数据）")
            variants = sorted({e.get("variant") for e in gl if e.get("variant")})
            for v in variants:
                av = [e for e in gl if e.get("variant") == v]
                bv = [e for e in gs if e.get("variant") == v]
                p = pair_binary(av, bv, with_variant=True)
                print(f"  - {v:24s} n={p['n']:2d}  a={p['a']:2d} b={p['b']:2d} "
                      f"c={p['c']:2d} d={p['d']:2d}  McNemar p={mcnemar_exact(p['b'], p['c']):.3g}")
            print("  提醒：4 个几何共用同一对 checkpoint，跨几何不独立；80/80 vs 0/80 的"
                  "“n=80”是条件数而非独立重复，方法级结论仍回到 A 节训练种子。")
            print("  口径冲突：reports/training/generalization.json（Isaac 侧、不同几何集合 "
                  "+90/-90/3m）记录 single 合计 40/80（baseline 与 long-leg 各 20/20），"
                  "与 MuJoCo 选定 single_A_seed0 的 0/80 不是同一 checkpoint/后端，引用时必须分开。")

    # B4. velocity 单组描述（若有）
    if "velocity" in files:
        v = load_json(files["velocity"]).get("summary", {})
        print("\n### B4. 速度跟踪（单组，无配对对照）")
        print(f"  vx_rmse={v.get('vx_rmse_mean')} ± {v.get('vx_rmse_std')}；"
              f"wz_rmse={v.get('wz_rmse_mean')} ± {v.get('wz_rmse_std')}；"
              f"fall_rate={v.get('fall_rate')}；checkpoint={v.get('checkpoint')}")
        print("  该文件为单策略描述统计；与 C0 脚本基线的跨方法比较请用 c0_baseline.json 另行配对/检验。")


# ============================================================================ #
# 五、selftest
# ============================================================================ #
def selftest() -> int:
    def close(x, y, tol=2e-3):
        assert abs(x - y) <= tol, f"{x} != {y}"

    close(fisher_exact_2sided(5, 0, 1, 4), 0.047619, 1e-5)
    close(fisher_exact_2sided(3, 0, 1, 2), 0.4, 1e-9)
    close(fisher_exact_2sided(5, 0, 2, 3), 0.166667, 1e-5)
    assert mcnemar_exact(4, 0) == 0.125
    close(mcnemar_exact(20, 0), 1.90735e-6, 1e-9)
    assert mcnemar_exact(0, 0) == 1.0
    close(clopper_pearson(20, 20)[0], 0.8316, 5e-4)
    close(clopper_pearson(0, 20)[1], 0.1684, 5e-4)
    close(wilson_interval(20, 20)[0], 0.8389, 5e-3)
    ci = paired_rd_newcombe(1, 4, 0, 0)
    assert ci is not None and -1 <= ci[0] <= 0.8 <= ci[1] <= 1.0
    ci2 = paired_rd_newcombe(0, 20, 0, 0)
    assert ci2 is not None and ci2[0] > 0.7 and ci2[1] == 1.0
    # 配对逻辑
    A = [{"seed": i, "success": True, "steps": 474} for i in range(20)]
    B = [{"seed": i, "success": False, "steps": 52} for i in range(20)]
    p = pair_binary(A, B)
    assert (p["a"], p["b"], p["c"], p["d"], p["n"]) == (0, 20, 0, 0, 20)
    assert mcnemar_exact(p["b"], p["c"]) < 2e-6
    # variant 配对
    Av = [{"variant": "g1", "seed": i, "success": True} for i in range(5)]
    Bv = [{"variant": "g1", "seed": i, "success": False} for i in range(5)]
    assert pair_binary(Av, Bv, with_variant=True)["b"] == 5
    print("[selftest] 全部断言通过：Fisher / McNemar / CP / Wilson / Newcombe / 配对对齐。")
    print("  Fisher[[5,0],[1,4]]=0.047619；McNemar(4,0)=0.125；McNemar(20,0)=1.907e-6；"
          "CP(20/20)下界≈0.8316；CP(0/20)上界≈0.1684。")
    return 0


# ============================================================================ #
# CLI
# ============================================================================ #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="go2w 配对统计与证据层级复核（只读、纯标准库）")
    ap.add_argument("--repo", type=pathlib.Path, default=pathlib.Path("."),
                    help="go2w-locomotion 仓库根目录（默认当前目录）")
    ap.add_argument("--evidence-dir", type=pathlib.Path, default=None,
                    help="直接指定 reports/evidence 目录（优先于 --repo 推导）")
    ap.add_argument("--train-csv", type=pathlib.Path, default=None,
                    help="补齐后的逐训练种子索引 CSV（列：seed,layered_success,single_success,...）")
    ap.add_argument("--selftest", action="store_true", help="运行内置已知答案断言后退出")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    print("=" * 78)
    print("go2w-locomotion 统计复核（只读）。核心原则：评估回合数 ≠ 独立训练种子数。")
    print("=" * 78)
    training_layer_report(args.train_csv)
    evidence_layer_report(args.evidence_dir, args.repo)

    print("\n" + "=" * 78)
    print("方法学结论（选择检验前先确认设计，而非挑显著结果）")
    print("=" * 78)
    print("""
1) 方法级主张（分层是否提高训练可靠性）的独立单位是训练种子 n=5/组：
   - 若 A/B 是独立进程、仅共用 seed 编号标签（train_ab.py 现状：无共享随机数流/CRN），
     主分析应采用独立组 Fisher（p=0.0476），并同时报告每组精确 CI 与率差 CI；
   - McNemar p=0.125 只在“同编号种子构成真配对（共享初始化/采样随机数）”时才匹配设计，
     而该前提当前未被代码保证，且不一致对仅 4 个、功效极低（n_discordant=4 时最小双侧 p=0.125）。
   - 两种检验都应预先声明，不能看到 p 后二选一；最稳妥是把训练种子补到 ≥10/组（或做 CRN 配对重跑）。
2) 20 个冻结评估种子给出的是“某一个 checkpoint”的条件性能与二项不确定性
   （20/20 的 CP 95% 下界仅 0.832；0/20 上界 0.168），不含训练种子间方差；
   要做方法级评估推断，应让每个训练种子 checkpoint 都跑同一 E=0..19，再按训练种子聚合（嵌套/混合分析）。
3) 【已由源码确认】locomotion/sim2sim/go2_env.py 的 reset() 中，sequence 任务的随机速度指令被
   阶段机 stage_update.command 覆盖、不进入观测；seed 仅改变初始全局位姿 (x,y,yaw)，而观测/动作/
   目标航点都是 body-frame 局部量。确定性 ONNX+MuJoCo 下 E=0..19 是同一条局部轨迹的刚体变换重放
   （steps 恒定、oracle 终点误差仅 1e-8 级浮点差），行为层 n_eff≈1，并非 20 个 iid 试验；
   因此 sequence 上的 McNemar p≈1.9e-6 与 CP 区间会夸大证据，只能表述为“20 个初始位姿变换下结局一致”。
   修复方向：让 seed 驱动策略可见/动力学相关的变异源（初始关节扰动、观测/动作噪声与延迟、
   seed 化推力时机/方向、body-frame 内连续采样的任务几何与难度），并让每个训练种子 checkpoint
   都跑同一 E 集；补分段耗时/超调/实际首次到达步等连续指标。velocity 与 S2 推力轴已有真实变异，可作对照。
4) 所有数字必须能回溯到 reports/evidence 原始 JSON 与 reports/training run 包；
   公开仓库目前缺 5 种子逐 run 的 evaluation.json（9/10 训练报告标注缺失），
   且 5 对 run 横跨多个 commit、single seed4 使用不同 commit，需在论文中声明版本/配对混杂。
""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
