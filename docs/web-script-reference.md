# What page scripts can use

When scripts run and which page you get: [Scripts on web pages](web-javascript.md).

## Functions

| Area | Supported |
|---|---|
| Scripts | Classic scripts, modules, static and dynamic imports, import maps. Modules need a JavaScript media type. Classic scripts run with others too, but not as image, audio, video, CSV, HTML page or with `nosniff` |
| Page | Reading and changing elements, events (at most 64 inside each other), custom elements, open shadow roots with slots, also those that the server sends (`shadowrootmode`), `MutationObserver`, `DOMContentLoaded`, `load`, `document.doctype`, handlers written as attributes, such as `onload` |
| Forms and tables | Fields, also those tied by `form="id"`, rows and their events. Form checks know `required` and messages of the page |
| Built-ins | Scripts may change built-in functions, as polyfills do. BrewDoc's own reading, reports and requests stay as they are. `window` is the global object. `RegExp.$1` to `$9` work if a script contains `RegExp.$` or `RegExp["$`, in an imported module from the next task on. `querySelector`, `className` and number and date formats overwrite them |
| Visibility | `IntersectionObserver` reports every shown element as visible, and again when its list grew above it, at most five times on a page |
| Time | Promises, `setTimeout`, `setInterval`, `requestAnimationFrame`, `requestIdleCallback` |
| Network | `fetch` and `XMLHttpRequest` with GET, HEAD and [POST](#post-requests). Answers as text, JSON, bytes, `Blob` or document. See [Requests of scripts](#requests-of-scripts) |
| Address | `location.hash`, `history.pushState`, `history.replaceState` (a state above 1 MiB throws a `DataCloneError`), steps back and forward inside the page, `URL` as in browsers, `<base>` |
| Data | `TextEncoder`, `TextDecoder` for UTF-8, `structuredClone`, `MessageChannel` and `postMessage` (each message is a task of its own, in the order sent), `Blob`, `File`, `FileReader`, `FormData`, streams, also of an answer, SHA-1, SHA-256, SHA-384 and SHA-512 in `crypto.subtle`. `Math.random`, `crypto.getRandomValues` and `randomUUID` with a fixed sequence |
| Language | `Intl` and `toLocaleString` for English and UTC, with short numbers such as `1.2K`, money, percent, units, ranges, plurals, lists, `2 days ago` and common names of countries and languages. [Other languages](#other-languages) get neutral forms. `Intl.Locale` splits valid names as browsers do, but `maximize` knows the region only for English. Without a time zone `toLocaleString` prints dates in that of your computer |
| Storage | `localStorage` and `sessionStorage`, empty at the start, gone at the end |
| Screen | A fixed size of 1,024 × 768 pixels, `matchMedia` for screen and width |
| Cookies | `document.cookie`, for the time of [one call](#cookies) |
| Browser name | `navigator.userAgent` is the [name that servers see](web.md#the-name-that-sites-see) |

Of 60 chosen files of [web-platform-tests](https://github.com/web-platform-tests/wpt), 50 give a result, and 295 of their 575 checks pass.

`XPathEvaluator` answers only the question that htmx asks.

## Functions without effect

- Layout sizes are 0, scrolling does nothing, a canvas stays empty. `ResizeObserver` and `PerformanceObserver` never report. `MutationObserver` names the observed element as `target`.
- Added style sheets count as loaded, but are not requested. `CSS.supports` always says yes.
- Pictures are never loaded. One outside the page whose `src` a script sets to a `data:` address reports `error`, so a script that handles this goes on.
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

Redirects and CORS questions, which ask another site for permission, count as requests.

| Request | Sent |
|---|---|
| GET or HEAD to the page's own scheme and host | With the headers of the script |
| GET or HEAD to another site | With `Accept`, `Accept-Language`, `Content-Language` and the `Content-Type` of a form or plain text. As browsers do, BrewDoc first asks by OPTIONS for all others, such as `application/json` |
| A redirect to another site | Without the headers of the script |
| [POST](#post-requests) | With the same rules for headers. Never with `--no-allow-post` |
| PUT, PATCH, DELETE and other methods | Never |

A request from an `https` page to `http`, or to a port except 80 and 443, fails alone, and the capture is `partial`. An address with a user name fails too, but is `partial` only for a script or module. A redirect to any of these refuses the page.

With `credentials: 'include'` a page reads the answer of another host only if that names it and sends `Access-Control-Allow-Credentials: true`.

Headers that browsers drop are left out, such as `Cookie`, `Host`, `Origin`, `Referer`, `User-Agent`, `Proxy-*`, `Sec-*`, `Access-Control-Request-*`, and those for connection, length, encoding and date. So is an `Authorization` without a value (empty, `Bearer null`, `token`).

These headers stop a request:

- `Authorization` with a value, `Forwarded`, `X-Forwarded-*`, `X-Real-IP`, other `Access-Control-*`
- Those for another method, such as `X-HTTP-Method-Override`
- Look-alikes of these and the dropped ones, such as `Proxy_Authorization`
- A name over 64 or a value over 1,024 characters, over 16 KiB together, or characters outside ASCII

## POST requests

Some pages ask for their content by POST, for example with GraphQL. Scripts that run may send it, in every mode. `--no-allow-post` stops it.

**What you should know:**

- A POST can change something on a server, such as place an order or cast a vote. BrewDoc does not check what a POST does.
- Scripts may send data to any public site, trackers included, as in a browser. Only on [some short pages](web-javascript.md#when-scripts-run) known trackers get nothing.
- Two runs send everything twice.
- Your logins and the cookies of your browser are not sent, nor is a POST with a login in the header `Authorization`. Keys that the page itself puts into the data or other headers are.

**How it works:**

- With `--no-allow-post` content can be missing, and the [first cause](web-javascript.md#the-first-cause) can name `POST`. `--allow-post` means the default and stays for older commands.
- Each POST goes out once per run. If a page sends the same one again after its answer, for example to ask whether a job is done, it gets the first answer again. The capture is then `partial`, and the first cause is `repeated_post` if there is no other. Two POSTs are the same if address, body, headers and the site of the page are equal. Cookies do not count.
- A POST fails alone, and the page goes on, if it is above a [limit](limits.md#web-addresses), has a refused header, goes to a refused port, a private address or a `.local` name, or gets no permission or no answer. So does one that the server redirects. Answers to POST have 32 MiB of their own.
- The wait for POSTs is [limited](limits.md#web-addresses). Scripts lose no time by it.
- A stream as a body is not sent.
- The [receipt](receipt.md#web-addresses) counts the POSTs and names where they went, but not what they held.

## Cookies

Every call starts without cookies and forgets those that a page, its files and scripts set. It never reads those of your browser, and you cannot add your own.

They go only to the site of the page: its host without `www.`, and hosts below it. Unlike in a browser, a page of `shop.example.com` gives none to `example.com`.

| Request | Cookies |
|---|---|
| Classic scripts, `credentials: 'include'`, `withCredentials` | Those of the site |
| Modules, style sheets, other requests of scripts | Only to the scheme and host of the page, none after a redirect elsewhere |
| `credentials: 'omit'`, CORS questions, other sites | None sent, none kept |

- `document.cookie` reads and writes them, except `HttpOnly` ones. The next request that is not [loaded ahead](web-javascript.md#files-loaded-ahead) carries what a script wrote.
- A page that a script opens does not get what scripts wrote or files set.
- BrewDoc refuses bot checks that it knows, keeps no proof of a passed one, such as `cf_clearance`, and never returns to a page that led on by itself, or to one before it. An unknown check can pass unnoticed.
- Cookies of Google's tags, such as `_ga`, are dropped: they change links in every run.
- The [receipt](receipt.md#web-addresses) counts them. Only `reload_cookie` holds a name, none a value.

## A page that only sets a cookie

Some servers first send an empty page whose only script sets a cookie and reloads. BrewDoc knows two forms of this script, with the cookie as fixed text. It runs neither, but loads the address again with it.

- This happens at most once per run and counts as a redirect. `--no-render-js` switches it off.
- The cookie goes only to the same host, also for its scripts and data.

Up: [Websites](web.md) · Next: [Scripts on web pages](web-javascript.md) · [Limits](limits.md)
