# Reproduction

All commands run from the repository root. Paths are repository-relative; shell drivers locate the root from their own position
(override with `REPO_ROOT=...`). Measured on macOS arm64 (10 CPU cores, 16 GB), CPU only, Python 3.11; the evaluator runs in Docker (Linux).

## 1. Official evaluator (pinned) and CDM image
```
git clone https://github.com/opendatalab/OmniDocBench.git vendor/OmniDocBench
git -C vendor/OmniDocBench checkout 0604d9843f1dfa3a292bd5f253ae83a1ba47cd24     # OmniDocBench v1.7 release (evaluator code unchanged since v1.6)
docker build -t omnidocbench-eval-local docker/cdm                                 # Ubuntu 22.04 (digest-pinned), ImageMagick 7, TeX Live 2025
```
`scripts/eval_run.py --docker` uses `DOCKER_HOST` from the environment (default: `unix://$HOME/.docker/run/docker.sock`).

## 2. Dataset (official, pinned) and page names
```
python3.11 -I scripts/download_omnidocbench.py data/OmniDocBench     # HF opendatalab/OmniDocBench, revision aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec
python3.11 scripts/page_ids.py check   --omnidocbench data/OmniDocBench/OmniDocBench.json
python3.11 scripts/page_ids.py restore --omnidocbench data/OmniDocBench/OmniDocBench.json   # pseudonyms -> page names (splits, per-page files)
```
The dev/test split (`splits/dev.txt` 251 pages, `splits/test.txt` 1400) is also re-creatable with `scripts/make_split.py` (deterministic,
stratified by data_source). The dataset (OmniDocBench v1.6 full set, 1,651 pages) is not redistributed here; its terms (dataset card, "Copyright Statement"): research use only, not commercial.

## 3. Environments (one virtualenv per tool, Python 3.11, all packages from PyPI, hash-pinned)
```
python3.11 -m venv envs/<name> && envs/<name>/bin/pip install --require-hashes --no-deps -r locks/<name>.lock
```
for `<name>` in `eval`, `docling`, `mineru`, `marker` (and `json2md` for the GT-render check). Tool configs: MinerU `-b pipeline`; Docling
`DocumentConverter()` standard pipeline, default config (formula enrichment off; `--formula` = second config); Marker `PdfConverter`, `use_llm` off.
No tool is bundled in this repository or in the Docker image.

## 4. Model weights (not redistributed; official sources only)
`locks/weights/<tool>.sha256` lists every file with its sha256 and source (`repo=<HF repo> rev=<commit>` or `host=`): Docling
(HF docling-project; RapidOCR ONNX from ModelScope RapidAI/RapidOCR v3.10.0), MinerU (HF opendatalab/PDF-Extract-Kit-1.0), Marker
(models.datalab.to via `scripts/fetch_surya.py`). Download each file to the listed path, then verify: `shasum -a 256 -c <(cut -d' ' -f1,3 locks/weights/<tool>.sha256 | sed 's/ /  /')`.
MinerU config (written by hand; MinerU's own downloader fetches a template from a third-party CDN and was not used):
```
python3 -c "import json,os; json.dump({'config_version':'1.3.0','models-dir':{'pipeline':os.path.abspath('models/mineru/PDF-Extract-Kit-1.0'),'vlm':''},'model-source':'local'}, open('models/mineru/mineru.json','w'))"
```
Marker: `training_args.bin` (a pickle never read by the loader) was replaced by a 0-byte placeholder.

## 5. Baselines (direct page images as input, CPU)
`scripts/infer/run_{mineru,docling,marker}.py <split> <out_dir>` (short-name staging via `splits/short_names.csv`; per-page log `<out>/_pages.csv`),
scored with `envs/eval/bin/python scripts/eval_run.py ... --cdm --docker`. Full-set replication driver: `scripts/run_full_replication.sh`,
CDM gate: `scripts/run_cdm_gate.sh`.

## 6. Oracle arms: the drivers exactly as they were run
Later drivers reuse the base passes (Pass P = predicted layout, Pass G = GT layout) and model-call caches produced by earlier drivers of the same
chain; earlier drivers also contain steps that were superseded. No consolidated
single-command driver is provided (it would be untested code). Every driver stops before scoring if a gate is non-zero.
| Tool / split | Chain (in order, `scripts/phase2/`) | Bootstrap CSV of record |
|---|---|---|
| MinerU test | `run_mineru_test_oracle.sh` → `run_mineru_test_oracle_v5.sh` → `run_mineru_test_oracle_v6.sh` → `run_mineru_test_oracle_v7.sh` (paragraph-merge freeze; fresh LOO-LRO) | `bootstrap_test_mineru_mz.csv` |
| MinerU dev | `run_mineru_equiv.sh` → `run_mineru_dev_oracle.sh` → `_v2` → `run_injection_check.sh` (re-run after each fix) → `_v3` → `_v4` → `run_mineru_dev_freeze.sh` → `run_mineru_dev_mergefreeze.sh` | `bootstrap_dev_mineru_mz.csv` |
| Docling test (default) | `run_docling_test_oracle.sh` → `run_docling_test_oracle_B.sh` (`_v2` was never run) | `bootstrap_test_docling.csv` |
| Docling dev (default) | steps A–E: `run_docling_dev_equiv.sh` (A) → `run_docling_dev_equiv_B.sh` (B) → `run_docling_dev_C.sh` → `run_docling_dev_D.sh` → `run_docling_dev_oracle.sh` (E); then `run_docling_dev_fix_d1.sh` → `run_docling_dev_optionB.sh` → `run_docling_layout_items_recheck.sh` | `bootstrap_dev_docling_B.csv` |
| Docling dev (formula on) | `run_docling_dev_formula.sh` / `run_docling_dev_formula_v2.sh`; the `all` arm is the formula-off `all` output (identical by construction: formulas are GT-injected after conversion) | `bootstrap_dev_doclingF.csv` |
| Marker test | `run_marker_test_oracle.sh` → `run_marker_test_oracle_v3.sh` → `run_marker_test_oracle_v3b.sh` | `bootstrap_test_marker.csv` |
| Marker dev | `run_marker_dev_build.sh` → `run_marker_dev_build_v2.sh` → `run_marker_dev_gatefix2.sh` | (dev all-oracle ceiling check only) |
Layout-invariant checks across tools: `run_layout_invariant.sh`. Checker mutation tests: `scripts/phase2/mutation_tests.py --tool mineru|docling|marker`.
Scoring: `scripts/eval_run.py --cdm --docker --cdm-cache <dir>` (CDM result cache; verified byte-identical to fresh scoring).
Bootstrap: `scripts/bootstrap_gains.py` (paired page bootstrap, seed 20261111; the reported CIs use `--B 10000`, see `scripts/regen_bootstraps.py`); page status is exported with `scripts/export_page_status.py`. Document-clustered bootstrap, interaction CIs and stage-ranking differences: `scripts/robust_bootstrap.py`; interaction / document-disjoint / text-share analyses: `scripts/round9_analyses.py`.
Transplants of MinerU components into Marker and Docling: `run_transplant_dev.sh` (dev) and `run_transplant_test.sh` (test; Marker's layout transplant model run: `run_transplant_test_marker_xlro.sh`), analysed with `scripts/transplant_analysis.py`. IoU-threshold sensitivity: `run_iou_sensitivity.sh` → `run_iou_sensitivity_score.sh`. Docling formula-on baseline and formula oracle (dev and test): `run_docling_formula_c.sh`.
Revision analyses (`scripts/ijdar/`): text-oracle gains on pages without paragraph-merge differences `para_merge_subset.py`; MinerU's appended `\tag` removed from injected formulas `strip_native_tags.py` → `run_tagstrip_score.sh` (`ijdar_tagstrip_{dev,test}.csv`); text-matching threshold sensitivity at coverage 0.3 / 0.5 / 0.7, assembly only, `ORACLE_TCOV_THR` in all three harnesses: `run_tcov_sensitivity.sh` (`SPLIT=dev|test`) → `run_tcov_test_score.sh` (test scoring with the gate exclusion, `--exclude-pages`) (`ijdar_tcov_{dev,test}_<tool>.csv`, reachable shares `ijdar_tcov_reachable.csv`).

## 7. Known limits of this reproduction path
- Timings are CPU-only and were not measured under controlled conditions; no speed claims are made from them.
- Some outputs depend on batch composition (MinerU) and a few pages are not bitwise reproducible run-to-run (counts in the paper / run log).
- PyMuPDF (AGPL) was used only for a development input-format test (`run_marker.py --pdf`, PDFs made by the official
  `tools/image_to_pdf.py`); it is not needed for any reported number and is not pinned here.
