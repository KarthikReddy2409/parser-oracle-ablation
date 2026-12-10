# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""IJDAR analysis (a): remove the \\tag{..} that MinerU's formula-number stage appends to INJECTED GT display formulas.

In MinerU formula-oracle arms, a GT display formula without its own \\tag can receive one from MinerU's assembly (formula_number merged into
the adjacent equation, build_tagged_formula_content: latex + \\tag{n}). The injection checker counts these as F_ok_native_tag_appended.
This script copies an arm's prediction folder and, in the copy, removes exactly that appended trailing \\tag from each such formula, using
the checker's own matching (display block whose content equals the injected GT latex up to whitespace and trailing tags, with one \\tag more
than the GT latex; a block that equals ANY injected GT formula of the page exactly is never touched).
In GT-layout arms with the T oracle (all, LOO-F, LOO-Tab) the appended \\tag carries the INJECTED GT equation-number text (equation_caption
-> formula_number -> merged): stripping it also removes that GT text (the injection checker then reports it as T_MISSING; by construction). Nothing else changes; GT formulas that carry their own \\tag are untouched. The copy is then scored like any arm.
Output: aggregates only (formulas stripped, pages affected). Run with envs/mineru (imports the harness for GT matching).
Usage: strip_native_tags.py <split> <arm> <arm_dir> <out_dir> --cache-p D --cache-g D"""
import argparse, collections, json, re, shutil, sys, unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase2")); import mineru_harness as H

TAILTAG = re.compile(r"(\\tag\{[^{}]*\})\s*$")
def norm(s): return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))
def untag(s): return re.sub(r"(\\tag\{[^{}]*\})+\s*$", "", s)

ap = argparse.ArgumentParser(); ap.add_argument("split"); ap.add_argument("arm"); ap.add_argument("arm_dir"); ap.add_argument("out")
ap.add_argument("--cache-p"); ap.add_argument("--cache-g"); a = ap.parse_args()
base, stages = H.ARMS[a.arm]; stages = set(stages); assert stages & {"F", "Fany"}, "not a formula-oracle arm"
gt = H.GT(); orc = H.Oracle(gt, base, stages); cache = Path(a.cache_p if base == "P" else a.cache_g)
src, out = Path(a.arm_dir), Path(a.out); assert not out.exists(), "output exists"
shutil.copytree(src, out, ignore=shutil.ignore_patterns("_layout", "_decisions"))
st = json.load(open(src / "_stats.json")); names = [l.strip() for l in open(H.ROOT / f"splits/{a.split}.txt") if l.strip()]
cnt = collections.Counter()
for n in names:
    gt.size[n] = tuple(st["pages"][n]["render_size"]); res = json.load(open(cache / f"{Path(n).stem}.json"))
    f = out / f"{Path(n).stem}.md"
    if not f.exists(): cnt["md_missing"] += 1; continue
    md = f.read_text(encoding="utf-8"); md0 = md
    m, _ = orc.f_match(n, res)
    GTN = {norm(H.gt_latex(g)) for g in m.values() if H.gt_latex(g)}   # a block equal to ANY injected GT formula is GT as rendered: never stripped
    for g in {id(v): v for v in m.values()}.values():
        s = H.gt_latex(g)
        if not s: continue
        cnt["F_injected"] += 1; gt_tags = len(re.findall(r"\\tag\{", s))
        for blk in re.findall(r"(?:^|\n)\$\$\n(.*?)\n\$\$(?=\n|$)", md, flags=re.S):
            if norm(blk) == norm(s): break                       # rendered exactly as GT: nothing to strip
            k = len(re.findall(r"\\tag\{", blk))
            if norm(blk) in GTN: continue
            if norm(untag(blk)) == norm(untag(s)) and k == gt_tags + 1 and k == 1:
                new = TAILTAG.sub("", blk).rstrip()
                assert md.count("$$\n" + blk + "\n$$") >= 1
                md = md.replace("$$\n" + blk + "\n$$", "$$\n" + new + "\n$$", 1); cnt["F_tag_stripped"] += 1; break
    if md != md0: f.write_text(md, encoding="utf-8"); cnt["pages_changed"] += 1
print(f"[{a.arm}] {a.split} pages={len(names)} " + " ".join(f"{k}={v}" for k, v in sorted(cnt.items())))
