# Changes

What changed for users in each version, newest first.

Every version number from 0.9.1 on links to its full release notes and downloads. Older versions share one link.

## [0.13.0](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.13.0) (2026-12-27)

Many more web pages that need scripts show their content, others still fail. [How many](docs/web-javascript.md#the-engine)

**Look at these first, they can change your results**

- `--article` also leaves out link lists, rows of cards below an article, footers, share buttons, cookie notices, form fields, short text before the title and, outside forums, comments. [Rules](docs/formats/html.md#options) and [scores](docs/benchmarks.md#which-tool-finds-the-main-text-of-a-saved-web-page)
- `--article` uses the whole page when it finds less than half of the text, or when more long paragraphs stand outside the main part. `article_fallback` is then `true`. The new `article_share` is the share of the text that was kept.
- `--article` shows text that React sites send hidden, at its place on the page.
- If scripts remove the content of a web page, you get the page as loaded, an earlier state or its summary for search engines. [Which page wins](docs/web-javascript.md#which-page-wins)
- If the scripts of an empty page show only an error message, a named cookie window, share links or a breadcrumb, you get its summary for search engines if its JSON-LD or `<noscript>` text has at least 200 characters. Otherwise the page is refused and [the reason is named](docs/web.md#when-a-page-is-refused). Content beside an error message stays.
- More web pages start their scripts: those without readable text that link a script file or import a module, and those that show only `Loading...`, also beside a menu.
- More web pages are `partial`: if they still show `Loading`, also in German, French, Spanish, Portuguese or Russian, or if scripts wait for a worker, a database or a font.
- `promise_completion_unobservable` appears only if [work may be missing](docs/web-javascript.md#why-a-capture-is-partial).
- Fewer web pages are refused as a captcha: its address in the settings of a page does not count, nor does a reCAPTCHA that only rates visits beside 200 characters of text.
- After scripts ran, the text of closed `<details>` is printed too.

**Web pages with scripts**

- `first_cause` in the receipt names [what stopped a page first](docs/web-javascript.md#the-first-cause).
- Many pages built with Angular, Alpine, Lit, Stencil, SvelteKit or htmx now show the data that they request. Components work inside each other, and content that a server puts into them is shown.
- Scripts find [many more functions](docs/web-script-reference.md), such as `FormData`, `ReadableStream`, import maps and `HEAD` requests. They may change built-in functions and read web addresses as browsers do.
- Scripts may send [their own headers](docs/web-script-reference.md#requests-of-scripts), to other sites only with permission. Cookies and logins are never sent: a request that asks for cookies goes out without them.
- Scripts format numbers, money, dates and plurals in English, such as `$1,234.50`. [Other languages and time zones](docs/web-script-reference.md#other-languages) no longer stop a page: they show `2026-12-27`, `1234.50 EUR` and UTC, marked `partial`.
- Numbers that count up and parts that fade in show their last state. Lists that load more at their end show up to five more parts.
- Pages with random numbers give the same Markdown each time.
- Pages with core-js keep the class names of their elements. Old SVG links (`xlink:href`) and data packed twice with gzip are read.

**Limits**

- A web page may need 150 requests instead of 100. Broken answers now count against the 32 MiB in total. A too large data answer no longer costs the whole page.
- Scripts may use 2 seconds of work per step (before 0.25), 128 MiB of memory (64) and 1 MiB of stored text (64 KiB). The engine process may use 448 MiB (256). [All limits](docs/limits.md#scripts)
- A script that calls itself without end gets an error, as in a browser. Before, the whole page was refused.
- With `--url`, the headers of an answer are [limited too](docs/limits.md#web-addresses). Addresses whose path starts with `//` are requested as written.

**Installation**

- Containers and servers without Python: [`install.sh`](INSTALL.md#containers) installs BrewDoc with one line on Debian, Ubuntu, Alpine, Amazon Linux and AlmaLinux. Or copy the program from the image `ghcr.io/kochetkov-ma/brewdoc`.
- Downloads and npm packages for Linux ARM64 and for Alpine, x64 and ARM64. [Platforms](INSTALL.md#platforms)
- `brewdoc --self-check` also runs a script of a web page. If BrewDoc finds no folder for temporary files, it says so.

## [0.12.1](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.12.1) (2026-12-25)

- Pictures saved from an encrypted PDF that opens without a password are now decrypted, and large ones no longer take minutes.
- A readable web page is no longer refused when its scripts hit a limit or run out of time on a slow computer. You get a partial result.

## [0.12.0](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.12.0) (2026-12-22)

**Security:** with `--url`, a hostile server could go around the limit for the size of a page and fill the memory of your computer. This is fixed. All earlier versions with `--url` have the problem, so please update.

**Look at these first, they can change your results**

- The Markdown file ends with a short `## Source summary` instead of all source data, or with nothing when there is nothing to list. The sections `Links`, `Active content` and `Extracted content` are gone. Their data is in a separate file: `--artifact inspection/report=report.json`.
- `--body-only` writes no source data at all. Its headings start at `#`, and a sheet name is always printed.
- Workbook cells show units, dates and whole numbers as people write them: `12.34%`, `2024-03-15`, `50` instead of `50.0`. The cell address no longer stands in the cell. Empty formatted cells are listed below the table.
- Word and OpenDocument chapters start only at Title and Heading 1, so `unit_keys` in the receipt changes.
- Text of Word, PowerPoint and OpenDocument files is escaped, so a typed `#` or `*` stays text.
- The receipt lists fewer `artifacts` and gains `artifacts_total` and `hint`. The text of `reason` changed for many refusals.
- A document or web page without any readable text is refused.
- Some wrong commands end with exit code 2 instead of 1. `--out` and `--artifact` refuse file names of other input formats, such as `a.docx`.
- Workbooks above 2,000,000 filled cells are refused by name. A cut `.xlsb` sheet is refused too.
- The Python functions `render_pdf()`, `render_doc()` and `render_presentation()` write raised and lowered digits as `10^6` and `H_2O`. Before, `10⁶` became `106`.
- PDF text looks different: headings and lists are Markdown, lines of a paragraph are joined, tables have other rows and headers, and form values are part of the text.
- `pip install brewdoc` no longer installs pdfplumber, Pillow and pypdfium2. If your code imports one of them, install it yourself.
- A PDF with a page that unpacks to more than 64 MiB is refused.
- Some PDF files need up to 68% more work, mostly because their inspection report used to stop early and now reads further.
- When a web page reaches a limit for scripts, you get its original content as a partial result instead of a refusal.
- A web page opened by `https` no longer loads scripts and data from `http` addresses, as in a browser.

**More complete**

- Word: heading levels, automatic numbers, lists, links, notes, emphasis, formulas, text boxes as paragraphs of their own and descriptions of pictures.
- PowerPoint and OpenDocument: lists, tables with merged cells, links, notes, formulas and descriptions of pictures.
- HTML and EPUB: formulas, powers, deleted text, inline code, code languages, task lists and lists in table cells.
- HTML files may have up to 32 MiB, before 8. They may end in `.htm`.
- EPUB: larger books, and books with a fixed page layout.
- PDF: headings, nested lists and whole paragraphs. A heading comes from the bookmarks or from the print.
- PDF: columns, side boxes and pages set sideways print in reading order. A header or footer that repeats on three or more pages prints once. Page numbers are left out when BrewDoc recognizes them, Roman ones stay.
- PDF: the values of filled form fields print beside their labels, ticked boxes as `☒` and empty ones as `☐`.
- PDF: more tables come out complete. Missing edges are completed, and labels of several lines stay with their row. [Known problems](docs/formats/pdf.md#known-problems)
- PDF: raised and lowered text keeps its position, as in `10⁶` and `H₂O`. Fractions print as `1/2`. Arabic and Hebrew lines print in reading order.
- PDF: files with other bytes before the start or a damaged page list convert. A letter that the font does not name prints as `[font-glyph:FONT:CODE]`.
- PDF: the inspection report goes on when a picture is too large, and names it.
- Workbooks: raised and lowered text in a cell keeps its position. The report lists the comments of `.xlsb` files.
- Mail: damaged, mislabelled and multi-part messages convert, and the receipt names what could not be read.
- Websites: the type of a document comes from its content, page redirects are followed, and refusals name a cause. Scripts also run on nearly empty pages, but most pages that need scripts still fail, as in 0.11.0. A redirect by a script is reported. The load of your computer no longer decides which timers run.

**Faster, smaller and easier to use**

- 48 of 68 PDF files need 3 to 60% less processor work than in 0.11.1, but 16 need 7 to 68% more. [Measured](docs/benchmarks.md#speed-and-memory)
- A saved web page takes about 30% less processor work than in 0.11.1. Each of 50 real pages needs at least 23% less. Longer scripts can take more.
- Small files need less work, because only the reader of their format is loaded.
- An `.xlsb` with 2 million cells needs about 580 instead of 1,950 MiB of memory.
- A Python install needs about 36 instead of 57 MB on an Apple silicon Mac. BrewDoc contains the parts of [pdfplumber](https://github.com/jsvine/pdfplumber) (MIT) that it uses. With them and larger readers the package grew from 0.87 to 1.05 MB.
- Standalone downloads are about half as large. On Linux they need glibc 2.28 or newer, as in RHEL 8.
- Command line: `--version`, `-o`, `--output`, `python -m brewdoc`, help with examples and hints.
- npm works with Node.js 24.21 to 26, HTML and web pages with Python 3.15.
- New documentation, one page per topic.

## [0.11.1](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.11.1) (2026-12-22)

- Large workbooks no longer lose rows, errors or dates. Too large sheets are refused by name.
- ODS comments no longer appear as cell values. A formula saved without a result shows `[missing cached result]`.
- EPUB keeps powers: `10⁶` instead of `106`.
- `brewdoc report.pdf | head -n 1` ends without a Python error.
- A web page that breaks a hard limit is refused even when its scripts also time out.

## [0.11.0](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.11.0) (2026-12-19)

- `--url` runs the scripts of a page by itself when content is missing. `--no-render-js` switches this off.
- Scripts also work in the Windows download and, as a Python package, on Windows x64 and Alpine Linux.

## [0.10.1](https://github.com/kochetkov-ma/brewdoc/tree/v0.10.1) (2026-12-19)

- The Python package includes the engine for scripts. Only published on PyPI.

## [0.10.0](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.10.0) (2026-12-19)

- `--render-js auto` finds empty and loading sections and waits for late content.
- The receipt says when a capture is partial.
- Table values stay under their header when a page hides cells.

## [0.9.2](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.9.2) (2026-12-19)

- PDF: uneven columns are read in order, and wrapped fields of two-column tables stay together.
- Word: empty table rows stay, and text boxes, paragraphs and nested cells no longer run together.

## [0.9.1](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.9.1) (2026-12-15)

- Word and PowerPoint keep all characters, such as Japanese or Arabic text.
- HTML keeps powers such as `10²⁴`. In PDF tables a raised note number is no longer read as a negative value.

## [0.9.0 and earlier](https://github.com/kochetkov-ma/brewdoc/releases)

- 0.9.0 (2026-12-15): `--fetch-css` leaves out text that a page's style sheets hide. PDF: all characters are kept, and tables keep empty fields, merged labels and header rows. More single-page web apps convert.
- 0.8.0 (2026-10-27): A source report for all 15 formats lists links, scripts, macros and attachments, and lets you save each part. Workbook cells keep their real position.
- 0.7.1 (2026-10-19): Pages that need a browser convert at least their built-in summary. `--url` uses the certificates of the operating system.
- 0.7.0 (2026-10-19): `--render-js auto` runs scripts only where they are needed. Captcha, login and empty script pages are refused by name. `--no-links` drops link addresses. Mislabelled character sets are repaired.
- 0.6.0 (2026-10-18): Cleaner Markdown with few escapes, and `--body-only`. `--url` also reads PDF, Office and other documents. `--article` keeps the whole page when it finds no article.
- 0.5.0 (2026-10-14): New formats: ODT, ODP, EML, Markdown and text.
- 0.4.1 (2026-10-13): limits for Office packages.
- 0.4.0 (2026-10-13): `--article`.
- 0.3.3 (2026-10-13): package description only.
- 0.3.2 (2026-10-12): npm packages, installation guide.
- 0.3.1 (2026-10-11): downloads for Windows, macOS and Linux.
- 0.3.0 (2026-10-11): EPUB and `--url`.
- 0.2.0 (2026-10-11): PDF, Word, PowerPoint, workbooks and HTML.

Up: [BrewDoc](README.md) · Next: [Installation](INSTALL.md)
