# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""IJDAR analysis (b): MinerU text-oracle gains restricted to pages WITHOUT a paragraph-merge difference.

MinerU's layout freeze does not freeze cross-block paragraph merges (assembly). The layout sidecars record, per page, the indices of blocks
emptied by those merges ("para_merged"); scripts/phase2/check_layout_invariant.py counts pages where they differ from the reference
(para_merge_diff_pages: 217 test pages for S-T and LOO-LRO). This script recomputes the paired bootstrap gains of S-T and LOO-LRO (vs the
Pass P baseline) on (a) the paired common set, as recorded, and (b) the common set minus the pages whose para_merged differs, using the
scoring and aggregation code of scripts/bootstrap_gains.py unchanged (imported). Inputs: official per-page score files + layout sidecars.
Output: aggregates only (no page names). Usage: para_merge_subset.py [--split test] [--B 10000] --out results/ijdar_para_merge_subset_<split>.csv"""
import argparse, csv, importlib.util, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("bg", ROOT / "scripts/bootstrap_gains.py"); BG = importlib.util.module_from_spec(spec); spec.loader.exec_module(BG)

CFG = {"test": dict(base="test_mineru_baseline", ref=ROOT / "preds/phase2/mineru_test/cached_v6/baseline",
                    arms={"S-T": ("test_mineru_S-T_v6", ROOT / "preds/phase2/mineru_test/fresh_v6/S-T"),
                          "LOO-LRO": ("test_mineru_LOO-LRO_v6", ROOT / "preds/phase2/mineru_test/fresh_v6/LOO-LRO")}),
       "dev": dict(base="dev_mineru_baseline", ref=ROOT / "preds/phase2/mineru_dev/cached_fz/baseline",
                   arms={"S-T": ("dev_mineru_S-T_fz", ROOT / "preds/phase2/mineru_dev/cached_fz/S-T"),
                         "LOO-LRO": ("dev_mineru_LOO-LRO_fz", ROOT / "preds/phase2/mineru_dev/cached_fz/LOO-LRO")})}


def merged(d, stem):
    f = d / "_layout" / f"{stem}.json"; assert f.exists(), "missing layout sidecar"
    return json.load(open(f)).get("para_merged")


def gains(arm, base, pages, B, seed):
    W, W0 = BG.resample(len(pages), B, seed), np.ones((1, len(pages)))
    a_pt, a_bs, b_pt, b_bs = BG.aggregate(arm, pages, W0), BG.aggregate(arm, pages, W), BG.aggregate(base, pages, W0), BG.aggregate(base, pages, W)
    out = {}
    for m in BG.METRICS:
        s, sign = (100, -1) if m.endswith("edit") else (1, 1)
        g, gb = sign * (a_pt[m][0] - b_pt[m][0]) * s, sign * (a_bs[m] - b_bs[m]) * s
        out[m] = (round(float(g), 4), *[round(float(x), 4) for x in np.percentile(gb, [2.5, 97.5])])
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--split", default="test"); ap.add_argument("--B", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=20261111); ap.add_argument("--out", required=True); a = ap.parse_args()
    c = CFG[a.split]; pages = [l.strip() for l in open(ROOT / f"splits/{a.split}.txt") if l.strip()]
    base = BG.load(c["base"]); bst = BG.page_status(c["base"], pages)
    rows = []
    for name, (label, d) in c["arms"].items():
        arm = BG.load(label); ast = BG.page_status(label, pages)
        common = [p for p in pages if bst[p] == "ok" and ast[p] == "ok"]
        diff = {p for p in pages if merged(d, p.rsplit(".", 1)[0]) != merged(c["ref"], p.rsplit(".", 1)[0])}
        keep = [p for p in common if p not in diff]
        print(f"{name}: split {len(pages)}, common {len(common)}, para-merge-diff pages {len(diff)} (in common {len(set(common) & diff)}), kept {len(keep)}")
        only = [p for p in common if p in diff]
        G = {"common": gains(arm, base, common, a.B, a.seed), "no_para_merge_diff": gains(arm, base, keep, a.B, a.seed),
             "para_merge_diff_only": gains(arm, base, only, a.B, a.seed)}
        for ps, n in (("common", len(common)), ("no_para_merge_diff", len(keep)), ("para_merge_diff_only", len(only))):
            for m, (g, lo, hi) in G[ps].items():
                rows.append(dict(arm=name, label=label, pageset=ps, n_pages=n, metric=m, gain=g, ci_lo=lo, ci_hi=hi,
                                 delta_vs_common=round(g - G["common"][m][0], 4)))
    with open(ROOT / a.out, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        if r["metric"] in ("overall", "text_edit", "read_order_edit", "formula_cdm"):
            print(f"{r['arm']:8s} {r['pageset']:19s} n={r['n_pages']:5d} {r['metric']:16s} gain {r['gain']:+8.4f} [{r['ci_lo']:+.4f}, {r['ci_hi']:+.4f}]  delta {r['delta_vs_common']:+.4f}")


if __name__ == "__main__":
    main()
