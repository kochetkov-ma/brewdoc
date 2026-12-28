# BrewDoc

[![PyPI](https://img.shields.io/pypi/v/brewdoc)](https://pypi.org/project/brewdoc/)
[![CI](https://github.com/kochetkov-ma/brewdoc/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kochetkov-ma/brewdoc/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/github/license/kochetkov-ma/brewdoc)](https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/LICENSE)

**BrewDoc converts a document or a web page to Markdown and tells you what it left out.**

It is a command line program and a Python library for people and language models. Files are converted on your computer, without a cloud service, an AI model or OCR. The same file always gives the same result.

## Install

```sh
python -m pip install "brewdoc==0.14.0"
```

You need Python 3.12 or newer. If pip refuses with `externally-managed-environment`, use [a folder of its own][install] or [uv](https://docs.astral.sh/uv/). [Other ways][install]: pipx, npm, Homebrew or a download without Python.

**In a container** with Python use pip or [uvx][install]. Without Python, [one line][install] installs it on Debian, Ubuntu, Amazon Linux, AlmaLinux and Alpine.

## Convert your first file

```sh
brewdoc report.pdf --out report.md
```

`report.md` now holds the document. The terminal shows a receipt, one line of JSON. `"file_ok": true` means it worked, `"not_carried"` lists what is missing. If it failed, `"reason"` says why and `"hint"` says what to do.

## Example

A Word file with numbered headings, a list, a struck-out price and a footnote becomes:

```markdown
# 1 Delivery

The goods arrive within **10 working days**.[^1] See the [price list](https://example.org/prices).

## 1.1 Steps

1. Order
   - a) by mail
   - b) by phone
2. Payment

| Item | 2025 | 2026 |
| --- | --- | --- |
| Paper, 80 g/m² | ~~4.10~~ | 4.20 |

[^1]: Public holidays do not count.
```

This is the output with `--body-only`. Without it, the file also starts with a title, metadata and contents, and ends with a [short summary][summary] when the source holds more, such as macros.

## Six commands

| Command | Result |
|---|---|
| `brewdoc report.pdf --out report.md` | One file as Markdown |
| `brewdoc report.pdf --body-only --out report.md` | Only the text of the document |
| `brewdoc book.xlsx --sheet Q1 --out q1.md` | One sheet of a workbook |
| `brewdoc --url https://example.com/ --out page.md` | A web page or an online file |
| `brewdoc --url https://example.com/ --allow-post --out page.md` | A page whose scripts need POST. They can send data to any public site and change something on a server |
| `brewdoc page.html --article --out page.md` | The main article of a page |

[Options, exit codes, common mistakes][cli]

## Formats

| Format | Endings | What you get |
|---|---|---|
| [PDF][pdf] | `.pdf` | Headings, lists, tables, form values in reading order. Scans are refused |
| [Word][word] | `.docx` | Headings, numbers, lists, tables, links, notes |
| [Slides][slides] | `.pptx` `.odp` | Titles, lists, tables, speaker notes |
| [Spreadsheets][sheets] | `.xlsx` `.xlsm` `.xlsb` `.xls` `.ods` | Every filled cell with its unit or date |
| [OpenDocument text][odt] | `.odt` | Same as Word |
| [HTML][html] | `.html` `.htm` | Page content without menus and scripts |
| [EPUB][epub] | `.epub` | Chapters in book order |
| [Mail and text][mail] | `.eml` `.md` `.txt` | Headers, message, attachment names |

[Websites][web] can also be loaded by address. BrewDoc has no browser: pages that build their content with scripts often fail. [Other tools][comparison] are better for them. `--user-agent` sets the [name that sites see][web].

## Results

**Which tool reads PDF pages best?** 200 pages, no OCR, no AI models. 1.000 is perfect. We studied these pages while writing BrewDoc, so expect lower scores on new files. The table shows four of seven tools.

**anydoc and LiteParse are clearly better at tables.** BrewDoc and LiteParse are about equal in the rest. BrewDoc ran with `--body-only`. With its default output, which adds facts about the source, it is last in text order and tables.

| Tool | Text order | Tables | Headings |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | 0.926 | 0.623 | 0.831 |
| LiteParse 2.26.0 | 0.916 | 0.780 | 0.838 |
| anydoc 0.2.5 | 0.906 | 0.814 | 0.772 |
| MarkItDown 0.1.10 | 0.844 | 0.273 | 0.000 |

[All results and method][results] · [When another tool is better][comparison]

## Documentation

- **Use it:** [Installation][install] · [Command line][cli] · [Websites][web] · [Formats][formats] · [Python API][api]
- **Look it up:** [Receipt][receipt] · [Limits][limits] · [Scripts on web pages][js] · [Changes by version][changes]
- **For AI agents:** [llms.txt][llms]

Questions: [issues](https://github.com/kochetkov-ma/brewdoc/issues). License: [MIT](https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/LICENSE).

Related projects: [BrewPage](https://brewpage.app) publishes HTML, Markdown and files under a link · [its MCP server](https://github.com/kochetkov-ma/brewpage-openapi/tree/main/mcp-server) · [claude-brewcode](https://github.com/kochetkov-ma/claude-brewcode), plugins for Claude Code (its brewdoc plugin is a different tool) · [brewcode.app](https://brewcode.app) · [Yasna](https://yasna.bot), an assistant for Telegram and MAX

[install]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/INSTALL.md
[cli]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/cli.md
[web]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/web.md
[js]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/web-javascript.md
[formats]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/README.md
[pdf]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/pdf.md
[word]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/word.md
[slides]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/slides.md
[sheets]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/spreadsheets.md
[odt]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/opendocument.md
[html]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/html.md
[epub]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/epub.md
[mail]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/formats/mail-and-text.md
[api]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/python-api.md
[receipt]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/receipt.md
[summary]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/receipt.md#source-summary
[limits]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/limits.md
[results]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/benchmarks.md
[comparison]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/docs/comparison.md
[changes]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/CHANGELOG.md
[llms]: https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/llms.txt
