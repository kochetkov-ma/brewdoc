# BrewDoc 0.14.0 and other tools on live web pages

The numbers behind the live pages in [Results](../../../../docs/benchmarks.md#which-tool-finds-the-facts-on-live-web-pages).
[How we measured](../../../competitors/METHODOLOGY.md#live-run-of-0140)

**On these 60 pages 0.14.0 finds the same facts as 0.13.0:** 109 of 109 static, 104 of 112 mixed and 67 of 112 script facts. No page
is better and none is worse.

| Part | Tables | All values |
|---|---|---|
| Live web pages | [rows.md](live/rows.md) | [results.json](live/results.json) |

Only this part was measured again. PDF pages, whole documents, readable files, saved pages of other tools, unknown PDF files and
the small language model are in the [0.12.0 results](../../0.12.0/competitors/README.md).

- Measured on 2026-12-28, 11:18 to 14:21 UTC, on GitHub's hosted `macos-15` computer, with commit `cec22ee`, a
  candidate of 0.14.0. The wheel hash in `results.json` is that of this commit. 0.13.0 is the public package.
- **The released 0.14.0 is not exactly the measured code.** After this run we fixed more defects in the code for web pages: the start
  of scripts on pages that only open another address, redirects between a site and its `www` host, `Symbol` keys, script
  types, addresses with `/../`, lists of charsets, script requests to refused addresses and the check for deep nesting. The live
  pages were not measured again with these fixes.
- **We know these 60 pages and developed BrewDoc with them.** The scores say little about other pages.
  [60 pages drawn by lot](https://github.com/kochetkov-ma/brewdoc/blob/v0.18.0/benchmarks/results/0.14.0/sealed-script-pages/README.md) say more.
- On the 20 script pages 0.14.0, like 0.13.0, finds all facts of 10, a part of 4 and none of 6. It refuses these 6 with a reason,
  two of them as a captcha, although other tools could read them. It marks the 4 as `partial`. 0.13.0 passed one of them,
  `script-054-framatube.org` with 1 of 6 facts, as complete.
- **Two values are uncertain.** Crawl4AI, waiting for a quiet network, reached the limit of 60 seconds in 12 captures on 7 pages. In
  7 of them, on these four pages, the load was above the 3 cores before or after the attempt:

  | Page | Facts | Load, first attempt | Load, second attempt |
  |---|---:|---:|---:|
  | `mixed-088-goodreads.com` | 5 | 2.3 → 4.9 | 2.6 → 4.7 |
  | `mixed-094-ted.com` | 6 | 3.7 → 4.1 | 2.4 → 8.2 |
  | `mixed-129-uniqlo.com` | 5 | 3.1 → 2.4 | 2.2 → 5.0 |
  | `script-045-uniprot.org` | 6 | 1.2 → 2.8 | 3.0 → 3.1 |

  Both attempts on each of them reached the limit and got 0 facts. We never load a live page a third time, so nothing was repeated.
  The row could therefore have at most 106 mixed and 106 script facts instead of 90 and 100.
- The other 5 of the 12 were at a load below 3: `static-008-who.int` twice, which got 0 of 6 facts, and one attempt each on
  `script-045-uniprot.org`, `mixed-090-letterboxd.com` and `static-022-datatracker.ietf.org`. The other attempt on the last two found all facts.
- Trafilatura reached the limit once, on `mixed-129-uniqlo.com` at a load of 1.9 → 1.1. The site refused its other attempt.
- The scorer marks only the first attempt of Crawl4AI on `mixed-094-ted.com`, because it asks for a load above 3 before and
  after. `problems` in `results.json` still names this one time limit, as the scorer wrote it.
- **Three places in `rows.md` were edited by hand:** the first lines, where the scorer had written "DO NOT PUBLISH" for this
  time limit, the date of BrewDoc 0.13.0, where it had written "this release", and the day on which BrewDoc was checked.
  Besides that only the links were changed.
- **Live results change from day to day.** The same versions of other tools found other numbers of facts
  [on 2026-12-27](https://github.com/kochetkov-ma/brewdoc/blob/v0.18.0/benchmarks/results/0.13.0/competitors/live/rows.md): Lightpanda without waiting 35 and now 20 script facts, Crawl4AI 38 and
  now 53. Compare only tools of the same run.
- The files hold scores, counts, costs, versions and commands, but no text of a page. They name the facts that a tool
  missed, as in [live-pages.json](../../../competitors/live-pages.json).
