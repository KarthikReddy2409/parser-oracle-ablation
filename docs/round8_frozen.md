# Round 8 transplants: FROZEN PROTOCOL (2026-11-21)

Frozen on 2026-11-21, after the dev results (logs/phase2/transplant/dev_driver.log, ALLDONE 2026-11-20 14:34) and BEFORE any test transplant
output exists. From here on the ONLY permitted changes are bug fixes. Every fix is logged in s.7 with date, what, why, which arms/splits it
touches, and the evidence that it is a bug fix and not a method change (e.g. dev outputs of record unchanged, or changed only on the bugged items).

## 1. Code and inputs
- Code commit: **eb626a0** ("Round 8 transplants: MinerU-source plumbing ..."). Scripts: scripts/phase2/{mineru_source.py, docling_harness.py,
  marker_harness.py, oracle_common.py (ORACLE_SOURCE_JSON), check_injection_{docling,marker}.py, check_layout_invariant.py, compare_md.py,
  compare_sidecars.py, mutation_tests.py, transplant_coverage.py, dup_nested_docling.py, run_transplant_identity.sh, run_transplant_dev.sh,
  run_transplant_test_marker_xlro.sh}, scripts/transplant_analysis.py, scripts/bootstrap_gains.py, scripts/eval_run.py.
- Source = MinerU 3.4.0 Pass P (the MinerU baseline of record, same model outputs that gave the MinerU baseline row), written by
  `mineru_source.py` with the label MAP fixed in that file (unchanged since before the first dev transplant score):
  - dev:  data/transplant/mineru_P_dev.json  sha256 d994db90a8754e773b55a40d5f6f310649c1b56fbcda977605150a4f7cf97943 (251 pages, 4841 blocks)
  - test: data/transplant/mineru_P_test.json sha256 d238dcaea5debf626403bc14bdbad02606ee0d124124d95051c685d4ec04c659 (1400 pages, 0 missing,
    29128 blocks; 0 non-HTML tables, 0 empty latex; built 2026-11-21 from cache/mineru_test/P + preds/phase2/mineru_test/fresh/baseline/_stats.json)
- Scoring: official OmniDocBench evaluator in Docker (omnidocbench-eval-local), with CDM + CDM cache, ALWAYS against the official GT
  (ORACLE_SOURCE_JSON is set only for harness/checker commands, never for scoring).
- Identity test (official GT copied as the "source"): 9/9 arms md, sidecars, counters byte-identical to the oracle outputs of record
  (logs/phase2/transplant/identity/result.txt).

## 2. Arms (harness arm with source = MinerU -> transplant arm)
| Transplant arm | Harness arm | Base | How produced | Host(s) |
|---|---|---|---|---|
| X-Tab (MinerU tables) | S-Tab | P | assembled from host P cache | Marker, Docling (formula off) |
| X-F (MinerU display formulas) | S-F | P | assembled from host P cache | Marker; Docling formula-ON (PRIMARY formula host); Docling formula-off (SECONDARY) |
| X-LRO (MinerU layout + order) | S-LRO | X (fresh) | FRESH run, recorded as pass X | Marker, Docling (formula off) |
| X-LROFTab (layout+order+tables+formulas) | LOO-T | X | assembled from pass X cache | Marker, Docling; DATA ONLY, no comparison claims |

References (oracle and baseline arms of record; test labels already exist, scored before this protocol):
- Marker: test_marker_{baseline, S-LRO, S-F, S-Tab, Tab-serializer}
- Docling (formula off): test_docling_{baseline, S-LRO, S-F, S-Tab, Tab-serializer}
- Docling formula-ON: test_doclingF_{baseline, S-F}
- MinerU standalone (data only): test_mineru_baseline (v5.2 record).
Test caches: Marker cache/marker/test/{P,G}; Docling cache/docling_test/{P,G}; Docling formula-ON cache/docling_formula/test/P;
pass X caches cache/transplant/{marker,docling}/test/X (new).

## 3. Gates (all must be zero before scoring any test transplant arm; same as dev)
1. Injection check MALFORMED_TOTAL=0 on all 7 assembled/compared arms (P arms vs host baseline; X-LROFTab vs X-LRO).
2. Layout invariant LAYOUT_MISMATCH_TOTAL=0 on the same 7 (post-injection sidecars incl. Docling item tree).
3. Fresh X-LRO == assembled X-LRO (md, sidecars, counters + status), both hosts, on all pages ok in both.
4. Mutation tests are dev-only (they mutate dev copies); dev result stands (8/8 applicable faults 5/5, both hosts).
5. Crash cap: > 2% non-ok pages (> 28 of 1400) in a fresh run = stop and report.
6. Test hygiene: aggregates only; no per-page inspection of test outputs for any decision.

## 4. Analysis (fixed)
scripts/transplant_analysis.py exactly as at eb626a0: per host one common page set (ok in baseline and every listed arm), one paired
resample matrix, B=10000, seed 20261111; own metrics Tab -> TEDS (+TEDS-S), F -> CDM, LRO -> RO edit; Overall secondary.
Quantities: oracle gain, transplant gain, RESIDUAL = oracle - transplant (PRIMARY), recovered share only if the oracle own-metric gain's
lower CI >= 2; Tab also vs the Tab-serializer arm. Ranking on Overall gains: pairwise differences with CIs, same sign, rankings, Kendall tau,
exact-ranking agreement rate. Test invocations = the dev invocations with dev -> test labels; doclingF baseline = test_doclingF_baseline.

## 5. Claims checked on test (pre-registered from the dev results; reported whatever the outcome)
"Holds" = the stated condition is met on test with the 95% paired CI; anything else is reported as "does not hold" (with numbers).

| # | Claim | Dev evidence | Test criterion |
|---|---|---|---|
| L1 | Layout recovery is partial: MinerU's layout+order recovers a substantial but incomplete share of the oracle RO gain, in both hosts | Marker share 0.69 [0.58, 0.79]; Docling 0.65 [0.49, 0.79] | per host: transplant RO gain CI > 0 AND residual RO CI > 0 (share CI inside (0, 1)) |
| R1 | Marker: the oracle ranking predicts the transplant ranking | both LRO > Tab > F; tau 1.0; exact agreement 72% of resamples; 3/3 pairs same sign | rankings identical; for every pair whose oracle-difference CI excludes 0, the transplant difference has the same sign; tau and agreement rate reported |
| R2 | Docling: F is ranked first by both; the Tab vs LRO order is NOT determined | oracle F>Tab>LRO, transplant F>LRO>Tab; Tab-LRO CIs both include 0 | F-Tab and F-LRO same sign with CIs excluding 0; Tab-LRO reported as undetermined if either CI includes 0 (sign flip with both CIs excluding 0 = contradiction, reported) |
| T1 | Table shortfall: MinerU tables recover only part of the table oracle gain | residual TEDS Marker 17.11 [11.68, 23.01], Docling 16.58 [11.55, 22.00] | per host residual TEDS CI > 0 |
| T2 | Docling: beyond the HTML-serializer effect MinerU tables add nothing measurable | transplant vs serializer TEDS +0.02 [-4.73, 4.29] | CI includes 0 (if CI excludes 0, report the sign) |
| T3 | Marker: MinerU tables add beyond the serializer effect | +7.55 [0.79, 13.83] | CI > 0 |
| F1 | Formula shortfall, Docling formula-ON (primary): residual CDM > 0 | 7.45 [0.90, 14.38] | residual CDM CI > 0 |
| F2 | Formula shortfall, Marker: residual CDM > 0, transplant CDM gain < 0 | residual 8.90 [3.66, 15.01]; gain -4.38 [-8.15, -1.09] | residual CI > 0; transplant-gain sign reported; interpretation subject to the dev diagnosis (s.6) |
| F3 | Docling formula-off (secondary): transplant fills the missing stage (share near 1) | share 0.99 [0.84, 1.18] | descriptive only |

Data-only arm (X-LROFTab) and MinerU standalone: values only, no comparison claims (user decision round 8b, 3).

## 6. Order of test work (each step needs the previous one clean)
1. Marker X-LRO test fresh model run (started 2026-11-21; model run only, no scoring) - scripts/phase2/run_transplant_test_marker_xlro.sh.
2. Dev-only diagnosis of the Marker X-F CDM drop (existing outputs only) - result appended to s.7/s.8 before any test scoring.
3. After user approval: Docling X-LRO test fresh run; assembly of all test transplant arms; gates (s.3); Docker scoring; analysis (s.4).

## 7. Bug-fix log (only bug fixes are allowed after the freeze)
| Date | Fix | Why it is a bug (not a method change) | Arms/splits affected | Evidence |
|---|---|---|---|---|
| 2026-11-21 | scripts/phase2/dup_nested_docling.py (backup *.bak_before_round8fix): the nested-duplicate INFO check printed a blank line ("  \| pages: ") on both dev X-LROFTab dirs | It only tested injected TEXT items (inj_ids.T) and printed only non-zero counters; X-LROFTab injects no text, so it examined nothing and said nothing. Fix: all counters printed incl. zeros + items examined per stage; the same nested-pair / md-duplication test applied to injected formulas, nested pairs counted for injected tables | info output only (not a gate, no score, no md changed) | T counters unchanged on the oracle arms of record (Marker dev all: injected_text_inside_figure=3 on 1 page, as before; Docling dev cached7/all: 0, as before). Dev X-LROFTab now: Docling and Marker each examined F 283, Tab 97: nested pairs 0, md duplicates 0 (logs/phase2/transplant/dev/nested_dup.txt) |
| 2026-11-21 | TEST-TIME GATE FIRING, gate fix 3: scripts/phase2/check_injection_marker.py `nz()` (backup *.bak_before_gatefix3). The test chain stopped at the injection gate: Marker X-F MALFORMED_TOTAL=5 (COLLATERAL_text_block_changed; all other gates 0). Cause of 4/5 (one page): the checker's html-tag stripper `<[^>]+>` also matched LaTeX inequality pairs ('...N<8M ...' then '... M>...') ACROSS display-math spans, so two reference spans byte-identical to spans of a replaced Marker Equation block failed the provenance substring test (the stripped stretch differs between the single span and the whole replaced block). Fix: strip only real HTML tags (known tag name + well-formed name[=value] attributes) | checker bug: the changed text IS the replaced Equation block's own output (byte-identical spans of F_replaced_pred_md, i.e. formula-stage output replaced as a whole by design); the harness output is unchanged | checker only; no md, score or harness change | old vs new checker on all 42 Marker check sets of record (dev oracle eq32 fresh/cached + dev cached, test oracle cached_v3, dev+test transplant): 41 counter lines byte-identical, only test X-F changes 5 -> 1 (logs/phase2/transplant/gatefix3/compare.txt); dev X-F 0; Marker mutation tests on dev, oracle and transplant dirs: every applicable fault 5/5, identical to the record (gatefix3/mutation_marker_*.txt). Residual: 1 item = mechanism A (s.8.3), pending user |
| 2026-11-21 | TEST-TIME GATE FIRING, gate fix 4 (user-approved option 1): KNOWN MARKER RENDERER COUPLING, WHITESPACE ONLY. scripts/phase2/check_injection_marker.py (backup *.bak_before_gatefix4): in F-region attribution, an arm display-math unit is aligned to a reference unit iff the reference unit is an UNREPLACED predicted formula (not inside any F_replaced_pred_md), the arm unit is not an injected formula, every indented reference line lost exactly k leading spaces and every other line is identical, and k (>=1) is the same for every such unit on the page; counted as info_gatefix4_dedent_units/pages | mechanism s.8.3: Marker's HTMLRenderer.extract_html applies textwrap.dedent to the whole page html; replacing predicted Equation blocks can raise the page's common margin, which Marker then strips from every line; the block's html is byte-identical before/after injection (harness untouched it). Evaluator: formula Edit_dist removes all spaces (data_preprocess.py:271 filter ' ', :300-301; used via match.py:560, cal_metric.py:371); CDM collapses whitespace on its normal path (latex2bbox_color.py:593 newline->space, tokenize_latex.py:125 _collapse_ws) - caveat: if KaTeX tokenization fails, the fallback (latex2bbox_color.py:599-602) keeps the raw string and split(' ') at :617 would keep empty tokens for doubled spaces | checker only; no md, score or harness change | old (fix 3) vs new on all 42 Marker check sets of record: 41 counter lines byte-identical, only test X-F 1 -> 0 (allowance fired on 1 unit / 1 page; 0 elsewhere) (logs/phase2/transplant/gatefix4/compare.txt); dev X-F 0; Marker mutation tests dev oracle + transplant dirs identical to the record (every applicable fault 5/5); rule unit-tested (accepts uniform k on all indented lines; rejects partial, extra-space, content, trailing-ws changes) |

## 8. Notes

### 8.1 Marker X-F CDM drop: dev diagnosis (2026-11-21; existing outputs only; scripts/phase2/diag_marker_xf_dev.py, diag_marker_xf_inside_dev.py;
logs/phase2/transplant/dev/diag_marker_xf*.txt)
Verdict: the drop is REAL (MinerU's formula output), not a harness bug. No code change; the frozen protocol stands.
- Accounting (Marker display-math spans in the md, 251 dev pages): baseline 296 = 79 kept + 217 replaced (inside 144 Marker Equation blocks
  matched to 144 MinerU formulas) + 0 lost; X-F 223 = 79 kept + 144 injected + 0 added. Every replaced Marker block contains exactly one MinerU
  display formula (143/144; 1 block contains 3) and 0-1 MinerU inline formulas; only 2 of the 139 unmatched MinerU formulas lie inside a replaced
  block. The harness re-derivation of the one-to-one IoU match reproduces F_matched (144/144).
- Rule (b) holds: 227/251 pages identical outside display math; the other 24 are identical after removing the replaced Marker Equation blocks'
  whole rendered markdown (1,383 non-math characters that Marker's Equation html carries = F-stage output, replaced as a whole by design,
  same rule as the GT oracle S-F). Unexplained collateral: 0 pages.
- Evaluator view (439 GT display formulas; keyed by page + GT latex; the evaluator's gt_idx is renumbered between runs, 92/439, so it is not
  a usable key): Marker kept identical 180 (0.0); MinerU replaced Marker 103: better 11 (+1.08 summed CDM), same 74, worse 18 (-3.30);
  re-matched to other content 156: baseline pred inside a replaced Marker block 94 (-26.02), elsewhere 62 (+0.97). Total -27.26 summed =
  -6.21 per-sample-average points (the reported formula CDM is the PAGE average: 82.26 -> 77.88 = -4.38).
- Mechanism: 82 of the 94 losers come from Marker Equation blocks that Marker renders as >= 2 separate display equations (up to 9) and the
  GT annotates as separate equations, where MinerU has ONE display-formula box (one LaTeX) for the region; replacing the block leaves one formula
  for several GT equations (-24.91 of -27.26; 19 pages; top 3 pages = 85.7% of that loss). On those 82 GT formulas: Marker baseline mean CDM
  94.8, Marker X-F 64.5, MinerU standalone 65.1 -> the transplant reproduces MinerU's own score there; the oracle S-F does not show this
  (largest replaced block 3 spans; in-block loss -1.36).
- Consequence for test: F2 (Marker formula shortfall) is checked as pre-registered; the sign of the Marker transplant gain is read as
  "MinerU's formula stage groups multi-equation regions into one formula, which costs CDM against Marker's split output", and its
  concentration on few pages means a wide test CI is expected. A many-to-one transplant variant would be a METHOD change and is not made.

### 8.2 Test chain (user approval 2026-11-21; no method change)
scripts/phase2/run_transplant_test.sh = run_transplant_dev.sh with dev -> test labels/caches, started 2026-11-21 08:43 and waiting for the
Marker X-LRO model run to exit (strictly sequential: Docling X-LRO fresh -> assemblies -> gates -> Docker scoring -> analysis). Differences
from the dev driver are only the ones s.3 already fixes: mutation tests not re-run (dev-only, s.3.4); crash cap 28 on both fresh runs;
equivalence required on pages ok in both (differ 0); test references with post-injection sidecars (Marker cached_v3/baseline, Docling
cached_C/baseline (item tree), Docling formula-on v2 fresh/baseline); --show 0 / --counts-only everywhere. Reporting tools added AFTER the
freeze, both read-only and aggregate-only: scripts/phase2/round8_claims.py (applies the s.5 criteria to the analysis CSVs; reproduces every
s.5 dev number on the dev CSVs) and SPLIT=test support in diag_marker_xf_dev.py (dev output byte-identical to logs/phase2/transplant/dev/
diag_marker_xf.txt after the change; backup *.bak_before_split).

### 8.3 Marker X-F test gate, mechanism A (1 item, 1 page) - RESOLVED by gate fix 4 (user option 1, 2026-11-21)
An UNREPLACED predicted Marker Equation (multi-line LaTeX array) differs from the baseline only by one leading space removed from each continuation
line. Evidence (that page re-rendered from cache/marker/test/P, no model run, md byte-identical to the record in both arms): the block's html is
byte-identical before and after injection in both arms (8/8 Equation blocks identical pre-injection; 0 non-placeholder blocks changed by injection) ->
the harness did not touch it. The change happens in Marker's renderer: HTMLRenderer.extract_html wraps the WHOLE page html in a template and applies
textwrap.dedent; in the baseline the replaced Equation blocks contribute unindented lines (common margin 0); with them replaced by empty
placeholders the common margin becomes 1 space and Marker strips it from every line of the page (template indentation 12/16/20 -> 11/15/19).
Across all Marker F arms (dev+test, oracle+transplant) this is the only unreplaced predicted formula whose raw text changed (test X-F 1 of 533;
dev X-F 0/79; oracle S-F test 0/805, dev 0/159). Not harness damage, but also not formula-stage output: a page-global whitespace side effect of
Marker's own renderer, triggered by the F replacement.
