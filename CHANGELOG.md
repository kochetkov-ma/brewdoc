# Changes

Changes for users, newest first. Versions from 0.9.1 on link to notes and downloads.

## [0.15.1](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.15.1) (2026-12-29)

Page scripts may now send data by default, as in a browser.

**First: what BrewDoc sends has changed**

- With `--url`, page scripts that run may send POST requests, which some pages need for content. 0.15.0 did this only with `--allow-post`. **The scripts can change something on a server, such as an order or a vote, and send data to any public site, trackers included.** Your logins and cookies are not sent. Two runs send it twice. [Details](docs/web-script-reference.md#post-requests)
- `--no-allow-post` switches this off. Then no POST is sent at all, also not the search of Hacker News, which 0.15.0 allowed with `--render-js auto` and `always`.
- `--allow-post` is the default and stays for older commands.

On six live pages chosen for their POSTs, 0.15.0 found 18 of 31 facts with `--allow-post`, 5 without: no general rate. [Results](benchmarks/results/0.15.0/README.md)

**Other changes**

- A POST without an answer fails alone after at most 5 seconds, or a sixth of `--timeout` if that is less. All together wait at most a third of `--timeout` and cost the scripts no time. In 0.15.0 one could use up their time.
- A POST to a private address is still never sent, but now fails alone. In 0.15.0 it could refuse the page.
- 75 POSTs with their CORS questions count beside the 150 other requests, in 0.15.0 among them.
- `acquisition.post` is in the receipt only if a script tried a POST, in 0.15.0 always with `--allow-post`.
- Fastly's check page is refused before its scripts run, in 0.15.0 after them and for another reason.

## [0.15.0](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.15.0) (2026-12-29)

`--allow-post` lets page scripts send data, and more pages load without it.

**New options for `--url`**

- `--allow-post` lets page scripts send POST requests. Off by default. **The scripts can then change something on a server, such as an order or a vote, and send data to any public site.** BrewDoc does not check what a POST does. Two runs send it twice. No login or cookie is added. [Details](docs/web-script-reference.md#post-requests)
- Each POST goes out once per run. A page that repeats one after its answer gets the first answer again and is `partial`. The receipt says in `acquisition.post` how many were sent and to which hosts and paths, never what they held.
- `--user-agent TEXT` sets the [name that servers and page scripts see](docs/web.md#the-name-that-sites-see).

**Look at these first, they can change your results**

- BrewDoc now calls itself `Mozilla/5.0 (compatible; BrewDoc/0.15)`, also in scripts. In 0.14.0 it was `brewdoc URL acquisition`, in scripts `brewdoc QuickJS-ng`. Sites can answer differently. One of 37 live pages lost all 5 checked facts in 7 of 8 loads: its ads then reach a script limit. If text is missing, try `--user-agent "brewdoc URL acquisition"`, which kept all 5.
- An empty page whose only script sets a cookie and reloads the page is loaded once more with this cookie, if the script has one of two known forms. 0.14.0 refused such pages. The cookie goes only to that site and is not stored. The receipt names it in `reload_cookie`. `--no-render-js` switches this off. [Details](docs/web-script-reference.md#a-page-that-only-sets-a-cookie)
- A page may run 600 timers, and 400 may wait. In 0.14.0 both were 200. If a 601st is due, you get the page as it is, in 0.14.0 an earlier state such as the page as loaded, both as `partial`. A page without text is refused. After 200, text shown briefly can be missed. [When the capture ends](docs/web-javascript.md#when-the-capture-ends)

**Fixes**

- Script requests with the content type of a form or plain text go to another site without asking its permission first, as in browsers.
- A script that sets `src` of a picture outside the page to a `data:` address now gets the event `error`, in 0.14.0 none, so it goes on if it handles that.
- `FormData` keeps the file name given to `append` and holds an empty file for an empty file field.
- Scripts can read the data of their own `Request` or a copy of it, such as with `text()` or `json()`.
- A PUT, PATCH or DELETE with data by `XMLHttpRequest` is not sent, but the receipt now names it.
- Pages with hundreds of thousands of table cells outside a table convert faster: a made-up 8 MB page with 1.3 million took 2 seconds, not 18.
- If an option value starts with `-`, the error says how to write it: `--sheet=-value`.

**Still not possible:** PUT, PATCH and DELETE requests, logins and pages that need a whole browser.

## [0.14.0](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.14.0) (2026-12-28)

Fixes for web pages that need scripts, and `--article` loses less text.

**The gain is not proved.** On 60 new pages that need scripts, drawn by lot, unseen by the developer, a candidate of 0.14.0 finds 128 of 300 facts, 0.13.0 113. 3 pages are better, none worse, but all 3 run one program that we knew, and our rule asks for 6. On the 60 known pages of our live comparison both find 109 of 109 facts on static, 104 of 112 on mixed and 67 of 112 on script pages. [Results](docs/benchmarks.md#which-tool-finds-the-facts-on-live-web-pages)

Then we fixed more defects. On recordings of these pages, with extra time, 0.14.0 finds 155 facts, 0.13.0 finds 121. 15 of the 155 need start pages we added later. Expect less on others.

**Look at these first, they can change your results**

- More web pages start their scripts: those that show only a `<title>` in the body, text for screen readers or a `<noscript>` text of the head, and those with a short main section that has a part marked `aria-busy="true"`. If they bring nothing better or the part stays marked, the result is `partial`. Such text gives way only to a page with the same words or at least 300 characters that is no login, error or notice. [When scripts run](docs/web-javascript.md#when-scripts-run)
- If a script sends an almost empty page to another address of the same site, BrewDoc follows it, also if the page has only this script, and from `example.org` to `www.example.org` or back. If that address fails or shows only a login, an error, a notice or under 300 characters without the words of the first page, you get the first page: `partial`. [Redirects](docs/web.md#redirects)
- Scripts write numbers, percent and common currencies in 26 languages as browsers do: `1.234,50 €` in German, before `1234.50 EUR`. Such pages are no longer `partial`. Dates, other currencies and regions such as Swiss German stay as they were, `partial`. [Other languages](docs/web-script-reference.md#other-languages)
- `--article` keeps blocks of linked pictures or headings unless they follow a longer text. On our 414 and 366 test pages none loses over half of its text any more, in 0.13.0 4 of the 414, two without a mark. More side text stays in return: precision falls by 0.001 to 0.002 and still misses our goal of 0.87. [Rules](docs/formats/html.md#options)
- Pages nested far too deeply are refused at once. Before, some ended BrewDoc without a message or ran far past `--timeout`.
- The bot check of BunkerWeb is refused by name, no longer converted.
- Links that end in an empty `#` or `?` lose it on Python 3.14 and 3.15 too. A link to `?` alone leads to the page without its query, as in a browser.

**Web pages with scripts**

- Pages built with Vue and similar tools no longer fail when their scripts mark the `style` of an element.
- Script files that the server labels with a wrong type, such as `text/plain`, run as in browsers.
- A script request to a refused address, such as another port, fails alone: `partial`. Before, the page was refused.
- Addresses with `/../` are resolved as in browsers. The label `charset=utf-8,gbk` no longer refuses a page.
- An `Authorization` header without a value, such as `Bearer null`, is left out. One with a value still stops the request.
- An `XMLHttpRequest` that sends data is always reported as `request_options_unsupported`, like `fetch`.
- If a script of an empty page opens another site, the page is refused and `reason` names that site.
- A page may run 5,000 promise jobs instead of 2,000. Attribute names in capitals, such as `onLoad`, work.

**Still not possible:** pages that get their content by sending data (POST), and pages that need a whole browser. [Tools that read more of them](docs/comparison.md)

## [0.13.0](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.13.0) (2026-12-27)

Web pages that need scripts: on 20 that we know BrewDoc finds 67 of 112 facts, before 4. On 30 drawn by lot it finds 68 of 150, before 32, and nothing on 15 of them: by our rule no proof of a gain. [Results](docs/benchmarks.md#which-tool-finds-the-facts-on-live-web-pages)

**Cost:** 20 recorded pages that need scripts take 4.6 times the processor work of 0.12.1 in total, and 91 instead of 53 MiB of memory (median). Pages that run no scripts take about 5% more, local files about the same. [Measured](docs/speed.md)

**Look at these first, they can change your results**

- `--article` also leaves out link lists, rows of cards below an article, footers, share buttons, cookie notices, form fields, short text before the title and, outside forums, comments. [Rules](docs/formats/html.md#options) and [scores](docs/benchmarks.md#which-tool-finds-the-main-text-of-a-saved-web-page)
- `--article` uses the whole page when it finds less than half of the text, or when more long paragraphs stand outside the main part. `article_fallback` is then `true`. The new `article_share` is the share of text kept.
- `--article` shows text that React sites send hidden, in its place.
- If scripts remove the content of a page, you get it as loaded, an earlier state or its summary for search engines. [Which page wins](docs/web-javascript.md#which-page-wins)
- If the scripts of an empty page show only an error message, a named cookie window, share links or a breadcrumb, you get its summary for search engines (JSON-LD or `<noscript>`) from 200 characters on. Otherwise the page is refused [with the reason](docs/web.md#when-a-page-is-refused). Content beside an error message stays.
- More pages start their scripts: those without readable text that link a script file or import a module, and those that show only `Loading...`, also beside a menu.
- More pages are `partial`: if they still show `Loading`, also in German, French, Spanish, Portuguese or Russian, or if scripts wait for a worker, a database or a font.
- `promise_completion_unobservable` appears only if [work may be missing](docs/web-javascript.md#why-a-capture-is-partial).
- Fewer pages are refused as a captcha: its address in page settings does not count, nor a reCAPTCHA that only rates visits beside 200 characters of text.
- After scripts ran, the text of closed `<details>` is printed too.

**Web pages with scripts**

- `first_cause` in the receipt names [what stopped a page first](docs/web-javascript.md#the-first-cause).
- Small test pages built with Angular, Alpine, Lit, Stencil, SvelteKit and htmx show the data that they request if they are empty at first. Beside other text it can stay missing: try `--render-js always`. Components can be nested and hold content from the server.
- Scripts find [many more functions](docs/web-script-reference.md), such as `FormData`, `ReadableStream`, import maps and `HEAD` requests, and may change built-in ones.
- Scripts may send [their own headers](docs/web-script-reference.md#requests-of-scripts), to other sites only with permission, but never cookies or logins.
- Scripts format numbers, money, dates and plurals in English, such as `$1,234.50`. [Other languages and time zones](docs/web-script-reference.md#other-languages) no longer stop a page: they show `2026-12-27`, `1234.50 EUR` and UTC, marked `partial`.
- Numbers that count up and parts that fade in show their last state. Lists that load more at their end show up to five more parts.
- Pages with random numbers always give the same Markdown.
- Pages with core-js keep the class names of their elements. Old SVG links (`xlink:href`) and data gzipped twice are read.

**Limits**

- A web page may need 150 requests instead of 100. Broken answers now count against the 32 MiB in total. A too large data answer no longer costs the whole page.
- Scripts may use 2 seconds of work per step (before 0.25), 128 MiB of memory (64) and 1 MiB of stored text (64 KiB). The engine process may use 448 MiB (256). [All limits](docs/limits.md#scripts)
- A script that calls itself without end gets an error and no longer refuses the page.
- With `--url`, the headers of an answer are [limited too](docs/limits.md#web-addresses). Addresses whose path starts with `//` are requested as written.

**Installation**

- Without Python: [`install.sh`](INSTALL.md#containers) installs BrewDoc with one line on Debian, Ubuntu, Alpine, Amazon Linux and AlmaLinux. Or copy it from the image `ghcr.io/kochetkov-ma/brewdoc`.
- Downloads and npm packages for Linux ARM64 and for Alpine, x64 and ARM64. [Platforms](INSTALL.md#platforms)
- `brewdoc --self-check` also runs a web script and says if there is no folder for temporary files.

## [0.12.1](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.12.1) (2026-12-25)

- Pictures from an encrypted PDF that opens without a password are decrypted, and large ones no longer take minutes.
- A readable web page whose scripts hit a limit or run out of time gives a partial result, no refusal.

## [0.12.0](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.12.0) (2026-12-22)

**Security:** with `--url`, a hostile server could go around the size limit of a page and fill your computer's memory. 0.12.0 fixes this. Please update all earlier versions.

**Look at these first, they can change your results**

- The Markdown file ends with a short `## Source summary` if there is something to list. The data of the former sections `Links`, `Active content` and `Extracted content` is in a separate file: `--artifact inspection/report=report.json`.
- `--body-only` writes no source data. Its headings start at `#`, and sheet names are always printed.
- Workbook cells show units, dates and whole numbers as people do: `12.34%`, `2024-03-15`, `50` instead of `50.0`. The cell address no longer stands in the cell. Empty formatted cells are listed below the table.
- Word and OpenDocument chapters start only at Title and Heading 1, so `unit_keys` in the receipt changes.
- A typed `#` or `*` in Word, PowerPoint and OpenDocument files stays text.
- The receipt lists fewer `artifacts` and gains `artifacts_total` and `hint`. The text of `reason` changed for many refusals.
- A document or page without readable text is refused.
- Some wrong commands exit with 2 instead of 1. `--out` and `--artifact` refuse names of other input formats, such as `a.docx`.
- Workbooks above 2,000,000 filled cells and cut `.xlsb` sheets are refused.
- In Python `render_pdf()`, `render_doc()` and `render_presentation()` write `10^6` and `H_2O`. Before, `10⁶` became `106`.
- PDF text: headings and lists are Markdown, lines of a paragraph are joined, and tables have other rows and headers.
- `pip install brewdoc` no longer installs pdfplumber, Pillow and pypdfium2. If your code needs one, install it yourself.
- A PDF with a page that unpacks to more than 64 MiB is refused.
- A web page that reaches a limit for scripts gives its original content as a partial result, no refusal.
- A web page opened by `https` no longer loads scripts and data by `http`.

**More complete**

- Word, PowerPoint and OpenDocument: lists, merged cells, links, notes, formulas and descriptions of pictures. Word also heading levels, numbers and emphasis.
- HTML and EPUB: formulas, powers, code and task lists. HTML files may have up to 32 MiB, before 8, and end in `.htm`.
- PDF: columns, side boxes and pages set sideways print in reading order, repeated headers and footers once. Form values, raised and lowered text and more complete tables. [Known problems](docs/formats/pdf.md#known-problems)
- Mail: damaged, mislabelled and multi-part messages convert, and the receipt names what could not be read.
- Websites: the type of a document comes from its content, page redirects are followed, and refusals name a cause.

**Faster, smaller and easier to use**

- A saved web page takes about 30% less processor work than in 0.11.1. PDF files take from 60% less to 68% more. Longer scripts can take more, small files less.
- A Python install needs about 36 instead of 57 MB on an Apple silicon Mac. Standalone downloads are about half as large.
- Command line: `--version`, `-o`, `--output`, `python -m brewdoc` and hints.
- npm works with Node.js 24.21 to 26, HTML and web pages with Python 3.15.

[Full list of 0.12.0](https://github.com/kochetkov-ma/brewdoc/blob/v0.15.0/CHANGELOG.md#0120-2026-12-22)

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

- 0.9.0 (2026-12-15): `--fetch-css` leaves out text that a page's style sheets hide. PDF: all characters are kept, and tables keep empty fields, merged labels and header rows.
- 0.8.0 (2026-10-27): A source report for all 15 formats lists links, scripts, macros and attachments and can save them. Workbook cells keep their real position.
- 0.7.1 (2026-10-19): Pages that need a browser convert at least their built-in summary. `--url` uses the certificates of the operating system.
- 0.7.0 (2026-10-19): `--render-js auto` runs scripts only where they are needed. Captcha, login and empty script pages are refused by name. `--no-links` drops link addresses. Mislabelled character sets are repaired.
- 0.6.0 (2026-10-18): Cleaner Markdown with few escapes, and `--body-only`. `--url` also reads PDF, Office and other documents. `--article` keeps the whole page when it finds no article.
- 0.5.0 (2026-10-14): New formats: ODT, ODP, EML, Markdown and text.
- 0.2.0 to 0.4.1 (2026-10-11 to 2026-10-13): PDF, Word, PowerPoint, workbooks, HTML, then EPUB, `--url`, downloads, npm packages and `--article`.

Up: [BrewDoc](README.md) · Next: [Installation](INSTALL.md)
