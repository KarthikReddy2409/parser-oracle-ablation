# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""LAYOUT INVARIANT check, ALL TOOLS. Gate like the injection check: LAYOUT_MISMATCH_TOTAL must be 0 before scoring.
In every arm whose layout is NOT oracled (predicted-layout arms), the FINAL POST-CLEANUP layout of each page must equal the baseline's:
same multiset of (section, type/label, parent, bbox) -> boxes, labels and survival identical. Clusters that exist only through a DOCUMENTED
exemption rule (sidecar field exempt_rule, e.g. Docling D1 = empty T-target cluster kept for GT text) are removed from the arm side first and
listed/counted per rule. Reading-order differences of the non-exempt entries are reported (order_diff_pages) but do not gate.
Input = per-page sidecars <dir>/_layout/<stem>.json written by the harnesses (metadata only):
  Docling: {"clusters": [{type, bbox, parent, exempt_rule}]} (post-processed clusters incl. children); also "items" = the
           FINAL DoclingDocument item tree AFTER injection (type = label|content_layer, prov bboxes, parent label; gated)
  MinerU : {"preproc": [...], "discarded": [...], "exempt": [], "para": [...], "para_merged": [...]} (MagicModel preproc_blocks incl. nested
           sub-blocks + discarded_blocks; also "para" = para_blocks after formula-number handling + para_split (gated) and
           "para_merged" = indices of blocks emptied by cross-block paragraph merges (reported as para_merge_diff_pages; GATED with
           --gate-para-merge, used from 2026-12-08 when the MinerU harness also freezes these merges: PARA_MERGE_MISMATCH))
  Marker : to be written by the Marker harness in the same format (built in from the start).
Pages non-ok in either run are skipped and counted (page status from _stats.json: Docling 'status', MinerU 'md'). A page ok in both but
without a sidecar counts as LAYOUT_SIDECAR_MISSING (gating).
MISMATCH TOTAL = entries missing in arm + entries extra in arm + sidecars missing. TEST split: --show 0 (aggregates only, no page names).
SECTION EXEMPTION: --exempt-section items --exempt-reason R removes the whole section from the gate for
that arm; its differences are still counted and printed (EXEMPT_<section>_diff_entries / _pages). Used ONLY for Docling S-RO: caption/footnote
attachment, text merges and list grouping are computed inside Docling's reading-order stage from the order S-RO replaces (coupling).
Usage: check_layout_invariant.py <split> <arm> <arm_dir> --base <baseline_dir> [--show N] [--exempt-section SEC --exempt-reason R]"""
import argparse, collections, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def page_ok(st, n):
    v = st["pages"].get(n)
    if v is None: return False
    return v.get("status") == "ok" if "status" in v else v.get("md") == "ok"
def entries(d, skip=()):
    out = []
    for sec in ("clusters", "items", "preproc", "discarded", "para"):
        if sec in skip: continue
        for e in d.get(sec, []): out.append((sec, e["type"], e.get("parent"), tuple(e["bbox"]), e.get("exempt_rule")))
    return out

ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("arm"); ap.add_argument("arm_dir"); ap.add_argument("--base", required=True)
ap.add_argument("--show", type=int, default=3); ap.add_argument("--gate-para-merge", action="store_true"); ap.add_argument("--exempt-section", action="append", default=[]); ap.add_argument("--exempt-reason", default="")
a = ap.parse_args(); assert not a.exempt_section or a.exempt_reason, "--exempt-reason required"; SK = tuple(a.exempt_section)
names = [l.strip() for l in open(ROOT / f"splits/{a.split}.txt") if l.strip()]
A, B = Path(a.arm_dir), Path(a.base)
sa, sb = json.load(open(A / "_stats.json", encoding="utf-8")), json.load(open(B / "_stats.json", encoding="utf-8"))
cnt = collections.Counter(); miss_t = collections.Counter(); extra_t = collections.Counter(); ex_rule = collections.Counter(); bad = collections.defaultdict(list)
for n in names:
    if not (page_ok(sa, n) and page_ok(sb, n)): cnt["pages_skipped_nonok"] += 1; continue
    fa, fb = A / "_layout" / (Path(n).stem + ".json"), B / "_layout" / (Path(n).stem + ".json")
    if not (fa.exists() and fb.exists()): cnt["LAYOUT_SIDECAR_MISSING"] += 1; bad["LAYOUT_SIDECAR_MISSING"].append(n); continue
    ja, jb = json.load(open(fa)), json.load(open(fb))
    if ("para" in ja) != ("para" in jb) or ("items" in ja) != ("items" in jb): cnt["LAYOUT_SECTION_MISMATCH"] += 1; bad["LAYOUT_SECTION_MISMATCH"].append(n); continue
    if ja.get("para_merged") != jb.get("para_merged"):
        cnt["para_merge_diff_pages"] += 1
        if a.gate_para_merge: cnt["PARA_MERGE_MISMATCH"] += 1; bad["PARA_MERGE_MISMATCH"].append(n)
    for sec in SK:
        xa = collections.Counter(json.dumps(e, sort_keys=True) for e in ja.get(sec, [])); xb = collections.Counter(json.dumps(e, sort_keys=True) for e in jb.get(sec, []))
        dd = sum(((xa - xb) + (xb - xa)).values())
        if dd: cnt[f"EXEMPT_{sec}_diff_entries"] += dd; cnt[f"EXEMPT_{sec}_diff_pages"] += 1
    ea, eb = entries(ja, SK), entries(jb, SK)
    for e in ea:
        if e[4]: ex_rule[e[4]] += 1
    ka = [e[:4] for e in ea if not e[4]]; kb = [e[:4] for e in eb]
    ca, cb = collections.Counter(ka), collections.Counter(kb); m, x = cb - ca, ca - cb
    cnt["pages_checked"] += 1; cnt["entries_baseline"] += len(kb)
    if m or x:
        cnt["pages_mismatch"] += 1; cnt["LAYOUT_MISSING_IN_ARM"] += sum(m.values()); cnt["LAYOUT_EXTRA_IN_ARM"] += sum(x.values()); bad["mismatch"].append(n)
        for k, v in m.items(): miss_t[f"{k[0]}:{k[1]}"] += v
        for k, v in x.items(): extra_t[f"{k[0]}:{k[1]}"] += v
    elif ka != kb: cnt["order_diff_pages"] += 1
    if any(e[4] for e in ea): cnt["pages_with_exempt"] += 1
tot = cnt["LAYOUT_MISSING_IN_ARM"] + cnt["LAYOUT_EXTRA_IN_ARM"] + cnt["LAYOUT_SIDECAR_MISSING"] + cnt["LAYOUT_SECTION_MISMATCH"] + cnt["PARA_MERGE_MISMATCH"]
print(f"[{a.arm}] {a.arm_dir}  pages={len(names)}  LAYOUT_MISMATCH_TOTAL={tot}  " + "  ".join(f"{k}={v}" for k, v in sorted(cnt.items()))
      + f"  exempt_by_rule={dict(ex_rule)}" + (f"  EXEMPT_SECTIONS={list(SK)} reason={a.exempt_reason!r}" if SK else ""))
if miss_t: print(f"   missing in arm by type: {dict(miss_t)}")
if extra_t: print(f"   extra in arm by type: {dict(extra_t)}")
for k, v in bad.items(): print(f"   {k}: {len(v)} pages; e.g. {v[:a.show]}")
