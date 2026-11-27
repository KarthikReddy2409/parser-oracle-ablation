# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""COMPONENT TRANSPLANT analysis. Inputs = OFFICIAL evaluator outputs only (results/runs/
<label>/result/), aggregated exactly as scripts/bootstrap_gains.py (same load / page_status / aggregate functions, imported, not re-implemented).

Per host, ONE common page set = pages ok in the baseline AND in every listed arm (oracle, transplant, reference); ONE paired resample matrix
(B, seed) over it, shared by every arm, so every difference below is paired.
For each stage s (own metric: Tab -> TEDS (+TEDS-S), F -> formula CDM, LRO -> reading-order edit; Overall secondary):
  oracle gain     dO = M(S-s) - M(baseline)            transplant gain dX = M(X-s) - M(baseline)      (edit gains = (base - arm) x 100)
  RESIDUAL (PRIMARY) = dO - dX = M(S-s) - M(X-s)       paired CI
  RECOVERED share R = dX / dO, percentile CI over the same resamples, reported ONLY if the lower CI bound of dO (own metric) >= 2 points
  Tab with --ref Tab=<serializer label>: the same quantities against the Tab-serializer arm (HTML-output effect removed).
ORACLE-RANKING VALIDATION: stages ranked by Overall gain (the only unit common to all stages); for each stage pair the paired
  difference of oracle gains and of transplant gains with CIs; agreement = same sign; exact-ranking agreement rate over the resamples; Kendall
  tau (point) between the two rankings. Data-only arms (--data name=label, e.g. host + all MinerU components): values only, no claims.
Usage: transplant_analysis.py --split dev --host marker --baseline L --stage Tab=S_label:X_label [--stage ...] [--ref Tab=label]
       [--data name=label ...] [--B 10000] [--seed 20261111] --out results/transplant_<split>_<host>.csv"""
import argparse, csv, itertools, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap_gains import load, page_status, aggregate, resample, ROOT   # noqa: E402

OWN = {"Tab": ["table_teds", "table_teds_s"], "F": ["formula_cdm"], "LRO": ["read_order_edit"]}

def gain(a, b, m): return ((b - a) * 100) if m.endswith("edit") else (a - b)   # positive = arm better than b

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--split", required=True); ap.add_argument("--host", required=True); ap.add_argument("--baseline", required=True)
    ap.add_argument("--stage", action="append", required=True); ap.add_argument("--ref", action="append", default=[]); ap.add_argument("--data", action="append", default=[])
    ap.add_argument("--B", type=int, default=10000); ap.add_argument("--seed", type=int, default=20261111); ap.add_argument("--out", required=True); a = ap.parse_args()
    pages = [l.strip() for l in open(ROOT / f"splits/{a.split}.txt") if l.strip()]
    stages = {}
    for s in a.stage: k, v = s.split("=", 1); o, x = v.split(":"); stages[k] = (o, x)
    refs = dict(s.split("=", 1) for s in a.ref); data = dict(s.split("=", 1) for s in a.data)
    labels = [a.baseline] + [l for o, x in stages.values() for l in (o, x)] + list(refs.values()) + list(data.values())
    per = {l: load(l) for l in dict.fromkeys(labels)}
    ok = {l: {p for p, s in page_status(l, pages).items() if s == "ok"} for l in per}
    common = [p for p in pages if all(p in ok[l] for l in per)]
    excl = {l: len(pages) - len(ok[l]) for l in per}
    print(f"host={a.host} split={a.split} common set {len(common)}/{len(pages)}; non-ok per label: " + ", ".join(f"{l}={n}" for l, n in excl.items() if n))
    W, W0 = resample(len(common), a.B, a.seed), np.ones((1, len(common)))
    pt = {l: aggregate(per[l], common, W0) for l in per}; bs = {l: aggregate(per[l], common, W) for l in per}
    rows = []
    def row(kind, stage, metric, name, p, b, extra=None):
        lo, hi = np.percentile(b, [2.5, 97.5]); r = dict(host=a.host, split=a.split, kind=kind, stage=stage, metric=metric, quantity=name,
                 point=round(float(p), 4), ci_lo=round(float(lo), 4), ci_hi=round(float(hi), 4), n_common=len(common), n_split=len(pages))
        r.update(extra or {}); rows.append(r); return r
    B0 = a.baseline
    for st, (o, x) in stages.items():
        for m in OWN[st] + ["overall"]:
            for refname, R in [("baseline", B0)] + ([("serializer", refs[st])] if st in refs else []):
                dO_p, dO_b = gain(pt[o][m][0], pt[R][m][0], m), gain(bs[o][m], bs[R][m], m)
                dX_p, dX_b = gain(pt[x][m][0], pt[R][m][0], m), gain(bs[x][m], bs[R][m], m)
                k = "own" if m in OWN[st] else "overall"; tag = f"vs_{refname}"
                rO = row(k, st, m, f"oracle_gain_{tag}", dO_p, dO_b); row(k, st, m, f"transplant_gain_{tag}", dX_p, dX_b)
                row(k, st, m, f"residual_oracle_minus_transplant_{tag}", dO_p - dX_p, dO_b - dX_b)
                if k == "own":
                    if rO["ci_lo"] >= 2:
                        with np.errstate(divide="ignore", invalid="ignore"): rb = dX_b / dO_b
                        row(k, st, m, f"recovered_share_{tag}", dX_p / dO_p, rb[np.isfinite(rb)])
                    else: rows.append(dict(host=a.host, split=a.split, kind=k, stage=st, metric=m, quantity=f"recovered_share_{tag}", point="n/a (oracle gain lower CI < 2)",
                                           ci_lo="", ci_hi="", n_common=len(common), n_split=len(pages)))
    # oracle-ranking validation on Overall gains
    S = list(stages)
    if len(S) >= 2:
        gO = {s: (gain(pt[stages[s][0]]["overall"][0], pt[B0]["overall"][0], "overall"), gain(bs[stages[s][0]]["overall"], bs[B0]["overall"], "overall")) for s in S}
        gX = {s: (gain(pt[stages[s][1]]["overall"][0], pt[B0]["overall"][0], "overall"), gain(bs[stages[s][1]]["overall"], bs[B0]["overall"], "overall")) for s in S}
        for s1, s2 in itertools.combinations(S, 2):
            ro = row("ranking", f"{s1}-{s2}", "overall", "oracle_gain_difference", gO[s1][0] - gO[s2][0], gO[s1][1] - gO[s2][1])
            rx = row("ranking", f"{s1}-{s2}", "overall", "transplant_gain_difference", gX[s1][0] - gX[s2][0], gX[s1][1] - gX[s2][1])
            rx["same_sign_point"] = bool(np.sign(ro["point"]) == np.sign(rx["point"]))
        rkO = sorted(S, key=lambda s: -gO[s][0]); rkX = sorted(S, key=lambda s: -gX[s][0])
        conc = sum(1 if (rkO.index(i) - rkO.index(j)) * (rkX.index(i) - rkX.index(j)) > 0 else -1 for i, j in itertools.combinations(S, 2))
        tau = conc / len(list(itertools.combinations(S, 2)))
        agree = np.mean([[sorted(S, key=lambda s: -gO[s][1][b]) == sorted(S, key=lambda s: -gX[s][1][b])] for b in range(a.B)])
        rows.append(dict(host=a.host, split=a.split, kind="ranking", stage=">".join(rkO), metric="overall", quantity="oracle_ranking", point="", ci_lo="", ci_hi="", n_common=len(common), n_split=len(pages)))
        rows.append(dict(host=a.host, split=a.split, kind="ranking", stage=">".join(rkX), metric="overall", quantity="transplant_ranking", point="", ci_lo="", ci_hi="", n_common=len(common), n_split=len(pages)))
        rows.append(dict(host=a.host, split=a.split, kind="ranking", stage="", metric="overall", quantity="kendall_tau_point", point=round(tau, 4), ci_lo="", ci_hi="", n_common=len(common), n_split=len(pages)))
        rows.append(dict(host=a.host, split=a.split, kind="ranking", stage="", metric="overall", quantity="exact_ranking_agreement_rate_over_resamples", point=round(float(agree), 4), ci_lo="", ci_hi="", n_common=len(common), n_split=len(pages)))
    for name, l in data.items():   # data only: values, no comparisons
        for m in ["overall", "text_edit", "formula_cdm", "table_teds", "table_teds_s", "read_order_edit"]:
            rows.append(dict(host=a.host, split=a.split, kind="data", stage=name, metric=m, quantity="value", point=round(float(pt[l][m][0]), 4), ci_lo="", ci_hi="", n_common=len(common), n_split=len(pages)))
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(ROOT / a.out, "w", newline="") as fh: w = csv.DictWriter(fh, keys); w.writeheader(); w.writerows(rows)
    for r in rows: print(f"{r['kind']:8s} {r['stage']:12s} {r['metric']:16s} {r['quantity']:48s} {r['point']!s:>10} [{r['ci_lo']!s}, {r['ci_hi']!s}]" + (f" same_sign={r['same_sign_point']}" if "same_sign_point" in r else ""))

if __name__ == "__main__": main()
