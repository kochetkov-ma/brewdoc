# What page scripts can use

The functions, requests and languages that the scripts of a web page find in BrewDoc. When scripts run and which page you get is on [Scripts on web pages](web-javascript.md).

## Functions

| Area | Supported |
|---|---|
| Scripts | Classic scripts, modules, static and dynamic imports, import maps |
| Page | Reading and changing elements, events (at most 64 inside each other), custom elements, open shadow roots with slots, also those that the server sends (`shadowrootmode`), `MutationObserver`, `DOMContentLoaded`, `load`, handlers written as attributes, such as `onload` |
| Forms and tables | Fields, rows and their events. Form checks know `required` and messages of the page |
| Built-ins | Scripts may change built-in functions, as polyfills do. That changes only what they see themselves, not what BrewDoc reads, reports or requests. `window` is the global object |
| Visibility | `IntersectionObserver` reports every shown element as visible, and again when its list grew above it, at most five times on a page |
| Time | Promises, `setTimeout`, `setInterval`, `requestAnimationFrame`, `requestIdleCallback` |
| Network | `fetch` and `XMLHttpRequest` with GET and HEAD, answers as text, JSON, bytes, `Blob` or document. See [Requests of scripts](#requests-of-scripts) |
| Address | `location.hash`, `history.pushState`, `history.replaceState`, steps back and forward inside the page, `URL` as in browsers, `<base>` |
| Data | `TextEncoder`, `TextDecoder` for UTF-8, `structuredClone`, `MessageChannel` and `postMessage` (a message arrives in turn with promise callbacks, so earlier than in a browser), `Blob`, `File`, `FileReader`, `FormData`, streams, also of an answer, SHA-1, SHA-256, SHA-384 and SHA-512 in `crypto.subtle`. `Math.random`, `crypto.getRandomValues` and `randomUUID` with a fixed sequence |
| Language | `Intl` and `toLocaleString` for English and UTC, with short numbers such as `1.2K`, money, percent, units, ranges, plurals, lists, `2 days ago` and common names of countries and languages. [Other languages](#other-languages) get neutral forms. `Intl.Locale` splits valid names as browsers do, but `maximize` knows the region only for English. Without a time zone `toLocaleString` prints dates in that of your computer |
| Storage | `localStorage` and `sessionStorage`, empty at the start and gone at the end |
| Screen | A fixed size of 1,024 × 768 pixels, `matchMedia` for screen and width |
| Cookies | Reads as empty, writes are ignored |

Of 60 test files that we chose from [web-platform-tests](https://github.com/web-platform-tests/wpt), 50 report a result (43 in 0.12.1), and 295 of their 575 checks pass (195 of 474). That is a small selection, no score for how well BrewDoc follows the standards.

`XPathEvaluator` answers only the one question that htmx asks.

## Functions without effect

- Layout sizes are 0, scrolling does nothing, a canvas stays empty. `ResizeObserver` and `PerformanceObserver` never report. `MutationObserver` names the observed element as `target`.
- An added style sheet counts as loaded, but is not requested. `CSS.supports` always says yes.
- An animation of an element only takes its time.
- `navigator.sendBeacon` and `no-cors` requests to other sites send nothing.
- `document.referrer` and `navigator.platform` are empty.

## Functions that always fail

These fail as if they were switched off in a browser: `indexedDB`, `Worker`, loading a `FontFace`, playing audio or video, notifications, windows and dialogs. `WebSocket` and `EventSource` fail too. The [first cause](web-javascript.md#the-first-cause) names them, because their data is missing.

**Not supported:** clicks of a user, frames, closed shadow roots, logins, POST requests.

## Other languages

Numbers, shares and the usual money look as in a browser in 26 languages: Chinese, Croatian, Czech, Danish, Dutch, English, Finnish, French, German, Greek, Hungarian, Indonesian, Italian, Japanese, Korean, Norwegian, Polish, Portuguese, Romanian, Russian, Slovak, Spanish, Swedish, Turkish, Ukrainian and Vietnamese. Other formats, also dates in British English, show forms that nobody can misread:

| A script formats | You get |
|---|---|
| A date or time | `2026-12-27`, `14:05` |
| Another number or money | `1234.5`, `1234.50 EUR` |
| A time in a zone other than UTC | The time in UTC with the label `UTC` |
| Words, such as a month alone or `3 days ago` | English words. Lists without `and` |

For these, and for a range of numbers in another language, the capture is `partial`, `errors` names the kind of format and `first_cause` the function. Whole numbers below 1,000 and the plurals of 23 other languages are correct and need no mark.

## Requests of scripts

Scripts may only read. Redirects and CORS questions, by which BrewDoc asks another site for permission, count as requests.

| Request | Sent |
|---|---|
| GET or HEAD to the page's own scheme and host | With the headers of the script |
| GET or HEAD to another site | With `Accept`, `Accept-Language` and `Content-Language`. For others BrewDoc first asks by OPTIONS |
| A redirect to another site | Without the headers of the script |
| With a body or another method | No, with one exception |

The exception: on `hn.algolia.com`, with `--render-js auto` or `always`, the page may send its own search by POST, without any user data.

As in a browser, a page opened by `https` gets no scripts or data from `http`, and the capture is `partial`. A redirect from `https` to `http` refuses the page.

A request that asks for cookies goes out without them. As in browsers, the page then reads the answer of another site only if that site names it and sends `Access-Control-Allow-Credentials: true`.

These headers stop a request:

- `Authorization`. An empty one, or one without a real value (`Bearer null`, `Bearer undefined`, `Basic null`, `token`), is only left out
- `Cookie`, `Host`, `Origin`, `Referer`, `User-Agent`, `Forwarded`, `X-Forwarded-*`, `X-Real-IP`, `Proxy-*`, `Sec-*`, `Access-Control-*`
- Headers for the connection, length, encoding or date, or for another method, such as `X-HTTP-Method-Override`
- A name over 64 or a value over 1,024 characters, over 16 KiB together, or characters outside ASCII

Up: [Websites](web.md) · Next: [Scripts on web pages](web-javascript.md) · [Limits](limits.md)
