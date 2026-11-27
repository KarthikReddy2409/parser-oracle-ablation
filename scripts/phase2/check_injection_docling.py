# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Injection CORRECTNESS check for the Docling harness (harness rules (a)-(c)). Output-based, no model runs, stdlib only.
For every GT item the harness recorded as injected (<arm>/_stats.json pages[*].inj_ids, GT indices into OmniDocBench.json layout_dets), verify the
form in which it reaches the evaluator (the page markdown):
  T   : GT text present verbatim (whitespace/NFKC-insensitive) -> T_ok; present only in an escaped form (Docling '\\_' / html entities) ->
        T_MALFORMED_escaped (rule a); absent -> T_MISSING. Recorded-but-unexportable: T_absent_furniture (= lost_to_layout_label, GT text in a
        predicted PAGE_HEADER/PAGE_FOOTER cluster) and T_absent_no_item (cluster without a document item) are counted, not malformed.
  F   : '$$' + GT latex (outer $$ stripped) + '$$' present -> F_ok; '$$$$' / '$$\\n$$' anywhere -> page_doubled_$$; else F_MISSING / F_MALFORMED.
  Tab : GT HTML present verbatim -> Tab_ok (whitespace-insensitive: Tab_ok_ws); html-escaped -> Tab_MALFORMED_escaped; else Tab_MISSING.
  COLLATERAL (rule b): every markdown block of a category the arm does NOT oracle (formula '$$' blocks, tables '|'/'<table', text paragraphs)
        that exists in the reference arm with the same layout base and RO (baseline | S-RO | S-L | S-LRO) must still be present;
        protected predicted cells (owned by a GT display equation/table/figure) must be present.
MALFORMED_TOTAL = sum of *MALFORMED* + *MISSING* + COLLATERAL* + page_doubled_$$. TEST split: run with --show 0 (aggregates only).
Usage: check_injection_docling.py <split> <arm> <md_dir> --ref <md_dir_of_reference_arm> [--show N]"""
import argparse, collections, html, json, re, sys, unicodedata
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
ARMS_STAGES = {"baseline": (), "S-LRO": (), "S-L": (), "S-RO": (), "S-T": ("T",), "S-F": ("F",), "S-Tab": ("Tab",), "all": ("T", "F", "Tab"),
               "LOO-LRO": ("T", "F", "Tab"), "LOO-T": ("F", "Tab"), "LOO-F": ("T", "Tab"), "LOO-Tab": ("T", "F"), "Tab-serializer": ("TabHTML",)}
def norm(s): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))
def gt_latex(d):
    s = (d.get("latex") or "").strip()
    if s.startswith("$$") and s.endswith("$$") and len(s) >= 4: s = s[2:-2].strip()
    return s
def blocks(md):
    out = []
    for b in re.split(r"\n\s*\n", md):
        b = b.strip()
        if not b: continue
        # Docling's undecoded-formula placeholder is the FORMULA item's rendering (replaced by the F oracle), not a text block
        # table = HTML table or a pipe table WITH a separator row (a text paragraph whose OCR text starts with '|' is text)
        tab = b.startswith("<table") or (b.startswith("|") and re.search(r"^\|[-:| ]+\|$", b, re.M) is not None)
        out.append(("formula" if b.startswith("$$") or b == "<!-- formula-not-decoded -->" else "table" if tab else "text", b))
    return out

ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("arm"); ap.add_argument("md"); ap.add_argument("--ref", required=True)
ap.add_argument("--show", type=int, default=3); a = ap.parse_args()
stages = set(ARMS_STAGES[a.arm]); skip = {"text"} if "T" in stages else set()
if "F" in stages: skip.add("formula")
if stages & {"Tab", "TabHTML"}: skip.add("table")
gt = {p["page_info"]["image_path"].split("/")[-1]: p["layout_dets"] for p in json.load(open(__import__("oracle_common").source_json(ROOT), encoding="utf-8"))}
st = json.load(open(Path(a.md) / "_stats.json", encoding="utf-8")); names = [l.strip() for l in open(ROOT / f"splits/{a.split}.txt") if l.strip()]
cnt = collections.Counter(); bad = collections.defaultdict(list)
def flag(k, n, x): cnt[k] += 1; bad[k].append((n, x))
for n in names:
    ps = st["pages"].get(n)
    if ps is None: cnt["page_not_processed"] += 1; continue
    if ps.get("status") != "ok": cnt[f"page_{ps.get('status')}"] += 1; continue
    md = (Path(a.md) / (Path(n).stem + ".md")).read_text(encoding="utf-8"); nmd = norm(md); ids = ps.get("inj_ids", {}); L = gt[n]
    if "$$$$" in md or "$$\n$$" in md: flag("page_doubled_$$", n, "")
    for i in ids.get("T", []):
        t = L[i].get("text") or ""; cnt["T_injected"] += 1
        if norm(t) in nmd: cnt["T_ok"] += 1
        elif norm(html.escape(t, quote=False)) in nmd or norm(re.sub(r"(?<!\\)_", r"\\_", t)) in nmd: flag("T_MALFORMED_escaped", n, t[:60])
        else: flag("T_MISSING", n, (L[i]["category_type"], t[:60]))
    cnt["T_absent_furniture"] += len(ids.get("T_furniture", [])); cnt["T_absent_no_item"] += len(ids.get("T_no_item", []))
    cnt["Tab_gt_annotation_defect_not_injected"] += ps.get("oracle", {}).get("Tab_dropped_annotation_defect", 0)
    for i in ids.get("F", []):
        s = gt_latex(L[i]); cnt["F_injected"] += 1
        if ("$$" + s + "$$") in md: cnt["F_ok"] += 1
        elif norm(s) in nmd: flag("F_MALFORMED", n, "present but not as one $$ pair: " + s[:50])
        else: flag("F_MISSING", n, s[:60])
    for i in ids.get("Tab", []):
        h = L[i].get("html") or ""; cnt["Tab_injected"] += 1
        if not h.strip().startswith("<table"): flag("Tab_MALFORMED_gt_not_html", n, h[:40])
        elif h in md: cnt["Tab_ok"] += 1
        elif norm(h) in nmd: cnt["Tab_ok_ws"] += 1
        elif norm(html.escape(h, quote=False)) in nmd: flag("Tab_MALFORMED_escaped", n, h[:40])
        else: flag("Tab_MISSING", n, h[:40])
    for tx in ids.get("protected_cell_texts", []):
        cnt["T_protected_cells"] += 1
        if norm(tx) and norm(tx) not in nmd and norm(re.sub(r"(?<!\\)_", r"\\_", html.escape(tx, quote=False))) not in nmd: flag("COLLATERAL_protected_cell", n, tx[:40])
    rf = Path(a.ref) / (Path(n).stem + ".md")
    if Path(a.ref).resolve() != Path(a.md).resolve() and rf.exists():
        for cat, b in blocks(rf.read_text(encoding="utf-8")):
            if cat in skip: continue
            cnt[f"ref_{cat}_blocks"] += 1
            if b not in md: flag(f"COLLATERAL_{cat}_block_changed", n, b[:50])
nbad = sum(v for k, v in cnt.items() if any(w in k for w in ("MALFORMED", "MISSING", "COLLATERAL")) or k == "page_doubled_$$")
print(f"[{a.arm}] {a.md}  pages={len(names)}  MALFORMED_TOTAL={nbad}  " + "  ".join(f"{k}={v}" for k, v in sorted(cnt.items())))
for k, v in bad.items():
    print(f"   {k}: {len(v)} items on {len(set(x[0] for x in v))} pages; e.g. {v[:a.show]}"[:600])
