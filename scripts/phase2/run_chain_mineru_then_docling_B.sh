#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Sequencing wrapper (never concurrent): wait for the MinerU dev freeze driver to exit; start the Docling option-B dev driver ONLY if the MinerU
# driver finished with all gates 0 (ALLDONE). Otherwise stop (any non-zero invariant or gate stops the chain).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
while pgrep -f run_mineru_dev_freeze.sh > /dev/null; do sleep 30; done
if grep -q "^ALLDONE" logs/phase2/mineru_fz_dev_driver.log; then
  echo "[$(date +%T)] MinerU dev freeze OK -> Docling option B dev"; bash scripts/phase2/run_docling_dev_optionB.sh > logs/phase2/docling_B_dev_driver.log 2>&1; echo "[$(date +%T)] docling rc=$?"
else echo "[$(date +%T)] MinerU dev driver did not reach ALLDONE: Docling NOT started"; fi
