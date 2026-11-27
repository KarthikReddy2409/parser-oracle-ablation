#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Injection correctness check for all MinerU oracle arms. 32-page equivalence set (outputs rebuilt with CURRENT harness
# code into preds/phase2/mineru/check/<arm>) + full dev outputs (preds/phase2/mineru_dev/*). DEV ONLY. Report in logs/phase2/injection_check.txt
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; H=scripts/phase2/mineru_harness.py; K=scripts/phase2/check_injection.py
L=p2_mineru_dev30; O=preds/phase2/mineru/check; OUT=logs/phase2/injection_check.txt; : > $OUT
for A in S-LRO S-F S-F-anylabel S-Tab all LOO-T LOO-F LOO-Tab; do
  $P $H assemble $L $O/$A --arm $A --cache-p cache/mineru/P --cache-g cache/mineru/G > logs/phase2/check_asm_$A.log 2>&1 || echo "ASM FAIL $A" >> $OUT; done
for A in S-T LOO-LRO; do $P $H run $L $O/$A --arm $A > logs/phase2/check_fresh_$A.log 2>&1 || echo "RUN FAIL $A" >> $OUT; done
echo "=== 32-page set (current code) ===" >> $OUT
for A in S-T S-F S-F-anylabel S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab; do $P $K $L $A $O/$A --cache-p cache/mineru/P --cache-g cache/mineru/G 2>/dev/null >> $OUT; done
echo "=== full dev (outputs scored in the corrected table) ===" >> $OUT
D=preds/phase2/mineru_dev
for s in S-T:fresh S-Tab:cached LOO-F:cached S-F:cached_v2 S-F-anylabel:cached_v2 all:cached_v2 LOO-T:cached_v2 LOO-Tab:cached_v2 LOO-LRO:fresh_v2; do
  A=${s%%:*}; $P $K dev $A $D/${s##*:}/$A --cache-p cache/mineru_dev/P --cache-g cache/mineru_dev/G 2>/dev/null >> $OUT; done
echo CHECKDONE >> $OUT
