import json
import os
import subprocess
import sys
import time
from datetime import datetime, UTC
from pathlib import Path
from typing import Optional

from botpkg import config as app_config

BOOKING_ROUTER_TIMEOUT_SEC = 120


def _safe_read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _last_non_empty_line(path: Path) -> str:
    content = _safe_read_text(path)
    if not content:
        return ""
    for line in reversed(content.splitlines()):
        if line.strip():
            return line.strip()
    return ""


def _last_line_containing(path: Path, needle: str) -> str:
    content = _safe_read_text(path)
    if not content:
        return ""
    n = needle.lower()
    for line in reversed(content.splitlines()):
        if n in line.lower():
            return line.strip()
    return ""


def _read_auto_reply_state(base_dir: Path) -> str:
    state_path = base_dir / "auto_reply_state.txt"
    try:
        if state_path.exists():
            value = state_path.read_text(encoding="utf-8", errors="ignore").strip().upper()
            if "ON" in value:
                return "ON"
            if "OFF" in value:
                return "OFF"
    except Exception:
        pass
    return "UNKNOWN"


def parse_heartbeat_status(heartbeat_file: Path, now_ts: float | None = None, stale_seconds: int | None = None) -> dict:
    stale_limit = stale_seconds if stale_seconds is not None else app_config.HEARTBEAT_STALE_SECONDS
    now = now_ts if now_ts is not None else datetime.now(UTC).timestamp()

    if not heartbeat_file.exists():
        return {
            "status": "missing",
            "age_seconds": None,
            "tag": "n/a",
            "stale_limit_seconds": stale_limit,
        }

    try:
        raw = heartbeat_file.read_text(encoding="utf-8", errors="ignore").strip()
        if not raw:
            return {
                "status": "missing",
                "age_seconds": None,
                "tag": "n/a",
                "stale_limit_seconds": stale_limit,
            }

        parts = raw.split("|", 1)
        ts = int(parts[0].strip())
        tag = parts[1].strip() if len(parts) > 1 else "n/a"
        age = max(0, int(now - ts))
        return {
            "status": "stale" if age > stale_limit else "fresh",
            "age_seconds": age,
            "tag": tag or "n/a",
            "stale_limit_seconds": stale_limit,
        }
    except Exception:
        return {
            "status": "invalid",
            "age_seconds": None,
            "tag": "n/a",
            "stale_limit_seconds": stale_limit,
        }


def _heartbeat_line(base_dir: Path) -> str:
    hb = parse_heartbeat_status(app_config.HEARTBEAT_FILE)
    if hb["status"] == "fresh":
        return f"Polling heartbeat: fresh ({hb['age_seconds']}s ago, tag={hb['tag']})"
    if hb["status"] == "stale":
        return f"Polling heartbeat: stale ({hb['age_seconds']}s ago, tag={hb['tag']})"
    if hb["status"] == "invalid":
        return "Polling heartbeat: invalid format"
    return "Polling heartbeat: missing"


def build_status_report(base_dir: Path) -> str:
    state = _read_auto_reply_state(base_dir)

    logs_dir = base_dir / "logs"
    audit_line = _last_non_empty_line(logs_dir / "auto_reply_audit.log")
    dlq_line = _last_non_empty_line(logs_dir / "fb_send_dead_letter.log")
    ops_metrics_path = logs_dir / "ops_metrics.json"

    invalid_signature_count = 0
    ai_failed_count = 0
    telegram_forward_fail_count = 0
    fb_send_dead_letter_count = 0
    last_alert_ts = "n/a"
    try:
        if ops_metrics_path.exists():
            data = json.loads(ops_metrics_path.read_text(encoding="utf-8", errors="ignore") or "{}")
            counts = data.get("counts", {}) or {}
            invalid_signature_count = int(counts.get("invalid_signature", 0) or 0)
            ai_failed_count = int(counts.get("ai_failed_or_empty", 0) or 0)
            telegram_forward_fail_count = int(counts.get("telegram_forward_fail", 0) or 0)
            fb_send_dead_letter_count = int(counts.get("fb_send_dead_letter", 0) or 0)
            alerts = data.get("last_alert_ts", {}) or {}
            if alerts:
                non_empty = [str(v) for v in alerts.values() if v]
                last_alert_ts = max(non_empty) if non_empty else "n/a"
    except Exception:
        pass

    fb_pm2_log = app_config.PM2_FB_LOG_PATH
    last_fb_in = _last_line_containing(fb_pm2_log, "FB message from")
    last_fb_send_ok = _last_line_containing(fb_pm2_log, "Successfully sent message to FB")
    last_state_eval = _last_line_containing(fb_pm2_log, "AUTO_REPLY_STATE evaluated=")

    lines = [
        "📊 FB Bot Status",
        f"Auto-Reply: {state}",
        _heartbeat_line(base_dir),
        f"Last state eval: {last_state_eval or 'n/a'}",
        f"Last FB incoming: {last_fb_in or 'n/a'}",
        f"Last FB send OK: {last_fb_send_ok or 'n/a'}",
        f"Last toggle audit: {audit_line or 'n/a'}",
        f"Last FB dead-letter: {dlq_line or 'none'}",
        (
            "Ops counters: "
            f"invalid_signature={invalid_signature_count}, "
            f"ai_failed={ai_failed_count}, "
            f"tg_forward_fail={telegram_forward_fail_count}, "
            f"fb_dead_letter={fb_send_dead_letter_count}"
        ),
        f"Last alert ts: {last_alert_ts}",
    ]
    return "\n".join(lines)


def build_ops_report(base_dir: Path) -> str:
    lines = [
        "🛠️ TG Ops Status",
    ]

    try:
        proc = subprocess.run(
            ["pm2", "describe", "tg_bot"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        out = proc.stdout or ""

        def _pick(label: str) -> str:
            for line in out.splitlines():
                if f"│ {label}" in line:
                    parts = [p.strip() for p in line.split("│") if p.strip()]
                    if len(parts) >= 2:
                        return parts[-1]
            return "n/a"

        lines.append(
            f"tg_bot: status={_pick('status')} uptime={_pick('uptime')} restarts={_pick('restarts')}"
        )
    except Exception:
        lines.append("tg_bot: pm2 describe unavailable")

    hb = parse_heartbeat_status(app_config.HEARTBEAT_FILE)
    if hb["status"] in ("fresh", "stale"):
        lines.append(
            f"heartbeat: {hb['status']} age={hb['age_seconds']}s tag={hb['tag']} limit={hb['stale_limit_seconds']}s"
        )
    else:
        lines.append(f"heartbeat: {hb['status']}")

    wd_state = Path(base_dir) / "temp" / "tg_watchdog_state.env"
    if wd_state.exists():
        state_raw = _safe_read_text(wd_state)
        vals = {}
        for ln in state_raw.splitlines():
            if "=" in ln:
                k, v = ln.split("=", 1)
                vals[k.strip()] = v.strip()
        lines.append(
            "watchdog: "
            f"fail_count={vals.get('FAIL_COUNT','n/a')} "
            f"last_restart_ts={vals.get('LAST_RESTART_TS','n/a')} "
            f"last_notify_ts={vals.get('LAST_NOTIFY_TS','n/a')}"
        )
    else:
        lines.append("watchdog: state file missing")

    lines.append(f"auto_reply: {_read_auto_reply_state(base_dir)}")
    return "\n".join(lines)


async def handle_status_or_help(text_lower: str, update, base_dir) -> bool:
    if not update.message:
        return False

    status_cmds = ["/status", "status", "bot status", "/bot status"]
    if text_lower in status_cmds:
        await update.message.reply_text(build_status_report(Path(base_dir)))
        return True

    ops_cmds = ["/ops", "ops", "bot ops", "/bot ops"]
    if text_lower in ops_cmds:
        await update.message.reply_text(build_ops_report(Path(base_dir)))
        return True

    quick_cmds = ["/menu", "menu", "/start", "start", "commands", "/commands"]
    if text_lower in quick_cmds:
        await update.message.reply_text(
            "Quick commands:\n"
            "- /ops  (system health)\n"
            "- /status  (fb bot status)\n"
            "- /bot on\n"
            "- /bot off\n"
            "- /help"
        )
        return True

    help_cmds = ["/help", "help", "bot help", "/bot help"]
    if text_lower in help_cmds:
        await update.message.reply_text(
            "Commands:\n"
            "- /menu | /start\n"
            "- /ops | ops | bot ops\n"
            "- /status | status | bot status\n"
            "- /bot on | bot on\n"
            "- /bot off | bot off\n"
            "- /help"
        )
        return True

    return False


def parse_dry_run(text: str) -> tuple[str, str, bool]:
    text_lower = (text or "").lower().strip()
    dry_run = False
    if text_lower.startswith("/dryrun "):
        dry_run = True
        text = text[8:].strip()
        text_lower = text.lower().strip()
    elif text_lower.startswith("dryrun "):
        dry_run = True
        text = text[7:].strip()
        text_lower = text.lower().strip()
    return text, text_lower, dry_run


def build_reply_source_context(update, text: str, is_booking_message_fn, extract_fb_guest_context_fn) -> dict:
    if update.message and update.message.reply_to_message and is_booking_message_fn(text):
        return extract_fb_guest_context_fn(update.message.reply_to_message.text or "")
    return {}


async def handle_auto_reply_toggle(text_lower: str, update, base_dir) -> bool:
    if not update.message:
        return False

    if any(cmd in text_lower for cmd in ["/auto on", "auto on", "bot on", "/bot on", "ai on", "/ai on"]):
        try:
            state_path = base_dir / "auto_reply_state.txt"
            with open(state_path, "w") as f:
                f.write("ON")

            try:
                audit_dir = Path(base_dir) / "logs"
                audit_dir.mkdir(parents=True, exist_ok=True)
                audit_path = audit_dir / "auto_reply_audit.log"
                actor = update.effective_user.id if update.effective_user else "unknown"
                payload = {
                    "event": "auto_reply_toggle",
                    "ts": datetime.now(UTC).isoformat(),
                    "state": "ON",
                    "actor_user_id": actor,
                    "state_file": str(state_path),
                    "source": "telegram_command",
                }
                with open(audit_path, "a") as af:
                    af.write(json.dumps(payload, ensure_ascii=False) + "\n")
                print(json.dumps(payload, ensure_ascii=False), flush=True)
            except Exception as audit_e:
                print(f"WARN: toggle audit log failed: {audit_e}", flush=True)

            await update.message.reply_text("✅ Facebook Auto-Reply is now ON.\nThe AI will automatically reply to incoming Facebook messages.")
            print("DEBUG: Auto-Reply set to ON", flush=True)
            return True
        except Exception as e:
            print(f"ERROR: Failed to write state: {e}", flush=True)

    if any(cmd in text_lower for cmd in ["/auto off", "auto off", "bot off", "/bot off", "ai off", "/ai off"]):
        try:
            state_path = base_dir / "auto_reply_state.txt"
            with open(state_path, "w") as f:
                f.write("OFF")

            try:
                audit_dir = Path(base_dir) / "logs"
                audit_dir.mkdir(parents=True, exist_ok=True)
                audit_path = audit_dir / "auto_reply_audit.log"
                actor = update.effective_user.id if update.effective_user else "unknown"
                payload = {
                    "event": "auto_reply_toggle",
                    "ts": datetime.now(UTC).isoformat(),
                    "state": "OFF",
                    "actor_user_id": actor,
                    "state_file": str(state_path),
                    "source": "telegram_command",
                }
                with open(audit_path, "a") as af:
                    af.write(json.dumps(payload, ensure_ascii=False) + "\n")
                print(json.dumps(payload, ensure_ascii=False), flush=True)
            except Exception as audit_e:
                print(f"WARN: toggle audit log failed: {audit_e}", flush=True)

            await update.message.reply_text("🛑 Facebook Auto-Reply is now OFF.\nIncoming messages will still be forwarded here, but you must reply manually.")
            print("DEBUG: Auto-Reply set to OFF", flush=True)
            return True
        except Exception as e:
            print(f"ERROR: Failed to write state: {e}", flush=True)

    return False


async def run_booking_router(
    update,
    context,
    chat_id: int,
    text: str,
    dry_run: bool,
    reply_source_context: dict,
    *,
    run_id: str,
    router_path,
    parse_router_output_fn,
    handle_router_conflict_fn,
    send_generated_booking_assets_fn,
    mark_booked_from_router_payload_fn=None,
):
    if not update.message:
        return

    ref_tag = (run_id[:6].upper() if run_id else "N/A")


    await update.message.reply_text("🔄 Processing booking...")
    if dry_run:
        await update.message.reply_text("🧪 Dry-run mode: no calendar/CSV/database writes will be made.")

    try:
        env = os.environ.copy()
        env["CK_ROUTER_MACHINE_READABLE"] = "1"
        env["CK_ROUTER_SUPPRESS_USAGE"] = "1"
        if dry_run:
            env["CK_DRY_RUN"] = "1"
        if run_id:
            env["CK_RUN_ID"] = run_id
        if reply_source_context:
            env["CK_FB_CONTEXT_JSON"] = json.dumps(reply_source_context, ensure_ascii=True)

        started_at = time.monotonic()
        result = subprocess.run(
            [sys.executable, str(router_path), text],
            capture_output=True,
            text=True,
            timeout=BOOKING_ROUTER_TIMEOUT_SEC,
            env=env,
        )

        output = result.stdout + result.stderr
        if "Usage: telegram_router.py <command_text>" in output:
            uid = update.effective_user.id if update.effective_user else "na"
            print(
                f"BOOKING_ROUTER_USAGE_FAIL run_id={run_id} chat_id={chat_id} user_id={uid} text={text!r}",
                flush=True,
            )
        elapsed_sec = time.monotonic() - started_at
        print(
            f"BOOKING_ROUTER_RESULT run_id={run_id} code={result.returncode} out_len={len(output)} elapsed_sec={elapsed_sec:.2f}",
            flush=True,
        )

        router_payload, clean_output = parse_router_output_fn(output)

        if result.returncode == 2 and router_payload and router_payload.get("status") == "conflict":
            await handle_router_conflict_fn(update, context, router_payload)
            return

        if result.returncode == 0 and clean_output.strip():
            await update.message.reply_text("✅ [#{}] {}".format(ref_tag, clean_output.strip()))
            asset_paths = router_payload.get("asset_paths") if isinstance(router_payload, dict) else None
            try:
                await send_generated_booking_assets_fn(update.message, asset_paths)
            except Exception as asset_err:
                print(
                    "BOOKING_ASSET_SEND_ERROR run_id=%s chat_id=%s error=%s" % (run_id, chat_id, asset_err),
                    flush=True,
                )
            if mark_booked_from_router_payload_fn and router_payload:
                changed, details = mark_booked_from_router_payload_fn(router_payload)
                if changed:
                    await update.message.reply_text(f"📌 Lead pipeline updated: booked ({details})")
        else:
            await update.message.reply_text((clean_output.strip() if clean_output.strip() else "⚠️ Could not process.") + "\nRef: #{}".format(ref_tag))

    except subprocess.TimeoutExpired as e:
        print(
            f"BOOKING_ROUTER_TIMEOUT run_id={run_id} chat_id={chat_id} timeout_sec={getattr(e, 'timeout', BOOKING_ROUTER_TIMEOUT_SEC)}",
            flush=True,
        )
        await update.message.reply_text("⚠️ Booking timed out.\nRef: #{}".format(ref_tag))
    except Exception as e:
        await update.message.reply_text("⚠️ Error: {}\nRef: #{}".format(str(e), ref_tag))
