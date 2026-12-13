#!/usr/bin/env python3
"""
extract_local_panels.py (Standard-Library Only — Zero External Dependencies)
Extracts the multi-decade international Watchtower country panel directly from the
local 1.01 MB `data/sources/external/wt_stats.csv` file, audits U.S. 1966-1976
missing cells and 1972/1998 anomalies against `wt_stats.csv`, and prints a
cross-country contraction summary to stdout.
"""

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path("/home/rumple/projects/us-jw-demographics-forecast")
DATA_DIR = BASE_DIR / "data"
WT_STATS_CSV = DATA_DIR / "sources" / "external" / "wt_stats.csv"
INTL_2016_2025 = DATA_DIR / "intl_watchtower_panel_2016_2025.json"
INTL_FULL_OUT = DATA_DIR / "intl_watchtower_panel_full.json"

TARGET_COUNTRY_ALIASES = {
    "united states": "United States",
    "united states of america": "United States",
    "usa": "United States",
    "germany": "Germany",
    "germany, fed. rep.": "Germany",
    "japan": "Japan",
    "italy": "Italy",
    "britain": "Britain",
    "united kingdom": "Britain",
    "great britain": "Britain",
    "sweden": "Sweden",
    "australia": "Australia",
    "canada": "Canada",
    "france": "France",
    "world": "World",
    "grand total": "World",
    "worldwide": "World",
}


def to_num(val):
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in {"na", "nan", "null", "none", "-", "—"}:
        return None
    s_clean = re.sub(r"[,\s]", "", s)
    try:
        if "." in s_clean:
            f = float(s_clean)
            return int(f) if f.is_integer() else f
        return int(s_clean)
    except ValueError:
        return None


def main():
    if not WT_STATS_CSV.exists():
        print(f"[ERROR] Missing {WT_STATS_CSV}")
        return

    with WT_STATS_CSV.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        cols = reader.fieldnames or []
        print(f"[WT_STATS] Loaded {WT_STATS_CSV.name} | Columns: {cols}")

        country_col = next((c for c in cols if c.lower() in {"country", "territory", "country_territory", "name"}), cols[0])
        year_col = next((c for c in cols if c.lower() in {"year", "service_year", "sy"}), None)

        all_countries = set()
        extracted = {}
        us_rows = {}

        for row in reader:
            raw_c = (row.get(country_col) or "").strip()
            if not raw_c:
                continue
            all_countries.add(raw_c)
            norm_c = TARGET_COUNTRY_ALIASES.get(raw_c.lower())
            if not norm_c:
                continue

            yr = to_num(row.get(year_col)) if year_col else None
            if yr is None:
                continue
            yr = int(yr)

            rec = {"year": yr, "country": norm_c, "raw_country": raw_c, "source": "wt_stats.csv"}
            for c in cols:
                if c in {country_col, year_col}:
                    continue
                num = to_num(row.get(c))
                rec[c.lower()] = num if num is not None else (row.get(c) or "").strip()

            extracted[(yr, norm_c)] = rec
            if norm_c == "United States":
                us_rows[yr] = rec

    print(f"[WT_STATS] Unique countries in CSV: {len(all_countries):,} | Matched target rows: {len(extracted):,}")

    if INTL_2016_2025.exists():
        old = json.loads(INTL_2016_2025.read_text(encoding="utf-8"))
        for r in old.get("rows", []):
            norm_c = TARGET_COUNTRY_ALIASES.get(r["country"].lower(), r["country"])
            key = (int(r["year"]), norm_c)
            if key not in extracted:
                extracted[key] = r
            else:
                for k, v in r.items():
                    if k not in extracted[key] or extracted[key][k] in (None, ""):
                        extracted[key][k] = v

    sorted_rows = [extracted[k] for k in sorted(extracted.keys())]
    years_all = sorted({r["year"] for r in sorted_rows})
    countries_all = sorted({r["country"] for r in sorted_rows})

    out_full = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "row_count": len(sorted_rows),
        "year_range": [min(years_all), max(years_all)] if years_all else [],
        "countries": countries_all,
        "rows": sorted_rows,
    }
    INTL_FULL_OUT.write_text(json.dumps(out_full, indent=2), encoding="utf-8")
    print(f"[SAVED] {INTL_FULL_OUT} ({len(sorted_rows):,} rows, years {out_full['year_range']})")

    rows_16_25 = [r for r in sorted_rows if 2016 <= r["year"] <= 2025]
    INTL_2016_2025.write_text(
        json.dumps({
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "row_count": len(rows_16_25),
            "years_covered": sorted({r["year"] for r in rows_16_25}),
            "countries_covered": sorted({r["country"] for r in rows_16_25}),
            "rows": rows_16_25,
        }, indent=2),
        encoding="utf-8",
    )
    print(f"[SAVED] {INTL_2016_2025} ({len(rows_16_25)} rows)")

    print("\n=== U.S. Cross-Check in wt_stats.csv ===")
    for chk_yr in [1972, 1974, 1975, 1976, 1997, 1998, 1999, 2014, 2015, 2024, 2025]:
        if chk_yr in us_rows:
            print(f"  {chk_yr}: {us_rows[chk_yr]}")
        else:
            print(f"  {chk_yr}: [not present in wt_stats.csv]")

    print("\n=== Cross-Country Peak-to-Latest Contraction Summary (from wt_stats.csv) ===")
    by_c = {}
    for r in sorted_rows:
        by_c.setdefault(r["country"], []).append(r)

    sample = sorted_rows[0] if sorted_rows else {}
    pub_key = next((k for k in ["avg_publishers", "average_publishers", "peak_publishers", "publishers"] if k in sample), None)
    bap_key = next((k for k in ["baptisms", "baptized"] if k in sample), None)
    mem_key = next((k for k in ["memorial_attendance", "memorial"] if k in sample), None)
    cng_key = next((k for k in ["congregations"] if k in sample), None)
    print(f"  Detected metric keys -> pub={pub_key}, bap={bap_key}, mem={mem_key}, cong={cng_key}")

    if pub_key:
        for c in countries_all:
            series = [(r["year"], r.get(pub_key), r.get(bap_key), r.get(mem_key), r.get(cng_key))
                      for r in by_c[c] if isinstance(r.get(pub_key), (int, float))]
            if not series:
                continue
            pk_yr, pk_val, _, _, _ = max(series, key=lambda x: x[1])
            end_yr, end_val, end_bap, end_mem, end_cng = series[-1]
            pct_chg = (end_val / pk_val - 1.0) * 100.0
            span = max(1, end_yr - pk_yr)
            cagr = ((end_val / pk_val) ** (1.0 / span) - 1.0) * 100.0 if end_yr > pk_yr else 0.0
            bap_rate = (end_bap / end_val * 100.0) if isinstance(end_bap, (int, float)) and end_val > 0 else float("nan")
            print(f"  {c:15s} | Peak {pk_yr}={pk_val:9,d} -> {end_yr}={end_val:9,d} ({pct_chg:+6.2f}%, {cagr:+5.2f}%/yr) | {end_yr} B/Pub={bap_rate:4.2f}%")


if __name__ == "__main__":
    main()
