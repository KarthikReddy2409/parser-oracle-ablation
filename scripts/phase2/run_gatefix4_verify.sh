#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Checker change verification (Marker dedent allowance): OLD (check_injection_marker.py.bak_before_gatefix4 = previous version) vs NEW checker on every Marker arm set
# of record; summary lines only (aggregate counters). Test: --show 0.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; NEW=scripts/phase2/check_injection_marker.py; OLD=scripts/phase2/check_injection_marker.py.bak_before_gatefix4
OUT=logs/phase2/transplant/gatefix4; : > $OUT/old.txt; : > $OUT/new.txt
O=preds/phase2/marker; PARMS="S-T S-F S-Tab LOO-LRO Tab-serializer"; GARMS="all LOO-T LOO-F LOO-Tab"
run(){ src=$1; shift; for V in old new; do K=$NEW; [ $V = old ] && K=$OLD
  if [ -n "$src" ]; then ORACLE_SOURCE_JSON=$PWD/$src $E $K "$@" --show 0 | head -1 >> $OUT/$V.txt 2>&1; else $E $K "$@" --show 0 | head -1 >> $OUT/$V.txt 2>&1; fi; done; }
for sp in "eq/fresh_v2:p2_mineru_dev30" "eq/cached_v3:p2_mineru_dev30" "dev/cached_v3:dev"; do D=${sp%%:*}; L=${sp##*:}
  for A in $PARMS; do run "" $L $A $O/$D/$A --ref $O/$D/baseline; done
  for A in $GARMS; do run "" $L $A $O/$D/$A --ref $O/$D/S-LRO; done; done
T=preds/phase2/marker_test/cached_v3
for A in $PARMS; do run "" test $A $T/$A --ref $T/baseline; done
for A in $GARMS; do run "" test $A $T/$A --ref $T/S-LRO; done
for L in dev test; do X=preds/phase2/transplant/marker/$L
  for A in S-Tab S-F; do run data/transplant/mineru_P_$L.json $L $A $X/$A --ref $X/baseline; done
  run data/transplant/mineru_P_$L.json $L LOO-T $X/LOO-T --ref $X/S-LRO; done
echo "checks: old $(wc -l < $OUT/old.txt) new $(wc -l < $OUT/new.txt)"
paste -d'\n' $OUT/old.txt $OUT/new.txt | paste - - | awk -F'\t' '{print ($1==$2 ? "IDENTICAL " : "CHANGED   ") $2}' | cut -c1-140 > $OUT/compare.txt
grep -c IDENTICAL $OUT/compare.txt; grep CHANGED $OUT/compare.txt || true; echo VERIFY_DONE
