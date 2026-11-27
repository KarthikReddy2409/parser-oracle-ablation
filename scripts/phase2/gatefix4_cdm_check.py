# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Dedent-allowance follow-up: for the unreplaced predicted formula(s) whose only change is the page-level dedent shift (the allowance
in check_injection_marker.py), is the evaluator's CDM in test_marker_X-F identical to test_marker_baseline? AGGREGATE OUTPUT ONLY: prints
'identical' / the CDM difference / 'not matched to any GT formula' per unit; no content, no page name.
Unit located with the checker's own dedent_align (same rule); evaluator samples located by img_id + whitespace-free pred containing the unit."""
import collections, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "scripts/phase2"))
src = open(ROOT / "scripts/phase2/check_injection_marker.py").read(); ns = {"__file__": str(ROOT / "scripts/phase2/check_injection_marker.py")}
exec(src.split("ap = argparse.ArgumentParser()")[0], ns)
units, nz, gt_latex, dedent_align = ns["units"], ns["nz"], ns["gt_latex"], ns["dedent_align"]
import oracle_common
gt = {p["page_info"]["image_path"].split("/")[-1]: p["layout_dets"] for p in json.load(open(oracle_common.source_json(ROOT), encoding="utf-8"))}
A, B = ROOT / "preds/phase2/transplant/marker/test/S-F", ROOT / "preds/phase2/transplant/marker/test/baseline"
st = json.load(open(A / "_stats.json"))["pages"]; names = [l.strip() for l in open(ROOT / "splits/test.txt") if l.strip()]
ws = lambda t: re.sub(r"\s+", "", t or "")
def res(lbl):
    f = next((ROOT / f"results/runs/{lbl}/result").glob("*display_formula_result.json")); return json.load(open(f))
RB, RX = res("test_marker_baseline"), res("test_marker_X-F")
found = 0
for n in names:
    ps = st.get(n)
    if not ps or ps.get("status") != "ok": continue
    md, rt = (A / (Path(n).stem + ".md")).read_text(encoding="utf-8"), (B / (Path(n).stem + ".md")).read_text(encoding="utf-8")
    ids = ps.get("inj_ids", {}); L = gt[n]
    inj_f = ["$$\n" + gt_latex(L[i]) + "\n$$" for i in ids.get("F", [])] + ["$$" + gt_latex(L[i]) + "$$" for i in ids.get("F", [])]
    U, V = units(rt), units(md); fset = {nz(x) for x in inj_f}; R = [nz(x) for x in ids.get("F_replaced_pred_md", [])]
    VT = dedent_align(U, V, fset, R)
    for j, v in enumerate(V):
        if VT[j] == v[1]: continue
        found += 1; key = ws(v[1].strip("$"))   # whitespace-free content (identical in both arms by construction)
        stem = Path(n).stem
        def hits(rs):
            out = []
            for r in rs:
                if Path(str(r["img_id"])).stem != stem and str(r["img_id"]) != n: continue
                p = ws(r.get("pred"))
                if p and key and (p.strip("$") == key or key in p): out.append(r)   # exact, or the matched pred contains the whole unit
            return out
        hb, hx = hits(RB), hits(RX)
        cb = sorted(float(r["metric"].get("CDM", 0) or 0) for r in hb); cx = sorted(float(r["metric"].get("CDM", 0) or 0) for r in hx)
        if not hb and not hx: print(f"unit {found}: not matched to any GT formula in either arm (no CDM sample)")
        elif cb == cx: print(f"unit {found}: identical ({len(cb)} GT sample(s) in each arm)")
        else: print(f"unit {found}: DIFFERENT: baseline samples {len(cb)}, X-F samples {len(cx)}; summed CDM difference X-F - baseline = {sum(cx) - sum(cb):+.4f}")
print("units", found)
