# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Docling 2.149.0 oracle harness (STANDARD pipeline, image input, CPU, RapidOCR/onnxruntime).
DEV first; test only after cached==fresh, determinism and the injection check pass on dev. No Docling source is copied (runtime patches only).

Arms = (layout base P|G, GT reading order?, oracle stages):
  baseline (P,-,-) | S-LRO (G,RO) MAIN joint layout column | S-L (G,-) secondary | S-RO (P,RO) secondary (order transferred to predicted elements)
  S-T (P,T) | S-F (P,F) | S-Tab (P,Tab) | all (G,RO,T+F+Tab) | LOO-LRO (P,-,T+F+Tab) | LOO-T (G,RO,F+Tab) | LOO-F (G,RO,T+Tab) | LOO-Tab (G,RO,T+F)
  Tab-serializer (P,-,TabHTML): DIAGNOSTIC, no GT: predicted tables rendered as HTML instead of the span-less pipe table.
Commands
  run       <split> <out> --arm A [--cache DIR] [--formula]   FRESH: models run (base G: the layout model is replaced by GT clusters); --cache
                                                              stores the raw model outputs (layout prediction, every RapidOCR _read result in
                                                              call order, TableFormer prediction; with --formula also every CodeFormula output,
                                                              keyed by item self_ref) = pass P / pass G. --formula = SECOND config.
  assemble  <split> <out> --arm A --cache-p D --cache-g D     CACHED: layout/OCR/TableFormer outputs replayed from the pass cache; all rule-based
                                                              Docling code (OCR rects + cell post-processing, layout postprocess, assembly, RO,
                                                              captions/merges, serializer) runs unchanged.
Injection points: L = raw layout output; RO = ReadingOrderPredictor.predict_reading_order; T/F/Tab = the finished DoclingDocument AFTER convert()
(after RO, merges, captions and enrichment) => OCR cells, cluster assignment, TableFormer input, RO and merges are those of the base pass (rule b).
Injected content is rendered verbatim (rule a) by narrow serializer patches keyed by item self_ref (no content-match collisions possible).
One page per convert() (no batching). Per-page stats/counts -> <out>/_stats.json (checkpointed); crash attribution via <out>/_current.txt."""
import argparse, json, os, sys, time, traceback
from pathlib import Path
HERE = Path(__file__).resolve().parent
_env = dict(os.environ); sys.path.insert(0, str(HERE))
import mineru_harness as MH   # shared GT / geometry / ownership helpers only (module import does not import MinerU); restore its env side effects
os.environ.clear(); os.environ.update(_env)
from mineru_harness import GT, greedy_iou, gt_latex, inter, area, iou, center_in, TEXT_GT, PROTECT_FROM_T
from oracle_common import split_gt_tables
# T-oracle coverage threshold on predicted layout (GT text item -> block covering >= TCOV_THR of the GT box). Main setting 0.5,
# fixed a priori; ORACLE_TCOV_THR is used ONLY for the text-matching sensitivity arms (IJDAR, 2026-12-08). Unset -> 0.5 (output-neutral).
TCOV_THR = float(os.environ.get("ORACLE_TCOV_THR", "0.5"))
sys.path.insert(0, str(HERE.parent / "infer")); from common import ROOT, staged, read_list, md_name, capture_warnings
os.environ.setdefault("HF_HUB_OFFLINE", "1")

ARMS = {"baseline": ("P", False, ()), "S-LRO": ("G", True, ()), "S-L": ("G", False, ()), "S-RO": ("P", True, ()),
        "S-T": ("P", False, ("T",)), "S-F": ("P", False, ("F",)), "S-Tab": ("P", False, ("Tab",)),
        "all": ("G", True, ("T", "F", "Tab")), "LOO-LRO": ("P", False, ("T", "F", "Tab")), "LOO-T": ("G", True, ("F", "Tab")),
        "LOO-F": ("G", True, ("T", "Tab")), "LOO-Tab": ("G", True, ("T", "F")), "Tab-serializer": ("P", False, ("TabHTML",))}
# GT category -> Docling DocItemLabel value. Same category set as the MinerU harness (MH.GT2LABEL); unlisted = dropped (counted).
GT2DL = {"text_block": "text", "reference": "text", "equation_explanation": "text", "equation_caption": "text", "code_txt": "code",
         "title": "section_header", "figure_caption": "caption", "table_caption": "caption", "figure_footnote": "footnote",
         "table_footnote": "footnote", "page_footnote": "footnote", "header": "page_header", "footer": "page_footer", "page_number": "page_footer",
         "equation_isolated": "formula", "table": "table", "figure": "picture"}
assert set(GT2DL) == set(MH.GT2LABEL), set(GT2DL) ^ set(MH.GT2LABEL)
CUR = {}                                          # state of the page being processed (one page per convert)
INJ = {"text": set(), "tab": {}, "latex": set()}  # self_refs of injected items (reset per page)

def match_geom(cat, gs, preds, m, key):   # transplant study (recording only, output-neutral): geometry of every P-base F/Tab match + near misses
    """-> {"cat", "pairs": [[iou, cover_src, cover_host]], "near_miss": n unmatched source items with best IoU in [THR/2, THR)}"""
    from mineru_harness import IOU_THR, iou
    mg = set(id(g) for g in m.values()); pairs = []
    for p in preds:
        if id(p) in m:
            g = m[id(p)]; i = inter(g["_box"], p["bbox"]); pairs.append([round(iou(g["_box"], p["bbox"]), 4), round(i / max(area(g["_box"]), 1e-9), 4), round(i / max(area(p["bbox"]), 1e-9), 4)])
    nm = sum(1 for g in gs if id(g) not in mg and IOU_THR / 2 <= max((iou(g["_box"], p["bbox"]) for p in preds), default=0.0) < IOU_THR)
    return {"cat": cat, "pairs": pairs, "near_miss": nm}

def jsonable(o):
    import numpy as np
    if isinstance(o, dict): return {k: jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [jsonable(v) for v in o]
    if isinstance(o, np.ndarray): return jsonable(o.tolist())
    if isinstance(o, np.generic): return o.item()
    return o

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["run", "assemble"]); ap.add_argument("split"); ap.add_argument("out")
    ap.add_argument("--arm", required=True, choices=list(ARMS)); ap.add_argument("--cache"); ap.add_argument("--cache-p"); ap.add_argument("--cache-g")
    ap.add_argument("--formula", action="store_true", help="SECOND config: CodeFormulaV2 enrichment ON (assemble: replays the cached CodeFormula outputs)")
    ap.add_argument("--resume", action="store_true"); a = ap.parse_args()
    base, gt_order, stages = ARMS[a.arm]; stages = set(stages); gt = GT()
    from docling.document_converter import DocumentConverter, PdfFormatOption, ImageFormatOption
    from docling.datamodel.base_models import InputFormat, LayoutPrediction, Cluster, TableStructurePrediction
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
    from docling.datamodel.accelerator_options import AcceleratorOptions
    from docling.models.base_layout_model import BaseLayoutModel, TEXT_ELEM_LABELS
    from docling.models.base_table_model import BaseTableStructureModel
    from docling.models.stages.ocr.rapid_ocr_model import RapidOcrModel
    from docling.models.postprocessing.reading_order_rb import ReadingOrderPredictor
    from docling_core.types.doc import BoundingBox, CoordOrigin, DocItemLabel, ContentLayer
    from docling_core.transforms.serializer import markdown as MD
    TLAB = {l for l in TEXT_ELEM_LABELS if l != DocItemLabel.FORMULA}   # text-bearing clusters the T oracle can write into
    FURN = {DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER}

    # ---------------- model-output patches (cache record / replay; GT layout) ----------------
    o_layout, o_read, o_table, o_ro = BaseLayoutModel.__call__, RapidOcrModel._read, BaseTableStructureModel.__call__, ReadingOrderPredictor.predict_reading_order
    def gt_layout(n):
        cl, c = [], CUR["counts"]
        for g in gt.items(n):
            if g["category_type"] not in GT2DL: c["L_dropped"] = c.get("L_dropped", 0) + 1; continue
            l, t, r, b = g["_box"]; W, H = gt.size[n]; l, t, r, b = max(0, l), max(0, t), min(W, r), min(H, b)
            if r <= l or b <= t: c["L_dropped"] = c.get("L_dropped", 0) + 1; continue
            cl.append(Cluster(id=g["_i"], label=DocItemLabel(GT2DL[g["category_type"]]), confidence=1.0,
                              bbox=BoundingBox(l=l, t=t, r=r, b=b, coord_origin=CoordOrigin.TOPLEFT)))
        c["L_injected"] = len(cl); CUR["gt_cluster_ids"] = [x.id for x in cl]
        return LayoutPrediction(clusters=cl)
    def layout_call(self, conv_res, page_batch):
        pages = list(page_batch)
        for page in pages:
            n = CUR["page"]; CUR["page_obj"] = page; gt.size[n] = (page.size.width, page.size.height); CUR["counts"]["page_size_pt"] = [page.size.width, page.size.height]
        if a.cmd == "assemble" or base == "G":
            for page in pages:
                if a.cmd == "assemble":
                    pred = LayoutPrediction.model_validate(CUR["replay"]["layout"])
                    if base == "G": CUR["gt_cluster_ids"] = [x.id for x in pred.clusters]; CUR["counts"].update(CUR["replay"].get("L_counts", {}))
                else: pred = gt_layout(CUR["page"]); CUR["rec"]["L_counts"] = {k: CUR["counts"][k] for k in ("L_injected", "L_dropped") if k in CUR["counts"]}
                CUR["rec"]["layout"] = pred.model_dump(mode="json"); page.predictions.layout = pred; yield page
        else:
            for page in o_layout(self, conv_res, pages):
                CUR["rec"]["layout"] = page.predictions.layout.model_dump(mode="json"); yield page
    def read(self, image):
        if a.cmd == "assemble":
            i = CUR["ocr_i"]; sz, res = CUR["replay"]["ocr"][i]; CUR["ocr_i"] = i + 1
            assert list(image.size) == sz, f"OCR replay desync at call {i}: crop {image.size} vs cached {sz}"
            return None if res is None else [tuple(x) for x in res]
        res = o_read(self, image); CUR["rec"]["ocr"].append([list(image.size), None if res is None else jsonable([list(x) for x in res])]); return res
    def table_call(self, conv_res, page_batch):
        if a.cmd == "assemble":
            for page in page_batch:
                v = CUR["replay"].get("table")
                if v is not None: page.predictions.tablestructure = TableStructurePrediction.model_validate(v)
                yield page
        else:
            for page in o_table(self, conv_res, page_batch):
                ts = page.predictions.tablestructure; CUR["rec"]["table"] = None if ts is None else ts.model_dump(mode="json"); yield page
    def ro(self, page_elements, page_separators=None):
        res = o_ro(self, page_elements=page_elements, page_separators=page_separators)
        if not gt_order: return res
        om = ro_map(); keyed, last = [], -1.0
        for i, e in enumerate(res):   # matched elements sorted by GT order; an unmatched element stays right after its predicted predecessor
            o = om.get(int(e.ref.cref.rsplit("/", 1)[-1]))
            if o is not None: last = o; keyed.append(((o, 0, i), e))
            else: keyed.append(((last, 1, i), e))
        return [e for _, e in sorted(keyed, key=lambda x: x[0])]
    def ro_map():
        if "ro_map" in CUR: return CUR["ro_map"]
        n, page = CUR["page"], CUR["page_obj"]; H = page.size.height; items = gt.items(n); om = {}; c = CUR["counts"]
        for cl in page.predictions.layout.clusters:   # post-processed clusters
            if base == "G": g = next((x for x in items if x["_i"] == cl.id), None)
            else:
                bb = cl.bbox.to_top_left_origin(H).as_tuple(); sc = [(inter(x["_box"], bb) / max(area(bb), 1e-9), k) for k, x in enumerate(items)]
                g = items[max(sc)[1]] if sc and max(sc)[0] >= 0.5 else None
            if g is not None and g.get("order") is not None: om[cl.id] = float(g["order"]); c["RO_matched"] = c.get("RO_matched", 0) + 1
            else: c["RO_unmatched"] = c.get("RO_unmatched", 0) + 1
        CUR["ro_map"] = om; return om
    BaseLayoutModel.__call__, RapidOcrModel._read, BaseTableStructureModel.__call__, ReadingOrderPredictor.predict_reading_order = layout_call, read, table_call, ro
    # measurement only: record the clusters that LayoutPostprocessor's empty-cluster filter will remove
    # (_process_regular_clusters: after _assign_cells_to_clusters, non-FORMULA clusters without cells are dropped unless keep_empty_clusters)
    from docling.utils.layout_postprocessor import LayoutPostprocessor
    def t_target_map():
        """GT text item index -> the cluster id the T oracle will write it into, decided on the RAW layout (before postprocess):
        G base: its own GT cluster; P base: best raw text cluster by inter/GT-area >= 0.5. Shared by the measurement and the exemption."""
        if "t_tgt" in CUR: return CUR["t_tgt"]
        n = CUR["page"]; m = {}; gid = set(CUR.get("gt_cluster_ids", []))
        raw = [x for x in CUR["rec"]["layout"]["clusters"] if x["label"] in {l.value for l in TLAB} | {"title"}]
        rb = lambda x: (x["bbox"]["l"], x["bbox"]["t"], x["bbox"]["r"], x["bbox"]["b"])
        for g in gt.items(n):
            if g["category_type"] not in TEXT_GT or not (g.get("text") or "").strip(): continue
            if base == "G":
                if g["_i"] in gid: m[g["_i"]] = g["_i"]
            else:
                sc = [(inter(g["_box"], rb(x)) / max(area(g["_box"]), 1e-9), x["id"]) for x in raw]
                if sc and max(sc)[0] >= TCOV_THR: m[g["_i"]] = max(sc)[1]
        CUR["t_tgt"] = m; return m
    # Two documented deviations from Docling's LayoutPostprocessor, both on cluster REMOVAL only (everything else runs unchanged):
    #  (D1, no longer used, see below) predicted-layout T-oracle arms: empty-filter exemption for clusters that will receive GT text.
    #  (D2) GT-layout arms (base G, every arm): GT clusters are the layout stage's output; Docling's cluster-removal steps are part of
    #      the layout stage (as MinerU's in-model NMS/relabelling), so GT clusters BYPASS: the empty filter, regular overlap removal, picture/wrapper
    #      overlap removal, the full-page-picture filter and cross-type coincident-pair resolution. Non-GT clusters (orphan text clusters) keep
    #      Docling's behaviour. Nesting (regular clusters inside tables/pictures become children) is NOT a removal and is unchanged.
    #  (D1 is no longer used (option B): the T-arm empty-filter exemption is dropped. Predicted-layout T arms run Docling's
    #      postprocess unchanged, so their final layout equals the baseline's by construction; GT text whose target was removed by the cleanup
    #      is counted as lost_to_layout_cleanup (split: _empty_filter = OCR->layout coupling, _other).)
    EXEMPT = base == "G"   # D2 only
    def exempt_ids():
        return set(CUR.get("gt_cluster_ids", [])) if base == "G" else set(t_target_map().values())
    o_assign, o_prc = LayoutPostprocessor._assign_cells_to_clusters, LayoutPostprocessor._process_regular_clusters
    o_rov, o_cross, o_spec = LayoutPostprocessor._remove_overlapping_clusters, LayoutPostprocessor._handle_cross_type_overlaps, LayoutPostprocessor._process_special_clusters
    def bump(k, v=1): CUR["counts"][k] = CUR["counts"].get(k, 0) + v
    def assign(self, clusters, *aa, **kw):
        r = o_assign(self, clusters, *aa, **kw)
        empty = [x for x in r if not x.cells and x.label != DocItemLabel.FORMULA]
        if CUR.get("manual_empty_filter"):   # reproduce Docling's empty filter (same place, same order), exempting D1/D2 clusters
            ex = exempt_ids(); keep = {x.id for x in empty if x.id in ex}
            bump("E_bypassed_GT" if base == "G" else "E_exempted_for_T", len(keep))
            if base != "G": CUR.setdefault("exempt_kept_ids", set()).update(keep)   # layout-invariant sidecar: documented-rule exemptions (D1)
            CUR.setdefault("empty_removed", []).extend([(x.id, x.label.value) for x in empty if x.id not in keep])
            return [x for x in r if x.cells or x.label == DocItemLabel.FORMULA or x.id in keep]
        if not self.options.keep_empty_clusters: CUR.setdefault("empty_removed", []).extend([(x.id, x.label.value) for x in empty])
        return r
    def prc(self):
        if not EXEMPT or self.options.keep_empty_clusters: return o_prc(self)
        o_opt = self.options; self.options = o_opt.model_copy(update={"keep_empty_clusters": True}); CUR["manual_empty_filter"] = True
        try: return o_prc(self)
        finally: self.options = o_opt; CUR.pop("manual_empty_filter", None)
    DIAG_ROV = os.environ.get("DOCLING_DIAG_ROV") == "1"   # diagnostic only: metadata of clusters removed by overlap resolution
    def rov(self, clusters, cluster_type, *aa, **kw):   # D2: GT clusters never enter overlap groups; others: Docling unchanged
        if base != "G":
            # D1 (rule b): clusters kept ONLY by the T-arm empty-filter exemption (empty T targets) never enter overlap groups,
            # so every other cluster gets exactly the baseline's overlap-resolution outcome (test collateral: exempt clusters bridged overlap
            # groups and displaced formula/section-header/text clusters). They are kept as-is (= T targets). Counted:
            # E_exempt_bypass_overlap = exempt empty clusters that bypassed; T_exempt_overlaps_kept = of those, intersection >= 50% of their
            # own area with a kept non-exempt regular cluster (possible duplicate rendering of that region's predicted text).
            exk = [c for c in clusters if c.id in exempt_ids() and not c.cells] if (EXEMPT and cluster_type == "regular") else []
            if exk:
                xi = {id(c) for c in exk}; r = o_rov(self, [c for c in clusters if id(c) not in xi], cluster_type, *aa, **kw)
                bump("E_exempt_bypass_overlap", len(exk))
                bump("T_exempt_overlaps_kept", sum(1 for e in exk if any(inter(e.bbox.as_tuple(), c.bbox.as_tuple()) >= 0.5 * max(e.bbox.area(), 1e-9) for c in r)))
                r = r + exk
            else: r = o_rov(self, clusters, cluster_type, *aa, **kw)
            if DIAG_ROV:
                keep = {id(c) for c in r}; ex = exempt_ids() if EXEMPT else set(); exk = [c for c in clusters if c.id in ex and not c.cells]
                for c in clusters:
                    if id(c) in keep: continue
                    ov = any(inter(c.bbox.as_tuple(), e.bbox.as_tuple()) > 0 for e in exk if e is not c)
                    bump(f"DIAG_rov_removed_{cluster_type}_{c.label.value}_{'overlaps_exempt_empty' if ov else 'no_exempt_overlap'}")
                for e in exk: bump(f"DIAG_rov_exempt_empty_{'kept' if id(e) in keep else 'removed'}")
            return r
        gid = set(CUR.get("gt_cluster_ids", [])); g = [c for c in clusters if c.id in gid]; o = [c for c in clusters if c.id not in gid]
        return (o_rov(self, o, cluster_type, *aa, **kw) if o else []) + g
    def cross(self, special_clusters):                  # D2: GT clusters never lose a cross-type coincident-pair election
        if base != "G": return o_cross(self, special_clusters)
        gid = set(CUR.get("gt_cluster_ids", [])); r = o_cross(self, special_clusters); keep = {id(c) for c in r}
        bump("E_bypassed_GT_cross", sum(1 for c in special_clusters if id(c) not in keep and c.id in gid))
        return [c for c in special_clusters if id(c) in keep or c.id in gid]
    def spec(self):                                     # D2: full-page-picture filter (area/page_area > 0.90) bypassed for GT pictures
        if base != "G": return o_spec(self)
        gid = set(CUR.get("gt_cluster_ids", [])); W, Hh = self.page_size.width, self.page_size.height
        bump("E_bypassed_GT_fullpage", sum(1 for c in self.special_clusters if c.id in gid and c.label == DocItemLabel.PICTURE and c.bbox.area() / max(W * Hh, 1e-9) > 0.90))
        ps = self.page_size; self.page_size = ps.model_copy(update={"width": W * 1e6, "height": Hh * 1e6})   # page_area only feeds that filter
        try: return o_spec(self)
        finally: self.page_size = ps
    LayoutPostprocessor._assign_cells_to_clusters, LayoutPostprocessor._process_regular_clusters = assign, prc
    LayoutPostprocessor._remove_overlapping_clusters, LayoutPostprocessor._handle_cross_type_overlaps, LayoutPostprocessor._process_special_clusters = rov, cross, spec

    # ---------------- verbatim rendering patches (rule a) ----------------
    o_text_ser, o_tab_ser = MD.MarkdownTextSerializer.serialize, MD.MarkdownTableSerializer.serialize
    o_lb = MD.MarkdownTextSerializer._md_line_breaks
    def text_ser(self, *, item, doc_serializer, doc, **kw):
        # injected TextItem: no underscore/html escaping and no GFM hard-break rewriting ('\n' -> '  \n') of the GT text.
        # Kept (structural): heading newline folding, list marker, code fences.
        if item.self_ref not in INJ["text"]: return o_text_ser(self, item=item, doc_serializer=doc_serializer, doc=doc, **kw)
        p0 = doc_serializer.params; doc_serializer.params = p0.model_copy(update={"escape_underscores": False, "escape_html": False})
        MD.MarkdownTextSerializer._md_line_breaks = lambda s, t: t
        try: return o_text_ser(self, item=item, doc_serializer=doc_serializer, doc=doc, **kw)
        finally: doc_serializer.params = p0; MD.MarkdownTextSerializer._md_line_breaks = o_lb
    # captions attached to a table/picture are rendered by DocSerializer.serialize_captions -> post_process(caption.text) (escaped), not by
    # the text serializer: for injected captions of THIS item only, post_process skips escaping for exactly that caption text.
    o_caps, o_pp = MD.MarkdownDocSerializer.serialize_captions, MD.MarkdownDocSerializer.post_process
    def caps(self, item, **kw):
        refs = [r.resolve(self.doc) for r in getattr(item, "captions", [])]
        inj = {c.text for c in refs if c.self_ref in INJ["text"]}
        if not inj: return o_caps(self, item=item, **kw)
        if any(c.self_ref not in INJ["text"] and c.text in inj for c in refs): CUR["counts"]["verbatim_caption_collision"] = CUR["counts"].get("verbatim_caption_collision", 0) + 1
        CUR["verbatim_texts"] = inj
        try: return o_caps(self, item=item, **kw)
        finally: CUR.pop("verbatim_texts", None)
    def pp(self, text, **kw):
        if text in CUR.get("verbatim_texts", ()): kw = dict(kw, escape_html=False, escape_underscores=False)
        return o_pp(self, text=text, **kw)
    MD.MarkdownDocSerializer.serialize_captions, MD.MarkdownDocSerializer.post_process = caps, pp
    # footnotes of a table/picture: DocSerializer.serialize_footnotes joins all footnote texts and post_processes (escapes) the JOINED string.
    # If any footnote of THIS item is injected: post_process each non-injected footnote separately (escaping is per character, so this equals
    # escaping the join), injected footnotes verbatim; same delimiter and order. Without injected footnotes the original runs unchanged.
    from docling_core.transforms.serializer.common import DocSerializer as _DS
    from docling_core.types.doc import TextItem as _TI
    o_ftn = _DS.serialize_footnotes
    def ftn(self, item, **kw):
        params = self.params.merge_with_patch(patch=kw)
        fts = [it for f in getattr(item, "footnotes", []) if isinstance(it := f.resolve(self.doc), _TI) and it.self_ref not in self.get_excluded_refs(**kw)]
        if DocItemLabel.FOOTNOTE not in params.labels or not any(it.self_ref in INJ["text"] for it in fts): return o_ftn(self, item=item, **kw)
        CUR["counts"]["T_footnote_verbatim"] = CUR["counts"].get("T_footnote_verbatim", 0) + sum(it.self_ref in INJ["text"] for it in fts)
        parts = [it.text if it.self_ref in INJ["text"] else o_pp(self, text=it.text) for it in fts]
        return MD.create_ser_result(text=params.caption_delim.join(parts), span_source=[MD.create_ser_result(text=it.text, span_source=it) for it in fts])
    _DS.serialize_footnotes = ftn
    def tab_ser(self, *, item, doc_serializer, doc, **kw):
        h = INJ["tab"].get(item.self_ref)
        if h is None or kw.get("_nested_in_table"): return o_tab_ser(self, item=item, doc_serializer=doc_serializer, doc=doc, **kw)
        t0 = MD.tabulate; MD.tabulate = lambda *x, **k: h   # the pipe-table body of THIS item becomes the injected HTML; captions/footnotes unchanged
        try: r = o_tab_ser(self, item=item, doc_serializer=doc_serializer, doc=doc, **kw)
        finally: MD.tabulate = t0
        if h not in r.text: CUR["counts"]["Tab_empty_grid_appended"] = CUR["counts"].get("Tab_empty_grid_appended", 0) + 1; r = MD.create_ser_result(text=(r.text + "\n\n" + h).strip(), span_source=item)
        return r
    MD.MarkdownTextSerializer.serialize, MD.MarkdownTableSerializer.serialize = text_ser, tab_ser

    # ---------------- document-level injection (T, F, Tab, TabHTML) ----------------
    def protected(n, bb):
        own = [g for g in gt.items(n) if center_in(bb, g["_box"])]
        return bool(own) and min(own, key=lambda g: area(g["_box"]))["category_type"] in PROTECT_FROM_T
    def inject(n, res):
        doc, page = res.document, res.pages[0]; H = page.size.height; c = CUR["counts"]; inc = lambda k, v=1: c.__setitem__(k, c.get(k, 0) + v)
        ids = CUR["ids"] = {"T": [], "T_furniture": [], "T_no_item": [], "F": [], "Tab": [], "protected_cell_texts": []}   # for the injection check
        clusters = page.predictions.layout.clusters; tl = lambda b: b.to_top_left_origin(H).as_tuple()
        if base == "G":   # injected GT clusters that Docling's postprocess removed / absorbed (finding, not malformed)
            final = {x.id for x in clusters}; kids = {k.id for x in clusters for k in x.children}
            for i in CUR.get("gt_cluster_ids", []):
                if i in final: continue
                inc("L_absorbed_as_child" if i in kids else "L_lost_in_postprocess")
                if i not in kids: CUR.setdefault("L_lost_ids", []).append(i)
            gidset = set(CUR.get("gt_cluster_ids", []))   # absorbed GT children: is their (predicted OCR) text serialized? checked after export
            CUR["children"] = [(k.id, x.label.value, " ".join(cl.text for cl in k.cells)) for x in clusters for k in x.children if k.id in gidset]
        # empty-cluster filter measurement (all arms): E_empty_removed = clusters removed for having no OCR cells; T_lost_empty_filter = non-empty
        # GT text items whose T-oracle target cluster (G: its own GT cluster; P: best raw text cluster by inter/GT-area >= 0.5) was removed.
        er = {i for i, _ in CUR.get("empty_removed", [])}; inc("E_empty_removed", len(er))
        if base == "G": inc("L_lost_empty_filter", sum(1 for i in CUR.get("gt_cluster_ids", []) if i in er))
        for gi, tgt in t_target_map().items():
            if tgt in er: inc("T_lost_empty_filter")   # raw T target removed by the empty filter (measured in every P arm; option B: also in T arms)
        items = [it for it, _ in doc.iterate_items(included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}) if getattr(it, "prov", None)]
        def cl_of(prov):
            pb = tl(prov.bbox); best = max(clusters, key=lambda x: iou(tl(x.bbox), pb), default=None)
            return best if best is not None and iou(tl(best.bbox), pb) >= 0.9 else None
        cl_items = {}
        for it in items:
            for k, p in enumerate(it.prov):
                x = cl_of(p)
                if x is not None: cl_items.setdefault(x.id, []).append((it, k))
                else: inc("prov_unmapped")
        if "T" in stages:
            tcl = [x for x in clusters if x.label in TLAB]; gts = [g for g in gt.items(n) if g["category_type"] in TEXT_GT]; asg = {}
            for g in gts:
                if not (g.get("text") or "").strip(): inc("T_empty_gt"); continue
                if base == "G": b = next((x for x in tcl if x.id == g["_i"]), None)
                else:
                    sc = [(inter(g["_box"], tl(x.bbox)) / max(area(g["_box"]), 1e-9), k) for k, x in enumerate(tcl)]
                    b = tcl[max(sc)[1]] if sc and max(sc)[0] >= TCOV_THR else None
                if b is None:   # option B accounting: target cluster existed in the RAW layout but did not survive Docling's cleanup
                    if base != "G" and g["_i"] in t_target_map():
                        tg = t_target_map()[g["_i"]]; inc("lost_to_layout_cleanup")
                        # accounting only: _other split into removed by other cleanup steps (overlap removal etc.) vs target
                        # SURVIVED but its box was adjusted (shrunk to its OCR cells / relabelled) so it no longer covers >= 50% of the GT item
                        if tg in er: inc("lost_to_layout_cleanup_empty_filter")
                        else:
                            inc("lost_to_layout_cleanup_other")
                            inc("lost_to_layout_cleanup_other_target_survived" if any(x.id == tg for x in clusters) else "lost_to_layout_cleanup_other_target_removed")
                    else: inc("T_dropped")
                    continue
                asg.setdefault(b.id, (b, []))[1].append(g)
            boxes = [g["_box"] for _, gs in asg.values() for g in gs]
            comp = {}
            for cid, (b, gs) in asg.items():
                pieces = [(g["_box"][1], g["_box"][0], g["text"]) for g in gs]
                for cell in b.cells:
                    bb = tl(cell.rect.to_bounding_box())
                    if any(center_in(bb, x) for x in boxes):
                        if not protected(n, bb): continue
                        inc("T_protected_cells"); ids["protected_cell_texts"].append(cell.text)
                    pieces.append((bb[1], bb[0], cell.text))
                comp[cid] = " ".join(t for _, _, t in sorted(pieces, key=lambda p: (p[0], p[1])))
                if cid not in cl_items: inc("T_lost_no_item", len(gs)); ids["T_no_item"] += [g["_i"] for g in gs]; continue
                if b.label in FURN: inc("lost_to_layout_label", len(gs)); ids["T_furniture"] += [g["_i"] for g in gs]   # FURNITURE: injected, never exported
                else: ids["T"] += [g["_i"] for g in gs]
                inc("T_assigned", len(gs))
            done = set()
            for cid in comp:
                for it, _ in cl_items.get(cid, []):
                    if it.self_ref in done: continue
                    done.add(it.self_ref); parts = []
                    for p in it.prov:
                        x = cl_of(p)
                        parts.append(comp[x.id] if x is not None and x.id in comp else it.text[p.charspan[0]:p.charspan[1]])
                    it.text = " ".join(parts); INJ["text"].add(it.self_ref)
        def match(label, cat, gs=None):
            cs = [x for x in clusters if x.label == label]; gs = [g for g in gt.items(n) if g["category_type"] == cat] if gs is None else gs
            if base == "G": m = {x.id: g for x in cs for g in gs if x.id == g["_i"]}
            else:
                preds = [{"bbox": tl(x.bbox), "cid": x.id} for x in cs]; mm = greedy_iou(gs, preds); m = {p["cid"]: mm[id(p)] for p in preds if id(p) in mm}
                CUR.setdefault("match_geom", []).append(match_geom(cat, gs, preds, mm, "cid"))
            return m, len(gs) - len(m)
        if "F" in stages:
            m, d = match(DocItemLabel.FORMULA, "equation_isolated"); inc("F_dropped", d)
            for cid, g in m.items():
                its = [it for it, _ in cl_items.get(cid, []) if it.label == DocItemLabel.FORMULA]
                if not its: inc("F_no_item"); continue
                its[0].text = gt_latex(g); INJ["latex"].add(its[0].self_ref); inc("F_matched"); ids["F"].append(g["_i"])
        if "Tab" in stages:
            tg, ndef = split_gt_tables(gt.items(n))   # shared annotation-defect rule (oracle_common): defect GT tables never injected
            if ndef: inc("Tab_dropped_annotation_defect", ndef)
            m, d = match(DocItemLabel.TABLE, "table", tg); inc("Tab_dropped", d)
            for cid, g in m.items():
                its = [it for it, _ in cl_items.get(cid, []) if it.label in (DocItemLabel.TABLE, DocItemLabel.DOCUMENT_INDEX)]
                if not its: inc("Tab_no_item"); continue
                INJ["tab"][its[0].self_ref] = g.get("html") or ""; inc("Tab_matched"); ids["Tab"].append(g["_i"])
        if "TabHTML" in stages:
            for it in items:
                if it.label in (DocItemLabel.TABLE, DocItemLabel.DOCUMENT_INDEX):
                    INJ["tab"][it.self_ref] = it.export_to_html(doc=doc, add_caption=False); inc("TabHTML_rendered")

    # ---------------- converter (identical options to scripts/infer/run_docling.py) ----------------
    o = PdfPipelineOptions(artifacts_path=str(ROOT / "models/docling"), accelerator_options=AcceleratorOptions(device="cpu"),
                           ocr_options=RapidOcrOptions(backend="onnxruntime"))
    if a.formula: o.do_formula_enrichment = True
    if a.formula:   # CodeFormula output cache: record in run, replay in assemble (desync asserted); output-neutral in run mode
        from docling.models.stages.code_formula.code_formula_vlm_model import CodeFormulaVlmModel
        from docling_core.types.doc import CodeLanguageLabel
        o_cf = CodeFormulaVlmModel.__call__
        def cf_call(self, doc, element_batch):
            if a.cmd == "assemble":
                recs = CUR["replay"]["formula"]
                for el in element_batch:
                    i = CUR["cf_i"]; assert i < len(recs), f"formula replay: more elements than cached ({len(recs)})"
                    r, it = recs[i], el.item; CUR["cf_i"] = i + 1
                    assert r["ref"] == it.self_ref, f"formula replay desync at {i}: {it.self_ref} vs cached {r['ref']}"
                    it.text = r["text"]
                    if r.get("code_language") is not None: it.code_language = CodeLanguageLabel(r["code_language"])
                    yield it
            else:
                for it in o_cf(self, doc, element_batch):
                    cl = getattr(it, "code_language", None)
                    CUR["rec"]["formula"].append({"ref": it.self_ref, "text": it.text, "code_language": cl.value if cl is not None else None}); yield it
        CodeFormulaVlmModel.__call__ = cf_call
    conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=o), InputFormat.IMAGE: ImageFormatOption(pipeline_options=o)})

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); sp = out / "_stats.json"; names = read_list(a.split)
    st = {"arm": a.arm, "mode": a.cmd, "formula": a.formula, "pages": {}}
    if a.resume and sp.exists():
        old = json.loads(sp.read_text(encoding="utf-8")); assert (old["arm"], old["mode"], old.get("formula")) == (a.arm, a.cmd, a.formula); st = old
        cur = out / "_current.txt"
        if cur.exists() and cur.read_text(encoding="utf-8") not in st["pages"]:
            # Docling/onnxruntime SIGSEGVs intermittently on this Mac (same page ok in other processes, byte-identical output): retry the crashed
            # page in the new process up to 2 times (counted in crash_retries); a 3rd crash on the same page is logged as a failure.
            cn = cur.read_text(encoding="utf-8"); cr = st.setdefault("crash_retries", {}); cr[cn] = cr.get(cn, 0) + 1
            if cr[cn] > 2: st["pages"][cn] = {"status": "fail", "error": "CRASH (process died on this page 3 times)"}
            # persist the retry count NOW: a page that crashes deterministically would otherwise crash again before any save()
            # and never reach the 3-crash rule (resume loop stall seen on test Pass P). Output-neutral.
            _t = sp.with_suffix(".tmp"); _t.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8"); _t.replace(sp)
    def save():
        tmp = sp.with_suffix(".tmp"); tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8"); tmp.replace(sp)
    cdir = Path(a.cache) if a.cache else None
    if cdir: cdir.mkdir(parents=True, exist_ok=True)
    for i, n in enumerate(names):
        if n in st["pages"]: continue
        (out / "_current.txt").write_text(n, encoding="utf-8")
        CUR.clear(); CUR.update(page=n, rec={"ocr": []}, ocr_i=0, cf_i=0, counts={}); [v.clear() for v in INJ.values()]
        if a.formula: CUR["rec"].update(formula_enrichment=True, formula=[])
        if a.cmd == "assemble":
            cf = Path(a.cache_p if base == "P" else a.cache_g) / (Path(n).stem + ".json")
            if not cf.exists(): st["pages"][n] = {"status": "fail", "error": "no cache entry (base pass failed on this page)"}; save(); continue
            CUR["replay"] = json.loads(cf.read_text(encoding="utf-8"))
            assert bool(CUR["replay"].get("formula_enrichment")) == a.formula, "cache formula setting differs from --formula"
        t = time.time(); w = []
        try:
            with capture_warnings() as w:
                res = conv.convert(str(staged(n)))
                if a.cmd == "assemble": assert CUR["ocr_i"] == len(CUR["replay"]["ocr"]), f"OCR replay used {CUR['ocr_i']} of {len(CUR['replay']['ocr'])} calls"
                if a.cmd == "assemble" and a.formula: assert CUR["cf_i"] == len(CUR["replay"]["formula"]), f"formula replay used {CUR['cf_i']} of {len(CUR['replay']['formula'])}"
                inject(n, res)   # all arms: accounting (L / empty-filter counts); injection only for the arm's stages
                md = res.document.export_to_markdown()
                if CUR.get("children"):   # measurement only: L_child_serialized / L_child_not_serialized / L_child_empty, by parent label
                    import html as _h, re as _re, unicodedata as _u
                    nz = lambda s: _re.sub(r"\s+", "", _u.normalize("NFKC", s or "")); nmd = nz(md)
                    for _, plab, tx in CUR["children"]:
                        if not tx.strip(): k = "L_child_empty"
                        else: k = "L_child_serialized" if any(nz(v) in nmd for v in (tx, _h.escape(tx, quote=False), _re.sub(r"(?<!\\)_", r"\\_", _h.escape(tx, quote=False)))) else "L_child_not_serialized"
                        CUR["counts"][k] = CUR["counts"].get(k, 0) + 1; CUR["counts"][f"{k}__{plab}"] = CUR["counts"].get(f"{k}__{plab}", 0) + 1
            (out / md_name(n)).write_text(md, encoding="utf-8")
            # LAYOUT INVARIANT sidecar (metadata only, output-neutral): final post-processed clusters (top level +
            # children with parent label): label, bbox (rounded), and whether the cluster exists only through a documented exemption (D1).
            ex = CUR.get("exempt_kept_ids", set()); lay = []
            def _walk(cs, parent):
                for x in cs:
                    lay.append({"type": x.label.value, "bbox": [round(float(v), 3) for v in x.bbox.as_tuple()], "parent": parent, "exempt_rule": "D1" if x.id in ex else None})
                    _walk(x.children, x.label.value)
            _walk(res.pages[0].predictions.layout.clusters if res.pages and res.pages[0].predictions.layout else [], None)
            # POST-INJECTION section "items": the FINAL DoclingDocument item tree after inject() (T/F/Tab write into these items):
            # label, content layer, parent label, prov bboxes (rounded); no text (content is the oracle's business; checked by the injection check).
            H0 = res.pages[0].size.height if res.pages else 0; itl = []
            for it, _lvl in res.document.iterate_items(included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}, with_groups=True):
                par = it.parent.resolve(res.document) if getattr(it, "parent", None) is not None else None
                pl = getattr(par, "label", None); pl = pl.value if hasattr(pl, "value") else (str(pl) if pl is not None else None)
                bb = [round(float(v), 3) for pr in (getattr(it, "prov", None) or []) for v in pr.bbox.to_top_left_origin(H0).as_tuple()]
                lab = getattr(it, "label", None); lab = lab.value if hasattr(lab, "value") else str(lab)
                itl.append({"type": f"{lab}|{getattr(it, 'content_layer', None).value if getattr(it, 'content_layer', None) is not None else ''}", "bbox": bb, "parent": pl, "exempt_rule": None})
            (out / "_layout").mkdir(exist_ok=True); (out / "_layout" / (Path(n).stem + ".json")).write_text(json.dumps({"clusters": lay, "items": itl}), encoding="utf-8")
            if cdir: (cdir / (Path(n).stem + ".json")).write_text(json.dumps(CUR["rec"], ensure_ascii=False), encoding="utf-8")
            st["pages"][n] = {"status": "ok" if md.strip() else "empty", "seconds": round(time.time() - t, 3), "oracle": CUR["counts"], "inj_ids": CUR.get("ids", {}), "L_lost_ids": CUR.get("L_lost_ids", []), "n_warnings": len(w), **({"match_geom": CUR["match_geom"]} if CUR.get("match_geom") else {})}
        except Exception as e:
            traceback.print_exc(); st["pages"][n] = {"status": "fail", "error": type(e).__name__, "seconds": round(time.time() - t, 3)}
        if i % 10 == 0: save(); print(i, f"{time.time() - t:.1f}s", flush=True)
    save(); (out / "_current.txt").unlink(missing_ok=True)
    s = [v["status"] for v in st["pages"].values()]; print("pages:", len(s), "ok:", s.count("ok"), "empty:", s.count("empty"), "fail:", s.count("fail"))

if __name__ == "__main__": main()
