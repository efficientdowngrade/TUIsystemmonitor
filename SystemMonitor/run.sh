#!/bin/sh
# First run creates a private virtual environment next to this file.
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/pip ] || python3 -m venv .venv
.venv/bin/python -c "import textual, psutil" 2>/dev/null || .venv/bin/pip install "textual==8.2.8" psutil
exec .venv/bin/python system_monitor.py
