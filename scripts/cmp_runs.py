# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Byte-compare all result *.json files of two eval runs (results/runs/<A>/result vs <B>/result). Files are matched by name after stripping the tool prefix."""
import sys, hashlib, pathlib
R = pathlib.Path("results/runs")
def files(l): return {p.name.split("_quick_match_", 1)[1]: p for p in (R / l / "result").glob("*.json")}
for a, b in [x.split(":") for x in sys.argv[1:]]:
    fa, fb = files(a), files(b); same = []; diff = []
    for k in sorted(set(fa) | set(fb)):
        if k in fa and k in fb and fa[k].read_bytes() == fb[k].read_bytes(): same.append(k)
        else: diff.append(k)
    print(f"{a} vs {b}: {len(same)} byte-identical, {len(diff)} differ, {len(set(fa)^set(fb))} missing on one side"); [print("   DIFF", k) for k in diff]
