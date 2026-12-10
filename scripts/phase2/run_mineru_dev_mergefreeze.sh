#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# MinerU PARAGRAPH-MERGE FREEZE (IJDAR bug fix, 2026-12-08), DEV ONLY. Same protocol as run_mineru_dev_freeze.sh; new output folders
# (cached_fz2, fz2); outputs of record untouched. Order:
#  1. reference runs without oracles (baseline = Pass P, S-LRO = Pass G) re-recorded with the merge decisions -> cached_fz2; md must equal cached_fz
#  2. the 9 oracle arms assembled with --freeze-from (P arms <- baseline, G arms <- S-LRO) -> cached_fz2; md vs cached_fz (counts)
#  3. GATES: layout invariant WITH --gate-para-merge, injection check (MALFORMED_TOTAL), equivalence dev32 fresh vs cached (S-T, LOO-LRO;
#     fresh = models run on the 32-page subset), mutation tests of the checkers (MinerU faults incl. para_merge_flip). Any non-zero -> STOP.
#  4. score (Docker CDM + cache) the arms whose md changed (labels dev_mineru_<arm>_mz); bootstrap CSV results/bootstrap_dev_mineru_mz.csv.
#     Skipped (exit 5) if the Docker daemon is not reachable.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; E=envs/eval/bin/python; H=scripts/phase2/mineru_harness.py
K=scripts/phase2/check_injection.py; INV=scripts/phase2/check_layout_invariant.py; O=preds/phase2/mineru_dev; C=cache/mineru_dev; LG=logs/phase2/mineru_mz/dev; mkdir -p $LG
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
CP="--cache-p $C/P --cache-g $C/G"; N=cached_fz2
PARMS="S-T S-F S-F-anylabel S-Tab LOO-LRO"; GARMS="all LOO-T LOO-F LOO-Tab"
# 1 references
for A in baseline S-LRO; do step ref_$A $P $H assemble dev $O/$N/$A --arm $A $CP || exit 1; done
: > $LG/md_vs_fz.txt
for A in baseline S-LRO; do echo -n "$A: " >> $LG/md_vs_fz.txt; $E scripts/phase2/compare_md.py dev $O/cached_fz/$A $O/$N/$A --counts-only >> $LG/md_vs_fz.txt; done
# 2 frozen arms
for A in $PARMS; do step fz_$A $P $H assemble dev $O/$N/$A --arm $A $CP --freeze-from $O/$N/baseline || exit 1; done
for A in $GARMS; do step fz_$A $P $H assemble dev $O/$N/$A --arm $A $CP --freeze-from $O/$N/S-LRO || exit 1; done
for A in $PARMS $GARMS; do echo -n "$A: " >> $LG/md_vs_fz.txt; $E scripts/phase2/compare_md.py dev $O/cached_fz/$A $O/$N/$A --counts-only >> $LG/md_vs_fz.txt; done
cat $LG/md_vs_fz.txt
for A in $PARMS $GARMS; do $E -c "
import json,collections;t=collections.Counter();s=json.load(open('$O/$N/$A/_stats.json'))
[t.update(p.get('freeze',{})) for p in s['pages'].values()]; n=sum(1 for p in s['pages'].values() if p.get('freeze',{}).get('FZ_override_merge'))
print('$A', 'pages_with_merge_override=%d'%n, dict(sorted(t.items())))"; done | tee $LG/freeze_counters.txt
# 3 gates
: > $LG/inv.txt
for A in $PARMS; do $E $INV dev $A $O/$N/$A --base $O/$N/baseline --gate-para-merge >> $LG/inv.txt 2>&1; done
for A in $GARMS; do $E $INV dev $A $O/$N/$A --base $O/$N/S-LRO --gate-para-merge >> $LG/inv.txt 2>&1; done
cat $LG/inv.txt
IC=$LG/injection_check.txt; : > $IC
for A in $PARMS $GARMS; do R=baseline; case " $GARMS " in *" $A "*) R=S-LRO;; esac
  $P $K dev $A $O/$N/$A $CP --ref $O/$N/$R --show 0 2>/dev/null >> $IC || echo "[$A] CHECK_ERROR" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
S=p2_mineru_dev30; EO=preds/phase2/mineru/fz2
step eq_ref $P $H assemble $S $EO/ref_baseline --arm baseline --cache-p cache/mineru/P --cache-g cache/mineru/G || exit 1
for A in S-T LOO-LRO; do
  step eqf_$A $P $H run $S $EO/fresh/$A --arm $A --freeze-from $EO/ref_baseline || exit 1
  step eqc_$A $P $H assemble $S $EO/cached/$A --arm $A --cache-p cache/mineru/P --cache-g cache/mineru/G --freeze-from $EO/ref_baseline || exit 1
done
: > $LG/equiv.txt; for A in S-T LOO-LRO; do echo -n "$A: " >> $LG/equiv.txt; $E scripts/phase2/compare_md.py $S $EO/fresh/$A $EO/cached/$A --counts-only >> $LG/equiv.txt; done
for A in S-T LOO-LRO; do $E $INV $S $A $EO/fresh/$A --base $EO/ref_baseline --gate-para-merge >> $LG/equiv.txt 2>&1; done
cat $LG/equiv.txt
step mutation $E scripts/phase2/mutation_tests.py --tool mineru --n 5 --dirs $O/$N --out $O/_mut_mz; cat $LG/mutation.log | sed -n '/^== /,$p'
ninv=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LG/inv.txt $LG/equiv.txt | cut -d= -f2 | paste -sd+ - | bc)
ninj=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
neq=$(grep -c "identical 32/32" $LG/equiv.txt); nmiss=$(grep -c "MISSED\|CHECK_ERRORS\|NOT TESTED" $LG/mutation.log)
echo "GATES: layout_mismatch_sum=$ninv injection_malformed_sum=$ninj (arms checked $nchk/9) equivalence_32of32=$neq/2 mutation_missed_or_untested=$nmiss"
if [ "$ninv" != 0 ] || [ "$ninj" != 0 ] || [ "$nchk" != 9 ] || [ "$neq" != 2 ] || [ "$nmiss" != 0 ] || grep -q CHECK_ERROR $IC; then echo "GATE NON-ZERO: STOP (no scoring)"; echo STOPPED; exit 4; fi
echo GATES_OK
docker info >/dev/null 2>&1 || { echo "DOCKER NOT REACHABLE: gates done, scoring skipped"; echo STOPPED_NO_DOCKER; exit 5; }
# 4 score changed arms
AR=""
for A in $PARMS $GARMS; do
  if grep -q "^$A: .*differ 0, missing 0" $LG/md_vs_fz.txt; then
    L=$(cut -d, -f1,2 results/bootstrap_dev_mineru_fz.csv | grep "^$A," | head -1 | cut -d, -f2); AR="$AR $A=$L"; continue; fi
  D=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$O/$N/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  LL=""; if grep -q "^\[$A\] .*T_injected=" $IC; then
    LL=$(grep "^\[$A\] " $IC | $E -c "import sys,re;l=sys.stdin.read();g=lambda k:int((re.search(k+r'=(\d+)',l) or [0,0])[1]);a,b,c=g('T_absent_in_pred_discarded_block'),g('T_lost_merged_into_formula_tag'),g('T_absent_span_in_pred_discarded_block');print(f'T={a+b+c} (discarded_block={a};formula_tag={b};span_in_discarded={c})')"); fi
  step eval_$A $E scripts/eval_run.py --label dev_mineru_${A}_mz --pred $O/$N/$A --split dev --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A ($N; harness v7 = v6 + paragraph-merge freeze to the no-oracle reference of the same base); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache cache/cdm_mineru_dev --dropped "$D" --lost-layout "$LL" --note "DEV development result (IJDAR merge-freeze bug fix); vs dev_mineru_baseline (Pass P); supersedes dev_mineru_${A}_fz"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
  AR="$AR $A=dev_mineru_${A}_mz"
done
L=$(cut -d, -f1,2 results/bootstrap_dev_mineru_fz.csv | grep "^S-LRO," | head -1 | cut -d, -f2); AR="S-LRO=$L $AR"
step bootstrap $E scripts/bootstrap_gains.py --split dev --baseline dev_mineru_baseline --arms $AR --B 10000 --out results/bootstrap_dev_mineru_mz.csv
echo "bootstrap arms: $AR"
echo ALLDONE
