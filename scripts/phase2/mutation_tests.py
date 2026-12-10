# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""MUTATION TESTS of the injection and layout-invariant checkers. DEV COPIES ONLY; no model runs; outputs of record untouched.
For each tool and fault, up to --n dev pages are mutated, ONE page per check run (one-page split file splits/_tmp_mut.txt), in a scratch copy of
the arm dir; detected iff the checker's gate total (MALFORMED_TOTAL / LAYOUT_MISMATCH_TOTAL) is > 0 on the mutated page while the same page
unmutated gives 0 (control). Faults:
 md (injection checker; arm S-F vs its reference unless noted):
  neighbour_word   : last word (>=3 letters) of the predicted text block right before an injected GT formula -> 'XXmutXX'
  doubled_$$       : injected GT formula rendering wrapped in an extra '$$' pair
  deleted_paragraph: predicted text paragraph (>=20 chars) right after an injected GT formula deleted
  injected_formula : injected GT latex altered (' X' appended inside the delimiters)
  injected_text    : (arm S-T) one word of an injected GT text altered
 sidecar (layout-invariant checker; arm S-F vs baseline):
  dropped_child    : one entry with a non-null parent removed
  dropped_block    : one top-level entry removed
  changed_label    : type of one entry changed
  shifted_box      : bbox of one entry shifted by +5 px in x
  para_merge_flip  : (MinerU only, from 2026-12-08) one cross-block paragraph merge flipped in the sidecar's para_merged (a recorded merge
                     removed, or a sentinel merge added on pages without merges); the checker runs with --gate-para-merge for MinerU
Usage: mutation_tests.py --tool mineru|docling|marker [--n 5] --out <scratch dir>"""
import argparse, json, random, re, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("--tool", required=True); ap.add_argument("--n", type=int, default=5); ap.add_argument("--out", required=True)
ap.add_argument("--seed", type=int, default=20261116)
# transplants: --dirs = folder of transplant arms (named by harness arm); run with ORACLE_SOURCE_JSON set so the checkers and the
# fault locator read the transplant source. --skip-arms: arms not present (e.g. S-T: transplants have no text arm) -> those faults NOT TESTED.
ap.add_argument("--dirs"); ap.add_argument("--skip-arms", nargs="*", default=[]); a = ap.parse_args()
E, PM, PD, PK = "envs/eval/bin/python", "envs/mineru/bin/python", "envs/eval/bin/python", "envs/eval/bin/python"
CFG = {
  "mineru": dict(dirs="preds/phase2/mineru_dev/cached_fz", ref={"S-F": "baseline", "S-T": "baseline", "S-Tab": "baseline"},
                 inj=lambda arm, d, ref, sp: [PM, "scripts/phase2/check_injection.py", sp, arm, d, "--cache-p", "cache/mineru_dev/P", "--cache-g", "cache/mineru_dev/G", "--ref", ref, "--show", "0"],
                 main="preproc"),
  "docling": dict(dirs="preds/phase2/docling/dev/cached7", ref={"S-F": "baseline", "S-T": "baseline", "S-Tab": "baseline"},
                  inj=lambda arm, d, ref, sp: [E, "scripts/phase2/check_injection_docling.py", sp, arm, d, "--ref", ref, "--show", "0"], main="clusters"),
  "marker": dict(dirs="preds/phase2/marker/dev/cached_v3", ref={"S-F": "baseline", "S-T": "baseline", "S-Tab": "baseline"},
                 inj=lambda arm, d, ref, sp: [E, "scripts/phase2/check_injection_marker.py", sp, arm, d, "--ref", ref, "--show", "0"], main="clusters"),
}[a.tool]
INV = lambda arm, d, base, sp: [E, "scripts/phase2/check_layout_invariant.py", sp, arm, d, "--base", base, "--show", "0"] + (["--gate-para-merge"] if a.tool == "mineru" else [])
D = ROOT / (a.dirs or CFG["dirs"]); OUT = Path(a.out) / a.tool; OUT.mkdir(parents=True, exist_ok=True); SP = "_tmp_mut"
gt = {p["page_info"]["image_path"].split("/")[-1]: p["layout_dets"] for p in json.load(open(__import__("oracle_common").source_json(ROOT), encoding="utf-8"))}
dev = [l.strip() for l in open(ROOT / "splits/dev.txt") if l.strip()]
def gtl(d):
    s = (d.get("latex") or "").strip()
    return s[2:-2].strip() if s.startswith("$$") and s.endswith("$$") and len(s) >= 4 else s
def inj_formulas(n, md):   # GT display formulas present (rendered) in the md of an F arm = injected (predicted latex never equals GT exactly)
    out = []
    for g in gt[n]:
        if g["category_type"] != "equation_isolated": continue
        s = gtl(g)
        if not s: continue
        for r in ("$$\n" + s + "\n$$", "$$" + s + "$$", "$$ " + s + " $$"):
            if r in md: out.append(r); break
    return out
def total(cmd, key):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True); m = re.findall(key + r"=(\d+)", p.stdout)
    if p.returncode != 0 or not m: return None, (p.stdout + p.stderr)[-300:]
    return sum(map(int, m)), ""
def is_text_block(b): return b and not b.startswith(("$$", "|", "<", "#", "!", "```")) and re.search(r"[A-Za-z]{3,}", b) is not None
# ---- md mutations: return new md or None if not applicable
def m_neighbour(n, md):
    for r in inj_formulas(n, md):
        k = md.find(r); pre = md[:k].rstrip("\n ")
        blk = re.split(r"\n\s*\n", pre)[-1] if pre else ""
        if not is_text_block(blk.strip()): continue
        m = re.search(r"([A-Za-z]{3,})(?!.*[A-Za-z]{3,})", blk, re.S)
        if not m: continue
        st = len(pre) - len(blk) + m.start(1); return md[:st] + "XXmutXX" + md[st + len(m.group(1)):]
def m_doubled(n, md):
    for r in inj_formulas(n, md): return md.replace(r, "$$" + r + "$$", 1)
def m_deleted(n, md):
    for r in inj_formulas(n, md):
        k = md.find(r) + len(r); post = md[k:]; m = re.match(r"(\s*\n\s*\n)([^\n]{20,})(\n\s*\n|\s*$)", post)
        if m and is_text_block(m.group(2).strip()): return md[:k] + post[:m.start(2)] + post[m.end(2):]
def m_inj_formula(n, md):
    for r in inj_formulas(n, md):
        return md.replace(r, r[:-3] + " X" + r[-3:] if r.endswith("\n$$") else r[:-2] + " X$$", 1)
def m_inj_text(n, md):
    for g in sorted(gt[n], key=lambda g: -len(g.get("text") or "")):
        t = g.get("text") or ""
        if g["category_type"] in ("text_block", "title") and len(t) > 30 and t in md:
            w = re.search(r"[A-Za-z]{4,}", t)
            if w: return md.replace(t, t[:w.start()] + "XXmutXX" + t[w.end():], 1)
def _blocks(md): return [m for m in re.finditer(r"(?:(?<=\n\n)|^)(.+?)(?=\n\s*\n|\Z)", md, re.S)]
def m_mixed_image(n, md):   # image line of an image+caption block altered
    for m in _blocks(md):
        b = m.group(1)
        if b.startswith("![") and "\n" in b.strip() and "images/" in b: return md[:m.start(1)] + b.replace("images/", "images/X", 1) + md[m.end(1):]
def m_mixed_table(n, md):   # table html of a caption+table block altered
    for m in _blocks(md):
        b = m.group(1); k = b.find("<table")
        if k > 0 and b[:k].strip() and "<td>" in b[k:]: return md[:m.start(1)] + b[:k] + b[k:].replace("<td>", "<td>XXmutXX", 1) + md[m.end(1):]
def m_mixed_caption(n, md):   # caption of a caption+table block altered (last char of the caption replaced)
    for m in _blocks(md):
        b = m.group(1); k = b.find("<table")
        if k > 0 and len(b[:k].strip()) >= 2:
            c = b[:k].rstrip(); return md[:m.start(1)] + c[:-1] + "XXmutXX" + b[len(c):] + md[m.end(1):]
MD = [("neighbour_word", "S-F", m_neighbour), ("doubled_$$", "S-F", m_doubled), ("deleted_paragraph", "S-F", m_deleted),
      ("injected_formula", "S-F", m_inj_formula), ("injected_text", "S-T", m_inj_text),
      ("mixed_image_line", "S-T", m_mixed_image), ("mixed_table_html", "S-T", m_mixed_table), ("mixed_caption", "S-Tab", m_mixed_caption)]
# ---- sidecar mutations: return new json or None
SECS = ("clusters", "items", "preproc", "discarded", "para")
def ents(j): return [(s, i) for s in SECS for i, e in enumerate(j.get(s, [])) if e.get("bbox")]
def s_drop_child(j):
    c = [(s, i) for s, i in ents(j) if j[s][i].get("parent") is not None]
    if not c: return None
    s, i = c[0]; del j[s][i]; return j
def s_drop_block(j):
    c = [(s, i) for s, i in ents(j) if s == CFG["main"] and j[s][i].get("parent") is None]
    if not c: return None
    s, i = c[0]; del j[s][i]; return j
def s_label(j):
    c = [(s, i) for s, i in ents(j) if s == CFG["main"]]
    if not c: return None
    s, i = c[0]; j[s][i]["type"] = j[s][i]["type"] + "_MUT"; return j
def s_shift(j):
    c = [(s, i) for s, i in ents(j) if s == CFG["main"]]
    if not c: return None
    s, i = c[0]; b = list(j[s][i]["bbox"]); b[0] += 5; b[2] += 5; j[s][i]["bbox"] = b; return j
def s_merge(j):
    if "para_merged" not in j: return None
    m = list(j["para_merged"])
    if m: m.pop(0)          # a recorded merge removed
    else: m = [-1]          # a merge added (sentinel index; the para section carries no block indices)
    j["para_merged"] = sorted(m); return j
SC = [("dropped_child", s_drop_child), ("dropped_block", s_drop_block), ("changed_label", s_label), ("shifted_box", s_shift)]
if a.tool == "mineru": SC.append(("para_merge_flip", s_merge))

def one_page(n): open(ROOT / f"splits/{SP}.txt", "w").write(n + "\n")
def copy_arm(arm, tag):
    dst = OUT / tag / arm
    if dst.exists(): shutil.rmtree(dst)
    shutil.copytree(D / arm, dst, symlinks=True); return dst
rng = random.Random(a.seed); order = dev[:]; rng.shuffle(order); res = []
try:
    for name, arm, fn in MD:
        if arm in a.skip_arms: res.append(("injection", name, arm, None, None, f"arm {arm} skipped (--skip-arms)")); continue
        ref = str(D / CFG["ref"][arm]); dst = copy_arm(arm, "md_" + name); done = 0
        for n in order:
            f = dst / (Path(n).stem + ".md")
            if done >= a.n or not f.exists(): continue
            md0 = f.read_text(encoding="utf-8"); md1 = fn(n, md0)
            if md1 is None or md1 == md0: continue
            one_page(n); c0, e0 = total(CFG["inj"](arm, str(dst), ref, SP), "MALFORMED_TOTAL")
            if c0 != 0: continue   # control must be clean on this page
            f.write_text(md1, encoding="utf-8"); c1, e1 = total(CFG["inj"](arm, str(dst), ref, SP), "MALFORMED_TOTAL"); f.write_text(md0, encoding="utf-8")
            res.append(("injection", name, arm, n, c1, e1)); done += 1
        if done == 0: res.append(("injection", name, arm, None, None, "no applicable dev page"))
    for name, fn in SC:
        arm = "S-F"; base = str(D / "baseline"); dst = copy_arm(arm, "sc_" + name); done = 0
        for n in order:
            f = dst / "_layout" / (Path(n).stem + ".json")
            if done >= a.n or not f.exists(): continue
            j0 = f.read_text(); j1 = fn(json.loads(j0))
            if j1 is None: continue
            one_page(n); c0, e0 = total(INV(arm, str(dst), base, SP), "LAYOUT_MISMATCH_TOTAL")
            if c0 != 0: continue
            f.write_text(json.dumps(j1)); c1, e1 = total(INV(arm, str(dst), base, SP), "LAYOUT_MISMATCH_TOTAL"); f.write_text(j0)
            res.append(("layout", name, arm, n, c1, e1)); done += 1
        if done == 0: res.append(("layout", name, arm, None, None, "no applicable dev page"))
finally:
    (ROOT / f"splits/{SP}.txt").unlink(missing_ok=True)
json.dump(res, open(OUT / "results.json", "w"), indent=1)
print(f"== {a.tool}")
for chk, name in dict.fromkeys((r[0], r[1]) for r in res):
    rr = [r for r in res if r[0] == chk and r[1] == name]
    if rr[0][3] is None: print(f"  {chk:9s} {name:18s} NOT TESTED ({rr[0][5]})"); continue
    det = sum(1 for r in rr if r[4]); err = sum(1 for r in rr if r[4] is None)
    print(f"  {chk:9s} {name:18s} arm={rr[0][2]:4s} detected {det}/{len(rr)}" + (f"  CHECK_ERRORS={err} {rr[0][5][:120]!r}" if err else "")
          + ("" if det == len(rr) else "   <-- MISSED"))
