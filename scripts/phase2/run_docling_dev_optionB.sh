#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling OPTION B, DEV verification. DEV ONLY. D1 exemption dropped: predicted-layout T arms run Docling's
# postprocess unchanged; GT text whose raw target cluster did not survive the cleanup = lost_to_layout_cleanup (_empty_filter / _other).
#  1. re-assemble all 13 dev arms (cached6); md vs cached3 (outputs of record): only S-T and LOO-LRO may differ
#  2. GATES: layout invariant (P arms vs baseline; GT-layout arms vs S-LRO, extended rule), injection check 9 arms, equivalence dev32
#     fresh vs cached (S-T, LOO-LRO). Any non-zero -> STOP (exit 4), no scoring.
#  3. counters (cleanup losses; baseline T_lost_empty_filter = OCR->layout coupling); score S-T/LOO-LRO (dev_docling_<arm>_B); bootstrap.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; INV=scripts/phase2/check_layout_invariant.py; O=preds/phase2/docling; C=cache/docling; LG=logs/phase2/docling/B; mkdir -p $LG
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
ARMS="baseline S-LRO S-L S-RO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer"
ref_of(){ case $1 in baseline|S-T|S-F|S-Tab|LOO-LRO|Tab-serializer) echo baseline;; S-RO) echo S-RO;; S-L) echo S-L;; *) echo S-LRO;; esac; }
# 1
for A in $ARMS; do step asm_$A $P $H assemble dev $O/dev/cached6/$A --arm $A --cache-p $C/dev/P --cache-g $C/dev/G2 || exit 1; done
: > $LG/vs_cached3.txt; for A in $ARMS; do echo -n "$A: " >> $LG/vs_cached3.txt; $E scripts/phase2/compare_md.py dev $O/dev/cached3/$A $O/dev/cached6/$A --counts-only >> $LG/vs_cached3.txt 2>&1; done; cat $LG/vs_cached3.txt
nunexp=$(grep -v "^S-T: \|^LOO-LRO: " $LG/vs_cached3.txt | grep -vc "differ 0, missing 0")
# 2 gates
: > $LG/inv.txt
for A in S-RO S-T S-F S-Tab LOO-LRO Tab-serializer; do $E $INV dev $A $O/dev/cached6/$A --base $O/dev/cached6/baseline >> $LG/inv.txt 2>&1; done
for A in all LOO-T LOO-F LOO-Tab; do $E $INV dev $A $O/dev/cached6/$A --base $O/dev/cached6/S-LRO >> $LG/inv.txt 2>&1; done
cat $LG/inv.txt
IC=$LG/injection_check.txt; : > $IC
for A in S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer; do $E $K dev $A $O/dev/cached6/$A --ref $O/dev/cached6/$(ref_of $A) --show 0 >> $IC 2>&1 || echo "[$A] CHECK_ERROR" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
S=p2_mineru_dev30
for A in S-T LOO-LRO; do step eqf_$A $P $H run $S $O/eq/freshB/$A --arm $A || exit 1; step eqc_$A $P $H assemble $S $O/eq/cachedB/$A --arm $A --cache-p $C/eq32/P --cache-g $C/eq32/G2 || exit 1; done
: > $LG/equiv.txt; for A in S-T LOO-LRO; do echo -n "$A: " >> $LG/equiv.txt; $E scripts/phase2/compare_md.py $S $O/eq/freshB/$A $O/eq/cachedB/$A --counts-only >> $LG/equiv.txt 2>&1; done; cat $LG/equiv.txt
ninv=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LG/inv.txt | cut -d= -f2 | paste -sd+ - | bc); ninvn=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LG/inv.txt)
ninj=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
neq=$(grep -c "identical 32/32" $LG/equiv.txt)
echo "GATES: unexpected_md_changes=$nunexp layout_mismatch_sum=$ninv (arms $ninvn/10) injection_malformed_sum=$ninj (arms $nchk/9) equivalence_32of32=$neq/2"
if [ "$nunexp" != 0 ] || [ "$ninv" != 0 ] || [ "$ninvn" != 10 ] || [ "$ninj" != 0 ] || [ "$nchk" != 9 ] || [ "$neq" != 2 ] || grep -q CHECK_ERROR $IC; then echo "GATE NON-ZERO: STOP (no scoring)"; echo STOPPED; exit 4; fi
echo GATES_OK
# 3 counters (old D1 = cached3 vs option B = cached6)
for d in cached3 cached6; do for A in baseline S-T LOO-LRO; do $E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k in ('T_assigned','T_dropped','T_lost_empty_filter','E_empty_removed','E_exempted_for_T','lost_to_layout_cleanup','lost_to_layout_cleanup_empty_filter','lost_to_layout_cleanup_other','lost_to_layout_label','T_lost_no_item')}) for p in json.load(open('$O/dev/$d/$A/_stats.json'))['pages'].values()]
print('$d $A', dict(sorted(t.items())))"; done; done | tee $LG/counters.txt
for A in S-T LOO-LRO; do
  D=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$O/dev/cached6/$A/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))")
  LL=$($E -c "
import json;ps=json.load(open('$O/dev/cached6/$A/_stats.json'))['pages'].values();g=lambda k:sum(p.get('oracle',{}).get(k,0) for p in ps)
print(f\"T={g('lost_to_layout_label')};cleanup={g('lost_to_layout_cleanup')}(empty_filter={g('lost_to_layout_cleanup_empty_filter')};other={g('lost_to_layout_cleanup_other')})\")")
  step eval_$A $E scripts/eval_run.py --label dev_docling_${A}_B --pred $O/dev/cached6/$A --split dev --tool docling --version 2.149.0 \
    --settings "Phase2 Docling oracle MAIN arm $A; default config (formula enrichment off), standard pipeline, OPTION B (D1 exemption dropped; D2 kept), verbatim fixes; images, CPU" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache cache/cdm_docling_dev --dropped "$D" --lost-layout "$LL" \
    --note "DEV development result (not paper); vs dev_docling_baseline (Pass P); supersedes dev_docling_$A (D1)"
  grep -a "samples/timeouts" $LG/eval_$A.log | tail -2
done
AR=""; for A in $ARMS; do case $A in baseline) ;; S-T|LOO-LRO) AR="$AR $A=dev_docling_${A}_B";; *) AR="$AR $A=dev_docling_$A";; esac; done
step bootstrap $E scripts/bootstrap_gains.py --split dev --baseline dev_docling_baseline --arms $AR --out results/bootstrap_dev_docling_B.csv
echo ALLDONE
