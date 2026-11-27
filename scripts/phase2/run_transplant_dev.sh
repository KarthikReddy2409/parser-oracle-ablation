#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# COMPONENT TRANSPLANTS, DEV. MinerU 3.4.0 Pass P predictions (data/transplant/mineru_P_dev.json, written
# by scripts/phase2/mineru_source.py) injected through the existing oracle harnesses (ORACLE_SOURCE_JSON). Harness arm -> transplant arm:
#   S-Tab -> X-Tab (P base, MinerU tables)   S-F -> X-F (P base, MinerU display formulas)   S-LRO -> X-LRO (MinerU layout+order, FRESH run)
#   LOO-T -> X-LROFTab (MinerU layout+order + tables + formulas; DATA ONLY)
# Hosts: Marker (cache/marker/dev), Docling default = formula off (cache/docling/dev P/G2), Docling formula-on for X-F (cache/docling_formula/dev/P).
# Gates (all must be clean before scoring): adapter identity test (run_transplant_identity.sh, separately), injection MALFORMED_TOTAL=0 (7 arms),
# LAYOUT_MISMATCH_TOTAL=0 (7 arms; P arms vs host baseline, X-LROFTab vs X-LRO), fresh X-LRO == assembled X-LRO (251/251, both hosts),
# mutation tests on the transplant dirs (every applicable fault detected). Scoring: official evaluator in Docker with CDM (+CDM cache), vs GT.
# The Marker DEV oracle reference arms (baseline, S-LRO, S-F, S-Tab, Tab-serializer; outputs of record preds/phase2/marker/dev/cached_v3) were
# never scored on dev; they are scored here as the dev references (labels dev_marker_<arm>).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1
E=envs/eval/bin/python; PD=envs/docling/bin/python; PM=envs/marker/bin/python; HD=scripts/phase2/docling_harness.py; HM=scripts/phase2/marker_harness.py
LG=logs/phase2/transplant/dev; T=preds/phase2/transplant; CX=cache/transplant; mkdir -p $LG $T/docling/dev $T/doclingF/dev $T/marker/dev
SRC=$PWD/data/transplant/mineru_P_dev.json
export DOCKER_HOST=${DOCKER_HOST:-unix://$HOME/.docker/run/docker.sock}
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
S(){ ORACLE_SOURCE_JSON=$SRC "$@"; }   # source env ONLY for harness/checker commands, never for scoring
# fresh run with resume retries (Docling/onnxruntime SIGSEGVs intermittently; the harness retries a crashed page twice, 3rd = failure)
hrun(){ n=$1; py=$2; out=$3; shift 3
  for att in 1 2 3 4 5 6; do
    if [ $att = 1 ] && [ ! -f $out/_stats.json ]; then step $n S $py "$@" && break; else step ${n}_r$att S $py "$@" --resume && break; fi
  done
  $E -c "import json;p=json.load(open('$out/_stats.json'))['pages'];import collections;print('$n pages',len(p),dict(collections.Counter(v['status'] for v in p.values())))"; }
# 0. baselines of record linked into the transplant dirs (checkers / mutation tests expect <dir>/baseline)
ln -sfn $PWD/preds/phase2/docling/dev/cached7/baseline $T/docling/dev/baseline
ln -sfn $PWD/preds/phase2/docling_formula/v2/dev/cached/baseline $T/doclingF/dev/baseline
ln -sfn $PWD/preds/phase2/marker/dev/cached_v3/baseline $T/marker/dev/baseline
# 1. assembly-only transplants (P base)
for A in S-Tab S-F; do step docling_$A S $PD $HD assemble dev $T/docling/dev/$A --arm $A --cache-p cache/docling/dev/P --cache-g cache/docling/dev/G2; done
step doclingF_S-F S $PD $HD assemble dev $T/doclingF/dev/S-F --arm S-F --formula --cache-p cache/docling_formula/dev/P --cache-g cache/docling_formula/dev/P
for A in S-Tab S-F; do step marker_$A S $PM $HM assemble dev $T/marker/dev/$A --arm $A --cache-p cache/marker/dev/P --cache-g cache/marker/dev/G; done
# 2. layout transplant X-LRO: FRESH runs (MinerU layout + order replace the host layout model), recorded as pass X
hrun docling_fresh_X-LRO $PD $T/docling/dev/fresh_S-LRO $HD run dev $T/docling/dev/fresh_S-LRO --arm S-LRO --cache $CX/docling/dev/X
hrun marker_fresh_X-LRO $PM $T/marker/dev/fresh_S-LRO $HM run dev $T/marker/dev/fresh_S-LRO --arm S-LRO --cache $CX/marker/dev/X
for A in S-LRO LOO-T; do
  step docling_asm_$A S $PD $HD assemble dev $T/docling/dev/$A --arm $A --cache-p cache/docling/dev/P --cache-g $CX/docling/dev/X
  step marker_asm_$A S $PM $HM assemble dev $T/marker/dev/$A --arm $A --cache-p cache/marker/dev/P --cache-g $CX/marker/dev/X
done
echo MODELS_DONE
# 3. gates
EQ=$LG/equivalence.txt; : > $EQ
for H in docling marker; do echo -n "$H fresh X-LRO vs assembled X-LRO: " >> $EQ; $E scripts/phase2/compare_md.py dev $T/$H/dev/fresh_S-LRO $T/$H/dev/S-LRO --counts-only >> $EQ 2>&1
  echo -n "$H fresh vs assembled sidecars/counters: " >> $EQ; $E scripts/phase2/compare_sidecars.py dev $T/$H/dev/fresh_S-LRO $T/$H/dev/S-LRO >> $EQ 2>&1; done
cat $EQ
IC=$LG/injection_check.txt; : > $IC
for A in S-Tab S-F; do S $E scripts/phase2/check_injection_docling.py dev $A $T/docling/dev/$A --ref $T/docling/dev/baseline --show 3 >> $IC 2>&1 || echo "[docling $A] CHECK_ERROR" >> $IC; done
S $E scripts/phase2/check_injection_docling.py dev LOO-T $T/docling/dev/LOO-T --ref $T/docling/dev/S-LRO --show 3 >> $IC 2>&1 || echo "[docling LOO-T] CHECK_ERROR" >> $IC
S $E scripts/phase2/check_injection_docling.py dev S-F $T/doclingF/dev/S-F --ref $T/doclingF/dev/baseline --show 3 >> $IC 2>&1 || echo "[doclingF S-F] CHECK_ERROR" >> $IC
for A in S-Tab S-F; do S $E scripts/phase2/check_injection_marker.py dev $A $T/marker/dev/$A --ref $T/marker/dev/baseline --show 3 >> $IC 2>&1 || echo "[marker $A] CHECK_ERROR" >> $IC; done
S $E scripts/phase2/check_injection_marker.py dev LOO-T $T/marker/dev/LOO-T --ref $T/marker/dev/S-LRO --show 3 >> $IC 2>&1 || echo "[marker LOO-T] CHECK_ERROR" >> $IC
LI=$LG/layout_invariant.txt; : > $LI
for H in docling marker; do
  for A in S-Tab S-F; do $E scripts/phase2/check_layout_invariant.py dev $A $T/$H/dev/$A --base $T/$H/dev/baseline --show 3 >> $LI 2>&1 || echo "[$H $A] CHECK_ERROR" >> $LI; done
  $E scripts/phase2/check_layout_invariant.py dev LOO-T $T/$H/dev/LOO-T --base $T/$H/dev/S-LRO --show 3 >> $LI 2>&1 || echo "[$H LOO-T] CHECK_ERROR" >> $LI; done
$E scripts/phase2/check_layout_invariant.py dev S-F $T/doclingF/dev/S-F --base $T/doclingF/dev/baseline --show 3 >> $LI 2>&1 || echo "[doclingF S-F] CHECK_ERROR" >> $LI
DU=$LG/nested_dup.txt; : > $DU; for H in docling marker; do echo "== $H X-LROFTab" >> $DU; S $E scripts/phase2/dup_nested_docling.py dev $T/$H/dev/LOO-T --show 0 >> $DU 2>&1; done
CV=$LG/coverage.txt; : > $CV
for H in docling doclingF marker; do for A in S-Tab S-F S-LRO LOO-T; do [ -d $T/$H/dev/$A ] && S $E scripts/phase2/transplant_coverage.py dev $T/$H/dev/$A >> $CV 2>&1; done; done
for H in docling marker; do S $E scripts/phase2/mutation_tests.py --tool $H --dirs $T/$H/dev --skip-arms S-T --out $LG/mutation > $LG/mutation_$H.txt 2>&1; done
grep -h "MALFORMED_TOTAL=\|CHECK_ERROR" $IC | cut -c1-200; grep -h "LAYOUT_MISMATCH_TOTAL=\|CHECK_ERROR" $LI | cut -c1-200; cat $LG/mutation_*.txt
nb=$(grep -o "MALFORMED_TOTAL=[0-9]*" $IC | cut -d= -f2 | paste -sd+ - | bc); nc=$(grep -c "MALFORMED_TOTAL=" $IC)
lb=$(grep -o "LAYOUT_MISMATCH_TOTAL=[0-9]*" $LI | cut -d= -f2 | paste -sd+ - | bc); lc=$(grep -c "LAYOUT_MISMATCH_TOTAL=" $LI)
eqok=$(grep -c "differ 0, missing 0" $EQ); sideok=$(grep -c "identical 251 differ 0 missing 0 | counters+status identical 251 differ 0" $EQ)
miss=$(grep -c "MISSED\|CHECK_ERRORS" $LG/mutation_*.txt | awk -F: '{s+=$2} END {print s}')
echo "GATES: injection arms=$nc malformed=$nb ; layout arms=$lc mismatch=$lb ; equivalence md ok=$eqok/2 sidecars ok=$sideok/2 ; mutation missed/errors=$miss"
if [ "$nc" != 7 ] || [ "$nb" != 0 ] || [ "$lc" != 7 ] || [ "$lb" != 0 ] || [ "$eqok" != 2 ] || [ "$sideok" != 2 ] || [ "$miss" != 0 ] || grep -q CHECK_ERROR $IC $LI; then
  echo "GATE NON-ZERO: STOP (not scoring)"; echo STOPPED_GATE; exit 4; fi
echo GATES_OK
# 4. score (Docker, CDM cache); no model runs from here on
dropped(){ $E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k.endswith('_dropped') and v}) for p in json.load(open('$1/_stats.json'))['pages'].values()]
print(';'.join(f'{k.split(\"_\")[0]}={v}' for k,v in sorted(t.items())))"; }
score(){ lbl=$1; d=$2; tool=$3; ver=$4; cc=$5; set_=$6; note=$7
  step eval_$lbl $E scripts/eval_run.py --label $lbl --pred $d --split dev --tool $tool --version $ver --settings "$set_" --hardware "Mac arm64 10c CPU" \
    --cdm --docker --workers 4 --cdm-cache $cc --dropped "$(dropped $d)" --note "$note"; grep -a "samples/timeouts" $LG/eval_$lbl.log | head -2; }
MK="use_llm off; post-processor injection, verbatim tokens (gate fix 1/2), M2/M3; images, CPU"
for A in baseline S-LRO S-F S-Tab Tab-serializer; do
  score dev_marker_$A preds/phase2/marker/dev/cached_v3/$A marker 1.8.2 cache/cdm_marker_dev "Phase2 Marker oracle arm $A (cached_v3); $MK" "DEV reference for plan_round8 transplants (Marker dev oracle arms were not scored before)"; done
TN="DEV transplant (plan_round8): MinerU 3.4.0 Pass P predictions injected via ORACLE_SOURCE_JSON=data/transplant/mineru_P_dev.json; scored vs official GT"
score dev_marker_X-Tab $T/marker/dev/S-Tab marker 1.8.2 cache/cdm_marker_dev "TRANSPLANT X-Tab: MinerU tables into Marker (harness arm S-Tab, source MinerU); $MK" "$TN"
score dev_marker_X-F $T/marker/dev/S-F marker 1.8.2 cache/cdm_marker_dev "TRANSPLANT X-F: MinerU display formulas into Marker (harness arm S-F, source MinerU); $MK" "$TN"
score dev_marker_X-LRO $T/marker/dev/fresh_S-LRO marker 1.8.2 cache/cdm_marker_dev "TRANSPLANT X-LRO: MinerU layout+order as Marker layout (harness arm S-LRO fresh, source MinerU); $MK" "$TN"
score dev_marker_X-LROFTab $T/marker/dev/LOO-T marker 1.8.2 cache/cdm_marker_dev "TRANSPLANT DATA-ONLY X-LROFTab: MinerU layout+order+tables+formulas into Marker (harness arm LOO-T, source MinerU); $MK" "$TN; data only, no comparison claims"
DK="default config (formula off), standard pipeline, option B, D2, verbatim fixes, item-tree sidecar; images, CPU"
score dev_docling_X-Tab $T/docling/dev/S-Tab docling 2.149.0 cache/cdm_docling_dev "TRANSPLANT X-Tab: MinerU tables into Docling (harness arm S-Tab, source MinerU); $DK" "$TN"
score dev_docling_X-F $T/docling/dev/S-F docling 2.149.0 cache/cdm_docling_dev "TRANSPLANT X-F (SECONDARY host formula-off): MinerU display formulas into Docling (harness arm S-F, source MinerU); $DK" "$TN"
score dev_docling_X-LRO $T/docling/dev/fresh_S-LRO docling 2.149.0 cache/cdm_docling_dev "TRANSPLANT X-LRO: MinerU layout+order as Docling layout+RO (harness arm S-LRO fresh, source MinerU); $DK" "$TN"
score dev_docling_X-LROFTab $T/docling/dev/LOO-T docling 2.149.0 cache/cdm_docling_dev "TRANSPLANT DATA-ONLY X-LROFTab: MinerU layout+order+tables+formulas into Docling (harness arm LOO-T, source MinerU); $DK" "$TN; data only, no comparison claims"
score dev_doclingF_X-F $T/doclingF/dev/S-F docling 2.149.0 cache/cdm_doclingF_dev "TRANSPLANT X-F (PRIMARY formula host): MinerU display formulas into Docling formula-ON (CodeFormulaV2 output replaced; harness arm S-F --formula, source MinerU); assembled from the formula cache; images, CPU" "$TN"
# 5. analysis (paired residuals, guarded ratio, oracle-ranking validation)
step analysis_marker $E scripts/transplant_analysis.py --split dev --host marker --baseline dev_marker_baseline --stage Tab=dev_marker_S-Tab:dev_marker_X-Tab \
  --stage F=dev_marker_S-F:dev_marker_X-F --stage LRO=dev_marker_S-LRO:dev_marker_X-LRO --ref Tab=dev_marker_Tab-serializer \
  --data host+MinerU_LRO_F_Tab=dev_marker_X-LROFTab --data MinerU_standalone=dev_mineru_baseline --out results/transplant_dev_marker.csv
step analysis_docling $E scripts/transplant_analysis.py --split dev --host docling --baseline dev_docling_baseline --stage Tab=dev_docling_S-Tab:dev_docling_X-Tab \
  --stage F=dev_docling_S-F:dev_docling_X-F --stage LRO=dev_docling_S-LRO:dev_docling_X-LRO --ref Tab=dev_docling_Tab-serializer \
  --data host+MinerU_LRO_F_Tab=dev_docling_X-LROFTab --data MinerU_standalone=dev_mineru_baseline --out results/transplant_dev_docling.csv
step analysis_doclingF $E scripts/transplant_analysis.py --split dev --host doclingF --baseline dev_doclingF2_baseline --stage F=dev_doclingF2_S-F:dev_doclingF_X-F \
  --out results/transplant_dev_doclingF.csv
echo ALLDONE
