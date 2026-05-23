#!/usr/bin/env python3
import argparse
import json
from collections import Counter
from pathlib import Path


def parse_args():
    p = argparse.ArgumentParser(description="Summarize FB bot message_decision logs")
    p.add_argument("--log", default="/home/andre/.pm2/logs/fb-bot-out.log", help="Path to PM2 out log")
    p.add_argument("--tail", type=int, default=5000, help="How many latest log lines to parse")
    return p.parse_args()


def main():
    args = parse_args()
    log_path = Path(args.log)
    if not log_path.exists():
        print(json.dumps({"ok": False, "error": f"log not found: {log_path}"}, ensure_ascii=False))
        return

    lines = log_path.read_text(errors="ignore").splitlines()
    lines = lines[-args.tail:]

    decisions = []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        if '"event": "message_decision"' not in s and '"event":"message_decision"' not in s:
            continue

        start = s.find('{')
        end = s.rfind('}')
        if start == -1 or end == -1 or end <= start:
            continue
        raw = s[start:end + 1]
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        if obj.get("event") == "message_decision":
            decisions.append(obj)

    reason_counts = Counter(d.get("reason", "unknown") for d in decisions)
    static_intents = Counter(d.get("static_intent", "none") for d in decisions if d.get("static_match"))

    total = len(decisions)
    fb_sent = sum(1 for d in decisions if d.get("fb_sent"))
    ai_attempted = sum(1 for d in decisions if d.get("ai_attempted"))
    ai_success = sum(1 for d in decisions if d.get("ai_success"))

    summary = {
        "ok": True,
        "tail_lines": len(lines),
        "decisions": total,
        "fb_sent": fb_sent,
        "reply_rate_pct": round((fb_sent / total * 100), 1) if total else 0.0,
        "ai_attempted": ai_attempted,
        "ai_success": ai_success,
        "top_reasons": reason_counts.most_common(10),
        "top_static_intents": static_intents.most_common(10),
    }

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
