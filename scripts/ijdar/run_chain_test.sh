#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# IJDAR overnight test chain (user decisions 2026-12-08): (1) MinerU v7 test (fresh LOO-LRO + frozen assemblies, gates, scoring);
# (2) only if (1) ends ALLDONE: text-matching threshold sensitivity on TEST (0.3/0.5/0.7, all three tools, gates, scoring). Sequential.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; mkdir -p logs/ijdar
bash scripts/phase2/run_mineru_test_oracle_v7.sh > logs/phase2/test_v7_driver.log 2>&1; echo "mineru v7 test rc=$?"
grep -q "^ALLDONE" logs/phase2/test_v7_driver.log || { echo "MinerU v7 not ALLDONE: threshold test NOT started"; echo CHAIN_DONE; exit 1; }
SPLIT=test bash scripts/ijdar/run_tcov_sensitivity.sh > logs/ijdar/tcov_test_driver.log 2>&1; echo "tcov test rc=$?"
echo CHAIN_DONE
