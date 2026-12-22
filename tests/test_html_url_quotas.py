"""Only four page quotas keep the acquired HTML; every other stop of a script run refuses."""

import pytest

from brewdoc import htmljs, htmlurl
from brewdoc._urlpolicy import QUOTA_LABELS, URLQuotaError
from brewdoc.common import BrewdocError
from inspection_contract import readable_markdown
from test_html_js import AVAILABLE
from test_html_url import HTML_TYPE, moved, ok, page_hop
from test_html_url_forward import wire

PAGE, SCRIPT = "https://site.test/", "https://site.test/a.js"
TEXT = "Lisbon to Porto costs 25 EUR."
ARTICLE = "<html><head></head><body><main><p>%s</p></main>%%s</body></html>" % TEXT
DESCRIPTION = " ".join(["A steel kettle for two litres of water."] * 8)
SHELL = ('<html><head><title>Kettle</title><script type="application/ld+json">{"@type":"Product","description":"%s"}'
         '</script></head><body><div id="root"></div>%%s</body></html>' % DESCRIPTION)
SOURCE = '<script src="/a.js"></script>'
wired_later = pytest.mark.xfail(strict=True, reason="htmljs.py still reports this quota as an untyped refusal")


@pytest.fixture
def runtime(monkeypatch):
    """Return a setter that replaces the engine with one injected outcome."""
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    return lambda render: monkeypatch.setattr(htmljs, "render", render)


def script(body):
    """Return one JavaScript response."""
    return ok((("Content-Type", "text/javascript"),), body)


def raising(error):
    """Return an engine double that ends with `error`."""
    def render(*args, **options):
        raise error
    return render


def test_quota_labels_are_the_complete_allowlist():
    # GIVEN the four quotas of decision D34
    quotas = ("storage", "timers", "jobs", "script_size")
    # WHEN the policy table is read
    labels = dict(QUOTA_LABELS)
    # THEN each has its own label and no other stop has one
    assert labels == dict(zip(quotas, ("initial_html_storage_fallback", "initial_html_timer_fallback",
                                       "initial_html_job_fallback", "initial_html_script_size_fallback"))), \
        "a new partial result needs its own reviewed entry"


@pytest.mark.parametrize("quota", QUOTA_LABELS)
@pytest.mark.parametrize("html,mode,text", [
    (ARTICLE, "always", TEXT), (SHELL, "implicit", DESCRIPTION), (SHELL, "auto", DESCRIPTION),
], ids=["article-always", "shell-default", "shell-auto"])
def test_page_quota_keeps_the_acquired_html_under_its_own_category(monkeypatch, runtime, quota, html, mode, text):
    # GIVEN a page with usable HTML whose scripts reach one quota
    calls = wire(monkeypatch, {PAGE: page_hop(html % SOURCE)})
    runtime(raising(URLQuotaError("synthetic quota", quota)))
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition runs its scripts
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js=mode, body_only=True)
    acquisition = receipt["acquisition"]
    # THEN the acquired HTML converts as partial and the quota is named once
    assert (code, text in readable_markdown(markdown), acquisition["capture_status"],
            [error["category"] for error in acquisition["errors"]].count(QUOTA_LABELS[quota]), calls) == (
        0, True, "partial", 1, [PAGE]), "a page quota must not lose content that the static mode converts"


@pytest.mark.parametrize("quota", QUOTA_LABELS)
def test_page_quota_never_makes_an_empty_shell_a_result(monkeypatch, runtime, quota):
    # GIVEN a page that needs its scripts and holds nothing else
    wire(monkeypatch, {PAGE: page_hop('<div id="root"></div>' + SOURCE)})
    runtime(raising(URLQuotaError("synthetic quota", quota)))
    assert quota in QUOTA_LABELS, "the quota must be allowed"
    # WHEN its scripts reach a quota
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="implicit")
    # THEN it refuses like any other unrendered shell
    assert (code, receipt["acquisition"]["refusal_stage"], markdown) == (1, "javascript_required", ""), \
        "partial needs content"


@pytest.mark.parametrize("make,stage", [
    (lambda: BrewdocError("JS child crash refused"), "javascript"),
    (lambda: BrewdocError("JS child cancellation unproved"), "javascript"),
    (lambda: BrewdocError("JS installed native prerequisites unsupported"), "javascript"),
    (lambda: BrewdocError("JS resource execution refused"), "javascript"),
    (lambda: htmlurl.URLResourceError("JS resource response byte limit exceeded"), "javascript"),
    (lambda: htmlurl.URLPolicyError("JS resource history origin invalid"), "javascript"),
], ids=["crash", "stop-unproved", "engine-integrity", "untyped-hard-stop", "other-resource", "policy"])
@pytest.mark.parametrize("html,mode", [(ARTICLE, "always"), (SHELL, "implicit")], ids=["article", "shell"])
def test_any_other_engine_stop_refuses(monkeypatch, runtime, make, stage, html, mode):
    # GIVEN a page with usable HTML and an engine stop outside the allowlist
    wire(monkeypatch, {PAGE: page_hop(html % SOURCE)})
    runtime(raising(make()))
    assert not isinstance(make(), URLQuotaError), "the stop must not be a typed quota"
    # WHEN URL acquisition runs its scripts
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js=mode)
    # THEN no partial result hides it
    assert (code, receipt["acquisition"]["capture_status"], receipt["acquisition"]["refusal_stage"], markdown) == (
        1, "refused", stage, ""), "integrity and containment failures must stay refusals"


@pytest.mark.parametrize("request_url,kind,pages,limits,stage", [
    ("http://127.0.0.1/a.js", "script", {}, {}, "dns"),
    ("http://169.254.169.254/latest/", "api", {}, {}, "dns"),
    (SCRIPT, "script", {SCRIPT: moved("https://10.0.0.1/a.js")}, {}, "dns"),
    (SCRIPT, "module", {SCRIPT: moved("http://site.test/a.js")}, {}, "redirect"),
    (SCRIPT, "script", {SCRIPT: script(b"1")}, {"_REQUEST_LIMIT": 1}, "resource"),
    (SCRIPT, "script", {SCRIPT: script(b"x" * 900)}, {"_AGGREGATE_LIMIT": 1000}, "resource"),
    (SCRIPT, "api", {SCRIPT: ok((HTML_TYPE,), b"x" * 900)}, {"_BODY_LIMIT": 800}, "bytes"),
], ids=["loopback", "metadata", "redirect-to-private", "downgrade", "request-count", "total-bytes", "api-size"])
def test_refused_or_exhausted_sub_request_still_refuses_the_page(monkeypatch, runtime, request_url, kind, pages, limits,
                                                                 stage):
    # GIVEN a readable page whose script asks for something outside the rules
    calls = wire(monkeypatch, {PAGE: page_hop(ARTICLE % SOURCE)} | pages)
    runtime(lambda source, url, fetch, *args, **options: fetch({"kind": kind, "url": request_url}))
    for name, value in limits.items():
        monkeypatch.setattr(htmlurl, name, value)
    assert calls == [], "acquisition starts without a request"
    # WHEN scripts are forced
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="always")
    # THEN the page refuses at the rule and no connection opens
    assert (code, receipt["acquisition"]["refusal_stage"], markdown, "connect" in calls) == (1, stage, "", False), \
        "only the size of one script may give a partial result"


@pytest.mark.parametrize("kind,location", [("script", None), ("module", None), ("script", "/b.js")],
                         ids=["script", "module", "after-redirect"])
def test_oversized_script_is_the_typed_size_quota(monkeypatch, runtime, kind, location):
    # GIVEN a readable page and a script above the limit for one response
    pages = {PAGE: page_hop(ARTICLE % SOURCE), SCRIPT: script(b"x" * 900), "https://site.test/b.js": script(b"x" * 900)}
    pages |= {SCRIPT: moved(location)} if location else {}
    wire(monkeypatch, pages)
    runtime(lambda source, url, fetch, *args, **options: fetch({"kind": kind, "url": SCRIPT}))
    monkeypatch.setattr(htmlurl, "_BODY_LIMIT", 800)
    assert len(pages[PAGE]["body"]) < 800, "the page itself must fit"
    # WHEN scripts are forced
    code, receipt, _markdown = htmlurl._run_url(PAGE, render_js="always")
    acquisition = receipt["acquisition"]
    # THEN the page converts as partial and the receipt names the script
    assert (code, acquisition["snapshot"]["kind"], acquisition["errors"]) == (
        0, "initial_html_script_size_fallback",
        [{"category": "initial_html_script_size_fallback", "resource_url": "https://site.test" + (location or "/a.js")}],
    ), "one oversized script must not cost the page"


@pytest.mark.skipif(not AVAILABLE, reason="Optional public native API is unavailable.")
@pytest.mark.parametrize("source,pages,quota", [
    (SOURCE, {SCRIPT: script(b"//" + b"x" * (8 * 1048576))}, "script_size"),
    pytest.param("<script>try{localStorage.setItem('k','x'.repeat(70000))}catch(e){}</script>", {}, "storage",
                 marks=wired_later),
    pytest.param("<script>try{for(let i=0;i<201;i++)setTimeout(()=>{},9999)}catch(e){}</script>", {}, "timers",
                 marks=wired_later),
    pytest.param("<script>let p=Promise.resolve();for(let i=0;i<2001;i++)p=p.then(()=>{})</script>", {}, "jobs",
                 marks=wired_later),
], ids=["script-size", "storage", "timers", "jobs"])
@pytest.mark.parametrize("html,mode,text", [(ARTICLE, "always", TEXT), (SHELL, "implicit", DESCRIPTION)],
                         ids=["article", "shell"])
def test_real_engine_quota_keeps_the_acquired_html(monkeypatch, source, pages, quota, html, mode, text):
    # GIVEN the real engine and a page script that crosses one quota
    calls = wire(monkeypatch, {PAGE: page_hop(html % source)} | pages)
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition runs it
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js=mode, body_only=True)
    acquisition = receipt["acquisition"]
    # THEN the worker is stopped and the acquired HTML converts under the quota's label
    assert (code, text in readable_markdown(markdown), acquisition["capture_status"],
            QUOTA_LABELS[quota] in [error["category"] for error in acquisition["errors"]]) == (
        0, True, "partial", True), "the default mode must not refuse what the static mode converts"
