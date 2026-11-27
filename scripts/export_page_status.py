# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Export per-page status (ok / non-ok kind) of every run used by a bootstrap CSV of record to results/page_status/<label>.csv (image,status).
Status logic = bootstrap_gains.page_status_from_preds (prediction folder: harness _stats.json / runner _pages.csv / md presence + emptiness).
No content: page name + status word only. Usage: export_page_status.py   (reads scripts/bootstrap_record.json)"""
import csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bootstrap_gains as BG  # noqa: E402
ROOT = BG.ROOT
spec = json.load(open(ROOT / "scripts/bootstrap_record.json"))["runs"]
os.makedirs(ROOT / "results/page_status", exist_ok=True)
done = set()
for r in spec:
    pages = [l.strip() for l in open(ROOT / f"splits/{r['split']}.txt") if l.strip()]
    labels = [r["baseline"]] + list(dict.fromkeys(x["label"] for x in csv.DictReader(open(ROOT / r["csv"]))))
    for lab in labels:
        if lab in done: continue
        st = BG.page_status_from_preds(lab, pages); done.add(lab)
        with open(ROOT / f"results/page_status/{lab}.csv", "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n"); w.writerow(["image", "status"]); w.writerows((p, st[p]) for p in pages)
        bad = sum(v != "ok" for v in st.values()); print(f"{lab}: {len(pages)} pages, non-ok {bad}")
