# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Deterministic stratified dev/test split of OmniDocBench (stratified by data_source).
Within each source, pages are ordered by sha256("omnidocbench-split-v1|"+image_path); first ceil(15%) -> dev.
Usage: python3 -I scripts/make_split.py data/OmniDocBench/OmniDocBench.json splits/"""
import hashlib, json, math, sys, collections
from pathlib import Path
gt = json.load(open(sys.argv[1])); out = Path(sys.argv[2]); out.mkdir(exist_ok=True)
by = collections.defaultdict(list)
for p in gt: by[p["page_info"]["page_attribute"]["data_source"]].append(p["page_info"]["image_path"])
dev, test = [], []
for src, imgs in sorted(by.items()):
    imgs.sort(key=lambda s: hashlib.sha256(("omnidocbench-split-v1|"+s).encode()).hexdigest())
    k = math.ceil(0.15*len(imgs)); dev += imgs[:k]; test += imgs[k:]
assert not set(dev) & set(test) and len(dev)+len(test) == len(gt)
(out/"dev.txt").write_text("\n".join(sorted(dev))+"\n"); (out/"test.txt").write_text("\n".join(sorted(test))+"\n")
print("dev",len(dev),"test",len(test))
for s,i in sorted(by.items()): print(f"  {s:22s} total {len(i):3d} dev {sum(x in set(dev) for x in i):3d}")
