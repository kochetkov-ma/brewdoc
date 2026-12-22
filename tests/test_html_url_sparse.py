"""Short pages run their scripts only when something could be missing, and never end up worse than without them."""

import pytest

from brewdoc import htmljs, htmlurl
from brewdoc._urlpolicy import URLTimeoutError
from brewdoc.common import BrewdocError
from inspection_contract import readable_markdown
from test_html_js_content import native_supported
from test_html_url import HTML_TYPE, ok, serve

PAGE = "https://site.test/"
JS = (("Content-Type", "text/javascript"),)
CONTACT = '<main><h1>Contact</h1><p>Rua Augusta 12, Lisbon.</p><div class="list"></div></main>'
CONTACT_TEXT = "### Contact\n\nRua Augusta 12, Lisbon."
ANSWER = ('<main><h1>Returns</h1><details><summary>How long?</summary><p>30 days.</p></details>'
          '<div class="clear"></div></main>')
ANSWER_TEXT = "### Returns\n\nHow long?\n\n30 days."
FILL = "document.querySelector('div').innerHTML='<p>Kettle 25 EUR</p>';"
UNSURE = "content_not_confirmed"
LONG = "Lisbon to Porto costs 25 EUR. " * 12
MENU = '<div class="top">%s</div>' % " ".join("Menu item number %d" % index for index in range(30))
NOTICE = "Best viewed with JavaScript enabled"
OUTDATED = "<h1>Your browser is unsupported, sorry.</h1><p>Use a recent version of Firefox.</p>"


def read(monkeypatch, body, script=b"", mode="implicit", **options):
    """Convert one page with its script and return code, state, error categories, text and requested scripts."""
    page = "<!doctype html><html><head><title>T</title></head><body>%s</body></html>" % body
    calls = serve(htmlurl, monkeypatch, {
        PAGE: ok((HTML_TYPE,), page.encode()), PAGE + "app.js": ok(JS, script),
        "https://www.google-analytics.com/a.js": ok(JS, script)} | options)
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js=mode, body_only=True)
    acquisition = receipt["acquisition"]
    return (code, acquisition["capture_status"], acquisition["snapshot"]["kind"],
            [error["category"] for error in acquisition["errors"]],
            readable_markdown(markdown).strip() if code == 0 else receipt["reason"]), calls[1:]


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
     ("settled", "javascript_dom", [], "### Offers\n\nKettle 25 EUR\n\nPan 9 EUR")),
    (CONTACT, "throw new Error('stop')", ("partial", "static_html", ["script_execution_failed", UNSURE], CONTACT_TEXT)),
    (CONTACT, FILL + "throw new Error('stop')", ("partial", "javascript_dom", ["script_execution_failed"],
                                                 CONTACT_TEXT + "\n\nKettle 25 EUR")),
    (CONTACT, "setInterval(()=>{},50)", ("partial", "static_html", [UNSURE], CONTACT_TEXT)),
    (CONTACT, "try{localStorage.setItem('k','x'.repeat(70000))}catch(e){}",
     ("partial", "static_html", ["initial_html_storage_fallback", UNSURE], CONTACT_TEXT)),
    (CONTACT, "document.body.innerHTML='<iframe src=https://hcaptcha.com/x></iframe>'",
     ("partial", "static_html", [UNSURE], CONTACT_TEXT)),
], ids=["filled", "nothing-added", "closed-answer", "storage-read", "closed-answer-and-more", "opened-answer",
        "replaced",
        "sentence-about-loading", "loading-label", "failed",
        "failed-after-filling", "endless-interval", "page-limit", "captcha"])
def test_short_page_never_ends_worse_than_without_its_scripts(monkeypatch, mode, body, script, expected):
    # GIVEN a short page with an empty container and an outside script
    assert "<div class=" in body, "only an empty container makes a short page doubtful"
    # WHEN Auto converts it
    result, scripts = read(monkeypatch, body + "<script src=/app.js></script>", script.encode(), mode)
    # THEN scripts may add text, but every static line stays, and doubt is named
    assert (result, scripts) == ((0, *expected), [PAGE + "app.js"]), "a short page must keep the text it had"


@native_supported
@pytest.mark.parametrize("target", ["http://127.0.0.1/x", "http://169.254.169.254/latest/"])
def test_refused_destination_keeps_the_short_page_and_is_named(monkeypatch, target):
    # GIVEN a complete short page whose script asks for a private address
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
        0, "partial", [{"category": "dns", "resource_url": target}, {"category": UNSURE, "resource_url": PAGE}],
        CONTACT_TEXT, [PAGE, PAGE + "app.js", target]), "a script run for certainty must not cost the page"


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
@pytest.mark.parametrize("body,code,status", [
    ("<main>%s<p>%s</p></main><script src=/app.js></script>" % (LONG, NOTICE), 0, "static"),
    ("<main><p>%s</p>%s</main><script src=/app.js></script>" % (NOTICE, LONG), 1, "refused"),
    (MENU + '<div id=view></div><noscript>%s</noscript><script src=/app.js></script>' % NOTICE, 1, "refused"),
    (MENU + '<div id=view></div><p>%s</p><script src=/app.js></script>' % NOTICE, 1, "refused"),
    ("<main>%s<p>%s</p></main><noscript>%s</noscript><script src=/app.js></script>" % (LONG, NOTICE, NOTICE), 1, "refused"),
], ids=["footer", "top", "shell-with-noscript", "shell-with-visible-notice", "footer-and-noscript"])
def test_notice_in_the_footer_of_a_complete_page_is_no_shell(monkeypatch, body, code, status):
    # GIVEN a page below 1,000 characters that mentions JavaScript
    assert "JavaScript enabled" in body, "the page must hold the notice"
    # WHEN the default mode converts it
    result, scripts = read(monkeypatch, body)
    # THEN only a late, visible notice without an empty container is ignored
    assert (result[0], result[1], scripts) == (code, status, [PAGE + "app.js"] * code), \
        "a complete forum must convert and a real shell must refuse"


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
], ids=["shell", "shell-always", "complete-page", "page-about-browsers", "long-page"])
def test_notice_for_old_browsers_is_no_content(monkeypatch, mode, body, script, expected):
    # GIVEN a page whose script finds the engine too old
    # WHEN its scripts run
    result, scripts = read(monkeypatch, body + "<script src=/app.js></script>", script.encode(), mode)
    # THEN the notice never stands for the page
    assert (result[:len(expected)], scripts) == (expected, [PAGE + "app.js"]), "exit 0 must mean that the page was read"
