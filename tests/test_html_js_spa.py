"""Verify short scripted pages against the installed URL worker."""

import pytest

from brewdoc import htmlurl
from inspection_contract import readable_markdown, rendering_result
from test_html_js_content import native_supported
from test_html_timeout import URL, _html_response
from test_html_url import HTML_TYPE, moved, ok, serve


pytestmark = native_supported


@pytest.mark.parametrize("snippet,status,text", [
    ('<main id="shop"></main><script type="module">document.getElementById("shop").innerHTML="<p>Catalog</p>"</script>',
     "settled", "Catalog"),
    ('<p id="stock"></p><script>document.getElementById("stock").textContent="8 units"</script>',
     "settled", "8 units"),
    ('<p id="stock"></p><script>document.getElementById("stock").textContent="" + 8</script>', "settled", "8"),
    ('<p id="stock"></p><script>document.getElementById("stock").textContent=""</script>', "refused", ""),
    ('<h1>Catalog</h1><p id="rows"></p><script>document.getElementById("rows").textContent=null;'
     'document.querySelector("h1").textContent="Wrong";</script>', "static", "### Catalog"),
    ('<h1>Catalog</h1><p id="rows"></p><script>document.getElementById("rows").textContent=""\n'
     'document.querySelector("h1").textContent="Wrong";</script>', "static", "### Catalog"),
    ('<span class="stock"></span><script type="module">document.querySelector(".stock").innerText="Ready"</script>',
     "settled", "Ready"),
    ('<p id="stock">Keep</p><script>document.getElementById("stock").textContent="Change"</script>',
     "static", "Keep"),
    ('<p id="stock"></p><script type="text/template">document.getElementById("stock").innerText="Change"</script>',
     "refused", ""),
    ('<p id="stock"></p><script>// document.getElementById("stock").textContent="Change"</script>',
     "refused", ""),
    ('<p id="stock"></p><script>document.getElementById("stock").textContent==="Change"</script>',
     "refused", ""),
    ('<main id="shop"> <!--placeholder--> </main><script type=module>'
     'document.getElementById("shop").textContent+="Modern";</script>', "settled", "Modern"),
    ('<main id="shop"><img src="/image"></main><script type=module>'
     'document.getElementById("shop").textContent+="Modern";</script>', "refused", ""),
    ('<main id="shop"></main><script nomodule>document.getElementById("shop").textContent+="Legacy";</script>',
     "refused", ""),
], ids=["module", "text", "coerce", "clear", "clear-null", "clear-newline", "module-inner-text",
        "filled", "inert", "comment", "comparison", "comment-placeholder", "element-placeholder", "legacy-only"])
def test_auto_recognizes_empty_inline_script_targets(monkeypatch, snippet, status, text):
    # GIVEN one inline script beside an ordinary container
    body = f'<html><body>{snippet}</body></html>'.encode()
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: _html_response(body, **options))
    assert body.count(b"<script") == 1, "the only script supplies the candidate write"
    # WHEN auto selects static or scripted rendering
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN only direct writes to unfilled visible containers run, and a page left empty refuses
    acquisition = receipt["acquisition"]
    assert (code, acquisition["capture_status"], acquisition["counts"]["requests"], markdown.strip()) == (
        int(status == "refused"), status, 1, text,
    ), "inline detection must preserve both the selected mode and visible content"


@pytest.mark.parametrize("legacy", [
    '<script nomodule>document.getElementById("shop").textContent+="Legacy";</script>',
    '<script nomodule src="/legacy.js"></script>',
], ids=["inline", "external"])
def test_module_capture_skips_legacy_fallback_before_fetch(monkeypatch, legacy):
    # GIVEN a module with a classic fallback for browsers lacking module support
    body = ('<main id="shop"></main><script type=module>document.getElementById("shop").textContent+="Modern";'
            '</script>' + legacy).encode()
    observed = serve(htmlurl, monkeypatch, {
        URL: ok((HTML_TYPE,), body),
        "https://fixture.test/legacy.js": ok((("Content-Type", "text/javascript"),),
                                             b'document.getElementById("shop").textContent+="Legacy"'),
    })
    assert observed == [], "script discovery must not start a request"
    # WHEN rendering with module support
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN neither legacy acquisition nor execution can duplicate content
    assert (code, receipt["acquisition"]["capture_status"], observed, markdown) == (
        0, "settled", [URL], "Modern\n",
    ), "nomodule fallback scripts must stay inert in the module-capable worker"


@pytest.mark.parametrize("attrs,script,expected", [
    ('type="module"', 'document.getElementById("shop").textContent=String(document.currentScript===null)', "true"),
    ('', 'Promise.resolve().then(()=>{document.getElementById("shop").textContent=String(document.currentScript===null)})',
     "true"),
    ('type="module"', 'try{document.write("<p>Leak</p>")}catch(e){document.getElementById("shop").textContent="Blocked"}',
     "Blocked"),
    ('', 'document.getElementById("shop").textContent=document.currentScript.localName', "script"),
], ids=["module", "microtask", "module-write", "classic"])
def test_current_script_is_available_only_during_synchronous_classic_code(monkeypatch, attrs, script, expected):
    # GIVEN a script whose output depends on the active classic script
    body = f'<html><body><main id="shop"></main><script {attrs}>{script}</script></body></html>'.encode()
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: _html_response(body, **options))
    assert body.count(b'<main id="shop"></main>') == 1, "the initial target must be empty"
    # WHEN rendering the module or classic script and draining its jobs
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN only synchronous classic code receives the element and buffered writer
    assert (code, receipt["acquisition"]["capture_status"], markdown.strip()) == (
        0, "settled", expected,
    ), "modules and deferred jobs must not inherit the active classic script"


@pytest.mark.parametrize("script,expected,callbacks", [
    ('out.textContent=[document.documentElement.clientWidth,window.innerWidth].join(",")', "1024,1024", 0),
    ('out.textContent=matchMedia("(min-width: 800px)").matches?"Desktop":"Mobile"', "Desktop", 0),
    ('const m=window.matchMedia("screen and (max-width: 480px)");const noop=()=>{};'
     'm.addListener(noop);m.removeListener(noop);const wide=m.matches;window.innerWidth=480;'
     'out.textContent=[wide,m.matches,matchMedia("all").matches,matchMedia("print").matches,'
     'matchMedia("(orientation: portrait)").matches].join(",")', "false,true,true,false,false", 0),
    ('if(!document.hidden && document.visibilityState==="visible")out.textContent="Visible"', "Visible", 0),
    ('const old=requestIdleCallback(()=>out.textContent="Stale");cancelIdleCallback(old);'
     'requestIdleCallback(d=>{if(!d.didTimeout && d.timeRemaining()>0)out.textContent+="Ready"})', "Ready", 1),
    ('window.addEventListener("hashchange",e=>out.textContent=[location.hash,e.oldURL,e.newURL,location.href].join(" "));'
     'location.hash="stock";location.hash="#stock"', f"\\#stock {URL} {URL}#stock {URL}#stock", 1),
    ('window.onhashchange=e=>out.textContent=new URL(e.newURL).hash;'
     'location.hash="blue sky";location.hash="#blue%20sky"', "\\#blue%20sky", 1),
], ids=["client-width", "width", "responsive", "visibility", "idle", "fragment", "fragment-space"])
def test_short_application_renders_content_after_browser_checks(monkeypatch, script, expected, callbacks):
    # GIVEN a shell with no visible fallback
    body = ('<html><body><div id="app"></div><script>const out=document.querySelector("#app");'
            + script + '</script></body></html>').encode()
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: _html_response(body, **options))
    assert body.count(b'<div id="app"></div>') == 1, "the initial app must be empty"
    # WHEN the bounded worker executes the page
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN the main request and any uncancelled callback produce a complete page
    acquisition = receipt["acquisition"]
    assert (code, acquisition["capture_status"], acquisition["counts"], markdown.strip()) == (
        0, "settled", {"requests": 1, "promise_jobs": 0, "timer_callbacks": callbacks}, expected,
    ), "browser checks must expose visible content within the existing request and timer budgets"


@pytest.mark.parametrize("attrs,initial,calls,code,expected", [
    ("defer", "", [URL, "https://fixture.test/catalog.js"], 0, "Catalog"),
    ('type="module"', "", [URL, "https://fixture.test/catalog.js"], 0, "Catalog"),
    ("defer", "Static", [URL], 0, "Static"),
    ("async", "", [URL], 1, ""),
    ('defer type="text/template"', "", [URL], 1, ""),
])
def test_auto_admits_deferred_bootstrap_only_for_an_empty_main(monkeypatch, attrs, initial, calls, code, expected):
    # GIVEN a single main landmark and an external application script
    source = f'<html><body><main>{initial}</main><script {attrs} src="/catalog.js"></script></body></html>'
    observed = serve(htmlurl, monkeypatch, {
        URL: ok((HTML_TYPE,), source.encode()),
        "https://fixture.test/catalog.js": ok((("Content-Type", "text/javascript"),),
                                              b'document.querySelector("main").textContent="Catalog"'),
    })
    assert observed == [], "script discovery must not precede the initial request"
    # WHEN rendering with automatic JavaScript
    result, _, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN only missing initial content warrants requesting the deferred script, and a page left empty refuses
    assert (result, observed, markdown.strip()) == (code, calls, expected), "bootstrap selection must remain conservative"


def test_global_mutation_observer_delivers_native_attribute_records(monkeypatch):
    # GIVEN a pending app observing an attribute change
    body = (b'<html><body><main id="app"></main><script>const item=document.querySelector("main");'
            b'const ob=new MutationObserver(records=>{ob.disconnect();item.textContent=records[0].attributeName});'
            b'ob.observe(item,{attributes:true});item.setAttribute("data-loaded","yes")</script></body></html>')
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: _html_response(body, **options))
    assert body.count(b"data-loaded") == 1, "the only attribute update supplies the expected result"
    # WHEN the worker drains the observer job
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN the callback carries the DOM implementation's own mutation record
    assert (code, receipt["acquisition"]["capture_status"], markdown.strip()) == (
        0, "settled", "data-loaded",
    ), "the global observer must match the window implementation"


def test_session_and_local_storage_keep_distinct_values_and_one_disclosure(monkeypatch):
    # GIVEN shared key names with separate capture-local values
    body = (b'<html><body><main id="app"></main><script>localStorage.setItem("station","First");'
            b'sessionStorage.setItem("station","Second");document.querySelector("main").textContent='
            b'localStorage.key(0)+" "+localStorage.getItem("station")+" "+sessionStorage.getItem("station")'
            b'</script></body></html>')
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: _html_response(body, **options))
    assert body.count(b'setItem("station"') == 2, "both namespaces must receive the same key"
    # WHEN rendering the transient values
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    # THEN one disclosure covers both private maps
    acquisition = receipt["acquisition"]
    assert (code, acquisition["capture_status"], acquisition["errors"], markdown.strip()) == (
        0, "partial", [{"category": "ephemeral_storage_only", "resource_url": None}], "station First Second",
    ), "storage must preserve independent values without claiming browser persistence"


@pytest.mark.parametrize("fill", [
    'for(let i=0;i<200;i++)localStorage.setItem(i,"")',
    'localStorage.setItem("a","x".repeat(65535))',
], ids=["keys", "bytes"])
def test_storage_namespaces_share_the_capture_limit(monkeypatch, fill):
    # GIVEN a full local namespace and a caught extra session key
    body = ('<html><body><p>Catalog</p><script>' + fill +
            ';try{sessionStorage.setItem("b","")}catch(e){localStorage.clear()}</script></body></html>').encode()
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: _html_response(body, **options))
    assert body.count(b'sessionStorage.setItem') == 1, "one additional session key must exceed the shared budget"
    # WHEN rendering with both storage APIs
    code, receipt, markdown = htmlurl._run_url(URL, render_js="always", body_only=True)
    # THEN a caught overflow still stops the scripts and keeps the acquired page
    assert (code, receipt["acquisition"]["snapshot"]["kind"], readable_markdown(markdown)) == (
        0, "initial_html_storage_fallback", "Catalog\n",
    ), "opening the second namespace must not double either quota"


@pytest.mark.parametrize("tag", ["script", "script type=module"], ids=["classic", "module"])
def test_script_behind_several_tags_is_requested_once_and_runs_every_time(monkeypatch, tag):
    # GIVEN one script address in two tags, the second with a fragment, and the address that it redirects to in a third
    page, start, end = "https://site.test/", "https://site.test/a.js", "https://site.test/b.js"
    data = "https://site.test/data"
    tags = "".join("<%s src=%s></script>" % (tag, name) for name in ("/a.js", "/a.js#again", "/b.js"))
    code = b"fetch('/data').then(r=>r.text()).then(t=>document.querySelector('p').append(t))"
    calls = serve(htmlurl, monkeypatch, {
        page: ok((HTML_TYPE,), ("<html><body><p>Seats</p>%s</body></html>" % tags).encode()), start: moved("/b.js"),
        end: ok((("Content-Type", "text/javascript"),), code), data: ok((("Content-Type", "text/plain"),), b" 8")})
    assert calls == [], "acquisition starts without a request"
    # WHEN the page runs its scripts
    status, receipt, markdown = htmlurl._run_url(page, render_js="always", body_only=True)
    acquisition = receipt["acquisition"]
    # THEN every script address is asked once, every tag still runs and page requests are never reused
    assert (status, acquisition["capture_status"], acquisition["counts"]["requests"], calls,
            readable_markdown(markdown)) == (
        0, "settled", 6, [page, start, end, data, data, data], "Seats 8 8 8\n"), "one address must cost one request"


@pytest.mark.parametrize("tags,pages,requests,seen", [
    ("<script type=module src=/a.js#one></script><script type=module src=/a.js#two></script>", {}, ["/a.js"],
     "/a.js#one /a.js#two"),
    ("<script type=module src=/a.js></script><script type=module src=/a.js#two></script>", {}, ["/a.js"],
     "/a.js /a.js#two"),
    ("<script type=module src=/old.js#one></script><script type=module src=/a.js></script>", {"/old.js": "/a.js"},
     ["/old.js", "/a.js"], "/a.js#one /a.js"),
    ("<script type=module src=/old.js#one></script>", {"/old.js": "/a.js#own"}, ["/old.js", "/a.js#own"], "/a.js#own"),
    ("<script type=module src=/old.js></script><script type=module src=/a.js#two></script>"
     "<script type=module src=/old.js#one></script>", {"/old.js": "/a.js#own"}, ["/old.js", "/a.js#own"],
     "/a.js#own /a.js#two /a.js#own"),
], ids=["two-fragments", "one-fragment", "redirect", "redirect-with-fragment", "fragment-of-a-redirect"])
def test_every_tag_of_one_module_sees_its_own_fragment(monkeypatch, tags, pages, requests, seen):
    # GIVEN tags that share one module address and differ in the fragment
    site = "https://site.test"
    code = b"document.querySelector('p').append(' '+import.meta.url.slice(17))"
    script = ok((("Content-Type", "text/javascript"),), code)
    calls = serve(htmlurl, monkeypatch, {site + "/": ok((HTML_TYPE,), ("<html><body><p></p>%s</body></html>" % tags).encode()),
                                         site + "/a.js": script, site + "/a.js#own": script}
                  | {site + start: moved(target) for start, target in pages.items()})
    assert calls == [], "acquisition starts without a request"
    # WHEN the page runs them
    status, _receipt, markdown = htmlurl._run_url(site + "/", render_js="always", body_only=True)
    # THEN the address is asked once and every tag reads its own address
    assert (status, calls, readable_markdown(markdown).strip()) == (0, [site + "/"] + [site + name for name in requests], seen), \
        "a kept answer must not carry the fragment of another tag"


@pytest.mark.parametrize("tags,script,requests,text", [
    ("<script src=/a.js></script><script type=module src=/a.js></script>",
     ok((("Content-Type", "text/javascript"),), b"document.querySelector('p').append(' '+typeof this)"), 2,
     "Seats object undefined\n"),
    ("<script src=/a.js></script><script src=/a.js></script>", ok((HTML_TYPE,), b"not a script"), 1, "Seats\n"),
], ids=["classic-and-module", "failed-script"])
def test_script_answers_are_kept_by_kind_and_failure(monkeypatch, tags, script, requests, text):
    # GIVEN one address behind two tags, of two kinds or with an answer that is no script
    page, address = "https://site.test/", "https://site.test/a.js"
    calls = serve(htmlurl, monkeypatch, {
        page: ok((HTML_TYPE,), ("<html><body><p>Seats</p>%s</body></html>" % tags).encode()), address: script})
    assert calls == [], "acquisition starts without a request"
    # WHEN the page runs its scripts
    status, _receipt, markdown = htmlurl._run_url(page, render_js="always", body_only=True)
    # THEN each kind asks once, because their rules differ, and a failure is not asked again
    assert (status, calls, readable_markdown(markdown)) == (0, [page] + [address] * requests, text), \
        "no kind may reuse the answer of the other, and no address is asked twice for one kind"
