# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""DEV-ONLY sanity check: flag pages whose prediction text is empty or < THRESH of the GT text character count.
GT chars = non-whitespace characters of `text` fields of non-ignored layout elements (tables/formulas excluded: they carry html/latex, not `text`).
Pred chars = non-whitespace characters of the markdown after removing HTML comments and table-separator/pipe/markup characters.
Usage: check_ocr_dev.py <pred_dir> [thresh=0.30]. Reads ONLY pages in splits/dev.txt (never test). Writes results/ocr_check_<name>_dev.csv."""
import csv, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
pred = Path(sys.argv[1]); th = float(sys.argv[2]) if len(sys.argv) > 2 else 0.30
dev = [l.strip() for l in (ROOT / "splits/dev.txt").read_text().splitlines() if l.strip()]
gt = {p["page_info"]["image_path"]: p for p in json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json"))}
ws = re.compile(r"\s+")
def gt_chars(p):
    n = 0; cats = {}
    for e in p["layout_dets"]:
        if e.get("ignore") or e.get("text") in (None, ""): continue
        c = len(ws.sub("", e["text"])); n += c; cats[e["category_type"]] = cats.get(e["category_type"], 0) + c
    return n, cats
def pred_chars(md):
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S); md = re.sub(r"[|#*_`>\-]", "", md); return len(ws.sub("", md))
rows = []
for n in dev:
    f = pred / (Path(n).stem + ".md"); md = f.read_text(encoding="utf-8") if f.exists() else ""
    g, cats = gt_chars(gt[n]); pc = pred_chars(md); ratio = (pc / g) if g else None
    flag = (f.exists() and g > 0 and (pc == 0 or ratio < th))   # missing predictions are reported separately, never counted as empty
    rows.append(dict(image=n, source=gt[n]["page_info"]["page_attribute"].get("data_source", ""), gt_chars=g, pred_chars=pc, ratio=("" if ratio is None else round(ratio, 3)),
                     flagged=int(flag), pred_md_exists=int(f.exists()), top_gt_cat=max(cats, key=cats.get) if cats else ""))
out = ROOT / f"results/ocr_check_{pred.name}_dev.csv"
w = csv.DictWriter(open(out, "w", newline=""), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
fl = [r for r in rows if r["flagged"]]
print(f"dev pages {len(rows)}; predictions missing {sum(1 for r in rows if not r['pred_md_exists'])}; GT-textless pages {sum(1 for r in rows if r['gt_chars']==0)}; flagged (pred empty or <{th:.0%} of GT chars) {len(fl)}; pred empty {sum(1 for r in fl if r['pred_chars']==0)}")
for r in sorted(fl, key=lambda r: r["ratio"] if r["ratio"] != "" else 0): print(r["image"][:70], r["source"], "gt", r["gt_chars"], "pred", r["pred_chars"], r["ratio"], r["top_gt_cat"])
