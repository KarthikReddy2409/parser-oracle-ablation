#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}" || exit 1; P=envs/eval/bin/python; C=cache/cdm_verify_dev100
run(){ L=$1; $P scripts/eval_run.py --label $L --pred preds/full/marker --split dev100 --tool marker --version 1.8.2 --settings "cdm cache verify" --hardware "Mac CPU (scoring only)" --cdm --docker --workers 4 --note "CDM cache verification dev100" "${@:2}" > logs/eval_$L.log 2>&1; echo "$L done $(date +%T)"; }
run cv2_marker_fresh
run cv2_marker_seeded --cdm-cache $C
echo ALLDONE
