# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Oracle rules SHARED by every tool harness (MinerU, Docling, Marker, PP-StructureV3). Defined once here; harnesses import, never re-implement.
Stdlib only, no tool imports.

GT TABLE ANNOTATION DEFECT (shared by all tools):
  a GT table whose `html` field is not HTML (does not start with '<table' after stripping) is an ANNOTATION DEFECT of OmniDocBench:
  it is NEVER injected; the tool's predicted table is kept; it is counted per page as Tab_dropped_annotation_defect (separately from
  Tab_dropped = valid GT tables without a matching predicted table)."""

def gt_table_is_html(g):
    return (g.get("html") or "").strip().startswith("<table")

def split_gt_tables(gt_items):
    """gt_items: GT layout_dets (any categories). Returns (injectable GT tables, number of annotation-defect GT tables)."""
    tabs = [g for g in gt_items if g.get("category_type") == "table"]
    ok = [g for g in tabs if gt_table_is_html(g)]
    return ok, len(tabs) - len(ok)

# ORACLE SOURCE (transplants): every harness and checker reads the injected "ground truth" from ONE file in
# OmniDocBench page format. Default = the official OmniDocBench.json (unset env var -> output-neutral). For a COMPONENT TRANSPLANT the env var
# ORACLE_SOURCE_JSON points to another tool's predictions written in that format (scripts/phase2/mineru_source.py); scoring is ALWAYS against the
# official GT (the evaluator never reads this variable).
SOURCE_ENV = "ORACLE_SOURCE_JSON"
def source_json(root):
    import os
    from pathlib import Path
    p = os.environ.get(SOURCE_ENV)
    return Path(p) if p else Path(root) / "data/OmniDocBench/OmniDocBench.json"
