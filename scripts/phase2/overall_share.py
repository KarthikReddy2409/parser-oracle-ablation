# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""SUPPLEMENTARY, NOT PRE-REGISTERED: recovered share on OVERALL gain, R = dX/dO, per stage per host, with the
frozen analysis' page set, resample matrix and reporting rule (share only if the oracle gain's lower CI >= 2 points), applied here to Overall.
Reuses scripts/transplant_analysis.py's exact inputs: same labels (so the same common set), same bootstrap_gains load/page_status/aggregate/
resample, B=10000, seed 20261111. Self-check: recomputes the frozen OWN-metric shares and asserts they equal results/transplant_<split>_<host>.csv.
Usage: overall_share.py --split test --out results/transplant_test_overall_share.csv"""
import argparse, csv, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bootstrap_gains import load, page_status, aggregate, resample, ROOT   # noqa: E402

def hosts(sp):
    m = lambda h, st: f"{sp}_{h}_{st}"
    H = {}
    for h in ("marker", "docling"):
        H[h] = dict(base=m(h, "baseline"), stages={s: (m(h, f"S-{s}"), m(h, f"X-{s}")) for s in ("Tab", "F", "LRO")},
                    extra=[m(h, "Tab-serializer"), m(h, "X-LROFTab"), f"{sp}_mineru_baseline"])
    H["doclingF"] = dict(base=m("doclingF", "baseline"), stages={"F": (m("doclingF", "S-F"), m("doclingF", "X-F"))}, extra=[])
    return H

OWN = {"Tab": "table_teds", "F": "formula_cdm", "LRO": "read_order_edit"}
def gain(a, b, mt): return ((b - a) * 100) if mt.endswith("edit") else (a - b)

ap = argparse.ArgumentParser(); ap.add_argument("--split", default="test"); ap.add_argument("--out", required=True)
ap.add_argument("--B", type=int, default=10000); ap.add_argument("--seed", type=int, default=20261111); a = ap.parse_args()
pages = [l.strip() for l in open(ROOT / f"splits/{a.split}.txt") if l.strip()]
rows = []
for h, cfg in hosts(a.split).items():
    labels = [cfg["base"]] + [l for o, x in cfg["stages"].values() for l in (o, x)] + cfg["extra"]
    per = {l: load(l) for l in dict.fromkeys(labels)}
    ok = {l: {p for p, s in page_status(l, pages).items() if s == "ok"} for l in per}
    common = [p for p in pages if all(p in ok[l] for l in per)]
    W, W0 = resample(len(common), a.B, a.seed), np.ones((1, len(common)))
    pt = {l: aggregate(per[l], common, W0) for l in per}; bs = {l: aggregate(per[l], common, W) for l in per}
    frozen = {(r["stage"], r["metric"]): r for r in csv.DictReader(open(ROOT / f"results/transplant_{a.split}_{h}.csv"))
              if r["quantity"] == "recovered_share_vs_baseline"}
    for st, (o, x) in cfg["stages"].items():
        for mt, kind in ((OWN[st], "own"), ("overall", "overall")):
            dOp, dOb = gain(pt[o][mt][0], pt[cfg["base"]][mt][0], mt), gain(bs[o][mt], bs[cfg["base"]][mt], mt)
            dXp, dXb = gain(pt[x][mt][0], pt[cfg["base"]][mt][0], mt), gain(bs[x][mt], bs[cfg["base"]][mt], mt)
            olo = np.percentile(dOb, 2.5)
            with np.errstate(divide="ignore", invalid="ignore"): rb = dXb / dOb
            rb = rb[np.isfinite(rb)]
            sp, lo, hi = (round(float(dXp / dOp), 4), *[round(float(v), 4) for v in np.percentile(rb, [2.5, 97.5])]) if olo >= 2 else ("n/a (oracle gain lower CI < 2)", "", "")
            if kind == "own":   # self-check against the frozen analysis CSV
                f = frozen[(st, mt)]; assert (str(sp), str(lo), str(hi)) == (f["point"], f["ci_lo"], f["ci_hi"]), (h, st, sp, lo, hi, f)
            rows.append(dict(host=h, split=a.split, stage=st, metric=mt, oracle_gain=round(float(dOp), 4), oracle_lo=round(float(olo), 4),
                             transplant_gain=round(float(dXp), 4), share=sp, share_lo=lo, share_hi=hi, n_common=len(common)))
with open(ROOT / a.out, "w", newline="") as fh: w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)
for r in rows: print(r)
print("own-metric shares reproduce the frozen CSVs: OK")
