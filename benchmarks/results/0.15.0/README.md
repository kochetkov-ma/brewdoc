# BrewDoc 0.15.0 on eleven live pages

**With `--allow-post` BrewDoc finds 18 of 31 facts on six pages that load content by POST, without it 5.** Lightpanda, a small
browser, finds 28. Two of the six pages stay at 0.

**On five other pages it finds 12 of 25 facts without the option, 0.14.0 finds none.** Lightpanda finds 23. Two of the five stay at 0.

**This is no general rate.** We chose these pages because the changes in 0.15.0 aim at them, and we developed with them. Expect
less on others.

## Six pages that send POST

A POST request sends data to a server. On these pages BrewDoc lets scripts do that only with
[`--allow-post`](../../../docs/web-script-reference.md#post-requests). Each cell shows the facts of load 1 / load 2.

| Page | Facts | 0.15.0 | With `--allow-post` | Lightpanda | POSTs sent |
|---|---:|---:|---:|---:|---:|
| Open Targets | 6 | 0 / 0 | **0 / 0** | 6 / 6 | 2 / 2 |
| ECR gallery | 4 | 0 / 0 | **4 / 4** | 4 / 4 | 6 / 6 |
| GitLab | 6 | 2 / 2 | **6 / 6** | 6 / 6 | 11 / 11 |
| GOFO | 5 | 3 / 3 | **3 / 3** | 3 / 3 | 1 / 1 |
| gperya | 5 | 0 / 0 | **5 / 5** | 5 / 5 | 4 / 6 |
| vnu.edu.ua | 5 | 0 / 0 | **0 / 0** | 4 / 4 | 3 / 1 |
| Sum | 31 | 5 / 5 | **18 / 18** | 28 / 28 | 27 / 27 |

- **Open Targets stays at 0.** Both POSTs went out, then the page reached the
  [limit of 5,000 promise jobs](../../../docs/limits.md#scripts). BrewDoc refuses the page with and without the option.
- **vnu.edu.ua stays at 0.** With the option its scripts used up their time in both loads, on a busy computer. The zero could be too low.
- **GOFO gains text but no fact.** The site changed the article on the day of the test. Facts 2 and 3 quote the old text, and Lightpanda
  does not find them either. The option brings the new article: 1,181 words instead of 151.
- **GitLab also sent a POST to its error tracker**, `new-sentry.gitlab.net`. The option does not tell content from such reports.
- BrewDoc marks every page that it reads with the option as `partial`. No POST was held back.

## Five pages without the option

These pages come from the [sealed set of 0.14.0](../0.14.0/sealed-script-pages/README.md), which we have known since its result.

| Page | Facts | 0.14.0 | 0.15.0 | Lightpanda | What 0.15.0 names as first cause |
|---|---:|---:|---:|---:|---|
| 04 `www.jackpotcity.co.za` | 5 | 0 / 0 | **3 / 3** | 5 / 5 | Limit of promise jobs |
| 10 `www.asoview.com` | 5 | 0 / 0 | **0 / 0** | 3 / 3 | Blocked POST / limit of promise jobs |
| 11 `www.escapefromtarkov.com` | 5 | 0 / 0 | **4 / 4** | 5 / 5 | Missing browser function `XPathResult` |
| 48 `llibre.ru` | 5 | 0 / 0 | **5 / 5** | 5 / 5 | Scripts not started, no fact missing |
| 53 `viettel.vn` | 5 | 0 / 0 | **0 / 0** | 5 / 5 | Script error |
| Sum | 25 | 0 / 0 | **12 / 12** | 23 / 23 | |

- 0.14.0 stopped at its limit for timers on pages 04, 10 and 11. It refused pages 48 and 53, which set a cookie and reload.
- 0.15.0 [loads such a page again with its cookie](../../../docs/web-script-reference.md#a-page-that-only-sets-a-cookie). That is enough for page 48. Page 53 is still refused.
- In load 1 of page 10, 0.15.0 took over 12 seconds with work left. Its zero could be too low.

## Recordings without a network

The same source against 0.14.0, without `--allow-post`. No page lost a fact.

| Recorded pages | Facts | 0.14.0 | 0.15.0 |
|---|---:|---:|---:|
| 73 known pages | 333 | 271 | 271 |
| 60 sealed pages | 300 | 155 | 162 |
| The same 60, incomplete answers repaired | 300 | 153 | 174 |

- The 7 more facts are 5 on page 48 and 2 on page 53. Live, page 53 gave none.
- **5 of the 21 more in the last row are no gain.** 0.14.0 lost them on page 47 only because the computer was busy. The others
  are on pages 10, 11, 48 and 53.

## Limits

- One Mac with 16 cores, one network, 2026-12-28 from 23:48 to 23:59 UTC. Two loads per page and setting, 66 in all, none repeated.
- **The computer was busy.** In 56 of the 66 loads its load was 16 or more before or after, up to 180. So the seconds in `results.json` say
  nothing about speed.
- Three loads ended at the time limit: vnu.edu.ua twice and gperya once, all with the option. In five more it is possible.
- **The measured code is commit `d008525`, not the released package.** Its version text still said 0.14.0, so sites saw `BrewDoc/0.14`.
  0.14.0 is the public package.
- 0.14.0 did not load the six pages with POST in this run.

## Check it yourself

```bash
brewdoc --url https://gallery.ecr.aws/docker/library/alpine --body-only --allow-post --out page.md
```

The scripts of a page can change something on a server with this option. The receipt lists under `acquisition.post` where POSTs went.
Pages change, so other numbers are likely.

[results.json](results.json) has every load: facts found by number, words, first cause, load of the computer and where POSTs went. `new` is
0.15.0, `new+post` the same with the option, `old` 0.14.0. The facts themselves were fixed before: pages `sealed-…` in the
[sealed results](../0.14.0/sealed-script-pages/results.json), the others in [live-pages.json](../../competitors/live-pages.json). The files here
hold no text of a page. The receipts and recordings are not public.
