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
  stem_files = directory of '<stem>.json' files (renamed).
Document pseudonyms: results/page_docs.csv maps every page to 'doc_<sha256(document stem)[:16]>' plus the stem's sorted rank, so the
document-clustered analyses (robust_bootstrap.py, round9_analyses.py) reproduce on pseudonyms without restoring names."""
import argparse, csv, hashlib, io, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = "release_ids_manifest.json"


def pid(name):
    stem, ext = os.path.splitext(name)
    return "pg_" + hashlib.sha256(name.encode("utf-8")).hexdigest()[:16] + ext


PID_RE = re.compile(r"^pg_[0-9a-f]{16}\.[A-Za-z]+$")
DOCS_CSV = "results/page_docs.csv"


def doc_stem(name):
    """Source-document proxy of a page file name: image extension, a trailing page index ('_<n>' or '_page_<n>') and a '.pdf' suffix
    removed (conservative: some OmniDocBench prefixes are collections, so distinct documents can share a stem)."""
    s = re.sub(r"\.(jpg|jpeg|png)$", "", name, flags=re.I); s = re.sub(r"(_page)?_\d+$", "", s); return re.sub(r"\.pdf$", "", s)


def did(name):
    """Document pseudonym of a page: 'doc_<sha256(doc_stem)[:16]>' (same scheme as the page pseudonyms)."""
    return "doc_" + hashlib.sha256(doc_stem(name).encode("utf-8")).hexdigest()[:16]


def doc_table(names):
    """Rows (image, doc_id, doc_rank) for every page; doc_rank = position of the page's document stem in the sorted list of all stems, so
    that sorting document pseudonyms by rank reproduces the order of the real stems (the cluster bootstrap draws over sorted documents)."""
    stems = sorted({doc_stem(n) for n in names}); rank = {d: i for i, d in enumerate(stems)}
    ids = {d: "doc_" + hashlib.sha256(d.encode("utf-8")).hexdigest()[:16] for d in stems}
    assert len(set(ids.values())) == len(ids), "document pseudonym collision"
    return [(n, ids[doc_stem(n)], rank[doc_stem(n)]) for n in names]


_DOCS = None


def docs_of_pseudonyms(root=ROOT):
    """{page pseudonym: doc_id} and {doc_id: doc_rank} from results/page_docs.csv (release files keyed by pseudonyms)."""
    global _DOCS
    if _DOCS is None:
        path = os.path.join(root, DOCS_CSV)
        if not os.path.exists(path): sys.exit(f"pseudonymized page names need {DOCS_CSV} (document pseudonyms); not found")
        page, rank = {}, {}
        for r in csv.DictReader(open(path, encoding="utf-8")): page[r["image"]] = r["doc_id"]; rank[r["doc_id"]] = int(r["doc_rank"])
        _DOCS = (page, rank)
    return _DOCS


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
