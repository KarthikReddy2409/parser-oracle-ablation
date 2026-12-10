# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Re-run scripts/bootstrap_gains.py for every bootstrap CSV the paper uses, with the same baseline/arms (read from the CSV itself) and a given B.
Usage: regen_bootstraps.py --B 10000 [--check-b1000]   (--check-b1000: re-run at B=1000 into a temp file and require byte-identity with the record)
Outputs overwrite results/bootstrap_<name>.csv; the previous file is kept as <name>.csv.bak_B1000 (first run only)."""
import argparse, csv, filecmp, os, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SETS = {"test_mineru_mz": ("test", "test_mineru_baseline"), "dev_mineru_mz": ("dev", "dev_mineru_baseline"), "test_docling": ("test", "test_docling_baseline"),
        "test_marker": ("test", "test_marker_baseline"), "dev_mineru_fz": ("dev", "dev_mineru_baseline"),
        "dev_docling_B": ("dev", "dev_docling_baseline"), "dev_doclingF": ("dev", "dev_doclingF_baseline")}
ap = argparse.ArgumentParser(); ap.add_argument("--B", type=int, required=True); ap.add_argument("--check-b1000", action="store_true")
ap.add_argument("--only", nargs="*"); a = ap.parse_args()
for name, (split, base) in SETS.items():
    if a.only and name not in a.only: continue
    rec = ROOT / f"results/bootstrap_{name}.csv"; src = rec.with_suffix(".csv.bak_B1000") if rec.with_suffix(".csv.bak_B1000").exists() else rec
    arms = []
    for r in csv.DictReader(open(src)):
        s = r["arm"] + "=" + r["label"]
        if s not in arms: arms.append(s)
    out = ROOT / f"results/_tmp_bootstrap_{name}.csv"
    cmd = [sys.executable, str(ROOT / "scripts/bootstrap_gains.py"), "--split", split, "--baseline", base, "--arms", *arms, "--B", str(a.B), "--out", str(out)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    if a.check_b1000:
        ok = filecmp.cmp(out, src, shallow=False); print(f"{name}: B=1000 re-run identical to record: {ok}"); out.unlink()
        if not ok: sys.exit(1)
        continue
    if not rec.with_suffix(".csv.bak_B1000").exists(): shutil.copy(rec, rec.with_suffix(".csv.bak_B1000"))
    os.replace(out, rec); print(f"{name}: written B={a.B} ({len(arms)} arms)")
