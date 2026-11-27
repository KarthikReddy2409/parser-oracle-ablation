# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Split Marker lost_to_layout_label (GT text injected into an ignore_for_output block) by whether it can affect the score (aggregates only).
 unscored  = GT category in the official evaluator's ignore_type list (match_quick.py l.981: header, footer, page_number, page_footnote, captions...)
 empty_section_header = GT item in a SectionHeader that Marker's SectionHeaderProcessor hid because it had NO OCR lines in the base pass
             (sectionheader.py l.49; OCR->layout coupling, analogue of Docling's empty-cluster filter); SCORED
 other_scored = any other scored GT item in an ignored block.
Usage: marker_lost_split.py <split> <arm_dir>   (prints one line; no page names)"""
import json, sys, collections
sys.path.insert(0, "scripts/phase2"); from mineru_harness import GT
IGN = {'figure_caption', 'figure_footnote', 'table_caption', 'table_footnote', 'code_algorithm', 'code_algorithm_caption', 'header', 'footer',
       'page_footnote', 'page_number', 'equation_caption'}
split, D = sys.argv[1], sys.argv[2]; gt = GT(); S = json.load(open(f"{D}/_stats.json"))["pages"]; c = collections.Counter()
for k, v in S.items():
    fur = set(v.get("inj_ids", {}).get("T_furniture", []))
    if not fur: continue
    lay = json.load(open(f"{D}/_layout/{k.rsplit('.', 1)[0]}.json"))["clusters"]
    for g in gt.items(k):
        if g["_i"] not in fur: continue
        if g["category_type"] in IGN: c["unscored"] += 1
        elif g["category_type"] == "title" and any(e["type"] == "SectionHeader|ignored" for e in lay): c["empty_section_header"] += 1
        else: c["other_scored"] += 1
print(f"{split} {D}: lost_to_layout_label={sum(c.values())} unscored={c['unscored']} empty_section_header={c['empty_section_header']} other_scored={c['other_scored']}")
