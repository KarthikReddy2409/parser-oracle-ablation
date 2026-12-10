# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Paired page-level bootstrap CIs for oracle gains vs a baseline run. Inputs = OFFICIAL evaluator outputs only (results/runs/<label>/result/).
Aggregation re-implements the evaluator's page-level averages exactly (verified to reproduce runs.csv to 1e-10 on dev arms):
  text / reading-order edit = mean over pages of *_per_page_edit.json; formula CDM / table TEDS / TEDS-S = mean over pages of the mean of that
  page's per-sample scores (per_sample_CDM.json / per_table_TEDS.json, key '<image>_[i]'); Overall = ((1-text)*100 + TEDS + CDM)/3.
Bootstrap unit = page; resample with replacement, same resample for arm and baseline (paired); each metric averaged over the resampled pages
that carry it (with multiplicity). Percentile 95% CI. Gains: positive = better (edit-distance gains = (baseline - arm) * 100).
PAGE SETS (all tools): two rows per (arm, metric):
  pageset=common (PRIMARY): pages that are OK in BOTH the baseline and this arm (a page failing in the baseline but succeeding in an oracle arm
    must not count as an oracle gain); resample over the common pages only; baseline re-aggregated on the same pages.
  pageset=all: every split page (official evaluator scope; failed pages scored as whatever md the evaluator saw). Identical to the earlier
    output (same resample matrix W).
  Page status comes from results/page_status/<label>.csv when present (exported from the prediction folder by
    scripts/export_page_status.py), else from the prediction folder the run scored (results/runs/<label>/config.yaml prediction.data_path):
    Docling harness _stats.json pages[*].status ('ok' only); MinerU harness _stats.json pages[*].md startswith 'FAIL' -> fail;
    runner _pages.csv latest status per image ('ok' only); any page without a .md file -> missing; .md with no non-whitespace -> empty.
  n_excl_base / n_excl_arm = split pages excluded because non-ok in the baseline / in the arm (a page non-ok in both counts in both).
Usage: bootstrap_gains.py --split test --baseline <label> --arms name=label ... [--B 1000] [--seed 20261111] [--out file.csv]"""
import argparse, collections, csv, glob, json, re
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
METRICS = ["overall", "text_edit", "formula_cdm", "table_teds", "table_teds_s", "read_order_edit"]

def load(label):
    d = glob.glob(str(ROOT / f"results/runs/{label}/result/*_metric_result.json"))
    assert len(d) == 1, (label, d); d = d[0].removesuffix("metric_result.json")
    def grp(f, key=None):
        g = collections.defaultdict(list)
        for k, v in json.load(open(f)).items(): g[k.rsplit("_[", 1)[0]].append(v if key is None else v[key])
        return {k: float(np.mean(v)) for k, v in g.items()}
    return {"text_edit": json.load(open(d + "text_block_per_page_edit.json")), "read_order_edit": json.load(open(d + "reading_order_per_page_edit.json")),
            "formula_cdm": grp(d + "display_formula_per_sample_CDM.json"), "table_teds": grp(d + "table_per_table_TEDS.json", "TEDS"),
            "table_teds_s": grp(d + "table_per_table_TEDS.json", "TEDS_structure_only")}

def pred_dir(label):
    txt = open(ROOT / f"results/runs/{label}/config.yaml").read()
    m = re.search(r"prediction:\s*\n\s*data_path:\s*(\S+)", txt); assert m, label
    p = m.group(1); return ROOT / p.removeprefix("/workspace/") if p.startswith("/workspace/") else Path(p)

def page_status(label, pages):
    """image -> status ('ok' | 'fail' | 'crash' | 'empty' | 'missing' | other non-ok status string); see module doc.
    If results/page_status/<label>.csv exists (exported by scripts/export_page_status.py from the same logic below), it is used instead of the
    prediction folder, so the bootstrap re-derives without predictions (code release)."""
    sf = ROOT / f"results/page_status/{label}.csv"
    if sf.exists():
        st = {r["image"]: r["status"] for r in csv.DictReader(open(sf))}
        miss = [p for p in pages if p not in st]; assert not miss, f"{sf}: {len(miss)} split pages missing"
        return {p: st[p] for p in pages}
    return page_status_from_preds(label, pages)

def page_status_from_preds(label, pages):
    d = pred_dir(label); st = {}
    if (d / "_stats.json").exists():
        P = json.load(open(d / "_stats.json"))["pages"]
        for k, v in P.items():
            if "status" in v: st[k] = v["status"]
            else: st[k] = "fail" if str(v.get("md", "")).startswith("FAIL") else "ok"
    elif (d / "_pages.csv").exists():
        for r in csv.DictReader(open(d / "_pages.csv")): st[r["image"]] = r["status"]
    else: print(f"WARNING {label}: no _stats.json/_pages.csv in {d}; status from .md files only")
    out = {}
    for p in pages:
        md = d / (p.rsplit(".", 1)[0] + ".md"); s = st.get(p, "ok" if not st else "missing")
        if not md.exists(): s = "missing"
        elif s == "ok" and not md.read_text(errors="replace").strip(): s = "empty"
        out[p] = s
    return out

def aggregate(per, pages, W):
    """W: (B, N) page multiplicities. Returns metric -> (B,) values on the reporting scale (edit as fraction, scores x100)."""
    out = {}
    for m, d in per.items():
        idx = np.array([i for i, p in enumerate(pages) if p in d], dtype=int); v = np.array([d[pages[i]] for i in idx], dtype=float)
        w = W[:, idx]; out[m] = (w @ v) / w.sum(1) * (1 if m.endswith("edit") else 100)
    out["overall"] = ((1 - out["text_edit"]) * 100 + out["table_teds"] + out["formula_cdm"]) / 3
    return out

def resample(n, B, seed): rng = np.random.default_rng(seed); return np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(B)]).astype(float)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--split", required=True); ap.add_argument("--baseline", required=True)
    ap.add_argument("--arms", nargs="+", required=True); ap.add_argument("--B", type=int, default=1000); ap.add_argument("--seed", type=int, default=20261111)
    ap.add_argument("--exclude-pages", help="file of page names removed from the paired common set (gate exclusions; counted in n_excl_gate, never printed)")
    ap.add_argument("--out"); a = ap.parse_args()
    EXCL = {l.strip() for l in open(a.exclude_pages) if l.strip()} if a.exclude_pages else set()
    pages = [l.strip() for l in open(ROOT / f"splits/{a.split}.txt") if l.strip()]; N = len(pages)
    base = load(a.baseline)
    for m, d in base.items(): assert set(d) <= set(pages), (m, len(set(d) - set(pages)))
    bst = page_status(a.baseline, pages); b_ok = {p for p in pages if bst[p] == "ok"}
    print(f"baseline {a.baseline}: non-ok pages {N - len(b_ok)} {dict(collections.Counter(s for s in bst.values() if s != 'ok'))}")
    W = resample(N, a.B, a.seed); W0 = np.ones((1, N)); b_pt, b_bs = aggregate(base, pages, W0), aggregate(base, pages, W)
    rows = []
    def emit(name, label, pageset, a_pt, a_bs, bp, bb, arm, pg, nb, na):
        for m in METRICS:
            s = 100 if m.endswith("edit") else 1; sign = -1 if m.endswith("edit") else 1
            g_pt = sign * (a_pt[m][0] - bp[m][0]) * s; g_bs = sign * (a_bs[m] - bb[m]) * s; lo, hi = np.percentile(g_bs, [2.5, 97.5])
            rows.append(dict(arm=name, label=label, pageset=pageset, metric=m, value=round(float(a_pt[m][0]), 6), base_value=round(float(bp[m][0]), 6),
                             gain=round(float(g_pt), 4), ci_lo=round(float(lo), 4), ci_hi=round(float(hi), 4),
                             n_pages=len(pg) if m == "overall" else sum(p in arm[m] for p in pg), n_split=N, n_excl_base=nb, n_excl_arm=na,
                             **({"n_excl_gate": len(EXCL & set(pages))} if EXCL else {})))
    for spec in a.arms:
        name, label = spec.split("=", 1); arm = load(label)
        for m in base: assert set(arm[m]) == set(base[m]), f"{name}: page set of {m} differs from baseline ({len(arm[m])} vs {len(base[m])})"
        ast = page_status(label, pages); a_ok = {p for p in pages if ast[p] == "ok"}
        common = [p for p in pages if p in b_ok and p in a_ok and p not in EXCL]; nb, na = N - len(b_ok), N - len(a_ok)
        if EXCL: print(f"{name}: gate exclusions removed from common set: {len([p for p in pages if p in EXCL and p in b_ok and p in a_ok])}")
        print(f"{name}: arm non-ok {na} {dict(collections.Counter(s for s in ast.values() if s != 'ok'))}; common set {len(common)}/{N} "
              f"(excluded {N - len(common)}: non-ok in baseline {nb}, in arm {na}; ok in arm but not baseline {len(a_ok - b_ok)})")
        # PRIMARY: paired common set (own resample over the common pages; seed fixed so reruns are reproducible)
        Wc = resample(len(common), a.B, a.seed); Wc0 = np.ones((1, len(common)))
        emit(name, label, "common", aggregate(arm, common, Wc0), aggregate(arm, common, Wc), aggregate(base, common, Wc0), aggregate(base, common, Wc),
             arm, common, nb, na)
        emit(name, label, "all", aggregate(arm, pages, W0), aggregate(arm, pages, W), b_pt, b_bs, arm, pages, nb, na)
    print(f"split={a.split} N={N} B={a.B} seed={a.seed} baseline={a.baseline}")
    for r in rows: print(f"{r['arm']:14s} {r['pageset']:6s} {r['metric']:16s} value {r['value']:10.4f}  gain {r['gain']:+8.3f}  95% CI [{r['ci_lo']:+8.3f}, {r['ci_hi']:+8.3f}]  pages {r['n_pages']}")
    if a.out:
        with open(a.out, "w", newline="") as fh: w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)

if __name__ == "__main__": main()
