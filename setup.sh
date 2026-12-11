#!/usr/bin/env bash
# One-time setup on macOS / Linux.  Usage:  ./setup.sh            (core)
#                                          ./setup.sh --separate (also installs Demucs)
set -e
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || echo "NOTE: ffmpeg not found. Install it (macOS: brew install ffmpeg) to read m4a/webm/opus files."
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
if [ "$1" = "--separate" ]; then pip install -r requirements-separation.txt; else pip install -r requirements.txt; fi
echo
echo "Done. Next time, activate with:  source .venv/bin/activate"
echo "Then run:                        python chordchart.py path/to/song.mp3"
