# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""DEV-ONLY diagnosis of the Marker X-F (MinerU display formulas into Marker) CDM drop. Existing outputs only.
Inputs: Marker dev baseline (preds/phase2/marker/dev/cached_v3/baseline) and X-F (preds/phase2/transplant/marker/dev/S-F) md + _stats.json;
MinerU dev source (data/transplant/mineru_P_dev.json); official evaluator outputs dev_marker_baseline / dev_marker_X-F (display_formula_result.json).
A. Block accounting (Marker display-math spans '$$..$$' in the md, multiset per page):
   baseline spans = kept + replaced (by MinerU, recorded F_replaced_pred_md) + LOST; X-F spans = kept + injected MinerU + ADDED.
   LOST and ADDED must be 0 (injection only rewrites matched Marker Equation blocks).
B. Rule (b): md with every display-math span removed must be identical baseline vs X-F on every page (no collateral change).
C. Evaluator view, per GT display-formula sample (key = page, gt_idx): class of its X-F match
   replaced = matched pred contains injected MinerU latex  -> CDM better / worse / same vs the same GT sample in baseline
   kept     = matched pred identical to its baseline pred (Marker formula kept)
   rematched= pred changed but contains no injected latex;  unmatched = no pred / empty pred
D. Replaced pairs: CDM delta by match geometry (min cover < 0.9 = partial) and by source latex length vs replaced Marker latex length.
SPLIT env (default dev). SPLIT=test (after the test scoring): same breakdown, AGGREGATES ONLY (no page names or
content are printed by any section); descriptive, not an input to any decision."""
import collections, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mineru_harness import gt_latex   # noqa: E402

import os
SPLIT = os.environ.get("SPLIT", "dev"); assert SPLIT in ("dev", "test")
pages = [l.strip() for l in open(ROOT / f"splits/{SPLIT}.txt") if l.strip()]
B = ROOT / ("preds/phase2/marker/dev/cached_v3/baseline" if SPLIT == "dev" else "preds/phase2/marker_test/cached_v3/baseline")   # optional: same breakdown for the GT oracle S-F (XF_DIR / XF_LABEL / XF_SOURCE), default = transplant X-F
X = ROOT / os.environ.get("XF_DIR", f"preds/phase2/transplant/marker/{SPLIT}/S-F")
SRC = {p["page_info"]["image_path"].split("/")[-1]: p["layout_dets"] for p in json.load(open(ROOT / os.environ.get("XF_SOURCE", f"data/transplant/mineru_P_{SPLIT}.json"), encoding="utf-8"))}
stX = json.load(open(X / "_stats.json"))["pages"]
DM = re.compile(r"\$\$(.*?)\$\$", re.S)
def md(d, n): f = d / (Path(n).stem + ".md"); return f.read_text(encoding="utf-8") if f.exists() else None
def norm(s): return re.sub(r"\s+", "", s or "")

A = collections.Counter(); bviol = []
for n in pages:
    mb, mx = md(B, n), md(X, n)
    if mb is None or mx is None: A["page_missing"] += 1; continue
    ids = stX.get(n, {}).get("inj_ids", {}); inj = [norm(gt_latex(SRC[n][i])) for i in ids.get("F", [])]
    rep = [norm(m) for r in ids.get("F_replaced_pred_md", []) for m in DM.findall(r)]
    sb = collections.Counter(norm(s) for s in DM.findall(mb)); sx = collections.Counter(norm(s) for s in DM.findall(mx))
    A["baseline_spans"] += sum(sb.values()); A["xf_spans"] += sum(sx.values()); A["injected"] += len(inj); A["replaced_marker_spans"] += len(rep)
    kept = sb - collections.Counter(rep); lost = kept - sx
    added = sx - (kept & sx) - collections.Counter(inj)
    A["kept"] += sum((kept & sx).values()); A["LOST"] += sum(lost.values()); A["ADDED"] += sum(added.values())
    A["replaced_not_in_baseline"] += sum((collections.Counter(rep) - sb).values())
    if DM.sub("", mb) != DM.sub("", mx): bviol.append(n)
print(f"A. block accounting (Marker display-math spans, {SPLIT} {len(pages)}):", dict(A))
print(f"B. rule (b) md outside display math identical: {len(pages) - len(bviol) - A['page_missing']}/{len(pages)}; violations {len(bviol)}")

def res(lbl):
    # KEY = (page, normalised GT latex, occurrence). NOT gt_idx: the evaluator renumbers gt_idx between runs (dev: 92 of 439 samples with the
    # same GT carry a different gt_idx in baseline vs X-F); the GT string aligns 439/439. (First version keyed by gt_idx = diagnosis bug.)
    f = next((ROOT / f"results/runs/{lbl}/result").glob("*display_formula_result.json")); o, occ = {}, collections.Counter()
    for r in json.load(open(f)):
        k0 = (r["img_id"], norm(r["gt"])); o[k0 + (occ[k0],)] = r; occ[k0] += 1
    return o
rb, rx = res(f"{SPLIT}_marker_baseline"), res(os.environ.get("XF_LABEL", f"{SPLIT}_marker_X-F"))
injp = {n: [norm(gt_latex(SRC[n][i])) for i in stX.get(n, {}).get("inj_ids", {}).get("F", [])] for n in pages}
MULTI = []; LOSS, LOSSN, LOSSP = collections.defaultdict(float), collections.Counter(), collections.defaultdict(float)
C = collections.Counter(); D = collections.defaultdict(float); keys_only = (set(rb) ^ set(rx))
def cdm(r): return float(r["metric"].get("CDM", 0) or 0) if r else 0.0
geo = []
for k in sorted(set(rb) | set(rx)):
    b, x = rb.get(k), rx.get(k); n = k[0]
    pb, px = norm(b["pred"]) if b else "", norm(x["pred"]) if x else ""
    if x is None or not px: cl = "unmatched_in_XF"
    elif any(l and l in px for l in injp.get(n, [])): cl = "replaced"
    elif px == pb: cl = "kept_identical"
    else: cl = "rematched_other"
    dlt = cdm(x) - cdm(b)
    if cl == "replaced": cl += "_better" if dlt > 1e-9 else "_worse" if dlt < -1e-9 else "_same"
    if cl == "rematched_other":   # did this GT lose its Marker formula because the Marker block it came from was replaced by ONE MinerU formula?
        rep = [norm(m) for r in stX.get(n, {}).get("inj_ids", {}).get("F_replaced_pred_md", []) for m in DM.findall(r)]
        cl += "_baselinePred_in_replaced_block" if pb and any(r and (pb in r or r in pb) for r in rep) else "_baselinePred_elsewhere"
    if cl.endswith("in_replaced_block"):   # spans of the replaced Marker block it came from
        nsp = max((len(DM.findall(r)) for r in stX.get(n, {}).get("inj_ids", {}).get("F_replaced_pred_md", []) if pb and any(pb in norm(m) or norm(m) in pb for m in DM.findall(r))), default=0)
        if nsp >= 2: MULTI.append(k)
        LOSS["block_spans>=2" if nsp >= 2 else "block_spans=1"] += dlt; LOSSN["block_spans>=2" if nsp >= 2 else "block_spans=1"] += 1; LOSSP[n] += dlt
    C[cl] += 1; D[cl] += dlt
print(f"C. evaluator GT display-formula samples: baseline {len(rb)}, X-F {len(rx)}, keys in only one run {len(keys_only)}")
tot = sum(D.values())
for cl in sorted(C): print(f"   {cl:24s} n={C[cl]:4d}  sum dCDM={D[cl]:+8.3f}  (mean {D[cl]/C[cl]:+.3f})  share of total {D[cl]/tot*100 if tot else 0:6.1f}%")
print(f"   TOTAL sum dCDM = {tot:+.3f} over {len(set(rb)|set(rx))} samples -> mean x100 = {tot/len(set(rb)|set(rx))*100:+.2f} CDM pts")

print("   loss inside replaced blocks by span count of the block:", {k: (LOSSN[k], round(v, 3)) for k, v in LOSS.items()},
      f"| pages {len(LOSSP)}; top-3 pages share of that loss {sum(sorted(LOSSP.values())[:3]) / sum(LOSSP.values()) * 100:.1f}%")
rm = res(f"{SPLIT}_mineru_baseline")   # MinerU STANDALONE on the same GT formulas (same GT strings; evaluator samples keyed identically)
print(f"   those {len(MULTI)} GT formulas (multi-span Marker blocks): mean CDM Marker baseline {sum(cdm(rb[k]) for k in MULTI)/len(MULTI)*100:.1f}, "
      f"Marker X-F {sum(cdm(rx[k]) for k in MULTI)/len(MULTI)*100:.1f}, MinerU standalone {sum(cdm(rm.get(k)) for k in MULTI)/len(MULTI)*100:.1f} (missing in MinerU run: {sum(1 for k in MULTI if k not in rm)})")
# D. replaced pairs (harness side): geometry + length; CDM delta of the GT sample whose X-F pred contains that injected latex
pairsD = collections.defaultdict(lambda: [0, 0.0])
for n in pages:
    ids = stX.get(n, {}).get("inj_ids", {}); F = ids.get("F", []); repmd = ids.get("F_replaced_pred_md", [])
    g = [x for x in stX.get(n, {}).get("match_geom", []) if x["cat"] == "equation_isolated"]
    pr = g[0]["pairs"] if g else []
    for j, i in enumerate(F):
        lat = norm(gt_latex(SRC[n][i])); rm = norm("".join(DM.findall(repmd[j]))) if j < len(repmd) else ""
        part = "partial" if j < len(pr) and min(pr[j][1], pr[j][2]) < 0.9 else "full"
        ln = "MinerU_shorter<0.7x" if rm and len(lat) < 0.7 * len(rm) else "MinerU_longer>1.43x" if rm and len(lat) > 1.43 * len(rm) else "similar_length"
        hit = [k for k in rx if k[0] == n and lat and lat in norm(rx[k]["pred"])]
        d = sum(cdm(rx[k]) - cdm(rb.get(k)) for k in hit)
        for key in (f"geom={part}", f"len={ln}", f"geom={part}|len={ln}", "no_GT_sample_uses_it" if not hit else "used_by_GT_sample"):
            pairsD[key][0] += 1; pairsD[key][1] += d
print("D. replaced pairs (n, sum dCDM of the GT samples matched to them):")
for k in sorted(pairsD): print(f"   {k:44s} n={pairsD[k][0]:4d} sum dCDM={pairsD[k][1]:+8.3f}")

# E. rule (b) attribution: remove the replaced Marker Equation blocks' WHOLE rendered markdown (F_replaced_pred_md, = F-stage output incl. any
#    text the Equation html carries) from the baseline md and the injected spans from the X-F md; the rest must be identical.
def strip_blocks(s, blocks):
    for b in blocks:
        b = b.strip()
        if b and b in s: s = s.replace(b, "", 1)
        else: return None
    return s
E = collections.Counter()
for n in pages:
    mb, mx = md(B, n), md(X, n)
    if mb is None or mx is None: continue
    ids = stX.get(n, {}).get("inj_ids", {}); repmd = ids.get("F_replaced_pred_md", [])
    if DM.sub("", mb) == DM.sub("", mx): E["identical_outside_display_math"] += 1; continue
    rb_ = strip_blocks(mb, repmd)
    if rb_ is None: E["replaced_md_not_found_verbatim"] += 1; continue
    a, c = re.sub(r"\s+", "", DM.sub("", rb_)), re.sub(r"\s+", "", DM.sub("", mx))
    E["identical_after_removing_replaced_equation_blocks" if a == c else "UNEXPLAINED_COLLATERAL"] += 1
    if a == c: E["text_chars_in_replaced_equation_blocks"] += sum(len(re.sub(r"\s+", "", DM.sub("", r))) for r in repmd)
print("E. rule (b) attribution per page:", dict(E))

spans_per_rep = collections.Counter(len(DM.findall(r)) for n in pages for r in stX.get(n, {}).get("inj_ids", {}).get("F_replaced_pred_md", []))
print("H. display-math spans per replaced Marker Equation block:", dict(sorted(spans_per_rep.items())))
