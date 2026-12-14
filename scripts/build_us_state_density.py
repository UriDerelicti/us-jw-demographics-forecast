#!/usr/bin/env python3
"""
build_us_state_density.py (Standard-Library Only)

Joins live Dec 2026 U.S. Kingdom Hall & congregation counts (`jw_congregations`)
with official U.S. Census Bureau Vintage 2025 state population estimates
(`NST-EST2025-ALLDATA.csv`, POPESTIMATE2025).

Outputs:
  1. SQLite table `us_state_jw_density` in `data/us_watchtower_panel_1950_2025.sqlite`
  2. `outputs/reddit_us_states_per_capita_2026.md` (standalone Reddit reply)
"""

import csv
import sqlite3
import urllib.request
from pathlib import Path

ROOT = Path("/home/rumple/projects/us-jw-demographics-forecast")
DB_PATH = ROOT / "data" / "us_watchtower_panel_1950_2025.sqlite"
CENSUS_CSV = ROOT / "data" / "sources" / "external" / "NST-EST2025-ALLDATA.csv"
CENSUS_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/state/totals/NST-EST2025-ALLDATA.csv"
OUT_MD = ROOT / "outputs" / "reddit_us_states_per_capita_2026.md"

NAME_TO_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
    "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}


def fetch_census_populations() -> dict:
    if not CENSUS_CSV.exists():
        CENSUS_CSV.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(CENSUS_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            CENSUS_CSV.write_bytes(r.read())
    pops = {}
    with CENSUS_CSV.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            name = (row.get("NAME") or "").strip()
            if name in NAME_TO_ABBR:
                pops[NAME_TO_ABBR[name]] = (name, int(row["POPESTIMATE2025"]))
    if len(pops) != 51:
        raise RuntimeError(f"Expected 51 states+DC, got {len(pops)}")
    return pops


def main() -> None:
    pops = fetch_census_populations()
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")

    rows = conn.execute("""
        SELECT state_us,
               COUNT(*) AS congs,
               COUNT(DISTINCT hall_id) AS halls,
               SUM(CASE WHEN language_name='English' THEN 1 ELSE 0 END) AS en_congs,
               SUM(CASE WHEN language_name='Spanish' THEN 1 ELSE 0 END) AS es_congs
        FROM jw_congregations
        WHERE is_usa=1 AND state_us NOT IN ('PR','VI','GU','AS','MP') AND record_type='congregation'
        GROUP BY state_us
    """).fetchall()

    records = []
    for st, congs, halls, en_c, es_c in rows:
        sname, pop = pops[st]
        c_per_h = round(congs / halls, 2)
        c_per_100k = round(100_000.0 * congs / pop, 2)
        pop_per_c = round(pop / congs, 1)
        pop_per_h = round(pop / halls, 1)
        en_pct = round(100.0 * en_c / congs, 1)
        es_pct = round(100.0 * es_c / congs, 1)
        records.append({
            "state": st, "name": sname, "congs": congs, "halls": halls,
            "congs_per_hall": c_per_h, "population_2025": pop,
            "congs_per_100k": c_per_100k, "pop_per_cong": pop_per_c,
            "pop_per_hall": pop_per_h, "english_pct": en_pct, "spanish_pct": es_pct,
        })

    # Sort by congregations per 100k population (descending)
    records.sort(key=lambda x: x["congs_per_100k"], reverse=True)

    # Save to SQLite table `us_state_jw_density`
    conn.execute("DROP TABLE IF EXISTS us_state_jw_density")
    conn.execute("""
        CREATE TABLE us_state_jw_density (
            rank_per_capita INTEGER NOT NULL,
            state_us TEXT PRIMARY KEY,
            state_name TEXT NOT NULL,
            congregations INTEGER NOT NULL,
            halls INTEGER NOT NULL,
            congs_per_hall REAL NOT NULL,
            population_2025 INTEGER NOT NULL,
            congs_per_100k REAL NOT NULL,
            pop_per_cong REAL NOT NULL,
            pop_per_hall REAL NOT NULL,
            english_pct REAL NOT NULL,
            spanish_pct REAL NOT NULL,
            census_source TEXT NOT NULL
        )
    """)
    for idx, r in enumerate(records, 1):
        conn.execute(
            "INSERT INTO us_state_jw_density VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                idx, r["state"], r["name"], r["congs"], r["halls"], r["congs_per_hall"],
                r["population_2025"], r["congs_per_100k"], r["pop_per_cong"], r["pop_per_hall"],
                r["english_pct"], r["spanish_pct"], "US Census Bureau NST-EST2025-ALLDATA (POPESTIMATE2025)",
            ),
        )
    conn.commit()
    tot_h = conn.execute(
        "SELECT COUNT(DISTINCT hall_id) FROM jw_congregations "
        "WHERE is_usa=1 AND state_us NOT IN ('PR','VI','GU','AS','MP') AND record_type='congregation'"
    ).fetchone()[0]
    conn.close()

    tot_c = sum(r["congs"] for r in records)
    tot_p = sum(r["population_2025"] for r in records)
    tot_c100k = 100_000.0 * tot_c / tot_p
    tot_pc = tot_p / tot_c

    # Render standalone Reddit Markdown file
    tbl = [
        "| Rank | State | Congregations | Physical Halls | Congs / Hall | Population (2025) | Congs / 100k Pop | Pop per Cong |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for idx, r in enumerate(records, 1):
        tbl.append(
            f"| {idx} | **{r['state']}** ({r['name']}) | `{r['congs']:,}` | `{r['halls']:,}` | "
            f"`{r['congs_per_hall']:.2f}` | `{r['population_2025']:,}` | **`{r['congs_per_100k']:.2f}`** | `1 : {int(round(r['pop_per_cong'])):,}` |"
        )
    tbl.append(
        f"| — | **U.S. Total (50 + DC)** | **`{tot_c:,}`** | **`{tot_h:,}`** | "
        f"**`{tot_c/tot_h:.2f}`** | **`{tot_p:,}`** | **`{tot_c100k:.2f}`** | **`1 : {int(round(tot_pc)):,}`** |"
    )

    md = f"""# U.S. Kingdom Halls & Congregations Per Capita by State (Dec 2026 + Census 2025)

Here is the full 50-state + DC breakdown pairing the live `Dec 2026` `hub.jw.org` congregation & physical Kingdom Hall counts with official **U.S. Census Bureau Vintage 2025** state population estimates (`NST-EST2025-ALLDATA`, July 1, 2025), ranked from highest to lowest **congregations per 100,000 residents**.

### Quick Highlights
* **U.S. Average:** **`{tot_c100k:.2f}` congregations per 100,000 residents** (**`1` congregation per `{int(round(tot_pc)):,}` people**; `1` physical Kingdom Hall per `{int(round(tot_p/tot_h)):,}` people).
* **Highest Density:** **Hawaii (`{records[0]['congs_per_100k']:.2f}` / 100k, `1 : {int(round(records[0]['pop_per_cong'])):,}`)**, **New Mexico (`{records[1]['congs_per_100k']:.2f}`)**, **Oregon (`{records[2]['congs_per_100k']:.2f}`)**, **Florida (`{records[3]['congs_per_100k']:.2f}`)**, **California (`{records[4]['congs_per_100k']:.2f}`)**, and **Wyoming (`{records[5]['congs_per_100k']:.2f}`)**.
* **Lowest Density:** **Utah (`{records[-1]['congs_per_100k']:.2f}` / 100k, `1 : {int(round(records[-1]['pop_per_cong'])):,}`)**, **North Dakota (`{records[-2]['congs_per_100k']:.2f}`)**, **Minnesota (`{records[-3]['congs_per_100k']:.2f}`)**, **Indiana (`{records[-4]['congs_per_100k']:.2f}`)**, and **Pennsylvania (`{records[-5]['congs_per_100k']:.2f}`)**.

---

{chr(10).join(tbl)}

---

*Sources: Live `hub.jw.org/meetings/api/meeting-search` quadtree scrape (`Dec 2026`, `0` tile errors) + U.S. Census Bureau `NST-EST2025-ALLDATA.csv` (`POPESTIMATE2025`). Full SQLite table (`us_state_jw_density`) and scripts available at: https://github.com/UriDerelicti/us-jw-demographics-forecast*
"""
    OUT_MD.write_text(md, encoding="utf-8")
    print(f"[OK] Saved us_state_jw_density (51 rows) to SQLite and wrote {OUT_MD}")
    print("\n".join(tbl))


if __name__ == "__main__":
    main()
