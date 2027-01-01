#!/bin/bash
# Video Downloader Lite for macOS (and Linux: bash "Start Video Downloader.command").
# Needs Python 3.10+ (python.org or Homebrew). Double-click to start; the first time,
# right-click > Open > Open.
cd "$(dirname "$0")" || exit 1
PY=""
for p in python3.13 python3.12 python3.11 python3.10 python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  # Apple's /usr/bin/python3 is a placeholder until the developer tools are installed, so check it runs.
  if command -v "$p" >/dev/null 2>&1 && "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
    PY="$p"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Video Downloader needs Python 3.10 or newer, and it isn't installed on this Mac."
  echo "Install it from https://www.python.org/downloads/ and double-click this file again."
  echo "Or use the Video-Downloader-mac .dmg, which needs nothing."
  open "https://www.python.org/downloads/" 2>/dev/null
  read -r -p "Press Enter to close."
  exit 1
fi
"$PY" lite_launch.py "$@" || read -r -p "Something went wrong (see above). Press Enter to close."
