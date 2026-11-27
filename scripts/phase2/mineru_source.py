# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""COMPONENT-TRANSPLANT SOURCE: write MinerU 3.4.0's Pass P model outputs as an OmniDocBench-format page list, so the
existing oracle harnesses (Docling, Marker) inject MinerU's PREDICTIONS instead of GT through exactly the same code path (env var
ORACLE_SOURCE_JSON, oracle_common.source_json). Scoring is always against the official GT.

Per split page: page_info = the official GT page_info (image_path, width, height; needed only for coordinate scaling); layout_dets = MinerU's
layout BLOCKS from the Pass P cache (cache/<mineru>/P/<stem>.json = the per-page layout_dets list after BatchAnalyze, i.e. every model stage's
output), excluding span-level records (ocr_text = OCR lines, inline_formula = inline math boxes; neither is a layout block,
and the GT oracles never inject either). Fields:
  category_type = MAP[label] (unlisted labels -> 'mineru_<label>', which every harness drops as an unmapped category and counts in L_dropped)
  poly          = bbox rescaled from MinerU's render size (MinerU Pass P _stats.json render_size) to the GT page frame (page_info width/height)
  order         = MinerU's `index` (reading order from PP-DocLayoutV2's pointer head; layout and order are one coupled stage, C1)
  html          = table HTML (MinerU's table stage: structure + cell OCR + in-table formulas, C3) for tables
  latex         = display-formula LaTeX, the recognizer's raw output (MinerU's later formula_number -> \\tag merge is assembly, not carried over)
  text          = absent (no text transplant)
MAP (fixed a priori from label semantics, before any transplant score; frozen for dev and test): MinerU label -> the OmniDocBench category whose
GT->host mapping gives the host class MinerU's label denotes. MinerU DISCARDS header/footer/number/aside_text/header_image/footer_image from its
own markdown; they are mapped to page furniture (header/footer/page_number) so the hosts also treat them as furniture.
Prints AGGREGATES ONLY (counts per label / category; test hygiene).
Usage: mineru_source.py <split file> <MinerU Pass P cache dir> <MinerU Pass P _stats.json> <out json>"""
import collections, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

MAP = {"text": "text_block", "abstract": "text_block", "content": "text_block", "vertical_text": "text_block",
       "paragraph_title": "title", "doc_title": "title", "reference_content": "reference", "algorithm": "code_txt",
       "display_formula": "equation_isolated", "formula_number": "equation_caption", "table": "table",
       "image": "figure", "chart": "figure", "seal": "figure",
       "figure_title": "figure_caption",      # MinerU uses one caption class for figures and tables; both hosts map figure/table captions to one class
       "vision_footnote": "figure_footnote",  # idem (Docling footnote, Marker Footnote)
       "footnote": "page_footnote", "header": "header", "footer": "footer", "number": "page_number",
       "aside_text": "header", "header_image": "header", "footer_image": "footer"}
SPAN_LEVEL = {"ocr_text", "inline_formula"}

def main():
    split, cache, stats, out = sys.argv[1:5]
    pages = [l.strip() for l in open(ROOT / split) if l.strip()]
    gt = {p["page_info"]["image_path"].split("/")[-1]: p for p in json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json", encoding="utf-8"))}
    st = json.load(open(ROOT / stats, encoding="utf-8"))["pages"]
    res, lab, cat, miss, rescaled = [], collections.Counter(), collections.Counter(), 0, 0
    for n in pages:
        pi = gt[n]["page_info"]; f = ROOT / cache / (Path(n).stem + ".json")
        if not f.exists() or "render_size" not in st.get(n, {}):
            miss += 1; res.append({"page_info": pi, "layout_dets": [], "_source_missing": True}); continue
        Wr, Hr = st[n]["render_size"]; sx, sy = pi["width"] / Wr, pi["height"] / Hr; rescaled += (sx, sy) != (1.0, 1.0)
        dets = []
        for r in json.load(open(f, encoding="utf-8")):
            l = r.get("label")
            if l in SPAN_LEVEL or "bbox" not in r: continue
            lab[l] += 1; c = MAP.get(l, f"mineru_{l}"); cat[c] += 1
            x0, y0, x1, y1 = [float(v) for v in r["bbox"]]; x0, x1, y0, y1 = x0 * sx, x1 * sx, y0 * sy, y1 * sy
            d = {"category_type": c, "poly": [x0, y0, x1, y0, x1, y1, x0, y1], "order": r.get("index"), "source_label": l}
            if l == "table": d["html"] = r.get("html") or ""
            if l == "display_formula": d["latex"] = r.get("latex") or ""
            dets.append(d)
        res.append({"page_info": pi, "layout_dets": dets})
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"pages={len(pages)} missing_source={miss} rescaled_pages={rescaled} blocks={sum(lab.values())}")
    print("MinerU labels:", dict(sorted(lab.items(), key=lambda x: -x[1])))
    print("categories   :", dict(sorted(cat.items(), key=lambda x: -x[1])))
    print("tables with non-HTML source:", sum(1 for p in res for d in p["layout_dets"] if d.get("source_label") == "table" and not d["html"].strip().startswith("<table")),
          "| display formulas with empty latex:", sum(1 for p in res for d in p["layout_dets"] if d.get("source_label") == "display_formula" and not d["latex"].strip()))

if __name__ == "__main__": main()
