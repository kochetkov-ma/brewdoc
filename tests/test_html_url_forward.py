"""Pages that only forward are followed like HTTP redirects, and a page without text is no result."""

import pytest

from brewdoc import htmljs, htmlurl
from inspection_contract import readable_markdown
from test_html_js import AVAILABLE
from test_html_url import HTML_TYPE, moved, ok, page_hop, pdf_bytes

SITE = "https://site.test"
START, NEXT = SITE + "/docs/", SITE + "/docs/next"
STORY = "<main><p>The ferry leaves at 9.</p></main>"
TEXT = "The ferry leaves at 9.\n"
FOLLOW = '<a href="next">If you are not redirected automatically, follow this link</a>'


def stub(content, body=FOLLOW, head=""):
    """Return a page whose head asks the browser to go elsewhere."""
    return page_hop('<html><head>%s<meta http-equiv="Refresh" content="%s"></head><body>%s</body></html>'
                    % (head, content, body))


def wire(monkeypatch, pages):
    """Serve known pages and pass every other request to the real destination checks, without a network."""
    calls, real = [], htmlurl._request

    def request(url, *args, **options):
        """Record one attempted GET."""
        calls.append(url)
        return dict(pages[url]) if url in pages else real(url, *args, **options)

    monkeypatch.setattr(htmlurl, "_request", request)
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda host, *args: {"intranet.test": ("10.0.0.5",)}[host])
    monkeypatch.setattr(htmlurl, "_connect", lambda *args: calls.append("connect"))
    return calls


@pytest.mark.parametrize("content,head", [
    ("0; url=next", ""), ("5;URL='/docs/next'", ""), ("0 , next", ""), ("0.5; url = %s" % NEXT, ""),
    ("0; url= ne\nxt ", ""), ("0; url=../next", '<base href="/docs/deep/">'), ("00;next", ""),
], ids=["relative", "quoted-five-seconds", "comma-without-name", "absolute-spaced", "line-break", "base", "bare"])
@pytest.mark.parametrize("mode", ["implicit", None])
def test_page_that_only_forwards_is_followed_as_one_more_redirect(monkeypatch, content, head, mode):
    # GIVEN a documentation root that sends its reader on through its own markup
    calls = wire(monkeypatch, {START: stub(content, head=head), NEXT: page_hop(STORY)})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition reads the root
    code, receipt, markdown = htmlurl._run_url(START, render_js=mode, body_only=True)
    acquisition = receipt["acquisition"]
    # THEN the target is the document and counts as one hop
    assert (code, readable_markdown(markdown), acquisition["capture_status"], acquisition["final_url"],
            acquisition["redirect_count"], acquisition["http_status"], calls) == (
        0, TEXT, "static", NEXT, 1, 200, [START, NEXT],
    ), "a forwarding stub must not pass for the document"


@pytest.mark.parametrize("body", [
    "x" * 299, FOLLOW + "<p hidden>%s</p>" % ("later " * 99), "<style>%s</style>" % ("p{} " * 99),
    "<noscript>%s</noscript>" % ("Turn it on. " * 40),
], ids=["one-under", "hidden-text", "styles", "noscript-text"])
def test_only_visible_text_below_the_limit_marks_a_forwarding_page(monkeypatch, body):
    # GIVEN a forwarding page whose visible text stays under 300 characters
    calls = wire(monkeypatch, {START: stub("0; url=next", body), NEXT: page_hop(STORY)})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition reads it
    code, _receipt, markdown = htmlurl._run_url(START, render_js="implicit", body_only=True)
    # THEN the target is the document
    assert (code, readable_markdown(markdown), calls) == (0, TEXT, [START, NEXT]), \
        "text that a reader cannot see must not keep a stub"


def test_forwarding_page_may_lead_to_a_document(monkeypatch, tmp_path):
    # GIVEN a download page that forwards to a PDF
    pages = {START: stub("3; url=next"), NEXT: ok((("Content-Type", "application/pdf"),), pdf_bytes(tmp_path))}
    calls = wire(monkeypatch, pages)
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition reads the download page
    code, receipt, _markdown = htmlurl._run_url(START)
    # THEN the PDF route converts the target
    assert (code, receipt["route"], calls) == (0, "pdf", [START, NEXT]), "a client redirect may end at a document"


@pytest.mark.parametrize("page", [
    stub("5", STORY), stub("0; url=/docs/", STORY), stub("0; url=%s#top" % START, STORY), stub("0; url=''", STORY),
    stub("6; url=next", STORY), stub("50; url=next", STORY), stub("soon; url=next", STORY),
    stub("0; url=next", "<p>%s</p><p>%s</p>" % (TEXT.strip(), "x" * (300 - len(TEXT)))),
    page_hop('<html><head><noscript><meta http-equiv="refresh" content="0; url=next"></noscript></head><body>%s'
             % STORY),
    page_hop('<html><head><!--[if IE]><meta http-equiv="refresh" content="0; url=next"><![endif]--></head><body>%s'
             % STORY),
], ids=["reload", "same-url", "same-url-fragment", "empty-target", "six-seconds", "fifty-seconds", "no-delay",
        "three-hundred-characters", "noscript", "comment"])
def test_page_that_reloads_or_holds_content_is_read_where_it_is(monkeypatch, page):
    # GIVEN a readable page whose refresh is a reload, late, inactive or beside real content
    calls = wire(monkeypatch, {START: page, NEXT: page_hop("<p>Elsewhere</p>")})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition reads the page
    code, receipt, markdown = htmlurl._run_url(START, render_js="implicit", body_only=True)
    # THEN the page itself converts after one request
    assert (code, readable_markdown(markdown).startswith(TEXT), receipt["acquisition"]["redirect_count"], calls) == (
        0, True, 0, [START]), "only a page that merely forwards may be left"


@pytest.mark.parametrize("pages,stage,reason,calls,hops", [
    ({START: stub("0; url=http://site.test/plain")}, "redirect", "URL HTTPS downgrade refused", [START], 0),
    ({START: stub("0; url=https://127.0.0.1/admin")}, "dns", "URL private or special-use destination refused",
     [START, "https://127.0.0.1/admin"], 1),
    ({START: stub("0; url=https://intranet.test/")}, "dns", "URL private or special-use destination refused",
     [START, "https://intranet.test/"], 1),
    ({START: stub("0; url=next"), NEXT: moved("https://169.254.169.254/latest")}, "dns",
     "URL private or special-use destination refused", [START, NEXT, "https://169.254.169.254/latest"], 2),
    ({START: stub("0; url=javascript:alert(1)")}, "redirect", "URL redirect target refused", [START], 0),
    ({START: stub("0; url=http://[")}, "redirect", "URL redirect target refused", [START], 0),
    ({START: stub("0; url=next", head='<base href="https://site.test:8080/">')}, "snapshot", "URL page base refused",
     [START], 0),
    ({START: moved("next"), NEXT: stub("0; url=/docs/")}, "redirect", "URL redirect repeated",
     [START, NEXT], 1),
    ({START: stub("0; url=next"), NEXT: dict(page_hop("<p>Gone</p>"), status=404)}, "status",
     "URL HTTP status refused: 404", [START, NEXT], 1),
    ({START: stub("0; url=next"), NEXT: page_hop("<p>Please enable cookies</p>")}, "challenge",
     "URL captcha or bot challenge refused: generic (HTTP 200)", [START, NEXT], 1),
    ({START: stub("0; url=next", "<p>Checking your browser</p>"), NEXT: page_hop(STORY)}, "challenge",
     "URL captcha or bot challenge refused: generic (HTTP 200)", [START], 0),
    ({START: stub("0; url=next"), NEXT: ok((("Content-Type", "image/png"),), b"\x89PNG")}, "media",
     "URL content type refused: image/png", [START, NEXT], 1),
], ids=["downgrade", "loopback", "private-dns", "redirect-after-forward", "script-target", "unparseable",
        "base-with-port", "back-to-start", "missing-target", "challenge-behind", "challenge-first", "image-behind"])
def test_client_redirect_passes_every_check_of_an_http_redirect(monkeypatch, tmp_path, pages, stage, reason, calls, hops):
    # GIVEN a forwarding page whose target or chain breaks one acquisition rule
    seen = wire(monkeypatch, pages)
    output = tmp_path / "page.md"
    output.write_bytes(b"previous")
    assert seen == [], "acquisition starts without a request"
    # WHEN URL acquisition follows it
    code, receipt, markdown = htmlurl._run_url(START, output, render_js="implicit")
    acquisition = receipt["acquisition"]
    # THEN it refuses at the rule, opens no connection and keeps the old output
    assert (code, markdown, acquisition["refusal_stage"], receipt["reason"], acquisition["redirect_count"], seen,
            output.read_bytes()) == (1, "", stage, reason, hops, calls, b"previous"), \
        "markup must not reach a destination that a Location header could not"


@pytest.mark.parametrize("before,code,reason,hops", [
    (9, 0, "html rendered: 1 chapters, 0 tables, 1 text regions, 0 column splits", 10),
    (10, 1, "URL redirect limit exceeded after 10 hops (last status 200)", 10),
], ids=["last-hop", "one-over"])
def test_client_redirect_spends_the_hop_limit_of_the_whole_chain(monkeypatch, before, code, reason, hops):
    # GIVEN HTTP redirects that lead to a forwarding page
    chain = {"%s/%d" % (SITE, index): moved("/%d" % (index + 1)) for index in range(before)}
    calls = wire(monkeypatch, chain | {"%s/%d" % (SITE, before): stub("0; url=/end"), SITE + "/end": page_hop(STORY)})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition follows the chain
    result, receipt, _markdown = htmlurl._run_url(SITE + "/0")
    # THEN client and HTTP redirects share ten hops
    assert (result, receipt["reason"], receipt["acquisition"]["redirect_count"], len(calls)) == (
        code, reason, hops, 11), "a client redirect must not reset the hop count"


def mixed(hops):
    """Return a chain that forwards by markup and by HTTP in turn and ends at the story."""
    chain = {"%s/%d" % (SITE, index): (moved if index % 2 else lambda path: stub("0; url=" + path))("/%d" % (index + 1))
             for index in range(hops)}
    return {START: stub("0; url=/0")} | chain | {"%s/%d" % (SITE, hops): page_hop(STORY)}


THIRD = SITE + "/docs/third"
CONVERTED = "html rendered: 1 chapters, 0 tables, 1 text regions, 0 column splits"
REPEATED = "URL redirect repeated"
PRIVATE = "URL private or special-use destination refused"


@pytest.mark.parametrize("pages,code,stage,reason,hops,calls", [
    ({START: stub("1; url=next"), NEXT: stub("0; url=third"), THIRD: page_hop(STORY)}, 0, None, CONVERTED, 2,
     [START, NEXT, THIRD]),
    (mixed(9), 0, None, CONVERTED, 10, [START, *("%s/%d" % (SITE, index) for index in range(10))]),
    (mixed(10), 1, "redirect", "URL redirect limit exceeded after 10 hops (last status 302)", 10,
     [START, *("%s/%d" % (SITE, index) for index in range(10))]),
    ({START: stub("0; url=next"), NEXT: stub("0; url=/docs/")}, 1, "redirect", REPEATED, 1, [START, NEXT]),
    ({START: stub("0; url=next"), NEXT: stub("0; url=third"), THIRD: stub("0; url=next#top")}, 1, "redirect", REPEATED,
     2, [START, NEXT, THIRD]),
    ({START: stub("0; url=next"), NEXT: moved("/docs/")}, 1, "redirect", REPEATED, 1, [START, NEXT]),
    ({START: stub("0; url=next"), NEXT: moved("/docs/next")}, 1, "redirect", REPEATED, 1, [START, NEXT]),
    ({START: stub("0; url=next"), NEXT: stub("0; url=https://10.0.0.1/")}, 1, "dns", PRIVATE, 2,
     [START, NEXT, "https://10.0.0.1/"]),
    ({START: stub("0; url=next"), NEXT: stub("0; url=https://intranet.test/")}, 1, "dns", PRIVATE, 2,
     [START, NEXT, "https://intranet.test/"]),
    ({START: stub("0; url=next"), NEXT: stub("0; url=http://site.test/docs/third")}, 1, "redirect",
     "URL HTTPS downgrade refused", 1, [START, NEXT]),
    ({START: stub("0; url=next"), NEXT: stub("0; url=third", STORY + "<p>%s</p>" % ("x" * 300))}, 0, None,
     "html rendered: 1 chapters, 0 tables, 2 text regions, 0 column splits", 1, [START, NEXT]),
], ids=["two-convert", "ten-mixed-hops", "eleven-mixed-hops", "loop", "loop-off-start", "http-back-to-stub",
        "http-to-itself", "second-hop-private", "second-hop-private-dns", "second-hop-downgrade", "second-page-has-text"])
def test_client_redirects_chain_inside_the_shared_limit_with_every_check(
        monkeypatch, pages, code, stage, reason, hops, calls):
    # GIVEN a page that forwards by its markup to another page that forwards again
    seen = wire(monkeypatch, pages)
    assert seen == [], "acquisition starts without a request"
    # WHEN URL acquisition follows the chain
    result, receipt, _markdown = htmlurl._run_url(START, render_js="implicit")
    acquisition = receipt["acquisition"]
    # THEN only a public chain of at most ten different addresses converts, each requested once
    assert (result, acquisition.get("refusal_stage"), receipt["reason"], acquisition["redirect_count"], seen) == (
        code, stage, reason, hops, calls), "a later hop must pass the same checks as the first"


PLAIN = "http://site.test/docs/"


@pytest.mark.parametrize("start,pages,code,reason,hops,calls", [
    (START, {START: moved("/docs/")}, 1, REPEATED, 0, [START]),
    (START, {START: moved("next"), NEXT: moved("/docs/")}, 1, REPEATED, 1, [START, NEXT]),
    (START, {START: moved("#top")}, 1, REPEATED, 0, [START]),
    (START, {START: moved("?page=2"), START + "?page=2": page_hop(STORY)}, 0, CONVERTED, 1, [START, START + "?page=2"]),
    (PLAIN, {PLAIN: moved(START), START: page_hop(STORY)}, 0, CONVERTED, 1, [PLAIN, START]),
], ids=["to-itself", "back-to-start", "fragment-is-the-same", "query-is-another", "https-is-another"])
def test_http_redirects_never_ask_for_an_address_again(monkeypatch, start, pages, code, reason, hops, calls):
    # GIVEN HTTP redirects whose targets differ from an earlier address in one part or in none
    seen = wire(monkeypatch, pages)
    assert seen == [], "acquisition starts without a request"
    # WHEN URL acquisition follows them
    result, receipt, _markdown = htmlurl._run_url(start, render_js="implicit")
    # THEN a repeated address refuses before its second request and a different one converts
    assert (result, receipt["reason"], receipt["acquisition"]["redirect_count"], seen) == (code, reason, hops, calls), \
        "an HTTP loop must stop at the first repeated address"


@pytest.mark.skipif(not AVAILABLE, reason="Optional public native API is unavailable.")
@pytest.mark.parametrize("first,second,categories", [
    ((), ("Content-Security-Policy", "default-src 'self'"), ["csp_policy_unsupported"]),
    (("Content-Security-Policy", "default-src 'self'"), (), []),
], ids=["on-target", "on-stub"])
def test_script_run_after_a_client_redirect_uses_only_the_new_pages_policy(monkeypatch, first, second, categories):
    # GIVEN a content policy on one of the two responses
    pages = {START: stub("0; url=next"), NEXT: page_hop(STORY)}
    pages[START]["headers"] = (HTML_TYPE, *(first and [first]))
    pages[NEXT]["headers"] = (HTML_TYPE, *(second and [second]))
    calls = wire(monkeypatch, pages)
    assert calls == [], "acquisition starts without a request"
    # WHEN scripts are forced
    code, receipt, _markdown = htmlurl._run_url(START, render_js="always")
    # THEN only the policy of the converted page marks the capture
    assert (code, [error["category"] for error in receipt["acquisition"]["errors"]], calls) == (
        0, categories, [START, NEXT]), "page checks must run again on the page behind a client redirect"


EMPTY, WAITING = "URL page has no readable text", "URL page has no readable text without its scripts"
BOOT = '<script src="/app.js" async></script>'


@pytest.mark.parametrize("hop,mode,reason", [
    (page_hop("<html><head><title>Fares</title></head><body></body></html>"), "implicit", EMPTY),
    (page_hop(""), "implicit", EMPTY),
    (page_hop("<div><p>&nbsp;</p><pre> \n </pre><ul><li></li></ul><table><tr><td></td></tr></table></div>"), None, EMPTY),
    (page_hop("<nav><a href='/a'>Home</a></nav><form><input value='x'><button>Go</button></form>"), "implicit", EMPTY),
    (page_hop("<p hidden>Later</p><img src='/a.png'><iframe src='/b'></iframe>"), "implicit", EMPTY),
    (page_hop("<frameset cols='50%,50%'><frame src='/a'><frame src='/b'></frameset>"), "implicit", EMPTY),
    (page_hop("<div></div>" + BOOT), "implicit", WAITING),
    (page_hop("<div></div>" + BOOT), None, WAITING),
    (page_hop("<div></div><script type='application/json'>{}</script>"), "implicit", EMPTY),
    (stub("5", ""), "implicit", EMPTY),
    (ok((("Content-Type", "text/plain"),), b"\n \n"), "implicit", EMPTY),
    (ok((("Content-Type", "text/plain"),), b"\xef\xbb\xbf"), "implicit", EMPTY),
    (ok((("Content-Type", "text/markdown"),), b"\xef\xbb\xbf\r\n"), "implicit", EMPTY),
], ids=["empty-body", "zero-bytes", "blank-markup", "menu-and-form", "hidden-and-media", "frames", "scripts-in-auto",
        "scripts-off", "data-script", "reloading", "blank-text-file", "byte-order-mark", "byte-order-mark-and-blanks"])
def test_page_without_text_refuses_and_keeps_the_output(monkeypatch, tmp_path, hop, mode, reason):
    # GIVEN a successful response with nothing to read
    calls = wire(monkeypatch, {START: hop})
    output = tmp_path / "page.md"
    output.write_bytes(b"previous")
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition converts it
    code, receipt, markdown = htmlurl._run_url(START, output, render_js=mode)
    acquisition = receipt["acquisition"]
    # THEN it exits 1 with its own stage instead of reporting an empty document
    assert (code, receipt["reason"], acquisition["refusal_stage"], acquisition["capture_status"],
            acquisition["errors"], markdown, output.read_bytes(), calls) == (
        1, reason, "no_readable_text", "refused", [{"category": "no_readable_text", "resource_url": START}], "",
        b"previous", [START]), "an empty page must not look like a converted one"


@pytest.mark.parametrize("text", ["", "<p>Fares</p>"], ids=["without-text", "with-text"])
def test_page_nested_too_deeply_refuses_with_the_reason_of_the_converter(monkeypatch, text):
    # GIVEN a page with more nested elements than conversion allows
    calls = wire(monkeypatch, {START: page_hop("<div>" * 300 + text)})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition converts it
    code, receipt, _markdown = htmlurl._run_url(START, render_js=None)
    # THEN the limit is named, whether or not there is text
    assert (code, receipt["reason"], receipt["hint"], receipt["acquisition"]["refusal_stage"]) == (
        1, "HTML depth limit exceeded: 256", "The page or document is too large to convert completely.", "conversion"), \
        "trying again later cannot help"


@pytest.mark.skipif(not AVAILABLE, reason="Optional public native API is unavailable.")
def test_page_that_stays_empty_after_its_scripts_refuses(monkeypatch):
    # GIVEN an empty page whose script adds nothing
    calls = wire(monkeypatch, {START: page_hop("<div></div><script>window.ready=1</script>")})
    assert htmljs.QUICKJS_ENGINE == "0.18.0", "the pinned engine must run this page"
    # WHEN scripts are forced
    code, receipt, markdown = htmlurl._run_url(START, render_js="always")
    # THEN the settled empty page still refuses
    assert (code, receipt["reason"], markdown, calls) == (1, EMPTY, "", [START]), "a script run must not hide emptiness"


@pytest.mark.parametrize("body,expected", [
    ("<h1>Fares</h1>", "# Fares\n"), ("<img src='/a.png' alt='Sold out'>", "![Sold out](%s/a.png)\n" % SITE),
    ("<table><tr><td>25</td></tr></table>", "| 25 |\n| --- |\n"), ("<pre>9</pre>", "```\n9\n```\n"),
    ("<p>你好</p>", "你好\n"),
], ids=["heading", "image-description", "table", "code", "chinese"])
def test_short_page_with_any_content_still_converts(monkeypatch, body, expected):
    # GIVEN the smallest pages that hold something to read
    calls = wire(monkeypatch, {START: page_hop(body)})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition converts the page
    code, _receipt, markdown = htmlurl._run_url(START, render_js="implicit", body_only=True)
    # THEN its content is the result
    assert (code, readable_markdown(markdown), calls) == (0, expected, [START]), "short pages must not count as empty"
