#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# LAYOUT INVARIANT, assembly-level (no model runs): predicted-layout arms must have the baseline's post-cleanup layout.
#  1. Docling DEV: re-assemble the 7 predicted-layout arms with sidecars (cached5), md must equal cached4 (outputs after the D1 fix), check 6 arms.
#  2. MinerU DEV and TEST (retroactive): re-assemble the 6 predicted-layout arms with sidecars (cached_inv), md compared with the outputs of record
#     (counts only), check 5 arms. TEST: aggregates only (--show 0). If MinerU shows any mismatch: STOP and report.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; E=envs/eval/bin/python; LG=logs/phase2/layout_inv; mkdir -p $LG; K=scripts/phase2/check_layout_invariant.py
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
# 1. Docling dev
P=envs/docling/bin/python; H=scripts/phase2/docling_harness.py; O=preds/phase2/docling/dev
for A in baseline S-RO S-T S-F S-Tab LOO-LRO Tab-serializer; do step dl_$A $P $H assemble dev $O/cached5/$A --arm $A --cache-p cache/docling/dev/P --cache-g cache/docling/dev/G2; done
: > $LG/docling_dev.txt
for A in baseline S-RO S-T S-F S-Tab LOO-LRO Tab-serializer; do echo -n "md cached4 vs cached5 $A: " >> $LG/docling_dev.txt; $E scripts/phase2/compare_md.py dev $O/cached4/$A $O/cached5/$A --counts-only >> $LG/docling_dev.txt 2>&1; done
for A in S-RO S-T S-F S-Tab LOO-LRO Tab-serializer; do $E $K dev $A $O/cached5/$A --base $O/cached5/baseline >> $LG/docling_dev.txt 2>&1; done
cat $LG/docling_dev.txt
# 2. MinerU dev + test
MP=envs/mineru/bin/python; MH=scripts/phase2/mineru_harness.py
for sp in dev test; do MO=preds/phase2/mineru_$sp; C=cache/mineru_$sp; SH=3; [ $sp = test ] && SH=0
  for A in baseline S-T S-F S-F-anylabel S-Tab LOO-LRO; do step mu_${sp}_$A $MP $MH assemble $sp $MO/cached_inv/$A --arm $A --cache-p $C/P --cache-g $C/G; done
  if [ $sp = dev ]; then REC="baseline:fresh S-T:fresh_v4 S-F:cached_v3 S-F-anylabel:cached_v3 S-Tab:cached LOO-LRO:fresh_v4"
  else REC="baseline:fresh S-T:fresh S-F:cached S-F-anylabel:cached S-Tab:cached_v5 LOO-LRO:fresh_v5"; fi
  : > $LG/mineru_$sp.txt
  for s in $REC; do A=${s%%:*}; echo -n "md record vs cached_inv $A: " >> $LG/mineru_$sp.txt; $E scripts/phase2/compare_md.py $sp $MO/${s##*:}/$A $MO/cached_inv/$A --counts-only >> $LG/mineru_$sp.txt 2>&1; done
  for A in S-T S-F S-F-anylabel S-Tab LOO-LRO; do $E $K $sp $A $MO/cached_inv/$A --base $MO/cached_inv/baseline --show $SH >> $LG/mineru_$sp.txt 2>&1; done
  cat $LG/mineru_$sp.txt
done
nb=$(cat $LG/mineru_dev.txt $LG/mineru_test.txt | grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" | cut -d= -f2 | paste -sd+ - | bc)
nd=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LG/docling_dev.txt | cut -d= -f2 | paste -sd+ - | bc)
echo "MinerU mismatch sum (dev+test, 10 arm checks)=$nb ; Docling dev mismatch sum (6 arms)=$nd"
echo INVDONE
