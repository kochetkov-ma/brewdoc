# Websites

`brewdoc --url ADDRESS` loads one public web page or online document and converts it, without a browser.

```sh
brewdoc --url https://example.com/ --out page.md
brewdoc --url https://example.com/post --article --out post.md        # main article only
brewdoc --url https://arxiv.org/pdf/1706.03762 --out paper.md         # an online PDF
```

This is the only time BrewDoc uses the network. How the content prints is on the [HTML page](formats/html.md) or the page of its [format](formats/README.md).

## Pages that need scripts

**Pages that build their content with scripts often fail.** In our [live test](benchmarks.md#which-tool-finds-the-facts-on-live-web-pages) BrewDoc 0.14.0 found 67 of 112 facts on 20 such pages that we know, nothing on 6. [Lightpanda](https://github.com/lightpanda-io/browser) with `--wait-until networkidle` found all 112.

BrewDoc runs the scripts of a page only when content seems to be missing. An empty page whose only script is inline is refused by default, unless [a sign](web-javascript.md#when-scripts-run) starts it; `--render-js always` runs it.

| Option | What happens |
|---|---|
| none | Runs scripts when needed. They may [only read](web-script-reference.md#requests-of-scripts) |
| `--render-js auto` | The same, and also allows the search request of Hacker News Search |
| `--render-js always` | Runs the scripts of every page. A heavy page can hit a limit and give less than without scripts |
| `--no-render-js` | Never runs scripts |

`--render-js` alone means `always`. Scripts run in a small built-in engine, no browser: [how it works](web-javascript.md), [what scripts can use](web-script-reference.md).

`--timeout SECONDS` limits the total wait for the network and scripts, 30 by default. Scripts get at most 12 seconds of it. More time helps with a slow server, not with a page that needs a browser.

## Did I get everything?

Read the first line of the output, the [receipt](receipt.md#web-addresses).

| Receipt | Meaning |
|---|---|
| `"file_ok": true`, `capture_status` is `static` | Converted as loaded. No script ran, or they changed nothing. Text that the page loads later can be missing without a warning |
| `"file_ok": true`, `capture_status` is `settled` | Scripts ran and came to rest |
| `"file_ok": true`, `capture_status` is `partial` | Converted, but something may be missing. `reason` ends with `Partial page capture. Some content may be missing.` |
| `"file_ok": false` | Nothing was written. `reason` names the cause, `hint` the next step |

`partial` is a warning, not proof of a loss. Once scripts have run, a security policy sent by the page, a script that uses `localStorage`, a timer of 900 ms or a redirect by a script is enough, even when all text is there. [All causes](web-javascript.md#why-a-capture-is-partial)

If a page stays empty but holds a summary for search engines, BrewDoc converts that: `partial`, `snapshot.kind` is `embedded_data`.

## Online documents

The address may point to any [supported format](formats/README.md). The type comes from the server's label and the first bytes. When a label is missing, old or general, the bytes decide. `/../` in an address is resolved. An unknown charset is refused, unless the page has no NUL bytes and names a known one or is valid UTF-8. A PDF or Office file labeled as a web page or text converts. A PDF or Office label on another format is refused.

## Redirects

BrewDoc follows up to 10 redirects by the server or a page that only forwards within 5 seconds. A repeated address and a step from `https` to `http` are refused. An address that a script opens counts as a redirect if it has the same scheme and host (`www.` aside) and the page shows only a loading text, a note that it leads on or under ten words without a number. The server may then redirect to another public site. Setting `location.search` or `location.pathname` is not followed. Else the page itself is converted as `partial`, also if the new one fails, shows only a login, error or notice, or has under 300 characters without the words of the first. If words give way, the result is `partial` too. An empty page that is not followed is refused, and `reason` names another site.

## When a page is refused

| `reason` starts with | Cause | What to do |
|---|---|---|
| `URL scheme refused` | `https://` is missing | Write the full address |
| `URL DNS resolution failed` | No such host | Check the spelling |
| `URL private or special-use destination refused` | An address inside your network | Save the page as `.html` and convert the file |
| `URL deadline exceeded` | Too slow | Raise `--timeout` |
| `URL TLS certificate refused` | Expired or unknown | Check the address |
| `URL HTTP status refused: 404` | The server has no such page | Check the address |
| `URL login page refused` | A page titled only `Login`, `Log in` or `Sign in` with a password field | Save the page in your browser and convert the file |
| `URL captcha or bot challenge refused` | The site blocks programs, or a short page looks like it | Same |
| `URL document does not match its media type` | The server names the wrong format | Download the file, give it the right ending and convert it |
| `URL page has no readable text without its scripts` | The scripts did not run | Try `--render-js always` |
| `URL page has no readable text`, nothing after it | Only menus, forms and pictures, or its scripts do not work here | Check the address in a browser |
| `URL page has no readable text and its script` | It opens another site | Convert that site if you trust it |
| `URL request count limit exceeded`, `URL aggregate byte limit exceeded` | The scripts load too much | Add `--render-js never` |
| `JavaScript limit or safety rule stopped the page` | The scripts break a limit or a safety rule | Add `--render-js never` |
| `URL page shows only`, `URL page content was not produced by the bounded JavaScript engine` | The page needs a real browser, or shows [no content](web-javascript.md#pages-that-start-empty) | Save the page in your browser and convert the file |

BrewDoc never solves a captcha and never logs in. It knows captcha pages only by fixed marks, so an unknown kind can come through as a page, like login pages with another title.

## What it sends and to whom

- Only public addresses on the ports 80 and 443. Every name lookup, connection and redirect is checked.
- No cookies, no passwords, no proxy settings of your system.
- Certificates are checked with the trust store of your operating system. macOS and Windows may fetch a missing intermediate certificate outside BrewDoc's address checks.
- A failed request is not repeated.
- Pictures, fonts and videos are not loaded. Style sheets only with `--fetch-css`, and only from the same site.
- Scripts have no access to your files or programs. The engine runs in its own process with limits for time and memory. This is no full sandbox against a flaw in the engine itself.

## Limits

8 MiB per web page, 32 MiB per document, 150 requests and 32 MiB in total. All numbers: [Web limits](limits.md#web-addresses).

## Known problems

- Pages that need layout, a login or a video player stay incomplete or are refused.
- Text loaded only after a click is missing. An endless list loads at most five more parts.
- The same address can give another result later, as pages change. A saved page always gives the same result.
- A file with a wrong label can print as unreadable text if its first bytes do not give it away.
- `--sheet` and `--artifact` do not work with `--url`. Download the file first.

Up: [BrewDoc](../README.md) · Next: [Scripts on web pages](web-javascript.md) · [HTML](formats/html.md) · [Command line](cli.md)
