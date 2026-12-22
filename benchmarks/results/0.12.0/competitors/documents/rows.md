### Which tool reads PDF pages best? 200 pages, no OCR, no AI models

Text order: BrewDoc 0.12.0 leads with 0.926, LiteParse 2.26.0 has 0.916. This difference is not proven. Tables: anydoc 0.2.5 leads with 0.814, BrewDoc 0.12.0 has 0.623. This difference is proven. Headings: LiteParse 2.26.0 leads with 0.838, BrewDoc 0.12.0 has 0.831. This difference is not proven. We studied BrewDoc's mistakes on all 200 pages while writing its PDF rules, so expect lower scores on new files.

| Tool | Text order | Tables | Headings | Pages read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | **0.926** | 0.623 | 0.831 | 200 |
| BrewDoc 0.11.0 | 0.904 | 0.470 | 0.000 | 200 |
| MarkItDown 0.1.10 | 0.844 | 0.273 | 0.000 | 200 |
| Xberg 1.5.5 | 0.897 | 0.396 | 0.465 | 200 |
| anydoc 0.2.5 | 0.906 | **0.814** | 0.772 | 197 |
| Docling 2.159.1 | 0.884 | 0.000 | 0.000 | 200 |
| LiteParse 2.26.0 | 0.916 | 0.780 | **0.838** | 200 |
| PyMuPDF4LLM 2.3 | 0.885 | 0.403 | 0.424 | 199 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), made by the maker of OpenDataLoader PDF

### And without the 51 pages we studied most?

Text order: BrewDoc 0.12.0 leads with 0.925, LiteParse 2.26.0 has 0.919. This difference is not proven. Tables: anydoc 0.2.5 leads with 0.824, BrewDoc 0.12.0 has 0.749. Headings: BrewDoc 0.12.0 leads with 0.853, LiteParse 2.26.0 has 0.833. This difference is not proven. The other 149 pages are easier for BrewDoc, so the first table is the fairer one. BrewDoc 0.11.0, which is older than these rules, reaches 0.592 on their 18 pages with tables and 0.378 on the 24 left out. We studied BrewDoc's mistakes on all 200 pages while writing its PDF rules, so expect lower scores on new files. Left out: 001, 002, 003, 004, 009, 033, 035, 036, 037, 038, 039, 042, 046, 047, 053, 057, 064, 068, 076, 078, 084, 089, 090, 100, 104, 113, 116, 117, 121, 127, 130, 145, 146, 147, 150, 151, 162, 165, 166, 174, 180, 181, 182, 183, 187, 188, 194, 195, 196, 197, 200.

| Tool | Text order | Tables | Headings | Pages read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | **0.925** | 0.749 | **0.853** | 149 |
| BrewDoc 0.11.0 | 0.905 | 0.592 | 0.000 | 149 |
| MarkItDown 0.1.10 | 0.849 | 0.289 | 0.000 | 149 |
| Xberg 1.5.5 | 0.911 | 0.442 | 0.476 | 149 |
| anydoc 0.2.5 | 0.913 | **0.824** | 0.794 | 147 |
| Docling 2.159.1 | 0.892 | 0.000 | 0.000 | 149 |
| LiteParse 2.26.0 | 0.919 | 0.817 | 0.833 | 149 |
| PyMuPDF4LLM 2.3 | 0.899 | 0.507 | 0.454 | 148 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), made by the maker of OpenDataLoader PDF

### And with each tool's own default?

Text order: LiteParse 2.26.0, default leads with 0.931, BrewDoc 0.12.0, default has 0.575. This difference is proven. Tables: Docling 2.159.1, default leads with 0.930, BrewDoc 0.12.0, default has 0.210. This difference is proven. Headings: LiteParse 2.26.0, default leads with 0.845, BrewDoc 0.12.0, default has 0.257. This difference is proven. We studied BrewDoc's mistakes on all 200 pages while writing its PDF rules, so expect lower scores on new files.

| Tool | Text order | Tables | Headings | Pages read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0, default | 0.575 | 0.210 | 0.257 | 200 |
| BrewDoc 0.12.0, default, file as written | 0.547 | 0.210 | 0.224 | 200 |
| BrewDoc 0.11.0, default | 0.564 | 0.179 | 0.147 | 200 |
| BrewDoc 0.11.0, default, file as written | 0.207 | 0.179 | 0.120 | 200 |
| MarkItDown 0.1.10 | 0.844 | 0.273 | 0.000 | 200 |
| Xberg 1.5.5, default | 0.897 | 0.396 | 0.465 | 200 |
| Xberg 1.5.5, with layout model | 0.904 | 0.692 | 0.460 | 200 |
| anydoc 0.2.5 | 0.906 | 0.814 | 0.772 | 197 |
| Docling 2.159.1, default | 0.908 | **0.930** | 0.832 | 199 |
| LiteParse 2.26.0, default | **0.931** | 0.806 | **0.845** | 200 |
| PyMuPDF4LLM 2.3, default | 0.902 | 0.773 | 0.779 | 200 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), made by the maker of OpenDataLoader PDF

### Which tool keeps whole PDF documents intact? 20 files

Whole sentences: Xberg 1.5.5 leads with 0.978, BrewDoc 0.12.0 has 0.975. This difference is not proven. Text order: BrewDoc 0.12.0 leads with 1.000, Xberg 1.5.5 has 0.985. This difference is not proven. Table cells: BrewDoc 0.12.0 leads with 0.789, Xberg 1.5.5 has 0.659. We used one of them, irs-w9, while writing BrewDoc's PDF rules.

| Tool | Whole sentences | Text order | Table cells | Files read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | 0.975 | **1.000** | **0.789** | 20 |
| BrewDoc 0.11.0 | 0.880 | 0.948 | 0.734 | 20 |
| MarkItDown 0.1.10 | 0.716 | 0.874 | 0.344 | 20 |
| Xberg 1.5.5 | **0.978** | 0.985 | 0.659 | 20 |
| anydoc 0.2.5 | 0.716 | 0.762 | 0.590 | 16 |
| Docling 2.159.1 | 0.946 | 0.934 | 0.000 | 20 |
| LiteParse 2.26.0 | 0.969 | 0.978 | 0.649 | 20 |
| PyMuPDF4LLM 2.3 | 0.935 | 0.906 | 0.272 | 20 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [AgentDocBench](https://github.com/SylphxAI/anymd/tree/main/bench), made by the maker of anymd

### Which tool keeps whole Office, EPUB and web files intact? 13 files

Whole sentences: BrewDoc 0.12.0 is level with Xberg 1.5.5 and Docling 2.159.1 at 1.000. Text order: BrewDoc 0.12.0 is level with MarkItDown 0.1.10 and Xberg 1.5.5 at 1.000. Table cells: Xberg 1.5.5 leads with 0.973, BrewDoc 0.12.0 has 0.972.

| Tool | Whole sentences | Text order | Table cells | Files read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | **1.000** | **1.000** | 0.972 | 13 |
| BrewDoc 0.11.0 | 0.917 | 0.908 | 0.712 | 12 |
| MarkItDown 0.1.10 | 0.986 | **1.000** | 0.970 | 13 |
| Xberg 1.5.5 | **1.000** | **1.000** | **0.973** | 13 |
| anydoc 0.2.5 | 0.750 | 0.754 | 0.727 | 10 |
| Docling 2.159.1 | **1.000** | 0.908 | 0.971 | 13 |
| PyMuPDF4LLM 2.3 | 0.750 | 0.668 | 0.000 | 10 |
| Pandoc 3.15 | 0.944 | 0.987 | 0.949 | 13 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [AgentDocBench](https://github.com/SylphxAI/anymd/tree/main/bench), made by the maker of anymd

### Which files can each tool read?

Failed means crashed, stopped at 60 s or at the memory limit, or an empty file reported as success: BrewDoc 0.11.0 1 × empty; MarkItDown 0.1.10 1 × empty; Xberg 1.5.5 1 × empty; anydoc 0.2.5 1 × empty; Docling 2.159.1 1 × empty; LiteParse 2.26.0 1 × empty; PyMuPDF4LLM 2.3 1 × limit: time; PyMuPDF4LLM 2.3 10 × empty; Pandoc 3.15 1 × limit: memory.

| Tool | Converted | Refused with a reason | Not supported | Failed |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | 54 | 2 | 0 | 0 |
| BrewDoc 0.11.0 | 54 | 1 | 0 | 1 |
| MarkItDown 0.1.10 | 43 | 4 | 8 | 1 |
| Xberg 1.5.5 | 54 | 1 | 0 | 1 |
| anydoc 0.2.5 | 42 | 3 | 10 | 1 |
| Docling 2.159.1 | 43 | 12 | 0 | 1 |
| LiteParse 2.26.0 | 8 | 0 | 47 | 1 |
| PyMuPDF4LLM 2.3 | 36 | 0 | 9 | 11 |
| Pandoc 3.15 | 28 | 6 | 21 | 1 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [BrewDoc's own test files](../../../../README.md)

### How large is the Markdown file of one PDF page?

A larger file costs a model more tokens. The readable part leaves out BrewDoc's inspection data. For other tools both are the same.

| Tool | Readable part, median KB | File, median KB | Largest file, KB |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | 1.7 | 1.7 | 6.4 |
| BrewDoc 0.11.0 | 1.8 | 12.9 | 1557.8 |
| BrewDoc 0.12.0, default | 3.3 | 3.6 | 8.2 |
| BrewDoc 0.11.0, default | 3.3 | 14.4 | 1559.3 |
| MarkItDown 0.1.10 | 1.9 | 1.9 | 13.4 |
| Xberg 1.5.5 | 1.7 | 1.7 | 4.9 |
| Xberg 1.5.5, default | 1.7 | 1.7 | 4.9 |
| Xberg 1.5.5, with layout model | 1.6 | 1.6 | 5.4 |
| anydoc 0.2.5 | 1.7 | 1.7 | 5.1 |
| Docling 2.159.1 | 1.7 | 1.7 | 5.1 |
| Docling 2.159.1, default | 6.8 | 6.8 | 1488.7 |
| LiteParse 2.26.0 | 1.7 | 1.7 | 5.6 |
| LiteParse 2.26.0, default | 1.8 | 1.8 | 5.6 |
| PyMuPDF4LLM 2.3 | 1.7 | 1.7 | 5.7 |
| PyMuPDF4LLM 2.3, default | 1.7 | 1.7 | 5.7 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), made by the maker of OpenDataLoader PDF

### How much work is one PDF page?

Medians of new processes, start included. This computer does not count instructions. Rows marked as readable only are Python calls without the command line. The last column adds downloads of models and OCR data after a plus sign.

| Tool | Processor seconds | Memory, MB | Installed, MB |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | 0.26 | 35 | 36 |
| BrewDoc 0.11.0 | 0.25 | 40 | 57 |
| BrewDoc 0.12.0, default | 0.21 | 34 | 36 |
| BrewDoc 0.11.0, default | 0.23 | 40 | 57 |
| BrewDoc 0.12.0, readable only | 0.18 | 34 | 36 |
| BrewDoc 0.11.0, readable only | 0.17 | 36 | 57 |
| MarkItDown 0.1.10 | 0.63 | 104 | 224 |
| Xberg 1.5.5 | 0.15 | 30 | 132 |
| Xberg 1.5.5, default | 0.16 | 29 | 132 + 203 |
| Xberg 1.5.5, with layout model | 2.46 | 287 | 132 + 203 |
| anydoc 0.2.5 | 0.07 | 18 | 7 |
| Docling 2.159.1 | 5.24 | 445 | 1123 |
| Docling 2.159.1, default | 11.31 | 2081 | 1123 + 1439 |
| LiteParse 2.26.0 | 0.04 | 12 | 29 |
| LiteParse 2.26.0, default | 0.13 | 69 | 29 + 15 |
| PyMuPDF4LLM 2.3 | 0.29 | 47 | 225 |
| PyMuPDF4LLM 2.3, default | 0.71 | 164 | 225 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), made by the maker of OpenDataLoader PDF

### Versions and commands

Checked on 2026-12-22. All Python tools ran on Python 3.12.16.

| Tool | Version | Released | Licence |
|---|---|---|---|
| [BrewDoc](https://github.com/kochetkov-ma/brewdoc) | 0.12.0 | 2026-12-22 | MIT |
| [BrewDoc](https://github.com/kochetkov-ma/brewdoc) | 0.11.0 | 2026-12-19 | MIT |
| [MarkItDown](https://github.com/microsoft/markitdown) | 0.1.10 | 2026-12-03 | MIT |
| [Xberg](https://github.com/xberg-io/xberg) | 1.5.5 | 2026-12-02 | MIT |
| [anydoc](https://github.com/firecrawl/anydoc) | 0.2.5 | 2026-11-18 | MIT |
| [Docling](https://github.com/docling-project/docling) | 2.159.1 | 2026-12-16 | MIT |
| [LiteParse](https://github.com/run-llama/liteparse) | 2.26.0 | 2026-12-17 | Apache-2.0 |
| [PyMuPDF4LLM](https://github.com/pymupdf/pymupdf4llm) | 2.3 | 2026-12-18 | AGPL-3.0 or commercial |
| [Pandoc](https://github.com/jgm/pandoc) | 3.15 | 2026-12-17 | GPL-2.0-or-later |


| Row | Command |
|---|---|
| BrewDoc 0.12.0 | `brewdoc FILE --body-only --out OUT.md` |
| BrewDoc 0.11.0 | `brewdoc FILE --body-only --out OUT.md` |
| BrewDoc 0.12.0, default | `brewdoc FILE --out OUT.md` |
| BrewDoc 0.11.0, default | `brewdoc FILE --out OUT.md` |
| BrewDoc 0.12.0, readable only | `render_pdf(FILE), render_doc(FILE), render_presentation(FILE), render_epub(FILE) or render_html(FILE)` |
| BrewDoc 0.11.0, readable only | `render_pdf(FILE), render_doc(FILE), render_presentation(FILE), render_epub(FILE) or render_html(FILE)` |
| MarkItDown 0.1.10 | `markitdown FILE -o OUT.md` |
| Xberg 1.5.5 | `extract(ExtractInput(uri=FILE), ExtractionConfig(output_format="markdown", use_cache=False, disable_ocr=True))` |
| Xberg 1.5.5, default | `extract(ExtractInput(uri=FILE), ExtractionConfig(output_format="markdown", use_cache=False))` |
| Xberg 1.5.5, with layout model | `ExtractionConfig(output_format="markdown", use_cache=False, disable_ocr=True, layout=LayoutDetectionConfig(), use_layout_for_markdown=True)` |
| anydoc 0.2.5 | `anydoc.to_markdown(FILE, ocr="reject")` |
| Docling 2.159.1 | `docling convert FILE --to md --output-file OUT.md --no-ocr --image-export-mode placeholder`. For PDF `--pipeline native --from pdf` replaces `--no-ocr` |
| Docling 2.159.1, default | `docling convert FILE --to md --output-file OUT.md`, with models downloaded beforehand |
| LiteParse 2.26.0 | `lit parse FILE --format markdown --no-ocr -o OUT.md` |
| LiteParse 2.26.0, default | `lit parse FILE --format markdown -o OUT.md` |
| PyMuPDF4LLM 2.3 | `pymupdf4llm.use_layout(False); pymupdf4llm.to_markdown(FILE)` |
| PyMuPDF4LLM 2.3, default | `pymupdf4llm.to_markdown(FILE)` |
| Pandoc 3.15 | `pandoc +RTS -M2g -RTS --sandbox -t gfm --wrap=none FILE -o OUT.md` |
| Pandoc 3.15, default | `pandoc +RTS -M2g -RTS -t gfm FILE -o OUT.md` |
