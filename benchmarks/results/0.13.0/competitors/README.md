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
- **We know these 60 pages and developed 0.13.0 with them.** The scores say little about other pages.
- BrewDoc 0.13.0 has every fact that 0.12.1 has. On the 20 script pages it finds all facts of 10, a part of 4 and none of 6.
  It refuses these 6 with a reason, two of them as a captcha, although other tools could read them.
- **One value is uncertain.** Crawl4AI, waiting for a quiet network, reached the limit of 60 seconds on `mixed-094-ted.com`
  while the load was above the 3 cores: 5.9 before and 4.0 after. This was its first attempt. We never load a live page a
  third time, so it was not repeated. The page has 6 facts, so the row could have at most 91 instead of 85 of 112 mixed
  facts. The second attempt reached the limit too, at a load of 2.0 before and 2.4 after.
- `problems` in `results.json` still names this time limit, as the scorer wrote it.
- **Two places in `rows.md` were edited by hand:** the first lines, where the scorer had written "DO NOT PUBLISH" for the reason
  above, and the date of BrewDoc 0.12.1, where it had written "this release". Besides that only the links were changed.
- **Live results change from day to day.** The same versions of other tools found other numbers of facts
  [on 2026-12-22](../../0.12.0/competitors/live/rows.md): Crawl4AI 18 and now 38 script facts, Lightpanda without waiting
  17 and now 35. Compare only tools of the same run.
- The files hold scores, counts, costs, versions and commands, but no text of a page. They name the facts that a tool
  missed, as in [live-pages.json](../../../competitors/live-pages.json).
