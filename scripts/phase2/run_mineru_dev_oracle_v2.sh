#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Re-run of F-containing MinerU dev arms after the GT-latex double-$$ fix. DEVELOPMENT results, not paper results.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; H=scripts/phase2/mineru_harness.py
O=preds/phase2/mineru_dev; C=cache/mineru_dev; LG=logs/phase2/dev_v2; mkdir -p $LG
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; }
# equivalence re-check of the fixed F path, 32-page split: fresh vs cached S-F
step eq_fresh_S-F $P $H run p2_mineru_dev30 preds/phase2/mineru/fresh_v2/S-F --arm S-F
step eq_asm_S-F   $P $H assemble p2_mineru_dev30 preds/phase2/mineru/cached_v2/S-F --arm S-F --cache-p cache/mineru/P --cache-g cache/mineru/G
envs/eval/bin/python scripts/phase2/compare_md.py p2_mineru_dev30 preds/phase2/mineru/fresh_v2/S-F preds/phase2/mineru/cached_v2/S-F > $LG/eq_compare.txt 2>&1
head -1 $LG/eq_compare.txt
for A in S-F S-F-anylabel all LOO-T LOO-Tab; do step asm_$A $P $H assemble dev $O/cached_v2/$A --arm $A --cache-p $C/P --cache-g $C/G; done
step fresh_LOO-LRO $P $H run dev $O/fresh_v2/LOO-LRO --arm LOO-LRO
echo MODELS_DONE
for spec in S-F:cached_v2 S-F-anylabel:cached_v2 all:cached_v2 LOO-T:cached_v2 LOO-Tab:cached_v2 LOO-LRO:fresh_v2; do
  A=${spec%%:*}; K=${spec##*:}
  D=$(envs/eval/bin/python -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$O/$K/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  step eval_$A envs/eval/bin/python scripts/eval_run.py --label dev_mineru_${A}_v2 --pred $O/$K/$A --split dev --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($K, GT-latex delimiter fix); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache cache/cdm_mineru_dev --dropped "$D" --note "DEV development result (not paper); compare vs dev_mineru_baseline (Pass P); supersedes buggy dev_mineru_$A"
done
echo ALLDONE
