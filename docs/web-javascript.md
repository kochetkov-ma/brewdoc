# Scripts on web pages

When BrewDoc runs the scripts of a web page, what its engine supports, and why a page can come out incomplete.

## The engine

BrewDoc runs scripts with QuickJS-NG and builds the page with LinkeDOM. Both come with it, and nothing is downloaded later. There is no browser, no layout and no screen. **Many pages that build their content with scripts need more than this engine:** on [20 such pages](benchmarks.md#which-tool-finds-the-facts-on-live-web-pages), recorded on 26 December 2026 and replayed offline, BrewDoc finds 64 of 112 facts and 0.12.1 finds 4. The linked live test measured 0.12.0, also 4. We developed with these pages, so expect less on others.

| Installation | Scripts |
|---|---|
| Python package on Windows x64, macOS with Apple Silicon, Linux x64 and ARM64 (glibc and Alpine) | Yes |
| Standalone, npm and Homebrew | Yes |
| Intel Mac, 32-bit or free-threaded Python | Not supported. Without the engine, pages convert without scripts |

If the engine is missing, the default mode converts what the page holds without scripts, marks it as partial and adds `javascript_unavailable` to the errors. `--render-js auto` and `--render-js always` check the engine before the first request and refuse without it.

## When scripts run

In the default mode and with `--render-js auto`, one of these signs is enough:

- The page has under 1,000 visible characters and asks to enable JavaScript.
- It has under 200 visible characters and an empty `#root`, `#app`, `#__next` or `#__nuxt`.
- The main section, or the page without one, has under 200 characters, and an inline script fills an empty or `Loading…` container.
- The main section holds only a loading message, and a script file is linked.
- The main section is empty, and a module or a deferred script is linked.
- A short page writes its content with `document.write`.
- The page has no readable text outside its menu and footer, or only `Loading…` or `Please wait`, and links a script file that is no known tracker or imports a module.
- The main section has under 300 characters, an empty `div`, list, section or table with an `id` or `class`, and a script from a file that is no known tracker. Or it has under 1,000 characters and a loading text. BrewDoc then runs the scripts only to be sure: they can add text. If words, links, table cells or numbers of the main section disappear, the page as loaded is kept. If they change nothing, the result is `static`. Known trackers are not requested, except on their own site.

A captcha is refused before any script runs. The address of a captcha service counts only if a script or frame loads it, not in settings or links. Beside a box such as `.g-recaptcha`, any address of the service counts. A reCAPTCHA that only rates a visit (`render=<site key>`, no box) does not count if the page, before or after its scripts, shows at least 200 characters and does not ask whether you are a robot. Also refused is a page titled only `Login`, `Log in` or `Sign in` with a password field. Other login pages convert as pages. An article that only explains how to enable JavaScript, or a page with such a notice in its footer, is not mistaken for an empty page.

BrewDoc can miss a page that looks complete but loads more later. The receipt then says `scripts_not_started` as [first cause](#the-first-cause). `--render-js always` can help with such a page.

## When the capture ends

Scripts are done when no request is open, no script is waiting and no timer is due within 500 ms. BrewDoc waits for a later timer in two cases:

- It can see that the timer fills an empty or `Loading…` container. The limit is 12 seconds of page time.
- The main section shows nothing but headings, buttons and a loading label, or an empty container with an `id` or `class`. The limit is 3 seconds of page time, or 100 timers.

Animation frames and intervals of up to 100 ms run on for up to 3 seconds of page time or 100 timers, but not into a timer that is due in more than 500 ms.

When nothing is left over and nothing failed, the capture is `settled`, otherwise `partial`.

**Page time** is a clock of its own. It counts 100 ms for the start, 100 ms for each request and a little for the work of the scripts. When nothing else is left to do, it jumps to the next timer. So the load of your computer does not decide which timers run. `Date` starts at the real date in the time zone of your computer, so a page that prints today's date changes every day.

In real time, after 12 seconds, or half of a shorter `--timeout`, BrewDoc takes the page as it is and marks it `partial`, also on a busy computer.

## Why a capture is partial

`partial` warns that something may be missing, but proves no loss. Once scripts have run, each of these is enough, even when all text is there:

- The page has a content security policy, as the header `Content-Security-Policy` or in its HTML. BrewDoc does not apply its rules.
- A script uses `localStorage` or `sessionStorage`, or asks for computed styles.
- A script waits for the answer of a worker or a database, or loads a font. A mere test for these functions does not count.
- A module imports another file. BrewDoc cannot see when the import is done. Then `pending.modules` is `null`.
- A script opens another address, or an endless list was stopped after five more parts.
- A visible text still says only `Loading` or `Please wait`, also in German, French, Spanish, Portuguese or Russian. If scripts never started, it counts in a main section under 1,000 characters.
- Something is left over: a timer due in more than 500 ms (900 ms is enough), a repeating timer after its first tick, an animation frame or an open promise. Then `errors` can be empty, and `pending` shows the rest.

`errors` in the [receipt](receipt.md#web-addresses) names the kind of each problem as `category`:

- `script_execution_failed`: A script stopped with an error
- `javascript_callback_failed`: A timer or event function stopped with an error
- `unhandled_promise_rejection`: A promise failed, and the page did not handle it
- `promise_completion_unobservable`: A page with its own `Promise` still waits, or a request failed or added no text, and nothing else is known
- `script_resource_failed`: A script file did not load
- `ancillary_transport_failed`: A request failed or its answer was refused
- `cors_denied`: Another site does not allow the request
- `request_options_unsupported`: A request with a body, or a method other than GET and HEAD
- `request_headers_unsupported`: A request with a [refused header](#requests-of-scripts)
- `resource_encoding_unsupported`: A loaded file is binary, or not UTF-8 without a header that names its encoding
- `csp_policy_unsupported`: The page has a content security policy
- `ephemeral_storage_only`: A script used `localStorage` or `sessionStorage`
- `browser_function_unavailable`: A script waited for the answer of a `Worker` or `indexedDB`, or loaded a `FontFace`. These always fail here. `first_cause` names the function if nothing else went wrong
- `inline_style_only`: A script asked for computed styles. Only styles on the element itself are known
- `page_redirect_not_followed`: A script opened another address (`location.href = …`). The page before it was converted
- `scroll_loading_limited`: An endless list was stopped after five more parts
- `format_language_unsupported`, `format_time_zone_unsupported`, `format_option_unsupported`: BrewDoc lacks [a format](#other-languages) that a script used
- `content_not_confirmed`: Scripts of a short page failed or removed text: converted as loaded. Or an empty page ended without content: an earlier state was converted
- `capture_timeout`: The time for scripts was over
- `stylesheet_unavailable`: `--fetch-css` could not use the style sheets
- `javascript_unavailable`: The engine is missing
- `javascript_required`: Only the summary for search engines was found
- `initial_html_…_fallback`: The original page was converted. The [names](#what-happens-when-something-fails) say why

Any other `category` is the step that refused, such as `dns` or `resource`.

## The first cause

`acquisition.first_cause` in the receipt names what went wrong first. Later errors are often only its result.

```json
{"kind": "browser_function", "name": "WebSocket", "script_host": "www.example.com", "script_line": 1}
```

| `kind` | Meaning | `name` |
|---|---|---|
| `browser_function` | A script used a browser function that BrewDoc lacks or limits | The function |
| `script_error` | A script failed for another reason, or its file did not load | `other` |
| `request_header` | A request with a [refused header](#requests-of-scripts) | The header |
| `request_method` | A request with a method or an option that BrewDoc does not send | The method |
| `limit` | A [limit](limits.md#scripts) stopped the scripts | `cpu_step`, `time`, `heap`, `timers`, `jobs`, `storage`, `script_size`, `requests`, `bytes` or `dom` |
| `scripts_not_started` | The page has scripts, but looked complete without them. `null` if you switched scripts off | `other` |
| `loading_text` | The page still shows a loading text, and nothing else failed | `other` |

- Names come only from lists in BrewDoc, never from the page. Any other name is `other`.
- `script_line` counts from the start of the script. Host and line are `null` if unknown. An error thrown in another function counts from where it was made.
- When a limit brings back the original page, that limit is the cause.
- An error that the page catches and prints with `console.error` counts only if the capture is incomplete and nothing else is known.
- `null` means that nothing of this kind was seen. The page can still be `partial`, for example because of its security policy: see `errors` and `pending`.

## What scripts can use

| Area | Supported |
|---|---|
| Scripts | Classic scripts, modules, static and dynamic imports, import maps |
| Page | Reading and changing elements, events (at most 64 inside each other), custom elements, open shadow roots with slots, also those that the server sends (`shadowrootmode`), `MutationObserver`, `DOMContentLoaded`, `load`, handlers written as attributes, such as `onload`. Forms, tables, events of every kind. Form checks know `required` and messages of the page. `XPathEvaluator` knows only the question of htmx |
| Built-ins | Scripts may change built-in functions, as polyfills do. That changes only what they see themselves, not what BrewDoc reads, reports or requests. `window` is the global object |
| Visibility | `IntersectionObserver` reports every shown element as visible, and again when its list grew above it, at most five times on a page |
| Time | Promises, `setTimeout`, `setInterval`, `requestAnimationFrame`, `requestIdleCallback` |
| Network | `fetch` and `XMLHttpRequest` with GET and HEAD, answers as text, JSON, bytes, `Blob` or document. See [Requests of scripts](#requests-of-scripts) |
| Address | `location.hash`, `history` with steps back and forward inside the page, `URL` as in browsers, `<base>` |
| Data | `TextEncoder`, `TextDecoder` for UTF-8, `structuredClone`, `MessageChannel` and `postMessage` (messages arrive before promise callbacks that wait), `Blob`, `File`, `FileReader`, `FormData`, streams, also of an answer, SHA-256 in `crypto.subtle`. `Math.random`, `crypto.getRandomValues` and `randomUUID` with a fixed sequence |
| Language | `Intl` and `toLocaleString` for English and UTC, with short numbers such as `1.2K`, money, percent, units, ranges, plurals, lists, `2 days ago` and common names of countries and languages. [Other languages](#other-languages) get neutral forms. `Intl.Locale` splits valid names as browsers do, but `maximize` knows the region only for English. Without a time zone `toLocaleString` prints dates in that of your computer |
| Storage | `localStorage` and `sessionStorage`, empty at the start and gone at the end |
| Screen | A fixed size of 1,024 × 768 pixels, `matchMedia` for screen and width |
| Cookies | Reads as empty, writes are ignored |

**Without effect:** layout sizes are 0, scrolling does nothing, a canvas stays empty, `ResizeObserver` never reports. An added style sheet counts as loaded, but is not requested. An animation of an element only takes its time. `CSS.supports` always says yes. `navigator.sendBeacon` and `no-cors` requests to other sites send nothing. `document.referrer` and `navigator.platform` are empty.

**Always fails, as if switched off in a browser:** `indexedDB`, `Worker`, loading a `FontFace`, playing audio or video, notifications, windows and dialogs. `WebSocket` and `EventSource` too: `first_cause` names them, because their data is missing.

As in a browser, a page opened by `https` gets no scripts or data from `http`, and the capture is `partial`. A redirect from `https` to `http` refuses the page.

**Not supported:** clicks of a user, frames, closed shadow roots, logins, POST requests.

One exception: on `hn.algolia.com`, with `--render-js auto` or `always`, the page may send its own search by POST, without any user data.

### Other languages

BrewDoc has no formats for other languages and time zones, also not for British English. The page keeps its own text, and its formats show forms that nobody can misread:

| A script formats | You get |
|---|---|
| A date or time | `2026-12-27`, `14:05` |
| A number or money | `1234.5`, `1234.50 EUR` |
| A time in a zone other than UTC | The time in UTC with the label `UTC` |
| Words, such as a month alone or `3 days ago` | English words. Lists without `and` |

The capture is then `partial`, `errors` names the kind of format and `first_cause` the function. Whole numbers below 1,000 and the plurals of 23 other languages are correct and need no mark.

## Requests of scripts

Scripts may only read. Redirects and CORS questions count as requests.

| Request | Sent |
|---|---|
| GET or HEAD to the page's own scheme and host | With the headers of the script |
| GET or HEAD to another site | With `Accept`, `Accept-Language` and `Content-Language`. For others BrewDoc first asks by OPTIONS |
| A redirect to another site | Without the headers of the script |
| With a body or another method | No, except the search above |

A request that asks for cookies goes out without them. As in browsers, the page then reads the answer of another site only if that site names it and sends `Access-Control-Allow-Credentials: true`.

These headers stop a request:

- `Cookie`, `Authorization`, `Host`, `Origin`, `Referer`, `User-Agent`, `Forwarded`, `X-Forwarded-*`, `X-Real-IP`, `Proxy-*`, `Sec-*`, `Access-Control-*`
- Headers for the connection, length, encoding or date, or for another method, such as `X-HTTP-Method-Override`
- A name over 64 or a value over 1,024 characters, over 16 KiB together, or characters outside ASCII

## What happens when something fails

| Event | Result |
|---|---|
| One script has an error | The other scripts run on. `partial` |
| A script file or data request fails, or a data answer is above 8 MiB | The page continues without it. `partial` |
| A page limit is reached: script size, timers, promise jobs, storage, memory | Scripts stop and the original page is converted. `partial`, see the kinds below |
| The time is over | The page as it is, or the original page if the engine does not answer. `partial` |
| A script clears the content it should fill | The original page. `partial` |
| With `--render-js always`, scripts take text from a main section of 300 characters or more | The original page. `partial` |
| Scripts fill an empty page, but its last state is empty, a loading label or a notice, or they stop at a limit | The earlier state that showed the most text, if it is no notice. `partial` with `content_not_confirmed` |
| Scripts of an empty page show less than half of its summary for search engines and ask to sign in, fail without a new number or show [only an error](#which-page-wins) | The summary, or hidden text that React sent. `partial` |
| They show [only an error, a cookie notice, share links or navigation](#which-page-wins) | The summary, else refused by that name |
| The page needs more than 150 requests or 32 MiB in total | Refused. `--render-js never` reads the page without its scripts |
| A script asks for a private address, or breaks a safety rule | Refused |
| The page grows above 8 MiB | Refused. On a slow computer the original page as `partial` |
| The engine crashes or hangs | Refused |

A short page that was readable before its scripts ran is not refused for these reasons. It stays as loaded, as `partial`.

A limit, or an error that the page does not catch, gives `partial` or a refusal. An error that the page catches itself does not change the status.

`acquisition.snapshot.kind` in the [receipt](receipt.md#web-addresses) names what was converted:

- `static_html`: The page as loaded, no scripts
- `javascript_dom`: The page after its scripts
- `document`: A PDF, Office or other document
- `embedded_data`: The summary for search engines, at least 200 characters
- `initial_html_timeout_fallback`: The original page, because the engine did not answer in time
- `initial_html_heap_fallback`: The original page, because scripts used up their memory
- `initial_html_timer_fallback`: The original page, because of too many timers
- `initial_html_job_fallback`: The original page, because of too many promise jobs
- `initial_html_storage_fallback`: The original page, because scripts stored too much
- `initial_html_script_size_fallback`: The original page, because its scripts are too large
- `initial_html_dom_fallback`: The original page, because scripts changed the page in a way that cannot be read safely
- `initial_html_content_fallback`: The original page, because the scripted one lacks a part

### Which page wins

The scripted page wins if its main section keeps every text, link, table cell and number of the loaded one, at any place. No loss: new numbers, a new value for up to 8 words, a translation with the same numbers, or 8 words without number or cell if the page grew ten times as much. Otherwise the loaded page wins, also if a tab, filter or page number brought new text.

On an empty page this is no content:

- An error, menus, footers. Other text beside it is content, and wins over the summary with new words outside titles, code, lines about the problem or cookies and up to six short links.
- [Share links](web.md#when-a-page-is-refused), and up to six short names in a `<nav>` or an element named `breadcrumb` or `pagination`. In `pagination` three names without page numbers count.

## Hidden text and style sheets

- Text hidden by an element's own style, by `hidden` or by `aria-hidden` is left out.
- Rules for `display` in the page's own `<style>` blocks count at a width of 1,024 pixels.
- `--fetch-css` also loads up to four linked style sheets from the same site, 64 KiB together. If they cannot be used as a whole, the capture is `partial`.
- `<noscript>` is left out after scripts ran. Closed `<details>` are printed.

## Limits

See the [limits page](limits.md#scripts).

## Known problems

- A script that breaks a safety rule and then blocks the engine ends as `partial`, and the broken rule is not named.
- A short page that asks to enable cookies or loads a captcha service can be refused as a bot check. Open it in your browser.
- The order of `async` and `defer` scripts can differ from a browser's.
- A large page may hit the time limit on a slow computer.
- A script that waits in a loop is stopped after 2 seconds.

Up: [Websites](web.md) · Next: [Limits](limits.md) · [Receipt](receipt.md)
