# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Two robustness computations on the TEST oracle matrices, from the official evaluator outputs (same loaders as scripts/bootstrap_gains.py).
No model runs, no new scoring.

1. interactions: per tool and stage X, paired page bootstrap of the interaction
       I_X = (all - LOO-X) - (S-X - baseline)      on Overall (and on each stage's own metric),
   on the pages that are ok in baseline, S-X, all and LOO-X. I_X > 0: X is worth more when added last.
2. cluster: the single-stage, all-oracle and LOO gains re-bootstrapped by SOURCE DOCUMENT instead of by page. Cluster = page file
   name with the image extension, a trailing page index ('_<n>' or '_page_<n>') and a '.pdf' suffix removed (page_ids.doc_stem; on
   pseudonymized release files the document pseudonym from results/page_docs.csv, identical results). This is a conservative proxy:
   some OmniDocBench file-name prefixes are collections, so distinct documents can share a cluster (larger clusters -> wider CIs).
   Page set = the paired common set (baseline ok and arm ok), as in the primary results.
3. ranking: paired difference of Overall gains between each tool's largest single-stage arm and its runner-up
   (MinerU S-Tab - S-F, Docling S-F - S-T, Marker S-LRO - S-Tab), page bootstrap and cluster bootstrap, on pages ok in baseline and both arms.
Percentile 95% CIs, B resamples (default 10000), seed 20261111. Writes results/interaction_ci_test.csv and results/cluster_bootstrap_test.csv.
Usage: robust_bootstrap.py [--B 10000]"""
import argparse, csv, re, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap_gains import load, page_status, aggregate, resample, ROOT, METRICS   # noqa: E402
import page_ids as PI   # noqa: E402

TOOLS = {"MinerU": ("results/bootstrap_test_mineru_mz.csv", "test_mineru_baseline"),
         "Docling": ("results/bootstrap_test_docling.csv", "test_docling_baseline"),
         "Marker": ("results/bootstrap_test_marker.csv", "test_marker_baseline")}
STAGES = {"LRO": ("S-LRO", "LOO-LRO", "read_order_edit"), "T": ("S-T", "LOO-T", "text_edit"),
          "F": ("S-F", "LOO-F", "formula_cdm"), "Tab": ("S-Tab", "LOO-Tab", "table_teds")}
RANK = {"MinerU": ("S-Tab", "S-F"), "Docling": ("S-F", "S-T"), "Marker": ("S-LRO", "S-Tab")}
CLUSTER_ARMS = ["S-LRO", "S-T", "S-F", "S-Tab", "all", "LOO-LRO", "LOO-T", "LOO-F", "LOO-Tab"]


def doc_of(n):
    """Source document of a page: the file-name stem rule (page_ids.doc_stem) for real names; for page pseudonyms (release files) the
    document pseudonym from results/page_docs.csv."""
    if PI.PID_RE.match(n): return PI.docs_of_pseudonyms()[0][n]
    return PI.doc_stem(n)


def doc_sort(d):   # document pseudonyms sort by the rank of their real stem, so resampling draws match the real-name run exactly
    return PI._DOCS[1][d] if PI._DOCS is not None and d in PI._DOCS[1] else d   # _DOCS is loaded only when pseudonyms were seen


def labels(csvp):
    out = {}
    for r in csv.DictReader(open(ROOT / csvp)): out.setdefault(r["arm"], r["label"])
    return out


def gain(m, a, b):   # positive = better; edit metrics in points
    return (b - a) * 100 if m.endswith("edit") else a - b


def cluster_W(pages, B, seed):
    docs = sorted({doc_of(p) for p in pages}, key=doc_sort); di = {d: i for i, d in enumerate(docs)}
    M = np.zeros((len(docs), len(pages))); [M.__setitem__((di[doc_of(p)], j), 1.0) for j, p in enumerate(pages)]
    rng = np.random.default_rng(seed); C = np.stack([np.bincount(rng.integers(0, len(docs), len(docs)), minlength=len(docs)) for _ in range(B)]).astype(float)
    return C @ M, len(docs)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--B", type=int, default=10000); ap.add_argument("--seed", type=int, default=20261111); a = ap.parse_args()
    pages = [l.strip() for l in open(ROOT / "splits/test.txt") if l.strip()]
    irows, crows, rrows = [], [], []
    for tool, (csvp, base_label) in TOOLS.items():
        L = labels(csvp); base = load(base_label); bst = page_status(base_label, pages)
        per = {arm: load(lbl) for arm, lbl in L.items() if arm in CLUSTER_ARMS}
        st = {arm: page_status(L[arm], pages) for arm in per}
        # 1. interactions
        for X, (s_arm, loo_arm, own) in STAGES.items():
            ok = [p for p in pages if bst[p] == "ok" and all(st[k][p] == "ok" for k in (s_arm, loo_arm, "all"))]
            W = resample(len(ok), a.B, a.seed); W0 = np.ones((1, len(ok)))
            agg = {k: (aggregate(d, ok, W0), aggregate(d, ok, W)) for k, d in (("base", base), ("S", per[s_arm]), ("LOO", per[loo_arm]), ("all", per["all"]))}
            for m in ("overall", own):
                def I(i): return gain(m, agg["all"][i][m], agg["LOO"][i][m]) - gain(m, agg["S"][i][m], agg["base"][i][m])
                pt = float(I(0)[0]); lo, hi = np.percentile(I(1), [2.5, 97.5])
                alone = float(gain(m, agg["S"][0][m], agg["base"][0][m])[0]); last = float(gain(m, agg["all"][0][m], agg["LOO"][0][m])[0])
                irows.append(dict(tool=tool, stage=X, metric=m, alone=round(alone, 4), last=round(last, 4), interaction=round(pt, 4),
                                  ci_lo=round(float(lo), 4), ci_hi=round(float(hi), 4), n_pages=len(ok), B=a.B))
        # 2. cluster bootstrap
        for arm in CLUSTER_ARMS:
            ok = [p for p in pages if bst[p] == "ok" and st[arm][p] == "ok"]
            Wc, ndoc = cluster_W(ok, a.B, a.seed); W0 = np.ones((1, len(ok)))
            ab, a0 = aggregate(per[arm], ok, Wc), aggregate(per[arm], ok, W0); bb, b0 = aggregate(base, ok, Wc), aggregate(base, ok, W0)
            for m in METRICS:
                pt = float(gain(m, a0[m], b0[m])[0]); g = gain(m, ab[m], bb[m]); lo, hi = np.percentile(g, [2.5, 97.5])
                crows.append(dict(tool=tool, arm=arm, metric=m, gain=round(pt, 4), ci_lo=round(float(lo), 4), ci_hi=round(float(hi), 4),
                                  crosses_zero=bool(lo <= 0 <= hi), n_pages=len(ok), n_clusters=ndoc, B=a.B))
        # 3. ranking
        top, nxt = RANK[tool]
        ok = [p for p in pages if bst[p] == "ok" and st[top][p] == "ok" and st[nxt][p] == "ok"]; W0 = np.ones((1, len(ok)))
        for kind, W in (("page", resample(len(ok), a.B, a.seed)), ("cluster", cluster_W(ok, a.B, a.seed)[0])):
            t, n, b = aggregate(per[top], ok, W), aggregate(per[nxt], ok, W), aggregate(base, ok, W)
            t0, n0, b0 = aggregate(per[top], ok, W0), aggregate(per[nxt], ok, W0), aggregate(base, ok, W0)
            d = (t["overall"] - b["overall"]) - (n["overall"] - b["overall"]); lo, hi = np.percentile(d, [2.5, 97.5])
            rrows.append(dict(tool=tool, top=top, runner_up=nxt, bootstrap=kind, diff_overall=round(float(t0["overall"][0] - n0["overall"][0]), 4),
                              ci_lo=round(float(lo), 4), ci_hi=round(float(hi), 4), n_pages=len(ok), B=a.B))
    for fn, rows in (("results/interaction_ci_test.csv", irows), ("results/cluster_bootstrap_test.csv", crows), ("results/ranking_diff_test.csv", rrows)):
        with open(ROOT / fn, "w", newline="") as fh: w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)
        print("wrote", fn, len(rows), "rows")
    for r in irows:
        if r["metric"] == "overall": print(f"{r['tool']:8s} {r['stage']:4s} alone {r['alone']:+7.2f} last {r['last']:+7.2f} I {r['interaction']:+7.2f} [{r['ci_lo']:+.2f}, {r['ci_hi']:+.2f}] n={r['n_pages']}")


    for r in rrows: print(r)


if __name__ == "__main__": main()
