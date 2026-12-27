# Sealed script pages

Thirty pages that scripts build and ten reserves will decide once whether a later BrewDoc release shows more of such
pages than 0.12.1. We tuned BrewDoc on the [60 known live pages](../competitors/live-pages.json), so a gain there proves
little. The rules on this page were committed before the draw and before any candidate was opened.
[sealed-script-pages.json](sealed-script-pages.json) holds every number and pattern that they use.

## Result

**Opened on 2026-12-27 for 0.13.0: a gain is not proved.** 9 pages are better than with 0.12.1 and 2 are worse, but with 2
worse pages the rules ask for 10 better ones. 0.13.0 finds 68 of 150 facts, 0.12.1 finds 32.
[Every page, the hosts left out and what we found about the two worse pages](../results/0.13.0/sealed-script-pages/README.md)

The [selection program](README.md#how-the-sealed-pages-were-chosen) is public too. This set is used up. The rules below are
unchanged.

## The draw

1. **List:** Tranco list [49PKX](https://tranco-list.eu/list/49PKX/1000000) of 2026-12-26, ranks 1 to 100,000. The JSON
   file gives the SHA-256 of `top-1m.csv`.
2. **Chance:** drand chain `52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971` (quicknet, one round every
   3 seconds). `T` is the committer time of the commit that adds this page. The first round after `T` counts: number
   `floor((T - 1692803367) / 3) + 2`. Its `randomness` value, 64 lowercase hexadecimal digits, is `R`.
3. **Order:** the hosts are examined by rising SHA-256 of the text `R:host`.

`https://api.drand.sh/<chain>/public/<round>` returns the round. Anyone can repeat this order.

## Rules for a page

1. **Unknown to us.** A host is left out if an earlier BrewDoc test, document, report or candidate list names it, its
   parent or one of its subdomains. That list has 6,452 hosts and includes 600 hosts of a trial count. The JSON file
   gives its SHA-256.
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
5. **Facts.** A program chooses them from two loads at least one hour apart, in fresh sessions of the same Chromium.
   - A candidate is a line of 5 to 30 words that both loads show and the raw HTML lacks, also as data in a script.
   - Navigation, header, footer, dialogs and consent notices do not count.
   - The candidates nearest to 10, 30, 50, 70 and 90% of the reading order are the five facts. A page with fewer than
     five candidates is left out.
   - A reviewer may strike advertisements and cookie lines but add nothing. A page with fewer than four facts left is
     replaced by the next one.
6. **Limits.** Pages are taken in the order of the draw. A page that would break a limit is left out.

| Limit | Pages 1 to 30 | Reserves 31 to 40 |
|---|---:|---:|
| Per class | at most 10 | at most 4 |
| Per site type | at most 4 | at most 2 |
| Not in English | at least 6 | at least 2 |

The first mark found in the loaded page gives the class: an `ng-version` attribute is Angular, a `__reactFiber$` or
`__reactContainer$` property React, a `__vue_app__` or `__vue__` property or a `data-v-` attribute Vue, a `svelte-`
class Svelte, an open shadow root web components. Everything else is `other`. The site type is the pattern with the most
matches in title, description and text, the earlier one on a tie and `other` without a match. A page is in English if
twelve common English words make up at least 3% of its text.

No BrewDoc version runs on a candidate. Every host that is left out is recorded with its rule.

## What is public when

| Now | After the opening |
|---|---|
| These rules and patterns | Addresses, classes, site types and facts |
| After the selection: time `T`, drand round, SHA-256 of the encrypted archive, pages per class, hosts left out per rule | Hosts left out with their rule, the selection program, results of every page |

The archive holds the list, facts, browser text and a recording of each page. The coordinator keeps its key. The
developer of the web engine sees only totals.

## The sealed set

Sealed on 2026-12-27 at 09:43 UTC, before any change to the engine that alters which text is found. Only the reporting of
the [first cause](../../docs/web-javascript.md#the-first-cause) and `--article` were changed earlier.

| Item | Value |
|---|---|
| Time `T` | 2026-12-27 08:10:55 UTC, commit time of the rules |
| drand quicknet round | 35185231 |
| SHA-256 of `result.tgz.enc` | `4b7700b968a4481e96bc6e2825eb2f8511c96075c70b31f191c3e626ebc908d5` |
| Pages 1 to 30 | React 10, other 8, Vue 7, Angular 4, web components 1, with 150 facts |
| Reserves 31 to 40 | React 4, Vue 3, Angular 2, other 1, with 49 facts |

The browser of the second load crashed at 09:29 UTC. The 44 loads that failed only for this reason were repeated. The
reviewer struck six consent lines, which replaced one page, and no other fact.

| Hosts left out, by reason | Count |
|---|---:|
| Raw HTML has more than 60 words | 3,184 |
| No answer | 1,309 |
| `robots.txt` refuses | 702 |
| Status other than 200 | 620 |
| Leads to another site | 573 |
| Known to us | 190 |
| Few words in the browser | 127 |
| No script | 89 |
| Check page | 82 |
| Limits | 65 |
| Few candidate lines | 39 |
| Login | 36 |
| Not HTML | 31 |
| Adult content | 14 |
| Browser failed | 5 |

## The opening

The archive is opened once, on the release candidate, after all reviews. The first complete result counts.

- A page counts if the browser still finds three of its facts. Otherwise the first unused reserve of the same class
  replaces it, or the first unused reserve if that class has none.
- A page is better if the candidate shows more of its facts than 0.12.1, and worse if it shows fewer.
- The gain is proved if an exact two-sided sign test over the better and worse pages gives at most 5%, for example 6 to 0,
  8 to 1 or 10 to 2.
