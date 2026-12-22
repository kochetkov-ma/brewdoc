# Results

This page compares BrewDoc 0.12.0 with other tools that run on your own computer, and shows the rows where BrewDoc loses.

Every table answers one question. **Bold** marks the best value, and 1.000 is perfect. Which tool fits which job is on the [comparison page](comparison.md).

## Which tool reads PDF pages best?

TODO:pdf-verdict

| Tool | Text order | Tables | Headings | Pages read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:pdf-brewdoc-order | TODO:pdf-brewdoc-tables | TODO:pdf-brewdoc-headings | TODO:pdf-brewdoc-pages |
| LiteParse 2.26.0 | TODO:pdf-lite-order | TODO:pdf-lite-tables | TODO:pdf-lite-headings | TODO:pdf-lite-pages |
| anydoc 0.2.5 | TODO:pdf-anydoc-order | TODO:pdf-anydoc-tables | TODO:pdf-anydoc-headings | TODO:pdf-anydoc-pages |
| PyMuPDF4LLM in PyMuPDF 2.3 | TODO:pdf-mupdf-order | TODO:pdf-mupdf-tables | TODO:pdf-mupdf-headings | TODO:pdf-mupdf-pages |
| MarkItDown 0.1.10 | TODO:pdf-mid-order | TODO:pdf-mid-tables | TODO:pdf-mid-headings | TODO:pdf-mid-pages |
| Xberg 1.5.5 | TODO:pdf-xberg-order | TODO:pdf-xberg-tables | TODO:pdf-xberg-headings | TODO:pdf-xberg-pages |
| Docling 2.159.1, with models | TODO:pdf-docling-order | TODO:pdf-docling-tables | TODO:pdf-docling-headings | TODO:pdf-docling-pages |

200 pages of [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), whose maker also makes a PDF tool. Unmodified scorer. No OCR, and no models except for Docling.

TODO:pdf-links (raw results · commands and versions)

## Which tool reads the most files?

TODO:coverage-verdict

| Tool | Converted | Refused with a reason | Empty, but reported as success | Crashed or hit a limit |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:coverage-brewdoc-ok | TODO:coverage-brewdoc-refused | TODO:coverage-brewdoc-empty | TODO:coverage-brewdoc-failed |
| Xberg 1.5.5 | TODO:coverage-xberg-ok | TODO:coverage-xberg-refused | TODO:coverage-xberg-empty | TODO:coverage-xberg-failed |
| Docling 2.159.1 | TODO:coverage-docling-ok | TODO:coverage-docling-refused | TODO:coverage-docling-empty | TODO:coverage-docling-failed |
| MarkItDown 0.1.10 | TODO:coverage-mid-ok | TODO:coverage-mid-refused | TODO:coverage-mid-empty | TODO:coverage-mid-failed |
| anydoc 0.2.5 | TODO:coverage-anydoc-ok | TODO:coverage-anydoc-refused | TODO:coverage-anydoc-empty | TODO:coverage-anydoc-failed |
| Pandoc 3.15 | TODO:coverage-pandoc-ok | TODO:coverage-pandoc-refused | TODO:coverage-pandoc-empty | TODO:coverage-pandoc-failed |

55 test files of BrewDoc in 15 formats, which favors BrewDoc, and 33 files of [AgentDocBench](https://github.com/SylphxAI/anymd/tree/main/bench) by the makers of anymd.

TODO:coverage-links (raw results · commands and versions)

## Which tool finds the main text of a web page?

TODO:web-verdict

| Tool | F1 | Precision | Recall |
|---|---:|---:|---:|
| BrewDoc 0.12.0 with `--article` | TODO:web-article-f1 | TODO:web-article-prec | TODO:web-article-recall |
| BrewDoc 0.12.0 | TODO:web-brewdoc-f1 | TODO:web-brewdoc-prec | TODO:web-brewdoc-recall |
| Trafilatura 2.4.0 | TODO:web-traf-f1 | TODO:web-traf-prec | TODO:web-traf-recall |
| Defuddle 0.19.13 | TODO:web-defuddle-f1 | TODO:web-defuddle-prec | TODO:web-defuddle-recall |
| webclaw 0.7.11 | TODO:web-webclaw-f1 | TODO:web-webclaw-prec | TODO:web-webclaw-recall |
| Crawl4AI 0.9.6 | TODO:web-c4ai-f1 | TODO:web-c4ai-prec | TODO:web-c4ai-recall |

511 saved pages of [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) (CC BY 4.0) that no tool was tuned on. Its author also wrote an extraction tool, rs-trafilatura.

TODO:web-links (raw results · commands and versions)

## Which tool reads live pages that need scripts?

TODO:live-verdict

| Tool | Pages without scripts | Prepared pages | Pages that need scripts |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:live-brewdoc-static | TODO:live-brewdoc-prep | TODO:live-brewdoc-scripts |
| Crawl4AI 0.9.6, a full browser | TODO:live-c4ai-static | TODO:live-c4ai-prep | TODO:live-c4ai-scripts |
| Lightpanda 1.0.10 | TODO:live-lightp-static | TODO:live-lightp-prep | TODO:live-lightp-scripts |
| webclaw 0.7.11 | TODO:live-webclaw-static | TODO:live-webclaw-prep | TODO:live-webclaw-scripts |
| Trafilatura 2.4.0 | TODO:live-traf-static | TODO:live-traf-prep | TODO:live-traf-scripts |

Facts found on 60 pages, 20 of each kind. The facts were written down in a browser before any tool ran.

TODO:live-links (raw results · page list)

## Can a small language model work with it?

TODO:model-verdict

| Task | Correct | Wrong | Not found |
|---|---:|---:|---:|
| Choose the right command, 40 tasks | TODO:model-cmd-correct | TODO:model-cmd-wrong | TODO:model-cmd-missing |
| Continue after a refusal, 24 cases | TODO:model-refuse-correct | TODO:model-refuse-wrong | TODO:model-refuse-missing |
| Answer from BrewDoc's Markdown, 120 questions | TODO:model-brewdoc-correct | TODO:model-brewdoc-wrong | TODO:model-brewdoc-missing |
| Answer from MarkItDown's Markdown, same questions | TODO:model-mid-correct | TODO:model-mid-wrong | TODO:model-mid-missing |

Model: `claude-haiku-5-5`. TODO:model-intervals. The files are our own test files, which favors BrewDoc. A difference counts only when it is at least 5 points and its 95% interval does not contain 0.

TODO:model-links (questions, prompts and answers)

## Speed and memory

TODO:speed-verdict

| Work | BrewDoc 0.11.0 | BrewDoc 0.12.0 |
|---|---:|---:|
| Nine PDF files, processor instructions | TODO:speed-pdf-old | TODO:speed-pdf-new |
| 50 saved web pages, processor instructions | TODO:speed-web-old | TODO:speed-web-new |
| One small text file, processor instructions | TODO:speed-text-old | TODO:speed-text-new |
| Highest memory, 55 test files | TODO:memory-old | TODO:memory-new |

BrewDoc is written in Python and builds the [source report](receipt.md#inspection-report) on every run. Compiled tools such as LiteParse and anydoc are much faster on PDF files.

TODO:speed-cross-tool (complete run and readable part only)

TODO:speed-links (raw results · method)

## How we measure

- Every tool gets the same file, the same computer and the same limits: 60 seconds and 2 GB. Docling with models and Crawl4AI with its browser may use 4 GB.
- Each tool runs with its own default and with a setting equal to ours. Version, setting and command stand beside the results.
- "Not supported", "refused with a reason", "crashed" and "empty but reported as success" are counted separately.
- Numbers from a tool's own maker are never mixed into our tables. There is no overall average.
- BrewDoc is measured twice: the readable part and the whole file.
- Raw outputs, scripts and checksums are published. Corrections: [issues](https://github.com/kochetkov-ma/brewdoc/issues).

The full method is in [METHODOLOGY.md](../benchmarks/METHODOLOGY.md), earlier results are in [benchmarks/results](../benchmarks/results/README.md).

Up: [BrewDoc](../README.md) · Next: [Comparison](comparison.md)
