"""Only four page quotas keep the acquired HTML; every other stop of a script run refuses."""

import time
from itertools import permutations

import pytest

from brewdoc import htmljs, htmlurl
from brewdoc._urlpolicy import QUOTA_LABELS, URLQuotaError, URLTimeoutError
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
LIMITS = {"storage": "try{localStorage.setItem('k','x'.repeat(70000))}catch(e){}",
          "timers": "try{for(let i=0;i<201;i++)setTimeout(()=>{},9999)}catch(e){}",
          "jobs": "let p=Promise.resolve();for(let i=0;i<2001;i++)p=p.then(()=>{});"}
# A relative base after a changed address: a hard violation that a module can commit too.
HARD = "history.pushState(null,'','/a/b');document.head.innerHTML='<base href=c/>';try{document.baseURI}catch(e){}"
HEAP = "try{new Uint8Array(80*1048576)}catch(e){}"
TIME_OVER = {"loading_deadline": 0.0}
MODULE_LATE = {"host_error": URLTimeoutError("JS loading deadline exceeded")}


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
    ("https://127.0.0.1/a.js", "script", {}, {}, "dns"),
    ("https://169.254.169.254/latest/", "api", {}, {}, "dns"),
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
    *(("<script>%s</script>" % LIMITS[name], {}, name) for name in ("storage", "timers", "jobs")),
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


@pytest.mark.skipif(not AVAILABLE, reason="Optional public native API is unavailable.")
@pytest.mark.parametrize("tag", ["script", "script type=module"], ids=["classic", "module"])
@pytest.mark.parametrize("steps", [pytest.param(order, id="-then-".join(name for name, _code in order)) for order in (
    *(order for item in LIMITS.items() for order in permutations([("hard", HARD), item])),
    # Page code never runs on after its heap limit, so this pair has only one order.
    (("hard", HARD), ("heap", "try{new Uint8Array(80*1048576)}catch(e){}")))])
def test_page_limit_never_hides_a_hard_violation_of_the_same_script(monkeypatch, tag, steps):
    # GIVEN a readable page whose script commits a hard violation right before or after it reaches a page limit
    source = "<%s>%s</script>" % (tag, "".join(code for _name, code in steps))
    calls = wire(monkeypatch, {PAGE: page_hop(ARTICLE % source)})
    assert calls == [], "acquisition starts without a request"
    # WHEN the real engine runs it
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="always")
    # THEN the page refuses as it does for the violation alone
    assert (code, receipt["acquisition"]["refusal_stage"], markdown, calls) == (1, "javascript", "", [PAGE]), \
        "a partial result must not hide a hard violation"


@pytest.mark.skipif(not AVAILABLE, reason="Optional public native API is unavailable.")
@pytest.mark.parametrize("violation,expected", [
    (HARD, (1, "javascript", None, [{"category": "javascript", "resource_url": PAGE}])),
    ("", (0, None, "initial_html_script_size_fallback",
          [{"category": "initial_html_script_size_fallback", "resource_url": SCRIPT}])),
], ids=["hard-first", "size-only"])
@pytest.mark.parametrize("source", ["<script type=module>%s</script>", "<script>Promise.resolve().then(()=>{%s})</script>"],
                         ids=["module", "job"])
def test_oversized_import_never_hides_a_hard_violation(monkeypatch, source, violation, expected):
    # GIVEN a readable page whose script then imports a module above the size of one response
    source %= violation + "import('/a.js').catch(()=>{})"
    calls = wire(monkeypatch, {PAGE: page_hop(ARTICLE % source), SCRIPT: script(b"//" + b"x" * (8 * 1048576))})
    assert calls == [], "acquisition starts without a request"
    # WHEN the real engine runs it
    code, receipt, _markdown = htmlurl._run_url(PAGE, render_js="always")
    acquisition = receipt["acquisition"]
    # THEN the violation refuses the page, and the size alone keeps it and names the script
    assert (code, acquisition["refusal_stage"], (acquisition["snapshot"] or {}).get("kind"),
            acquisition["errors"], calls) == (*expected, [PAGE, SCRIPT]), \
        "the size of a later script must not hide what the page did before"


def capture_directly(monkeypatch, code, *, memory=False, unread=False, then=None):
    """Run one capture in this process, with one fault that starts when the page stops."""
    from brewdoc._urljs import native
    real, stopped = native.Context.call, []

    def call(self, name, *args):
        """Note when the page has reached a limit, and fail the next look at it on request."""
        if unread and stopped:
            raise native.NativeError("execution deadline exceeded", timing=True)
        value = real(self, name, *args)
        if name == "__smallViolation" and value:
            stopped.append(value)
        return value

    def evaluate(self, *args, **options):
        """Change the engine exactly when the page reaches its limit."""
        try:
            return run(self, *args, **options)
        except native.NativeError:
            vars(self).update(then)
            raise

    run = native.Context.eval
    monkeypatch.setattr(native.Context, "call", call)
    monkeypatch.setattr(native, "process_memory", lambda: (htmljs.PROCESS_LIMIT + 1) * bool(memory and stopped))
    if then:
        monkeypatch.setattr(native.Context, "eval", evaluate)
    try:
        htmljs._guarded_call(lambda: htmljs._capture("<p>x</p><script>%s</script>" % code, PAGE, None, 5.0,
                                                    time.monotonic() + 30))
    except Exception as error:
        return type(error).__name__, str(error)


@pytest.mark.skipif(not AVAILABLE, reason="Optional public native API is unavailable.")
@pytest.mark.parametrize("code,fault,expected", [
    (LIMITS["storage"], {}, ("NativeError", "resource: page limit exceeded")),
    (LIMITS["storage"], {"memory": True}, ("BrewdocError", "JS resource process memory limit exceeded")),
    (LIMITS["storage"], {"unread": True}, ("BrewdocError", "JS page limit check failed")),
    (HARD + HEAP, {"then": TIME_OVER}, ("BrewdocError", "JS resource scheduler or write limit exceeded")),
    (HEAP, {"then": TIME_OVER}, ("NativeError", "resource: native heap limit exceeded")),
    (HARD + HEAP, {"then": MODULE_LATE}, ("BrewdocError", "JS page limit check failed")),
], ids=["limit", "limit-above-process-memory", "limit-without-last-look", "violation-at-the-deadline",
        "heap-at-the-deadline", "violation-behind-a-late-module"])
def test_page_limit_never_hides_what_is_worse(monkeypatch, code, fault, expected):
    # GIVEN a page that stops at a limit while something else is wrong or the loading time is over
    assert htmljs.PROCESS_LIMIT > 0, "the memory limit must be set"
    # WHEN the capture classifies the stop
    stopped = capture_directly(monkeypatch, code, **fault)
    # THEN only the limit itself may keep the acquired page
    assert stopped == expected, "a page limit must not win over a refusal"
