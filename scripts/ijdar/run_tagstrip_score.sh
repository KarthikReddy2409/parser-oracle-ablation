#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# IJDAR analysis (a): score the MinerU formula-oracle arms with MinerU's appended \tag removed from injected GT formulas
# (copies made by scripts/ijdar/strip_native_tags.py in preds/phase2/mineru_<split>/tagstrip/<arm>; arms of record untouched).
# Docker CDM with the split's CDM cache; paired bootstrap B=10000 vs the Pass P baseline -> results/ijdar_tagstrip_<split>.csv, to compare
# with the gains of record (bootstrap_dev_mineru_fz.csv / bootstrap_test_mineru_v6.csv). Aggregates only. Exit 5 if Docker is unreachable.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; L=${SPLIT:-dev}; LG=logs/ijdar/tagstrip/$L; mkdir -p $LG
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
docker info >/dev/null 2>&1 || { echo "DOCKER NOT REACHABLE"; exit 5; }
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
O=preds/phase2/mineru_$L/tagstrip; CC=cache/cdm_mineru_$L; AR=""
for A in S-F S-F-anylabel all LOO-T LOO-Tab LOO-LRO; do
  [ -d $O/$A ] || { echo "missing $O/$A"; exit 1; }
  step eval_$A $E scripts/eval_run.py --label ${L}_mineru_${A}_tagstrip --pred $O/$A --split $L --tool mineru --version 3.4.0 \
    --settings "SENSITIVITY (IJDAR a): arm $A of record with MinerU's appended \\tag removed from injected GT display formulas (strip_native_tags.py); no model runs" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache $CC --note "IJDAR tag-strip sensitivity; gains vs ${L}_mineru_baseline (Pass P)"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
  AR="$AR $A=${L}_mineru_${A}_tagstrip"
done
step bootstrap $E scripts/bootstrap_gains.py --split $L --baseline ${L}_mineru_baseline --arms $AR --B 10000 --out results/ijdar_tagstrip_$L.csv
echo ALLDONE
