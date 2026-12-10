#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# IJDAR Phase 1 chain (sequential, never concurrent): MinerU merge-freeze DEV driver -> (a) tag-strip scoring dev, test -> text-matching sensitivity dev.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
mkdir -p logs/phase2/mineru_mz logs/ijdar
bash scripts/phase2/run_mineru_dev_mergefreeze.sh > logs/phase2/mineru_mz/dev_driver.log 2>&1; echo "mergefreeze dev rc=$?"
SPLIT=dev bash scripts/ijdar/run_tagstrip_score.sh > logs/ijdar/tagstrip_dev_driver.log 2>&1; echo "tagstrip dev rc=$?"
SPLIT=test bash scripts/ijdar/run_tagstrip_score.sh > logs/ijdar/tagstrip_test_driver.log 2>&1; echo "tagstrip test rc=$?"
if grep -q GATES_OK logs/phase2/mineru_mz/dev_driver.log; then SPLIT=dev bash scripts/ijdar/run_tcov_sensitivity.sh > logs/ijdar/tcov_dev_driver.log 2>&1; echo "tcov dev rc=$?"
else echo "tcov dev SKIPPED (merge-freeze dev gates not OK; MinerU reference cached_fz2 not valid)"; fi
echo CHAIN_DONE
