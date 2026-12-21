import pytest

from brewdoc import htmlurl
from inspection_contract import rendering_result
from test_html_js_content import native_supported
from test_html_timeout import URL, _html_response, _replace_worker
from test_html_timeout_guards import WORKER_BOOT


pytestmark = native_supported
_BIND = 'const rows=document.getElementById("rows");'
_LATE = 'setTimeout(()=>rows.textContent="Iron",850)'
# Record the timer handle outside the straight-line script that owns the write.
_CANCELLED = ('const schedule=setTimeout;let id;setTimeout=(...args)=>id=schedule(...args)</script><script>'
              + _BIND + _LATE + '</script><script>clearTimeout(id);')
_EMPTY = '<div id="rows"></div>'
_RESTORED = '<div id="rows" style="display:none;display:block"></div>'
_PARENT = '<section>' + _EMPTY + '</section>'
_SET_PARENT = _BIND + _LATE + '</script><script>rows.parentElement.setAttribute("style","{}")'
_LOADING = '<main><h1>{}</h1><p id="rows">Loading Prices…</p></main>'
_DIRECT = 'setTimeout(()=>document.getElementById("rows").textContent="Iron",850)'
_PRICES = ("settled", 1, 0, "Catalog\n\n### Prices\n\nIron\n")
_MISMATCH = ("static", 0, None, "Catalog\n\n### Stock\n\nLoading Prices…\n")
_STATIC = ("static", 0, None, "Catalog\n")
_PENDING = ("partial", 0, 1, "Catalog\n")
_IRON = ("settled", 1, 0, "Catalog\n\nIron\n")
# Run the real capture on a clock moved only by its own sleeps and one injected delay, so host speed cannot matter.
_SLOW_HOST = WORKER_BOOT + """
from types import SimpleNamespace
from brewdoc import htmljs
from brewdoc._urljs.native import Context
clock=[time.monotonic()]
def advance(seconds):
    clock[0]+=seconds
owner={'__init__':Context,'eval':Context,'_receive':htmljs}['STEP']
step=getattr(owner,'STEP')
def slow_step(*args,**options):
    advance(SECONDS)
    return step(*args,**options)
setattr(owner,'STEP',slow_step)
htmljs.time=SimpleNamespace(monotonic=lambda:clock[0],sleep=advance)
htmljs._CHILD_ONLY=True
fields=('soft_window','deadline','content_targets')
result=htmljs._guarded_call(lambda:htmljs._capture(bootstrap['source'],bootstrap['url'],channel,
    *(bootstrap[name] for name in fields)),protect=True)
_send(channel,{'kind':'result','result':result})
"""


@pytest.mark.parametrize("mode,markup,script,expected", [
    pytest.param("auto", _EMPTY, _BIND + 'rows.textContent="Tin"',
                 ("settled", 0, 0, "Catalog\n\nTin\n"), id="immediate"),
    pytest.param("auto", _EMPTY, 'const el=document.querySelector("#rows");'
                 'setTimeout(()=>{el.textContent="Zinc"},50)',
                 ("settled", 1, 0, "Catalog\n\nZinc\n"), id="short"),
    pytest.param("auto", _EMPTY, _BIND + _LATE, _IRON, id="auto-long"),
    pytest.param("always", _EMPTY, _BIND + _LATE, _IRON, id="forced-long"),
    pytest.param("auto", _RESTORED, _BIND + _LATE, _IRON, id="style-restored"),
    pytest.param("auto", '<div id="rows" style="visibility:hidden;visibility:visible"></div>',
                 _DIRECT, _IRON, id="style-visible"),
    pytest.param("auto", _PARENT, _SET_PARENT.format("display:block ! important; DISPLAY:none"),
                 _IRON, id="style-important"),
    pytest.param("auto", _PARENT, _SET_PARENT.format("display:none!important;display:block"),
                 _PENDING, id="style-hidden-parent"),
    pytest.param("auto", _EMPTY, _BIND + _LATE + '</script><script>rows.style.visibility="collapse"',
                 _PENDING, id="style-collapsed"),
    pytest.param("auto", _RESTORED, _CANCELLED, ("settled", 0, 0, "Catalog\n"), id="style-cancelled"),
    pytest.param("auto", _LOADING.format("Prices"), _BIND + _LATE, _PRICES, id="named-stored"),
    pytest.param("auto", _LOADING.format("Prices"), _DIRECT, _PRICES, id="named-direct"),
    pytest.param("auto", _LOADING.format("Stock"), _BIND + _LATE, _MISMATCH, id="mismatched-stored"),
    pytest.param("auto", _LOADING.format("Stock"), _DIRECT, _MISMATCH, id="mismatched-direct"),
    pytest.param("auto", _EMPTY + '<p id="unit"></p>', _BIND + 'const unit=document.querySelector("#unit");'
                 'setTimeout(()=>unit.textContent="kg",50);' + _LATE,
                 ("settled", 2, 0, "Catalog\n\nIron\n\nkg\n"), id="two-targets"),
    pytest.param("auto", '<div id="rows">Stock</div>', _BIND + _LATE,
                 ("static", 0, None, "Catalog\n\nStock\n"), id="populated"),
    pytest.param("auto", _EMPTY, _BIND + 'function fill(rows){rows.textContent="Iron"}'
                 'fill(document.createElement("p"))', _STATIC, id="shadowed"),
    pytest.param("auto", _EMPTY, 'let rows=document.getElementById("rows");'
                 'rows=document.createElement("p");' + _LATE, _STATIC, id="reassigned"),
    pytest.param("auto", _EMPTY, _BIND + '</script><script>' + _LATE, _STATIC, id="different-script"),
    pytest.param("auto", _EMPTY, _CANCELLED, ("settled", 0, 0, "Catalog\n"), id="cancelled"),
    pytest.param("auto", _EMPTY, _CANCELLED + _LATE, _PENDING, id="copied-callback"),
    pytest.param("auto", _EMPTY, _CANCELLED + 'setTimeout(()=>document.title="Ad",850)',
                 _PENDING, id="unrelated-callback"),
    pytest.param("auto", _EMPTY, _BIND + _LATE + '</script><script>rows.replaceWith(rows.cloneNode(false))',
                 _PENDING, id="same-id-replacement"),
    pytest.param("always", _EMPTY, _BIND + 'setInterval(()=>rows.textContent="Iron",850)',
                 _PENDING, id="interval"),
    pytest.param("always", _EMPTY, _BIND + 'setTimeout(()=>rows.textContent="Iron",15000)',
                 _PENDING, id="beyond-window"),
])
def test_stored_reference_writes_respect_script_and_target_identity(monkeypatch, mode, markup, script, expected):
    # GIVEN one catalog target and a literal selector in an inline script
    body = f'<html><body><p>Catalog</p>{markup}<script>{script}</script></body></html>'.encode()
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: _html_response(body, **options))
    assert body.count(b'id="rows"') == 1, "the selector must initially identify one element"
    # WHEN rendering with the normal settling window
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js=mode, body_only=True))
    acquisition = receipt["acquisition"]
    # THEN only a one-shot write to its original unfilled target extends the wait
    assert (code, acquisition["counts"]["requests"], acquisition["error_count"], acquisition["capture_status"],
            acquisition["counts"]["timer_callbacks"], acquisition["pending"]["timers"], markdown) == (
        0, 1, 0, *expected,
    ), "selection, completed callbacks, pending timers and visible records must agree"


@pytest.mark.parametrize("step,seconds,script,expected", [
    pytest.param("__init__", 0, _CANCELLED + _LATE, (1, *_PENDING), id="no-delay"),
    pytest.param("__init__", 2, _CANCELLED + _LATE, (1, *_PENDING), id="engine-start"),
    pytest.param("eval", 2, _CANCELLED + _LATE, (1, *_PENDING), id="script-execution"),
    pytest.param("_receive", 2, _CANCELLED + _LATE + '</script><script src="/slow.js">', (2, *_IRON), id="script-fetch"),
    pytest.param("__init__", 11.5, _BIND + _LATE, (1, *_PENDING), id="nearly-spent-soft-window"),
])
def test_only_fetches_age_page_timers_before_the_first_pump(monkeypatch, step, seconds, script, expected):
    # GIVEN an 850 ms write that settling skips unless its page has already waited for a slow script
    body = f'<html><body><p>Catalog</p>{_EMPTY}<script>{script}</script></body></html>'.encode()
    replies = {URL: body, "https://fixture.test/slow.js": b"0"}
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: {**_html_response(replies[url], **options), "final_url": url})
    processes = _replace_worker(monkeypatch, _SLOW_HOST.replace("STEP", step).replace("SECONDS", str(seconds)))
    assert processes == [], "the injected delay must belong to this capture's only worker"
    # WHEN one capture step takes the injected time
    code, receipt, markdown = rendering_result(htmlurl._run_url(URL, render_js="auto", body_only=True))
    acquisition = receipt["acquisition"]
    # THEN host speed changes neither the pending timer nor the Markdown, and start-up still spends the 12 s soft window
    assert (code, acquisition["error_count"], len(processes), acquisition["counts"]["requests"],
            acquisition["capture_status"], acquisition["counts"]["timer_callbacks"], acquisition["pending"]["timers"],
            markdown) == (0, 0, 1, *expected), "only network waits may age a page timer before the first pump"
