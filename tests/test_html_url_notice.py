"""A page whose scripts showed only an error, a cookie notice, share links or navigation is refused by that name."""

import pytest

from brewdoc import htmlurl
from table_contract import outcomes
from test_html import supported_html
from test_html_url import because, page_hop, serve
from test_html_url_primary import URL, shown

pytestmark = supported_html

SHELL = '<div id="root"></div><script src="/app.js"></script>'
ORIGIN = URL[:URL.index("/", 8)]
BANNER = ('<div id="onetrust-banner-sdk" role="region"><h2>We love cookies</h2><p>We and our partners use cookies. By '
          'clicking "accept cookies" you agree to our <a href="/cookies">Cookie Policy</a></p><button>Accept</button></div>')
ALERT = '<div role="alert"><h4>Something went wrong</h4><p>We couldn\'t load this page. Please try again.</p></div>'
CRUMBS = '<div class="content-breadcrumbs"><a href="%s/dr/home">In\u00edcio</a><span>Vers\u00e3o consolidada</span></div>' % ORIGIN
FOOTER = ('<div><div>About</div><p><a href="https://forum.example.org/">Community forum</a></p>'
          '<p><a href="https://example.org/privacy">Privacy notice</a></p><span>UI: v26.12</span></div>')
SURVEY = '<div role="dialog"><h2>Feedback</h2><label>How satisfied are you?</label><input type="radio"><textarea></textarea></div>'
SHARE = '<div class="share-buttons"><span>Share on</span><a href="https://social.example.org/s?u=1">Mastodon</a></div>'

NOTICES = {
    "error, footer and consent line": (ALERT + '<a href="/">Go back to Home Page</a>' + FOOTER
                                       + '<div class="cookiebanner">This site requires cookies. You agree.</div>', "an error message"),
    "error, path, survey and cookies": ("<main><nav><ol><li>docker/alpine</li></ol></nav><p>Couldn\u2019t load this repository"
                                        "</p><p>Something went wrong. Please refresh and try again.</p></main>" + SURVEY + BANNER,
                                        "an error message"),
    "error of a framework": ("<h2>Application error: a client-side exception has occurred</h2>", "an error message"),
    "German error": ("<h1>Etwas ist schiefgelaufen.</h1><p>Bitte versuchen Sie es sp\u00e4ter erneut.</p>", "an error message"),
    "Portuguese error": ("<h1>Ocorreu um erro</h1><p>Tente novamente mais tarde.</p>", "an error message"),
    "Russian error": ("<p>\u0427\u0442\u043e-\u0442\u043e \u043f\u043e\u0448\u043b\u043e \u043d\u0435 \u0442\u0430\u043a. "
                      "\u041f\u043e\u043f\u0440\u043e\u0431\u0443\u0439\u0442\u0435 \u043f\u043e\u0437\u0436\u0435.</p>",
                      "an error message"),
    "cookie banner": (BANNER, "a cookie notice"), "cookie banner on a page that loads": (BANNER + "<p>Loading\u2026</p>", "a cookie notice"),
    "cookie dialog without names": ('<div role="dialog"><p>We use cookies. Accept or decline them.</p></div>', "a cookie notice"),
    "share links": (SHARE, "share links"),
    "path and download picture": (CRUMBS + '<a href="/file"><img src="/pdf.svg?1" alt="Download PDF"></a>', "navigation")}
CONTENT = {
    "one price": "<p>12 EUR</p>", "one sentence": "<p>The museum is closed today.</p>",
    "sentence about an accident": "<p>Something went wrong at the reactor in 1986, and 31 people died.</p>",
    "search without results": "<h1>Search</h1><p>No results for \u201cquince\u201d.</p>",
    "status page": "<h1>Status</h1><p>All systems operational</p>",
    "page not found": '<h1>404</h1><p>We cannot find this page.</p><a href="/">Home</a>',
    "German sentence": "<p>Heute geschlossen.</p>", "Japanese sentence": "<p>\u672c\u65e5\u306f\u4f11\u9928\u65e5\u3067\u3059\u3002</p>",
    "Russian price": "<p>\u0426\u0435\u043d\u0430: 500 \u20bd</p>", "price beside a cookie banner": BANNER + "<p>12 EUR</p>",
    "price beside an error": ALERT + "<div>12 EUR</div>",
    "list of pages beside an error": ALERT + '<ul><li><a href="/a">Pears</a></li></ul>' + FOOTER,
    "price below a path": CRUMBS + "<div>12 EUR</div>", "price of a share": '<div class="share-price">12 EUR</div>',
    "recipe for cookies": '<div class="cookie-recipe"><p>Cookies need 200 g of flour.</p></div>',
    "page behind an open banner": '<div class="cookie-banner-open"><h1>Garden</h1><p>12 EUR</p>%s</div>' % BANNER,
    "cookie policy": "<h1>Cookie policy</h1><p>We use two cookies. You agree by staying.</p>",
    "product in a dialog": '<div role="dialog"><h2>Pear</h2><p>8 EUR</p><input name="count"></div>' + BANNER,
    "photo below a path": CRUMBS + '<a href="/1"><img src="/1.jpg" alt="Sunset over Lisbon"></a>',
    "links to other sites": '<p><a href="https://a.example.org/">Alpha</a></p>', "task app": "<h1>todos</h1>"}


def test_page_with_nothing_but_a_notice_after_its_scripts_is_refused_by_name(monkeypatch):
    # GIVEN shells whose scripts showed a notice alone, or a short page that means what it says
    def text(html):
        """Convert one page without scripts."""
        serve(htmlurl, monkeypatch, {URL: page_hop(html)})
        return htmlurl._run_url(URL, body_only=True)[2]

    rows = {name: (html, (0, "settled", "javascript_dom", [], text(html))) for name, html in CONTENT.items()}
    for name, (html, kind) in NOTICES.items():
        reason = because("URL page shows only %s after its scripts" % kind)["reason"]
        rows[name] = html, (1, "refused", None, ["no_readable_text"], reason)
    # WHEN each is converted with its scripts
    found, expected = outcomes(rows, lambda html: shown(monkeypatch, SHELL, html))
    # THEN only the notices are refused, and the reason names what stands there
    assert found == expected, "a notice is no content, and a short honest page is no notice"


@pytest.mark.parametrize("before,after,result", [
    ("<h1>Fares</h1><p>One day costs 7 EUR.</p>", ALERT, (0, "partial", "static_html")),
    ('<script type="application/ld+json">{"@type": "Article", "articleBody": "%s"}</script>' % ("Trams run daily. " * 20)
     + SHELL, BANNER.replace("<p>", "<p>%s" % ("You may accept or decline each of our cookies. " * 20)), (0, "partial", "embedded_data"))], ids=["readable page", "shell with a summary"])
def test_notice_never_replaces_what_the_page_held(monkeypatch, before, after, result):
    # GIVEN a page that held text before its scripts showed a notice alone
    body = before if "root" in before else '<div id="list"></div>%s<script src="/app.js"></script>' % before
    # WHEN it is converted with its scripts
    found = shown(monkeypatch, body, after, mode="auto")[:3]
    # THEN the text that the page held is the result
    assert found == result, "a notice after scripts may not cost the text from before"
