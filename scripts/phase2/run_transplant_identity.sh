#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Transplant ADAPTER IDENTITY TEST (DEV): the harnesses with ORACLE_SOURCE_JSON = a byte copy of the official OmniDocBench.json must reproduce
# the existing oracle outputs exactly (md, layout sidecars, oracle counters), for every arm the transplants use. Assembly only (no model runs).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; LG=logs/phase2/transplant/identity; O=preds/phase2/transplant/identity; mkdir -p $LG
export ORACLE_SOURCE_JSON=$PWD/data/transplant/identity_gt_copy.json
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; }
R=$LG/result.txt; : > $R
for A in S-Tab S-F S-LRO LOO-T; do
  step docling_$A envs/docling/bin/python scripts/phase2/docling_harness.py assemble dev $O/docling/$A --arm $A --cache-p cache/docling/dev/P --cache-g cache/docling/dev/G2
  echo -n "docling $A md: " >> $R; $E scripts/phase2/compare_md.py dev preds/phase2/docling/dev/cached7/$A $O/docling/$A --counts-only >> $R
  echo -n "docling $A side: " >> $R; $E scripts/phase2/compare_sidecars.py dev preds/phase2/docling/dev/cached7/$A $O/docling/$A >> $R
done
step doclingF_S-F envs/docling/bin/python scripts/phase2/docling_harness.py assemble dev $O/doclingF/S-F --arm S-F --formula --cache-p cache/docling_formula/dev/P --cache-g cache/docling_formula/dev/P
echo -n "doclingF S-F md: " >> $R; $E scripts/phase2/compare_md.py dev preds/phase2/docling_formula/v2/dev/cached/S-F $O/doclingF/S-F --counts-only >> $R
echo -n "doclingF S-F side: " >> $R; $E scripts/phase2/compare_sidecars.py dev preds/phase2/docling_formula/v2/dev/cached/S-F $O/doclingF/S-F >> $R
for A in S-Tab S-F S-LRO LOO-T; do
  step marker_$A envs/marker/bin/python scripts/phase2/marker_harness.py assemble dev $O/marker/$A --arm $A --cache-p cache/marker/dev/P --cache-g cache/marker/dev/G
  echo -n "marker $A md: " >> $R; $E scripts/phase2/compare_md.py dev preds/phase2/marker/dev/cached_v3/$A $O/marker/$A --counts-only >> $R
  echo -n "marker $A side: " >> $R; $E scripts/phase2/compare_sidecars.py dev preds/phase2/marker/dev/cached_v3/$A $O/marker/$A >> $R
done
cat $R; echo IDENTITY_DONE
