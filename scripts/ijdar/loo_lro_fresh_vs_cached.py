# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""MinerU test LOO-LRO: fresh (scored, test_mineru_LOO-LRO_mz) vs cache-assembled (test_mineru_LOO-LRO_mz_cachedCHECK) outputs and scores.
Aggregates only (test hygiene: no page names printed). Writes logs/ijdar/review/loo_lro_fresh_vs_cached.txt."""
import glob, json, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
A, B = (os.path.join(ROOT, "preds/phase2/mineru_test", d, "LOO-LRO") for d in ("fresh_v7", "cached_v7"))
n = ws = 0
for p in glob.glob(A + "/*.md"):
    a, b = open(p, encoding="utf-8").read(), open(os.path.join(B, os.path.basename(p)), encoding="utf-8").read()
    if a != b: n += 1; ws += re.sub(r"\s+", "", a) == re.sub(r"\s+", "", b)
RA, RB = (os.path.join(ROOT, "results/runs", l, "result") for l in ("test_mineru_LOO-LRO_mz", "test_mineru_LOO-LRO_mz_cachedCHECK"))
keys = diff = 0
for f in glob.glob(RA + "/*per_page_edit.json") + glob.glob(RA + "/*per_sample_CDM.json") + glob.glob(RA + "/*per_table_TEDS.json"):
    x = json.load(open(f)); y = json.load(open(os.path.join(RB, os.path.basename(f))))
    keys += len(x); diff += sum(x.get(k) != y.get(k) for k in set(x) | set(y))
out = (f"md differing pages {n} (whitespace-only {ws}, other {n - ws}) of {len(glob.glob(A + '/*.md'))}\n"
       f"per-page/per-sample score entries compared {keys}, differing {diff}\n")
os.makedirs(os.path.join(ROOT, "logs/ijdar/review"), exist_ok=True)
open(os.path.join(ROOT, "logs/ijdar/review/loo_lro_fresh_vs_cached.txt"), "w").write(out); print(out, end="")
