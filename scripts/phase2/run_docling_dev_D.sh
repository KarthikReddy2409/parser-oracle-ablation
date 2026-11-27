#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling oracle harness, DEV ONLY, step D: rule D2 = GT clusters bypass Docling's cluster-removal steps in GT-layout arms.
# Pass G must be re-run (TableFormer runs on the post-processed table clusters -> cached G table outputs are invalid). Then equivalence,
# re-assembly, injection checks, nested-duplicate counts, and ONE score: the dev all-oracle ceiling check. No other scores.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; S=p2_mineru_dev30; O=preds/phase2/docling; C=cache/docling; LG=logs/phase2/docling/D; mkdir -p $LG
GARMS="S-LRO S-L all LOO-T LOO-F LOO-Tab"; PARMS="baseline S-RO S-T S-F S-Tab LOO-LRO Tab-serializer"
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
hrun(){ n=$1; shift; for att in 1 2 3 4; do if [ $att = 1 ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break; done; }
ref_of(){ case $1 in baseline|S-T|S-F|S-Tab|LOO-LRO|Tab-serializer) echo baseline;; S-RO) echo S-RO;; S-L) echo S-L;; *) echo S-LRO;; esac; }
# 1. Pass G re-run (new caches G2)
hrun eqG2 run $S $O/eq/fresh3/S-LRO --arm S-LRO --cache $C/eq32/G2
hrun devG2 run dev $O/dev/fresh3/S-LRO --arm S-LRO --cache $C/dev/G2
# 2. fresh vs cached, GT-layout arms, 32 pages
CP="--cache-p $C/eq32/P --cache-g $C/eq32/G2"
for A in $GARMS; do [ $A = S-LRO ] || hrun eqf_$A run $S $O/eq/fresh3/$A --arm $A; hrun eqc_$A assemble $S $O/eq/cached3/$A --arm $A $CP; done
: > $LG/equiv_G.txt; for A in $GARMS; do $E scripts/phase2/compare_md.py $S $O/eq/fresh3/$A $O/eq/cached3/$A --counts-only >> $LG/equiv_G.txt 2>&1; done; cat $LG/equiv_G.txt
# 3. dev: all arms re-assembled with the D2 code; P-layout arms must be byte-identical to step C (code path unchanged for base P)
CPD="--cache-p $C/dev/P --cache-g $C/dev/G2"
for A in $PARMS $GARMS; do hrun dvc_$A assemble dev $O/dev/cached3/$A --arm $A $CPD; done
: > $LG/P_unchanged.txt; for A in $PARMS; do $E scripts/phase2/compare_md.py dev $O/dev/cached/$A $O/dev/cached3/$A --counts-only >> $LG/P_unchanged.txt 2>&1; done; cat $LG/P_unchanged.txt
$E scripts/phase2/compare_md.py dev $O/dev/fresh3/S-LRO $O/dev/cached3/S-LRO --counts-only
# 4. injection checks (GT-layout oracle arms; P-layout arms unchanged = step C results stand)
IC=$LG/injection_check.txt; : > $IC
for A in all LOO-T LOO-F LOO-Tab; do R=$(ref_of $A)
  echo "== 32 $A" >> $IC; $E $K $S $A $O/eq/fresh3/$A --ref $O/eq/fresh3/$R >> $IC 2>&1
  echo "== dev $A" >> $IC; $E $K dev $A $O/dev/cached3/$A --ref $O/dev/cached3/$R >> $IC 2>&1; done
grep "MALFORMED_TOTAL" $IC | cut -c1-300
# 5. nested-GT duplicates (before = step C outputs, after = D2)
for A in all LOO-F LOO-Tab; do $E scripts/phase2/dup_nested_docling.py dev $O/dev/cached/$A; $E scripts/phase2/dup_nested_docling.py dev $O/dev/cached3/$A; done > $LG/dups.txt 2>&1; cat $LG/dups.txt
echo MODELS_CHECKS_DONE
# 6. ceiling check only: dev all-oracle, Docker CDM; scored only if the injection check is 0 on all 8 lines
nbad=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
if [ "$nchk" = 8 ] && [ "$nbad" = 0 ]; then
  step eval_all $E scripts/eval_run.py --label dev_docling_all_D2_CEILINGCHECK --pred $O/dev/cached3/all --split dev --tool docling --version 2.149.0 \
    --settings "Phase2 Docling all-oracle (GT layout+RO, T, F, Tab), default config (formula off), D1+D2 postprocess deviations; images, CPU" --hardware "Mac arm64 10c CPU" \
    --cdm --docker --workers 4 --cdm-cache cache/cdm_docling_dev --note "DEV CEILING CHECK ONLY (user-requested), not an oracle result"
  grep -a "samples/timeouts\|Overall\|overall" $LG/eval_all.log | head -6
else echo "injection check not clean (arms=$nchk sum=$nbad): ceiling NOT scored"; fi
echo DDONE
