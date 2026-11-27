#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# v5 re-run of the TEST MinerU matrix after a gate failure:
#  (1) harness v5: GT tables whose html is not HTML = annotation defect -> not injected, predicted table kept, counted (Tab_dropped_annotation_defect).
#      Affects only arms with a Tab stage: S-Tab, all, LOO-T, LOO-F (re-assembled from the unchanged caches) and LOO-LRO (scored fresh -> re-run fresh).
#      Dev: 0 defective GT tables; v5 re-assembly 251/251 identical to the dev outputs of record.
#  (2) check v5: the 10 test T_MISSING items are MinerU layout-label losses (aside_text discarded; formula_number merged as \tag; span inside a
#      predicted header_image block) -> lost_to_layout_label = T_absent_in_pred_discarded_block + T_lost_merged_into_formula_tag
#      + T_absent_span_in_pred_discarded_block.
# Unchanged arms reuse their v4 test outputs (baseline, S-LRO, S-T fresh; S-F, S-F-anylabel, LOO-Tab cached). TEST GUARDRAIL: aggregates only.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; E=envs/eval/bin/python; H=scripts/phase2/mineru_harness.py; K=scripts/phase2/check_injection.py
L=test; O=preds/phase2/mineru_test; C=cache/mineru_test; LG=logs/phase2/test_v5; CC=cache/cdm_mineru_test; mkdir -p $LG
CAP=28
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
fails(){ $E -c "import json,os;f='$1/_stats.json'
if not os.path.exists(f): print(9999, -1, -1)
else: s=json.load(open(f)); print(sum(v.get('md')!='ok' for v in s['pages'].values()) + (1400-len([1 for v in s['pages'].values() if 'md' in v])), len(s.get('chunk_errors',[])), s.get('resumed',0))"; }
hrun(){ n=$1; out=$2; shift 2
  for att in 1 2 3; do
    if [ $att = 1 ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break
  done
  read nf ce rs <<< "$(fails $out)"; echo "[$(date +%T)] $n: non-ok pages=$nf chunk_errors=$ce resumed=$rs"
  if [ "$nf" -gt $CAP ]; then touch $out/_STOPPED_CRASH_CAP; echo "CRASH CAP EXCEEDED ($nf > $CAP) in $n: STOP"; echo STOPPED; exit 1; fi; }
CP="--cache-p $C/P --cache-g $C/G"
for A in S-Tab all LOO-T LOO-F LOO-LRO; do hrun asm_$A $O/cached_v5/$A assemble $L $O/cached_v5/$A --arm $A $CP; done
hrun fresh_LOO-LRO $O/fresh_v5/LOO-LRO run $L $O/fresh_v5/LOO-LRO --arm LOO-LRO $CP
$E scripts/phase2/compare_md.py $L $O/fresh/S-T $O/cached/S-T $O/fresh_v5/LOO-LRO $O/cached_v5/LOO-LRO --counts-only > $LG/compare.txt 2>&1
$E scripts/phase2/compare_md.py $L $O/fresh/LOO-LRO $O/fresh_v5/LOO-LRO $O/cached/S-Tab $O/cached_v5/S-Tab $O/cached/all $O/cached_v5/all $O/cached/LOO-T $O/cached_v5/LOO-T $O/cached/LOO-F $O/cached_v5/LOO-F --counts-only > $LG/compare_v4_vs_v5.txt 2>&1
cat $LG/compare.txt $LG/compare_v4_vs_v5.txt
echo MODELS_DONE
# arm:dir pairs of record (v5)
SPECS="baseline:fresh S-LRO:fresh S-T:fresh LOO-LRO:fresh_v5 S-F:cached S-F-anylabel:cached S-Tab:cached_v5 all:cached_v5 LOO-T:cached_v5 LOO-F:cached_v5 LOO-Tab:cached"
IC=$LG/injection_check.txt; : > $IC
for s in $SPECS; do A=${s%%:*}; case $A in baseline|S-LRO) continue;; esac
  $P $K $L $A $O/${s##*:}/$A $CP --show 0 2>/dev/null >> $IC || echo "[$A] CHECK_ERROR rc=$?" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
nbad=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
echo "injection check: arms=$nchk malformed_sum=$nbad"
if [ "$nchk" != 9 ] || [ "$nbad" != 0 ] || grep -q CHECK_ERROR $IC; then echo "INJECTION GATE FAILED: not scoring"; echo STOPPED; exit 1; fi
echo CHECKDONE
for spec in $SPECS; do
  A=${spec%%:*}; K2=${spec##*:}
  D=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$O/$K2/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  LL=""; if grep -q "^\[$A\] .*T_injected=" $IC; then
    LL=$(grep "^\[$A\] " $IC | $E -c "import sys,re;l=sys.stdin.read();g=lambda k:int((re.search(k+r'=(\d+)',l) or [0,0])[1]);a,b,c=g('T_absent_in_pred_discarded_block'),g('T_lost_merged_into_formula_tag'),g('T_absent_span_in_pred_discarded_block');print(f'T={a+b+c} (discarded_block={a};formula_tag={b};span_in_discarded={c})')"); fi
  step eval_$A $E scripts/eval_run.py --label test_mineru_$A --pred $O/$K2/$A --split test --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($K2; harness v5: v4 + GT tables with non-HTML html = annotation defect, not injected, predicted table kept); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache $CC --dropped "$D" --lost-layout "$LL" --note "TEST final result (MinerU); gains vs test_mineru_baseline (Pass P); v5 gate"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
done
echo ALLDONE
