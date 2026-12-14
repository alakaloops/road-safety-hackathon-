#!/usr/bin/env bash
# Runs all 7 replay scenarios + unit tests. Exit code 0 = all passed.
set -e
cd "$(dirname "$0")/.."
PY=python; [ -x .venv/Scripts/python ] && PY=.venv/Scripts/python; [ -x .venv/bin/python ] && PY=.venv/bin/python
$PY tools/replay.py
$PY -m unittest discover -s server -p "test_*.py" -t .
