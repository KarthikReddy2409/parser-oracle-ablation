#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# v4: v3 + rule (b) ownership = smallest containing GT box (nested GT text inside figures owns its span). T arms only. DEV ONLY.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; H=scripts/phase2/mineru_harness.py; K=scripts/phase2/check_injection.py
O=preds/phase2/mineru_dev; C=cache/mineru_dev; LG=logs/phase2/dev_v4; mkdir -p $LG; Q=preds/phase2/mineru/check_v4
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; }
for A in S-T all LOO-LRO LOO-F LOO-Tab; do step q_asm_$A $P $H assemble p2_mineru_dev30 $Q/cached/$A --arm $A --cache-p cache/mineru/P --cache-g cache/mineru/G; done
step fresh_S-T     $P $H run dev $O/fresh_v4/S-T --arm S-T
step fresh_LOO-LRO $P $H run dev $O/fresh_v4/LOO-LRO --arm LOO-LRO
for A in S-T all LOO-LRO LOO-F LOO-Tab; do step asm_$A $P $H assemble dev $O/cached_v4/$A --arm $A --cache-p $C/P --cache-g $C/G; done
envs/eval/bin/python scripts/phase2/compare_md.py dev $O/fresh_v4/S-T $O/cached_v4/S-T $O/fresh_v4/LOO-LRO $O/cached_v4/LOO-LRO > $LG/dev_compare.txt 2>&1; grep identical $LG/dev_compare.txt
echo MODELS_DONE
IC=logs/phase2/injection_check_v4.txt; : > $IC
for A in S-T all LOO-LRO LOO-F LOO-Tab; do $P $K p2_mineru_dev30 $A $Q/cached/$A --cache-p cache/mineru/P --cache-g cache/mineru/G 2>/dev/null >> $IC; done
for s in S-T:fresh_v4 LOO-LRO:fresh_v4 all:cached_v4 LOO-F:cached_v4 LOO-Tab:cached_v4 S-F:cached_v3 S-F-anylabel:cached_v3 S-Tab:cached_v3 LOO-T:cached_v3; do
  A=${s%%:*}; $P $K dev $A $O/${s##*:}/$A --cache-p $C/P --cache-g $C/G 2>/dev/null >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*" $IC
echo CHECKDONE
for spec in S-T:fresh_v4 LOO-LRO:fresh_v4 all:cached_v4 LOO-F:cached_v4 LOO-Tab:cached_v4; do
  A=${spec%%:*}; K2=${spec##*:}
  D=$(envs/eval/bin/python -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$O/$K2/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  step eval_$A envs/eval/bin/python scripts/eval_run.py --label dev_mineru_${A}_v4 --pred $O/$K2/$A --split dev --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($K2, fixes v4: verbatim GT text, T protects spans owned by eq/table/figure (smallest GT box), no double tag); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache cache/cdm_mineru_dev --dropped "$D" --note "DEV development result (not paper); compare vs dev_mineru_baseline (Pass P); supersedes earlier dev_mineru_${A} rows"
done
echo ALLDONE
