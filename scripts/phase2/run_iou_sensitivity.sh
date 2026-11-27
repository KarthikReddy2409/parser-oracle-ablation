#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# F/Tab matching-threshold sensitivity on TEST, ASSEMBLY ONLY (no model runs; Pass P caches of record).
# Main setting stays IoU 0.5 (fixed a priori). For each tool: (0) neutrality: re-assemble S-F and S-Tab with ORACLE_IOU_THR unset and require
# md byte-identical to the arms of record; (1) assemble S-F and S-Tab at 0.3 and 0.7; (2) gates (injection incl. collateral --ref, layout
# invariant vs baseline) must be 0; (3) Docker scoring with CDM cache; (4) paired bootstrap (B=10000) vs the tool's baseline.
# TEST GUARDRAIL: aggregates only (--show 0). Logs: logs/phase2/review_r2/iou/.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; INV=scripts/phase2/check_layout_invariant.py; L=test; LG=logs/phase2/review_r2/iou; mkdir -p $LG
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
cfg(){ case $1 in
  mineru)  P=envs/mineru/bin/python;  H=scripts/phase2/mineru_harness.py;  K=scripts/phase2/check_injection.py;   C=cache/mineru_test;  REC=preds/phase2/mineru_test/cached_v6
           EXTRA="--freeze-from preds/phase2/mineru_test/cached_v6/baseline"; KP=$P; KX="--cache-p $C/P --cache-g $C/G"; VER=3.4.0; CC=cache/cdm_mineru_test;;
  docling) P=envs/docling/bin/python; H=scripts/phase2/docling_harness.py; K=scripts/phase2/check_injection_docling.py; C=cache/docling_test; REC=preds/phase2/docling_test/cached_B
           EXTRA=""; KP=$E; KX=""; VER=2.149.0; CC=cache/cdm_docling_test;;
  marker)  P=envs/marker/bin/python;  H=scripts/phase2/marker_harness.py;  K=scripts/phase2/check_injection_marker.py;  C=cache/marker/test;   REC=preds/phase2/marker_test/cached_v3
           EXTRA=""; KP=$E; KX=""; VER=1.8.2; CC=cache/cdm_marker_test;;
  esac; O=preds/phase2/iou/$1; }
TOOLS=${TOOLS:-"mineru docling marker"}
# 0 + 1: assemblies
for T in $TOOLS; do cfg $T
  for A in S-F S-Tab; do
    step ${T}_neutral_$A env -u ORACLE_IOU_THR $P $H assemble $L $O/t05/$A --arm $A --cache-p $C/P --cache-g $C/G $EXTRA || { echo STOPPED; exit 1; }
    r=$($E scripts/phase2/compare_md.py $L $O/t05/$A $REC/$A --counts-only 2>&1 | tail -1); echo "neutral $T $A: $r" | tee -a $LG/neutrality.txt
    echo "$r" | grep -q "differ 0," || { echo "NEUTRALITY FAILED ($T $A): STOP"; echo STOPPED; exit 2; }
    for t in 0.3 0.7; do tt=t${t/./}
      step ${T}_${tt}_$A env ORACLE_IOU_THR=$t $P $H assemble $L $O/$tt/$A --arm $A --cache-p $C/P --cache-g $C/G $EXTRA || { echo STOPPED; exit 1; }
    done
  done
done
echo ASSEMBLY_DONE
# 2: gates
IC=$LG/injection_check.txt; LI=$LG/layout_invariant.txt; : > $IC; : > $LI
for T in $TOOLS; do cfg $T
  for tt in t03 t07; do for A in S-F S-Tab; do D=$O/$tt/$A
    echo -n "[$T $tt] " >> $IC; $KP $K $L $A $D $KX --ref $REC/baseline --show 0 >> $IC 2>&1 || echo "[$T $tt $A] CHECK_ERROR" >> $IC
    echo -n "[$T $tt] " >> $LI; $E $INV $L $A $D --base $REC/baseline --show 0 >> $LI 2>&1 || echo "[$T $tt $A] CHECK_ERROR" >> $LI
  done; done
done
nb=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nc=$(grep -c "MALFORMED_TOTAL=" $IC)
lb=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); lc=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
NEXP=$(( $(echo $TOOLS | wc -w) * 4 ))
echo "GATES: injection arms=$nc/$NEXP malformed_sum=$nb ; layout arms=$lc/$NEXP mismatch_sum=$lb"
if [ "$nc" != $NEXP ] || [ "$nb" != 0 ] || [ "$lc" != $NEXP ] || [ "$lb" != 0 ] || grep -q CHECK_ERROR $IC $LI; then echo "GATE NON-ZERO: not scoring"; echo STOPPED_GATE; exit 4; fi
echo GATES_OK
# 3: scoring (Docker, CDM cache), 4: bootstrap
for T in $TOOLS; do cfg $T; AR=""
  for tt in t03 t07; do for A in S-F S-Tab; do D=$O/$tt/$A; thr=0.${tt#t0}
    DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$D/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
    step eval_${T}_${tt}_$A $E scripts/eval_run.py --label test_${T}_${A}_iou${tt#t} --pred $D --split test --tool $T --version $VER \
      --settings "IoU-threshold SENSITIVITY arm $A at F/Tab matching IoU>=$thr (main setting 0.5); assembled from the Pass P cache of record, no model runs; images, CPU" \
      --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache $CC --dropped "$DR" --note "TEST sensitivity (review round 1 D22); gains vs test_${T}_baseline (Pass P)"
    grep -a "samples/timeouts" $LG/eval_${T}_${tt}_$A.log | head -2
    AR="$AR ${A}@${thr}=test_${T}_${A}_iou${tt#t}"
  done; done
  step bootstrap_$T $E scripts/bootstrap_gains.py --split test --baseline test_${T}_baseline --arms $AR --B 10000 --out results/bootstrap_test_iou_$T.csv
done
echo ALLDONE
