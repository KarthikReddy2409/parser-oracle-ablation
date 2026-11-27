# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Marker 1.8.2, use_llm OFF (default), CPU forced, local Surya cache. Usage: run_marker.py <split|all> <out_dir> [--limit N]"""
import argparse, os, sys, time
sys.path.insert(0, os.path.dirname(__file__)); from common import *
os.environ.update({"TORCH_DEVICE": "cpu", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "MODEL_CACHE_DIR": str(ROOT / "models/marker")})
ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("out"); ap.add_argument("--limit", type=int); ap.add_argument("--pdf", action="store_true", help="input = data/dev_pdfs/<stem>.pdf (made by official tools/image_to_pdf.py)"); a = ap.parse_args()
from marker.converters.pdf import PdfConverter
from marker.models import create_model_dict
from marker.output import text_from_rendered
conv = PdfConverter(artifact_dict=create_model_dict(), config={"output_format": "markdown"})   # use_llm defaults False
out = Path(a.out); out.mkdir(parents=True, exist_ok=True); log = PageLog(out / "_pages.csv"); have = done_set(out)
names = read_list(a.split, a.limit); print(f"{len(names)} pages, {len(have)} already done", flush=True)
for i, n in enumerate(names):
    if Path(n).stem in have: continue
    t = time.time(); w = []; mark_current(out, n)
    try:
        with capture_warnings() as w: md, _, _ = text_from_rendered(conv(str(ROOT / "data/dev_pdfs" / (Path(n).stem + ".pdf")) if a.pdf else str(staged(n))))
        (out / md_name(n)).write_text(md, encoding="utf-8"); log.add(n, "ok" if md.strip() else "empty", time.time() - t, warnings=" | ".join(w))
    except Exception as e: log.add(n, "fail", time.time() - t, f"{type(e).__name__}: {e}", warnings=" | ".join(w))
    if i % 10 == 0: print(i, n, f"{time.time()-t:.1f}s", flush=True)
