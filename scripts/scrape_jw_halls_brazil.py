#!/usr/bin/env python3
"""
scrape_jw_halls_brazil.py (Standard-Library Only)

Polite, single-threaded, rate-limit-compliant adaptive-quadtree collector for
public Brazil Kingdom Hall and congregation listings from
`https://hub.jw.org/meetings/api/meeting-search`.

Stores results in separate additive tables in `data/us_watchtower_panel_1950_2025.sqlite`
so U.S. tables are never modified:
  - jw_brazil_halls
  - jw_brazil_congregations
  - jw_brazil_scrape_tiles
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

SUBDIVIDE_THRESHOLD = 24  # API caps physical hall items at 25
MIN_SPAN_DEG = 0.02       # ~2 km floor
DELAY_SEC = 1.5           # polite single-threaded pacing
MAX_RETRIES = 3

BR_STATES = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
    "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
    "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}

# Initial 6 x 6 grid covering Brazil: lat -33.8..+5.3, lon -74.0..-34.7
INITIAL_TILES = []
for i in range(6):
    sw_lat = round(-33.8 + i * 6.52, 4)
    ne_lat = round(-33.8 + (i + 1) * 6.52, 4)
    for j in range(6):
        sw_lon = round(-74.0 + j * 6.55, 4)
        ne_lon = round(-74.0 + (j + 1) * 6.55, 4)
        INITIAL_TILES.append((sw_lat, sw_lon, ne_lat, ne_lon))


class RateLimitError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def tile_key(sw_lat: float, sw_lon: float, ne_lat: float, ne_lon: float) -> str:
    return f"{sw_lat:.5f},{sw_lon:.5f},{ne_lat:.5f},{ne_lon:.5f}"


def parse_br_state(name: str, address: str):
    """Identify Brazilian congregations and extract 2-letter UF state code."""
    is_br = 0
    state = None
    addr = address or ""
    nm = name or ""
    # Brazilian CEP postal code (e.g. 01513-040) + UF
    has_cep = bool(re.search(r"\b\d{5}-\d{3}\b", addr))
    m_addr = re.search(r",\s*([A-Z]{2})(?:\s*,|\s+\d{5}-\d{3}|\s*$)", addr)
    if m_addr and m_addr.group(1) in BR_STATES and (has_cep or "Brazil" in addr or "Brasil" in addr or re.search(r"\s" + m_addr.group(1) + r"$", nm)):
        state = m_addr.group(1)
        is_br = 1
    if state is None:
        m_nm = re.search(r"(?:-\s*.+\s+|\s)([A-Z]{2})\s*$", nm)
        if m_nm and m_nm.group(1) in BR_STATES and (has_cep or not re.search(r"\((?:Argentina|Paraguay|Uruguay|Peru|Bolivia|Colombia|Venezuela|Guyana|Suriname|French Guiana)\)", nm, re.I)):
            state = m_nm.group(1)
            is_br = 1
    if is_br == 0 and has_cep:
        is_br = 1
        m2 = re.search(r"\b([A-Z]{2})\b", addr)
        if m2 and m2.group(1) in BR_STATES:
            state = m2.group(1)
    return is_br, state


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
        CREATE TABLE IF NOT EXISTS jw_brazil_halls (
            hall_id TEXT PRIMARY KEY,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            scraped_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jw_brazil_congregations (
            cong_id TEXT PRIMARY KEY,
            hall_id TEXT NOT NULL,
            record_type TEXT NOT NULL,
            name TEXT,
            language_guid TEXT,
            language_name TEXT,
            address TEXT,
            state_br TEXT,
            is_brazil INTEGER NOT NULL DEFAULT 0,
            phone TEXT,
            is_private_home INTEGER,
            midweek_day INTEGER,
            midweek_time TEXT,
            weekend_day INTEGER,
            weekend_time TEXT,
            scraped_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jw_brazil_scrape_tiles (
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


def query_tile(sw_lat: float, sw_lon: float, ne_lat: float, ne_lon: float):
    mid_lat = 0.5 * (sw_lat + ne_lat)
    mid_lon = 0.5 * (sw_lon + ne_lon)
    span = max(ne_lat - sw_lat, ne_lon - sw_lon)
    timeout = 8 if span > 1.5 else 15
    retries = 1 if span > 1.5 else MAX_RETRIES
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
                is_br, st = parse_br_state(name, addr)
                cong_rows.append((
                    cid, hid, rtype, name, lguid, lname, addr, st, is_br,
                    c.get("phoneNumber") or "",
                    1 if c.get("isPrivateHome") else 0,
                    c.get("midweekMeetingDay"),
                    c.get("midweekMeetingTime") or "",
                    c.get("weekendMeetingDay"),
                    c.get("weekendMeetingTime") or "",
                    now,
                ))
    if hall_rows:
        conn.executemany("INSERT OR REPLACE INTO jw_brazil_halls VALUES (?,?,?,?)", hall_rows)
    if cong_rows:
        conn.executemany(
            "INSERT OR REPLACE INTO jw_brazil_congregations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            cong_rows,
        )
    return len(cong_rows)


def main() -> None:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    init_db(conn)
    lang_map = dict(conn.execute("SELECT language_guid, name FROM jw_languages").fetchall())
    print(f"[INFO] Brazil collector starting with {len(lang_map)} language definitions.", flush=True)

    now = utc_now()
    for sw_lat, sw_lon, ne_lat, ne_lon in INITIAL_TILES:
        conn.execute(
            "INSERT OR IGNORE INTO jw_brazil_scrape_tiles VALUES (?,?,?,?,?,'pending',NULL,NULL,?)",
            (tile_key(sw_lat, sw_lon, ne_lat, ne_lon), sw_lat, sw_lon, ne_lat, ne_lon, now),
        )
    conn.commit()

    processed = 0
    t0 = time.time()
    while True:
        row = conn.execute(
            "SELECT tile_key, sw_lat, sw_lon, ne_lat, ne_lon FROM jw_brazil_scrape_tiles "
            "WHERE status='pending' ORDER BY (ne_lat - sw_lat) DESC LIMIT 1"
        ).fetchone()
        if not row:
            break
        tk, sw_lat, sw_lon, ne_lat, ne_lon = row
        lat_span = ne_lat - sw_lat
        lon_span = ne_lon - sw_lon
        try:
            data = query_tile(sw_lat, sw_lon, ne_lat, ne_lon)
        except RateLimitError:
            print("[RATE_LIMIT] Pausing 60s before continuing...", flush=True)
            time.sleep(60.0)
            continue
        except Exception as e:
            now = utc_now()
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
                        "INSERT OR IGNORE INTO jw_brazil_scrape_tiles VALUES (?,?,?,?,?,'pending',NULL,NULL,?)",
                        (tile_key(*child), *child, now),
                    )
                conn.execute(
                    "UPDATE jw_brazil_scrape_tiles SET status='subdivided_timeout', updated_utc=? WHERE tile_key=?",
                    (now, tk),
                )
            else:
                conn.execute(
                    "UPDATE jw_brazil_scrape_tiles SET status='error', updated_utc=? WHERE tile_key=?",
                    (now, tk),
                )
                print(f"[WARN] Tile {tk} failed: {e}", flush=True)
            conn.commit()
            continue

        items = data.get("items") or []
        now = utc_now()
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
                    "INSERT OR IGNORE INTO jw_brazil_scrape_tiles VALUES (?,?,?,?,?,'pending',NULL,NULL,?)",
                    (tile_key(*child), *child, now),
                )
            status = "subdivided"
        else:
            status = "done"

        conn.execute(
            "UPDATE jw_brazil_scrape_tiles SET status=?, items_found=?, congs_found=?, updated_utc=? WHERE tile_key=?",
            (status, len(items), n_congs, now, tk),
        )
        conn.commit()
        processed += 1

        if processed % 50 == 0:
            pend = conn.execute("SELECT COUNT(*) FROM jw_brazil_scrape_tiles WHERE status='pending'").fetchone()[0]
            halls = conn.execute("SELECT COUNT(*) FROM jw_brazil_halls").fetchone()[0]
            br_c = conn.execute(
                "SELECT COUNT(*) FROM jw_brazil_congregations WHERE is_brazil=1 AND record_type='congregation'"
            ).fetchone()[0]
            print(
                f"[PROG] tiles_done={processed} pending={pend} halls={halls} "
                f"br_congs={br_c} elapsed={time.time()-t0:.0f}s",
                flush=True,
            )

    halls = conn.execute("SELECT COUNT(*) FROM jw_brazil_halls").fetchone()[0]
    br_halls = conn.execute("SELECT COUNT(DISTINCT hall_id) FROM jw_brazil_congregations WHERE is_brazil=1 AND record_type='congregation'").fetchone()[0]
    br_c = conn.execute("SELECT COUNT(*) FROM jw_brazil_congregations WHERE is_brazil=1 AND record_type='congregation'").fetchone()[0]
    br_g = conn.execute("SELECT COUNT(*) FROM jw_brazil_congregations WHERE is_brazil=1 AND record_type='group'").fetchone()[0]
    errs = conn.execute("SELECT COUNT(*) FROM jw_brazil_scrape_tiles WHERE status='error'").fetchone()[0]
    print(
        f"[DONE] elapsed={time.time()-t0:.1f}s | total_halls={halls} | "
        f"br_halls={br_halls} | br_congs={br_c} | br_groups={br_g} | tile_errors={errs}",
        flush=True,
    )
    conn.close()


if __name__ == "__main__":
    main()
