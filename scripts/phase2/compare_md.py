# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Byte-compare markdown sets (DEV only). Usage: compare_md.py <split> <dirA> <dirB> [<dirA> <dirB> ...] [--counts-only]
For each pair: identical / differing / missing counts over the split's pages; for differing pages prints a short diff summary
(first differing line pair, line counts). Exit 0 always; this only reports."""
import difflib, sys
from pathlib import Path
names = [l.strip() for l in open(Path(__file__).resolve().parents[2] / f"splits/{sys.argv[1]}.txt") if l.strip()]
args = [x for x in sys.argv[2:] if x != "--counts-only"]; COUNTS_ONLY = "--counts-only" in sys.argv   # TEST split: aggregate counts only, no page names/content
for a, b in zip(args[0::2], args[1::2]):
    same, diff, miss = 0, [], []
    for n in names:
        fa, fb = Path(a) / (Path(n).stem + ".md"), Path(b) / (Path(n).stem + ".md")
        if not fa.exists() or not fb.exists(): miss.append(n); continue
        if fa.read_bytes() == fb.read_bytes(): same += 1
        else: diff.append(n)
    tot = len(names)
    print(f"{a}  vs  {b}: identical {same}/{tot} ({100*same/tot:.1f}%), differ {len(diff)}, missing {len(miss)}")
    if COUNTS_ONLY: continue
    for n in diff:
        la = (Path(a) / (Path(n).stem + ".md")).read_text(encoding="utf-8").splitlines()
        lb = (Path(b) / (Path(n).stem + ".md")).read_text(encoding="utf-8").splitlines()
        d = [l for l in difflib.unified_diff(la, lb, lineterm="", n=0) if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        print(f"   DIFF {n[:70]}  lines {len(la)}->{len(lb)}, {len(d)} changed lines; first: {d[:2]}"[:400])
    for n in miss: print(f"   MISSING {n[:70]}")
