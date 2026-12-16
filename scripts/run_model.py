#!/usr/bin/env python3
"""
scripts/run_model.py — U.S. JW Demographic & Network Contraction Model (v6.8, Round 6 Fixes)

Single Source of Truth executable model (Pure Python 3 Standard Library, deterministic CRN ensemble).
Reads exclusively from:
  - data/us_watchtower_panel_1950_2025.sqlite (watchtower_panel_wide + exact NVSR 75-05 Tables 2-3)
  - data/sources/external/wt_stats.csv (for V1/R1 global descriptive stats)
  - params_registry.json (66 registered UNOBSERVED parameters)

Outputs:
  - outputs/results.json
  - 6.sensitivity_ledger.md (regenerated programmatically)
  - params_registry.json (updated with tested=true and full-estimand OAT swings)

CLI:
  python3 scripts/run_model.py                      # Full CRN ensemble + 66-param sweep + ledger
  python3 scripts/run_model.py --seed-offset 1000   # Independent seed-block stability check
  python3 scripts/run_model.py --ablate AX1         # Single-axiom ablation check (AX1..AX9, N1..N5)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import math
import random
import sqlite3
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "us_watchtower_panel_1950_2025.sqlite"
WT_CSV_PATH = ROOT / "data" / "sources" / "external" / "wt_stats.csv"
REG_PATH = ROOT / "params_registry.json"
OUT_DIR = ROOT / "outputs"
OUT_JSON = OUT_DIR / "results.json"
LEDGER_MD = ROOT / "6.sensitivity_ledger.md"

SEED = 20261212
ENSEMBLE_M = 40
N_SIM_CONGS = 400
BACKCAST_TOL_PP = 2.0
ZERO_FLOOR_OVERRIDES = {"ai_conv_decay_annual": 0.75, "stress_youth_exit_add": 0.008}


def sigmoid(x: float) -> float:
    if x >= 0.0:
        z = math.exp(-min(x, 60.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(x, -60.0))
    return z / (1.0 + z)


def logit(p: float) -> float:
    p = max(1e-6, min(1.0 - 1e-6, p))
    return math.log(p / (1.0 - p))


def load_registry() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    raw = json.loads(REG_PATH.read_text(encoding="utf-8"))
    base_params: Dict[str, Any] = {p["name"]: p["base"] for p in raw["parameters"]}
    return raw, base_params


def load_panel_data(ablate: Optional[str] = None) -> Dict[str, Any]:
    """[N4] Load empirical panel and exact NVSR 75-05 Tables 2-3 hazards from SQLite (no synthetic mortality curve)."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "nvsr_2024_hazard_schedule" not in tables:
        conn.close()
        subprocess.run([sys.executable, str(ROOT / "scripts" / "add_pimi_and_mortality_to_db.py")], check=True)
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()

    panel: Dict[int, Dict[str, Any]] = {}
    for row in cur.execute("""
        SELECT year, peak_publishers, avg_publishers, baptisms, memorial_attendance,
               congregations, avg_bible_studies, total_hours, pioneers
        FROM watchtower_panel_wide ORDER BY year
    """):
        yr = int(row[0])
        panel[yr] = {
            "year": yr,
            "peak_publishers": row[1],
            "avg_publishers": row[2],
            "baptisms": row[3],
            "memorial_attendance": row[4],
            "congregations": row[5],
            "avg_bible_studies": row[6],
            "total_hours": row[7],
            "pioneers": row[8],
            "imputed_fields": [],
        }

    # Explicit linear bridge ONLY for missing 2017-2018 avg_publishers (flagged imputed=True per Note 4)
    p16 = panel[2016]["avg_publishers"]
    p19 = panel[2019]["avg_publishers"]
    if ablate != "N4":
        for yr in (2017, 2018):
            if panel[yr]["avg_publishers"] is None:
                frac = (yr - 2016) / 3.0
                panel[yr]["avg_publishers"] = round(p16 + frac * (p19 - p16), 1)
                panel[yr]["imputed_fields"].append("avg_publishers")

    # Load exact published single-year CDC/NCHS NVSR 75-05 Tables 2-3 (ages 0..100)
    qx_m = [0.0] * 101
    qx_f = [0.0] * 101
    w_ad_2014 = [0.0] * 101
    for age, qm, qf, _qjw, _q50, wad in cur.execute("""
        SELECT age, qx_male_per_1000, qx_female_per_1000,
               qx_jw_65f35m_per_1000, qx_us_5050_per_1000, w_adult_2014_pew
        FROM nvsr_2024_hazard_schedule ORDER BY age
    """):
        a = int(age)
        qx_m[a] = qm / 1000.0
        qx_f[a] = qf / 1000.0
        w_ad_2014[a] = wad
    conn.close()

    # Compute historical baseline all-pub mortality rate directly from exact NVSR 75-05 + Pew age weights (R2-09)
    # 2014 Pew adult weighted q + 8% minors (ages 10-17)
    q_ad_14 = sum(w_ad_2014[a] * (0.65 * qx_f[a] + 0.35 * qx_m[a]) for a in range(18, 101))
    q_mn_14 = sum(0.50 * (qx_f[a] + qx_m[a]) for a in range(10, 18)) / 8.0
    q_all_14 = 0.92 * q_ad_14 + 0.08 * q_mn_14

    # 2007 Pew RLS-I age distribution (21% 18-29, 39% 30-49, 25% 50-64, 15% 65+) weighted on exact NVSR 75-05
    lx_m = [0.0] * 101
    lx_f = [0.0] * 101
    lx_m[10], lx_f[10] = 99200.0, 99400.0
    for a in range(10, 100):
        lx_m[a + 1] = lx_m[a] * (1.0 - qx_m[a])
        lx_f[a + 1] = lx_f[a] * (1.0 - qx_f[a])
    lx_jw = [0.65 * lx_f[a] + 0.35 * lx_m[a] for a in range(101)]
    w_ad_07 = [0.0] * 101
    for lo, hi, sh in ((18, 29, 0.21), (30, 49, 0.39), (50, 64, 0.25), (65, 100, 0.15)):
        sl = sum(lx_jw[lo : hi + 1])
        for a in range(lo, hi + 1):
            w_ad_07[a] = sh * (lx_jw[a] / sl)
    q_ad_07 = sum(w_ad_07[a] * (0.65 * qx_f[a] + 0.35 * qx_m[a]) for a in range(18, 101))
    q_all_07 = 0.92 * q_ad_07 + 0.08 * q_mn_14

    return {
        "panel": panel,
        "qx_m": qx_m,
        "qx_f": qx_f,
        "w_ad_2014": w_ad_2014,
        "q_all_2007_nvsr": q_all_07,
        "q_all_2014_nvsr": q_all_14,
        "tranche_shares": _load_tranche_shares(DB_PATH),
    }


def _load_tranche_shares(db_path: Path) -> Dict[str, float]:
    """Load empirical T1-T7 shares from jw_tranche_summary (fallback to Dec 2026 verified shares)."""
    fallback = {
        "T1": 1400 / 11753, "T2": 385 / 11753, "T3": 1051 / 11753,
        "T4": 4724 / 11753, "T5": 606 / 11753, "T6": 2720 / 11753, "T7": 867 / 11753,
    }
    try:
        c = sqlite3.connect(db_path)
        rows = c.execute("SELECT tranche, congregations FROM jw_tranche_summary ORDER BY tranche").fetchall()
        c.close()
        tot = sum(r[1] for r in rows)
        if len(rows) == 7 and tot > 0:
            return {r[0]: r[1] / tot for r in rows}
    except Exception:
        pass
    return fallback


def compute_empirical_diagnostics(data: Dict[str, Any]) -> Dict[str, Any]:
    """[R2-12] Compute V1, V2, V3, V4, R1 directly from /data/ so render_docs.py has zero hardcoded stats."""
    panel = data["panel"]
    # V2: U.S. hours/baptism 1977 & 2016 + SY2016 non-pioneer hrs/pub/mo
    hpb_1977 = panel[1977]["total_hours"] / panel[1977]["baptisms"]
    hpb_2016 = panel[2016]["total_hours"] / panel[2016]["baptisms"]
    # V3: U.S. 2015->2025 congregations
    c15, c25 = panel[2015]["congregations"], panel[2025]["congregations"]
    c_chg = (c25 / c15 - 1.0) * 100.0
    c_16_19 = panel[2019]["congregations"] - panel[2016]["congregations"]
    c_16_19_share = abs(c_16_19) / abs(c25 - c15) * 100.0
    # V4: 1977 & 1978 implied residual rates
    r77 = (panel[1977]["baptisms"] - (panel[1977]["avg_publishers"] - panel[1976]["avg_publishers"])) / panel[1976]["avg_publishers"] * 100.0
    r78 = (panel[1978]["baptisms"] - (panel[1978]["avg_publishers"] - panel[1977]["avg_publishers"])) / panel[1977]["avg_publishers"] * 100.0

    # V1 & R1 from wt_stats.csv
    v1_n, v1_rose, v1_med_pp = 0, 0, 0.0
    r1_beta, r1_se, r1_ci = 0.0, 0.0, [0.0, 0.0]
    if WT_CSV_PATH.exists():
        by_c: Dict[str, Dict[int, Dict[str, float]]] = {}
        with WT_CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("confidence") == "suspect":
                    continue
                ck = row.get("country_key", "")
                try:
                    yr = int(row["service_year"])
                except Exception:
                    continue
                rec = {}
                for k in ("peak_pubs", "avg_pubs", "memorial", "congregations"):
                    try:
                        rec[k] = float(row[k])
                    except Exception:
                        pass
                by_c.setdefault(ck, {})[yr] = rec

        diffs = []
        r1_rows = []
        for ck, yrs in by_c.items():
            if 2015 in yrs and 2025 in yrs:
                r15, r25 = yrs[2015], yrs[2025]
                if r15.get("peak_pubs", 0) >= 1000 and r15.get("avg_pubs", 0) > 0 and r15.get("memorial", 0) > 0 and r25.get("avg_pubs", 0) > 0 and r25.get("memorial", 0) > 0:
                    d_pp = (r25["avg_pubs"] / r25["memorial"] - r15["avg_pubs"] / r15["memorial"]) * 100.0
                    diffs.append(d_pp)
            if 2015 in yrs and 2019 in yrs and 2025 in yrs:
                a, b, c = yrs[2015], yrs[2019], yrs[2025]
                if (a.get("peak_pubs", 0) >= 5000 and a.get("congregations", 0) > 0 and b.get("congregations", 0) > 0
                        and a.get("memorial", 0) > 0 and b.get("memorial", 0) > 0 and b.get("avg_pubs", 0) > 0 and c.get("avg_pubs", 0) > 0):
                    dc_15_19 = (b["congregations"] / a["congregations"] - 1.0) * 100.0
                    dm_15_19 = (b["memorial"] / a["memorial"] - 1.0) * 100.0
                    dp_19_25 = (c["avg_pubs"] / b["avg_pubs"] - 1.0) * 100.0
                    r1_rows.append((dc_15_19, dm_15_19, dp_19_25))
        if diffs:
            v1_n = len(diffs)
            v1_rose = sum(1 for d in diffs if d > 0)
            v1_med_pp = statistics.median(diffs)
        r1_n = len(r1_rows)
        if r1_n > 5:
            # [R3-03] 3x3 Multiple OLS: dp_19_25 ~ 1 + dc_15_19 + dm_15_19
            X = [[1.0, row[0], row[1]] for row in r1_rows]
            yv = [row[2] for row in r1_rows]
            XtX = [[sum(X[i][r] * X[i][c] for i in range(r1_n)) for c in range(3)] for r in range(3)]
            Xty = [sum(X[i][r] * yv[i] for i in range(r1_n)) for r in range(3)]
            a0, b0, c0 = XtX[0]
            d0, e0, f0 = XtX[1]
            g0, h0, i0 = XtX[2]
            det = a0 * (e0 * i0 - f0 * h0) - b0 * (d0 * i0 - f0 * g0) + c0 * (d0 * h0 - e0 * g0)
            inv = [
                [(e0 * i0 - f0 * h0) / det, (c0 * h0 - b0 * i0) / det, (b0 * f0 - c0 * e0) / det],
                [(f0 * g0 - d0 * i0) / det, (a0 * i0 - c0 * g0) / det, (c0 * d0 - a0 * f0) / det],
                [(d0 * h0 - e0 * g0) / det, (b0 * g0 - a0 * h0) / det, (a0 * e0 - b0 * d0) / det],
            ]
            beta = [sum(inv[r][col] * Xty[col] for col in range(3)) for r in range(3)]
            resid = [yv[k] - sum(X[k][col] * beta[col] for col in range(3)) for k in range(r1_n)]
            s2 = sum(ek * ek for ek in resid) / max(1, r1_n - 3)
            r1_beta = beta[1]
            r1_se = math.sqrt(max(0.0, s2 * inv[1][1]))
            r1_ci = [round(r1_beta - 1.96 * r1_se, 3), round(r1_beta + 1.96 * r1_se, 3)]

    return {
        "v1_n": v1_n,
        "v1_rose_pct": round(v1_rose / max(1, v1_n) * 100.0, 1),
        "v1_median_pp": round(v1_med_pp, 2),
        "v2_hpb_1977": round(hpb_1977, 0),
        "v2_hpb_2016": round(hpb_2016, 0),
        "v3_c15": int(c15),
        "v3_c25": int(c25),
        "v3_c_chg_pct": round(c_chg, 2),
        "v3_c_16_19_drop": int(c_16_19),
        "v3_c_16_19_share_pct": round(c_16_19_share, 2),
        "v3_pubs_per_cong_15": round(panel[2015]["avg_publishers"] / c15, 1),
        "v3_pubs_per_cong_25": round(panel[2025]["avg_publishers"] / c25, 1),
        "v4_r77_pct": round(r77, 2),
        "v4_r78_pct": round(r78, 2),
        "r1_n": r1_n,
        "r1_beta": round(r1_beta, 3),
        "r1_se": round(r1_se, 3),
        "r1_ci95": r1_ci,
        "r1_mde_80": round(2.8 * r1_se, 3),
    }


def compute_era_summary(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """[R1-06b, R1-23] Compute 7-era summary with explicit n_years per metric."""
    panel = data["panel"]
    eras = [
        ("1950-1965", "Post-War Expansion", 1950, 1965),
        ("1966-1976", "1975 Prophecy Bubble", 1966, 1976),
        ("1977-1978", "Post-1975 Crash", 1977, 1978),
        ("1979-1995", "Second Growth Wave", 1979, 1995),
        ("1996-2006", "Post-1995 / Internet Slowdown", 1996, 2006),
        ("2007-2016", "Pre-Consolidation Plateau", 2007, 2016),
        ("2017-2025", "Merger Wave & Post-2020", 2017, 2025),
    ]
    out = []
    for code, label, y0, y1 in eras:
        yrs = list(range(y0, y1 + 1))
        n_tot = len(yrs)
        pubs_obs = [(y, panel[y]["avg_publishers"]) for y in yrs
                    if panel[y]["avg_publishers"] is not None and "avg_publishers" not in panel[y]["imputed_fields"]]
        cagr = None
        if len(pubs_obs) >= 2:
            ya, pa = pubs_obs[0]
            yb, pb = pubs_obs[-1]
            cagr = ((pb / pa) ** (1.0 / (yb - ya)) - 1.0) * 100.0

        baps = [(y, panel[y]["baptisms"]) for y in yrs if panel[y]["baptisms"] is not None and y != 2014]
        mean_bap = sum(v for _, v in baps) / len(baps) if baps else None
        bap_pct = None
        if baps:
            ratios = [panel[y]["baptisms"] / panel[y]["avg_publishers"] * 100.0
                      for y, _ in baps if panel[y]["avg_publishers"]]
            bap_pct = sum(ratios) / len(ratios) if ratios else None

        ld_rates = []
        for y in yrs:
            if y - 1 in panel and panel[y]["baptisms"] is not None:
                p_cur, p_prev = panel[y]["avg_publishers"], panel[y - 1]["avg_publishers"]
                if p_cur and p_prev and "avg_publishers" not in panel[y]["imputed_fields"] and "avg_publishers" not in panel[y - 1]["imputed_fields"]:
                    ld_rates.append((panel[y]["baptisms"] - (p_cur - p_prev)) / p_prev * 100.0)
        mean_ld = sum(ld_rates) / len(ld_rates) if ld_rates else None

        hrs_pm, hrs_pb = [], []
        for y in yrs:
            h, p, b = panel[y]["total_hours"], panel[y]["avg_publishers"], panel[y]["baptisms"]
            if h and p:
                hrs_pm.append(h / (p * 12.0))
            if h and b:
                hrs_pb.append(h / b)

        mem_ratios = [panel[y]["avg_publishers"] / panel[y]["memorial_attendance"] * 100.0
                      for y in yrs if panel[y]["avg_publishers"] and panel[y]["memorial_attendance"]
                      and "avg_publishers" not in panel[y]["imputed_fields"]]
        pio_shares = [panel[y]["pioneers"] / panel[y]["avg_publishers"] * 100.0
                      for y in yrs if panel[y]["pioneers"] and panel[y]["avg_publishers"]
                      and "avg_publishers" not in panel[y]["imputed_fields"]]

        out.append({
            "era": code, "label": label, "n_total": n_tot,
            "n_pubs_obs": len(pubs_obs), "avg_pub_cagr_pct": round(cagr, 2) if cagr is not None else None,
            "n_baps": len(baps), "mean_baptisms": round(mean_bap, 0) if mean_bap is not None else None,
            "bap_pct_avg_pub": round(bap_pct, 2) if bap_pct is not None else None,
            "n_ld": len(ld_rates), "implied_ld_pct": round(mean_ld, 2) if mean_ld is not None else None,
            "n_hrs": len(hrs_pm), "hrs_per_pub_mo": round(sum(hrs_pm) / len(hrs_pm), 1) if hrs_pm else None,
            "n_hrs_bap": len(hrs_pb), "hrs_per_baptism": round(sum(hrs_pb) / len(hrs_pb), 0) if hrs_pb else None,
            "n_mem": len(mem_ratios), "avg_pub_over_mem_pct": round(sum(mem_ratios) / len(mem_ratios), 1) if mem_ratios else None,
            "n_pio": len(pio_shares), "pioneer_share_pct": round(sum(pio_shares) / len(pio_shares), 1) if pio_shares else None,
        })
    return out


def hist_q_rate(y: int, m_mult: float, data: Dict[str, Any]) -> float:
    """[R2-09] Historical active-congregation mortality rate derived directly from exact NVSR 75-05 anchors."""
    q07 = data["q_all_2007_nvsr"]
    q14 = data["q_all_2014_nvsr"]
    if y <= 2007:
        q0 = max(0.0065, q07 - (2007 - y) * 0.00007)
    elif y <= 2014:
        q0 = q07 + (y - 2007) / 7.0 * (q14 - q07)
    else:
        q0 = q14 + (y - 2014) * 0.00006
    return 1.0 - (1.0 - q0) ** m_mult


def compute_flow_ledger_1977_2025(data: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    """[R1-07, R2-09] 1977-2025 lower-bound residual R_t + living ex-JW stock X_t using exact NVSR 75-05."""
    panel = data["panel"]
    reac_rate = params["x_cond_reactivation_rate"]
    x_init_1977 = params["x_init_1977"]
    exjw_m_rat = params["exjw_mort_ratio"]

    rows_by_mult: Dict[str, List[Dict[str, Any]]] = {}
    for m_label, m_mult in (("0.85x", 0.85), ("1.00x", 1.00), ("1.20x", 1.20), ("1.35x", 1.35)):
        x_stock = x_init_1977
        recs = []
        for y in range(1977, 2026):
            p_cur = panel[y]["avg_publishers"]
            p_prev = panel[y - 1]["avg_publishers"]
            b_cur = panel[y]["baptisms"]
            m_cur = panel[y]["memorial_attendance"]
            imp = ("avg_publishers" in panel[y]["imputed_fields"]) or ("avg_publishers" in panel[y - 1]["imputed_fields"])
            r_t = b_cur - (p_cur - p_prev)
            q_y = hist_q_rate(y, m_mult, data)
            d_t = p_prev * q_y
            l_lb = r_t - d_t
            d_x = x_stock * (exjw_m_rat * q_y)
            reac = x_stock * (0.25 * reac_rate)
            x_stock = max(0.0, x_stock + max(0.0, l_lb) - d_x - reac)
            recs.append({
                "year": y, "avg_pubs": round(p_cur, 1),
                "memorial": round(m_cur, 1) if m_cur else None,
                "baptisms": round(b_cur, 1), "residual_R_t": round(r_t, 1),
                "modeled_deaths_D_t": round(d_t, 1), "implied_net_L_lb": round(l_lb, 1),
                "exjw_deaths_D_X": round(d_x, 1), "reactivation_Reac": round(reac, 1),
                "living_exjw_stock_X": round(x_stock, 1), "imputed": imp,
            })
        rows_by_mult[m_label] = recs

    summary = []
    for y in (1980, 1990, 2000, 2010, 2015, 2020, 2025):
        idx = y - 1977
        r100 = rows_by_mult["1.00x"][idx]
        summary.append({
            "year": y, "avg_pubs": r100["avg_pubs"], "memorial": r100["memorial"],
            "residual_R_t": r100["residual_R_t"], "deaths_D_t_100x": r100["modeled_deaths_D_t"],
            "exjw_deaths_D_X_100x": r100["exjw_deaths_D_X"],
            "X_085x": rows_by_mult["0.85x"][idx]["living_exjw_stock_X"],
            "X_100x": r100["living_exjw_stock_X"],
            "X_120x": rows_by_mult["1.20x"][idx]["living_exjw_stock_X"],
            "X_135x": rows_by_mult["1.35x"][idx]["living_exjw_stock_X"],
            "X_over_M_100x": round(r100["living_exjw_stock_X"] / r100["memorial"], 3) if r100["memorial"] else None,
            "M_over_P": round(r100["memorial"] / r100["avg_pubs"], 2) if r100["memorial"] else None,
        })
    return {"x_init_1977": x_init_1977, "checkpoints": summary}


def fit_quad_ols(t_vals: List[float], y_vals: List[float]) -> Dict[str, Any]:
    n = len(t_vals)
    X = [[1.0, t, t * t] for t in t_vals]
    XtX = [[sum(X[i][r] * X[i][c] for i in range(n)) for c in range(3)] for r in range(3)]
    Xty = [sum(X[i][r] * y_vals[i] for i in range(n)) for r in range(3)]
    a, b, c = XtX[0]
    d, e, f = XtX[1]
    g, h, i = XtX[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    inv = [
        [(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
        [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
        [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det],
    ]
    beta = [sum(inv[r][col] * Xty[col] for col in range(3)) for r in range(3)]
    resid = [y_vals[k] - sum(X[k][col] * beta[col] for col in range(3)) for k in range(n)]
    s2 = sum(e_k * e_k for e_k in resid) / max(1, n - 3)
    se_b = math.sqrt(max(0.0, s2 * inv[2][2]))
    b_hat = beta[2]
    return {
        "n_obs": n, "a_hat": round(beta[1], 5), "b_hat": round(b_hat, 6),
        "se_b": round(se_b, 6), "ci95_b": [round(b_hat - 1.96 * se_b, 6), round(b_hat + 1.96 * se_b, 6)],
        "statistically_positive": (b_hat - 1.96 * se_b) > 0.0,
    }


def run_layer0_benchmarks(data: Dict[str, Any]) -> Dict[str, Any]:
    """[R1-14, R2-10] Empirical null benchmarks with 2019/2023/2025 start points & L0-3 exclusion/start sensitivity."""
    panel = data["panel"]
    p2015 = panel[2015]["avg_publishers"]
    p2019 = panel[2019]["avg_publishers"]
    p2021 = panel[2021]["avg_publishers"]
    p2023 = panel[2023]["avg_publishers"]
    p2025 = panel[2025]["avg_publishers"]
    b_flat = panel[2025]["baptisms"]

    # L0-1: Pre-checkbox 2021->2023
    r_21_23 = (p2023 / p2021) ** 0.5 - 1.0
    p31_b1 = p2023 * ((1.0 + r_21_23) ** (2031 - 2023))
    p36_b1 = p2023 * ((1.0 + r_21_23) ** (2036 - 2023))

    # L0-2: Linear loss-residual 2010-2019 projected from 2019, 2023, and 2025
    xs_r, ys_r = [], []
    for y in range(2010, 2017):
        if y == 2014:
            continue
        r_rate = (panel[y]["baptisms"] - (panel[y]["avg_publishers"] - panel[y - 1]["avg_publishers"])) / panel[y - 1]["avg_publishers"]
        xs_r.append(float(y - 2010))
        ys_r.append(r_rate)
    b_17_19 = panel[2017]["baptisms"] + panel[2018]["baptisms"] + panel[2019]["baptisms"]
    r_block = ((b_17_19 - (p2019 - panel[2016]["avg_publishers"])) / 3.0) / panel[2016]["avg_publishers"]
    xs_r.append(8.0)
    ys_r.append(r_block)
    mx, my = sum(xs_r) / len(xs_r), sum(ys_r) / len(ys_r)
    sxx = sum((x - mx) ** 2 for x in xs_r)
    slope_r = sum((x - mx) * (y - my) for x, y in zip(xs_r, ys_r)) / sxx
    inter_r = my - slope_r * mx
    ss_tot = sum((y - my) ** 2 for y in ys_r)
    ss_res = sum((y - (inter_r + slope_r * x)) ** 2 for x, y in zip(xs_r, ys_r))
    r2_r = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0

    def proj_l02(start_yr: int, start_p: float) -> Dict[str, Any]:
        p = start_p
        p25 = p
        p31 = p
        for y in range(start_yr + 1, 2037):
            g_rate = max(0.005, inter_r + slope_r * (y - 2010))
            p = p * (1.0 - g_rate) + b_flat
            if y == 2025:
                p25 = p
            if y == 2031:
                p31 = p
        return {
            "start_year": start_yr, "p2025": round(p25, 0), "p2031": round(p31, 0),
            "p2031_vs_2015_pct": round((p31 / p2015 - 1.0) * 100.0, 1),
            "p2036": round(p, 0),
            "p2036_vs_2015_pct": round((p / p2015 - 1.0) * 100.0, 1),
        }

    # L0-3: Super-exponential test across start years (1979, 1996, 2000) + gross residual R_t check (0 dropped)
    def run_l03(start_y: int, use_gross_r: bool = False) -> Dict[str, Any]:
        t_v, y_v, dropped = [], [], []
        for y in range(start_y, 2020):
            if y in (2014, 2017, 2018, 2019):
                continue
            p_cur, p_prev, b_cur = panel[y]["avg_publishers"], panel[y - 1]["avg_publishers"], panel[y]["baptisms"]
            r_t = b_cur - (p_cur - p_prev)
            val = r_t if use_gross_r else (r_t - p_prev * hist_q_rate(y, 1.0, data))
            if val > 1000.0:
                t_v.append(float(y - start_y))
                y_v.append(math.log(val))
            else:
                dropped.append(y)
        res = fit_quad_ols(t_v, y_v)
        res["start_year"] = start_y
        res["dropped_years"] = dropped
        res["n_dropped"] = len(dropped)
        return res

    return {
        "pre_checkbox_2021_2023": {
            "annual_rate_pct": round(r_21_23 * 100.0, 2),
            "p2031": round(p31_b1, 0), "p2031_vs_2015_pct": round((p31_b1 / p2015 - 1.0) * 100.0, 1),
            "p2036": round(p36_b1, 0), "p2036_vs_2015_pct": round((p36_b1 / p2015 - 1.0) * 100.0, 1),
        },
        "linear_residual_2010_2019": {
            "slope_pp_per_yr": round(slope_r * 100.0, 3), "r2": round(r2_r, 3),
            "from_2019": proj_l02(2019, p2019),
            "from_2023": proj_l02(2023, p2023),
            "from_2025": proj_l02(2025, p2025),
        },
        "super_exponential": {
            "net_L_1979_2019": run_l03(1979, False),
            "net_L_1996_2019": run_l03(1996, False),
            "net_L_2000_2019": run_l03(2000, False),
            "gross_R_1979_2019": run_l03(1979, True),
        },
    }


def build_entry_weights() -> List[float]:
    """[R1-09] Baptized entry age distribution w_a over ages 10..100 (sum over a<18 > 0)."""
    w = [0.0] * 101
    for a in range(12, 70):
        w[a] = (2.6 * math.exp(-0.5 * ((a - 16.5) / 3.2) ** 2)) if a <= 22 else (0.85 * math.exp(-0.5 * ((a - 34.0) / 13.0) ** 2))
    s = sum(w)
    return [v / s for v in w]


def step_cohort_mortality(
    pop_m: List[float], pop_f: List[float],
    qx_m: List[float], qx_f: List[float],
    m_mort: float, ablate: Optional[str] = None,
) -> Tuple[List[float], List[float], float]:
    """[AX5, P0] Destination-age proportional-hazard mortality q_eff = 1 - (1 - q)^m on ages 10..100+."""
    eff_m = 0.0 if ablate == "AX5" else m_mort
    dm_tot = 0.0
    sm, sf = [0.0] * 101, [0.0] * 101
    for a in range(10, 101):
        qm_eff = 1.0 - (1.0 - qx_m[a]) ** eff_m
        qf_eff = 1.0 - (1.0 - qx_f[a]) ** eff_m
        dm, df = pop_m[a] * qm_eff, pop_f[a] * qf_eff
        sm[a], sf[a] = pop_m[a] - dm, pop_f[a] - df
        dm_tot += dm + df
    return sm, sf, dm_tot


def compute_baptism_inflow(
    year: int, pop_m_lat: List[float], pop_f_lat: List[float],
    params: Dict[str, Any], panel: Dict[int, Dict[str, Any]],
    stress_zero_floor: bool, ablate: Optional[str] = None,
) -> Tuple[float, float, float]:
    """[AX3, AX4, N5, P4] Exogenous observed B for 2015-2025; endogenous latent-stock fertility + AI decay post-2025."""
    if year <= 2025 and year in panel and panel[year]["baptisms"] is not None:
        b_obs = float(panel[year]["baptisms"])
        return b_obs, 0.65 * b_obs, 0.35 * b_obs

    nm_rep = sum(pop_m_lat[18:45])
    nf_rep = sum(pop_f_lat[18:45])
    if ablate == "AX3":
        nm_rep = 0.50 * (nm_rep + nf_rep)
        nf_rep = nm_rep

    p_bapt = params["p_bapt_teen_base"]
    if stress_zero_floor and year >= 2026 and ablate != "AX4":
        frac = min(1.0, (year - 2025) / 10.0)
        p_bapt = p_bapt + frac * (params["p_bapt_stress_terminal"] - p_bapt)

    phi_c = params["phi_couple_18_44"]
    # Calibrated to match 2025 born-in share (~65% of 23,848 = 15,501) smoothly at 2025->2026 handoff
    k_in = p_bapt * phi_c * 0.258
    k_mix = p_bapt * 0.15 * 0.0532
    b_fam = k_in * min(nm_rep, nf_rep) + k_mix * max(nf_rep - nm_rep, 0.0)

    b_conv_2025 = 0.35 * float(panel[2025]["baptisms"])
    b_hop = 0.0 if ablate == "N5" else params["b_hop_us_yr"]
    # [R3-02] Use params["ai_conv_decay_annual"] directly (no hidden 0.75 override)
    decay_mult = 1.0 if ablate == "AX4" else params["ai_conv_decay_annual"]
    b_conv = b_hop + max(0.0, b_conv_2025 - b_hop) * (decay_mult ** (year - 2025))
    return b_fam + b_conv, b_fam, b_conv


def compute_pew_retention_check(params: Dict[str, Any]) -> Dict[str, Any]:
    """[R1-08] Simulate Pew-equivalent raised-in adult self-identification share (target 34% +/- 3 pp)."""
    p_bapt = params["p_bapt_teen_base"]
    p_ret = params["p_retain_post_bapt"]
    pew_equiv = p_bapt * p_ret + (1.0 - p_bapt) * 0.03 + 0.5 * params["x_cond_reactivation_rate"]
    return {
        "p_bapt": round(p_bapt, 3), "p_retain_post_bapt": round(p_ret, 3),
        "simulated_pew_retained_pct": round(pew_equiv * 100.0, 2),
        "pew_2014_target_pct": 34.0, "within_3pp": abs(pew_equiv * 100.0 - 34.0) <= 3.0,
    }


def run_layer_a(data: Dict[str, Any], params: Dict[str, Any], layer0: Dict[str, Any]) -> List[Dict[str, Any]]:
    """[R1-14, R2-08] Open actuarial cohort-component benchmark with alternative anchor branches & r_o >= 0."""
    panel = data["panel"]
    qx_m, qx_f, w_ad = data["qx_m"], data["qx_f"], data["w_ad_2014"]
    entry_w = build_entry_weights()
    p2015 = float(panel[2015]["avg_publishers"])
    c2015 = float(panel[2015]["congregations"])
    c2025 = float(panel[2025]["congregations"])

    anchor_mem = p2015 * (float(panel[2025]["memorial_attendance"]) / float(panel[2015]["memorial_attendance"]))
    r_pre = layer0["pre_checkbox_2021_2023"]["annual_rate_pct"] / 100.0
    anchor_pre = float(panel[2023]["avg_publishers"]) * ((1.0 + r_pre) ** 2)
    # [R3-04] Exact L0-2 2019->2025 linear residual projection (no hardcoded 0.962)
    anchor_res = float(layer0["linear_residual_2010_2019"]["from_2019"]["p2025"])

    def sim_la(m_mort: float, r_o: float, stress_zero_floor: bool) -> Dict[str, Any]:
        minor_sh = params["minor_pub_share_2015"]
        pop_m, pop_f = [0.0] * 101, [0.0] * 101
        tot_ad, tot_mn = (1.0 - minor_sh) * p2015, minor_sh * p2015
        for a in range(18, 101):
            pop_f[a], pop_m[a] = 0.65 * tot_ad * w_ad[a], 0.35 * tot_ad * w_ad[a]
        for a in range(10, 18):
            pop_f[a], pop_m[a] = 0.50 * tot_mn / 8.0, 0.50 * tot_mn / 8.0
        r_youth = 1.0 - (params["p_retain_post_bapt"] ** (1.0 / 11.0))

        la_p = dict(params)
        if stress_zero_floor:
            la_p.update(ZERO_FLOOR_OVERRIDES)
        hist, b_hist = {}, {}
        for y in range(2015, 2076):
            hist[y] = sum(pop_m) + sum(pop_f)
            sm, sf, _ = step_cohort_mortality(pop_m, pop_f, qx_m, qx_f, m_mort)
            for a in range(10, 101):
                r_a = r_youth if 18 <= a <= 28 else (r_o if a >= 29 else 0.005)
                sm[a] *= (1.0 - r_a)
                sf[a] *= (1.0 - r_a)
            nm, nf = [0.0] * 101, [0.0] * 101
            for a in range(10, 99):
                nm[a + 1], nf[a + 1] = sm[a], sf[a]
            nm[100], nf[100] = sm[99] + sm[100], sf[99] + sf[100]
            b_next, _, _ = compute_baptism_inflow(y + 1, nm, nf, la_p, panel, stress_zero_floor)
            b_hist[y + 1] = b_next
            for a in range(10, 101):
                nf[a] += 0.60 * b_next * entry_w[a]
                nm[a] += 0.40 * b_next * entry_w[a]
            pop_m, pop_f = nm, nf
        return {"hist": hist, "b_hist": b_hist}

    def fit_ro(m_mort: float, target_2025: float) -> Tuple[float, bool]:
        if sim_la(m_mort, 0.0, False)["hist"][2025] <= target_2025:
            return 0.0, True
        lo, hi = 0.0, 0.08
        for _ in range(28):
            mid = 0.5 * (lo + hi)
            if sim_la(m_mort, mid, False)["hist"][2025] > target_2025:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi), False

    ro_100, b100 = fit_ro(1.00, anchor_mem)
    ro_pre, bpre = fit_ro(1.00, anchor_pre)
    ro_res, bres = fit_ro(1.00, anchor_res)
    ro_085, b085 = fit_ro(0.85, anchor_mem)
    ro_120, b120 = fit_ro(1.20, anchor_mem)
    ro_135, b135 = fit_ro(1.35, anchor_mem)

    specs = [
        ("LA-1", "1.00x NVSR 75-05 · Memorial Anchor · PosFloor (Refitted)", 1.00, ro_100, b100, False),
        ("LA-1p", "1.00x NVSR 75-05 · Pre-Checkbox Anchor · PosFloor (Refitted)", 1.00, ro_pre, bpre, False),
        ("LA-1r", "1.00x NVSR 75-05 · Residual-Trend Anchor · PosFloor (Refitted)", 1.00, ro_res, bres, False),
        ("LA-2", "1.00x NVSR 75-05 · Memorial Anchor · ZeroFloor_Stress", 1.00, ro_100, b100, True),
        ("LA-3", "0.85x Low Mort · ZeroFloor_Stress (Refitted)", 0.85, ro_085, b085, True),
        ("LA-4", "1.20x Mort · ZeroFloor_Stress (FIXED r_o)", 1.20, ro_100, False, True),
        ("LA-5", "1.20x Mort · ZeroFloor_Stress (REFITTED r_o)", 1.20, ro_120, b120, True),
        ("LA-6", "1.35x High-Ctrl · ZeroFloor_Stress (FIXED r_o)", 1.35, ro_100, False, True),
        ("LA-7", "1.35x High-Ctrl · ZeroFloor_Stress (REFITTED r_o >= 0)", 1.35, ro_135, b135, True),
    ]

    results = []
    for sid, label, mm, ro, hit0, zf in specs:
        run = sim_la(mm, ro, zf)
        h = run["hist"]
        j25, j26, j31, j36 = h[2025], h[2026], h[2031], h[2036]
        c36 = c2025 * ((j36 / j25) ** 0.684)
        m50 = next((y for y in range(2016, 2076) if h[y] <= 0.50 * p2015), ">2075")
        m75 = next((y for y in range(2016, 2076) if h[y] <= 0.25 * p2015), ">2075")
        m80 = next((y for y in range(2016, 2076) if h[y] <= 0.20 * p2015), ">2075")
        results.append({
            "id": sid, "label": label, "m_mort": mm,
            "r_o_pct": round(ro * 100.0, 3), "hit_zero_bound": hit0,
            "j2025_vs_2015_pct": round((j25 / p2015 - 1.0) * 100.0, 1),
            "j2031_vs_2015_pct": round((j31 / p2015 - 1.0) * 100.0, 1),
            "j2031_vs_2026_pct": round((j31 / j26 - 1.0) * 100.0, 1),
            "j2036_vs_2015_pct": round((j36 / p2015 - 1.0) * 100.0, 1),
            "j2036_vs_2026_pct": round((j36 / j26 - 1.0) * 100.0, 1),
            "c2036_vs_2015_pct": round((c36 / c2015 - 1.0) * 100.0, 1),
            "c2036_vs_2025_pct": round((c36 / c2025 - 1.0) * 100.0, 1),
            "b2036": round(run["b_hist"][2036], 0),
            "m50_yr": m50, "m75_yr": m75, "m80_yr": m80,
        })
    return results


# ==============================================================================
# LAYER B — CRN ENSEMBLE SIX-LEVEL ABM (STRICT CONSERVATION + LIVE AXIOM 6)
# ==============================================================================

def precompute_crn_bank(base_seed: int, m_seeds: int, n_congs: int, n_years: int) -> List[Dict[str, Any]]:
    """[R2-04] Pre-generate Common Random Numbers (CRN) per (seed, cong, year) so OAT never scrambles RNG."""
    bank = []
    for s_idx in range(m_seeds):
        rng = random.Random(base_seed + s_idx * 9973)
        size_u = [rng.uniform(0.85, 1.15) for _ in range(n_congs)]
        tau_b315 = [rng.betavariate(3.0, 1.5) for _ in range(n_congs)]
        tau_b22 = [rng.betavariate(2.0, 2.0) for _ in range(n_congs)]
        u_tranche = [[rng.random() for _ in range(n_years)] for _ in range(n_congs)]
        u_elder = [[rng.random() for _ in range(n_years)] for _ in range(n_congs)]
        u_recv = [[rng.random() for _ in range(n_years)] for _ in range(n_congs)]
        bank.append({
            "size_u": size_u, "tau_b315": tau_b315, "tau_b22": tau_b22,
            "u_tranche": u_tranche, "u_elder": u_elder, "u_recv": u_recv,
        })
    return bank


def compute_exposure_and_thresholds(
    cong: Dict[str, Any], branch_x_liv: float,
    v_cong_lag: float, v_branch_lag: float,
    params: Dict[str, Any], year: int,
    feedback_on: bool, ablate: Optional[str] = None,
) -> Tuple[float, float, bool]:
    """[AX1, AX8, P3] Five peer levels (mean-field with P60 household amp) + disjoint faded/x_out + lagged velocity."""
    if not feedback_on or ablate == "AX1":
        return 0.0, 1.0, False

    w_z = params["omega_Z_in"]
    w_h = params["omega_hyb"]
    pull_w = params["living_exjw_pull_weight"]
    lam_v = 0.0 if ablate == "AX8" else params["lambda_v_velocity"]

    n_in = cong["j_full"] + w_h * cong["j_hyb"] + w_z * cong["z"]
    # Disjoint living departed peers: faded and x_out NEVER overlap (R2-02)
    n_out_liv = pull_w * (
        (1.0 - w_h) * cong["j_hyb"]
        + (1.0 - w_z) * cong["z"]
        + cong["faded"]
        + cong["x_out"]
    )
    denom = n_in + n_out_liv
    if n_in <= 1.0:
        return 1.0, 0.0, True

    x_cong = n_out_liv / denom if denom > 0.0 else 0.0
    x_fam = min(1.0, x_cong * params["fam_exposure_amp"])
    x_grp = x_cong
    x_circ = 0.5 * (x_cong + branch_x_liv)

    base_sig = 0.40 * x_fam + 0.25 * x_grp + 0.15 * x_cong + 0.05 * x_circ + 0.15 * branch_x_liv
    vel_shock = lam_v * (0.60 * v_cong_lag + 0.40 * v_branch_lag)
    r_sig = max(0.0, min(1.0, base_sig + vel_shock))

    delta_soft = params["delta_soft_post24"] if (year >= 2024 and ablate != "AX9") else 0.0
    # [R6-03] Keep static baseline beta_S * s_avg (1.15) active under --ablate AX2;
    # AX2 ablation freezes dynamic s_avg loss, rural dilution, and merger exits in apply_congregation_dissolutions.
    beta_s = params["beta_S"]
    shift = beta_s * cong["s_avg"] - delta_soft
    return r_sig, shift, False


def compute_cong_departure(
    cong: Dict[str, Any], r_sig: float, logit_shift: float, iso_pomi: bool,
    params: Dict[str, Any], year: int, stress_zero_floor: bool,
    feedback_on: bool, ablate: Optional[str] = None,
) -> Tuple[float, float, float]:
    """[R2-02, R2-03] Live departure kernel protecting explicit never_sub stock + normalized exact removals."""
    enr_c = cong["j_full"] + cong["j_hyb"] + cong["z"]
    if enr_c <= 1e-9:
        return 0.0, 0.0, 0.0

    # Explicit never_exit sub-stock is strictly immune to ALL living exits (even at R=1.0)
    eligible = max(0.0, enr_c - cong["never_sub"])
    if eligible <= 1e-9:
        return 0.0, 0.0, 0.0

    # [R3-02] Symmetric P32 youth-retention adjustment + direct P58 stress exit (no hidden sentinel!)
    youth_ret_adj = (0.45 / max(0.10, params["p_retain_post_bapt"]) - 1.0) * 0.015
    stress_add = params["stress_youth_exit_add"] if year >= 2025 else 0.0
    trick_r = max(0.0, params["trickle_below_thresh_rate"] + youth_ret_adj + 0.15 * params["tau_spont_mass"] + stress_add)
    l_trick = eligible * trick_r

    l_casc = 0.0
    if feedback_on and ablate != "AX1":
        r_eff_thresh = sigmoid(logit(cong["tau_med"]) + logit_shift)
        eta = params["eta_cascade_hazard"]
        if iso_pomi:
            l_casc = eligible * 0.50
        elif r_sig >= r_eff_thresh:
            excess = min(1.0, (r_sig - r_eff_thresh) / max(0.05, 1.0 - r_eff_thresh))
            l_casc = eligible * eta * (0.25 + 0.75 * excess)
        elif year >= 2026 and r_sig > r_eff_thresh - 0.12:
            tail_f = (r_sig - (r_eff_thresh - 0.12)) / 0.12
            l_casc = eligible * eta * 0.15 * (tail_f ** 2)

    l_tot = min(eligible, l_trick + l_casc)
    # Exact normalized removal across (j_full, j_hyb, z) so actual_removed == l_tot (0.0 phantom leavers!)
    wf, wh, wz = 0.85 * cong["j_full"], 1.05 * cong["j_hyb"], 1.15 * cong["z"]
    wsum = wf + wh + wz
    if wsum <= 1e-12 or l_tot <= 0.0:
        return 0.0, 0.0, 0.0

    rf = min(cong["j_full"], l_tot * (wf / wsum))
    rh = min(cong["j_hyb"], l_tot * (wh / wsum))
    rz = min(cong["z"], l_tot * (wz / wsum))
    rem = l_tot - (rf + rh + rz)
    if rem > 1e-9:
        # Redistribute any clamped remainder across remaining stocks
        avail_f, avail_h, avail_z = cong["j_full"] - rf, cong["j_hyb"] - rh, cong["z"] - rz
        asum = avail_f + avail_h + avail_z
        if asum > 1e-12:
            rf += rem * (avail_f / asum)
            rh += rem * (avail_h / asum)
            rz += rem * (avail_z / asum)

    cong["j_full"] -= rf
    cong["j_hyb"] -= rh
    cong["z"] -= rz
    actual = rf + rh + rz

    # Deduct elders proportionally when congregation members leave (R2-03: live Axiom 6 elder depletion)
    cong["elders"] *= max(0.0, 1.0 - (actual / enr_c))

    # Disjoint split: P65 faded (still locally visible) + (1-P65) explicit x_out (NEVER double-counted!)
    f_split = params["faded_departure_split"]
    cong["faded"] += f_split * actual
    cong["x_out"] += (1.0 - f_split) * actual
    return actual, min(actual, l_trick), max(0.0, actual - min(actual, l_trick))


def step_belief_states(
    cong: Dict[str, Any], added_bap: float, params: Dict[str, Any], year: int, ablate: Optional[str] = None
) -> None:
    """[AX9, P3b, R2-11] Dynamic PIMI -> PIMQ -> PIMO coupled with new-entrant PIMI share (P62)."""
    if ablate == "AX9":
        return
    h_base = params["pimi_to_pimo_hazard"]
    soft_add = max(0.0, params["delta_soft_post24"] * 0.03) if year >= 2024 else 0.0
    h_tot = min(0.25, h_base + soft_add)
    enr = max(1e-6, cong["j_full"] + cong["j_hyb"] + cong["z"])
    old_enr = max(0.0, enr - added_bap)
    pimi_old = old_enr * cong["pimi_share"] * (1.0 - h_tot)
    pimi_new = added_bap * params["pimi_new_entrant_share"]
    cong["pimi_share"] = max(0.05, min(0.95, (pimi_old + pimi_new) / enr))


def step_exjw_stock(
    x_cond: float, x_deprog: float, new_leavers: float, q_exjw: float,
    params: Dict[str, Any], ablate: Optional[str] = None,
) -> Tuple[float, float, float, float]:
    """[N5, P3b] Conditioned -> Deprogrammed transitions, crisis reactivation (P34), and ex-member mortality."""
    deprog_r = 0.0 if ablate == "N5" else params["deprog_rate_annual"]
    reac_r = 0.0 if ablate == "N5" else params["x_cond_reactivation_rate"]

    d_cond, d_dep = x_cond * q_exjw, x_deprog * q_exjw
    xc_surv, xd_surv = x_cond - d_cond, x_deprog - d_dep
    reactivated = xc_surv * reac_r
    deprog_flow = (xc_surv - reactivated) * deprog_r
    return (xc_surv - reactivated - deprog_flow) + new_leavers, xd_surv + deprog_flow, reactivated, (d_cond + d_dep)


def apply_congregation_dissolutions(
    congs: List[Dict[str, Any]], params: Dict[str, Any], year: int, yr_idx: int,
    crn: Dict[str, Any], feedback_on: bool, ablate: Optional[str] = None,
) -> Tuple[Dict[str, int], float, float, bool]:
    """[AX2, AX6, P1] Discrete closures with live elder-quorum collapse, CRN draws, & strict transfer conservation."""
    causes = {"roster": 0, "wknd": 0, "elder": 0, "tranche": 0}
    if ablate == "AX6":
        return causes, 0.0, 0.0, True

    active_congs = [c for c in congs if c["active"]]
    if len(active_congs) <= 2:
        return causes, 0.0, 0.0, True

    roster_floor = params["dissolve_roster_floor"]
    wknd_floor = params["dissolve_wknd_floor"]
    elder_unresc = params["dissolve_elder_unrescued"]
    tranche_haz = params["tranche_closure_hazard"]
    incap_mult = params["elder_incap_mult"]
    admin_wave = params["admin_wave_2017_19"] if year in (2017, 2018, 2019) else (0.002 if year in (2020, 2021, 2022) else 0.0)

    # When feedback_on=False (LB-0) or AX2 ablated: zero merger-induced exits/Zoom/currency loss (R2-06)
    no_merger_fb = (not feedback_on) or (ablate == "AX2")
    delta_s = 0.0 if no_merger_fb else params["delta_S_transfer"]
    eps_dil = 0.0 if no_merger_fb else params["rural_dilution_epsilon"]

    to_dissolve = []
    for c in active_congs:
        cid = c["id"]
        enrolled = c["j_full"] + c["j_hyb"] + c["z"]
        wknd_phys = c["j_full"] + c["j_hyb"]
        # Live Axiom 6 elder incapacity: older rural elder bodies degrade faster with aging (year - 2015)
        age_fac = max(0.0, (c["age_shift"] + 0.30 * max(0, year - 2019)) / 6.5)
        elders_eff = c["elders"] * max(0.25, 1.0 - 0.065 * incap_mult * age_fac)

        risk_mult = c.get("risk_mult", 1.6 if c["tranche"] == "rural" else (1.0 if c["tranche"] == "suburban" else 0.7))
        p_tranche = min(0.5, (tranche_haz + admin_wave) * risk_mult * (1.2 if enrolled < 70.0 else 0.6))

        cause = None
        if enrolled < roster_floor:
            cause = "roster"
        elif wknd_phys < wknd_floor:
            cause = "wknd"
        elif elders_eff < 3.0 and crn["u_elder"][cid][yr_idx] < elder_unresc:
            cause = "elder"
        elif crn["u_tranche"][cid][yr_idx] < p_tranche:
            cause = "tranche"

        if cause is not None:
            to_dissolve.append((c, cause))

    surviving = [c for c in active_congs if all(c is not d[0] for d in to_dissolve)]
    if not surviving:
        return causes, 0.0, 0.0, True

    total_newly_inactive = 0.0
    total_newly_zoom = 0.0
    conservation_ok = True

    for c, cause in to_dissolve:
        c["active"] = False
        causes[cause] += 1
        cid = c["id"]
        n_origin = c["j_full"] + c["j_hyb"] + c["z"]

        if no_merger_fb:
            p_exit, p_zoom = 0.0, 0.0
        elif c["tranche"] == "rural":
            if c["merger_round"] >= 1:
                p_exit, p_zoom = params["rural_2nd_round_exit"], params["merger_zoom_rural_2nd"]
            else:
                p_exit, p_zoom = params["merger_exit_rural_1st"], params["merger_zoom_rural_1st"]
        else:
            p_exit, p_zoom = params["merger_exit_nonrural"], params["merger_zoom_nonrural"]

        # Protect never_sub during dissolution exit too
        elig_orig = max(0.0, n_origin - c["never_sub"])
        newly_inactive = min(elig_orig, n_origin * p_exit)
        eff_exit_r = newly_inactive / max(1e-9, n_origin)

        phys_rem = (c["j_full"] + c["j_hyb"]) * (1.0 - eff_exit_r)
        newly_zoom = phys_rem * p_zoom
        transferred_phys = phys_rem - newly_zoom
        transferred_z = c["z"] * (1.0 - eff_exit_r)
        n_transferred = transferred_phys + transferred_z

        if abs(n_origin - (n_transferred + newly_zoom + newly_inactive)) > 1e-6:
            conservation_ok = False

        # Language-siloed receiving pool: English (T1-T4) merges into English; Spanish (T5-T6) into Spanish; T7 into T7 or English
        lg = c.get("lang_group")
        if lg == "Spanish":
            same_lang = [s for s in surviving if s.get("lang_group") == "Spanish"]
        elif lg == "English":
            same_lang = [s for s in surviving if s.get("lang_group") == "English"]
        else:
            same_lang = [s for s in surviving if s.get("lang_group") in ("Other", "English")]
        same_t = [s for s in (same_lang or surviving) if s["tranche"] == c["tranche"]]
        pool = same_t if same_t else (same_lang if same_lang else surviving)
        recv = pool[int(crn["u_recv"][cid][yr_idx] * len(pool)) % len(pool)]
        recv_old_n = max(1.0, recv["j_full"] + recv["j_hyb"] + recv["z"])

        phys_share_full = c["j_full"] / max(1e-9, c["j_full"] + c["j_hyb"])
        recv["j_full"] += transferred_phys * phys_share_full
        recv["j_hyb"] += transferred_phys * (1.0 - phys_share_full)
        recv["z"] += transferred_z + newly_zoom
        recv["never_sub"] += c["never_sub"]
        # Transfer existing faded and x_out to receiving congregation (zero stranded peers, R2-02!)
        f_split = params["faded_departure_split"]
        recv["faded"] += c["faded"] + f_split * newly_inactive
        recv["x_out"] += c["x_out"] + (1.0 - f_split) * newly_inactive
        recv["elders"] += c["elders"] * (1.0 - eff_exit_r) * (1.0 - params["p_title_loss"])
        recv["merger_round"] += 1

        recv_new_n = max(1.0, recv["j_full"] + recv["j_hyb"] + recv["z"])
        transfer_frac = n_transferred / recv_new_n
        recv["s_avg"] *= (1.0 - delta_s * transfer_frac)
        if recv["tranche"] == "rural":
            recv["s_avg"] *= ((recv_old_n / recv_new_n) ** eps_dil)

        c["j_full"] = c["j_hyb"] = c["z"] = c["never_sub"] = c["faded"] = c["x_out"] = 0.0
        total_newly_inactive += newly_inactive
        total_newly_zoom += newly_zoom

    return causes, total_newly_inactive, total_newly_zoom, conservation_ok


def compute_observation_layer(
    j_full: float, j_hyb: float, z: float, faded: float,
    u_pub: float, u_nonpub: float, g_vis: float,
    year: int, params: Dict[str, Any], ablate: Optional[str] = None,
) -> Tuple[float, float]:
    """[AX7, N1, N2, P2] Disjoint observation layer; weights step ONLY at documented rule breaks."""
    if ablate in ("AX7", "N2"):
        phi_z, phi_f = 0.0, 0.0
    else:
        phi_z = params["phi_Z_post20_capture"] if year >= 2020 else 0.0
        phi_f = params["phi_F_post23_capture"] if year >= 2024 else 0.0
    p_rep = j_full + j_hyb + u_pub + phi_z * z + phi_f * faded

    psi_f = 0.0 if ablate == "N1" else params["psi_F_memorial_capture"]
    g_vis_eff = 0.0 if ablate == "N1" else g_vis
    covid_mult = 0.85 if year == 2020 else 1.0
    memorial = covid_mult * (1.02 * (j_full + j_hyb) + u_pub + u_nonpub + 0.90 * z + psi_f * faded + g_vis_eff)
    return p_rep, memorial


def compute_d2d_and_estimands(
    year: int, j_full: float, j_hyb: float, z: float, u_pub: float,
    p_rep: float, pimi_count: float, closed_2015_cohort: float,
    params: Dict[str, Any], ablate: Optional[str] = None,
) -> Dict[str, float]:
    """[N3, R1-04, R2-05] Smooth, registered E1 definition (no artificial 2024 cliff) + E4 10h & 8h."""
    hyb_w = params["e1_hyb_weight"]
    jf_ret = params["e1_jfull_post23_retain"] if year >= 2024 else 1.0
    if year < 2020:
        e1 = (j_full + j_hyb + u_pub) * params["e1_2015_share"]
    else:
        # Active under 2015 rules: J_full maintaining monthly reporting + hybrid share + half of u_pub
        e1 = (j_full * jf_ret + hyb_w * j_hyb + 0.50 * u_pub) * params["e1_2015_share"]

    retain = 1.0 if ablate == "N3" else (params["d2d_post23_retain"] if year >= 2024 else (0.75 if year >= 2020 else 1.0))
    d2d_10h = j_full * params["d2d_2015_base_share_10h"] * retain
    d2d_8h = j_full * params["d2d_2015_base_share_8h"] * retain

    return {
        "E1_2015_rules": e1, "E2_closed_2015": closed_2015_cohort,
        "E3_J_full": j_full, "E4_d2d_10h": d2d_10h, "E4_d2d_8h": d2d_8h,
        "E5_P_rep": p_rep, "E6_PIMI": pimi_count,
    }


def run_single_seed_lb(
    data: Dict[str, Any], params: Dict[str, Any], crn: Dict[str, Any],
    stress_zero_floor: bool, feedback_on: bool,
    ablate: Optional[str] = None, zoom_init_on: bool = True, zoom_drift_on: bool = True,
    end_year: int = 2065,
) -> Dict[str, Any]:
    """Execute one single-seed Layer B trajectory with strict population & departure conservation."""
    panel = data["panel"]
    qx_m, qx_f, w_ad = data["qx_m"], data["qx_f"], data["w_ad_2014"]
    entry_w = build_entry_weights()

    p2015_obs = float(panel[2015]["avg_publishers"])
    c2015_obs = float(panel[2015]["congregations"])
    m2015_obs = float(panel[2015]["memorial_attendance"])

    cong_scale = c2015_obs / N_SIM_CONGS
    pop_per_cong_2015 = p2015_obs / c2015_obs
    u_pub_sh_15 = params["u_pub_share_2015"]
    jf_sh_15 = params["j_full_2015_share"]
    jh_sh_15 = max(0.02, 1.0 - jf_sh_15 - u_pub_sh_15)
    never_mass = params["tau_never_exit_mass"]

    # Empirical T1-T7 tranche calibration (Dec 2026 SQLite + Pew 2023-24 EN/ES age disparity)
    # Scaled smoothly by rural_cong_share (P15) so P15 OAT sensitivity remains active.
    t_sh = data.get("tranche_shares") or {
        "T1": 1400 / 11753, "T2": 385 / 11753, "T3": 1051 / 11753,
        "T4": 4724 / 11753, "T5": 606 / 11753, "T6": 2720 / 11753, "T7": 867 / 11753,
    }
    r_scale = params["rural_cong_share"] / 0.25
    n_t1 = int(round(N_SIM_CONGS * min(0.35, t_sh["T1"] * r_scale)))
    n_t3 = int(round(N_SIM_CONGS * min(0.30, t_sh["T3"] * r_scale)))
    rem_n = max(1, N_SIM_CONGS - n_t1 - n_t3)
    non_r_sum = max(1e-6, t_sh["T2"] + t_sh["T4"] + t_sh["T5"] + t_sh["T6"] + t_sh["T7"])
    n_t2 = int(round(rem_n * (t_sh["T2"] / non_r_sum)))
    n_t4 = int(round(rem_n * (t_sh["T4"] / non_r_sum)))
    n_t5 = int(round(rem_n * (t_sh["T5"] / non_r_sum)))
    n_t6 = int(round(rem_n * (t_sh["T6"] / non_r_sum)))
    n_t7 = max(0, rem_n - n_t2 - n_t4 - n_t5 - n_t6)

    tranche_specs = [
        # (count, risk_tranche, coarse_tranche, lang_group, age_sh, size_m, eld_r, risk_mult, w_in)
        (n_t1, "T1", "rural",    "English", +7.5, 0.68, params["elder_init_ratio_rural"], 1.75, 0.45),
        (n_t3, "T3", "rural",    "English", +5.0, 0.82, params["elder_init_ratio_rural"], 1.25, 0.65),
        (n_t2, "T2", "suburban", "English", +5.5, 0.85, 0.080, 1.35, 0.70),
        (n_t4, "T4", "suburban", "English", +3.0, 1.02, 0.085, 1.00, 0.90),
        (n_t5, "T5", "suburban", "Spanish", -3.5, 0.92, 0.085, 0.80, 1.15),
        (n_t6, "T6", "urban",    "Spanish", -6.0, 1.18, 0.092, 0.55, 1.55),
        (n_t7, "T7", "urban",    "Other",   -1.5, 0.88, 0.085, 1.15, 0.95),
    ]
    tau_arr = crn["tau_b22"] if params["tau_prior_family"] == "Beta(2,2)" else crn["tau_b315"]

    congs = []
    idx = 0
    for cnt, rtr, tr, lg, age_sh, size_m, eld_r, r_mult, w_in_val in tranche_specs:
        for _ in range(cnt):
            if idx >= N_SIM_CONGS:
                break
            n0 = pop_per_cong_2015 * size_m * crn["size_u"][idx]
            congs.append({
                "id": idx, "active": True, "tranche": tr, "risk_tranche": rtr, "lang_group": lg,
                "age_shift": age_sh, "risk_mult": r_mult, "w_in": w_in_val, "merger_round": 0,
                "j_full": n0 * jf_sh_15, "j_hyb": n0 * jh_sh_15, "z": 0.0,
                "never_sub": 0.0,  # set after rescaling
                "faded": n0 * 0.08, "x_out": n0 * 0.14,  # disjoint initial faded + x_out = 0.22
                "elders": max(3.6, n0 * eld_r), "s_avg": 1.15, "tau_med": tau_arr[idx],
                "pimi_share": params["pimi_2015_share"], "prev_n": 0.0, "v_lag": 0.0,
            })
            idx += 1

    # Single reconciled active population (congs sum == coh_pop == p2015_obs * (1 - u_pub_sh_15))
    target_enr_15 = p2015_obs * (1.0 - u_pub_sh_15)
    raw_act = sum(c["j_full"] + c["j_hyb"] for c in congs) * cong_scale
    scale_fix = target_enr_15 / raw_act
    for c in congs:
        c["j_full"] *= scale_fix
        c["j_hyb"] *= scale_fix
        c["faded"] *= scale_fix
        c["x_out"] *= scale_fix
        c["prev_n"] = c["j_full"] + c["j_hyb"]
        c["never_sub"] = c["prev_n"] * never_mass

    minor_sh = params["minor_pub_share_2015"]
    pop_m, pop_f = [0.0] * 101, [0.0] * 101
    tot_ad, tot_mn = (1.0 - minor_sh) * target_enr_15, minor_sh * target_enr_15
    for a in range(18, 101):
        pop_f[a], pop_m[a] = 0.65 * tot_ad * w_ad[a], 0.35 * tot_ad * w_ad[a]
    for a in range(10, 18):
        pop_f[a], pop_m[a] = 0.50 * tot_mn / 8.0, 0.50 * tot_mn / 8.0

    # Closed 2015 cohort (E2)
    c15_m, c15_f = list(pop_m), list(pop_f)

    u_pub = p2015_obs * u_pub_sh_15
    u_nonpub = params["u_nonpub_2015"]
    faded_init_tot = sum(c["faded"] for c in congs) * cong_scale
    g_vis = max(50_000.0, m2015_obs - (1.02 * target_enr_15 + u_pub + u_nonpub + params["psi_F_memorial_capture"] * faded_init_tot))
    x_init = params["x_living_2015_init"]
    x_cond = 0.60 * x_init
    x_deprog = 0.40 * x_init

    v_branch_lag = 0.0
    prev_p_active = target_enr_15
    all_conservation_ok = True
    closure_ok = True
    phantom_leavers_sum = 0.0
    max_dual_drift = 0.0
    diss_causes_tot = {"roster": 0, "wknd": 0, "elder": 0, "tranche": 0}
    yearly: Dict[int, Dict[str, Any]] = {}

    for y in range(2015, end_year + 1):
        yr_idx = y - 2015
        j_full_tot = sum(c["j_full"] for c in congs if c["active"]) * cong_scale
        j_hyb_tot = sum(c["j_hyb"] for c in congs if c["active"]) * cong_scale
        z_tot = sum(c["z"] for c in congs if c["active"]) * cong_scale
        faded_tot = sum(c["faded"] for c in congs if c["active"]) * cong_scale
        x_out_tot = sum(c["x_out"] for c in congs if c["active"]) * cong_scale
        c_act = sum(1 for c in congs if c["active"]) * cong_scale
        c_rural = sum(1 for c in congs if c["active"] and c["tranche"] == "rural") * cong_scale
        c_tranches = {
            f"C_{tk}": sum(1 for c in congs if c["active"] and c.get("risk_tranche") == tk) * cong_scale
            for tk in ("T1", "T2", "T3", "T4", "T5", "T6", "T7")
        }
        c_tranches["C_EN"] = sum(1 for c in congs if c["active"] and c.get("lang_group") == "English") * cong_scale
        c_tranches["C_ES"] = sum(1 for c in congs if c["active"] and c.get("lang_group") == "Spanish") * cong_scale
        pimi_tot = sum((c["j_full"] + c["j_hyb"] + c["z"]) * c["pimi_share"] for c in congs if c["active"]) * cong_scale

        p_rep, memorial = compute_observation_layer(
            j_full_tot, j_hyb_tot, z_tot, faded_tot, u_pub, u_nonpub, g_vis, y, params, ablate=ablate
        )
        closed_2015 = sum(c15_m) + sum(c15_f)
        ests = compute_d2d_and_estimands(
            y, j_full_tot, j_hyb_tot, z_tot, u_pub, p_rep, pimi_tot, closed_2015, params, ablate=ablate
        )
        b_cur, b_fam, b_conv = compute_baptism_inflow(y, pop_m, pop_f, params, panel, stress_zero_floor, ablate=ablate)

        yearly[y] = {
            "year": y, "J_full": j_full_tot, "J_hyb": j_hyb_tot, "Z": z_tot,
            "Faded": faded_tot, "P_rep": p_rep, "M": memorial, "C": c_act,
            "C_rural": c_rural, **c_tranches, "B": b_cur, "B_fam": b_fam, "B_conv": b_conv,
            "estimands": ests,
        }
        if y == end_year:
            break

        # 1. Exact NVSR 75-05 cohort mortality
        enr_before = j_full_tot + j_hyb_tot + z_tot
        coh_before = sum(pop_m) + sum(pop_f)
        max_dual_drift = max(max_dual_drift, abs(enr_before - coh_before))

        sm, sf, d_coh = step_cohort_mortality(pop_m, pop_f, qx_m, qx_f, params["m_mort_eff"], ablate=ablate)
        q_branch = d_coh / max(1.0, coh_before)
        q_exjw = params["exjw_mort_ratio"] * q_branch

        # [R3-04] Strictly disjoint branch living-absence ratio (x_cond + x_deprog already tracks all departed ex-JWs)
        branch_x_liv = (x_cond + x_deprog) / max(1.0, enr_before + x_cond + x_deprog)

        # 2. Per-congregation mortality, Zoom shift, departures, & ex-member mortality on faded/x_out
        d_cong_tot = 0.0
        l_actual_tot = 0.0
        z_target = params["zoom_wknd_share_2025"]
        jh_target = max(0.0, params["zoom_midwk_share_2025"] - z_target)
        reac_r = 0.0 if ablate == "N5" else params["x_cond_reactivation_rate"]

        for c in congs:
            if not c["active"]:
                continue
            n_c_start = c["j_full"] + c["j_hyb"] + c["z"]
            if n_c_start <= 0.0:
                continue

            q_c = min(0.12, q_branch * (1.0 + 0.035 * c["age_shift"]))
            dc_f, dc_h, dc_z = c["j_full"] * q_c, c["j_hyb"] * q_c, c["z"] * q_c
            c["j_full"] -= dc_f
            c["j_hyb"] -= dc_h
            c["z"] -= dc_z
            c["never_sub"] *= (1.0 - q_c)
            c["elders"] *= (1.0 - q_c * 1.2)
            d_c = dc_f + dc_h + dc_z
            d_cong_tot += d_c * cong_scale

            # Biological mortality & reactivation on local faded & x_out (no immortal stocks! R2-02)
            c["faded"] *= (1.0 - q_exjw) * (1.0 - 0.25 * reac_r)
            c["x_out"] *= (1.0 - q_exjw) * (1.0 - 0.25 * reac_r)

            # Zoom / hybrid behavioral shift (separated init vs post-2025 drift for R2-14 waterfall!)
            if ablate != "N3":
                enr_c = max(1e-6, c["j_full"] + c["j_hyb"] + c["z"])
                if 2019 <= y <= 2024 and zoom_init_on:
                    tgt_z, tgt_jh = enr_c * z_target, enr_c * jh_target
                    dz = max(0.0, (tgt_z - c["z"]) * 0.30)
                    djh = max(0.0, (tgt_jh - c["j_hyb"]) * 0.30)
                    take_f = min(c["j_full"] * 0.5, dz + djh)
                    c["j_full"] -= take_f
                    if dz + djh > 0.0:
                        c["z"] += take_f * (dz / (dz + djh))
                        c["j_hyb"] += take_f * (djh / (dz + djh))
                elif y >= 2025 and zoom_drift_on:
                    drift_z = params["zoom_drift_post25"] * (1.4 if c["tranche"] == "rural" else 1.0)
                    move_zh = c["j_full"] * drift_z
                    c["j_full"] -= move_zh
                    hyb_split = params["zoom_drift_hyb_split"]
                    c["j_hyb"] += hyb_split * move_zh
                    c["z"] += (1.0 - hyb_split) * move_zh

            r_sig, logit_shift, iso_pomi = compute_exposure_and_thresholds(
                c, branch_x_liv, c["v_lag"], v_branch_lag, params, y, feedback_on, ablate=ablate
            )
            enr_pre_l = c["j_full"] + c["j_hyb"] + c["z"]
            l_act_c, _lt, _lc = compute_cong_departure(
                c, r_sig, logit_shift, iso_pomi, params, y, stress_zero_floor, feedback_on, ablate=ablate
            )
            enr_post_l = c["j_full"] + c["j_hyb"] + c["z"]
            phantom_leavers_sum += abs((enr_pre_l - enr_post_l) - l_act_c) * cong_scale
            l_actual_tot += l_act_c * cong_scale

            b_c = b_cur / max(1.0, c_act)
            num_v = l_act_c + (d_c if params["velocity_includes_deaths"] else 0.0) - b_c
            c["v_lag"] = max(0.0, num_v / max(1.0, c["prev_n"]))
            c["prev_n"] = enr_post_l

        # 3. Discrete congregation dissolutions (CRN draws + exact conservation)
        causes_y, diss_exit, _diss_z, c_ok = apply_congregation_dissolutions(
            congs, params, y, yr_idx, crn, feedback_on, ablate=ablate
        )
        for ck, cv in causes_y.items():
            diss_causes_tot[ck] += cv
        if not c_ok:
            all_conservation_ok = False
        l_actual_tot += diss_exit * cong_scale

        # 4. Ex-JW stock update (N5) & crisis reactivation
        x_cond, x_deprog, reactivated, _d_x = step_exjw_stock(
            x_cond, x_deprog, l_actual_tot, q_exjw, params, ablate=ablate
        )

        # 5. Baptisms & reactivations enter surviving congregations & reconciled age cohort
        b_next, _, _ = compute_baptism_inflow(y + 1, sm, sf, params, panel, stress_zero_floor, ablate=ablate)
        inflow_tot = b_next + reactivated
        surv_congs = [c for c in congs if c["active"]]
        if surv_congs:
            w_in = [c.get("w_in", 1.25 if c["tranche"] == "urban" else (1.0 if c["tranche"] == "suburban" else 0.55)) for c in surv_congs]
            sw = sum(w_in)
            for c, wi in zip(surv_congs, w_in):
                add_c = (inflow_tot / cong_scale) * (wi / sw)
                c["j_full"] += 0.80 * add_c
                c["j_hyb"] += 0.20 * add_c
                c["never_sub"] += never_mass * add_c
                c["elders"] += 0.03 * add_c
                step_belief_states(c, add_c, params, y, ablate=ablate)

        # Reconcile age-sex cohort EXACTLY to congregation active headcount (R2-02: <1.0 drift!)
        enr_after = sum(c["j_full"] + c["j_hyb"] + c["z"] for c in congs if c["active"]) * cong_scale
        if abs(enr_after - (enr_before - d_cong_tot - l_actual_tot + inflow_tot)) > 1.0:
            closure_ok = False

        # Advance age-sex cohort with exact scenario living exit rate & exact enr_after scale
        surv_coh = max(1.0, sum(sm) + sum(sf))
        eff_exit_rate = min(0.35, l_actual_tot / max(1.0, enr_before - d_cong_tot))
        nm, nf = [0.0] * 101, [0.0] * 101
        for a in range(10, 99):
            nm[a + 1] = sm[a] * (1.0 - eff_exit_rate)
            nf[a + 1] = sf[a] * (1.0 - eff_exit_rate)
        nm[100] = (sm[99] + sm[100]) * (1.0 - eff_exit_rate)
        nf[100] = (sf[99] + sf[100]) * (1.0 - eff_exit_rate)
        for a in range(10, 101):
            nf[a] += 0.60 * inflow_tot * entry_w[a]
            nm[a] += 0.40 * inflow_tot * entry_w[a]
        # Exact reconciliation to congregation total (eliminates dual-population drift)
        coh_tmp = max(1.0, sum(nm) + sum(nf))
        rec_sc = enr_after / coh_tmp
        pop_m = [v * rec_sc for v in nm]
        pop_f = [v * rec_sc for v in nf]

        # Closed 2015 cohort (E2) applies BOTH scenario mortality AND scenario effective living exit rate (R2-06!)
        c15_sm, c15_sf, _ = step_cohort_mortality(c15_m, c15_f, qx_m, qx_f, params["m_mort_eff"], ablate=ablate)
        c15_m, c15_f = [0.0] * 101, [0.0] * 101
        for a in range(10, 99):
            c15_m[a + 1] = c15_sm[a] * (1.0 - eff_exit_rate)
            c15_f[a + 1] = c15_sf[a] * (1.0 - eff_exit_rate)
        c15_m[100] = (c15_sm[99] + c15_sm[100]) * (1.0 - eff_exit_rate)
        c15_f[100] = (c15_sf[99] + c15_sf[100]) * (1.0 - eff_exit_rate)

        # [R2-11] Physically consistent unbaptized publisher stock-flow: I_UB = B / (1 - P21), quits = P21 * I_UB
        # Higher P21 raises pre-baptism churn without inflating active u_pub / P_rep!
        p_quit = params["unbapt_pub_quit_ratio"]
        i_ub = b_next / max(0.20, 1.0 - p_quit)
        u_quits = i_ub * p_quit
        u_pub = max(10_000.0, u_pub * (1.0 - q_branch - eff_exit_rate * 0.5) + (i_ub - b_next - u_quits) + 0.015 * b_next * (1.0 - p_quit))
        m_drift = params["memorial_nonpub_drift"]
        u_nonpub = max(50_000.0, u_nonpub * m_drift)
        g_vis = max(200_000.0, g_vis * m_drift)

        num_vb = l_actual_tot + (d_cong_tot if params["velocity_includes_deaths"] else 0.0) - b_next
        v_branch_lag = max(0.0, num_vb / max(1.0, prev_p_active))
        prev_p_active = max(1.0, enr_after)

    return {
        "yearly": yearly, "conservation_ok": all_conservation_ok, "closure_ok": closure_ok,
        "phantom_leavers": phantom_leavers_sum, "max_dual_drift": max_dual_drift,
        "dissolution_causes": diss_causes_tot,
    }


def run_layer_b_ensemble(
    data: Dict[str, Any], base_params: Dict[str, Any], crn_bank: List[Dict[str, Any]],
    overrides: Optional[Dict[str, Any]] = None, stress_zero_floor: bool = False,
    feedback_on: bool = True, ablate: Optional[str] = None,
    zoom_init_on: bool = True, zoom_drift_on: bool = True, end_year: int = 2065,
) -> Dict[str, Any]:
    """[R2-04] Deterministic M-seed CRN ensemble with mean +/- SD reporting and ensemble-mean backcast gate."""
    params = dict(base_params)
    if stress_zero_floor:
        params.update(ZERO_FLOOR_OVERRIDES)
    if overrides:
        params.update(overrides)

    panel = data["panel"]
    runs = [
        run_single_seed_lb(
            data, params, crn, stress_zero_floor=stress_zero_floor, feedback_on=feedback_on,
            ablate=ablate, zoom_init_on=zoom_init_on, zoom_drift_on=zoom_drift_on, end_year=end_year
        )
        for crn in crn_bank
    ]

    # Average yearly trajectories across M seeds
    m_len = len(runs)
    avg_y: Dict[int, Dict[str, Any]] = {}
    for yr in range(2015, end_year + 1):
        rec: Dict[str, Any] = {"year": yr}
        for k in ("J_full", "J_hyb", "Z", "Faded", "P_rep", "M", "C", "C_rural",
                  "C_T1", "C_T2", "C_T3", "C_T4", "C_T5", "C_T6", "C_T7", "C_EN", "C_ES",
                  "B", "B_fam", "B_conv"):
            rec[k] = sum(r["yearly"][yr][k] for r in runs) / m_len
        rec["estimands"] = {
            ek: sum(r["yearly"][yr]["estimands"][ek] for r in runs) / m_len
            for ek in runs[0]["yearly"][yr]["estimands"]
        }
        avg_y[yr] = rec

    # Ensemble SD on key 2036 metrics
    def sd_pct(fn) -> float:
        vals = [fn(r) for r in runs]
        return round(statistics.stdev(vals), 2) if len(vals) > 1 else 0.0

    y15, y25, y26, y31, y36 = avg_y[2015], avg_y[2025], avg_y[2026], avg_y[2031], avg_y[2036]
    obs_p = (panel[2025]["avg_publishers"] / panel[2015]["avg_publishers"] - 1.0) * 100.0
    obs_m = (panel[2025]["memorial_attendance"] / panel[2015]["memorial_attendance"] - 1.0) * 100.0
    obs_c = (panel[2025]["congregations"] / panel[2015]["congregations"] - 1.0) * 100.0

    sim_p = (y25["P_rep"] / y15["P_rep"] - 1.0) * 100.0
    sim_m = (y25["M"] / y15["M"] - 1.0) * 100.0
    sim_c = (y25["C"] / y15["C"] - 1.0) * 100.0
    b_handoff_pct = round((y26["B"] / y25["B"] - 1.0) * 100.0, 2)

    backcast = {
        "P_rep": {"obs_pct": round(obs_p, 2), "sim_pct": round(sim_p, 2), "resid_pp": round(sim_p - obs_p, 2)},
        "M": {"obs_pct": round(obs_m, 2), "sim_pct": round(sim_m, 2), "resid_pp": round(sim_m - obs_m, 2)},
        "C": {"obs_pct": round(obs_c, 2), "sim_pct": round(sim_c, 2), "resid_pp": round(sim_c - obs_c, 2)},
        "B_exogenous_2015_2025": True,
        "B_2025_to_2026_handoff_pct": b_handoff_pct,
    }
    backcast["passes_gate"] = all(abs(backcast[k]["resid_pp"]) <= BACKCAST_TOL_PP for k in ("P_rep", "M", "C"))

    est_summary = {}
    for ek in y15["estimands"]:
        v15 = max(1e-6, y15["estimands"][ek])
        v25, v31, v36 = y25["estimands"][ek], y31["estimands"][ek], y36["estimands"][ek]
        m50 = next((yr for yr in range(2016, end_year + 1) if avg_y[yr]["estimands"][ek] <= 0.50 * v15), f">{end_year}")
        m75 = next((yr for yr in range(2016, end_year + 1) if avg_y[yr]["estimands"][ek] <= 0.25 * v15), f">{end_year}")
        m80 = next((yr for yr in range(2016, end_year + 1) if avg_y[yr]["estimands"][ek] <= 0.20 * v15), f">{end_year}")
        est_summary[ek] = {
            "2015": round(v15, 0), "2036_abs": round(v36, 0),
            "2025_vs_15_pct": round((v25 / v15 - 1.0) * 100.0, 1),
            "2031_vs_15_pct": round((v31 / v15 - 1.0) * 100.0, 1),
            "2036_vs_15_pct": round((v36 / v15 - 1.0) * 100.0, 1),
            "2036_sd_pp": sd_pct(lambda r, k=ek: (r["yearly"][2036]["estimands"][k] / max(1e-6, r["yearly"][2015]["estimands"][k]) - 1.0) * 100.0),
            "m50": m50, "m75": m75, "m80": m80,
        }

    avg_causes = {k: round(sum(r["dissolution_causes"][k] for r in runs) / m_len, 1) for k in ("roster", "wknd", "elder", "tranche")}
    c_vs_15_36 = round((y36["C"] / y15["C"] - 1.0) * 100.0, 1)
    return {
        "ensemble_m": m_len,
        "backcast_2015_2025": backcast,
        "conservation_ok": all(r["conservation_ok"] for r in runs),
        "closure_ok": all(r["closure_ok"] for r in runs),
        "max_phantom_leavers": round(max(r["phantom_leavers"] for r in runs), 6),
        "max_dual_drift": round(max(r["max_dual_drift"] for r in runs), 6),
        "dissolution_causes_mean": avg_causes,
        "estimands": est_summary,
        "C_2031_vs_15_pct": round((y31["C"] / y15["C"] - 1.0) * 100.0, 1),
        "C_2036_vs_15_pct": c_vs_15_36,
        "C_2036_sd_pp": sd_pct(lambda r: (r["yearly"][2036]["C"] / r["yearly"][2015]["C"] - 1.0) * 100.0),
        "C_rural_2036_vs_15_pct": round((y36["C_rural"] / max(1.0, y15["C_rural"]) - 1.0) * 100.0, 1),
        "tranche_2036": {
            tk: {
                "vs_2015_pct": round((y36[f"C_{tk}"] / max(1.0, y15[f"C_{tk}"]) - 1.0) * 100.0, 1),
                "vs_2025_pct": round((y36[f"C_{tk}"] / max(1.0, y25[f"C_{tk}"]) - 1.0) * 100.0, 1),
            }
            for tk in ("T1", "T2", "T3", "T4", "T5", "T6", "T7", "EN", "ES")
        },
        "C_milestones": {
            "m50": next((yr for yr in range(2016, end_year + 1) if avg_y[yr]["C"] <= 0.50 * y15["C"]), f">{end_year}"),
            "m75": next((yr for yr in range(2016, end_year + 1) if avg_y[yr]["C"] <= 0.25 * y15["C"]), f">{end_year}"),
            "m80": next((yr for yr in range(2016, end_year + 1) if avg_y[yr]["C"] <= 0.20 * y15["C"]), f">{end_year}"),
        },
        "M_2036_vs_15_pct": round((y36["M"] / y15["M"] - 1.0) * 100.0, 1),
    }


def run_unit_tests(data: Dict[str, Any], base_params: Dict[str, Any]) -> Dict[str, Any]:
    """[R2-03] Live departure-function unit test for never_exit over 10 years at R=1.0, m_mort=0.0."""
    test_cong = {
        "j_full": 800.0, "j_hyb": 150.0, "z": 50.0,
        "never_sub": 1000.0 * base_params["tau_never_exit_mass"],
        "faded": 0.0, "x_out": 0.0, "elders": 80.0, "s_avg": 0.0, "tau_med": 0.1,
    }
    expected = test_cong["never_sub"]
    n_test_yrs = 60
    for yr in range(2026, 2026 + n_test_yrs):
        compute_cong_departure(test_cong, 1.0, 0.0, False, base_params, yr, True, True)
    actual_rem = test_cong["j_full"] + test_cong["j_hyb"] + test_cong["z"]
    never_ok = abs(actual_rem - expected) < 1e-3

    ew = build_entry_weights()
    minor_w_sum = sum(ew[10:18])
    return {
        "never_exit_live_test": {
            "years_at_R_eq_1": n_test_yrs, "expected_remaining": round(expected, 2),
            "actual_remaining": round(actual_rem, 2), "passed": never_ok,
        },
        "minor_entry_weights_sum": round(minor_w_sum, 4),
        "minor_entry_gt_zero": minor_w_sum > 0.0,
        "pew_retention_check": compute_pew_retention_check(base_params),
    }


def run_waterfall_decomposition(
    data: Dict[str, Any], base_params: Dict[str, Any], crn_bank: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """[R2-14] Exact 6-step strictly nested waterfall separating 2015-2025 Zoom init from post-2025 Zoom drift."""
    r0 = run_layer_b_ensemble(data, base_params, crn_bank, overrides={"m_mort_eff": 0.0}, stress_zero_floor=False, feedback_on=False, zoom_init_on=False, zoom_drift_on=False, end_year=2036)
    r1 = run_layer_b_ensemble(data, base_params, crn_bank, stress_zero_floor=False, feedback_on=False, zoom_init_on=False, zoom_drift_on=False, end_year=2036)
    r2 = run_layer_b_ensemble(data, base_params, crn_bank, stress_zero_floor=False, feedback_on=False, zoom_init_on=True, zoom_drift_on=False, end_year=2036)
    r3 = run_layer_b_ensemble(data, base_params, crn_bank, stress_zero_floor=False, feedback_on=False, zoom_init_on=True, zoom_drift_on=True, end_year=2036)
    r4 = run_layer_b_ensemble(data, base_params, crn_bank, stress_zero_floor=True, feedback_on=False, zoom_init_on=True, zoom_drift_on=True, end_year=2036)
    r5 = run_layer_b_ensemble(data, base_params, crn_bank, stress_zero_floor=True, feedback_on=True, zoom_init_on=True, zoom_drift_on=True, end_year=2036)

    out = {}
    for ek in ("E1_2015_rules", "E3_J_full", "E5_P_rep", "E6_PIMI"):
        s = [r["estimands"][ek]["2036_vs_15_pct"] for r in (r0, r1, r2, r3, r4, r5)]
        d = [s[0], s[1] - s[0], s[2] - s[1], s[3] - s[2], s[4] - s[3], s[5] - s[4]]
        out[ek] = {
            "1_net_bap_minus_trickle_zero_mort_pp": round(d[0], 2),
            "2_demography_mortality_pp": round(d[1], 2),
            "3_zoom_init_2020_2025_pp": round(d[2], 2),
            "4_zoom_drift_post25_pp": round(d[3], 2),
            "5_recruitment_ai_stress_pp": round(d[4], 2),
            "6_threshold_merger_feedback_pp": round(d[5], 2),
            "total_2036_vs_2015_pct": round(s[5], 2),
            "sum_check_pp": round(sum(d), 2),
        }
    return out


def _oat_worker(args: Tuple[Any, ...]) -> Dict[str, Any]:
    """Top-level picklable worker for parallel CRN OAT sweep (bit-identical to serial)."""
    p, data, base_params, sweep_crn, dom_crn, ins_th, dom_th = args
    name, lo, hi = p["name"], p["low"], p["high"]

    def get_swings(zf_flag: bool) -> Dict[str, float]:
        r_lo = run_layer_b_ensemble(data, base_params, sweep_crn, overrides={name: lo}, stress_zero_floor=zf_flag, feedback_on=True, end_year=2036)
        r_hi = run_layer_b_ensemble(data, base_params, sweep_crn, overrides={name: hi}, stress_zero_floor=zf_flag, feedback_on=True, end_year=2036)
        return {
            "E1": round(abs(r_hi["estimands"]["E1_2015_rules"]["2036_vs_15_pct"] - r_lo["estimands"]["E1_2015_rules"]["2036_vs_15_pct"]), 2),
            "J_full": round(abs(r_hi["estimands"]["E3_J_full"]["2036_vs_15_pct"] - r_lo["estimands"]["E3_J_full"]["2036_vs_15_pct"]), 2),
            "J_d2d": round(abs(r_hi["estimands"]["E4_d2d_10h"]["2036_vs_15_pct"] - r_lo["estimands"]["E4_d2d_10h"]["2036_vs_15_pct"]), 2),
            "P_rep": round(abs(r_hi["estimands"]["E5_P_rep"]["2036_vs_15_pct"] - r_lo["estimands"]["E5_P_rep"]["2036_vs_15_pct"]), 2),
            "PIMI": round(abs(r_hi["estimands"]["E6_PIMI"]["2036_vs_15_pct"] - r_lo["estimands"]["E6_PIMI"]["2036_vs_15_pct"]), 2),
            "C": round(abs(r_hi["C_2036_vs_15_pct"] - r_lo["C_2036_vs_15_pct"]), 2),
            "M": round(abs(r_hi["M_2036_vs_15_pct"] - r_lo["M_2036_vs_15_pct"]), 2),
        }

    sw_pos = get_swings(False)
    sw_zf = get_swings(True)
    sw_max = {k: max(sw_pos[k], sw_zf[k]) for k in sw_pos}
    max_sw = max(sw_max.values())
    driver_metric = max(sw_max, key=lambda k: sw_max[k])
    dom_entry = None
    if max_sw > dom_th:
        cls = "DOMINANT"
        handling = "Explicit scenario branch in 2.math.md Table 3E"
        b_lo = run_layer_b_ensemble(data, base_params, dom_crn, overrides={name: lo}, stress_zero_floor=True, feedback_on=True, end_year=2036)
        b_hi = run_layer_b_ensemble(data, base_params, dom_crn, overrides={name: hi}, stress_zero_floor=True, feedback_on=True, end_year=2036)
        dom_entry = {
            "id": p["id"], "name": name, "driver": driver_metric, "max_swing_pp": max_sw,
            "low": lo, "base": p["base"], "high": hi,
            "low_gate": b_lo["backcast_2015_2025"]["passes_gate"],
            "high_gate": b_hi["backcast_2015_2025"]["passes_gate"],
            "low_2036": {"E1": b_lo["estimands"]["E1_2015_rules"]["2036_vs_15_pct"], "J_full": b_lo["estimands"]["E3_J_full"]["2036_vs_15_pct"], "J_d2d": b_lo["estimands"]["E4_d2d_10h"]["2036_vs_15_pct"], "P_rep": b_lo["estimands"]["E5_P_rep"]["2036_vs_15_pct"], "PIMI": b_lo["estimands"]["E6_PIMI"]["2036_vs_15_pct"], "C": b_lo["C_2036_vs_15_pct"], "M": b_lo["M_2036_vs_15_pct"]},
            "high_2036": {"E1": b_hi["estimands"]["E1_2015_rules"]["2036_vs_15_pct"], "J_full": b_hi["estimands"]["E3_J_full"]["2036_vs_15_pct"], "J_d2d": b_hi["estimands"]["E4_d2d_10h"]["2036_vs_15_pct"], "P_rep": b_hi["estimands"]["E5_P_rep"]["2036_vs_15_pct"], "PIMI": b_hi["estimands"]["E6_PIMI"]["2036_vs_15_pct"], "C": b_hi["C_2036_vs_15_pct"], "M": b_hi["M_2036_vs_15_pct"]},
        }
    elif max_sw >= ins_th:
        cls = "MODERATE"
        handling = "Retained in sensitivity envelope"
    else:
        cls = "INSENSITIVE"
        handling = "Safe placeholder (<2.0 pp max swing)"
    return {"id": p["id"], "name": name, "axiom_ref": p["axiom_ref"], "base": p["base"], "low": lo, "high": hi, "sw": sw_max, "max_sw": max_sw, "driver": driver_metric, "class": cls, "handling": handling, "dom_entry": dom_entry}


def run_sensitivity_sweep(
    data: Dict[str, Any], raw_reg: Dict[str, Any], base_params: Dict[str, Any], crn_bank: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """[R2-01, R4-01] Parallel CRN OAT sweep across all 63 params x 6 estimands (bit-identical to serial)."""
    ins_th = raw_reg["insensitive_threshold_pp"]
    dom_th = raw_reg["dominant_threshold_pp"]
    sweep_crn = crn_bank[:8]
    dom_crn = crn_bank[:20]

    tasks = [(p, data, base_params, sweep_crn, dom_crn, ins_th, dom_th) for p in raw_reg["parameters"]]
    with concurrent.futures.ProcessPoolExecutor() as ex:
        results_list = list(ex.map(_oat_worker, tasks))

    ledger_rows = []
    dominant_branches = []
    for p, res in zip(raw_reg["parameters"], results_list):
        p["tested"] = True
        p["max_swing_pp"] = res["max_sw"]
        p["driver_metric"] = res["driver"]
        p["swings_max_pp"] = res["sw"]
        p["sensitivity_class"] = res["class"]
        if res["dom_entry"] is not None:
            dominant_branches.append(res["dom_entry"])
        ledger_rows.append(res)

    REG_PATH.write_text(json.dumps(raw_reg, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# UNOBSERVED Parameter & Sensitivity Sweep Ledger (v6.8, Round 6 Fixes — Programmatically Generated)",
        "",
        "*Generated by `scripts/run_model.py` via Common Random Numbers (CRN) OAT `[Low, Base, High]` sweeps across **all seven reported metrics (`E1`, `E3 J_full`, `E4 J_d2d`, `E5 P_rep`, `E6 PIMI`, `C`, `M`)** under **both `PosFloor` and `ZeroFloor_Stress`** (max reported per cell). Note: `P26` (`e1_2015_share`) is algebraically scale-invariant in relative `E1` `%` change (affects only absolute `E1` headcount). Classification thresholds (Agent 1 Rule 4):*",
        "- **`INSENSITIVE`:** max swing `< 2.0 pp` across all reported estimands",
        "- **`MODERATE`:** max swing `2.0–10.0 pp`",
        "- **`DOMINANT`:** max swing `> 10.0 pp` (**every `DOMINANT` parameter has an explicit scenario branch in `2.math.md` Table 3E**)",
        "",
        "| ID | Parameter | Axiom | Base | `[Low, High]` | `E1` | `J_full` | `J_d2d` | `P_rep` | `PIMI` | `C` | `M` | Max (`Driver`) | Class | Handling |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for r in ledger_rows:
        s = r["sw"]
        lines.append(
            f"| `{r['id']}` | `{r['name']}` | `{r['axiom_ref']}` | `{r['base']}` | `[{r['low']}, {r['high']}]` | "
            f"`{s['E1']:.1f}` | `{s['J_full']:.1f}` | `{s['J_d2d']:.1f}` | `{s['P_rep']:.1f}` | `{s['PIMI']:.1f}` | `{s['C']:.1f}` | `{s['M']:.1f}` | "
            f"**`{r['max_sw']:.1f}`** (`{r['driver']}`) | **`{r['class']}`** | {r['handling']} |"
        )
    LEDGER_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ledger_rows, dominant_branches


def main() -> None:
    parser = argparse.ArgumentParser(description="U.S. JW Demographic & Network Contraction Model (v6.7-R3)")
    parser.add_argument("--ablate", type=str, default=None, help="Ablate a single Axiom/Note (AX1..AX9, N1..N5)")
    parser.add_argument("--seed-offset", type=int, default=0, help="Offset SEED for independent seed-block verification")
    parser.add_argument("--skip-sweep", action="store_true", help="Skip 63-parameter OAT sweep for fast test")
    args = parser.parse_args()

    raw_reg, base_params = load_registry()
    data = load_panel_data(ablate=args.ablate)
    crn_bank = precompute_crn_bank(SEED + args.seed_offset, ENSEMBLE_M, N_SIM_CONGS, 55)

    if args.ablate:
        res_base = run_layer_b_ensemble(data, base_params, crn_bank, stress_zero_floor=True, feedback_on=True, ablate=None, end_year=2036)
        res_abl = run_layer_b_ensemble(data, base_params, crn_bank, stress_zero_floor=True, feedback_on=True, ablate=args.ablate, end_year=2036)
        print(json.dumps({
            "ablation": args.ablate,
            "base_2036": {"E1": res_base["estimands"]["E1_2015_rules"]["2036_vs_15_pct"], "J_full": res_base["estimands"]["E3_J_full"]["2036_vs_15_pct"], "P_rep": res_base["estimands"]["E5_P_rep"]["2036_vs_15_pct"], "M": res_base["M_2036_vs_15_pct"], "C": res_base["C_2036_vs_15_pct"], "PIMI": res_base["estimands"]["E6_PIMI"]["2036_vs_15_pct"]},
            "ablated_2036": {"E1": res_abl["estimands"]["E1_2015_rules"]["2036_vs_15_pct"], "J_full": res_abl["estimands"]["E3_J_full"]["2036_vs_15_pct"], "P_rep": res_abl["estimands"]["E5_P_rep"]["2036_vs_15_pct"], "M": res_abl["M_2036_vs_15_pct"], "C": res_abl["C_2036_vs_15_pct"], "PIMI": res_abl["estimands"]["E6_PIMI"]["2036_vs_15_pct"]},
        }, indent=2))
        return

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    emp_diag = compute_empirical_diagnostics(data)
    era_summary = compute_era_summary(data)
    flow_ledger = compute_flow_ledger_1977_2025(data, base_params)
    layer0 = run_layer0_benchmarks(data)
    layer_a = run_layer_a(data, base_params, layer0)
    unit_tests = run_unit_tests(data, base_params)

    # Layer B scenarios: LB-0 per branch + fixed AND refitted 0.85x/1.20x mortality (R2-08)
    # Note: Refitted mortality adjusts trickle_below_thresh_rate to match 2015-2025 P_rep anchor
    # [R3-01] Programmatic bisection for LB-3aR (0.85x) and LB-3bR (1.20x) trickle matching 2015-2025 P_rep
    def fit_lb_trickle(m_val: float) -> float:
        lo_t, hi_t = 0.002, 0.022
        fit_crn = crn_bank[:12]
        obs_p = (data["panel"][2025]["avg_publishers"] / data["panel"][2015]["avg_publishers"] - 1.0) * 100.0
        for _ in range(10):
            mid_t = 0.5 * (lo_t + hi_t)
            p_ov = dict(base_params)
            p_ov.update(ZERO_FLOOR_OVERRIDES)
            p_ov.update({"m_mort_eff": m_val, "trickle_below_thresh_rate": mid_t})
            runs = [run_single_seed_lb(data, p_ov, crn, True, True, end_year=2025) for crn in fit_crn]
            p15 = sum(r["yearly"][2015]["P_rep"] for r in runs) / len(runs)
            p25 = sum(r["yearly"][2025]["P_rep"] for r in runs) / len(runs)
            if ((p25 / p15 - 1.0) * 100.0 - obs_p) > 0.0:
                lo_t = mid_t
            else:
                hi_t = mid_t
        return round(0.5 * (lo_t + hi_t), 5)

    t_085 = fit_lb_trickle(0.85)
    t_120 = fit_lb_trickle(1.20)

    lb_specs = [
        ("LB-0a", "Zero-Feedback Control · Beta(3,1.5) · PosFloor", {"tau_prior_family": "Beta(3,1.5)"}, False, False),
        ("LB-0b", "Zero-Feedback Control · Beta(3,1.5) · ZeroFloor_Stress", {"tau_prior_family": "Beta(3,1.5)"}, True, False),
        ("LB-0c", "Zero-Feedback Control · Beta(2,2) · PosFloor", {"tau_prior_family": "Beta(2,2)"}, False, False),
        ("LB-0d", "Zero-Feedback Control · Beta(2,2) · ZeroFloor_Stress", {"tau_prior_family": "Beta(2,2)"}, True, False),
        ("LB-1", "Beta(3,1.5) · Positive-Floor Trend (1.00x NVSR 75-05)", {"tau_prior_family": "Beta(3,1.5)"}, False, True),
        ("LB-2", "Beta(3,1.5) · Zero-Floor Stress (1.00x NVSR 75-05)", {"tau_prior_family": "Beta(3,1.5)"}, True, True),
        ("LB-3a", "Beta(3,1.5) · Zero-Floor Stress (0.85x Mort, FIXED)", {"tau_prior_family": "Beta(3,1.5)", "m_mort_eff": 0.85}, True, True),
        ("LB-3aR", f"Beta(3,1.5) · Zero-Floor Stress (0.85x Mort, REFITTED t={t_085:.4f})", {"tau_prior_family": "Beta(3,1.5)", "m_mort_eff": 0.85, "trickle_below_thresh_rate": t_085}, True, True),
        ("LB-3b", "Beta(3,1.5) · Zero-Floor Stress (1.20x Mort, FIXED)", {"tau_prior_family": "Beta(3,1.5)", "m_mort_eff": 1.20}, True, True),
        ("LB-3bR", f"Beta(3,1.5) · Zero-Floor Stress (1.20x Mort, REFITTED t={t_120:.4f})", {"tau_prior_family": "Beta(3,1.5)", "m_mort_eff": 1.20, "trickle_below_thresh_rate": t_120}, True, True),
        ("LB-4", "Beta(2,2) · Positive-Floor Trend (1.00x NVSR 75-05)", {"tau_prior_family": "Beta(2,2)"}, False, True),
        ("LB-5", "Beta(2,2) · Zero-Floor Stress (1.00x NVSR 75-05)", {"tau_prior_family": "Beta(2,2)"}, True, True),
    ]
    layer_b = []
    for sid, label, ov, zf, fb in lb_specs:
        res = run_layer_b_ensemble(data, base_params, crn_bank, overrides=ov, stress_zero_floor=zf, feedback_on=fb)
        res["id"] = sid
        res["label"] = label
        layer_b.append(res)

    waterfall = run_waterfall_decomposition(data, base_params, crn_bank)
    sensitivity, dom_branches = ([], []) if args.skip_sweep else run_sensitivity_sweep(data, raw_reg, base_params, crn_bank)

    # All 14 axiom/note ablations
    ablations = {}
    ref_abl = run_layer_b_ensemble(data, base_params, crn_bank, stress_zero_floor=True, feedback_on=True, ablate=None, end_year=2036)
    for ax in ("AX1", "AX2", "AX3", "AX4", "AX5", "AX6", "AX7", "AX8", "AX9", "N1", "N2", "N3", "N4", "N5"):
        d_ax = load_panel_data(ablate=ax) if ax == "N4" else data
        r_ax = run_layer_b_ensemble(d_ax, base_params, crn_bank, stress_zero_floor=True, feedback_on=True, ablate=ax, end_year=2036)
        ablations[ax] = {
            "d_E1_pp": round(r_ax["estimands"]["E1_2015_rules"]["2036_vs_15_pct"] - ref_abl["estimands"]["E1_2015_rules"]["2036_vs_15_pct"], 2),
            "d_J_full_pp": round(r_ax["estimands"]["E3_J_full"]["2036_vs_15_pct"] - ref_abl["estimands"]["E3_J_full"]["2036_vs_15_pct"], 2),
            "d_P_rep_pp": round(r_ax["estimands"]["E5_P_rep"]["2036_vs_15_pct"] - ref_abl["estimands"]["E5_P_rep"]["2036_vs_15_pct"], 2),
            "d_M_pp": round(r_ax["M_2036_vs_15_pct"] - ref_abl["M_2036_vs_15_pct"], 2),
            "d_C_pp": round(r_ax["C_2036_vs_15_pct"] - ref_abl["C_2036_vs_15_pct"], 2),
            "d_PIMI_pp": round(r_ax["estimands"]["E6_PIMI"]["2036_vs_15_pct"] - ref_abl["estimands"]["E6_PIMI"]["2036_vs_15_pct"], 2),
            "n_imputed_cells": sum(len(v["imputed_fields"]) for v in d_ax["panel"].values()),
        }

    prev_out = json.loads(OUT_JSON.read_text(encoding="utf-8")) if OUT_JSON.exists() else {}
    pew_file = ROOT / "data" / "pew_rls_2023_24" / "pew_rls_2023_24_jw_summary.json"
    pew_summary = json.loads(pew_file.read_text(encoding="utf-8"))["comparison_across_pew_waves"] if pew_file.exists() else prev_out.get("pew_rls_2023_24")

    results = {
        "model_version": "v7.0-R8", "seed": SEED + args.seed_offset, "ensemble_m": ENSEMBLE_M,
        "n_sim_congs": N_SIM_CONGS, "refitted_trickle": {"0.85x": t_085, "1.20x": t_120},
        "backcast_tol_pp": BACKCAST_TOL_PP,
        "empirical_diagnostics": emp_diag,
        "unit_tests": unit_tests,
        "era_summary": era_summary,
        "flow_ledger_1977_2025": flow_ledger,
        "layer0_benchmarks": layer0,
        "layer_a": layer_a,
        "layer_b": layer_b,
        "waterfall_2015_2036": waterfall,
        "ablations": ablations,
        "dominant_branches": dom_branches,
        "sensitivity_summary": {
            "total_params": len(sensitivity),
            "dominant": [r["id"] + ":" + r["name"] for r in sensitivity if r["class"] == "DOMINANT"],
            "moderate": [r["id"] + ":" + r["name"] for r in sensitivity if r["class"] == "MODERATE"],
            "insensitive_count": sum(1 for r in sensitivity if r["class"] == "INSENSITIVE"),
        },
        "pew_rls_2023_24": pew_summary,
        "near_term_2026_2028": prev_out.get("near_term_2026_2028"),
    }
    if args.seed_offset == 0:
        OUT_JSON.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        # [R7-02] Also compute era-bounded out-of-sample backtests & pre-registered 2026-2028 intervals
        bt_script = ROOT / "scripts" / "run_backtests_and_prereg.py"
        if bt_script.exists():
            subprocess.run([sys.executable, str(bt_script)], check=True)

    print(f"[OK] v7.0-R8 (seed={SEED + args.seed_offset}, M={ENSEMBLE_M}, N={N_SIM_CONGS}) | Unit tests passed={unit_tests['never_exit_live_test']['passed'] and unit_tests['pew_retention_check']['within_3pp']}")
    for r in layer_b:
        bc = r["backcast_2015_2025"]
        e = r["estimands"]
        print(f"  {r['id']:6s} | Gate={'PASS' if bc['passes_gate'] else 'FAIL'} "
              f"(P:{bc['P_rep']['resid_pp']:+.1f} M:{bc['M']['resid_pp']:+.1f} C:{bc['C']['resid_pp']:+.1f}) | "
              f"2036 E1={e['E1_2015_rules']['2036_vs_15_pct']:+.1f}% E2={e['E2_closed_2015']['2036_vs_15_pct']:+.1f}% "
              f"J={e['E3_J_full']['2036_vs_15_pct']:+.1f}% P_rep={e['E5_P_rep']['2036_vs_15_pct']:+.1f}% "
              f"C={r['C_2036_vs_15_pct']:+.1f}%(±{r['C_2036_sd_pp']:.1f}) | causes={r['dissolution_causes_mean']} | "
              f"phantom={r['max_phantom_leavers']:.4f} drift={r['max_dual_drift']:.4f}")


if __name__ == "__main__":
    main()
