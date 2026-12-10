# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Re-derive every bootstrap CSV of record (scripts/bootstrap_record.json) into <outdir> and byte-compare with the committed CSV.
Arms in the same order as the committed CSV. Inputs: per-page evaluator JSONs (results/runs/<label>/result/) + results/page_status/.
Usage: rederive_bootstrap.py <outdir>     exit 1 on any difference."""
import csv, filecmp, json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1]; os.makedirs(out, exist_ok=True); bad = 0
for r in json.load(open(os.path.join(ROOT, "scripts/bootstrap_record.json")))["runs"]:
    arms = list(dict.fromkeys(f"{x['arm']}={x['label']}" for x in csv.DictReader(open(os.path.join(ROOT, r["csv"])))))
    o = os.path.join(out, os.path.basename(r["csv"]))
    p = subprocess.run([sys.executable, os.path.join(ROOT, "scripts/bootstrap_gains.py"), "--split", r["split"], "--baseline", r["baseline"],
                        "--arms", *arms, "--B", "10000", "--out", o]
                       + (["--exclude-pages", os.path.join(ROOT, r["exclude"])] if r.get("exclude") else []),
                       capture_output=True, text=True)   # records use B=10000; 'exclude' = gate exclusions
    same = p.returncode == 0 and filecmp.cmp(o, os.path.join(ROOT, r["csv"]), shallow=False)
    bad += not same; print(f"{r['csv']}: {'IDENTICAL' if same else 'DIFFERENT rc=%d %s' % (p.returncode, p.stderr.strip()[-300:])} ({len(arms)} arms)")
sys.exit(1 if bad else 0)
