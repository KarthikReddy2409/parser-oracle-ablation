#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# IJDAR: TEXT-MATCHING (T-oracle coverage) threshold sensitivity, ASSEMBLY ONLY (no model runs; Pass P caches of record). Like Table S4
# (F/Tab IoU), for the text oracle: a GT text item is assigned to the predicted block covering >= THR of its box (main setting 0.5, a priori).
# Arm S-T (predicted layout; under GT layout the assignment is the identity, so G-layout T arms are unaffected).
# For each tool: (0) neutrality: S-T re-assembled with ORACLE_TCOV_THR unset must be md byte-identical to the arm of record; (1) S-T at 0.3 and
# 0.7; reachable items (T_assigned / T_dropped) per threshold; (2) gates (injection incl. collateral --ref, layout invariant vs baseline; MinerU
# with --gate-para-merge) must be 0; (3) Docker scoring (CDM cache); (4) paired bootstrap B=10000 vs the tool's baseline.
# SPLIT=dev (default) or test (test needs the user's OK). Aggregates only on test (--show 0). Logs: logs/ijdar/tcov/<split>/.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; INV=scripts/phase2/check_layout_invariant.py; L=${SPLIT:-dev}; LG=logs/ijdar/tcov/$L; mkdir -p $LG
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
cfg(){ case $L:$1 in
  dev:mineru)  P=envs/mineru/bin/python;  H=scripts/phase2/mineru_harness.py; K=scripts/phase2/check_injection.py; CP=cache/mineru_dev/P; CG=cache/mineru_dev/G
               REC=preds/phase2/mineru_dev/cached_fz2; EXTRA="--freeze-from $REC/baseline"; KP=$P; KX="--cache-p $CP --cache-g $CG"; IX="--gate-para-merge"; CC=cache/cdm_mineru_dev;;
  dev:docling) P=envs/docling/bin/python; H=scripts/phase2/docling_harness.py; K=scripts/phase2/check_injection_docling.py; CP=cache/docling/dev/P; CG=cache/docling/dev/G2
               REC=preds/phase2/docling/dev/cached7; EXTRA=""; KP=$E; KX=""; IX=""; CC=cache/cdm_docling_dev;;
  dev:marker)  P=envs/marker/bin/python;  H=scripts/phase2/marker_harness.py; K=scripts/phase2/check_injection_marker.py; CP=cache/marker/dev/P; CG=cache/marker/dev/G
               REC=preds/phase2/marker/dev/cached_v3; EXTRA=""; KP=$E; KX=""; IX=""; CC=cache/cdm_marker_dev;;
  test:mineru)  P=envs/mineru/bin/python;  H=scripts/phase2/mineru_harness.py; K=scripts/phase2/check_injection.py; CP=cache/mineru_test/P; CG=cache/mineru_test/G
               REC=preds/phase2/mineru_test/cached_v7; EXTRA="--freeze-from $REC/baseline"; KP=$P; KX="--cache-p $CP --cache-g $CG"; IX="--gate-para-merge"; CC=cache/cdm_mineru_test;;
  test:docling) P=envs/docling/bin/python; H=scripts/phase2/docling_harness.py; K=scripts/phase2/check_injection_docling.py; CP=cache/docling_test/P; CG=cache/docling_test/G
               REC=preds/phase2/docling_test/cached_C; EXTRA=""; KP=$E; KX=""; IX=""; CC=cache/cdm_docling_test;;
  test:marker)  P=envs/marker/bin/python;  H=scripts/phase2/marker_harness.py; K=scripts/phase2/check_injection_marker.py; CP=cache/marker/test/P; CG=cache/marker/test/G
               REC=preds/phase2/marker_test/cached_v3; EXTRA=""; KP=$E; KX=""; IX=""; CC=cache/cdm_marker_test;;
  *) echo "no config for $L:$1"; exit 1;;
  esac; O=preds/phase2/ijdar_tcov/$L/$1
  [ $1 = mineru ] && VER=3.4.0; [ $1 = docling ] && VER=2.149.0; [ $1 = marker ] && VER=1.8.2; }
TOOLS=${TOOLS:-"mineru docling marker"}; A=S-T
: > $LG/neutrality.txt; : > $LG/reachable.txt
for T in $TOOLS; do cfg $T
  step ${T}_neutral env -u ORACLE_TCOV_THR $P $H assemble $L $O/t05/$A --arm $A --cache-p $CP --cache-g $CG $EXTRA || { echo STOPPED; exit 1; }
  r=$($E scripts/phase2/compare_md.py $L $O/t05/$A $REC/$A --counts-only 2>&1 | tail -1); echo "neutral $T $A: $r" | tee -a $LG/neutrality.txt
  # missing pages allowed only if they equal the record's own non-ok pages (e.g. Docling test: 3 known Pass P failures); differ must be 0
  nrec=$($E -c "import json;s=json.load(open('$REC/$A/_stats.json'));print(sum(1 for v in s['pages'].values() if v.get('status',v.get('md','ok')) in ('fail','crash')))" 2>/dev/null || echo x)
  echo "neutral $T $A: record failed (no md) pages=$nrec" | tee -a $LG/neutrality.txt
  echo "$r" | grep -q "differ 0, missing $nrec\$" || { echo "NEUTRALITY FAILED ($T): STOP"; echo STOPPED; exit 2; }
  for t in 0.3 0.7; do tt=t${t/./}
    step ${T}_${tt} env ORACLE_TCOV_THR=$t $P $H assemble $L $O/$tt/$A --arm $A --cache-p $CP --cache-g $CG $EXTRA || { echo STOPPED; exit 1; }
  done
  for tt in t03 t05 t07; do $E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k in ('T_assigned','T_dropped')}) for p in json.load(open('$O/$tt/$A/_stats.json'))['pages'].values()]
n=t['T_assigned']+t['T_dropped']; print(f'$T $tt T_assigned={t[\"T_assigned\"]} T_dropped={t[\"T_dropped\"]} reachable_share={t[\"T_assigned\"]/max(n,1):.4f}')"; done | tee -a $LG/reachable.txt
done
echo ASSEMBLY_DONE
IC=$LG/injection_check.txt; LI=$LG/layout_invariant.txt; : > $IC; : > $LI
for T in $TOOLS; do cfg $T
  for tt in t03 t07; do D=$O/$tt/$A
    echo -n "[$T $tt] " >> $IC; env ORACLE_TCOV_THR=0.${tt#t0} $KP $K $L $A $D $KX --ref $REC/baseline --show 0 >> $IC 2>&1 || echo "[$T $tt] CHECK_ERROR" >> $IC
    echo -n "[$T $tt] " >> $LI; $E $INV $L $A $D --base $REC/baseline --show 0 $IX >> $LI 2>&1 || echo "[$T $tt] CHECK_ERROR" >> $LI
  done
done
nb=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nc=$(grep -c "MALFORMED_TOTAL=" $IC)
lb=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); lc=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
NEXP=$(( $(echo $TOOLS | wc -w) * 2 ))
echo "GATES: injection arms=$nc/$NEXP malformed_sum=$nb ; layout arms=$lc/$NEXP mismatch_sum=$lb"
if [ "$nc" != $NEXP ] || [ "$nb" != 0 ] || [ "$lc" != $NEXP ] || [ "$lb" != 0 ] || grep -q CHECK_ERROR $IC $LI; then echo "GATE NON-ZERO: not scoring"; echo STOPPED_GATE; exit 4; fi
echo GATES_OK
docker info >/dev/null 2>&1 || { echo "DOCKER NOT REACHABLE: gates done, scoring skipped"; echo STOPPED_NO_DOCKER; exit 5; }
for T in $TOOLS; do cfg $T; AR=""
  for tt in t03 t05 t07; do D=$O/$tt/$A; thr=0.${tt#t0}
    step eval_${T}_${tt} $E scripts/eval_run.py --label ${L}_${T}_${A}_tcov${tt#t} --pred $D --split $L --tool $T --version $VER \
      --settings "TEXT-MATCHING SENSITIVITY arm $A at T coverage >= $thr (main 0.5); assembled from the Pass P cache of record, no model runs; images, CPU" \
      --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache $CC --note "IJDAR text-matching sensitivity; gains vs ${L}_${T}_baseline (Pass P)"
    grep -a "samples/timeouts" $LG/eval_${T}_${tt}.log | head -2
    AR="$AR ${A}@${thr}=${L}_${T}_${A}_tcov${tt#t}"
  done
  step bootstrap_$T $E scripts/bootstrap_gains.py --split $L --baseline ${L}_${T}_baseline --arms $AR --B 10000 --out results/ijdar_tcov_${L}_$T.csv
done
echo ALLDONE
