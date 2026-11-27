#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# MinerU TEST v6 = v5 + LAYOUT FREEZE (verified on DEV first: logs/phase2/mineru_fz/dev/). TEST GUARDRAIL: aggregates only.
#  1. reference assemblies (no oracle, decisions recorded): baseline <- cache P, S-LRO <- cache G (cached_v6); md must equal the records (fresh)
#  2. RETROACTIVE extended invariant on the UNFROZEN GT-layout arms of record (assembled, cached_unfz) vs S-LRO: info (what v5.1 contained)
#  3. FRESH S-T and LOO-LRO with --freeze-from cached_v6/baseline (fresh_v6); all other oracle arms assembled frozen (cached_v6) + cached S-T/LOO-LRO
#  4. GATES: layout invariant (P arms vs baseline, G arms vs S-LRO: 9 arms), injection check (9 arms), crash cap. Non-zero -> STOP (exit 4)
#  5. score arms whose md differs from the record (test_mineru_<arm>_v6); unchanged arms keep their v5.1 labels; bootstrap -> results/bootstrap_test_mineru_v6.csv
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; E=envs/eval/bin/python; H=scripts/phase2/mineru_harness.py
K=scripts/phase2/check_injection.py; INV=scripts/phase2/check_layout_invariant.py; L=test; O=preds/phase2/mineru_test; C=cache/mineru_test
LG=logs/phase2/test_v6; CC=cache/cdm_mineru_test; mkdir -p $LG; CAP=28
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
REC="baseline:fresh S-LRO:fresh S-T:fresh LOO-LRO:fresh_v5 S-F:cached S-F-anylabel:cached S-Tab:cached_v5 all:cached_v5 LOO-T:cached_v5 LOO-F:cached_v5 LOO-Tab:cached"
rec(){ for s in $REC; do [ "${s%%:*}" = "$1" ] && echo ${s##*:}; done; }
GARMS="all LOO-T LOO-F LOO-Tab"
# 1
for A in baseline S-LRO; do hrun ref_$A $O/cached_v6/$A assemble $L $O/cached_v6/$A --arm $A $CP; done
: > $LG/md_vs_record.txt
for A in baseline S-LRO; do echo -n "$A: " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py $L $O/$(rec $A)/$A $O/cached_v6/$A --counts-only >> $LG/md_vs_record.txt; done
# 2
for A in $GARMS; do hrun unfz_$A $O/cached_unfz/$A assemble $L $O/cached_unfz/$A --arm $A $CP; done
: > $LG/inv_unfrozen_G.txt; for A in $GARMS; do $E $INV $L $A $O/cached_unfz/$A --base $O/cached_v6/S-LRO --show 0 >> $LG/inv_unfrozen_G.txt 2>&1; done
# 3
for A in S-T LOO-LRO; do hrun fresh_$A $O/fresh_v6/$A run $L $O/fresh_v6/$A --arm $A $CP --freeze-from $O/cached_v6/baseline; done
for A in S-T LOO-LRO S-F S-F-anylabel S-Tab; do hrun fz_$A $O/cached_v6/$A assemble $L $O/cached_v6/$A --arm $A $CP --freeze-from $O/cached_v6/baseline; done
for A in $GARMS; do hrun fz_$A $O/cached_v6/$A assemble $L $O/cached_v6/$A --arm $A $CP --freeze-from $O/cached_v6/S-LRO; done
NEW="S-T:fresh_v6 LOO-LRO:fresh_v6 S-F:cached_v6 S-F-anylabel:cached_v6 S-Tab:cached_v6 all:cached_v6 LOO-T:cached_v6 LOO-F:cached_v6 LOO-Tab:cached_v6"
dir_of(){ for s in $NEW; do [ "${s%%:*}" = "$1" ] && echo $O/${s##*:}/$1; done; }
for A in S-T LOO-LRO; do echo -n "fresh-vs-cached $A: " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py $L $O/fresh_v6/$A $O/cached_v6/$A --counts-only >> $LG/md_vs_record.txt; done
for s in $NEW; do A=${s%%:*}; echo -n "$A: " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py $L $O/$(rec $A)/$A $(dir_of $A) --counts-only >> $LG/md_vs_record.txt; done
cat $LG/md_vs_record.txt
for s in $NEW; do A=${s%%:*}; $E -c "
import json,collections;t=collections.Counter();s=json.load(open('$(dir_of $A)/_stats.json'))
[t.update(p.get('freeze',{})) for p in s['pages'].values()]; n=sum(1 for p in s['pages'].values() if p.get('freeze'))
print('$A', 'pages_with_override_or_missing=%d'%n, dict(sorted(t.items())))"; done | tee $LG/freeze_counters.txt
echo MODELS_DONE
# 4 gates
: > $LG/inv_frozen.txt
for A in S-T LOO-LRO S-F S-F-anylabel S-Tab; do $E $INV $L $A $(dir_of $A) --base $O/cached_v6/baseline --show 0 >> $LG/inv_frozen.txt 2>&1 || echo "[$A] CHECK_ERROR" >> $LG/inv_frozen.txt; done
for A in $GARMS; do $E $INV $L $A $(dir_of $A) --base $O/cached_v6/S-LRO --show 0 >> $LG/inv_frozen.txt 2>&1 || echo "[$A] CHECK_ERROR" >> $LG/inv_frozen.txt; done
cat $LG/inv_unfrozen_G.txt; echo "--- frozen ---"; cat $LG/inv_frozen.txt
IC=$LG/injection_check.txt; : > $IC
for s in $NEW; do A=${s%%:*}; $P $K $L $A $(dir_of $A) $CP --show 0 2>/dev/null >> $IC || echo "[$A] CHECK_ERROR rc=$?" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
ninv=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LG/inv_frozen.txt | cut -d= -f2 | paste -sd+ - | bc); ninvn=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LG/inv_frozen.txt)
ninj=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
nref=$(grep -c "^baseline: .*differ 0, missing 0\|^S-LRO: .*differ 0, missing 0" $LG/md_vs_record.txt)
echo "GATES: refs_identical=$nref/2 layout_mismatch_sum=$ninv (arms $ninvn/9) injection_malformed_sum=$ninj (arms $nchk/9)"
if [ "$nref" != 2 ] || [ "$ninv" != 0 ] || [ "$ninvn" != 9 ] || [ "$ninj" != 0 ] || [ "$nchk" != 9 ] || grep -q CHECK_ERROR $IC $LG/inv_frozen.txt; then echo "GATE NON-ZERO: STOP (no scoring)"; echo STOPPED; exit 4; fi
echo GATES_OK
# 5 score changed arms
AR="S-LRO=test_mineru_S-LRO"
for s in $NEW; do A=${s%%:*}; D=$(dir_of $A)
  if grep -q "^$A: .*differ 0, missing 0" $LG/md_vs_record.txt; then AR="$AR $A=test_mineru_$A"; continue; fi
  DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$D/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  LL=""; if grep -q "^\[$A\] .*T_injected=" $IC; then
    LL=$(grep "^\[$A\] " $IC | $E -c "import sys,re;l=sys.stdin.read();g=lambda k:int((re.search(k+r'=(\d+)',l) or [0,0])[1]);a,b,c=g('T_absent_in_pred_discarded_block'),g('T_lost_merged_into_formula_tag'),g('T_absent_span_in_pred_discarded_block');print(f'T={a+b+c} (discarded_block={a};formula_tag={b};span_in_discarded={c})')"); fi
  step eval_$A $E scripts/eval_run.py --label test_mineru_${A}_v6 --pred $D --split test --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($(dirname $D | xargs basename); harness v6 = v5 + LAYOUT FREEZE to the no-oracle reference of the same base); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache $CC --dropped "$DR" --lost-layout "$LL" --note "TEST final result (MinerU, tag mineru-test-v5.2); gains vs test_mineru_baseline (Pass P); supersedes test_mineru_$A (v5.1)"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
  AR="$AR $A=test_mineru_${A}_v6"
done
step bootstrap $E scripts/bootstrap_gains.py --split test --baseline test_mineru_baseline --arms $AR --out results/bootstrap_test_mineru_v6.csv
echo "bootstrap arms: $AR"
echo ALLDONE
