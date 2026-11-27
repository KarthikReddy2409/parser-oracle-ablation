#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Pre-registered protocol, step 3: TEST transplant chain, strictly sequential, started after the Marker X-LRO test
# model run (run_transplant_test_marker_xlro.sh) has exited. = run_transplant_dev.sh with dev -> test, EXCEPT (as frozen in s.3):
#   - mutation tests are dev-only (not re-run); crash cap 28 (2%) on every fresh run; equivalence (fresh X-LRO == assembled X-LRO) is required
#     on all pages ok in both (differ 0; missing = non-ok pages, reported); test references = outputs of record with post-injection sidecars
#     (Marker cached_v3, Docling cached_C (item tree), Docling formula-on v2 fresh baseline).
#   - Test hygiene: aggregates only (--show 0, --counts-only); no per-page output is printed or read.
# Any gate non-zero -> STOP before scoring (exit 4). Scoring: official evaluator in Docker + CDM cache, vs official GT (no ORACLE_SOURCE_JSON).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; PD=envs/docling/bin/python; PM=envs/marker/bin/python; HD=scripts/phase2/docling_harness.py; HM=scripts/phase2/marker_harness.py
LG=logs/phase2/transplant/test; T=preds/phase2/transplant; CX=cache/transplant; CAP=28; NP=1400
mkdir -p $LG $T/docling/test $T/doclingF/test $T/marker/test
SRC=$PWD/data/transplant/mineru_P_test.json
SHA=d238dcaea5debf626403bc14bdbad02606ee0d124124d95051c685d4ec04c659
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
S(){ ORACLE_SOURCE_JSON=$SRC "$@"; }
status(){ $E -c "import json,collections,os;f='$1/_stats.json'
if not os.path.exists(f): print('NO_STATS 9999 0')
else: p=json.load(open(f))['pages'];c=collections.Counter(v.get('status') for v in p.values());print(dict(c), sum(n for s,n in c.items() if s!='ok')+($NP-len(p)), len(p))"; }
cap(){ read -r d nf np <<< "$(status $1 | awk '{print "x", $(NF-1), $NF}')"; echo "[$(date +%T)] $2 status: $(status $1 | sed 's/ [0-9]* [0-9]*$//') non-ok=$nf processed=$np"
  if [ "$np" -lt $NP ]; then echo "INCOMPLETE ($np/$NP) in $2: STOP"; echo STOPPED_INCOMPLETE; exit 3; fi
  if [ "$nf" -gt $CAP ]; then touch $1/_STOPPED_CRASH_CAP; echo "CRASH CAP EXCEEDED ($nf > $CAP) in $2: STOP"; echo STOPPED_CRASH_CAP; exit 1; fi; }
echo "[$(date +%T)] waiting for the Marker X-LRO test model run to exit"
while pgrep -f "run_transplant_test_marker_xlro.sh" > /dev/null; do sleep 300; done
grep -q MODEL_RUN_DONE logs/phase2/transplant/test_marker_xlro_driver.log || { echo "Marker driver ended without MODEL_RUN_DONE: STOP"; echo STOPPED_MARKER; exit 3; }
echo "$SHA  data/transplant/mineru_P_test.json" | shasum -a 256 -c - || { echo "SOURCE HASH MISMATCH: STOP"; echo STOPPED_SOURCE; exit 6; }
cap $T/marker/test/fresh_S-LRO marker_fresh_X-LRO
# references of record (checkers expect <dir>/baseline)
ln -sfn $PWD/preds/phase2/docling_test/cached_C/baseline $T/docling/test/baseline
ln -sfn $PWD/preds/phase2/docling_formula/v2/test/fresh/baseline $T/doclingF/test/baseline
ln -sfn $PWD/preds/phase2/marker_test/cached_v3/baseline $T/marker/test/baseline
# 1. Docling X-LRO fresh (pass X) - only now, Marker has exited
# (Docling SIGSEGVs kill the process; the harness persists crash_retries and fails a page after 3 crashes -> resume until done or no progress)
out=$T/docling/test/fresh_S-LRO; prog=""
for att in $(seq 1 60); do
  if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step docling_fresh_X-LRO S $PD $HD run test $out --arm S-LRO --cache $CX/docling/test/X && break
  else step docling_fresh_X-LRO_r$att S $PD $HD run test $out --arm S-LRO --cache $CX/docling/test/X --resume && break; fi
  p=$($E -c "import json,os;f='$out/_stats.json';s=json.load(open(f)) if os.path.exists(f) else {};print(len(s.get('pages',{})), sum(s.get('crash_retries',{}).values()))")
  [ "$p" = "$prog" ] && { echo "[$(date +%T)] docling_fresh_X-LRO: no progress after attempt $att: giving up"; break; }; prog=$p
done
cap $T/docling/test/fresh_S-LRO docling_fresh_X-LRO
# 2. assemblies (no model calls)
for A in S-Tab S-F; do step docling_$A S $PD $HD assemble test $T/docling/test/$A --arm $A --cache-p cache/docling_test/P --cache-g cache/docling_test/G; done
step doclingF_S-F S $PD $HD assemble test $T/doclingF/test/S-F --arm S-F --formula --cache-p cache/docling_formula/test/P --cache-g cache/docling_formula/test/P
for A in S-Tab S-F; do step marker_$A S $PM $HM assemble test $T/marker/test/$A --arm $A --cache-p cache/marker/test/P --cache-g cache/marker/test/G; done
for A in S-LRO LOO-T; do
  step docling_asm_$A S $PD $HD assemble test $T/docling/test/$A --arm $A --cache-p cache/docling_test/P --cache-g $CX/docling/test/X
  step marker_asm_$A S $PM $HM assemble test $T/marker/test/$A --arm $A --cache-p cache/marker/test/P --cache-g $CX/marker/test/X
done
for d in docling/test/S-Tab docling/test/S-F doclingF/test/S-F marker/test/S-Tab marker/test/S-F docling/test/S-LRO docling/test/LOO-T marker/test/S-LRO marker/test/LOO-T; do
  echo "[assembled $d] $(status $T/$d | sed 's/ [0-9]* [0-9]*$//')"; done
echo MODELS_DONE
# 3. gates (s.3; aggregates only)
EQ=$LG/equivalence.txt; : > $EQ
for H in docling marker; do echo -n "$H fresh X-LRO vs assembled X-LRO: " >> $EQ; $E scripts/phase2/compare_md.py test $T/$H/test/fresh_S-LRO $T/$H/test/S-LRO --counts-only >> $EQ 2>&1
  echo -n "$H fresh vs assembled sidecars/counters: " >> $EQ; $E scripts/phase2/compare_sidecars.py test $T/$H/test/fresh_S-LRO $T/$H/test/S-LRO >> $EQ 2>&1; done
cat $EQ
IC=$LG/injection_check.txt; : > $IC
for A in S-Tab S-F; do S $E scripts/phase2/check_injection_docling.py test $A $T/docling/test/$A --ref $T/docling/test/baseline --show 0 >> $IC 2>&1 || echo "[docling $A] CHECK_ERROR" >> $IC; done
S $E scripts/phase2/check_injection_docling.py test LOO-T $T/docling/test/LOO-T --ref $T/docling/test/S-LRO --show 0 >> $IC 2>&1 || echo "[docling LOO-T] CHECK_ERROR" >> $IC
S $E scripts/phase2/check_injection_docling.py test S-F $T/doclingF/test/S-F --ref $T/doclingF/test/baseline --show 0 >> $IC 2>&1 || echo "[doclingF S-F] CHECK_ERROR" >> $IC
for A in S-Tab S-F; do S $E scripts/phase2/check_injection_marker.py test $A $T/marker/test/$A --ref $T/marker/test/baseline --show 0 >> $IC 2>&1 || echo "[marker $A] CHECK_ERROR" >> $IC; done
S $E scripts/phase2/check_injection_marker.py test LOO-T $T/marker/test/LOO-T --ref $T/marker/test/S-LRO --show 0 >> $IC 2>&1 || echo "[marker LOO-T] CHECK_ERROR" >> $IC
LI=$LG/layout_invariant.txt; : > $LI
for H in docling marker; do
  for A in S-Tab S-F; do $E scripts/phase2/check_layout_invariant.py test $A $T/$H/test/$A --base $T/$H/test/baseline --show 0 >> $LI 2>&1 || echo "[$H $A] CHECK_ERROR" >> $LI; done
  $E scripts/phase2/check_layout_invariant.py test LOO-T $T/$H/test/LOO-T --base $T/$H/test/S-LRO --show 0 >> $LI 2>&1 || echo "[$H LOO-T] CHECK_ERROR" >> $LI; done
$E scripts/phase2/check_layout_invariant.py test S-F $T/doclingF/test/S-F --base $T/doclingF/test/baseline --show 0 >> $LI 2>&1 || echo "[doclingF S-F] CHECK_ERROR" >> $LI
DU=$LG/nested_dup.txt; : > $DU; for H in docling marker; do echo "== $H X-LROFTab" >> $DU; S $E scripts/phase2/dup_nested_docling.py test $T/$H/test/LOO-T --show 0 >> $DU 2>&1; done
CV=$LG/coverage.txt; : > $CV
for H in docling doclingF marker; do for A in S-Tab S-F S-LRO LOO-T; do [ -d $T/$H/test/$A ] && S $E scripts/phase2/transplant_coverage.py test $T/$H/test/$A >> $CV 2>&1; done; done
grep -h "MALFORMED_TOTAL=\|CHECK_ERROR" $IC | cut -c1-200; grep -h "LAYOUT_MISMATCH_TOTAL=\|CHECK_ERROR" $LI | cut -c1-200
nb=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nc=$(grep -c "MALFORMED_TOTAL=" $IC)
lb=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); lc=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
eqok=$(grep -c "X-LRO: .*differ 0, missing" $EQ); sideok=$(grep -c "sidecars identical [0-9]* differ 0 missing [0-9]* | counters+status identical [0-9]* differ 0 " $EQ)
echo "GATES: injection arms=$nc malformed=$nb ; layout arms=$lc mismatch=$lb ; equivalence md ok=$eqok/2 sidecars+counters ok=$sideok/2 ; mutation = dev-only (s.3.4)"
if [ "$nc" != 7 ] || [ "$nb" != 0 ] || [ "$lc" != 7 ] || [ "$lb" != 0 ] || [ "$eqok" != 2 ] || [ "$sideok" != 2 ] || grep -q CHECK_ERROR $IC $LI; then
  echo "GATE NON-ZERO: STOP (not scoring)"; echo STOPPED_GATE; exit 4; fi
echo GATES_OK
# 4. score (Docker, CDM cache); no model runs from here on
docker info > /dev/null 2>&1 || { echo "Docker daemon not reachable: STOP before scoring"; echo STOPPED_DOCKER; exit 7; }
dropped(){ $E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$1/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))"; }
score(){ lbl=$1; d=$2; tool=$3; ver=$4; cc=$5; set_=$6; note=$7
  step eval_$lbl $E scripts/eval_run.py --label $lbl --pred $d --split test --tool $tool --version $ver --settings "$set_" --hardware "Mac arm64 10c CPU" \
    --cdm --docker --workers 4 --cdm-cache $cc --dropped "$(dropped $d)" --note "$note" || { echo "SCORING FAILED ($lbl): STOP"; echo STOPPED_SCORE; exit 8; }
  grep -a "samples/timeouts" $LG/eval_$lbl.log | head -2; }
MK="use_llm off; post-processor injection, verbatim tokens (gate fix 1/2), M2/M3; images, CPU"
TN="TEST transplant (plan_round8, frozen protocol docs/round8_frozen.md @ eb626a0): MinerU 3.4.0 Pass P predictions injected via ORACLE_SOURCE_JSON=data/transplant/mineru_P_test.json; scored vs official GT"
score test_marker_X-Tab $T/marker/test/S-Tab marker 1.8.2 cache/cdm_marker_test "TRANSPLANT X-Tab: MinerU tables into Marker (harness arm S-Tab, source MinerU); $MK" "$TN"
score test_marker_X-F $T/marker/test/S-F marker 1.8.2 cache/cdm_marker_test "TRANSPLANT X-F: MinerU display formulas into Marker (harness arm S-F, source MinerU); $MK" "$TN"
score test_marker_X-LRO $T/marker/test/fresh_S-LRO marker 1.8.2 cache/cdm_marker_test "TRANSPLANT X-LRO: MinerU layout+order as Marker layout (harness arm S-LRO fresh, source MinerU); $MK" "$TN"
score test_marker_X-LROFTab $T/marker/test/LOO-T marker 1.8.2 cache/cdm_marker_test "TRANSPLANT DATA-ONLY X-LROFTab: MinerU layout+order+tables+formulas into Marker (harness arm LOO-T, source MinerU); $MK" "$TN; data only, no comparison claims"
DK="default config (formula off), standard pipeline, option B, D2, verbatim fixes, item-tree sidecar; images, CPU"
score test_docling_X-Tab $T/docling/test/S-Tab docling 2.149.0 cache/cdm_docling_test "TRANSPLANT X-Tab: MinerU tables into Docling (harness arm S-Tab, source MinerU); $DK" "$TN"
score test_docling_X-F $T/docling/test/S-F docling 2.149.0 cache/cdm_docling_test "TRANSPLANT X-F (SECONDARY host formula-off): MinerU display formulas into Docling (harness arm S-F, source MinerU); $DK" "$TN"
score test_docling_X-LRO $T/docling/test/fresh_S-LRO docling 2.149.0 cache/cdm_docling_test "TRANSPLANT X-LRO: MinerU layout+order as Docling layout+RO (harness arm S-LRO fresh, source MinerU); $DK" "$TN"
score test_docling_X-LROFTab $T/docling/test/LOO-T docling 2.149.0 cache/cdm_docling_test "TRANSPLANT DATA-ONLY X-LROFTab: MinerU layout+order+tables+formulas into Docling (harness arm LOO-T, source MinerU); $DK" "$TN; data only, no comparison claims"
score test_doclingF_X-F $T/doclingF/test/S-F docling 2.149.0 cache/cdm_doclingF_test "TRANSPLANT X-F (PRIMARY formula host): MinerU display formulas into Docling formula-ON (CodeFormulaV2 output replaced; harness arm S-F --formula, source MinerU); assembled from the formula cache; images, CPU" "$TN"
echo SCORING_DONE
# 5. analysis exactly as frozen (s.4)
step analysis_marker $E scripts/transplant_analysis.py --split test --host marker --baseline test_marker_baseline --stage Tab=test_marker_S-Tab:test_marker_X-Tab \
  --stage F=test_marker_S-F:test_marker_X-F --stage LRO=test_marker_S-LRO:test_marker_X-LRO --ref Tab=test_marker_Tab-serializer \
  --data host+MinerU_LRO_F_Tab=test_marker_X-LROFTab --data MinerU_standalone=test_mineru_baseline --out results/transplant_test_marker.csv || exit 9
step analysis_docling $E scripts/transplant_analysis.py --split test --host docling --baseline test_docling_baseline --stage Tab=test_docling_S-Tab:test_docling_X-Tab \
  --stage F=test_docling_S-F:test_docling_X-F --stage LRO=test_docling_S-LRO:test_docling_X-LRO --ref Tab=test_docling_Tab-serializer \
  --data host+MinerU_LRO_F_Tab=test_docling_X-LROFTab --data MinerU_standalone=test_mineru_baseline --out results/transplant_test_docling.csv || exit 9
step analysis_doclingF $E scripts/transplant_analysis.py --split test --host doclingF --baseline test_doclingF_baseline --stage F=test_doclingF_S-F:test_doclingF_X-F \
  --out results/transplant_test_doclingF.csv || exit 9
grep -h "common set" $LG/analysis_*.log
# 6. reporting (aggregates only): frozen claims, Marker X-F formula-granularity breakdown (descriptive)
step claims $E scripts/phase2/round8_claims.py --split test --out results/round8_claims_test.md
step diag_marker_xf_test env SPLIT=test $E scripts/phase2/diag_marker_xf_dev.py
echo ALLDONE
