# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Run the official evaluator (src.cli.main, unmodified) with a content-addressed cache around CDM.evaluate.
Key = sha256(gt_latex, pred_latex) AFTER the evaluator's own preprocessing (CDM.evaluate receives the final strings), so a hit means the
exact same CDM computation. Results with cdm_eval_error are NOT cached. Cache dir: env CDM_CACHE_DIR (one file per key, atomic rename).
Hit/miss counters are appended to $CDM_CACHE_DIR/_stats.log. Vendor code is untouched (monkeypatch at runtime). Usage: cdm_cache_main.py <evaluator args>"""
import hashlib, json, os, sys
sys.path.insert(0, "/workspace/vendor/OmniDocBench")
from src.metrics import cdm_metric
D = os.environ["CDM_CACHE_DIR"]; os.makedirs(D, exist_ok=True)
_orig = cdm_metric.CDM.evaluate
def _stat(k):
    with open(os.path.join(D, "_stats.log"), "a") as f: f.write(k + "\n")
def evaluate(self, gt_latex, pred_latex, img_id, sample_context=None):
    key = hashlib.sha256(json.dumps([gt_latex, pred_latex], ensure_ascii=False).encode()).hexdigest(); p = os.path.join(D, key + ".json")
    if os.path.exists(p):
        try: r = json.load(open(p)); _stat("hit"); return r
        except Exception: pass
    r = _orig(self, gt_latex, pred_latex, img_id, sample_context)
    _stat("miss")
    if not r.get("cdm_eval_error"):
        t = p + f".{os.getpid()}.tmp"; json.dump(r, open(t, "w"), ensure_ascii=False); os.replace(t, p)
    else: _stat("error_not_cached")
    return r
cdm_metric.CDM.evaluate = evaluate
from src.cli import main
main(sys.argv[1:])
