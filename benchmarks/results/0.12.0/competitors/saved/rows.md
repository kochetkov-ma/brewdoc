### Which tool finds the main text of a saved web page? 366 pages

F1: Trafilatura 2.4.0 leads with 0.883, BrewDoc 0.12.0 has 0.849. This difference is proven. Precision: Trafilatura 2.4.0 leads with 0.901, BrewDoc 0.12.0 has 0.786. This difference is proven. Recall: BrewDoc 0.12.0 leads with 0.980, Crawl4AI 0.9.6 has 0.953. This difference is proven. Unwanted text: Trafilatura 2.4.0 leads with 0.069, BrewDoc 0.12.0 has 0.250. This difference is proven. The test set calls 511 pages held out. 139 of them are also in its development part, byte for byte, so they are left out here.

| Tool | F1 | Precision | Recall | Unwanted text |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | 0.849 | 0.786 | **0.980** | 0.250 |
| BrewDoc 0.11.0 | 0.838 | 0.780 | 0.967 | 0.277 |
| Trafilatura 2.4.0 | **0.883** | **0.901** | 0.901 | **0.069** |
| Defuddle 0.19.13 | 0.872 | 0.874 | 0.917 | 0.095 |
| webclaw 0.7.11 | 0.806 | 0.755 | 0.941 | 0.186 |
| Crawl4AI 0.9.6 | 0.775 | 0.692 | 0.953 | 0.319 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) by Murrough Foley, the author of rs-trafilatura, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### And with each tool's own default?

F1: Trafilatura 2.4.0, default leads with 0.885, BrewDoc 0.12.0, default has 0.741. This difference is proven. Precision: Trafilatura 2.4.0, default leads with 0.906, BrewDoc 0.12.0, default has 0.626. This difference is proven. Recall: BrewDoc 0.11.0, whole page, file as written leads with 1.000, BrewDoc 0.12.0, default has 0.990, Crawl4AI 0.9.6, default has 0.998. This difference is proven. Unwanted text: Trafilatura 2.4.0, default leads with 0.065, BrewDoc 0.12.0, default has 0.378. This difference is proven.

| Tool | F1 | Precision | Recall | Unwanted text |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0, whole page | 0.834 | 0.754 | 0.989 | 0.359 |
| BrewDoc 0.11.0, whole page | 0.836 | 0.757 | 0.989 | 0.358 |
| BrewDoc 0.11.0, whole page, file as written | 0.030 | 0.015 | **1.000** | 0.982 |
| BrewDoc 0.12.0, default | 0.741 | 0.626 | 0.990 | 0.378 |
| BrewDoc 0.12.0, default, file as written | 0.683 | 0.556 | 0.991 | 0.400 |
| Trafilatura 2.4.0, default | **0.885** | **0.906** | 0.902 | **0.065** |
| Defuddle 0.19.13, with the page address | 0.872 | 0.873 | 0.916 | 0.095 |
| webclaw 0.7.11, default | 0.811 | 0.760 | 0.954 | 0.219 |
| Crawl4AI 0.9.6, default | 0.639 | 0.513 | 0.998 | 0.967 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) by Murrough Foley, the author of rs-trafilatura, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### On which kinds of pages is BrewDoc behind?

F1 per page type. BrewDoc is behind the best other tool on: article, forum, product, service.

| Page type | Pages | BrewDoc | Best other | Which |
|---|---:|---:|---:|---:|
| article | 177 | 0.886 | 0.949 | Trafilatura 2.4.0 |
| collection | 8 | 0.816 | 0.708 | Defuddle 0.19.13 |
| documentation | 40 | 0.942 | 0.939 | Defuddle 0.19.13 |
| forum | 50 | 0.757 | 0.818 | Defuddle 0.19.13 |
| listing | 36 | 0.781 | 0.740 | Trafilatura 2.4.0 |
| product | 1 | 0.928 | 1.000 | Trafilatura 2.4.0 |
| service | 54 | 0.790 | 0.822 | Trafilatura 2.4.0 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) by Murrough Foley, the author of rs-trafilatura, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### How large is the Markdown file of one saved page?

A larger file costs a model more tokens. The readable part leaves out BrewDoc's inspection data. For other tools both are the same.

| Tool | Readable part, median KB | File, median KB | Largest file, KB |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | 12.6 | 12.6 | 95.0 |
| BrewDoc 0.11.0 | 12.5 | 788.6 | 3882.6 |
| BrewDoc 0.12.0, whole page | 13.8 | 13.8 | 97.4 |
| BrewDoc 0.11.0, whole page | 13.6 | 788.8 | 3882.6 |
| BrewDoc 0.12.0, default | 15.7 | 17.3 | 101.4 |
| Trafilatura 2.4.0 | 8.0 | 8.0 | 60.9 |
| Trafilatura 2.4.0, default | 7.2 | 7.2 | 49.0 |
| Defuddle 0.19.13 | 9.1 | 9.1 | 100.2 |
| Defuddle 0.19.13, with the page address | 9.7 | 9.7 | 106.7 |
| webclaw 0.7.11 | 11.9 | 11.9 | 95.9 |
| webclaw 0.7.11, default | 12.0 | 12.0 | 96.0 |
| Crawl4AI 0.9.6 | 11.8 | 11.8 | 90.8 |
| Crawl4AI 0.9.6, default | 22.8 | 22.8 | 109.1 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) by Murrough Foley, the author of rs-trafilatura, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### How much work is one saved page?

Medians of new processes, start included. This computer does not count instructions. Rows marked as readable only are Python calls without the command line. The last column adds downloads of models and OCR data after a plus sign.

| Tool | Processor seconds | Memory, MB | Installed, MB |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | 0.17 | 25 | 36 |
| BrewDoc 0.11.0 | 0.31 | 52 | 57 |
| Trafilatura 2.4.0 | 0.17 | 30 | 28 |
| Defuddle 0.19.13 | 0.64 | 92 | 12 |
| webclaw 0.7.11 | 0.02 | 4 | 26 |
| Crawl4AI 0.9.6 | 2.79 | 310 | 1211 |
| BrewDoc 0.12.0, readable only | 0.08 | 18 | 36 |
| BrewDoc 0.11.0, readable only | 0.15 | 29 | 57 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [WCXB](https://github.com/Murrough-Foley/web-content-extraction-benchmark) by Murrough Foley, the author of rs-trafilatura, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Left out because the test set has no reference text for them: 6 pages. Pages where most tools stay below 0.1, so the reference may be wrong: 4.

### Versions and commands

Checked on 2026-12-22. All Python tools ran on Python 3.12.16.

| Tool | Version | Released | Licence |
|---|---|---|---|
| [BrewDoc](https://github.com/kochetkov-ma/brewdoc) | 0.12.0 | 2026-12-22 | MIT |
| [BrewDoc](https://github.com/kochetkov-ma/brewdoc) | 0.11.0 | 2026-12-19 | MIT |
| [Trafilatura](https://github.com/adbar/trafilatura) | 2.4.0 | 2026-11-23 | Apache-2.0 |
| [Defuddle](https://github.com/kepano/defuddle) | 0.19.13 | 2026-11-20 | MIT |
| [webclaw](https://github.com/0xMassi/webclaw) | 0.7.11 | 2026-12-16 | AGPL-3.0 |
| [Crawl4AI](https://github.com/unclecode/crawl4ai) | 0.9.6 | 2026-11-20 | Apache-2.0 with an attribution clause |

This product includes software developed by UncleCode (https://x.com/unclecode) as part of the Crawl4AI project (https://github.com/unclecode/crawl4ai).

| Row | Command |
|---|---|
| BrewDoc 0.12.0 | `brewdoc PAGE.html --article --body-only --out OUT.md` |
| BrewDoc 0.11.0 | `brewdoc PAGE.html --article --body-only --out OUT.md` |
| BrewDoc 0.12.0, whole page | `brewdoc PAGE.html --body-only --out OUT.md` |
| BrewDoc 0.11.0, whole page | `brewdoc PAGE.html --body-only --out OUT.md` |
| BrewDoc 0.12.0, default | `brewdoc PAGE.html --out OUT.md` |
| BrewDoc 0.12.0, readable only | `render_html(PAGE, article=True)` |
| BrewDoc 0.11.0, readable only | `render_html(PAGE, article=True)` |
| Trafilatura 2.4.0 | `extract(HTML, output_format="markdown", include_links=True, include_formatting=True, include_tables=True)` |
| Trafilatura 2.4.0, default | `trafilatura --markdown < PAGE.html` |
| Defuddle 0.19.13 | `Defuddle(document, undefined, {markdown: true, useAsync: false})` |
| Defuddle 0.19.13, with the page address | `Defuddle(document, URL, {markdown: true, useAsync: false})` |
| webclaw 0.7.11 | `webclaw --file PAGE.html --format markdown --only-main-content` |
| webclaw 0.7.11, default | `webclaw --file PAGE.html --format markdown` |
| Crawl4AI 0.9.6 | `crwl file://PAGE.html -o markdown-fit` |
| Crawl4AI 0.9.6, default | `crwl file://PAGE.html -o markdown` |
