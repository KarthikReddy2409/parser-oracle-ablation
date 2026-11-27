#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling SECOND config (formula enrichment ON, CodeFormulaV2), DEV ONLY: arms baseline, S-F, all, LOO-F (fresh runs only:
# CodeFormula output is not cached). Runs strictly AFTER the test matrix (never concurrent). DEVELOPMENT RESULTS, NOT PAPER RESULTS.
#  1. equivalence (dev32): run_docling.py --formula (reference runner) vs harness baseline --formula -> must be 32/32 identical
#  2. S-LRO --formula on dev32 only = collateral reference for the LOO-F injection check (formula blocks are predicted in LOO-F)
#  3. dev 251 fresh: baseline, S-F, all, LOO-F (--formula)
#  4. injection checks (S-F ref baseline-F dev; all and LOO-F ref S-LRO-F dev32 -> collateral checked on those 32 pages only); gate = 0 malformed
#  5. Docker scoring (CDM cache cache/cdm_doclingF_dev) + paired bootstrap vs the formula-ON baseline. Scored only if 1 and 4 pass.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; S=p2_mineru_dev30; O=preds/phase2/docling_formula; LG=logs/phase2/docling/F; mkdir -p $LG
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
hrun(){ n=$1; shift; for att in $(seq 1 12); do if [ $att = 1 ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break; done; }
# 1-2. dev32
bash scripts/run_resumable.sh $LG/ref_run_docling.log $O/eq/ref $P scripts/infer/run_docling.py $S $O/eq/ref --formula; echo "[$(date +%T)] ref done"
hrun eq_baseline run $S $O/eq/baseline --arm baseline --formula
hrun eq_S-LRO run $S $O/eq/S-LRO --arm S-LRO --formula
$E scripts/phase2/compare_md.py $S $O/eq/ref $O/eq/baseline --counts-only > $LG/equiv.txt 2>&1; cat $LG/equiv.txt
# 3. dev arms
for A in baseline S-F all LOO-F; do hrun dev_$A run dev $O/dev/$A --arm $A --formula; done
$E scripts/phase2/compare_md.py $S $O/eq/baseline $O/dev/baseline --counts-only > $LG/eq32_vs_dev.txt 2>&1; cat $LG/eq32_vs_dev.txt
# 4. injection checks
IC=$LG/injection_check.txt; : > $IC
$E $K dev S-F $O/dev/S-F --ref $O/dev/baseline >> $IC 2>&1
for A in all LOO-F; do $E $K dev $A $O/dev/$A --ref $O/eq/S-LRO >> $IC 2>&1; done
grep "MALFORMED_TOTAL" $IC | cut -c1-300
echo MODELS_CHECKS_DONE
nbad=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
if ! grep -q "identical 32/32" $LG/equiv.txt; then echo "EQUIVALENCE NOT 32/32: not scoring"; echo STOPPED_EQUIV; exit 1; fi
if [ "$nchk" != 3 ] || [ "$nbad" != 0 ]; then echo "injection gate failed (arms=$nchk sum=$nbad): not scoring"; echo STOPPED_GATE; exit 2; fi
for A in baseline S-F all LOO-F; do
  DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$O/dev/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))")
  LL=$($E -c "import json;print(sum(p.get('oracle',{}).get('lost_to_layout_label',0) for p in json.load(open('$O/dev/$A/_stats.json'))['pages'].values()))")
  step eval_$A $E scripts/eval_run.py --label dev_doclingF_$A --pred $O/dev/$A --split dev --tool docling --version 2.149.0 \
    --settings "Phase2 Docling SECOND config (formula enrichment ON, CodeFormulaV2) arm $A (fresh); standard pipeline, D1+D2 postprocess deviations, verbatim fixes; images, CPU" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache cache/cdm_doclingF_dev --dropped "$DR" --lost-layout "T=$LL" \
    --note "DEV development result (not paper); formula-ON config; compare vs dev_doclingF_baseline"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
done
step bootstrap $E scripts/bootstrap_gains.py --split dev --baseline dev_doclingF_baseline --arms S-F=dev_doclingF_S-F all=dev_doclingF_all LOO-F=dev_doclingF_LOO-F --out results/bootstrap_dev_doclingF.csv
cat $LG/bootstrap.log
echo FDONE
