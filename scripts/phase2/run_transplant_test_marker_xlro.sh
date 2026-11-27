#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Marker X-LRO TEST MODEL RUN ONLY. MinerU 3.4.0 Pass P test predictions
# (data/transplant/mineru_P_test.json, scripts/phase2/mineru_source.py) replace Marker's layout + order
# (harness arm S-LRO, fresh run, recorded as pass X). NO assembly of other arms, NO gates, NO scoring here (separate step).
# Test hygiene: this driver prints AGGREGATES ONLY (page-status counts); per-page logs are not to be read.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; PM=envs/marker/bin/python; HM=scripts/phase2/marker_harness.py
LG=logs/phase2/transplant/test; T=preds/phase2/transplant/marker/test; CX=cache/transplant/marker/test/X; mkdir -p $LG $T
SRC=$PWD/data/transplant/mineru_P_test.json
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
S(){ ORACLE_SOURCE_JSON=$SRC "$@"; }
out=$T/fresh_S-LRO
for att in 1 2 3 4 5 6; do
  if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step marker_fresh_X-LRO S $PM $HM run test $out --arm S-LRO --cache $CX && break
  else step marker_fresh_X-LRO_r$att S $PM $HM run test $out --arm S-LRO --cache $CX --resume && break; fi
done
$E -c "import json,collections;p=json.load(open('$out/_stats.json'))['pages'];print('marker X-LRO test pages',len(p),dict(collections.Counter(v['status'] for v in p.values())))"
echo MODEL_RUN_DONE
