# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""DEV ONLY: split Docling S-RO text-edit gain into pages whose final item tree differs from Pass P (caption attachment / text
merges / list groups = Docling RO-stage outputs) vs pages with identical item multiset (order-only). Per-page text edit from the official
evaluator's text_block_per_page_edit.json (same source as bootstrap_gains.py). Parts are additive: contribution = sum(base-arm)/N_all*100."""
import collections, glob, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
def per(label):
    f = glob.glob(str(ROOT / f"results/runs/{label}/result/*text_block_per_page_edit.json")); assert len(f) == 1; return json.load(open(f[0]))
def items(d, n): return collections.Counter(json.dumps(x, sort_keys=True) for x in json.load(open(d / "_layout" / (Path(n).stem + ".json")))["items"])
def order(d, n): return [json.dumps(x, sort_keys=True) for x in json.load(open(d / "_layout" / (Path(n).stem + ".json")))["items"]]
def compute():
    """returns (N, {group: [per-page base-arm text edit differences]})"""
    A, B = ROOT / "preds/phase2/docling/dev/cached7/S-RO", ROOT / "preds/phase2/docling/dev/cached7/baseline"
    pa, pb = per("dev_docling_S-RO"), per("dev_docling_baseline")
    common = sorted(set(pa) & set(pb)); N = len(common)
    grp = collections.defaultdict(list)
    for k in common:
        n = next(l.strip() for l in open(ROOT / "splits/dev.txt") if Path(l.strip()).stem == Path(k).stem)
        ia, ib = items(A, n), items(B, n)
        g = "item_tree_changed" if ia != ib else ("order_only" if order(A, n) != order(B, n) else "item_order_identical")
        grp[g].append(pb[k] - pa[k])
    return N, grp


if __name__ == "__main__":
    N, grp = compute()
    tot = sum(sum(v) for v in grp.values()) / N * 100
    print(f"S-RO text-edit gain (pts, dev, pages with text blocks N={N}): {tot:.4f}")
    for g, v in sorted(grp.items()):
        imp = sum(x > 1e-12 for x in v); wor = sum(x < -1e-12 for x in v)
        print(f"  {g:22s} pages={len(v):3d}  contribution={sum(v)/N*100:+.4f} pts ({sum(v)/N*100/tot*100:5.1f}%)  mean_within={sum(v)/len(v)*100:+.4f}  improve={imp} worsen={wor} unchanged={len(v)-imp-wor}")
