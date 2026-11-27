# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Called by run_resumable.sh after a runner process died: logs the page named in <out>/_current.txt as a FAILED page (status fail, error 'CRASH rc=N ...').
Usage: mark_crash.py <out_dir> <rc>. Never inspects the page; only records the failure."""
import csv, sys
from pathlib import Path
out, rc = Path(sys.argv[1]), sys.argv[2]
cur = out / "_current.txt"
if not cur.exists(): print("no _current.txt; nothing logged"); sys.exit(0)
img = cur.read_text(encoding="utf-8").strip(); log = out / "_pages.csv"
if not log.exists() or log.stat().st_size == 0:   # crash before the header was flushed
    csv.writer(open(log, "w", newline="", encoding="utf-8")).writerow(["image", "status", "seconds", "error", "warnings"])
n = len(next(csv.reader(open(log, encoding="utf-8"))))
row = [img, "fail", "0.000", f"CRASH rc={rc} (process died while processing this page; skipped by infrastructure, not retried)"] + ([""] if n >= 5 else [])
csv.writer(open(log, "a", newline="", encoding="utf-8")).writerow(row); cur.unlink(); print("logged crash for", img[:60], "rc", rc)
