#!/bin/zsh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# CDM gate: full 1651 pages, official evaluator in Docker. Sequential; never concurrent with a parsing run.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}" || exit 1
envs/eval/bin/python scripts/eval_run.py --label full_mineru_CDM --pred preds/full/mineru --split all --tool mineru --version 3.4.0 --settings "pipeline backend,direct images,CPU" --hardware "Mac arm64 10c CPU; eval in docker" --cdm --docker --note "full replication gate; original 15 non-ok pages included" > logs/eval_full_mineru_CDM.log 2>&1
envs/eval/bin/python scripts/eval_run.py --label full_marker_CDM --pred preds/full/marker --split all --tool marker --version 1.8.2 --settings "use_llm=off,markdown,direct images,CPU" --hardware "Mac arm64 10c CPU; eval in docker" --cdm --docker --note "full replication gate" > logs/eval_full_marker_CDM.log 2>&1
