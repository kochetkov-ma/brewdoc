# What page scripts can use

What page scripts find in BrewDoc. When they run and which page you get: [Scripts on web pages](web-javascript.md).

## Functions

| Area | Supported |
|---|---|
| Scripts | Classic scripts, modules, static and dynamic imports, import maps. Modules need a JavaScript media type. Classic scripts run with others too, but not as image, audio, video, CSV, HTML page or with `nosniff` |
| Page | Reading and changing elements, events (at most 64 inside each other), custom elements, open shadow roots with slots, also those that the server sends (`shadowrootmode`), `MutationObserver`, `DOMContentLoaded`, `load`, handlers written as attributes, such as `onload` |
| Forms and tables | Fields, rows and their events. Form checks know `required` and messages of the page |
| Built-ins | Scripts may change built-in functions, as polyfills do. BrewDoc's own reading, reports and requests stay as they are. `window` is the global object |
| Visibility | `IntersectionObserver` reports every shown element as visible, and again when its list grew above it, at most five times on a page |
| Time | Promises, `setTimeout`, `setInterval`, `requestAnimationFrame`, `requestIdleCallback` |
| Network | `fetch` and `XMLHttpRequest` with GET and HEAD, and with POST if you [allow it](#post-requests). Answers as text, JSON, bytes, `Blob` or document. See [Requests of scripts](#requests-of-scripts) |
| Address | `location.hash`, `history.pushState`, `history.replaceState`, steps back and forward inside the page, `URL` as in browsers, `<base>` |
| Data | `TextEncoder`, `TextDecoder` for UTF-8, `structuredClone`, `MessageChannel` and `postMessage` (a message arrives in turn with promise callbacks, so earlier than in a browser), `Blob`, `File`, `FileReader`, `FormData`, streams, also of an answer, SHA-1, SHA-256, SHA-384 and SHA-512 in `crypto.subtle`. `Math.random`, `crypto.getRandomValues` and `randomUUID` with a fixed sequence |
| Language | `Intl` and `toLocaleString` for English and UTC, with short numbers such as `1.2K`, money, percent, units, ranges, plurals, lists, `2 days ago` and common names of countries and languages. [Other languages](#other-languages) get neutral forms. `Intl.Locale` splits valid names as browsers do, but `maximize` knows the region only for English. Without a time zone `toLocaleString` prints dates in that of your computer |
| Storage | `localStorage` and `sessionStorage`, empty at the start, gone at the end |
| Screen | A fixed size of 1,024 × 768 pixels, `matchMedia` for screen and width |
| Cookies | Reads as empty, writes are ignored. BrewDoc itself handles [one case](#a-page-that-only-sets-a-cookie) |
| Browser name | `navigator.userAgent` is the [name that servers see](web.md#the-name-that-sites-see) |

Of 60 chosen files of [web-platform-tests](https://github.com/web-platform-tests/wpt), 50 give a result (43 in 0.12.1), and 295 of their 575 checks pass (195 of 474). The selection is small.

`XPathEvaluator` answers only the question that htmx asks.

## Functions without effect

- Layout sizes are 0, scrolling does nothing, a canvas stays empty. `ResizeObserver` and `PerformanceObserver` never report. `MutationObserver` names the observed element as `target`.
- Added style sheets count as loaded, but are not requested. `CSS.supports` always says yes.
- Pictures are never loaded. One that is not on the page and has a `data:` address reports `error`, so that a script waiting for it goes on.
- An animation only takes its time.
- `navigator.sendBeacon` and `no-cors` requests to other sites send nothing.
- `document.referrer` and `navigator.platform` are empty.

## Functions that always fail

These fail as if they were switched off in a browser: `indexedDB`, `Worker`, loading a `FontFace`, playing audio or video, notifications, windows and dialogs. `WebSocket` and `EventSource` fail too. The [first cause](web-javascript.md#the-first-cause) names them.

**Not supported:** clicks of a user, frames, closed shadow roots, logins.

## Other languages

Numbers, percent and common currencies look as in browsers in 26 languages: Chinese, Croatian, Czech, Danish, Dutch, English, Finnish, French, German, Greek, Hungarian, Indonesian, Italian, Japanese, Korean, Norwegian, Polish, Portuguese, Romanian, Russian, Slovak, Spanish, Swedish, Turkish, Ukrainian and Vietnamese. Other formats, also British dates, show clear forms:

| A script formats | You get |
|---|---|
| A date or time | `2026-12-27`, `14:05` |
| Another number or money | `1234.5`, `1234.50 EUR` |
| A time in a zone other than UTC | The time in UTC with the label `UTC` |
| Words, such as a month alone or `3 days ago` | English words. Lists without `and` |

For these, and for a range of numbers in another language, the capture is `partial`, `errors` names the kind of format and `first_cause` the function. Whole numbers below 1,000 and the plurals of 23 other languages are correct and need no mark.

## Requests of scripts

Without `--allow-post` scripts may only read. Redirects and CORS questions, which ask another site for permission, count as requests.

| Request | Sent |
|---|---|
| GET or HEAD to the page's own scheme and host | With the headers of the script |
| GET or HEAD to another site | With `Accept`, `Accept-Language`, `Content-Language` and the `Content-Type` of a form or plain text (`application/x-www-form-urlencoded`, `multipart/form-data`, `text/plain`). As browsers do, BrewDoc first asks by OPTIONS for all others, such as `application/json` |
| A redirect to another site | Without the headers of the script |
| POST | Only with [`--allow-post`](#post-requests), with one exception |
| PUT, PATCH, DELETE and other methods | Never |

The exception: on `hn.algolia.com`, with `--render-js auto` or `always`, the page may send its own search by POST, without user data.

A request from an `https` page to `http`, or to a port except 80 and 443, fails alone, and the capture is `partial`. An address with a user name fails too, but is `partial` only for a script or module. A redirect to any of these refuses the page.

Requests of scripts go out without cookies, even if asked. As in browsers, the page then reads the answer of another site only if that site names it and sends `Access-Control-Allow-Credentials: true`.

These headers stop a request:

- `Authorization`. One without a value (empty, `Bearer null`, `Bearer undefined`, `Basic null`, `token`) is only left out
- `Cookie`, `Host`, `Origin`, `Referer`, `User-Agent`, `Forwarded`, `X-Forwarded-*`, `X-Real-IP`, `Proxy-*`, `Sec-*`, `Access-Control-*`
- Headers for the connection, length, encoding or date, or for another method, such as `X-HTTP-Method-Override`
- A name over 64 or a value over 1,024 characters, over 16 KiB together, or characters outside ASCII

## POST requests

Some pages ask for their content by POST, for example with GraphQL. `--allow-post` lets their scripts do so. It is off by default.

```sh
brewdoc --url https://example.com/ --allow-post --out page.md
```

**Before you use it:**

- A POST can change something on a server, such as place an order or cast a vote. BrewDoc does not check what a POST does.
- Scripts may send data to any public site, trackers included. Only on [some short pages](web-javascript.md#when-scripts-run) known trackers get nothing.
- Two runs send everything twice.
- BrewDoc adds no login and no cookie. A POST with a login in the header `Authorization` is not sent. Keys that the page itself puts into the data or other headers are.

**How it works:**

- The option starts no scripts by itself. If they do not run, add `--render-js always`. With `--no-render-js` it is a wrong command.
- Each POST goes out once per run. If a page sends the same one again after its answer, for example to ask whether a job is done, it gets the first answer again. The capture is then `partial`, and the [first cause](web-javascript.md#the-first-cause) is `repeated_post` if nothing failed before. Two POSTs are the same if address, body, headers and the site of the page are equal.
- To another site, BrewDoc first asks by OPTIONS where browsers do, for example for JSON.
- A body may have 1 MiB. Up to 75 of the 150 requests may be POSTs and the questions before them.
- A POST above a limit, with a refused header, to a refused port or without permission fails alone. So does one that the server redirects: BrewDoc does not follow with the data. Once their answers have used up the 32 MiB of a run, the next GET refuses the page.
- A POST to a private address is never sent. It [refuses the page](web-javascript.md#what-happens-when-something-fails), as with GET.
- `navigator.sendBeacon`, `no-cors` requests to other sites and streams as a body send nothing.
- The [receipt](receipt.md#web-addresses) counts the POSTs and names where they went, but not what they held.

## A page that only sets a cookie

Some servers first send an empty page whose only script sets a cookie and loads the page again. BrewDoc knows two forms of this script, with the cookie as fixed text. It does not run the script, but loads the same address once more with that cookie.

- This happens at most once per run and counts as a redirect. `--no-render-js` switches it off.
- The cookie goes only to the same scheme and host, also after a redirect there, but never with requests of scripts. After a redirect to another site it is dropped. Nothing is stored.
- The receipt names the cookie in `reload_cookie`, without its value.

Up: [Websites](web.md) · Next: [Scripts on web pages](web-javascript.md) · [Limits](limits.md)
