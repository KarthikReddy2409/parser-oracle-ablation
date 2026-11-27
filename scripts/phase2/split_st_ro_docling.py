# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""AGGREGATE-ONLY split of Docling S-T's reading-order change. The evaluator builds the reading-order sequence
from text, display-formula and table matches together (vendor/OmniDocBench src/dataset/end2end_dataset.py:2262-2268, get_order_paired), so a
text oracle that creates new display-formula matches (GT display formulas matched to inline math inside injected text; paper §6 item 3) also
inserts those matches into the order. Pages are grouped by whether their per-page display-formula edit changed between baseline and S-T.
Prints counts and summed / mean per-page RO edit change only (no page names). Usage: split_st_ro_docling.py <baseline label> <S-T label>"""
import glob, json, statistics as st, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
B, S = sys.argv[1:3]
def ld(l, k): return json.load(open(glob.glob(str(ROOT / f"results/runs/{l}/result/*{k}_per_page_edit.json"))[0]))
rb, rs, fb, fs = ld(B, "reading_order"), ld(S, "reading_order"), ld(B, "display_formula"), ld(S, "display_formula")
gt = {p["page_info"]["image_path"].split("/")[-1]: p for p in json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json", encoding="utf-8"))}
G = {"new/changed formula matches": [], "display eqs, formula edit unchanged": [], "no GT display eq": []}
for k in rb:
    if k not in rs: continue
    d = rs[k] - rb[k]   # positive = worse
    if not any(e["category_type"] == "equation_isolated" for e in gt[k]["layout_dets"]): G["no GT display eq"].append(d)
    elif abs(fs.get(k, 0) - fb.get(k, 0)) > 1e-9: G["new/changed formula matches"].append(d)
    else: G["display eqs, formula edit unchanged"].append(d)
n = sum(len(v) for v in G.values()); tot = sum(sum(v) for v in G.values())
print(f"{B} -> {S}: pages with RO score in both {n}; mean RO edit change {tot / n * 100:+.3f} pts (positive = worse)")
for g, v in G.items():
    print(f"  {g}: pages {len(v)}, mean change {(st.mean(v) * 100 if v else 0):+.3f} pts, contribution to the mean {sum(v) / n * 100:+.3f} pts, "
          f"worse {sum(x > 1e-9 for x in v)}, better {sum(x < -1e-9 for x in v)}")
