#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Sequencing wrapper (never concurrent): Docling TEST option B -> (only if ALLDONE) MinerU TEST v6. Any gate/stop -> chain stops.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
echo "[$(date +%T)] start Docling test B"; bash scripts/phase2/run_docling_test_oracle_B.sh > logs/phase2/docling_test_B_driver.log 2>&1; echo "[$(date +%T)] docling rc=$?"
if ! grep -q "^ALLDONE" logs/phase2/docling_test_B_driver.log; then echo "Docling test B did not reach ALLDONE: chain STOPPED"; exit 1; fi
echo "[$(date +%T)] start MinerU test v6"; bash scripts/phase2/run_mineru_test_oracle_v6.sh > logs/phase2/mineru_test_v6_driver.log 2>&1; echo "[$(date +%T)] mineru rc=$?"
grep -q "^ALLDONE" logs/phase2/mineru_test_v6_driver.log && echo CHAIN_ALLDONE || echo "MinerU test v6 did not reach ALLDONE: chain STOPPED"
