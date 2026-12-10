#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# CONTINUATION of run_tcov_sensitivity.sh SPLIT=test (assemblies + gates done; attempt 2 STOPPED_GATE on MinerU t03: 2 T_MISSING on 1 page).
# User decision 2026-12-09: exclude that ONE MinerU page from MinerU's threshold comparison at ALL thresholds (0.3/0.5/0.7), so every scored
# page passes all gates and thresholds compare on identical pages. Page name written by the checker to a git-ignored file (never printed).
# Scores all 9 (tool, threshold) arms in Docker; bootstrap B=10000 per tool (MinerU with --exclude-pages). Aggregates only.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; L=test; LG=logs/ijdar/tcov/test; A=S-T; X=cache/ijdar/excl_mineru_test_tcov.txt
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
docker info >/dev/null 2>&1 || { echo "DOCKER NOT REACHABLE"; exit 5; }
# exclusion file: pages with any malformed item in ANY MinerU threshold arm (union)
: > $X
for tt in t03 t05 t07; do ORACLE_TCOV_THR=0.${tt#t0} envs/mineru/bin/python scripts/phase2/check_injection.py $L $A preds/phase2/ijdar_tcov/$L/mineru/$tt/$A \
  --cache-p cache/mineru_test/P --cache-g cache/mineru_test/G --ref preds/phase2/mineru_test/cached_v7/baseline --show 0 --bad-pages-out $X.$tt 2>/dev/null \
  | grep -o "MALFORMED_TOTAL=[0-9]*\|bad pages written: [0-9]*" | paste -sd' ' - | sed "s/^/mineru $tt: /"; cat $X.$tt >> $X; rm $X.$tt; done
sort -u -o $X $X; echo "MinerU gate-exclusion pages (union over thresholds): $(wc -l < $X | tr -d ' ')"
for T in mineru docling marker; do AR=""
  [ $T = mineru ] && VER=3.4.0; [ $T = docling ] && VER=2.149.0; [ $T = marker ] && VER=1.8.2
  CC=cache/cdm_${T}_test
  for tt in t03 t05 t07; do D=preds/phase2/ijdar_tcov/$L/$T/$tt/$A; thr=0.${tt#t0}
    step eval_${T}_${tt} $E scripts/eval_run.py --label ${L}_${T}_${A}_tcov${tt#t} --pred $D --split $L --tool $T --version $VER \
      --settings "TEXT-MATCHING SENSITIVITY arm $A at T coverage >= $thr (main 0.5); assembled from the Pass P cache of record, no model runs; images, CPU" \
      --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache $CC --note "IJDAR text-matching sensitivity (test); gains vs ${L}_${T}_baseline (Pass P)$([ $T = mineru ] && echo '; 1 page excluded at all thresholds (injection gate at 0.3)')"
    grep -a "samples/timeouts" $LG/eval_${T}_${tt}.log | head -2
    AR="$AR ${A}@${thr}=${L}_${T}_${A}_tcov${tt#t}"
  done
  EX=""; [ $T = mineru ] && EX="--exclude-pages $X"
  step bootstrap_$T $E scripts/bootstrap_gains.py --split $L --baseline ${L}_${T}_baseline --arms $AR --B 10000 $EX --out results/ijdar_tcov_${L}_$T.csv
  grep "gate exclusions\|common set" $LG/bootstrap_$T.log | sed 's/^/  /'
done
echo ALLDONE
