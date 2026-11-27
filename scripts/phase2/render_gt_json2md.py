# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Render OmniDocBench GT pages to markdown with the OFFICIAL vendor/OmniDocBench/tools/json2md.py, UNMODIFIED (RO-floor check).
json2md.py has hard-coded relative paths (../demo_data/omnidocbench_demo/{OmniDocBench_demo.json,images,mds}) and processes one JSON list in one
pass; one bad page aborts the whole pass (truncated relation pointing to a GT block without 'order'). So it is run ONCE PER PAGE in a scratch
layout under <out>/work (1-page JSON, image symlink), in envs/json2md (langid 1.1.6). Pages where the official script fails are logged in
<out>/_pages.csv (status=fail, exception type) and get NO markdown (scored as missing by the evaluator, reported).
Usage: render_gt_json2md.py <split> <out_dir>"""
import csv, json, os, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; PY = ROOT / "envs/json2md/bin/python"; SCRIPT = ROOT / "vendor/OmniDocBench/tools/json2md.py"
split, out = sys.argv[1], Path(sys.argv[2]).resolve(); out.mkdir(parents=True, exist_ok=True)
names = [l.strip() for l in open(ROOT / f"splits/{split}.txt") if l.strip()]; want = set(names)
gt = {p["page_info"]["image_path"].split("/")[-1]: p for p in json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json", encoding="utf-8")) if p["page_info"]["image_path"].split("/")[-1] in want}
rows = []
for n in names:
    w = out / "work"; shutil.rmtree(w, ignore_errors=True); d = w / "demo_data/omnidocbench_demo"; (d / "images").mkdir(parents=True); (w / "run").mkdir()
    json.dump([gt[n]], open(d / "OmniDocBench_demo.json", "w", encoding="utf-8"), ensure_ascii=False)
    os.symlink(ROOT / "data/OmniDocBench/images" / n, d / "images" / n)
    t0 = time.time(); r = subprocess.run([str(PY), str(SCRIPT)], cwd=w / "run", capture_output=True, text=True); sec = round(time.time() - t0, 3)
    md = d / "mds" / (n[:-4] + ".md")
    if r.returncode == 0 and md.exists():
        shutil.copy(md, out / md.name); rows.append((n, "ok", sec, "", sum("Merged truncated" in l for l in r.stdout.splitlines())))
    else:
        err = (r.stderr.strip().splitlines() or ["?"])[-1].split(":")[0]; rows.append((n, "fail", sec, err, ""))
        if md.exists(): md.unlink()  # partial file from an aborted pass is not used
shutil.rmtree(out / "work", ignore_errors=True)
with open(out / "_pages.csv", "w", newline="") as f: csv.writer(f).writerows([("image", "status", "seconds", "error", "merged_truncated")] + rows)
print(f"{split}: {sum(r[1]=='ok' for r in rows)} ok / {sum(r[1]=='fail' for r in rows)} fail; errors: {sorted(set(r[3] for r in rows if r[3]))}")
