# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Run the OFFICIAL OmniDocBench evaluator on a prediction folder and log one row to results/runs.csv.
Scores come only from the official evaluator (pdf_validation.py) + its metric JSON (same key paths as the official skills/scripts/parse_results.py,
whose stdout is saved alongside). No LLM judging. Run with the eval venv's python.
Usage: eval_run.py --label L --pred DIR --split smoke3|dev|test|all --tool T --version V --settings S --hardware H [--cdm] [--note N]"""
import argparse, csv, datetime, json, os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; V = ROOT / "vendor/OmniDocBench"
ap = argparse.ArgumentParser()
for k in ("label", "pred", "split", "tool", "version", "settings", "hardware"): ap.add_argument("--" + k, required=True)
ap.add_argument("--cdm", action="store_true"); ap.add_argument("--docker", action="store_true", help="run official evaluator inside omnidocbench-eval-local (needed for CDM); project mounted at /workspace"); ap.add_argument("--cdm-cache", default="", help="dir (under project) for the CDM result cache; docker only"); ap.add_argument("--dropped", default="", help="oracle arms: dropped GT item counts per stage, e.g. T=47;F=86 (from harness _stats.json)"); ap.add_argument("--lost-layout", default="", help="oracle arms: injected GT items lost because the tool drops the (predicted) block by its layout label, e.g. T=9 (from the injection check)"); ap.add_argument("--note", default=""); ap.add_argument("--workers", type=int, default=4)
a = ap.parse_args()
run = ROOT / "results/runs" / a.label; run.mkdir(parents=True, exist_ok=True)
gt_all = json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json"))
if a.split == "all": gt = gt_all
else:
    names = {l.strip() for l in (ROOT / f"splits/{a.split}.txt").read_text().splitlines() if l.strip()}
    gt = [p for p in gt_all if p["page_info"]["image_path"] in names]; assert len(gt) == len(names), (len(gt), len(names))
gt_path = run / "gt.json"; json.dump(gt, open(gt_path, "w"), ensure_ascii=False)
H = (lambda p: str(p)) if not a.docker else (lambda p: "/workspace/" + str(Path(p).resolve().relative_to(ROOT)))
fm = ["Edit_dist", "CDM"] if a.cdm else ["Edit_dist"]
cfg = f"""end2end_eval:
  metrics:
    text_block:
      metric: [Edit_dist]
    display_formula:
      metric: {json.dumps(fm)}
{('      cdm_workers: %d' % a.workers) if a.cdm else ''}
    table:
      metric: [TEDS, Edit_dist]
      teds_workers: {a.workers}
    reading_order:
      metric: [Edit_dist]
  dataset:
    dataset_name: end2end_dataset
    ground_truth:
      data_path: {H(gt_path)}
    prediction:
      data_path: {H(Path(a.pred))}
    match_method: quick_match
    match_workers: {a.workers}
    quick_match_truncated_timeout_sec: 300
    match_timeout_sec: 420
    timeout_fallback_max_chunk_span: 10
    timeout_fallback_order_penalty: 0.10
"""
(run / "config.yaml").write_text(cfg)
env = dict(os.environ, HF_HUB_OFFLINE="1", HF_HOME=str(ROOT / "models/hf_cache"))
if a.docker:
    denv = dict(os.environ, DOCKER_CONFIG=str(ROOT / ".docker_cfg"), DOCKER_HOST=os.environ.get("DOCKER_HOST", "unix://" + os.path.expanduser("~/.docker/run/docker.sock")))
    cmd = ["docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp", "-e", "HF_HUB_OFFLINE=1", "-v", f"{ROOT}:/workspace", "-w", H(run),
           "omnidocbench-eval-local", "python", "/workspace/vendor/OmniDocBench/pdf_validation.py", "--config", H(run / "config.yaml")]
    if a.cdm_cache:
        cmd[cmd.index("omnidocbench-eval-local"):cmd.index("omnidocbench-eval-local")] = ["-e", "CDM_CACHE_DIR=" + H(a.cdm_cache)]
        cmd[cmd.index("/workspace/vendor/OmniDocBench/pdf_validation.py")] = "/workspace/scripts/cdm_cache_main.py"
    t = time.time(); p = subprocess.run(cmd, env=denv, capture_output=True, text=True)
else:
    t = time.time(); p = subprocess.run([sys.executable, str(V / "pdf_validation.py"), "--config", str(run / "config.yaml")], cwd=run, env=env, capture_output=True, text=True)
(run / "eval_stdout.log").write_text(p.stdout + "\n" + p.stderr); print("evaluator rc", p.returncode, f"{time.time()-t:.0f}s")
if p.returncode: print(p.stderr[-1500:]); sys.exit(1)
pr = subprocess.run([sys.executable, str(V / "skills/scripts/parse_results.py"), str(run / "result"), "--pred", str(Path(a.pred).resolve())], capture_output=True, text=True)
(run / "parse_results.txt").write_text(pr.stdout + pr.stderr); print(pr.stdout)
prefix = next((run / "result").glob("*_metric_result.json")).name.removesuffix("_metric_result.json")
m = json.load(open(run / f"result/{prefix}_metric_result.json")); s = json.load(open(run / f"result/{prefix}_run_summary.json"))
def g(d, *k):
    for x in k:
        if not isinstance(d, dict) or x not in d: return ""
        d = d[x]
    return d
sc = lambda v: "" if v == "" else round(v * 100, 4)
pages = list(csv.DictReader(open(Path(a.pred) / "_pages.csv"))) if (Path(a.pred) / "_pages.csv").exists() else []
if not pages and (Path(a.pred) / "_stats.json").exists():   # oracle-harness output dirs have _stats.json, no _pages.csv
    for k, v in json.load(open(Path(a.pred) / "_stats.json"))["pages"].items():
        stt = v.get("status") or ("fail" if str(v.get("md", "")).startswith("FAIL") else "ok")
        mdp = Path(a.pred) / (k.rsplit(".", 1)[0] + ".md")
        if stt == "ok" and mdp.exists() and not mdp.read_text(errors="replace").strip(): stt = "empty"
        pages.append({"image": k, "status": "fail" if stt == "crash" else stt, "seconds": v.get("seconds", 0) or 0})
last = {r["image"]: r for r in pages}                                   # latest status per image
n_fail = sum(r["status"] == "fail" for r in last.values()); n_empty = sum(r["status"] == "empty" for r in last.values())
n_md = sum(1 for _ in Path(a.pred).glob("*.md")); n_missing = len(gt) - sum((Path(a.pred) / (p["page_info"]["image_path"][:-4] + ".md")).exists() for p in gt)
secs = sum(float(r["seconds"]) for r in last.values() if r["status"] in ("ok", "empty"))
row = dict(run_id=a.label, timestamp=datetime.datetime.now().isoformat(timespec="seconds"), tool=a.tool, tool_version=a.version, env="envs/" + a.tool.split("-")[0],
           settings=a.settings, dataset_version="v1.7@0604d98/HF aa1ee96", split=a.split, n_pages=len(gt), hardware=a.hardware,
           metric_set="full(CDM)" if a.cdm else "noCDM(Overall N/A)", text_edit=g(m, "text_block", "all", "Edit_dist", "ALL_page_avg"),
           formula_cdm=sc(g(m, "display_formula", "page", "CDM", "ALL")), table_teds=sc(g(m, "table", "page", "TEDS", "ALL")),
           table_teds_s=sc(g(m, "table", "page", "TEDS_structure_only", "ALL")), read_order_edit=g(m, "reading_order", "all", "Edit_dist", "ALL_page_avg"),
           overall=g(s, "notebook_metric_summary", "overall_notebook") if a.cdm else "", wall_seconds=round(secs, 1),
           sec_per_page=round(secs / max(1, len(last)), 2), failures=f"fail={n_fail};empty_md={n_empty};missing_md={n_missing}", notes=a.note, dropped_gt_items=a.dropped, lost_to_layout_label=a.lost_layout)
f = ROOT / "results/runs.csv"; hdr = next(csv.reader(open(f)))
assert list(row) == hdr, (list(row), hdr)
with open(f, "a", newline="") as fh: csv.DictWriter(fh, hdr).writerow(row)
print("logged:", {k: row[k] for k in ("run_id", "n_pages", "text_edit", "table_teds", "read_order_edit", "sec_per_page", "failures")})
