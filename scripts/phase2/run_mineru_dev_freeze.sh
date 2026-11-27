#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# MinerU LAYOUT FREEZE, DEV verification. DEV ONLY. Order:
#  1. reference runs without oracles, recording decisions + sidecars incl. "para": baseline (Pass P) and S-LRO (Pass G) -> cached_fz; md must equal records
#  2. RETROACTIVE extended invariant (GT-layout arms vs S-LRO) on UNFROZEN assemblies (cached_unfz): what the G arms of record looked like (info)
#  3. all 9 oracle arms assembled with --freeze-from (P arms <- baseline, G arms <- S-LRO) -> cached_fz; md vs records (counts)
#  4. GATES: layout invariant (P arms vs baseline, G arms vs S-LRO; sections preproc/discarded/para), injection check (MALFORMED_TOTAL),
#     equivalence dev32 fresh vs cached (S-T, LOO-LRO, frozen). Any non-zero gate -> STOP (exit 4), no scoring.
#  5. score (Docker CDM + cache) the arms whose md changed vs record (labels dev_mineru_<arm>_fz); bootstrap CSV of record for dev.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; E=envs/eval/bin/python; H=scripts/phase2/mineru_harness.py
K=scripts/phase2/check_injection.py; INV=scripts/phase2/check_layout_invariant.py; O=preds/phase2/mineru_dev; C=cache/mineru_dev; LG=logs/phase2/mineru_fz/dev; mkdir -p $LG
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
CP="--cache-p $C/P --cache-g $C/G"
REC="baseline:fresh S-LRO:fresh S-T:fresh_v4 LOO-LRO:fresh_v4 S-F:cached_v3 S-F-anylabel:cached_v3 S-Tab:cached LOO-T:cached_v3 all:cached_v4 LOO-F:cached_v4 LOO-Tab:cached_v4"
rec(){ for s in $REC; do [ "${s%%:*}" = "$1" ] && echo ${s##*:}; done; }
PARMS="S-T S-F S-F-anylabel S-Tab LOO-LRO"; GARMS="all LOO-T LOO-F LOO-Tab"
# 1
for A in baseline S-LRO; do step ref_$A $P $H assemble dev $O/cached_fz/$A --arm $A $CP || exit 1; done
: > $LG/md_vs_record.txt
for A in baseline S-LRO; do echo -n "$A: " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py dev $O/$(rec $A)/$A $O/cached_fz/$A --counts-only >> $LG/md_vs_record.txt; done
# 2 retroactive G-arm invariant (unfrozen)
for A in $GARMS; do step unfz_$A $P $H assemble dev $O/cached_unfz/$A --arm $A $CP || exit 1; done
: > $LG/inv_unfrozen_G.txt
for A in $GARMS; do $E $INV dev $A $O/cached_unfz/$A --base $O/cached_fz/S-LRO >> $LG/inv_unfrozen_G.txt 2>&1; done
# 3 frozen arms
for A in $PARMS; do step fz_$A $P $H assemble dev $O/cached_fz/$A --arm $A $CP --freeze-from $O/cached_fz/baseline || exit 1; done
for A in $GARMS; do step fz_$A $P $H assemble dev $O/cached_fz/$A --arm $A $CP --freeze-from $O/cached_fz/S-LRO || exit 1; done
for A in $PARMS $GARMS; do echo -n "$A: " >> $LG/md_vs_record.txt; $E scripts/phase2/compare_md.py dev $O/$(rec $A)/$A $O/cached_fz/$A --counts-only >> $LG/md_vs_record.txt; done
cat $LG/md_vs_record.txt
# freeze counters (aggregates)
for A in $PARMS $GARMS; do $E -c "
import json,collections;t=collections.Counter();s=json.load(open('$O/cached_fz/$A/_stats.json'))
[t.update(p.get('freeze',{})) for p in s['pages'].values()]; n=sum(1 for p in s['pages'].values() if p.get('freeze'))
print('$A', 'pages_with_override_or_missing=%d'%n, dict(sorted(t.items())))"; done | tee $LG/freeze_counters.txt
# 4 gates
: > $LG/inv_frozen.txt
for A in $PARMS; do $E $INV dev $A $O/cached_fz/$A --base $O/cached_fz/baseline >> $LG/inv_frozen.txt 2>&1; done
for A in $GARMS; do $E $INV dev $A $O/cached_fz/$A --base $O/cached_fz/S-LRO >> $LG/inv_frozen.txt 2>&1; done
cat $LG/inv_unfrozen_G.txt; echo "--- frozen ---"; cat $LG/inv_frozen.txt
IC=$LG/injection_check.txt; : > $IC
for A in $PARMS $GARMS; do $P $K dev $A $O/cached_fz/$A $CP --show 0 2>/dev/null >> $IC || echo "[$A] CHECK_ERROR" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
# equivalence dev32 (Pass P batching of the 32-page set: cache/mineru/P, G); reference decisions from the dev32 baseline assembly
S=p2_mineru_dev30; EO=preds/phase2/mineru/fz
step eq_ref $P $H assemble $S $EO/ref_baseline --arm baseline --cache-p cache/mineru/P --cache-g cache/mineru/G || exit 1
for A in S-T LOO-LRO; do
  step eqf_$A $P $H run $S $EO/fresh/$A --arm $A --freeze-from $EO/ref_baseline || exit 1
  step eqc_$A $P $H assemble $S $EO/cached/$A --arm $A --cache-p cache/mineru/P --cache-g cache/mineru/G --freeze-from $EO/ref_baseline || exit 1
done
: > $LG/equiv.txt; for A in S-T LOO-LRO; do echo -n "$A: " >> $LG/equiv.txt; $E scripts/phase2/compare_md.py $S $EO/fresh/$A $EO/cached/$A --counts-only >> $LG/equiv.txt; done
for A in S-T LOO-LRO; do $E $INV $S $A $EO/fresh/$A --base $EO/ref_baseline >> $LG/equiv.txt 2>&1; done
cat $LG/equiv.txt
ninv=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LG/inv_frozen.txt $LG/equiv.txt | cut -d= -f2 | paste -sd+ - | bc)
ninj=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
neq=$(grep -c "identical 32/32" $LG/equiv.txt)
echo "GATES: layout_mismatch_sum=$ninv injection_malformed_sum=$ninj (arms checked $nchk/9) equivalence_32of32=$neq/2"
if [ "$ninv" != 0 ] || [ "$ninj" != 0 ] || [ "$nchk" != 9 ] || [ "$neq" != 2 ] || grep -q CHECK_ERROR $IC; then echo "GATE NON-ZERO: STOP (no scoring)"; echo STOPPED; exit 4; fi
echo GATES_OK
# 5 score changed arms
AR=""
for A in $PARMS $GARMS; do
  if grep -q "^$A: .*differ 0, missing 0" $LG/md_vs_record.txt; then
    L=$(cut -d, -f1,2 results/bootstrap_dev_mineru.csv | grep "^$A," | head -1 | cut -d, -f2); AR="$AR $A=$L"; continue; fi
  D=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k}) for p in json.load(open('$O/cached_fz/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
  LL=""; if grep -q "^\[$A\] .*T_injected=" $IC; then
    LL=$(grep "^\[$A\] " $IC | $E -c "import sys,re;l=sys.stdin.read();g=lambda k:int((re.search(k+r'=(\d+)',l) or [0,0])[1]);a,b,c=g('T_absent_in_pred_discarded_block'),g('T_lost_merged_into_formula_tag'),g('T_absent_span_in_pred_discarded_block');print(f'T={a+b+c} (discarded_block={a};formula_tag={b};span_in_discarded={c})')"); fi
  step eval_$A $E scripts/eval_run.py --label dev_mineru_${A}_fz --pred $O/cached_fz/$A --split dev --tool mineru --version 3.4.0 \
     --settings "Phase2 oracle arm $A (cached_fz; harness v6 = v5 + LAYOUT FREEZE to the no-oracle reference of the same base); pipeline backend, images, CPU, short-name staging, 20-page chunks (Pass P batching)" --hardware "Mac arm64 10c CPU" \
     --cdm --docker --workers 4 --cdm-cache cache/cdm_mineru_dev --dropped "$D" --lost-layout "$LL" --note "DEV development result (not paper); vs dev_mineru_baseline (Pass P); supersedes earlier dev_mineru_${A}* rows"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
  AR="$AR $A=dev_mineru_${A}_fz"
done
L=$(cut -d, -f1,2 results/bootstrap_dev_mineru.csv | grep "^S-LRO," | head -1 | cut -d, -f2); AR="S-LRO=$L $AR"
step bootstrap $E scripts/bootstrap_gains.py --split dev --baseline dev_mineru_baseline --arms $AR --out results/bootstrap_dev_mineru_fz.csv
echo "bootstrap arms: $AR"
echo ALLDONE
