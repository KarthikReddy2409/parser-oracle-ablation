#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# MinerU oracle arms on the full DEV split (251). DEVELOPMENT results, not paper results. Sequential; no other heavy jobs.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; H=scripts/phase2/mineru_harness.py; L=dev
O=preds/phase2/mineru_dev; C=cache/mineru_dev; LG=logs/phase2/dev; mkdir -p $LG
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; }
step fresh_baseline $P $H run $L $O/fresh/baseline --arm baseline --cache $C/P
step fresh_S-LRO    $P $H run $L $O/fresh/S-LRO --arm S-LRO --cache $C/G
step fresh_S-T      $P $H run $L $O/fresh/S-T --arm S-T
step fresh_LOO-LRO  $P $H run $L $O/fresh/LOO-LRO --arm LOO-LRO
step fresh_S-LRO_doctitle $P $H run $L $O/fresh/S-LRO_doctitle --arm S-LRO --title-label doc_title
for A in S-F S-F-anylabel S-Tab all LOO-T LOO-F LOO-Tab; do step asm_$A $P $H assemble $L $O/cached/$A --arm $A --cache-p $C/P --cache-g $C/G; done
echo MODELS_DONE
CC=cache/cdm_mineru_dev
for spec in baseline:fresh S-LRO:fresh S-T:fresh LOO-LRO:fresh S-LRO_doctitle:fresh S-F:cached S-F-anylabel:cached S-Tab:cached all:cached LOO-T:cached LOO-F:cached LOO-Tab:cached; do
  A=${spec%%:*}; K=${spec##*:}
  D=$(envs/eval/bin/python -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$O/$K/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  step eval_$A envs/eval/bin/python scripts/eval_run.py --label dev_mineru_$A --pred $O/$K/$A --split dev --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($K); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache $CC --dropped "$D" --note "DEV development result (not paper); compare vs dev_mineru_baseline (Pass P)"
done
echo ALLDONE
