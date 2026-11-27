#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Waits for run_iou_sensitivity.sh (assembly + gates + scoring). If it ended ALLDONE -> start C. If it stopped at the gate, the ONLY tolerated
# cause is the Docling LAYOUT_SECTION_MISMATCH against cached_B (clusters-only sidecars): then run run_iou_sensitivity_score.sh (base cached_C);
# C starts only after that ends ALLDONE. Any other stop: no further steps (report). C never overlaps Docker scoring.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; LG=logs/phase2/review_r2
while pgrep -f "phase2/run_iou_sensitivity.sh" > /dev/null; do sleep 30; done
D=$LG/iou_driver.log; echo "[$(date +%T)] iou driver ended: $(tail -1 $D)"
if ! grep -q "^ALLDONE" $D; then
  if grep -q "STOPPED_GATE" $D && grep -q "ASSEMBLY_DONE" $D; then
    other=$(grep -v "^\[docling" $LG/iou/layout_invariant.txt | grep -o "LAYOUT_MISMATCH_TOTAL=[1-9][0-9]*" | head -1)
    nsec=$(grep "^\[docling" $LG/iou/layout_invariant.txt | grep -c "LAYOUT_SECTION_MISMATCH")
    inj=$(grep -o "MALFORMED_TOTAL=[0-9]*" $LG/iou/injection_check.txt | cut -d= -f2 | paste -sd+ - | bc)
    echo "[$(date +%T)] gate stop: non-Docling layout mismatches='$other' docling section-mismatch lines=$nsec injection_sum=$inj"
    if [ -z "$other" ] && [ "$inj" = 0 ]; then
      mv $LG/iou/layout_invariant.txt $LG/iou/layout_invariant_BASE_cached_B_INVALID.txt; mv $LG/iou/injection_check.txt $LG/iou/injection_check_first.txt
      scripts/phase2/run_iou_sensitivity_score.sh > $LG/iou_score_driver.log 2>&1; tail -2 $LG/iou_score_driver.log
      grep -q "^ALLDONE" $LG/iou_score_driver.log || { echo "continuation did not finish: STOP"; exit 2; }
    else echo "gate stop not explained by the sidecar base: STOP"; exit 2; fi
  else echo "iou driver stopped for another reason: STOP"; exit 2; fi
fi
echo "[$(date +%T)] starting C (formula-on)"; scripts/phase2/run_docling_formula_c.sh > $LG/formula_driver.log 2>&1; echo "[$(date +%T)] C ended: $(tail -1 $LG/formula_driver.log)"
