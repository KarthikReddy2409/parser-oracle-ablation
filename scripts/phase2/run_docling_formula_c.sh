#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Docling formula-ON (CodeFormulaV2 enrichment) baseline and S-F, DEV then TEST, on this Mac, with the post-injection
# item-tree sidecar and ALL gates. Supersedes the old dev formula-on numbers.
# CodeFormula outputs are now cached (docling_harness.py): S-F on TEST is ASSEMBLED from the formula-on Pass P cache; that is
# validated on DEV first (fresh S-F == assembled S-F, fresh baseline == assembled baseline; 251 pages). All-oracle formula-on = formula-off all
# by construction (formulas GT-injected after convert; verified 79/79 on dev) -> arm 'all' uses dev_doclingF_all / test_docling_all.
# LOO-F formula-on stays deferred (GPU; ~10x slower under GT layout). Never concurrent with Docker scoring: model steps finish before scoring.
# TEST GUARDRAIL: aggregates only (--show 0). Crash cap 28 (2%) on test. Logs: logs/phase2/review_r2/formula/.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py; K=scripts/phase2/check_injection_docling.py
INV=scripts/phase2/check_layout_invariant.py; CMP=scripts/phase2/compare_md.py; LG=logs/phase2/review_r2/formula; mkdir -p $LG
O=preds/phase2/docling_formula/v2; CA=cache/docling_formula; CAP=28
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
nonok(){ $E -c "import json,os;f='$1/_stats.json'
if not os.path.exists(f): print(9999, 0, 0)
else: s=json.load(open(f)); p=s['pages']; print(sum(v.get('status')!='ok' for v in p.values()) + ($2-len(p)), sum(s.get('crash_retries',{}).values()), len(p))"; }
hrun(){ n=$1; out=$2; np_=$3; shift 3; prog=""
  for att in $(seq 1 60); do
    if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step $n $P $H "$@"; else step ${n}_resume$att $P $H "$@" --resume; fi && break
    read nf cr np <<< "$(nonok $out $np_)"; if [ "$prog" = "$cr:$np" ]; then echo "[$(date +%T)] $n: no progress after attempt $att: giving up"; break; fi; prog="$cr:$np"
  done
  read nf cr np <<< "$(nonok $out $np_)"; echo "[$(date +%T)] $n: non-ok pages=$nf (incl. unprocessed=$((np_-np))) crash_retries=$cr attempts=$att"
  if [ "$np" -lt $np_ ]; then touch $out/_STOPPED_INCOMPLETE; echo "INCOMPLETE ($np/$np_) in $n: STOP"; echo STOPPED_INCOMPLETE; exit 3; fi
  nf=$((nf - (np_ - np))); if [ "$nf" -gt $CAP ]; then touch $out/_STOPPED_CRASH_CAP; echo "CRASH CAP EXCEEDED ($nf > $CAP) in $n: STOP"; echo STOPPED_CRASH_CAP; exit 1; fi; }
counts(){ $E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$1/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))"; }
gates(){ L=$1; OFFB=$2; D=$3; SH=$4; IC=$LG/${L}_injection.txt; LI=$LG/${L}_layout.txt; : > $IC; : > $LI
  $E $K $L S-F $D/S-F --ref $D/baseline --show $SH >> $IC 2>&1 || echo "[S-F] CHECK_ERROR" >> $IC
  $E $INV $L baseline-F $D/baseline --base $OFFB --show $SH >> $LI 2>&1 || echo "[baseline-F] CHECK_ERROR" >> $LI
  $E $INV $L S-F $D/S-F --base $D/baseline --show $SH >> $LI 2>&1 || echo "[S-F] CHECK_ERROR" >> $LI
  grep -o "MALFORMED_TOTAL=[0-9]*\|LAYOUT_MISMATCH_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC $LI
  nb=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nc=$(grep -c "MALFORMED_TOTAL=" $IC)
  lb=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); lc=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
  echo "GATES[$L]: injection arms=$nc malformed=$nb ; layout arms=$lc mismatch=$lb"
  if [ "$nc" != 1 ] || [ "$nb" != 0 ] || [ "$lc" != 2 ] || [ "$lb" != 0 ] || grep -q CHECK_ERROR $IC $LI; then echo "GATE NON-ZERO ($L): STOP"; echo STOPPED_GATE; exit 4; fi; }
score(){ L=$1; A=$2; D=$3; LBL=$4; CC=$5; NOTE=$6
  step eval_${L}_$A $E scripts/eval_run.py --label $LBL --pred $D --split $L --tool docling --version 2.149.0 \
    --settings "Docling SECOND config (formula enrichment ON, CodeFormulaV2) arm $A; standard pipeline, option B, verbatim fixes, item-tree sidecar; CodeFormula output cached (S-F test assembled); images, CPU" \
    --hardware "Mac arm64 10c CPU" --cdm --docker --workers 4 --cdm-cache $CC --dropped "$(counts $D)" --note "$NOTE"
  grep -a "samples/timeouts" $LG/eval_${L}_$A.log | head -2; }
# ================= DEV =================
hrun dev_P $O/dev/fresh/baseline 251 run dev $O/dev/fresh/baseline --arm baseline --formula --cache $CA/dev/P
hrun dev_SF $O/dev/fresh/S-F 251 run dev $O/dev/fresh/S-F --arm S-F --formula
for A in baseline S-F; do hrun dev_asm_$A $O/dev/cached/$A 251 assemble dev $O/dev/cached/$A --arm $A --formula --cache-p $CA/dev/P --cache-g $CA/dev/P; done
CF=$LG/dev_compare.txt; : > $CF
for A in baseline S-F; do echo -n "fresh-vs-cached $A: " >> $CF; $E $CMP dev $O/dev/fresh/$A $O/dev/cached/$A --counts-only >> $CF 2>&1; done
echo -n "new fresh baseline vs old formula-on dev baseline: " >> $CF; $E $CMP dev $O/dev/fresh/baseline preds/phase2/docling_formula/dev/baseline --counts-only >> $CF 2>&1
echo -n "new fresh S-F vs old formula-on dev S-F: " >> $CF; $E $CMP dev $O/dev/fresh/S-F preds/phase2/docling_formula/dev/S-F --counts-only >> $CF 2>&1
cat $CF
for A in baseline S-F; do grep -q "fresh-vs-cached $A: .*differ 0," $CF || { echo "DEV fresh != cached ($A): STOP"; echo STOPPED_EQUIV; exit 5; }; done
gates dev preds/phase2/docling/dev/cached7/baseline $O/dev/fresh 3
echo DEV_MODELS_GATES_OK
score dev baseline $O/dev/fresh/baseline dev_doclingF2_baseline cache/cdm_doclingF_dev "DEV formula-ON baseline v2 (item-tree sidecar, all gates); supersedes dev_doclingF_baseline"
score dev S-F $O/dev/fresh/S-F dev_doclingF2_S-F cache/cdm_doclingF_dev "DEV formula-ON S-F v2 (fresh; == assembled from formula cache 251/251); supersedes dev_doclingF_S-F"
[ -f results/bootstrap_dev_doclingF.csv.bak_before_v2 ] || cp results/bootstrap_dev_doclingF.csv results/bootstrap_dev_doclingF.csv.bak_before_v2
step bootstrap_dev $E scripts/bootstrap_gains.py --split dev --baseline dev_doclingF2_baseline --arms S-F=dev_doclingF2_S-F all=dev_doclingF_all --B 10000 --out results/bootstrap_dev_doclingF.csv
echo DEV_DONE
# ================= TEST =================
hrun test_P $O/test/fresh/baseline 1400 run test $O/test/fresh/baseline --arm baseline --formula --cache $CA/test/P
for A in baseline S-F; do hrun test_asm_$A $O/test/cached/$A 1400 assemble test $O/test/cached/$A --arm $A --formula --cache-p $CA/test/P --cache-g $CA/test/P; done
TC=$LG/test_compare.txt; echo -n "fresh-vs-cached baseline: " > $TC; $E $CMP test $O/test/fresh/baseline $O/test/cached/baseline --counts-only >> $TC 2>&1; cat $TC
grep -q "differ 0," $TC || { echo "TEST fresh != replayed baseline: STOP"; echo STOPPED_EQUIV; exit 5; }
mkdir -p $O/test/rec; rm -f $O/test/rec/baseline $O/test/rec/S-F; ln -s ../fresh/baseline $O/test/rec/baseline; ln -s ../cached/S-F $O/test/rec/S-F
gates test preds/phase2/docling_test/cached_C/baseline $O/test/rec 0
echo TEST_MODELS_GATES_OK
score test baseline $O/test/fresh/baseline test_doclingF_baseline cache/cdm_doclingF_test "TEST formula-ON baseline (Pass P, fresh, formula cache recorded)"
score test S-F $O/test/cached/S-F test_doclingF_S-F cache/cdm_doclingF_test "TEST formula-ON S-F (assembled from the formula-on Pass P cache; validated on dev)"
step bootstrap_test $E scripts/bootstrap_gains.py --split test --baseline test_doclingF_baseline --arms S-F=test_doclingF_S-F all=test_docling_all --B 10000 --out results/bootstrap_test_doclingF.csv
echo ALLDONE
