# BrewDoc 0.18.0 on known live pages

**On 25 script pages with missing facts, an earlier build of 0.18.0 finds 66 of 122 facts, 0.17.0 finds 12.** 13 pages are better, none is worse. One of the 13, page 20, gained one fact and is within its own variation from load to load. On 8 of the 25 it finds nothing.

**This is no general rate.** We knew these pages and wrote 0.18.0 with them. On [60 pages drawn by lot](sealed-script-pages/README.md) the later candidate `c61c16d`
finds 222 of 295 facts, 0.17.0 finds 213. A gain is not proved: three pages better, one worse.

## The 25 pages

They are the pages of the [third sealed set](../0.16.0/sealed-script-pages/README.md) on which 0.16.0 lacked facts. The page numbers are those of that set.
We loaded them on 2026-12-31 from 03:04 to 03:38 UTC with public 0.17.0 and a build of commit `982bbb2`, in turn, five times each, undecided pages ten times.
The wheel of this build has the SHA-256 `56e2ab7bef26927d15f9ce17efaaa19575c6f5c2968384624d40f89846fb77d1`.
The columns with versions hold the median. After ten loads it is the lower of the two middle fact counts.

| Page | Address | Facts | 0.17.0 | Build `982bbb2` | Each load, 0.17.0 | Each load, `982bbb2` |
|---|---|---:|---:|---:|---|---|
| 01 | `nsfas.org.za` | 5 | 0 | **3** | 0, 0, 0, 0, 0 | 3, 3, 3, 3, 3 |
| 03 | `lnk.lt/straipsniai/lietuvoje/pabodo-iprastos-ekskursijos-kviecia-i-arestine/414985` | 5 | 0 | **5** | 0, 0, 0, 0, 0 | 5, 5, 5, 5, 0 |
| 07 | `www.printos.com/start` | 5 | 0 | 0 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| 09 | `www.wordtracker.com` | 4 | 0 | **4** | 0, 0, 0, 0, 0 | 4, 4, 4, 4, 4 |
| 10 | `www.ird.gov.hk/eng/index.htm` | 5 | 0 | **3** | 0, 0, 0, 0, 0 | 3, 3, 3, 3, 3 |
| 11 | `www.sugarlabs.org` | 4 | 3 | 3 | 3, 3, 3, 3, 3 | 3, 3, 3, 3, 3 |
| 13 | `phonebookrecoveries.live` | 5 | 0 | **5** | 0, 0, 0, 0, 0 | 5, 5, 5, 5, 5 |
| 15 | `premiumkino.de/kontakt/kino-programmabruf-per-api` | 5 | 0 | **5** | 0, 0, 0, 0, 0 | 5, 5, 5, 5, 5 |
| 19 | `www.sellpy.se/checkout/cart` | 5 | 0 | **3** | 0, 0, 0, 0, 2 | 3, 0, 3, 4, 3 |
| 20 | `winna.com/promotions/vip-transfer` | 5 | 1 | **2** | 0, 1, 2, 2, 1, 2, 1, 2, 2, 1 | 0, 2, 2, 2, 2, 1, 2, 2, 2, 1 |
| 24 | `glennbeck.com/read/articles/glenn-becks-statement-on-cuba-strikes` | 5 | 0 | **5** | 0, 0, 0, 0, 0 | 5, 5, 5, 5, 5 |
| 25 | `www.idea.ai/ai-video-generator/create` | 5 | 0 | 0 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 |
| 32 | `www.lina.co.kr/company/about` | 5 | 0 | **5** | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 | 0, 5, 5, 5, 0, 5, 0, 5, 5, 0 |
| 35 | `shopeefood.vn/ho-chi-minh/fresh` | 5 | 0 | 0 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| 36 | `babu88q.com/reward/rewardStore` | 5 | 3 | 3 | 3, 3, 3, 3, 3 | 3, 3, 3, 3, 3 |
| 37 | `www.toolsvilla.com` | 5 | 0 | **5** | 5, 0, 0, 0, 0 | 5, 5, 5, 5, 5 |
| 38 | `www.hollandandbarrett.com/shop/highlights/offers` | 5 | 0 | 0 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| 39 | `www.jbhifi.co.nz/blogs/latest-tech` | 5 | 0 | 0 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| 40 | `www.disa.mil` | 5 | 0 | 0 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| 44 | `www.registrucentras.lt/p/gestu-kalba` | 5 | 0 | **5** | 0, 0, 0, 0, 0 | 5, 5, 5, 5, 5 |
| 47 | `yeahmobi.com` | 5 | 1 | 1 | 1, 1, 1, 1, 1 | 1, 1, 1, 1, 1 |
| 52 | `cinematicket.org/home/cinema` | 5 | 0 | 0 | 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 | 0, 5, 0, 0, 5, 5, 5, 0, 0, 5 |
| 55 | `www.facer.io/watchface/DzyKWwSYTt` | 4 | 0 | 0 | 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0 |
| 59 | `dramascript.net/pages/quiz.html` | 5 | 0 | **5** | 0, 0, 0, 0, 0 | 5, 5, 5, 5, 5 |
| 60 | `guidely.in/pdf-courses-dashboard/home` | 5 | 4 | 4 | 1, 4, 1, 4, 4, 4, 4, 0, 4, 1 | 1, 4, 4, 4, 4, 4, 0, 4, 4, 4 |

**Seven of these pages were also loaded in two other runs**, ten more times per version with the same builds, from 02:26 to 04:03 UTC, partly on a busy computer: 07, 19, 24, 38, 39, 44
and 60. Over all loads together every median stays the same. In the ten more loads alone one differs: page 60 has a median of 1 with 0.17.0, not 4. The table holds only the first run.

The release candidate `c61c16d` came four commits later. We loaded only three of these pages again with it, five times each: 01, 10 and 47 gave
the same numbers. The others were not repeated.

## The 142 pages of the 0.16.0 test

We loaded the [pages of the 0.16.0 live test](../0.16.0/README.md) with the same two builds, five or ten times each, 27 of them without a list of facts.

| Pages | Number | Facts | 0.17.0 | Build `982bbb2` |
|---|---:|---:|---:|---:|
| Incomplete before 0.16.0 | 48 | 247 | 141 | 152 |
| Complete before 0.16.0 | 63 | 330 | 324 | 314 |
| Incomplete before, cause not studied | 4 | 21 | 13 | 15 |

- **Two pages lost all five facts in this build:** `3rptzdm8.com` and `tjw019yu.com`. This was a defect. The candidate `c61c16d` corrects it: with it both pages gave five of five
  facts in all ten loads, like 0.17.0.
- **The computer was busy**, with a load of up to 76, and BrewDoc has limits in real time. So single numbers of this table are weak.
- **Some pages change from load to load.** In a repeat with the same build, also on a busy computer, `dcs.vn` gave facts in 2 of 10 loads and with 0.17.0 in 6.
  With `c61c16d` on a quiet computer it was 7 of 10 for both. `k74app.com` gave them in 5 of 10 against 8 in that repeat, in 4 against 3 in another run. It was not repeated with `c61c16d`.
- With `c61c16d` we loaded 26 of the 142 pages again, not all. By our rule none lost a fact.
