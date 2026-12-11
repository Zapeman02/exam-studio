#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
echo "Unit tests"
(cd BE && python3 -m unittest discover -s tests -t . -q)
echo "UI tests"
${STUDIO_PY:-.venv/bin/python} -m unittest e2e/test_ui.py -q
echo "All good."
