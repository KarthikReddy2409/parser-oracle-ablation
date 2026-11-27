# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""DEV ONLY diagnostic for the S-T anomaly (no model runs). Uses the harness Oracle on cached Pass P output (cache/mineru_dev/P).
(c) counts GT equation_isolated items whose predicted span content is deleted by the T oracle: predicted inline_formula spans whose centre lies
inside a T-assigned predicted block AND inside a GT equation_isolated box. Also lists per-page CDM deltas (S-T - baseline) by page class."""
import json, sys, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import mineru_harness as H
gt = H.GT(); orc = H.Oracle(gt, "P", ("T",)); H.TEXT_GT.add("title")
st = json.load(open("preds/phase2/mineru_dev/fresh/baseline/_stats.json"))
names = [l.strip() for l in open("splits/dev.txt") if l.strip()]
tot_eq = hit_eq = 0; pages_c = set(); spans_del_eqbox = spans_del = 0
for n in names:
    gt.size[n] = tuple(st["pages"][n]["render_size"])
    res = json.load(open(f"cache/mineru_dev/P/{Path(n).stem}.json"))
    pairs, _ = orc.t_assign(n, res); blocks = [b for _, b in pairs]
    eqs = [g for g in gt.items(n) if g["category_type"] == "equation_isolated"]; tot_eq += len(eqs)
    removed = [r for r in res if r.get("label") in ("ocr_text", "inline_formula") and any(H.center_in(r["bbox"], b["bbox"]) for b in blocks)]
    spans_del += len(removed)
    for g in eqs:
        k = [r for r in removed if r.get("label") == "inline_formula" and H.center_in(r["bbox"], g["_box"])]
        if k: hit_eq += 1; pages_c.add(n); spans_del_eqbox += len(k)
print(f"(c) GT display equations whose predicted inline-formula content is deleted by S-T: {hit_eq}/{tot_eq} on {len(pages_c)} pages ({spans_del_eqbox} spans; {spans_del} spans removed in total)")
dollar = {p["page_info"]["image_path"].split("/")[-1] for p in gt.pages.values() if p["page_info"]["image_path"].split("/")[-1] in set(names)
          and any("$" in (x.get("text") or "") for x in p["layout_dets"] if x["category_type"] in H.TEXT_GT)}
R = "results/runs/dev_mineru_%s/result/%s_quick_match_display_formula_result.json"
def per(a):
    d = collections.defaultdict(float)
    for r in json.load(open(R % (a, a))): d[r["image_name"]] += r["metric"].get("CDM", 0)
    return d
B, T = per("baseline"), per("S-T")
cls = collections.defaultdict(lambda: [0, 0.0])
for p in set(B) | set(T):
    k = ("c" if p in pages_c else "-") + ("$" if p in dollar else "-"); cls[k][0] += 1; cls[k][1] += T.get(p, 0) - B.get(p, 0)
print("summed per-sample CDM delta (S-T - baseline) by page class [c = (c) affected, $ = GT text has $]:", {k: (v[0], round(v[1], 3)) for k, v in sorted(cls.items())})
