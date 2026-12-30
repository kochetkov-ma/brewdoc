# Local Markdown comparison

On the [55 public inputs](../../corpus.json), BrewDoc returned nonblank Markdown for **54**,
Xberg for **51** and MarkItDown for **43**. All three returned nonblank output for the
same 12 of 13 core documents. The difference came from feature probes, including a
deeply nested DOCX and workbooks with empty sheets. Both alternatives preserved three
multilingual DOCX text runs that BrewDoc's ASCII projection lost.

## What each tool returned

Each cell counts files that completed successfully and produced at least one
non-whitespace character. Headings, front matter and fallback text count. A nonblank
result can still omit important content. The [file catalog](../../CATALOG.md) records
the selection, which also serves as the project's regression suite.

| Input | Files | BrewDoc 0.9.0 | Xberg 1.5.5 | MarkItDown 0.1.10 |
|---|---:|---:|---:|---:|
| PDF | 9 | 8 | 8 | 8 |
| DOCX | 6 | 6 | 5 | 5 |
| PPTX | 4 | 4 | 4 | 4 |
| EPUB | 2 | 2 | 2 | 2 |
| XLSX | 6 | 6 | 6 | 6 |
| XLSM | 3 | 3 | 2 | 3 |
| XLS | 5 | 5 | 5 | 5 |
| XLSB | 3 | 3 | 2 | 0 |
| ODS | 5 | 5 | 5 | 0 |
| ODT | 1 | 1 | 1 | 0 |
| ODP | 1 | 1 | 1 | 0 |
| EML | 1 | 1 | 1 | 1 |
| HTML | 7 | 7 | 7 | 7 |
| MD | 1 | 1 | 1 | 1 |
| TXT | 1 | 1 | 1 | 1 |
| **Core** | **13** | **12** | **12** | **12** |
| **Feature probes** | **42** | **42** | **39** | **31** |
| **All** | **55** | **54** | **51** | **43** |

- **Scan.** BrewDoc explicitly refused [the image-only patent](../../annotations/pdf-us-patent-223898-scan.json).
  Both other tools reported success with zero output bytes. No OCR was requested.
- **Empty sheets.** Xberg also returned zero bytes for [XLSB issue127](../../annotations/xlsb-calamine-issue127.json)
  and [XLSM vba](../../annotations/xlsm-calamine-vba.json). BrewDoc kept the eight and three
  sheet headings respectively. MarkItDown kept the XLSM headings, failed on all three
  XLSB files in its XLSX converter and reported unsupported format for the seven OpenDocument files.
- **Fallbacks.** On [the email](../../annotations/eml-tika-rfc822-dkim.json), BrewDoc and Xberg
  separated selected headers and body. MarkItDown returned the raw message, allowing for
  CRLF normalization and trimming. On [the HTML form](../../annotations/html-mdn-first-form-styled.json),
  Xberg returned title metadata alone. BrewDoc and MarkItDown kept all three field labels.

## Checks against source content

These retrospective checks examine specific properties. They have different units,
so adding the rows into one accuracy score would be misleading. A failed or blank
conversion earns no matches. The 0.8.0 column shows which BrewDoc results changed.

| Check | BrewDoc 0.8.0 | BrewDoc 0.9.0 | Xberg 1.5.5 | MarkItDown 0.1.10 |
|---|---:|---:|---:|---:|
| Sheet titles present as level-two headings | 54/54 | 54/54 | 33/54 | 24/54 |
| Workbooks with every annotated title as a level-two heading | 22/22 | 22/22 | 16/22 | 12/22 |
| PDFs with a pipe table of the annotated width | 2/3 | 3/3 | 1/3 | 0/3 |
| MD and TXT outputs identical to input bytes | 2/2 | 2/2 | 0/2 | 1/2 |
| Ordered labels in the deep DOCX | 5,000 | 5,000 | Error | Error |
| Literal non-ASCII runs in the multilingual DOCX | 0/3 | 0/3 | 3/3 | 3/3 |
| Field labels in the HTML form | 3/3 | 3/3 | 0/3 | 3/3 |

**Workbooks.** For each workbook, count each annotated sheet name once, including hidden,
empty and chart sheets. Match `## ` headings after removing BrewDoc's numbered prefix
and surrounding quotes and unescaping underscores. Other heading levels and mentions
in prose do not count. A missing heading does not establish missing cell values.

**PDFs.** The page-one tables in [EIA](../../annotations/pdf-eia-steo-table1.json),
[FBI](../../annotations/pdf-fbi-nics-background-checks-2015-11.json) and
[Senate](../../annotations/pdf-us-senate-expenditures.json) have 16, 25 and 7 columns.
Count a match if a Markdown pipe-table delimiter row has the expected number of cells.
BrewDoc's EIA width changed from 17 to 16. Xberg matched the FBI width. MarkItDown
had no matching delimiter rows. The check cannot establish row or value accuracy.

**DOCX.** On [the deep table](../../annotations/docx-poi-deep-table-cell.json),
BrewDoc kept every label from `Nested level 0` to `Nested level 4999` in order but
flattened the hierarchy and joined adjacent labels. Xberg stopped at its nesting
limit of 1,024 and MarkItDown raised a recursion error. In
[the multilingual file](../../annotations/docx-tika-testword-various.json), both alternatives
kept all three non-ASCII `w:t` runs in `word/document.xml` verbatim. BrewDoc replaced
Japanese and Gothic characters with question marks.

**Text.** Compare [the Markdown file](../../annotations/md-calamine-readme.json) and
[the text file](../../annotations/txt-nasa-giss-global-temperature-index.json) without whitespace,
newline or encoding normalization. MarkItDown matched TXT only.

## How to repeat the comparison

Use the [capture method](../../METHODOLOGY.md) with the same SHA-256-verified files
in sorted ID order, two passes per tool and a fresh process per file. The host ran
macOS 27.2.1 on ARM64 with CPython 3.12.14 and a 300-second timeout per invocation.
No cloud conversion or LLM was requested.

- **BrewDoc** used `python -B -m brewdoc.cli INPUT --out OUTPUT`. Compare the
  [readable projection](../../../FORMATS.md#static-inspection) separately from the inspection
  supplement. For the PDF width check, start at the first page anchor to skip metadata tables.
- **[Xberg 1.5.5](https://github.com/xberg-io/xberg/blob/v1.5.5/README.md#L485-L549)**
  used `xberg.extract` with `ExtractInput(uri=absolute_path)` and
  `ExtractionConfig(output_format="markdown", use_cache=False, disable_ocr=True)`.
  Treat result errors or no documents as failure. Join returned `content` strings with
  two newlines. All successful results reported native extraction.
- **[Microsoft MarkItDown 0.1.10](https://github.com/microsoft/markitdown/blob/v0.1.10/README.md#L87-L148)**
  used the `docx`, `outlook`, `pdf`, `pptx`, `xls` and `xlsx` extras with
  `MarkItDown(enable_plugins=False).convert_local(absolute_path).markdown`.

The two external adapters wrote UTF-8 output in a network-denied sandbox.
Across both passes, each tool repeated its per-file status and emitted Markdown
bytes. Refusals without output count only for status. BrewDoc also generated inspection
evidence, and the adapters incurred sandbox startup costs. The timings do not establish
a cross-tool speed ranking.

## Other options

[Docling](https://github.com/docling-project/docling/blob/v2.159.0/docling/datamodel/base_models.py#L146-L177)
maps 14 of these 15 extensions, excluding XLSB. Its [legacy XLS reader](https://docling-project.github.io/docling/usage/supported_formats/)
requires LibreOffice. It supports [OCR and local layout models](https://docling-project.github.io/docling/usage/advanced_options/)
for workflows that include scans. [Pandoc](https://pandoc.org/MANUAL.html#general-options)
provides readers and writers for markup and several office formats. Its PDF generation
feature does not imply a built-in PDF reader. Neither tool was measured here.
