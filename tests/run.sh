#!/bin/sh
set -eu

export PYTHONDONTWRITEBYTECODE=1
exec "${PYTHON:-python3}" -B -- "$(dirname -- "$0")/test_triage.py"
