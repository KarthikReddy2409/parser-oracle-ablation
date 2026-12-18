# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Additional analyses on EXISTING official evaluator outputs (no model runs, no new scoring). Aggregates only: no page names, no content.
(a) stage x metric grid per tool (test): gain added alone (S-X - baseline), added last (all - LOO-X), interaction (last - alone), each on every
    stage metric (text edit, formula CDM, table TEDS, reading-order edit); paired page bootstrap on pages ok in baseline, S-X, LOO-X and all.
(b) dev/test source-document overlap: document = page file name with extension, trailing page index and '.pdf' removed (same proxy as the
    cluster bootstrap in robust_bootstrap.py; conservative: some prefixes are collections).
(c) text gap-closed share = S-T text gain / (all - LOO-T) text gain, test, overall and by GT page language; ratio of bootstrap aggregates,
    percentile CI. Also S-T / (all - baseline) as context.
(d) document-disjoint robustness: each single-stage arm's own-metric gain (and Overall) on the test pages whose source document (proxy above)
    has no dev page, vs on all common test pages; paired page bootstrap.
Percentile 95% CIs, B=10000, seed 20261111 (as robust_bootstrap.py). Writes results/round9_{grid,overlap,textshare,disjoint}.csv.
Usage: round9_analyses.py [--B 10000]"""
import argparse, collections, csv, json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap_gains import load, page_status, aggregate, resample, ROOT   # noqa: E402
from robust_bootstrap import TOOLS, STAGES, labels, gain, doc_of   # noqa: E402
import page_ids as PI   # noqa: E402

GM = ["text_edit", "formula_cdm", "table_teds", "read_order_edit"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--B", type=int, default=10000); ap.add_argument("--seed", type=int, default=20261111); a = ap.parse_args()
    test = [l.strip() for l in open(ROOT / "splits/test.txt") if l.strip()]
    dev = [l.strip() for l in open(ROOT / "splits/dev.txt") if l.strip()]
    lang = {p["page_info"]["image_path"].split("/")[-1]: p["page_info"]["page_attribute"]["language"]
            for p in json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json"))}
    lang.update({PI.pid(k): v for k, v in list(lang.items())})   # page pseudonyms (release files) resolve too
    grid, share = [], []
    for tool, (csvp, base_label) in TOOLS.items():
        L = labels(csvp); base = load(base_label); bst = page_status(base_label, test)
        arms = ["all"] + [x for s in STAGES.values() for x in s[:2]]
        per = {k: load(L[k]) for k in arms}; st = {k: page_status(L[k], test) for k in arms}
        for X, (s_arm, loo_arm, own) in STAGES.items():
            ok = [p for p in test if bst[p] == "ok" and all(st[k][p] == "ok" for k in (s_arm, loo_arm, "all"))]
            W = resample(len(ok), a.B, a.seed); W0 = np.ones((1, len(ok)))
            agg = {k: (aggregate(d, ok, W0), aggregate(d, ok, W)) for k, d in (("base", base), ("S", per[s_arm]), ("LOO", per[loo_arm]), ("all", per["all"]))}
            for m in GM:
                al = [gain(m, agg["S"][i][m], agg["base"][i][m]) for i in (0, 1)]; la = [gain(m, agg["all"][i][m], agg["LOO"][i][m]) for i in (0, 1)]
                row = dict(tool=tool, stage=X, metric=m, own=(m == own), n_pages=len(ok), B=a.B)
                for nm, v in (("alone", al), ("last", la), ("interaction", [la[0] - al[0], la[1] - al[1]])):
                    lo, hi = np.percentile(v[1], [2.5, 97.5]); row.update({nm: round(float(v[0][0]), 4), f"{nm}_lo": round(float(lo), 4), f"{nm}_hi": round(float(hi), 4)})
                grid.append(row)
            if X == "T":   # (c)
                for lg in ("all", "english", "simplified_chinese", "en_ch_mixed"):
                    sub = ok if lg == "all" else [p for p in ok if lang[p] == lg]
                    W = resample(len(sub), a.B, a.seed); W0 = np.ones((1, len(sub)))
                    A = {k: (aggregate(d, sub, W0)["text_edit"], aggregate(d, sub, W)["text_edit"]) for k, d in (("base", base), ("S", per[s_arm]), ("LOO", per[loo_arm]), ("all", per["all"]))}
                    row = dict(tool=tool, language=lg, n_pages=len(sub), B=a.B)
                    for nm, (num, den) in (("share_last", (("S", "base"), ("all", "LOO"))), ("share_total", (("S", "base"), ("all", "base")))):
                        r = [gain("text_edit", A[num[0]][i], A[num[1]][i]) / gain("text_edit", A[den[0]][i], A[den[1]][i]) for i in (0, 1)]
                        lo, hi = np.percentile(r[1], [2.5, 97.5]); row.update({nm: round(float(r[0][0]), 4), f"{nm}_lo": round(float(lo), 4), f"{nm}_hi": round(float(hi), 4)})
                    row.update(alone=round(float(gain("text_edit", A["S"][0], A["base"][0])[0]), 4), last=round(float(gain("text_edit", A["all"][0], A["LOO"][0])[0]), 4),
                               total=round(float(gain("text_edit", A["all"][0], A["base"][0])[0]), 4), base_text_edit=round(float(A["base"][0][0]), 4))
                    share.append(row)
    # (d)
    devdocs = {doc_of(p) for p in dev}; disj = []
    for tool, (csvp, base_label) in TOOLS.items():
        L = labels(csvp); base = load(base_label); bst = page_status(base_label, test)
        for X, (s_arm, _, own) in STAGES.items():
            arm = load(L[s_arm]); sa = page_status(L[s_arm], test)
            for subset in ("all", "doc_disjoint"):
                ok = [p for p in test if bst[p] == "ok" and sa[p] == "ok" and (subset == "all" or doc_of(p) not in devdocs)]
                W = resample(len(ok), a.B, a.seed); W0 = np.ones((1, len(ok)))
                b0, b1, a0, a1 = aggregate(base, ok, W0), aggregate(base, ok, W), aggregate(arm, ok, W0), aggregate(arm, ok, W)
                for m in (own, "overall"):
                    lo, hi = np.percentile(gain(m, a1[m], b1[m]), [2.5, 97.5])
                    disj.append(dict(tool=tool, arm=s_arm, metric=m, subset=subset, n_pages=len(ok), gain=round(float(gain(m, a0[m], b0[m])[0]), 4),
                                     ci_lo=round(float(lo), 4), ci_hi=round(float(hi), 4), B=a.B))
    # (b)
    dd, td = collections.Counter(doc_of(p) for p in dev), collections.Counter(doc_of(p) for p in test)
    both = set(dd) & set(td)
    ov = [dict(dev_pages=len(dev), test_pages=len(test), dev_docs=len(dd), test_docs=len(td), shared_docs=len(both),
               dev_pages_in_shared=sum(dd[d] for d in both), test_pages_in_shared=sum(td[d] for d in both))]
    for fn, rows in (("results/round9_grid.csv", grid), ("results/round9_textshare.csv", share), ("results/round9_overlap.csv", ov), ("results/round9_disjoint.csv", disj)):
        with open(ROOT / fn, "w", newline="") as fh: w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)
        print("wrote", fn, len(rows), "rows")
    print(ov[0])
    for r in grid: print(f"{r['tool']:8s} {r['stage']:4s} {r['metric']:16s}{'*' if r['own'] else ' '} alone {r['alone']:+7.2f} last {r['last']:+7.2f} "
                         f"I {r['interaction']:+7.2f} [{r['interaction_lo']:+.2f}, {r['interaction_hi']:+.2f}]")
    for r in share: print(r)
    for r in disj: print(f"{r['tool']:8s} {r['arm']:6s} {r['metric']:16s} {r['subset']:12s} n={r['n_pages']:4d} {r['gain']:+7.2f} [{r['ci_lo']:+.2f}, {r['ci_hi']:+.2f}]")


if __name__ == "__main__": main()
