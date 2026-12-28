# BrewDoc 0.13.0 on 30 sealed script pages

**A gain is not proved.** On 30 pages that scripts build, BrewDoc 0.13.0 finds 68 of 150 facts, 0.12.1 finds 32. 9 pages are
better, 2 are worse, 19 are equal. [Our rules](https://github.com/kochetkov-ma/brewdoc/blob/v0.13.0/benchmarks/websites/sealed-script-pages.md) ask for at most 5% in a sign test. 9 to 2
gives 6.5%. With 2 worse pages, 10 better ones were needed.

**Many such pages still fail.** 0.13.0 finds no fact on 15 of the 30 pages, a part on 4 and all five on 11. A browser
finds all five on each of the 30.

We wrote the rules before the pages were drawn. The developer of the web engine saw only totals until
this result. A reviewer had read the facts, to strike cookie lines. The set was opened on 2026-12-27 at 18:58 UTC and
complete at 19:50 UTC.

## Every page

Facts found, of 5. Each number is the better of two loads.

| Page | Address | Class | 0.12.1 | 0.13.0 | 0.13.0 is |
|---|---|---|---:|---:|---|
| 01 | `hanbiro.com` | React | 5 | 5 | equal |
| 02 | `www.shinhancard.com` | other | 0 | 0 | equal |
| 03 | `lawin60max.net` | Vue | 0 | 0 | equal |
| 04 | `tkj6sx6se.com` | Vue | 0 | 0 | equal |
| 05 | `twet.link` | other | 5 | 5 | equal |
| 06 | `www.electrolux.com.co` | React | 3 | 0 | **worse** |
| 07 | `www.888ae22.com/info/aboutUs` | React | 0 | 5 | **better** |
| 08 | `shopee.cn/policy/27/178` | React | 0 | 0 | equal |
| 31 | `www.1024terabox.com/ai/index` | Vue | 0 | 4 | **better** |
| 10 | `www.edb.gov.hk` | other | 0 | 0 | equal |
| 11 | `www.omegle.com` | other | 0 | 4 | **better** |
| 12 | `888i61.com` | Vue | 0 | 5 | **better** |
| 13 | `www.comed.com/outages/experiencing-an-outage` | Angular | 0 | 0 | equal |
| 14 | `f389vv388.com` | Vue | 0 | 0 | equal |
| 15 | `stationerybrazil.com/other-html/shop.html` | other | 0 | 2 | **better** |
| 16 | `jeeves.co.in` | React | 5 | 5 | equal |
| 17 | `bpjs-kesehatan.go.id` | Angular | 0 | 0 | equal |
| 18 | `ayush.gov.in` | Angular | 0 | 5 | **better** |
| 19 | `www.airchina.com.cn` | React | 1 | 0 | **worse** |
| 20 | `www.ingresso.com/filme/vingadores-doutor-destino` | React | 0 | 0 | equal |
| 21 | `pota.app/park/PL-2565` | Vue | 0 | 5 | **better** |
| 22 | `www.stol.it/rubrik/plus` | React | 0 | 5 | **better** |
| 23 | `mytvs.in/Service/Blogs` | React | 0 | 0 | equal |
| 24 | `humanbenchmark.com/tests/reactiontime` | React | 0 | 5 | **better** |
| 40 | `reprap.org` | other | 5 | 5 | equal |
| 26 | `www.hi.co.kr` | other | 0 | 0 | equal |
| 27 | `www.nhis.or.kr` | other | 0 | 0 | equal |
| 28 | `tjal.jus.br/juizado/coordenadoria-juizados` | Vue | 5 | 5 | equal |
| 29 | `friandiz.com/shop/en` | Vue | 3 | 3 | equal |
| 30 | `buenosaires.gob.ar/inicio` | Angular | 0 | 0 | equal |

| Class | Pages | Facts | 0.12.1 | 0.13.0 | Better | Worse |
|---|---:|---:|---:|---:|---:|---:|
| React | 10 | 50 | 14 | 25 | 3 | 2 |
| Vue | 8 | 40 | 8 | 22 | 3 | 0 |
| other | 8 | 40 | 10 | 16 | 2 | 0 |
| Angular | 4 | 20 | 0 | 5 | 1 | 0 |
| **All** | **30** | **150** | **32** | **68** | **9** | **2** |

Pages 31 and 40 are reserves. On page 09, `www.elcomercio.com`, and page 25, `www.isna.ir`, the browser itself found only 1 and
2 of the 5 facts, probably because the news on them had changed. The rules ask for three. Page 09 was the only one with
web components, so no page of this class is in the result.

## The two worse pages

We looked at them after the result was fixed. **What we found does not change it.**

- **Page 06, `www.electrolux.com.co`: the site sends two different answers to the same request**, one of 351,670 bytes and one
  of 4,045,640 bytes with more text in it. Both loads of 0.12.1 got the large one, both loads of 0.13.0 the small one.
  At 19:53 UTC we loaded the page five more times with each version. 0.12.1 got the large answer once, 0.13.0 twice. From
  the same answer both versions write the same Markdown, byte for byte.
- **Page 19, `www.airchina.com.cn`: 0.13.0 loses text here.** 0.12.1 found one fact in both loads, 0.13.0 none.
  0.13.0 newly has the browser function `performance.measure`, but it did not know the names of loading steps such as
  `navigationStart`. Next.js uses that name while it starts. It got an error, and the page was removed. 0.12.1 had no such
  function, so the page skipped it. We fixed this after the opening and before the release. In the recording of the page the
  fixed version finds one fact again, like 0.12.1. We did not load the live page again.

## How to read it

- **A fact** is a line of 5 to 30 words that the browser showed when the pages were chosen and that is not in the HTML as
  loaded. A program picked five for each page.
- **0.13.0 refuses 6 of the 15 pages without a fact and names the reason:** 02, 04, 10, 13, 14 and 26. It marks 7 as
  `partial`: 03, 08, 17, 19, 23, 27 and 30. Some of these outputs hold almost nothing, for example only `Loading...`.
- **Three pages lack facts without being marked `partial`:** 06, 20 and 29. Both versions took them for complete and
  ran no script. 0.13.0 names this in the receipt: `first_cause` is `scripts_not_started`.
- **Two pages change from load to load.** 0.13.0 found all facts of page 21 only in the second load. On page 28 this
  happened to both versions. In both first loads 0.13.0 ran into its time limit.
- 0.12.1 refused page 10 as a captcha, 0.13.0 does not. It still finds nothing there.

## The replay does not count

When we chose the pages we also recorded them. Without a network 0.12.1 finds 26 facts in these recordings and 0.13.0 65,
with 9 pages better and 1 worse. **This is not the result.** The program that opened the set was written before and gives
the replay no part in the decision. That program is not public. The replay is also less exact: 0.13.0 sent
requests on 12 pages that nobody had recorded.

## Limits

- 30 pages are few. They are pages of the 100,000 most visited sites whose `robots.txt` permits programs, need no login
  and show at least 150 words. The rules allow at most 10 of one class and 4 of one type of site. The 30 drawn pages keep to
  that, but with the two reserves 5 are of the type software. They do not stand for the whole web.
- One evening, one Mac with an M4 Max and 16 cores, one network. The computer was busy: its load was 2.6 to 15.9. BrewDoc has
  limits in real time, so a quiet computer can give other numbers.
- 0.12.1 is the public package, 0.13.0 the release candidate, commit `897dce8`. The hashes are in `results.json`.
- **The released 0.13.0 is not exactly the measured program.** After the opening we fixed the error of page 19 and similar
  incomplete browser functions. We did not measure the pages again, and the result stays.
- Both versions and a browser loaded each page in turn: 192 loads for 32 pages, none repeated.
- This set is used up. The next release needs a new one.

## Files

- [results.json](results.json): all 40 drawn pages with address, class, type of site, language and facts, every load with
  the facts found, and the replay. `first_cause` is the one of the receipt, or else the first error that the receipt lists.
  For a refused page it is the reason of the refusal. Eight reserves were never loaded.
- [left-out.json](left-out.json): the 7,066 hosts that were left out, by rule. A filter and a list of words decided about adult
  content, and both can be wrong. One host, `performax.cz`, stands under its real reason: the reviewer had struck its
  cookie lines. The table in the rules counts it among the 65 of the limits.
- [The program that chose the pages](https://github.com/kochetkov-ma/brewdoc/blob/v0.13.0/benchmarks/websites/README.md#how-the-sealed-pages-were-chosen)

The files hold no text of a page except the facts.
