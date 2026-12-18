# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Write results/page_docs.csv: one row per OmniDocBench page (image, doc_id, doc_rank). doc_id = 'doc_<sha256(document stem)[:16]>'
(page_ids.doc_stem: the source-document proxy of robust_bootstrap.py / round9_analyses.py); doc_rank = the stem's position among all sorted
stems. Keyed by real page names here; the public release pseudonymizes the image column like every other per-page file, so the
document-clustered analyses run on pseudonyms with identical results. No annotation content (only file-name-derived ids).
Usage: export_page_docs.py [--omnidocbench data/OmniDocBench/OmniDocBench.json]"""
import argparse, csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_ids as PI   # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--omnidocbench", default=os.path.join(PI.ROOT, "data/OmniDocBench/OmniDocBench.json"))
    a = ap.parse_args(); names = sorted(PI.names_from(a.omnidocbench)); rows = PI.doc_table(names)
    out = os.path.join(PI.ROOT, PI.DOCS_CSV)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n"); w.writerow(["image", "doc_id", "doc_rank"]); w.writerows(rows)
    print(f"wrote {PI.DOCS_CSV}: {len(rows)} pages, {len({r[1] for r in rows})} documents")


if __name__ == "__main__":
    main()
