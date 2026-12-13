#!/usr/bin/env python3
"""
scripts/run_abc_global_sweep.py (Standard-Library Only, Multi-Core Parallel)

Runs a joint Latin Hypercube Sampling (LHS) + Backcast-Filtered Approximate Bayesian
Computation (ABC) & Global Sensitivity (Spearman Rank Correlation) sweep across
all DOMINANT (19) and MODERATE (14) UNOBSERVED parameters simultaneously.

Features:
  - Draws N_DRAWS (default 5,000) stratified Latin Hypercube samples across all
    33 DOMINANT + MODERATE continuous parameters (and both PosFloor / ZeroFloor_Stress
    regimes, or unified with P12/P58/P59 swept across their full joint bounds).
  - Evaluates each joint parameter vector on the exact Layer B model (2015 -> 2036).
  - Applies two empirical filters:
      1. Backcast Gate (`2015->2025` |Sim - Obs| <= 2.0 pp on P_rep, M, C)
      2. Backcast + Pew 2023-24 RLS-III Gate (also requires simulated raised-in
         retention within Pew 2023-24 95% CI: 34.43% +/- 10.5 pp, i.e. [23.9%, 45.0%])
  - Computes:
      * Acceptance rates & posterior parameter shifts (which weak-data priors
        historical data actually constrains!)
      * Full joint 2036 distribution [P5, P10, P25, P50, P75, P90, P95] for
        E1, J_full, J_d2d, P_rep, PIMI, C, C_rural, and M
      * Spearman rank correlations (global sensitivity) across all 33 swept params
      * Tipping-point / interaction diagnostics (comparing severe-collapse tail
        J_full <= -70% vs moderate tail J_full >= -45%)
  - Writes `outputs/abc_global_sweep_results.json`.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import os
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_model as rm  # noqa: E402

OUT_JSON = ROOT / "outputs" / "abc_global_sweep_results.json"

# Global worker context (initialized once per worker process)
_G_DATA = None
_G_BASE_PARAMS = None
_G_CRN_BANK = None
_G_SWEPT_META = None


def _init_worker(data, base_params, crn_bank, swept_meta):
    global _G_DATA, _G_BASE_PARAMS, _G_CRN_BANK, _G_SWEPT_META
    _G_DATA = data
    _G_BASE_PARAMS = base_params
    _G_CRN_BANK = crn_bank
    _G_SWEPT_META = swept_meta


def _eval_one_draw(args: Tuple[int, List[float], bool]) -> Dict[str, Any]:
    draw_id, u_vec, stress_zf = args
    p = dict(_G_BASE_PARAMS)
    if stress_zf:
        p.update(rm.ZERO_FLOOR_OVERRIDES)

    sampled_vals = {}
    zf_keys = set(rm.ZERO_FLOOR_OVERRIDES.keys())
    for (name, lo, hi, is_cat), u in zip(_G_SWEPT_META, u_vec):
        if is_cat:
            val = hi if u >= 0.5 else lo
        elif stress_zf and name in zf_keys:
            # In ZeroFloor_Stress regime, sweep around stress override rather than overwriting it with trend range
            ov = rm.ZERO_FLOOR_OVERRIDES[name]
            span = max(abs(hi - lo) * 0.5, abs(ov) * 0.25)
            val = max(min(lo, ov) - 0.0, ov + (u - 0.5) * span)
            if name == "ai_conv_decay_post25":
                val = max(0.55, min(0.92, val))
        else:
            val = lo + u * (hi - lo)
        p[name] = val
        sampled_vals[name] = val

    # Evaluate across M_SEEDS CRN seeds (default 2 seeds per draw for fast 5,000-draw joint coverage)
    runs = [
        rm.run_single_seed_lb(_G_DATA, p, c, stress_zero_floor=stress_zf, feedback_on=True, end_year=2036)
        for c in _G_CRN_BANK
    ]
    panel = _G_DATA["panel"]
    obs_p_chg = (float(panel[2025]["avg_publishers"]) / float(panel[2015]["avg_publishers"]) - 1.0) * 100.0
    obs_m_chg = (float(panel[2025]["memorial_attendance"]) / float(panel[2015]["memorial_attendance"]) - 1.0) * 100.0
    obs_c_chg = (float(panel[2025]["congregations"]) / float(panel[2015]["congregations"]) - 1.0) * 100.0

    def mean_chg(key: str, yr: int, sub: str = "") -> float:
        vals = []
        for r in runs:
            y15, yy = r["yearly"][2015], r["yearly"][yr]
            v15 = y15["estimands"][key] if sub == "est" else y15[key]
            vy = yy["estimands"][key] if sub == "est" else yy[key]
            vals.append((vy / max(1e-9, v15) - 1.0) * 100.0)
        return statistics.mean(vals)

    p25_err = mean_chg("P_rep", 2025) - obs_p_chg
    m25_err = mean_chg("M", 2025) - obs_m_chg
    c25_err = mean_chg("C", 2025) - obs_c_chg
    passes_bc = (abs(p25_err) <= 2.0) and (abs(m25_err) <= 2.0) and (abs(c25_err) <= 2.0)
    passes_bc_3pp = (abs(p25_err) <= 3.0) and (abs(m25_err) <= 3.0) and (abs(c25_err) <= 3.0)

    # Pew raised-in retention check (exact same formula as run_model.py unit test)
    pew_ret = p["p_bapt_teen_base"] * p["p_retain_post_bapt"] * 100.0
    passes_pew = (23.9 <= pew_ret <= 45.0)  # Pew 2023-24 RLS-III 34.43% +/- 1.96*5.27 pp

    return {
        "id": draw_id,
        "regime": "ZeroFloor_Stress" if stress_zf else "PosFloor_Trend",
        "passes_bc": passes_bc,
        "passes_bc_pew": passes_bc and passes_pew,
        "passes_bc3_pew": passes_bc_3pp and passes_pew,
        "bc_err": [round(p25_err, 2), round(m25_err, 2), round(c25_err, 2)],
        "pew_ret_pct": round(pew_ret, 2),
        "out_2036": {
            "E1": round(mean_chg("E1_2015_rules", 2036, "est"), 2),
            "J_full": round(mean_chg("E3_J_full", 2036, "est"), 2),
            "J_d2d": round(mean_chg("E4_d2d_10h", 2036, "est"), 2),
            "P_rep": round(mean_chg("E5_P_rep", 2036, "est"), 2),
            "PIMI": round(mean_chg("E6_PIMI", 2036, "est"), 2),
            "C": round(mean_chg("C", 2036), 2),
            "C_rural": round(mean_chg("C_rural", 2036), 2),
            "M": round(mean_chg("M", 2036), 2),
        },
        "u": [round(x, 4) for x in u_vec],
    }


def quantile(vals: List[float], q: float) -> float:
    s = sorted(vals)
    if not s:
        return 0.0
    pos = (len(s) - 1) * q
    lo = int(math.floor(pos))
    hi = min(len(s) - 1, int(math.ceil(pos)))
    return s[lo] if lo == hi else s[lo] + (s[hi] - s[lo]) * (pos - lo)


def spearman_corr(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 5:
        return 0.0

    def rank(arr: List[float]) -> List[float]:
        order = sorted(range(n), key=lambda i: arr[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and arr[order[j + 1]] == arr[order[i]]:
                j += 1
            avg_r = 0.5 * (i + j) + 1.0
            for k in range(i, j + 1):
                r[order[k]] = avg_r
            i = j + 1
        return r

    rx, ry = rank(xs), rank(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return round(num / den, 4) if den > 1e-12 else 0.0


def build_lhs(n_draws: int, n_dim: int, seed: int) -> List[List[float]]:
    rng = random.Random(seed)
    cols = []
    for _ in range(n_dim):
        perm = list(range(n_draws))
        rng.shuffle(perm)
        cols.append([(p + rng.random()) / n_draws for p in perm])
    return [[cols[d][i] for d in range(n_dim)] for i in range(n_draws)]


def summarize_subset(rows: List[Dict[str, Any]], swept_meta: List[Tuple[str, Any, Any, bool]]) -> Dict[str, Any]:
    if not rows:
        return {"n": 0}
    metrics = ("E1", "J_full", "J_d2d", "P_rep", "PIMI", "C", "C_rural", "M")
    dist = {}
    for m in metrics:
        vs = [r["out_2036"][m] for r in rows]
        dist[m] = {
            "mean": round(statistics.mean(vs), 2),
            "sd": round(statistics.stdev(vs), 2) if len(vs) > 1 else 0.0,
            "p05": round(quantile(vs, 0.05), 2),
            "p10": round(quantile(vs, 0.10), 2),
            "p25": round(quantile(vs, 0.25), 2),
            "p50": round(quantile(vs, 0.50), 2),
            "p75": round(quantile(vs, 0.75), 2),
            "p90": round(quantile(vs, 0.90), 2),
            "p95": round(quantile(vs, 0.95), 2),
        }

    # Global sensitivity: Spearman rank correlation of each swept param with J_full, P_rep, C, M
    sens = []
    for idx, (name, lo, hi, is_cat) in enumerate(swept_meta):
        us = [r["u"][idx] for r in rows]
        r_jf = spearman_corr(us, [r["out_2036"]["J_full"] for r in rows])
        r_pr = spearman_corr(us, [r["out_2036"]["P_rep"] for r in rows])
        r_c = spearman_corr(us, [r["out_2036"]["C"] for r in rows])
        r_m = spearman_corr(us, [r["out_2036"]["M"] for r in rows])
        post_mean_u = round(statistics.mean(us), 3)
        sens.append({
            "name": name,
            "post_mean_u": post_mean_u,  # 0.500 = unconstrained; shift shows backcast learning!
            "rho_J_full": r_jf,
            "rho_P_rep": r_pr,
            "rho_C": r_c,
            "rho_M": r_m,
            "max_abs_rho": round(max(abs(r_jf), abs(r_pr), abs(r_c), abs(r_m)), 4),
        })
    sens.sort(key=lambda x: x["max_abs_rho"], reverse=True)

    # Tipping-point tail probabilities
    n = len(rows)
    tails = {
        "prob_J_full_le_minus50": round(sum(1 for r in rows if r["out_2036"]["J_full"] <= -50.0) / n * 100.0, 1),
        "prob_J_full_le_minus60": round(sum(1 for r in rows if r["out_2036"]["J_full"] <= -60.0) / n * 100.0, 1),
        "prob_J_full_le_minus70": round(sum(1 for r in rows if r["out_2036"]["J_full"] <= -70.0) / n * 100.0, 1),
        "prob_P_rep_le_minus15": round(sum(1 for r in rows if r["out_2036"]["P_rep"] <= -15.0) / n * 100.0, 1),
        "prob_C_le_minus35": round(sum(1 for r in rows if r["out_2036"]["C"] <= -35.0) / n * 100.0, 1),
        "prob_C_le_minus50": round(sum(1 for r in rows if r["out_2036"]["C"] <= -50.0) / n * 100.0, 1),
    }
    return {"n": n, "quantiles_2036": dist, "tail_probs_pct": tails, "top_global_drivers": sens[:15], "all_global_drivers": sens}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=5000, help="Total LHS draws (split 50/50 PosFloor vs ZeroFloor_Stress)")
    ap.add_argument("--seeds", type=int, default=2, help="CRN seeds per draw")
    ap.add_argument("--workers", type=int, default=max(1, os.cpu_count() or 4))
    ap.add_argument("--focus-beta315", action="store_true", help="Fix tau_prior_family=Beta(3,1.5) and widen P02 low bound to 0.05 (Pew R8-02 test)")
    ap.add_argument("--out", default=str(OUT_JSON), help="Output JSON path")
    args = ap.parse_args()

    t0 = time.time()
    raw_reg, base_params = rm.load_registry()
    data = rm.load_panel_data()
    crn_bank = rm.precompute_crn_bank(rm.SEED + 777, args.seeds, rm.N_SIM_CONGS, 25)

    # Sweep all DOMINANT + MODERATE parameters simultaneously
    swept_meta = []
    for p in raw_reg["parameters"]:
        if p.get("sensitivity_class") in ("DOMINANT", "MODERATE"):
            if args.focus_beta315 and p["name"] == "tau_prior_family":
                continue
            is_cat = isinstance(p["low"], str)
            lo = 0.05 if (args.focus_beta315 and p["name"] == "zoom_wknd_share_2025") else p["low"]
            swept_meta.append((p["name"], lo, p["high"], is_cat))

    n_half = args.draws // 2
    lhs_pos = build_lhs(n_half, len(swept_meta), seed=20261213)
    lhs_zf = build_lhs(args.draws - n_half, len(swept_meta), seed=20261214)

    tasks = [(i, lhs_pos[i], False) for i in range(n_half)] + [
        (n_half + i, lhs_zf[i], True) for i in range(len(lhs_zf))
    ]
    print(f"[INFO] Launching {len(tasks)} joint LHS draws x {len(swept_meta)} params x {args.seeds} CRN seeds on {args.workers} workers...", flush=True)

    results_all = []
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=args.workers,
        initializer=_init_worker,
        initargs=(data, base_params, crn_bank, swept_meta),
    ) as ex:
        for idx, res in enumerate(ex.map(_eval_one_draw, tasks, chunksize=10), 1):
            results_all.append(res)
            if idx % 500 == 0 or idx == len(tasks):
                n_bc = sum(1 for r in results_all if r["passes_bc"])
                n_bp = sum(1 for r in results_all if r["passes_bc_pew"])
                print(f"[PROG] {idx}/{len(tasks)} done ({time.time()-t0:.1f}s) | pass_bc={n_bc} ({n_bc/idx*100:.1f}%) | pass_bc_pew={n_bp} ({n_bp/idx*100:.1f}%)", flush=True)

    pos_all = [r for r in results_all if r["regime"] == "PosFloor_Trend"]
    zf_all = [r for r in results_all if r["regime"] == "ZeroFloor_Stress"]
    pos_abc = [r for r in pos_all if r["passes_bc_pew"]]
    zf_abc = [r for r in zf_all if r["passes_bc_pew"]]
    both_abc = [r for r in results_all if r["passes_bc_pew"]]
    pos_abc3 = [r for r in pos_all if r["passes_bc3_pew"]]
    zf_abc3 = [r for r in zf_all if r["passes_bc3_pew"]]

    summary = {
        "n_draws_total": len(results_all),
        "n_params_swept": len(swept_meta),
        "swept_params": [m[0] for m in swept_meta],
        "seeds_per_draw": args.seeds,
        "elapsed_sec": round(time.time() - t0, 1),
        "acceptance_rates_pct": {
            "all_passes_bc_2pp": round(sum(1 for r in results_all if r["passes_bc"]) / len(results_all) * 100.0, 2),
            "all_passes_bc_2pp_pew": round(len(both_abc) / len(results_all) * 100.0, 2),
            "pos_passes_bc_2pp_pew": round(len(pos_abc) / max(1, len(pos_all)) * 100.0, 2),
            "zf_passes_bc_2pp_pew": round(len(zf_abc) / max(1, len(zf_all)) * 100.0, 2),
            "pos_passes_bc_3pp_pew": round(len(pos_abc3) / max(1, len(pos_all)) * 100.0, 2),
            "zf_passes_bc_3pp_pew": round(len(zf_abc3) / max(1, len(zf_all)) * 100.0, 2),
        },
        "unfiltered_all": summarize_subset(results_all, swept_meta),
        "abc_2pp_both": summarize_subset(both_abc, swept_meta),
        "abc_2pp_PosFloor_Trend": summarize_subset(pos_abc, swept_meta),
        "abc_2pp_ZeroFloor_Stress": summarize_subset(zf_abc, swept_meta),
        "abc_3pp_PosFloor_Trend": summarize_subset(pos_abc3, swept_meta),
        "abc_3pp_ZeroFloor_Stress": summarize_subset(zf_abc3, swept_meta),
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {out_path} in {summary['elapsed_sec']}s | ABC 2pp: Pos={len(pos_abc)}, ZF={len(zf_abc)} | ABC 3pp: Pos={len(pos_abc3)}, ZF={len(zf_abc3)}", flush=True)


if __name__ == "__main__":
    main()
