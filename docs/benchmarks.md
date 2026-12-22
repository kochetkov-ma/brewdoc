# Results

This page compares BrewDoc 0.12.0 with twelve other tools that run on your own computer, and shows the rows where BrewDoc loses.

**Bold** marks the best value, and 1.000 is perfect. The Poppler table has no bold. Which tool fits which job is on the [comparison page](comparison.md).

## Which tool reads PDF pages best?

TODO:pdf-verdict

| Tool | Text order | Tables | Headings | Pages read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:pdf-brew1 | TODO:pdf-brew2 | TODO:pdf-brew3 | TODO:pdf-brew4 |
| LiteParse 2.26.0 | TODO:pdf-lp1 | TODO:pdf-lp2 | TODO:pdf-lp3 | TODO:pdf-lp4 |
| anydoc 0.2.5 | TODO:pdf-ad1 | TODO:pdf-ad2 | TODO:pdf-ad3 | TODO:pdf-ad4 |
| PyMuPDF4LLM 2.3 | TODO:pdf-mu1 | TODO:pdf-mu2 | TODO:pdf-mu3 | TODO:pdf-mu4 |
| MarkItDown 0.1.10 | TODO:pdf-mid1 | TODO:pdf-mid2 | TODO:pdf-mid3 | TODO:pdf-mid4 |
| Xberg 1.5.5 | TODO:pdf-xb1 | TODO:pdf-xb2 | TODO:pdf-xb3 | TODO:pdf-xb4 |
| Docling 2.159.1 | TODO:pdf-dl1 | TODO:pdf-dl2 | TODO:pdf-dl3 | TODO:pdf-dl4 |

200 pages of [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), whose maker also makes a PDF tool. No OCR and no AI models. With its models Docling reaches TODO:pdf-models.

**We studied these pages while writing BrewDoc's PDF rules, so expect lower scores on new files.** Without the 51 pages we studied most: TODO:pdf-others.

## How close is the text of unknown PDF files to Poppler's?

| Tool | Word order | Missing words | Added words | Files read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:sealed-brew1 | TODO:sealed-brew2 | TODO:sealed-brew3 | TODO:sealed-brew4 |
| LiteParse 2.26.0 | TODO:sealed-lp1 | TODO:sealed-lp2 | TODO:sealed-lp3 | TODO:sealed-lp4 |
| anydoc 0.2.5 | TODO:sealed-ad1 | TODO:sealed-ad2 | TODO:sealed-ad3 | TODO:sealed-ad4 |
| PyMuPDF4LLM 2.3 | TODO:sealed-mu1 | TODO:sealed-mu2 | TODO:sealed-mu3 | TODO:sealed-mu4 |
| MarkItDown 0.1.10 | TODO:sealed-mid1 | TODO:sealed-mid2 | TODO:sealed-mid3 | TODO:sealed-mid4 |
| Xberg 1.5.5 | TODO:sealed-xb1 | TODO:sealed-xb2 | TODO:sealed-xb3 | TODO:sealed-xb4 |
| Docling 2.159.1 | TODO:sealed-dl1 | TODO:sealed-dl2 | TODO:sealed-dl3 | TODO:sealed-dl4 |

30 public files that nobody at BrewDoc opened before the one measurement. 28 count in the averages. We left two out by a rule added after the download, because Poppler finds no readable text in them. Fewer missing and added words are better. **This is no ranking:** Poppler's text is not the correct answer, and a tool that reads columns better can score lower. [How we chose the files](../benchmarks/competitors/sealed/RULES.md)

## Which files can each tool read?

TODO:files-verdict

| Tool | Converted | Refused with a reason | Not supported | Failed |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:files-brew1 | TODO:files-brew2 | TODO:files-brew3 | TODO:files-brew4 |
| Xberg 1.5.5 | TODO:files-xb1 | TODO:files-xb2 | TODO:files-xb3 | TODO:files-xb4 |
| Docling 2.159.1 | TODO:files-dl1 | TODO:files-dl2 | TODO:files-dl3 | TODO:files-dl4 |
| MarkItDown 0.1.10 | TODO:files-mid1 | TODO:files-mid2 | TODO:files-mid3 | TODO:files-mid4 |
| anydoc 0.2.5 | TODO:files-ad1 | TODO:files-ad2 | TODO:files-ad3 | TODO:files-ad4 |
| Pandoc 3.15 | TODO:files-pd1 | TODO:files-pd2 | TODO:files-pd3 | TODO:files-pd4 |

56 test files of BrewDoc in 15 formats, which favors BrewDoc. Failed means crashed, stopped at a limit, or empty but reported as success. Whole documents of [AgentDocBench](https://github.com/SylphxAI/anymd/tree/main/bench), 33 files: TODO:files-agentdocbench.

## Which tool finds the main text of a saved web page?

TODO:web-verdict

| Tool | F1 | Precision | Recall |
|---|---:|---:|---:|
| BrewDoc 0.12.0 with `--article` | TODO:web-brew1 | TODO:web-brew2 | TODO:web-brew3 |
| Trafilatura 2.4.0 | TODO:web-tf1 | TODO:web-tf2 | TODO:web-tf3 |
| Defuddle 0.19.13 | TODO:web-df1 | TODO:web-df2 | TODO:web-df3 |
| webclaw 0.7.11 | TODO:web-wc1 | TODO:web-wc2 | TODO:web-wc3 |
| Crawl4AI 0.9.6 | TODO:web-c41 | TODO:web-c42 | TODO:web-c43 |

372 of the 511 pages of [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) (CC BY 4.0) that its author held out. The other 139 are also in its development part. The author also wrote rs-trafilatura.

## Which tool finds the facts on live web pages?

TODO:live-verdict

| Tool | Static pages | Mixed pages | Script pages |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | TODO:live-brew1 | TODO:live-brew2 | TODO:live-brew3 |
| Crawl4AI 0.9.6, a full browser | TODO:live-c41 | TODO:live-c42 | TODO:live-c43 |
| Lightpanda 1.0.10 | TODO:live-lt1 | TODO:live-lt2 | TODO:live-lt3 |
| webclaw 0.7.11 | TODO:live-wc1 | TODO:live-wc2 | TODO:live-wc3 |
| Trafilatura 2.4.0 | TODO:live-tf1 | TODO:live-tf2 | TODO:live-tf3 |
| Defuddle 0.19.13 | TODO:live-df1 | TODO:live-df2 | TODO:live-df3 |

60 public pages, 20 of each kind. We chose them. The facts were written down in a browser before any tool ran, and the better of two attempts counts.

## Can a small language model work with it?

TODO:model-verdict

| Task | Correct | Wrong | Not found |
|---|---:|---:|---:|
| Choose the right command, 40 tasks | TODO:model-cmd1 | TODO:model-cmd2 | TODO:model-cmd3 |
| Continue after a refusal, 24 cases | TODO:model-ref1 | TODO:model-ref2 | TODO:model-ref3 |
| Answer from BrewDoc's Markdown, 120 questions | TODO:model-brew1 | TODO:model-brew2 | TODO:model-brew3 |
| Answer from MarkItDown's Markdown, same questions | TODO:model-mid1 | TODO:model-mid2 | TODO:model-mid3 |

Model: `claude-haiku-5-5`. The files are our own test files, which favors BrewDoc.

## Speed and memory

TODO:speed-verdict

| Work | BrewDoc 0.11.0 | BrewDoc 0.12.0 |
|---|---:|---:|
| Nine PDF files, processor instructions | TODO:speed-pdf1 | TODO:speed-pdf2 |
| 50 saved web pages, processor instructions | TODO:speed-web1 | TODO:speed-web2 |
| One small text file, processor instructions | TODO:speed-text1 | TODO:speed-text2 |
| Highest memory, 56 test files | TODO:speed-mem1 | TODO:speed-mem2 |

BrewDoc is written in Python and builds the [source report](receipt.md#inspection-report) on every run. Compiled tools such as LiteParse and anydoc are much faster on PDF files: TODO:speed-others.

## How we measure

- Every tool gets the same files, computer and limits: 60 seconds and 2,000 MB. Docling with models and Crawl4AI with its browser get 4,000 MB.
- The tables use equal settings, live pages each tool's default. A file that a tool does not convert gets the worst score.
- The scorers of the test sets are unmodified. No number comes from a tool's own maker.
- One Mac with Apple silicon. Versions and raw results: TODO:raw-results.

Full method: [comparison with other tools](../benchmarks/competitors/METHODOLOGY.md), [BrewDoc's own speed](../benchmarks/METHODOLOGY.md). Earlier results: [benchmarks/results](../benchmarks/results/README.md). Mistakes: [issues](https://github.com/kochetkov-ma/brewdoc/issues).

Up: [BrewDoc](../README.md) · Next: [Comparison](comparison.md)
