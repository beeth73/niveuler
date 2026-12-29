#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# What CI checks, run here before a push, so a red CI is never found commits later (0.1.4).
#
#   scripts/check.sh          lint, types, the whole test suite with coverage, and the strict docs build
#   scripts/check.sh --fast   lint, types and the fast test tier only
set -eu
cd "$(dirname "$0")/.."
py=${PYTHON:-.venv/bin/python}
"$py" -m ruff check src tests
"$py" -m mypy
if [ "${1:-}" = "--fast" ]; then
    "$py" -m pytest -q -p no:cacheprovider -n auto -m "not slow"
    exit 0
fi
"$py" -m pytest -q -p no:cacheprovider -n auto --cov=niveuler --cov-report=term:skip-covered --cov-fail-under=84
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
"$py" -m sphinx -W --keep-going -q -b html docs "$out"
echo "check.sh: everything CI checks passed"
