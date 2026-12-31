# BrewDoc 0.18.0 on 60 sealed script pages

**A gain is not proved.** On 60 pages that scripts build, a candidate of BrewDoc 0.18.0 finds 222 of 295 facts, 0.17.0 finds 213.
3 pages are better, 1 is worse, 56 are equal. [Our rules](https://github.com/kochetkov-ma/brewdoc/blob/v0.18.0/benchmarks/websites/sealed-script-pages.md) ask for at most 5% in a
sign test. 3 to 1 gives 62.5%. With one worse page, 8 better ones were needed.

**One page lost its facts:** [page 30](#the-worse-page), `power.dk`, 3 facts with 0.17.0 and none with the candidate.

**Many such pages still fail.** The candidate finds no fact on 11 of the 60 pages, a part on 10 and all on 39. With 0.17.0 it
was 11, 13 and 36. A browser finds 291 facts, all of them on 57 pages.

We wrote the rules before the pages were drawn. Until the opening was complete, the developers of the web engine saw only totals. A reviewer
had read the facts, to strike advertisements, cookie lines and lines about private people. The set was opened on 2026-12-31 at 07:34 UTC and
complete at 07:50 UTC. [Four pages fell out](#the-pages-that-fell-out), four reserves took their places.

## Every page

Facts found. Each number is the better of two loads. Addresses are shown without their query. Pages with four facts lost one in the
review: 04, 06, 13, 35 and 54.

| Page | Address | Class | Facts | 0.17.0 | 0.18.0 | Browser | 0.18.0 is |
|---|---|---|---:|---:|---:|---:|---|
| 01 | `play.works` | Vue | 5 | 5 | 5 | 5 | equal |
| 02 | `www.codere.mx/casino/codere-club` | React | 5 | 5 | 5 | 5 | equal |
| 03 | `www.munpia.com/novel/detail/625413` | React | 5 | 5 | 5 | 5 | equal |
| 04 | `www.pokecardex.com` | React | 4 | 1 | 4 | 4 | **better** |
| 05 | `audius.co` | React | 5 | 4 | 4 | 5 | equal |
| 06 | `www.loteriademisiones.com.ar` | other | 4 | 4 | 4 | 4 | equal |
| 07 | `registro.br/dominio/categorias` | Vue | 5 | 5 | 5 | 5 | equal |
| 08 | `instaview.ai` | React | 5 | 5 | 5 | 5 | equal |
| 10 | `www.qualcomm.cn/snapdragon/manchester-united` | other | 5 | 3 | 3 | 5 | equal |
| 11 | `www.ryanair.com/pt/pt` | Angular | 5 | 1 | 1 | 5 | equal |
| 12 | `www.resellerratings.com` | other | 5 | 5 | 5 | 5 | equal |
| 13 | `mym.fans` | React | 4 | 0 | 0 | 4 | equal |
| 14 | `www.td.gov.hk/en/home/index.html` | other | 5 | 5 | 5 | 5 | equal |
| 15 | `ctabustracker.com` | Angular | 5 | 5 | 5 | 5 | equal |
| 16 | `www.gobizkorea.com/support/faq` | React | 5 | 5 | 5 | 5 | equal |
| 17 | `kintera.org/collections/best-for/accountants` | React | 5 | 5 | 5 | 5 | equal |
| 18 | `shoperatech.com/case/yarn` | Vue | 5 | 5 | 5 | 5 | equal |
| 20 | `www.oschina.net/group/huawei` | React | 5 | 5 | 5 | 5 | equal |
| 21 | `bizmeka.com` | other | 5 | 3 | 3 | 5 | equal |
| 22 | `www.onepet.com.br/solucoes/oneloop` | React | 5 | 0 | 5 | 5 | **better** |
| 23 | `readymag.com/readymag/navigating-design-career` | React | 5 | 0 | 0 | 5 | equal |
| 24 | `quantixa.net` | Vue | 5 | 0 | 0 | 5 | equal |
| 25 | `www.wuxiaworld.com` | React | 5 | 0 | 0 | 5 | equal |
| 26 | `liiga.fi/fi/uutiset` | React | 5 | 5 | 5 | 5 | equal |
| 27 | `www.mixamo.com` | other | 5 | 5 | 5 | 5 | equal |
| 28 | `www.bankid.com/en/business/about-the-service` | React | 5 | 5 | 5 | 5 | equal |
| 29 | `palpitos.bet.ar` | Vue | 5 | 3 | 3 | 4 | equal |
| 30 | `www.power.dk/kampagne/aktuelt` | Angular | 5 | 3 | 0 | 5 | **worse** |
| 31 | `psiphon.ca` | React | 5 | 5 | 5 | 5 | equal |
| 32 | `www.ey.gov.tw` | other | 5 | 4 | 4 | 4 | equal |
| 33 | `www.uobgroup.com` | other | 5 | 5 | 5 | 5 | equal |
| 35 | `misskey.io` | Vue | 4 | 0 | 0 | 4 | equal |
| 36 | `www.viaggiaresicuri.it/approfondimenti-insights/documentidiviaggio` | Angular | 5 | 5 | 5 | 5 | equal |
| 37 | `lomibet.com/prematch/home` | React | 5 | 5 | 5 | 5 | equal |
| 38 | `www.bir.gov.ph` | React | 5 | 0 | 0 | 5 | equal |
| 39 | `semarangkota.go.id/id/layanan` | Vue | 5 | 5 | 5 | 5 | equal |
| 40 | `cognius.app` | React | 5 | 5 | 5 | 5 | equal |
| 41 | `www.hopscotch.in/products/50427/winterwear+-+50427` | other | 5 | 3 | 3 | 3 | equal |
| 42 | `officialmegabaja.com` | other | 5 | 0 | 0 | 5 | equal |
| 43 | `qrscanner.live` | React | 5 | 5 | 5 | 5 | equal |
| 44 | `www.hongkongdisneyland.com/hkdl/world-of-frozen` | Angular | 5 | 5 | 5 | 5 | equal |
| 45 | `www.forticloud.com` | Angular | 5 | 5 | 5 | 5 | equal |
| 46 | `www.kanopy.com/en/about-us` | Vue | 5 | 5 | 5 | 5 | equal |
| 47 | `www.sutori.com/en/teachers` | other | 5 | 0 | 0 | 5 | equal |
| 48 | `www.starfocus.online/season/drama/couple` | Vue | 5 | 5 | 5 | 5 | equal |
| 49 | `compragamer.com/ayuda/faq/posventa-garantias-y-devoluciones` | Angular | 5 | 5 | 5 | 5 | equal |
| 50 | `revma.com` | other | 5 | 5 | 5 | 5 | equal |
| 51 | `delta.chat` | other | 5 | 5 | 5 | 5 | equal |
| 52 | `www.flysafair.co.za/fares/fuel-surcharge` | Vue | 5 | 5 | 5 | 5 | equal |
| 53 | `alfagift.id` | Vue | 5 | 4 | 4 | 5 | equal |
| 54 | `www.supercook.com` | Vue | 4 | 0 | 0 | 4 | equal |
| 56 | `www.khela88.fun/viptiers/vip-tier` | Vue | 5 | 5 | 5 | 5 | equal |
| 57 | `www.lebensfreunde.de` | Angular | 5 | 5 | 5 | 5 | equal |
| 58 | `finnhub.io/docs/api/earnings-call-transcripts-api` | other | 5 | 5 | 5 | 5 | equal |
| 59 | `openstax.org/blog/math-is-more-than-a-final-answer` | other | 5 | 0 | 0 | 5 | equal |
| 60 | `mibait.com` | Angular | 5 | 2 | 2 | 5 | equal |
| 61 | `www.zooniverse.org/projects/meteonetwork/redata` | React | 5 | 5 | 5 | 5 | equal |
| 63 | `1cmycloud.com` | other | 5 | 5 | 5 | 5 | equal |
| 65 | `www.hyundai.com.br` | other | 5 | 1 | 5 | 5 | **better** |
| 72 | `chitchat.team/general/about-us` | Angular | 5 | 2 | 2 | 5 | equal |

| Class | Pages | Facts | 0.17.0 | 0.18.0 | Browser | Better | Worse |
|---|---:|---:|---:|---:|---:|---:|---:|
| React | 20 | 98 | 70 | 78 | 98 | 2 | 0 |
| other | 17 | 84 | 58 | 62 | 81 | 1 | 0 |
| Vue | 13 | 63 | 47 | 47 | 62 | 0 | 0 |
| Angular | 10 | 50 | 38 | 35 | 50 | 0 | 1 |
| **All** | **60** | **295** | **213** | **222** | **291** | **3** | **1** |

The set has no page with Svelte or web components.

## The worse page

| Page | Address | Facts | 0.17.0 | 0.18.0 | Browser | First cause in 0.17.0 | First cause in 0.18.0 |
|---|---|---:|---:|---:|---:|---|---|
| 30 | `www.power.dk/kampagne/aktuelt` | 5 | 3 | 0 | 5 | browser_function indexedDB | captcha recaptcha |

Both loads of each version gave the same. The candidate printed little more than the title, the description of the site and the word "reCAPTCHA". 0.17.0
printed a part of the campaign page. The browser showed all five facts in both loads. Both versions marked the page `partial` and ended with exit code 0. The receipt of
the candidate names the captcha.

After the opening we found the cause and fixed it. A browser skips one faulty CSS declaration of this page, but in the candidate it stopped the page's whole
script, because the new `ownerNode` let that script run further. In five live loads per version the fixed build finds the same 3 facts as 0.17.0 every time. The
numbers of this page stay those of `c61c16d`.

## The better pages

| Page | Address | Class | Facts | 0.17.0 | 0.18.0 | Browser | First cause in 0.17.0 | First cause in 0.18.0 |
|---|---|---|---:|---:|---:|---:|---|---|
| 04 | `www.pokecardex.com` | React | 4 | 1 | 4 | 4 | ephemeral_storage_only | ephemeral_storage_only |
| 22 | `www.onepet.com.br/solucoes/oneloop` | React | 5 | 0 | 5 | 5 | request_header authorization | browser_function WebSocket |
| 65 | `www.hyundai.com.br` | other | 5 | 1 | 5 | 5 | script_error other | script_error other |

In all three both loads of a version gave the same facts. We looked at the receipts after the result was fixed. **What we found does not change it.**

- **22:** 0.17.0 refused requests of the page because its scripts set the header `Authorization`. 0.18.0 sends them. We did not test whether this alone explains
  the gain.
- **65 is a reserve.** It took the place of a page that fell out. In 0.17.0 two requests of the page failed in transport, in 0.18.0 none. Not studied further.
- **04: not studied.** The receipts name no difference.

**Do they run one program?** We found no sign of it. We compared the script files that the browser loaded when the pages were chosen, by SHA-256 as
in rule 8. No two of the three pages share a file. With pages that we knew, 22 shares one of its 26 files, 65 at most two of its 61 and 04
none. Page 04 has only two files to compare, and the same program in another build would stay unnoticed.

## The pages that fell out

On these pages the browser found fewer than three facts in both loads. They do not count. The reserves 61, 63, 65 and 72 count
instead, chosen by class.

| Page | Address | Class | Facts | 0.17.0 | 0.18.0 | Browser |
|---|---|---|---:|---:|---:|---:|
| 09 | `auctionninja.com` | other | 5 | 2 | 2 | 2 |
| 19 | `vitap.ac.in` | React | 5 | 0 | 0 | 0 |
| 34 | `www.sportsnet.ca/hockey/nhl/games/8f1374e6-610c-4555-be7f-9f96ae5ff311` | other | 5 | 2 | 2 | 2 |
| 55 | `www.flosports.tv` | Angular | 5 | 2 | 2 | 2 |

Page 19 showed a bot check of Cloudflare to both versions, with status 403. The two versions found the same number of facts on each of the four pages.

## How to read it

- **A fact** is a line of 5 to 30 words that the browser showed when the pages were chosen and that is not in the HTML as
  loaded. A program picked five for each page. The reviewer could strike one of them. A page that lost two was left out.
- **0.18.0 refuses none of the 60 pages.** It prints what it has and marks the page. 0.17.0 refused one in both loads, 47, on which 0.18.0 prints two words and no
  fact. Exit codes of the 60 pages, two loads each: 0.17.0 exit 0: 118, exit 1: 2. 0.18.0 exit 0: 120.
- **Of the 11 pages without a fact 0.18.0 marks 9 as `partial`:** 13, 23, 24, 25, 30, 42, 47, 54 and 59. The other two, 35 and 38, have no mark.
- **Some of this text is worthless.** 35 only asks for JavaScript, 42 for the location, 24 shows unfilled templates and 47 the words "Sutori" and "here".
- **Bot checks:** 0.18.0 loads and prints pages with a check, so we took them from the field `challenge` in the receipts, not from refusals. Among the
  60 pages it names one, on page 30. 0.17.0 names none.
- **3 pages lack facts without being marked `partial`:** 21, 35 and 38. On 21 and 35 0.18.0 ran no script. The receipt names this:
  `first_cause` is `scripts_not_started`.
- **Some pages change from load to load.** The two loads found different facts on page 20 with 0.17.0, on none with
  0.18.0 and on page 25 in the browser. On page 20 0.17.0 once reached its time limit and found nothing.
- **Words that the browser shows too:** in the middle page 0.98 of the words that 0.18.0 gave (1 = all) are also in the
  text of the browser. Below 0.5: 13, 23, 25, 32 and 35.
- **Internal errors:** none. **Time limits reached on a busy computer:** none.

## Hosts that were left out

The program examined 16,352 hosts in the order of the draw and left out 16,277, 4,625 of them because we knew them.

| Rule | Reason | Hosts |
|---|---|---:|
| 1 known | Known to us | 4,625 |
| 2 adult | Adult content, as the filter of Cloudflare for Families or the word pattern decided; both can be wrong | 42 |
| 2 bot check | Bot check before the page, found by reading the raw HTML | 21 |
| 2 browser failed | Browser failed | 8 |
| 2 check page | Check page | 133 |
| 2 login | Login | 63 |
| 2 no answer | No answer | 2,244 |
| 2 not html | Not HTML, or more than 3 MB | 42 |
| 2 other site | Leads to another site | 985 |
| 2 robots | robots.txt refuses | 1,237 |
| 2 status | Status other than 200 | 1,049 |
| 3 few words in browser | Few words in the browser | 208 |
| 3 has words | Raw HTML has more than 60 words | 5,326 |
| 3 no script | No script | 144 |
| 6 few candidate lines | Few candidate lines in the first load | 50 |
| 6 few lines in both loads | Few candidate lines in both loads | 7 |
| 6 too few facts | Fewer than four facts left after the review | 6 |
| 7 limits | Limits: the page would break one, or the set was already complete | 76 |
| 8 unknown program | Five or more script files shared with a known page or with one chosen earlier | 11 |
| **All** |  | **16,277** |

- **Check pages found by reading:** we read the raw HTML after the draw and before the sealing, as rule 2 says. One of the 21 had also failed the second load. The
  [table in the rules](https://github.com/kochetkov-ma/brewdoc/blob/v0.18.0/benchmarks/websites/sealed-script-pages.md#the-sealed-set) counts it there: 20 and 8 instead of 21 and 7.
- **Struck facts:** the reviewer struck 32: 1 advertisement, 2 lines about cookies, consent or browser storage and 29 lines about private people. 6 pages had fewer than
  four left and were left out.
- **Unknown program:** 11 pages share five or more script files with a known page or with one chosen earlier.

Nobody had seen a result of BrewDoc for the drawn pages when we decided this.

## Limits

- 60 pages are few. They are pages of the 100,000 most visited sites whose `robots.txt` permits programs, need no login
  and show at least 150 words. The rules allow at most 20 of one class and 8 of one type of site. They do not stand for
  the whole web. 25 of the pages are not in English.
- One day, one computer (Apple M4 Max, 16 cores, macOS), one network. The load of the computer was 3.5 to 6.5. BrewDoc has limits in real time, so
  another load can give other numbers.
- We compared two versions of BrewDoc. The set says nothing about other tools or about speed.
- 0.17.0 is the public package, 0.18.0 the release candidate, commit `c61c16d7dfcccf53a63b0c0e784750e6ac013fc6`. The hashes are in `results.json`. The candidate was named in the
  rules before the opening, but only seconds before: commit `c4e9629` is of 07:34:06 UTC, its `ci` run of 07:34:12, the opening began at 07:34:14.
- Both versions and Chromium 161.0.8219.4 loaded each page twice, in turn: 384 loads, with those of the pages that fell out.
- This is the first complete result, and the only one. This set is used up. The next one needs new pages.

## Files

- [results.json](results.json): all 75 drawn pages with address, class, type of site, language and facts, and every load with
  the facts found. `first_cause` is the one of the receipt, or else the first error that the receipt lists.
  For a refused page it is the reason of the refusal. `refused_by_the_site` holds only bot checks that a version refused. 11 reserves were never loaded.
- **Five facts are replaced by a note:** on reserve 62 three lines of what seems to be a personal site, on page 42 a mobile number whose holder we do not know,
  on reserve 67 the name of a professor. The one on 42 counts like all others.
- **Two addresses are shortened:** page 35 is one post on `misskey.io`, perhaps of a private person, so only the site is named. Reserve 68 is
  shown without its query, which held tracking numbers.
- [left-out.json](left-out.json): the 16,277 hosts that were left out, by rule. A filter and a list of words decided about adult
  content, and both can be wrong.
- [The program that chose the pages](../../../websites/README.md#how-the-sealed-pages-were-chosen)

The SHA-256 of the encrypted archive is `7fbfd962255f6378a10e6ea830ffa97bc4899c72ae810bf7638594a1a68b878e`, as published in the rules before the opening.
The files hold no text of a page except the facts.
