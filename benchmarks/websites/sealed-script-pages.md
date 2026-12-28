# Sealed script pages

Sixty pages that scripts build and 15 reserves decide once whether the BrewDoc release after 0.13.0 shows more of
such pages than 0.13.0. We tune BrewDoc on known pages, so a gain there proves little. This is the second set. The rules
on this page and the [selection program](sealed-script-pages/select.mjs) were committed before the draw and before any
candidate was opened. [sealed-script-pages.json](sealed-script-pages.json) holds every number and pattern that they use.

## Result

**Sealed on 2026-12-28 at 12:12 UTC and opened the same day for 0.14.0: a gain is not proved.** 3 pages are better than with
0.13.0 and none is worse, but without worse pages the rules ask for 6 better ones. A candidate of 0.14.0 finds 128 of 300
facts, 0.13.0 finds 113. The three better pages belong to one platform, which the first set also held.
[Every page, the hosts left out and what we found about the three better pages](../results/0.14.0/sealed-script-pages/README.md)

This set is used up. The rules below are unchanged.

## The sealed set

| Item | Value |
|---|---|
| Time `T` | 2026-12-28 09:04:59 UTC, commit time of the rules |
| drand quicknet round | 35215112 |
| SHA-256 of `result.tgz.enc` | `c1af0c53267e6e1020dd99e38f29020c34bca437c2859bdeb398539b7fc4d761` |
| Pages 1 to 60 | React 20, Vue 19, other 15, Angular 6, with 300 facts |
| Reserves 61 to 75 | React 5, other 4, Vue 4, Angular 1, web components 1, with 74 facts |

The reviewer struck one advertisement. No page had to be replaced. The first 9,425 hosts of the draw were examined.

| Hosts left out, by reason | Count |
|---|---:|
| Raw HTML has more than 60 words | 3,139 |
| No answer | 2,939 |
| Known to us | 971 |
| `robots.txt` refuses | 682 |
| Status other than 200 | 649 |
| Leads to another site | 530 |
| Few words in the browser | 122 |
| Check page | 85 |
| No script | 64 |
| Limits | 46 |
| Login | 38 |
| Not HTML | 35 |
| Few candidate lines | 26 |
| Adult content | 20 |
| Network error in the selection program | 2 |
| Browser failed | 1 |
| Few lines in both loads | 1 |

## The first set

**Opened on 2026-12-27 for 0.13.0: a gain is not proved.** 9 pages are better than with 0.12.1 and 2 are worse, 19 are
equal. 0.13.0 finds 68 of 150 facts, 0.12.1 finds 32. That set is used up.
[Every page and the hosts left out](../results/0.13.0/sealed-script-pages/README.md) ·
[its rules and seal](https://github.com/kochetkov-ma/brewdoc/blob/v0.13.0/benchmarks/websites/sealed-script-pages.md)

It taught us what to change:

- **30 pages were too few.** With as many better and worse pages in proportion, 30 pages prove a gain in 47 of 100
  draws, 60 pages in 84.
- **One site sent two different answers to the same request**, 351,670 or 4,045,640 bytes. Rule 5 is new.
- **Two news pages had lost their facts nine hours after the seal.** One hour after the first load they still showed 23
  of 23 and 32 of 34 lines, so no such check would have found them. There are 15 reserves instead of 10.

## The draw

1. **List:** Tranco list [49PKX](https://tranco-list.eu/list/49PKX/1000000) of 2026-12-26, ranks 1 to 100,000, as for the
   first set. The JSON file gives the SHA-256 of `top-1m.csv`.
2. **Chance:** drand chain `52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971` (quicknet, one round every
   3 seconds). `T` is the committer time of the commit that adds the rules of this set. The first round after `T` counts:
   number `floor((T - 1692803367) / 3) + 2`. Its `randomness` value, 64 lowercase hexadecimal digits, is `R`.
3. **Order:** the hosts are examined by rising SHA-256 of the text `R:host`.

`https://api.drand.sh/<chain>/public/<round>` returns the round. Anyone can repeat this order.

## Rules for a page

1. **Unknown to us.** A host is left out if an earlier BrewDoc test, document, report or candidate list names it, its
   parent or one of its subdomains. The list has 17,691 hosts: the 6,452 of the first set, every host examined for that
   set, and all that this repository, its issues and our working notes have named since. The JSON file gives its
   SHA-256.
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
   - A reviewer may strike advertisements and cookie lines but add nothing. A page with fewer than four facts left is
     replaced by the next one.
7. **Limits.** Pages are taken in the order of the draw. A page that would break a limit is left out.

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

| Now | After the opening |
|---|---|
| These rules and patterns, the selection program | Addresses, classes, site types and facts |
| After the selection: time `T`, drand round, SHA-256 of the encrypted archive, pages per class, hosts left out per rule | Hosts left out with their rule, results of every page |

The archive holds the list, facts, browser text and a recording of each page. The coordinator keeps its key. The
developers of the web engine see only totals.

## The opening

The archive is opened once, on the release candidate, after all reviews. The first complete result counts.

- The published 0.13.0, the candidate and a browser load every page twice, in turn. The better load counts.
- A page counts if the browser still finds three of its facts. Otherwise the first unused reserve of the same class
  replaces it, or the first unused reserve if that class has none.
- A page is better if the candidate shows more of its facts than 0.13.0, and worse if it shows fewer.
- The gain is proved if an exact two-sided sign test over the better and worse pages gives at most 5%, for example 6 to 0,
  10 to 2 or 17 to 6.
