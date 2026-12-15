"""First-party stylesheet acquisition stays explicit, bounded and independent of JS."""

import json

import pytest

from brewdoc import cli, htmlurl
from inspection_contract import rendering_result, rendering_stdout
from test_html_url import CLOUDFLARE, PAGE, Connection, Response, moved, ok, page_hop, scripted, serve


CSS = (("Content-Type", "text/css; charset=UTF-8"),)
SHEET = "https://example.com/catalog/styles.css"
LINK = '<link rel="stylesheet" href="/catalog/styles.css">'
SHOP = '<p>Table £22</p><p class="mobile">Table £22 mobile</p>'
RULE = b".mobile{display:none}"


@pytest.mark.parametrize("flags, requests, body", [
    ([], [PAGE], "Table £22\n\nTable £22 mobile\n"),
    (["--fetch-css"], [PAGE, SHEET, "https://example.com/assets/file.css"], "Table £22\n"),
])
def test_url_css_uses_final_base_and_one_guarded_get_per_sheet(monkeypatch, capsys, flags, requests, body):
    # GIVEN duplicate stylesheet references around an override
    html = ('<base href="/catalog/"><link rel="StyleSheet" href="styles.css#first">'
            '<style>.mobile{display:block}</style>' + LINK + SHOP)
    calls = serve(htmlurl, monkeypatch, {
        PAGE: page_hop(html), SHEET: moved("/assets/file.css"),
        "https://example.com/assets/file.css": ok(CSS, RULE),
    })
    assert calls == [], "acquisition must be deferred until explicit CLI invocation"
    # WHEN rendering with or without first-party stylesheet acquisition
    code = cli.main(["--url", PAGE, "--body-only", *flags])
    line, _, markdown = rendering_stdout(capsys.readouterr().out).partition("\n")
    acquisition = json.loads(line)["acquisition"]
    # THEN repeated references retain their own cascade positions without another request
    assert (code, calls, acquisition["counts"]["requests"], acquisition["capture_status"], markdown) == (
        0, requests, len(requests), "static", body,
    ), "style acquisition must use the page base and keep original source order"


@pytest.mark.parametrize("sheet", [
    moved("https://third.example/app.css"), moved("http://example.com/styles.css"),
    ok((("Content-Type", "text/plain"),), RULE), ok(CSS, b"\xff"), ok(CSS, b" " * 65537),
    ok(CSS, b"@import '/never.css';" + RULE), page_hop("<script>bad()</script>"),
], ids=["foreign", "downgrade", "mime", "encoding", "oversize", "import", "markup"])
def test_unavailable_styles_keep_original_fields_without_following_nested_urls(monkeypatch, sheet):
    # GIVEN one usable sheet followed by an unavailable override
    url = "https://example.com/more.css?key=private"
    html = LINK + f'<link rel="stylesheet" href="{url}">' + SHOP
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html), SHEET: ok(CSS, RULE), url: sheet})
    assert calls == [], "no sheet may precede the document"
    # WHEN the stylesheet set cannot be applied completely
    code, line, text = rendering_result(htmlurl._run_url(PAGE, fetch_css=True, body_only=True))
    acquisition = line["acquisition"]
    # THEN partial CSS cannot erase visible fields or expose private URLs
    assert (code, text, calls, acquisition["capture_status"], acquisition["errors"]) == (
        0, "Table £22\n\nTable £22 mobile\n", [PAGE, SHEET, url], "partial",
        [{"category": "stylesheet_unavailable", "resource_url": None}],
    ), "missing styles must preserve the baseline conversion and disclose the fallback"


def test_auto_reuses_styles_without_changing_script_input(monkeypatch):
    # GIVEN linked CSS hides a long placeholder inside an app
    html = LINK + '<div id="app"><p class="mobile">' + "x" * 250 + "</p></div><script>start()</script>"
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(html), SHEET: ok(CSS, RULE)}, LINK + SHOP)
    assert events == [], "the runtime must not run ahead of acquisition"
    # WHEN the external cascade affects both shell recognition and the final rendered page
    code, line, text = rendering_result(htmlurl._run_url(PAGE, render_js="auto", fetch_css=True, body_only=True))
    # THEN only the original HTML reaches JS and the parent fetches CSS exactly once
    assert (code, text, events, line["acquisition"]["capture_status"]) == (
        0, "Table £22\n", ["runtime", PAGE, SHEET, ("render", html, PAGE)], "settled",
    ), "the same stylesheet must drive shell detection and final content"


@pytest.mark.parametrize("html, status, code", [
    (LINK + CLOUDFLARE, "refused", 1),
    (LINK.replace("stylesheet", "alternate stylesheet") + SHOP, "static", 0),
    (LINK.replace("<link", "<link media=print") + SHOP, "static", 0),
    (LINK.replace("<link", "<link disabled") + SHOP, "static", 0),
    (LINK.replace("/catalog/", "//foreign.example/") + SHOP, "partial", 0),
    ('<base href="https://foreign.example/">' + LINK + SHOP, "partial", 0),
    (LINK * 2 + "".join(LINK.replace("styles.css", f"{i}.css") for i in range(4)) + SHOP, "partial", 0),
], ids=["challenge", "alternate", "print", "disabled", "foreign", "foreign-base", "too-many"])
def test_unavailable_or_inactive_sheet_sets_never_issue_network_requests(monkeypatch, html, status, code):
    # GIVEN only the page itself may be fetched
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    assert calls == [], "preflight requires the main page"
    # WHEN explicitly checking styles
    rc, line, _ = htmlurl._run_url(PAGE, fetch_css=True)
    # THEN a challenge or ineligible set cannot dispatch any ancillary request
    assert (rc, line["acquisition"]["capture_status"], calls) == (
        code, status, [PAGE],
    ), "validation must precede the first stylesheet request"


def test_stylesheet_redirect_bodies_share_budget_and_deadline(monkeypatch):
    # GIVEN only one decoded byte remains after the stylesheet redirect
    redirect = moved("/assets.css") | {"body": b"x" * 65535}
    responses = {PAGE: page_hop(LINK + SHOP), SHEET: redirect, "https://example.com/assets.css": ok(CSS, RULE)}
    calls = []

    def request(url, deadline, accept, *args, **kwargs):
        calls.append((url, deadline, accept, kwargs.get("limit")))
        return responses[url].copy()

    monkeypatch.setattr(htmlurl, "_request", request)
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 10.0)
    assert calls == [], "the transport must start idle"
    # WHEN a short page budget reduces the ancillary deadline
    code, line, text = rendering_result(htmlurl._run_url(PAGE, fetch_css=True, timeout=2, body_only=True))
    # THEN decoded bytes, wall time and request counts stay bounded through redirects
    assert (code, text, line["acquisition"]["counts"]["requests"], calls) == (
        0, "Table £22\n\nTable £22 mobile\n", 3, [
            (PAGE, 12.0, htmlurl._ACCEPT["html"], None),
            (SHEET, 10.5, "text/css", 65536), ("https://example.com/assets.css", 10.5, "text/css", 1),
        ],
    ), "redirects cannot renew the time or byte allowance"


def test_fetch_css_requires_url(monkeypatch, capsys):
    # GIVEN a local document cannot initiate a network request
    calls = serve(htmlurl, monkeypatch, {})
    assert calls == [], "the network must start idle"
    # WHEN requesting styles on a local document
    with pytest.raises(SystemExit) as exc:
        cli.main(["--fetch-css", "catalog.html"])
    # THEN usage fails before opening the input
    assert (exc.value.code, calls, capsys.readouterr().err.splitlines()[-1]) == (
        2, [], "brewdoc: error: --fetch-css requires --url",
    ), "stylesheet acquisition requires an explicit URL"


@pytest.mark.parametrize("value", ["false", 1])
def test_stylesheet_opt_in_requires_an_explicit_boolean(monkeypatch, value):
    # GIVEN a truthy value that does not represent explicit consent
    calls = serve(htmlurl, monkeypatch, {})
    assert calls == [], "options must be validated before the first request"
    # WHEN requesting acquisition with a non-boolean flag
    code, line, text = htmlurl._run_url(PAGE, fetch_css=value)
    # THEN no content or requests are permitted
    assert (code, line["reason"], text, calls) == (
        1, "fetch_css must be True or False", "", [],
    ), "stylesheet opt-in must be unambiguous"


ALIAS = SHEET.replace("styles.css", "alias.css")
LATER = SHEET.replace("styles.css", "later.css")


@pytest.mark.parametrize("links, resources, requests, status, expected", [
    (LINK.replace("/catalog/styles.css", "#top"), {}, [PAGE], "partial", "Table £22\n\nTable £22 mobile\n"),
    (LINK, {SHEET: moved(PAGE)}, [PAGE, SHEET], "partial", "Table £22\n\nTable £22 mobile\n"),
    (LINK, {SHEET: moved(SHEET)}, [PAGE, SHEET], "partial", "Table £22\n\nTable £22 mobile\n"),
    (LINK + LINK.replace("styles.css", "alias.css"), {SHEET: ok(CSS, RULE), ALIAS: moved(SHEET)},
     [PAGE, SHEET, ALIAS], "static", "Table £22\n"),
    (LINK + LINK.replace("styles.css", "alias.css") + LINK.replace("styles.css", "later.css"),
     {SHEET: ok(CSS, RULE), ALIAS: moved(SHEET), LATER: moved(ALIAS)},
     [PAGE, SHEET, ALIAS, LATER], "static", "Table £22\n"),
], ids=["fragment", "to-page", "loop", "alias", "alias-chain"])
def test_stylesheet_redirects_never_replay_a_request(monkeypatch, links, resources, requests, status, expected):
    # GIVEN a sheet references the document or a previously requested URL
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(links + SHOP), **resources})
    assert calls == [], "each page must begin with a fresh request cache"
    # WHEN following stylesheet links
    code, line, text = rendering_result(htmlurl._run_url(PAGE, fetch_css=True, body_only=True))
    # THEN only complete sheets are reusable and counters reflect actual requests
    acquisition = line["acquisition"]
    assert (code, text, calls, acquisition["counts"]["requests"], acquisition["capture_status"]) == (
        0, expected, requests, len(requests), status,
    ), "redirects and fragment references must not repeat a page or stylesheet request"


@pytest.mark.parametrize("page, hrefs, expected, status", [
    (PAGE, ["/café.css", "/caf%C3%A9.css"], ["/page", "/caf%C3%A9.css"], "static"),
    ("https://example.com/café", ["/caf%C3%A9"], ["/caf%C3%A9"], "partial"),
    (PAGE, ["/app.css?q=é", "/app.css?q=%C3%A9", "/app.css?q=B"],
     ["/page", "/app.css?q=%C3%A9", "/app.css?q=B"], "static"),
], ids=["sheet", "document", "query"])
def test_stylesheet_cache_matches_actual_request_targets(monkeypatch, page, hrefs, expected, status):
    # GIVEN the same wire resource appears in literal and percent-encoded forms
    html = "".join(f'<link rel="stylesheet" href="{href}">' for href in hrefs) + SHOP
    replies = iter([(html.encode(), (("Content-Type", "text/html"),)), *[(RULE, CSS)] * len(hrefs)])
    connections = []

    def connect(*args):
        response = Response(*next(replies))
        response.status = 200
        connections.append(Connection(response))
        return connections[-1]

    monkeypatch.setattr(htmlurl, "_resolve", lambda *args: ("93.184.216.34",))
    monkeypatch.setattr(htmlurl, "_connect", connect)
    assert connections == [], "no requests should precede acquisition"
    # WHEN rendering the page and its same-origin stylesheets
    code, line, _ = htmlurl._run_url(page, fetch_css=True, body_only=True)
    # THEN cache identity ignores spelling differences while preserving distinct query values
    acquisition = line["acquisition"]
    assert (code, [c.requests[0][1] for c in connections], acquisition["counts"]["requests"],
            acquisition["capture_status"], acquisition["final_url"]) == (
        0, expected, len(expected), status, page,
    ), "each wire target must be requested once without rewriting the reported document URL"


@pytest.mark.parametrize("mode", ["always", "auto"])
def test_rendered_pages_ignore_linked_noscript_styles(monkeypatch, mode):
    # GIVEN a fallback stylesheet whose display rule would hide one product
    fallback = "<body><noscript>" + LINK + "</noscript>"
    source = fallback + '<div id="app"></div><script>start()</script>'
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(source), SHEET: ok(CSS, RULE)}, fallback + SHOP)
    assert events == [], "no documents are loaded before rendering"
    # WHEN JS runs and produces both variants
    code, line, text = rendering_result(htmlurl._run_url(PAGE, render_js=mode, fetch_css=True, body_only=True))
    # THEN fallback-only resources are inactive
    assert (code, text, events, line["acquisition"]["capture_status"]) == (
        0, "Table £22\n\nTable £22 mobile\n", ["runtime", PAGE, ("render", source, PAGE)], "settled",
    ), "noscript stylesheet must remain inert in JS mode"
