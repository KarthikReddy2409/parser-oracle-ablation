#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# CONTINUATION of the paused run_docling_dev_formula.sh (paused by SIGSTOP during step 1). Same steps and outputs, plus the
# rules added since it was written: LAYOUT INVARIANT gate before scoring and option-B settings text.
# Resume protocol (exact): SIGTERM to the old driver shells only, SIGCONT to the group; the in-flight ref step (run_resumable.sh + run_docling.py,
# one page per convert, no batching) finishes untouched; this script waits for it, then runs the remaining steps.
# Invariant references: formula enrichment acts on document items after layout, so the formula-ON post-cleanup clusters must equal the formula-OFF
# ones: gate = F-baseline vs OFF baseline (dev cached6), S-F vs F-baseline, all/LOO-F vs OFF S-LRO (dev cached6). DEV ONLY.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; INV=scripts/phase2/check_layout_invariant.py; S=p2_mineru_dev30; O=preds/phase2/docling_formula; LG=logs/phase2/docling/F; OFF=preds/phase2/docling/dev/cached6
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
hrun(){ n=$1; out=$2; shift 2; for att in $(seq 1 12); do if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break; done; }
while pgrep -f "run_resumable.sh $LG/ref_run_docling.log" > /dev/null; do sleep 20; done
n=$(ls $O/eq/ref/*.md 2>/dev/null | wc -l | tr -d ' '); echo "[$(date +%T)] ref done ($n/32 md)"; tail -2 $LG/ref_run_docling.log.attempts
hrun eq_baseline $O/eq/baseline run $S $O/eq/baseline --arm baseline --formula
hrun eq_S-LRO $O/eq/S-LRO run $S $O/eq/S-LRO --arm S-LRO --formula
$E scripts/phase2/compare_md.py $S $O/eq/ref $O/eq/baseline --counts-only > $LG/equiv.txt 2>&1; cat $LG/equiv.txt
for A in baseline S-F all LOO-F; do hrun dev_$A $O/dev/$A run dev $O/dev/$A --arm $A --formula; done
$E scripts/phase2/compare_md.py $S $O/eq/baseline $O/dev/baseline --counts-only > $LG/eq32_vs_dev.txt 2>&1; cat $LG/eq32_vs_dev.txt
IC=$LG/injection_check.txt; : > $IC
$E $K dev S-F $O/dev/S-F --ref $O/dev/baseline >> $IC 2>&1
for A in all LOO-F; do $E $K dev $A $O/dev/$A --ref $O/eq/S-LRO >> $IC 2>&1; done
grep "MALFORMED_TOTAL" $IC | cut -c1-300
LI=$LG/layout_invariant.txt; : > $LI
$E $INV dev baseline-F $O/dev/baseline --base $OFF/baseline >> $LI 2>&1
$E $INV dev S-F $O/dev/S-F --base $O/dev/baseline >> $LI 2>&1
for A in all LOO-F; do $E $INV dev $A $O/dev/$A --base $OFF/S-LRO >> $LI 2>&1; done
cat $LI
echo MODELS_CHECKS_DONE
nbad=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
lbad=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); lchk=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
if ! grep -q "identical 32/32" $LG/equiv.txt; then echo "EQUIVALENCE NOT 32/32: not scoring"; echo STOPPED_EQUIV; exit 1; fi
if [ "$nchk" != 3 ] || [ "$nbad" != 0 ]; then echo "injection gate failed (arms=$nchk sum=$nbad): not scoring"; echo STOPPED_GATE; exit 2; fi
if [ "$lchk" != 4 ] || [ "$lbad" != 0 ]; then echo "LAYOUT INVARIANT gate failed (arms=$lchk sum=$lbad): not scoring"; echo STOPPED_LAYOUT_GATE; exit 4; fi
for A in baseline S-F all LOO-F; do
  DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$O/dev/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))")
  LL=$($E -c "
import json;ps=json.load(open('$O/dev/$A/_stats.json'))['pages'].values();g=lambda k:sum(p.get('oracle',{}).get(k,0) for p in ps)
print(f\"T={g('lost_to_layout_label')};cleanup={g('lost_to_layout_cleanup')}(empty_filter={g('lost_to_layout_cleanup_empty_filter')};other={g('lost_to_layout_cleanup_other')})\")")
  step eval_$A $E scripts/eval_run.py --label dev_doclingF_$A --pred $O/dev/$A --split dev --tool docling --version 2.149.0 \
    --settings "Phase2 Docling SECOND config (formula enrichment ON, CodeFormulaV2) arm $A (fresh); standard pipeline, option B (D1 dropped) + D2, verbatim fixes; images, CPU" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache cache/cdm_doclingF_dev --dropped "$DR" --lost-layout "$LL" \
    --note "DEV development result (not paper); formula-ON config; compare vs dev_doclingF_baseline"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
done
step bootstrap $E scripts/bootstrap_gains.py --split dev --baseline dev_doclingF_baseline --arms S-F=dev_doclingF_S-F all=dev_doclingF_all LOO-F=dev_doclingF_LOO-F --out results/bootstrap_dev_doclingF.csv
cat $LG/bootstrap.log
echo FDONE
