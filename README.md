# brewdoc

[![PyPI](https://img.shields.io/pypi/v/brewdoc)](https://pypi.org/project/brewdoc/)
[![CI](https://github.com/kochetkov-ma/brewdoc/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kochetkov-ma/brewdoc/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/kochetkov-ma/brewdoc)](https://github.com/kochetkov-ma/brewdoc/releases/latest)
[![MIT](https://img.shields.io/github/license/kochetkov-ma/brewdoc)](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/LICENSE)

**BrewDoc converts documents to Markdown and reports what it left out.** Each conversion
returns a JSON receipt. Independent source inspection lets you retrieve original artifacts
and check findings that the readable text omits. Local files convert deterministically
offline after installation, with no model weights, browser or runtime downloads.

The [15 supported extensions](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md)
cover PDF, DOCX, PPTX, ODT, ODP, EPUB, EML, HTML, XLSX, XLSM, XLSB, XLS, ODS, MD and TXT.
PDFs need a text layer. BrewDoc does no OCR. For websites, `--url` enables network access.
Since 0.11.0, `--url` runs JavaScript automatically when the page appears incomplete.
Use `--no-render-js` to keep scripts off. Linked stylesheets still require `--fetch-css`.

[Install](#install) · [Examples](#usage) · [Python API](#python-api) · [Websites](#explicit-url-acquisition)

**New in 0.11.1.** This release fixes lost rows, errors and dates in large workbooks, typically
above 100,000 cells in total, within the
[reader limits](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#zipxml-reader-limits).
If a sheet spans an extremely large range, dates in Excel formats can still appear as stored
numbers, and the sheet says so. If a sheet's values cannot be loaded within the limits,
conversion fails and names the sheet or its file part. EPUB text keeps numeric superscripts
such as 10⁶, which 0.11.0 wrote as 106. Closing the output early, as in
`brewdoc report.pdf | head -n 1`, no longer prints a Python traceback.
See [large workbooks](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#workbook-projection-and-artifacts).

**New in 0.11.0.** The Windows x64 standalone build now includes JavaScript support.
The Python package also includes the engine in a plain install for
Windows x64, Linux x64 and ARM64 (including Alpine) and Apple Silicon Macs.

**New in 0.10.0.** `--render-js auto` recognizes more pages waiting for content.
BrewDoc can follow same-page URL changes and wait for some delayed updates.
HTML tables keep positions for cells marked `aria-hidden="true"`, and code examples
keep line breaks between blocks. Partial captures now carry a warning in the JSON receipt.

On the [frozen website tests](https://github.com/kochetkov-ma/brewdoc/blob/v0.10.0/benchmarks/results/0.10.0/websites.md),
explicit `--render-js auto` recovered 49 of 55 ordered records, up from 29.
It recovered every expected record on 43 of 49 content pages, up from 24.
Live pages remained harder. On 28 independently checked live pages, both builds
recovered every required record exactly on just one page.
Manual review found enough information for the main task on 13 of the candidate's
28 pages and material gaps on the other 15.

**New in 0.9.2.** BrewDoc improves reading order in uneven PDF columns and keeps wrapped
fields together in two-column tables with clear row boundaries. DOCX text boxes stay
separate from surrounding text. DOCX tables keep empty rows and separate the text of
successive paragraphs and nested cells. Long runs of repeated styled blanks in ODS can
appear as ranges while the inspection report retains each cell.
Email inspection preserves body text and link offsets when headers and the following
blank line use different line endings.

## What survives conversion?

We ran each tool twice on the same [55 public files](https://github.com/kochetkov-ma/brewdoc/blob/v0.9.0/benchmarks/results/0.9.0/README.md)
across all 15 extensions, without requesting OCR, cloud conversion or an LLM. These files
also serve as regression tests.

| Check | BrewDoc 0.9.0 unless noted | [Xberg 1.5.5](https://pypi.org/project/xberg/1.5.5/) | [Microsoft MarkItDown 0.1.10](https://pypi.org/project/markitdown/0.1.10/) |
|---|---:|---:|---:|
| Core documents with nonblank output | 12/13 | 12/13 | 12/13 |
| Feature probes with nonblank output | 42/42 | 39/42 | 31/42 |
| **All files with nonblank output** | **54/55** | **51/55** | **43/55** |
| Sheet names kept as level-two headings in 22 workbooks | 54/54 | 33/54 | 24/54 |
| Government PDFs with the expected Markdown table width | 3/3 | 1/3 | 0/3 |
| MD and TXT files preserved byte for byte | 2/2 | 0/2 | 1/2 |
| Non-ASCII text runs preserved literally in one multilingual DOCX | 0/3 | 3/3 | 3/3 |
| **BrewDoc 0.9.1 focused rerun** on that DOCX | **3/3** | Not measured | Not measured |

**New in 0.9.1.** The CLI and `run()` preserve Unicode in DOCX and PPTX.
On [the multilingual DOCX](https://github.com/kochetkov-ma/brewdoc/blob/v0.9.0/benchmarks/annotations/docx-tika-testword-various.json),
character replacements fell from 18 to zero. Only the last row reports the focused rerun.
Static HTML keeps numeric superscripts such as 10²⁴. PDF tables distinguish a dash
with a raised footnote (`-^7`) from a negative value (`-7`).

Nonblank output can consist of headings or metadata alone. All three tools returned
nonblank output for the same 12 core files. BrewDoc refused the image-only scan. The other
two tools returned empty text. A matching table width alone cannot verify cell values.
See the [per-format comparison](https://github.com/kochetkov-ma/brewdoc/blob/v0.9.0/benchmarks/results/0.9.0/comparison.md)
and [performance measurements](https://github.com/kochetkov-ma/brewdoc/blob/v0.9.0/benchmarks/results/0.9.0/performance.md).

**New in 0.9.0.** The CLI and `run()` preserve decoded PDF Unicode and separate ruled
tables while keeping merged headers and empty cells in place. Ambiguous grids fall back
to layout text with a receipt notice. The EIA energy table went from 17 columns in 0.8.0
to the source's 16, preserving all 330 values. In our [source review](https://github.com/kochetkov-ma/brewdoc/blob/v0.9.0/benchmarks/results/0.9.0/quality.md)
that change brought the number of files without a material issue from 29 to 30.
The remaining 25 received warnings, including the scan.

On [six live JavaScript examples](https://github.com/kochetkov-ma/brewdoc/blob/v0.9.0/benchmarks/results/0.9.0/websites.md),
automatic rendering improved from 40/122 to 64/122 visible fields during 0.9.0 development.
It recovered all 12 product names and prices on one catalog page. Three examples still
missed every measured field. Use `--fetch-css` to check supported same-origin stylesheets.

<details>
<summary>Earlier versions and compatibility</summary>

- **0.8.0** added static inspection for all 15 extensions, exact payload retrieval and source
  findings alongside readable text. Inspection treats scripts as literal data.
- **0.7.1** added operating-system TLS trust for URLs, partial extraction from page titles,
  descriptions, JSON-LD and noscript content, and AWS WAF detection.
- **0.7.0** added `--render-js auto`, HTML `--no-links`, explicit captcha, login and script
  shell refusals, HTTP status, redirect and charset reporting, fallback decoding for
  mislabelled HTML and standard Markdown links for code and images.
- **0.6.0** added minimal Markdown escaping, `--body-only`, document URLs, legacy HTML
  charset support and whole-page fallback in article mode.
- **0.5.0** added ODT and ODP text and tables, selected MIME bodies, exact UTF-8 MD and
  TXT pass-through, workbook Unicode and datetime precision, DOCX compatibility fallback,
  textless PDF page reporting and fixes for captions, tables and math spacing.
- **0.4.1** added [ZIP/XML limits](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#zipxml-reader-limits)
  for DOCX, PPTX and workbook metadata and artifacts. Excessive work is refused before
  output writes. Values read by python-calamine and total process memory remain outside these limits.

</details>

## Install

Choose one method to install 0.11.1 from PyPI.

```sh
python -m pip install "brewdoc==0.11.1"
uv tool install --python 3.12 "brewdoc==0.11.1"
pipx install --python 3.12 "brewdoc==0.11.1"
```

Use a virtual environment for pip. Python 3.12+ is required; local and URL HTML need CPython 3.12-3.14.
[INSTALL.md](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/INSTALL.md) covers prerequisites, Windows, uvx, PATH, update and removal.
For standalone downloads, npm and Homebrew, check the [0.11.1 release](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.11.1)
for channel availability.

### Standalone downloads

Use downloads listed as available in the 0.11.1 release. Python and dependencies are bundled. Verify [SHA256SUMS](https://github.com/kochetkov-ma/brewdoc/releases/download/v0.11.1/SHA256SUMS) and keep the entire extracted directory.

[![Linux x64 download](https://img.shields.io/badge/Linux_x64-download-blue)](https://github.com/kochetkov-ma/brewdoc/releases/download/v0.11.1/brewdoc-0.11.1-linux-x64.tar.gz)
[![Windows x64 download](https://img.shields.io/badge/Windows_x64-download-blue)](https://github.com/kochetkov-ma/brewdoc/releases/download/v0.11.1/brewdoc-0.11.1-windows-x64.zip)
[![macOS ARM64 download](https://img.shields.io/badge/macOS_ARM64-download-blue)](https://github.com/kochetkov-ma/brewdoc/releases/download/v0.11.1/brewdoc-0.11.1-macos-arm64.tar.gz)

| Native target | Verification environment | JavaScript |
|---|---|---|
| Linux x64/glibc | Ubuntu 22.04, glibc 2.35 | Bundled |
| Windows x64 | Windows Server 2025 | Bundled |
| macOS ARM64 | macOS 15, Apple Silicon | Bundled |

Older OSes, Linux musl/ARM64 and macOS Intel are outside this binary set.
Windows is unsigned; macOS has an ad hoc signature without Developer ID/notarization.
Linux archives have checksums, without a detached publisher signature. [Download and launch](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/INSTALL.md#standalone).

### npm

[![npm](https://img.shields.io/npm/v/brewdoc)](https://www.npmjs.com/package/brewdoc)

npm targets Linux x64/glibc and macOS ARM64. Windows uses the GitHub native download or Python package.
Use npm/npx only when listed as available in [the release](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.11.1).
[INSTALL.md](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/INSTALL.md#npm-and-npx) contains exact-version installation, update and removal instructions.

### Homebrew

Use `kochetkov-ma/brew/brewdoc` only when the release lists it as available.
It installs the complete native bundle on macOS 15+ ARM64 or Linux x64 with system
glibc 2.35+. See [installation and lifecycle](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/INSTALL.md#homebrew).

## Usage

```sh
brewdoc file.pdf --out file.md
brewdoc --body-only paper.pdf --out paper.md
brewdoc book.epub --out book.md
brewdoc file.xlsx --sheet Calc --sheet Inputs --out book.md
brewdoc file.xlsm --artifact formula/sheet/000002=formulas.json
brewdoc file.xlsm --artifact vba/project/000001=vbaProject.bin
brewdoc file.pdf --artifact inspection/report=inspection.json --out file.md
brewdoc --self-check
```

`--sheet` is repeatable and workbook-only. Sheet names are exact and case-sensitive;
caller order retains full-workbook ordinals. `--artifact` is repeatable on every supported local route.
Use `inspection/report` for the full report; exact payload keys come from its artifact inventory.
Requests and output collisions are validated before writes. Paths resolve against the caller's directory;
`--out` creates parents. Readable refusal preserves existing Markdown; requested inspection
artifacts can still be written. Self-check is offline and has its own output.
`--body-only` drops the readable title, metadata, omissions, contents and unit anchors; unit headings stay
only for several units. Source findings and the receipt remain. See [body-only output](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#body-only-output).

## Markdown and receipts

Parsed document output uses `brewdoc.markdown/2`: quoted source title, Metadata, Artifacts,
Known omissions, Contents, then anchored units. Independent findings follow under Links,
Active content and Extracted content when present. PDF uses `page/000001`, workbooks `sheet/000001`,
PPTX/ODP `slide/000001`, and DOCX/EPUB/HTML/ODT/EML `chapter/000001`.
Empty declared units remain navigable. HTML, EPUB and EML omit form values and write
images with alt text as `![alt](src)`. The HTML reader keeps visible
button labels in content such as paragraphs and table cells. It never clicks buttons.
Omission notices describe that projection; inspection can recover additional original content.
See [static inspection](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#static-inspection) and [Markdown escaping](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#markdown-escaping).
Metadata holds source/selection/content hashes, conversion tallies and artifact capabilities;
it excludes paths, timestamps, permissions and host data. EPUB retains declared publication metadata.

UTF-8 `.md` and `.txt` use `brewdoc.markdown/passthrough/1`: exact source bytes with
no generated envelope, contents or anchors. BOM, whitespace, newline variants and absent
final newline survive; empty input succeeds. The receipt reports route `text`, kind `none`
and zero units. Without `--out`, the JSON receipt precedes the unchanged body bytes.

Conversion prints one JSON receipt line first. With `--out`, Markdown goes to the file;
without it, Markdown follows on stdout. Local receipts use `brewdoc.receipt/1`; URL receipts use `brewdoc.receipt/2`.

| Receipt fields | Meaning |
|---|---|
| `file_ok`, `reason` | Conversion success or named refusal |
| `receipt_schema` | Local brewdoc.receipt/1 or URL brewdoc.receipt/2 |
| `route`, `source`, `unit_kind`, `units` | Reader, local filename/redacted URL, content kind/count |
| `tables`, `text_regions`, `columns_split` | Conversion tallies |
| `dropped`, `broken_ligature_words` | Counted normalization; malformed font words are folded, not guessed |
| `not_carried` | Readable projection omissions; inspection has separate coverage |
| `inspection` | Source identity, capability status counts and report artifact key |
| `out` | Markdown path, or null for stdout |
| `markdown_schema`, `unit_keys` | Success-only schema and ordered readable source keys |
| `artifacts` | Available/requested artifacts, including inspection on readable refusal |
| `selected_sheets` | Caller-ordered names, only when selected |
| `article_fallback`, `charset_fallback` | Local HTML whole-page fallback and charset chosen by fallback, only when used |
| `acquisition` | URL provenance, HTTP status, redirects, challenge, charset, frozen snapshot and capture status |

Exit 0 means conversion, 1 refusal or, in the CLI, a reader that closed stdout early, and 2 invalid usage. Success does not prove content fidelity or complete JavaScript.
`run` and the CLI emit UTF-8 without BOM, with LF newlines for generated output.
The direct `render_pdf`, `render_doc` and `render_presentation` wrappers retain their ASCII projection.
Text pass-through retains the source UTF-8 encoding and newlines. CLI receipt JSON keeps ASCII escaping.
The same local file or frozen snapshot produces identical bytes; live pages can change.

## Python API

```python
import brewdoc

code, receipt, markdown = brewdoc.run("book.epub", out="book.md")
markdown, tally = brewdoc.render_html("page.html")
refs = brewdoc.list_book_artifacts("book.xlsm", sheets=("Calc",))
payload = brewdoc.read_book_artifact("book.xlsm", refs[0].key, sheets=("Calc",))
report = brewdoc.inspect_document("file.pdf")
refs = brewdoc.list_document_artifacts("file.pdf")
report_bytes = brewdoc.read_document_artifact("file.pdf", "inspection/report")
```

`run` accepts `sheets`, an `artifact_outputs` key-to-path mapping, `article`, `body_only` and `links`. Renderers include
`render_pdf`, `render_doc`, `render_presentation`, `render_epub`, `render_html` and `render_book`.
`read_formulas` provides typed formulas; `self_check` verifies installed routes. Local APIs never acquire URLs.
The document inspection APIs read the original source independently of these renderers.
To retrieve a payload, pass its exact listed key to `read_document_artifact`.
Existing workbook keys and APIs remain available.

## Explicit URL acquisition

`--url` fetches a public HTTP(S) page or supported document before local conversion.
Plain `--url` uses Auto with GET requests only. BrewDoc checks the
initial HTML and runs scripts only when it detects signs of missing content.
For published versions through 0.10.1, request Auto explicitly on supported platforms.

```sh
brewdoc --url https://quotes.toscrape.com/js-delayed/ --out quotes.md
```

For the Python package, use standard 64-bit CPython 3.12-3.14 on the targets below.
The `[render-js]` extra remains a compatibility alias.

| Installation | Static HTML | JavaScript |
|---|---|---|
| Python 0.11.1 on Windows x64 | Yes | Yes |
| Python 0.11.1 on Debian or Ubuntu (glibc), x64 or ARM64 | Yes | Yes |
| Python 0.11.1 on Alpine (musl), x64 or ARM64 | Yes | Yes |
| Python 0.11.1 on macOS ARM64 | Yes | Yes |
| Standalone 0.11.1 on Windows x64 | Yes | Yes |
| Standalone or npm 0.11.1 on Linux x64 (glibc) or macOS ARM64 | Yes | Yes |

See the [platform checks](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#python-package-compatibility)
for the test environments and coverage limits.

For static acquisition, use `--no-render-js` or `--render-js never`.
In releases through 0.10.1, omit `--render-js`. Bare `--render-js` means
`--render-js always`. It runs scripts on every admitted HTML page and can hit an engine
quota even when static conversion works. Content-Type and magic bytes select the reader
for HTML, PDF, Office, OpenDocument, EPUB, EML or text.

```sh
brewdoc --url https://example.com/article --out article.md
brewdoc --url https://books.toscrape.com/ --fetch-css --out catalog.md
brewdoc --url https://arxiv.org/pdf/1706.03762 --out attention.md
brewdoc --url https://example.com/article --render-js --timeout 30 --out article.md
brewdoc --url "https://hn.algolia.com/?q=rust" --render-js auto --out search.md
brewdoc --url https://example.com/article --no-links --out article.md
```

URL conversion checks embedded CSS for hidden content. Add `--fetch-css` to check linked
stylesheets from the same origin. This needs no browser or JavaScript installation.
If the sheets cannot be applied together, the receipt reports a partial capture.

Auto looks for evidence such as a script filling an empty container on a short page.
It can miss updates. The JS engine has no browser layout and never scrolls to load more.
In the receipt's `acquisition` object, check `capture_status`, `snapshot.kind` and `errors`.
When `capture_status` is `partial`, conversion succeeds with exit 0. The first stdout
line is still JSON, even with `--out`. Its `reason` ends with
`. Partial page capture. Some content may be missing.` The warning stays out of Markdown.

For a page still waiting for JavaScript, BrewDoc can return a partial summary if the
initial HTML supplies at least 200 usable body characters from JSON-LD or `noscript`.
The receipt records `javascript_required`. Without enough text, the shell refuses.
Detected challenges and login pages refuse at `challenge`.

`--no-links` (HTML only) keeps link text and omits destinations from the readable projection.
Default inspection findings and `inspection/report` retain the original destinations.
`--timeout` sets one waiting budget, default 30 seconds. A larger value may help a slow
download. The JavaScript waiting window stays capped at 12 seconds from request start.
Extra time cannot supply missing browser features. Cleanup and conversion can add time.
Public destinations, DNS, redirects, TLS, requests and bytes are validated.
Plain `--url` checks the engine only when a page needs scripts.
Explicit `--render-js auto` and `--render-js always` check it before any request.
Only those explicit modes allow the narrow credential-free HN Algolia search POST.
Local HTML never fetches or runs scripts. Conversion never downloads a runtime.
Timing-only expiry can preserve valid partial content; hard failures refuse output. [Full URL/JS limits](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#url-acquisition).

## Article mode

Introduced in 0.4.0. Use a channel listed as available in the release.

```sh
brewdoc page.html --article --out article.md
brewdoc --url https://example.com/article --article --out article.md
brewdoc --url https://example.com/article --render-js --article --out article.md
```

```python
code, receipt, markdown = brewdoc.run("page.html", article=True)
markdown, tally = brewdoc.render_html("page.html", article=True)
```

Article mode keeps visible `main` (or role main) content, or outer `article` content when no main
exists; articles outside a main are dropped when one exists. Page-chrome landmarks are skipped, but
a header inside an article or a nav inside main stays. A sole article
directly inside a body-level aside can qualify through a multirow data table.
Peer articles and multiple mains render in DOM order. When no candidate renders, the whole clean
page renders and the receipt adds `article_fallback: true`; selection never refuses for page
structure. There is no text scoring. Selection uses the recovered static HTML or frozen JS snapshot,
without layout or inferred author/date metadata. The source title is unchanged.

When content is selected, the receipt's `not_carried` and Markdown's Known omissions declare:
`body content outside the selected article or main subtree; complete page coverage is not claimed`.
The [article contract](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#article-selection)
defines selection, fallback and limits.

[Earlier source-package CI](https://github.com/kochetkov-ma/brewdoc/actions/runs/38431645006) passed on
Ubuntu 22.04 x64/glibc with CPython 3.13.15, and macOS 15 ARM64/Windows Server 2025 x64
with CPython 3.14.7. Each passed four independent wheel/sdist base/optional installs;
optional JS executed on Unix and refused before requests on Windows. These are selected
tested patches, not a claim about newer versions. These results predate the 0.5.0 changes.
CPython 3.12.14 retains the local macOS full-suite baseline and existing CI smoke checks.
Package evidence is separate from standalone binaries; other OS/minor combinations, free-threaded CPython and other
architectures remain untested here.
See [package compatibility](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md#python-package-compatibility).

[Format contracts](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/FORMATS.md) | [Corpus](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/benchmarks/CATALOG.md) | [Measurements](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/benchmarks/METHODOLOGY.md) | [Results](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/benchmarks/results/README.md)
[Releasing](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/RELEASING.md) | [Agent entry point](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/llms.txt) | [MIT license](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/LICENSE)

## Related projects

- [BrewPage](https://brewpage.app): free hosting for HTML, Markdown, JSON and files; each upload returns a shareable HTTPS link.
- [BrewPage MCP server](https://github.com/kochetkov-ma/brewpage-openapi/tree/main/mcp-server): npm package `brewpage-mcp` for publishing to BrewPage from MCP clients.
- [claude-brewcode](https://github.com/kochetkov-ma/claude-brewcode): plugin suite for Claude Code, with [documentation](https://doc-claude.brewcode.app). Its brewdoc plugin is a different tool from this brewdoc CLI.
- [brewcode.app](https://brewcode.app): home site of the Brew projects.
- [Yasna](https://yasna.bot): a personal AI assistant for work and family in Telegram and MAX.
