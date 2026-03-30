#!/bin/bash
# Preflight Check: Detect and clean up processes on a specific port.
PORT=$1

if [ -z "$PORT" ]; then
    echo "Usage: $0 <port>"
    exit 1
fi

echo "🔍 Checking port $PORT for existing processes..."
PIDS=$(lsof -t -i :$PORT 2>/dev/null)

if [ -z "$PIDS" ]; then
    echo "✅ No processes found on port $PORT. Clean state."
    exit 0
else
    echo "⚠️ Port $PORT is occupied by PIDs: $PIDS. Terminating..."
    # Attempt graceful shutdown first, then force if needed
    kill $PIDS 2>/dev/null
    sleep 1
    # Force kill any survivors
    REMAINING=$(lsof -t -i :$PORT 2>/dev/null)
    if [ ! -z "$REMAINING" ]; then
        echo "💀 Force killing remaining processes: $REMAINING"
        kill -9 $REMAINING 2>/dev/null
    fi
    echo "🚀 Port $PORT has been cleared."
    exit 0
fi
