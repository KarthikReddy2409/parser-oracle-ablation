#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# wait for the Marker dev build v2 driver to end (ALLDONE / STOPPED*), incl. its Docker ceiling step, then run the Docling items re-check (never concurrent)
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
until grep -qE "^ALLDONE|^STOPPED" logs/phase2/marker_dev_build_v2_driver.log; do sleep 60; done
while pgrep -f run_marker_dev_build_v2.sh > /dev/null; do sleep 30; done
echo "[$(date +%T)] marker v2 ended: $(grep -E '^ALLDONE|^STOPPED' logs/phase2/marker_dev_build_v2_driver.log | tail -1)"
bash scripts/phase2/run_docling_layout_items_recheck.sh
