#!/usr/bin/env python3
"""
scrape_jw_halls_us.py (Standard-Library Only)

Polite, resumable adaptive-quadtree collector for public U.S. Kingdom Hall and
congregation listings from `https://hub.jw.org/meetings/api/meeting-search`.

Writes four additive tables into `data/us_watchtower_panel_1950_2025.sqlite`
(using WAL mode so existing tables are never modified):
  - jw_languages      (language_guid -> name, vernacular_name)
  - jw_kingdom_halls  (hall_id, latitude, longitude, scraped_utc)
  - jw_congregations  (cong_id, hall_id, record_type, name, language_guid,
                       language_name, address, state_us, is_usa, phone,
                       is_private_home, midweek_day, midweek_time,
                       weekend_day, weekend_time, scraped_utc)
  - jw_scrape_tiles   (tile_key, sw_lat, sw_lon, ne_lat, ne_lon,
                       status, items_found, congs_found, updated_utc)

Subdivides any tile returning >= 24 items (API cap is 25 physical halls/query)
down to MIN_SPAN_DEG = 0.02 deg (~2 km). Safe to interrupt and re-run.
"""

import concurrent.futures
import json
import re
import sqlite3
import sys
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
API_LANGS = f"https://hub.jw.org/meetings/api/languages?languageGuid={EN_GUID}"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

SUBDIVIDE_THRESHOLD = 24  # API caps physical hall items at 25
MIN_SPAN_DEG = 0.02       # ~2 km floor (prevents infinite recursion if >=24 halls overlap)
DELAY_SEC = 1.5           # polite single-threaded pacing (~0.65 req/s, avoids HTTP 429)
MAX_RETRIES = 3
WORKERS = 1               # strictly single-threaded to respect hub.jw.org rate limits

US_STATE_CODES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
    "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
    "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM",
    "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD",
    "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
    "PR", "VI", "GU", "AS", "MP",
}

# Initial coarse tiles covering CONUS, Alaska, Hawaii, Puerto Rico / USVI
# (Kept reasonably sized so initial queries stay fast and avoid huge-box timeouts)
INITIAL_TILES = []
# CONUS: lat 24.4..49.4 (step 5.0), lon -124.8..-66.8 (step 5.8) -> 5 x 10 = 50 tiles
for i in range(5):
    sw_lat = round(24.4 + i * 5.0, 4)
    ne_lat = round(24.4 + (i + 1) * 5.0, 4)
    for j in range(10):
        sw_lon = round(-124.8 + j * 5.8, 4)
        ne_lon = round(-124.8 + (j + 1) * 5.8, 4)
        INITIAL_TILES.append((sw_lat, sw_lon, ne_lat, ne_lon))
# Alaska (split into 4 boxes)
INITIAL_TILES.extend([
    (51.0, -170.0, 62.0, -150.0),
    (51.0, -150.0, 62.0, -130.0),
    (62.0, -170.0, 71.5, -150.0),
    (62.0, -150.0, 71.5, -130.0),
])
# Hawaii
INITIAL_TILES.append((18.8, -160.5, 22.4, -154.7))
# Puerto Rico & USVI
INITIAL_TILES.append((17.6, -67.4, 18.6, -64.5))


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def tile_key(sw_lat: float, sw_lon: float, ne_lat: float, ne_lon: float) -> str:
    return f"{sw_lat:.5f},{sw_lon:.5f},{ne_lat:.5f},{ne_lon:.5f}"


def parse_us_state(name: str, address: str):
    """Identify whether a congregation is in the U.S. (50 states + DC/territories) and extract state code."""
    is_usa = 0
    state = None
    if name and "(USA)" in name:
        is_usa = 1
        m = re.search(r"\b([A-Z]{2})\s*\(USA\)", name)
        if m and m.group(1) in US_STATE_CODES:
            state = m.group(1)
    if state is None and address:
        m2 = re.search(r"\b([A-Z]{2})\s+\d{5}(?:-\d{4})?\b", address)
        if m2 and m2.group(1) in US_STATE_CODES:
            state = m2.group(1)
            is_usa = 1
    if name and ("(Puerto Rico)" in name or "(Virgin Islands" in name):
        state = "PR" if "Puerto Rico" in name else "VI"
    return is_usa, state


class RateLimitError(RuntimeError):
    """Raised when hub.jw.org returns HTTP 429 (never subdivide on rate limit)."""


def fetch_json(url: str, timeout: int = 15, retries: int = MAX_RETRIES):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 429:
                ra = e.headers.get("Retry-After")
                wait = float(ra) if (ra and ra.isdigit()) else min(120.0, 20.0 * attempt)
                print(f"[RATE_LIMIT] HTTP 429; sleeping {wait:.0f}s before retry {attempt}/{retries}...", flush=True)
                time.sleep(wait)
                if attempt == retries:
                    raise RateLimitError(f"HTTP 429 after {retries} retries") from e
            elif attempt < retries:
                time.sleep(min(6.0, 1.5 * attempt))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_err = e
            if attempt < retries:
                time.sleep(min(6.0, 1.5 * attempt))
    raise RuntimeError(f"Failed after {retries} retries: {last_err}")


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS jw_languages (
            language_guid TEXT PRIMARY KEY,
            name TEXT,
            vernacular_name TEXT,
            script TEXT
        );
        CREATE TABLE IF NOT EXISTS jw_kingdom_halls (
            hall_id TEXT PRIMARY KEY,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            scraped_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jw_congregations (
            cong_id TEXT PRIMARY KEY,
            hall_id TEXT NOT NULL,
            record_type TEXT NOT NULL,
            name TEXT,
            language_guid TEXT,
            language_name TEXT,
            address TEXT,
            state_us TEXT,
            is_usa INTEGER NOT NULL DEFAULT 0,
            phone TEXT,
            is_private_home INTEGER,
            midweek_day INTEGER,
            midweek_time TEXT,
            weekend_day INTEGER,
            weekend_time TEXT,
            scraped_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jw_scrape_tiles (
            tile_key TEXT PRIMARY KEY,
            sw_lat REAL NOT NULL,
            sw_lon REAL NOT NULL,
            ne_lat REAL NOT NULL,
            ne_lon REAL NOT NULL,
            status TEXT NOT NULL,
            items_found INTEGER,
            congs_found INTEGER,
            updated_utc TEXT NOT NULL
        );
    """)
    conn.commit()


def load_languages(conn: sqlite3.Connection) -> dict:
    cur = conn.execute("SELECT language_guid, name FROM jw_languages")
    existing = dict(cur.fetchall())
    if len(existing) > 50:
        return existing
    data = fetch_json(API_LANGS, timeout=25)
    langs = data if isinstance(data, list) else data.get("items", data.get("languages", []))
    rows = []
    out = {}
    for x in langs:
        guid = x.get("guid") or x.get("languageGuid") or x.get("id")
        name = x.get("name") or x.get("englishName") or ""
        vern = x.get("vernacularName") or x.get("vernacular") or ""
        script = x.get("script") or ""
        if guid:
            rows.append((guid, name, vern, script))
            out[guid] = name
    if rows:
        conn.executemany(
            "INSERT OR REPLACE INTO jw_languages VALUES (?,?,?,?)", rows
        )
        conn.commit()
    return out


def query_tile(sw_lat: float, sw_lon: float, ne_lat: float, ne_lon: float):
    mid_lat = 0.5 * (sw_lat + ne_lat)
    mid_lon = 0.5 * (sw_lon + ne_lon)
    span = max(ne_lat - sw_lat, ne_lon - sw_lon)
    # Fast timeout on large tiles so dense areas subdivide immediately rather than stalling
    timeout = 8 if span > 1.0 else 15
    retries = 1 if span > 1.0 else MAX_RETRIES
    params = [
        ("first", "50"),
        ("northEastLatitude", f"{ne_lat:.6f}"),
        ("northEastLongitude", f"{ne_lon:.6f}"),
        ("southWestLatitude", f"{sw_lat:.6f}"),
        ("southWestLongitude", f"{sw_lon:.6f}"),
        ("searchLatitude", f"{mid_lat:.6f}"),
        ("searchLongitude", f"{mid_lon:.6f}"),
        ("eventTypes", "congregation"),
        ("eventTypes", "congregationGroup"),
        ("siteLanguageGuid", EN_GUID),
        ("isInitialLocationSearch", "false"),
    ]
    url = API_SEARCH + "?" + urllib.parse.urlencode(params)
    time.sleep(DELAY_SEC)
    return fetch_json(url, timeout=timeout, retries=retries)


def store_items(conn: sqlite3.Connection, items: list, lang_map: dict, now: str) -> int:
    hall_rows = []
    cong_rows = []
    for it in items:
        hid = it.get("id")
        lat = it.get("latitude")
        lon = it.get("longitude")
        if not hid or lat is None or lon is None:
            continue
        hall_rows.append((hid, float(lat), float(lon), now))
        for rtype, field in (("congregation", "congregationMeetings"), ("group", "congregationGroupMeetings")):
            for c in it.get(field) or []:
                cid = c.get("id")
                if not cid:
                    continue
                name = c.get("name") or ""
                addr = (c.get("address") or "").replace("\r\n", ", ").strip(" ,")
                lguid = c.get("languageGuid") or ""
                lname = lang_map.get(lguid, "")
                is_usa, st = parse_us_state(name, addr)
                cong_rows.append((
                    cid, hid, rtype, name, lguid, lname, addr, st, is_usa,
                    c.get("phoneNumber") or "",
                    1 if c.get("isPrivateHome") else 0,
                    c.get("midweekMeetingDay"),
                    c.get("midweekMeetingTime") or "",
                    c.get("weekendMeetingDay"),
                    c.get("weekendMeetingTime") or "",
                    now,
                ))
    if hall_rows:
        conn.executemany(
            "INSERT OR REPLACE INTO jw_kingdom_halls VALUES (?,?,?,?)", hall_rows
        )
    if cong_rows:
        conn.executemany(
            "INSERT OR REPLACE INTO jw_congregations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            cong_rows,
        )
    return len(cong_rows)


def main() -> None:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    init_db(conn)
    lang_map = load_languages(conn)
    print(f"[INFO] Loaded {len(lang_map)} language definitions.", flush=True)

    # Seed initial tiles if not already present
    now = utc_now()
    for sw_lat, sw_lon, ne_lat, ne_lon in INITIAL_TILES:
        tk = tile_key(sw_lat, sw_lon, ne_lat, ne_lon)
        conn.execute(
            "INSERT OR IGNORE INTO jw_scrape_tiles VALUES (?,?,?,?,?,'pending',NULL,NULL,?)",
            (tk, sw_lat, sw_lon, ne_lat, ne_lon, now),
        )
    conn.commit()

    processed = 0
    t0 = time.time()

    def _fetch_one(tile_row):
        tk, sw_lat, sw_lon, ne_lat, ne_lon = tile_row
        try:
            return tk, sw_lat, sw_lon, ne_lat, ne_lon, query_tile(sw_lat, sw_lon, ne_lat, ne_lon), None, False
        except RateLimitError as e:
            return tk, sw_lat, sw_lon, ne_lat, ne_lon, None, str(e), True
        except Exception as e:
            return tk, sw_lat, sw_lon, ne_lat, ne_lon, None, str(e), False

    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        while True:
            batch = conn.execute(
                "SELECT tile_key, sw_lat, sw_lon, ne_lat, ne_lon FROM jw_scrape_tiles "
                "WHERE status='pending' ORDER BY (ne_lat - sw_lat) DESC LIMIT ?",
                (WORKERS * 4,),
            ).fetchall()
            if not batch:
                break
            hit_rate_limit = False
            for tk, sw_lat, sw_lon, ne_lat, ne_lon, data, err, is_rl in ex.map(_fetch_one, batch):
                now = utc_now()
                lat_span = ne_lat - sw_lat
                lon_span = ne_lon - sw_lon
                if err is not None:
                    if is_rl:
                        # Leave tile 'pending' and pause cleanly — NEVER subdivide on 429!
                        hit_rate_limit = True
                        continue
                    if max(lat_span, lon_span) > MIN_SPAN_DEG * 2:
                        mid_lat = 0.5 * (sw_lat + ne_lat)
                        mid_lon = 0.5 * (sw_lon + ne_lon)
                        for child in (
                            (sw_lat, sw_lon, mid_lat, mid_lon),
                            (sw_lat, mid_lon, mid_lat, ne_lon),
                            (mid_lat, sw_lon, ne_lat, mid_lon),
                            (mid_lat, mid_lon, ne_lat, ne_lon),
                        ):
                            conn.execute(
                                "INSERT OR IGNORE INTO jw_scrape_tiles VALUES (?,?,?,?,?,'pending',NULL,NULL,?)",
                                (tile_key(*child), *child, now),
                            )
                        conn.execute(
                            "UPDATE jw_scrape_tiles SET status='subdivided_timeout', updated_utc=? WHERE tile_key=?",
                            (now, tk),
                        )
                    else:
                        conn.execute(
                            "UPDATE jw_scrape_tiles SET status='error', updated_utc=? WHERE tile_key=?",
                            (now, tk),
                        )
                        print(f"[WARN] Tile {tk} failed: {err}", flush=True)
                    processed += 1
                    continue

                items = data.get("items") or []
                n_congs = store_items(conn, items, lang_map, now)
                if len(items) >= SUBDIVIDE_THRESHOLD and max(lat_span, lon_span) > MIN_SPAN_DEG:
                    mid_lat = 0.5 * (sw_lat + ne_lat)
                    mid_lon = 0.5 * (sw_lon + ne_lon)
                    for child in (
                        (sw_lat, sw_lon, mid_lat, mid_lon),
                        (sw_lat, mid_lon, mid_lat, ne_lon),
                        (mid_lat, sw_lon, ne_lat, mid_lon),
                        (mid_lat, mid_lon, ne_lat, ne_lon),
                    ):
                        conn.execute(
                            "INSERT OR IGNORE INTO jw_scrape_tiles VALUES (?,?,?,?,?,'pending',NULL,NULL,?)",
                            (tile_key(*child), *child, now),
                        )
                    status = "subdivided"
                else:
                    status = "done"

                conn.execute(
                    "UPDATE jw_scrape_tiles SET status=?, items_found=?, congs_found=?, updated_utc=? WHERE tile_key=?",
                    (status, len(items), n_congs, now, tk),
                )
                processed += 1

            conn.commit()
            if hit_rate_limit:
                print("[RATE_LIMIT] Pausing 60s before continuing...", flush=True)
                time.sleep(60.0)
            if processed % 25 == 0 and processed > 0:
                pend = conn.execute("SELECT COUNT(*) FROM jw_scrape_tiles WHERE status='pending'").fetchone()[0]
                halls = conn.execute("SELECT COUNT(*) FROM jw_kingdom_halls").fetchone()[0]
                us_c = conn.execute(
                    "SELECT COUNT(*) FROM jw_congregations WHERE is_usa=1 AND record_type='congregation'"
                ).fetchone()[0]
                print(
                    f"[PROG] batch_done={processed} pending={pend} halls={halls} "
                    f"us_congs={us_c} elapsed={time.time()-t0:.0f}s",
                    flush=True,
                )

    halls = conn.execute("SELECT COUNT(*) FROM jw_kingdom_halls").fetchone()[0]
    us_c = conn.execute("SELECT COUNT(*) FROM jw_congregations WHERE is_usa=1 AND record_type='congregation'").fetchone()[0]
    us_g = conn.execute("SELECT COUNT(*) FROM jw_congregations WHERE is_usa=1 AND record_type='group'").fetchone()[0]
    us_halls = conn.execute("SELECT COUNT(DISTINCT hall_id) FROM jw_congregations WHERE is_usa=1").fetchone()[0]
    errs = conn.execute("SELECT COUNT(*) FROM jw_scrape_tiles WHERE status='error'").fetchone()[0]
    print(
        f"[DONE] elapsed={time.time()-t0:.1f}s | total_halls={halls} | "
        f"us_halls={us_halls} | us_congs={us_c} | us_groups={us_g} | tile_errors={errs}",
        flush=True,
    )
    conn.close()


if __name__ == "__main__":
    main()
