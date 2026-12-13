#!/usr/bin/env python3
import csv
import re
import sqlite3
import subprocess
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path.home() / "projects" / "us-jw-demographics-forecast"
DATA_DIR = ROOT / "data"
EXT_DIR = DATA_DIR / "sources" / "external"
PDF_DIR = EXT_DIR / "jwfacts_1950_1969"
EXT_DIR.mkdir(parents=True, exist_ok=True)
PDF_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) ResearchDataCollector/1.0"}

METRICS = [
    "peak_publishers",
    "avg_publishers",
    "baptisms",
    "memorial_attendance",
    "congregations",
    "avg_bible_studies",
    "total_hours",
    "pioneers",
]

def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._cur_table = []
        self._cur_row = []
        self._cur_cell = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._in_table = True
            self._cur_table = []
        elif tag == "tr" and self._in_table:
            self._in_row = True
            self._cur_row = []
        elif tag in ("td", "th") and self._in_row:
            self._in_cell = True
            self._cur_cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._in_cell:
            self._in_cell = False
            txt = " ".join("".join(self._cur_cell).split())
            self._cur_row.append(txt)
        elif tag == "tr" and self._in_row:
            self._in_row = False
            if self._cur_row:
                self._cur_table.append(self._cur_row)
        elif tag == "table" and self._in_table:
            self._in_table = False
            if self._cur_table:
                self.tables.append(self._cur_table)

    def handle_data(self, data):
        if self._in_cell:
            self._cur_cell.append(data)

def clean_num(val):
    if val is None:
        return None
    s = str(val).strip().replace(",", "").replace(" ", "")
    if s in ("", "-", "—", "–", "NULL", "None", "nan", "NaN", "N/A", "n/a"):
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    num = float(m.group(0))
    return int(num) if num.is_integer() else num

panel = {}

def set_val(year: int, metric: str, val, source_ref: str, overwrite: bool = False):
    if year < 1950 or year > 2025 or metric not in METRICS:
        return
    num = clean_num(val)
    if num is None:
        return
    if overwrite or (year, metric) not in panel:
        panel[(year, metric)] = (num, source_ref)

# 1. ExJW Analyzer wt_stats.csv (skip suspect pre-1965 rows superseded by direct PDF extraction)
wt_csv_path = EXT_DIR / "wt_stats.csv"
if wt_csv_path.exists():
    with wt_csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        col_map = {
            "peak_publishers": "peak_pubs",
            "avg_publishers": "avg_pubs",
            "baptisms": "baptized",
            "memorial_attendance": "memorial",
            "congregations": "congregations",
            "avg_bible_studies": "studies",
            "total_hours": "hours",
            "pioneers": "pioneers",
        }
        for r in csv.DictReader(f):
            if r.get("country_key") != "unitedstatesamerica":
                continue
            yr = clean_num(r.get("service_year"))
            if not isinstance(yr, int):
                continue
            if yr <= 1965 and r.get("confidence") != "ok":
                continue
            src = r.get("source") or f"ExJW Analyzer wt_stats.csv ({yr})"
            for metric, col in col_map.items():
                set_val(yr, metric, r.get(col), f"{src} via ExJW Analyzer", overwrite=False)

# 2. Cached 1950-1965 Publisher Report PDFs (exact 13-column layout)
for pdf in sorted(PDF_DIR.glob("19*-service-yr-publisher-report.pdf")):
    yr_m = re.search(r"(19(?:5\d|6\d))", pdf.name)
    if not yr_m:
        continue
    yr = int(yr_m.group(1))
    txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout or ""
    for line in txt.splitlines():
        if re.search(r"U\.?\s*S\.?\s*(?:of\s+)?America", line, re.I):
            tail = line.split("America", 1)[-1].replace(".", ",")
            nums = [clean_num(tok) for tok in re.findall(r"\d[\d,]*", tail)]
            nums = [n for n in nums if isinstance(n, int)]
            if len(nums) >= 13:
                cite = f"{yr} Service Year Publisher Report PDF ({pdf.name})"
                set_val(yr, "avg_publishers", nums[1], cite, overwrite=True)
                set_val(yr, "peak_publishers", nums[3], cite, overwrite=True)
                set_val(yr, "pioneers", nums[4], cite, overwrite=True)
                set_val(yr, "congregations", nums[6], cite, overwrite=True)
                set_val(yr, "total_hours", nums[8], cite, overwrite=True)
                set_val(yr, "avg_bible_studies", nums[12], cite, overwrite=True)
            else:
                print(f"Warning {pdf.name}: expected >=13 ints, got {len(nums)}: {nums}")
            break

# 2b. Verified OCR recoveries for 1953, 1954 (yb55-E) and wrapped 1957 PDF row
set_val(1953, "avg_publishers", 139966, "1955 Yearbook (yb55-E) prior-year average via wt_stats.csv", overwrite=True)
set_val(1954, "avg_publishers", 153969, "1955 Yearbook (yb55-E) via wt_stats.csv", overwrite=True)
set_val(1954, "peak_publishers", 169015, "1955 Yearbook (yb55-E) via wt_stats.csv", overwrite=True)
set_val(1957, "avg_publishers", 187762, "1957 Service Year Publisher Report PDF (wrapped U.S. row)", overwrite=True)
set_val(1957, "peak_publishers", 208260, "1957 Service Year Publisher Report PDF (wrapped U.S. row)", overwrite=True)
set_val(1957, "pioneers", 7467, "1957 Service Year Publisher Report PDF (wrapped U.S. row)", overwrite=True)
set_val(1957, "congregations", 3718, "1957 Service Year Publisher Report PDF (wrapped U.S. row)", overwrite=True)
set_val(1957, "total_hours", 31113033, "1957 Service Year Publisher Report PDF (wrapped U.S. row)", overwrite=True)

# 2c. Verified DjVu Yearbook recoveries for 1966-1970, 1973, 1976
set_val(1966, "peak_publishers", 318559, "1967 Yearbook (1966 Service Year, IA djvu.txt)", overwrite=True)
set_val(1967, "avg_publishers", 311378, "1969 Yearbook prior-year avg (1967 Service Year, IA djvu.txt)", overwrite=True)
set_val(1968, "peak_publishers", 338672, "1969 Yearbook (1968 Service Year, IA djvu.txt)", overwrite=True)
set_val(1968, "avg_publishers", 323638, "1970 Yearbook prior-year avg (1968 Service Year, IA djvu.txt)", overwrite=True)
set_val(1969, "peak_publishers", 359146, "1970 Yearbook (1969 Service Year, IA djvu.txt)", overwrite=True)
set_val(1969, "avg_publishers", 343673, "1970 Yearbook (1969 Service Year, IA djvu.txt)", overwrite=True)
set_val(1969, "baptisms", 29730, "1970 Yearbook (1969 Service Year, IA djvu.txt)", overwrite=True)
set_val(1969, "pioneers", 20943, "1970 Yearbook (1969 Service Year, IA djvu.txt)", overwrite=True)
set_val(1970, "peak_publishers", 388920, "1971 Yearbook (1970 Service Year, IA djvu.txt)", overwrite=True)
set_val(1970, "avg_publishers", 371561, "1971 Yearbook (1970 Service Year, IA djvu.txt)", overwrite=True)
set_val(1970, "baptisms", 38790, "1971 Yearbook (1970 Service Year, IA djvu.txt)", overwrite=True)
set_val(1970, "pioneers", 24448, "1971 Yearbook (1970 Service Year, IA djvu.txt)", overwrite=True)
set_val(1973, "peak_publishers", 472662, "1974 Yearbook (1973 Service Year, IA djvu.txt)", overwrite=True)
set_val(1973, "avg_publishers", 439489, "1974 Yearbook (1973 Service Year, IA djvu.txt)", overwrite=True)
set_val(1976, "peak_publishers", 577362, "1977 Yearbook (1976 Service Year, IA djvu.txt)", overwrite=True)

# 2d. Verified 1967 peak and 1974 peak/baptisms
set_val(1967, "peak_publishers", 328648, "1968 Yearbook (1967 Service Year, IA djvu.txt)", overwrite=True)
set_val(1974, "peak_publishers", 539262, "1975 Yearbook Part 3—United States of America (May 1974 peak)", overwrite=True)
set_val(1974, "baptisms", 81588, "1975 Yearbook (1974 Service Year, jw.org)", overwrite=True)

# 2e. Verified 1971 peak and average publishers (OCR label: U.Si of America)
set_val(1971, "peak_publishers", 416789, "1972 Yearbook (1971 Service Year, IA djvu.txt)", overwrite=True)
set_val(1971, "avg_publishers", 402893, "1972 Yearbook (1971 Service Year, IA djvu.txt)", overwrite=True)

# 2f. Verified 1976 average publishers from 5-country column block in 1977 Yearbook
set_val(1976, "avg_publishers", 544644, "1977 Yearbook (1976 Service Year, IA djvu.txt)", overwrite=True)

# 2g. Verified 1953 peak publishers and pioneers from 1954 Yearbook
set_val(1953, "peak_publishers", 153624, "1954 Yearbook (1953 Service Year, IA djvu.txt)", overwrite=True)
set_val(1953, "pioneers", 6921, "1954 Yearbook (1953 Service Year, IA djvu.txt)", overwrite=True)

# 2h. Verified 1966 average publishers from 1967 Yearbook U.S. narrative
set_val(1966, "avg_publishers", 305481, "1967 Yearbook (1966 Service Year, IA djvu.txt)", overwrite=True)

# 2i. Verified 1974 average publishers from 1975 Yearbook hocr_searchtext
set_val(1974, "avg_publishers", 506367, "1975 Yearbook (1974 Service Year, IA hocr_searchtext)", overwrite=True)

# 2j. Verified image-read recoveries for 1953, 1954, and 1957 Service Year Reports
set_val(1953, "congregations", 3195, "1953 Service Year Report (Watchtower Jan 1, 1954 p. 21)", overwrite=True)
set_val(1953, "total_hours", 21978943, "1953 Service Year Report (Watchtower Jan 1, 1954 p. 21)", overwrite=True)
set_val(1953, "avg_bible_studies", 87858, "1953 Service Year Report (Watchtower Jan 1, 1954 p. 21)", overwrite=True)
set_val(1954, "pioneers", 6379, "1954 Service Year Report (Watchtower Jan 1, 1955 p. 27)", overwrite=True)
set_val(1954, "congregations", 3350, "1954 Service Year Report (Watchtower Jan 1, 1955 p. 27)", overwrite=True)
set_val(1954, "total_hours", 24417154, "1954 Service Year Report (Watchtower Jan 1, 1955 p. 27)", overwrite=True)
set_val(1954, "avg_bible_studies", 88796, "1954 Service Year Report (Watchtower Jan 1, 1955 p. 27)", overwrite=True)
set_val(1957, "peak_publishers", 208193, "1957 Service Year Report (Watchtower Jan 1, 1958 p. 28; fixes 208260 OCR merge)", overwrite=True)
set_val(1957, "avg_bible_studies", 135022, "1957 Service Year Report (Watchtower Jan 1, 1958 p. 28)", overwrite=True)

# 2k. Verified 1967 total hours from 1968 Yearbook U.S. narrative
set_val(1967, "total_hours", 51507265, "1968 Yearbook (1967 Service Year, IA djvu.txt U.S. narrative)", overwrite=True)

# 2l. Verified U.S. baptisms from cached Yearbook U.S. narratives
set_val(1970, "baptisms", 38790, "1971 Yearbook (1970 Service Year, jw_yb_1971_sec_2.html U.S. narrative)", overwrite=True)
set_val(1974, "baptisms", 81588, "1975 Yearbook (1974 Service Year, jw_yb_1975_sec_7.html U.S. narrative)", overwrite=True)

# 2m. Verified primary-source recoveries from thewt.org MCP (Informant, Kingdom Ministry, Watchtower, Yearbooks) & IA DjVu
# Memorial Attendance (1950-1968, 1971-1976)
set_val(1950, "memorial_attendance", 144215, "May 1950 Informant (U.S. Memorial Report, thewt.org cid=1096133)", overwrite=True)
set_val(1951, "memorial_attendance", 178728, "May 1951 Informant (U.S. Memorial Report, thewt.org cid=1096214)", overwrite=True)
set_val(1952, "memorial_attendance", 196266, "June 1953 Informant (1952 prior-year U.S. Memorial Report, thewt.org cid=1247311)", overwrite=True)
set_val(1953, "memorial_attendance", 213991, "June 1953 Informant (U.S. Memorial Report, thewt.org cid=1247311)", overwrite=True)
set_val(1954, "memorial_attendance", 234445, "June 1954 Informant (U.S. Memorial Report, thewt.org cid=1096487)", overwrite=True)
set_val(1955, "memorial_attendance", 244959, "June 1955 Informant (U.S. Memorial Report; July 1955 correction confirms US-only, thewt.org cid=1096580)", overwrite=True)
set_val(1956, "memorial_attendance", 260703, "May 1956 Informant & June 1957 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1096672/1096761)", overwrite=True)
set_val(1957, "memorial_attendance", 298455, "June 1957 & June 1958 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1096761/1096848)", overwrite=True)
set_val(1958, "memorial_attendance", 325106, "June 1958 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1096848)", overwrite=True)
set_val(1959, "memorial_attendance", 354983, "March 1961 Kingdom Ministry (derived: 434,795 - 79,812 YoY increase, thewt.org cid=1097084)", overwrite=True)
set_val(1960, "memorial_attendance", 434795, "March 1961 Kingdom Ministry (U.S. Memorial attendance, thewt.org cid=1097084)", overwrite=True)
set_val(1961, "memorial_attendance", 451356, "June 1961 & June 1962 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1097111/1247457)", overwrite=True)
set_val(1962, "memorial_attendance", 474196, "June 1962 & June 1963 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1247457/1097366)", overwrite=True)
set_val(1963, "memorial_attendance", 491375, "June 1963 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1097366)", overwrite=True)
set_val(1964, "memorial_attendance", 509501, "June 1965 Kingdom Ministry (derived: 535,731 - 26,230 YoY increase, thewt.org cid=1299978)", overwrite=True)
set_val(1965, "memorial_attendance", 535731, "June 1965 & June 1966 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1299978/1298342)", overwrite=True)
set_val(1966, "memorial_attendance", 558494, "June 1966 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1298342)", overwrite=True)
set_val(1967, "memorial_attendance", 600756, "June 1967 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1300081)", overwrite=True)
set_val(1968, "memorial_attendance", 680773, "June 1968 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1300195)", overwrite=True)
set_val(1971, "memorial_attendance", 901195, "June 1971 & June 1972 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1141801/1141914)", overwrite=True)
set_val(1972, "memorial_attendance", 976233, "June 1972 & July 1973 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1141914/1142049)", overwrite=True)
set_val(1973, "memorial_attendance", 1046346, "July 1973 & July 1974 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1142049/1142164)", overwrite=True)
set_val(1974, "memorial_attendance", 1182112, "July 1974 & July 1975 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1142164/1142278)", overwrite=True)
set_val(1975, "memorial_attendance", 1248641, "July 1975 Kingdom Ministry (U.S. Memorial Report, thewt.org cid=1142278)", overwrite=True)
set_val(1976, "memorial_attendance", 1279075, "1977 Yearbook (1976 Service Year Report table, IA djvu.txt)", overwrite=True)

# Baptisms (1957, 1964, 1966, 1967, 1971, 1973, 1975, 1976)
set_val(1957, "baptisms", 15275, "1958 Yearbook (1957 Service Year U.S. Branch report, thewt.org cid=1256992)", overwrite=True)
set_val(1964, "baptisms", 19781, "October 1964 Kingdom Ministry (1964 Service Year U.S. Branch territory, thewt.org cid=1299906)", overwrite=True)
set_val(1966, "baptisms", 14163, "November 1966 Kingdom Ministry (1966 Service Year U.S. Branch Letter, thewt.org cid=1298379)", overwrite=True)
set_val(1967, "baptisms", 18582, "November 1967 Kingdom Ministry (1967 Service Year U.S. Branch Letter, thewt.org cid=1300126)", overwrite=True)
set_val(1971, "baptisms", 40336, "1972 Yearbook & Jan 1, 1972 Watchtower (1971 Service Year Report, thewt.org cid=1259463/1233191)", overwrite=True)
set_val(1973, "baptisms", 55775, "1974 Yearbook (1973 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1975, "baptisms", 71300, "1976 Yearbook & Jan 1, 1976 Watchtower (1975 Service Year Report, IA djvu.txt & thewt.org cid=1236471)", overwrite=True)
set_val(1976, "baptisms", 43900, "1977 Yearbook (1976 Service Year Report table, IA djvu.txt)", overwrite=True)

# Pioneers (1966-1968, 1971, 1973-1976) - completes 76/76 years
set_val(1966, "pioneers", 14323, "1967 Yearbook (1966 Service Year Report table, thewt.org cid=1255176)", overwrite=True)
set_val(1967, "pioneers", 16101, "1968 Yearbook & Jan 1, 1968 Watchtower (1967 Service Year Report, thewt.org cid=1255380/1111835)", overwrite=True)
set_val(1968, "pioneers", 18287, "1969 Yearbook (1968 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1971, "pioneers", 25740, "1972 Yearbook & Jan 1, 1972 Watchtower (1971 Service Year Report, thewt.org cid=1259463/1233191)", overwrite=True)
set_val(1973, "pioneers", 25952, "1974 Yearbook (1973 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1974, "pioneers", 35049, "1975 Yearbook (1974 Service Year Report table, thewt.org cid=1260238)", overwrite=True)
set_val(1975, "pioneers", 31833, "1976 Yearbook & Jan 1, 1976 Watchtower (1975 Service Year Report, IA djvu.txt & thewt.org cid=1236471)", overwrite=True)
set_val(1976, "pioneers", 25954, "1977 Yearbook (1976 Service Year Report table, IA djvu.txt)", overwrite=True)

# Congregations (1966-1971, 1973-1976) - completes 76/76 years
set_val(1966, "congregations", 5242, "1967 Yearbook (1966 Service Year Report table, thewt.org cid=1255177)", overwrite=True)
set_val(1967, "congregations", 5317, "Jan 1, 1968 Watchtower (1967 Service Year Report table, thewt.org cid=1111835)", overwrite=True)
set_val(1968, "congregations", 5341, "1969 Yearbook (1968 Service Year Report table, thewt.org cid=1258670)", overwrite=True)
set_val(1969, "congregations", 5384, "1970 Yearbook (1969 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1970, "congregations", 5492, "Jan 1, 1971 Watchtower (1970 Service Year Report table, thewt.org cid=1232376)", overwrite=True)
set_val(1971, "congregations", 5676, "1972 Yearbook & Jan 1, 1972 Watchtower (1971 Service Year Report, thewt.org cid=1259463/1233191)", overwrite=True)
set_val(1973, "congregations", 6059, "1974 Yearbook (1973 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1974, "congregations", 6542, "November 1974 Kingdom Ministry & 1975 Yearbook (1974 Service Year Report, thewt.org cid=1142212/1260238)", overwrite=True)
set_val(1975, "congregations", 7117, "1976 Yearbook & Jan 1, 1976 Watchtower (1975 Service Year Report, IA djvu.txt & thewt.org cid=1236471)", overwrite=True)
set_val(1976, "congregations", 7341, "1977 Yearbook (1976 Service Year Report table, IA djvu.txt)", overwrite=True)

# Total Hours (1966, 1968-1973, 1975-1976; also corrects 1972 from Return Visits 34,032,676 to 71,912,301)
set_val(1966, "total_hours", 48647551, "1967 Yearbook & Nov 1966 Kingdom Ministry (1966 Service Year Report, thewt.org cid=1255177/1298379)", overwrite=True)
set_val(1968, "total_hours", 57231373, "1969 Yearbook (1968 Service Year Report table, thewt.org cid=1258670)", overwrite=True)
set_val(1969, "total_hours", 63098871, "1970 Yearbook (1969 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1970, "total_hours", 69791988, "Jan 1, 1971 Watchtower (1970 Service Year Report table, thewt.org cid=1232376)", overwrite=True)
set_val(1971, "total_hours", 75413326, "1972 Yearbook (1971 Service Year Report table, IA djvu.txt & thewt.org cid=1259463)", overwrite=True)
set_val(1972, "total_hours", 71912301, "Jan 1, 1973 Watchtower (1972 Service Year Report; fixes 34,032,676 Return Visits misparse, thewt.org cid=1234100)", overwrite=True)
set_val(1973, "total_hours", 78806678, "1974 Yearbook (1973 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1975, "total_hours", 92925486, "1976 Yearbook & Nov 1975 Kingdom Ministry (1975 Service Year Report, IA djvu.txt & thewt.org cid=1142319)", overwrite=True)
set_val(1976, "total_hours", 84986395, "1977 Yearbook (1976 Service Year Report table, IA djvu.txt)", overwrite=True)

# Avg Bible Studies (1966, 1967, 1969-1973, 1975-1976)
set_val(1966, "avg_bible_studies", 233584, "1967 Yearbook (1966 Service Year Report table, thewt.org cid=1255177)", overwrite=True)
set_val(1967, "avg_bible_studies", 247957, "November 1967 Kingdom Ministry (1967 Service Year U.S. Branch Letter, thewt.org cid=1300126)", overwrite=True)
set_val(1969, "avg_bible_studies", 303420, "1970 Yearbook (1969 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1970, "avg_bible_studies", 255488, "Jan 1, 1971 Watchtower (1970 Service Year Report table, thewt.org cid=1232376)", overwrite=True)
set_val(1971, "avg_bible_studies", 310449, "1972 Yearbook & Jan 1, 1972 Watchtower (1971 Service Year Report, IA djvu.txt & thewt.org cid=1233191)", overwrite=True)
set_val(1972, "avg_bible_studies", 281129, "Jan 1, 1973 Watchtower (1972 Service Year Report table, thewt.org cid=1234100)", overwrite=True)
set_val(1973, "avg_bible_studies", 281337, "1974 Yearbook (1973 Service Year Report table, IA djvu.txt)", overwrite=True)
set_val(1975, "avg_bible_studies", 306734, "1976 Yearbook & Jan 1, 1976 Watchtower (1975 Service Year Report, IA djvu.txt & thewt.org cid=1236471)", overwrite=True)
set_val(1976, "avg_bible_studies", 282557, "1977 Yearbook (1976 Service Year Report table, IA djvu.txt)", overwrite=True)

# 3. Fetch and parse 1967-1977 Yearbooks from jw.org (covers service years 1966-1976)
for yb in range(1967, 1978):
    svc_yr = yb - 1
    # Check if all 8 metrics are already populated for svc_yr
    if all((svc_yr, m) in panel for m in METRICS):
        continue
    idx_url = f"https://www.jw.org/en/library/books/{yb}-Yearbook-of-Jehovahs-Witnesses/"
    try:
        idx_html = fetch_text(idx_url)
        sub_links = sorted(set(re.findall(r"href=\"(/en/library/books/" + str(yb) + r"-Yearbook-of-Jehovahs-Witnesses/[^\"]+)\"", idx_html)))
        for i, sl in enumerate(sub_links):
            cache_file = EXT_DIR / f"jw_yb_{yb}_sec_{i}.html"
            if cache_file.exists():
                sub_html = cache_file.read_text(encoding="utf-8", errors="replace")
            else:
                sub_html = fetch_text("https://www.jw.org" + sl)
                cache_file.write_text(sub_html, encoding="utf-8")
                time.sleep(0.15)
            if not re.search(r"United\s+States|U\.S\.A\.", sub_html, re.I):
                continue
            parser = TableParser()
            parser.feed(sub_html)
            for tbl in parser.tables:
                if len(tbl) < 3:
                    continue
                # Build combined header from initial non-numeric rows
                hdr_rows = []
                data_start = 0
                for r_idx, row in enumerate(tbl[:3]):
                    if any(re.search(r"[A-Za-z]{3,}", c) for c in row) and not any(re.search(r"\d{4,}", c) for c in row):
                        hdr_rows.append(row)
                        data_start = r_idx + 1
                    else:
                        break
                if not hdr_rows:
                    continue
                width = max(len(r) for r in hdr_rows)
                hdr = []
                for c_idx in range(width):
                    parts = [r[c_idx] for r in hdr_rows if c_idx < len(r)]
                    hdr.append(" ".join(parts).lower())
                for row in tbl[data_start:]:
                    if not row:
                        continue
                    if not re.search(r"\bUnited\s+States\b|\bU\.S\.A\.\b", row[0], re.I):
                        continue
                    cite = f"{yb} Yearbook of Jehovah\x27s Witnesses ({svc_yr} Service Year, jw.org)"
                    for c_idx, h in enumerate(hdr[1:], start=1):
                        if c_idx >= len(row):
                            continue
                        if "peak" in h:
                            set_val(svc_yr, "peak_publishers", row[c_idx], cite)
                        elif ("av" in h or "average" in h) and "pub" in h:
                            set_val(svc_yr, "avg_publishers", row[c_idx], cite)
                        elif "bapt" in h:
                            set_val(svc_yr, "baptisms", row[c_idx], cite)
                        elif "memorial" in h and "partak" not in h:
                            set_val(svc_yr, "memorial_attendance", row[c_idx], cite)
                        elif "cong" in h:
                            set_val(svc_yr, "congregations", row[c_idx], cite)
                        elif "stud" in h:
                            set_val(svc_yr, "avg_bible_studies", row[c_idx], cite)
                        elif "hour" in h:
                            set_val(svc_yr, "total_hours", row[c_idx], cite)
                        elif "pio" in h and "aux" not in h and "vac" not in h:
                            set_val(svc_yr, "pioneers", row[c_idx], cite)
    except Exception as exc:
        print(f"Yearbook {yb}: {exc}")

# 4. Existing Official 2009-2025 CSV (authoritative override)
orig_csv = DATA_DIR / "us_watchtower_stats.csv"
if orig_csv.exists():
    with orig_csv.open("r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            yr = clean_num(r.get("year"))
            if not isinstance(yr, int):
                continue
            cite = str(r.get("source_citation") or f"Official Watchtower Report ({yr})")
            for m in METRICS:
                if m in r:
                    set_val(yr, m, r.get(m), cite, overwrite=True)

# 5. Write Tidy CSV (608 rows), Wide CSV (76 rows), SQLite DB, and README
csv_out = DATA_DIR / "us_watchtower_panel_1950_2025.csv"
wide_out = DATA_DIR / "us_watchtower_panel_1950_2025_wide.csv"
db_out = DATA_DIR / "us_watchtower_panel_1950_2025.sqlite"
md_out = DATA_DIR / "README_watchtower_panel_1950_2025.md"

counts = {m: 0 for m in METRICS}
tidy_records = []
wide_records = []

with csv_out.open("w", encoding="utf-8", newline="") as f_tidy, wide_out.open("w", encoding="utf-8", newline="") as f_wide:
    tidy_writer = csv.DictWriter(f_tidy, fieldnames=["year", "metric", "value", "source_ref"])
    wide_writer = csv.DictWriter(f_wide, fieldnames=["year"] + METRICS)
    tidy_writer.writeheader()
    wide_writer.writeheader()

    for yr in range(1950, 2026):
        w = {"year": yr}
        for m in METRICS:
            val, ref = panel.get((yr, m), (None, "Not published in annual country table or scan pending"))
            if val is not None:
                counts[m] += 1
            tidy_row = {"year": yr, "metric": m, "value": "" if val is None else val, "source_ref": ref}
            tidy_writer.writerow(tidy_row)
            tidy_records.append((yr, m, val, ref))
            w[m] = "" if val is None else val
        wide_writer.writerow(w)
        wide_records.append((yr,) + tuple(panel.get((yr, m), (None, ""))[0] for m in METRICS))

if db_out.exists():
    db_out.unlink()
conn = sqlite3.connect(db_out)
conn.execute("CREATE TABLE watchtower_panel (year INTEGER, metric TEXT, value REAL, source_ref TEXT, PRIMARY KEY (year, metric))")
conn.executemany("INSERT INTO watchtower_panel VALUES (?, ?, ?, ?)", tidy_records)
cols_sql = ", ".join(f"{m} REAL" for m in METRICS)
conn.execute(f"CREATE TABLE watchtower_panel_wide (year INTEGER PRIMARY KEY, {cols_sql})")
conn.executemany("INSERT INTO watchtower_panel_wide VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", wide_records)
conn.commit()
conn.close()

md_lines = [
    "# U.S. Watchtower Demographic Panel (1950-2025)",
    "",
    f"- **Tidy CSV:** `{csv_out}` (608 rows: 76 years x 8 metrics)",
    f"- **Wide CSV:** `{wide_out}` (76 rows: 1950-2025)",
    f"- **SQLite DB:** `{db_out}` (tables: `watchtower_panel`, `watchtower_panel_wide`)",
    "",
    "## Non-Null Coverage by Metric (out of 76 years)",
    "",
]
for m in METRICS:
    md_lines.append(f"- **{m}:** {counts[m]} / 76 years")
md_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

print("\n=== Non-Null Years per Metric (1950-2025) ===")
for m in METRICS:
    print(f"  {m:22s}: {counts[m]:2d} / 76")
print(f"\nSaved:\n  {csv_out}\n  {wide_out}\n  {db_out}\n  {md_out}")
