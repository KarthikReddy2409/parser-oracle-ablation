# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Docling D1 exemption side effect, UNIQUE counts from layout sidecars (metadata only; no text, no page names).
For every final cluster with exempt_rule (kept only through the T-arm empty-filter exemption), report whether it overlaps a kept non-exempt
cluster by >= 50% of its own area (possible double rendering of that region: GT text in the exempt cluster + predicted text of the other),
the other cluster's label, and whether the exempt cluster ended up top-level or nested as a child (children of tables/pictures are not
serialized). Usage: exempt_overlap_docling.py <split> <arm_dir>"""
import argparse, collections, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("arm_dir"); a = ap.parse_args()
inter = lambda p, q: max(0, min(p[2], q[2]) - max(p[0], q[0])) * max(0, min(p[3], q[3]) - max(p[1], q[1]))
area = lambda p: max(0, p[2] - p[0]) * max(0, p[3] - p[1])
c = collections.Counter(); lab = collections.Counter(); pages = set()
for n in [l.strip() for l in open(ROOT / f"splits/{a.split}.txt") if l.strip()]:
    f = Path(a.arm_dir) / "_layout" / (Path(n).stem + ".json")
    if not f.exists(): continue
    cl = json.load(open(f))["clusters"]; ex = [x for x in cl if x.get("exempt_rule")]; ot = [x for x in cl if not x.get("exempt_rule")]
    for e in ex:
        c["exempt_clusters"] += 1; c["exempt_" + ("toplevel" if e["parent"] is None else "child_of_" + e["parent"])] += 1
        hits = [o for o in ot if inter(e["bbox"], o["bbox"]) >= 0.5 * max(area(e["bbox"]), 1e-9)]
        if hits: c["exempt_overlapping_kept_ge50"] += 1; pages.add(n); lab.update({h["type"] for h in hits})
c["pages_with_overlap"] = len(pages)
print(f"{a.arm_dir}: {dict(c)}\n   labels of overlapped kept clusters: {dict(lab)}")
