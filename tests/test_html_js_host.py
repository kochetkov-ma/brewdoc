"""Page code reaches no function of the host, hides no limit and cannot end the worker."""

import time
from types import SimpleNamespace

import pytest

from brewdoc import htmljs
from brewdoc._urljs import native
from brewdoc.htmljs import render
from test_html_js import CLOCKED_WORKER
from test_html_js_content import native_supported
from test_html_timeout import _replace_worker

pytestmark = native_supported
SITE = "https://site.test/"
# The getter does its work only once, and only after the script that inserted the node has ended.
GETTER = """<html><body><p>loaded</p><script>const node=document.createTextNode('words');let armed=false;
Object.defineProperty(node,'nodeType',{get(){if(armed){armed=false;node.remove();%s}return 3}});
document.body.append(node);armed=true</script></body></html>"""


@pytest.mark.parametrize("work,expected", [
    pytest.param("for(;;);", ("partial", "cpu_step", ["capture_timeout"]), id="processor"),
    pytest.param("const kept=[];for(;;)kept.push(new Uint8Array(3e7))", ("partial", "heap", ["initial_html_heap_fallback"]), id="memory"),
    pytest.param("throw 1", ("settled", None, []), id="exception"),
])
def test_limit_that_a_getter_hits_while_the_page_is_measured_stays_in_the_receipt(monkeypatch, work, expected):
    # GIVEN a page whose node runs page code when the host counts the text
    _replace_worker(monkeypatch, CLOCKED_WORKER % ("__smallShown", 0))
    # WHEN that code removes the node and then hits a limit
    captured = render(GETTER % work, SITE, lambda request: None, time.monotonic() + 40, soft_window=5)
    # THEN the receipt names the limit, while an exception costs nothing but one saved copy
    assert (captured["capture_status"], (captured["first_cause"] or {}).get("name"), [error["category"] for error in captured["errors"]]) == \
        expected, "a page must not hide the limit that it hit"


def capture_here(monkeypatch, body):
    """Capture a page in this process, so that a test can count calls of the engine."""
    # Earlier tests may have pushed the peak of this process over the limit of a worker.
    monkeypatch.setattr(native, "process_memory", lambda: 0)
    host = SimpleNamespace(send_bytes=lambda data: None)
    return htmljs._guarded_call(lambda: htmljs._capture("<html><body>%s</body></html>" % body, SITE, host, 30, time.monotonic() + 60))


def test_page_that_grows_in_many_steps_is_copied_only_a_few_times(monkeypatch):
    # GIVEN a page of ten equal rows that adds one row in each of 60 timers
    copies, snapshot = [], native.Context.snapshot
    monkeypatch.setattr(native.Context, "snapshot", lambda context: copies.append(1) or snapshot(context))
    script = ("const add=()=>{const row=document.createElement('p');row.textContent='row';document.body.append(row)};"
              "for(let i=0;i<10;i++)add();for(let i=1;i<=60;i++)setTimeout(add,i)")
    # WHEN it is captured
    captured = capture_here(monkeypatch, "<script>%s</script>" % script)
    # THEN it is copied at 10, 13, 17, 22, 28, 36, 46 and 58 rows and once at the end
    assert (captured["capture_status"], captured["html"].count("<p>row</p>"), len(copies)) == ("settled", 70, 9), \
        "copies must follow the growth of the text, not the number of tasks"
