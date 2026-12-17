#!/usr/bin/env bash
# ReelKit launcher for macOS and Linux.
set -euo pipefail
cd "$(dirname "$0")/engine"
command -v ffmpeg >/dev/null || { echo "Install FFmpeg first (macOS: brew install ffmpeg)."; exit 1; }
if [ ! -x .venv/bin/python ]; then
  echo "First start: setting up ReelKit (a few minutes, needs internet)."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python -m reelkit_engine serve "$@"
