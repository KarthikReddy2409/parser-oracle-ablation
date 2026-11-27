# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Fetch Surya/Marker checkpoints from models.datalab.to (datalab-to's official host) into a project-local cache,
WITHOUT the pickle-format training_args.bin (replaced by a 0-byte placeholder so Surya's check_manifest sees the file and
does not re-download). Records sha256 of every file; compares S3 ETag (md5) when the ETag is a plain md5.
Usage: python3 -I fetch_surya.py <cache_dir> <manifest_out>"""
import hashlib, json, sys, urllib.request
UA = {"User-Agent": "oracle-ablation-research/0.1 (weights fetch)"}
def get(u, t): return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t)
from pathlib import Path
BASE = "https://models.datalab.to"
CKPTS = ["text_detection/2025_05_07", "text_recognition/2025_05_16", "layout/2025_02_18",
         "table_recognition/2025_02_18", "ocr_error_detection/2025_02_18"]   # from surya/settings.py (marker 1.8.2 / surya-ocr 0.14.x)
SKIP = {"training_args.bin"}
cache, out = Path(sys.argv[1]), Path(sys.argv[2]); lines = []; bad = 0
for c in CKPTS:
    man_bytes = get(f"{BASE}/{c}/manifest.json", 60).read()
    files = json.loads(man_bytes)["files"]; d = cache / c; d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_bytes(man_bytes)
    for f in files:
        dest = d / f
        if f in SKIP:
            dest.write_bytes(b""); lines.append(f"{'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'}  {dest}  PLACEHOLDER-EMPTY (pickle-format file withheld)"); continue
        req = get(f"{BASE}/{c}/{f}", 300); data = req.read()
        etag = (req.headers.get("ETag") or "").strip('"')
        md5 = hashlib.md5(data).hexdigest(); status = "ETAG-MD5-OK" if etag == md5 else ("ETAG-NONMD5" if "-" in etag or len(etag) != 32 else "ETAG-MISMATCH")
        bad += status == "ETAG-MISMATCH"
        dest.write_bytes(data); lines.append(f"{hashlib.sha256(data).hexdigest()}  {dest}  host={BASE} {status}")
        print(c, f, len(data), status, flush=True)
out.write_text("\n".join(lines) + "\n"); print("bad", bad); sys.exit(1 if bad else 0)
