# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Duplicated content from NESTED GT boxes (D2 bypass). DEV only; prints aggregates (+ examples with --show N on dev).
For an arm's injected GT text items (<arm>/_stats.json inj_ids.T), every pair (inner, outer) on a page with inter(inner, outer)/area(inner) >= 0.8:
  nested_pairs           : both injected (both survive as clusters and receive GT text)
  nested_text_contained  : inner GT text (normalised) is a substring of outer GT text -> content would appear twice
  md_duplicated          : inner GT text occurs >= 2 times in the page markdown (actual duplication reaching the evaluator)
Also: injected GT text items whose smallest containing OTHER GT box is a figure/table (text inside figures/tables).
Output: (1) every counter is printed, zeros included, with the number of injected items examined
per stage; an empty Counter used to print a blank line (X-LROFTab dirs inject no text, so the check looked broken and said nothing);
(2) the same nested-pair / md-duplication test is applied to injected FORMULAS (inj_ids.F, latex normalised, '$$' stripped) and nested
pairs are counted for injected TABLES (inj_ids.Tab; no md-duplication test: tables are re-serialised by the host, not verbatim). The T
counters are computed exactly as before (verified: unchanged on the oracle arms of record).
Usage: dup_nested_docling.py <split> <md_dir> [--show N]"""
import argparse, collections, json, re, sys, unicodedata
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
def norm(s): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))
def box(p): xs, ys = p[0::2], p[1::2]; return (min(xs), min(ys), max(xs), max(ys))
def inter(a, b): return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
def area(a): return max(0, a[2] - a[0]) * max(0, a[3] - a[1])
ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("md"); ap.add_argument("--show", type=int, default=0); a = ap.parse_args()
gt = {p["page_info"]["image_path"].split("/")[-1]: p["layout_dets"] for p in json.load(open(__import__("oracle_common").source_json(ROOT), encoding="utf-8"))}
st = json.load(open(Path(a.md) / "_stats.json", encoding="utf-8"))["pages"]; names = [l.strip() for l in open(ROOT / f"splits/{a.split}.txt") if l.strip()]
KEYS = ["nested_pairs", "nested_text_contained", "md_duplicated", "injected_text_inside_figure", "injected_text_inside_table",
        "F_nested_pairs", "F_latex_contained", "F_md_duplicated", "Tab_nested_pairs"]
def latex(d): t = (d.get("latex") or "").strip(); return norm(t[2:-2] if t.startswith("$$") and t.endswith("$$") and len(t) >= 4 else t)
c = collections.Counter({k: 0 for k in KEYS}); ex = collections.defaultdict(list); pages = collections.defaultdict(set)
for n in names:
    p = st.get(n)
    if not p or p.get("status") != "ok": continue
    L = gt[n]; T = p.get("inj_ids", {}).get("T", []); md = (Path(a.md) / (Path(n).stem + ".md")).read_text(encoding="utf-8"); nmd = norm(md)
    B = {i: box(L[i]["poly"]) for i in range(len(L))}; ids = p.get("inj_ids", {})
    c["examined_T"] += len(T); c["examined_F"] += len(ids.get("F", [])); c["examined_Tab"] += len(ids.get("Tab", [])); c["pages_ok"] += 1
    def nested(i, j): return j != i and inter(B[i], B[j]) / max(area(B[i]), 1e-9) >= 0.8 and area(B[j]) >= area(B[i])
    Fi = ids.get("F", [])
    for i in Fi:
        for j in Fi:
            if not nested(i, j): continue
            c["F_nested_pairs"] += 1; pages["F_nested_pairs"].add(n); li, lj = latex(L[i]), latex(L[j])
            if li and li in lj: c["F_latex_contained"] += 1
            if li and nmd.count(li) >= 2: c["F_md_duplicated"] += 1; pages["F_md_duplicated"].add(n)
    Ti = ids.get("Tab", [])
    c["Tab_nested_pairs"] += sum(1 for i in Ti for j in Ti if nested(i, j))
    for i in T:
        others = [j for j in range(len(L)) if j != i and inter(B[i], B[j]) / max(area(B[i]), 1e-9) >= 0.8 and area(B[j]) >= area(B[i])]
        if others:
            own = min(others, key=lambda j: area(B[j]))
            if L[own]["category_type"] in ("figure", "table"): c[f"injected_text_inside_{L[own]['category_type']}"] += 1; pages["inside_fig_tab"].add(n)
        for j in T:
            if j == i or not (inter(B[i], B[j]) / max(area(B[i]), 1e-9) >= 0.8 and area(B[j]) >= area(B[i])): continue
            c["nested_pairs"] += 1; pages["nested_pairs"].add(n); ti, tj = norm(L[i].get("text")), norm(L[j].get("text"))
            if ti and ti in tj: c["nested_text_contained"] += 1; pages["nested_text_contained"].add(n)
            if ti and nmd.count(ti) >= 2: c["md_duplicated"] += 1; pages["md_duplicated"].add(n); ex["md_duplicated"].append((n, L[i]["category_type"], L[j]["category_type"], (L[i].get("text") or "")[:40]))
print(f"{a.md}: " + "  ".join(f"{k}={c[k]}" for k in ["pages_ok", "examined_T", "examined_F", "examined_Tab"] + KEYS + sorted(set(c) - set(KEYS) - {"pages_ok", "examined_T", "examined_F", "examined_Tab"}))
      + "  | pages: " + "  ".join(f"{k}={len(pages.get(k, ()))}" for k in ["nested_pairs", "md_duplicated", "inside_fig_tab", "F_nested_pairs", "F_md_duplicated"]))
for k, v in ex.items():
    if a.show: print(f"   {k} e.g. {v[:a.show]}"[:700])
