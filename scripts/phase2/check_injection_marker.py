# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Injection CORRECTNESS check for the MARKER harness (derived from check_injection_docling.py; harness rules (a)-(c). Output-based, no model runs, stdlib only.
For every GT item the harness recorded as injected (<arm>/_stats.json pages[*].inj_ids, GT indices into OmniDocBench.json layout_dets), verify the
form in which it reaches the evaluator (the page markdown):
  T   : GT text present verbatim (whitespace/NFKC-insensitive) -> T_ok; present only in an escaped form (Docling '\\_' / html entities) ->
        T_MALFORMED_escaped (rule a); absent -> T_MISSING. Recorded-but-unexportable: T_absent_furniture (= lost_to_layout_label, GT text in a
        Marker block with ignore_for_output, e.g. PageHeader/PageFooter) and T_absent_no_item (cluster without a document item) are counted, not malformed.
  F   : '$$\n' + GT latex (outer $$ stripped) + '\n$$' (Marker block-math rendering) or '$$'+latex+'$$' present -> F_ok; else F_MISSING / F_MALFORMED.
        page_doubled_$$: the page has MORE '$$$$' / '$$\\n$$' occurrences than the reference arm's page. ('$$\\n$$' alone is
        Marker's native rendering of two consecutive display equations; it occurs in the no-oracle baseline on 4 dev pages.)
  V_token_count_not_1: a verbatim placeholder token did not occur exactly once in the rendered markdown (harness _stats tok_bad) -> malformed.
  Tab : GT HTML present verbatim -> Tab_ok (whitespace-insensitive: Tab_ok_ws); html-escaped -> Tab_MALFORMED_escaped; else Tab_MISSING.
  COLLATERAL (rule b): every markdown block of a category the arm does NOT oracle (formula '$$' blocks, tables '|'/'<table', text paragraphs)
        that exists in the reference arm with the same layout base and RO (baseline | S-RO | S-L | S-LRO) must still be present;
        protected predicted cells (owned by a GT display equation/table/figure) must be present.
MALFORMED_TOTAL = sum of *MALFORMED* + *MISSING* + COLLATERAL* + page_doubled_$$. TEST split: run with --show 0 (aggregates only).
Usage: check_injection_marker.py <split> <arm> <md_dir> --ref <md_dir_of_reference_arm> [--show N]"""
import argparse, collections, difflib, html, json, re, sys, unicodedata
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
ARMS_STAGES = {"baseline": (), "S-LRO": (), "S-T": ("T",), "S-F": ("F",), "S-Tab": ("Tab",), "all": ("T", "F", "Tab"),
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
        # table = HTML table or a pipe table WITH a separator row (a text paragraph whose OCR text starts with '|' is text)
        tab = b.startswith("<table") or (b.startswith("|") and re.search(r"^\|[-:| ]+\|$", b, re.M) is not None)
        out.append(("formula" if b.startswith("$$") else "table" if tab else "text", b))
    return out

# ---- unit-level attribution of changed reference blocks to the F stage, and doubled-$$ scoped to injected content ----
DISP = re.compile(r"\$\$.*?\$\$", re.S)
def units(md):
    """markdown -> list of (kind, text, start, end): every display-math span '$$...$$' is ONE unit ('F'); every other non-empty line is one unit
    ('L'); a pipe-table separator row is dropped (it carries no content)."""
    out, pos = [], 0
    def lines(seg, off):
        o = off
        for ln in seg.split("\n"):
            if ln.strip() and not re.match(r"^\|[-:| ]+\|$", ln.strip()): out.append(("L", ln.strip(), o, o + len(ln)))
            o += len(ln) + 1
    for m in DISP.finditer(md):
        lines(md[pos:m.start()], pos); out.append(("F", m.group(0), m.start(), m.end())); pos = m.end()
    lines(md[pos:], pos); return out
# tag stripping: a plain '<[^>]+>' stripper would also match LaTeX
# inequality pairs ('...N<8M ... M>...') ACROSS display-math spans, so a span byte-identical to a span of a replaced Equation block failed the
# substring test once both were normalised in different contexts. Now only real HTML tags are stripped: a known tag name followed by
# well-formed attributes (name[=value]) and '>' (Marker/markdownify/GT-table tags).
HTML_TAG = re.compile(r"</?(?:math|span|sup|sub|b|i|u|s|em|strong|br|a|p|div|img|table|thead|tbody|tfoot|tr|td|th|caption|colgroup|col|"
                      r"h[1-6]|ul|ol|li|pre|code|blockquote|hr|del|ins|mark|small|font|center|section|figure|figcaption|content-ref)"
                      r"(?:\s+[A-Za-z_:][-A-Za-z0-9_:.]*(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))?)*\s*/?>", re.I)
def nz(x):   # content normalisation shared by both sides of the provenance test: NFKC, html tags, whitespace, '$', '\\', '|', md emphasis
    return re.sub(r"[\s$\\|*_]", "", unicodedata.normalize("NFKC", HTML_TAG.sub("", x)))
def f_regions(rmd, md, inj_f, rep, inj_other, oracled_iv=()):
    """Diff the reference and arm pages unit by unit; merge adjacent non-equal opcodes into regions. A region is VALID formula-stage output iff
    (i) every arm-side unit is injected content (an injected GT formula rendering, or other injected GT content of this arm) and at least one is
    an injected GT formula, and (ii) every ref-side unit lies inside the plain text of a predicted Equation html that the F oracle replaced
    (rep; the whole Equation html is F-stage output). Units outside regions are identical by construction (= rule (b): text outside the
    replaced formula span(s) identical to the reference). Returns [(ref_start, ref_end, valid)]."""
    U, V = units(rmd), units(md); fset = {nz(x) for x in inj_f}; oset = [nz(x) for x in inj_other]; R = [nz(x) for x in rep]
    VT = dedent_align(U, V, fset, R)
    ops = [o for o in difflib.SequenceMatcher(None, [u[1] for u in U], VT, autojunk=False).get_opcodes()]
    regs, cur = [], None
    for t, i1, i2, j1, j2 in ops:
        if t == "equal":
            if cur: regs.append(cur); cur = None
            continue
        cur = [cur[0], i2, cur[2], j2] if cur else [i1, i2, j1, j2]
    if cur: regs.append(cur)
    out = []
    for i1, i2, j1, j2 in regs:
        arm = [nz(v[1]) for v in V[j1:j2]]
        # Marker's own structural markup at line start (heading '#', bullet, quote, list number) is not content: stripped before
        # the coverage test of ARM-side lines only (the unit diff itself still compares the full lines, so markup changes are not hidden)
        armc = [nz(re.sub(r"^\s*(#{1,6}|[-*+>]|\d+[.)])\s+", "", v[1])) for v in V[j1:j2]]
        arm_ok = any(x in fset for x in arm) and all(x in fset or covered(x, oset) or covered(y, oset) for x, y in zip(arm, armc))
        ref_ok = all(any(nz(u[1]) in y for y in R) or any(a0 <= u[2] and u[3] <= a1 for a0, a1 in oracled_iv) for u in U[i1:i2])
        rs = U[i1][2] if i1 < len(U) else len(rmd); re_ = U[i2 - 1][3] if i2 > i1 else rs
        out.append((rs, re_, arm_ok and ref_ok and i2 > i1))
    return out, U
# ---- KNOWN MARKER RENDERER COUPLING, whitespace only ----
# Marker's HTMLRenderer.extract_html applies textwrap.dedent to the WHOLE page html; replacing predicted Equation blocks (whose multi-line LaTeX
# contributes unindented lines) by empty placeholders can raise the page's common margin, and Marker then strips that margin from every line, incl.
# lines of an UNREPLACED predicted formula. Allowance, exactly this and nothing wider: an arm display-math unit is aligned to a reference unit iff
#   (i) the reference unit is a display formula NOT inside any replaced Equation's markdown, and the arm unit is NOT an injected formula;
#   (ii) line by line: identical, or the reference line starts with k spaces and the arm line == reference line[k:] (leading spaces only);
#   (iii) the same k >= 1 on every changed line, and the same k for every such unit on the page (one page-level margin).
# Aligned units count as unchanged for the region diff; counted in DEDENT_LOG (info_gatefix4_dedent_*).
DEDENT_LOG = []
def _dedent_k(r, a):
    rl, al = r.split("\n"), a.split("\n")
    if len(rl) != len(al) or r == a: return None
    k = next((len(x) - len(y) for x, y in zip(rl, al) if x != y), 0)
    if k < 1: return None
    for x, y in zip(rl, al):   # EVERY indented reference line loses exactly k spaces; every unindented line is identical
        if x.startswith(" "):
            if not x.startswith(" " * k) or y != x[k:]: return None
        elif y != x: return None
    return k
def dedent_align(U, V, fset, R):
    VT = [v[1] for v in V]; ws = lambda t: re.sub(r"\s+", "", t)
    ref_c = [u for u in U if u[0] == "F" and not any(nz(u[1]) in y for y in R)]
    raw_arm = collections.Counter(v[1] for v in V)
    cand = []; used = set()
    for j, v in enumerate(V):
        if v[0] != "F" or nz(v[1]) in fset: continue
        for u in ref_c:
            if id(u) in used or raw_arm[u[1]] or ws(u[1]) != ws(v[1]): continue
            k = _dedent_k(u[1], v[1])
            if k: cand.append((j, u, k)); used.add(id(u)); break
    if cand and len({k for _, _, k in cand}) == 1:
        for j, u, k in cand: VT[j] = u[1]
        DEDENT_LOG.append((len(cand), cand[0][2]))
    return VT
def covered(x, pieces):
    """x (normalised) is a substring of one injected piece, or is entirely made of injected pieces (longest first)."""
    if not x: return True
    if any(x in y for y in pieces if y): return True
    for y in sorted({y for y in pieces if y}, key=len, reverse=True): x = x.replace(y, "")
    return not x
def doubled_injected(md, inj_strings):
    """'$$$$' / '$$\n$$' occurrences that overlap injected content. A '$$\n$$' that is exactly the join of two display spans is Marker's native
    rendering of consecutive display equations and is not counted."""
    iv = []
    for s in inj_strings:
        if not s: continue
        st = 0
        while (k := md.find(s, st)) >= 0: iv.append((k, k + len(s))); st = k + 1
    spans = [(m.start(), m.end()) for m in DISP.finditer(md)]; ends = {e for _, e in spans}; starts = {b for b, _ in spans}
    n = 0
    for pat in ("$$$$", "$$\n$$"):
        st = 0
        while (k := md.find(pat, st)) >= 0:
            st = k + 1; e = k + len(pat)
            if pat == "$$\n$$" and (k + 2) in ends and (k + 3) in starts: continue
            if any(a < e and k < b for a, b in iv): n += 1
    return n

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
    rf = Path(a.ref) / (Path(n).stem + ".md"); rmd = rf.read_text(encoding="utf-8") if rf.exists() else ""
    inj_f = ["$$\n" + gt_latex(L[i]) + "\n$$" for i in ids.get("F", [])] + ["$$" + gt_latex(L[i]) + "$$" for i in ids.get("F", [])]
    inj_o = [L[i].get("text") or "" for i in ids.get("T", [])] + [L[i].get("html") or "" for i in ids.get("Tab", [])]
    k2 = doubled_injected(md, inj_f + inj_o)
    if k2: flag("page_doubled_$$", n, f"{k2} doubled '$$' occurrence(s) overlapping injected content")
    dd = lambda x: x.count("$$$$") + x.count("$$\n$$")
    if dd(md) > dd(rmd): cnt["info_doubled_$$_excess_not_injected"] += 1   # predicted content (e.g. Marker's own table HTML): info only
    for k, c in ps.get("tok_bad", []): flag("V_token_count_not_1", n, f"{k} x{c}")
    for i in ids.get("T", []):
        t = L[i].get("text") or ""; cnt["T_injected"] += 1
        if norm(t) in nmd: cnt["T_ok"] += 1
        elif norm(html.escape(t, quote=False)) in nmd or norm(re.sub(r"(?<!\\)_", r"\\_", t)) in nmd: flag("T_MALFORMED_escaped", n, t[:60])
        else: flag("T_MISSING", n, (L[i]["category_type"], t[:60]))
    cnt["T_absent_furniture"] += len(ids.get("T_furniture", [])); cnt["T_absent_no_item"] += len(ids.get("T_no_item", []))
    cnt["Tab_gt_annotation_defect_not_injected"] += ps.get("oracle", {}).get("Tab_dropped_annotation_defect", 0)
    for i in ids.get("F", []):
        s = gt_latex(L[i]); cnt["F_injected"] += 1
        if ("$$\n" + s + "\n$$") in md or ("$$" + s + "$$") in md: cnt["F_ok"] += 1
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
        rtext = rf.read_text(encoding="utf-8"); regs = None; pos = 0
        for cat, b in blocks(rtext):
            bs = rtext.find(b, pos); be = bs + len(b); pos = be
            if cat in skip: continue
            cnt[f"ref_{cat}_blocks"] += 1
            if b not in md:
                # a changed block counts as F-stage output only if every changed unit inside it lies in a VALID F region (f_regions):
                # its text outside the replaced predicted Equation output is identical to the reference. Otherwise collateral.
                if "F" in stages:
                    if regs is None:
                        prov = ids.get("F_replaced_pred_md")
                        if prov is None: prov = ids.get("F_replaced_pred_text", []); cnt["info_F_provenance_get_text_fallback_pages"] += 1
                        ov, p2 = [], 0
                        for c2, b2 in blocks(rtext):
                            s2 = rtext.find(b2, p2); p2 = s2 + len(b2)
                            if c2 in skip: ov.append((s2, s2 + len(b2)))
                        regs, _ = f_regions(rtext, md, inj_f, prov, inj_o, ov)
                    U = [u for u in units(rtext) if bs <= u[2] and u[3] <= be]
                    W = [(r0, r1, ok) for r0, r1, ok in regs if r0 < be and bs < r1]
                    if W and all(ok for _, _, ok in W):
                        cnt[f"ref_{cat}_block_from_replaced_pred_formula"] += 1; continue
                flag(f"COLLATERAL_{cat}_block_changed", n, b[:50])
if DEDENT_LOG: cnt["info_gatefix4_dedent_units"] = sum(n for n, _ in DEDENT_LOG); cnt["info_gatefix4_dedent_pages"] = len(DEDENT_LOG)
nbad = sum(v for k, v in cnt.items() if any(w in k for w in ("MALFORMED", "MISSING", "COLLATERAL")) or k in ("page_doubled_$$", "V_token_count_not_1"))
print(f"[{a.arm}] {a.md}  pages={len(names)}  MALFORMED_TOTAL={nbad}  " + "  ".join(f"{k}={v}" for k, v in sorted(cnt.items())))
for k, v in bad.items():
    print(f"   {k}: {len(v)} items on {len(set(x[0] for x in v))} pages; e.g. {v[:a.show]}"[:600])
