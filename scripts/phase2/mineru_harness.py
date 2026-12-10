# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""MinerU 3.4.0 (pipeline backend) oracle harness. DEV ONLY. Runs MinerU in-process through its own `do_parse` (same entry the CLI's
local API server calls) and patches stage callables at runtime. No MinerU source is copied.

Arms (base pass, oracle stages). MinerU layout + reading order = ONE coupled stage (LRO). GT layout = pass G.
  baseline (P,-) | S-LRO (G,-) | S-T (P,T) | S-F (P,F) | S-Tab (P,Tab) | all (G,T+F+Tab)
  LOO-LRO (P,T+F+Tab) | LOO-T (G,F+Tab) | LOO-F (G,T+Tab) | LOO-Tab (G,T+F)

Commands
  run       <pagelist> <out> --arm A [--cache DIR]   FRESH run: models execute; the oracle stages are patched out inside BatchAnalyze
                                                     (layout -> GT blocks; text OCR is NOT skipped (since v3, rule b: spans protected from
                                                     the T oracle must be the Pass P spans); MFR skipped for GT-matched display formulas;
                                                     table models skipped for GT-matched tables); GT injected with the shared
                                                     injection code. --cache stores the raw per-page model output (pre-injection) = pass P / G.
  assemble  <pagelist> <out> --arm A --cache-p D --cache-g D   CACHED arm: no model stage runs; batch_image_analyze is replaced by
                                                     cached P/G output + the same injection, then MinerU's unchanged middle-json/markdown code.
Pages are processed in chunks of 20 in split-file order; inside a chunk documents are ordered by their short staged name
(identical to scripts/infer/run_mineru.py + CLI: sorted directory listing, one processing window since 20 <= 64).
Per-run stats (render sizes, np_img spans at finalize, matched/dropped GT counts, timings) -> <out>/_stats.json."""
import argparse, traceback, copy, json, os, shutil, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "infer")); from common import ROOT, IMAGES, SHORT, staged, read_list
os.environ.update(MINERU_TOOLS_CONFIG_JSON=str(ROOT / "models/mineru/mineru.json"), MINERU_MODEL_SOURCE="local", MINERU_DEVICE_MODE="cpu",
                  HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HOME=str(ROOT / "models/hf_cache"))

ARMS = {"baseline": ("P", ()), "S-LRO": ("G", ()), "S-T": ("P", ("T",)), "S-F": ("P", ("F",)), "S-Tab": ("P", ("Tab",)),
        "all": ("G", ("T", "F", "Tab")), "LOO-LRO": ("P", ("T", "F", "Tab")), "LOO-T": ("G", ("F", "Tab")),
        "LOO-F": ("G", ("T", "Tab")), "LOO-Tab": ("G", ("T", "F")),
        "S-F-anylabel": ("P", ("Fany",))}   # SECONDARY arm: GT latex on ANY formula box (display or inline label) with IoU>=0.5; labels unchanged
def gt_latex(d):
    """GT equation_isolated latex carries its own $$...$$ delimiters (414/414 on dev); MinerU wraps formula output in $$ again
    when rendering md, so strip one outer pair (otherwise '$$\n$$...$$\n$$')."""
    s = (d.get("latex") or "").strip()
    if s.startswith("$$") and s.endswith("$$") and len(s) >= 4: s = s[2:-2].strip()
    return s
# GT category -> MinerU PP-DocLayoutV2 label (title -> paragraph_title). Unlisted = dropped (counted).
GT2LABEL = {"text_block": "text", "title": "paragraph_title", "code_txt": "text", "reference": "text", "equation_explanation": "text",
            "equation_caption": "formula_number", "figure_caption": "figure_title", "table_caption": "figure_title",
            "figure_footnote": "vision_footnote", "table_footnote": "vision_footnote", "header": "header", "footer": "footer",
            "page_number": "number", "page_footnote": "footnote", "equation_isolated": "display_formula", "table": "table", "figure": "image"}
TEXT_GT = {k for k, v in GT2LABEL.items() if v not in ("display_formula", "table", "image")}   # GT items whose `text` the T oracle injects
# Rule (b): an oracle never changes another stage's output. The T oracle must not delete/alter predicted spans whose centre lies
# inside a GT box of another category (display equation, table, figure).
PROTECT_FROM_T = {"equation_isolated", "table", "figure"}
# Rule (a): injected GT reaches the evaluator verbatim. Registry of injected content used by the render-time patches in main().
INJ = {"text": {}, "latex": set(), "pred_text": set()}

def box(poly, sx=1.0, sy=1.0):
    xs, ys = poly[0::2], poly[1::2]; return [min(xs) * sx, min(ys) * sy, max(xs) * sx, max(ys) * sy]
def inter(a, b): return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
def area(a): return max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
def iou(a, b): i = inter(a, b); u = area(a) + area(b) - i; return i / u if u > 0 else 0.0
def center_in(r, b): cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2; return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]

class GT:
    """GT per page in rendered-pixel coordinates (scaled if the render size differs from the GT page size; recorded in stats)."""
    def __init__(self):
        from oracle_common import source_json   # transplants: ORACLE_SOURCE_JSON (unset = official GT, output-neutral)
        d = json.load(open(source_json(ROOT), encoding="utf-8"))
        self.pages = {p["page_info"]["image_path"].split("/")[-1]: p for p in d}; self.size = {}
    def items(self, page):
        p = self.pages[page]; W, H = self.size.get(page, (p["page_info"]["width"], p["page_info"]["height"]))
        sx, sy = W / p["page_info"]["width"], H / p["page_info"]["height"]
        return [dict(e, _i=i, _box=box(e["poly"], sx, sy)) for i, e in enumerate(p["layout_dets"])]

# F/Tab matching threshold on predicted layout (all three harnesses import greedy_iou). Main setting 0.5, fixed a priori; ORACLE_IOU_THR is
# used ONLY for the threshold-sensitivity arms. Unset -> 0.5 (output-neutral).
IOU_THR = float(os.environ.get("ORACLE_IOU_THR", "0.5"))
# T-oracle coverage threshold on predicted layout (GT text item -> block covering >= TCOV_THR of the GT box). Main setting 0.5, fixed a priori;
# ORACLE_TCOV_THR is used ONLY for the text-matching sensitivity arms (IJDAR, 2026-12-08). Unset -> 0.5 (output-neutral).
TCOV_THR = float(os.environ.get("ORACLE_TCOV_THR", "0.5"))

def greedy_iou(gts, preds, thr=None):
    """one-to-one, IoU-descending; returns {id(pred): gt}"""
    thr = IOU_THR if thr is None else thr
    pairs = sorted(((iou(g["_box"], p["bbox"]), gi, pi) for gi, g in enumerate(gts) for pi, p in enumerate(preds)), reverse=True)
    ug, up, m = set(), set(), {}
    for v, gi, pi in pairs:
        if v < thr: break
        if gi in ug or pi in up: continue
        ug.add(gi); up.add(pi); m[id(preds[pi])] = gts[gi]
    return m

class Oracle:
    def __init__(self, gt, base, stages):
        from mineru.utils.model_utils import TEXT_REGION_LABELS
        self.gt, self.base, self.stages, self.ocr_labels = gt, base, set(stages), set(TEXT_REGION_LABELS)
        self.counts = {}   # page -> dict of matched/dropped counts (last computed)
    def protected(self, page, bbox):
        """Rule (b) ownership: a predicted span belongs to the SMALLEST GT box containing its centre; it is protected from the T oracle iff
        that owner is a display equation / table / figure (nested GT text inside a figure, e.g. a logo caption, owns its span)."""
        own = [g for g in self.gt.items(page) if center_in(bbox, g["_box"])]
        return bool(own) and min(own, key=lambda g: area(g["_box"]))["category_type"] in PROTECT_FROM_T
    def _blocks(self, res, labels): return [r for r in res if r.get("label") in labels]
    def t_assign(self, page, res):
        """GT text items -> predicted OCR-region block: identity under GT layout, else max inter/GT-area >= 0.5. Returns [(gt, block)], dropped."""
        gts = [g for g in self.gt.items(page) if g["category_type"] in TEXT_GT]; blocks = self._blocks(res, self.ocr_labels); out = []; drop = 0
        for g in gts:
            if self.base == "G": b = [r for r in blocks if r.get("_gt_id") == g["_i"]]
            else:
                sc = [(inter(g["_box"], r["bbox"]) / max(area(g["_box"]), 1e-9), k) for k, r in enumerate(blocks)]
                b = [blocks[max(sc)[1]]] if sc and max(sc)[0] >= TCOV_THR else []
            if b: out.append((g, b[0]))
            else: drop += 1
        return out, drop
    def f_match(self, page, res):
        gts = [g for g in self.gt.items(page) if g["category_type"] == "equation_isolated"]
        preds = self._blocks(res, {"display_formula", "inline_formula"} if "Fany" in self.stages else {"display_formula"})
        m = {id(r): g for r in preds for g in gts if r.get("_gt_id") == g["_i"]} if self.base == "G" else greedy_iou(gts, preds)
        return m, len(gts) - len(m)
    def tab_match(self, page, res):
        """GT tables whose html is not HTML (does not start with <table) are ANNOTATION DEFECTS: never injected,
        the predicted table is kept, counted separately as Tab_dropped_annotation_defect (self.tab_defects[page])."""
        from oracle_common import split_gt_tables   # shared rule, same predicate for all tools
        gts, ndef = split_gt_tables(self.gt.items(page))
        self.tab_defects = getattr(self, "tab_defects", {}); self.tab_defects[page] = ndef
        preds = self._blocks(res, {"table"})
        m = {id(r): g for r in preds for g in gts if r.get("_gt_id") == g["_i"]} if self.base == "G" else greedy_iou(gts, preds)
        return m, len(gts) - len(m)
    def gt_layout(self, page, size):
        """GT blocks as PP-DocLayoutV2 items, in GT reading order (None-order items after, by y,x). Unmapped categories dropped."""
        from mineru.model.layout.pp_doclayoutv2 import PP_DOCLAYOUT_V2_LABELS
        from mineru.utils.bbox_utils import normalize_to_int_bbox
        its = [g for g in self.gt.items(page) if g["category_type"] in GT2LABEL]
        its.sort(key=lambda g: (g.get("order") is None, g.get("order") if g.get("order") is not None else 0, g["_box"][1], g["_box"][0]))
        out = []
        for g in its:
            bb = normalize_to_int_bbox(g["_box"], image_size=(size[1], size[0]))
            if bb is None: continue
            lab = GT2LABEL[g["category_type"]]
            out.append({"cls_id": PP_DOCLAYOUT_V2_LABELS.index(lab), "label": lab, "score": 1.0, "bbox": bb, "index": len(out) + 1, "_gt_id": g["_i"]})
        return out
    def inject(self, page, res):
        """Shared by fresh and cached paths. Edits the per-page MinerU model output in place."""
        c = self.counts.setdefault(page, {})
        if self.base == "G":   # GT items absent from the GT-layout output (unmapped category, degenerate box, or removed by MinerU, e.g. nested text)
            c["L_dropped"] = len(self.gt.items(page)) - len({r["_gt_id"] for r in res if "_gt_id" in r})
        if self.stages & {"F", "Fany"}:
            m, c["F_dropped"] = self.f_match(page, res); c["F_matched"] = len(m)
            for r in res:
                if id(r) in m: r["latex"] = gt_latex(m[id(r)]); INJ["latex"].add(r["latex"].strip())
        if "Tab" in self.stages:
            m, c["Tab_dropped"] = self.tab_match(page, res); c["Tab_matched"] = len(m)
            if self.tab_defects[page]: c["Tab_dropped_annotation_defect"] = self.tab_defects[page]
            for r in res:
                if id(r) in m: r["html"] = m[id(r)].get("html", "")
        if "T" in self.stages:
            pairs, c["T_dropped"] = self.t_assign(page, res); c["T_assigned"] = len(pairs)
            blocks = {id(b): b for _, b in pairs}
            inb = lambda r: r.get("label") in ("ocr_text", "inline_formula") and any(center_in(r["bbox"], b["bbox"]) for b in blocks.values())
            def removable(r): return inb(r) and not self.protected(page, r["bbox"])
            c["T_protected_spans"] = sum(1 for r in res if inb(r) and self.protected(page, r["bbox"]))
            res[:] = [r for r in res if not removable(r)]
            INJ["pred_text"].update(r.get("text", "") for r in res if r.get("label") == "ocr_text")   # predicted spans kept (collision guard)
            for g, b in pairs:
                t = g.get("text") or ""
                if not t.strip(): continue
                bb = b["bbox"] if self.base == "G" else [max(g["_box"][0], b["bbox"][0]), max(g["_box"][1], b["bbox"][1]), min(g["_box"][2], b["bbox"][2]), min(g["_box"][3], b["bbox"][3])]
                bb = [int(round(v)) for v in bb]
                res.append({"label": "ocr_text", "bbox": bb, "score": 1.0, "text": t}); INJ["text"].setdefault(t, []).append(bb)
        for r in res: r.pop("_gt_id", None)

def _is_injected_text_span(span):
    from mineru.utils.enum_class import ContentType
    if span.get("type") != ContentType.TEXT: return False
    # middle-json span bboxes are in PDF points (not render pixels), so match on exact content. Guard: a string that also exists as a kept
    # PREDICTED span anywhere in the run is never treated as injected (counted as a collision; MinerU default rendering kept).
    c = span.get("content", "")
    if c not in INJ["text"]: return False
    if c in INJ["pred_text"]: INJ["collisions"] = INJ.get("collisions", 0) + 1; return False
    return True

def install_verbatim_patches():
    """Rule (a): injected GT text/latex reach the markdown verbatim. Only spans whose content is a registered injected string (and not also a kept predicted string) are affected;
    with an empty registry (baseline, S-LRO, S-Tab) every wrapper delegates to MinerU unchanged.
      - _render_span: injected TEXT span -> raw content (no full-to-half normalisation, no markdown escaping).
      - merge_para_with_text: TEXT paragraph whose first text span is injected -> no leading-marker escape.
      - build_tagged_formula_content: injected latex that already has \\tag -> keep it, do not append a second tag.
      - _join_rendered_span: an injected TEXT span ending in a hyphen keeps its hyphen at a line join (MinerU removes it when the next line in
        the same paragraph starts lowercase); the separator is MinerU's own. Added 2026-12-08: with paragraph merges frozen, an injected GT
        block that ends mid-word ("for-") can be merged with the next block, and the dehyphenation altered injected content (rule a)."""
    import mineru.backend.pipeline.pipeline_middle_json_mkcontent as mk
    import mineru.backend.utils.formula_number as fn
    from mineru.utils.enum_class import BlockType, ContentType
    orig_render, orig_merge, orig_tag, orig_join = mk._render_span, mk.merge_para_with_text, fn.build_tagged_formula_content, mk._join_rendered_span
    def render(span, escape_markdown=True):
        if _is_injected_text_span(span):
            c = (span.get("content") or "").strip(); INJ.setdefault("rendered_verbatim", 0); INJ["rendered_verbatim"] += 1
            return (span["type"], c) if c else None
        return orig_render(span, escape_markdown=escape_markdown)
    def merge(para_block, *aa, **kw):
        if not aa and not kw and para_block.get("type") == BlockType.TEXT and not mk._is_fenced_code_block(para_block):
            first = next((sp for ln in para_block.get("lines", []) for sp in ln.get("spans", []) if sp.get("type") == ContentType.TEXT), None)
            if first is not None and _is_injected_text_span(first): return mk._merge_para_text(para_block)
        return orig_merge(para_block, *aa, **kw)
    def tag(formula_content, formula_number_block):
        fc = (formula_content or "").strip()
        if fc in INJ["latex"] and "\\tag" in fc:
            INJ.setdefault("tag_suppressed", 0); INJ["tag_suppressed"] += 1; return fc
        return orig_tag(formula_content, formula_number_block)
    def join(para_block, block_lang, line, line_idx, span_idx, span_type, content):
        c2, suffix = orig_join(para_block, block_lang, line, line_idx, span_idx, span_type, content)
        if c2 != content and _is_injected_text_span(line["spans"][span_idx]):
            INJ.setdefault("dehyphenation_suppressed", 0); INJ["dehyphenation_suppressed"] += 1; return content, suffix
        return c2, suffix
    mk._render_span, mk.merge_para_with_text, fn.build_tagged_formula_content, mk._join_rendered_span = render, merge, tag, join

# --- LAYOUT FREEZE: every MinerU label/survival heuristic downstream of the layout model that can react to
# oracle content is FROZEN to the reference run without oracles of the same base (Pass P arms -> baseline; Pass G arms -> S-LRO); the oracle only
# replaces content. Every run RECORDS its decisions to <out>/_decisions/<stem>.json (metadata only; keys = MagicModel block index, unique per page);
# --freeze-from DIR enforces DIR's decisions. Frozen decisions:
#   vertical  : MagicModel.__fix_text_block TEXT -> VERTICAL_TEXT (span height/width rule; injected GT spans carry block-level geometry)
#   code      : MagicModel.__fix_text_block code sub_type / guess_lang (language guess from text)
#   fallback  : fallback_inline_caption_fragments + fallback_leading_table_continuation_captions (TEXT/FOOTNOTE -> CAPTION, merge_prev pop)
#   fnum      : optimize_formula_number_blocks: formula_number merged into the adjacent equation (\tag) vs downgraded to TEXT (depends on latex)
#   listtype  : para_split __is_list_or_index_block (TEXT -> LIST / INDEX from line count + text)
#   listgroup : para_split __is_list_group (decides whether consecutive TEXT blocks may be merged)
#   merge     : para_split cross-block paragraph merges of TEXT / VERTICAL_TEXT block pairs (__merge_2_text_blocks /
#               __merge_2_vertical_text_blocks; the decision reads line geometry AND text: last span ending in a stop mark, next block
#               starting with a digit or capital, line counts). Key "<current index>><previous index>". A reference merge is re-applied with
#               MinerU's own merge action (lines appended, LINES_DELETED set); a reference non-merge is kept. Added 2026-12-08 (IJDAR bug fix:
#               before, these merges were NOT frozen and reacted to injected GT text on 217 test / 44 dev pages). LIST/INDEX merges need no
#               freeze: they are unconditional once the (frozen) list/index types are set.
# Counters per page in _stats.json pages[p]["freeze"]: FZ_override_<kind> (live decision differed and was replaced), FZ_ref_missing_<kind>,
# FZ_unenforceable_fnum (reference merged, merge impossible now: empty equation content).
DEC_KINDS = ("vertical", "code", "fallback", "fnum", "listtype", "listgroup", "merge")
def install_freeze_patches(st, CUR, DEC, ref_dir):
    import collections, copy as _copy
    import mineru.backend.pipeline.pipeline_magic_model as pmm
    import mineru.backend.utils.formula_number as fn
    import mineru.backend.pipeline.para_split as ps
    from mineru.utils.enum_class import BlockType
    REFC = {}
    def ref(p):
        if ref_dir is None or p is None: return None
        if p not in REFC:
            f = Path(ref_dir) / "_decisions" / (Path(p).stem + ".json")
            REFC[p] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
            if not REFC[p]: bump(p, "FZ_ref_file_missing")
        return REFC[p] or None
    def bump(p, k, n=1):
        d = st["pages"].setdefault(p, {}).setdefault("freeze", collections.Counter()) if p else st.setdefault("freeze_nopage", collections.Counter())
        d[k] = d.get(k, 0) + n
    def dec(p): return DEC.setdefault(p, {k: {} for k in DEC_KINDS})
    # A + B: MagicModel.__fix_text_block (vertical relabel, code sub_type/guess_lang)
    o_ftb, o_isv = pmm.MagicModel._MagicModel__fix_text_block, pmm.is_vertical_text_block_by_spans
    def ftb(block):
        p = CUR.get("page"); k = str(block.get("index")); r = ref(p); t0 = block["type"]
        if r is not None and t0 == BlockType.TEXT:
            rv = r["vertical"].get(k)
            if rv is None: bump(p, "FZ_ref_missing_vertical")
            else:
                want = rv == BlockType.VERTICAL_TEXT
                if want != bool(o_isv(block["spans"])): bump(p, "FZ_override_vertical")
                if want: block["type"] = BlockType.VERTICAL_TEXT
                pmm.is_vertical_text_block_by_spans = lambda spans: False
        try: out = o_ftb(block)
        finally: pmm.is_vertical_text_block_by_spans = o_isv
        if t0 == BlockType.TEXT: dec(p)["vertical"][k] = out["type"]
        if out["type"] == BlockType.CODE:
            live = [out.get("sub_type"), out.get("guess_lang")]
            if r is not None:
                rc = r["code"].get(k)
                if rc is None: bump(p, "FZ_ref_missing_code")
                else:
                    if rc != live: bump(p, "FZ_override_code")
                    for f, v in zip(("sub_type", "guess_lang"), rc):
                        if v is None: out.pop(f, None)
                        else: out[f] = v
            dec(p)["code"][k] = [out.get("sub_type"), out.get("guess_lang")]
        return out
    pmm.MagicModel._MagicModel__fix_text_block = staticmethod(ftb)
    # C: caption fallbacks (called back to back in MagicModel.__init__ on self.page_blocks)
    o_f1, o_f2 = pmm.fallback_inline_caption_fragments, pmm.fallback_leading_table_continuation_captions
    def f1(blocks, vmt):
        if ref(CUR.get("page")) is None: return o_f1(blocks, vmt)
        CUR["fb_live"] = _copy.deepcopy(blocks); o_f1(CUR["fb_live"], vmt)   # live result simulated on a copy (for the override counter only)
    def f2(blocks, vmt):
        p = CUR.get("page"); r = ref(p)
        if r is None: o_f2(blocks, vmt)
        else:
            lv = CUR.pop("fb_live"); o_f2(lv, vmt); live = {str(b["index"]): [b["type"], "merge_prev" in b] for b in lv}
            for b in blocks:
                k = str(b["index"]); rv = r["fallback"].get(k)
                if rv is None: bump(p, "FZ_ref_missing_fallback"); continue
                if rv != live.get(k): bump(p, "FZ_override_fallback")
                b["type"] = rv[0]
                if not rv[1]: b.pop("merge_prev", None)
        dec(p)["fallback"] = {str(b["index"]): [b["type"], "merge_prev" in b] for b in blocks}
    pmm.fallback_inline_caption_fragments, pmm.fallback_leading_table_continuation_captions = f1, f2
    # D: formula-number merge vs downgrade (optimize_formula_number_blocks looks append_formula_number_tag up in fn at call time)
    o_aft = fn.append_formula_number_tag
    def can_merge(eq):
        sp = fn.get_interline_equation_span(eq)
        return sp is not None and bool(fn._normalize_formula_content_for_tag(sp.get("content", "")))
    def aft(eq, fnb):
        p = CUR.get("page"); k = str(fnb.get("index")); r = ref(p)
        if r is None: res = o_aft(eq, fnb)
        elif r["fnum"].get(k):   # reference merged
            res = o_aft(eq, fnb)
            if not res: bump(p, "FZ_unenforceable_fnum")
        else:                    # reference downgraded (or never attempted a merge for this block)
            if can_merge(eq): bump(p, "FZ_override_fnum")
            res = False
        dec(p)["fnum"][k] = bool(res); return res
    fn.append_formula_number_tag = aft
    # E: para_split list/index typing and list-group decision (module-level names, looked up at call time)
    o_lt, o_lg = getattr(ps, "__is_list_or_index_block"), getattr(ps, "__is_list_group")
    def lt(block):
        live = o_lt(block); p = CUR.get("page"); k = str(block.get("index")); r = ref(p); out = live
        if r is not None:
            rv = r["listtype"].get(k)
            if rv is None: bump(p, "FZ_ref_missing_listtype")
            else:
                if rv != live: bump(p, "FZ_override_listtype")
                out = rv
        dec(p)["listtype"][k] = out; return out
    def lg(group):
        live = o_lg(group); p = CUR.get("page"); k = ",".join(str(b.get("index")) for b in group); r = ref(p); out = live
        if r is not None:
            rv = r["listgroup"].get(k)
            if rv is None: bump(p, "FZ_ref_missing_listgroup")
            else:
                if rv != live: bump(p, "FZ_override_listgroup")
                out = rv
        dec(p)["listgroup"][k] = out; return out
    setattr(ps, "__is_list_or_index_block", lt); setattr(ps, "__is_list_group", lg)
    # F: cross-block paragraph merges (text and vertical text). MinerU's merge action, applied when the reference merged.
    from mineru.utils.enum_class import SplitFlag as _SF
    def do_merge(b1, b2):
        if b1["page_num"] != b2["page_num"]:
            for line in b1["lines"]:
                for span in line["spans"]: span[_SF.CROSS_PAGE] = True
        b2["lines"].extend(b1["lines"]); b1["lines"] = []; b1[_SF.LINES_DELETED] = True
    def mk_merge(orig):
        def f(block1, block2):
            p = CUR.get("page"); k = f"{block1.get('index')}>{block2.get('index')}"; r = ref(p)
            c1, c2 = _copy.deepcopy(block1), _copy.deepcopy(block2); orig(c1, c2)
            live = bool(c1.get(_SF.LINES_DELETED)) and not block1.get(_SF.LINES_DELETED)
            rv = None if r is None else r.get("merge", {}).get(k)
            if r is not None and rv is None: bump(p, "FZ_ref_missing_merge")
            if rv is None: out = live; orig(block1, block2)
            else:
                if rv != live: bump(p, "FZ_override_merge")
                if rv and not (block1["lines"] and block2["lines"]): bump(p, "FZ_unenforceable_merge"); out = False
                else:
                    if rv: do_merge(block1, block2)
                    out = rv
            dec(p)["merge"][k] = out; return block1, block2
        return f
    setattr(ps, "__merge_2_text_blocks", mk_merge(getattr(ps, "__merge_2_text_blocks")))
    setattr(ps, "__merge_2_vertical_text_blocks", mk_merge(getattr(ps, "__merge_2_vertical_text_blocks")))

def jsonable(res, page):
    import numpy as np
    def conv(o):
        if isinstance(o, np.ndarray): raise TypeError(f"ndarray in model output ({page}); cache would be lossy")
        if isinstance(o, np.generic): return o.item()
        raise TypeError(type(o))
    return json.loads(json.dumps(res, default=conv, ensure_ascii=False))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["run", "assemble"]); ap.add_argument("split"); ap.add_argument("out")
    ap.add_argument("--arm", required=True, choices=list(ARMS)); ap.add_argument("--cache"); ap.add_argument("--cache-p"); ap.add_argument("--cache-g")
    ap.add_argument("--chunk", type=int, default=20)
    ap.add_argument("--freeze-from", help="LAYOUT FREEZE (round 12): enforce the label/survival decisions recorded in DIR/_decisions (reference run without oracles, same base)")
    ap.add_argument("--resume", action="store_true", help="skip chunks already recorded in <out>/_stats.json (checkpointed after every chunk); oracle arms replay inject() on the done pages from --cache-p/--cache-g so the run-global INJ state equals an uninterrupted run")
    ap.add_argument("--title-label", default="paragraph_title", choices=["paragraph_title", "doc_title"], help="GT title -> MinerU label (s.8b sensitivity check)")
    a = ap.parse_args(); GT2LABEL["title"] = a.title_label; TEXT_GT.add("title")
    base, stages = ARMS[a.arm]; gt = GT(); orc = Oracle(gt, base, stages)
    from PIL import Image
    from mineru.cli.common import do_parse, read_fn
    from mineru.backend.pipeline import pipeline_analyze, batch_analyze, model_json_to_middle_json as mj
    install_verbatim_patches()
    st = {"arm": a.arm, "mode": a.cmd, "pages": {}, "chunks": [], "np_img_spans_at_finalize": 0}; S = {"pages": []}

    # --- finalize probe: count spans that still carry np_img (post-OCR would re-run OCR at assembly time) ---
    orig_post = mj._apply_post_ocr
    def post_probe(pdf_info_list, lang=None):
        n = 0
        for pi in pdf_info_list:
            for k in ("preproc_blocks", "discarded_blocks"):
                for b in pi.get(k, []): n += sum(1 for s in mj._iter_block_spans(b) if "np_img" in s)
        st["np_img_spans_at_finalize"] += n
        return orig_post(pdf_info_list, lang=lang)
    mj._apply_post_ocr = post_probe

    # --- LAYOUT INVARIANT sidecar (metadata only, output-neutral): the post-cleanup block set MagicModel returns
    #     (preproc_blocks incl. nested sub-blocks + discarded_blocks: type, bbox), snapshotted on return, before paragraph assembly.
    #     Page = id() of the layout_dets list produced by bia (same object reaches page_model_info_to_page_info). -> <out>/_layout/<stem>.json
    LAYOUT, RES_ID = {}, {}
    orig_pmi = mj.page_model_info_to_page_info
    def snap(blocks, parent=None):
        out = []
        for b in blocks or []:
            out.append({"type": str(b.get("type")), "bbox": [round(float(v), 2) for v in (b.get("bbox") or [])], "parent": parent})
            if b.get("blocks"): out += snap(b["blocks"], str(b.get("type")))
        return out
    # MinerU deep-copies each page_model_info right before page_model_info_to_page_info (append_page_model_infos_to_middle_json), so the
    # page is resolved on the UNcopied list (identity of layout_dets) and handed over in call order (same loop, same order).
    PEND = []; orig_apmi = mj.append_page_model_infos_to_middle_json
    def apmi_probe(middle_json, page_model_infos, *aa, **kw):
        PEND[:] = [RES_ID.get(id(m.get("layout_dets"))) for m in page_model_infos]
        return orig_apmi(middle_json, page_model_infos, *aa, **kw)
    mj.append_page_model_infos_to_middle_json = apmi_probe
    CUR, DEC, PAGE_OF = {}, {}, {}
    def pmi_probe(page_model_info, *aa, **kw):
        p = PEND.pop(0) if PEND else None; CUR["page"] = p   # page known BEFORE MagicModel runs (freeze patches need it)
        r = orig_pmi(page_model_info, *aa, **kw); CUR["page"] = None
        if p is None: st["layout_unmapped"] = st.get("layout_unmapped", 0) + 1
        else:
            LAYOUT[p] = {"preproc": snap(r.get("preproc_blocks")), "discarded": snap(r.get("discarded_blocks")), "exempt": []}
            if r is not None: PAGE_OF[id(r)] = p
        return r
    mj.page_model_info_to_page_info = pmi_probe
    # post-assembly snapshot: para_blocks after formula-number handling + para_split (+ deterministic type renames) -> section "para"
    # (gated: type, bbox, parent); blocks emptied by cross-block paragraph merges -> "para_merged" (indices; info only, not gated).
    from mineru.utils.enum_class import SplitFlag
    orig_fin = mj.finalize_middle_json_from_preproc
    def fin(pdf_info_list):
        pg = [PAGE_OF.get(id(pi)) for pi in pdf_info_list]
        if len(pg) != 1: st["finalize_multi_page"] = st.get("finalize_multi_page", 0) + 1
        CUR["page"] = pg[0] if len(pg) == 1 else None
        try: orig_fin(pdf_info_list)
        finally: CUR["page"] = None
        for pi, p in zip(pdf_info_list, pg):
            if p in LAYOUT:
                LAYOUT[p]["para"] = snap(pi.get("para_blocks"))
                LAYOUT[p]["para_merged"] = sorted(b.get("index") for b in pi.get("para_blocks", []) if b.get(SplitFlag.LINES_DELETED))
    mj.finalize_middle_json_from_preproc = fin
    install_freeze_patches(st, CUR, DEC, a.freeze_from)
    if a.freeze_from: st["freeze_from"] = a.freeze_from

    def record_sizes(images):
        for i, (img, _, _) in enumerate(images):
            p = S["pages"][i]; g = gt.pages[p]["page_info"]; o = Image.open(IMAGES / p).size
            gt.size[p] = img.size
            st["pages"].setdefault(p, {})["render_size"] = list(img.size); st["pages"][p]["image_size"] = list(o)
            st["pages"][p]["gt_size"] = [g["width"], g["height"]]

    if a.cmd == "assemble":
        cache = {"P": Path(a.cache_p) if a.cache_p else None, "G": Path(a.cache_g) if a.cache_g else None}
        def bia(images, formula_enable=True, table_enable=True):
            assert len(images) == len(S["pages"]); record_sizes(images); RES_ID.clear(); out = []
            for i, p in enumerate(S["pages"]):
                res = json.load(open(cache[base] / (Path(p).stem + ".json"), encoding="utf-8")); orc.inject(p, res); out.append(res); RES_ID[id(res)] = p
            return out
        pipeline_analyze.batch_image_analyze = bia
    else:
        lay_ids = {}
        orig_layout, orig_mfr, orig_grl, orig_bia = batch_analyze.run_layout_inference, batch_analyze.run_mfr_inference, batch_analyze.get_res_list_from_layout_res, pipeline_analyze.batch_image_analyze
        def layout(fn, pil_images, **kw):
            res = orig_layout(fn, pil_images, **kw)
            for i, pr in enumerate(res):
                p = S["pages"][i]
                if base == "G": pr[:] = orc.gt_layout(p, pil_images[i].size) + [r for r in pr if r.get("label") == "inline_formula"]   # C2: keep predicted inline formulas
                lay_ids[id(pr)] = p
            return res
        def mfr(fn, images_mfd_res, np_images, **kw):
            if not set(stages) & {"F", "Fany"}: return orig_mfr(fn, images_mfd_res, np_images, **kw)
            keep, gtl = [], []
            for i, items in enumerate(images_mfd_res):
                m, _ = orc.f_match(S["pages"][i], items); gtl.append({id(r): gt_latex(m[id(r)]) for r in items if id(r) in m})
                keep.append([r for r in items if id(r) not in m])
            sub = orig_mfr(fn, keep, np_images, **kw); out = []
            for i, items in enumerate(images_mfd_res):
                it = iter(sub[i]); out.append([{"latex": gtl[i][id(r)]} if id(r) in gtl[i] else next(it) for r in items])
            return out
        def grl(layout_res, *aa, **kw):
            ocr_list, table_list, mfd = orig_grl(layout_res, *aa, **kw); p = lay_ids.get(id(layout_res))
            if p is None: return ocr_list, table_list, mfd
            # T: OCR is NOT skipped (rule b): predicted spans inside protected GT boxes must be the Pass P spans; the T oracle
            # output is applied by inject() exactly as in the cached path.
            if "Tab" in stages:
                m, _ = orc.tab_match(p, layout_res); table_list = [r for r in table_list if id(r) not in m]
            return ocr_list, table_list, mfd
        def bia(images, formula_enable=True, table_enable=True):
            assert len(images) == len(S["pages"]); record_sizes(images); RES_ID.clear()
            res = orig_bia(images, formula_enable=formula_enable, table_enable=table_enable)
            for i, p in enumerate(S["pages"]):
                if a.cache:
                    Path(a.cache).mkdir(parents=True, exist_ok=True)
                    (Path(a.cache) / (Path(p).stem + ".json")).write_text(json.dumps(jsonable(res[i], p), ensure_ascii=False), encoding="utf-8")
                orc.inject(p, res[i]); RES_ID[id(res[i])] = p
            return res
        batch_analyze.run_layout_inference, batch_analyze.run_mfr_inference, batch_analyze.get_res_list_from_layout_res = layout, mfr, grl
        pipeline_analyze.batch_image_analyze = bia

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); names = read_list(a.split); sp = out / "_stats.json"; done = set()
    CNT = (("verbatim_rendered_text_spans", "rendered_verbatim"), ("tag_suppressed", "tag_suppressed"), ("verbatim_collisions", "collisions"),
           ("dehyphenation_suppressed", "dehyphenation_suppressed"))
    def save():
        for p, cnt in orc.counts.items(): st["pages"].setdefault(p, {})["oracle"] = cnt
        for ks, ki in CNT: st[ks] = INJ.get(ki, 0)
        tmp = sp.with_suffix(".tmp"); tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8"); tmp.replace(sp)
    if a.resume and sp.exists():
        old = json.loads(sp.read_text(encoding="utf-8")); assert old.get("arm") == a.arm and old.get("mode") == a.cmd, "resume: _stats.json is for another arm/mode"
        st.clear(); st.update(old); done = {c["start"] for c in st["chunks"]}
        for ks, ki in CNT: INJ[ki] = st.get(ks, 0)
        if stages:   # replay inject() for done pages (cached model output == fresh model output for these arms, verified 251/251 on dev)
            rc = Path(a.cache_p if base == "P" else a.cache_g)
            for c0 in sorted(done):
                for n in sorted(names[c0:c0 + a.chunk], key=lambda n: SHORT[n]):
                    gt.size[n] = tuple(st["pages"][n]["render_size"]); orc.inject(n, json.load(open(rc / (Path(n).stem + ".json"), encoding="utf-8")))
        st["resumed"] = st.get("resumed", 0) + 1; print(f"resume: {len(done)} chunks done", flush=True)
    def parse(chunk):
        S["pages"] = chunk
        with tempfile.TemporaryDirectory() as td:
            do_parse(td, [Path(SHORT[n]).stem for n in chunk], [read_fn(staged(n)) for n in chunk], ["ch"] * len(chunk), backend="pipeline",
                     parse_method="auto", formula_enable=True, table_enable=True, f_draw_layout_bbox=False, f_draw_span_bbox=False,
                     f_dump_md=True, f_dump_middle_json=True, f_dump_model_output=True, f_dump_orig_pdf=True, f_dump_content_list=True)
            for n in chunk:
                s = Path(SHORT[n]).stem; f = Path(td) / s / "auto" / f"{s}.md"
                if f.exists(): shutil.copyfile(f, out / (Path(n).stem + ".md")); st["pages"].setdefault(n, {})["md"] = "ok"
                if n in LAYOUT:
                    (out / "_layout").mkdir(exist_ok=True); (out / "_layout" / (Path(n).stem + ".json")).write_text(json.dumps(LAYOUT.pop(n)), encoding="utf-8")
                else: st["pages"].setdefault(n, {})["md"] = "MISSING"
                if n in DEC:
                    (out / "_decisions").mkdir(exist_ok=True); (out / "_decisions" / (Path(n).stem + ".json")).write_text(json.dumps(DEC.pop(n)), encoding="utf-8")
    for c in range(0, len(names), a.chunk):
        if c in done: continue
        chunk = sorted(names[c:c + a.chunk], key=lambda n: SHORT[n]); t = time.time(); fb = False
        try: parse(chunk)
        except Exception as e:   # one bad page must not kill the arm: retry this chunk page by page (changes batching for this chunk only; recorded)
            traceback.print_exc(); fb = True; st.setdefault("chunk_errors", []).append({"start": c, "error": type(e).__name__})
            for n in chunk:
                try: parse([n])
                except Exception as e2: traceback.print_exc(); st["pages"].setdefault(n, {})["md"] = "FAIL " + type(e2).__name__
        dt = time.time() - t; st["chunks"].append({"start": c, "n": len(chunk), "seconds": round(dt, 2), **({"fallback_per_page": True} if fb else {})})
        save(); print(f"chunk {c // a.chunk}: {len(chunk)} pages {dt:.1f}s{' FALLBACK' if fb else ''}", flush=True)
    save()
    print("verbatim text spans:", st["verbatim_rendered_text_spans"], "tag suppressed:", st["tag_suppressed"], "collisions:", st["verbatim_collisions"])
    print("np_img spans at finalize:", st["np_img_spans_at_finalize"]); print("md missing:", sum(v.get("md") != "ok" for v in st["pages"].values()))
    print("chunk errors:", len(st.get("chunk_errors", [])), "page fails:", sum(str(v.get("md", "")).startswith("FAIL") for v in st["pages"].values()))

if __name__ == "__main__": main()
