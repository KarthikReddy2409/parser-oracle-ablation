#!/bin/zsh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# Re-runs a resumable runner until it exits 0 (max 400 attempts). After each abnormal exit logs the page being processed as a CRASH failure (scripts/mark_crash.py) and restarts after it.
# CRASH CAP: if CRASH pages exceed 2% of the set (>33 of 1651) the run STOPS and writes <out>/_STOPPED_CRASH_CAP for a manual check.
# Usage: run_resumable.sh <log> <outdir> <cmd...>   Attempt exit statuses -> <log>.attempts (139 = SIGSEGV, 137 = SIGKILL).
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}" || exit 1
LOG=$1; OUT=$2; shift 2; CAP=33
for a in $(seq 1 400); do
  echo "[$(date '+%F %T')] attempt $a (md so far: $(ls $OUT/*.md 2>/dev/null | wc -l))" >> $LOG.attempts
  caffeinate -i "$@" >> $LOG 2>&1; rc=$?
  echo "[$(date '+%F %T')] attempt $a exit status $rc" >> $LOG.attempts
  [ $rc -eq 0 ] && break
  envs/eval/bin/python scripts/mark_crash.py $OUT $rc >> $LOG.attempts 2>&1
  nc=$(grep -c 'CRASH rc=' $OUT/_pages.csv)
  if [ $nc -gt $CAP ]; then echo "[$(date '+%F %T')] STOP: $nc crash pages > cap $CAP" | tee -a $LOG.attempts > $OUT/_STOPPED_CRASH_CAP; break; fi
done
