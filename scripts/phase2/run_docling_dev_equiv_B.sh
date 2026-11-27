#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling oracle harness, DEV ONLY, step B: finish equivalence (ref run), dev Pass P (from scratch, crash-retry), cached-vs-fresh for every arm on the
# 32-page set, all arms assembled on dev 251, injection checks (32 + dev). Default config (formula OFF). No oracle scores.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; S=p2_mineru_dev30; O=preds/phase2/docling; C=cache/docling; LG=logs/phase2/docling
ARMS="baseline S-LRO S-L S-RO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer"
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
hrun(){ n=$1; shift; for att in 1 2 3 4; do if [ $att = 1 ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break; done; }
ref_of(){ case $1 in baseline|S-T|S-F|S-Tab|LOO-LRO|Tab-serializer) echo baseline;; S-RO) echo S-RO;; S-L) echo S-L;; *) echo S-LRO;; esac; }
# 1. reference run (run_docling.py resumes from its _pages.csv; crashed page retried)
for att in 1 2 3; do step ref_run_docling_r$att $P scripts/infer/run_docling.py $S $O/eq/ref_run_docling && break; done
$E scripts/phase2/compare_md.py $S $O/eq/ref_run_docling $O/eq/P1 > $LG/equiv_ref.txt 2>&1; cat $LG/equiv_ref.txt
# 2. dev Pass P from scratch (harness with empty-filter exemption code; baseline arm unaffected)
rm -rf $O/dev/fresh/baseline $C/dev/P; hrun dev_P run dev $O/dev/fresh/baseline --arm baseline --cache $C/dev/P
# 3. cached vs fresh, every arm, 32-page set (caches from step A: eq32 P / G)
CP="--cache-p $C/eq32/P --cache-g $C/eq32/G"
for A in $ARMS; do hrun eqf_$A run $S $O/eq/fresh/$A --arm $A; hrun eqc_$A assemble $S $O/eq/cached/$A --arm $A $CP; done
: > $LG/equiv_cached_fresh.txt; for A in $ARMS; do $E scripts/phase2/compare_md.py $S $O/eq/fresh/$A $O/eq/cached/$A >> $LG/equiv_cached_fresh.txt 2>&1; done
cat $LG/equiv_cached_fresh.txt
# 4. all arms assembled on dev 251
CPD="--cache-p $C/dev/P --cache-g $C/dev/G"
for A in $ARMS; do hrun dvc_$A assemble dev $O/dev/cached/$A --arm $A $CPD; done
$E scripts/phase2/compare_md.py dev $O/dev/fresh/baseline $O/dev/cached/baseline $O/dev/fresh/S-LRO $O/dev/cached/S-LRO > $LG/equiv_dev_PG.txt 2>&1; cat $LG/equiv_dev_PG.txt
# 5. injection checks (oracle arms), 32-page set (fresh outputs) and dev (cached outputs)
IC=$LG/injection_check_dev.txt; : > $IC
for A in S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer; do R=$(ref_of $A)
  echo "== 32 $A" >> $IC; $E $K $S $A $O/eq/fresh/$A --ref $O/eq/fresh/$R >> $IC 2>&1
  echo "== dev $A" >> $IC; $E $K dev $A $O/dev/cached/$A --ref $O/dev/cached/$R >> $IC 2>&1; done
grep "MALFORMED_TOTAL" $IC | sed 's/  T_/\n      T_/' | cut -c1-220
echo BDONE
