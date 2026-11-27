#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Re-run of the checker mutation tests for the record (written to log files). DEV copies, checkers only, no model runs.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
SCR=$(mktemp -d)
for t in mineru docling marker; do
  echo "[$(date -u +%FT%TZ)] start $t"
  envs/eval/bin/python scripts/phase2/mutation_tests.py --tool "$t" --n 5 --out "$SCR" > "logs/phase2/mutation/$t.txt" 2>&1; rc=$?
  echo "[$(date -u +%FT%TZ)] $t rc=$rc"
done
rm -rf "$SCR"
