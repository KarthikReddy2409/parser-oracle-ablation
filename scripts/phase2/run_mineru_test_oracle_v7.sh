#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# MinerU TEST v7 = v6 + PARAGRAPH-MERGE FREEZE + injected-text dehyphenation guard (IJDAR bug fix; verified on DEV first:
# logs/phase2/mineru_mz/dev/). User decision 2026-12-08 (option A): LOO-LRO FRESH (models run; the paper states it is scored from fresh runs);
# S-T and all other oracle arms assembled from the Pass P / Pass G caches (S-T fresh == cached by construction since v3). TEST GUARDRAIL: aggregates only.
#  1. reference assemblies (no oracle; decisions incl. merges recorded): baseline <- P, S-LRO <- G (cached_v7); md must equal cached_v6
#  2. FRESH LOO-LRO --freeze-from cached_v7/baseline (fresh_v7); all 9 oracle arms assembled frozen (cached_v7)
#  3. GATES: refs identical; layout invariant WITH --gate-para-merge (9 arms); injection check with general collateral --ref (9 arms);
#     crash cap; fresh-vs-cached LOO-LRO = counts reported (known 7/1400 batch-composition pages in v6). Non-zero -> STOP (exit 4)
#  4. score arms whose md differs from the v6 record (labels test_mineru_<arm>_mz); bootstrap B=10000 -> results/bootstrap_test_mineru_mz.csv
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; E=envs/eval/bin/python; H=scripts/phase2/mineru_harness.py
K=scripts/phase2/check_injection.py; INV=scripts/phase2/check_layout_invariant.py; L=test; O=preds/phase2/mineru_test; C=cache/mineru_test
LG=logs/phase2/test_v7; CC=cache/cdm_mineru_test; mkdir -p $LG; CAP=28
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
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
CP="--cache-p $C/P --cache-g $C/G"; N=cached_v7
REC="S-T:fresh_v6 LOO-LRO:fresh_v6 S-F:cached_v6 S-F-anylabel:cached_v6 S-Tab:cached_v6 all:cached_v6 LOO-T:cached_v6 LOO-F:cached_v6 LOO-Tab:cached_v6"
rec(){ for s in $REC; do [ "${s%%:*}" = "$1" ] && echo $O/${s##*:}/$1; done; }
PARMS="S-T S-F S-F-anylabel S-Tab LOO-LRO"; GARMS="all LOO-T LOO-F LOO-Tab"
NEW="S-T:$N LOO-LRO:fresh_v7 S-F:$N S-F-anylabel:$N S-Tab:$N all:$N LOO-T:$N LOO-F:$N LOO-Tab:$N"
dir_of(){ for s in $NEW; do [ "${s%%:*}" = "$1" ] && echo $O/${s##*:}/$1; done; }
refof(){ case " $GARMS " in *" $1 "*) echo $O/$N/S-LRO;; *) echo $O/$N/baseline;; esac; }
# 1
for A in baseline S-LRO; do hrun ref_$A $O/$N/$A assemble $L $O/$N/$A --arm $A $CP; done
: > $LG/md_vs_record.txt
for A in baseline S-LRO; do echo -n "$A: " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py $L $O/cached_v6/$A $O/$N/$A --counts-only >> $LG/md_vs_record.txt; done
# 2
hrun fresh_LOO-LRO $O/fresh_v7/LOO-LRO run $L $O/fresh_v7/LOO-LRO --arm LOO-LRO $CP --freeze-from $O/$N/baseline
for A in $PARMS; do hrun fz_$A $O/$N/$A assemble $L $O/$N/$A --arm $A $CP --freeze-from $O/$N/baseline; done
for A in $GARMS; do hrun fz_$A $O/$N/$A assemble $L $O/$N/$A --arm $A $CP --freeze-from $O/$N/S-LRO; done
echo -n "fresh-vs-cached LOO-LRO: " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py $L $O/fresh_v7/LOO-LRO $O/$N/LOO-LRO --counts-only >> $LG/md_vs_record.txt
echo -n "fresh-vs-cached S-T (v6 fresh vs v6 cached, record): " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py $L $O/fresh_v6/S-T $O/cached_v6/S-T --counts-only >> $LG/md_vs_record.txt
for s in $NEW; do A=${s%%:*}; echo -n "$A: " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py $L $(rec $A) $(dir_of $A) --counts-only >> $LG/md_vs_record.txt; done
cat $LG/md_vs_record.txt
for s in $NEW; do A=${s%%:*}; $E -c "
import json,collections;t=collections.Counter();s=json.load(open('$(dir_of $A)/_stats.json'))
[t.update(p.get('freeze',{})) for p in s['pages'].values()]; n=sum(1 for p in s['pages'].values() if p.get('freeze',{}).get('FZ_override_merge'))
print('$A', 'pages_with_merge_override=%d'%n, 'dehyphenation_suppressed=%s'%s.get('dehyphenation_suppressed'), dict(sorted(t.items())))"; done | tee $LG/freeze_counters.txt
echo MODELS_DONE
# 3 gates
: > $LG/inv.txt
for s in $NEW; do A=${s%%:*}; $E $INV $L $A $(dir_of $A) --base $(refof $A) --show 0 --gate-para-merge >> $LG/inv.txt 2>&1 || echo "[$A] CHECK_ERROR" >> $LG/inv.txt; done
cat $LG/inv.txt
IC=$LG/injection_check.txt; : > $IC
for s in $NEW; do A=${s%%:*}; $P $K $L $A $(dir_of $A) $CP --ref $(refof $A) --show 0 2>/dev/null >> $IC || echo "[$A] CHECK_ERROR rc=$?" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
ninv=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LG/inv.txt | cut -d= -f2 | paste -sd+ - | bc); ninvn=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LG/inv.txt)
ninj=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
nref=$(grep -c "^baseline: .*differ 0, missing 0\|^S-LRO: .*differ 0, missing 0" $LG/md_vs_record.txt)
echo "GATES: refs_identical=$nref/2 layout_mismatch_sum=$ninv (arms $ninvn/9) injection_malformed_sum=$ninj (arms $nchk/9)"
if [ "$nref" != 2 ] || [ "$ninv" != 0 ] || [ "$ninvn" != 9 ] || [ "$ninj" != 0 ] || [ "$nchk" != 9 ] || grep -q CHECK_ERROR $IC $LG/inv.txt; then echo "GATE NON-ZERO: STOP (no scoring)"; echo STOPPED; exit 4; fi
echo GATES_OK
docker info >/dev/null 2>&1 || { echo "DOCKER NOT REACHABLE: gates done, scoring skipped"; echo STOPPED_NO_DOCKER; exit 5; }
# 4 score changed arms
AR="S-LRO=test_mineru_S-LRO"
for s in $NEW; do A=${s%%:*}; D=$(dir_of $A)
  if grep -q "^$A: .*differ 0, missing 0" $LG/md_vs_record.txt; then
    LB=$(cut -d, -f1,2 results/bootstrap_test_mineru_v6.csv | grep "^$A," | head -1 | cut -d, -f2); AR="$AR $A=$LB"; continue; fi
  DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$D/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  LL=""; if grep -q "^\[$A\] .*T_injected=" $IC; then
    LL=$(grep "^\[$A\] " $IC | $E -c "import sys,re;l=sys.stdin.read();g=lambda k:int((re.search(k+r'=(\d+)',l) or [0,0])[1]);a,b,c=g('T_absent_in_pred_discarded_block'),g('T_lost_merged_into_formula_tag'),g('T_absent_span_in_pred_discarded_block');print(f'T={a+b+c} (discarded_block={a};formula_tag={b};span_in_discarded={c})')"); fi
  step eval_$A $E scripts/eval_run.py --label test_mineru_${A}_mz --pred $D --split test --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($(dirname $D | xargs basename); harness v7 = v6 + paragraph-merge freeze + injected-text dehyphenation guard); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache $CC --dropped "$DR" --lost-layout "$LL" --note "TEST result (IJDAR merge-freeze bug fix); gains vs test_mineru_baseline (Pass P); supersedes test_mineru_${A}_v6"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
  AR="$AR $A=test_mineru_${A}_mz"
done
step bootstrap $E scripts/bootstrap_gains.py --split test --baseline test_mineru_baseline --arms $AR --B 10000 --out results/bootstrap_test_mineru_mz.csv
echo "bootstrap arms: $AR"
echo ALLDONE
