# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""AGGREGATE-ONLY count (no page names, no content): why GT display equations (equation_isolated) are not matched by the MinerU F oracles on
predicted layout (Pass P). Re-runs the harness matcher (greedy one-to-one IoU >= 0.5, mineru_harness.greedy_iou) on the Pass P cache, once
with display_formula boxes only (S-F) and once with display_formula + inline_formula boxes (S-F-anylabel), and checks the totals against the
F_dropped counters in the arms' _stats.json. For every unmatched GT equation it reports whether ANY box of the allowed labels overlaps it at
IoU >= 0.5 (then it was lost only to one-to-one matching, i.e. another GT equation took that box) and the max IoU bucket otherwise.
Usage: [ORACLE_IOU_THR=t] count_eq_drops_mineru.py <split file> <Pass P cache dir> <S-F _stats.json> <S-F-anylabel _stats.json | ->
('-': no S-F-anylabel arm exists at that threshold; its per-page drop counts are then not cross-checked.)"""
import json, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mineru_harness import box, iou, greedy_iou, ROOT, IOU_THR   # noqa: E402   (IOU_THR = ORACLE_IOU_THR env, default 0.5)

split, cache, st_f, st_any = sys.argv[1:5]
pages = [l.strip() for l in open(ROOT / split) if l.strip()]
gt = {p["page_info"]["image_path"].split("/")[-1]: p for p in json.load(open(ROOT / "data/OmniDocBench/OmniDocBench.json", encoding="utf-8"))}
stats = {k: json.load(open(ROOT / s))["pages"] for k, s in (("S-F", st_f), ("S-F-anylabel", st_any)) if s != "-"}
LABELS = {"S-F": {"display_formula"}, "S-F-anylabel": {"display_formula", "inline_formula"}}
N, out = 0, {k: Counter() for k in LABELS}
for n in pages:
    g = gt[n]; W, H = stats["S-F"][n]["render_size"]; sx, sy = W / g["page_info"]["width"], H / g["page_info"]["height"]
    eqs = [dict(e, _box=box(e["poly"], sx, sy)) for e in g["layout_dets"] if e["category_type"] == "equation_isolated"]
    if not eqs: continue
    N += len(eqs)
    res = json.load(open(ROOT / cache / (Path(n).stem + ".json"), encoding="utf-8"))
    for arm, labs in LABELS.items():
        preds = [r for r in res if r.get("label") in labs and "bbox" in r]
        m = greedy_iou(eqs, preds); matched = {id(v) for v in m.values()}
        c = out[arm]; c["matched"] += len(m)
        if arm in stats: assert len(eqs) - len(m) == stats[arm][n]["oracle"]["F_dropped"], (arm, "counter mismatch")
        for e in eqs:
            if id(e) in matched: continue
            best = max((iou(e["_box"], r["bbox"]) for r in preds), default=0.0)
            c["dropped"] += 1
            if best >= IOU_THR: c[f"dropped: box at IoU>={IOU_THR} exists, taken by another GT eq (one-to-one)"] += 1
            elif best >= IOU_THR / 2: c[f"dropped: best IoU in [{IOU_THR / 2},{IOU_THR})"] += 1
            elif best > 0: c[f"dropped: best IoU in (0,{IOU_THR / 2})"] += 1
            else: c["dropped: no overlapping box of these labels"] += 1
print(f"split={split} pages={len(pages)} gt_display_eq={N} IoU threshold={IOU_THR}")
for arm, c in out.items():
    print(f"{arm} (labels {sorted(LABELS[arm])}): matched {c['matched']}, dropped {c['dropped']} ({100 * c['dropped'] / N:.1f}%)  [_stats.json F_dropped per page: {'equal' if arm in stats else 'not checked (no arm)'}]")
    for k in sorted(k for k in c if k.startswith("dropped:")): print(f"  {k}: {c[k]}")
