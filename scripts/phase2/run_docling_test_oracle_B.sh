#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling 2.149.0 TEST oracle matrix, OPTION B, DEFAULT config (formula off). Supersedes the never-run v2 driver.
#  = v2 (shared defect rule, pipe-table classifier) with the D1 exemption DROPPED (option B): P-layout T arms run Docling's postprocess unchanged;
#  GT text whose raw target cluster did not survive the cleanup is counted lost_to_layout_cleanup (_empty_filter / _other). D2 kept.
#  Layout invariant gate: predicted-layout arms vs baseline (6) + GT-layout oracle arms vs S-LRO (4) = 10 arms.
#  Verified on DEV first (logs/phase2/docling/B/). Reused from v1: fresh Pass P (baseline) and Pass G (S-LRO) + caches.
#  Fresh: S-T, LOO-LRO (-> fresh_B). Re-assembled: all 13 arms (-> cached_B). Crash cap 28 (processed non-ok only). TEST GUARDRAIL: aggregates only.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; L=test; O=preds/phase2/docling_test; C=cache/docling_test; LG=logs/phase2/docling/test_B; CC=cache/cdm_docling_test
mkdir -p $LG; CAP=28
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
nonok(){ $E -c "import json,os;f='$1/_stats.json'
if not os.path.exists(f): print(9999, 0, 0)
else: s=json.load(open(f)); p=s['pages']; print(sum(v.get('status')!='ok' for v in p.values()) + (1400-len(p)), sum(s.get('crash_retries',{}).values()), len(p))"; }
hrun(){ n=$1; out=$2; shift 2; prog=""
  for att in $(seq 1 60); do
    if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break
    read nf cr np <<< "$(nonok $out)"   # no progress (no new page, no new crash retry) -> not a page crash: stop retrying
    if [ "$prog" = "$cr:$np" ]; then echo "[$(date +%T)] $n: no progress after attempt $att: giving up"; break; fi; prog="$cr:$np"
  done
  read nf cr np <<< "$(nonok $out)"; echo "[$(date +%T)] $n: non-ok pages=$nf (incl. unprocessed=$((1400-np))) crash_retries=$cr attempts=$att"
  # the cap counts processed non-ok pages only; unprocessed pages after giving up = separate stop
  if [ "$np" -lt 1400 ]; then touch $out/_STOPPED_INCOMPLETE; echo "INCOMPLETE ($np/1400 processed) in $n: STOP"; echo STOPPED_INCOMPLETE; exit 3; fi
  nf=$((nf - (1400 - np)))
  if [ "$nf" -gt $CAP ]; then touch $out/_STOPPED_CRASH_CAP; echo "CRASH CAP EXCEEDED ($nf > $CAP) in $n: STOP"; echo STOPPED_CRASH_CAP; exit 1; fi; }
CP="--cache-p $C/P --cache-g $C/G"
# 1. fresh model passes
hrun fresh_S-T $O/fresh_B/S-T run $L $O/fresh_B/S-T --arm S-T
hrun fresh_LOO-LRO $O/fresh_B/LOO-LRO run $L $O/fresh_B/LOO-LRO --arm LOO-LRO
# 2. assemble all arms from the caches
for A in baseline S-LRO S-L S-RO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer; do hrun asm_$A $O/cached_B/$A assemble $L $O/cached_B/$A --arm $A $CP; done
: > $LG/compare.txt
for s in baseline:fresh S-LRO:fresh S-T:fresh_B LOO-LRO:fresh_B; do A=${s%%:*}; echo -n "fresh-vs-cached $A: " >> $LG/compare.txt; $E scripts/phase2/compare_md.py $L $O/${s##*:}/$A $O/cached_B/$A --counts-only >> $LG/compare.txt 2>&1; done
for A in baseline S-LRO S-L S-RO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer; do echo -n "v1-vs-B cached $A: " >> $LG/compare.txt; $E scripts/phase2/compare_md.py $L $O/cached/$A $O/cached_B/$A --counts-only >> $LG/compare.txt 2>&1; done
cat $LG/compare.txt
echo MODELS_DONE
# arm:dir of record (fresh for the 4 fresh arms, as MinerU; cached otherwise)
SPECS="baseline:fresh S-LRO:fresh S-T:fresh_B LOO-LRO:fresh_B S-L:cached_B S-RO:cached_B S-F:cached_B S-Tab:cached_B all:cached_B LOO-T:cached_B LOO-F:cached_B LOO-Tab:cached_B Tab-serializer:cached_B"
dir_of(){ for s in $SPECS; do [ ${s%%:*} = $1 ] && echo $O/${s##*:}/$1; done; }
ref_of(){ case $1 in baseline|S-T|S-F|S-Tab|LOO-LRO|Tab-serializer) dir_of baseline;; S-RO) dir_of S-RO;; S-L) dir_of S-L;; *) dir_of S-LRO;; esac; }
# 3. injection gate
IC=$LG/injection_check.txt; : > $IC
for A in S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer; do
  $E $K $L $A $(dir_of $A) --ref $(ref_of $A) --show 0 >> $IC 2>&1 || echo "[$A] CHECK_ERROR rc=$?" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
nbad=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nchk=$(grep -c "MALFORMED_TOTAL=" $IC)
echo "injection check: arms=$nchk malformed_sum=$nbad"
if [ "$nchk" != 9 ] || [ "$nbad" != 0 ] || grep -q CHECK_ERROR $IC; then echo "INJECTION GATE FAILED: not scoring"; echo STOPPED_GATE; exit 2; fi
# 3b. LAYOUT INVARIANT gate: predicted-layout arms vs the baseline's post-cleanup layout (sidecars). The v1 fresh baseline
#     has no sidecars -> base = cached_B/baseline (fresh == cached checked above). Exempt (D1) clusters listed/counted, not mismatches.
LI=$LG/layout_invariant.txt; : > $LI
for A in S-RO S-T S-F S-Tab LOO-LRO Tab-serializer; do $E scripts/phase2/check_layout_invariant.py $L $A $(dir_of $A) --base $O/cached_B/baseline --show 0 >> $LI 2>&1 || echo "[$A] CHECK_ERROR" >> $LI; done
for A in all LOO-T LOO-F LOO-Tab; do $E scripts/phase2/check_layout_invariant.py $L $A $(dir_of $A) --base $O/cached_B/S-LRO --show 0 >> $LI 2>&1 || echo "[$A] CHECK_ERROR" >> $LI; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  LAYOUT_MISMATCH_TOTAL=[0-9]*\|CHECK_ERROR.*" $LI
lbad=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); lchk=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
echo "layout invariant: arms=$lchk mismatch_sum=$lbad"
if [ "$lchk" != 10 ] || [ "$lbad" != 0 ] || grep -q CHECK_ERROR $LI; then echo "LAYOUT INVARIANT GATE FAILED: not scoring"; echo STOPPED_LAYOUT_GATE; exit 4; fi
echo CHECKDONE
# 4. score (Docker, CDM cache)
for s in $SPECS; do A=${s%%:*}; D=$(dir_of $A)
  DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$D/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))")
  LL=$($E -c "
import json;ps=json.load(open('$D/_stats.json'))['pages'].values();g=lambda k:sum(p.get('oracle',{}).get(k,0) for p in ps)
print(f\"T={g('lost_to_layout_label')};cleanup={g('lost_to_layout_cleanup')}(empty_filter={g('lost_to_layout_cleanup_empty_filter')};other={g('lost_to_layout_cleanup_other')})\")")
  case $A in baseline) KIND="Pass P baseline";; S-L|S-RO) KIND="SECONDARY arm";; Tab-serializer) KIND="DIAGNOSTIC arm";; *) KIND="MAIN arm";; esac
  step eval_$A $E scripts/eval_run.py --label test_docling_$A --pred $D --split test --tool docling --version 2.149.0 \
    --settings "Phase2 Docling oracle $KIND $A (${s##*:}); default config (formula enrichment off), standard pipeline, OPTION B (D1 dropped, D2 kept), verbatim fixes, shared defect rule; images, CPU" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache $CC --dropped "$DR" --lost-layout "$LL" \
    --note "TEST final result (Docling default config); gains vs test_docling_baseline (Pass P)"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
done
AR=""; for s in $SPECS; do A=${s%%:*}; [ $A = baseline ] || AR="$AR $A=test_docling_$A"; done
step bootstrap $E scripts/bootstrap_gains.py --split test --baseline test_docling_baseline --arms $AR --out results/bootstrap_test_docling.csv
cat $LG/bootstrap.log
echo ALLDONE
