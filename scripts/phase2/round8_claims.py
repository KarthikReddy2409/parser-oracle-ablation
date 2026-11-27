# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Mechanical check of the PRE-REGISTERED transplant claims on the transplant analysis CSVs
(results/transplant_<split>_{marker,docling,doclingF}.csv, written by scripts/transplant_analysis.py). No new statistics: every number is read
from the CSV; the criterion of each claim is applied exactly as frozen. Prints a markdown table with the requested split next to dev.
Verdicts: HELD / NOT HELD / UNDETERMINED (only where s.5 defines it: R2 Tab-vs-LRO) / DESCRIPTIVE (F3).
Usage: round8_claims.py [--split test] [--out FILE]"""
import argparse, csv
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def load(split):
    rows = {}
    for h in ("marker", "docling", "doclingF"):
        f = ROOT / f"results/transplant_{split}_{h}.csv"
        if not f.exists(): continue
        for r in csv.DictReader(open(f)):
            rows[(h, r["kind"], r["stage"], r["metric"], r["quantity"])] = r
    return rows

def q(R, *k):
    r = R.get(k)
    if r is None: return None
    f = lambda x: float(x) if x not in ("", None) else None
    return {"p": f(r["point"]), "lo": f(r["ci_lo"]), "hi": f(r["ci_hi"]), "raw": r["point"]}

def fmt(v, d=2):
    if v is None: return "n/a"
    if v["lo"] is None: return v["raw"]
    return f"{v['p']:+.{d}f} [{v['lo']:+.{d}f}, {v['hi']:+.{d}f}]"

def pos(v): return v is not None and v["lo"] is not None and v["lo"] > 0
def excl0(v): return v is not None and v["lo"] is not None and (v["lo"] > 0 or v["hi"] < 0)
def sgn(x): return (x > 0) - (x < 0)

def pair(R, h, a, b, which):   # gain(a) - gain(b); CSV stores the pair in stage order "X-Y" = gain X - gain Y
    v = q(R, h, "ranking", f"{a}-{b}", "overall", f"{which}_gain_difference")
    if v: return v
    v = q(R, h, "ranking", f"{b}-{a}", "overall", f"{which}_gain_difference")
    return None if v is None else {"p": -v["p"], "lo": -v["hi"], "hi": -v["lo"], "raw": v["raw"]}

def ranking(R, h, which):
    return next((k[2] for k in R if k[0] == h and k[1] == "ranking" and k[4] == f"{which}_ranking"), None)

def claims(R):
    out = []
    # L1 per host
    for h in ("marker", "docling"):
        g = q(R, h, "own", "LRO", "read_order_edit", "transplant_gain_vs_baseline"); r = q(R, h, "own", "LRO", "read_order_edit", "residual_oracle_minus_transplant_vs_baseline")
        s = q(R, h, "own", "LRO", "read_order_edit", "recovered_share_vs_baseline")
        if g is None: out.append((f"L1 {h}", "n/a", "")); continue
        out.append((f"L1 {h}", "HELD" if pos(g) and pos(r) else "NOT HELD", f"RO transplant gain {fmt(g)}; residual {fmt(r)}; share {fmt(s)}"))
    # R1 Marker
    o, t = ranking(R, "marker", "oracle"), ranking(R, "marker", "transplant")
    if o:
        st = ["Tab", "F", "LRO"]; ok = o == t; parts = []
        for a, b in (("Tab", "F"), ("Tab", "LRO"), ("F", "LRO")):
            do, dx = pair(R, "marker", a, b, "oracle"), pair(R, "marker", a, b, "transplant")
            if excl0(do):
                ss = sgn(do["p"]) == sgn(dx["p"]); ok = ok and ss
                parts.append(f"{a}-{b}: oracle {fmt(do)} transplant {fmt(dx)} same sign {'yes' if ss else 'NO'}")
            else: parts.append(f"{a}-{b}: oracle CI incl. 0 ({fmt(do)}), not tested; transplant {fmt(dx)}")
        tau = q(R, "marker", "ranking", "", "overall", "kendall_tau_point"); ag = q(R, "marker", "ranking", "", "overall", "exact_ranking_agreement_rate_over_resamples")
        out.append(("R1 marker", "HELD" if ok else "NOT HELD", f"oracle {o} vs transplant {t}; " + "; ".join(parts) + f"; tau {tau['raw'] if tau else 'n/a'}; agreement {ag['raw'] if ag else 'n/a'}"))
    # R2 Docling
    o, t = ranking(R, "docling", "oracle"), ranking(R, "docling", "transplant")
    if o:
        fa = []; okF = True
        for b in ("Tab", "LRO"):
            do, dx = pair(R, "docling", "F", b, "oracle"), pair(R, "docling", "F", b, "transplant")
            c = excl0(do) and excl0(dx) and sgn(do["p"]) == sgn(dx["p"]) == 1; okF = okF and c
            fa.append(f"F-{b}: oracle {fmt(do)} transplant {fmt(dx)}")
        do, dx = pair(R, "docling", "Tab", "LRO", "oracle"), pair(R, "docling", "Tab", "LRO", "transplant")
        if not (excl0(do) and excl0(dx)): tl = "UNDETERMINED"
        elif sgn(do["p"]) == sgn(dx["p"]): tl = "DETERMINED, same sign"
        else: tl = "CONTRADICTION (sign flip, both CIs exclude 0)"
        out.append(("R2 docling (F first)", "HELD" if okF else "NOT HELD", f"oracle {o} vs transplant {t}; " + "; ".join(fa)))
        out.append(("R2 docling (Tab vs LRO)", tl, f"Tab-LRO: oracle {fmt(do)} transplant {fmt(dx)}"))
    # T1
    for h in ("marker", "docling"):
        r = q(R, h, "own", "Tab", "table_teds", "residual_oracle_minus_transplant_vs_baseline")
        if r: out.append((f"T1 {h}", "HELD" if pos(r) else "NOT HELD", f"residual TEDS {fmt(r)}; transplant gain {fmt(q(R, h, 'own', 'Tab', 'table_teds', 'transplant_gain_vs_baseline'))}; oracle gain {fmt(q(R, h, 'own', 'Tab', 'table_teds', 'oracle_gain_vs_baseline'))}"))
    v = q(R, "docling", "own", "Tab", "table_teds", "transplant_gain_vs_serializer")
    if v: out.append(("T2 docling", "HELD" if not excl0(v) else f"NOT HELD (sign {'+' if v['p'] > 0 else '-'})", f"transplant vs serializer TEDS {fmt(v)}"))
    v = q(R, "marker", "own", "Tab", "table_teds", "transplant_gain_vs_serializer")
    if v: out.append(("T3 marker", "HELD" if pos(v) else "NOT HELD", f"transplant vs serializer TEDS {fmt(v)}"))
    # F1, F2, F3
    r = q(R, "doclingF", "own", "F", "formula_cdm", "residual_oracle_minus_transplant_vs_baseline")
    if r: out.append(("F1 docling formula-on", "HELD" if pos(r) else "NOT HELD", f"residual CDM {fmt(r)}; transplant gain {fmt(q(R, 'doclingF', 'own', 'F', 'formula_cdm', 'transplant_gain_vs_baseline'))}; share {fmt(q(R, 'doclingF', 'own', 'F', 'formula_cdm', 'recovered_share_vs_baseline'))}"))
    r = q(R, "marker", "own", "F", "formula_cdm", "residual_oracle_minus_transplant_vs_baseline"); g = q(R, "marker", "own", "F", "formula_cdm", "transplant_gain_vs_baseline")
    if r: out.append(("F2 marker", "HELD" if pos(r) else "NOT HELD", f"residual CDM {fmt(r)}; transplant gain {fmt(g)} (sign {'-' if g['p'] < 0 else '+'}{', CI excl. 0' if excl0(g) else ', CI incl. 0'})"))
    s = q(R, "docling", "own", "F", "formula_cdm", "recovered_share_vs_baseline")
    if s: out.append(("F3 docling formula-off", "DESCRIPTIVE", f"share {fmt(s)}; transplant gain {fmt(q(R, 'docling', 'own', 'F', 'formula_cdm', 'transplant_gain_vs_baseline'))}"))
    return out

ap = argparse.ArgumentParser(); ap.add_argument("--split", default="test"); ap.add_argument("--out"); a = ap.parse_args()
D = dict((c, (v, e)) for c, v, e in claims(load("dev")))
S = claims(load(a.split)) if a.split != "dev" else [(c, v, e) for c, (v, e) in D.items()]
lines = [f"| claim | {a.split} verdict | {a.split} numbers | dev verdict | dev numbers |", "|---|---|---|---|---|"]
for c, v, e in S: dv, de = D.get(c, ("n/a", "")); lines.append(f"| {c} | {v} | {e} | {dv} | {de} |")
txt = "\n".join(lines); print(txt)
if a.out: Path(a.out).write_text(txt + "\n", encoding="utf-8")
