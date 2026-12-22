"""Short pages run their scripts only when something could be missing, and never end up worse than without them."""

import time

import pytest

from brewdoc import _urlpage, htmljs, htmltext, htmlurl
from brewdoc._urlpolicy import URLTimeoutError, _error
from brewdoc.common import BrewdocError
from inspection_contract import readable_markdown
from test_html_js_content import native_supported
from test_html_url import HTML_TYPE, moved, ok, serve

PAGE = "https://site.test/"
JS = (("Content-Type", "text/javascript"),)
API = {"status": 200, "headers": (("Content-Type", "application/json"),), "entity": b"{}", "body": b"{}"}
CONTACT = '<main><h1>Contact</h1><p>Rua Augusta 12, Lisbon.</p><div class="list"></div></main>'
CONTACT_TEXT = "# Contact\n\nRua Augusta 12, Lisbon."
ANSWER = ('<main><h1>Returns</h1><details><summary>How long?</summary><p>30 days.</p></details>'
          '<div class="clear"></div></main>')
ANSWER_TEXT = "# Returns\n\nHow long?\n\n30 days."
FILL = "document.querySelector('div').innerHTML='<p>Kettle 25 EUR</p>';"
UNSURE = "content_not_confirmed"
LONG = "Lisbon to Porto costs 25 EUR. " * 12
MENU = '<div class="top">%s</div>' % " ".join("Menu item number %d" % index for index in range(30))
MENU_BAR = "<nav>%s</nav>" % " ".join("<a href=/%d>Menu item number %d</a>" % (index, index) for index in range(30))
NOTICE = "Best viewed with JavaScript enabled"
FOOTER = "<footer><p>%s</p></footer>" % NOTICE
OUTDATED = "<h1>Your browser is unsupported, sorry.</h1><p>Use a recent version of Firefox.</p>"


def convert(monkeypatch, body, script="", mode="implicit", **answers):
    """Convert one page with its script; return code, receipt, Markdown and every further request."""
    page = "<!doctype html><html><head><title>T</title></head><body>%s</body></html>" % body
    calls = serve(htmlurl, monkeypatch, {
        PAGE: ok((HTML_TYPE,), page.encode()), PAGE + "app.js": ok(JS, script.encode())} | answers)
    return *htmlurl._run_url(PAGE, render_js=mode, body_only=True), calls[1:]


def read(monkeypatch, body, script="", mode="implicit", **answers):
    """Convert one page with its script and return code, state, error categories, text and requested scripts."""
    code, receipt, markdown, calls = convert(monkeypatch, body, script, mode, **answers)
    acquisition = receipt["acquisition"]
    return (code, acquisition["capture_status"], acquisition["snapshot"]["kind"],
            [error["category"] for error in acquisition["errors"]],
            readable_markdown(markdown).strip() if code == 0 else receipt["reason"]), calls


@native_supported
@pytest.mark.parametrize("mode", ["implicit", "auto"])
@pytest.mark.parametrize("body,script,expected", [
    (CONTACT, FILL, ("settled", "javascript_dom", [], CONTACT_TEXT + "\n\nKettle 25 EUR")),
    (CONTACT, "", ("static", "static_html", [], CONTACT_TEXT)),
    (ANSWER, "", ("static", "static_html", [], ANSWER_TEXT)),
    (CONTACT, "localStorage.getItem('k')", ("static", "static_html", [], CONTACT_TEXT)),
    (ANSWER, FILL, ("partial", "static_html", [UNSURE], ANSWER_TEXT)),
    (ANSWER, "document.querySelector('details').setAttribute('open','')", ("settled", "javascript_dom", [], ANSWER_TEXT)),
    (CONTACT, "document.querySelector('main').innerHTML='<h1>Session expired</h1><p>Sign in to go on here.</p>'",
     ("partial", "static_html", [UNSURE], CONTACT_TEXT)),
    ("<main><p>Loading dock opens at 9.</p><div class=list></div></main>",
     "document.querySelector('main').innerHTML='<p>Offers of the week for every kitchen.</p>'",
     ("partial", "static_html", [UNSURE], "Loading dock opens at 9.")),
    ("<main><h1>Offers</h1><p>Loading prices...</p><div class=list></div></main>",
     "document.querySelector('main').innerHTML='<h1>Offers</h1><p>Kettle 25 EUR</p><p>Pan 9 EUR</p>'",
     ("settled", "javascript_dom", [], "# Offers\n\nKettle 25 EUR\n\nPan 9 EUR")),
    (CONTACT, "throw new Error('stop')", ("partial", "static_html", ["script_execution_failed", UNSURE], CONTACT_TEXT)),
    (CONTACT, FILL + "throw new Error('stop')", ("partial", "javascript_dom", ["script_execution_failed"],
                                                 CONTACT_TEXT + "\n\nKettle 25 EUR")),
    (CONTACT, "setInterval(()=>{},50)", ("partial", "static_html", [UNSURE], CONTACT_TEXT)),
    (CONTACT, "try{localStorage.setItem('k','x'.repeat(70000))}catch(e){}",
     ("partial", "static_html", ["initial_html_storage_fallback", UNSURE], CONTACT_TEXT)),
    ("<main><p>Map:</p><img src=/map.png alt='Map of Porto'><div class=list></div></main>",
     "document.querySelector('img').remove();" + FILL,
     ("partial", "static_html", [UNSURE], "Map:\n\n![Map of Porto](https://site.test/map.png)")),
    ("<main><p>See <a href=/fares.pdf>the fares</a>.</p><div class=list></div></main>",
     "document.querySelector('a').setAttribute('href','javascript:void(0)');" + FILL,
     ("partial", "static_html", [UNSURE], "See [the fares](https://site.test/fares.pdf).")),
    ("<main><table><tr><th>Zone<th>Fare<tr><td>1<td>2</table><div class=list></div></main>",
     "document.querySelector('table').outerHTML='<p>Zone Fare 1 2</p>';" + FILL,
     ("partial", "static_html", [UNSURE], "| Zone | Fare |\n| --- | --- |\n| 1 | 2 |")),
    ("<main><p>Oslo \u22125 degrees</p><div class=list></div></main>",
     "document.querySelector('p').textContent='Oslo 5 degrees';" + FILL, ("partial", "static_html", [UNSURE], "Oslo \u22125 degrees")),
    ("<main><p>Fare 25 \u20ac</p><div class=list></div></main>",
     "document.querySelector('p').textContent='Fare 25 $';" + FILL, ("partial", "static_html", [UNSURE], "Fare 25 \u20ac")),
    ("<main><p>Fare: -</p><div class=list></div></main>",
     "document.querySelector('p').textContent='Fare: 25 \u20ac';" + FILL,
     ("settled", "javascript_dom", [], "Fare: 25 \u20ac\n\nKettle 25 EUR")),
], ids=["filled", "nothing-added", "closed-answer", "storage-read", "closed-answer-and-more", "opened-answer",
        "replaced",
        "sentence-about-loading", "loading-label", "failed",
        "failed-after-filling", "endless-interval", "page-limit", "picture-removed", "link-lost", "table-flattened",
        "sign-lost", "currency-changed", "dash-filled"])
def test_short_page_never_ends_worse_than_without_its_scripts(monkeypatch, mode, body, script, expected):
    # GIVEN a short page with an empty container and an outside script
    assert "<div class=" in body, "only an empty container makes a short page doubtful"
    # WHEN Auto converts it
    result, scripts = read(monkeypatch, body + "<script src=/app.js></script>", script, mode)
    # THEN scripts may add text, but every static line stays, and doubt is named
    assert (result, scripts) == ((0, *expected), [PAGE + "app.js"]), "a short page must keep the text it had"


@native_supported
@pytest.mark.parametrize("script,expected,asked", [
    ("document.querySelector('div').textContent='Loading...'", ("partial", "static_html", [UNSURE], CONTACT_TEXT), []),
    ("document.querySelector('div').innerHTML='<p>Prices</p><p>Loading...</p>'",
     ("partial", "javascript_dom", [UNSURE], CONTACT_TEXT + "\n\nPrices\n\nLoading..."), []),
    ("fetch('/closed').then(r=>r.json()).catch(()=>{})", ("partial", "static_html", [UNSURE], CONTACT_TEXT), ["closed"]),
    ("fetch('/broken').then(r=>document.querySelector('div').append('Error '+r.status))",
     ("partial", "javascript_dom", [UNSURE], CONTACT_TEXT + "\n\nError 500"), ["broken"]),
    ("fetch('/open').then(r=>r.json())", ("static", "static_html", [], CONTACT_TEXT), ["open"]),
], ids=["label", "label-under-a-text", "refused-answer", "failed-answer-shown", "answered"])
def test_label_or_failed_answer_leaves_the_content_in_doubt(monkeypatch, script, expected, asked):
    # GIVEN a complete short page and a service that answers one of three requests
    answers = {PAGE + "closed": API | {"status": 403}, PAGE + "broken": API | {"status": 500}, PAGE + "open": API}
    # WHEN the page asks for its data
    result, requests = read(monkeypatch, CONTACT + "<script src=/app.js></script>", script, **answers)
    # THEN a page that still loads or got no data says so
    assert (result, requests) == ((0, *expected), [PAGE + "app.js", *(PAGE + name for name in asked)]), \
        "missing data must never look like a complete page"


@native_supported
@pytest.mark.parametrize("script,challenge", [
    ("document.querySelector('div').innerHTML='<iframe src=https://hcaptcha.com/x></iframe>'", "hcaptcha"),
    ("document.title='Login';document.querySelector('div').innerHTML='<form><input type=password></form>'", "login"),
    ("document.querySelector('p').remove()", None),
    ("document.body.innerHTML='<p>Please upgrade your browser.</p>'", None),
], ids=["captcha", "login", "neither", "old-browser"])
def test_challenge_that_scripts_reveal_is_named_beside_the_static_text(monkeypatch, script, challenge):
    # GIVEN a short page whose script puts something in place of the content
    # WHEN Auto runs it to be sure
    code, receipt, markdown, _calls = convert(monkeypatch, CONTACT + "<script src=/app.js></script>", script)
    acquisition = receipt["acquisition"]
    # THEN the static text stays and the receipt names the challenge
    assert (code, acquisition["capture_status"], [error["category"] for error in acquisition["errors"]],
            acquisition["challenge"], readable_markdown(markdown).strip()) == (0, "partial", [UNSURE], challenge, CONTACT_TEXT), \
        "exit 0 must tell that a challenge stood behind the page"


@native_supported
def test_doubt_stays_in_a_receipt_full_of_script_errors(monkeypatch):
    # GIVEN a short page whose twenty outside scripts all fail
    names = [PAGE + "s%d.js" % index for index in range(20)]
    body = CONTACT + "".join("<script src=%s></script>" % name for name in names)
    # WHEN Auto runs them
    _code, receipt, _markdown, calls = convert(monkeypatch, body, **dict.fromkeys(names, API | {"status": 404}))
    acquisition = receipt["acquisition"]
    # THEN the shortened list still ends with the doubt about the page
    assert ([error["category"] for error in acquisition["errors"]], acquisition["error_count"], calls) == (
        ["script_resource_failed"] * 15 + [UNSURE], 21, names), "the first script errors must not hide the result"


def test_full_receipt_keeps_every_entry_about_the_whole_page():
    # GIVEN a full list of script errors that ends with the reason why the capture stopped
    script, stopped = ({"category": name, "resource_url": None} for name in ("script_resource_failed", "capture_timeout"))
    acquisition = {"capture_status": "partial", "error_count": 30, "errors": [script] * 15 + [stopped]}
    assert len(acquisition["errors"]) == _urlpage._RECEIPT_ERROR_LIMIT, "the list must be full"
    # WHEN two entries about the whole page follow
    for category in ("csp_policy_unsupported", UNSURE):
        _urlpage._record_partial(acquisition, category)
    # THEN they replace entries about single scripts, never the reason
    assert ([error["category"] for error in acquisition["errors"]], acquisition["error_count"]) == (
        ["script_resource_failed"] * 13 + ["capture_timeout", "csp_policy_unsupported", UNSURE], 32), \
        "a reader must see why the page is in doubt"


@native_supported
@pytest.mark.parametrize("script,asked", [
    ("let s=document.createElement('script');s.src='https://www.googletagmanager.com/gtm.js?id=1';document.head.append(s)", []),
    ("fetch('https://region1.google-analytics.com/g/collect').catch(()=>{})", []),
    ("navigator.sendBeacon('https://stats.test/hit','a')", []),
    ("new Image(1,1).src='https://stats.test/hit'", []),
    ("fetch('https://stats.test/hit',{method:'POST',mode:'no-cors',keepalive:true,body:'a'})", []),
    ("fetch('/matomo/news.json')", ["matomo/news.json"]),
    ("fetch('/matomo/news.json',{mode:'no-cors'}).then(r=>r.json())", ["matomo/news.json"]),
], ids=["tag-manager", "known-tracker", "beacon", "picture", "unreadable-answer", "own-file-with-a-tracker-name",
        "own-file-without-cors"])
def test_tracker_call_is_not_made_and_leaves_no_doubt(monkeypatch, script, asked):
    # GIVEN a complete short page that counts its visitors
    # WHEN Auto runs its script
    result, requests = read(monkeypatch, CONTACT + "<script src=/app.js></script>", script, **{PAGE + "matomo/news.json": API})
    # THEN only the site itself is asked and the page counts as complete
    assert (result, requests) == ((0, "static", "static_html", [], CONTACT_TEXT),
                                  [PAGE + "app.js", *(PAGE + name for name in asked)]), \
        "a call whose answer cannot change the text must cost neither a request nor the certainty"


@native_supported
@pytest.mark.parametrize("asked,page,source", [
    ("https://plausible.io/", "https://plausible.io/", "/app.js"),
    ("https://help.hotjar.com/", "https://help.hotjar.com/", "https://help.hotjar.com/app.js"),
    ("https://matomo.site.test/", "https://matomo.site.test/", "//MATOMO.site.test/app.js"),
    ("https://go.test/", "https://matomo.org/", "https://matomo.org/app.js"),
    ("https://matomo.org/", "https://www.matomo.org/", "https://matomo.org/app.js"),
    ("https://plausible.io/", "https://plausible.io/", "https://cdn.plausible.io/app.js"),
], ids=["own-path", "own-address", "own-host-in-other-letters", "after-a-redirect", "before-a-redirect",
        "own-sub-host"])
def test_site_of_a_tracker_service_gets_its_own_files(monkeypatch, asked, page, source):
    # GIVEN a short page of a service whose name is on the tracker list, with a foreign tracker beside its own script
    body = "<html><body>%s<script src=https://www.googletagmanager.com/gtm.js></script><script src=%s></script></body></html>"
    own = "https://" + page.split("/")[2] + "/app.js" if source == "/app.js" else "https:" + source.lower().removeprefix("https:")
    calls = serve(htmlurl, monkeypatch, {asked: moved(page)} | {
        page: ok((HTML_TYPE,), (body % (CONTACT, source)).encode()), own: ok(JS, FILL.encode())})
    # WHEN the default mode converts it
    code, receipt, markdown = htmlurl._run_url(asked, render_js="implicit", body_only=True)
    # THEN its own script fills the page and the foreign tracker is still not asked
    assert (code, receipt["acquisition"]["capture_status"], readable_markdown(markdown).strip(), calls) == (
        0, "settled", CONTACT_TEXT + "\n\nKettle 25 EUR", [*dict.fromkeys((asked, page)), own]), \
        "a site must not lose its content because of its name"


@pytest.mark.parametrize("page,source", [
    ("https://app.plausible.io/", "https://plausible.io/app.js"), ("https://site.test/", "https://plausible.io.site.test.evil.test/app.js"),
    ("https://io.test/", "https://plausible.io/app.js"), ("https://ausible.io/", "https://plausible.io/app.js"),
], ids=["parent-host", "own-name-inside-another", "other-host", "end-of-a-name"])
def test_only_the_host_of_the_page_and_its_sub_hosts_are_its_own(page, source):
    # GIVEN a short page whose only script comes from a known tracker
    html = "<html><body>%s<script src=%s></script></body></html>" % (CONTACT, source)
    # WHEN the page is checked
    check = _urlpage._page_check(html, page, (), render_js="auto", own=frozenset((page.split("/")[2],)))
    # THEN the script is no reason to run anything
    assert (check.kind, check.sparse) == (None, False), "a tracker must not become the page's own by its name"


@pytest.mark.parametrize("html", [
    "<main>%s</main><p>%s</p>" % ("<h1><div>" * 20000 + "Fares" + "</div></h1>" * 20000, LONG),
    "<noscript>" * 20000 + "Fares" + "</noscript>" * 20000,
    '<div id="root">' * 20000 + "Fares" + "</div>" * 20000,
], ids=["headings", "noscript", "app-roots"])
def test_nested_elements_do_not_hold_the_page_check(html):
    # GIVEN 20,000 nested elements of a kind whose text the check reads
    page = "<html><body>%s<script src=/app.js></script></body></html>" % html
    parser = htmltext.LexborHTMLParser(page)
    started = time.thread_time()
    # WHEN the page is checked, which no deadline can interrupt
    check = _urlpage._page_check(page, PAGE, (), render_js="auto", parser=parser)
    # THEN the time grows with the page, not with its square
    assert (check.kind, time.thread_time() - started < 1) == (None, True), "a page must not outlast its deadline in the check"


@native_supported
@pytest.mark.parametrize("timeout,wait", [(30, 12), (6, 3)], ids=["default", "short"])
@pytest.mark.parametrize("script,expected", [
    ("", ("partial", "static_html", CONTACT_TEXT)), (FILL, ("partial", "javascript_dom", CONTACT_TEXT + "\n\nKettle 25 EUR")),
], ids=["nothing-added", "filled-by-the-next-script"])
def test_hanging_script_holds_a_short_page_no_longer_than_scripts_may_run(monkeypatch, timeout, wait, script, expected):
    # GIVEN a complete short page whose first script never arrives
    limits = {}
    page = "<html><body>%s<script src=/slow.js></script><script src=/app.js></script></body></html>" % CONTACT

    def request(url, deadline, *args, **options):
        """Record each limit and let the slow script use up its own."""
        limits[url] = deadline
        if url == PAGE + "slow.js":
            raise _error("URL deadline exceeded", "timeout", URLTimeoutError)
        return ok(JS, script.encode()) if url == PAGE + "app.js" else ok((HTML_TYPE,), page.encode())

    monkeypatch.setattr(htmlurl, "_request", request)
    # WHEN the default mode converts it
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="implicit", body_only=True, timeout=timeout)
    acquisition = receipt["acquisition"]
    # THEN scripts got their share of the time, the other script ran and the hanging one is named
    assert (code, acquisition["capture_status"], acquisition["snapshot"]["kind"], readable_markdown(markdown).strip(),
            acquisition["errors"][0], round(limits[PAGE + "slow.js"] - limits[PAGE] + timeout, 6), list(limits)) == (
        0, *expected, {"category": "ancillary_transport_failed", "resource_url": PAGE + "slow.js"}, wait,
        [PAGE, PAGE + "slow.js", PAGE + "app.js"]), "one hanging script must not hold a complete page for the whole time"


@native_supported
def test_page_that_needs_its_scripts_gets_all_of_them_and_the_whole_time(monkeypatch):
    # GIVEN an empty page whose content comes with its tag manager
    tags = "https://www.googletagmanager.com/gtm.js"
    page = "<html><body><div id=app></div><script src=/app.js></script><script src=%s></script></body></html>" % tags
    answers = {PAGE: ok((HTML_TYPE,), page.encode()), PAGE + "app.js": ok(JS, b""),
               tags: ok(JS, b"document.querySelector('div').innerHTML='<p>Kettle 25 EUR</p>'")}
    limits = {}
    monkeypatch.setattr(htmlurl, "_request", lambda url, deadline, *args, **options: (
        limits.setdefault(url, deadline), dict(answers[url]))[1])
    # WHEN the default mode converts it
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="implicit", body_only=True)
    # THEN no shortcut for complete pages applies
    assert (code, receipt["acquisition"]["capture_status"], readable_markdown(markdown).strip(), list(limits),
            len(set(limits.values()))) == (0, "settled", "Kettle 25 EUR", list(answers), 1), \
        "only a page that is readable already may leave out a request or shorten its time"


@native_supported
def test_static_text_comes_back_with_its_own_styles(monkeypatch):
    # GIVEN a short page whose style sheet hides an old price, and a script that loses text and adds another sheet
    css = {"status": 200, "headers": (("Content-Type", "text/css"),), "entity": b"", "body": b".old{display:none}"}
    page = ("<html><head><link rel=stylesheet href=/a.css></head><body>%s<p class=old>Old price 19 EUR</p>"
            "<script src=/app.js></script></body></html>" % CONTACT)
    script = "document.head.insertAdjacentHTML('beforeend','<link rel=stylesheet href=/b.css>');document.querySelector('h1').remove()"
    calls = serve(htmlurl, monkeypatch, {
        PAGE: ok((HTML_TYPE,), page.encode()), PAGE + "a.css": css, PAGE + "app.js": ok(JS, script.encode())})
    # WHEN the page is converted with its styles
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="implicit", body_only=True, fetch_css=True)
    # THEN the static page looks as it does without scripts
    assert (code, receipt["acquisition"]["capture_status"], readable_markdown(markdown).strip(), calls) == (
        0, "partial", CONTACT_TEXT, [PAGE, PAGE + "a.css", PAGE + "app.js"]), "a hidden price must stay hidden"


BLOCKED = [{"category": "ancillary_transport_failed", "resource_url": "http://cdn.test/x"}]
FAILED = [{"category": "script_resource_failed", "resource_url": None}]


@native_supported
@pytest.mark.parametrize("start,asset,script,state,errors,text,sent", [
    (PAGE, "http://cdn.test/x", "<script src=%s></script>", "partial", BLOCKED + FAILED, "Fares", []),
    (PAGE, "http://cdn.test/x", "<script>fetch('%s').catch(e=>add(e.name))</script>", "partial", BLOCKED,
     "Fares\n\nTypeError", []),
    (PAGE, "http://cdn.test/x", "<script type=module>import '%s'</script>", "partial",
     BLOCKED + [{"category": "script_execution_failed", "resource_url": None}], "Fares", []),
    (PAGE, "https://cdn.test/x", "<script src=%s></script>", "settled", [], "Fares\n\nloaded", ["https://cdn.test/x"]),
    ("http://site.test/", "http://cdn.test/x", "<script src=%s></script>", "settled", [], "Fares\n\nloaded",
     ["http://cdn.test/x"]),
], ids=["script", "data", "module", "secure", "insecure-page"])
def test_secure_page_gets_nothing_from_an_insecure_address(monkeypatch, start, asset, script, state, errors, text, sent):
    # GIVEN a page whose script file or data comes from another host
    html = ("<html><body><p>Fares</p><script>function add(t){document.body.insertAdjacentHTML('beforeend','<p>'+t+'</p>')}"
            "</script>%s</body></html>" % (script % asset))
    calls = serve(htmlurl, monkeypatch, {start: ok((HTML_TYPE,), html.encode()), asset: ok(JS, b"add('loaded')")})
    assert calls == [], "acquisition starts without a request"
    # WHEN its scripts run
    code, receipt, markdown = htmlurl._run_url(start, render_js="always", body_only=True)
    acquisition = receipt["acquisition"]
    # THEN the request fails inside the page as in a browser, nothing is sent and the receipt names the address
    assert (code, acquisition["capture_status"], acquisition["errors"], readable_markdown(markdown).strip(), calls) == (
        0, state, errors, text, [start, *sent]), \
        "a network that changes an insecure answer must not change a secure page"


@native_supported
def test_insecure_tracker_of_a_short_secure_page_leaves_it_complete(monkeypatch):
    # GIVEN a complete short page with a script of its own and a tracker at an insecure address
    body = CONTACT + "<script src=/app.js></script><script src=http://www.google-analytics.com/a.js></script>"
    assert "http://" in body, "the tracker must need no secure connection"
    # WHEN Auto runs the scripts to be sure
    result = read(monkeypatch, body)
    # THEN the tracker is skipped as on every short page
    assert result == ((0, "static", "static_html", [], CONTACT_TEXT), [PAGE + "app.js"]), \
        "a tracker that is never requested must not cast doubt on the text"


@native_supported
@pytest.mark.parametrize("target,category,shown,sent", [
    ("https://127.0.0.1/x", "dns", "https://127.0.0.1/x", True),
    ("https://169.254.169.254/latest/", "dns", "https://169.254.169.254/latest/", True),
    ("http://localhost:8080/x", "url", "http://localhost:8080/x", False),
    ("https://user:secret@site.test/x", "url", "https://site.test/x", False),
], ids=["loopback", "metadata", "port", "credentials"])
def test_refused_destination_keeps_the_short_page_and_is_named(monkeypatch, target, category, shown, sent):
    # GIVEN a complete short page whose script asks for an address that no page may reach
    request, asked = htmlurl._request, []
    page = "<html><body>%s<script src=/app.js></script></body></html>" % CONTACT
    answers = {PAGE: ok((HTML_TYPE,), page.encode()),
               PAGE + "app.js": ok(JS, ("fetch('%s').catch(()=>{})" % target).encode())}

    def guarded(url, *args, **options):
        """Serve the site and leave every other address to the real destination check."""
        asked.append(url)
        return dict(answers[url]) if url in answers else request(url, *args, **options)

    monkeypatch.setattr(htmlurl, "_request", guarded)
    # WHEN Auto runs the script only to be sure
    code, receipt, markdown = htmlurl._run_url(PAGE, body_only=True, render_js="implicit")
    acquisition = receipt["acquisition"]
    # THEN the refusal stands, the receipt names it and the text is the static one
    assert (code, acquisition["capture_status"], acquisition["errors"], readable_markdown(markdown).strip(), asked) == (
        0, "partial", [{"category": category, "resource_url": shown}, {"category": UNSURE, "resource_url": PAGE}],
        CONTACT_TEXT, [PAGE, PAGE + "app.js", target][:2 + sent]), "a script run for certainty must not cost the page"


@pytest.mark.parametrize("body", [
    '<main><h1>Contact</h1><p>Lisbon.</p></main><script src=/app.js></script>',
    '<main><p>%s</p><div class=list></div></main><script src=/app.js></script>' % LONG,
    CONTACT + "<script src=https://www.google-analytics.com/a.js></script>",
    CONTACT + "<script>1</script>",
    '<main><p>Lisbon.</p></main><footer><div class=list></div></footer><script src=/app.js></script>',
    '<p>Lisbon.</p><footer><div class=list></div></footer><script src=/app.js></script>',
    '<main><p>Lisbon.</p><div class=photo><img src=a.png></div><div></div></main><script src=/app.js></script>',
    '<main><p>Lisbon.</p><div class=list hidden></div></main><script src=/app.js></script>',
], ids=["no-container", "enough-text", "tracker", "inline", "container-outside-main", "container-in-footer",
        "picture-and-unnamed", "hidden-container"])
def test_short_page_without_a_place_or_a_script_to_fill_it_stays_static(monkeypatch, body):
    # GIVEN a page that no outside script can complete
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: pytest.fail("the engine must not start"))
    # WHEN the default mode converts it
    result, scripts = read(monkeypatch, body)
    # THEN no script is requested
    assert (result[:4], scripts) == ((0, "static", "static_html", []), []), "a complete page must cost one request"


@pytest.mark.parametrize("failure,category", [
    (htmljs.JSUnavailableError("synthetic"), "javascript_unavailable"),
    (BrewdocError("JS engine integrity check failed"), "prerequisites"),
], ids=["absent", "damaged"])
def test_short_page_without_an_engine_says_that_nobody_checked_it(monkeypatch, failure, category):
    # GIVEN a platform without a usable engine
    def check(**options):
        """Fail as the real check does."""
        raise failure

    monkeypatch.setattr(htmljs, "_check_runtime", check)
    # WHEN the default mode converts a doubtful short page
    result, scripts = read(monkeypatch, CONTACT + "<script src=/app.js></script>")
    # THEN the text stays and the doubt is named
    assert (result, scripts) == ((0, "partial", "static_html", [category, UNSURE], CONTACT_TEXT), []), \
        "a page that needs no script must convert everywhere"


@pytest.mark.parametrize("failure,category", [
    (BrewdocError("JS child crash refused"), "javascript"), (OSError("synthetic"), "javascript"),
    (URLTimeoutError("synthetic"), "initial_html_timeout_fallback"),
], ids=["crash", "system", "timeout"])
def test_engine_failure_never_costs_a_short_page(monkeypatch, failure, category):
    # GIVEN an engine that fails in the middle of a page
    def render(*args, **options):
        """Fail like the real capture does."""
        raise failure

    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", render)
    # WHEN the default mode converts a doubtful short page
    result, scripts = read(monkeypatch, CONTACT + "<script src=/app.js></script>")
    # THEN the static text stays and both the failure and the doubt are named
    assert (result, scripts) == ((0, "partial", "static_html", [category, UNSURE], CONTACT_TEXT), []), \
        "a page that is readable without scripts must not refuse because of them"


@native_supported
@pytest.mark.parametrize("body,script,expected", [
    ("<main>%s</main>%s" % (LONG, FOOTER), None, (0, "static")),
    ("<div role=main>%s</div>%s" % (LONG, FOOTER), None, (0, "static")),
    ("<main>%s<p>%s</p></main>" % (LONG, NOTICE), "", (1, "refused")),
    ("<main>%s</main>%s<noscript>%s</noscript>" % (LONG, FOOTER, NOTICE), "", (1, "refused")),
    (MENU + "<div id=view></div><noscript>%s</noscript>" % NOTICE, "", (1, "refused")),
    (MENU_BAR + "<div id=app>%s</div>" % NOTICE, "document.querySelector('#app').innerHTML='<p>Kettle 25 EUR</p>'",
     (0, "settled", "javascript_dom", [], "Kettle 25 EUR")),
    *((part + FOOTER, "", (1, "refused")) for part in (
        MENU + "<main id=app></main>", "<main>%s</main><article></article>" % LONG, MENU, "<main>Fares</main>",
        "<main>%s</main><app-root></app-root>" % LONG, "<main>%s<p>Loading...</p></main>" % LONG,
        "<main>%s<div><img src=wait.gif></div></main>" % LONG)),
], ids=["footer", "main-by-role", "inside-the-main-area", "footer-and-noscript", "shell-with-noscript", "menu-and-shell",
        "empty-main", "empty-article", "no-main-area", "short-main-area", "empty-element", "loading-label", "waiting-picture"])
def test_notice_in_the_footer_of_a_complete_page_is_no_shell(monkeypatch, body, script, expected):
    # GIVEN a page below 1,000 characters that mentions JavaScript
    assert "JavaScript enabled" in body, "the page must hold the notice"
    # WHEN the default mode converts it
    result, scripts = read(monkeypatch, body + "<script src=/app.js></script>", script or "")
    # THEN the notice counts for nothing only beside a filled main area with no place left to fill
    assert (result[:len(expected)], scripts) == (expected, [PAGE + "app.js"] * (script is not None)), \
        "a complete forum must convert and a page of menus must run its scripts or refuse"


@native_supported
@pytest.mark.parametrize("mode,body,script,expected", [
    ("implicit", "<div id=app></div>", "document.body.innerHTML='%s'" % OUTDATED,
     (1, "refused", None, ["javascript_required"], "URL page content was not produced by the bounded JavaScript engine")),
    ("always", "<div id=app></div>", "document.body.innerHTML='%s'" % OUTDATED,
     (1, "refused", None, ["javascript_required"], "URL page content was not produced by the bounded JavaScript engine")),
    ("always", CONTACT, "document.body.innerHTML='%s'" % OUTDATED,
     (0, "partial", "initial_html_content_fallback", ["initial_html_content_fallback"], CONTACT_TEXT)),
    ("always", "<main><p>Update your browser: how to do it.</p><p id=a></p></main>", "document.querySelector('#a').textContent='Step 1'",
     (0, "settled", "javascript_dom", [], "Update your browser: how to do it.\n\nStep 1")),
    ("always", "<main id=app></main>", "document.querySelector('main').innerHTML='<p>%s</p>%s'" % (LONG * 3, OUTDATED), (0, "settled")),
    ("implicit", "<div id=app></div>", "document.body.innerHTML='<h1>Fares</h1><p>%s</p><p>Please upgrade your browser.</p>'" % LONG,
     (0, "settled")),
    ("implicit", "<div id=app></div>", "document.body.innerHTML='<p>Please upgrade your browser.</p>'", (1, "refused")),
    ("implicit", "<div id=app></div>", "document.body.innerHTML='%s<p>%s</p>'" % (OUTDATED, LONG), (1, "refused")),
], ids=["shell", "shell-always", "complete-page", "page-about-browsers", "long-page", "content-with-a-banner",
        "banner-alone", "notice-with-a-long-help-text"])
def test_notice_for_old_browsers_is_no_content(monkeypatch, mode, body, script, expected):
    # GIVEN a page whose script finds the engine too old
    # WHEN its scripts run
    result, scripts = read(monkeypatch, body + "<script src=/app.js></script>", script, mode)
    # THEN the notice never stands for the page
    assert (result[:len(expected)], scripts) == (expected, [PAGE + "app.js"]), "exit 0 must mean that the page was read"
