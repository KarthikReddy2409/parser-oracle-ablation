# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
"""Reporting rule: PRIMARY = each stage's gain on its OWN metric (T->text edit, F->CDM, Tab->TEDS/TEDS-S, LRO->RO edit, RO also as
share of the reducible gap above the benchmark RO floor); SECONDARY = Overall gain with its per-metric decomposition
(Overall gain = (text gain + CDM gain + TEDS gain)/3; edit gains in points = (baseline - arm) * 100). Input = bootstrap_gains.py CSV only.
PAGE SET: default --pageset common = pages ok in BOTH baseline and arm (PRIMARY); --pageset all = every split page.
CSVs without a pageset column = all pages.
Usage: own_metric_table.py <bootstrap.csv> [--floor 0.0828] [--pageset common|all]"""
import argparse, csv
ap = argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--floor", type=float, default=0.0828); ap.add_argument("--pageset", default="common", choices=["common", "all"]); a = ap.parse_args()
rows = list(csv.DictReader(open(a.csv))); ps = a.pageset if "pageset" in rows[0] else "all"
R = {(r["arm"], r["metric"]): r for r in rows if r.get("pageset", "all") == ps}
print(f"PAGE SET: {ps}" + ("" if ps == a.pageset else " (CSV predates the common-set rule)"))
if "n_excl_base" in rows[0]:
    print("| arm | pages in set | excluded: non-ok baseline | non-ok arm |\n|---|---|---|---|")
    for arm in dict.fromkeys(r[0] for r in R): r = R[(arm, "overall")]; print(f"| {arm} | {r['n_pages']}/{r['n_split']} | {r['n_excl_base']} | {r['n_excl_arm']} |")
    print()
arms = list(dict.fromkeys(r[0] for r in R))
OWN = {"S-T": ["text_edit"], "S-F": ["formula_cdm"], "S-F-anylabel": ["formula_cdm"], "S-Tab": ["table_teds", "table_teds_s"], "S-LRO": ["read_order_edit"],
       "S-L": ["read_order_edit"], "S-RO": ["read_order_edit"], "Tab-serializer": ["table_teds", "table_teds_s"]}
f = lambda arm, m, k="gain": float(R[(arm, m)][k])
ci = lambda arm, m: f"{f(arm,m):+.2f} [{f(arm,m,'ci_lo'):+.2f}, {f(arm,m,'ci_hi'):+.2f}]"
print("PRIMARY (own metric; edit gains in points x100)")
print("| arm | own metric | arm value | gain [95% CI] |\n|---|---|---|---|")
for arm in arms:
    for m in OWN.get(arm, []):
        v = f(arm, m, "value"); extra = ""
        if m == "read_order_edit":
            base = float(R[(arm, m)]["base_value"]) if "base_value" in R[(arm, m)] else v + f(arm, m) / 100; extra = f" (closes {100*(base - v)/(base - a.floor):.0f}% of the gap to floor {a.floor})"
        print(f"| {arm} | {m} | {v:.4f} | {ci(arm, m)}{extra} |")
print("\nSECONDARY (Overall with decomposition; Overall gain = (text + CDM + TEDS)/3)")
print("| arm | Overall gain [95% CI] | text/3 | CDM/3 | TEDS/3 | (RO gain, not in Overall) |\n|---|---|---|---|---|---|")
for arm in arms:
    t, c, tb = f(arm, "text_edit") / 3, f(arm, "formula_cdm") / 3, f(arm, "table_teds") / 3
    print(f"| {arm} | {ci(arm, 'overall')} | {t:+.2f} | {c:+.2f} | {tb:+.2f} | {f(arm, 'read_order_edit'):+.2f} |")
