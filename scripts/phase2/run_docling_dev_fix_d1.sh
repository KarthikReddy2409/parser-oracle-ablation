#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# DEV verification of three changes made after the Docling TEST gate failure, BEFORE anything touches test:
#  (1) shared annotation-defect rule (scripts/phase2/oracle_common.py) used by the Docling AND MinerU harnesses (dev has 0 defective GT tables
#      -> every Tab arm must be byte-identical to its dev output of record, both tools);
#  (2) Docling D1 fix: clusters kept only by the T-arm empty-filter exemption bypass overlap resolution (rule b). Changes P-layout T arms only
#      (S-T, LOO-LRO); every other arm must be byte-identical to cached3;
#  (3) check_injection_docling.py table classifier (pipe table needs a separator row).
# Then: fresh vs cached on dev32 for S-T and LOO-LRO (equivalence) and the injection check on all 9 dev oracle arms (MALFORMED_TOTAL must be 0).
# No scoring here. DEV ONLY.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/docling/bin/python; E=envs/eval/bin/python; H=scripts/phase2/docling_harness.py
K=scripts/phase2/check_injection_docling.py; S=p2_mineru_dev30; O=preds/phase2/docling; C=cache/docling; LG=logs/phase2/docling/G; mkdir -p $LG
step(){ n=$1; shift; echo "[$(date +%T)] start $n"; "$@" > $LG/$n.log 2>&1; rc=$?; echo "[$(date +%T)] $n rc=$rc"; return $rc; }
ARMS="baseline S-LRO S-L S-RO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer"
ref_of(){ case $1 in baseline|S-T|S-F|S-Tab|LOO-LRO|Tab-serializer) echo baseline;; S-RO) echo S-RO;; S-L) echo S-L;; *) echo S-LRO;; esac; }
# 1. Docling dev: re-assemble all 13 arms with the new code; compare with cached3 (outputs of record)
for A in $ARMS; do step dvc_$A $P $H assemble dev $O/dev/cached4/$A --arm $A --cache-p $C/dev/P --cache-g $C/dev/G2; done
: > $LG/vs_cached3.txt; for A in $ARMS; do echo -n "$A: " >> $LG/vs_cached3.txt; $E scripts/phase2/compare_md.py dev $O/dev/cached3/$A $O/dev/cached4/$A --counts-only >> $LG/vs_cached3.txt 2>&1; done; cat $LG/vs_cached3.txt
# 2. equivalence dev32: fresh (models) vs cached for the changed arms
for A in S-T LOO-LRO; do step eqf_$A $P $H run $S $O/eq/fresh4/$A --arm $A; step eqc_$A $P $H assemble $S $O/eq/cached4/$A --arm $A --cache-p $C/eq32/P --cache-g $C/eq32/G2; done
: > $LG/equiv.txt; for A in S-T LOO-LRO; do echo -n "$A: " >> $LG/equiv.txt; $E scripts/phase2/compare_md.py $S $O/eq/fresh4/$A $O/eq/cached4/$A --counts-only >> $LG/equiv.txt 2>&1; done; cat $LG/equiv.txt
# 3. injection check, all 9 dev oracle arms (new classifier), refs from cached4
IC=$LG/injection_check.txt; : > $IC
for A in S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab Tab-serializer; do $E $K dev $A $O/dev/cached4/$A --ref $O/dev/cached4/$(ref_of $A) --show 0 >> $IC 2>&1 || echo "[$A] CHECK_ERROR" >> $IC; done
grep -o "^\[[^]]*\] [^ ]*  pages=[0-9]*  MALFORMED_TOTAL=[0-9]*\|CHECK_ERROR.*" $IC
# new counters (D1 bypass) in the changed arms
for A in S-T LOO-LRO; do $E -c "
import json,collections;t=collections.Counter()
[t.update({k:v for k,v in p.get('oracle',{}).items() if k in ('E_exempted_for_T','E_exempt_bypass_overlap','T_exempt_overlaps_kept','T_assigned','T_dropped','lost_to_layout_label')}) for p in json.load(open('$O/dev/cached4/$A/_stats.json'))['pages'].values()]
print('$A', dict(t))"; done | tee $LG/d1_counters.txt
# 4. MinerU dev: shared-rule refactor must be output-neutral on every Tab arm (vs outputs of record)
MP=envs/mineru/bin/python; MH=scripts/phase2/mineru_harness.py; MO=preds/phase2/mineru_dev
for A in S-Tab all LOO-T LOO-F LOO-LRO; do step mu_$A $MP $MH assemble dev $MO/cached_shared/$A --arm $A --cache-p cache/mineru_dev/P --cache-g cache/mineru_dev/G; done
: > $LG/mineru_shared.txt
for s in S-Tab:cached_v5/S-Tab all:cached_v5/all LOO-T:cached_v5/LOO-T LOO-F:cached_v5/LOO-F LOO-LRO:cached_v5/LOO-LRO; do A=${s%%:*}   # v5 dev assemblies (verified == records)
  echo -n "$A: " >> $LG/mineru_shared.txt; $E scripts/phase2/compare_md.py dev $MO/${s##*:} $MO/cached_shared/$A --counts-only >> $LG/mineru_shared.txt 2>&1; done; cat $LG/mineru_shared.txt
echo GDONE
