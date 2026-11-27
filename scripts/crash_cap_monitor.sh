#!/bin/zsh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Guards an already-running wrapper (started before the cap existed): when CRASH rows > 33, kills wrapper + runner and writes the STOP flag.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}" || exit 1; OUT=$1; PAT=$2
while pgrep -f "$PAT" >/dev/null; do
  nc=$(grep -c 'CRASH rc=' $OUT/_pages.csv)
  if [ $nc -gt 33 ]; then pkill -f "run_resumable.sh logs/full_docling"; pkill -f "run_docling.py all"; echo "[$(date '+%F %T')] STOP: $nc crash pages > cap 33" | tee -a logs/full_docling.log.attempts > $OUT/_STOPPED_CRASH_CAP; exit; fi
  sleep 10
done
