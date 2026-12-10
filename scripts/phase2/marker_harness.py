# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Marker 1.8.2 oracle harness (use_llm OFF, image input, CPU). DEV first; nothing on test
until dev verification passes. No Marker/Surya source is copied (runtime patches + model-call proxies only).

Arms = (layout base P|G, oracle stages). L and RO are ONE coupled stage in Marker (Surya layout = autoregressive box sequence, C1) -> joint S-LRO only.
  baseline (P) | S-LRO (G) | S-T (P,T) | S-F (P,F) | S-Tab (P,Tab) | all (G,T+F+Tab) | LOO-LRO (P,T+F+Tab) | LOO-T (G,F+Tab) | LOO-F (G,T+Tab)
  LOO-Tab (G,T+F) | Tab-serializer (P,TabHTML): DIAGNOSTIC, no GT: predicted tables rendered as Marker's own cell HTML instead of the pipe table.
Commands
  run       <split> <out> --arm A [--cache DIR]       FRESH: every model call runs (base G: the layout model is replaced by the GT layout);
                                                     --cache records every model call's output (layout, line detection, OCR-error, recognition
                                                     incl. equation + table OCR, table structure) in call order = pass P / pass G.
  assemble  <split> <out> --arm A --cache-p D --cache-g D   CACHED: model outputs replayed (input signature asserted per call); all rule-based
                                                     Marker code (line assignment, builders, processors, renderer) runs unchanged.
INJECTION POINT: T / F / Tab are injected into the FINISHED document AFTER all builders and processors and
before rendering. Consequences: (1) every model call and every processor (LineMerge, Code, ListGroup, SectionHeader levels, IgnoreText, Text
continuation, Table cleanup, ...) sees exactly the base pass's content, so an oracle can never change another stage's output or the layout (rule b;
the layout freeze of MinerU v6 holds by construction: no processor ever sees GT text); (2) fresh T arms run all OCR (C7). The layout base (P/G) is
the only thing an arm changes upstream.
VERBATIM (rule a): injected content is stored in INJ_RAW and the document carries empty placeholder tags (<span|math|table data-oracle-id=K>);
narrow Markdownify patches emit an alphanumeric TOKEN per placeholder, and the final markdown has every token replaced by INJ_RAW[K] AFTER
text_from_rendered: no Markdownify / Marker text pass ever sees GT content (escaping, whitespace collapse, pipe-table
flattening, blockquote '> ' line prefixes, convert_p dehyphenation of a trailing '-' at has-continuation joins). Each token must occur exactly once.
Per-page stats -> <out>/_stats.json (checkpointed); layout-invariant sidecars <out>/_layout/<stem>.json; crash attribution <out>/_current.txt."""
import argparse, json, os, sys, time, traceback
from pathlib import Path
HERE = Path(__file__).resolve().parent
_env = dict(os.environ); sys.path.insert(0, str(HERE))
import mineru_harness as MH   # shared GT / geometry / ownership helpers only (does not import MinerU); undo its env side effects
os.environ.clear(); os.environ.update(_env)
from mineru_harness import GT, greedy_iou, gt_latex, inter, area, center_in, TEXT_GT, PROTECT_FROM_T
from oracle_common import split_gt_tables
# T-oracle coverage threshold on predicted layout (GT text item -> block covering >= TCOV_THR of the GT box). Main setting 0.5,
# fixed a priori; ORACLE_TCOV_THR is used ONLY for the text-matching sensitivity arms (IJDAR, 2026-12-08). Unset -> 0.5 (output-neutral).
TCOV_THR = float(os.environ.get("ORACLE_TCOV_THR", "0.5"))
sys.path.insert(0, str(HERE.parent / "infer")); from common import ROOT, staged, read_list, md_name, capture_warnings
os.environ.update({"TORCH_DEVICE": "cpu", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "MODEL_CACHE_DIR": str(ROOT / "models/marker")})   # = run_marker.py

ARMS = {"baseline": ("P", ()), "S-LRO": ("G", ()), "S-T": ("P", ("T",)), "S-F": ("P", ("F",)), "S-Tab": ("P", ("Tab",)),
        "all": ("G", ("T", "F", "Tab")), "LOO-LRO": ("P", ("T", "F", "Tab")), "LOO-T": ("G", ("F", "Tab")), "LOO-F": ("G", ("T", "Tab")),
        "LOO-Tab": ("G", ("T", "F")), "Tab-serializer": ("P", ("TabHTML",))}
# GT category -> Marker BlockTypes name (M5 figure->Picture, M6 title->SectionHeader). Same category set as MH.GT2LABEL.
GT2MK = {"text_block": "Text", "reference": "Text", "equation_explanation": "Text", "equation_caption": "Text", "code_txt": "Code",
         "title": "SectionHeader", "figure_caption": "Caption", "table_caption": "Caption", "figure_footnote": "Footnote",
         "table_footnote": "Footnote", "page_footnote": "Footnote", "header": "PageHeader", "footer": "PageFooter", "page_number": "PageFooter",
         "equation_isolated": "Equation", "table": "Table", "figure": "Picture"}
assert set(GT2MK) == set(MH.GT2LABEL), set(GT2MK) ^ set(MH.GT2LABEL)
TLAB = {"Text", "TextInlineMath", "SectionHeader", "Caption", "Footnote", "Code", "ListItem", "PageHeader", "PageFooter", "Handwriting", "ComplexRegion"}
TABLAB = {"Table", "Form", "TableOfContents"}
NONLAYOUT = {"Line", "Span", "Char", "TableCell"}
CUR = {}        # state of the page being processed (one page per converter call)
INJ_RAW = {}    # placeholder id -> verbatim injected string (reset per page)

def match_geom(cat, gs, preds, m, key):   # transplant study (recording only, output-neutral): geometry of every P-base F/Tab match + near misses
    """-> {"cat", "pairs": [[iou, cover_src, cover_host]], "near_miss": n unmatched source items with best IoU in [THR/2, THR)}"""
    from mineru_harness import IOU_THR, iou
    mg = set(id(g) for g in m.values()); pairs = []
    for p in preds:
        if id(p) in m:
            g = m[id(p)]; i = inter(g["_box"], p["bbox"]); pairs.append([round(iou(g["_box"], p["bbox"]), 4), round(i / max(area(g["_box"]), 1e-9), 4), round(i / max(area(p["bbox"]), 1e-9), 4)])
    nm = sum(1 for g in gs if id(g) not in mg and IOU_THR / 2 <= max((iou(g["_box"], p["bbox"]) for p in preds), default=0.0) < IOU_THR)
    return {"cat": cat, "pairs": pairs, "near_miss": nm}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["run", "assemble"]); ap.add_argument("split"); ap.add_argument("out")
    ap.add_argument("--arm", required=True, choices=list(ARMS)); ap.add_argument("--cache"); ap.add_argument("--cache-p"); ap.add_argument("--cache-g")
    ap.add_argument("--resume", action="store_true"); a = ap.parse_args()
    base, stages = ARMS[a.arm]; stages = set(stages); gt = GT()
    from marker.converters.pdf import PdfConverter
    from marker.models import create_model_dict
    from marker.output import text_from_rendered
    from marker.builders.layout import LayoutBuilder
    from marker.schema import BlockTypes
    from marker.schema.groups.page import PageGroup
    from marker.schema.polygon import PolygonBox
    from marker.schema.registry import get_block_class
    from marker.renderers.markdown import Markdownify, MarkdownRenderer
    from marker.util import matrix_intersection_area
    from surya.layout.schema import LayoutResult, LayoutBox
    from surya.detection.schema import TextDetectionResult
    from surya.recognition.schema import OCRResult
    from surya.table_rec.schema import TableResult
    from surya.ocr_error.schema import OCRErrorDetectionResult
    OUTCLS = {"layout": LayoutResult, "detection": TextDetectionResult, "recognition": OCRResult, "table_rec": TableResult, "ocr_error": OCRErrorDetectionResult}
    def inc(k, v=1): CUR["counts"][k] = CUR["counts"].get(k, 0) + v

    # ---------------- model-call proxies: record (fresh + --cache) / replay (assemble); GT layout for base G ----------------
    def sig(name, args, kw):
        imgs = kw.get("images", args[0] if args and name != "ocr_error" else None)
        s = {"n": len(imgs) if imgs is not None else None, "sizes": [list(i.size) for i in imgs] if imgs else None}
        if name == "ocr_error": t = kw.get("texts", args[0] if args else []); s = {"texts": len(t)}
        for k in ("polygons", "bboxes"):
            if kw.get(k) is not None: s[k] = [len(p) for p in kw[k]]
        if kw.get("task_names") is not None: s["tasks"] = list(kw["task_names"])
        return s
    def dump(out): return {"list": True, "v": [o.model_dump(mode="json") for o in out]} if isinstance(out, list) else {"list": False, "v": out.model_dump(mode="json")}
    def load(name, d): C = OUTCLS[name]; return [C.model_validate(x) for x in d["v"]] if d["list"] else C.model_validate(d["v"])
    class Proxy:
        def __init__(self, name, real): object.__setattr__(self, "_n", name); object.__setattr__(self, "_r", real)
        def __getattr__(self, k): return getattr(object.__getattribute__(self, "_r"), k)
        def __setattr__(self, k, v): setattr(object.__getattribute__(self, "_r"), k, v)
        def __call__(self, *args, **kw):
            name, real = object.__getattribute__(self, "_n"), object.__getattribute__(self, "_r")
            if CUR.get("depth", 0) > 0: return real(*args, **kw)   # nested call (e.g. table OCR's internal detection): part of the outer call
            s = sig(name, args, kw)
            if a.cmd == "assemble":
                i = CUR["call_i"]; e = CUR["replay"]["calls"][i]; CUR["call_i"] = i + 1
                assert e["name"] == name and e["sig"] == s, f"replay desync at call {i}: {name} {s} vs cached {e['name']} {e['sig']}"
                out = load(name, e["out"])
                if name == "layout" and base == "G": CUR["gt_pos2i"] = {int(k): v for k, v in CUR["replay"]["gt_pos2i"].items()}; CUR["counts"].update(CUR["replay"].get("L_counts", {}))
            elif name == "layout" and base == "G":
                out = [gt_layout(img) for img in (kw.get("images") or args[0])]
            else:
                CUR["depth"] = 1
                try: out = real(*args, **kw)
                finally: CUR["depth"] = 0
            CUR["rec"]["calls"].append({"name": name, "sig": s, "out": dump(out)})
            return out
    def gt_layout(img):
        n = CUR["page"]; W, H = img.size; gt.size[n] = (W, H); bx, c = [], CUR["counts"]
        its = []
        for g in gt.items(n):
            if g["category_type"] not in GT2MK: inc("L_dropped"); continue
            l, t, r, b = g["_box"]; l, t, r, b = max(0, l), max(0, t), min(W, r), min(H, b)
            if r <= l or b <= t: inc("L_dropped"); continue
            its.append((g, (l, t, r, b)))
        # position = GT reading order; items without order after the ordered ones, by y then x (counted)
        its.sort(key=lambda x: (x[0].get("order") is None, x[0].get("order") or 0, x[1][1], x[1][0]))
        inc("L_no_order", sum(1 for g, _ in its if g.get("order") is None))
        pos2i = {}
        for k, (g, (l, t, r, b)) in enumerate(its):
            lab = GT2MK[g["category_type"]]
            bx.append(LayoutBox(polygon=[[l, t], [r, t], [r, b], [l, b]], label=lab, position=k, top_k={lab: 1.0}, confidence=1.0)); pos2i[k] = g["_i"]
        c["L_injected"] = len(bx); CUR["gt_pos2i"] = pos2i
        CUR["rec"]["gt_pos2i"] = pos2i; CUR["rec"]["L_counts"] = {k: c[k] for k in ("L_injected", "L_dropped", "L_no_order") if k in c}
        return LayoutResult(bboxes=bx, image_bbox=[0, 0, W, H], sliced=False)
    md_ = create_model_dict()
    NAMES = {"layout_model": "layout", "recognition_model": "recognition", "table_rec_model": "table_rec", "detection_model": "detection", "ocr_error_model": "ocr_error"}
    artifacts = {k: Proxy(NAMES[k], v) for k, v in md_.items()}

    # ---------------- layout-stage patches ----------------
    o_lb_call, o_expand, o_cli = LayoutBuilder.__call__, LayoutBuilder.expand_layout_blocks, PageGroup.compute_line_block_intersections
    def lb_call(self, document, provider):
        o_lb_call(self, document, provider)
        page = document.pages[0]; raw = [document.get_block(b) for b in page.structure]
        CUR["raw"] = [(str(b.id), b.block_type.name, tuple(b.polygon.bbox)) for b in raw]
        if base == "G":   # blocks were added sorted by position = our GT order -> block id <-> GT index
            pos = sorted(CUR["gt_pos2i"]); assert len(pos) == len(raw), (len(pos), len(raw))
            CUR["blk2gt"] = {str(b.id): CUR["gt_pos2i"][p] for b, p in zip(raw, pos)}
    def expand(self, document):   # M2: GT boxes bypass expand_layout_blocks (G base: every layout block is a GT box)
        if base == "G":
            inc("E_bypassed_GT_expand", sum(1 for p in document.pages for b in p.structure if document.get_block(b).block_type in self.expand_block_types)); return
        return o_expand(self, document)
    def cli(self, blocks, provider_outputs):   # M3 (G base only): exact max-intersection ties -> smallest block (Marker: first wins)
        r = o_cli(self, blocks, provider_outputs)
        if base != "G" or not r: return r
        M = matrix_intersection_area([p.line.polygon.bbox for p in provider_outputs], [b.polygon.bbox for b in blocks])
        for li, (v, bid) in list(r.items()):
            ties = [k for k in range(len(blocks)) if M[li][k] == v]
            if len(ties) > 1:
                k = min(ties, key=lambda k: (blocks[k].polygon.area, k))
                if blocks[k].id != bid: r[li] = (v, blocks[k].id); inc("L_line_tiebreak_smallest")
        return r
    LayoutBuilder.__call__, LayoutBuilder.expand_layout_blocks, PageGroup.compute_line_block_intersections = lb_call, expand, cli

    # ---------------- verbatim render patches (rule a) ----------------
    o_span, o_math, o_table = Markdownify.convert_span, Markdownify.convert_math, Markdownify.convert_table
    def tok(k): return f"QQORACLE{k}ZQQ"   # letters+digits only: never escaped; ends in uppercase so no dehyphenation regex can match
    def detok(md):
        fur = CUR.get("tok_furniture", set())   # placeholders inside ignore_for_output blocks (PageHeader/Footer...) are never rendered: expect 0
        for k, v in INJ_RAW.items():
            c = md.count(tok(k))
            if c != (0 if k in fur else 1): inc("V_token_count_not_1"); CUR.setdefault("tok_bad", []).append((k, c))
            md = md.replace(tok(k), v)
        return md
    def m_span(self, el, text, parent_tags=None):
        k = el.get("data-oracle-id")
        return tok(k) if k else o_span(self, el, text, parent_tags)
    def m_math(self, el, text, parent_tags=None):
        k = el.get("data-oracle-id")
        return o_math(self, el, tok(k) if k else text, parent_tags)
    def m_table(self, el, text, parent_tags=None):
        k = el.get("data-oracle-id")
        if k: return "\n\n" + tok(k) + "\n\n"
        if "TabHTML" in stages and not el.find_parent("table"): inc("TabHTML_rendered"); return "\n\n" + str(el) + "\n\n"
        return o_table(self, el, text, parent_tags)
    Markdownify.convert_span, Markdownify.convert_math, Markdownify.convert_table = m_span, m_math, m_table

    # ---------------- document-level injection (after all builders + processors, before rendering) ----------------
    LineC, SpanC = get_block_class(BlockTypes.Line), get_block_class(BlockTypes.Span)
    def live(doc, page):
        out = []
        def walk(ids, parent):
            for bid in ids or []:
                b = doc.get_block(bid)
                if b is None or b.removed or b.block_type.name in NONLAYOUT: continue
                out.append((b, parent)); walk(b.structure, b.block_type.name)
        walk(page.structure, None); return out
    def protected(n, bb):
        own = [g for g in gt.items(n) if center_in(bb, g["_box"])]
        return bool(own) and min(own, key=lambda g: area(g["_box"]))["category_type"] in PROTECT_FROM_T
    def placeholder(kind, s):
        k = f"{kind}{len(INJ_RAW)}"; INJ_RAW[k] = s; return k
    def gt_line(page, g, sep):
        l, t, r, b = g["_box"]; poly = PolygonBox.from_bbox([l, t, r, b]); k = placeholder("T", g.get("text") or "")
        # Span.text stays EMPTY: the injected text must not feed Marker's line-level heuristics at render time (Line.assemble_html strips a
        # predicted line's trailing hyphen depending on the NEXT line's raw text); the content is emitted only through the placeholder.
        sp = SpanC(polygon=poly, page_id=page.page_id, text="", font="oracle", font_weight=0, font_size=0, minimum_position=0,
                   maximum_position=0, formats=["plain"], html=f'<span data-oracle-id="{k}"></span>' + sep)
        page.add_full_block(sp); ln = LineC(polygon=poly, page_id=page.page_id, structure=[sp.id]); page.add_full_block(ln); return ln
    def inject(doc):
        n = CUR["page"]; page = doc.pages[0]; c = CUR["counts"]
        ids = CUR["ids"] = {"T": [], "T_furniture": [], "T_no_item": [], "F": [], "Tab": [], "protected_cell_texts": []}   # same keys as Docling (checkers)
        L = live(doc, page); lid = {str(b.id) for b, _ in L}
        if base == "G":   # GT layout blocks that Marker's builders/processors removed / did not reach the output tree
            for bid, gi in CUR.get("blk2gt", {}).items():
                if bid not in lid: inc("L_lost_in_processing"); CUR.setdefault("L_lost_ids", []).append(gi)
        b2g = CUR.get("blk2gt", {}); gtx = {str(b.id): b2g[str(b.id)] for b, _ in L if str(b.id) in b2g}   # live GT blocks (G base)
        def tgt_P(g, cands):
            sc = [(inter(g["_box"], bb) / max(area(g["_box"]), 1e-9), k) for k, (_, _, bb) in enumerate(cands)]
            return cands[max(sc)[1]][0] if sc and max(sc)[0] >= TCOV_THR else None
        if "T" in stages:
            cand = [(str(b.id), b, tuple(b.polygon.bbox)) for b, _ in L if b.block_type.name in TLAB]
            raw_cand = [(bid, None, bb) for bid, t, bb in CUR["raw"] if t in TLAB]
            byid = {bid: b for bid, b, _ in cand}; asg = {}
            for g in gt.items(n):
                if g["category_type"] not in TEXT_GT: continue
                if not (g.get("text") or "").strip(): inc("T_empty_gt"); continue
                if base == "G":
                    bid = next((x for x, gi in gtx.items() if gi == g["_i"]), None)
                    b = byid.get(bid) if bid else None
                else:
                    bid = tgt_P(g, cand); b = byid.get(bid) if bid else None
                if b is None:   # option B accounting (no exemptions): raw target existed but did not survive / no longer qualifies
                    raw_t = (next((x for x, gi in CUR.get("blk2gt", {}).items() if gi == g["_i"]), None) if base == "G" else tgt_P(g, raw_cand))
                    if raw_t is not None:
                        inc("lost_to_layout_cleanup"); inc("lost_to_layout_cleanup_target_removed" if raw_t not in lid else "lost_to_layout_cleanup_target_survived")
                    else: inc("T_dropped")
                    continue
                asg.setdefault(bid, (b, []))[1].append(g)
            # (i) a block's NON-Line children (e.g. nested ListItems) are always kept, in place;
            # (ii) a predicted Line of ANY live T-candidate block is replaced iff its centre lies in an ASSIGNED GT text box (of any block) and
            # it is not protected (smallest containing GT box = equation/table/figure); assigned blocks additionally receive their GT pieces.
            allbox = [g["_box"] for _, gs in asg.values() for g in gs]
            for bid, b, _ in cand:
                if bid in asg: continue
                keep = []
                for x in list(b.structure or []):
                    ln = doc.get_block(x)
                    if ln is not None and not ln.removed and ln.block_type == BlockTypes.Line and any(center_in(tuple(ln.polygon.bbox), y) for y in allbox):
                        if not protected(n, tuple(ln.polygon.bbox)): inc("T_pred_lines_replaced_other_block"); continue
                        inc("T_protected_lines"); ids["protected_cell_texts"].append(ln.raw_text(doc).strip())
                    keep.append(x)
                if len(keep) != len(b.structure or []): b.structure = keep
            for bid, (b, gs) in asg.items():
                pieces = [((g["_box"][1], g["_box"][0]), "gt", g) for g in gs]; kept_children = []
                for x in list(b.structure or []):
                    ln = doc.get_block(x)
                    if ln is None or ln.removed: continue
                    if ln.block_type != BlockTypes.Line:
                        kept_children.append(x); cb = tuple(ln.polygon.bbox); pieces.append(((cb[1], cb[0]), "child", ln)); continue
                    bb = tuple(ln.polygon.bbox)
                    if any(center_in(bb, y) for y in allbox):
                        if not protected(n, bb): continue
                        inc("T_protected_lines"); ids["protected_cell_texts"].append(ln.raw_text(doc).strip())
                    pieces.append(((bb[1], bb[0]), "pred", ln))
                pieces.sort(key=lambda p: p[0])
                if kept_children: inc("T_nested_children_kept", len(kept_children))
                if b.block_type == BlockTypes.Code:   # Code renders self.code (<pre>, never escaped by Markdownify)
                    b.code = "\n".join(p[2].get("text") if p[1] == "gt" else p[2].raw_text(doc).rstrip("\n") for p in pieces if p[1] != "child")
                else:
                    ns = []
                    for j, p in enumerate(pieces):
                        if p[1] == "gt":
                            ns.append(gt_line(page, p[2], " " if j < len(pieces) - 1 else "").id)
                            if b.ignore_for_output: CUR.setdefault("tok_furniture", set()).add(f"T{len(INJ_RAW) - 1}")
                        else: ns.append(p[2].id)
                    b.structure = ns   # nested child blocks kept, positioned by (top, left) like lines and GT pieces
                if b.ignore_for_output: inc("lost_to_layout_label", len(gs)); ids["T_furniture"] += [g["_i"] for g in gs]   # PageHeader/Footer etc.
                else: ids["T"] += [g["_i"] for g in gs]
                inc("T_assigned", len(gs))
        def match(types, cat, gs=None):
            cs = [b for b, _ in L if b.block_type.name in types]; gs = [g for g in gt.items(n) if g["category_type"] == cat] if gs is None else gs
            if base == "G":
                m = {str(b.id): (b, g) for b in cs for g in gs if gtx.get(str(b.id)) == g["_i"]}
            else:
                preds = [{"bbox": tuple(b.polygon.bbox), "b": b} for b in cs]; mm = greedy_iou(gs, preds)
                CUR.setdefault("match_geom", []).append(match_geom(cat, gs, preds, mm, "b"))
                m = {str(p["b"].id): (p["b"], mm[id(p)]) for p in preds if id(p) in mm}
            return m, len(gs) - len(m)
        if "F" in stages:
            m, d = match({"Equation"}, "equation_isolated"); inc("F_dropped", d)
            from bs4 import BeautifulSoup
            for b, g in m.values():
                # the predicted Equation html can carry more than the formula (e.g. trailing rows of an aligned equation emitted as text): it is
                # all F-stage output and is replaced as a whole; its plain text is recorded so the checker attributes such reference blocks.
                ids.setdefault("F_replaced_pred_text", []).append(BeautifulSoup(b.html, "html.parser").get_text() if b.html else "")
                # also record the block's MARKDOWN as Marker renders it (same Markdownify class/options as the renderer;
                # recording only, output-neutral) = exact provenance for the checker's F-region attribution (get_text drops markup-generated chars)
                ids.setdefault("F_replaced_pred_md", []).append(MarkdownRenderer().md_cls.convert(b.html) if b.html else "")
                b.html = f'<math display="block" data-oracle-id="{placeholder("F", gt_latex(g))}"></math>'; inc("F_matched"); ids["F"].append(g["_i"])
        if "Tab" in stages:
            tg, ndef = split_gt_tables(gt.items(n))   # shared annotation-defect rule: defect GT tables are never injected
            if ndef: inc("Tab_dropped_annotation_defect", ndef)
            m, d = match(TABLAB, "table", tg); inc("Tab_dropped", d)
            for b, g in m.values():
                b.html = f'<table data-oracle-id="{placeholder("Tab", g.get("html") or "")}"></table>'; inc("Tab_matched"); ids["Tab"].append(g["_i"])
        # LAYOUT INVARIANT sidecar (metadata only): final block tree AFTER injection (a sidecar taken before injection could not see
        # blocks dropped by the injection itself): type (+ignored flag), bbox, parent type.
        L = live(doc, page)
        CUR["layout"] = [{"type": b.block_type.name + ("|ignored" if b.ignore_for_output else ""), "bbox": [round(float(v), 2) for v in b.polygon.bbox],
                          "parent": p, "exempt_rule": None} for b, p in L]
    o_bd = PdfConverter.build_document
    def build_document(self, filepath):
        doc = o_bd(self, filepath); inject(doc); return doc
    PdfConverter.build_document = build_document

    conv = PdfConverter(artifact_dict=artifacts, config={"output_format": "markdown"})   # identical config to scripts/infer/run_marker.py
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); sp = out / "_stats.json"; names = read_list(a.split)
    st = {"arm": a.arm, "mode": a.cmd, "pages": {}}
    def save():
        tmp = sp.with_suffix(".tmp"); tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8"); tmp.replace(sp)
    if a.resume and sp.exists():
        old = json.loads(sp.read_text(encoding="utf-8")); assert (old["arm"], old["mode"]) == (a.arm, a.cmd); st = old
        cur = out / "_current.txt"
        if cur.exists() and cur.read_text(encoding="utf-8") not in st["pages"]:   # process died on this page: retry up to 2 times, 3rd = failure
            cn = cur.read_text(encoding="utf-8"); cr = st.setdefault("crash_retries", {}); cr[cn] = cr.get(cn, 0) + 1
            if cr[cn] > 2: st["pages"][cn] = {"status": "fail", "error": "CRASH (process died on this page 3 times)"}
            save()
    cdir = Path(a.cache) if a.cache else None
    if cdir: cdir.mkdir(parents=True, exist_ok=True)
    for i, n in enumerate(names):
        if n in st["pages"]: continue
        (out / "_current.txt").write_text(n, encoding="utf-8")
        CUR.clear(); CUR.update(page=n, rec={"calls": []}, call_i=0, counts={}); INJ_RAW.clear()
        if a.cmd == "assemble":
            cf = Path(a.cache_p if base == "P" else a.cache_g) / (Path(n).stem + ".json")
            if not cf.exists(): st["pages"][n] = {"status": "fail", "error": "no cache entry (base pass failed on this page)"}; save(); continue
            CUR["replay"] = json.loads(cf.read_text(encoding="utf-8"))
        t = time.time(); w = []
        try:
            with capture_warnings() as w:
                md, _, _ = text_from_rendered(conv(str(staged(n)))); md = detok(md)
                if a.cmd == "assemble": assert CUR["call_i"] == len(CUR["replay"]["calls"]), f"replay used {CUR['call_i']} of {len(CUR['replay']['calls'])} calls"
            (out / md_name(n)).write_text(md, encoding="utf-8")
            (out / "_layout").mkdir(exist_ok=True); (out / "_layout" / (Path(n).stem + ".json")).write_text(json.dumps({"clusters": CUR.get("layout", [])}), encoding="utf-8")
            if cdir: (cdir / (Path(n).stem + ".json")).write_text(json.dumps(CUR["rec"], ensure_ascii=False), encoding="utf-8")
            st["pages"][n] = {"status": "ok" if md.strip() else "empty", "seconds": round(time.time() - t, 3), "oracle": CUR["counts"],
                              "inj_ids": CUR.get("ids", {}), "tok_bad": CUR.get("tok_bad", []), "L_lost_ids": CUR.get("L_lost_ids", []), "n_warnings": len(w), **({"match_geom": CUR["match_geom"]} if CUR.get("match_geom") else {})}
        except Exception as e:
            traceback.print_exc(); st["pages"][n] = {"status": "fail", "error": type(e).__name__, "seconds": round(time.time() - t, 3)}
        if i % 10 == 0: save(); print(i, f"{time.time() - t:.1f}s", flush=True)
    save(); (out / "_current.txt").unlink(missing_ok=True)
    s = [v["status"] for v in st["pages"].values()]; print("pages:", len(s), "ok:", s.count("ok"), "empty:", s.count("empty"), "fail:", s.count("fail"))

if __name__ == "__main__": main()
