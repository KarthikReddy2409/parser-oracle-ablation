# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Shared helpers for per-tool runners: image list handling, resumable per-page logging. No scoring here."""
import csv, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
IMAGES = ROOT / "data/OmniDocBench/images"
def read_list(split, limit=None):
    names = [l.strip() for l in (ROOT / f"splits/{split}.txt").read_text().splitlines() if l.strip()] if split != "all" \
        else sorted(p.name for p in IMAGES.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    return names[:limit] if limit else names
def md_name(image): return Path(image).stem + ".md"
class PageLog:
    """results rows: image,status,seconds,error[,warnings]  (status: ok | fail | empty). Appends; resumable. Failures are never dropped.
    New files get a 5th `warnings` column (per-page captured log/warning messages, see capture_warnings); existing 4-column files stay 4-column."""
    def __init__(self, path):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        self.new = not self.path.exists() or self.path.stat().st_size == 0   # 0-byte file = header never flushed (crash) -> treat as new
        if not self.new: self.ncols = len(next(csv.reader(open(self.path, encoding="utf-8"))))
        else: self.ncols = 5
        self.f = open(self.path, "a", newline="", encoding="utf-8"); self.w = csv.writer(self.f)
        if self.new: self.w.writerow(["image", "status", "seconds", "error", "warnings"]); self.f.flush()
    def add(self, image, status, seconds, error="", warnings=""):
        row = [image, status, f"{seconds:.3f}", error[:300].replace("\n", " ")]
        if self.ncols >= 5: row.append(warnings[:1000].replace("\n", " "))
        self.w.writerow(row); self.f.flush()
import contextlib, logging, warnings as _warnings
class _Grab(logging.Handler):
    def __init__(self): super().__init__(logging.WARNING); self.msgs = []; self.seen = set()
    def emit(self, r):
        if id(r) in self.seen: return          # same record reaching us via several loggers (propagation)
        self.seen.add(id(r)); self.msgs.append(f"{r.name}:{r.levelname}:{r.getMessage()}")
@contextlib.contextmanager
def capture_warnings(extra_loggers=("RapidOCR", "rapidocr", "docling", "surya", "marker", "mineru", "paddlex", "ppocr")):
    """Collect WARNING+ log records (root and named loggers whose propagation may be off) and Python warnings raised while processing ONE page.
    Usage: with capture_warnings() as w: ...; then log.add(..., warnings=\" | \".join(w))  (w is a list, filled on exit)."""
    h = _Grab(); loggers = [logging.getLogger()] + [logging.getLogger(n) for n in extra_loggers]
    for l in loggers: l.addHandler(h)
    out = []
    try:
        with _warnings.catch_warnings(record=True) as ws:
            _warnings.simplefilter("always")
            yield out
    finally:
        for l in loggers: l.removeHandler(h)
        out.extend(h.msgs); out.extend(f"PyWarning:{w.category.__name__}:{w.message}" for w in ws)
def done_set(out_dir):
    """Pages not to redo on resume: non-empty .md outputs PLUS pages logged as a native CRASH (status fail, error starting 'CRASH') so a deterministic crash cannot loop forever.
    Ordinary exception failures are retried on resume."""
    d = {p.stem for p in Path(out_dir).glob("*.md") if p.stat().st_size > 0}
    f = Path(out_dir) / "_pages.csv"
    if f.exists():
        for r in csv.reader(open(f, encoding="utf-8")):
            if len(r) >= 4 and r[1] == "fail" and r[3].startswith("CRASH"): d.add(Path(r[0]).stem)
    return d
def mark_current(out_dir, image):
    """Record the page being processed so a wrapper can attribute a native crash (segfault) to it."""
    (Path(out_dir) / "_current.txt").write_text(image, encoding="utf-8")

# --- short-name staging (applied to ALL tools and ALL arms) ---
# Every input is fed to a tool under a short deterministic name pNNNN.<ext> (NNNN = index in the sorted list of all 1651 benchmark images),
# via a symlink in data/staged/. Outputs are mapped back to the ORIGINAL stem (md_name) so scoring is unchanged. Mapping: splits/short_names.csv.
STAGED = ROOT / "data/staged"
def _short_map():
    names = sorted(p.name for p in IMAGES.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    return {n: f"p{i:04d}{Path(n).suffix.lower()}" for i, n in enumerate(names)}
SHORT = _short_map()
def staged(image):
    """Return path of the short-named symlink for an original image name (created on demand)."""
    STAGED.mkdir(parents=True, exist_ok=True); s = STAGED / SHORT[image]
    if not s.is_symlink(): os.symlink(IMAGES / image, s)
    return s
