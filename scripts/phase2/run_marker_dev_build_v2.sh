#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Marker DEV build v2: v1 (run_marker_dev_build.sh) STOPPED at the injection gate (dev cached sum 47). Fixes in
# marker_harness.py: verbatim tokens substituted after rendering (blockquote '> ' prefixes, convert_p dehyphenation),
# nested non-Line children kept in T blocks + line replacement by any assigned GT text box, layout sidecar taken AFTER injection; checker: doubled-$$
# = excess over ref, token-count check, tag-stripped replaced-formula attribution. Model-call caches (cache/marker/{eq32,dev}/{P,G}) and fresh
# base passes (eq/fresh/{baseline,S-LRO}, dev/fresh/{baseline,S-LRO}) are reused: base passes inject nothing, so the fixes cannot change them.
# Re-run: eq32 FRESH oracle arms (9) -> eq/fresh_v2; CACHED assembly of all 11 arms on eq32 and dev -> eq/cached_v2, dev/cached_v2; all checks;
# gates; ceiling score of dev `all` only if every gate is clean. Never concurrent with Docker scoring (Docker runs only after all Marker runs).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/marker/bin/python; E=envs/eval/bin/python; H=scripts/phase2/marker_harness.py
K=scripts/phase2/check_injection_marker.py; INV=scripts/phase2/check_layout_invariant.py; DUP=scripts/phase2/dup_nested_docling.py; CMP=scripts/phase2/compare_md.py
S=p2_mineru_dev30; O=preds/phase2/marker; C=cache/marker; LG=logs/phase2/marker/dev_v2; mkdir -p $LG
ARMS="baseline S-LRO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer"; PARMS="S-T S-F S-Tab LOO-LRO Tab-serializer"; GARMS="all LOO-T LOO-F LOO-Tab"
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
nonok(){ $E -c "import json,os;f='$1/_stats.json'
print(9999 if not os.path.exists(f) else sum(v.get('status')!='ok' for v in json.load(open(f))['pages'].values()))"; }
hrun(){ n=$1; out=$2; cap=$3; shift 3
  for att in 1 2 3 4; do if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step $n $P $H "$@"; else step ${n}_r$att $P $H "$@" --resume; fi && break; done
  k=$(nonok $out); echo "[$(date +%T)] $n non-ok=$k"
  if [ "$k" -gt "$cap" ]; then touch $out/_STOPPED_CRASH_CAP; echo "CRASH CAP EXCEEDED ($k > $cap) in $n: STOP"; echo STOPPED; exit 1; fi; }
# ---------------- A. eq32 ----------------
for A in $ARMS; do hrun eq_asm_$A $O/eq/cached_v2/$A 1 assemble $S $O/eq/cached_v2/$A --arm $A --cache-p $C/eq32/P --cache-g $C/eq32/G; done
for A in $PARMS $GARMS; do hrun eq_fresh_$A $O/eq/fresh_v2/$A 1 run $S $O/eq/fresh_v2/$A --arm $A; done
for A in baseline S-LRO; do mkdir -p $O/eq/fresh_v2; ln -sfn ../fresh/$A $O/eq/fresh_v2/$A; done   # base passes reused (no injection)
EQ=$LG/equiv.txt; : > $EQ
for A in $ARMS; do echo -n "fresh vs cached $A: " >> $EQ; $E $CMP $S $O/eq/fresh_v2/$A $O/eq/cached_v2/$A --counts-only >> $EQ; done
for A in baseline S-LRO; do echo -n "v2 vs v1 cached $A (must be identical): " >> $EQ; $E $CMP $S $O/eq/cached/$A $O/eq/cached_v2/$A --counts-only >> $EQ; done
cat $EQ
# ---------------- B. dev 251 ----------------
for A in $ARMS; do hrun dev_asm_$A $O/dev/cached_v2/$A 5 assemble dev $O/dev/cached_v2/$A --arm $A --cache-p $C/dev/P --cache-g $C/dev/G; done
for A in baseline S-LRO; do echo -n "dev fresh vs cached $A: " >> $EQ; $E $CMP dev $O/dev/fresh/$A $O/dev/cached_v2/$A --counts-only >> $EQ; done
tail -2 $EQ
# ---------------- C. checks ----------------
IC=$LG/injection_check.txt; : > $IC
for sp in "eq/fresh_v2:$S" "eq/cached_v2:$S" "dev/cached_v2:dev"; do D=${sp%%:*}; L=${sp##*:}
  for A in $PARMS; do $E $K $L $A $O/$D/$A --ref $O/$D/baseline >> $IC 2>&1 || echo "[$A] CHECK_ERROR $D" >> $IC; done
  for A in $GARMS; do $E $K $L $A $O/$D/$A --ref $O/$D/S-LRO >> $IC 2>&1 || echo "[$A] CHECK_ERROR $D" >> $IC; done; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
LI=$LG/layout_invariant.txt; : > $LI
for sp in "eq/fresh_v2:$S" "eq/cached_v2:$S" "dev/cached_v2:dev"; do D=${sp%%:*}; L=${sp##*:}
  for A in $PARMS; do $E $INV $L $A $O/$D/$A --base $O/$D/baseline >> $LI 2>&1 || echo "[$A] CHECK_ERROR $D" >> $LI; done
  for A in $GARMS; do $E $INV $L $A $O/$D/$A --base $O/$D/S-LRO >> $LI 2>&1 || echo "[$A] CHECK_ERROR $D" >> $LI; done; done
grep "LAYOUT_MISMATCH_TOTAL\|CHECK_ERROR" $LI | cut -c1-200
DU=$LG/nested_dup.txt; : > $DU; for A in all LOO-F LOO-Tab; do $E $DUP dev $O/dev/cached_v2/$A >> $DU 2>&1; done; cat $DU
echo MODELS_CHECKS_DONE
# ---------------- D. gates -> ceiling only ----------------
ninj=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nic=$(grep -c "MALFORMED_TOTAL=" $IC)
ninv=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); nli=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
gated=$(grep -c "identical 32/32\|identical 251/251" $EQ)
echo "GATES: equivalence_identical=$gated/15 injection_malformed_sum=$ninj (checks $nic/27) layout_mismatch_sum=$ninv (checks $nli/27)"
if [ "$gated" != 15 ] || [ "$ninj" != 0 ] || [ "$nic" != 27 ] || [ "$ninv" != 0 ] || [ "$nli" != 27 ] || grep -q CHECK_ERROR $IC $LI; then echo "GATE NON-ZERO: no ceiling score"; echo STOPPED_GATE; exit 4; fi
echo GATES_OK
DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if 'dropped' in k and v}) for p in json.load(open('$O/dev/cached_v2/all/_stats.json'))['pages'].values()]
print(';'.join(f'{k}={v}' for k,v in sorted(t.items())))")
step eval_all $E scripts/eval_run.py --label dev_marker_all_CEILINGCHECK --pred $O/dev/cached_v2/all --split dev --tool marker --version 1.8.2 \
  --settings "Phase2 Marker harness v2 (gate fix 1) arm all (cached, Pass G; post-processor injection, verbatim tokens; M2 GT bypass expand, M3 smallest-box tie-break); use_llm off; images, CPU" \
  --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache cache/cdm_marker_dev --dropped "$DR" \
  --note "DEV CEILING CHECK ONLY (not an oracle result; user: no Marker oracle scores until approval); compare MinerU/Docling dev all 99.78, GT-render RO floor 0.0828"
grep -a "samples/timeouts" $LG/eval_all.log | head -2
echo ALLDONE
