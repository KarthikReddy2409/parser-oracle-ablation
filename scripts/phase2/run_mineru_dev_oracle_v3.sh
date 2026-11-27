#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# v3: fixes (1) verbatim injected text, (2) T oracle never alters spans inside GT eq/table/figure boxes (and fresh T no longer
# skips OCR), (3) no second \tag on injected latex that already has one. DEVELOPMENT results, not paper results. Sequential.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; H=scripts/phase2/mineru_harness.py; K=scripts/phase2/check_injection.py
O=preds/phase2/mineru_dev; C=cache/mineru_dev; LG=logs/phase2/dev_v3; mkdir -p $LG; Q=preds/phase2/mineru/check_v3
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; }
# --- 32-page equivalence set, current code ---
for A in baseline S-LRO S-T S-F S-F-anylabel S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab; do step q_asm_$A $P $H assemble p2_mineru_dev30 $Q/cached/$A --arm $A --cache-p cache/mineru/P --cache-g cache/mineru/G; done
for A in S-T LOO-LRO; do step q_fresh_$A $P $H run p2_mineru_dev30 $Q/fresh/$A --arm $A; done
envs/eval/bin/python scripts/phase2/compare_md.py p2_mineru_dev30 $Q/fresh/S-T $Q/cached/S-T $Q/fresh/LOO-LRO $Q/cached/LOO-LRO preds/phase2/mineru/cached/baseline $Q/cached/baseline > $LG/q_compare.txt 2>&1
grep identical $LG/q_compare.txt
# --- full dev ---
step fresh_S-T     $P $H run dev $O/fresh_v3/S-T --arm S-T
step fresh_LOO-LRO $P $H run dev $O/fresh_v3/LOO-LRO --arm LOO-LRO
for A in baseline S-LRO S-T S-F S-F-anylabel S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab; do step asm_$A $P $H assemble dev $O/cached_v3/$A --arm $A --cache-p $C/P --cache-g $C/G; done
envs/eval/bin/python scripts/phase2/compare_md.py dev $O/fresh_v3/S-T $O/cached_v3/S-T $O/fresh_v3/LOO-LRO $O/cached_v3/LOO-LRO $O/fresh/baseline $O/cached_v3/baseline $O/fresh/S-LRO $O/cached_v3/S-LRO $O/cached/S-Tab $O/cached_v3/S-Tab > $LG/dev_compare.txt 2>&1
grep identical $LG/dev_compare.txt
echo MODELS_DONE
# --- injection check (must be zero malformed) ---
IC=logs/phase2/injection_check_v3.txt; : > $IC
echo "=== 32-page set ===" >> $IC
for A in S-T S-F S-F-anylabel S-Tab all LOO-T LOO-F LOO-Tab; do $P $K p2_mineru_dev30 $A $Q/cached/$A --cache-p cache/mineru/P --cache-g cache/mineru/G 2>/dev/null >> $IC; done
for A in S-T LOO-LRO; do $P $K p2_mineru_dev30 $A $Q/fresh/$A --cache-p cache/mineru/P --cache-g cache/mineru/G 2>/dev/null >> $IC; done
echo "=== full dev (scored outputs) ===" >> $IC
for s in S-T:fresh_v3 LOO-LRO:fresh_v3 S-F:cached_v3 S-F-anylabel:cached_v3 S-Tab:cached_v3 all:cached_v3 LOO-T:cached_v3 LOO-F:cached_v3 LOO-Tab:cached_v3; do
  A=${s%%:*}; $P $K dev $A $O/${s##*:}/$A --cache-p $C/P --cache-g $C/G 2>/dev/null >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*" $IC
echo CHECKDONE
# --- scoring ---
for spec in S-T:fresh_v3 LOO-LRO:fresh_v3 S-F:cached_v3 S-F-anylabel:cached_v3 all:cached_v3 LOO-T:cached_v3 LOO-F:cached_v3 LOO-Tab:cached_v3; do
  A=${spec%%:*}; K2=${spec##*:}
  D=$(envs/eval/bin/python -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$O/$K2/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  step eval_$A envs/eval/bin/python scripts/eval_run.py --label dev_mineru_${A}_v3 --pred $O/$K2/$A --split dev --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($K2, fixes v3: verbatim GT text, T protects eq/table/figure spans, no double tag); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache cache/cdm_mineru_dev --dropped "$D" --note "DEV development result (not paper); compare vs dev_mineru_baseline (Pass P); supersedes dev_mineru_${A} and _v2"
done
echo ALLDONE
