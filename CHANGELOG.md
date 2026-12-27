# Changelog

## 1.1.5 (2026-12-27)
- Added `docs/round8_frozen.md` (frozen transplant protocol with the pre-registered claims) and the fresh-vs-cached score check of MinerU's LOO-LRO arm (cache-assembled arm scored; per-page scores identical to the fresh arm of record). `results/runs.csv` and `results/runs_flags.csv` gain that check run (status `record`, cited in the paper). No other code or results changed.

## 1.1.4 (2026-12-27)
- Added `results/runs_flags.csv`: the status of every run in `results/runs.csv` (record, superseded, invalid, check, smoke, replication), with the replacing run, where it is used and a note for non-record rows. No code or results changed.

## 1.1.3 (2026-12-27)
- Added the run log (`results/runs.csv`, including per-arm dropped and lost ground-truth counts) and the gate logs of record (`logs/`: test-arm injection, layout-invariant, nested-duplicate and equivalence checks for all three tools, transplants and the text-matching threshold runs; checker mutation tests). Aggregate counts only; the release builder refuses any log that names a page or carries an absolute path. No code or results changed.

## 1.1.2 (2026-12-27)
- README: removed the arXiv placeholders; the paper is cited as a manuscript under review (title and author). CITATION.cff: version bump and a preferred citation for the paper (manuscript under review). No code or results changed.

## 1.1.1 (2026-12-18)
- Added document pseudonyms (`results/page_docs.csv`, same hashing scheme as the page pseudonyms) so `robust_bootstrap.py` and
  `round9_analyses.py` reproduce the paper's document-clustered CIs and document-overlap analyses directly on the pseudonymized files
  (previously they needed `page_ids.py restore`). No results changed.

## 1.1.0 (2026-12-10)
Matches the revised paper version (MinerU harness v7).
- **MinerU harness v7 (bug fix):** MinerU's cross-block paragraph merges are now frozen to the no-oracle reference, like its other
  text-dependent layout decisions; injected ground-truth text is exempt from MinerU's dehyphenation at line joins. The layout-invariant gate
  covers paragraph merges (`check_layout_invariant.py --gate-para-merge`) and the mutation tests gained a flipped-merge fault. The MinerU arms
  with text ground truth (S-T, LOO-LRO, all, LOO-F, LOO-Tab) were re-assembled (LOO-LRO re-run) and re-scored: new score files
  `results/runs/{test,dev}_mineru_<arm>_mz/`, bootstrap CSVs `results/bootstrap_{test,dev}_mineru_mz.csv`. These supersede the v6 files
  (`bootstrap_*_mineru_v6.csv` / `_fz.csv`, `*_v6` / `*_fz` runs), which are no longer shipped. Other MinerU arms are unchanged.
- **New sensitivity checks:** text-matching threshold (coverage 0.3 / 0.7, all three tools, dev and test; `results/ijdar_tcov_*.csv`) and
  removal of MinerU's appended `\tag` (`results/ijdar_tagstrip_*.csv`), with their score files, page status and drivers (`scripts/ijdar/`).
- Regenerated derived tables from the v7 MinerU results: interaction CIs, document-cluster bootstrap, stage-ranking differences, and the
  interaction / document-disjoint / text-share analyses (`results/round9_*.csv`). Added `results/ijdar_para_merge_subset_{dev,test}.csv`.
- `scripts/bootstrap_record.json` lists every bootstrap CSV of record (now 15); `rederive_bootstrap.py` passes gate exclusions (`exclude`).

## 1.0.0 (2026-11-27)
First public release.
