#!/usr/bin/env bash
# start_generator.sh
# Startup script for CK Transient Inn Local Receipt & Authorization Generator
#./start_generator.sh

set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

echo "🏔️ Initializing CK Transient Inn Local Generator..."

# 1. Setup / detect virtual environment
if [ ! -d ".venv" ]; then
    echo "📦 Creating virtual environment..."
    if command -v uv &> /dev/null; then
        uv venv .venv
        uv pip install --python .venv/bin/python flask pillow pydantic pytz python-dotenv requests
    else
        python3 -m venv .venv
        .venv/bin/pip install --upgrade pip
        .venv/bin/pip install flask pillow pydantic pytz python-dotenv requests
    fi
fi

# 2. Launch Local Flask Generator
echo "🚀 Starting server at http://127.0.0.1:5055..."
PORT="${PORT:-5055}" .venv/bin/python local_generator_app.py
