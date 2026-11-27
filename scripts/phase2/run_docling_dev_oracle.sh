#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling DEV oracle matrix. DEFAULT config (formula enrichment off). DEVELOPMENT RESULTS, NOT PAPER RESULTS.
# Inputs = outputs of record from driver D (preds/phase2/docling/dev/cached3/<arm>; caches cache/docling/dev/{P,G2}); fresh==cached verified on
# dev32 for all 13 arms, injection checks MALFORMED_TOTAL=0 (steps C/D). Scored with the official evaluator in Docker + CDM cache; baseline = Pass P.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; E=envs/eval/bin/python; O=preds/phase2/docling/dev/cached3; LG=logs/phase2/docling/E; mkdir -p $LG
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
ARMS="baseline S-LRO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab S-L S-RO Tab-serializer"
for A in $ARMS; do
  D=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$O/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))")
  LL=$($E -c "
import json;print(sum(p.get('oracle',{}).get('lost_to_layout_label',0) for p in json.load(open('$O/$A/_stats.json'))['pages'].values()))")
  case $A in baseline) KIND="Pass P baseline";; S-L|S-RO) KIND="SECONDARY arm";; Tab-serializer) KIND="DIAGNOSTIC arm";; *) KIND="MAIN arm";; esac
  step eval_$A $E scripts/eval_run.py --label dev_docling_$A --pred $O/$A --split dev --tool docling --version 2.149.0 \
    --settings "Phase2 Docling oracle $KIND $A; default config (formula enrichment off), standard pipeline, D1+D2 postprocess deviations, verbatim fixes; images, CPU" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache cache/cdm_docling_dev --dropped "$D" --lost-layout "T=$LL" \
    --note "DEV development result (not paper); compare vs dev_docling_baseline (Pass P)"
  grep -a "samples/timeouts" $LG/eval_$A.log | tail -2
done
AR=""; for A in $ARMS; do [ $A = baseline ] || AR="$AR $A=dev_docling_$A"; done
step bootstrap $E scripts/bootstrap_gains.py --split dev --baseline dev_docling_baseline --arms $AR --out results/bootstrap_dev_docling.csv
cat $LG/bootstrap.log
echo EDONE
