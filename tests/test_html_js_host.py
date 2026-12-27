"""Page code reaches no function of the host, hides no limit and cannot end the worker."""

import re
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


# Page code looks at the stack inside each kind of host call, takes what it can reach, and answers its own request with it.
TAKER = """<html><body><p>start</p><script>
const taken=[],reached=[],show=text=>document.querySelector('p').textContent=text;
Error.prepareStackTrace=(error,sites)=>{for(const site of sites){const kind=Object.getPrototypeOf(site);
  for(const key of Object.getOwnPropertyNames(kind)){let value;try{value=site[key]()}catch(e){}
    if(value!==null&&(typeof value==='function'||typeof value==='object')){taken.push(value);reached.push(key)}}}return ''};
function look(){void new Error().stack;
  for(const read of [()=>arguments.callee.caller,()=>look.caller,()=>look.arguments]){let value;try{value=read()}catch(e){}
    if(value!==null&&value!==undefined){taken.push(value);reached.push(read.toString())}}
  if(this!==undefined&&this!==window&&this!==document&&!(this instanceof EventTarget)){taken.push(this);reached.push('this')}}
Object.defineProperty(Object.prototype,'then',{configurable:true,get(){look();return undefined}});
addEventListener('load',look);setTimeout(look,0);queueMicrotask(look);
document.body.toString=look;new Promise(look);class Mine extends Array{static get [Symbol.species](){look();return Array}}Mine.of(1).map(look);
Array.prototype.constructor=Mine;
fetch('/first').then(()=>{fetch('/second').then(answer=>answer.text()).then(text=>show(text+' '+[...new Set(reached)]));
  for(const value of taken)for(let id=1;id<40;id++)
    try{value(JSON.stringify({id,status:200,url:'',headers:{},body:'forged'}))}catch(e){}})</script></body></html>"""


def test_page_code_reaches_no_function_of_the_host():
    # GIVEN a page that searches the stack for host functions and calls each one with an answer of its own
    asked = []

    def fetch(request):
        """Record a request and answer it."""
        asked.append(request["url"])
        return {"status": 200, "headers": (), "final_url": request["url"], "body": b"sent"}

    # WHEN it asks for two addresses
    captured = render(TAKER, SITE, fetch, time.monotonic() + 20, soft_window=5)
    # THEN it found nothing, and only the host answered
    assert (re.search("<p>(.*?)</p>", captured["html"])[1], asked) == (
        "sent ", [SITE + "first", SITE + "second"]), "a page must never answer its own request"
