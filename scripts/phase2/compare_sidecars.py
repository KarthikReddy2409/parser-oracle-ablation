# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Aggregate-only comparison of two harness output dirs beyond the markdown: layout sidecars (_layout/<stem>.json, byte compare) and per-page
oracle counters (_stats.json pages[*].oracle, dict equality; 'seconds' etc. ignored). Used by the transplant adapter identity test.
Usage: compare_sidecars.py <split> <dirA> <dirB>   (prints counts only)"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
split, A, B = sys.argv[1:4]; names = [l.strip() for l in open(ROOT / f"splits/{split}.txt") if l.strip()]
sa, sb = (json.load(open(Path(d) / "_stats.json"))["pages"] for d in (A, B))
lay = [0, 0, 0]; cnt = [0, 0, 0]
for n in names:
    fa, fb = Path(A) / "_layout" / (Path(n).stem + ".json"), Path(B) / "_layout" / (Path(n).stem + ".json")
    if not (fa.exists() and fb.exists()): lay[2] += 1
    else: lay[0 if fa.read_bytes() == fb.read_bytes() else 1] += 1
    if n not in sa or n not in sb: cnt[2] += 1
    else: cnt[0 if (sa[n].get("oracle"), sa[n].get("status")) == (sb[n].get("oracle"), sb[n].get("status")) else 1] += 1
print(f"sidecars identical {lay[0]} differ {lay[1]} missing {lay[2]} | counters+status identical {cnt[0]} differ {cnt[1]} missing {cnt[2]}")
