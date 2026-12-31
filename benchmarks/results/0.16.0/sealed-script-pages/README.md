# BrewDoc 0.16.0 on 60 sealed script pages

**A gain is proved.** On 60 pages that scripts build, a candidate of BrewDoc 0.16.0 finds 187 of 297 facts, 0.15.1 finds 155.
8 pages are better, none is worse, 52 are equal. [Our rules](https://github.com/kochetkov-ma/brewdoc/blob/v0.17.0/benchmarks/websites/sealed-script-pages.md) ask for at most 5% in a
sign test. 8 to 0 gives 0.78%.

**Many such pages still fail.** 0.16.0 finds no fact on 20 of the 60 pages, a part on 5 and all on 35. With 0.15.1 it
was 27, 4 and 29. A browser finds 294 facts, all of them on 57 pages.

**One of our programs failed during the opening and was changed before we went on.** [What happened](#what-happened-during-the-opening)

We wrote the rules before the pages were drawn. Until the opening was complete, the developers and the coordinator saw only totals and, after
the error, the number of loads per version, but no facts found. A reviewer had read the facts, to strike
cookie lines and lines about private people. The set was opened on 2026-12-30 at 10:46 UTC and complete at
11:16 UTC. [One page fell out](#the-page-that-fell-out), one reserve took its place.

## Every page

Facts found. Each number is the better of two loads. Addresses are shown without their query. Pages with four facts lost one in the
review: 09, 11 and 55.

| Page | Address | Class | Facts | 0.15.1 | 0.16.0 | Browser | 0.16.0 is |
|---|---|---|---:|---:|---:|---:|---|
| 01 | `nsfas.org.za` | other | 5 | 0 | 0 | 5 | equal |
| 02 | `balance-x.com` | React | 5 | 5 | 5 | 5 | equal |
| 03 | `lnk.lt/straipsniai/lietuvoje/pabodo-iprastos-ekskursijos-kviecia-i-arestine/414985` | Angular | 5 | 0 | 0 | 5 | equal |
| 04 | `e.gov.ph` | React | 5 | 5 | 5 | 5 | equal |
| 05 | `external-secrets.io` | other | 5 | 0 | 5 | 5 | **better** |
| 06 | `deb-online.live` | web components | 5 | 5 | 5 | 5 | equal |
| 07 | `www.printos.com/start` | Vue | 5 | 0 | 0 | 5 | equal |
| 08 | `hurelax.com` | Vue | 5 | 5 | 5 | 5 | equal |
| 09 | `www.wordtracker.com` | React | 4 | 0 | 0 | 4 | equal |
| 10 | `www.ird.gov.hk/eng/index.htm` | other | 5 | 0 | 0 | 4 | equal |
| 11 | `www.sugarlabs.org` | React | 4 | 3 | 3 | 4 | equal |
| 12 | `www.bancocredicoop.coop/personas/contacto` | other | 5 | 0 | 5 | 5 | **better** |
| 13 | `phonebookrecoveries.live` | React | 5 | 0 | 0 | 5 | equal |
| 15 | `premiumkino.de/kontakt/kino-programmabruf-per-api` | Angular | 5 | 0 | 0 | 5 | equal |
| 16 | `picks.my/en_v2/list.html` | other | 5 | 5 | 5 | 4 | equal |
| 17 | `www.weimaqi.net/www/2016` | Vue | 5 | 5 | 5 | 5 | equal |
| 18 | `ambessabet.com` | Angular | 5 | 5 | 5 | 5 | equal |
| 19 | `www.sellpy.se/checkout/cart` | React | 5 | 0 | 0 | 5 | equal |
| 20 | `winna.com/promotions/vip-transfer` | React | 5 | 0 | 1 | 5 | **better** |
| 21 | `www.hkjc.com/responsible-gambling/ch/index` | React | 5 | 0 | 5 | 5 | **better** |
| 22 | `banrisul.com.br` | other | 5 | 5 | 5 | 5 | equal |
| 23 | `www.mgtv.com/i/account/c_protocol` | Vue | 5 | 0 | 5 | 5 | **better** |
| 24 | `glennbeck.com/read/articles/glenn-becks-statement-on-cuba-strikes` | React | 5 | 0 | 0 | 5 | equal |
| 25 | `www.idea.ai/ai-video-generator/create` | React | 5 | 0 | 0 | 5 | equal |
| 26 | `qortal.org` | React | 5 | 5 | 5 | 5 | equal |
| 27 | `payezez.com` | Vue | 5 | 5 | 5 | 5 | equal |
| 28 | `firesend.download/blog/file-sharing-tips` | React | 5 | 5 | 5 | 5 | equal |
| 29 | `worldofwarships.com/en/news` | Vue | 5 | 5 | 5 | 5 | equal |
| 30 | `51.la/more-tools/meta-generator` | Vue | 5 | 5 | 5 | 5 | equal |
| 31 | `claveunica.gob.cl` | Vue | 5 | 5 | 5 | 5 | equal |
| 32 | `www.lina.co.kr/company/about` | Vue | 5 | 0 | 0 | 5 | equal |
| 33 | `chocolateplatform.com` | React | 5 | 5 | 5 | 5 | equal |
| 34 | `www.dmlottery.com` | Vue | 5 | 5 | 5 | 5 | equal |
| 35 | `shopeefood.vn/ho-chi-minh/fresh` | other | 5 | 0 | 0 | 5 | equal |
| 36 | `babu88q.com/reward/rewardStore` | Vue | 5 | 3 | 3 | 5 | equal |
| 37 | `www.toolsvilla.com` | Angular | 5 | 0 | 0 | 5 | equal |
| 38 | `www.hollandandbarrett.com/shop/highlights/offers` | React | 5 | 0 | 0 | 5 | equal |
| 39 | `www.jbhifi.co.nz/blogs/latest-tech` | React | 5 | 0 | 0 | 5 | equal |
| 40 | `www.disa.mil` | web components | 5 | 0 | 0 | 5 | equal |
| 41 | `keralavisionisp.com` | React | 5 | 5 | 5 | 5 | equal |
| 42 | `www.artillex-studios.com` | Vue | 5 | 5 | 5 | 5 | equal |
| 43 | `freepdfreaderzone.live` | React | 5 | 5 | 5 | 5 | equal |
| 44 | `www.registrucentras.lt/p/gestu-kalba` | React | 5 | 0 | 0 | 5 | equal |
| 45 | `habby.com` | other | 5 | 5 | 5 | 5 | equal |
| 46 | `uteq.edu.ec/es/mapa-del-sitio` | React | 5 | 0 | 5 | 5 | **better** |
| 47 | `yeahmobi.com` | other | 5 | 1 | 1 | 5 | equal |
| 48 | `www.cr.gov.hk/en/special/enews/subscription.htm` | other | 5 | 0 | 5 | 5 | **better** |
| 49 | `swipeversed.com` | other | 5 | 5 | 5 | 5 | equal |
| 50 | `alqurans.com` | other | 5 | 5 | 5 | 5 | equal |
| 51 | `houwei-tech.com` | Vue | 5 | 5 | 5 | 5 | equal |
| 52 | `cinematicket.org/home/cinema` | Angular | 5 | 0 | 0 | 5 | equal |
| 53 | `banco.bradesco` | other | 5 | 5 | 5 | 5 | equal |
| 54 | `meetyouintl.com/home/agreement.html` | other | 5 | 5 | 5 | 5 | equal |
| 55 | `www.facer.io/watchface/DzyKWwSYTt` | other | 4 | 0 | 0 | 4 | equal |
| 56 | `www.zx2c4.com` | other | 5 | 5 | 5 | 5 | equal |
| 57 | `www.myteamspeak.com/addons/L2FkZG9ucy8xYWQ3NTNjOC1iYmMzLTRmOTYtYjRhNy03MjYyYmI1OWEwMjU=` | Angular | 5 | 5 | 5 | 5 | equal |
| 58 | `www.delhivery.com/solutions/b2b-enterprises` | Vue | 5 | 5 | 5 | 5 | equal |
| 59 | `dramascript.net/pages/quiz.html` | Vue | 5 | 0 | 0 | 5 | equal |
| 60 | `guidely.in/pdf-courses-dashboard/home` | Angular | 5 | 3 | 4 | 4 | **better** |
| 63 | `ayetstudios.com/products/offerwall` | React | 5 | 5 | 5 | 5 | equal |

| Class | Pages | Facts | 0.15.1 | 0.16.0 | Browser | Better | Worse |
|---|---:|---:|---:|---:|---:|---:|---:|
| React | 20 | 98 | 43 | 54 | 98 | 3 | 0 |
| other | 16 | 79 | 41 | 56 | 77 | 3 | 0 |
| Vue | 15 | 75 | 53 | 58 | 75 | 1 | 0 |
| Angular | 7 | 35 | 13 | 14 | 34 | 1 | 0 |
| web components | 2 | 10 | 5 | 5 | 10 | 0 | 0 |
| **All** | **60** | **297** | **155** | **187** | **294** | **8** | **0** |

The set has no page with Svelte.

## The better pages

| Page | Address | Class | Facts | 0.15.1 | 0.16.0 | Browser | 0.16.0 is | First cause in 0.15.1 | First cause in 0.16.0 |
|---|---|---|---:|---:|---:|---:|---|---|---|
| 05 | `external-secrets.io` | other | 5 | 0 | 5 | 5 | better | scripts_not_started other | scripts_not_started other |
| 12 | `www.bancocredicoop.coop/personas/contacto` | other | 5 | 0 | 5 | 5 | better | script_error other | script_error other |
| 20 | `winna.com/promotions/vip-transfer` | React | 5 | 0 | 1 | 5 | better | URL request count limit exceeded: 150 (limit requests) | browser_function WebSocket; URL captcha or bot challenge refused: cloudflare (HTTP 200) (browser_function WebSocket) |
| 21 | `www.hkjc.com/responsible-gambling/ch/index` | React | 5 | 0 | 5 | 5 | better | none | ephemeral_storage_only |
| 23 | `www.mgtv.com/i/account/c_protocol` | Vue | 5 | 0 | 5 | 5 | better | URL page content was not produced by the bounded JavaScript engine (script_error other) | browser_function indexedDB |
| 46 | `uteq.edu.ec/es/mapa-del-sitio` | React | 5 | 0 | 5 | 5 | better | limit heap | limit timers |
| 48 | `www.cr.gov.hk/en/special/enews/subscription.htm` | other | 5 | 0 | 5 | 5 | better | scripts_not_started other | scripts_not_started other |
| 60 | `guidely.in/pdf-courses-dashboard/home` | Angular | 5 | 3 | 4 | 4 | better | script_error other | script_error other; limit timers |

We looked at them after the result was fixed. **What we found does not change it.** The receipts explain four of the eight pages:

- **05 and 48 only lead to another address.** A script in their HTML opens it. 0.16.0 followed and read the page there, 0.15.1 stayed on
  the first one. Neither version ran the scripts of these pages. So these two gains do not come from a stronger script engine.
- **20 is a small and unsteady gain.** 0.15.1 stopped at its limit of 150 requests. 0.16.0 allows 300 and sent 267, but found one fact of
  five, and only in the first load. In the second one the site answered with a bot check.
- **46:** in 0.15.1 the scripts reached the memory limit. 0.16.0 has a higher one and did not reach it. We did not test whether
  this alone explains the gain.
- **12, 21, 23 and 60: not studied.** 60 gained one fact.

Without page 20 the test would give 1.6%, without 20 and 60 3.1%.

**Do they run one program?** We found no sign of it. In the set of 0.14.0 [all three better pages did](https://github.com/kochetkov-ma/brewdoc/blob/v0.18.0/benchmarks/results/0.14.0/sealed-script-pages/README.md#the-three-better-pages).
We compared the script files that the browser loaded when the pages were chosen, by SHA-256 and without services that any site can
embed, as in rule 8. No two of the eight pages share a file. With pages that we knew, 20 shares three of its 184 files and 21 one of 14, the
others none. Rule 8 had left out pages with five or more shared files before. The comparison finds only equal files: the same program in another build would stay unnoticed, and page 05 has only two files to compare.

## What happened during the opening

- **The program that loads pages in Chromium had an error.** It passed on only the first 64 KiB of a page's text. A longer text was cut, and the
  opening stopped at about 10:54 UTC, after 87 of 360 loads. At 10:56 UTC we changed `browser.mjs` so that it writes all bytes. How
  it loads and reads a page did not change. The 87 loads were kept, a cut text cannot be among them. The same command then
  went on with the rest. The SHA-256 of the program is now
  `b17e341de431dc0146374d866027619401d6d125e9a17b4ddd8ed4ee1cb935f0`, not the one published before.
- **Only two pages have such long texts, 23 and 46, and both are better.** Chromium's answer decides only whether a page counts. All their
  Chromium loads ran after the change.
- **The computer was also used for other work.** A small program around the opening stopped new loads when
  the load of the computer (average of one minute) reached 14, and let them go on below 10. It looked only every 5 seconds, after the error
  every 2, so single loads started at up to 14.9. It paused once, from 10:49 to 10:53 UTC. After the error the run waited for a load
  below 10 until 11:03 UTC. Three loads ran while it rose to 42.7, on pages 04, 29 and 41. Two of them reached a time limit: 29 with 0.16.0 and 41 with
  0.15.1. Both pages are equal, with all facts in both versions.
- **The candidate had changed after the sealing**, before the opening: commit `7842c21` instead of `6270200`. In the package only help text and README
  differ. We had seen no result of the set.
- This is the first complete result, and the only one.

## The page that fell out

On page 14 the browser found no fact in both loads, the rules ask for three. Its facts were headlines of a news site, and other news
stood there now. It does not count. The first unused reserve of its class, page 63, counts instead.

| Page | Address | Class | Facts | 0.15.1 | 0.16.0 | Browser |
|---|---|---|---:|---:|---:|---:|
| 14 | `www.mosaiquefm.net/ar/recherche` | React | 5 | 0 | 0 | 0 |

**Page 43 and reserve 68 have the same five facts.** They are two sites with the same text. Rule 8 did not notice it, because each loads only one script
file that counts. Reserve 68 was not used, so these facts count once. Page 43 is equal.

## How to read it

- **A fact** is a line of 5 to 30 words that the browser showed when the pages were chosen and that is not in the HTML as
  loaded. A program picked five for each page. The reviewer could strike one of them. A page that lost two was left out.
- **0.16.0 gives text on 4 pages that 0.15.1 refused in both loads:** 03 and 23 in both loads, 20 and 25 in one. On 03 and 25 this
  text holds no fact. It refuses no page in both loads that 0.15.1 did not, but it refused page 22 once: the page did not load within
  30 seconds. 0.15.1 read it twice, 0.16.0 once, each time with all facts.
- **Page 22 again, not part of the result:** loaded again after the opening, five times per version, 0.16.0 read it five times and 0.15.1
  four times. This time 0.15.1 once got no answer within 30 seconds, at the same step. So the site sometimes does not answer.
- **0.16.0 refuses 9 of the 20 pages without a fact and names the reason:** 07, 09, 10, 13, 15, 19, 32, 37 and 38. It marks 9 as `partial`:
  03, 24, 25, 35, 40, 44, 52, 55 and 59. 25 was refused in its first load. The other two, 01 and 39, have no mark.
- **Some of this text is worthless.** 25 and 40 show only an error message of the site, 59 unfilled templates, 55 the word "TEST" and 39 a warning about
  the browser version.
- **Bot checks** in both loads: page 09, with both versions. It counts as no fact found.
- **3 pages lack facts without being marked `partial`:** 01, 39 and 47. On 01 and 47 0.16.0 took the page for complete and
  ran no script. The receipt names this: `first_cause` is `scripts_not_started`.
- **Some pages change from load to load.** The two loads found different facts on 4 pages with 0.15.1 (30, 41, 56 and 60), on
  2 with 0.16.0 (20 and 22) and on one in the browser (19).
- **Exit codes** of the 60 pages, two loads each: 0.15.1 exit 0: 94, exit 1: 26. 0.16.0 exit 0: 99, exit 1: 21.
- **Words that the browser shows too:** on 51 pages 0.16.0 gave text. In the middle page 0.96 of its words (1 = all) are also in the
  text of the browser. Below 0.5: 25, 39, 40, 44, 55 and 59.
- **Internal errors:** none.

## Hosts that were left out

The program examined 11,377 hosts in the order of the draw and left out 11,302, 2,092 of them because we knew them.

| Rule | Reason | Hosts |
|---|---|---:|
| 0 internal error | Error in the selection program | 1 |
| 1 known | Known to us | 2,092 |
| 2 adult | Adult content, as the filter of Cloudflare for Families or the word pattern decided; both can be wrong | 25 |
| 2 bot check | Bot check before the page, found by reading the raw HTML | 16 |
| 2 browser failed | Browser failed | 5 |
| 2 check page | Check page | 103 |
| 2 login | Login | 43 |
| 2 no answer | No answer | 1,936 |
| 2 not html | Not HTML, or more than 3 MB | 42 |
| 2 other site | Leads to another site | 713 |
| 2 robots | robots.txt refuses | 992 |
| 2 status | Status other than 200 | 855 |
| 3 few words in browser | Few words in the browser | 142 |
| 3 has words | Raw HTML has more than 60 words | 4,120 |
| 3 no script | No script | 108 |
| 6 few candidate lines | Few candidate lines in the first load | 55 |
| 6 few lines in both loads | Few candidate lines in both loads | 4 |
| 6 too few facts | Fewer than four facts left after the review | 6 |
| 7 limits | Limits: the page would break one, or the set was already complete | 40 |
| 8 unknown program | Five or more script files shared with a known page or with one chosen earlier | 4 |
| **All** |  | **11,302** |

- **Check pages found by reading:** the patterns of the program miss some checks. After the draw and before the sealing we read the raw HTML of all
  pages with signs of one. We read "other check" in rule 2 like this: the site sends the page only after a script has passed or solved
  something. This left out 16 pages. One of them may only number its visitors, and one showed the check to plain requests but not to the
  browser.
- **Struck facts:** the reviewer struck 27, no advertisement, 10 cookie lines and 17 lines about private people. We read rule 6 to include personal
  details of private people, not only their posts, and lines about cookies in a site's own policy. Three of the 27 were on a page that rule 2 leaves out as well.
  6 other pages had fewer than four facts left and were left out.
- **Unknown program:** 4 pages share five or more script files with a known page or with one chosen earlier.
- `bungie.net` was left out only because of a network error in the selection program.

Nobody had seen a result of BrewDoc for the drawn pages when we decided this.

## Limits

- 60 pages are few. They are pages of the 100,000 most visited sites whose `robots.txt` permits programs, need no login
  and show at least 150 words. The rules allow at most 20 of one class and 8 of one type of site. They do not stand for
  the whole web. 20 of the pages are not in English.
- One day, one computer (Apple M4 Max, 16 cores, macOS), one network. The load of the computer was 3.2 to 42.7. BrewDoc has limits in real time, so
  another load can give other numbers.
- We compared two versions of BrewDoc. The set says nothing about other tools or about speed.
- 0.15.1 is the public package, 0.16.0 the release candidate, commit `7842c21f3d0e4103f53004cc2800c3d9a47a68f1`. The hashes are in `results.json`.
- Both versions and Chromium 161.0.8219.4 loaded each page twice, in turn: 366 loads, with those of page 14.
- This set is used up. The next release needs a new one.

## Files

- [results.json](results.json): all 75 drawn pages with address, class, type of site, language and facts, and every load with
  the facts found. `first_cause` is the one of the receipt, or else the first error that the receipt lists.
  For a refused page it is the reason of the refusal. 14 reserves were never loaded.
  9 facts on pages 57, 60, 69, 74 and 75 are replaced by a note, because they name people who are not public figures or are written by one.
  The three on 57 and 60 count like all others. One of them is the fact that makes page 60 better.
- [left-out.json](left-out.json): the 11,302 hosts that were left out, by rule. A filter and a list of words decided about adult
  content, and both can be wrong.
- [The program that chose the pages](../../../websites/README.md#how-the-sealed-pages-were-chosen)

The SHA-256 of the encrypted archive is `d9804ee26a0b0ab724ad5d6f155d9d47625823a41308a1dcadc08ff5ca65d379`, as published in the rules before the opening.
The files hold no text of a page except the facts.
