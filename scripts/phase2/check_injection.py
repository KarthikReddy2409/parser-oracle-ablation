# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Injection CORRECTNESS check (run before reporting any oracle table, every tool). DEV ONLY. No model runs.
Catches bugs that cached and fresh paths share: for every GT item an arm injects, verify it appears in the output markdown in the form the
OmniDocBench evaluator expects.
  F   (display formula): GT latex (outer $$ stripped) present as exactly one $$ pair: a line '$$', the latex, a line '$$'; no '$$' inside;
      no doubled '$$\\n$$' anywhere in the page md.
  Tab (table): GT html present verbatim (whitespace-insensitive) and starts with <table.
  T   (text): GT text present (whitespace/NFKC-insensitive). If only MinerU's markdown-escaped form is present: MALFORMED if the text contains
      inline math '$' (math no longer parses), ESCAPED-TEXT otherwise (MinerU's own escaping of * _ etc.; reported, not counted as malformed).
      Not present: ABSENT-DISCARDED if the GT category is one MinerU discards and the evaluator ignores (header/footer/page_number/page_footnote),
      else MISSING.
Also reports COLLATERAL deletions: predicted inline_formula spans inside a GT display-equation box that the T oracle removes (F content lost).
Injected items are recomputed with the harness's own Oracle on the cached model output (= exactly what inject() does; fresh arms use the same
assignment because their layout pass is identical to the cache).
GENERAL COLLATERAL (same rule as the Docling/Marker checkers; needs --ref = the no-oracle reference arm of the same base:
  baseline for P arms, S-LRO for G arms): every markdown block of the reference (blank-line separated) whose category the arm does NOT oracle
  (formula '$$' blocks, '<table' blocks, images '![', text) must be present verbatim in the arm md, else COLLATERAL_<cat>_block_changed.
  SPLIT: a reference block that is not identical in the arm is split into parts by category (table html, display-math spans,
  image lines, text lines; MinerU emits image+caption and caption+table in ONE block) and each part must match an arm part of the same category EXACTLY, with multiplicity
  (a ref text line found only inside an arm table cell does not count).
  Documented allowances only: (1) F arms: display-math parts skipped (formula-span allowance); S-F-anylabel only: a text line whose pieces
  outside inline $..$ spans are present (GT latex rendered inline in inline-labelled boxes, by design); (2) T arms: a formula block that differs only in its trailing \tag{..} is accepted (= MinerU's
  formula_number stage merging GT caption text, T_ok_as_formula_tag), counted ref_formula_block_tag_from_T.
Usage: check_injection.py <split> <arm> <md_dir> --cache-p DIR --cache-g DIR [--ref DIR] [--show N]"""
import argparse, json, re, sys, unicodedata, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import mineru_harness as H
from mineru.backend.pipeline.pipeline_middle_json_mkcontent import escape_special_markdown_char

DISCARD = {"header", "footer", "page_number", "page_footnote"}
# predicted labels whose blocks MinerU puts in discarded_blocks (never in md): pipeline_magic_model __build_return_blocks discards
# HEADER (header, header_image), FOOTER (footer, footer_image), PAGE_NUMBER (number), PAGE_FOOTNOTE (footnote), ASIDE_TEXT (aside_text).
# 'aside_text' is a discarded label as well (it does not occur on dev).
PRED_DISCARD_LABELS = {"header", "footer", "footnote", "number", "header_image", "footer_image", "aside_text"}
DISPF = re.compile(r"\$\$(?:(?!\$\$).)*\$\$", re.S)
def md_parts(md):   # split checker: every blank-line block -> parts by category; MinerU emits image+caption, caption+table in ONE block
    out = []
    for b in re.split(r"\n\s*\n", md):
        b = b.strip()
        if not b: continue
        if DISPF.fullmatch(b): out.append(("formula", b)); continue
        rest = b
        for rx, cat in ((r"<table.*?</table>", "table"), (r"\$\$.*?\$\$", "formula")):
            out += [(cat, m.group(0)) for m in re.finditer(rx, rest, re.S)]; rest = re.sub(rx, "\n", rest, flags=re.S)
        out += [("image" if ln.strip().startswith("![") else "text", ln.strip()) for ln in rest.split("\n") if ln.strip()]
    return out
def norm(s): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))
from mineru.backend.utils.formula_number import normalize_formula_tag_content
def _inj_bbox(g, b):   # same geometry as Oracle.inject (P base: GT box clipped to the assigned block; G base: block box)
    gb = g["_box"]; bb = b["bbox"] if base == "G" else [max(gb[0], b["bbox"][0]), max(gb[1], b["bbox"][1]), min(gb[2], b["bbox"][2]), min(gb[3], b["bbox"][3])]
    return [int(round(v)) for v in bb]

ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("arm"); ap.add_argument("md"); ap.add_argument("--cache-p"); ap.add_argument("--cache-g")
ap.add_argument("--ref"); ap.add_argument("--bad-pages-out", help="write the names of pages with any malformed item to this file (NOT printed; test-safe)"); ap.add_argument("--show", type=int, default=3); ap.add_argument("--title-label", default="paragraph_title"); a = ap.parse_args()
H.GT2LABEL["title"] = a.title_label; H.TEXT_GT.add("title")
base, stages = H.ARMS[a.arm]; stages = set(stages); gt = H.GT(); orc = H.Oracle(gt, base, stages); cache = Path(a.cache_p if base == "P" else a.cache_g)
st = json.load(open(Path(a.md) / "_stats.json")); names = [l.strip() for l in open(H.ROOT / f"splits/{a.split}.txt") if l.strip()]
cnt = collections.Counter(); bad = collections.defaultdict(list)
for n in names:
    gt.size[n] = tuple(st["pages"][n]["render_size"]); res = json.load(open(cache / f"{Path(n).stem}.json"))
    md = (Path(a.md) / f"{Path(n).stem}.md").read_text(encoding="utf-8"); nmd = norm(md); lines = md.split("\n")
    if "$$\n$$" in md: cnt["page_doubled_$$"] += 1; bad["page_doubled_$$"].append(n)
    if stages & {"F", "Fany"}:
        m, _ = orc.f_match(n, res)
        for g in {id(v): v for v in m.values()}.values():
            s = H.gt_latex(g); cnt["F_injected"] += 1
            if not s: cnt["F_empty_gt"] += 1; continue
            if "$$" in s: cnt["F_MALFORMED"] += 1; bad["F_MALFORMED"].append((n, s[:60])); continue
            # display blocks in md: text between a '$$' line and the next '$$' line; MinerU's formula_number post-processing may append \tag{..}
            blocks_md = re.findall(r"(?:^|\n)\$\$\n(.*?)\n\$\$(?=\n|$)", md, flags=re.S); ns = norm(s)
            gt_tags = len(re.findall(r"\\tag\{", s))
            hit = [b for b in blocks_md if norm(b) == ns or norm(re.sub(r"(\\tag\{[^{}]*\})+\s*$", "", b)) == norm(re.sub(r"(\\tag\{[^{}]*\})+\s*$", "", s))]
            if any(norm(b) == ns for b in hit): cnt["F_ok"] += 1
            elif hit:
                extra = len(re.findall(r"\\tag\{", hit[0])) - gt_tags
                if len(re.findall(r"\\tag\{", hit[0])) > 1: cnt["F_MALFORMED_double_tag"] += 1; bad["F_MALFORMED_double_tag"].append((n, hit[0][-40:]))
                else: cnt["F_ok_native_tag_appended" if extra > 0 else "F_ok_tag_removed"] += 1
            elif re.search(r"(?<!\$)\$" + re.escape(s) + r"\$(?!\$)", md) or (ns and ("$" + ns + "$") in nmd and ("$$" + ns + "$$") not in nmd):
                cnt["F_rendered_inline"] += 1; bad["F_rendered_inline"].append((n, s[:50]))
            elif ns in nmd: cnt["F_MALFORMED"] += 1; bad["F_MALFORMED"].append((n, "present but not as one $$ pair: " + s[:50]))
            else: cnt["F_MISSING"] += 1; bad["F_MISSING"].append((n, s[:60]))
    if "Tab" in stages:
        m, _ = orc.tab_match(n, res); cnt["Tab_gt_annotation_defect_not_injected"] += orc.tab_defects[n]
        for g in {id(v): v for v in m.values()}.values():
            h = g.get("html") or ""; cnt["Tab_injected"] += 1
            if not h.strip().startswith("<table"): cnt["Tab_MALFORMED"] += 1; bad["Tab_MALFORMED"].append((n, h[:60]))
            elif norm(h) in nmd: cnt["Tab_ok"] += 1
            else: cnt["Tab_MISSING"] += 1; bad["Tab_MISSING"].append((n, h[:60]))
    if "T" in stages:
        pairs, _ = orc.t_assign(n, res); blocks = [b for _, b in pairs]
        for g, b in pairs:
            t = g.get("text") or ""
            if not t.strip(): cnt["T_empty_gt"] += 1; continue
            cnt["T_injected"] += 1
            if norm(t) in nmd: cnt["T_ok"] += 1
            elif norm(escape_special_markdown_char(t)) in nmd:
                k = "T_MALFORMED_escaped_math" if "$" in t else "T_escaped_text"; cnt[k] += 1; bad[k].append((n, t[:60]))
            elif g["category_type"] == "equation_caption" and re.search(r"\\tag\{" + re.escape(t.strip().strip("()（）").strip()) + r"\}", md):
                cnt["T_ok_as_formula_tag"] += 1   # MinerU formula_number post-processing merged the (GT) number into the adjacent formula as \tag{..}
            elif g["category_type"] in DISCARD: cnt["T_absent_discarded"] += 1
            elif b.get("label") in PRED_DISCARD_LABELS: cnt["T_absent_in_pred_discarded_block"] += 1   # injected correctly; the (predicted) layout label
                # header/footer/footnote/number/aside_text makes MinerU leave the block out of the md = a layout (LRO-stage) error, not an injection error
            elif b.get("label") == "formula_number" and any(norm(x) == norm(normalize_formula_tag_content(t)) for x in re.findall(r"\\tag\{([^{}]*)\}", md)):
                cnt["T_lost_merged_into_formula_tag"] += 1   # predicted label formula_number: MinerU's formula_number stage merged the (GT) text into the
                # adjacent display equation as \tag{..} (non-equation_caption GT category) -> text lost to a layout-label error
            elif any(r is not b and r.get("label") in PRED_DISCARD_LABELS and H.center_in(_inj_bbox(g, b), r["bbox"]) for r in res):
                cnt["T_absent_span_in_pred_discarded_block"] += 1   # injected span's centre lies in an overlapping predicted discarded-label block
                # (e.g. header_image): MinerU's span matching puts it there and discards it = layout-label error
            else: cnt["T_MISSING"] += 1; bad["T_MISSING"].append((n, g["category_type"], t[:60]))
        for r in res:
            if r.get("label") == "ocr_text" and orc.protected(n, r["bbox"]) and any(H.center_in(r["bbox"], bb["bbox"]) for bb in blocks):
                cnt["T_protected_text_spans"] += 1
                tx = r.get("text", "")
                if norm(tx) and norm(tx) not in nmd and norm(escape_special_markdown_char(tx)) not in nmd:
                    cnt["COLLATERAL_text_deleted_by_T"] += 1; bad["COLLATERAL_text_deleted_by_T"].append((n, tx[:40]))
        if base == "P":
            for g in [x for x in gt.items(n) if x["category_type"] == "equation_isolated"]:
                k = [r for r in res if r.get("label") == "inline_formula" and H.center_in(r["bbox"], g["_box"]) and orc.protected(n, r["bbox"]) and any(H.center_in(r["bbox"], bb["bbox"]) for bb in blocks)]
                lost = [r for r in k if norm(r.get("latex", "")) and norm(r.get("latex", "")) not in nmd]
                if k: cnt["T_protected_eq_spans"] += 1
                if lost: cnt["COLLATERAL_F_deleted_by_T"] += 1; bad["COLLATERAL_F_deleted_by_T"].append((n, len(lost)))
    if a.ref and Path(a.ref).resolve() != Path(a.md).resolve() and (Path(a.ref) / f"{Path(n).stem}.md").exists():
        skip = (({"text"} if "T" in stages else set()) | ({"formula"} if stages & {"F", "Fany"} else set()) | ({"table"} if "Tab" in stages else set()))
        TAG = lambda x: re.sub(r"(\\tag\{[^{}]*\})+\s*(?=\n\$\$\s*$)", "", x)
        ref_parts = md_parts((Path(a.ref) / f"{Path(n).stem}.md").read_text(encoding="utf-8")); arm_parts = collections.Counter(md_parts(md))
        arm_tag = collections.Counter(TAG(x) for c, x in arm_parts.elements() if c == "formula"); arm_text = [x for c, x in arm_parts.elements() if c == "text"]
        for cat, x in ref_parts:
            if cat in skip: continue
            cnt[f"ref_{cat}_parts"] += 1
            if arm_parts[(cat, x)] > 0: arm_parts[(cat, x)] -= 1; continue   # exact part of the same category, with multiplicity
            if cat == "formula" and "T" in stages and arm_tag[TAG(x)] > 0:
                arm_tag[TAG(x)] -= 1; cnt["ref_formula_block_tag_from_T"] += 1; continue
            if cat == "text" and "Fany" in stages and "$" in x:
                pieces = [y.strip() for y in re.split(r"(?<!\$)\$[^$]+\$(?!\$)", x) if y.strip()]
                if any(all(y in t for y in pieces) for t in arm_text):
                    cnt["ref_text_inline_formula_replaced_anylabel"] += 1; continue   # S-F-anylabel: GT latex in inline-labelled boxes (by design)
            cnt[f"COLLATERAL_{cat}_block_changed"] += 1; bad[f"COLLATERAL_{cat}_block_changed"].append((n, x[:50]))
nbad = sum(v for k, v in cnt.items() if any(w in k for w in ("MALFORMED", "MISSING", "COLLATERAL")) or k == "page_doubled_$$")
if a.bad_pages_out:
    _bp = sorted({x[0] for v in bad.values() for x in v})
    with open(a.bad_pages_out, "w") as _fh: _fh.write("".join(p + "\n" for p in _bp))
    print(f"bad pages written: {len(_bp)}")
print(f"[{a.arm}] {a.md}  pages={len(names)}  MALFORMED_TOTAL={nbad}  " + "  ".join(f"{k}={v}" for k, v in sorted(cnt.items())))
for k, v in bad.items():
    pages = collections.Counter(x[0] if isinstance(x, tuple) else x for x in v)
    print(f"   {k}: {len(v)} items on {len(pages)} pages; e.g. {[x for x in v[:a.show]]}"[:600])
