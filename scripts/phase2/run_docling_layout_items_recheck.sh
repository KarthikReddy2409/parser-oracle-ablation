#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling POST-INJECTION layout-invariant re-check. Old sidecar = post-processed CLUSTERS (written after inject() in time, but
# injection writes into the DoclingDocument items, which the old sidecar did not record). New sidecar section "items" = final item tree after
# injection (checker gates on "items"). ASSEMBLY ONLY (cached model outputs, no model runs),
# DEFAULT config (formula off), dev + test. md must be byte-identical to the outputs of record (dev cached6, test cached_B); then the same 10
# invariant checks as of record (P arms vs baseline, GT-layout oracle arms vs S-LRO). TEST: aggregates only (--show 0).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
INV=scripts/phase2/check_layout_invariant.py; CMP=scripts/phase2/compare_md.py; LG=logs/phase2/docling/items_recheck; mkdir -p $LG
ARMS="baseline S-LRO S-L S-RO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer"
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
nst(){ $E -c "import json,os;f='$1/_stats.json'
if not os.path.exists(f): print(0, 0)
else: s=json.load(open(f)); print(len(s['pages']), sum(s.get('crash_retries',{}).values()))"; }
hrun(){ n=$1; out=$2; N=$3; shift 3; prog=""   # resume after intermittent SIGSEGV (known Docling/onnxruntime flake), stop if no progress
  for att in $(seq 1 60); do
    if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step $n $P $H "$@"; else step ${n}_r$att $P $H "$@" --resume; fi && break
    read np cr <<< "$(nst $out)"; if [ "$prog" = "$np:$cr" ]; then echo "[$(date +%T)] $n: no progress: STOP"; echo STOPPED; exit 3; fi; prog="$np:$cr"
  done
  read np cr <<< "$(nst $out)"; [ "$np" -lt "$N" ] && { echo "INCOMPLETE $n ($np/$N): STOP"; echo STOPPED; exit 3; }; echo "[$(date +%T)] $n processed=$np crash_retries=$cr"; }
run_split(){ L=$1; N=$2; OUT=$3; REC=$4; CP="$5"; SHOW=$6; T=$LG/$L.txt; : > $T
  for A in $ARMS; do hrun ${L}_asm_$A $OUT/$A $N assemble $L $OUT/$A --arm $A $CP; done
  for A in $ARMS; do echo -n "md vs record $A: " >> $T; $E $CMP $L $REC/$A $OUT/$A --counts-only >> $T 2>&1; done
  for A in S-RO S-T S-F S-Tab LOO-LRO Tab-serializer; do $E $INV $L $A $OUT/$A --base $OUT/baseline --show $SHOW >> $T 2>&1 || echo "[$A] CHECK_ERROR" >> $T; done
  for A in all LOO-T LOO-F LOO-Tab; do $E $INV $L $A $OUT/$A --base $OUT/S-LRO --show $SHOW >> $T 2>&1 || echo "[$A] CHECK_ERROR" >> $T; done
  grep "md vs record\|LAYOUT_MISMATCH_TOTAL\|missing in arm\|extra in arm\|CHECK_ERROR" $T | cut -c1-260; }
run_split dev 251 preds/phase2/docling/dev/cached7 preds/phase2/docling/dev/cached6 "--cache-p cache/docling/dev/P --cache-g cache/docling/dev/G2" 3
run_split test 1400 preds/phase2/docling_test/cached_C preds/phase2/docling_test/cached_B "--cache-p cache/docling_test/P --cache-g cache/docling_test/G" 0
echo ITEMS_RECHECK_DONE
