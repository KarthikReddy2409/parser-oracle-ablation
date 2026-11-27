# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""AGGREGATE-ONLY coverage of a transplant (or oracle) arm: from <arm>/_stats.json and the source JSON
(ORACLE_SOURCE_JSON, else official GT). No page names, no content (test hygiene).
Prints, per arm: source items of the category on the split pages; matched (= transplanted) / dropped (no host block at IoU >= threshold, i.e.
lost to the host's layout) / annotation-or-source defects; host blocks of the category that kept their own prediction; match geometry: pairs
with a partial overlap (either box covers < 90% of the other) and near misses (unmatched, best IoU in [thr/2, thr)); layout-transplant counters
(L_injected, L_dropped, L_no_order, L_lost_in_postprocess/processing, L_absorbed_as_child).
Usage: transplant_coverage.py <split> <arm dir> [<arm dir> ...]"""
import collections, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from oracle_common import source_json   # noqa: E402

split = sys.argv[1]; pages = [l.strip() for l in open(ROOT / f"splits/{split}.txt") if l.strip()]
src = {p["page_info"]["image_path"].split("/")[-1]: p["layout_dets"] for p in json.load(open(source_json(ROOT), encoding="utf-8"))}
nsrc = collections.Counter(d["category_type"] for n in pages for d in src.get(n, []))
for d in sys.argv[2:]:
    st = json.load(open(Path(d) / "_stats.json"))["pages"]; c = collections.Counter(); geo = collections.Counter()
    status = collections.Counter(v.get("status") for n, v in st.items() if n in set(pages))
    for n in pages:
        v = st.get(n, {}); c.update({k: x for k, x in v.get("oracle", {}).items() if isinstance(x, (int, float))})
        for g in v.get("match_geom", []):
            geo[f"{g['cat']}_pairs"] += len(g["pairs"]); geo[f"{g['cat']}_near_miss"] += g["near_miss"]
            geo[f"{g['cat']}_partial_lt90"] += sum(1 for iou_, cs, ch in g["pairs"] if min(cs, ch) < 0.9)
    keys = ["Tab_matched", "Tab_dropped", "Tab_dropped_annotation_defect", "Tab_no_item", "F_matched", "F_dropped", "F_no_item",
            "L_injected", "L_dropped", "L_no_order", "L_lost_in_postprocess", "L_lost_in_processing", "L_absorbed_as_child", "E_bypassed_GT_expand"]
    print(f"[{Path(d).name}] {d}: pages {sum(status.values())} status {dict(status)} | source items: table {nsrc['table']}, equation_isolated {nsrc['equation_isolated']}, all {sum(nsrc.values())}")
    print("   counters: " + ", ".join(f"{k}={int(c[k])}" for k in keys if c.get(k)))
    if geo: print("   geometry: " + ", ".join(f"{k}={v}" for k, v in sorted(geo.items())))
