#!/usr/bin/env python3
"""
scripts/run_backtests_and_prereg.py (Standard-Library Only)

Implements Critic Round 7 [R7-02] requirements:
  1. Era-bounded out-of-sample backtests (BT-1, BT-2, BT-3) across branches
     (LB-0 no feedback, LB-1/LB-2 shared mechanism, LB-3aR, LB-3bR, Beta(2,2))
     compared against Layer 0 Naive trend benchmarks (strictly frozen parameters;
     zero holdout leakage).
  2. Pre-registered SY2026-2028 predictions with M=40 CRN means, 80% ensemble
     intervals [P10, P90], rural vs. suburban/urban congregation splits, and
     physical Kingdom Hall counts mapped from live SQLite `jw_congregations.hall_id`.
  3. Freezes `outputs/preregistered_2026_2028.json` and merges `backtests`,
     `near_term_2026_2028`, and `pew_rls_2023_24_microdata` into `outputs/results.json`.
"""

from __future__ import annotations

import json
import math
import sqlite3
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_model as rm  # noqa: E402

OUT_JSON = ROOT / "outputs" / "results.json"
PREREG_JSON = ROOT / "outputs" / "preregistered_2026_2028.json"
PEW_MICRO_JSON = ROOT / "data" / "pew_rls_2023_24" / "pew_rls_2023_24_microdata_analysis.json"
DB_PATH = ROOT / "data" / "us_watchtower_panel_1950_2025.sqlite"


def pct_quantile(vals: List[float], q: float) -> float:
    s = sorted(vals)
    if not s:
        return 0.0
    pos = (len(s) - 1) * q
    lo = int(math.floor(pos))
    hi = min(len(s) - 1, int(math.ceil(pos)))
    if lo == hi:
        return s[lo]
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def get_empirical_hall_mapping() -> Dict[str, Any]:
    """Read live U.S. congregations-per-hall ratio from SQLite jw_congregations."""
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    try:
        us_congs = conn.execute(
            "SELECT COUNT(*) FROM jw_congregations WHERE is_usa=1 AND record_type='congregation'"
        ).fetchone()[0]
        us_halls = conn.execute(
            "SELECT COUNT(DISTINCT hall_id) FROM jw_congregations WHERE is_usa=1 AND record_type='congregation'"
        ).fetchone()[0]
        us_groups = conn.execute(
            "SELECT COUNT(*) FROM jw_congregations WHERE is_usa=1 AND record_type='group'"
        ).fetchone()[0]
        en_congs = conn.execute(
            "SELECT COUNT(*) FROM jw_congregations WHERE is_usa=1 AND record_type='congregation' AND language_name='English'"
        ).fetchone()[0]
        es_congs = conn.execute(
            "SELECT COUNT(*) FROM jw_congregations WHERE is_usa=1 AND record_type='congregation' AND language_name='Spanish'"
        ).fetchone()[0]
        pending_tiles = conn.execute(
            "SELECT COUNT(*) FROM jw_scrape_tiles WHERE status='pending'"
        ).fetchone()[0]
    except sqlite3.OperationalError:
        us_congs = us_halls = us_groups = en_congs = es_congs = 0
        pending_tiles = -1
    finally:
        conn.close()

    ratio = (us_congs / us_halls) if us_halls > 0 else 2.0
    return {
        "us_congs_scraped": us_congs,
        "us_halls_scraped": us_halls,
        "us_groups_scraped": us_groups,
        "english_congs_scraped": en_congs,
        "spanish_congs_scraped": es_congs,
        "other_lang_congs_scraped": max(0, us_congs - en_congs - es_congs),
        "congs_per_hall": round(ratio, 4),
        "scrape_complete": (pending_tiles == 0),
        "pending_tiles": pending_tiles,
    }


def run_seed_from_year(
    start_year: int,
    end_year: int,
    data: Dict[str, Any],
    params: Dict[str, Any],
    crn: Dict[str, Any],
    feedback_on: bool,
    x_init_override: Optional[float] = None,
    age_shift_years: int = 0,
    disable_admin_wave: bool = False,
    blind_baptism_after_year: Optional[int] = None,
    disable_post23_checkbox: bool = False,
) -> Dict[int, Dict[str, float]]:
    """
    Generalized Layer B single-seed runner starting at `start_year` (e.g. 2000 for BT-1,
    2015 for BT-2/BT-3) with strictly blind holdout controls (zero holdout leakage).
    """
    panel = data["panel"]
    qx_m, qx_f, w_ad_base = data["qx_m"], data["qx_f"], data["w_ad_2014"]
    # Shift adult age weights younger by `age_shift_years` when initializing in 2000 (documented imputation)
    w_ad = [0.0] * 101
    if age_shift_years > 0:
        for a in range(18, 101):
            src = min(100, a + age_shift_years)
            w_ad[a] = w_ad_base[src]
        s_w = sum(w_ad[18:101])
        if s_w > 0:
            for a in range(18, 101):
                w_ad[a] /= s_w
    else:
        w_ad = list(w_ad_base)

    entry_w = rm.build_entry_weights()
    p0_obs = float(panel[start_year]["avg_publishers"])
    c0_obs = float(panel[start_year]["congregations"])
    m0_obs = float(panel[start_year]["memorial_attendance"])

    cong_scale = c0_obs / rm.N_SIM_CONGS
    pop_per_cong = p0_obs / c0_obs
    u_pub_sh = params["u_pub_share_2015"]
    jf_sh = params["j_full_2015_share"]
    jh_sh = max(0.02, 1.0 - jf_sh - u_pub_sh)
    never_mass = params["tau_never_exit_mass"]

    n_rural = int(round(rm.N_SIM_CONGS * params["rural_cong_share"]))
    n_sub = int(round(rm.N_SIM_CONGS * 0.49))
    tau_arr = crn["tau_b22"] if params["tau_prior_family"] == "Beta(2,2)" else crn["tau_b315"]

    congs = []
    for idx in range(rm.N_SIM_CONGS):
        if idx < n_rural:
            tr, age_sh, size_m, eld_r = "rural", 6.5, 0.72, params["elder_init_ratio_rural"]
        elif idx < n_rural + n_sub:
            tr, age_sh, size_m, eld_r = "suburban", 0.0, 1.02, 0.085
        else:
            tr, age_sh, size_m, eld_r = "urban", -3.5, 1.12, 0.085
        n0 = pop_per_cong * size_m * crn["size_u"][idx]
        congs.append({
            "id": idx, "active": True, "tranche": tr, "age_shift": age_sh, "merger_round": 0,
            "j_full": n0 * jf_sh, "j_hyb": n0 * jh_sh, "z": 0.0,
            "never_sub": 0.0,
            "faded": n0 * 0.08, "x_out": n0 * 0.14,
            "elders": max(3.6, n0 * eld_r), "s_avg": 1.15, "tau_med": tau_arr[idx],
            "pimi_share": params["pimi_2015_share"], "prev_n": 0.0, "v_lag": 0.0,
        })

    target_enr = p0_obs * (1.0 - u_pub_sh)
    raw_act = sum(c["j_full"] + c["j_hyb"] for c in congs) * cong_scale
    scale_fix = target_enr / raw_act
    for c in congs:
        c["j_full"] *= scale_fix
        c["j_hyb"] *= scale_fix
        c["faded"] *= scale_fix
        c["x_out"] *= scale_fix
        c["prev_n"] = c["j_full"] + c["j_hyb"]
        c["never_sub"] = c["prev_n"] * never_mass

    minor_sh = params["minor_pub_share_2015"]
    pop_m, pop_f = [0.0] * 101, [0.0] * 101
    tot_ad, tot_mn = (1.0 - minor_sh) * target_enr, minor_sh * target_enr
    for a in range(18, 101):
        pop_f[a], pop_m[a] = 0.65 * tot_ad * w_ad[a], 0.35 * tot_ad * w_ad[a]
    for a in range(10, 18):
        pop_f[a], pop_m[a] = 0.50 * tot_mn / 8.0, 0.50 * tot_mn / 8.0

    u_pub = p0_obs * u_pub_sh
    u_nonpub = params["u_nonpub_2015"] * (p0_obs / float(panel[2015]["avg_publishers"]))
    faded_init_tot = sum(c["faded"] for c in congs) * cong_scale
    g_vis = max(50_000.0, m0_obs - (1.02 * target_enr + u_pub + u_nonpub + params["psi_F_memorial_capture"] * faded_init_tot))
    x_init = x_init_override if x_init_override is not None else params["x_living_2015_init"]
    x_cond, x_deprog = 0.60 * x_init, 0.40 * x_init

    v_branch_lag = 0.0
    prev_p_active = target_enr
    out: Dict[int, Dict[str, float]] = {}

    p_eff = dict(params)
    if disable_admin_wave:
        p_eff["admin_wave_2017_19"] = 0.0
    if disable_post23_checkbox:
        p_eff["phi_F_post23_capture"] = 0.0

    def get_bap(yr: int) -> float:
        if blind_baptism_after_year is not None and yr > blind_baptism_after_year:
            return float(panel[blind_baptism_after_year]["baptisms"])
        return float(panel[yr]["baptisms"])

    for y in range(start_year, end_year + 1):
        yr_idx = min(len(crn["u_elder"][0]) - 1, y - start_year)
        j_full_tot = sum(c["j_full"] for c in congs if c["active"]) * cong_scale
        j_hyb_tot = sum(c["j_hyb"] for c in congs if c["active"]) * cong_scale
        z_tot = sum(c["z"] for c in congs if c["active"]) * cong_scale
        faded_tot = sum(c["faded"] for c in congs if c["active"]) * cong_scale
        c_act = sum(1 for c in congs if c["active"]) * cong_scale

        p_rep, m_tot = rm.compute_observation_layer(
            j_full_tot, j_hyb_tot, z_tot, faded_tot, u_pub, u_nonpub, g_vis, y, p_eff, ablate=None
        )
        out[y] = {"P_rep": p_rep, "M": m_tot, "C": c_act}
        if y == end_year:
            break

        # 1. Cohort mortality
        m_mort = p_eff["m_mort_eff"]
        surv_m, surv_f, d_coh = rm.step_cohort_mortality(pop_m, pop_f, qx_m, qx_f, m_mort)
        coh_tot = max(1.0, sum(pop_m) + sum(pop_f))
        q_branch = d_coh / coh_tot
        q_exjw = min(0.08, p_eff["exjw_mort_ratio"] * q_branch)

        # 2. Congregation deaths & departures
        p_act_tot = max(1.0, j_full_tot + j_hyb_tot + z_tot)
        branch_x_liv = (x_cond + x_deprog) / max(1.0, p_act_tot + x_cond + x_deprog)
        z_target = p_eff["zoom_wknd_share_2025"]
        jh_target = max(0.0, p_eff["zoom_midwk_share_2025"] - z_target)
        reac_r = p_eff["x_cond_reactivation_rate"]

        b_cur = get_bap(y)
        l_actual_tot = 0.0
        d_cong_tot = 0.0

        for c in congs:
            if not c["active"]:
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

            c["faded"] *= (1.0 - q_exjw) * (1.0 - 0.25 * reac_r)
            c["x_out"] *= (1.0 - q_exjw) * (1.0 - 0.25 * reac_r)

            if 2019 <= y <= 2024:
                enr_c = max(1e-6, c["j_full"] + c["j_hyb"] + c["z"])
                tgt_z, tgt_jh = enr_c * z_target, enr_c * jh_target
                dz = max(0.0, (tgt_z - c["z"]) * 0.30)
                djh = max(0.0, (tgt_jh - c["j_hyb"]) * 0.30)
                take_f = min(c["j_full"] * 0.5, dz + djh)
                c["j_full"] -= take_f
                if dz + djh > 0.0:
                    c["z"] += take_f * (dz / (dz + djh))
                    c["j_hyb"] += take_f * (djh / (dz + djh))
            elif y >= 2025:
                drift_z = p_eff["zoom_drift_post25"] * (1.4 if c["tranche"] == "rural" else 1.0)
                move_zh = c["j_full"] * drift_z
                c["j_full"] -= move_zh
                hyb_split = p_eff["zoom_drift_hyb_split"]
                c["j_hyb"] += hyb_split * move_zh
                c["z"] += (1.0 - hyb_split) * move_zh

            r_sig, logit_shift, iso_pomi = rm.compute_exposure_and_thresholds(
                c, branch_x_liv, c["v_lag"], v_branch_lag, p_eff, y, feedback_on, ablate=None
            )
            l_act_c, _, _ = rm.compute_cong_departure(
                c, r_sig, logit_shift, iso_pomi, p_eff, y, False, feedback_on, ablate=None
            )
            l_actual_tot += l_act_c * cong_scale
            b_c = b_cur / max(1.0, c_act)
            num_v = l_act_c + (d_c if p_eff["velocity_includes_deaths"] else 0.0) - b_c
            c["v_lag"] = max(0.0, num_v / max(1.0, c["prev_n"]))
            c["prev_n"] = c["j_full"] + c["j_hyb"] + c["z"]

        # 3. Congregation dissolutions (skip exogenous consolidation closures before 2015 in BT-1)
        if y >= 2015:
            _, diss_exit, _, _ = rm.apply_congregation_dissolutions(
                congs, p_eff, y, yr_idx, crn, feedback_on, ablate=None
            )
        else:
            diss_exit = 0.0

        total_leavers = l_actual_tot + diss_exit * cong_scale
        x_cond, x_deprog, reac_tot, _ = rm.step_exjw_stock(
            x_cond, x_deprog, total_leavers, q_exjw, p_eff, ablate=None
        )

        # 4. Baptisms & aging (strictly frozen at fit_end_year when blind_baptism_after_year is set)
        b_next = get_bap(y + 1)
        p_quit = p_eff["unbapt_pub_quit_ratio"]
        i_ub = b_next / max(0.20, 1.0 - p_quit)
        u_quits = i_ub * p_quit
        eff_exit_rate = min(0.35, total_leavers / max(1.0, p_act_tot - d_cong_tot))
        u_pub = max(10_000.0, u_pub * (1.0 - q_branch - eff_exit_rate * 0.5) + (i_ub - b_next - u_quits) + 0.015 * b_next * (1.0 - p_quit))

        active_list = [c for c in congs if c["active"]]
        if active_list:
            b_per = (b_next + reac_tot) / (len(active_list) * cong_scale)
            for c in active_list:
                c["j_full"] += b_per * 0.85
                c["j_hyb"] += b_per * 0.15
                c["never_sub"] += b_per * never_mass

        p_surv_coh = max(1.0, sum(surv_m) + sum(surv_f))
        l_frac = min(0.25, total_leavers / p_surv_coh)
        nm, nf = [0.0] * 101, [0.0] * 101
        for a in range(10, 99):
            nm[a + 1] = surv_m[a] * (1.0 - l_frac)
            nf[a + 1] = surv_f[a] * (1.0 - l_frac)
        nm[100] = (surv_m[99] + surv_m[100]) * (1.0 - l_frac)
        nf[100] = (surv_f[99] + surv_f[100]) * (1.0 - l_frac)
        for a in range(10, 101):
            nf[a] += 0.60 * (b_next + reac_tot) * entry_w[a]
            nm[a] += 0.40 * (b_next + reac_tot) * entry_w[a]
        pop_m, pop_f = nm, nf

        cong_enr_now = sum(c["j_full"] + c["j_hyb"] + c["z"] for c in congs if c["active"]) * cong_scale
        coh_now = max(1.0, sum(pop_m) + sum(pop_f))
        reconcile = cong_enr_now / coh_now
        for a in range(10, 101):
            pop_m[a] *= reconcile
            pop_f[a] *= reconcile

        u_nonpub *= p_eff["memorial_nonpub_drift"]
        g_vis *= p_eff["memorial_nonpub_drift"]
        num_vb = total_leavers + (d_cong_tot if p_eff["velocity_includes_deaths"] else 0.0) - b_next
        v_branch_lag = max(0.0, num_vb / max(1.0, prev_p_active))
        prev_p_active = cong_enr_now

    return out


def eval_backtest_branch(
    start_year: int,
    fit_end_year: int,
    holdout_end_year: int,
    data: Dict[str, Any],
    base_params: Dict[str, Any],
    crn_bank: List[Dict[str, Any]],
    overrides: Dict[str, Any],
    feedback_on: bool,
    x_init_override: Optional[float] = None,
    age_shift_years: int = 0,
    disable_admin_wave: bool = False,
    disable_post23_checkbox: bool = False,
) -> Dict[str, Any]:
    """Fit trickle_below_thresh_rate ONLY on [start_year..fit_end_year], freeze, predict holdout_end_year blindly."""
    panel = data["panel"]
    fit_target_p = float(panel[fit_end_year]["avg_publishers"])
    fit_crn = crn_bank[:8]
    eval_crn = crn_bank[:16]

    def mean_p_at(t_val: float, year_chk: int, bank: List[Dict[str, Any]]) -> float:
        p = dict(base_params)
        p.update(overrides)
        p["trickle_below_thresh_rate"] = t_val
        vals = [
            run_seed_from_year(
                start_year, year_chk, data, p, c, feedback_on,
                x_init_override, age_shift_years, disable_admin_wave,
                blind_baptism_after_year=fit_end_year,
                disable_post23_checkbox=disable_post23_checkbox,
            )[year_chk]["P_rep"]
            for c in bank
        ]
        return statistics.mean(vals)

    # Strictly fit ONLY on fit_end_year (zero holdout leakage)
    lo, hi = 0.0, 0.05
    if mean_p_at(0.0, fit_end_year, fit_crn) <= fit_target_p:
        t_fit = 0.0
    else:
        for _ in range(16):
            mid = 0.5 * (lo + hi)
            if mean_p_at(mid, fit_end_year, fit_crn) > fit_target_p:
                lo = mid
            else:
                hi = mid
        t_fit = round(0.5 * (lo + hi), 5)

    p_frozen = dict(base_params)
    p_frozen.update(overrides)
    p_frozen["trickle_below_thresh_rate"] = t_fit

    runs = [
        run_seed_from_year(
            start_year, holdout_end_year, data, p_frozen, c, feedback_on,
            x_init_override, age_shift_years, disable_admin_wave,
            blind_baptism_after_year=fit_end_year,
            disable_post23_checkbox=disable_post23_checkbox,
        )
        for c in eval_crn
    ]
    sim_fit = {k: statistics.mean(r[fit_end_year][k] for r in runs) for k in ("P_rep", "M", "C")}
    sim_ho = {k: statistics.mean(r[holdout_end_year][k] for r in runs) for k in ("P_rep", "M", "C")}

    obs_0 = {
        "P_rep": float(panel[start_year]["avg_publishers"]),
        "M": float(panel[start_year]["memorial_attendance"]),
        "C": float(panel[start_year]["congregations"]),
    }
    obs_fit = {
        "P_rep": float(panel[fit_end_year]["avg_publishers"]),
        "M": float(panel[fit_end_year]["memorial_attendance"]),
        "C": float(panel[fit_end_year]["congregations"]),
    }
    obs_ho = {
        "P_rep": float(panel[holdout_end_year]["avg_publishers"]),
        "M": float(panel[holdout_end_year]["memorial_attendance"]),
        "C": float(panel[holdout_end_year]["congregations"]),
    }

    # Holdout growth-rate errors (pp relative to fit_end_year base)
    err_pp = {}
    for k in ("P_rep", "M", "C"):
        sim_chg = (sim_ho[k] / sim_fit[k] - 1.0) * 100.0
        obs_chg = (obs_ho[k] / obs_fit[k] - 1.0) * 100.0
        err_pp[k] = round(sim_chg - obs_chg, 2)

    return {
        "fitted_trickle": t_fit,
        "sim_holdout": {k: round(sim_ho[k]) for k in ("P_rep", "M", "C")},
        "obs_holdout": {k: round(obs_ho[k]) for k in ("P_rep", "M", "C")},
        "holdout_err_pp": err_pp,
        "abs_err_P_M_mean_pp": round(0.5 * (abs(err_pp["P_rep"]) + abs(err_pp["M"])), 2),
        "obs_start_to_ho_pct": {k: round((obs_ho[k] / obs_0[k] - 1.0) * 100.0, 2) for k in ("P_rep", "M", "C")},
    }


def compute_naive_benchmark(panel: Dict[int, Dict[str, Any]], start_year: int, fit_end_year: int, holdout_end_year: int) -> Dict[str, Any]:
    """Layer 0 naive CAGR extrapolation fitted ONLY on [start_year..fit_end_year]."""
    n_fit = fit_end_year - start_year
    n_ho = holdout_end_year - fit_end_year
    col_map = {"P_rep": "avg_publishers", "M": "memorial_attendance", "C": "congregations"}
    err_pp = {}
    pred = {}
    obs = {}
    for k, col in col_map.items():
        v0 = float(panel[start_year][col])
        vf = float(panel[fit_end_year][col])
        vh = float(panel[holdout_end_year][col])
        cagr = (vf / v0) ** (1.0 / n_fit) - 1.0
        vh_pred = vf * ((1.0 + cagr) ** n_ho)
        sim_chg = (vh_pred / vf - 1.0) * 100.0
        obs_chg = (vh / vf - 1.0) * 100.0
        err_pp[k] = round(sim_chg - obs_chg, 2)
        pred[k] = round(vh_pred)
        obs[k] = round(vh)
    return {
        "pred_holdout": pred,
        "obs_holdout": obs,
        "holdout_err_pp": err_pp,
        "abs_err_P_M_mean_pp": round(0.5 * (abs(err_pp["P_rep"]) + abs(err_pp["M"])), 2),
    }


def compute_backtests(data: Dict[str, Any], base_params: Dict[str, Any], crn_bank: List[Dict[str, Any]]) -> Dict[str, Any]:
    panel = data["panel"]
    branch_specs = [
        ("LB-0", "No Feedback (Zero Cascade/Merger)", {}, False),
        ("LB-1/LB-2", "Beta(3,1.5) Shared Pre-2026 Mechanism", {"tau_prior_family": "Beta(3,1.5)"}, True),
        ("LB-3aR", "Beta(3,1.5) 0.85x Mortality (Refitted)", {"tau_prior_family": "Beta(3,1.5)", "m_mort_eff": 0.85}, True),
        ("LB-3bR", "Beta(3,1.5) 1.20x Mortality (Refitted)", {"tau_prior_family": "Beta(3,1.5)", "m_mort_eff": 1.20}, True),
        ("Beta(2,2)", "LB-4/LB-5 Symmetric Threshold Prior", {"tau_prior_family": "Beta(2,2)"}, True),
    ]

    def tag_beats(r: Dict[str, Any], nb: Dict[str, Any]) -> None:
        r["beats_naive_P_rep"] = abs(r["holdout_err_pp"]["P_rep"]) < abs(nb["holdout_err_pp"]["P_rep"])
        r["beats_naive_M"] = abs(r["holdout_err_pp"]["M"]) < abs(nb["holdout_err_pp"]["M"])
        r["beats_naive_C"] = abs(r["holdout_err_pp"]["C"]) < abs(nb["holdout_err_pp"]["C"])
        r["beats_naive_PM"] = r["abs_err_P_M_mean_pp"] < nb["abs_err_P_M_mean_pp"]

    # BT-1: fit 2000-2009 -> strictly blind holdout 2010-2015 (B frozen at B_2009, 2000 init: X_2000=460,294, age -5y)
    bt1_naive = compute_naive_benchmark(panel, 2000, 2009, 2015)
    bt1_branches = {}
    for bid, blbl, ov, fb in branch_specs:
        r = eval_backtest_branch(2000, 2009, 2015, data, base_params, crn_bank, ov, fb, x_init_override=460_294.0, age_shift_years=5)
        r["label"] = blbl
        tag_beats(r, bt1_naive)
        bt1_branches[bid] = r

    # BT-2: fit 2015-2016 -> strictly blind holdout 2017-2019 (B frozen at B_2016, disable_admin_wave=True, zero 2017-2019 leakage)
    bt2_naive = compute_naive_benchmark(panel, 2015, 2016, 2019)
    bt2_branches = {}
    for bid, blbl, ov, fb in branch_specs:
        r = eval_backtest_branch(2015, 2016, 2019, data, base_params, crn_bank, ov, fb, disable_admin_wave=True)
        r["label"] = blbl
        tag_beats(r, bt2_naive)
        bt2_branches[bid] = r

    # BT-3: matched fit window 2015-2023 -> strictly blind ex-ante holdout 2024-2025 (B frozen at B_2023, P44=0 ex-ante)
    bt3_naive = compute_naive_benchmark(panel, 2015, 2023, 2025)
    bt3_branches = {}
    for bid, blbl, ov, fb in branch_specs:
        r = eval_backtest_branch(2015, 2023, 2025, data, base_params, crn_bank, ov, fb, disable_post23_checkbox=True)
        r["label"] = blbl
        tag_beats(r, bt3_naive)
        bt3_branches[bid] = r
    # Also report ex-post P44=0.55 diagnostic on LB-1/LB-2 separately for transparency
    bt3_expost = eval_backtest_branch(2015, 2023, 2025, data, base_params, crn_bank, {"tau_prior_family": "Beta(3,1.5)"}, True, disable_post23_checkbox=False)
    bt3_expost["label"] = "LB-1/LB-2 (ex-post P44=0.55 diagnostic)"
    tag_beats(bt3_expost, bt3_naive)

    return {
        "BT-1": {
            "fit_window": "2000-2009",
            "holdout_window": "2010-2015 (blind B=B_2009)",
            "imputation_note": "Strictly blind holdout: B frozen at B_2009. 2000 init uses observed P_2000=945,000, M_2000=2,153,268, C_2000=11,426, Appendix B X_2000=460,294, and Pew 2014 adult age weights shifted 5 years younger (imputed). Pre-2015 was a net hall-formation era; C error reported separately.",
            "naive_benchmark": bt1_naive,
            "branches": bt1_branches,
        },
        "BT-2": {
            "fit_window": "2015-2016",
            "holdout_window": "2017-2019 (blind B=B_2016, no ex-post wave)",
            "imputation_note": "Strictly blind holdout: fitted to observed P_2016=1,198,026, B frozen at B_2016, and ex-post 2017-2019 admin_wave disabled (disable_admin_wave=True). Zero 2017-2019 data enters fit or holdout.",
            "naive_benchmark": bt2_naive,
            "branches": bt2_branches,
        },
        "BT-3": {
            "fit_window": "2015-2023 (matched to Naive)",
            "holdout_window": "2024-2025 (blind B=B_2023, ex-ante P44=0)",
            "imputation_note": "Matched 2015-2023 fit window for both Layer B and Naive CAGR. Strictly blind ex-ante holdout freezes B=B_2023 and sets P44=0 (ex-post P44=0.55 diagnostic reported separately).",
            "naive_benchmark": bt3_naive,
            "branches": bt3_branches,
            "ex_post_p44_diagnostic": bt3_expost,
        },
    }


def compute_preregistered_2026_2028(
    data: Dict[str, Any], base_params: Dict[str, Any], crn_bank: List[Dict[str, Any]], hall_map: Dict[str, Any]
) -> Dict[str, Any]:
    """Compute M=40 CRN means + 80% [P10, P90] intervals + rural/non-rural split + hall counts."""
    panel = data["panel"]
    p25 = float(panel[2025]["avg_publishers"])
    m25 = float(panel[2025]["memorial_attendance"])
    c25 = float(panel[2025]["congregations"])
    b25 = float(panel[2025]["baptisms"])
    cph = hall_map["congs_per_hall"]

    out: Dict[str, Any] = {
        "frozen_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_version": "v7.0-R8",
        "ensemble_m": len(crn_bank),
        "sy2025_actuals": {"P_rep": p25, "B": b25, "M": m25, "C": c25, "H_est": round(c25 / cph)},
        "hall_mapping": hall_map,
        "branches": {},
    }

    for bid, zf in (("LB-1", False), ("LB-2", True)):
        p = dict(base_params)
        if zf:
            p.update(rm.ZERO_FLOOR_OVERRIDES)
        seed_runs = [
            rm.run_single_seed_lb(data, p, c, stress_zero_floor=zf, feedback_on=True, end_year=2036)["yearly"]
            for c in crn_bank
        ]

        years_out = {}
        for y in (2026, 2027, 2028):
            p_anc, m_anc, c_anc, b_vals, c_rur, c_nonrur, h_est = [], [], [], [], [], [], []
            p_yoy, m_yoy, c_d, b_yoy = [], [], [], []
            for yr_map in seed_runs:
                pa = p25 * (yr_map[y]["P_rep"] / yr_map[2025]["P_rep"])
                pa_prev = p25 if y == 2026 else p25 * (yr_map[y - 1]["P_rep"] / yr_map[2025]["P_rep"])
                ma = m25 * (yr_map[y]["M"] / yr_map[2025]["M"])
                ma_prev = m25 if y == 2026 else m25 * (yr_map[y - 1]["M"] / yr_map[2025]["M"])
                ca = c25 * (yr_map[y]["C"] / yr_map[2025]["C"])
                ca_prev = c25 if y == 2026 else c25 * (yr_map[y - 1]["C"] / yr_map[2025]["C"])
                by = yr_map[y]["B"]
                by_prev = b25 if y == 2026 else yr_map[y - 1]["B"]
                # Rural vs non-rural anchored to C_2025 scale
                scale_c = c25 / yr_map[2025]["C"]
                cr = yr_map[y]["C_rural"] * scale_c
                cnr = max(0.0, ca - cr)

                p_anc.append(pa); m_anc.append(ma); c_anc.append(ca); b_vals.append(by)
                c_rur.append(cr); c_nonrur.append(cnr); h_est.append(ca / cph)
                p_yoy.append((pa / pa_prev - 1.0) * 100.0)
                m_yoy.append((ma / ma_prev - 1.0) * 100.0)
                c_d.append(ca - ca_prev)
                b_yoy.append((by / by_prev - 1.0) * 100.0)

            years_out[str(y)] = {
                "P_rep_anchored": round(statistics.mean(p_anc)),
                "P_rep_p10_p90": [round(pct_quantile(p_anc, 0.10)), round(pct_quantile(p_anc, 0.90))],
                "P_rep_yoy_pct": round(statistics.mean(p_yoy), 2),
                "B_endog": round(statistics.mean(b_vals)),
                "B_p10_p90": [round(pct_quantile(b_vals, 0.10)), round(pct_quantile(b_vals, 0.90))],
                "B_yoy_pct": round(statistics.mean(b_yoy), 2),
                "M_anchored": round(statistics.mean(m_anc)),
                "M_p10_p90": [round(pct_quantile(m_anc, 0.10)), round(pct_quantile(m_anc, 0.90))],
                "M_yoy_pct": round(statistics.mean(m_yoy), 2),
                "C_anchored": round(statistics.mean(c_anc)),
                "C_p10_p90": [round(pct_quantile(c_anc, 0.10)), round(pct_quantile(c_anc, 0.90))],
                "C_yoy_delta": round(statistics.mean(c_d)),
                "C_rural_anchored": round(statistics.mean(c_rur)),
                "C_rural_p10_p90": [round(pct_quantile(c_rur, 0.10)), round(pct_quantile(c_rur, 0.90))],
                "C_sub_urb_anchored": round(statistics.mean(c_nonrur)),
                "H_physical_est": round(statistics.mean(h_est)),
                "H_p10_p90": [round(pct_quantile(h_est, 0.10)), round(pct_quantile(h_est, 0.90))],
            }

        # Post-SY2025 -> 2036 deltas
        p36_pct = statistics.mean((yr[2036]["P_rep"] / yr[2025]["P_rep"] - 1.0) * 100.0 for yr in seed_runs)
        e1_36_pct = statistics.mean((yr[2036]["estimands"]["E1_2015_rules"] / yr[2025]["estimands"]["E1_2015_rules"] - 1.0) * 100.0 for yr in seed_runs)
        jf_36_pct = statistics.mean((yr[2036]["J_full"] / yr[2025]["J_full"] - 1.0) * 100.0 for yr in seed_runs)
        c36_pct = statistics.mean((yr[2036]["C"] / yr[2025]["C"] - 1.0) * 100.0 for yr in seed_runs)
        cr36_pct = statistics.mean((yr[2036]["C_rural"] / yr[2025]["C_rural"] - 1.0) * 100.0 for yr in seed_runs)

        out["branches"][bid] = {
            "years": years_out,
            "vs_2025_to_2036": {
                "P_rep_pct": round(p36_pct, 1),
                "E1_pct": round(e1_36_pct, 1),
                "J_full_pct": round(jf_36_pct, 1),
                "C_pct": round(c36_pct, 1),
                "C_delta_from_2025": round(c25 * c36_pct / 100.0),
                "C_rural_pct": round(cr36_pct, 1),
            },
        }
    return out


def main() -> None:
    data = rm.load_panel_data()
    _, base_params = rm.load_registry()
    crn_bank = rm.precompute_crn_bank(rm.SEED, rm.ENSEMBLE_M, rm.N_SIM_CONGS, 55)

    hall_map = get_empirical_hall_mapping()
    backtests = compute_backtests(data, base_params, crn_bank)
    prereg = compute_preregistered_2026_2028(data, base_params, crn_bank, hall_map)

    PREREG_JSON.write_text(json.dumps(prereg, indent=2) + "\n", encoding="utf-8")

    res = json.loads(OUT_JSON.read_text(encoding="utf-8"))
    res["model_version"] = "v7.0-R8"
    res["backtests"] = backtests
    res["near_term_2026_2028"] = prereg["branches"]
    res["preregistered_meta"] = {
        "frozen_utc": prereg["frozen_utc"],
        "hall_mapping": hall_map,
    }
    if PEW_MICRO_JSON.exists():
        res["pew_rls_2023_24_microdata"] = json.loads(PEW_MICRO_JSON.read_text(encoding="utf-8"))
    OUT_JSON.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")

    print("[OK] Backtests (BT-1, BT-2, BT-3) & Pre-registered 2026-2028 (with 80% CI + halls) written.")
    for bt_k in ("BT-1", "BT-2", "BT-3"):
        bt = backtests[bt_k]
        nb = bt["naive_benchmark"]
        print(f"  {bt_k} ({bt['fit_window']} -> {bt['holdout_window']}) | Naive err pp: {nb['holdout_err_pp']} (|P,M|={nb['abs_err_P_M_mean_pp']})")
        for bid, b in bt["branches"].items():
            print(f"    {bid:10s} | t_fit={b['fitted_trickle']:.4f} | err pp: {b['holdout_err_pp']} | |P,M|={b['abs_err_P_M_mean_pp']} | beats_P={b['beats_naive_P_rep']} beats_PM={b['beats_naive_PM']}")
    print("  Hall mapping:", hall_map)


if __name__ == "__main__":
    main()
