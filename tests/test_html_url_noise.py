"""URL cleanup must preserve storefront content and the original script input."""

import pytest

from brewdoc import htmlurl
from inspection_contract import rendering_result
from test_html_url import PAGE, page_hop, scripted, serve


AD = '<ins class="adsbygoogle" data-ad-client="ca-pub-123" data-ad-slot="456">Vendor message</ins>'
BANNER = ('<div id="onetrust-banner-sdk" role="dialog" aria-modal="true"><p>Consent settings</p>'
          '<button id="onetrust-accept-btn-handler">Allow</button></div>')
SLOT = '<div itemscope itemtype="https://schema.org/WPAdBlock">Third-party advertisement</div>'
PRODUCT = '<p class="ads" itemscope itemtype="https://schema.org/Product">ADS charger <ins>£9</ins></p>'
SHOP = ('<main>' + PRODUCT + '<p role="dialog">Size 42</p><p class="promo">Promo WINTER</p>'
        '<p class="related">Related books</p></main><p>Cookie policy</p>')
CATALOG = 'ADS charger £9\n\nSize 42\n\nPromo WINTER\n\nRelated books\n\nCookie policy\n'
TRACKED = SHOP + '<script>track()</script>'


@pytest.mark.parametrize("html, expected", [
    (AD + SHOP + BANNER, CATALOG),
    ('<main><p>Table £22</p>' + SLOT + '<p>Chair £14</p></main>', 'Table £22\n\nChair £14\n'),
    (SHOP, CATALOG),
    (BANNER.replace('<p>Consent settings</p>', SHOP), CATALOG),
    ('<p>New</p>' + SLOT.replace('Third-party advertisement', PRODUCT), 'New\n\nADS charger £9\n'),
    (BANNER, 'Consent settings\n'),
    ('<nav>Home</nav>' + BANNER, 'Consent settings\n'),
    ('<header>Head</header>' + BANNER, 'Consent settings\n'),
    (TRACKED + AD.replace("Vendor message", "Enable JavaScript to see this ad"), CATALOG),
    (TRACKED + BANNER.replace("Consent settings", "Enable JavaScript"), CATALOG),
    (TRACKED + '<p hidden>Enable JavaScript</p>', CATALOG),
    (TRACKED + '<div hidden><noscript>Enable JavaScript</noscript></div>', CATALOG),
    (SHOP + BANNER.replace("Consent settings", "Please enable cookies"), CATALOG),
    (SHOP + '<p hidden>Please enable cookies</p>', CATALOG),
    *[('<p>New</p>' + BANNER.replace('<p>Consent settings</p>', f'<div role="{role}">Buy £42</div>'),
       'New\n\nBuy £42\n') for role in (" main ", "MAIN", "main region")],
], ids=["vendor", "schema", "shopping", "nested-main", "nested-product", "only-content", "nav", "header",
        "ad-js", "banner-js", "hidden-js", "hidden-noscript", "banner-cookies", "hidden-cookies",
        "main-spaces", "main-upper", "main-tokens"])
def test_url_removes_explicit_noise_but_keeps_storefront_fields(monkeypatch, html, expected):
    # GIVEN a complete page including legitimate promotions, prices and dialogs
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    assert calls == [], "acquisition must begin without a request"
    # WHEN rendering the static URL
    code, receipt, markdown = rendering_result(htmlurl._run_url(PAGE, body_only=True))
    # THEN cleanup never filters content by ordinary words or broad class names
    assert (code, receipt["acquisition"]["capture_status"], markdown, calls) == (
        0, "static", expected, [PAGE],
    ), "keep the useful page in source order without extra requests"


def test_consent_banner_cannot_prevent_automatic_catalog_rendering(monkeypatch):
    # GIVEN an empty app with enough dialog text to mask the shell
    app = '<main id="app"></main><script>document.getElementById("app").textContent="Weekly catalog"</script>'
    banner = BANNER.replace("Consent settings", "z" * 240)
    html = app + banner
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(html)}, '<main>Weekly catalog</main>' + banner)
    assert events == [], "the runtime must not have started before conversion"
    # WHEN auto chooses whether to render the page
    code, receipt, markdown = rendering_result(htmlurl._run_url(PAGE, render_js="auto", body_only=True))
    # THEN the original source reaches JS once and the visible result excludes the dialog
    assert (code, receipt["acquisition"]["capture_status"], markdown, events) == (
        0, "settled", "Weekly catalog\n", ["runtime", PAGE, ("render", html, PAGE)],
    ), "consent text must not replace the catalog"


def test_noise_markers_in_a_frameset_preserve_the_snapshot():
    # GIVEN a frameset without a readable body
    html = '<frameset itemscope itemtype="https://schema.org/WPAdBlock"></frameset>'
    assert html.count("<frameset") == 1, "the only source element is a frameset"
    # WHEN a slot marker is present outside the body
    snapshot = htmlurl._snapshot(html, PAGE)
    # THEN cleanup leaves the parser's normalized frameset intact
    assert snapshot == (
        b'<html><head></head><frameset itemscope="" itemtype="https://schema.org/WPAdBlock"></frameset></html>',
        PAGE,
    ), "an absent body must not abort snapshot capture"
