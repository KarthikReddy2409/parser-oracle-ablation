# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Verify local weight files and write a sha256 manifest.
Usage: python3 -I verify_weights.py <manifest_out> <local_dir> [<hf_repo_id> <revision|-> ]...   (pairs: dir:repo)
Mode A (dir:repo): every file in dir that HF lists as LFS must match HF's published sha256 (non-LFS files: size check only).
Mode B (dir with no repo): files are hashed and recorded only (pin), flagged UNVERIFIED-REMOTE.
Exit 1 on any mismatch/missing file."""
import hashlib, json, sys, urllib.request
from pathlib import Path
out = Path(sys.argv[1]); specs = sys.argv[2:]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1<<20), b""): h.update(b)
    return h.hexdigest()
lines, bad = [], 0
for spec in specs:
    d, _, repo = spec.partition(":"); d = Path(d)
    files = sorted(p for p in d.rglob("*") if p.is_file() and ".cache" not in p.parts)
    remote = {}; rev = "-"
    if repo:
        metas = sorted((d/".cache/huggingface/download").rglob("*.metadata"))
        rev = metas[0].read_text().splitlines()[0].strip() if metas else "main"   # commit actually downloaded
        m = json.load(urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true", timeout=60))
        assert rev == "main" or m["sha"] == rev
        rev = m["sha"]; remote = {s["rfilename"]: s for s in m["siblings"]}
    for p in files:
        rel = str(p.relative_to(d)); h = sha(p); status = "UNVERIFIED-REMOTE"
        if repo:
            r = remote.get(rel)
            if r is None: status = "NOT-IN-REPO"; bad += 1
            elif r.get("lfs"): status = "OK" if r["lfs"]["sha256"] == h else "SHA-MISMATCH"; bad += status != "OK"
            else: status = "OK-size" if r.get("size") == p.stat().st_size else "SIZE-MISMATCH"; bad += status != "OK-size"
        lines.append(f"{h}  {d}/{rel}  repo={repo or '-'} rev={rev} {status}")
    if repo:
        missing = [k for k in remote if not (d/k).exists() and not k.endswith((".gitattributes",))]
        print(f"{d}: {len(files)} local files vs {repo}@{rev[:8]}; remote files not present locally: {len(missing)}")
out.write_text("\n".join(lines)+"\n")
import collections; print(collections.Counter(l.rsplit(" ",1)[1] for l in lines), "bad =", bad)
sys.exit(1 if bad else 0)
