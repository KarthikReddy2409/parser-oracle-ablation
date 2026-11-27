#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Sequential chain: Docling TEST matrix (default config), THEN formula-ON dev arms. Never concurrent.
# The formula-ON dev step is skipped only if the test run stopped on the crash cap (machine/tool problem; needs a manual check).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
bash scripts/phase2/run_docling_test_oracle.sh; rc=$?; echo "[$(date +%T)] TEST driver rc=$rc"
if [ $rc = 1 ] || [ $rc = 3 ]; then echo "test run stopped (crash cap / incomplete, rc=$rc): formula-ON dev step NOT started"; exit 1; fi
bash scripts/phase2/run_docling_dev_formula.sh; echo "[$(date +%T)] FORMULA driver rc=$?"
