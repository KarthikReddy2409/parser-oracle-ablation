#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling oracle harness, DEV ONLY, step A: equivalence 1-2 on the 32-page set + dev Pass P / Pass G caches (empty-filter
# measurement). Sequential; no other heavy jobs. Default config (formula OFF).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
S=p2_mineru_dev30; O=preds/phase2/docling; C=cache/docling; LG=logs/phase2/docling; mkdir -p $LG
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
step ref_run_docling $P scripts/infer/run_docling.py $S $O/eq/ref_run_docling
step eq_P1 $P $H run $S $O/eq/P1 --arm baseline --cache $C/eq32/P
step eq_P2 $P $H run $S $O/eq/P2 --arm baseline
step eq_G  $P $H run $S $O/eq/G  --arm S-LRO --cache $C/eq32/G
{ $E scripts/phase2/compare_md.py $S $O/eq/ref_run_docling $O/eq/P1
  $E scripts/phase2/compare_md.py $S preds/full/docling $O/eq/P1
  $E scripts/phase2/compare_md.py $S $O/eq/P1 $O/eq/P2; } > $LG/equiv_A.txt 2>&1; cat $LG/equiv_A.txt
step dev_P $P $H run dev $O/dev/fresh/baseline --arm baseline --cache $C/dev/P
step dev_G $P $H run dev $O/dev/fresh/S-LRO --arm S-LRO --cache $C/dev/G
echo ADONE
