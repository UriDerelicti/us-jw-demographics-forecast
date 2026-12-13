#!/usr/bin/env python3
import csv
import json
import os
import re
import subprocess
from pathlib import Path

BASE = Path.home() / "projects/us-jw-demographics-forecast"
DATA = BASE / "data"
EXT = DATA / "sources/external"
COMBINED = DATA / "us_watchtower_panel_1950_2025_combined.json"
WT_CSV = EXT / "wt_stats.csv"
OUT = DATA / "anomaly_verification_report.json"

MCP_URL = "https://thewt.org/mcp"
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:134.0) Gecko/20100101 Firefox/134.0"


def mcp_search(query: str, date_from: str, date_to: str, section: str = "Yearbooks", top_k: int = 10):
    payload = json.dumps({
        "jsonrpc": "2.0",
        "id": 101,
        "method": "tools/call",
        "params": {
            "name": "jwlit_search",
            "arguments": {
                "query": query,
                "section": section,
                "language": "en",
                "date_from": date_from,
                "date_to": date_to,
                "top_k": top_k,
            },
        },
    })
    try:
        res = subprocess.run(
            [
                "curl", "-sS", "-X", "POST", MCP_URL,
                "-H", "Content-Type: application/json",
                "-H", "Accept: application/json, text/event-stream",
                "-H", f"User-Agent: {UA}",
                "-d", payload,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception as exc:
        return [{"error": str(exc)}]

    hits = []
    for line in res.stdout.splitlines():
        if not line.startswith("data: "):
            continue
        raw = line[6:].strip()
        if not raw or raw == "[DONE]":
            continue
        try:
            msg = json.loads(raw)
            for item in msg.get("result", {}).get("content", []):
                txt = item.get("text", "")
                if not txt:
                    continue
                obj = json.loads(txt)
                rows = obj if isinstance(obj, list) else (obj.get("results") or obj.get("chunks") or [])
                for r in rows:
                    if isinstance(r, dict):
                        hits.append({
                            "year": r.get("publication_year"),
                            "article_id": r.get("article_id"),
                            "chunk_id": r.get("chunk_id"),
                            "title": r.get("article_title") or r.get("pub_title"),
                            "text": (r.get("text") or r.get("snippet") or "").replace("\n", " ")[:350],
                        })
        except Exception:
            continue
    return hits


def main():
    panel_data = json.loads(COMBINED.read_text(encoding="utf-8"))
    rec_map = {(r["year"], r["metric"]): r for r in panel_data["records"]}

    wt_rows = {}
    if WT_CSV.exists():
        with WT_CSV.open("r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("country_key") == "unitedstatesamerica":
                    wt_rows[int(r["service_year"])] = r

    # 1. 1972 total_hours check
    h72 = rec_map[(1972, "total_hours")]["value"]
    p72 = rec_map[(1972, "avg_publishers")]["value"]
    h67 = rec_map[(1967, "total_hours")]["value"]
    p67 = rec_map[(1967, "avg_publishers")]["value"]
    h77 = rec_map[(1977, "total_hours")]["value"]
    p77 = rec_map[(1977, "avg_publishers")]["value"]

    yb73_local_hits = []
    for p in sorted(EXT.glob("jw_yb_1973_sec_*.html")):
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", p.read_text(encoding="utf-8", errors="replace")))
        for m in re.finditer(r"[^.]*(?:34,032,676|74,032,676|84,032,676|total hours|hours)[^.]*\.", txt, re.I):
            s = m.group(0).strip()
            if re.search(r"united states|u\.?\s*s\.?|418,239|431,179|34,032,676", s, re.I):
                yb73_local_hits.append({"file": p.name, "snippet": s[:300]})

    check_1972 = {
        "cell": "1972:total_hours",
        "panel_value": h72,
        "wt_stats_row": wt_rows.get(1972),
        "implied_hrs_per_pub_mo": {
            "1967": round(h67 / (p67 * 12), 2) if h67 and p67 else None,
            "1972": round(h72 / (p72 * 12), 2) if h72 and p72 else None,
            "1977": round(h77 / (p77 * 12), 2) if h77 and p77 else None,
        },
        "local_yb73_hits": yb73_local_hits[:10],
        "mcp_yb73_hits": mcp_search('"431,179" OR "418,239" OR "34,032,676"', "1973-01-01", "1973-12-31"),
    }

    # 2. 1998 peak_publishers check
    pk97 = rec_map[(1997, "peak_publishers")]["value"]
    pk98 = rec_map[(1998, "peak_publishers")]["value"]
    pk99 = rec_map[(1999, "peak_publishers")]["value"]
    av97 = rec_map[(1997, "avg_publishers")]["value"]
    av98 = rec_map[(1998, "avg_publishers")]["value"]

    check_1998 = {
        "cell": "1998:peak_publishers",
        "panel_value": pk98,
        "wt_stats_row": wt_rows.get(1998),
        "peak_yoy_pct": {
            "1997_to_1998": round((pk98 - pk97) / pk97 * 100, 2),
            "1998_to_1999": round((pk99 - pk98) / pk98 * 100, 2),
        },
        "avg_yoy_pct_1997_to_1998": round((av98 - av97) / av97 * 100, 2),
        "mcp_yb99_hits": mcp_search('"1,040,283" OR "944,218" "United States"', "1999-01-01", "1999-12-31"),
    }

    # 3. 2005 pioneers structural break check
    pio04 = rec_map[(2004, "pioneers")]["value"]
    pio05 = rec_map[(2005, "pioneers")]["value"]
    r04 = wt_rows.get(2004, {})
    r05 = wt_rows.get(2005, {})
    aux05 = int(r05["aux_pioneers"]) if r05.get("aux_pioneers") else None
    combined_05 = (pio05 + aux05) if (pio05 is not None and aux05 is not None) else None

    check_2005 = {
        "cell": "2005:pioneers",
        "panel_2004_pioneers": pio04,
        "panel_2005_pioneers": pio05,
        "wt_stats_2004_aux_pioneers": r04.get("aux_pioneers") or None,
        "wt_stats_2005_aux_pioneers": aux05,
        "reconstructed_2005_total_pioneers": combined_05,
        "raw_yoy_pct": round((pio05 - pio04) / pio04 * 100, 2),
        "reconstructed_yoy_pct": round((combined_05 - pio04) / pio04 * 100, 2) if combined_05 else None,
        "structural_break_confirmed": bool(aux05 is not None and not r04.get("aux_pioneers")),
    }

    report = {
        "1972_total_hours": check_1972,
        "1998_peak_publishers": check_1998,
        "2005_pioneers": check_2005,
    }

    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    os.replace(tmp, OUT)
    print(json.dumps({
        "1972_hrs_per_pub_mo": check_1972["implied_hrs_per_pub_mo"],
        "1972_mcp_hits": len(check_1972["mcp_yb73_hits"]),
        "1998_peak_yoy_pct": check_1998["peak_yoy_pct"],
        "1998_mcp_hits": len(check_1998["mcp_yb99_hits"]),
        "2005_structural_break": {
            "2004_pioneers": pio04,
            "2005_regular": pio05,
            "2005_aux": aux05,
            "2005_combined": combined_05,
            "reconstructed_yoy_pct": check_2005["reconstructed_yoy_pct"],
            "confirmed": check_2005["structural_break_confirmed"],
        },
    }, indent=2))
    print(f"Full report saved to {OUT}")


if __name__ == "__main__":
    main()
