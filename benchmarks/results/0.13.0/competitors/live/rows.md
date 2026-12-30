> **Three values are uncertain.** Crawl4AI, waiting for a quiet network, reached the 60 seconds on `static-008-who.int`,
> `mixed-094-ted.com` and `script-045-uniprot.org` in its first attempts while the computer was busy. We never load a live page
> a third time, so this was not repeated. Each page has 6 facts, so the row could have at most 103 of 109 static, 91 of 112
> mixed and 106 of 112 script facts instead of 97, 85 and 100. The second attempts, not on a busy computer, reached the limit too.

### Which tool finds the facts on live web pages?

Facts were read in a browser before any tool ran. The better of two attempts counts for every tool. Script pages: Lightpanda 1.0.10, waits for a quiet network finds the most, 112 of 112, BrewDoc 0.13.0, with --body-only finds 67.

| Tool | Static pages | Mixed pages | Script pages | Facts only scripts show |
|---|---:|---:|---:|---:|
| BrewDoc 0.13.0, with --body-only | **109** of 109 | 104 of 112 | 67 of 112 | 64 of 113 |
| BrewDoc 0.12.1, with --body-only | **109** of 109 | 104 of 112 | 4 of 112 | 3 of 113 |
| Trafilatura 2.4.0, default | 93 of 109 | 66 of 112 | 2 of 112 | 0 of 113 |
| Defuddle 0.19.13, default | 89 of 109 | 66 of 112 | 1 of 112 | 0 of 113 |
| webclaw 0.7.11, default | 89 of 109 | 105 of 112 | 1 of 112 | 4 of 113 |
| Lightpanda 1.0.10, default | **109** of 109 | 103 of 112 | 35 of 112 | 36 of 113 |
| Lightpanda 1.0.10, waits for a quiet network | **109** of 109 | **109** of 112 | **112** of 112 | **113** of 113 |
| Crawl4AI 0.9.6, default | 103 of 109 | 106 of 112 | 38 of 112 | 39 of 113 |
| Crawl4AI 0.9.6, waits for a quiet network | 97 of 109 | 85 of 112 | 100 of 112 | 97 of 113 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [60 public pages](../../../../competitors/live-pages.json), chosen by us before any tool ran

### What does a tool say when it finds nothing?

Failed means crashed, stopped at 60 s or at the memory limit, or an empty file reported as success: Trafilatura 2.4.0, default 2 × limit: time; Trafilatura 2.4.0, default 16 × empty; Lightpanda 1.0.10, default 10 × empty; Crawl4AI 0.9.6, default 6 × empty; Crawl4AI 0.9.6, waits for a quiet network 14 × limit: time; Crawl4AI 0.9.6, waits for a quiet network 2 × empty.

| Tool | Converted | Refused with a reason | Not supported | Failed |
|---|---:|---:|---:|---:|
| BrewDoc 0.13.0, with --body-only | 108 | 12 | 0 | 0 |
| BrewDoc 0.12.1, with --body-only | 94 | 26 | 0 | 0 |
| Trafilatura 2.4.0, default | 100 | 2 | 0 | 18 |
| Defuddle 0.19.13, default | 84 | 36 | 0 | 0 |
| webclaw 0.7.11, default | 94 | 26 | 0 | 0 |
| Lightpanda 1.0.10, default | 110 | 0 | 0 | 10 |
| Lightpanda 1.0.10, waits for a quiet network | 120 | 0 | 0 | 0 |
| Crawl4AI 0.9.6, default | 114 | 0 | 0 | 6 |
| Crawl4AI 0.9.6, waits for a quiet network | 104 | 0 | 0 | 16 |

[Raw results](results.json) · [Commands and versions](#versions-and-commands) · Test set: [60 public pages](../../../../competitors/live-pages.json), chosen by us before any tool ran

### Versions and commands

Checked on 2026-12-22, BrewDoc on 2026-12-27. All Python tools ran on Python 3.12.16.

| Tool | Version | Released | Licence |
|---|---|---|---|
| [BrewDoc](https://github.com/kochetkov-ma/brewdoc) | 0.13.0 | this release | MIT |
| [BrewDoc](https://github.com/kochetkov-ma/brewdoc) | 0.12.1 | 2026-12-25 | MIT |
| [Trafilatura](https://github.com/adbar/trafilatura) | 2.4.0 | 2026-11-23 | Apache-2.0 |
| [Defuddle](https://github.com/kepano/defuddle) | 0.19.13 | 2026-11-20 | MIT |
| [webclaw](https://github.com/0xMassi/webclaw) | 0.7.11 | 2026-12-16 | AGPL-3.0 |
| [Lightpanda](https://github.com/lightpanda-io/browser) | 1.0.10 | 2026-12-18 | AGPL-3.0 |
| [Crawl4AI](https://github.com/unclecode/crawl4ai) | 0.9.6 | 2026-11-20 | Apache-2.0 with an attribution clause |

This product includes software developed by UncleCode (https://x.com/unclecode) as part of the Crawl4AI project (https://github.com/unclecode/crawl4ai).

| Row | Command |
|---|---|
| BrewDoc 0.13.0, with --body-only | `brewdoc --url URL --body-only --out OUT.md` |
| BrewDoc 0.12.1, with --body-only | `brewdoc --url URL --body-only --out OUT.md` |
| Trafilatura 2.4.0, default | `trafilatura --markdown -u URL` |
| Defuddle 0.19.13, default | `defuddle parse URL --markdown` |
| webclaw 0.7.11, default | `webclaw URL --format markdown`. The release binary has no browser support |
| Lightpanda 1.0.10, default | `lightpanda fetch --dump markdown URL` |
| Lightpanda 1.0.10, waits for a quiet network | `lightpanda fetch --dump markdown --wait-until networkidle --wait-script true --wait-ms 30000 URL` |
| Crawl4AI 0.9.6, default | `crwl URL -o markdown` |
| Crawl4AI 0.9.6, waits for a quiet network | `crwl URL -c wait_until=networkidle -o markdown` |
