#!/usr/bin/env python3
"""Trace CK booking flow logs by run_id.

Usage:
  python3 scripts/trace_run_id.py --run-id <id>
  python3 scripts/trace_run_id.py --latest
  python3 scripts/trace_run_id.py --latest --lines 800
  python3 scripts/trace_run_id.py --run-id <id> --json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

RUN_ID_RE = re.compile(r"run_id=([a-f0-9]{12,32})")


def run_cmd(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f"command failed: {' '.join(cmd)}")
    return proc.stdout


def fetch_pm2_logs(app: str, lines: int) -> str:
    # pm2 logs --nostream includes both out+error with file headers.
    return run_cmd(["pm2", "logs", app, "--lines", str(lines), "--nostream"])


def detect_latest_run_id(text: str) -> str | None:
    latest = None
    for line in text.splitlines():
        m = RUN_ID_RE.search(line)
        if m:
            latest = m.group(1)
    return latest


def collect_run_lines(text: str, run_id: str) -> list[str]:
    needle = f"run_id={run_id}"
    out: list[str] = []
    for line in text.splitlines():
        if needle in line:
            out.append(line)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default="tg_bot", help="pm2 app name (default: tg_bot)")
    ap.add_argument("--lines", type=int, default=1200, help="how many recent pm2 lines to scan")
    ap.add_argument("--run-id", help="specific run_id to trace")
    ap.add_argument("--latest", action="store_true", help="auto-detect latest run_id")
    ap.add_argument("--json", action="store_true", help="output JSON")
    args = ap.parse_args()

    if not args.run_id and not args.latest:
        print("error: provide --run-id <id> or --latest", file=sys.stderr)
        return 2

    logs = fetch_pm2_logs(args.app, args.lines)

    run_id = args.run_id
    if args.latest:
        run_id = detect_latest_run_id(logs)
        if not run_id:
            msg = "No run_id found in scanned logs."
            if args.json:
                print(json.dumps({"ok": False, "error": msg}))
            else:
                print(msg)
            return 1

    lines = collect_run_lines(logs, run_id)
    if args.json:
        print(json.dumps({
            "ok": True,
            "app": args.app,
            "run_id": run_id,
            "line_count": len(lines),
            "lines": lines,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"run_id={run_id} app={args.app} matches={len(lines)}")
        print("-" * 72)
        for ln in lines:
            print(ln)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
