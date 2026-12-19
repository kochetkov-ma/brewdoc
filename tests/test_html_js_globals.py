import time

import pytest

from brewdoc.htmljs import render
from test_html_js_content import IDLE, native_supported
from test_html_timeout import URL


pytestmark = native_supported


def _capture(source: str) -> tuple:
    requests = []
    captured = render(source, URL, requests.append, time.monotonic() + 10, soft_window=10)
    return captured["html"], captured["capture_status"], captured["errors"], captured["pending"], requests


@pytest.mark.parametrize("script,expected", [
    pytest.param('out.textContent=[document instanceof Document,out instanceof Element,'
                 'Document===window.Document,Element===window.Element].join(" ")',
                 "true true true true", id="dom-identity"),
    pytest.param('out.textContent=[Document,Element,HTMLElement,Array,Object,Function]'
                 '.every(C=>Object.isFrozen(C.prototype))', "true", id="protected-prototypes"),
    pytest.param('addEventListener("load",()=>out.textContent="Ready")', "Ready", id="load"),
    pytest.param('const stale=()=>out.textContent="Stale";addEventListener("DOMContentLoaded",stale);'
                 'window.removeEventListener("DOMContentLoaded",stale);window.addEventListener("load",stale);'
                 'removeEventListener("load",stale);out.textContent="Current"', "Current", id="removal"),
    pytest.param('let count=0;addEventListener("stock",()=>count++,{once:true});'
                 'dispatchEvent(new Event("stock"));window.dispatchEvent(new Event("stock"));'
                 'out.textContent=[count,addEventListener===window.addEventListener,'
                 'removeEventListener===window.removeEventListener,dispatchEvent===window.dispatchEvent].join(" ")',
                 "1 true true true", id="shared-dispatch"),
])
def test_window_globals_share_the_installed_dom_and_listener_registry(script, expected):
    # GIVEN one result whose contents depend on a window capability
    source = ('<html><body><p>pending</p><script>const out=document.querySelector("p");'
              + script + '</script></body></html>')
    assert source.count(">pending<") == 1, "the script must have one placeholder to replace"
    # WHEN rendering through the installed worker
    observed = _capture(source)
    # THEN bare globals and window members act on the same protected document
    assert observed == (source.replace(">pending<", f">{expected}<"), "settled", [], IDLE, []), (
        "the exact visible result and idle state must follow the registered callbacks and DOM identity"
    )


def test_window_name_is_a_capture_local_string():
    # GIVEN a script that inspects the initial name and assigns a number
    source = ('<html><body><p>pending</p><script>const initial=window.name;window.name=42;'
              'document.querySelector("p").textContent=[initial==="",typeof name,name,window.name].join(" ")'
              '</script></body></html>')
    assert source.count(">pending<") == 1, "both captures must start from the same placeholder"
    # WHEN the same document is rendered twice
    observed = [_capture(source) for _ in range(2)]
    # THEN each starts blank and both access paths expose the coerced value
    assert observed == [(source.replace(">pending<", ">true string 42 42<"), "settled", [], IDLE, [])] * 2, (
        "a prior capture's window name must not affect the next page"
    )
