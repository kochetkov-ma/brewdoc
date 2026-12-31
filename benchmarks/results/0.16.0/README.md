# BrewDoc 0.16.0 on 142 known live pages

**On 48 pages where facts were missing before, 0.16.0 finds 150 of 244 facts, 0.15.1 finds 50.** On 63 pages that were complete before,
0.16.0 finds 325 of 330 and 0.15.1 finds 323. By [our rule](#the-rule) no page lost a fact, and no page that 0.15.1 read is refused now.

**This is no general rate.** We knew all these pages and wrote 0.16.0 with them. Expect less on others:
on [60 pages drawn by lot](sealed-script-pages/README.md) 0.16.0 finds 187 of 297 facts, 0.15.1 finds 155.

**Many pages still fail.** On 11 of the 48 pages 0.16.0 finds nothing.

| Pages | Number | Facts | 0.15.1 | 0.16.0 | Facts won | Facts lost |
|---|---:|---:|---:|---:|---:|---:|
| Incomplete before | 48 | 244 | 50 | **150** | 100 | 0 |
| Complete before | 63 | 330 | 323 | **325** | 2 | 0 |
| Incomplete before, cause not studied | 4 | 21 | 8 | **15** | 7 | 0 |
| Without a list of facts | 27 | | | | | |

"Before" means one earlier load of each page with 0.15.0 and `--allow-post`. The columns with versions add up the median of each page.
After ten loads the lower of the two middle fact counts is used.

**On the 20 script pages of our [comparison with other tools](../../../docs/benchmarks.md#which-tool-finds-the-facts-on-live-web-pages)
0.16.0 finds 90 of 112 facts, 0.15.1 finds 80.** Three give nothing: `duolingo.com`, `khanacademy.org` and `addons.mozilla.org`. The other tools ran
on another day, computer and network, so their numbers compare only roughly. These pages are among the 142.

## Pages that got better

30 pages won facts. On 10 of them, and on 2 pages without a list of facts, 0.15.1 gave no text in most loads and 0.16.0 does.

| Page | Facts | 0.15.1 | 0.16.0 | Loads with text, 0.15.1 | Loads with text, 0.16.0 |
|---|---:|---:|---:|---:|---:|
| `diariodarepublica.pt` | 5 | 0 | **2** | 5 of 5 | 5 of 5 |
| `kaggle.com` | 5 | 3 | **5** | 5 of 5 | 5 of 5 |
| `ted.com` | 6 | 2 | **6** | 5 of 5 | 5 of 5 |
| `platform.opentargets.org` | 6 | 0 | **6** | 0 of 5 | 5 of 5 |
| `u38993vr.com` | 5 | 0 | **5** | 5 of 5 | 5 of 5 |
| `ankara.edu.tr` | 5 | 0 | **5** | 5 of 5 | 5 of 5 |
| `netbk.co.jp` | 5 | 1 | **5** | 5 of 5 | 5 of 5 |
| `asoview.com` | 5 | 0 | **2** | 5 of 5 | 5 of 5 |
| `escapefromtarkov.com` | 5 | 4 | **5** | 5 of 5 | 5 of 5 |
| `smi2.net` | 5 | 0 | **5** | 5 of 5 | 5 of 5 |
| `k74app.com` | 5 | 0 | **5** | 0 of 5 | 5 of 5 |
| `emusic.com` | 5 | 0 | **5** | 0 of 5 | 5 of 5 |
| `xyy378f73hv.com` | 5 | 0 | **5** | 5 of 5 | 5 of 5 |
| `tracking-hub.com` | 5 | 3 | **5** | 5 of 5 | 5 of 5 |
| `cgat.gov.in` | 5 | 0 | **5** | 5 of 5 | 5 of 5 |
| `chartink.com` | 5 | 0 | **5** | 0 of 5 | 5 of 5 |
| `icsi.edu` | 5 | 0 | **2** | 5 of 5 | 5 of 5 |
| `hxb.com.cn` | 5 | 4 | **5** | 5 of 5 | 5 of 5 |
| `dreamforge.vip` | 5 | 0 | **2** | 5 of 5 | 5 of 5 |
| `dcs.vn` | 5 | 0 | **5** | 6 of 10 | 8 of 10 |
| `vnu.edu.ua` | 5 | 0 | **2** | 5 of 5 | 5 of 5 |
| `viettel.vn` | 5 | 0 | **5** | 0 of 5 | 5 of 5 |
| `rta.ae` | 5 | 0 | **4** | 5 of 5 | 5 of 5 |
| `jobseeker.com` | 5 | 0 | **4** | 5 of 5 | 5 of 5 |
| `pompom456x.net` | 5 | 0 | **4** | 1 of 5 | 5 of 5 |
| `coze.cn` | 5 | 0 | **5** | 0 of 5 | 4 of 5 |
| `vidogrid.ai` | 5 | 0 | **3** | 1 of 5 | 5 of 5 |
| `jackpotcity.co.za` | 5 | 3 | **5** | 5 of 5 | 5 of 5 |
| `treasurenova.net` | 5 | 0 | **5** | 0 of 5 | 4 of 5 |
| `briscoes.co.nz` | 5 | 0 | **2** | 0 of 5 | 5 of 5 |
| `anilist.co` | - | - | - | 0 of 5 | 5 of 5 |
| `app.uniswap.org` | - | - | - | 0 of 5 | 5 of 5 |

`k74app.com`: 0.15.1 stopped at its time limit of 12 seconds and took the page for a reCAPTCHA check. 0.16.0 reads its content. It answered
no check and sent no POST.

## Pages that still fail

- **Seven pages answer with a bot check**, and both versions refuse them in every load: `khanacademy.org`, `addons.mozilla.org`,
  `globovision.com`, `hotelsone.com`, `invitro.ru`, `patriarchia.ru` and `eluniversal.com`. BrewDoc never answers such checks.
- Four more of the 48 give no fact: `duolingo.com`, `blablalink.com`, `worldtabletennis.com` and `zenandfe.com`.
- Of the pages without a list of facts, both versions refuse five: `data.europa.eu`, `ensembl.org`, `play.grafana.org`,
  `registry.terraform.io` and `sourcegraph.com`.

## Pages that change from load to load

Our rule counts these as equal. In single loads 0.16.0 did worse on three of them:

- `lonelyplanet.com`: 4 instead of 6 facts in 3 of 10 loads. 0.15.1 found 6 in all ten.
- `ebi.ac.uk`: no fact in 3 of 10 loads, once because the time ran out. With 0.15.1 it was 1 of 10.
- `clinicaltrials.gov`: a bot check in 5 of 10 loads, with 0.15.1 in 3.

`goodreads.com` refused both versions in 5 of 10 loads. So its median is 0 for both.

## Pages without a list of facts

We compared the words of 27 pages. `anilist.co` and `app.uniswap.org` give text only with 0.16.0, `artifacthub.io` gives 19 more words
and lost one, "loading".
`docsify.js.org` lost 10 words and won 8: all belong to an advertisement that changes between loads. The other 23 show no
difference by our rule.

## Time

**We claim no gain in speed.** Up to four pages loaded at a time, and the time of a load depends on the site and the network.

| Median seconds per page, added up | 0.15.1 | 0.16.0 | Faster | Slower |
|---|---:|---:|---:|---:|
| Incomplete before | 293 | 318 | 26 | 20 |
| Complete before | 236 | 184 | 49 | 14 |
| All 142 pages | 676 | 633 | 97 | 42 |

`uniprot.org` got slowest: 19 seconds more, with the same 4 of 6 facts. All loads together took 3,695 and 3,438 seconds.

## The rule

- Each version loaded each page five times, in turn. A fact is there if 4 or 5 loads have it, and absent if 0 or 1 have it.
- Absent before and there now is won, the other way round is lost.
- With 2 or 3 of 5 we loaded the page five more times with both versions. Then a difference of 5 of 10 loads decides. That was needed on seven pages.
- Whether BrewDoc gives text at all is judged the same way.
- A word is lost if all loads but one of 0.15.1 have it and none of 0.16.0. Won is the other way round.

## Limits

- **No browser ran beside it.** Sites change, so a missing fact may no longer be on the page.
- One Mac with 16 cores, one network, 2026-12-30 from 04:52 to 05:39 UTC. 1,490 loads, none left out. The computer was quiet: its load was 8.7 at most.
- 0.15.1 is the public package. 0.16.0 was measured before its release, as a package built from commit `6270200`. Its hash is in `results.json`.
- Three facts of `social.coop` are posts of private people. We did not look for them, and they are not in the 244.

## Check it yourself

```bash
brewdoc --url https://www.ted.com/talks/sir_ken_robinson_do_schools_kill_creativity --body-only --out page.md
```

Pages change, so other numbers are likely.

[results.json](results.json) has every load as one row: facts found by number, words, first cause, seconds and load of the computer. `load_columns`
names the values of a row. `old` is 0.15.1, `new` is 0.16.0. The facts themselves were fixed before: pages `sealed-…` in the [sealed results](https://github.com/kochetkov-ma/brewdoc/blob/v0.18.0/benchmarks/results/0.14.0/sealed-script-pages/results.json), pages
`mixed-…` and `script-…` in [live-pages.json](../../competitors/live-pages.json). The files here hold no text of a page. The receipts are not public.
