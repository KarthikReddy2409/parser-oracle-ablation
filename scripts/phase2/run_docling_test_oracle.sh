#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling 2.149.0 TEST oracle matrix, DEFAULT config (formula enrichment off). Same protocol as MinerU test:
#  fresh passes P (baseline, --cache P) and G (S-LRO, --cache G; D2 bypass), fresh S-T and LOO-LRO (P-layout T arms, scored fresh as for MinerU);
#  every other arm assembled from the caches; fresh vs cached counts-only (baseline, S-LRO, S-T, LOO-LRO); injection gate (aggregates only,
#  --show 0) on the 9 oracle arms, MALFORMED_TOTAL must be 0; Docker scoring with CDM cache; paired page bootstrap vs Pass P.
# Crash handling: intermittent SIGSEGV -> resume with per-page retries (harness: 3rd crash on a page = logged failure). CRASH CAP: >28 non-ok pages (2%)
# in any step -> stop. TEST GUARDRAIL: aggregates only, no per-page inspection.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; L=test; O=preds/phase2/docling_test; C=cache/docling_test; LG=logs/phase2/docling/test; CC=cache/cdm_docling_test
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
hrun passP $O/fresh/baseline run $L $O/fresh/baseline --arm baseline --cache $C/P
hrun passG $O/fresh/S-LRO run $L $O/fresh/S-LRO --arm S-LRO --cache $C/G
hrun fresh_S-T $O/fresh/S-T run $L $O/fresh/S-T --arm S-T
hrun fresh_LOO-LRO $O/fresh/LOO-LRO run $L $O/fresh/LOO-LRO --arm LOO-LRO
# 2. assemble all arms from the caches
for A in baseline S-LRO S-L S-RO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer; do hrun asm_$A $O/cached/$A assemble $L $O/cached/$A --arm $A $CP; done
: > $LG/compare.txt; for A in baseline S-LRO S-T LOO-LRO; do $E scripts/phase2/compare_md.py $L $O/fresh/$A $O/cached/$A --counts-only >> $LG/compare.txt 2>&1; done; cat $LG/compare.txt
echo MODELS_DONE
# arm:dir of record (fresh for the 4 fresh arms, as MinerU; cached otherwise)
SPECS="baseline:fresh S-LRO:fresh S-T:fresh LOO-LRO:fresh S-L:cached S-RO:cached S-F:cached S-Tab:cached all:cached LOO-T:cached LOO-F:cached LOO-Tab:cached Tab-serializer:cached"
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
echo CHECKDONE
# 4. score (Docker, CDM cache)
for s in $SPECS; do A=${s%%:*}; D=$(dir_of $A)
  DR=$($E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$D/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))")
  LL=$($E -c "import json;print(sum(p.get('oracle',{}).get('lost_to_layout_label',0) for p in json.load(open('$D/_stats.json'))['pages'].values()))")
  case $A in baseline) KIND="Pass P baseline";; S-L|S-RO) KIND="SECONDARY arm";; Tab-serializer) KIND="DIAGNOSTIC arm";; *) KIND="MAIN arm";; esac
  step eval_$A $E scripts/eval_run.py --label test_docling_$A --pred $D --split test --tool docling --version 2.149.0 \
    --settings "Phase2 Docling oracle $KIND $A (${s##*:}); default config (formula enrichment off), standard pipeline, D1+D2 postprocess deviations, verbatim fixes; images, CPU" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache $CC --dropped "$DR" --lost-layout "T=$LL" \
    --note "TEST final result (Docling default config); gains vs test_docling_baseline (Pass P)"
  grep -a "samples/timeouts" $LG/eval_$A.log | head -2
done
AR=""; for s in $SPECS; do A=${s%%:*}; [ $A = baseline ] || AR="$AR $A=test_docling_$A"; done
step bootstrap $E scripts/bootstrap_gains.py --split test --baseline test_docling_baseline --arms $AR --out results/bootstrap_test_docling.csv
cat $LG/bootstrap.log
echo ALLDONE
