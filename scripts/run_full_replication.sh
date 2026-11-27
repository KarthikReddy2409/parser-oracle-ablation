#!/bin/zsh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Full-1651 replication inference, sequential (CPU contention otherwise). Default settings, no tuning.
# Inputs are the dataset page images directly (official scripts use PDFs built with PyMuPDF; direct images were kept after a dev comparison).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}" || exit 1
L=logs/full_replication.log
for t in mineru marker; do
  echo "=== $t start $(date '+%F %T')" >> $L; s=$(date +%s)
  envs/$t/bin/python scripts/infer/run_$t.py all preds/full/$t >> logs/full_$t.log 2>&1
  echo "=== $t inference exit=$? wall=$(( $(date +%s) - s ))s" >> $L
done
echo ALLDONE >> $L
