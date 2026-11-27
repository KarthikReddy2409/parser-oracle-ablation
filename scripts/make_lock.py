# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Write a hash-pinned lock file for an installed venv: every installed dist -> name==ver with all PyPI file sha256s.
Fails loudly if a dist is not on PyPI at that exact version. Usage: python3 -I make_lock.py <venv_dir> <out_file>"""
import json, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
venv, out = sys.argv[1], sys.argv[2]
freeze = subprocess.run([f"{venv}/bin/pip","list","--format=freeze","--disable-pip-version-check"],capture_output=True,text=True,check=True).stdout.split()
reqs = [l.split("==") for l in freeze if "==" in l]
assert len(reqs) == len(freeze), [l for l in freeze if "==" not in l]
def hashes(nv):
    n, v = nv
    d = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{n}/{v}/json", timeout=60))
    return n, v, sorted({u["digests"]["sha256"] for u in d["urls"]})
bad=[]; lines=[]
with ThreadPoolExecutor(8) as ex:
    for n,v,h in ex.map(lambda nv: (lambda: hashes(nv))() if True else None, reqs):
        lines.append(f"{n}=={v} " + " ".join(f"--hash=sha256:{x}" for x in h))
open(out,"w").write("\n".join(sorted(lines, key=str.lower))+"\n"); print(out, len(lines), "pins")
