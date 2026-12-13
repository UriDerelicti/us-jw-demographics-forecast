#!/usr/bin/env python3
"""
analyze_pew_2023_24.py (Standard-Library Only)

Computes verified weighted (WEIGHT) and unweighted cross-tabs from the official
Pew Research Center 2023-24 Religious Landscape Study Public Use File
(`data/2023-24-Religious-Landscape-Study-Dataset-Public-Use-File/2023-24 RLS Public Use File Feb 19.csv`)
for U.S. Jehovah's Witnesses (CURREL=40001, n=113), raised-in JWs (FRMREL=40001, n=158),
and the full U.S. adult baseline (N=36,908).

Saves JSON summary to `data/pew_rls_2023_24/pew_rls_2023_24_microdata_analysis.json`.
"""

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path("/home/rumple/projects/us-jw-demographics-forecast")
CSV_PATH = ROOT / "data" / "2023-24-Religious-Landscape-Study-Dataset-Public-Use-File" / "2023-24 RLS Public Use File Feb 19.csv"
OUT_PATH = ROOT / "data" / "pew_rls_2023_24" / "pew_rls_2023_24_microdata_analysis.json"


def w_pct(rows, pred):
    w_tot = sum(r["_w"] for r in rows)
    if w_tot <= 0:
        return {"pct": None, "n_num": 0, "n_den": 0, "se_pp": None}
    w_num = sum(r["_w"] for r in rows if pred(r))
    p = w_num / w_tot
    # Kish effective sample size for design-effect SE
    sum_w2 = sum(r["_w"] ** 2 for r in rows)
    n_eff = (w_tot ** 2) / sum_w2 if sum_w2 > 0 else len(rows)
    se = math.sqrt(max(0.0, p * (1.0 - p) / n_eff)) * 100.0
    return {
        "pct": round(p * 100.0, 2),
        "n_num": sum(1 for r in rows if pred(r)),
        "n_den": len(rows),
        "n_eff": round(n_eff, 1),
        "se_pp": round(se, 2),
    }


def w_dist(rows, col, label_map):
    out = {}
    for code, lbl in label_map.items():
        out[lbl] = w_pct(rows, lambda r, c=code: r[col] == c)
    return out


def main():
    all_rows = []
    jw_cur = []
    jw_frm = []
    jw_ex = []
    w_all_sum = 0.0

    with open(CSV_PATH, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                w = float(row["WEIGHT"])
            except (ValueError, TypeError):
                w = 0.0
            row["_w"] = w
            w_all_sum += w
            # Keep only needed fields to keep memory light
            slim = {
                "_w": w,
                "CURREL": row["CURREL"],
                "FRMREL": row["FRMREL"],
                "ATTNDPERRLS": row["ATTNDPERRLS"],
                "ATTNDONRLS": row["ATTNDONRLS"],
                "RELIMP": row["RELIMP"],
                "GOD": row["GOD"],
                "GOD2": row["GOD2"],
                "PARTY": row["PARTY"],
                "PARTYLN": row["PARTYLN"],
                "GAYMARR": row["GAYMARR"],
                "REG": row["REG"],
                "MARITAL": row["MARITAL"],
                "RELMATCH": row["RELMATCH"],
                "GENDER": row["GENDER"],
                "BIRTHDECADE": row["BIRTHDECADE"],
                "EDUCREC": row["EDUCREC"],
                "REGION": row["REGION"],
            }
            all_rows.append(slim)
            if slim["CURREL"] == "40001":
                jw_cur.append(slim)
            if slim["FRMREL"] == "40001":
                jw_frm.append(slim)
                if slim["CURREL"] != "40001":
                    jw_ex.append(slim)

    w_jw_cur = sum(r["_w"] for r in jw_cur)
    w_jw_frm = sum(r["_w"] for r in jw_frm)
    w_jw_ex = sum(r["_w"] for r in jw_ex)

    # US adult baseline comparisons
    us_party_lean = w_pct(all_rows, lambda r: r["PARTY"] in ("1", "2") or r["PARTYLN"] in ("1", "2"))
    us_gaymarr_fav = w_pct(all_rows, lambda r: r["GAYMARR"] in ("1", "2"))
    us_reg_vote = w_pct(all_rows, lambda r: r["REG"] == "1")

    # JW attendance breakdown
    att_map = {
        "1": "more_than_once_wk",
        "2": "once_wk",
        "3": "once_twice_mo",
        "4": "few_times_yr",
        "5": "seldom",
        "6": "never",
        "99": "dk_ref",
    }
    inperson = w_dist(jw_cur, "ATTNDPERRLS", att_map)
    online = w_dist(jw_cur, "ATTNDONRLS", att_map)

    # Joint 2D behavioral typology matching model states (J_full, J_hyb, Z, Faded/POMI)
    def classify_att(r):
        ip, on = r["ATTNDPERRLS"], r["ATTNDONRLS"]
        if ip == "1":
            return "J_full_inperson_gt1wk"
        if ip == "2":
            return "J_hyb_inperson_1wk"
        if ip in ("3", "4", "5", "6") and on in ("1", "2"):
            return "Z_online_weekly_low_inperson"
        if ip == "3":
            return "monthly_inperson_only"
        return "rare_or_never_both"

    typology = {}
    for k in ("J_full_inperson_gt1wk", "J_hyb_inperson_1wk", "Z_online_weekly_low_inperson", "monthly_inperson_only", "rare_or_never_both"):
        typology[k] = w_pct(jw_cur, lambda r, kk=k: classify_att(r) == kk)

    # Belief / PIMI proxy
    pimi_strict = w_pct(jw_cur, lambda r: r["RELIMP"] == "1" and r["GOD"] == "1" and r["GOD2"] == "1" and (r["ATTNDPERRLS"] in ("1", "2") or r["ATTNDONRLS"] in ("1", "2")))
    relimp_very = w_pct(jw_cur, lambda r: r["RELIMP"] == "1")
    god_abs_cert = w_pct(jw_cur, lambda r: r["GOD"] == "1" and r["GOD2"] == "1")

    # Neutrality / political / social (directly comparable to Pew 2014 & PRRI)
    jw_party_lean = w_pct(jw_cur, lambda r: r["PARTY"] in ("1", "2") or r["PARTYLN"] in ("1", "2"))
    jw_party_strict = w_pct(jw_cur, lambda r: r["PARTY"] in ("1", "2", "3"))
    jw_gaymarr_fav = w_pct(jw_cur, lambda r: r["GAYMARR"] in ("1", "2"))
    jw_reg_vote = w_pct(jw_cur, lambda r: r["REG"] == "1")

    # Demographics
    gender = w_dist(jw_cur, "GENDER", {"1": "male", "2": "female", "3": "other", "99": "dk_ref"})
    bdec = w_dist(jw_cur, "BIRTHDECADE", {
        "1": "1940s_or_earlier", "2": "1950s", "3": "1960s", "4": "1970s",
        "5": "1980s", "6": "1990s", "7": "2000s", "99": "no_answer",
    })
    # Approximate age brackets in 2023-24: 1940s-50s (~64+), 1960s-70s (~44-63), 1980s-90s-2000s (~18-43)
    age_64_plus = w_pct(jw_cur, lambda r: r["BIRTHDECADE"] in ("1", "2"))
    age_44_63 = w_pct(jw_cur, lambda r: r["BIRTHDECADE"] in ("3", "4"))
    age_under_44 = w_pct(jw_cur, lambda r: r["BIRTHDECADE"] in ("5", "6", "7"))
    age_under_34 = w_pct(jw_cur, lambda r: r["BIRTHDECADE"] in ("6", "7"))

    educ = w_dist(jw_cur, "EDUCREC", {
        "1": "hs_or_less", "2": "some_college", "3": "college_grad", "4": "postgrad", "99": "no_answer",
    })
    married_rows = [r for r in jw_cur if r["MARITAL"] == "1"]
    married_share = w_pct(jw_cur, lambda r: r["MARITAL"] == "1")
    married_same_faith = w_pct(married_rows, lambda r: r["RELMATCH"] == "0")
    all_jw_married_same_faith = w_pct(jw_cur, lambda r: r["MARITAL"] == "1" and r["RELMATCH"] == "0")

    # Retention & conversion
    raised_retention = w_pct(jw_frm, lambda r: r["CURREL"] == "40001")
    cur_raised_in = w_pct(jw_cur, lambda r: r["FRMREL"] == "40001")
    ex_unaffil = w_pct(jw_ex, lambda r: r["CURREL"] == "100000")

    res = {
        "source": "Pew Research Center 2023-24 RLS-III Public Use File (Feb 19, 2025 CSV)",
        "total_n": len(all_rows),
        "jw_current": {
            "unweighted_n": len(jw_cur),
            "weighted_share_pct": round(w_jw_cur / w_all_sum * 100.0, 3),
            "implied_us_adults_257_52m": round((w_jw_cur / w_all_sum) * 257_520_024.0),
            "inperson_attendance": inperson,
            "online_attendance": online,
            "attendance_typology": typology,
            "weekly_any_pct": w_pct(jw_cur, lambda r: r["ATTNDPERRLS"] in ("1", "2") or r["ATTNDONRLS"] in ("1", "2")),
            "weekly_inperson_pct": w_pct(jw_cur, lambda r: r["ATTNDPERRLS"] in ("1", "2")),
            "weekly_online_pct": w_pct(jw_cur, lambda r: r["ATTNDONRLS"] in ("1", "2")),
            "belief_and_pimi": {
                "relimp_very_important": relimp_very,
                "god_absolutely_certain": god_abs_cert,
                "pimi_strict_proxy": pimi_strict,
            },
            "neutrality_and_attitudes": {
                "party_id_incl_leaners": jw_party_lean,
                "us_party_id_incl_leaners": us_party_lean,
                "party_ratio_jw_over_us_pct": round(jw_party_lean["pct"] / us_party_lean["pct"] * 100.0, 2),
                "party_id_rep_dem_ind": jw_party_strict,
                "gay_marriage_favor": jw_gaymarr_fav,
                "us_gay_marriage_favor": us_gaymarr_fav,
                "gay_marriage_ratio_jw_over_us_pct": round(jw_gaymarr_fav["pct"] / us_gaymarr_fav["pct"] * 100.0, 2),
                "registered_to_vote": jw_reg_vote,
                "us_registered_to_vote": us_reg_vote,
            },
            "demographics": {
                "gender": gender,
                "birth_decade": bdec,
                "age_approx_64_plus": age_64_plus,
                "age_approx_44_63": age_44_63,
                "age_approx_under_44": age_under_44,
                "age_approx_under_34": age_under_34,
                "education": educ,
                "married_share": married_share,
                "married_same_faith_of_married": married_same_faith,
                "married_same_faith_of_all_jw": all_jw_married_same_faith,
            },
            "raised_in_share_of_current_jw": cur_raised_in,
        },
        "jw_raised_in": {
            "unweighted_n": len(jw_frm),
            "weighted_share_pct": round(w_jw_frm / w_all_sum * 100.0, 3),
            "retention_pct": raised_retention,
            "ex_jw_unweighted_n": len(jw_ex),
            "ex_jw_weighted_share_pct": round(w_jw_ex / w_all_sum * 100.0, 3),
            "ex_jw_implied_us_adults": round((w_jw_ex / w_all_sum) * 257_520_024.0),
            "ex_jw_now_unaffiliated": ex_unaffil,
        },
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
