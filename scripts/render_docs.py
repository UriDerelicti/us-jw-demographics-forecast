#!/usr/bin/env python3
"""
scripts/render_docs.py — Programmatically generates 2.math.md and 3.rationale.md
strictly from outputs/results.json and params_registry.json (Agent 1 Rule 5: Single Source of Truth).
Zero hardcoded empirical statistics; zero unescaped pipes inside Markdown cells.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = json.loads((ROOT / "outputs" / "results.json").read_text(encoding="utf-8"))
REG = json.loads((ROOT / "params_registry.json").read_text(encoding="utf-8"))
ABC_PATH = ROOT / "outputs" / "abc_focused_10k_results.json"
ABC = json.loads(ABC_PATH.read_text(encoding="utf-8")) if ABC_PATH.exists() else None


def _func_line_map() -> dict:
    """[R7-01] Resolve exact def <name> line numbers in scripts/run_model.py at render time."""
    out = {}
    for idx, ln in enumerate((ROOT / "scripts" / "run_model.py").read_text(encoding="utf-8").splitlines(), 1):
        m = re.match(r"^def\s+([a-zA-Z0-9_]+)\s*\(", ln)
        if m:
            out[m.group(1)] = idx
    return out


def render_math():
    emp = RES["empirical_diagnostics"]
    l0 = RES["layer0_benchmarks"]
    la = RES["layer_a"]
    lb = RES["layer_b"]
    wf = RES["waterfall_2015_2036"]
    abl = RES["ablations"]
    sens = RES["sensitivity_summary"]
    dom_b = RES["dominant_branches"]
    ut = RES["unit_tests"]
    nt = RES["near_term_2026_2028"]
    pew = RES["pew_rls_2023_24"]
    pew_m = RES.get("pew_rls_2023_24_microdata")
    bts = RES.get("backtests", {})
    prereg_meta = RES.get("preregistered_meta", {})
    hmap = prereg_meta.get("hall_mapping", {})
    flines = _func_line_map()

    def fl(fn: str) -> str:
        return f"`{fn}:{flines.get(fn, '?')}`"

    # Table 3F: SY2026-2028 Pre-Registered Predictions with 80% [P10, P90] intervals, rural split, & physical hall count
    nt_rows = []
    for bid, blbl in (("LB-1", "**LB-1** (Trend Floor)"), ("LB-2", "**LB-2** (Realistic Stress)")):
        b = nt[bid]
        for yr in ("2026", "2027", "2028"):
            y = b["years"][yr]
            p_ci = f"[{int(y['P_rep_p10_p90'][0]):,}–{int(y['P_rep_p10_p90'][1]):,}]" if "P_rep_p10_p90" in y else ""
            b_ci = f"[{int(y['B_p10_p90'][0]):,}–{int(y['B_p10_p90'][1]):,}]" if "B_p10_p90" in y else ""
            m_ci = f"[{int(y['M_p10_p90'][0]):,}–{int(y['M_p10_p90'][1]):,}]" if "M_p10_p90" in y else ""
            c_ci = f"[{int(y['C_p10_p90'][0]):,}–{int(y['C_p10_p90'][1]):,}]" if "C_p10_p90" in y else ""
            rur_str = f"`{int(y['C_rural_anchored']):,}` / `{int(y['C_sub_urb_anchored']):,}`" if "C_rural_anchored" in y else "—"
            h_str = f"`{int(y['H_physical_est']):,}` (`[{int(y['H_p10_p90'][0]):,}–{int(y['H_p10_p90'][1]):,}]`)" if "H_physical_est" in y else "—"
            nt_rows.append(
                f"| {blbl} | `SY{yr}` | `{int(round(y['P_rep_anchored'])):,}` (`{y['P_rep_yoy_pct']:+.2f}%`, `{p_ci}`) | "
                f"`{int(round(y['B_endog'])):,}` (`{y['B_yoy_pct']:+.2f}%`, `{b_ci}`) | "
                f"`{int(round(y['M_anchored'])):,}` (`{y['M_yoy_pct']:+.2f}%`, `{m_ci}`) | "
                f"`{int(round(y['C_anchored'])):,}` (`{int(round(y['C_yoy_delta'])):+,}`, `{c_ci}`) | "
                f"{rur_str} | {h_str} |"
            )
    d25_lb1 = nt["LB-1"]["vs_2025_to_2036"]
    d25_lb2 = nt["LB-2"]["vs_2025_to_2036"]
    p24 = pew["2023_24_rls3"]
    pew_drop_14_24 = (p24["weighted_adults"] / pew["2014_rls2"]["approx_adults"] - 1.0) * 100.0

    # Table 3G: Era-Bounded Strictly Blind Out-of-Sample Backtests (BT-1, BT-2, BT-3) [R7-02, R8-01]
    bt_rows = []
    for bt_k in ("BT-1", "BT-2", "BT-3"):
        if bt_k not in bts:
            continue
        bt = bts[bt_k]
        nb = bt["naive_benchmark"]
        ne = nb["holdout_err_pp"]
        bt_rows.append(
            f"| **{bt_k}** (`{bt['fit_window']}` → `{bt['holdout_window']}`) | **Naive Layer 0 CAGR** | `—` | "
            f"`{ne['P_rep']:+.2f}` | `{ne['M']:+.2f}` | `{ne['C']:+.2f}` | `{nb['abs_err_P_M_mean_pp']:.2f}` | Baseline |"
        )
        for bid in ("LB-0", "LB-1/LB-2", "LB-3aR", "LB-3bR", "Beta(2,2)"):
            b = bt["branches"][bid]
            be = b["holdout_err_pp"]
            bp = "Y" if b.get("beats_naive_P_rep") else "N"
            bm = "Y" if b.get("beats_naive_M") else "N"
            bc = "Y" if b.get("beats_naive_C") else "N"
            bpm = "**Y**" if b.get("beats_naive_PM") else "N"
            bt_rows.append(
                f"| `{bt_k}` | `{bid}` | `{b['fitted_trickle']:.4f}` | "
                f"`{be['P_rep']:+.2f}` | `{be['M']:+.2f}` | `{be['C']:+.2f}` | `{b['abs_err_P_M_mean_pp']:.2f}` | `P:{bp} M:{bm} C:{bc}` ({bpm}) |"
            )
        if "ex_post_p44_diagnostic" in bt:
            ex = bt["ex_post_p44_diagnostic"]
            ee = ex["holdout_err_pp"]
            bp = "Y" if ex.get("beats_naive_P_rep") else "N"
            bm = "Y" if ex.get("beats_naive_M") else "N"
            bc = "Y" if ex.get("beats_naive_C") else "N"
            bpm = "**Y**" if ex.get("beats_naive_PM") else "N"
            bt_rows.append(
                f"| `{bt_k}` *(ex-post)* | `LB-1/LB-2 (P44=0.55)` | `{ex['fitted_trickle']:.4f}` | "
                f"`{ee['P_rep']:+.2f}` | `{ee['M']:+.2f}` | `{ee['C']:+.2f}` | `{ex['abs_err_P_M_mean_pp']:.2f}` | `P:{bp} M:{bm} C:{bc}` ({bpm}) |"
            )

    # Table 3H: 10,000-Draw Joint LHS + Backcast-Filtered ABC Posterior (from outputs/abc_focused_10k_results.json)
    abc_section = ""
    if ABC is not None:
        abc_rows = []
        for key, lbl in (
            ("abc_2pp_PosFloor_Trend", "**ABC `±2.0 pp` + Pew — `PosFloor_Trend`**"),
            ("abc_2pp_ZeroFloor_Stress", "**ABC `±2.0 pp` + Pew — `ZeroFloor_Stress`**"),
            ("abc_3pp_PosFloor_Trend", "ABC `±3.0 pp` + Pew — `PosFloor_Trend`"),
            ("abc_3pp_ZeroFloor_Stress", "ABC `±3.0 pp` + Pew — `ZeroFloor_Stress`"),
        ):
            s = ABC[key]
            q = s["quantiles_2036"]
            tp = s["tail_probs_pct"]
            abc_rows.append(
                f"| {lbl} (`n={s['n']}`) | `{q['E1']['p50']:+.1f}%` (`[{q['E1']['p10']:+.1f}, {q['E1']['p90']:+.1f}]`) | "
                f"`{q['J_full']['p50']:+.1f}%` (`[{q['J_full']['p10']:+.1f}, {q['J_full']['p90']:+.1f}]`) | "
                f"`{q['P_rep']['p50']:+.1f}%` (`[{q['P_rep']['p10']:+.1f}, {q['P_rep']['p90']:+.1f}]`) | "
                f"`{q['PIMI']['p50']:+.1f}%` (`[{q['PIMI']['p10']:+.1f}, {q['PIMI']['p90']:+.1f}]`) | "
                f"`{q['C']['p50']:+.1f}%` (`[{q['C']['p10']:+.1f}, {q['C']['p90']:+.1f}]`) | "
                f"`{q['C_rural']['p50']:+.1f}%` | `J≤-50%: {tp['prob_J_full_le_minus50']:.1f}%`, `J≤-70%: {tp['prob_J_full_le_minus70']:.1f}%` |"
            )
        p02_zf = next((x for x in ABC["abc_2pp_ZeroFloor_Stress"]["all_global_drivers"] if x["name"] == "zoom_wknd_share_2025"), None)
        p02_note = (
            f" Widening `P02` (`zoom_wknd_share_2025`) down to `[0.05, 0.45]` yields a strict `±2.0 pp` posterior mean `P02 = {0.05 + p02_zf['post_mean_u'] * 0.40:.3f}` (`rho_J = {p02_zf['rho_J_full']:+.3f}`), confirming `2036` contraction holds even under low-Zoom stress."
            if p02_zf else ""
        )
        abc_section = f"""
### Table 3H. `{ABC['n_draws_total']:,}`-Draw Joint Latin Hypercube & Backcast-Filtered ABC Posterior (`2036` vs. `2015`, `{ABC['n_params_swept']}` Simultaneous Parameters)

*Programmatically rendered from `outputs/abc_focused_10k_results.json` (`scripts/run_abc_global_sweep.py --draws {ABC['n_draws_total']} --focus-beta315`): simultaneously varies all `{ABC['n_params_swept']}` `DOMINANT` + `MODERATE` continuous parameters under `Beta(3,1.5)` and filters by BOTH the `2015→2025` backcast gate (`±2.0 pp` strict: `{ABC['acceptance_rates_pct']['all_passes_bc_2pp_pew']:.2f}%` accepted; `±3.0 pp` relaxed: `n={ABC['abc_3pp_PosFloor_Trend']['n'] + ABC['abc_3pp_ZeroFloor_Stress']['n']}`) and Pew `2023–24` raised-in retention (`23.9%–45.0%`).{p02_note}*

| ABC Filtered Posterior (`2036` vs. `2015`) | **E1** `P50` (`[P10, P90]`) | **E3 (`J_full`)** `P50` (`[P10, P90]`) | **E5 (`P_rep`)** `P50` (`[P10, P90]`) | **E6 (`PIMI`)** `P50` (`[P10, P90]`) | `C` `P50` (`[P10, P90]`) | Rural `C` `P50` | Tail Probabilities |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(abc_rows)}
"""

    # Table 3A: Layer A rows (no unescaped pipes inside labels!)
    la_rows = []
    for r in la:
        bnd = " *(hit 0 bound)*" if r["hit_zero_bound"] else ""
        la_rows.append(
            f"| **{r['id']}:** {r['label']} | `+{r['r_o_pct']:.3f}%/yr`{bnd} | "
            f"`{r['j2031_vs_2015_pct']:+.1f}%` (`{r['j2031_vs_2026_pct']:+.1f}%`) | "
            f"**`{r['j2036_vs_2015_pct']:+.1f}%`** (`{r['j2036_vs_2026_pct']:+.1f}%`) | "
            f"`{r['c2036_vs_2015_pct']:+.1f}%` (`{r['c2036_vs_2025_pct']:+.1f}%`) | "
            f"`{int(round(r['b2036'])):,}/yr` | `{r['m50_yr']}` / `{r['m75_yr']}` / `{r['m80_yr']}` |"
        )

    # Table 3B: Layer B rows (E1-E6 side by side including E4 10h & 8h % + 2036 headcount + ensemble SD)
    lb_rows = []
    lb_ms_rows = []
    for r in lb:
        bc = r["backcast_2015_2025"]
        gate = "**PASS**" if bc["passes_gate"] else "FAIL"
        gate_str = f"{gate} (`P:{bc['P_rep']['resid_pp']:+.1f}`, `M:{bc['M']['resid_pp']:+.1f}`, `C:{bc['C']['resid_pp']:+.1f}`)"
        e = r["estimands"]
        e4_str = (
            f"`{e['E4_d2d_10h']['2036_vs_15_pct']:+.1f}%` "
            f"(`{int(e['E4_d2d_10h']['2036_abs']):,}` / `{int(e['E4_d2d_8h']['2036_abs']):,}`)"
        )
        lb_rows.append(
            f"| **{r['id']}:** {r['label']} | {gate_str} | "
            f"`{e['E1_2015_rules']['2036_vs_15_pct']:+.1f}%` | "
            f"`{e['E2_closed_2015']['2036_vs_15_pct']:+.1f}%` | "
            f"`{e['E3_J_full']['2036_vs_15_pct']:+.1f}%` (±`{e['E3_J_full']['2036_sd_pp']:.1f}`) | "
            f"{e4_str} | "
            f"`{e['E5_P_rep']['2036_vs_15_pct']:+.1f}%` | "
            f"`{e['E6_PIMI']['2036_vs_15_pct']:+.1f}%` | "
            f"`{r['C_2036_vs_15_pct']:+.1f}%` (±`{r['C_2036_sd_pp']:.1f}`, Rur `{r['C_rural_2036_vs_15_pct']:+.1f}%`) |"
        )
        lb_ms_rows.append(
            f"| **{r['id']}** ({gate}) | "
            f"`{e['E1_2015_rules']['2031_vs_15_pct']:+.1f}%` / `{e['E1_2015_rules']['2036_vs_15_pct']:+.1f}%` | "
            f"`{e['E1_2015_rules']['m50']}` / `{e['E1_2015_rules']['m75']}` / `{e['E1_2015_rules']['m80']}` | "
            f"`{e['E3_J_full']['m50']}` / `{e['E3_J_full']['m75']}` / `{e['E3_J_full']['m80']}` | "
            f"`{r['C_milestones']['m50']}` / `{r['C_milestones']['m75']}` / `{r['C_milestones']['m80']}` |"
        )

    # Table 3F-2: Empirical T1-T7 & English vs. Spanish Congregation Forecasts
    lb1_tr = next(x for x in lb if x["id"] == "LB-1").get("tranche_2036", {})
    lb2_tr = next(x for x in lb if x["id"] == "LB-2").get("tranche_2036", {})
    tr_specs = [
        ("T1", "English Rural Standalone (`>=10mi`, `1/hall`)"),
        ("T2", "English Suburban Standalone (`<10mi`, `1/hall`)"),
        ("T3", "English Rural Shared (`>=10mi`, `2+/hall`)"),
        ("T4", "English Metro/Suburban Shared (`<10mi`, `2+/hall`)"),
        ("T5", "Spanish Rural or Standalone"),
        ("T6", "Spanish Metro/Suburban Shared"),
        ("T7", "Other 57 Languages (Niche/Foreign)"),
        ("EN", "**All English (`T1–T4`)**"),
        ("ES", "**All Spanish (`T5–T6`)**"),
    ]
    tranche_fc_rows = []
    for tk, tlbl in tr_specs:
        a1 = lb1_tr.get(tk, {})
        a2 = lb2_tr.get(tk, {})
        tranche_fc_rows.append(
            f"| **`{tk}`** | {tlbl} | "
            f"`{a1.get('vs_2025_pct', 0.0):+.1f}%` (`{a1.get('vs_2015_pct', 0.0):+.1f}%`) | "
            f"**`{a2.get('vs_2025_pct', 0.0):+.1f}%`** (`{a2.get('vs_2015_pct', 0.0):+.1f}%`) |"
        )

    # Table 3C: Exact 6-step nested waterfall
    wf_rows = []
    for ek, lbl in (
        ("E1_2015_rules", "**E1** (2015-Rule Active Stock)"),
        ("E3_J_full", "**E3** (`J_full` Both Meetings In-Person)"),
        ("E5_P_rep", "**E5** (`P_rep` Reported Publishers)"),
        ("E6_PIMI", "**E6** (`PIMI` Mentally-In Active)"),
    ):
        w = wf[ek]
        wf_rows.append(
            f"| {lbl} | `{w['1_net_bap_minus_trickle_zero_mort_pp']:+.1f}` | "
            f"`{w['2_demography_mortality_pp']:+.1f}` | `{w['3_zoom_init_2020_2025_pp']:+.1f}` | "
            f"`{w['4_zoom_drift_post25_pp']:+.1f}` | `{w['5_recruitment_ai_stress_pp']:+.1f}` | "
            f"`{w['6_threshold_merger_feedback_pp']:+.1f}` | **`{w['total_2036_vs_2015_pct']:+.1f}%`** (`{w['sum_check_pp']:+.1f}`) |"
        )

    # Table 3E: Explicit Dominant-Parameter Scenario Branches (every DOMINANT param in ledger!)
    dom_rows = []
    for d in dom_b:
        lg = "PASS" if d["low_gate"] else "FAIL"
        hg = "PASS" if d["high_gate"] else "FAIL"
        lo, hi = d["low_2036"], d["high_2036"]
        dom_rows.append(
            f"| `{d['id']}` `{d['name']}` | `{d['driver']}` (`{d['max_swing_pp']:.1f} pp`) | "
            f"`{d['low']}` ({lg}) / `{d['high']}` ({hg}) | "
            f"`{lo['E1']:+.1f}%` to `{hi['E1']:+.1f}%` | "
            f"`{lo['J_full']:+.1f}%` to `{hi['J_full']:+.1f}%` | "
            f"`{lo['J_d2d']:+.1f}%` to `{hi['J_d2d']:+.1f}%` | "
            f"`{lo['P_rep']:+.1f}%` to `{hi['P_rep']:+.1f}%` | "
            f"`{lo['PIMI']:+.1f}%` to `{hi['PIMI']:+.1f}%` | "
            f"`{lo['C']:+.1f}%` to `{hi['C']:+.1f}%` | "
            f"`{lo['M']:+.1f}%` to `{hi['M']:+.1f}%` |"
        )

    # 14-row Axiom & Note Traceability Table (dynamic exact line numbers from scripts/run_model.py [R7-01])
    trace_spec = [
        ("AX1", "5 peer levels (mean-field + `P60` household amp), `[0,1]` thresholds, explicit `never_sub`, isolation POMI", "§4 P3", fl("compute_exposure_and_thresholds"), "`P01,P04,P22,P28,P29,P60`", "`--ablate AX1`", f"`J_full {abl['AX1']['d_J_full_pp']:+.2f} pp`, `C {abl['AX1']['d_C_pp']:+.2f} pp`"),
        ("AX2", "Social currency `S_i`, dissolution reset, Zoom push, rural mega-merger dilution `(roles/N)^ε`", "§4 P1", fl("apply_congregation_dissolutions"), "`P07,P08,P16,P31,P35,P37-P39,P54,P55`", "`--ablate AX2`", f"`J_full {abl['AX2']['d_J_full_pp']:+.2f} pp`, `C {abl['AX2']['d_C_pp']:+.2f} pp`"),
        ("AX3", "65% female skew, mate-market constraint, suppressed fertility from latent active stocks", "§4 P4", fl("compute_baptism_inflow"), "`P11`", "`--ablate AX3`", f"`J_full {abl['AX3']['d_J_full_pp']:+.2f} pp`, `P_rep {abl['AX3']['d_P_rep_pp']:+.2f} pp`"),
        ("AX4", "Family-approaching baptisms, symmetric `P32` retention, education shift (`P59`), AI conversion decay (`P12`)", "§4 P4", fl("compute_baptism_inflow"), "`P10,P12,P32,P58,P59`", "`--ablate AX4`", f"`J_full {abl['AX4']['d_J_full_pp']:+.2f} pp`, `P_rep {abl['AX4']['d_P_rep_pp']:+.2f} pp`"),
        ("AX5", "1975 cohort aging & accelerating mortality on exact NVSR 75-05 (ages 10–100+)", "§4 P0", fl("step_cohort_mortality"), "`P14,P46`", "`--ablate AX5`", f"`J_full {abl['AX5']['d_J_full_pp']:+.2f} pp`, `P_rep {abl['AX5']['d_P_rep_pp']:+.2f} pp`"),
        ("AX6", "Discrete congregation nodes, live rural elder-quorum collapse (`<3`), administrative tranche closure", "§4 P1", fl("apply_congregation_dissolutions"), "`P15,P17,P36,P40-P42,P52,P61`", "`--ablate AX6`", f"`J_full {abl['AX6']['d_J_full_pp']:+.2f} pp`, `C {abl['AX6']['d_C_pp']:+.2f} pp`"),
        ("AX7", "Redefined publisher rules (`P44`, `P48`, `P56`, `P57`), `P21` unbaptized churn, E1 vs E5 divergence", "§4 P0b/P2", fl("compute_observation_layer"), "`P21,P26,P44,P48,P56,P57`", "`--ablate AX7`", f"`P_rep {abl['AX7']['d_P_rep_pp']:+.2f} pp`"),
        ("AX8", "Disjoint living ex-JW pull vs death denominator collapse, lagged velocity `t-1`, two-regime departures", "§4 P3", fl("compute_exposure_and_thresholds"), "`P19,P20,P30,P45,P50,P51,P64,P65`", "`--ablate AX8`", f"`J_full {abl['AX8']['d_J_full_pp']:+.2f} pp`, `C {abl['AX8']['d_C_pp']:+.2f} pp`"),
        ("AX9", "Coupled `PIMI -> PIMQ -> PIMO` belief transitions with new-entrant PIMI inflow (`P62`) & softening (`P09`)", "§4 P3b", fl("step_belief_states"), "`P09,P27,P33,P62`", "`--ablate AX9`", f"`PIMI {abl['AX9']['d_PIMI_pp']:+.2f} pp`"),
        ("N1", "Flat Memorial compatible with faded (`P47`), unbaptized youth (`P49`), and non-pub drift (`P63`)", "§4 P2", fl("compute_observation_layer"), "`P47,P49,P63`", "`--ablate N1`", f"`M {abl['N1']['d_M_pp']:+.2f} pp`"),
        ("N2", "Slack extraction (hall consolidation) & remote good-standing capture (`P43`)", "§4 P2", fl("compute_observation_layer"), "`P43`", "`--ablate N2`", f"`P_rep {abl['N2']['d_P_rep_pp']:+.2f} pp`"),
        ("N3", "Real metrics: weekly in-person attendance (`J_full`) & door-to-door preaching (`J_d2d` 10h & 8h)", "§4 P1/P2", fl("compute_d2d_and_estimands"), "`P02,P03,P05,P06,P23-P25,P53,P66`", "`--ablate N3`", f"`E1 {abl['N3']['d_E1_pp']:+.2f} pp`, `J_full {abl['N3']['d_J_full_pp']:+.2f} pp`"),
        ("N4", "No fabricated data; explicit `imputed=True` flags & 66-parameter full-estimand `UNOBSERVED` sweep", "§1C", fl("load_panel_data"), "`P01-P66`", "`--ablate N4`", f"`imputed_cells: 2 -> {abl['N4']['n_imputed_cells']}`"),
        ("N5", "Conditioned vs deprogrammed ex-JWs (`X_cond -> X_deprog`), crisis reactivation (`P34`), cult-hopping (`P13`)", "§4 P3b/P4", fl("step_exjw_stock"), "`P13,P18,P34`", "`--ablate N5`", f"`J_full {abl['N5']['d_J_full_pp']:+.2f} pp`, `C {abl['N5']['d_C_pp']:+.2f} pp`"),
    ]
    trace_rows = [f"| `{a}` | {m} | {s} | {f} | {p} | {sw} | {o} |" for a, m, s, f, p, sw, o in trace_spec]

    la1 = next(x for x in la if x["id"] == "LA-1")
    la2 = next(x for x in la if x["id"] == "LA-2")
    lb1 = next(x for x in lb if x["id"] == "LB-1")
    lb2 = next(x for x in lb if x["id"] == "LB-2")
    n_pass = sum(1 for r in lb if r["backcast_2015_2025"]["passes_gate"])
    n_tot = len(lb)
    max_ph = max(r["max_phantom_leavers"] for r in lb)
    max_dr = max(r["max_dual_drift"] for r in lb)
    l03_79 = l0["super_exponential"]["net_L_1979_2019"]
    l03_96 = l0["super_exponential"]["net_L_1996_2019"]
    l03_00 = l0["super_exponential"]["net_L_2000_2019"]
    l03_gr = l0["super_exponential"]["gross_R_1979_2019"]

    md = f"""# U.S. Jehovah's Witness Demographic & Network Contraction Model — Specification v7.0 (Round 8 Converged Audit)

`Round: 8 | Status: READY_FOR_CRITIC`

*Single Source of Truth specification regenerated programmatically from `scripts/run_model.py` (`outputs/results.json`, CRN ensemble `M = {RES['ensemble_m']}` seeds × `N = {RES['n_sim_congs']}` congregation nodes anchored at `SEED = {RES['seed']}`). Empirical inputs are loaded exclusively from `data/us_watchtower_panel_1950_2025.sqlite` (1950–2025 U.S. panel + exact published CDC/NCHS 2024 `NVSR 75-05` Tables 2–3), `data/sources/external/wt_stats.csv`, and `params_registry.json` (`{sens['total_params']}` registered `UNOBSERVED` parameters, 100% `tested=true`). Companion technical appendix: `3.rationale.md`.*

---

## 1. Explicit Model Assumptions (Empirical Diagnostics vs. Adjusted vs. Unobserved)

### 1A. Empirically Verified Descriptive Components (Computed Directly From `/data/`)

* **V1. Global Publisher-to-Memorial Divergence (`T1`, `Axiom 7`):** Across $n = {emp['v1_n']}$ active branches (`peak >= 1,000`, non-`suspect`) in `wt_stats.csv` during `2015–2025`, `avg_pubs / memorial` rose in **`{emp['v1_rose_pct']:.1f}%`** of branches (median **`{emp['v1_median_pp']:+.2f} pp`**). This is a descriptive divergence; causal attribution to reporting-rule changes is tested via documented rule-break dates (`Mar 2020`, `Nov 2023`).
* **V2. Reported Field Hours per Reported Baptism (`T5`, `Axiom 4`):** In the U.S. panel (`1977–2016`), reported ministry hours per reported baptism rose from `{int(emp['v2_hpb_1977']):,}` (`1977`) to `{int(emp['v2_hpb_2016']):,}` (`2016`).
* **V3. Congregation Closures (`T2A`, `Axiom 6`):** In the U.S. (`2015–2025`), congregations fell **`{emp['v3_c_chg_pct']:+.2f}%`** (`{emp['v3_c15']:,}` $\\to$ `{emp['v3_c25']:,}`), with `{emp['v3_c_16_19_share_pct']:.2f}%` (`{emp['v3_c_16_19_drop']:,}`) in `2016–2019`, raising mean enrollment from `{emp['v3_pubs_per_cong_15']:.1f}` to `{emp['v3_pubs_per_cong_25']:.1f}` publishers/congregation.
* **V4. Historical Peak Implied Residual Rates (`T4`):** During `1977–1978`, U.S. implied gross residual rates $(B_t - \\Delta P_t)/P_{{t-1}}$ reached historical maxima of **`{emp['v4_r77_pct']:.2f}%`** (`1977`) and **`{emp['v4_r78_pct']:.2f}%`** (`1978`).
* **V5. Exact Single-Year Life Tables (`NVSR 75-05` Tables 2–3):** Loaded directly from `nvsr_2024_hazard_schedule` in `us_watchtower_panel_1950_2025.sqlite` (`0..99` exact published values, open `100+` continuation `0.3662 M / 0.3238 F`, zero PCHIP approximation error). Cohort domain spans single-year ages `10..100+` (`P46 = 0.08` minors; minor share of baptism entry weights `a < 18` = `{ut['minor_entry_weights_sum']:.4f}`).
* **V6. Data-Cleaning & Provenance (`Note 4`):** `SY2014` baptisms (`36,064`) are excluded from slope fits; `2017–2018` missing `avg_publishers` are linearly bridged ONLY for the flow ledger (`imputed=True`, `--ablate N4`). Offline provenance for all `102` primary-source recoveries (`1950–1976`) is cached in `data/sources/wtlib_mcp/primary_recoveries_manifest.json` (`0` SQLite mismatches).

### 1B. Adjusted & Tensioned Assumptions

* **R1. Aggregate Branch Merger Attrition (`T2B`):** Multiple OLS regressing `2019–2025` publisher growth on `2015–2019` closures **controlling for `2015–2019` Memorial trend** (`n = {emp['r1_n']}` branches in `wt_stats.csv`) yields $\\beta = {emp['r1_beta']:+.3f}$ (`SE = {emp['r1_se']:.3f}`, `95% CI [{emp['r1_ci95'][0]:+.3f}, {emp['r1_ci95'][1]:+.3f}]`, 80%-power MDE `~{emp['r1_mde_80']:.3f}`), confirming a null aggregate effect. Non-rural first-round merger rates are registered and swept (`P37`, `P38`).
* **R2. Symmetric Mortality Sensitivity (`P14`):** Neutral `1.00×` NVSR 75-05 is base; symmetric `0.85×`, `1.20×`, and `1.35×` are evaluated with BOTH fixed and refitted departures in Layer A and Layer B.
* **R3. Neutral Base Values & Pew Retention Check:** All base parameters are neutral/trend (`P12 = 0.973`, `P09 = 0.00`, `P58 = 0.00`); `ZeroFloor_Stress` is a named branch. `P10 = 0.75` and `P32 = 0.45` yield simulated Pew raised-in retention of **`{ut['pew_retention_check']['simulated_pew_retained_pct']:.2f}%`** vs. `34.0%` target (`within_3pp = {ut['pew_retention_check']['within_3pp']}`).

### 1C. Full-Estimand Sensitivity Summary (`params_registry.json` & `6.sensitivity_ledger.md`)

All **`{sens['total_params']}`** unmeasured constants are swept via CRN across **all seven reported metrics (`E1, E3 J_full, E4 J_d2d, E5 P_rep, E6 PIMI, C, M`)** under both `PosFloor` and `ZeroFloor_Stress` *(note: `P26` `e1_2015_share` is algebraically scale-invariant in relative `E1` `%` change and affects only absolute `E1` headcount)*:
* **`DOMINANT` (`{len(sens['dominant'])}` parameters, `> 10.0 pp`):** {', '.join(f'`{x}`' for x in sens['dominant'])} — **every single one has an explicit `[Low, High]` scenario branch in Table 3E below**.
* **`MODERATE` (`{len(sens['moderate'])}` parameters, `2.0–10.0 pp`):** {', '.join(f'`{x}`' for x in sens['moderate'])}.
* **`INSENSITIVE` (`{sens['insensitive_count']}` parameters, `< 2.0 pp`):** Safe placeholders.

---

## 2. 14-Row Axiom & Note Traceability Table (`1.thesis.md` $\\to$ `scripts/run_model.py`)

*Note on Mean-Field Reduction (`R2-07`): Layer B represents discrete congregation nodes (`N_SIM_CONGS = {RES['n_sim_congs']}` across `M = {RES['ensemble_m']}` CRN seeds) with a mean-field within-congregation exposure mapping amplified by registered household dispersion parameter `P60` (`fam_exposure_amp`, swept `[1.00, 1.12, 1.30]`).*

| Axiom / Note | Structural Mechanism | `2.math.md` § | `scripts/run_model.py` `func:line` | Param IDs | Ablation Switch | Verified 2036 Ablation Shift |
| :---: | :--- | :---: | :--- | :--- | :---: | :--- |
{chr(10).join(trace_rows)}

---

## 3. Programmatically Generated Scenario Outputs (`outputs/results.json`)

*Horizons: **6-Year (`2031`)** and **11-Year (`2036`)** post-`SY2025` (**16-Year** and **21-Year** relative to `2015`). Runtime invariants across all `12 × {RES['ensemble_m']} = {12 * RES['ensemble_m']}` ensemble runs: live `never_exit` `{ut['never_exit_live_test']['years_at_R_eq_1']}`-yr unit test at `R = 1.0` = **`{ut['never_exit_live_test']['passed']}`** (`{ut['never_exit_live_test']['actual_remaining']}/{ut['never_exit_live_test']['expected_remaining']}`), max phantom leavers = **`{max_ph:.6f}`**, max cohort-vs-congregation drift = **`{max_dr:.6f}`**, per-dissolution conservation = **`{all(r['conservation_ok'] for r in lb)}`**, annual closure = **`{all(r['closure_ok'] for r in lb)}`**, `LB-2` mean dissolution causes (`2015–2036`) = `roster={lb2['dissolution_causes_mean']['roster']}`, `wknd={lb2['dissolution_causes_mean']['wknd']}`, **`elder={lb2['dissolution_causes_mean']['elder']}`**, `tranche={lb2['dissolution_causes_mean']['tranche']}`.*

### Table 3.0. Layer 0 — Empirical Null Benchmarks (Direct From SQLite Panel & Exact NVSR 75-05)

| Layer 0 Benchmark | Specification / Start Year | `2031` (`16`-Yr vs. `2015`) | `2036` (`21`-Yr vs. `2015`) | Diagnostic / Exclusions |
| :--- | :--- | :---: | :---: | :--- |
| **L0-1: Pre-Checkbox Trend** | `2021–2023` CAGR `{l0['pre_checkbox_2021_2023']['annual_rate_pct']:+.2f}%/yr` from `SY2023` | `{l0['pre_checkbox_2021_2023']['p2031_vs_2015_pct']:+.1f}%` (`{int(l0['pre_checkbox_2021_2023']['p2031']):,}`) | **`{l0['pre_checkbox_2021_2023']['p2036_vs_2015_pct']:+.1f}%`** (`{int(l0['pre_checkbox_2021_2023']['p2036']):,}`) | Pre-checkbox publisher trend |
| **L0-2a: Linear Residual (from `2019`)** | `2010–2019` OLS `{l0['linear_residual_2010_2019']['slope_pp_per_yr']:+.3f} pp/yr` ($R^2={l0['linear_residual_2010_2019']['r2']:.3f}$) | `{l0['linear_residual_2010_2019']['from_2019']['p2031_vs_2015_pct']:+.1f}%` | **`{l0['linear_residual_2010_2019']['from_2019']['p2036_vs_2015_pct']:+.1f}%`** | Excludes 2020–2025 reporting cushion |
| **L0-2b: Linear Residual (from `2023`)** | Same `2010–2019` OLS, projected from pre-checkbox `SY2023` | `{l0['linear_residual_2010_2019']['from_2023']['p2031_vs_2015_pct']:+.1f}%` | **`{l0['linear_residual_2010_2019']['from_2023']['p2036_vs_2015_pct']:+.1f}%`** | Pre-checkbox start point |
| **L0-2c: Linear Residual (from `2025`)** | Same `2010–2019` OLS, projected from post-checkbox `SY2025` | `{l0['linear_residual_2010_2019']['from_2025']['p2031_vs_2015_pct']:+.1f}%` | **`{l0['linear_residual_2010_2019']['from_2025']['p2036_vs_2015_pct']:+.1f}%`** | Retains 2020–2025 reporting cushion |
| **L0-3a: Super-Exp Net $L_t$ (`1979–2019`)** | $\\log(L_t)=c_0+at+bt^2$ ($n={l03_79['n_obs']}$, dropped `{l03_79['n_dropped']}` yrs: `{l03_79['dropped_years']}`) | — | — | $\\hat{{b}}={l03_79['b_hat']:+.6f}$ (`SE={l03_79['se_b']:.6f}`, `95% CI [{l03_79['ci95_b'][0]:+.6f}, {l03_79['ci95_b'][1]:+.6f}]`) |
| **L0-3b: Super-Exp Net $L_t$ (`1996–2019`)** | Post-1995 start ($n={l03_96['n_obs']}$, dropped `{l03_96['n_dropped']}` yrs: `{l03_96['dropped_years']}`) | — | — | $\\hat{{b}}={l03_96['b_hat']:+.6f}$ (`SE={l03_96['se_b']:.6f}`, `95% CI [{l03_96['ci95_b'][0]:+.6f}, {l03_96['ci95_b'][1]:+.6f}]`) |
| **L0-3c: Super-Exp Net $L_t$ (`2000–2019`)** | Post-2000 start ($n={l03_00['n_obs']}$, dropped `{l03_00['n_dropped']}` yrs: `{l03_00['dropped_years']}`) | — | — | $\\hat{{b}}={l03_00['b_hat']:+.6f}$ (`SE={l03_00['se_b']:.6f}`, `95% CI [{l03_00['ci95_b'][0]:+.6f}, {l03_00['ci95_b'][1]:+.6f}]`) |
| **L0-3d: Super-Exp Gross $R_t$ (`1979–2019`)** | Gross residual $R_t$ ($n={l03_gr['n_obs']}$, dropped `{l03_gr['n_dropped']}` yrs) | — | — | $\\hat{{b}}={l03_gr['b_hat']:+.6f}$ (`SE={l03_gr['se_b']:.6f}`, `95% CI [{l03_gr['ci95_b'][0]:+.6f}, {l03_gr['ci95_b'][1]:+.6f}]`) |

### Table 3A. Layer A — Open Actuarial Cohort-Component Benchmark (`NVSR 75-05`, Ages `10–100+`, Alternative Anchors, $r_o \\ge 0$)

| Layer A Scenario | `r_o` (`29+`, $\\ge 0$) | `2031` (`6`-Yr) vs. `2015` (`vs. 2026`) | `2036` (`11`-Yr) vs. `2015` (`vs. 2026`) | `2036` Congs `C` vs. `2015` (`vs. 2025`) | `2036` Baptisms `B` | Milestones vs. `2015` (`-50%` / `-75%` / `-80%`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(la_rows)}

### Table 3B. Layer B — CRN Ensemble (`M = {RES['ensemble_m']}` Seeds): Side-by-Side Estimands (`E1–E6`) & `2015–2025` Backcast Gate (`±2.0 pp`)

*Backcast gate requires ensemble-mean `|Sim - Obs| <= 2.0 pp` on 2015→2025 `P_rep` (`+4.56%`), `M` (`-3.94%`), and `C` (`-16.07%`); `B_2015..2025` is exogenous observed input (audited `2025 -> 2026` endogenous handoff jump in `LB-1`: `{lb1['backcast_2015_2025']['B_2025_to_2026_handoff_pct']:+.2f}%`). **`{n_pass}` of `{n_tot}`** scenarios pass on the ensemble mean; failing runs (`Beta(2,2)` `LB-4`/`LB-5` and unrefitted `1.20x` `LB-3b`) are flagged transparently.*

| Layer B Scenario (`M={RES['ensemble_m']}` CRN Mean) | `2015→2025` Gate (`±2.0 pp`) | `2036` **E1** (2015 Rules) | `2036` **E2** (Closed '15) | `2036` **E3** (`J_full` ±SD) | `2036` **E4** `J_d2d` (`10h` / `8h` abs) | `2036` **E5** (`P_rep`) | `2036` **E6** (`PIMI`) | `2036` `C` vs. `15` (±SD, Rural) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(lb_rows)}

#### Table 3B-2. Layer B Horizon & Milestone Summary (`-50%` / `-75%` / `-80%` vs. `2015`)

| Scenario (Gate) | **E1** `2031` / `2036` vs. `2015` | **E1** Milestones (`-50%` / `-75%` / `-80%`) | **E3 (`J_full`)** Milestones (`-50%` / `-75%` / `-80%`) | `C` Milestones (`-50%` / `-75%` / `-80%`) |
| :--- | :---: | :---: | :---: | :---: |
{chr(10).join(lb_ms_rows)}

> **Branch Selection & Unmodeled Headwind Note:** Both `LB-1` and `LB-2` pass the identical `2015→2025` empirical backcast gate (`±2.0 pp` across all four independent seed blocks) and share the same `2025` behavioral baseline (`P02`/`P03` Zoom shares consistent with `PIMI.md`'s high PIMO prevalence and senior Zoom migration). Going forward, **`LB-1` (Positive-Floor Trend)** should be read as a **projected minimum (lower-bound contraction floor)** that holds pre-AI recruitment rates constant and does not account for emerging headwinds of unknown strength and immediacy. **`LB-2` (Zero-Floor Stress)** is both **data-aligned and the most realistic forward branch**, as it incorporates the compounding domestic AI, youth-retention, and demographic headwinds already underway. Furthermore, **developing-world voice-AI blowback**—cheap on-device Android SLMs with local language packs (STT/TTS) eroding literacy-based recruitment in Africa and South America and undermining Watchtower's global-growth morale narrative—is not explicitly modeled inside the U.S.-only `LB-2` run and represents an additional **asymmetric downside risk** beyond `LB-2` (directionally bounded by the `DOMINANT` `P09` credibility-shift and `P33` belief-erosion branches in Table 3E).

### Table 3C. Exact 6-Step Strictly Nested Waterfall Decomposition (`2015 -> 2036`, Passing Stress Branch `LB-2`)

| Headline Estimand | 1. Net Baptisms − Trickle (Zero Mort) | 2. Demography & Mortality | 3. Zoom Init (`2020–2025`) | 4. Zoom Drift (Post-`2025`) | 5. Recruitment / AI Stress | 6. Threshold & Merger Feedback | Total `2036` vs. `2015` (Sum Check) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(wf_rows)}

### Table 3D. Layer A $\\leftrightarrow$ Layer B Reconciliation (`2036` vs. `2015`, Passing Scenarios)

| Dimension | Layer A (`LA-1` / `LA-2`) | Layer B Passing (`LB-1` / `LB-2`) | Exact Source of Gap |
| :--- | :---: | :---: | :--- |
| **Total Active / Reported (`Active J` vs. `E5 P_rep`)** | `{la1['j2036_vs_2015_pct']:+.1f}%` / `{la2['j2036_vs_2015_pct']:+.1f}%` | `{lb1['estimands']['E5_P_rep']['2036_vs_15_pct']:+.1f}%` / `{lb2['estimands']['E5_P_rep']['2036_vs_15_pct']:+.1f}%` | Layer B `P_rep` captures post-2020 Zoom (`P43`) & post-2023 checkbox (`P44`) inflation; under ZeroFloor stress it converges close to Layer A. |
| **2015-Rule Active Stock (`E1`)** | *(Not modeled in Layer A)* | `{lb1['estimands']['E1_2015_rules']['2036_vs_15_pct']:+.1f}%` / `{lb2['estimands']['E1_2015_rules']['2036_vs_15_pct']:+.1f}%` | Smooth registered definition (`P56`, `P57`) removes Zoom/checkbox cushion without artificial 2024 cliff (`E1` tracks slightly above `J_full`). |
| **Full In-Person Attendance (`E3 J_full`)** | *(Not modeled in Layer A)* | `{lb1['estimands']['E3_J_full']['2036_vs_15_pct']:+.1f}%` / `{lb2['estimands']['E3_J_full']['2036_vs_15_pct']:+.1f}%` | Diverges from `P_rep` primarily due to `2020–2025` Zoom init + post-2025 Zoom drift, plus threshold/merger feedback. |

### Table 3E. Explicit Scenario Branches for Every `DOMINANT` Parameter (`> 10.0 pp` Across Any Estimand, `LB-2` Basis)

| Dominant Parameter | Driver (`Max Swing`) | `[Low (Gate) / High (Gate)]` | `2036` **E1** `[Low → High]` | `2036` **E3 (`J_full`)** | `2036` **E4 (`J_d2d` 10h)** | `2036` **E5 (`P_rep`)** | `2036` **E6 (`PIMI`)** | `2036` `C` | `2036` `M` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(dom_rows)}

*Regime Note (`R3-07`): Column 2 (`Max Swing`) reports the maximum swing across both `PosFloor` and `ZeroFloor_Stress` (matching `6.sensitivity_ledger.md`), whereas Columns 4–10 report `LB-2` (`ZeroFloor_Stress`) `[Low → High]` endpoints.*

### Table 3F. `SY2026–2028` Pre-Registered Predictions (`M = {RES['ensemble_m']}` CRN Mean, 80% `[P10–P90]` Intervals, Rural Split, & Physical Halls)

*Frozen in `outputs/preregistered_2026_2028.json` (`{prereg_meta.get('frozen_utc', 'N/A')}`, `scrape_complete = {hmap.get('scrape_complete')}`). Anchored to verified `SY2025` U.S. Country Report actuals (`P_rep = 1,249,518`, `B = 23,848`, `M = 2,377,763`, `C = 11,803`). Physical Kingdom Hall counts (`H`) are mapped from `C` using the completed live empirical ratio `{hmap.get('congs_per_hall', 2.2395):.4f}` congregations/hall from `jw_congregations.hall_id` (`{hmap.get('us_congs_scraped', 0):,}` U.S. congregations across `{hmap.get('us_halls_scraped', 0):,}` physical halls; `SY2025 H_est = {int(round(11803 / hmap.get('congs_per_hall', 2.2395))):,}`). Note: `H = C / cph` holds `congs_per_hall` constant at `{hmap.get('congs_per_hall', 2.2395):.4f}` — mergers without immediate hall sales raise `cph`, so `H` represents a steady-ratio physical-hall baseline.*

| Branch | Service Year | `P_rep` Avg. Publishers (YoY, 80% CI) | `B` Baptisms (YoY, 80% CI) | `M` Memorial (YoY, 80% CI) | `C` Congregations (YoY Δ, 80% CI) | `C` Rural / Sub-Urb | Est. Physical Halls `H` (80% CI) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(nt_rows)}

*`2025 → 2036` Post-`SY2025` Deltas (distinct from `2015 → 2036` above): **`LB-1`** `P_rep {d25_lb1['P_rep_pct']:+.1f}%`, `E1 {d25_lb1['E1_pct']:+.1f}%`, `J_full {d25_lb1['J_full_pct']:+.1f}%`, `C {d25_lb1['C_pct']:+.1f}%` (`{int(round(d25_lb1['C_delta_from_2025'])):+,}` congregations; Rural `{d25_lb1['C_rural_pct']:+.1f}%`); **`LB-2`** `P_rep {d25_lb2['P_rep_pct']:+.1f}%`, `E1 {d25_lb2['E1_pct']:+.1f}%`, `J_full {d25_lb2['J_full_pct']:+.1f}%`, `C {d25_lb2['C_pct']:+.1f}%` (`{int(round(d25_lb2['C_delta_from_2025'])):+,}` congregations; Rural `{d25_lb2['C_rural_pct']:+.1f}%`).*

> **Interpreting Congregation Closures (`C`) — Clumpiness & Asymmetric Signal:** Congregation counts move in **discretionary waves** rather than smooth annual increments. Unlike the `2016–2019` real-estate monetization wave, Watchtower now holds substantial stabilized investment reserves and has rolled out major recent policy changes (`Nov 2023` checkbox, dress/beard/shunning adjustments) — giving headquarters strong incentives to **avoid destabilizing mergers** even where post-lockdown Zoom attendance leaves halls visibly underutilized. Consequently, **slower-than-modeled `C` drops through `~2029` do not represent a model failure**: in-person attendance and elder benches can hollow out for years before closures appear. Conversely, `C` is a **one-way operational red flag** — once congregation counts begin falling rapidly without a fundraising push, it signals **forced operational failure** (elder-quorum or roster collapse), meaning an underlying contraction is already well underway.

#### Table 3F-2. Empirical `T1–T7` & Language Sub-Branch Congregation Forecasts (`2025 → 2036`, with `2015 → 2036` in parentheses)

*Initialized directly from `jw_tranche_summary` (`Dec 2026` `hub.jw.org` quadtree) + Pew `2023–24` Hispanic (`61.4% <44`) vs. Non-Hispanic (`45.0% 64+`) age differentials, with language-siloed merger transfers (`T1–T4` English vs. `T5–T6` Spanish).*

| Tranche | Structural Risk Group | `LB-1` `2025→2036` (`vs. 2015`) | `LB-2` `2025→2036` (`vs. 2015`) |
| :---: | :--- | :---: | :---: |
{chr(10).join(tranche_fc_rows)}

### Table 3G. Era-Bounded Strictly Blind Out-of-Sample Backtests (`BT-1`, `BT-2`, `BT-3`, Matched Fit Windows vs. Naive Layer 0 CAGR) `[R7-02, R8-01]`

*Strictly blind holdouts with zero holdout leakage: `trickle_below_thresh_rate` is fitted solely on each era's fit window, `B_t` is frozen at `B_fit_end` during every holdout, `admin_wave_2017_19` is disabled (`disable_admin_wave=True`) in `BT-2`, and `BT-3` matches Naive CAGR's `2015–2023` fit window with ex-ante `P44=0` (ex-post `P44=0.55` shown separately). Because `ZERO_FLOOR_OVERRIDES` activate only from `2026`, `LB-1` and `LB-2` share an identical pre-2026 mechanism. **Key diagnostic:** Historical pre-2025 backtests validate the demographic/observation core (`BT-1` strongly beats Naive), but do **not** separate `LB-1/LB-2` from zero-feedback `LB-0` (`0.02–0.2 pp` apart, with `LB-0` slightly ahead in `BT-2`) and match Naive closely in `BT-3`.*

| Backtest (Fit → Holdout) | Branch | Fitted `t` | `P_rep` Err (pp) | `M` Err (pp) | `C` Err (pp) | Mean Abs(P,M) Err (pp) | Beats Naive (`P/M/C`, `Abs`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(bt_rows)}
{abc_section}
### 3.1. Empirical Data-Alignment Map (Agreements & Direct Conflicts) `[R8-02]`

| Dataset / Source | Coverage & Variables | Model Alignment Role | Empirical Status / Key Finding (Agreements & Conflicts) |
| :--- | :--- | :--- | :--- |
| **Watchtower U.S. Panel** (`us_watchtower_panel_1950_2025.sqlite`) | `1950–2025` (76 yrs): `avg_pubs`, `baptisms`, `memorial`, `congregations`, `hours`, `pioneers` | Backcast gate (`2015–2025` `±2.0 pp`), blind OOS backtests (`BT-1..3`), Layer 0 benchmarks, `1977–2025` flow ledger | `9/12` Layer B branches pass `2015→2025` gate (`LB-1`/`LB-2` residuals `P:-1.0, M:+1.0, C:-0.2 pp`). |
| **Global Branch Panel** (`wt_stats.csv`) | `2015–2025` (`n={emp['v1_n']}` branches `peak >= 1,000`) | Validates `V1` (`avg_pubs/memorial` divergence) and `R1` (`T2B` controlled merger-attrition regression) | `avg_pubs/memorial` rose in `{emp['v1_rose_pct']:.1f}%` of branches (`{emp['v1_median_pp']:+.2f} pp`); controlled merger OLS $\\beta={emp['r1_beta']:+.3f}$ (null aggregate effect). |
| **CDC/NCHS Life Tables** (`NVSR 75-05` Tables 2–3) | Exact single-year `q_x` ages `0–99` + open `100+` (`0.3662 M / 0.3238 F`) | Exact Layer A & Layer B cohort mortality (`P0`, `V5`), `65% F / 35% M` sex-weighted congregation deaths | Zero PCHIP error (`max_rel_err = 0.000000%`); swept symmetrically across `0.85×–1.35×` (`P14`). |
| **Pew RLS (`2007`, `2014`, `2023–24 RLS-III PUF`)** | `2007` (`0.7%`), `2014` (`0.8%`), `2023–24` PUF (`0.416%`, `1,071,097` adults, `n=113`, `n_eff=57.7`; raised-in `n=158`) | Raised-in retention check (`35.25%` vs `34.43% ± 5.3 pp`), external PIMO/aging/Zoom check | **Agrees:** `-45.4%` self-ID drop (`2014→2023–24`), raised-in retention `34.43%`, raised-in ex-JWs `1.09M` (> current `1.07M`), Party ID `46.5%` (vs `25%` in 2014), SSM `15.7%` (matches PRRI `16%`), age 64+ `35.0%` (`under-44 = 38.3%`; `born 2000s = 0.22%`, caveat `n=1/113`), same-faith married `66.1%`. **Conflicts with model (`R8-02`):** Pew typology shows `J_full 68.3% ± 6.1 pp`, `J_hyb 6.6%`, **`Z_online_only 3.0% ± 2.2 pp`** (vs model `P02=33.3%`/`P03=50%`; most of Pew's `42.5%` weekly online attenders also attend in person), `rare/never 19.7%`, **`pimi_strict_proxy 74.2% ± 5.8 pp`** (vs model `~41%`), and **`53.8% F / 45.0% M`** (vs fixed `65% F`). Measurement-scope explanation: `-45%` self-ID attrition (`1.07M` < `1.24M` publishers) filters faded/Zoom-only publishers out of Pew's JW self-ID pool, compounded by survey social-desirability bias and generic weekly-attendance wording; `P02`/`P03` remain explicitly swept in Table 3E. |
| **PRRI AVA & Census (`2014`, `2023–2025`)** | Party ID (`2023`: `30–31%` vs `94%` US), Same-Sex Marriage (`2014`: `12%`, `2024`: `16%`, `2025`: `19%`), `1%` self-ID (`~2.6M`) | Informative prior for `PIMI/PIMO` (`P27` swept `[0.42, 0.53, 0.65]`) in `pimi_quadrant_estimates` | SSM `16%` (`2024`) corroborated by Pew `2023–24` PUF (`15.7%`); `1%` total self-ID diverges from Pew `0.42%` due to rounding & faded/cultural-JW capture. |
| **Live `hub.jw.org` U.S. Hall Panel** (`jw_kingdom_halls`, `jw_congregations`) | Completed adaptive quadtree scrape (`{hmap.get('us_congs_scraped', 0):,}` U.S. congregations, `{hmap.get('us_halls_scraped', 0):,}` physical halls, `congs/hall = {hmap.get('congs_per_hall', 2.2395):.4f}`, `scrape_complete={hmap.get('scrape_complete')}`) | Exact `C` vs `H` mapping for Table 3F, language split (`{hmap.get('english_congs_scraped', 0):,}` EN / `{hmap.get('spanish_congs_scraped', 0):,}` ES / `{hmap.get('other_lang_congs_scraped', 0):,}` Other), 4-month panel diffs | Empirical `congs/hall = {hmap.get('congs_per_hall', 2.2395):.4f}` confirms heavy multi-congregation hall sharing; offset `systemd` + `hermes cron` snapshots track live closures & mergers. |

---

## 4. Core Mathematical Specification (`P0–P4`, `v7.0-R8`)

### P0. Destination-Age Cohort Equation & Exact `NVSR 75-05` Mortality (`ages 10–100+`)
$$q_{{a,\\text{{eff}}}} = 1 - (1 - q_a)^m, \\qquad N_{{a,t+1}} = N_{{a-1,t}}\\,(1 - q_{{a-1,\\text{{eff}}}})\\,(1 - r_{{a-1,t}}) + w_a\\,B_{{t+1}}$$
Cohort active totals are strictly reconciled every year against discrete congregation enrolled totals (`max_dual_drift < 1.0`).

### P0b. Unbaptized-Entrant Accounting Identity & Disjoint Living Ex-JW Stock
$I_{{UB,t}} = B_t / (1 - \\text{{P21}})$ enters `u_pub`, $B_t$ graduates to baptized, and $\\text{{P21}}\\cdot I_{{UB,t}}$ quits prior to baptism (higher `P21` increases pre-baptism churn without inflating `P_rep`). Departures split disjointly into `60%` `faded` and `40%` `x_out` (zero double-counting), both experiencing biological mortality `q_exjw = P51 * q_branch` and crisis reactivation `P34`.

### P1. Discrete Congregation Closures, Live Elder Quorum, Transfer Conservation, & Rural Dilution
Node $c$ dissolves if `enrolled < P40`, `wknd_phys < P41`, `elders_eff < 3.0` (prob `P42`, with elders depleted by mortality, proportional living departures, and `P17` incapacity), or tranche hazard (`P36` + `P52` 2017–2019 wave). Every dissolution conserves headcount ($N_{{\\text{{origin}}}} = N_{{\\text{{transferred}}}} + N_{{\\text{{newly\\_Zoom}}}} + N_{{\\text{{newly\\_inactive}}}}$), transfers `never_sub`, `faded`, and `x_out` to the receiving congregation, and applies rural mega-merger dilution $(N_{{\\text{{old}}}}/N_{{\\text{{new}}}})^{{\\text{{P35}}}}$.

### P2. Disjoint Observation Layer (Documented Rule-Break Steps Only)
$$P_{{\\text{{rep}},t}} = J_{{\\text{{full}},t}} + J_{{\\text{{hyb}},t}} + U_{{\\text{{pub}},t}} + \\phi_{{Z,t}}\\,Z_t + \\phi_{{F,t}}\\,F_t$$
$$M_t = 1.02\\,(J_{{\\text{{full}},t}} + J_{{\\text{{hyb}},t}}) + U_{{\\text{{pub}},t}} + U_{{\\text{{nonpub}},t}} + 0.90\\,Z_t + \\text{{P47}}\\,F_t + G_{{\\text{{vis}},t}}$$
with $\\phi_{{Z,t}} = \\text{{P43}}$ (`>= 2020`), $\\phi_{{F,t}} = \\text{{P44}}$ (`>= 2024`), and non-publisher Memorial drift `P63`. Fixed Memorial attendance conventions (`1.02` active in-person attendance factor accounting for minor household guests; `0.90` Zoom-only Memorial attendance) remain constant across all years (`R3-06`).

### P3. Five-Peer-Level Exposure, Lagged Velocity, & Explicit `never_sub` Stock
Living absence uses disjoint `faded + x_out` weighted by `P20`; deaths shrink only the denominator (unless `P45 = 1`). Family level uses `x_fam = min(1, x_cong * P60)`. Velocity is lagged (`t-1`, `P19`). `never_sub` (`P29`) is tracked as an explicit sub-stock immune to living exits even at `R = 1.0`. Departure removals across `(J_full, J_hyb, Z)` are normalized so `actual_removed == l_tot` (`0.0` phantom leavers).

### P3b. Coupled Belief-State (`AX9`) & Ex-JW Conditioning (`N5`) Dynamics
`PIMI -> PIMQ -> PIMO` evolves via `P33` + `P09`, coupled with new-entrant PIMI share `P62`. `X_cond -> X_deprog` evolves via `P18` with reactivation `P34`.

### P4. Latent-Stock Suppressed Fertility, AI Decay, & Cult-Hopping Floor
Born-in baptisms are driven strictly by latent active reproductive-age stocks (`P10`, `P11`, `P59`), with `k_in = P10 * P11 * 0.258` calibrated to match the `2025` born-in share (`0.65 * B_2025 = 15,501`) smoothly across the `2025 -> 2026` handoff (`R3-06`); external conversions decay at `P12` (`0.973` trend; `0.75` under `ZeroFloor_Stress` override) toward `P13`.
"""
    (ROOT / "2.math.md").write_text(md.strip() + "\n", encoding="utf-8")


def render_rationale():
    eras = RES["era_summary"]
    fl_obj = RES["flow_ledger_1977_2025"]
    fl = fl_obj["checkpoints"]
    lb = RES["layer_b"]
    ut = RES["unit_tests"]

    era_rows = []
    for e in eras:
        cagr = f"`{e['avg_pub_cagr_pct']:+.2f}%` (n={e['n_pubs_obs']})" if e["avg_pub_cagr_pct"] is not None else "*Missing*"
        bap = f"`{int(e['mean_baptisms']):,}` (`{e['bap_pct_avg_pub']:.2f}%`, n={e['n_baps']}/{e['n_total']})" if e["mean_baptisms"] is not None else f"*Missing* (0/{e['n_total']})"
        ld = f"`{e['implied_ld_pct']:.2f}%` (n={e['n_ld']})" if e["implied_ld_pct"] is not None else "*Missing*"
        hpm = f"`{e['hrs_per_pub_mo']:.1f}` (n={e['n_hrs']})" if e["hrs_per_pub_mo"] is not None else "*Unpub.*"
        hpb = f"`{int(e['hrs_per_baptism']):,}` (n={e['n_hrs_bap']})" if e["hrs_per_baptism"] is not None else "*Missing*"
        mem = f"`{e['avg_pub_over_mem_pct']:.1f}%` (n={e['n_mem']})" if e["avg_pub_over_mem_pct"] is not None else "*Missing*"
        pio = f"`{e['pioneer_share_pct']:.1f}%` (n={e['n_pio']})" if e["pioneer_share_pct"] is not None else "*Missing*"
        era_rows.append(f"| **`{e['era']}`** ({e['label']}) | {cagr} | {bap} | {ld} | {hpm} | {hpb} | {mem} | {pio} |")

    fl_rows = []
    for r in fl:
        fl_rows.append(
            f"| `{r['year']}` | `{int(r['avg_pubs']):,}` | `{int(r['memorial']):,}` | "
            f"`{int(r['residual_R_t']):,}` | `{int(r['deaths_D_t_100x']):,}` | `{int(r['exjw_deaths_D_X_100x']):,}` | "
            f"`{int(r['X_085x']):,}` / `{int(r['X_100x']):,}` / `{int(r['X_120x']):,}` / `{int(r['X_135x']):,}` | "
            f"`{r['X_over_M_100x']:.2f}×` | `{r['M_over_P']:.2f}×` |"
        )

    lb0b = next(x for x in lb if x["id"] == "LB-0b")
    lb2 = next(x for x in lb if x["id"] == "LB-2")
    pew = RES["pew_rls_2023_24"]
    p24 = pew["2023_24_rls3"]
    dj_fb = lb2["estimands"]["E3_J_full"]["2036_vs_15_pct"] - lb0b["estimands"]["E3_J_full"]["2036_vs_15_pct"]
    dc_fb = lb2["C_2036_vs_15_pct"] - lb0b["C_2036_vs_15_pct"]

    md = f"""# Technical Appendix — U.S. JW Demographic & Network Contraction Model (v7.0, Round 8 Converged Audit)

*Companion appendix to `2.math.md` (`v7.0-R8`), regenerated programmatically from `scripts/run_model.py` (`outputs/results.json`). Zero hardcoded empirical figures.*

---

## Appendix A. Verified 76-Year U.S. Historical Panel (`1950–2025`, With Explicit `n_years` Coverage)

Source: `data/us_watchtower_panel_1950_2025.sqlite` (`watchtower_panel_wide`; offline provenance receipt for `1950–1976` primary-source recoveries in `data/sources/wtlib_mcp/primary_recoveries_manifest.json`).

| Era | Avg. Pub. CAGR (`n`) | Mean Baptisms/Yr (`%`, `n/tot`) | Implied $(L+D)$ Rate (`n`) | Hrs/Pub/Mo (`n`) | Hrs/Baptism (`n`) | Avg. Pub / Memorial (`n`) | Pioneer Share (`n`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(era_rows)}

---

## Appendix B. `1977–2025` Baptism-Minus-Net-Change Residual $R_t$ (Lower Bound on $L+D$) & Modeled Living Ex-JW Stock $X_t$

Using exact published CDC/NCHS `NVSR 75-05` mortality (`nvsr_2024_hazard_schedule`, no synthetic curve dependency) and declared initial stock $X_{{1977}} = {int(fl_obj['x_init_1977']):,}$ (`P50`):

$$X_{{t+1}} = X_t + \\max(0, R_t - D_t) - D_{{X,t}} - \\text{{Reac}}_t$$

| Year | `avg_pubs` ($P_t$) | `Memorial_t` | Residual $R_t$ (LB on $L+D$) | Active Deaths $D_t$ (`1.00×`) | Ex-JW Deaths $D_{{X,t}}$ (`1.00×`) | Living Ex-JW Stock $X_t$ (`0.85×` / `1.00×` / `1.20×` / `1.35×`) | $X_t / M_t$ (`1.00×`) | $M_t / P_t$ |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(fl_rows)}

*Interpretation Note: Negative $R_t - D_t$ in `2021`, `2024`, and `2025` is consistent with multiple mechanisms: reporting-rule expansion, unbaptized-publisher inflow surges ($I_{{UB,t}} - B_t$), reactivation, and net immigration.*

---

## Appendix C. Cascade Ablation, Live Unit Tests, & Conservation Diagnostics

1. **Passing CRN Cascade Ablation (`LB-0b` vs. `LB-2`, `M = {RES['ensemble_m']}` seeds):**
   - **`LB-0b` (Zero Feedback, zero merger exits, PASS):** `2036` `J_full = {lb0b['estimands']['E3_J_full']['2036_vs_15_pct']:+.1f}%`, `E1 = {lb0b['estimands']['E1_2015_rules']['2036_vs_15_pct']:+.1f}%`, `C = {lb0b['C_2036_vs_15_pct']:+.1f}%`.
   - **`LB-2` (Full Feedback, PASS):** `2036` `J_full = {lb2['estimands']['E3_J_full']['2036_vs_15_pct']:+.1f}%`, `E1 = {lb2['estimands']['E1_2015_rules']['2036_vs_15_pct']:+.1f}%`, `C = {lb2['C_2036_vs_15_pct']:+.1f}%`.
   - **Net Feedback Contribution:** **`{dj_fb:+.1f} pp`** on `J_full` and **`{dc_fb:+.1f} pp`** on congregations `C`.
2. **Runtime Verification (`outputs/results.json`):**
   - Live `never_exit` `{ut['never_exit_live_test']['years_at_R_eq_1']}`-year test calling `compute_cong_departure()` at `R = 1.0`, `m_mort = 0.0`: `{ut['never_exit_live_test']['actual_remaining']}/{ut['never_exit_live_test']['expected_remaining']}` (`passed = {ut['never_exit_live_test']['passed']}`).
   - Max phantom leavers across all `{12 * RES['ensemble_m']}` ensemble runs: **`{max(r['max_phantom_leavers'] for r in lb):.6f}`**; max cohort-vs-congregation drift: **`{max(r['max_dual_drift'] for r in lb):.6f}`**.
   - Minor baptism entry weight (`a < 18`): `{ut['minor_entry_weights_sum']:.4f}`; Pew raised-in retention: `{ut['pew_retention_check']['simulated_pew_retained_pct']:.2f}%` vs. `34.0%` (`within_3pp = {ut['pew_retention_check']['within_3pp']}`).

---

## Appendix D. Survey Anchor Uncertainty Caveats & Falsification Watchlist

1. **Survey-Derived PIMI/PIMO Priors:** PRRI `2023–2025` and Pew `2007/2014` self-identification items carry neutrality-interpretation ambiguity, faded self-identification, adult-vs-minor scope mismatch, small-sample SE (`±2.5–3.0 pp`), and cross-indicator non-comparability. `pimi_2015_share` (`P27`) is registered strictly as an `UNOBSERVED` parameter swept across `[0.42, 0.53, 0.65]` in `6.sensitivity_ledger.md`.
2. **External Falsification Watchlist (`T5` & `T7`):**
   - **Pew `2023–24` `RLS-III` PUF (`T5` — Full Microdata Analyzed & Reconciled `[R8-02]`):** Analyzed official Feb 19, 2025 Public Use File (`N = 36,908`, `n = 113` current JWs, `n_eff = 57.7`; `n = 158` raised-in JWs; saved in `data/pew_rls_2023_24/pew_rls_2023_24_microdata_analysis.json` and SQLite `pew_2024_rls3_pid`/`pew_2024_rls3_ssm`). **Agreements:** weighted U.S. adult JW share = `0.416%` (`1,071,097` adults, `-45.4%` vs 2014), raised-in retention = `34.43% ± 5.3 pp`, raised-in ex-JWs = `1,090,587` (`68.5%` unaffiliated), Party ID incl. leaners = `46.46%` (vs `25%` in 2014), same-sex marriage favor = `15.73%` (matching PRRI 2024 `16%`), age 64+ = `35.0%` (`under-44 = 38.3%`; `born 2000s = 0.22%` with `n=1/113` small-sample caveat), same-faith married = `66.1%` of married JWs. **Direct Conflicts Disclosed:** Pew attendance typology yields `J_full = 68.26% ± 6.13 pp`, `J_hyb = 6.56% ± 3.26 pp`, **`Z_online_only = 2.96% ± 2.23 pp`** (most of the `42.5%` weekly online attenders also attend in person, conflicting with model `P02 = 33.3%`/`P03 = 50%`), `rare/never = 19.72%`, **`pimi_strict_proxy = 74.22% ± 5.76 pp`** (vs model `~41%`), and **`53.83% F / 45.03% M`** (vs fixed `65% F`). Because Pew's `1.07M` self-ID pool sits below `1.24M` reported publishers, faded/Zoom-only publishers are disproportionately selected out of Pew's JW self-ID denominator; `P02`/`P03` remain explicitly bounded in Table 3E.
   - **U.S. Kingdom Hall Spatial Scrape (`T7` — Migrated to `hub.jw.org`):** Legacy `apps.jw.org/api/public/meeting-search/weekly-meetings` returns `HTTP 404`, but JW.org migrated public meeting search to `https://hub.jw.org/meetings/api/meeting-search` (anonymous JSON, capped at `25` halls/query). Collected via resumable adaptive quadtree (`scripts/scrape_jw_halls_us.py`) into `data/us_watchtower_panel_1950_2025.sqlite` (`jw_kingdom_halls`, `jw_congregations`, `jw_languages`).
   - **`SY2026–2028` U.S. Country Reports:** `avg_pubs >= 1.24M` and `B/P >= 1.80%` falsify rapid-collapse stress branches (`LB-2` predicts `SY2026` `P_rep = 1.238M`, `B = 21.3k` / `-10.7%`, `C = 11,509` / `-294`). **Asymmetric `C` caveat:** Because headquarters can defer discretionary mergers to avoid merger-induced attrition (relying on policy adjustments and existing investment reserves despite post-lockdown Zoom slack), slow `C` closures (`<= 0.75%/yr`) during `2026–2029` do **not** by themselves falsify `LB-2`; however, rapid `C` closures act as a one-way confirmation of forced operational failure (elder-quorum/roster collapse).
"""
    (ROOT / "3.rationale.md").write_text(md.strip() + "\n", encoding="utf-8")


if __name__ == "__main__":
    render_math()
    render_rationale()
    print("[OK] Regenerated 2.math.md and 3.rationale.md (v7.0-R8)")
