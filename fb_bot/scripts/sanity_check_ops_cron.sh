#!/usr/bin/env bash
# Sanity check: ops_notify hourly cron is installed, scheduler is running, optional log tail.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OPS_SCRIPT="${SCRIPT_DIR}/ops_notify.py"
LOG_FILE="${OPS_CRON_LOG:-/tmp/ops_notify.log}"
FAIL=0

echo "== ops_notify cron sanity check"
echo "   Expected script: $OPS_SCRIPT"
echo ""

if ! crontab -l 2>/dev/null | grep -Fq "ops_notify.py"; then
  echo "FAIL: crontab has no line containing ops_notify.py"
  echo "      Run: crontab -e   and add the hourly line (see fb_bot/README.md)"
  FAIL=1
else
  echo "OK: crontab references ops_notify.py"
  crontab -l 2>/dev/null | grep -F "ops_notify.py" || true
fi
echo ""

if [[ -f "$OPS_SCRIPT" ]]; then
  echo "OK: script file exists"
else
  echo "FAIL: script missing at $OPS_SCRIPT"
  FAIL=1
fi
echo ""

# Scheduler (Debian/Ubuntu: cron; some distros: crond)
if command -v systemctl >/dev/null 2>&1; then
  if systemctl is-active --quiet cron 2>/dev/null || systemctl is-active --quiet crond 2>/dev/null; then
    echo "OK: systemd reports cron service active"
  else
    echo "WARN: cron/crond service not active (or not managed by systemd); check: systemctl status cron"
    # not a hard fail — user might use another scheduler
  fi
elif pgrep -x cron >/dev/null 2>&1 || pgrep -x crond >/dev/null 2>&1; then
  echo "OK: cron process is running"
else
  echo "WARN: could not confirm cron daemon (no systemctl/pgrep match)"
fi
echo ""

if [[ -f "$LOG_FILE" ]]; then
  echo "Log $LOG_FILE (last 8 lines):"
  tail -n 8 "$LOG_FILE" | sed 's/^/  /'
else
  echo "INFO: no $LOG_FILE yet (normal until the first hourly run after install)"
fi
echo ""

if [[ "$FAIL" -ne 0 ]]; then
  echo "Result: FAILED"
  exit 1
fi
echo "Result: OK"
exit 0
