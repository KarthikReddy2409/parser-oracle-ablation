# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Page pseudonyms for the code release: OmniDocBench page file name <-> 'pg_<sha256(name)[:16]><ext>' (e.g. pg_1a2b3c4d5e6f7a8b.jpg).
The release ships every per-page data file keyed by pseudonym, so it contains no page names. This is PSEUDONYMIZATION, not secrecy: anyone with
the public OmniDocBench.json can recompute the mapping (that is how `restore` works).
Analysis code (bootstrap_gains.py, gen_paper_*.py) works unchanged on pseudonyms (it only matches names across files). Running the tools /
harnesses / evaluator needs real names: run `restore` first.

Usage:
  page_ids.py restore --omnidocbench data/OmniDocBench/OmniDocBench.json   rewrite every file in release_ids_manifest.json back to real names
  page_ids.py check   --omnidocbench data/OmniDocBench/OmniDocBench.json   verify every pseudonym in the manifest files resolves (no write)
Kinds (manifest 'kind'):  lines = one page name per line | json_keys = JSON object keys '<name>' or '<name>_[i]' | csv_col:<col> = CSV column |
  stem_files = directory of '<stem>.json' files (renamed)."""
import argparse, csv, hashlib, io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = "release_ids_manifest.json"


def pid(name):
    stem, ext = os.path.splitext(name)
    return "pg_" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:16] + ext


def names_from(omnidoc_json):
    return [p["page_info"]["image_path"].split("/")[-1] for p in json.load(open(omnidoc_json, encoding="utf-8"))]


def mappings(names):
    fwd = {n: pid(n) for n in names}
    assert len(set(fwd.values())) == len(fwd), "pseudonym collision"
    fstem = {os.path.splitext(n)[0]: os.path.splitext(v)[0] for n, v in fwd.items()}
    assert len(set(fstem.values())) == len(fstem), "stem collision"
    return fwd, fstem


def _key(k, m):
    if k in m: return m[k]
    if "_[" in k:
        base, rest = k.rsplit("_[", 1)
        if base in m: return m[base] + "_[" + rest
    raise KeyError(k)


def transform(path, kind, m, mstem):
    """Rewrite one file / directory in place with mapping m (name->name) and mstem (stem->stem). Returns number of replaced items."""
    if kind == "lines":
        lines = open(path, encoding="utf-8").read().split("\n")
        out = [m[l] if l.strip() else l for l in lines]
        open(path, "w", encoding="utf-8").write("\n".join(out)); return sum(1 for l in lines if l.strip())
    if kind == "json_keys":
        raw = open(path, encoding="utf-8").read(); d = json.loads(raw)
        nd = {_key(k, m): v for k, v in d.items()}
        indent = 4 if raw.startswith("{\n    ") else (2 if raw.startswith("{\n  ") else None)
        open(path, "w", encoding="utf-8").write(json.dumps(nd, ensure_ascii=False, indent=indent)); return len(d)
    if kind.startswith("csv_col:"):
        col = kind.split(":", 1)[1]
        raw = open(path, encoding="utf-8", newline="").read(); rows = list(csv.reader(io.StringIO(raw)))
        term = "\r\n" if "\r\n" in raw else "\n"; i = rows[0].index(col)
        for r in rows[1:]:
            if r: r[i] = m[r[i]]
        s = io.StringIO(); csv.writer(s, lineterminator=term).writerows(rows)
        open(path, "w", encoding="utf-8", newline="").write(s.getvalue()); return len(rows) - 1
    if kind == "stem_files":
        n = 0
        for f in sorted(os.listdir(path)):
            st, ext = os.path.splitext(f); os.rename(os.path.join(path, f), os.path.join(path, mstem[st] + ext)); n += 1
        return n
    raise ValueError(kind)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["restore", "check"]); ap.add_argument("--omnidocbench", required=True)
    a = ap.parse_args()
    fwd, fstem = mappings(names_from(a.omnidocbench))
    inv = {v: k for k, v in fwd.items()}; istem = {v: k for k, v in fstem.items()}
    man = json.load(open(os.path.join(ROOT, MANIFEST)))
    if man.get("state") != "pseudonyms": sys.exit(f"manifest state is {man.get('state')!r}: files are not pseudonymized (already restored?)")
    tot = 0
    for e in man["files"]:
        p = os.path.join(ROOT, e["path"])
        if a.cmd == "check":
            items = (os.listdir(p) if e["kind"] == "stem_files" else None)
            if items is not None: bad = [f for f in items if os.path.splitext(f)[0] not in istem]
            elif e["kind"] == "lines": bad = [l for l in open(p).read().split("\n") if l.strip() and l not in inv]
            elif e["kind"] == "json_keys":
                bad = []
                for k in json.load(open(p)):
                    try: _key(k, inv)
                    except KeyError: bad.append(k)
            else:
                col = e["kind"].split(":", 1)[1]; bad = [r[col] for r in csv.DictReader(open(p)) if r[col] not in inv]
            if bad: print(f"UNRESOLVED {e['path']}: {len(bad)}"); tot += len(bad)
        else:
            transform(p, e["kind"], inv, istem)
    if a.cmd == "check": print(f"check: {len(man['files'])} manifest entries, unresolved {tot}"); sys.exit(1 if tot else 0)
    print(f"restored {len(man['files'])} manifest entries to OmniDocBench page names; the manifest now describes NAME-keyed files")
    man["state"] = "names"; json.dump(man, open(os.path.join(ROOT, MANIFEST), "w"), indent=1)


if __name__ == "__main__":
    main()
