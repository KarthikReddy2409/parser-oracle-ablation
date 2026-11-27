#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# CDM cache equivalence on dev100: fresh vs cold-cache vs warm-cache (MinerU v2), and fresh vs cache-seeded-by-other-tool (Marker). Sequential, Docker.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}" || exit 1; P=envs/eval/bin/python
C=cache/cdm_verify_dev100; rm -rf $C
run(){ L=$1; PRED=$2; TOOL=$3; shift 3; $P scripts/eval_run.py --label $L --pred $PRED --split dev100 --tool $TOOL --version v --settings "cdm cache verify" --hardware "Mac CPU (scoring only)" --cdm --docker --workers 4 --note "CDM cache verification dev100" "$@" > logs/eval_$L.log 2>&1; echo "$L done $(date +%T)"; }
run cv_mineru_fresh  preds/full/mineru_v2 mineru
run cv_mineru_cold   preds/full/mineru_v2 mineru --cdm-cache $C
run cv_mineru_warm   preds/full/mineru_v2 mineru --cdm-cache $C
run cv_marker_fresh  preds/dev/marker_img marker
run cv_marker_seeded preds/dev/marker_img marker --cdm-cache $C
echo ALLDONE
