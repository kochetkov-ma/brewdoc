# Results

BrewDoc 0.12.0 against twelve other local tools, also where BrewDoc loses.

**Bold** marks the best value, and 1.000 is perfect.

## Which tool reads PDF pages best?

**anydoc and LiteParse are clearly better at tables.** In text order and headings BrewDoc and LiteParse are about equal.

| Tool | Text order | Tables | Headings | Pages read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | **0.926** | 0.623 | 0.831 | 200 |
| LiteParse 2.26.0 | 0.916 | 0.780 | **0.838** | 200 |
| anydoc 0.2.5 | 0.906 | **0.814** | 0.772 | 197 |
| PyMuPDF4LLM 2.3 | 0.885 | 0.403 | 0.424 | 199 |
| MarkItDown 0.1.10 | 0.844 | 0.273 | 0.000 | 200 |
| Xberg 1.5.5 | 0.897 | 0.396 | 0.465 | 200 |
| Docling 2.159.1 | 0.884 | 0.000 | 0.000 | 200 |

200 pages of [opendataloader-bench](https://github.com/opendataloader-project/opendataloader-bench), whose maker also makes a PDF tool. No OCR, no AI models. With its models Docling reaches 0.908, 0.930 and 0.832.

**With the default output of every tool BrewDoc is last in text order (0.575) and tables (0.210), and has 0.257 in headings.** The file then also holds facts about the source, a contents list and a page heading. Beside one page that is half the file, and it counts as wrong text. Use `--body-only` for the text alone, as above.

**We studied these pages while writing BrewDoc's PDF rules, so expect lower scores on new files.** Without the 51 pages we studied most BrewDoc has 0.925, 0.749 and 0.853, but the other pages are easier for it. anydoc and LiteParse are still ahead in tables with 0.824 and 0.817.

BrewDoc 0.11.0 had 0.904 and 0.470, and found no headings. Our goal for tables was 0.60. **The 170 pages outside our first test miss it** with 0.589.

## How close is the text of unknown PDF files to Poppler's?

| Tool | Word order | Missing words | Added words | Files read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | 0.863 | 0.058 | 0.080 | 29 of 30 |
| LiteParse 2.26.0 | 0.892 | 0.034 | 0.007 | 30 of 30 |
| anydoc 0.2.5 | 0.755 | 0.161 | 0.143 | 25 of 30 |
| PyMuPDF4LLM 2.3 | 0.785 | 0.125 | 0.106 | 30 of 30 |
| MarkItDown 0.1.10 | 0.829 | 0.067 | 0.058 | 30 of 30 |
| Xberg 1.5.5 | 0.903 | 0.018 | 0.009 | 30 of 30 |
| Docling 2.159.1 | 0.860 | 0.011 | 0.011 | 30 of 30 |

30 public files that nobody at BrewDoc opened before the measurement. **BrewDoc failed on one of them with an internal error.** We fixed this before the release and did not measure again, so the numbers include the failure. BrewDoc 0.11.0 read all 30, with 0.866, 0.052 and 0.071.

BrewDoc is also last for added numbers, those that Poppler does not find: 0.121, with the failed file counted as 1. Docling with its AI models hit the memory limit on 19 of the 30 files.

Two files do not count in the averages, by a rule added after the download: Poppler finds no readable text in them. **This is no ranking:** Poppler's text is not the correct answer, and a tool that reads columns better can score lower. [How we chose the files](../benchmarks/competitors/sealed/RULES.md)

## Which files can each tool read?

| Tool | Converted | Refused with a reason | Not supported | Failed |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | 54 | 2 | 0 | 0 |
| Xberg 1.5.5 | 54 | 1 | 0 | 1 |
| Docling 2.159.1 | 43 | 12 | 0 | 1 |
| MarkItDown 0.1.10 | 43 | 4 | 8 | 1 |
| anydoc 0.2.5 | 42 | 3 | 10 | 1 |
| Pandoc 3.15 | 28 | 6 | 21 | 1 |

56 test files of BrewDoc in 15 formats, which favors BrewDoc. Failed means crashed, stopped at a limit, or empty but reported as success.

In 20 whole PDF documents of [AgentDocBench](https://github.com/SylphxAI/anymd/tree/main/bench) BrewDoc keeps 97.5% of the sentences whole, about equal to Xberg with 97.8%.

## Which tool finds the main text of a saved web page?

**Trafilatura is best with an F1 of 0.883, BrewDoc has 0.849.** With default output BrewDoc has an F1 of 0.741 and Trafilatura 0.885.

| Tool | F1 | Precision | Recall |
|---|---:|---:|---:|
| BrewDoc 0.12.0 with `--article` | 0.849 | 0.786 | **0.980** |
| Trafilatura 2.4.0 | **0.883** | **0.901** | 0.901 |
| Defuddle 0.19.13 | 0.872 | 0.874 | 0.917 |
| webclaw 0.7.11 | 0.806 | 0.755 | 0.941 |
| Crawl4AI 0.9.6 | 0.775 | 0.692 | 0.953 |

366 of the 511 pages of [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) (CC BY 4.0) that its author held out. 139 are also in its development part, and 6 have no reference text. The author also wrote rs-trafilatura.

**0.13.0, not released yet:** F1 0.849 → 0.887 against 0.12.1, precision 0.787 → 0.840, recall 0.980 → 0.982. 0.12.1 lost more than half of the text of 4 pages without a warning, now none. We measured these pages three times during development, so expect less on others.

## Which tool finds the facts on live web pages?

**On pages that need scripts BrewDoc 0.12.0 finds almost nothing.** 0.13.0 was [tested offline](web-javascript.md#the-engine) so far.

BrewDoc refused 29 of its 40 loads of script pages, marked 9 as partial and passed 2 as complete with 1 of 6 facts. In 120 loads 0.11.0 called an empty file a success 14 times, 0.12.0 never.

| Tool | Static pages | Mixed pages | Script pages |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | **109 of 109** | 103 of 112 | 4 of 112 |
| BrewDoc 0.11.0 | **109 of 109** | 98 of 112 | 4 of 112 |
| Lightpanda 1.0.10 | **109 of 109** | 102 of 112 | 17 of 112 |
| Lightpanda, `--wait-until networkidle` | **109 of 109** | **108 of 112** | **112 of 112** |
| Crawl4AI 0.9.6 | 103 of 109 | 105 of 112 | 18 of 112 |
| Crawl4AI, `wait_until=networkidle` | 97 of 109 | 95 of 112 | 100 of 112 |
| webclaw 0.7.11 | 95 of 109 | 104 of 112 | 1 of 112 |
| Trafilatura 2.4.0 | 93 of 109 | 66 of 112 | 2 of 112 |
| Defuddle 0.19.13 | 89 of 109 | 65 of 112 | 1 of 112 |

60 public pages, 20 of each kind, loaded from GitHub's data centre, which some sites treat differently. We chose them. The facts were read in a browser before any tool ran, and the better of two attempts counts.

## Can a small language model work with it?

**It answers more questions from BrewDoc's Markdown than from MarkItDown's.**

| Task, three times each | Correct | 95% range |
|---|---:|---:|
| Choose the right command, 40 tasks | 100% | 91 to 100% |
| Continue after a refusal, 24 cases | 90.3% | 72 to 97% |
| Answer from BrewDoc's Markdown, 24 documents | 95.8% | 80 to 99% |
| Answer from MarkItDown's Markdown, same 120 questions | 78.6% | 59 to 90% |

Without the 17 questions that the model can answer without a document, BrewDoc is 18.2 points ahead (95% range 7 to 33). A part of this is missing output: BrewDoc wrote nothing for 1 document, MarkItDown for 4. On the 20 that both can read it is 100% against 93.1%.

**One model only (`claude-haiku-5-5`), one other tool, and our own test files, which favor BrewDoc.** [Method](../benchmarks/models/METHODOLOGY.md)

## Speed and memory

48 of 68 PDF files need 3 to 60% less processor work than in 0.11.1. **But 16 need 7 to 68% more**, mostly because their inspection report now reads further. Five need up to 91% more memory. [All 68 files](../benchmarks/results/0.12.0/pdf-work.json), public releases, Mac with M4 Max.

An earlier test from source code, without a refused scan (+5% here, -9% above):

| 0.11.1 → 0.12.0 | Processor instructions | Peak memory |
|---|---:|---:|
| Seven PDF files | -20 to -58% | -13 to -58% |
| `sp800-88.pdf` | +22% | -44% |
| `steo.pdf` | +22% | +22% |
| One ODS, one EPUB, one PPTX | -22 to -30% | -33 to -72% |
| HTML table, 90,000 cells | -14% | -60% |
| XLSB, 2 million cells | -15% | -70% |
| XLSX, 2 million cells | -26% | -11% |

The last three are generated. LiteParse and anydoc are compiled and much faster on PDF files: 0.04 and 0.07 processor seconds for a page, BrewDoc 0.26.

## How we measure

- All tools of a table get the same files, kind of computer and limits: 60 seconds and 2,000 MB. Docling with models and Crawl4AI with its browser get 4,000 MB.
- The tables use equal settings, live pages each tool's default. A file that a tool does not convert gets the worst score.
- The scorers of the test sets are unmodified. No number comes from a tool's own maker.
- [Which computer ran which table](../benchmarks/competitors/METHODOLOGY.md#two-computers). [Raw results](../benchmarks/results/0.12.0/competitors/README.md)

Methods: [other tools](../benchmarks/competitors/METHODOLOGY.md), [BrewDoc's speed](../benchmarks/METHODOLOGY.md). [Earlier results](../benchmarks/results/README.md)

Up: [BrewDoc](../README.md) · Next: [Comparison](comparison.md)
