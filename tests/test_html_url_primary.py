import pytest

from brewdoc import htmlurl, service
from inspection_contract import rendering_result
from test_html_js_content import native_supported
from test_html_timeout import URL
from test_html_url import ok, page_hop, serve, sha256


pytestmark = native_supported
BOOT = "https://fixture.test/boot.js"
CATALOG = "<main><p>Pear 8 EUR</p></main>"
WRITE = '<script>document.getElementById("rows").textContent="Station 9"</script>'
ARTICLE = ('<article><p id="catalog">{}</p><header><h1>Salem</h1></header>'
           '<section hidden><h2>About</h2></section></article><footer>About</footer>')
GUIDE = ("<main><article><h1>Browser settings</h1><p>How to enable JavaScript in your browser</p>"
         "<p>Open Settings and select Site permissions.</p></article></main>")
ANALYTICS = "<script>window.analytics=[]</script>"
PRELOAD_MOUNT = "<app-root></app-root>" + "".join(
    f'<link rel="modulepreload" href="/chunk-{i}.js">' for i in range(3)
)
FILL = "document.querySelector('app-root').textContent='Trip 7';"
FAIL = "throw new Error('Unsupported')"
FALLBACK = "initial_html_content_fallback"


@pytest.mark.parametrize("mode,script,status", [
    ("auto", ANALYTICS, "static"),
    ("auto", '<script type="application/json">{}</script>', "static"),
    (False, '<script type="application/json">{}</script>', "static"),
    ("always", ANALYTICS, "settled"),
], ids=["analytics", "inert", "static", "forced"])
def test_javascript_instructions_in_a_complete_article_are_not_a_shell(monkeypatch, mode, script, status):
    # GIVEN a complete guide whose script never supplies article content
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(GUIDE + script)})
    assert GUIDE.count("enable JavaScript") == 1, "the only mention must belong to the guide"
    # WHEN classifying the article before and after any requested script execution
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js=mode, body_only=True))
    # THEN the heading and both instructional paragraphs survive
    assert (code, receipt["acquisition"]["capture_status"], calls, markdown) == (
        0, status, [URL], "### Browser settings\n\nHow to enable JavaScript in your browser\n\n"
        "Open Settings and select Site permissions.\n",
    ), "instructional prose must not trigger JavaScript or suppress the article"


@pytest.mark.parametrize("notice,stage,challenge", [
    ("<p>Enable JavaScript</p>", "javascript_required", None),
    ("<noscript>Enable JavaScript</noscript>", "javascript_required", None),
    ("<p>Please enable cookies</p>", "challenge", "generic"),
], ids=["visible", "noscript", "challenge"])
def test_instructions_do_not_override_separate_notices(monkeypatch, notice, stage, challenge):
    # GIVEN an independent notice outside the guide
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(GUIDE + notice + ANALYTICS)})
    assert calls == [], "classification must start before acquisition"
    # WHEN the notice remains unresolved
    code, receipt, markdown = htmlurl._run_url(URL, render_js="auto", body_only=True)
    acquisition = receipt["acquisition"]
    # THEN genuine notices and challenges still prevent publication
    assert (code, acquisition["refusal_stage"], acquisition["challenge"], calls, markdown) == (
        1, stage, challenge, [URL], "",
    ), "article text cannot override an independent refusal"


@pytest.mark.parametrize("body,attrs,status,requests,text", [
    ("<nav>Home</nav><main></main>", "defer", "settled", [URL, BOOT], "Station 9\n"),
    ("<app-root></app-root>", "type=module", "settled", [URL, BOOT], "Station 9\n"),
    (PRELOAD_MOUNT, "type=module", "settled", [URL, BOOT], "Station 9\n"),
    (CATALOG + PRELOAD_MOUNT, "type=module", "static", [URL], "Pear 8 EUR\n"),
    ('<div id="catalog"></div>', "", "settled", [URL, BOOT], "Station 9\n"),
    (ARTICLE.format("Loading <!-- -->Salem<!-- -->…"), "type=module", "settled", [URL, BOOT],
     "Station 9\n\n### Salem\n"),
    (ARTICLE.format("Guide to loading Salem."), "type=module", "static", [URL],
     "Guide to loading Salem.\n\n### Salem\n"),
    (CATALOG + '<aside id="app"></aside>', "defer", "static", [URL], "Pear 8 EUR\n"),
    (CATALOG + '<aside id="root"></aside>', "type=application/json", "static", [URL], "Pear 8 EUR\n"),
    (CATALOG + "<app-root></app-root>", "type=module", "static", [URL], "Pear 8 EUR\n"),
], ids=["nav", "custom", "preload", "preload-complete",
        "identified-div", "named-external", "published", "widget", "inert", "complete"])
def test_auto_starts_external_scripts_for_missing_primary_content(monkeypatch, body, attrs, status, requests, text):
    # GIVEN one possible startup script and no other resources
    html = f'<html><body>{body}<script {attrs} src="/boot.js"></script></body></html>'
    script = b'document.querySelector("main,app-root,#catalog").textContent="Station 9"'
    calls = serve(htmlurl, monkeypatch, {
        URL: page_hop(html), BOOT: ok((("Content-Type", "text/javascript"),), script),
    })
    assert calls == [], "script selection must start without prior requests"
    # WHEN Auto evaluates the initial response
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN a peripheral widget cannot invalidate a complete main
    assert (code, receipt["acquisition"]["capture_status"], calls, markdown) == (
        0, status, requests, text,
    ), "only a missing primary record warrants the script request"


@pytest.mark.parametrize("attrs,reason", [
    ("async type=module", "URL page has no readable text without its scripts"),
    ("type=application/json", "URL page has no readable text"),
], ids=["async-module", "inert"])
def test_auto_refuses_an_empty_page_whose_script_is_no_startup_evidence(monkeypatch, attrs, reason):
    # GIVEN an empty mount beside a script that Auto does not take for its startup
    html = f'<html><body>{PRELOAD_MOUNT}<script {attrs} src="/boot.js"></script></body></html>'
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(html)})
    assert calls == [], "script selection must start without prior requests"
    # WHEN Auto evaluates the response
    code, receipt, markdown = htmlurl._run_url(URL, render_js="auto")
    # THEN no script runs and the empty page is no result
    assert (code, receipt["reason"], receipt["acquisition"]["refusal_stage"], calls, markdown) == (
        1, reason, "no_readable_text", [URL], "",
    ), "an empty page must refuse and name scripts only when they could add text"


@pytest.mark.parametrize("initial,script,status,kind,errors,text", [
    ("", FAIL, "partial", FALLBACK, ["unhandled_promise_rejection", FALLBACK],
     "Javascript must be enabled. [Feed](https://fixture.test/feed)\n"),
    ("", FILL, "settled", "javascript_dom", [], "Trip 7\n"),
    ("", FILL + FAIL, "partial", "javascript_dom", ["unhandled_promise_rejection"], "Trip 7\n"),
    ('<a href="/old">Help</a>', "document.querySelector('a').href='/new';" + FAIL,
     "partial", "javascript_dom", ["unhandled_promise_rejection"], "[Help](https://fixture.test/new)\n"),
    ('<img alt="Map">', "document.querySelector('img').alt='Status';" + FAIL,
     "partial", "javascript_dom", ["unhandled_promise_rejection"], "Status\n"),
    ("<table><tr><th>SKU</th><th>USD</th><th>EUR</th></tr><tr><td>Pear</td><td>8</td></tr></table>",
     "document.querySelector('td').setAttribute('colspan','2');" + FAIL,
     "partial", "javascript_dom", ["unhandled_promise_rejection"],
     "| SKU | USD | EUR |\n| --- | --- | --- |\n| Pear |  | 8 |\n"),
], ids=["failed", "filled", "filled-then-failed", "updated-link", "updated-image", "updated-span"])
def test_auto_preserves_noscript_link_only_after_failed_startup(monkeypatch, initial, script, status, kind, errors, text):
    # GIVEN an alternative feed for a page that needs a module to populate its mount
    html = (f'<html><body>{initial}<app-root></app-root>'
            '<noscript>Javascript must be enabled. <a href="/feed">Feed</a></noscript>'
            '<script type="module" src="/boot.js"></script></body></html>')
    calls = serve(htmlurl, monkeypatch, {
        URL: page_hop(html), BOOT: ok((("Content-Type", "text/javascript"),), script.encode()),
    })
    assert html.count("/feed") == 1, "the only feed link must belong to noscript"
    # WHEN rendering attempts the startup module once
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    acquisition = receipt["acquisition"]
    # THEN a failure after a useful update must not restore stale content
    assert (code, acquisition["capture_status"], acquisition["snapshot"]["kind"],
            [error["category"] for error in acquisition["errors"]], markdown, calls) == (
        0, status, kind, errors, text, [URL, BOOT],
    ), "select a single labelled snapshot and preserve the original startup failure"


def test_auto_startup_hint_does_not_suppress_a_challenge_host(monkeypatch):
    # GIVEN an empty mount beside a script from a known challenge host
    script = "https://js.hcaptcha.com/1/api.js"
    html = f'<html><body><app-root></app-root><script type="module" src="{script}"></script></body></html>'
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(html)})
    assert calls == [], "the challenge resource must start unrequested"
    # WHEN Auto sees a possible external bootstrap
    code, receipt, markdown = htmlurl._run_url(URL, render_js="auto")
    acquisition = receipt["acquisition"]
    # THEN a startup hint alone cannot waive a challenge
    assert (code, acquisition["capture_status"], acquisition["refusal_stage"], acquisition["challenge"],
            markdown, calls) == (
        1, "refused", "challenge", "hcaptcha", "", [URL],
    ), "a custom element must not weaken the existing challenge checks"


@pytest.mark.parametrize("body,status,text", [
    ("<nav>" + "Home " * 210 + '</nav><main><p id="rows"></p></main>', "settled", "Station 9\n"),
    ('<main><p id="rows">Loading…</p></main>', "settled", "Station 9\n"),
    ('<article><p id="rows">Loading <!-- -->Salem<!-- -->…</p><h1>Salem</h1></article>',
     "settled", "Station 9\n\n### Salem\n"),
    ('<article><p id="rows">Guide to loading Salem.</p><h1>Salem</h1></article>',
     "static", "Guide to loading Salem.\n\n### Salem\n"),
], ids=["long-nav", "loading", "named-loading", "prose"])
def test_auto_replaces_only_empty_or_loading_targets(monkeypatch, body, status, text):
    # GIVEN a literal write into a primary section
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(f"<html><body>{body}{WRITE}</body></html>")})
    assert body.count('id="rows"') == 1, "the selector must identify exactly one target"
    # WHEN Auto chooses whether to execute the write
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN navigation length and ordinary prose cannot substitute for readiness
    assert (code, receipt["acquisition"]["capture_status"], calls, markdown) == (
        0, status, [URL], text,
    ), "preserve real prose and replace a corroborated loading state"


@pytest.mark.parametrize("widget", [
    '<button>Bookmark<span id="rows"></span></button>'
    '<script>setTimeout(()=>document.getElementById("rows").textContent="1",850)</script>',
    '<aside id="app"></aside>' + ANALYTICS,
], ids=["badge", "analytics"])
def test_auto_ignores_optional_widget_on_complete_page(monkeypatch, widget):
    # GIVEN a complete main and unrelated executable content
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(CATALOG + widget)})
    assert calls == [], "no resources should be loaded during setup"
    # WHEN Auto inspects the extra script
    code, receipt, _ = htmlurl._run_url(URL, render_js="auto")
    # THEN neither a badge nor analytics warrants rendering
    assert (code, receipt["acquisition"]["capture_status"], calls) == (
        0, "static", [URL],
    ), "an unrelated widget must not activate JavaScript"


def test_rendered_captcha_path_refuses_without_replacing_http_identity(monkeypatch, tmp_path):
    # GIVEN a catalog that navigates to a challenge without another HTTP request
    script = ('<script>history.replaceState(null,"","/showcaptcha");'
              'document.querySelector("main").textContent="Challenge"</script>')
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(CATALOG + script)})
    output = tmp_path / "catalog.md"
    output.write_bytes(b"previous")
    assert output.read_bytes() == b"previous", "the destination must start with an independent document"
    # WHEN rendering reaches the exact challenge path
    code, receipt, markdown = htmlurl._run_url(URL, out=output, render_js="always")
    acquisition = receipt["acquisition"]
    # THEN refuse the rendered document but preserve the HTTP destination
    assert (code, acquisition["capture_status"], acquisition["refusal_stage"], acquisition["challenge"],
            acquisition["final_url"], markdown, output.read_bytes(), calls) == (
        1, "refused", "challenge", "yandex-smartcaptcha", URL, "", b"previous", [URL],
    ), "a same-document challenge must not replace the catalog on disk"


@pytest.mark.parametrize("route,redacted", [
    ("?next=/showcaptcha", "?next=[redacted]"),
    ("#/showcaptcha", "#[redacted]"),
], ids=["query", "fragment"])
def test_rendered_captcha_mention_outside_path_keeps_catalog(monkeypatch, route, redacted):
    # GIVEN a history change that preserves the catalog path
    script = f'<script>history.replaceState(null,"","{route}")</script>'
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(CATALOG + script)})
    assert calls == [], "the catalog must start unrequested"
    # WHEN a query or fragment refers to a captcha
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="always", body_only=True))
    acquisition = receipt["acquisition"]
    # THEN the route has changed without navigating to a challenge
    assert (code, acquisition["capture_status"], acquisition["final_url"], acquisition["effective_base_url"],
            markdown, calls) == (
        0, "settled", URL, URL + redacted, "Pear 8 EUR\n", [URL],
    ), "only the route path can identify the challenge"


@pytest.mark.parametrize("wrapper", ["{}", "<html><head></head><body>{}</body></html>"], ids=["fragment", "document"])
def test_rendered_login_prevents_restoring_or_publishing_old_content(monkeypatch, tmp_path, wrapper):
    # GIVEN a readable catalog that becomes a sign-in form during startup
    script = ('<script>document.title="Sign in";'
              'document.body.innerHTML="<form><input type=password></form>"</script>')
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(wrapper.format(CATALOG + script))})
    output = tmp_path / "catalog.md"
    output.write_bytes(b"previous")
    assert output.read_bytes() == b"previous", "the destination must start with an independent document"
    # WHEN rendering encounters a login after the initial page check
    code, receipt, markdown = htmlurl._run_url(URL, out=output, render_js="always")
    acquisition = receipt["acquisition"]
    # THEN a hard refusal takes precedence over any recoverable catalog snapshot
    assert (code, acquisition["capture_status"], acquisition["refusal_stage"], acquisition["challenge"],
            markdown, output.read_bytes(), calls) == (
        1, "refused", "challenge", "login", "", b"previous", [URL],
    ), "an omitted document wrapper must not change login handling or overwrite the destination"


@pytest.mark.parametrize("replacement", ["", "Loading…"], ids=["empty", "loading"])
def test_rendered_primary_collapse_selects_one_partial_original_snapshot(monkeypatch, replacement):
    # GIVEN an original record that disappears during same-route startup
    script = f'<script>document.querySelector("main").textContent="{replacement}"</script>'
    html = f"<html><head></head><body>{CATALOG}{script}</body></html>"
    original = html.encode()
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(html)})
    assert htmlurl._snapshot(html, URL) == (original, URL), "the original must already be canonical"
    # WHEN the worker settles without replacement content
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="always", body_only=True))
    acquisition = receipt["acquisition"]
    # THEN the receipt identifies the exact original bytes and explains their selection
    category = "initial_html_content_fallback"
    snapshot = {"kind": category, "bytes": len(original), "sha256": sha256(original)}
    assert (code, acquisition["capture_status"], acquisition["snapshot"], acquisition["errors"], markdown, calls) == (
        0, "partial", snapshot, [{"category": category, "resource_url": None}], "Pear 8 EUR\n", [URL],
    ), "restore only the original document without a refetch or a second version"


@pytest.mark.parametrize("replacement", ["Pear 9 EUR", "No longer available"], ids=["updated", "withdrawn"])
def test_rendered_replacement_supersedes_original_record(monkeypatch, replacement):
    # GIVEN a catalog with a superseded price
    script = f'<script>document.querySelector("main").textContent="{replacement}"</script>'
    html = f"<html><body>{CATALOG}{script}</body></html>"
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(html)})
    assert html.count("Pear 8 EUR") == 1, "the initial catalog must contain the old price"
    # WHEN startup replaces the catalog with a new price or withdrawal
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="always", body_only=True))
    acquisition = receipt["acquisition"]
    # THEN neither old text nor a fallback warning survives
    assert (code, acquisition["capture_status"], acquisition["snapshot"]["kind"], markdown, calls) == (
        0, "settled", "javascript_dom", replacement + "\n", [URL],
    ), "never restore a superseded record"


WITHDRAWN = (1, "refused", None, "")


@pytest.mark.parametrize("initial,script,expected", [
    ("Seat 8 EUR", """document.querySelector('main').innerHTML='<img alt="Sold out">'""",
     (0, "settled", "javascript_dom", "Sold out\n")),
    ("Seat 8 EUR", """document.body.innerHTML='<main></main><input type="button" value="Sold out">'""", WITHDRAWN),
    ("<p>Seat 8 EUR</p>", "document.querySelector('p').hidden=true", WITHDRAWN),
    ("<p>Seat 8 EUR</p>", "document.querySelector('p').style.display='none'", WITHDRAWN),
    ("<p>Seat 8 EUR</p>", "document.querySelector('p').setAttribute('aria-hidden','true')", WITHDRAWN),
], ids=["image", "button-outside-main", "hidden", "display", "aria"])
def test_withdrawn_offer_prevents_stale_price_fallback(monkeypatch, initial, script, expected):
    # GIVEN a price that a script explicitly hides or replaces with an image
    html = f"<main>{initial}</main><script>{script}</script>"
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(html)})
    assert html.count("Seat 8 EUR") == 1, "the only price must belong to the initial page"
    # WHEN rendering removes the last text node
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="always", body_only=True))
    acquisition = receipt["acquisition"]
    # THEN the final state supersedes the earlier price, and a page left without text refuses
    assert ((code, acquisition["capture_status"], acquisition["snapshot"]["kind"], markdown), calls) == (
        expected, [URL]), "an explicit withdrawal must not restore a superseded offer"


@pytest.mark.parametrize("mutation", ['.href="other/"', '.setAttribute("href","other/")'], ids=["property", "attribute"])
def test_changed_document_base_prevents_stale_offer_recovery(monkeypatch, mutation):
    # GIVEN an offer with an explicit base that startup changes before clearing the price
    html = ('<html><head><base href="original/"></head><body><main>Seat 8 EUR</main>'
            f'<script>document.querySelector("base"){mutation};document.querySelector("main").textContent="";'
            '</script></body></html>')
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(html)})
    assert html.count("Seat 8 EUR") == 1, "the only price must belong to the initial page"
    # WHEN rendering leaves an empty main under a different document base
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="always", body_only=True))
    acquisition = receipt["acquisition"]
    # THEN a matching HTTP location alone cannot justify restoring the price
    assert (code, receipt["reason"], acquisition["snapshot"]["kind"], markdown, calls) == (
        1, "URL page has no readable text", None, "", [URL],
    ), "a base change must prevent restoring a stale offer"


@pytest.mark.parametrize("replacement", ["Gone", ""], ids=["updated", "empty"])
def test_unsupported_rendered_base_refuses_even_after_primary_collapse(monkeypatch, tmp_path, replacement):
    # GIVEN a readable offer and a script that changes the document base
    script = (f'document.querySelector("main").textContent="{replacement}";'
              'const base=document.createElement("base");'
              'base.setAttribute("href","ftp://test.test/");document.head.appendChild(base)')
    html = f"<html><head></head><body>{CATALOG}<script>{script}</script></body></html>"
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(html)})
    output = tmp_path / "offer.md"
    output.write_bytes(b"previous")
    assert output.read_bytes() == b"previous", "the destination must start with an independent document"
    # WHEN rendering establishes an unsupported base
    code, receipt, markdown = htmlurl._run_url(URL, out=output, render_js="always")
    acquisition = receipt["acquisition"]
    # THEN a snapshot refusal must take precedence over restoring the offer
    assert (code, acquisition["capture_status"], acquisition["refusal_stage"], acquisition["snapshot"],
            markdown, output.read_bytes(), calls) == (
        1, "refused", "snapshot", {"kind": None, "bytes": None, "sha256": None}, "", b"previous", [URL],
    ), "an empty main must not bypass the rendered base policy or overwrite the destination"


@pytest.mark.parametrize("notice", ["Please enable JavaScript.", "Javascript must be enabled to view this map."])
def test_scripted_replacement_excludes_inactive_noscript(monkeypatch, notice):
    # GIVEN a fallback notice and a short complete replacement
    html = (f'<html><body><noscript>{notice}</noscript><main id="root"></main>'
            '<script>document.getElementById("root").textContent="Bus 5"</script></body></html>')
    calls = serve(htmlurl, monkeypatch, {URL: page_hop(html)})
    assert html.count(notice) == 1, "the inactive notice must occur only in noscript"
    # WHEN the script fills the previously empty application
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN the fallback cannot invalidate or accompany the replacement
    assert (code, receipt["acquisition"]["capture_status"], markdown, calls) == (
        0, "settled", "Bus 5\n", [URL],
    ), "show only the content of the running application"


@pytest.mark.parametrize("mode,kind,expected", [
    (False, "static_html", "Before\n\nMore **items**\n\nAfter\n\nExtra\n\nHidden 14\n\n"
                           "Open\n\nShown 8\n\nNested\n\nHidden 22\n\nHidden 35\n"),
    ("always", "javascript_dom", "More **items**\n\nOpen\n\nShown 8\n\nNested\n"),
], ids=["static", "scripted"])
def test_only_scripted_snapshots_collapse_closed_details(monkeypatch, mode, kind, expected):
    # GIVEN closed disclosures with duplicate, nested and absent summaries inside a page
    html = ('<main><details>Before<summary>More <b>items</b></summary>After<summary>Extra</summary>'
            '<p>Hidden 14</p></details><details open="false"><summary>Open</summary><p>Shown 8</p>'
            '<details><summary>Nested</summary><p>Hidden 22</p></details></details>'
            '<details><p>Hidden 35</p></details></main>')
    calls, reports, inspect = serve(htmlurl, monkeypatch, {URL: page_hop(html)}), [], service._inspect_document

    def inspected(*args, **options):
        """Keep the report, because --url cannot save one."""
        result = inspect(*args, **options)
        reports.append(result[0])
        return result

    monkeypatch.setattr(service, "_inspect_document", inspected)
    assert html.count("<details") == 4, "one disclosure is open by attribute presence"
    # WHEN rendering the same markup with and without a browser DOM
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js=mode, body_only=True))
    # THEN inspection keeps source and DOM text independently of visible disclosure state
    texts = [item["text"] for item in reports[-1]["findings"]]
    evidence = tuple(map(texts.count, ("Hidden 14", "Hidden 22", "Hidden 35")))
    assert (code, receipt["acquisition"]["snapshot"]["kind"], markdown, evidence, calls) == (
        0, kind, expected, (2, 2, 2), [URL],
    ), "keep only the first closed summary in scripted output and preserve every inspected record"
