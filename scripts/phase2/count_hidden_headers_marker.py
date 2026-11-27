# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""AGGREGATE-ONLY count (no names, no content): Marker SectionHeader blocks hidden at render time (ignore_for_output; SectionHeaderProcessor
hides headers with no recognised text) in a harness output's post-injection layout sidecars (<dir>/_layout/<stem>.json, type 'SectionHeader|ignored').
Usage: count_hidden_headers_marker.py <pred dir> [<pred dir> ...]"""
import glob, json, os, sys
def walk(x):
    if isinstance(x, dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x, list):
        for v in x: yield from walk(v)
for d in sys.argv[1:]:
    fs = sorted(glob.glob(os.path.join(d, "_layout", "*.json"))); n = pages = 0
    for f in fs:
        k = sum(1 for o in walk(json.load(open(f))) if o.get("type") == "SectionHeader|ignored"); n += k; pages += k > 0
    print(f"{d}: sidecars {len(fs)}; hidden empty SectionHeaders {n} on {pages} pages")
