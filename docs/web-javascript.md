# Scripts on web pages

When BrewDoc runs the scripts of a web page, which state of the page you get, and why it can be incomplete. The functions that scripts find are on a [page of their own](web-script-reference.md).

## The engine

BrewDoc runs scripts with QuickJS-NG and builds the page with LinkeDOM. Both come with it, and nothing is downloaded later. There is no browser, no layout and no screen.

**Many pages that build their content with scripts need more than this engine.** We recorded 60 live pages on 26 December 2026 and replayed them without a network, with more time for the scripts than a normal run has:

| 20 pages each | 0.12.1 | 0.13.0 |
|---|---:|---:|
| Pages that need scripts | 4 of 112 facts | 64 of 112 |
| Mixed pages | 102 of 112 | 102 of 112 |
| Static pages | 101 of 109 | 101 of 109 |

We developed with these pages, so expect less on others. The pages that need scripts [cost 4.6 times the processor work](speed.md#web-pages). Loaded live, the same 20 pages gave [67 of 112 facts](benchmarks.md#which-tool-finds-the-facts-on-live-web-pages).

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
- The main section has under 300 characters, an empty `div`, list, section or table with an `id` or `class`, and a script from a file that is no known tracker. Or it has under 1,000 characters and a loading text.

On the short pages of the last point scripts can only add text. If words, links, table cells or numbers of the main section disappear, the page as loaded is kept, unless it had fewer than ten of them and no number, and the scripts bring 20 times as many. If they change nothing, the result is `static`. Known trackers are not requested, except on their own site.

A captcha is refused before any script runs:

- The address of a captcha service counts only if a script or frame loads it, not in settings or links. Beside a box such as `.g-recaptcha`, any address of the service counts.
- A reCAPTCHA that only rates a visit (`render=<site key>`, no box) does not count if the page, before or after its scripts, shows at least 200 characters and does not ask whether you are a robot.

Also refused is a page titled only `Login`, `Log in` or `Sign in` with a password field. Other login pages convert as pages. An article that only explains how to enable JavaScript, or a page with such a notice in its footer, is not mistaken for an empty page.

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
- `request_headers_unsupported`: A request with a [refused header](web-script-reference.md#requests-of-scripts)
- `resource_encoding_unsupported`: A loaded file is binary, or not UTF-8 without a header that names its encoding
- `csp_policy_unsupported`: The page has a content security policy
- `ephemeral_storage_only`: A script used `localStorage` or `sessionStorage`
- `browser_function_unavailable`: A script waited for the answer of a `Worker` or `indexedDB`, or loaded a `FontFace`. These always fail here. `first_cause` names the function if nothing else went wrong
- `inline_style_only`: A script asked for computed styles. Only styles on the element itself are known
- `page_redirect_not_followed`: A script opened another address (`location.href = …`), and BrewDoc [did not go there](web.md#redirects). The page before it was converted
- `scroll_loading_limited`: An endless list was stopped after five more parts
- `format_language_unsupported`, `format_time_zone_unsupported`, `format_option_unsupported`: BrewDoc lacks [a format](web-script-reference.md#other-languages) that a script used
- `content_not_confirmed`: On a short page the scripts failed or removed text, so the page as loaded was converted. On an empty page the scripts removed their own text again, so an earlier state was converted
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
| `request_header` | A request with a [refused header](web-script-reference.md#requests-of-scripts) | The header |
| `request_method` | A request with a method or an option that BrewDoc does not send | The method |
| `limit` | A [limit](limits.md#scripts) stopped the scripts | `cpu_step`, `time`, `heap`, `timers`, `jobs`, `storage`, `script_size`, `requests`, `bytes` or `dom` |
| `scripts_not_started` | The page has scripts, but looked complete without them. `null` if you switched scripts off | `other` |
| `loading_text` | The page still shows a loading text, and nothing else failed | `other` |

- Names come only from lists in BrewDoc, never from the page. Any other name is `other`.
- `script_line` counts from the start of the script. Host and line are `null` if unknown. An error thrown in another function counts from where it was made.
- When a limit brings back the original page, that limit is the cause.
- An error that the page catches and prints with `console.error` counts only if the capture is incomplete and nothing else is known.
- `null` means that nothing of this kind was seen. The page can still be `partial`, for example because of its security policy: see `errors` and `pending`.

## What happens when something fails

| Event | Result |
|---|---|
| One script has an error | The other scripts run on. `partial` |
| A script file or data request fails, or a data answer is above 8 MiB | The page continues without it. `partial` |
| A page limit is reached: script size, timers, promise jobs, storage, memory | Scripts stop and the original page is converted. `partial`, see the kinds below |
| The time is over | The page as it is, or the original page if the engine does not answer. `partial` |
| A script clears the content it should fill | The original page. `partial` |
| With `--render-js always`, scripts take text from a main section of 300 characters or more | [The original page](#which-page-wins). `partial` |
| Scripts fill an empty page, but at the end it shows less than a third of that text and only `Loading…`, a [notice](#pages-that-start-empty) or nothing. Or they stop at a limit | The earlier state with the most text. `partial` with `content_not_confirmed` |
| Scripts show less on an empty page than its summary for search engines | [One of the two](#pages-that-start-empty). The summary is `partial` |
| Scripts of an empty page show only an error message, a cookie notice, share links or navigation | The summary, else refused |
| The page needs more than 150 requests or 32 MiB in total | Refused. `--render-js never` reads the page without its scripts |
| A script asks for a private address, or breaks a safety rule | Refused |
| The page grows above 8 MiB | Refused. On a very slow computer the original page as `partial` |
| The engine crashes or cannot be stopped | Refused |

A short page that was readable before its scripts ran is not refused for these reasons. It stays as loaded, as `partial`.

A limit, or an error that the page does not catch, gives `partial` or a refusal. An error that the page catches itself does not change the status.

`acquisition.snapshot.kind` in the [receipt](receipt.md#web-addresses) names what was converted:

- `static_html`: The page as loaded, no scripts
- `javascript_dom`: The page after its scripts
- `document`: A PDF, Office or other document
- `embedded_data`: The [summary for search engines](#pages-that-start-empty)
- `initial_html_timeout_fallback`: The original page, because the engine did not answer in time
- `initial_html_heap_fallback`: The original page, because scripts used up their memory
- `initial_html_timer_fallback`: The original page, because of too many timers
- `initial_html_job_fallback`: The original page, because of too many promise jobs
- `initial_html_storage_fallback`: The original page, because scripts stored too much
- `initial_html_script_size_fallback`: The original page, because its scripts are too large
- `initial_html_dom_fallback`: The original page, because scripts changed the page in a way that cannot be read safely
- `initial_html_content_fallback`: The original page, because the scripted one lacks a part

### Which page wins

This rule holds for a main section of 300 characters or more. BrewDoc compares it with the same section after the scripts. The scripted page wins if every text, link, table cell and number is still there, at any place. These changes are no loss:

- new numbers, such as prices
- a new value in place of up to 8 words
- a translation with the same numbers
- up to 8 words without a number or table cell, if the page grew by at least ten times as much

Otherwise the page as loaded wins, also if a tab, filter or page number brought new text. For shorter sections see [when scripts run](#when-scripts-run).

### Pages that start empty

Such a page has no content of its own that scripts could remove. It may hold a **summary for search engines**: title, description, JSON-LD and `<noscript>` text, if the last two have at least 200 characters. If React sent the text of the page hidden, that text takes the place of the summary.

If there is neither, you get what the scripts show. Otherwise it depends on how much they show:

- Half of the words of the summary, or twice as many words: the scripted page wins.
- Less than a tenth of a summary with more than 100 words: the summary wins. It can be the whole article.
- Less, and a text starts with a request to sign in: the summary wins.
- Less, but new text beside an error message: the scripted page wins. Titles, code and lines about the problem or cookies are no new text.
- Less, and no error message: the scripted page wins if it is `settled` or shows a new number. A mere `Loading…` or up to three buttons never win.

If the scripts show nothing but the following, you get the summary. Without one the page is refused:

- an error message, also with a menu or footer beside it
- a cookie notice of up to 200 words. It is a dialog, or its `class` or `id` has a word that starts with `cookie`, `consent`, `gdpr` or `onetrust`. It says that the site uses cookies, asks to accept or reject them, and has a button or field for each of its titles. Without any button or field it has no title and no other text. A longer one is a policy, which is content
- share links: one or two words each that lead to other sites, in an element named `share` or `social`
- navigation: up to six short names in a `<nav>` or an element named `breadcrumb` or `pagination`. More than two names without page numbers in `pagination` are content

## Hidden text and style sheets

- Text hidden by an element's own style, by `hidden` or by `aria-hidden` is left out.
- Rules for `display` in the page's own `<style>` blocks count at a width of 1,024 pixels.
- `--fetch-css` also loads up to four linked style sheets from the same site, 64 KiB together. If they cannot be used as a whole, the capture is `partial`.
- `<noscript>` is left out after scripts ran. Closed `<details>` are printed.

## Limits

See the [limits page](limits.md#scripts).

## Known problems

- A script that breaks a safety rule and then blocks the engine ends as `partial`, and the broken rule is not named.
- A page can be refused as a bot check although it only needs its scripts. This happens to short pages that ask to enable cookies or that load a captcha service. Open such a page in your browser.
- The order of `async` and `defer` scripts is close to a browser's, not equal.
- On a very busy or slow computer a large page may hit the time limit and come out `partial`.
- A script that waits in a loop instead of using a timer is stopped after 2 seconds of work. The result is `partial`.

Up: [Websites](web.md) · Next: [What page scripts can use](web-script-reference.md) · [Limits](limits.md) · [Receipt](receipt.md)
