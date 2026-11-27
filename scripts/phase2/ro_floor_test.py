# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""TEST reading-order floor: GT rendered by the official tools/json2md.py (unmodified, per page:
scripts/phase2/render_gt_json2md.py test preds/gt_json2md/test), scored by the official evaluator in Docker (runs.csv label
test_GT_json2md_ROFLOOR). Floor = mean per-page reading-order edit over the pages that have a GT render (json2md.py did not crash) and an RO score
(same definition as the dev floor 0.0828: pages where json2md.py crashed have no GT markdown and would score as missing). Aggregates only.
Writes results/ro_floor_test.json and prints per-tool L+RO gap shares (test floor vs dev floor) on render-ok pages."""
import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bootstrap_gains import load, page_status, ROOT   # noqa: E402
pages = [l.strip() for l in open(ROOT / "splits/test.txt") if l.strip()]
gt = load("test_GT_json2md_ROFLOOR")["read_order_edit"]
st = {r["image"]: r["status"] for r in csv.DictReader(open(ROOT / "preds/gt_json2md/test/_pages.csv"))}
ok = [p for p in pages if st.get(p) == "ok" and p in gt]
floor = sum(gt[p] for p in ok) / len(ok)
nfail = sum(st.get(p) != "ok" for p in pages)
print(f"test GT render: json2md.py failures {nfail}/{len(pages)}; pages with render and RO score {len(ok)}; floor {floor:.6f}")
json.dump({"test_floor": round(floor, 6), "n_pages": len(ok), "json2md_failures": nfail, "label": "test_GT_json2md_ROFLOOR", "dev_floor": 0.0828},
          open(ROOT / "results/ro_floor_test.json", "w"), indent=1)
for tool, base, arm in [("MinerU", "test_mineru_baseline", "test_mineru_S-LRO"), ("Docling", "test_docling_baseline", "test_docling_S-LRO"), ("Marker", "test_marker_baseline", "test_marker_S-LRO")]:
    b, a = load(base)["read_order_edit"], load(arm)["read_order_edit"]; bs, as_ = page_status(base, pages), page_status(arm, pages)
    P = [p for p in ok if bs[p] == "ok" and as_[p] == "ok" and p in b and p in a]; m = lambda d: sum(d[p] for p in P) / len(P)
    print(f"{tool}: pages {len(P)} base {m(b):.4f} S-LRO {m(a):.4f} floor(same pages) {m(gt):.4f} share closed {100*(m(b)-m(a))/(m(b)-m(gt)):.1f}% (dev floor: {100*(m(b)-m(a))/(m(b)-0.0828):.1f}%)")
