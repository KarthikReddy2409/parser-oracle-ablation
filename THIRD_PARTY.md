# Third-party components (not redistributed here)

This repository contains only the author's own code (GPL-3.0-or-later) plus numeric results. Every tool, library, dataset and model below is
installed or downloaded by the user from its official source; none is bundled in this repository or in `docker/cdm` (evaluator stack only).
Package licenses below are read from each installed package's metadata (`License-Expression`, `License` or license classifiers); check
the package itself for the authoritative text.

## Parsing tools and evaluator

| Component | Version | License | Notes |
|---|---|---|---|
| MinerU (`mineru`) | 3.4.0 | MinerU Open Source License = Apache-2.0 plus additional terms | Additional terms: a separate commercial license above stated MAU / revenue thresholds; online services based on MinerU must state that MinerU is used. The harness imports it; no MinerU code is copied; MinerU is not bundled. |
| Docling (`docling`) | 2.149.0 | MIT | Imported; not bundled. |
| Marker (`marker-pdf`) / Surya (`surya-ocr`) | 1.8.2 / 0.14.7 | GPL-3.0-or-later | Imported; not bundled. |
| OmniDocBench evaluation code | commit 0604d9843f1dfa3a292bd5f253ae83a1ba47cd24 | Apache-2.0 | Cloned by the user (`REPRODUCE.md` s.1); called unmodified. |

## Dataset

OmniDocBench (HF `opendatalab/OmniDocBench`, revision aa1ee96d106dbe53d0ae59474d75c6e6d9b53fec). Not redistributed. The dataset card and
the official repository README carry this statement (verbatim): "The PDFs are collected from public online channels and community user
contributions. Content that is not allowed for distribution has been removed. The dataset is for research purposes only and not for
commercial use. If there are any copyright concerns, please contact OpenDataLab@pjlab.org.cn." This repository contains no images,
annotations, GT text or tool predictions; per-page scores are keyed by pseudonyms (`scripts/page_ids.py`).

## Model weights (not redistributed; license = see each source's model card)

| Source | Revision / host | Files |
|---|---|---|
| HF docling-project/CodeFormulaV2 | ecedbe111d15c2dc60bfd4a823cbe80127b58af4 | 13 (docling.sha256) |
| HF docling-project/docling-layout-heron | 8f39ad3c0b4c58e9c2d2c84a38465abf757272d8 | 6 (docling.sha256) |
| HF docling-project/docling-layout-heron-onnx | 40bde044036bb181c130ddf6c51792187268748f | 5 (docling.sha256) |
| HF docling-project/docling-models | fc0f2d45e2218ea24bce5045f58a389aed16dc23 | 8 (docling.sha256) |
| https://models.datalab.to | - | 33 (marker.sha256) |
| HF opendatalab/PDF-Extract-Kit-1.0 | ed6b654c018d742e65a17671e379c5e6ecc87ec9 | 40 (mineru.sha256) |
| HF PaddlePaddle/PP-DocBlockLayout | f270657da59d956ab69ffc2c4722fe1f557bf17b | 6 (paddle.sha256) |
| HF PaddlePaddle/PP-DocLayout_plus-L | aa52b8528c84f9b1a34ac3a88fe0e576edb9d11d | 6 (paddle.sha256) |
| HF PaddlePaddle/PP-FormulaNet_plus-L | 0809597a77f735bfb35354edb632f2e6dff606f3 | 6 (paddle.sha256) |
| HF PaddlePaddle/PP-LCNet_x1_0_table_cls | 2fa6323e7dab88fa883081db1460995f46af2922 | 6 (paddle.sha256) |
| HF PaddlePaddle/PP-LCNet_x1_0_textline_ori | cd237a44b0e359d4fe38310a416203cf7403faa5 | 6 (paddle.sha256) |
| HF PaddlePaddle/PP-OCRv5_server_det | ca867c897ecbca8873081573a802ad70d499cb94 | 6 (paddle.sha256) |
| HF PaddlePaddle/PP-OCRv5_server_rec | b26c3587fda8da3c8ec0ce357214b4d661ff1558 | 6 (paddle.sha256) |
| HF PaddlePaddle/RT-DETR-L_wired_table_cell_det | e2bd53c06b3a815d86acbf5c6779dada58819cfe | 6 (paddle.sha256) |
| HF PaddlePaddle/RT-DETR-L_wireless_table_cell_det | 25ca86356a601c877476bb0dcc5fd09153d9d64d | 6 (paddle.sha256) |
| HF PaddlePaddle/SLANeXt_wired | 763069fcda6a065f2171753205a32bf899a88d15 | 6 (paddle.sha256) |
| HF PaddlePaddle/SLANet_plus | bae6e5f8c3c4e7da0c0b7639fdf3228fe76184e2 | 6 (paddle.sha256) |

## Python packages: `locks/eval.lock` (62 packages)

| Package | Version | License (metadata) |
|---|---|---|
| aiohappyeyeballs | 2.7.1 | PSF-2.0 |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT |
| aiosignal | 1.4.0 | Apache 2.0 |
| anyio | 4.16.0 | MIT |
| apted | 1.0.3 | MIT |
| attrs | 26.1.0 | MIT |
| beautifulsoup4 | 4.11.1 | MIT |
| certifi | 2026.10.23 | MPL-2.0 |
| charset-normalizer | 3.5.2 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| cloudpickle | 3.1.2 | BSD-3-Clause |
| contourpy | 1.3.2 | BSD 3-Clause License |
| cycler | 0.12.1 | Copyright (c) 2015, matplotlib project |
| datasets | 3.2.0 | Apache 2.0 |
| dill | 0.3.8 | BSD-3-Clause |
| evaluate | 0.4.3 | Apache 2.0 |
| filelock | 4.2.10 | MIT |
| fonttools | 4.68.0 | MIT |
| frozenlist | 1.8.0 | Apache-2.0 |
| fsspec | 2024.9.0 | BSD 3-Clause License |
| func_timeout | 4.3.5 | LGPLv2 |
| h11 | 0.16.0 | MIT |
| hf-xet | 1.8.0 | Apache-2.0 |
| httpcore2 | 2.16.0 | BSD-3-Clause |
| httpx2 | 2.16.0 | BSD-3-Clause |
| huggingface_hub | 2.4.0 | Apache-2.0 |
| idna | 3.20 | BSD-3-Clause |
| joblib | 1.6.0 | BSD-3-Clause |
| kiwisolver | 1.5.1 | ========================= |
| Levenshtein | 0.25.1 | GPL |
| loguru | 0.7.2 | MIT license |
| lxml | 4.9.1 | BSD |
| matplotlib | 3.7.5 | PSF |
| multidict | 7.2.1 | Apache-2.0 |
| multiprocess | 0.70.16 | BSD-3-Clause |
| nltk | 3.9.1 | Apache License, Version 2.0 |
| numpy | 1.24.4 | BSD-3-Clause |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pandas | 2.0.3 | BSD 3-Clause License |
| pillow | 10.4.0 | HPND |
| pip | 25.1.1 | MIT |
| propcache | 0.5.4 | Apache-2.0 |
| pyarrow | 18.1.0 | Apache Software License |
| pylatexenc | 2.10 | MIT |
| pyparsing | 3.3.3 | MIT |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| pytz | 2026.6 | MIT |
| PyYAML | 6.0.2 | MIT |
| RapidFuzz | 3.14.6 | MIT |
| regex | 2026.11.9 | Apache-2.0 AND CNRI-Python |
| requests | 2.34.2 | Apache-2.0 |
| scipy | 1.10.1 | Copyright (c) 2001-2002 Enthought, Inc. 2003-2022, SciPy Developers. |
| setuptools | 80.9.0 | MIT |
| soupsieve | 4.0.1 | MIT |
| tabulate | 0.9.0 | MIT |
| tqdm | 4.67.1 | MPL-2.0 AND MIT |
| truststore | 0.10.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| xxhash | 4.1.0 | BSD-2-Clause |
| yarl | 1.25.1 | Apache-2.0 |

## Python packages: `locks/docling.lock` (107 packages)

| Package | Version | License (metadata) |
|---|---|---|
| accelerate | 1.15.0 | Apache |
| annotated-doc | 0.0.5 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| beautifulsoup4 | 4.15.0 | MIT License |
| certifi | 2026.10.23 | MPL-2.0 |
| charset-normalizer | 3.5.2 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| colorlog | 6.12.0 | MIT License |
| defusedxml | 0.7.1 | PSFL |
| dill | 0.4.1 | BSD-3-Clause |
| doclang | 0.9.0 | Apache-2.0 |
| docling-core | 2.106.0 | MIT |
| docling-ibm-models | 4.0.4 | MIT |
| docling-parse | 7.25.0 | MIT |
| docling-slim | 2.149.0 | MIT |
| docling | 2.149.0 | MIT |
| et_xmlfile | 2.0.0 | MIT |
| Faker | 40.52.0 | MIT License |
| filelock | 4.2.10 | MIT |
| filetype | 1.2.0 | MIT |
| flatbuffers | 25.12.19 | Apache 2.0 |
| fsspec | 2026.9.0 | BSD-3-Clause |
| h11 | 0.16.0 | MIT |
| hf-xet | 1.8.0 | Apache-2.0 |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.28.1 | BSD-3-Clause |
| huggingface_hub | 1.33.0 | Apache-2.0 |
| idna | 3.20 | BSD-3-Clause |
| Jinja2 | 3.1.6 | BSD License |
| jsonref | 1.1.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| jsonschema | 4.26.0 | MIT |
| langcodes | 3.5.1 | MIT License |
| latex2mathml | 3.81.1 | MIT |
| lxml | 6.1.3 | BSD-3-Clause |
| mail-parser | 4.10.0 | Apache-2.0 |
| markdown-it-py | 4.2.0 | MIT License |
| marko | 2.2.5 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT License |
| mpire | 2.10.2 | MIT |
| mpmath | 1.3.0 | BSD |
| multiprocess | 0.70.19 | BSD-3-Clause |
| networkx | 3.6.1 | BSD-3-Clause |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| olefile | 0.47 | BSD |
| omegaconf | 2.4.0 | BSD License |
| onnxruntime | 1.31.1 | MIT License |
| opencv-python-headless | 5.0.0.93 | Apache 2.0 |
| openpyxl | 3.1.5 | MIT |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.1.1 | BSD-3-Clause |
| pillow | 13.0.0 | MIT-CMU |
| pip | 25.1.1 | MIT |
| pluggy | 1.7.0 | MIT |
| polyfactory | 3.5.0 | MIT |
| protobuf | 7.36.2 | 3-Clause BSD License |
| psutil | 7.2.2 | BSD-3-Clause |
| pyclipper | 1.4.0 | MIT |
| pydantic-settings | 2.16.2 | MIT |
| pydantic | 2.14.3 | MIT |
| pydantic_core | 2.50.4 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| pylatexenc | 2.11 | MIT |
| pypdfium2 | 5.15.2 | BSD-3-Clause, Apache-2.0, dependency licenses |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-docx | 1.2.0 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-oxmsg | 0.0.2 | MIT |
| python-pptx | 1.0.2 | MIT |
| PyYAML | 6.0.3 | MIT |
| rapidocr | 3.10.0 | Apache-2.0 |
| referencing | 0.37.0 | MIT |
| regex | 2026.11.9 | Apache-2.0 AND CNRI-Python |
| requests | 2.34.2 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| rtree | 1.4.1 | MIT |
| safetensors | 0.8.0 | Apache Software License |
| scipy | 1.17.1 | Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers. |
| semchunk | 3.2.5 | MIT |
| setuptools | 80.9.0 | MIT |
| shapely | 2.2.0 | BSD-3-Clause |
| shellingham | 1.5.4 | ISC License |
| six | 1.17.0 | MIT |
| soupsieve | 4.0.1 | MIT |
| sympy | 1.14.0 | BSD |
| tabulate | 0.10.0 | MIT |
| tokenizers | 0.23.3 | Apache Software License |
| torch | 2.15.0 | not stated in metadata |
| torchvision | 0.29.2 | BSD |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| transformers | 5.22.2 | Apache 2.0 License |
| tree-sitter-c | 0.24.2 | MIT |
| tree-sitter-javascript | 0.25.0 | MIT |
| tree-sitter-python | 0.25.0 | MIT |
| tree-sitter-typescript | 0.23.2 | MIT |
| tree-sitter | 0.26.1 | MIT License |
| typer | 0.27.3 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| websockets | 17.4 | BSD-3-Clause |
| xlsxwriter | 3.3.1 | BSD-2-Clause |

## Python packages: `locks/mineru.lock` (89 packages)

| Package | Version | License (metadata) |
|---|---|---|
| aiofiles | 25.1.0 | Apache-2.0 |
| annotated-doc | 0.0.5 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| beautifulsoup4 | 4.15.0 | MIT License |
| certifi | 2026.10.23 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.2 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| cobble | 0.1.4 | BSD License |
| colorlog | 6.12.0 | MIT License |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| distro | 1.9.0 | Apache License, Version 2.0 |
| et_xmlfile | 2.0.0 | MIT |
| fast-langdetect | 0.2.5 | MIT |
| fastapi | 0.162.2 | MIT |
| fasttext-predict | 0.9.2.4 | MIT |
| filelock | 4.2.10 | MIT |
| flatbuffers | 25.12.19 | Apache 2.0 |
| fsspec | 2026.9.0 | BSD-3-Clause |
| ftfy | 6.3.1 | Apache-2.0 |
| h11 | 0.16.0 | MIT |
| hf-xet | 1.8.0 | Apache-2.0 |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx-retries | 0.6.0 | MIT License |
| httpx | 0.28.1 | BSD-3-Clause |
| huggingface_hub | 0.36.2 | Apache |
| idna | 3.20 | BSD-3-Clause |
| Jinja2 | 3.1.6 | BSD License |
| jiter | 0.19.0 | MIT |
| json_repair | 0.64.8 | MIT |
| loguru | 0.7.3 | MIT License |
| lxml | 6.1.3 | BSD-3-Clause |
| magika | 1.0.3 | Apache-2.0 |
| mammoth | 1.13.0 | BSD-2-Clause |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mineru | 3.4.0 | LicenseRef-MinerU-Open-Source-License |
| mineru_vl_utils | 1.2.1 | Apache-2.0 |
| modelscope-hub | 0.7.0 | Apache-2.0 |
| modelscope | 1.40.3 | Apache-2.0 |
| mpmath | 1.3.0 | BSD |
| networkx | 3.6.1 | BSD-3-Clause |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| onnxruntime | 1.31.1 | MIT License |
| openai | 2.54.0 | Apache-2.0 |
| opencv-python | 5.0.0.93 | Apache 2.0 |
| openpyxl | 3.1.5 | MIT |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pdftext | 0.7.1 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| pip | 25.1.1 | MIT |
| protobuf | 7.36.2 | 3-Clause BSD License |
| pyclipper | 1.4.0 | MIT |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic-settings | 2.16.2 | MIT |
| pydantic | 2.14.3 | MIT |
| pydantic_core | 2.50.4 | MIT |
| pylatexenc | 2.11 | MIT |
| pypdf | 7.0.0 | BSD-3-Clause |
| pypdfium2 | 5.10.1 | BSD-3-Clause, Apache-2.0, dependency licenses |
| pypptx-with-oxml | 1.0.3 | MIT |
| python-docx | 1.2.0 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.33 | Apache-2.0 |
| PyYAML | 6.0.3 | MIT |
| regex | 2026.11.9 | Apache-2.0 AND CNRI-Python |
| reportlab | 5.1.0 | BSD license (see license.txt for details), Copyright (c) 2000-2025, ReportLab Inc. |
| requests | 2.34.2 | Apache-2.0 |
| robust-downloader | 0.0.2 | Apache Software License |
| safetensors | 0.8.0 | Apache Software License |
| setuptools | 80.9.0 | MIT |
| shapely | 2.2.0 | BSD-3-Clause |
| six | 1.17.0 | MIT |
| sniffio | 1.3.1 | MIT OR Apache-2.0 |
| soupsieve | 4.0.1 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| sympy | 1.14.0 | BSD |
| tokenizers | 0.22.2 | Apache Software License |
| torch | 2.15.0 | not stated in metadata |
| torchvision | 0.29.2 | BSD |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| transformers | 4.57.6 | Apache 2.0 License |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.0 | MIT |
| uvicorn | 0.54.0 | BSD-3-Clause |
| wcwidth | 0.9.4 | MIT License |
| xlsxwriter | 3.3.1 | BSD-2-Clause |

## Python packages: `locks/marker.lock` (81 packages)

| Package | Version | License (metadata) |
|---|---|---|
| annotated-types | 0.8.0 | MIT |
| anthropic | 0.46.0 | MIT |
| anyio | 4.16.0 | MIT |
| beautifulsoup4 | 4.15.0 | MIT License |
| certifi | 2026.10.23 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| cfgv | 3.5.0 | MIT |
| charset-normalizer | 3.5.2 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| cloudpickle | 3.1.2 | BSD-3-Clause |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| distlib | 0.4.4 | PSF-2.0 |
| distro | 1.9.0 | Apache License, Version 2.0 |
| einops | 0.8.2 | MIT |
| filelock | 4.2.10 | MIT |
| filetype | 1.2.0 | MIT |
| fsspec | 2026.9.0 | BSD-3-Clause |
| ftfy | 6.3.1 | Apache-2.0 |
| google-auth | 2.62.1 | Apache 2.0 |
| google-genai | 1.75.0 | Apache-2.0 |
| h11 | 0.16.0 | MIT |
| hf-xet | 1.8.0 | Apache-2.0 |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.28.1 | BSD-3-Clause |
| huggingface_hub | 0.36.2 | Apache |
| identify | 2.6.20 | MIT |
| idna | 3.20 | BSD-3-Clause |
| Jinja2 | 3.1.6 | BSD License |
| jiter | 0.19.0 | MIT |
| joblib | 1.6.0 | BSD-3-Clause |
| markdown2 | 2.5.5 | MIT |
| markdownify | 1.2.3 | MIT License |
| marker-pdf | 1.8.2 | GPL-3.0-or-later |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mpmath | 1.3.0 | BSD |
| narwhals | 2.28.0 | MIT |
| networkx | 3.6.1 | BSD-3-Clause |
| nodeenv | 1.12.0 | BSD |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| openai | 1.109.1 | Apache-2.0 |
| opencv-python-headless | 4.14.0.94 | Apache 2.0 |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pdftext | 0.6.3 | Apache-2.0 |
| pillow | 10.4.0 | HPND |
| pip | 25.1.1 | MIT |
| platformdirs | 4.14.5 | MIT |
| pre_commit | 4.7.0 | MIT |
| pyasn1 | 0.6.5 | BSD-2-Clause |
| pyasn1_modules | 0.4.2 | BSD |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic-settings | 2.16.2 | MIT |
| pydantic | 2.14.3 | MIT |
| pydantic_core | 2.50.4 | MIT |
| pypdfium2 | 4.30.0 | (Apache-2.0 OR BSD-3-Clause) AND LicenseRef-PdfiumThirdParty |
| python-discovery | 1.9.5 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| PyYAML | 6.0.3 | MIT |
| RapidFuzz | 3.14.6 | MIT |
| regex | 2024.11.6 | Apache Software License |
| requests | 2.34.2 | Apache-2.0 |
| safetensors | 0.8.0 | Apache Software License |
| scikit-learn | 1.9.1 | BSD-3-Clause |
| scipy | 1.17.1 | Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers. |
| setuptools | 80.9.0 | MIT |
| six | 1.17.0 | MIT |
| sniffio | 1.3.1 | MIT OR Apache-2.0 |
| soupsieve | 4.0.1 | MIT |
| surya-ocr | 0.14.7 | GPL-3.0-or-later |
| sympy | 1.14.0 | BSD |
| tenacity | 9.1.4 | Apache 2.0 |
| threadpoolctl | 3.8.0 | BSD-3-Clause |
| tokenizers | 0.21.4 | Apache Software License |
| torch | 2.15.0 | not stated in metadata |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| transformers | 4.53.3 | Apache 2.0 License |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.0 | MIT |
| virtualenv | 21.15.6 | MIT |
| wcwidth | 0.9.4 | MIT License |
| websockets | 16.1.1 | BSD-3-Clause |

## Python packages: `locks/json2md.lock` (4 packages)

| Package | Version | License (metadata) |
|---|---|---|
| numpy | 1.24.4 | BSD-3-Clause |
| pillow | 10.4.0 | HPND |
| tqdm | 4.67.1 | MPL-2.0 AND MIT |
| langid | 1.1.6 | BSD |
