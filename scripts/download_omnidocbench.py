# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Download OmniDocBench from the official HF dataset org at a pinned revision, verifying sha256.
Stdlib only. Usage: python3 -I scripts/download_omnidocbench.py <out_dir>"""
import hashlib, json, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
REPO = "opendatalab/OmniDocBench"
REV = "aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec"
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
meta = json.load(urllib.request.urlopen(f"https://huggingface.co/api/datasets/{REPO}/revision/{REV}?blobs=true"))
assert meta["sha"] == REV, meta["sha"]
files = [(s["rfilename"], (s.get("lfs") or {}).get("sha256"), s.get("size")) for s in meta["siblings"]]
def get(item):
    name, sha, size = item
    dest = out / name
    if dest.exists() and dest.stat().st_size == size: return name, "cached", None
    dest.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{REV}/{urllib.parse.quote(name)}"
    data = urllib.request.urlopen(url, timeout=120).read()
    h = hashlib.sha256(data).hexdigest()
    if sha and h != sha: return name, "SHA_MISMATCH", h
    if len(data) != size: return name, "SIZE_MISMATCH", len(data)
    dest.write_bytes(data); return name, "ok", h
bad = []
with ThreadPoolExecutor(6) as ex:
    for n, (name, st, h) in enumerate(ex.map(get, files), 1):
        if st not in ("ok", "cached"): bad.append((name, st)); print("FAIL", name, st)
        if n % 200 == 0: print(n, "/", len(files), flush=True)
print("total", len(files), "failed", len(bad))
sys.exit(1 if bad else 0)
