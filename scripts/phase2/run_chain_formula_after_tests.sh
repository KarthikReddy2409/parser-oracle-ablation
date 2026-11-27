#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# After the test chain reaches CHAIN_ALLDONE, resume formula-ON exactly: SIGTERM to the old driver shells only, SIGCONT the
# paused group (in-flight ref run finishes untouched), then run the continuation driver with the layout invariant gate. If the chain stopped: do nothing.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
while pgrep -f run_chain_test_B_v6.sh > /dev/null; do sleep 60; done
if ! grep -q "^CHAIN_ALLDONE" logs/phase2/chain_test_B_v6.log; then echo "[$(date +%T)] test chain did not reach CHAIN_ALLDONE: formula-ON NOT resumed"; exit 1; fi
echo "[$(date +%T)] before:"; ps -o pid,pgid,stat,command -g 35411
kill -TERM 35418 35420 55981 2>&1; kill -CONT -35411; sleep 5
echo "[$(date +%T)] after:"; ps -o pid,pgid,stat,command -g 35411
bash scripts/phase2/run_docling_dev_formula_v2.sh > logs/phase2/docling_formula_v2_driver.log 2>&1; echo "[$(date +%T)] formula v2 rc=$?"
