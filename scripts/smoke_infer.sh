#!/bin/zsh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}" || exit 1
for t in docling marker paddle mineru; do
  echo "=== $t start $(date +%T)" >> logs/smoke_infer.log
  s=$(date +%s)
  envs/$( [ $t = marker ] && echo marker || echo $t )/bin/python scripts/infer/run_$t.py smoke3 preds/smoke/$t >> logs/smoke_infer_$t.log 2>&1
  echo "=== $t exit=$? wall=$(( $(date +%s) - s ))s" >> logs/smoke_infer.log
done
echo ALLDONE >> logs/smoke_infer.log
