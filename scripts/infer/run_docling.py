# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Docling standard pipeline (NOT VlmPipeline). Usage: run_docling.py <split|all> <out_dir> [--formula] [--limit N]
Default settings except: CPU forced, local artifacts path (same weights), optional formula enrichment (config 2)."""
import argparse, os, sys, time
os.environ.setdefault("HF_HUB_OFFLINE", "1")
sys.path.insert(0, os.path.dirname(__file__)); from common import *
ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("out"); ap.add_argument("--formula", action="store_true"); ap.add_argument("--limit", type=int)
a = ap.parse_args()
from docling.document_converter import DocumentConverter, PdfFormatOption, ImageFormatOption
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.datamodel.accelerator_options import AcceleratorOptions
from docling.datamodel.pipeline_options import RapidOcrOptions
# OcrAuto picks rapidocr/onnxruntime if `onnxruntime` is importable, else silently falls back to rapidocr/TORCH (.pth weights, not used in this study).
# The ONNX backend is pinned explicitly so a missing onnxruntime fails loudly instead of changing the OCR engine.
o = PdfPipelineOptions(artifacts_path=str(ROOT / "models/docling"), accelerator_options=AcceleratorOptions(device="cpu"),
                       ocr_options=RapidOcrOptions(backend="onnxruntime"))
if a.formula: o.do_formula_enrichment = True          # config 2 only; everything else default
conv = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=o), InputFormat.IMAGE: ImageFormatOption(pipeline_options=o)})
out = Path(a.out); out.mkdir(parents=True, exist_ok=True); log = PageLog(out / "_pages.csv"); have = done_set(out)
names = read_list(a.split, a.limit); print(f"{len(names)} pages, {len(have)} already done", flush=True)
for i, n in enumerate(names):
    if Path(n).stem in have: continue
    t = time.time(); w = []; mark_current(out, n)
    try:
        with capture_warnings() as w: md = conv.convert(str(staged(n))).document.export_to_markdown()
        (out / md_name(n)).write_text(md, encoding="utf-8"); log.add(n, "ok" if md.strip() else "empty", time.time() - t, warnings=" | ".join(w))
    except Exception as e: log.add(n, "fail", time.time() - t, f"{type(e).__name__}: {e}", warnings=" | ".join(w))
    if i % 10 == 0: print(i, n, f"{time.time()-t:.1f}s", flush=True)
