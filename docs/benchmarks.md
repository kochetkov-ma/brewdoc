# Results

BrewDoc 0.12.0 against twelve other local tools, also where BrewDoc loses.

**Bold** marks the best value, and 1.000 is perfect.

## Which tool reads PDF pages best?

TODO:pdf-verdict

| Tool | Text order | Tables | Headings | Pages read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:pdf | TODO:pdf | TODO:pdf | TODO:pdf |
| LiteParse 2.26.0 | TODO:pdf | TODO:pdf | TODO:pdf | TODO:pdf |
| anydoc 0.2.5 | TODO:pdf | TODO:pdf | TODO:pdf | TODO:pdf |
| PyMuPDF4LLM 2.3 | TODO:pdf | TODO:pdf | TODO:pdf | TODO:pdf |
| MarkItDown 0.1.10 | TODO:pdf | TODO:pdf | TODO:pdf | TODO:pdf |
| Xberg 1.5.5 | TODO:pdf | TODO:pdf | TODO:pdf | TODO:pdf |
| Docling 2.159.1 | TODO:pdf | TODO:pdf | TODO:pdf | TODO:pdf |

200 pages of [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), whose maker also makes a PDF tool. No OCR, no AI models. With its models Docling reaches TODO:pdf-models.

**We studied these pages while writing BrewDoc's PDF rules, so expect lower scores on new files.** Without the 51 pages we studied most: TODO:pdf-others.

| 0.11.0 → 0.12.0 | Text order | Tables | Headings |
|---|---:|---:|---:|
| 30 pages of our first test | 0.891 → 0.933 | 0.443 → 0.682 | 0 → 0.770 |
| Other 170 pages | 0.907 → 0.924 | 0.485 → 0.589 | 0 → 0.842 |

Tables are on 15 and 27 pages, headings on 18 and 89. Our table goal was 0.60. **The 170 pages miss it.**

## How close is the text of unknown PDF files to Poppler's?

| Tool | Word order | Missing words | Added words | Files read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:sealed | TODO:sealed | TODO:sealed | TODO:sealed |
| LiteParse 2.26.0 | TODO:sealed | TODO:sealed | TODO:sealed | TODO:sealed |
| anydoc 0.2.5 | TODO:sealed | TODO:sealed | TODO:sealed | TODO:sealed |
| PyMuPDF4LLM 2.3 | TODO:sealed | TODO:sealed | TODO:sealed | TODO:sealed |
| MarkItDown 0.1.10 | TODO:sealed | TODO:sealed | TODO:sealed | TODO:sealed |
| Xberg 1.5.5 | TODO:sealed | TODO:sealed | TODO:sealed | TODO:sealed |
| Docling 2.159.1 | TODO:sealed | TODO:sealed | TODO:sealed | TODO:sealed |

30 public files that nobody at BrewDoc opened before the measurement. Two do not count in the averages, by a rule added after the download: Poppler finds no readable text in them. **This is no ranking:** Poppler's text is not the correct answer, and a tool that reads columns better can score lower. [How we chose the files](../benchmarks/competitors/sealed/RULES.md)

## Which files can each tool read?

TODO:files-verdict

| Tool | Converted | Refused with a reason | Not supported | Failed |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:files | TODO:files | TODO:files | TODO:files |
| Xberg 1.5.5 | TODO:files | TODO:files | TODO:files | TODO:files |
| Docling 2.159.1 | TODO:files | TODO:files | TODO:files | TODO:files |
| MarkItDown 0.1.10 | TODO:files | TODO:files | TODO:files | TODO:files |
| anydoc 0.2.5 | TODO:files | TODO:files | TODO:files | TODO:files |
| Pandoc 3.15 | TODO:files | TODO:files | TODO:files | TODO:files |

56 test files of BrewDoc in 15 formats, which favors BrewDoc. Failed means crashed, stopped at a limit, or empty but reported as success. Whole documents of [AgentDocBench](https://github.com/SylphxAI/anymd/tree/main/bench), 33 files: TODO:files-agentdocbench.

## Which tool finds the main text of a saved web page?

TODO:web-verdict

| Tool | F1 | Precision | Recall |
|---|---:|---:|---:|
| BrewDoc 0.12.0 with `--article` | TODO:web | TODO:web | TODO:web |
| Trafilatura 2.4.0 | TODO:web | TODO:web | TODO:web |
| Defuddle 0.19.13 | TODO:web | TODO:web | TODO:web |
| webclaw 0.7.11 | TODO:web | TODO:web | TODO:web |
| Crawl4AI 0.9.6 | TODO:web | TODO:web | TODO:web |

372 of the 511 pages of [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) (CC BY 4.0) that its author held out. 139 are also in its development part. The author also wrote rs-trafilatura.

## Which tool finds the facts on live web pages?

TODO:live-verdict

| Tool | Static pages | Mixed pages | Script pages |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:live | TODO:live | TODO:live |
| Crawl4AI 0.9.6, a full browser | TODO:live | TODO:live | TODO:live |
| Lightpanda 1.0.10 | TODO:live | TODO:live | TODO:live |
| webclaw 0.7.11 | TODO:live | TODO:live | TODO:live |
| Trafilatura 2.4.0 | TODO:live | TODO:live | TODO:live |
| Defuddle 0.19.13 | TODO:live | TODO:live | TODO:live |

60 public pages, 20 of each kind, loaded from GitHub's data centre, which some sites treat differently. We chose them. The facts were written down in a browser before any tool ran, and the better of two attempts counts.

## Can a small language model work with it?

TODO:model-verdict

| Task | Correct | Wrong | Not found |
|---|---:|---:|---:|
| Choose the right command, 40 tasks | TODO:model | TODO:model | TODO:model |
| Continue after a refusal, 24 cases | TODO:model | TODO:model | TODO:model |
| Answer from BrewDoc's Markdown, 120 questions | TODO:model | TODO:model | TODO:model |
| Answer from MarkItDown's Markdown, same questions | TODO:model | TODO:model | TODO:model |

Model: `claude-haiku-5-5`. Our own test files favor BrewDoc. [Method](../benchmarks/models/METHODOLOGY.md)

## Speed and memory

Most files need less work and memory than in 0.11.1. Two long PDF files need 22% more work: their inspection report used to stop at an error and now reads further.

| 0.11.1 → 0.12.0 | Processor instructions | Peak memory |
|---|---:|---:|
| Seven PDF files | -20 to -58% | -13 to -58% |
| `sp800-88.pdf` | +22% | -44% |
| `steo.pdf` | +22% | +21% |
| A scan, refused by both | +5% | -3% |
| One ODS, one EPUB, one PPTX | -22 to -29% | -32 to -72% |
| HTML table, 90,000 cells | -14% | -60% |
| XLSB, 2 million cells | -16% | -69% |
| XLSX, 2 million cells | -26% | -11% |

The last three are generated. LiteParse and anydoc are compiled and much faster on PDF files: TODO:speed-others.

## How we measure

- All tools of a table get the same files, kind of computer and limits: 60 seconds and 2,000 MB. Docling with models and Crawl4AI with its browser get 4,000 MB.
- The tables use equal settings, live pages each tool's default. A file that a tool does not convert gets the worst score.
- The scorers of the test sets are unmodified. No number comes from a tool's own maker.
- [Which computer ran which table](../benchmarks/competitors/METHODOLOGY.md#two-computers). Raw results: TODO:raw-results.

Methods: [other tools](../benchmarks/competitors/METHODOLOGY.md), [BrewDoc's speed](../benchmarks/METHODOLOGY.md). [Earlier results](../benchmarks/results/README.md)

Up: [BrewDoc](../README.md) · Next: [Comparison](comparison.md)
