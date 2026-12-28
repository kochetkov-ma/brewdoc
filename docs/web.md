# Websites

`brewdoc --url ADDRESS` loads one public web page or online document and converts it, without a browser.

```sh
brewdoc --url https://example.com/ --out page.md
brewdoc --url https://example.com/post --article --out post.md        # main article only
brewdoc --url https://arxiv.org/pdf/1706.03762 --out paper.md         # an online PDF
```

This is the only time BrewDoc uses the network. How the content prints is on the [HTML page](formats/html.md) or on the page of the document's [format](formats/README.md).

## Pages that need scripts

**Pages that build their content with scripts often fail.** In our [live test](benchmarks.md#which-tool-finds-the-facts-on-live-web-pages) BrewDoc found 67 of 112 facts on 20 such pages that we know, and nothing on 6 of them. [Lightpanda](https://github.com/lightpanda-io/browser) with `--wait-until networkidle` found all 112. You can also convert a page saved in your browser.

BrewDoc runs the scripts of a page only when content seems to be missing. Simple scripts can work.

| Option | What happens |
|---|---|
| none | Runs scripts when needed. They may [only read](web-script-reference.md#requests-of-scripts) |
| `--render-js auto` | The same, and also allows the search request of Hacker News Search |
| `--render-js always` | Runs the scripts of every page. A heavy page can hit a limit and give less than without scripts |
| `--no-render-js` | Never runs scripts |

`--render-js` without a word means `always`. Scripts run in a small built-in engine, not in a browser. [Scripts on web pages](web-javascript.md) explains the result, and the [reference](web-script-reference.md) lists what scripts can use.

`--timeout SECONDS` sets the longest total wait for the network and scripts, 30 by default. Scripts get at most 12 seconds of it. More time helps with a slow server, but not with a page that needs a real browser.

## Did I get everything?

Read the first line of the output, the [receipt](receipt.md#web-addresses).

| Receipt | Meaning |
|---|---|
| `"file_ok": true`, `capture_status` is `static` | Converted as loaded. No script ran, or they changed nothing. Text that the page loads later can be missing without a warning |
| `"file_ok": true`, `capture_status` is `settled` | Scripts ran and came to rest |
| `"file_ok": true`, `capture_status` is `partial` | Converted, but something may be missing. `reason` ends with `Partial page capture. Some content may be missing.` |
| `"file_ok": false` | Nothing was written. `reason` names the cause, `hint` the next step |

`partial` is a warning, not proof of a loss. Once scripts have run, a security policy sent by the page, a script that uses `localStorage`, a timer of 900 ms or a redirect by a script is enough, even when all text is there. [All causes](web-javascript.md#why-a-capture-is-partial)

When a page stays empty but holds a summary for search engines, BrewDoc converts that summary and marks the result as partial (`snapshot.kind` is `embedded_data`).

## Online documents

The address may point to any [supported format](formats/README.md). The type comes from the server's label and from the first bytes of the content. When a label is missing, old or general, the bytes decide. A PDF or Office file that a server labels as a web page or as text still converts as what it is. When the server names one document format and sends another, the address is refused.

## Redirects

BrewDoc follows up to 10 redirects, by the server or by a page that only forwards within 5 seconds. A repeated address and a step from `https` to `http` are refused. An address that a script opens counts as a redirect if it has the same scheme and host (`www.` is another host) and the page shows only a loading text, a note that it leads on or under ten words without a number. The server may then redirect to another public site. Setting `location.search` or `location.pathname` is not followed. Else the page itself is converted as `partial`, also if the new one fails or shows only a login, error or notice. If words give way, the result is `partial` too. If an empty page is not followed, it is refused, and `reason` names another site.

## When a page is refused

| `reason` starts with | Cause | What to do |
|---|---|---|
| `URL scheme refused` | `https://` is missing | Write the full address |
| `URL DNS resolution failed` | No such host | Check the spelling |
| `URL private or special-use destination refused` | An address inside your network | Save the page as `.html` and convert the file |
| `URL deadline exceeded` | Too slow | Raise `--timeout` |
| `URL TLS certificate refused` | Expired or unknown certificate | Check the address |
| `URL HTTP status refused: 404` | The server has no such page | Check the address |
| `URL login page refused` | A page titled only `Login`, `Log in` or `Sign in` with a password field | Save the page in your browser and convert the file |
| `URL captcha or bot challenge refused` | The site blocks programs, or a short page only looks like that | Same |
| `URL document does not match its media type` | The server names the wrong format | Download the file, give it the right ending and convert it |
| `URL page has no readable text without its scripts` | The scripts did not run | Try `--render-js always` |
| `URL page has no readable text`, nothing after it | Empty page, only menus, forms and pictures, or its scripts do not work here | Check the address in a browser |
| `URL page has no readable text and its script` | It opens another site | Convert that site if you trust it |
| `URL request count limit exceeded`, `URL aggregate byte limit exceeded` | The scripts load too much | Add `--render-js never` |
| `JavaScript limit or safety rule stopped the page` | The scripts break a limit or a safety rule | Add `--render-js never` |
| `URL page shows only`, `URL page content was not produced by the bounded JavaScript engine` | The page needs a real browser, or shows [no content](web-javascript.md#pages-that-start-empty) | Save the page in your browser and convert the file |

BrewDoc never solves a captcha and never logs in. It knows captcha pages only by fixed marks, so an unknown kind can come through as a page. So do login pages with another title.

## What it sends and to whom

- Only public addresses on the ports 80 and 443. Every name lookup, connection and redirect is checked.
- No cookies, no passwords, no proxy settings from your system.
- Certificates are checked with the trust store of your operating system. macOS and Windows may fetch a missing intermediate certificate themselves, outside BrewDoc's address checks.
- A failed request is not repeated.
- Pictures, fonts and videos are not loaded. Style sheets only with `--fetch-css`, and only from the same site.
- Scripts have no access to your files or programs. The engine runs in its own process with limits for time and memory. This is no full sandbox against a flaw in the engine itself.

## Limits

8 MiB per web page, 32 MiB per document, 150 requests and 32 MiB in total. All numbers: [Web limits](limits.md#web-addresses).

## Known problems

- Pages that need layout, a login or a video player stay incomplete or are refused.
- Text loaded only after a click is missing. An endless list loads at most five more parts.
- The same address can give another result later, because pages change. A saved page always gives the same result.
- A file with a wrong label can still print as unreadable text when nothing in its first bytes gives it away.
- `--sheet` and `--artifact` do not work with `--url`. Download the file first.

Up: [BrewDoc](../README.md) · Next: [Scripts on web pages](web-javascript.md) · [HTML](formats/html.md) · [Command line](cli.md)
