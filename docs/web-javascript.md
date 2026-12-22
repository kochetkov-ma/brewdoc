# Scripts on web pages

This page lists when BrewDoc runs the scripts of a web page, what its engine supports and what happens when a script fails.

It is for people who need to know why a page came out incomplete. The short guide is [Websites](web.md).

## The engine

BrewDoc runs scripts with QuickJS-NG and builds the page with LinkeDOM. Both are part of the installation, and nothing is downloaded at run time. There is no browser, no layout and no screen.

| Installation | Scripts |
|---|---|
| Python package on Windows x64, macOS with Apple Silicon, Linux x64 and ARM64 (glibc and Alpine) | Yes |
| Standalone, npm and Homebrew | Yes |
| Intel Mac, 32-bit Python, free-threaded Python | No. Pages convert without scripts |

If the engine is missing, the default mode converts what the page holds without scripts, marks it as partial and adds `javascript_unavailable` to the errors. `--render-js auto` and `--render-js always` check the engine before the first request and refuse without it.

## When scripts run

In the default mode and with `--render-js auto`, one of these signs is enough:

- The page has under 1,000 visible characters and asks to enable JavaScript.
- It has under 200 visible characters and an empty `#root`, `#app`, `#__next` or `#__nuxt`.
- The main section, or the page without one, has under 200 characters, and an inline script fills an empty or `Loading…` container.
- The main section holds only a loading message, and a script file is linked.
- The main section is empty, and a module or a deferred script is linked.
- A short page writes its content with `document.write`.

A login page or a captcha is refused before any script runs. An article that only explains how to enable JavaScript is not mistaken for an empty page.

BrewDoc can miss a page that looks complete but loads more later. Use `--render-js always` for such a page.

## When the capture ends

Scripts are done when no request is open, no script or promise is waiting and no timer is due within 500 ms. Then the capture is `settled`.

Repeating timers, animation frames and later timers do not hold the capture open. After 12 seconds, or half of a shorter `--timeout`, BrewDoc takes the page as it is and marks it `partial`.

## What scripts can use

| Area | Supported |
|---|---|
| Scripts | Classic scripts, modules, static and dynamic imports, inline modules |
| Page | Reading and changing elements, events, `MutationObserver`, `DOMContentLoaded`, `load` |
| Time | Promises, `setTimeout`, `setInterval`, `requestAnimationFrame`, `requestIdleCallback` |
| Network | `fetch` and `XMLHttpRequest` with GET. Other sites must allow it by CORS |
| Address | `location.hash`, `history.pushState`, `history.replaceState`, `<base>` |
| Storage | `localStorage` and `sessionStorage`, empty at the start and gone at the end |
| Screen | A fixed width of 1,024 pixels, `matchMedia` for screen and width |
| Cookies | Reads as empty, writes are ignored |

**Not supported:** layout and positions, scrolling, clicks, frames, workers, WebSockets, `crypto`, `IntersectionObserver`, canvas, audio and video, logins, POST requests.

There is one exception for POST. On `hn.algolia.com`, with `--render-js auto` or `always`, the page may send its own search request without any user data.

## What happens when something fails

| Event | Result |
|---|---|
| One script has an error | The other scripts run on. `partial` |
| A script file or data request fails | The page continues without it. `partial`, error `ancillary_transport_failed` |
| A page limit is reached: script size, timers, promise jobs, storage, memory | Scripts stop and the original page is converted. `partial`, see the kinds below |
| The time is over | The page as it is, or the original page if the engine does not answer. `partial` |
| A script clears the content it should fill | The original page. `partial` |
| A script asks for a private address, or breaks a safety rule | Refused |
| The engine crashes or cannot be stopped | Refused |

An error or a limit never gives a wrong success: the receipt says `partial`, or nothing is written.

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
- `initial_html_content_fallback`: The original page, because its scripts lost the content

## Hidden text and style sheets

- Text hidden by an element's own style, by `hidden` or by `aria-hidden` is left out.
- Rules for `display` in the page's own `<style>` blocks count at a width of 1,024 pixels.
- `--fetch-css` also loads up to four linked style sheets from the same site, 64 KiB together. If they cannot be used as a whole, the capture is `partial`.
- Closed `<details>` and `<noscript>` are left out after scripts ran, because a browser does not show them.

## Limits

The numbers for requests, sizes, timers, memory and time are on the [limits page](limits.md#scripts).

## Known problems

- A redirect made by a script (`location.href = …`) is not followed. The page before it is converted.
- Sites built with frameworks that need missing browser functions stay partial or are refused.
- The order of `async` and `defer` scripts is close to a browser's, not equal.
- On a very busy computer a page may hit the time limit and come out `partial`.

Up: [Websites](web.md) · Next: [Limits](limits.md) · [Receipt](receipt.md)
