#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# MinerU oracle matrix on the TEST split (1400 pages). FINAL (paper) numbers for MinerU. Code = dev-verified v4 harness (+ chunk fallback /
# resume, verified identical on dev). Sequential; no other heavy jobs. TEST GUARDRAIL: this script and its checks print AGGREGATES ONLY
# (no page names, no page content); per-page logs exist on disk for audit but are not inspected for design decisions.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; E=envs/eval/bin/python; H=scripts/phase2/mineru_harness.py; K=scripts/phase2/check_injection.py
L=test; O=preds/phase2/mineru_test; C=cache/mineru_test; LG=logs/phase2/test; CC=cache/cdm_mineru_test; mkdir -p $LG
CAP=28   # crash cap: 2% of 1400 pages
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
fails(){ $E -c "import json,os;f='$1/_stats.json'
if not os.path.exists(f): print(9999, -1, -1)
else: s=json.load(open(f)); print(sum(v.get('md')!='ok' for v in s['pages'].values()) + (1400-len([1 for v in s['pages'].values() if 'md' in v])), len(s.get('chunk_errors',[])), s.get('resumed',0))"; }
# harness run with up to 2 resumes (each attempt logged), then crash-cap check
hrun(){ n=$1; out=$2; shift 2
  for att in 1 2 3; do
    if [ $att = 1 ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break
  done
  read nf ce rs <<< "$(fails $out)"; echo "[$(date +%T)] $n: non-ok pages=$nf chunk_errors=$ce resumed=$rs"
  if [ "$nf" -gt $CAP ]; then touch $out/_STOPPED_CRASH_CAP; echo "CRASH CAP EXCEEDED ($nf > $CAP) in $n: STOP"; echo STOPPED; exit 1; fi; }
CP="--cache-p $C/P --cache-g $C/G"
hrun pass_P       $O/fresh/baseline run $L $O/fresh/baseline --arm baseline --cache $C/P
hrun pass_G       $O/fresh/S-LRO    run $L $O/fresh/S-LRO    --arm S-LRO    --cache $C/G
hrun fresh_S-T     $O/fresh/S-T     run $L $O/fresh/S-T      --arm S-T     $CP
hrun fresh_LOO-LRO $O/fresh/LOO-LRO run $L $O/fresh/LOO-LRO  --arm LOO-LRO $CP
for A in S-F S-F-anylabel S-Tab all LOO-T LOO-F LOO-Tab S-T LOO-LRO; do hrun asm_$A $O/cached/$A assemble $L $O/cached/$A --arm $A $CP; done
$E scripts/phase2/compare_md.py $L $O/fresh/S-T $O/cached/S-T $O/fresh/LOO-LRO $O/cached/LOO-LRO --counts-only > $LG/compare.txt 2>&1; cat $LG/compare.txt
echo MODELS_DONE
# injection check (aggregate counts only: --show 0, stderr discarded); GATE: any MALFORMED_TOTAL>0 -> stop before scoring
IC=$LG/injection_check.txt; : > $IC
for s in S-T:fresh LOO-LRO:fresh S-F:cached S-F-anylabel:cached S-Tab:cached all:cached LOO-T:cached LOO-F:cached LOO-Tab:cached; do
  A=${s%%:*}; $P $K $L $A $O/${s##*:}/$A $CP --show 0 2>/dev/null >> $IC || echo "[$A] CHECK_ERROR rc=$?" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
nbad=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
echo "injection check: arms=$nchk malformed_sum=$nbad"
if [ "$nchk" != 9 ] || [ "$nbad" != 0 ] || grep -q CHECK_ERROR $IC; then echo "INJECTION GATE FAILED: not scoring"; echo STOPPED; exit 1; fi
echo CHECKDONE
for spec in baseline:fresh S-LRO:fresh S-T:fresh LOO-LRO:fresh S-F:cached S-F-anylabel:cached S-Tab:cached all:cached LOO-T:cached LOO-F:cached LOO-Tab:cached; do
  A=${spec%%:*}; K2=${spec##*:}
  D=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$O/$K2/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  LL=$(grep "^\[$A\] " $IC | grep -o "T_absent_in_pred_discarded_block=[0-9]*" | cut -d= -f2); grep -q "^\[$A\] .*T_injected=" $IC && LL="T=${LL:-0}"
  step eval_$A $E scripts/eval_run.py --label test_mineru_$A --pred $O/$K2/$A --split test --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($K2; harness v4: verbatim GT text, T protects spans owned by eq/table/figure (smallest GT box), no double tag); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache $CC --dropped "$D" --lost-layout "$LL" --note "TEST final result (MinerU); gains vs test_mineru_baseline (Pass P)"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
done
echo ALLDONE
