# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Evaluator profiling on a dev subset (run ONLY on an idle machine). Each variant runs the OFFICIAL evaluator in Docker from its own cwd and records wall time and the metric JSON.
Usage: envs/eval/bin/python scripts/profile_eval.py <split> <pred_dir> <variant>[,<variant>...]
Variants: name=text|rest flags, see VARIANTS. Scores of every variant are saved under results/profile/<variant>/ for identity checks."""
import json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
split, pred, variants = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
# variant: (formula_metrics, table, reading_order, match_workers, cdm_workers, teds_workers)
V = {
 "all_w4":      (["Edit_dist", "CDM"], True, True, 4, 4, 4),
 "noCDM_w4":    (["Edit_dist"],        True, True, 4, 4, 4),
 "match_only_w4": (None,               False, True, 4, 4, 4),   # text + reading order only (matching dominates)
 "all_w8":      (["Edit_dist", "CDM"], True, True, 8, 8, 8),
 "all_w10":     (["Edit_dist", "CDM"], True, True, 10, 10, 10),
 "all_w1":      (["Edit_dist", "CDM"], True, True, 1, 1, 1),
}
gt_all = json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json"))
names = {l.strip() for l in (ROOT / f"splits/{split}.txt").read_text().splitlines() if l.strip()}
gt = [p for p in gt_all if p["page_info"]["image_path"] in names]; assert len(gt) == len(names)
env = dict(os.environ, DOCKER_CONFIG=str(ROOT / ".docker_cfg"), DOCKER_HOST=os.environ.get("DOCKER_HOST", "unix://" + os.path.expanduser("~/.docker/run/docker.sock")))
H = lambda p: "/workspace/" + str(Path(p).resolve().relative_to(ROOT))
for v in variants:
    fm, tab, ro, mw, cw, tw = V[v]; run = ROOT / "results/profile" / f"{split}_{v}"; run.mkdir(parents=True, exist_ok=True)
    json.dump(gt, open(run / "gt.json", "w"), ensure_ascii=False)
    cfg = "end2end_eval:\n  metrics:\n    text_block:\n      metric: [Edit_dist]\n"
    if fm: cfg += f"    display_formula:\n      metric: {json.dumps(fm)}\n      cdm_workers: {cw}\n"
    if tab: cfg += f"    table:\n      metric: [TEDS, Edit_dist]\n      teds_workers: {tw}\n"
    if ro: cfg += "    reading_order:\n      metric: [Edit_dist]\n"
    cfg += f"""  dataset:
    dataset_name: end2end_dataset
    ground_truth:
      data_path: {H(run / 'gt.json')}
    prediction:
      data_path: {H(pred)}
    match_method: quick_match
    match_workers: {mw}
    quick_match_truncated_timeout_sec: 300
    match_timeout_sec: 420
    timeout_fallback_max_chunk_span: 10
    timeout_fallback_order_penalty: 0.10
"""
    (run / "config.yaml").write_text(cfg)
    subprocess.run(["rm", "-rf", str(run / "result")])
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", "-e", "HF_HUB_OFFLINE=1", "-v", f"{ROOT}:/workspace", "-w", H(run),
           "omnidocbench-eval-local", "python", "/workspace/vendor/OmniDocBench/pdf_validation.py", "--config", H(run / "config.yaml")]
    t = time.time(); p = subprocess.run(cmd, env=env, capture_output=True, text=True); dt = time.time() - t
    (run / "eval_stdout.log").write_text(p.stdout + "\n" + p.stderr)
    print(f"{split}_{v}: rc={p.returncode} wall={dt:.1f}s", flush=True)
    with open(ROOT / "results/profile/timings.csv", "a") as f: f.write(f"{time.strftime('%F %T')},{split},{v},{p.returncode},{dt:.1f}\n")
