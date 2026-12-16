#!/usr/bin/env python3
"""
build_risk_tranches.py (Standard-Library Only)

Classifies every U.S. (50 states + DC) congregation in `jw_congregations` into
seven empirical operational-failure risk tranches (`T1`–`T7`) based on:
  - Language sub-branch (English vs. Spanish vs. Other 57 languages)
  - Physical hall sharing (Standalone 1-congregation hall vs. Shared 2+/hall)
  - Exact Haversine nearest-neighbor distance to closest other U.S. Kingdom Hall
  - Regional aging context (Rust Belt / Aging Midwest / Northern New England)

Writes two additive tables into `data/us_watchtower_panel_1950_2025.sqlite`:
  - `jw_congregation_risk_tranches` (1 row per U.S. congregation)
  - `jw_tranche_summary`             (7-row summary by tranche)
"""

import math
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/rumple/projects/us-jw-demographics-forecast")
DB_PATH = ROOT / "data" / "us_watchtower_panel_1950_2025.sqlite"

RUST_AGING_STATES = {
    "PA", "OH", "MI", "IN", "WI", "MN", "IA", "WV", "KY", "MO",
    "ME", "VT", "NH", "ND", "SD", "NE", "KS",
}

TRANCHE_META = {
    "T1": ("English Rural Standalone (>=10mi, 1/hall)", "HIGHEST_FAILURE_RISK"),
    "T2": ("English Suburban Standalone (<10mi, 1/hall)", "HIGH_MERGER_SALE_RISK"),
    "T3": ("English Rural Shared (>=10mi, 2+/hall)", "MODERATE_HIGH_RISK"),
    "T4": ("English Metro/Suburban Shared (<10mi, 2+/hall)", "CORE_AGING_BASE"),
    "T5": ("Spanish Rural or Standalone", "LOW_MODERATE_RISK"),
    "T6": ("Spanish Metro/Suburban Shared", "LOWEST_NEAR_TERM_RISK"),
    "T7": ("Other 57 Languages (Niche/Foreign)", "PIONEER_DEPENDENT"),
}


def haversine_mi(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.7613
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def build_tranches(conn: sqlite3.Connection) -> list:
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = conn.execute("""
        SELECT c.cong_id, c.hall_id, c.name, c.language_name, c.state_us,
               h.latitude, h.longitude
        FROM jw_congregations c
        JOIN jw_kingdom_halls h ON c.hall_id = h.hall_id
        WHERE c.is_usa=1
          AND (c.state_us IS NULL OR c.state_us NOT IN ('PR','VI','GU','AS','MP'))
          AND c.record_type='congregation'
    """).fetchall()

    halls = {}
    hall_counts = defaultdict(int)
    for _, hid, _, _, _, lat, lon in rows:
        halls[hid] = (float(lat), float(lon))
        hall_counts[hid] += 1

    # Spatial grid for fast exact nearest-neighbor hall distance
    hlist = [(hid, lat, lon) for hid, (lat, lon) in halls.items()]
    grid = defaultdict(list)
    for idx, (_, lat, lon) in enumerate(hlist):
        grid[(int(math.floor(lat)), int(math.floor(lon)))].append(idx)

    nn_mi = {}
    for i, (hid, lat1, lon1) in enumerate(hlist):
        gx, gy = int(math.floor(lat1)), int(math.floor(lon1))
        best = 1e9
        for rad in (1, 3, 12):
            found = False
            for dx in range(-rad, rad + 1):
                for dy in range(-rad, rad + 1):
                    for j in grid.get((gx + dx, gy + dy), ()):
                        if i == j:
                            continue
                        d = haversine_mi(lat1, lon1, hlist[j][1], hlist[j][2])
                        if d < best:
                            best = d
                        found = True
            if found and best < rad * 50.0:
                break
        nn_mi[hid] = round(best, 2)

    out_rows = []
    agg = defaultdict(lambda: {"congs": 0, "halls": set(), "rust": 0, "nn_sum": 0.0})
    for cid, hid, name, lang, st, lat, lon in rows:
        lg = "English" if lang == "English" else ("Spanish" if lang == "Spanish" else "Other")
        n_hall = hall_counts[hid]
        d = nn_mi[hid]
        is_rural = d >= 10.0
        is_standalone = n_hall == 1
        is_rust = 1 if (st in RUST_AGING_STATES) else 0

        if lg == "English":
            if is_standalone and is_rural:
                t = "T1"
            elif is_standalone:
                t = "T2"
            elif is_rural:
                t = "T3"
            else:
                t = "T4"
        elif lg == "Spanish":
            t = "T5" if (is_rural or is_standalone) else "T6"
        else:
            t = "T7"

        t_label, risk_tier = TRANCHE_META[t]
        out_rows.append((
            cid, hid, name, st, lg, lang or "", t, t_label, risk_tier,
            n_hall, d, 1 if is_rural else 0, 1 if is_standalone else 0,
            is_rust, float(lat), float(lon), now_utc,
        ))
        agg[t]["congs"] += 1
        agg[t]["halls"].add(hid)
        agg[t]["rust"] += is_rust
        agg[t]["nn_sum"] += d

    conn.execute("DROP TABLE IF EXISTS jw_congregation_risk_tranches")
    conn.execute("""
        CREATE TABLE jw_congregation_risk_tranches (
            cong_id TEXT PRIMARY KEY,
            hall_id TEXT NOT NULL,
            name TEXT,
            state_us TEXT,
            language_group TEXT NOT NULL,
            language_name TEXT,
            tranche TEXT NOT NULL,
            tranche_label TEXT NOT NULL,
            risk_tier TEXT NOT NULL,
            congs_in_hall INTEGER NOT NULL,
            nn_miles REAL NOT NULL,
            is_rural_10mi INTEGER NOT NULL,
            is_standalone INTEGER NOT NULL,
            is_rust_aging INTEGER NOT NULL,
            latitude REAL,
            longitude REAL,
            updated_utc TEXT NOT NULL
        )
    """)
    conn.executemany(
        "INSERT INTO jw_congregation_risk_tranches VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        out_rows,
    )

    tot_c = len(out_rows)
    sum_rows = []
    for t in ("T1", "T2", "T3", "T4", "T5", "T6", "T7"):
        d = agg[t]
        nc = d["congs"]
        t_label, risk_tier = TRANCHE_META[t]
        sum_rows.append((
            t, t_label, risk_tier, nc, round(100.0 * nc / max(1, tot_c), 2),
            len(d["halls"]), d["rust"], round(100.0 * d["rust"] / max(1, nc), 1),
            round(d["nn_sum"] / max(1, nc), 2), now_utc,
        ))

    conn.execute("DROP TABLE IF EXISTS jw_tranche_summary")
    conn.execute("""
        CREATE TABLE jw_tranche_summary (
            tranche TEXT PRIMARY KEY,
            tranche_label TEXT NOT NULL,
            risk_tier TEXT NOT NULL,
            congregations INTEGER NOT NULL,
            pct_us_congs REAL NOT NULL,
            unique_halls INTEGER NOT NULL,
            rust_aging_congs INTEGER NOT NULL,
            rust_aging_pct REAL NOT NULL,
            mean_nn_miles REAL NOT NULL,
            updated_utc TEXT NOT NULL
        )
    """)
    conn.executemany(
        "INSERT INTO jw_tranche_summary VALUES (?,?,?,?,?,?,?,?,?,?)",
        sum_rows,
    )
    conn.commit()
    return sum_rows


def main() -> None:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    sum_rows = build_tranches(conn)
    conn.close()
    print("[OK] Built jw_congregation_risk_tranches & jw_tranche_summary:")
    for r in sum_rows:
        print(f"  {r[0]} | {r[1]:46s} | congs={r[3]:4d} ({r[4]:5.2f}%) | halls={r[5]:4d} | rust={r[6]:3d} ({r[7]:4.1f}%) | mean_nn={r[8]:4.1f} mi")


if __name__ == "__main__":
    main()
