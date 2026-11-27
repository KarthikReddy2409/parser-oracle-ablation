# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""MinerU 3.4.0 pipeline backend via its official CLI (`mineru -p <dir> -o <out> -b pipeline`), run in chunks so a crash loses at most one chunk.
CPU forced, local weights (model-source=local, our own config file; MinerU's CLI downloader is NOT used).
Usage: run_mineru.py <split|all> <out_dir> [--chunk 20] [--limit N]. Per-page time = chunk wall time / pages in chunk (CLI does not report per page)."""
import argparse, os, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(__file__)); from common import *
ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("out"); ap.add_argument("--chunk", type=int, default=20); ap.add_argument("--limit", type=int); a = ap.parse_args()
env = dict(os.environ, MINERU_TOOLS_CONFIG_JSON=str(ROOT / "models/mineru/mineru.json"), MINERU_MODEL_SOURCE="local", MINERU_DEVICE_MODE="cpu",
           HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HOME=str(ROOT / "models/hf_cache"))
exe = str(ROOT / "envs/mineru/bin/mineru")
out = Path(a.out); out.mkdir(parents=True, exist_ok=True); log = PageLog(out / "_pages.csv"); have = done_set(out)
names = [n for n in read_list(a.split, a.limit) if Path(n).stem not in have]; print(f"{len(names)} pages to do, {len(have)} already done", flush=True)
for c in range(0, len(names), a.chunk):
    chunk = names[c:c + a.chunk]
    with tempfile.TemporaryDirectory() as td_in, tempfile.TemporaryDirectory() as td_out:
        for n in chunk: os.symlink(IMAGES / n, Path(td_in) / SHORT[n])
        t = time.time(); p = subprocess.run([exe, "-p", td_in, "-o", td_out, "-b", "pipeline"], env=env, capture_output=True, text=True)
        dt = time.time() - t
        (out / "_cli.log").open("a").write(f"--- chunk {c} rc={p.returncode} {dt:.1f}s\n{p.stdout[-1500:]}\n{p.stderr[-3000:]}\n")
        cw = "chunk-level(not per page): " + " ; ".join(l.strip()[:160] for l in (p.stdout + p.stderr).splitlines() if "WARNING" in l)[:600]   # CLI warnings cannot be attributed to one page
        for n in chunk:
            s = Path(SHORT[n]).stem; hits = list(Path(td_out).glob(f"{s}/*/{s}.md"))
            if hits and hits[0].stat().st_size > 0:
                shutil.copyfile(hits[0], out / md_name(n)); log.add(n, "ok", dt / len(chunk), warnings=cw)
            else: log.add(n, "empty" if hits else "fail", dt / len(chunk), f"no md produced; rc={p.returncode}", warnings=cw)
    print(f"chunk {c//a.chunk} done rc={p.returncode} {dt:.0f}s ({dt/len(chunk):.1f}s/page)", flush=True)
