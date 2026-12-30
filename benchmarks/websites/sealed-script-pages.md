# Sealed script pages

Sixty pages that scripts build and 15 reserves decided once whether BrewDoc 0.16.0 shows more of such pages than the
public 0.15.1. We tune BrewDoc on known pages, so a gain there proves little. This is the third set. We committed the rules
on this page before the draw. The [selection program](sealed-script-pages/select.mjs) is that of the second set,
unchanged. [sealed-script-pages.json](sealed-script-pages.json) holds the numbers and patterns that the programs use.

## Result

**Sealed on 2026-12-30 at 09:39 UTC and opened the same day at 10:46 UTC for 0.16.0: a gain is proved.** 8 pages are better than
with 0.15.1, none is worse, 52 are equal. That gives 0.78% in the sign test. A candidate of 0.16.0 finds 187 of 297 facts, 0.15.1
finds 155. On 20 of the 60 pages 0.16.0 finds none. One page fell out, a reserve took its place. During the opening
[one program failed and was changed](#what-is-public-when).
[Every page, the hosts left out and what we found about the better pages](../results/0.16.0/sealed-script-pages/README.md)

This set is used up. The rules below are unchanged.

## The sealed set

| Item | Value |
|---|---|
| Commit of the rules | [`15512e7`](https://github.com/kochetkov-ma/brewdoc/commit/15512e7783ceedf80d3bc2f8926adfb949df86c0) |
| Time `T` | 2026-12-30 05:01:02 UTC |
| Its `ci` run | [52683551690](https://github.com/kochetkov-ma/brewdoc/actions/runs/52683551690), created at 05:02:38 UTC, cancelled later |
| drand quicknet round | 35269033, published at 06:01:03 UTC |
| Draw | first loads from 06:01 to 06:57 UTC, second loads until 07:57 UTC |
| Extra draw | first loads from 08:05 to 08:31 UTC, second loads until 09:32 UTC |
| SHA-256 of `result.tgz.enc` | `d9804ee26a0b0ab724ad5d6f155d9d47625823a41308a1dcadc08ff5ca65d379` |

| Class | Pages 1 to 60 | Reserves 61 to 75 |
|---|---:|---:|
| React | 20 | 6 |
| Other | 16 | 4 |
| Vue | 15 | 4 |
| Angular | 7 | 1 |
| Web components | 2 | 0 |
| All | 60 | 15 |
| Facts | 297 | 72 |

The first 11,377 hosts of the draw were examined. 148 pages passed the first load, 139 of them also the second. Reading
the pages of the first draw left out some of them, and too few reserves remained. So the draw went on in the same order
until about 40 more pages had passed the first load.

**Facts.** We read rule 6 to include lines with personal details of private people, not only their posts, and lines
about cookies in a site's own policy. 27 facts were struck: no advertisement, 10 cookie lines and 17 lines about private
people. Three of the 17 were on a page that rule 2 leaves out as well. That page counts under rule 2. Six other pages
kept fewer than four facts and were replaced.

**Check pages.** The pattern of the selection program misses some of them. After the draw and before the sealing we
therefore read the raw HTML of all pages with signs of a check. We read "other check" in rule 2 like this: the site
sends the page only after a script has passed or solved something. Plain redirects are no check. This left out 16 pages.
One of them may only number its visitors, and one showed the check to plain requests but not to the browser. The program
has no step for this, so `STRIKES.tsv` in the archive lists all five facts of each of these pages, as it does for rule 8.

Nobody had seen a result of BrewDoc for the drawn pages when these decisions were made.

| Hosts left out, by reason | Rule | Count |
|---|---:|---:|
| Raw HTML has more than 60 words | 3 | 4,120 |
| Known to us | 1 | 2,092 |
| No answer | 2 | 1,936 |
| `robots.txt` refuses | 2 | 992 |
| Status other than 200 | 2 | 855 |
| Leads to another site | 2 | 713 |
| Few words in the browser | 3 | 142 |
| No script | 3 | 108 |
| Check page, found by the program | 2 | 103 |
| Few candidate lines | 6 | 55 |
| Login | 2 | 43 |
| Not HTML | 2 | 42 |
| Limits | 7 | 40 |
| Adult content | 2 | 25 |
| Check page, found by reading | 2 | 16 |
| Fewer than four facts after the strikes | 6 | 6 |
| Browser failed | 2 | 5 |
| Few lines in both loads | 6 | 4 |
| Unknown program | 8 | 4 |
| Network error in the selection program | none | 1 |
| All | | 11,302 |

## What is compared

| Version | Build | SHA-256 of the wheel |
|---|---|---|
| Old | public BrewDoc 0.15.1 | `61b22c2d447b105bc88f550ba42d842a7d1d9f47bdae049643534934594c27f7` |
| Candidate | BrewDoc 0.16.0, commit `7842c21` | `1f284f71c7f38fd7826cc2d5200dca8832f8167264b36a7171c53b994b4c8356` |

If a check of known pages forces another candidate, its commit and hash replace these before the opening. The rules and
the drawn pages stay. Chromium is the browser that chooses the facts and shows whether a page still has them.

We changed the candidate on 2026-12-30, after the sealing and before the opening. No check asked for it: we wanted to
explain `--render-js always` better. The first one was commit `6270200`. In the package only help text and README differ.

## All sets

All three are used up. In the first two a gain is not proved, in the third it is.

| Set | Compared | Pages | Better | Worse | Facts found | Details |
|---|---|---:|---:|---:|---|---|
| First, 2026-12-27 | candidate of 0.13.0 with 0.12.1 | 30 | 9 | 2 | 68 and 32 of 150 | [result](../results/0.13.0/sealed-script-pages/README.md), [rules and seal](https://github.com/kochetkov-ma/brewdoc/blob/v0.13.0/benchmarks/websites/sealed-script-pages.md) |
| Second, 2026-12-28 | candidate of 0.14.0 with 0.13.0 | 60 | 3 | 0 | 128 and 113 of 300 | [result](../results/0.14.0/sealed-script-pages/README.md), [rules and seal](https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/benchmarks/websites/sealed-script-pages.md) |
| Third, 2026-12-30 | candidate of 0.16.0 with 0.15.1 | 60 | 8 | 0 | 187 and 155 of 297 | [result](../results/0.16.0/sealed-script-pages/README.md), rules and seal on this page |

The first two taught us what to change:

- **30 pages were too few.** With as many better and worse pages in proportion, 30 pages prove a gain in 47 of 100
  draws, 60 pages in 84. The second and third set have 60.
- **One site sent two different answers to the same request**, 351,670 or 4,045,640 bytes. Rule 5 came with the second set.
- **Pages lose their facts within hours.** Two news pages did so in the first set. There are 15 reserves since then
  instead of 10.
- **All three better pages of the second set run one program**, which the first set also held under other host names.
  Rule 8 is new.
- **The round was known too early.** In both sets it came at most 3 seconds after `T`, before anybody else could see the
  rules. Now it comes 60 minutes later.
- **Posts of private people do not belong in a public list of facts.** Rule 6 now lets the reviewer strike them.

## The draw

1. **List:** Tranco list [49PKX](https://tranco-list.eu/list/49PKX/1000000) of 2026-12-26, ranks 1 to 100,000, as for both
   earlier sets. The JSON file gives the SHA-256 of `top-1m.csv`.
2. **Chance:** drand chain `52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971` (quicknet, one round every
   3 seconds). `T` is the committer time of the commit that adds the rules of this set, as pushed before the draw. The
   first round later than 60 minutes after `T` counts: number `floor((T + 3600 - 1692803367) / 3) + 2`. Its `randomness`
   value, 64 lowercase hexadecimal digits, is `R`. Nobody can know it when the rules become public.
3. **Order:** the hosts are examined by rising SHA-256 of the text `R:host`.

`https://api.drand.sh/<chain>/public/<round>` returns the round. Anyone can repeat this order. To check that the rules came
first, compare `created_at` of the `ci` run in
`https://api.github.com/repos/kochetkov-ma/brewdoc/actions/runs?head_sha=<commit>` with the time of the round,
`1692803367 + 3 * (number - 1)` in Unix seconds: the run has to be earlier. After the draw we name the commit, `T`, the
round and this run here.
[How to run the selection program](README.md#how-the-sealed-pages-were-chosen). Nobody else can repeat the whole choice:
sites change, and rules 1 and 8 need files that we keep private.

## Rules for a page

1. **Unknown to us.** A host is left out if an earlier BrewDoc test, document, report or candidate list names it, its
   parent or one of its subdomains. The list has 24,633 hosts. It covers every host examined for the first two sets,
   7,106 and 9,425, and what this repository, its issues, pull requests and releases and our working notes have named
   until now. The list stays private, the JSON file gives its SHA-256. After the opening we name the hosts that it removed.
2. **Allowed and open.**
   - The site answers with HTTPS under its own name, with or without `www`, and does not lead to another site.
   - `robots.txt` permits `*`. Status 401, 402, 403, 418, 429 or 5xx for `robots.txt` counts as a refusal.
   - A plain GET gives status 200 and HTML of at most 3 MB.
   - There is no login form, captcha or other check, and no adult content. The filter of Cloudflare for Families and a
     word pattern decide about adult content.
3. **Built by scripts.** The raw HTML has a script and at most 60 visible words, the browser shows at least 150. In
   scripts without spaces between words, two characters count as one word. The start page has to meet the limit of the
   raw HTML, otherwise the host is left out.
4. **Which page.** The browser opens the start page. The first five links in document order that stay on the host and
   have at least two path segments are tried. The first one that meets rules 2 and 3 is the page. If none does, the start
   page is, provided that it meets them.
5. **Same answer every time.** The raw HTML is loaded once with the first browser load and three times with the second.
   Each answer has to meet rules 2 and 3, and the largest may have at most 1.5 times the bytes of the smallest.
   Otherwise the page is left out.
6. **Facts.** A program chooses them from two browser loads at least one hour apart, in fresh sessions of the same
   Chromium.
   - A candidate is a line of 5 to 30 words that both loads show and all four answers lack, also as data in a script.
   - Navigation, header, footer, dialogs and consent notices do not count.
   - The candidates nearest to 10, 30, 50, 70 and 90% of the reading order are the five facts. A page with fewer than
     five candidates is left out.
   - A reviewer may strike advertisements, cookie lines and posts of private people but add nothing. A page with fewer
     than four facts left is replaced by the next one.
7. **Limits.** Pages are taken in the order of the draw, first the 60, then the reserves from those left. A page that would
   break a limit is left out.
8. **Unknown program.** After the second load a page is left out if it shares five or more script files, compared by
   SHA-256, with a recorded known page or with one chosen earlier in this draw.
   - A script file counts if it came with status 200 and a JavaScript type. Empty files and files of services that any
     site can embed, such as YouTube or Google Analytics, do not count. The JSON file lists these services. Their
     subdomains are included.
   - The chosen pages are compared in the order 1 to 75. The first one that shares too much is left out, the pages are
     chosen again by rule 7, and so on until none is left out.
   - The rule has a limit: it can only match pages that we have recorded and that load at least five script files that
     count. We have recorded 133 known pages, 60 of them from the second set. 73 of the 133 load that many. We no longer
     have the recordings of the first set, so only its host names are left out.
   - On the second set the rule leaves out two of the three pages with one program and keeps the other 58.

The limits of rule 7:

| Limit | Pages 1 to 60 | Reserves 61 to 75 |
|---|---:|---:|
| Per class | at most 20 | at most 6 |
| Per site type | at most 8 | at most 3 |
| Not in English | at least 12 | at least 3 |

The first mark found in the loaded page gives the class: an `ng-version` attribute is Angular, a `__reactFiber$` or
`__reactContainer$` property React, a `__vue_app__` or `__vue__` property or a `data-v-` attribute Vue, a `svelte-`
class Svelte, an open shadow root web components. Everything else is `other`. The site type is the pattern with the most
matches in title, description and text, the earlier one on a tie and `other` without a match. A page is in English if
twelve common English words make up at least 3% of its text.

No BrewDoc version runs on a candidate. Every host that is left out is recorded with its rule.

## What is public when

| Before the draw | Since the sealing on 2026-12-30 | After the opening |
|---|---|---|
| These rules and patterns, the selection program, hashes of both wheels | Commit of the rules, its CI run, time `T`, drand round, SHA-256 of the encrypted archive, pages per class, hosts left out per rule | Addresses, classes, site types and facts, hosts left out with their rule, results of every page |

The archive holds the list, facts, browser text and a recording of each page. The coordinator keeps its key. The
developers of the web engine see only totals until the opening is complete.

The files [round.json](sealed-script-pages/round.json) and [STRIKES.tsv](sealed-script-pages/STRIKES.tsv) beside the selection
program belong to this set, byte for byte as in the archive. Those of the second set are at `v0.14.0`:
[round.json](https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/benchmarks/websites/sealed-script-pages/round.json),
[STRIKES.tsv](https://github.com/kochetkov-ma/brewdoc/blob/v0.14.0/benchmarks/websites/sealed-script-pages/STRIKES.tsv).

Each line of `STRIKES.tsv` is the place of a host in the draw, counted from 0, and the number of a fact. It holds no text. Its 124
lines on 32 pages are of three kinds:

| Kind | Pages | Lines |
|---|---:|---:|
| Facts that the reviewer struck. Six of these pages stay in the set with four facts, six are left out by rule 6 | 12 | 24 |
| Check pages found by reading, rule 2, all five facts each. The reviewer had struck three of these facts as well | 16 | 80 |
| Unknown program, rule 8, all five facts each | 4 | 20 |

[left-out.json](../results/0.16.0/sealed-script-pages/left-out.json) names each host that is left out under its rule.

Five private programs apply rule 8 and open the set. Their SHA-256 shows whether we changed them:

| Program | SHA-256 |
|---|---|
| Rule 8, `unknown_program.py` | `878146151f563d3b2bf7661a869d1db0fbe0fa8e83a32f78b1b2ac56ee2ae767` |
| The opening, `open_set.py` | `f93c3a41701c7e7bba229145a8dab8cd76ac41b52d5fdda888666190929dd5a3` |
| Its loads in Chromium, `browser.mjs`, until 10:56 UTC on 2026-12-30 | `9048a5449be876f60389599b22a2ba2f7ce87450f68e5a76e0d4274f93f13b1c` |
| The same, changed during the opening | `b17e341de431dc0146374d866027619401d6d125e9a17b4ddd8ed4ee1cb935f0` |
| Its loads with BrewDoc, `live.py` | `d504f590983d2521583f2491270078cd9f286131358cb91213426578209f5ced` |
| Its check for time limits, `judge.py` | `c69d24b344137a152fa21976fc185586d76767422b9f9fd2332f5ba227c2a273` |

**Why `browser.mjs` changed:** it passed on only the first 64 KiB of a page's text, so the opening stopped after 87 of 360 loads. Now it
writes all bytes. How it loads and reads a page is the same. The 87 loads were kept, and the same command went on.

The public [facts.py](../competitors/facts.py) decides whether a text holds a fact. The opening uses a copy with the same
bytes.

The commit that adds the rules stays `15512e7783ceedf80d3bc2f8926adfb949df86c0`, and its time is `T`. A later commit, made
before the round, added only the last three hashes, the note about `facts.py` and this paragraph. It changed no rule.

## The opening

The archive is opened once, on the release candidate, after all reviews. The first complete result counts.

- 0.15.1, the candidate and Chromium load every page twice, in turn. Both BrewDoc versions run plain `--url` without
  options that change how a page is read. The better load of each counts.
- A page counts if Chromium still finds three of its facts. Otherwise the first unused reserve of the same class
  replaces it, or the first unused reserve if that class has none. Without a reserve the set gets smaller.
- A page is **better** if the candidate shows more of its facts than 0.15.1, **worse** if it shows fewer, otherwise equal.
  A refused page shows no fact.

An exact two-sided sign test over the better and worse pages decides. Equal pages do not enter it.

| Result | Condition |
|---|---|
| Gain proved | The test gives at most 5%, and more pages are better than worse |
| Loss proved | The test gives at most 5%, and more pages are worse than better |
| Gain not proved | Everything else, also if the candidate finds more facts in total |

A gain needs at least 6 better pages with no worse one, 8 with 1, 10 with 2 or 17 with 6. We publish the result, every
worse page and every page that fell out in each of the three cases, also if 0.16.0 is not released.
