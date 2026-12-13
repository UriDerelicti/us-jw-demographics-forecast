#!/usr/bin/env python3
"""
Lightweight watcher for the JW.org annual Service Year Report release.

Supports two staggered sources (intended to run once per day each, 12h apart):
  - api : https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&pub=syr<YY>&langwritten=E
  - rss : https://www.jw.org/en/whats-new/rss/WhatsNewWebArticles/feed.xml

When the target Service Year Report appears:
  1. Saves metadata (and downloads EPUB/PDF if available from the CDN API) under data/syr<YY>/
  2. Writes data/syr<YY>/RELEASE_ALERT.md
  3. Sends a desktop notification (notify-send) and optional Telegram alert via ~/.hermes/.env
  4. Records detection in data/syr_watch_state.json so alerts fire once per release.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_DIR = Path("/home/rumple/projects/us-jw-demographics-forecast")
DATA_DIR = PROJECT_DIR / "data"
STATE_PATH = DATA_DIR / "syr_watch_state.json"

USER_AGENT = "jw-syr-watcher/1.0 (+local-research)"
RSS_URL = "https://www.jw.org/en/whats-new/rss/WhatsNewWebArticles/feed.xml"


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat()


def _load_state() -> Dict[str, Any]:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_state(state: Dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_PATH)


def _http_get(url: str, timeout: int = 20) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), b""


def _load_hermes_env() -> Dict[str, str]:
    env_path = Path.home() / ".hermes" / ".env"
    vals: Dict[str, str] = {}
    if not env_path.exists():
        return vals
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def _notify(title: str, body: str, summary_file: Optional[Path] = None) -> None:
    # 1. Hermes CLI (Telegram + Signal — matches run_quadmonthly_audit.sh)
    hermes_bin = shutil.which("hermes") or str(Path.home() / ".local" / "bin" / "hermes")
    sent_hermes = False
    if Path(hermes_bin).exists():
        tmp_msg = summary_file
        created_tmp = False
        if tmp_msg is None:
            tmp_msg = Path("/tmp/jw_syr_alert.txt")
            tmp_msg.write_text(f"{title}\n\n{body}\n", encoding="utf-8")
            created_tmp = True
        for channel in ("telegram", "signal"):
            try:
                res = subprocess.run(
                    [hermes_bin, "send", "--to", channel, "--subject", title, "--file", str(tmp_msg)],
                    check=False, timeout=30, capture_output=True, text=True,
                )
                if res.returncode == 0:
                    sent_hermes = True
            except Exception as exc:
                print(f"Hermes {channel} notify failed: {exc}", file=sys.stderr)
        if created_tmp and tmp_msg.exists():
            tmp_msg.unlink(missing_ok=True)

    # 2. Desktop notification (best-effort)
    if shutil.which("notify-send"):
        try:
            subprocess.run(["notify-send", "-u", "normal", title, body], check=False, timeout=5)
        except Exception:
            pass

    # 3. Direct Telegram fallback if Hermes CLI did not succeed
    if not sent_hermes:
        env = _load_hermes_env()
        token = env.get("TELEGRAM_BOT_TOKEN") or os.environ.get("TELEGRAM_BOT_TOKEN", "")
        chat_id = (
            env.get("TELEGRAM_CHAT_ID")
            or env.get("TELEGRAM_HOME_CHANNEL")
            or env.get("TELEGRAM_ALLOWED_USERS", "").split(",")[0].strip()
        )
        if token and chat_id:
            try:
                url = f"https://api.telegram.org/bot{token}/sendMessage"
                payload = urllib.parse.urlencode({"chat_id": chat_id, "text": f"{title}\n\n{body}"}).encode("utf-8")
                req = urllib.request.Request(url, data=payload, method="POST")
                with urllib.request.urlopen(req, timeout=15):
                    pass
            except Exception as exc:
                print(f"Telegram fallback notify skipped/failed: {exc}", file=sys.stderr)


def _run_model_and_sync(year: int) -> str:
    """Run model + render docs + push to GitHub after SYR release detection."""
    lines = []
    try:
        r1 = subprocess.run(
            [sys.executable, str(PROJECT_DIR / "scripts" / "run_model.py")],
            cwd=str(PROJECT_DIR), check=False, timeout=900, capture_output=True, text=True,
        )
        lines.append(f"run_model.py: exit={r1.returncode}")
        if r1.returncode == 0:
            r2 = subprocess.run(
                [sys.executable, str(PROJECT_DIR / "scripts" / "render_docs.py")],
                cwd=str(PROJECT_DIR), check=False, timeout=120, capture_output=True, text=True,
            )
            lines.append(f"render_docs.py: exit={r2.returncode}")
            # Extract key LB-1/LB-2 lines from stdout
            for ln in r1.stdout.splitlines():
                if "LB-1" in ln or "LB-2" in ln:
                    lines.append("  " + ln.strip())
    except Exception as exc:
        lines.append(f"model run error: {exc}")

    try:
        rg = subprocess.run(
            [str(PROJECT_DIR / "scripts" / "sync_github.sh"), f"SY{year} release detected + automated model run"],
            cwd=str(PROJECT_DIR), check=False, timeout=120, capture_output=True, text=True,
        )
        git_msg = (rg.stdout or rg.stderr or "").strip().splitlines()[-1:] or [f"exit={rg.returncode}"]
        lines.append(f"GitHub sync: {git_msg[0]} (exit={rg.returncode})")
    except Exception as exc:
        lines.append(f"GitHub sync error: {exc}")

    return "\n".join(lines)


def _download_api_files(pub_code: str, payload: Dict[str, Any], out_dir: Path) -> List[str]:
    saved: List[str] = []
    files_by_lang = (payload.get("files") or {}).get("E") or {}
    for fmt in ("EPUB", "PDF"):
        entries = files_by_lang.get(fmt) or []
        if not entries:
            continue
        file_url = ((entries[0] or {}).get("file") or {}).get("url")
        if not file_url:
            continue
        status, data = _http_get(file_url, timeout=60)
        if status == 200 and data:
            ext = fmt.lower()
            dest = out_dir / f"{pub_code}.{ext}"
            dest.write_bytes(data)
            saved.append(str(dest))
    return saved


def check_api(year: int) -> Dict[str, Any]:
    yy = str(year)[-2:]
    pub_code = f"syr{yy}"
    url = f"https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&pub={pub_code}&langwritten=E"
    status, body = _http_get(url)
    if status == 404:
        return {"source": "api", "url": url, "status": 404, "released": False}
    if status != 200:
        return {"source": "api", "url": url, "status": status, "released": False, "error": f"HTTP {status}"}
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception as exc:
        return {"source": "api", "url": url, "status": status, "released": False, "error": str(exc)}

    files_e = (payload.get("files") or {}).get("E") or {}
    released = bool(files_e)
    return {
        "source": "api",
        "url": url,
        "status": status,
        "released": released,
        "pub_code": pub_code,
        "pub_name": payload.get("pubName"),
        "formats": sorted(files_e.keys()),
        "payload": payload if released else None,
    }


def check_rss(year: int) -> Dict[str, Any]:
    status, body = _http_get(RSS_URL)
    if status != 200:
        return {"source": "rss", "url": RSS_URL, "status": status, "released": False, "error": f"HTTP {status}"}
    try:
        root = ET.fromstring(body)
    except Exception as exc:
        return {"source": "rss", "url": RSS_URL, "status": status, "released": False, "error": str(exc)}

    year_str = str(year)
    matches: List[Dict[str, str]] = []
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        low = title.lower()
        if "service year report" in low and year_str in low:
            matches.append({"title": title, "link": link, "pubDate": pub_date})

    return {
        "source": "rss",
        "url": RSS_URL,
        "status": status,
        "released": bool(matches),
        "matches": matches,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check JW.org for Service Year Report release.")
    parser.add_argument("--source", choices=("api", "rss"), required=True)
    parser.add_argument("--year", type=int, default=2026, help="Service year to watch (default: 2026)")
    args = parser.parse_args()

    state = _load_state()
    year_key = str(args.year)
    detected_map = state.setdefault("detected", {})

    result = check_api(args.year) if args.source == "api" else check_rss(args.year)
    state[f"last_check_{args.source}"] = {
        "checked_at": _now_iso(),
        "year": args.year,
        "status": result.get("status"),
        "released": bool(result.get("released")),
        "error": result.get("error"),
    }

    if result.get("released"):
        out_dir = DATA_DIR / f"syr{str(args.year)[-2:]}"
        out_dir.mkdir(parents=True, exist_ok=True)
        downloaded: List[str] = []

        if args.source == "api" and result.get("payload"):
            (out_dir / f"syr{str(args.year)[-2:]}_api.json").write_text(
                json.dumps(result["payload"], indent=2), encoding="utf-8"
            )
            downloaded = _download_api_files(result["pub_code"], result["payload"], out_dir)
        elif args.source == "rss":
            (out_dir / f"syr{str(args.year)[-2:]}_rss.json").write_text(
                json.dumps(result["matches"], indent=2), encoding="utf-8"
            )

        already_alerted = bool(detected_map.get(year_key, {}).get(args.source))
        detected_map.setdefault(year_key, {})[args.source] = {
            "detected_at": _now_iso(),
            "downloaded": downloaded,
        }

        if not already_alerted:
            title = f"JW.org {args.year} Service Year Report Released ({args.source.upper()})"
            details = [
                f"Detected at: {_now_iso()}",
                f"Source: {result['url']}",
            ]
            if downloaded:
                details.append("Downloaded files: " + ", ".join(downloaded))
            if result.get("matches"):
                for m in result["matches"]:
                    details.append(f"RSS item: {m['title']} ({m['link']})")
            details.append("Running model pipeline (run_model.py + render_docs.py) and syncing GitHub now...")
            body = "\n".join(details)
            alert_file = out_dir / "RELEASE_ALERT.md"
            alert_file.write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
            _notify(title, body, summary_file=alert_file)
            print(f"[RELEASE DETECTED] {title}\n{body}", flush=True)

            # Automatically run model, regenerate docs, push to GitHub, and send completion alert via Hermes
            run_report = _run_model_and_sync(args.year)
            done_title = f"JW SY{args.year} Model Run & GitHub Sync Complete"
            done_file = out_dir / "MODEL_RUN_REPORT.md"
            done_file.write_text(f"# {done_title}\n\n{run_report}\n", encoding="utf-8")
            _notify(done_title, run_report, summary_file=done_file)
            print(f"[PIPELINE DONE]\n{run_report}", flush=True)
        else:
            print(f"[ALREADY DETECTED] SYR {args.year} via {args.source}", flush=True)
    else:
        print(
            f"[NOT YET] SYR {args.year} via {args.source} (HTTP {result.get('status')})"
            + (f" error={result.get('error')}" if result.get("error") else ""),
            flush=True,
        )

    _save_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
