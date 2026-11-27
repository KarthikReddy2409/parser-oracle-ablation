# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""AGGREGATE-ONLY count (no page names, no content): for every GT display equation (equation_isolated), the label of the MinerU Pass P layout box
that overlaps it best (max IoU over predicted layout boxes; OCR line spans excluded). GT boxes are scaled to the render size recorded in the
harness _stats.json (same as the harness). Reproduces the dev label counts on splits/p2_mineru_dev30.txt (66 inline / 22 display of 105).
Usage: count_eq_labels_mineru.py <split file> <Pass P cache dir> <_stats.json with render sizes>"""
import json, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mineru_harness import box, iou, ROOT   # noqa: E402

split, cache, stats = sys.argv[1:4]
pages = [l.strip() for l in open(ROOT / split) if l.strip()]
gt = {p["page_info"]["image_path"].split("/")[-1]: p for p in json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json", encoding="utf-8"))}
st = json.load(open(ROOT / stats))["pages"]
C, iou_hi, n_pages_eq, per_page = Counter(), Counter(), 0, []
for n in pages:
    g = gt[n]; W, H = st[n]["render_size"]; sx, sy = W / g["page_info"]["width"], H / g["page_info"]["height"]
    eqs = [box(e["poly"], sx, sy) for e in g["layout_dets"] if e["category_type"] == "equation_isolated"]
    if not eqs: continue
    n_pages_eq += 1
    preds = [r for r in json.load(open(ROOT / cache / (Path(n).stem + ".json"), encoding="utf-8")) if r.get("label") != "ocr_text" and "bbox" in r]
    k_inline = 0
    for e in eqs:
        best = max(((iou(e, r["bbox"]), r["label"]) for r in preds), default=(0.0, None))
        lab = best[1] if best[0] > 0 else "no_overlap"
        C[lab] += 1; k_inline += lab == "inline_formula"
        if lab == "inline_formula" and best[0] >= 0.8: iou_hi["inline_formula_iou>=0.8"] += 1
    if k_inline: per_page.append(k_inline)
print(f"split={split} pages={len(pages)} pages_with_gt_display_eq={n_pages_eq} gt_display_eq={sum(C.values())}")
for k, v in C.most_common(): print(f"  best-overlap label {k}: {v}")
for k, v in iou_hi.items(): print(f"  {k}: {v}")
per_page.sort(reverse=True)
print(f"  pages with >=1 inline-labelled GT display eq: {len(per_page)}; largest single-page count: {per_page[0] if per_page else 0}; top-3 pages: {sum(per_page[:3])}")
