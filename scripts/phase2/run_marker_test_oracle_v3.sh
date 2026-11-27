#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# RESUME after a checker change: Pass P/G kept (fresh/baseline, fresh/S-LRO + caches, 1400/1400 ok each); cached arms re-assembled into
# cached_v3 with the gate-fix-2 harness (F_replaced_pred_md recorded) and re-gated with the gate-fix-2 checker; then the original steps 3-5.
# Marker 1.8.2 TEST oracle matrix (after the dev ceiling-residual diagnosis; M1-M7 defaults,
# dev-verified harness). Mac CPU, ALL arms incl. Pass P (M1). Same protocol as MinerU / Docling:
#  1. fresh Pass P (baseline, cache P) and Pass G (S-LRO, cache G)
#  2. cached assembly of all 11 arms; EARLY injection + layout-invariant gates on the cached arms (stop before the long fresh passes if non-zero)
#  3. fresh S-T and LOO-LRO; counts-only fresh-vs-cached for the 4 fresh arms
#  4. gates on the dirs of record (fresh for baseline/S-LRO/S-T/LOO-LRO, cached otherwise): injection (9 arms), layout invariant (9 arms)
#  5. Docker CDM scoring (cache cache/cdm_marker_test) ONLY after every Marker model run has finished (never concurrent); common-set bootstrap.
# Crash cap 28 (processed non-ok only). TEST GUARDRAIL: aggregates only (--show 0, compare --counts-only, no page names).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/marker/bin/python; E=envs/eval/bin/python; H=scripts/phase2/marker_harness.py
K=scripts/phase2/check_injection_marker.py; INV=scripts/phase2/check_layout_invariant.py; DUP=scripts/phase2/dup_nested_docling.py
L=test; O=preds/phase2/marker_test; C=cache/marker/test; LG=logs/phase2/marker/test_v3; CC=cache/cdm_marker_test; CAP=28; NP=1400
mkdir -p $LG
ARMS="baseline S-LRO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer"; PARMS="S-T S-F S-Tab LOO-LRO Tab-serializer"; GARMS="all LOO-T LOO-F LOO-Tab"
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
nonok(){ $E -c "import json,os;f='$1/_stats.json'
if not os.path.exists(f): print(9999, 0, 0)
else: s=json.load(open(f)); p=s['pages']; print(sum(v.get('status')!='ok' for v in p.values()) + ($NP-len(p)), sum(s.get('crash_retries',{}).values()), len(p))"; }
hrun(){ n=$1; out=$2; shift 2; prog=""
  for att in $(seq 1 60); do
    if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break
    read nf cr np <<< "$(nonok $out)"
    if [ "$prog" = "$cr:$np" ]; then echo "[$(date +%T)] $n: no progress after attempt $att: giving up"; break; fi; prog="$cr:$np"
  done
  read nf cr np <<< "$(nonok $out)"; echo "[$(date +%T)] $n: non-ok pages=$nf (incl. unprocessed=$((NP-np))) crash_retries=$cr attempts=$att"
  if [ "$np" -lt $NP ]; then touch $out/_STOPPED_INCOMPLETE; echo "INCOMPLETE ($np/$NP processed) in $n: STOP"; echo STOPPED_INCOMPLETE; exit 3; fi
  nf=$((nf - (NP - np)))
  if [ "$nf" -gt $CAP ]; then touch $out/_STOPPED_CRASH_CAP; echo "CRASH CAP EXCEEDED ($nf > $CAP) in $n: STOP"; echo STOPPED_CRASH_CAP; exit 1; fi; }
gates(){ tag=$1; dirfn=$2   # injection + layout invariant on 9 arms; refs: P arms vs baseline, G arms vs S-LRO (same dir family)
  IC=$LG/injection_check_$tag.txt; LI=$LG/layout_invariant_$tag.txt; : > $IC; : > $LI
  for A in $PARMS; do $E $K $L $A $($dirfn $A) --ref $($dirfn baseline) --show 0 >> $IC 2>&1 || echo "[$A] CHECK_ERROR" >> $IC
                      $E $INV $L $A $($dirfn $A) --base $($dirfn baseline) --show 0 >> $LI 2>&1 || echo "[$A] CHECK_ERROR" >> $LI; done
  for A in $GARMS; do $E $K $L $A $($dirfn $A) --ref $($dirfn S-LRO) --show 0 >> $IC 2>&1 || echo "[$A] CHECK_ERROR" >> $IC
                      $E $INV $L $A $($dirfn $A) --base $($dirfn S-LRO) --show 0 >> $LI 2>&1 || echo "[$A] CHECK_ERROR" >> $LI; done
  grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
  grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  LAYOUT_MISMATCH_TOTAL=[0-9]*\|CHECK_ERROR.*" $LI
  nb=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nc=$(grep -c "MALFORMED_TOTAL=" $IC)
  lb=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); lc=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
  echo "GATES[$tag]: injection arms=$nc malformed_sum=$nb ; layout arms=$lc mismatch_sum=$lb"
  if [ "$nc" != 9 ] || [ "$nb" != 0 ] || [ "$lc" != 9 ] || [ "$lb" != 0 ] || grep -q CHECK_ERROR $IC $LI; then echo "GATE NON-ZERO ($tag): not scoring"; echo STOPPED_GATE; exit 4; fi; }
cached_of(){ echo $O/cached_v3/$1; }
# 1. fresh model passes with cache
# (done) hrun P $O/fresh/baseline run $L $O/fresh/baseline --arm baseline --cache $C/P
# (done) hrun G $O/fresh/S-LRO run $L $O/fresh/S-LRO --arm S-LRO --cache $C/G
# 2. cached assembly + early gates
for A in $ARMS; do hrun asm_$A $O/cached_v3/$A assemble $L $O/cached_v3/$A --arm $A --cache-p $C/P --cache-g $C/G; done
NF=$LG/neutral.txt; : > $NF; for A in $ARMS; do echo -n "cached_v3 vs cached $A: " >> $NF; $E scripts/phase2/compare_md.py $L $O/cached/$A $O/cached_v3/$A --counts-only >> $NF 2>&1; done; cat $NF
if [ "$(grep -c "identical 1400/1400" $NF)" != 11 ]; then echo "RE-ASSEMBLY NOT OUTPUT-NEUTRAL: STOP"; echo STOPPED_NEUTRAL; exit 5; fi
gates cached cached_of
echo EARLY_GATES_OK
# 3. fresh S-T, LOO-LRO
hrun fresh_S-T $O/fresh/S-T run $L $O/fresh/S-T --arm S-T
hrun fresh_LOO-LRO $O/fresh/LOO-LRO run $L $O/fresh/LOO-LRO --arm LOO-LRO
CMPF=$LG/compare.txt; : > $CMPF
for A in baseline S-LRO S-T LOO-LRO; do echo -n "fresh-vs-cached $A: " >> $CMPF; $E scripts/phase2/compare_md.py $L $O/fresh/$A $O/cached_v3/$A --counts-only >> $CMPF 2>&1; done
cat $CMPF
echo MODELS_DONE
# 4. gates on the dirs of record
rec_of(){ case $1 in baseline|S-LRO|S-T|LOO-LRO) echo $O/fresh/$1;; *) echo $O/cached_v3/$1;; esac; }
gates record rec_of
DU=$LG/nested_dup.txt; : > $DU; for A in all LOO-F LOO-Tab; do $E $DUP $L $(rec_of $A) --show 0 >> $DU 2>&1; done; cat $DU
LS=$LG/lost_split.txt; : > $LS; for A in $PARMS $GARMS; do echo -n "[$A] " >> $LS; $E scripts/phase2/marker_lost_split.py $L $(rec_of $A) >> $LS 2>&1; done; cat $LS
echo CHECKDONE
# 5. score (Docker, CDM cache) - all Marker model runs are finished at this point
for A in $ARMS; do D=$(rec_of $A)
  DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$D/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))")
  LL=$($E scripts/phase2/marker_lost_split.py $L $D | sed 's/^.*: //; s/ /;/g')
  case $A in baseline) KIND="Pass P baseline";; Tab-serializer) KIND="DIAGNOSTIC arm";; *) KIND="MAIN arm";; esac
  step eval_$A $E scripts/eval_run.py --label test_marker_$A --pred $D --split test --tool marker --version 1.8.2 \
    --settings "Phase2 Marker oracle $KIND $A ($(basename $(dirname $D))); use_llm off; post-processor injection, verbatim tokens (gate fix 1), M2 GT bypass expand, M3 smallest-box tie-break; images, CPU" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache $CC --dropped "$DR" --lost-layout "T=$LL" \
    --note "TEST final result (Marker; gate fix 2); gains vs test_marker_baseline (Pass P)"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
done
AR=""; for A in $ARMS; do [ $A = baseline ] || AR="$AR $A=test_marker_$A"; done
step bootstrap $E scripts/bootstrap_gains.py --split test --baseline test_marker_baseline --arms $AR --out results/bootstrap_test_marker.csv
cat $LG/bootstrap.log
echo ALLDONE
