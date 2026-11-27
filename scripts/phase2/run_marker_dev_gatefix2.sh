#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Marker checker/harness change, DEV verification: harness records F_replaced_pred_md (output-neutral); checker unit-level F attribution and
# doubled-$$ scoped to injected content. Re-assembly only (no model runs): eq32 + dev cached arms -> *_v3; md must be byte-identical to the v2
# records; then injection (27), layout invariant (27), nested duplicates; fresh_v2 eq32 still checked (get_text provenance fallback).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/marker/bin/python; E=envs/eval/bin/python; H=scripts/phase2/marker_harness.py
K=scripts/phase2/check_injection_marker.py; INV=scripts/phase2/check_layout_invariant.py; DUP=scripts/phase2/dup_nested_docling.py; CMP=scripts/phase2/compare_md.py
S=p2_mineru_dev30; O=preds/phase2/marker; C=cache/marker; LG=logs/phase2/marker/dev_gatefix2; mkdir -p $LG
ARMS="baseline S-LRO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer"; PARMS="S-T S-F S-Tab LOO-LRO Tab-serializer"; GARMS="all LOO-T LOO-F LOO-Tab"
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
for A in $ARMS; do step eq_asm_$A $P $H assemble $S $O/eq/cached_v3/$A --arm $A --cache-p $C/eq32/P --cache-g $C/eq32/G; done
for A in $ARMS; do step dev_asm_$A $P $H assemble dev $O/dev/cached_v3/$A --arm $A --cache-p $C/dev/P --cache-g $C/dev/G; done
EQ=$LG/equiv.txt; : > $EQ
for A in $ARMS; do echo -n "eq32 cached_v3 vs cached_v2 $A: " >> $EQ; $E $CMP $S $O/eq/cached_v2/$A $O/eq/cached_v3/$A --counts-only >> $EQ 2>&1
                   echo -n "eq32 fresh_v2 vs cached_v3 $A: " >> $EQ; $E $CMP $S $O/eq/fresh_v2/$A $O/eq/cached_v3/$A --counts-only >> $EQ 2>&1
                   echo -n "dev cached_v3 vs cached_v2 $A: " >> $EQ; $E $CMP dev $O/dev/cached_v2/$A $O/dev/cached_v3/$A --counts-only >> $EQ 2>&1; done
cat $EQ
IC=$LG/injection_check.txt; LI=$LG/layout_invariant.txt; : > $IC; : > $LI
for sp in "eq/fresh_v2:$S" "eq/cached_v3:$S" "dev/cached_v3:dev"; do D=${sp%%:*}; L=${sp##*:}
  for A in $PARMS; do $E $K $L $A $O/$D/$A --ref $O/$D/baseline >> $IC 2>&1 || echo "[$A] CHECK_ERROR $D" >> $IC
                      $E $INV $L $A $O/$D/$A --base $O/$D/baseline >> $LI 2>&1 || echo "[$A] CHECK_ERROR $D" >> $LI; done
  for A in $GARMS; do $E $K $L $A $O/$D/$A --ref $O/$D/S-LRO >> $IC 2>&1 || echo "[$A] CHECK_ERROR $D" >> $IC
                      $E $INV $L $A $O/$D/$A --base $O/$D/S-LRO >> $LI 2>&1 || echo "[$A] CHECK_ERROR $D" >> $LI; done; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC; grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  LAYOUT_MISMATCH_TOTAL=[0-9]*\|CHECK_ERROR.*" $LI
DU=$LG/nested_dup.txt; : > $DU; for A in all LOO-F LOO-Tab; do $E $DUP dev $O/dev/cached_v3/$A >> $DU 2>&1; done; cat $DU
ni=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nl=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc)
ne=$(grep -c "identical 32/32\|identical 251/251" $EQ)
echo "GATES: identical=$ne/33 injection_sum=$ni (checks $(grep -c MALFORMED_TOTAL= $IC)/27) layout_sum=$nl (checks $(grep -c LAYOUT_MISMATCH_TOTAL= $LI)/27) check_errors=$(grep -c CHECK_ERROR $IC $LI | paste -sd+ - | bc)"
echo ALLDONE
