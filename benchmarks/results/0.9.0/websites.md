# Website text recovery in the 0.9.0 release candidate

The candidate recovered **47/53 expected records on 22 synthetic dynamic pages**,
up from 34/53 with automatic JavaScript rendering. On six live dynamic examples it recovered
**64/122 visible fields**, up from 40/122. These targeted checks use different scoring rules.
Neither result estimates the share of websites BrewDoc can read.

The website baseline was the development snapshot `5b9c3dc`, which already included
some URL improvements beyond the 0.8.0 release. Both checks ran again on candidate
`740ee71` after the script lifecycle, CSS comment, Unicode URL and placeholder fixes.
The measured `src/brewdoc` Git trees were `9171edc1f4ab3fb098638649ab0ab49318716788`
and `6d86b7278a7123e27cef1e021648e5a0fb460d8c`. Both ran from source on CPython 3.12.14.
Browsers supplied the reference results. BrewDoc ran with its own optional JavaScript engine.

## Frozen pages

Chromium 159.0.8154.6, Firefox 159.0 and WebKit 27.2 each recovered 57/57 records on 24/24
pages. Playwright 1.65.1 used a fresh context per page, a 1024 × 768 viewport and en-US
locale. The browsers and BrewDoc received the same fixed HTML, CSS, scripts and API
responses offline. Browsers waited up to four seconds for the expected text after load.
BrewDoc used a ten-second timeout. The examples were shared for diagnosis during development.

| Mode | Dynamic records | Complete dynamic pages | All records | Complete pages | Refusals |
|---|---:|---:|---:|---:|---:|
| Baseline auto | 34/53 | 11/22 | 37/57 | 11/24 | 7/24 |
| Baseline always | 36/53 | 12/22 | 39/57 | 12/24 | 7/24 |
| Candidate auto or always | 47/53 | 18/22 | 50/57 | 18/24 | 3/24 |
| Candidate auto or always with `--fetch-css` | 47/53 | 19/22 | 51/57 | 21/24 | 3/24 |

Each authored record counted once after collapsing whitespace and removing Markdown heading
and table syntax. A complete page required all records in order, without duplicates or extra
text. Refusals scored zero. A partial receipt could still contain every record, as happened
with both module examples and session storage.

The dynamic cases covered startup events, imports, JSON fetches, XHR, promises, timers,
routing, observers, viewport queries, storage, templates, catalog cards and tables. The
candidate still refused pages requiring `history.pushState`, a delayed write through a
stored element reference or `IntersectionObserver`. Fetching CSS removed a stale score
after a class change. It also fixed both static controls, a duplicated mobile price and
an external rule overriding an earlier inline stylesheet.

## Live websites

The CLI ran with `--url`, `--body-only` and `--render-js auto` or `--render-js always`,
without external CSS. Both modes scored identically. Chromium used the same viewport and
locale as above, with up to 14.5 seconds for visible content. The comparison covered the
initial document, including content below the fold, without interaction or pagination.

| Page and measured fields | Baseline | Candidate |
|---|---:|---:|
| [Quotes](https://quotes.toscrape.com/js/) · text and author | 20/20 | 20/20 |
| [Delayed quotes](https://quotes.toscrape.com/js-delayed/) · text and author | 20/20 | 20/20 |
| [ScrapingCourse](https://www.scrapingcourse.com/javascript-rendering) · product and price | 0/24 | 24/24 |
| [React TodoMVC](https://todomvc.com/examples/react/dist/) · heading, placeholder and footer lines | 0/5 | 0/5 |
| [Vue TodoMVC](https://todomvc.com/examples/vue/dist/) · same fields | 0/5 | 0/5 |
| [Film awards](https://www.scrapethissite.com/pages/ajax-javascript/#2015) · title, nominations and awards | 0/48 | 0/48 |
| **Dynamic fields** | **40/122** | **64/122** |
| **Dynamic pages with every measured field** | **2/6** | **3/6** |
| [Books, static control](https://books.toscrape.com/) · name, price and availability | 60/60 | 60/60 |

Only readable Markdown counted. The scorer normalized whitespace, case and Unicode compatibility
forms. Authors, prices and award counts had to stay with their records. ScrapingCourse
returned all twelve products in a partial capture. React returned an empty-shell refusal,
Vue produced no readable content and the awards page supplied year links without film rows.
The TodoMVC score includes controls and footer text that Markdown may omit by design.

The quote pages share content, as do the TodoMVC examples. [ScrapingClub](https://scrapingclub.com/exercise/list_infinite_scroll/)
was excluded because Chromium could not connect. Live resources can change between runs.
