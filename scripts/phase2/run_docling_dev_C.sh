#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling oracle harness, DEV ONLY, step C: after fixes (footnote verbatim, L_lost_ids, checker placeholder class). No oracle scores.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; S=p2_mineru_dev30; O=preds/phase2/docling; C=cache/docling; LG=logs/phase2/docling/C; mkdir -p $LG
ARMS="baseline S-LRO S-L S-RO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer"; TARMS="S-T all LOO-LRO LOO-F LOO-Tab"
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
hrun(){ n=$1; shift; for att in 1 2 3 4; do if [ $att = 1 ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break; done; }
ref_of(){ case $1 in baseline|S-T|S-F|S-Tab|LOO-LRO|Tab-serializer) echo baseline;; S-RO) echo S-RO;; S-L) echo S-L;; *) echo S-LRO;; esac; }
[ -d $O/dev/cached_v1 ] || mv $O/dev/cached $O/dev/cached_v1
CPD="--cache-p $C/dev/P --cache-g $C/dev/G"
for A in $ARMS; do hrun dvc_$A assemble dev $O/dev/cached/$A --arm $A $CPD; done
: > $LG/v1_vs_v2.txt; for A in $ARMS; do $E scripts/phase2/compare_md.py dev $O/dev/cached_v1/$A $O/dev/cached/$A --counts-only >> $LG/v1_vs_v2.txt 2>&1; done; cat $LG/v1_vs_v2.txt
CP="--cache-p $C/eq32/P --cache-g $C/eq32/G"
for A in $TARMS; do hrun eqf_$A run $S $O/eq/fresh2/$A --arm $A; hrun eqc_$A assemble $S $O/eq/cached2/$A --arm $A $CP; done
: > $LG/equiv_T.txt; for A in $TARMS; do $E scripts/phase2/compare_md.py $S $O/eq/fresh2/$A $O/eq/cached2/$A --counts-only >> $LG/equiv_T.txt 2>&1; done; cat $LG/equiv_T.txt
IC=$LG/injection_check.txt; : > $IC
for A in S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer; do R=$(ref_of $A)
  case " $TARMS " in *" $A "*) D32=$O/eq/fresh2;; *) D32=$O/eq/fresh;; esac
  echo "== 32 $A" >> $IC; $E $K $S $A $D32/$A --ref $O/eq/fresh/$R >> $IC 2>&1
  echo "== dev $A" >> $IC; $E $K dev $A $O/dev/cached/$A --ref $O/dev/cached/$R >> $IC 2>&1; done
grep "MALFORMED_TOTAL" $IC | cut -c1-260
echo CDONE
