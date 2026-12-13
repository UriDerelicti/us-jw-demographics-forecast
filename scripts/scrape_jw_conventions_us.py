#!/usr/bin/env python3
"""
scrape_jw_conventions_us.py (Standard-Library Only)

Polite, single-threaded, rate-limit-compliant adaptive-quadtree collector for
public U.S. Regional Conventions from `https://hub.jw.org/meetings/api/meeting-search?eventTypes=convention`.

Stores results longitudinally in `data/us_watchtower_panel_1950_2025.sqlite`
(additive table `jw_conventions`, safe to re-run annually without overwriting prior seasons).
"""

import json
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/home/rumple/projects/us-jw-demographics-forecast")
DB_PATH = ROOT / "data" / "us_watchtower_panel_1950_2025.sqlite"

EN_GUID = "bafaf6d8-1e69-47c2-abcb-b3bdfc28eebe"
API_SEARCH = "https://hub.jw.org/meetings/api/meeting-search"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

SUBDIVIDE_THRESHOLD = 24  # API caps venues (items) at 25/query
MIN_SPAN_DEG = 0.05
DELAY_SEC = 1.5
MAX_RETRIES = 3

US_STATE_CODES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM",
    "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD",
    "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
    "PR", "VI", "GU", "AS", "MP",
}

# Coarse grid across CONUS (3 x 5 = 15 tiles) + AK + HI + PR
INITIAL_TILES = []
for i in range(3):
    sw_lat = round(24.4 + i * 8.4, 4)
    ne_lat = round(24.4 + (i + 1) * 8.4, 4)
    for j in range(5):
        sw_lon = round(-124.8 + j * 11.6, 4)
        ne_lon = round(-124.8 + (j + 1) * 11.6, 4)
        INITIAL_TILES.append((sw_lat, sw_lon, ne_lat, ne_lon))
INITIAL_TILES.extend([
    (51.0, -170.0, 71.5, -130.0),  # Alaska
    (18.8, -160.5, 22.4, -154.7),  # Hawaii
    (17.6, -67.4, 18.6, -64.5),    # PR / USVI
])


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_us_state(event_name: str, venue_name: str, address: str):
    is_usa = 0
    state = None
    for txt in (address or "", event_name or "", venue_name or ""):
        m = re.search(r"\b([A-Z]{2})\s+\d{5}(?:-\d{4})?\b", txt)
        if m and m.group(1) in US_STATE_CODES:
            state = m.group(1)
            is_usa = 1
            break
    if state is None:
        for txt in (event_name or "", venue_name or ""):
            m2 = re.search(r",\s*([A-Z]{2})\b|\b([A-Z]{2})\s*$", txt)
            cand = (m2.group(1) or m2.group(2)) if m2 else None
            if cand and cand in US_STATE_CODES:
                state = cand
                is_usa = 1
                break
    if state in ("PR", "VI", "GU", "AS", "MP"):
        is_usa = 1
    return is_usa, state


def is_assembly_hall(venue_name: str) -> int:
    v = (venue_name or "").lower()
    return 1 if (
        "assembly hall" in v
        or "salón de asambleas" in v
        or "salon de asambleas" in v
        or "jehovah's witnesses" in v
        or "testigos de jehová" in v
    ) else 0


def fetch_json(url: str, timeout: int = 20):
    last_err = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 429:
                ra = e.headers.get("Retry-After")
                wait = float(ra) if (ra and ra.isdigit()) else min(90.0, 25.0 * attempt)
                print(f"[RATE_LIMIT] HTTP 429; sleeping {wait:.0f}s...", flush=True)
                time.sleep(wait)
            elif attempt < MAX_RETRIES:
                time.sleep(2.0 * attempt)
        except Exception as e:
            last_err = e
            if attempt < MAX_RETRIES:
                time.sleep(2.0 * attempt)
    raise RuntimeError(f"Failed after {MAX_RETRIES} retries: {last_err}")


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS jw_conventions (
            conv_id TEXT PRIMARY KEY,
            venue_id TEXT NOT NULL,
            season_year INTEGER,
            theme TEXT,
            venue_name TEXT,
            is_assembly_hall INTEGER NOT NULL DEFAULT 0,
            event_name TEXT,
            language_guid TEXT,
            language_name TEXT,
            start_date TEXT,
            end_date TEXT,
            address TEXT,
            state_us TEXT,
            is_usa INTEGER NOT NULL DEFAULT 0,
            latitude REAL,
            longitude REAL,
            scraped_utc TEXT NOT NULL
        );
    """)
    conn.commit()


def query_tile(sw_lat: float, sw_lon: float, ne_lat: float, ne_lon: float):
    mid_lat = 0.5 * (sw_lat + ne_lat)
    mid_lon = 0.5 * (sw_lon + ne_lon)
    params = [
        ("first", "50"),
        ("northEastLatitude", f"{ne_lat:.6f}"),
        ("northEastLongitude", f"{ne_lon:.6f}"),
        ("southWestLatitude", f"{sw_lat:.6f}"),
        ("southWestLongitude", f"{sw_lon:.6f}"),
        ("searchLatitude", f"{mid_lat:.6f}"),
        ("searchLongitude", f"{mid_lon:.6f}"),
        ("eventTypes", "convention"),
        ("siteLanguageGuid", EN_GUID),
        ("isInitialLocationSearch", "false"),
    ]
    url = API_SEARCH + "?" + urllib.parse.urlencode(params)
    time.sleep(DELAY_SEC)
    return fetch_json(url)


def main() -> None:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    init_db(conn)
    lang_map = dict(conn.execute("SELECT language_guid, name FROM jw_languages").fetchall())

    queue = list(INITIAL_TILES)
    t0 = time.time()
    n_req = 0
    now = utc_now()

    while queue:
        sw_lat, sw_lon, ne_lat, ne_lon = queue.pop(0)
        try:
            data = query_tile(sw_lat, sw_lon, ne_lat, ne_lon)
        except Exception as e:
            print(f"[WARN] Tile ({sw_lat},{sw_lon},{ne_lat},{ne_lon}) failed: {e}", flush=True)
            continue
        n_req += 1
        items = data.get("items") or []
        rows = []
        for it in items:
            vid = it.get("id") or ""
            lat = it.get("latitude")
            lon = it.get("longitude")
            for c in it.get("conventions") or []:
                cid = c.get("id")
                if not cid:
                    continue
                sdate = c.get("startDate") or ""
                syear = int(sdate[:4]) if len(sdate) >= 4 and sdate[:4].isdigit() else None
                vname = c.get("venueName") or ""
                ename = c.get("eventName") or ""
                addr = (c.get("address") or "").replace("\r\n", ", ").strip(" ,")
                lguid = c.get("languageGuid") or ""
                lname = lang_map.get(lguid, "")
                is_usa, st = parse_us_state(ename, vname, addr)
                rows.append((
                    cid, vid, syear, c.get("theme") or "", vname,
                    is_assembly_hall(vname), ename, lguid, lname,
                    sdate, c.get("endDate") or "", addr, st, is_usa,
                    float(lat) if lat is not None else None,
                    float(lon) if lon is not None else None,
                    now,
                ))
        if rows:
            conn.executemany(
                "INSERT OR REPLACE INTO jw_conventions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
            conn.commit()

        lat_span = ne_lat - sw_lat
        lon_span = ne_lon - sw_lon
        if len(items) >= SUBDIVIDE_THRESHOLD and max(lat_span, lon_span) > MIN_SPAN_DEG:
            mid_lat = 0.5 * (sw_lat + ne_lat)
            mid_lon = 0.5 * (sw_lon + ne_lon)
            queue.extend([
                (sw_lat, sw_lon, mid_lat, mid_lon),
                (sw_lat, mid_lon, mid_lat, ne_lon),
                (mid_lat, sw_lon, ne_lat, mid_lon),
                (mid_lat, mid_lon, ne_lat, ne_lon),
            ])

    us_tot = conn.execute(
        "SELECT season_year, COUNT(*), COUNT(DISTINCT venue_id), SUM(is_assembly_hall) "
        "FROM jw_conventions WHERE is_usa=1 AND (state_us IS NULL OR state_us NOT IN ('PR','VI','GU','AS','MP')) "
        "GROUP BY season_year ORDER BY season_year"
    ).fetchall()
    print(f"[DONE] reqs={n_req} elapsed={time.time()-t0:.1f}s | US 50+DC summary (year, convs, venues, in_assembly_halls): {us_tot}", flush=True)
    conn.close()


if __name__ == "__main__":
    main()
