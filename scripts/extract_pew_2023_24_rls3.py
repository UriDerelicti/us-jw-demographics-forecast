#!/usr/bin/env python3
"""
extract_pew_2023_24_rls3.py (Standard-Library Only)

Extracts weighted and unweighted Jehovah's Witness cross-tabulations from the
Pew Research Center 2023-24 Religious Landscape Study (RLS-III, N=36,908)
Public Use File CSV (`CURREL=40001` current JWs; `FRMREL=40001` raised-in JWs).

Outputs:
  1. data/pew_rls_2023_24/pew_rls_2023_24_jw_crosstabs.json
  2. SQLite table `pew_rls_2023_24_jw_crosstabs` in `data/us_watchtower_panel_1950_2025.sqlite`
"""

import csv
import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/rumple/projects/us-jw-demographics-forecast")
PUF_CSV = ROOT / "data" / "2023-24-Religious-Landscape-Study-Dataset-Public-Use-File" / "2023-24 RLS Public Use File Feb 19.csv"
OUT_JSON = ROOT / "data" / "pew_rls_2023_24" / "pew_rls_2023_24_jw_crosstabs.json"
DB_PATH = ROOT / "data" / "us_watchtower_panel_1950_2025.sqlite"

LABELS = {
    "ATTNDPERRLS": {
        "1": "More than once a week", "2": "Once a week", "3": "Once or twice a month",
        "4": "A few times a year", "5": "Seldom", "6": "Never", "99": "DK/Refused",
    },
    "ATTNDONRLS": {
        "1": "More than once a week", "2": "Once a week", "3": "Once or twice a month",
        "4": "A few times a year", "5": "Seldom", "6": "Never", "99": "DK/Refused",
    },
    "RELIMP": {
        "1": "Very important", "2": "Somewhat important",
        "3": "Not too important", "4": "Not at all important", "99": "DK/Refused",
    },
    "BIRTHDECADE": {
        "1": "1940s or earlier (74+)", "2": "1950s (64-73)", "3": "1960s (54-63)",
        "4": "1970s (44-53)", "5": "1980s (34-43)", "6": "1990s (24-33)",
        "7": "2000s (18-23)", "99": "No answer",
    },
    "GENDER": {"1": "Man", "2": "Woman", "3": "Some other way", "99": "DK/Refused"},
    "EDUCREC": {
        "1": "High school or less", "2": "Some college/associate",
        "3": "College graduate", "4": "Master's or higher", "99": "No answer",
    },
    "RACECMB": {
        "1": "White", "2": "Black", "3": "Asian", "4": "Mixed Race", "5": "Other", "9": "DK/Refused",
    },
    "GAYMARR": {
        "1": "Strongly favor", "2": "Favor", "3": "Oppose", "4": "Strongly oppose", "99": "DK/Refused",
    },
    "PARTY": {
        "1": "Republican", "2": "Democrat", "3": "Independent", "4": "Something else", "99": "DK/Refused",
    },
}


def main() -> None:
    if not PUF_CSV.exists():
        raise FileNotFoundError(f"Pew PUF CSV not found at {PUF_CSV}")

    # Accumulators
    n_us = 0
    w_us = 0.0
    n_jw = 0
    w_jw = 0.0
    n_raised = 0
    w_raised = 0.0
    n_retained = 0
    w_retained = 0.0
    n_converts = 0
    w_converts = 0.0
    n_former = 0
    w_former = 0.0

    # Cross-tab accumulators: var -> code -> [unweighted_n, weighted_sum]
    jw_tabs = {v: defaultdict(lambda: [0, 0.0]) for v in LABELS}
    us_tabs = {v: defaultdict(lambda: [0, 0.0]) for v in LABELS}

    # Special composite indicators (JW & US)
    comp = defaultdict(lambda: [0, 0.0])  # key -> [n, w]

    with PUF_CSV.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            w = float(row["WEIGHT"] or 0.0)
            cur = row["CURREL"]
            frm = row["FRMREL"]
            n_us += 1
            w_us += w

            is_jw = (cur == "40001")
            was_jw = (frm == "40001")

            if was_jw:
                n_raised += 1
                w_raised += w
                if is_jw:
                    n_retained += 1
                    w_retained += w
                else:
                    n_former += 1
                    w_former += w
                    # Where did former JWs go?
                    comp[f"former_dest:{cur}"][0] += 1
                    comp[f"former_dest:{cur}"][1] += w

            if is_jw:
                n_jw += 1
                w_jw += w
                if not was_jw:
                    n_converts += 1
                    w_converts += w

            # Track PARTY + PARTYLN (Dem/Rep + leaners)
            p_raw = row["PARTY"]
            pln = row["PARTYLN"]
            is_dem_rep_lean = (p_raw in ("1", "2")) or (pln in ("1", "2"))
            is_favor_ssm = row["GAYMARR"] in ("1", "2")
            att_p = row["ATTNDPERRLS"]
            att_o = row["ATTNDONRLS"]
            wkly_inperson = att_p in ("1", "2")
            wkly_online = att_o in ("1", "2")
            wkly_either = wkly_inperson or wkly_online
            online_only_wkly = (not wkly_inperson) and wkly_online
            inperson_2x = (att_p == "1")

            for grp, cond in (("jw", is_jw), ("us", True)):
                if not cond:
                    continue
                if is_dem_rep_lean:
                    comp[f"{grp}:party_dem_rep_lean"][0] += 1
                    comp[f"{grp}:party_dem_rep_lean"][1] += w
                if is_favor_ssm:
                    comp[f"{grp}:gaymarr_favor"][0] += 1
                    comp[f"{grp}:gaymarr_favor"][1] += w
                if wkly_inperson:
                    comp[f"{grp}:weekly_inperson"][0] += 1
                    comp[f"{grp}:weekly_inperson"][1] += w
                if wkly_online:
                    comp[f"{grp}:weekly_online"][0] += 1
                    comp[f"{grp}:weekly_online"][1] += w
                if wkly_either:
                    comp[f"{grp}:weekly_either"][0] += 1
                    comp[f"{grp}:weekly_either"][1] += w
                if online_only_wkly:
                    comp[f"{grp}:weekly_online_only"][0] += 1
                    comp[f"{grp}:weekly_online_only"][1] += w
                if inperson_2x:
                    comp[f"{grp}:inperson_gt_1x_wk"][0] += 1
                    comp[f"{grp}:inperson_gt_1x_wk"][1] += w

            for v in LABELS:
                code = row[v]
                us_tabs[v][code][0] += 1
                us_tabs[v][code][1] += w
                if is_jw:
                    jw_tabs[v][code][0] += 1
                    jw_tabs[v][code][1] += w

    def pct(val, denom):
        return round(100.0 * val / denom, 2) if denom > 0 else 0.0

    summary = {
        "source": "Pew Research Center 2023-24 Religious Landscape Study (RLS-III) Public Use File (Feb 19, 2025)",
        "extracted_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "headline": {
            "us_unweighted_n": n_us,
            "us_weighted_adults": round(w_us, 1),
            "jw_current_unweighted_n": n_jw,
            "jw_current_weighted_adults": round(w_jw, 1),
            "jw_current_pct_us": pct(w_jw, w_us),
            "jw_raised_in_unweighted_n": n_raised,
            "jw_raised_in_weighted_adults": round(w_raised, 1),
            "jw_raised_in_pct_us": pct(w_raised, w_us),
            "jw_retention_rate_pct": pct(w_retained, w_raised),
            "jw_raised_in_left_pct": pct(w_former, w_raised),
            "jw_former_weighted_adults": round(w_former, 1),
            "jw_convert_share_of_current_pct": pct(w_converts, w_jw),
            "jw_born_in_share_of_current_pct": pct(w_retained, w_jw),
        },
        "key_model_checks": {
            "inperson_gt_1x_wk_pct": {"jw": pct(comp["jw:inperson_gt_1x_wk"][1], w_jw), "us": pct(comp["us:inperson_gt_1x_wk"][1], w_us)},
            "weekly_inperson_pct": {"jw": pct(comp["jw:weekly_inperson"][1], w_jw), "us": pct(comp["us:weekly_inperson"][1], w_us)},
            "weekly_online_pct": {"jw": pct(comp["jw:weekly_online"][1], w_jw), "us": pct(comp["us:weekly_online"][1], w_us)},
            "weekly_online_only_pct": {"jw": pct(comp["jw:weekly_online_only"][1], w_jw), "us": pct(comp["us:weekly_online_only"][1], w_us)},
            "weekly_either_pct": {"jw": pct(comp["jw:weekly_either"][1], w_jw), "us": pct(comp["us:weekly_either"][1], w_us)},
            "party_dem_rep_or_lean_pct": {"jw": pct(comp["jw:party_dem_rep_lean"][1], w_jw), "us": pct(comp["us:party_dem_rep_lean"][1], w_us)},
            "gaymarr_favor_pct": {"jw": pct(comp["jw:gaymarr_favor"][1], w_jw), "us": pct(comp["us:gaymarr_favor"][1], w_us)},
        },
        "crosstabs": {},
    }

    db_rows = []
    for v, code_map in LABELS.items():
        summary["crosstabs"][v] = []
        for code, lbl in code_map.items():
            jn, jw_val = jw_tabs[v][code]
            un, uw_val = us_tabs[v][code]
            jp = pct(jw_val, w_jw)
            up = pct(uw_val, w_us)
            summary["crosstabs"][v].append({
                "code": code, "label": lbl,
                "jw_unweighted_n": jn, "jw_weighted_adults": round(jw_val, 1), "jw_pct": jp,
                "us_pct": up,
            })
            db_rows.append((v, code, lbl, jn, round(jw_val, 1), jp, up))

    # Also add composite rows to SQLite for easy querying
    for k, vals in summary["key_model_checks"].items():
        db_rows.append(("COMPOSITE", k, k, comp[f"jw:{k.replace('_pct','').replace('party_dem_rep_or_lean','party_dem_rep_lean')}"][0], None, vals["jw"], vals["us"]))
    db_rows.append(("HEADLINE", "jw_current", "Current JW Self-ID", n_jw, round(w_jw, 1), summary["headline"]["jw_current_pct_us"], 100.0))
    db_rows.append(("HEADLINE", "jw_raised_in", "Raised-in JW", n_raised, round(w_raised, 1), summary["headline"]["jw_raised_in_pct_us"], 100.0))
    db_rows.append(("HEADLINE", "jw_retention", "Raised-in Retention Rate (%)", n_retained, round(w_retained, 1), summary["headline"]["jw_retention_rate_pct"], None))
    db_rows.append(("HEADLINE", "jw_former", "Former JWs (Raised-in Left)", n_former, round(w_former, 1), summary["headline"]["jw_raised_in_left_pct"], None))
    db_rows.append(("HEADLINE", "jw_convert_share", "Convert Share of Current JWs (%)", n_converts, round(w_converts, 1), summary["headline"]["jw_convert_share_of_current_pct"], None))

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("DROP TABLE IF EXISTS pew_rls_2023_24_jw_crosstabs")
    conn.execute("""
        CREATE TABLE pew_rls_2023_24_jw_crosstabs (
            variable TEXT NOT NULL,
            code TEXT NOT NULL,
            label TEXT NOT NULL,
            jw_unweighted_n INTEGER,
            jw_weighted_adults REAL,
            jw_pct REAL,
            us_pct REAL,
            PRIMARY KEY (variable, code)
        )
    """)
    conn.executemany(
        "INSERT INTO pew_rls_2023_24_jw_crosstabs VALUES (?,?,?,?,?,?,?)", db_rows
    )
    conn.commit()
    conn.close()

    print("=== PEW 2023-24 RLS-III HEADLINE ===")
    print(json.dumps(summary["headline"], indent=2))
    print("=== KEY MODEL CHECKS (JW vs US) ===")
    print(json.dumps(summary["key_model_checks"], indent=2))
    for v in ("GENDER", "BIRTHDECADE", "ATTNDPERRLS", "ATTNDONRLS", "EDUCREC"):
        print(f"--- {v} ---")
        for r in summary["crosstabs"][v]:
            if r["jw_unweighted_n"] > 0:
                print(f"  {r['label']:28s}: JW={r['jw_pct']:5.1f}% (n={r['jw_unweighted_n']:2d}) | US={r['us_pct']:5.1f}%")


if __name__ == "__main__":
    main()
