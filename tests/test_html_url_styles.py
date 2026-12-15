"""Stylesheet selection and source order for URL visibility."""

import pytest

from brewdoc import _urlcss, htmltext, htmlurl
from inspection_contract import rendering_result
from test_html import supported_html
from test_html_url import PAGE, page_hop, serve


pytestmark = supported_html
LINK = '<link rel="StyleSheet" href="cards.css">'
SHOW = '<style>.price{display:block}</style>'
HIDE = '<style>.price{display:none}</style>'
SHOP = '<main class="cards sale"><p id="item" class="price small">€15</p></main>'


@pytest.mark.parametrize("head, css, hrefs, expected", [
    (SHOW + LINK, ".price{display:none}", ["cards.css"], (True, True)),
    (LINK + SHOW, ".price{display:none}", ["cards.css"], (True, False)),
    (LINK + SHOW + LINK, ".price{display:none}", ["cards.css", "cards.css"], (True, True)),
    (LINK + SHOW, ".price{display:none!important}", ["cards.css"], (True, True)),
    (LINK + HIDE, "#item{display:block}", ["cards.css"], (True, False)),
    (LINK, '@charset "UTF-8"; .price{display:none}', ["cards.css"], (True, True)),
    (LINK + '<link rel="stylesheet" href="missing.css">', ".price{display:none}",
     ["cards.css", "missing.css"], (False, False)),
    (HIDE + LINK, "@import 'more.css'; .price{display:block}", ["cards.css"], (False, True)),
    ('<link rel="alternate stylesheet" href="cards.css"><link rel="stylesheet" disabled href="off.css">'
     '<link rel="stylesheet" media="print" href="print.css"><link rel="preload" href="preview.css">',
     ".price{display:none}", [], (True, False)),
    ('<link rel="stylesheet" media="(min-width:1024px)" href="cards.css">',
     ".price{display:none}", ["cards.css"], (True, True)),
    ('<link rel="stylesheet" media="(orientation:portrait)" href="cards.css">',
     ".price{display:none}", None, (False, False)),
], ids=["external-last", "embedded-last", "repeat", "important", "specificity", "charset", "unavailable",
        "import", "inactive", "viewport", "unknown-media"])
def test_linked_rules_share_one_cascade_in_document_order(head, css, hrefs, expected):
    # GIVEN styles interleaved with links, including repeated URLs
    parser = htmltext.LexborHTMLParser(head + SHOP)
    assert _urlcss.stylesheet_hrefs(parser) == hrefs, "only active sheets must be requested in source order"
    # WHEN applying the acquired styles to the same content
    complete = _urlcss.apply_display(parser, {"cards.css": css}.get)
    # THEN missing or ambiguous external rules never cause a partial cascade
    assert (complete, htmltext._hidden(parser.css_first("#item"))) == expected, "display winner must match source order"


@pytest.mark.parametrize("css, hidden", [
    ('body{font-family:"Open Sans"}.cards.sale > p.price.small{display:none}', True),
    ('.cards .price{display:none}.price{display:block}', True),
    ('#item{display:block}.cards .price.small{display:none}', False),
    ('.price::after{content:"} .price{display:none}"}', False),
    ('.price{display:none}.cards:hover .price{display:block}', False),
    ('.cards/**/.price{display:none}', False),
    ('.cards /**/ .price{display:none}', True),
    ('.price{display:no/**/ne}', False),
], ids=["quoted-font", "descendant", "id-over-classes", "string", "uncertain",
        "compound-comment", "descendant-comment", "split-value"])
def test_storefront_selectors_preserve_visible_prices_when_ambiguous(css, hidden):
    # GIVEN quoted declarations and compound selectors on product cards
    parser = htmltext.LexborHTMLParser(f"<style>{css}</style>" + SHOP)
    price = parser.css_first("#item")
    assert price.text() == "€15", "the product must have an independently readable price"
    # WHEN resolving embedded styles
    _urlcss.apply_display(parser)
    # THEN only a supported winning display declaration can suppress the price
    assert htmltext._hidden(price) == hidden, "a CSS string or uncertain selector cannot hide a price"


@pytest.mark.parametrize("inline, hidden", [
    ("display:none/**/", True),
    ("display:none /*note*/ !important", True),
    ("display:none;display:block/**/", False),
    ("display:none!important;display:block/**/!important", False),
], ids=["hidden", "hidden-important", "visible", "visible-important"])
def test_commented_inline_winner_survives_snapshot_serialization(inline, hidden):
    # GIVEN a linked stylesheet competing with a comment-bearing inline declaration
    parser = htmltext.LexborHTMLParser(LINK + f'<p class="price" style="{inline}">€15</p>')
    assert parser.css_first("p").attributes["style"] == inline, "inline CSS must reach the cascade unchanged"
    # WHEN rendering the frozen HTML with the standard inline-only visibility check
    _urlcss.apply_display(parser, {"cards.css": ".price{display:none}"}.get)
    snapshot = htmltext.LexborHTMLParser(parser.html)
    # THEN the original cascade winner determines visibility
    assert htmltext._hidden(snapshot.css_first("p")) == hidden, "comments must not reverse the winning display value"


@pytest.mark.parametrize("inline, expected", [
    ("display:none;display:/**/block", "Table\n\n£22\n"),
    ("display:none/**/", "Table\n"),
    ("display:none!important;display:/**/block!important", "Table\n\n£22\n"),
    ("display:none/**/!important;display:block", "Table\n"),
    ("visibility:hidden/**/", "Table\n"),
    ("visibility:hidden;visibility:/**/visible", "Table\n\n£22\n"),
], ids=["visible", "hidden", "visible-important", "hidden-important", "visibility-hidden", "visibility-visible"])
def test_inline_comments_do_not_require_a_matching_stylesheet(monkeypatch, inline, expected):
    # GIVEN a price with only inline CSS
    html = f'<main><p>Table</p><p class="price" style="{inline}">£22</p></main>'
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    assert calls == [], "HTML must not be requested before conversion"
    # WHEN rendering a static URL
    code, _, body = rendering_result(htmlurl._run_url(PAGE, body_only=True))
    # THEN the inline cascade alone determines the visible price
    assert (code, calls, body) == (0, [PAGE], expected), "comments must not mask a winning display or visibility value"


@pytest.mark.parametrize("scripting, hrefs, hidden", [
    (False, ["cards.css", "extra.css"], [True, True]),
    (True, ["extra.css"], [False, True]),
], ids=["static", "scripted"])
def test_noscript_styles_follow_the_rendered_page_mode(scripting, hrefs, hidden):
    # GIVEN both linked and embedded hiding rules inside fallback content
    html = '<body><noscript><div>' + LINK + HIDE + '</div></noscript>' + LINK.replace("cards", "extra")
    parser = htmltext.LexborHTMLParser(html + SHOP + '<p class="extra">Extra</p>')
    assert _urlcss.stylesheet_hrefs(parser, scripting=scripting) == hrefs, "fetch only applicable styles"
    # WHEN applying the same cached rules in each mode
    sheets = {"cards.css": ".price{display:none}", "extra.css": ".extra{display:none}"}
    complete = _urlcss.apply_display(parser, sheets.get, scripting=scripting)
    # THEN the ordinary stylesheet remains active and a scripting page ignores both fallback styles
    assert (complete, [htmltext._hidden(node) for node in parser.css("p")]) == (True, hidden), "honor noscript scope"
