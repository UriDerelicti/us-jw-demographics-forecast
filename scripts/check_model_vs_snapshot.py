#!/usr/bin/env python3
"""
scripts/check_model_vs_snapshot.py (Standard-Library Only)

Archives the current `jw_congregations` & `jw_kingdom_halls` tables in
`data/us_watchtower_panel_1950_2025.sqlite` into append-only snapshot tables
(`jw_congregation_snapshots`, `jw_snapshot_summary`), computes congregation &
hall diffs against the previous snapshot, compares live U.S. counts against
the frozen `LB-1` / `LB-2` trajectories in `outputs/preregistered_2026_2028.json`,
and emits:
  - outputs/snapshots/<YYYY-MM-DD>_validation.md   (full audit report)
  - outputs/snapshots/<YYYY-MM-DD>_summary.txt     (concise Telegram/Signal alert)
"""

import argparse
import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from build_risk_tranches import build_tranches

ROOT = Path("/home/rumple/projects/us-jw-demographics-forecast")
DB_PATH = ROOT / "data" / "us_watchtower_panel_1950_2025.sqlite"
PREREG_PATH = ROOT / "outputs" / "preregistered_2026_2028.json"
SNAP_DIR = ROOT / "outputs" / "snapshots"


def init_snapshot_tables(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS jw_congregation_snapshots (
            snapshot_date TEXT NOT NULL,
            cong_id TEXT NOT NULL,
            hall_id TEXT NOT NULL,
            record_type TEXT NOT NULL,
            name TEXT,
            language_name TEXT,
            state_us TEXT,
            is_usa INTEGER NOT NULL,
            latitude REAL,
            longitude REAL,
            PRIMARY KEY (snapshot_date, cong_id)
        );
        CREATE TABLE IF NOT EXISTS jw_snapshot_summary (
            snapshot_date TEXT PRIMARY KEY,
            recorded_utc TEXT NOT NULL,
            scrape_complete INTEGER NOT NULL,
            pending_tiles INTEGER NOT NULL,
            us_halls INTEGER NOT NULL,
            us_congs INTEGER NOT NULL,
            us_groups INTEGER NOT NULL,
            english_congs INTEGER NOT NULL,
            spanish_congs INTEGER NOT NULL,
            other_lang_congs INTEGER NOT NULL,
            congs_per_hall REAL NOT NULL,
            prev_snapshot_date TEXT,
            added_congs INTEGER,
            closed_congs INTEGER,
            net_cong_delta INTEGER,
            closed_halls INTEGER,
            annualized_closure_pct REAL,
            model_lb1_interp REAL,
            model_lb2_interp REAL,
            status_flag TEXT
        );
        CREATE TABLE IF NOT EXISTS jw_tranche_snapshots (
            snapshot_date TEXT NOT NULL,
            tranche TEXT NOT NULL,
            tranche_label TEXT NOT NULL,
            congregations INTEGER NOT NULL,
            unique_halls INTEGER NOT NULL,
            rust_aging_congs INTEGER NOT NULL,
            prev_congs INTEGER,
            net_delta INTEGER,
            PRIMARY KEY (snapshot_date, tranche)
        );
    """)
    conn.commit()


def interp_model(prereg: dict, bid: str, snap_dt: date) -> float:
    """Linearly interpolate SY2025..SY2028 anchored C(t) at snap_dt (SY ends Aug 31)."""
    anchors = [(date(2025, 8, 31), float(prereg["sy2025_actuals"]["C"]))]
    for yr in ("2026", "2027", "2028"):
        anchors.append((date(int(yr), 8, 31), float(prereg["branches"][bid]["years"][yr]["C_anchored"])))
    if snap_dt <= anchors[0][0]:
        return anchors[0][1]
    if snap_dt >= anchors[-1][0]:
        return anchors[-1][1]
    for i in range(len(anchors) - 1):
        d0, v0 = anchors[i]
        d1, v1 = anchors[i + 1]
        if d0 <= snap_dt <= d1:
            frac = (snap_dt - d0).days / max(1, (d1 - d0).days)
            return v0 + frac * (v1 - v0)
    return anchors[-1][1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat(), help="Snapshot date YYYY-MM-DD")
    args = ap.parse_args()
    snap_date = args.date
    snap_dt = date.fromisoformat(snap_date)
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    init_snapshot_tables(conn)

    # Archive current live jw_congregations joined with jw_kingdom_halls
    conn.execute("DELETE FROM jw_congregation_snapshots WHERE snapshot_date=?", (snap_date,))
    conn.execute("""
        INSERT INTO jw_congregation_snapshots
        SELECT ?, c.cong_id, c.hall_id, c.record_type, c.name, c.language_name,
               c.state_us, c.is_usa, h.latitude, h.longitude
        FROM jw_congregations c
        LEFT JOIN jw_kingdom_halls h ON c.hall_id = h.hall_id
        WHERE c.is_usa = 1
    """, (snap_date,))

    pending = conn.execute("SELECT COUNT(*) FROM jw_scrape_tiles WHERE status='pending'").fetchone()[0]
    complete = 1 if pending == 0 else 0

    us_congs = conn.execute(
        "SELECT COUNT(*) FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='congregation'",
        (snap_date,),
    ).fetchone()[0]
    us_groups = conn.execute(
        "SELECT COUNT(*) FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='group'",
        (snap_date,),
    ).fetchone()[0]
    us_halls = conn.execute(
        "SELECT COUNT(DISTINCT hall_id) FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='congregation'",
        (snap_date,),
    ).fetchone()[0]
    en_c = conn.execute(
        "SELECT COUNT(*) FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='congregation' AND language_name='English'",
        (snap_date,),
    ).fetchone()[0]
    es_c = conn.execute(
        "SELECT COUNT(*) FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='congregation' AND language_name='Spanish'",
        (snap_date,),
    ).fetchone()[0]
    oth_c = max(0, us_congs - en_c - es_c)
    cph = round(us_congs / us_halls, 4) if us_halls > 0 else 0.0

    # Diff against previous snapshot (if any)
    prev_row = conn.execute(
        "SELECT snapshot_date, us_congs FROM jw_snapshot_summary WHERE snapshot_date < ? ORDER BY snapshot_date DESC LIMIT 1",
        (snap_date,),
    ).fetchone()

    prev_date = prev_row[0] if prev_row else None
    added = closed = net_d = closed_halls = None
    ann_pct = None
    if prev_date:
        cur_ids = {r[0] for r in conn.execute(
            "SELECT cong_id FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='congregation'", (snap_date,)
        )}
        prev_ids = {r[0] for r in conn.execute(
            "SELECT cong_id FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='congregation'", (prev_date,)
        )}
        cur_h = {r[0] for r in conn.execute(
            "SELECT DISTINCT hall_id FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='congregation'", (snap_date,)
        )}
        prev_h = {r[0] for r in conn.execute(
            "SELECT DISTINCT hall_id FROM jw_congregation_snapshots WHERE snapshot_date=? AND record_type='congregation'", (prev_date,)
        )}
        added = len(cur_ids - prev_ids)
        closed = len(prev_ids - cur_ids)
        net_d = us_congs - len(prev_ids)
        closed_halls = len(prev_h - cur_h)
        days = max(1, (snap_dt - date.fromisoformat(prev_date)).days)
        if len(prev_ids) > 0:
            ann_pct = round(((us_congs / len(prev_ids)) ** (365.25 / days) - 1.0) * 100.0, 2)

    prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8")) if PREREG_PATH.exists() else None
    lb1_c = round(interp_model(prereg, "LB-1", snap_dt), 1) if prereg else None
    lb2_c = round(interp_model(prereg, "LB-2", snap_dt), 1) if prereg else None

    if not complete:
        flag = f"INCOMPLETE_SCRAPE (pending_tiles={pending})"
    elif ann_pct is not None and ann_pct > -0.75:
        flag = "WATCH: closure rate <= 0.75%/yr (favors LB-1 / falsifies rapid stress)"
    elif lb2_c is not None and us_congs < lb2_c:
        flag = "FASTER_THAN_LB2 (contraction exceeding stress projection)"
    elif lb1_c is not None and us_congs <= lb1_c:
        flag = "ON_TRACK (between LB-1 and LB-2 envelope)"
    elif prev_date is not None and lb1_c is not None and us_congs > lb1_c:
        flag = "SLOWER_THAN_LB1 (contraction slower than trend floor)"
    else:
        flag = "BASELINE_RECORDED"

    # Rebuild T1-T7 operational-failure risk tranches & archive per-tranche counts/deltas
    tranche_rows = build_tranches(conn)
    prev_tranches = {}
    if prev_date:
        prev_tranches = dict(conn.execute(
            "SELECT tranche, congregations FROM jw_tranche_snapshots WHERE snapshot_date=?",
            (prev_date,),
        ).fetchall())
    tranche_report = []
    for r in tranche_rows:
        t_code, t_lbl, _tier, t_congs, t_pct, t_halls, t_rust, _rpct, _nn, _u = r
        p_c = prev_tranches.get(t_code)
        t_delta = (t_congs - p_c) if p_c is not None else None
        conn.execute(
            "INSERT OR REPLACE INTO jw_tranche_snapshots VALUES (?,?,?,?,?,?,?,?)",
            (snap_date, t_code, t_lbl, t_congs, t_halls, t_rust, p_c, t_delta),
        )
        tranche_report.append((t_code, t_lbl, t_congs, t_pct, t_halls, t_rust, t_delta))

    conn.execute("""
        INSERT OR REPLACE INTO jw_snapshot_summary VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        snap_date, now_utc, complete, pending, us_halls, us_congs, us_groups,
        en_c, es_c, oth_c, cph, prev_date, added, closed, net_d, closed_halls,
        ann_pct, lb1_c, lb2_c, flag,
    ))
    conn.commit()
    conn.close()

    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    summary_lines = [
        f"JW U.S. Congregation Snapshot ({snap_date})",
        f"Status: {flag}",
        f"U.S. Congregations: {us_congs:,} (EN: {en_c:,} | ES: {es_c:,} | Other: {oth_c:,})",
        f"Physical Halls: {us_halls:,} ({cph:.2f} congs/hall) | Groups: {us_groups:,}",
    ]
    if lb1_c is not None and lb2_c is not None:
        summary_lines.append(f"Model Envelope ({snap_date}): LB-1={lb1_c:,.0f} | LB-2={lb2_c:,.0f} | Diff vs LB-2={us_congs - lb2_c:+,.0f}")
    if prev_date:
        summary_lines.append(
            f"Diff vs {prev_date}: +{added} added / -{closed} closed (net {net_d:+d}, {ann_pct:+.2f}%/yr) | Halls closed: {closed_halls}"
        )
    summary_lines.append("Risk Tranches (T1-T7):")
    for t_code, t_lbl, t_congs, t_pct, t_halls, t_rust, t_delta in tranche_report:
        d_str = f" (Δ {t_delta:+d})" if t_delta is not None else ""
        summary_lines.append(f"  {t_code}: {t_congs:,}{d_str} | {t_lbl} [Rust/Midwest={t_rust}]")
    summary_txt = "\n".join(summary_lines) + "\n"
    (SNAP_DIR / f"{snap_date}_summary.txt").write_text(summary_txt, encoding="utf-8")

    tranche_md_rows = [
        "| Tranche | Description | Congs (% U.S.) | Halls | Rust/Midwest | Net Δ vs. Prev |",
        "| :---: | :--- | :---: | :---: | :---: | :---: |",
    ]
    for t_code, t_lbl, t_congs, t_pct, t_halls, t_rust, t_delta in tranche_report:
        d_str = f"`{t_delta:+d}`" if t_delta is not None else "*(baseline)*"
        tranche_md_rows.append(
            f"| **`{t_code}`** | {t_lbl} | `{t_congs:,}` (`{t_pct:.1f}%`) | `{t_halls:,}` | `{t_rust:,}` | {d_str} |"
        )

    md_txt = f"""# U.S. JW Congregation Snapshot Validation — `{snap_date}`

- **Recorded (UTC):** `{now_utc}`
- **Scrape Complete:** `{bool(complete)}` (`pending_tiles = {pending}`)
- **Diagnostic Flag:** `{flag}`

| Metric | Observed (`{snap_date}`) | Notes |
| :--- | :---: | :--- |
| U.S. Congregations (`C`) | `{us_congs:,}` | EN `{en_c:,}` / ES `{es_c:,}` / Other `{oth_c:,}` |
| U.S. Physical Halls (`H`) | `{us_halls:,}` | `{cph:.4f}` congregations per hall |
| U.S. Language Groups | `{us_groups:,}` | Excluded from `C` |
| Model `LB-1` Interpolated `C` | `{lb1_c:,.1f}` | Gap: `{us_congs - lb1_c:+,.1f}` |
| Model `LB-2` Interpolated `C` | `{lb2_c:,.1f}` | Gap: `{us_congs - lb2_c:+,.1f}` |

### Operational-Failure Risk Tranches (`T1`–`T7`)
{chr(10).join(tranche_md_rows)}
"""
    if prev_date:
        md_txt += f"\n### Diff vs. Previous Snapshot (`{prev_date}`)\n- Added: `{added}` | Closed: `{closed}` | Net Δ: `{net_d:+d}` (`{ann_pct:+.2f}%/yr`) | Physical Halls Closed: `{closed_halls}`\n"
    (SNAP_DIR / f"{snap_date}_validation.md").write_text(md_txt, encoding="utf-8")
    print(summary_txt)


if __name__ == "__main__":
    main()
