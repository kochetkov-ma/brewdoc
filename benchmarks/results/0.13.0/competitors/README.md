# BrewDoc 0.13.0 and other tools on live web pages

The numbers behind the live pages in [Results](../../../../docs/benchmarks.md#which-tool-finds-the-facts-on-live-web-pages).
[How we measured](../../../competitors/METHODOLOGY.md#live-run-of-0130)

| Part | Tables | All values |
|---|---|---|
| Live web pages | [rows.md](live/rows.md) | [results.json](live/results.json) |

Only this part was measured again. PDF pages, whole documents, readable files, saved pages of other tools, unknown PDF files and
the small language model are in the [0.12.0 results](../../0.12.0/competitors/README.md).

- Measured on 2026-12-27, 16:36 to 18:56 UTC, on GitHub's hosted `macos-15` computer, with commit `897dce8`, the release
  candidate. The wheel hash in `results.json` is that of this commit.
- The released 0.13.0 has later fixes of incomplete browser functions. The live pages were not measured again with it.
- **We know these 60 pages and developed 0.13.0 with them.** The scores say little about other pages.
- BrewDoc 0.13.0 has every fact that 0.12.1 has. On the 20 script pages it finds all facts of 10, a part of 4 and none of 6.
  It refuses these 6 with a reason, two of them as a captcha, although other tools could read them.
- **Three values are uncertain.** Crawl4AI, waiting for a quiet network, reached the limit of 60 seconds on three pages while
  the load was above the 3 cores before or after its first attempt:

  | Page | Load, first attempt | Load, second attempt |
  |---|---:|---:|
  | `static-008-who.int` | 3.1 → 1.6 | 1.0 → 1.8 |
  | `mixed-094-ted.com` | 5.9 → 4.0 | 2.0 → 2.4 |
  | `script-045-uniprot.org` | 4.6 → 2.4 | 1.5 → 2.0 |

  We never load a live page a third time, so nothing was repeated. Each page has 6 facts and got 0. The row could therefore
  have at most 103 static, 91 mixed and 106 script facts instead of 97, 85 and 100. The second attempts reached the limit too.
- The scorer marks only `mixed-094-ted.com`, because it asks for a load above 3 before and after. `problems` in
  `results.json` still names this one time limit, as the scorer wrote it. No other tool reached the limit at such a load.
- **Three places in `rows.md` were edited by hand:** the first lines, where the scorer had written "DO NOT PUBLISH" for this
  time limit, the date of BrewDoc 0.12.1, where it had written "this release", and the day on which BrewDoc was checked.
  Besides that only the links were changed.
- **A second run on a Mac gave BrewDoc 0.13.0 61 instead of 67 script facts**, all 6 on one page of `www.ebi.ac.uk`.
  [More about it](../../../competitors/METHODOLOGY.md#live-run-of-0130)
- **Live results change from day to day.** The same versions of other tools found other numbers of facts
  [on 2026-12-22](../../0.12.0/competitors/live/rows.md): Crawl4AI 18 and now 38 script facts, Lightpanda without waiting
  17 and now 35. Compare only tools of the same run.
- The files hold scores, counts, costs, versions and commands, but no text of a page. They name the facts that a tool
  missed, as in [live-pages.json](../../../competitors/live-pages.json).
