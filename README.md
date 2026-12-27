# Which Stage Breaks? Oracle ablation of modular document parsing pipelines: code, harness and per-page scores

Code release for the paper "Which Stage Breaks? Oracle Ablation of Modular Document Parsing Pipelines" (Karthik Lokendhar Reddy Abba).
License: GPL-3.0-or-later (`LICENSE`); third-party components: `THIRD_PARTY.md`; changes between releases: `CHANGELOG.md`.

**Paper:** "Which Stage Breaks? Oracle Ablation of Modular Document Parsing Pipelines", Karthik Lokendhar Reddy Abba. Manuscript under review.

## Key findings
For three open-source parsers (MinerU, Docling, Marker), one stage at a time is replaced with OmniDocBench ground truth and 1,400 held-out pages are scored with paired bootstrap confidence intervals:
- The largest single-stage gain lies in a different stage for each tool, robustly only for MinerU: tables for MinerU; layout and reading order for Marker (narrowly ahead of tables, not robust to document clustering, on a baseline below its published score); and formulas for Docling, whose default configuration has no formula recognition (with it on, the formula oracle gains about as much as MinerU's).
- Tables are a major cost for all three (+16.5 to +29.6 TEDS), while perfect text on matched regions (a lower bound on text recognition's cost) improves text edit distance by at most 4.2 points alone and 7.3 with every other stage perfect.
- Transplanted real components rank stages as the oracle does on 5 of 6 stage pairs, two of them through formula-off Docling's missing formula stage; MinerU's formulas do not help formula-on Docling, and the one reversal coincides with stage-specific transfer rates.
- OmniDocBench's evaluator couples or omits its metrics in five ways (one tentative), which can credit the wrong stage; the paper recommends per-metric reporting.

## What this contains
- `scripts/phase2/`: the ground-truth (GT) injection harnesses for MinerU 3.4.0 (pipeline backend; harness v7, see `CHANGELOG.md`), Docling 2.149.0 (standard pipeline,
  default config) and Marker 1.8.2 (`use_llm` off); the gate checkers (injection correctness, layout invariant, nested duplicates), the
  checker mutation tests, the transplant harness, and the shell drivers exactly as they were run.
- `scripts/ijdar/`: revision analyses (paragraph-merge subset, appended-`\tag` removal, text-matching threshold sensitivity) and their drivers.
- `scripts/infer/`: baseline inference runners (direct page images as input, short-name staging).
- `scripts/eval_run.py`, `scripts/cdm_cache_main.py`: the wrapper around the official OmniDocBench evaluator (called unmodified) and its CDM
  result cache; `docker/cdm/`: the Dockerfile of the evaluator image used for CDM (evaluator stack only, no parsing tools).
- `scripts/bootstrap_gains.py`, `scripts/robust_bootstrap.py`, `scripts/round9_analyses.py`, `scripts/transplant_analysis.py`: paired page
  bootstrap, document-clustered bootstrap, interaction and transplant analyses.
- `locks/`: hash-pinned package locks per tool environment, and `locks/weights/*.sha256` (model weight files with sha256 and official source).
- `splits/`: the dev (251 pages) / test (1,400 pages) split and helper page lists, keyed by page pseudonyms (see below).
- `results/runs/<label>/result/`: the official OmniDocBench evaluator's score files for every arm the paper reports (baselines, oracle arms,
  leave-one-out arms, IoU- and text-matching-threshold sensitivity arms, the appended-`\tag` removal check, transplants, the ground-truth
  reading-order floor): metric summaries (`*metric_result.json`) and
  per-page / per-sample / per-table scores (`*per_page_edit.json`, `*per_sample_CDM.json`, `*per_table_TEDS.json`). Numbers only.
- `results/page_status/`: per-page success status of each arm (used for the paired common page set); `results/*.csv`: the bootstrap,
  interaction, document-cluster, IoU- and text-matching-threshold sensitivity and transplant tables behind the paper's numbers.
  MinerU's oracle results of record are `results/bootstrap_{test,dev}_mineru_mz.csv` (harness v7; they supersede the v6 files of release 1.0.0).
  `python scripts/rederive_bootstrap.py <dir>` recomputes every bootstrap CSV of record (`scripts/bootstrap_record.json`) from these files
  and byte-compares it with the released CSV. `results/page_status/gate_excl_test_mineru_tcov.txt` lists the one MinerU test page excluded
  from the text-threshold comparison (it failed the injection gate at coverage 0.3).
- `results/runs.csv`: the complete run log (tool, version, settings, split, scores, wall time, failures; for oracle arms the
  dropped ground-truth items (`dropped_gt_items`) and items lost to the tool's layout labels or clean-up (`lost_to_layout_label`) per arm).
  It also lists smoke, invalid and superseded runs, not all of them marked in `notes`: the arms of record are the labels in
  `scripts/bootstrap_record.json`.
- `results/runs_flags.csv`: one status per row of `results/runs.csv`, with the rule that assigned it (`reason`), the replacing run
  (`superseded_by`), what uses it (`used_in`) and a plain-language note for non-record rows (`review_note`). Statuses: `record` (a run behind a
  reported number), `superseded` (replaced by a later run, named in `superseded_by`), `invalid` (a known bug; replaced), `check` (a
  verification or sanity run, not a result), `smoke` (3-page pipeline test), `replication` (the original MinerU replication run; its re-run is
  of record). Every run the paper cites is `record`.
- `docs/round8_frozen.md`: the frozen transplant protocol, including the pre-registered test claims (its Section 5). It was first committed at
  01:15 on 21 November 2026, when the first test transplant model run started and 17.6 hours before any test transplant arm was scored;
  later commits only appended bug-fix entries (Section 7) and notes (Section 8), and the claims did not change.
- `logs/ijdar/review/loo_lro_fresh_vs_cached.txt` and `results/runs/test_mineru_LOO-LRO_mz_cachedCHECK/`: the MinerU LOO-LRO arm assembled
  from the cache, scored to show that its 7 pages differing from the fresh run of record leave every per-page score unchanged.
- `logs/`: the gate logs of record (aggregate counts only): injection-correctness, layout-invariant, nested-duplicate and fresh-vs-cached
  checks of the test arms for each tool (`logs/phase2/test_v7/` MinerU, `logs/phase2/docling/test_B/` and `.../items_recheck/` Docling,
  `logs/phase2/marker/test_v3b/` Marker), the transplant arms (`logs/phase2/transplant/test/`) and the text-matching threshold runs
  (`logs/ijdar/tcov/test/`), plus the checker mutation tests on dev copies (`logs/phase2/mineru_mz/dev/mutation.log`, `logs/phase2/mutation/`).

## What it does NOT contain
OmniDocBench images, annotations or ground-truth text; tool predictions (markdown); caches; model weights; any parsing tool. Download the official dataset and install the tools from PyPI with the hash-pinned locks (`REPRODUCE.md`).

## Page identifiers
Split files and score files list pseudonyms `pg_<sha256(page file name)[:16]><ext>` instead of OmniDocBench page file names
(`release_ids_manifest.json` lists the affected files). After downloading the official dataset, `python scripts/page_ids.py restore --omnidocbench <path>/OmniDocBench.json` maps them back.
Source documents are pseudonymized the same way: `results/page_docs.csv` maps each page to `doc_<sha256(document stem)[:16]>`, where the
document stem is the page file name without its extension, trailing page index and `.pdf` suffix. The file also gives the stem's sorted
rank, which keeps the cluster bootstrap's resampling order. The document-clustered bootstrap (`robust_bootstrap.py`) and the document-overlap
analyses (`round9_analyses.py`) use it when page names are pseudonyms, so they reproduce the paper's cluster CIs without `restore`.
(`round9_analyses.py` also reads page languages from the official `data/OmniDocBench/OmniDocBench.json`.) `rederive_bootstrap.py` and both
scripts give identical results with pseudonyms and with restored names.

## Reproduction
`REPRODUCE.md`: evaluator and CDM image, dataset, environments, weights, baselines, oracle arms, transplants, scoring and bootstrap.
Regenerating all test arms took about 90 hours of wall-clock time on one 10-core arm64 CPU machine (about half of it for Marker).

## How to cite
If you use this code or these scores, please cite the paper:
```bibtex
@unpublished{abba2026whichstage,
  title  = {Which Stage Breaks? Oracle Ablation of Modular Document Parsing Pipelines},
  author = {Abba, Karthik Lokendhar Reddy},
  year   = {2026},
  note   = {Manuscript under review}
}
```
GitHub's "Cite this repository" button uses `CITATION.cff`.
