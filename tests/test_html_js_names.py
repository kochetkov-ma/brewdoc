"""One row per browser name that stopped a sampled page, with the smallest behavior that lets the page go on."""

import json
import time

import pytest

from brewdoc.htmljs import render
from test_html_js_builtins import capture
from test_html_js_content import IDLE, native_supported

pytestmark = native_supported
LAYOUT = ("offsetWidth offsetHeight offsetTop offsetLeft clientWidth clientHeight clientTop clientLeft scrollWidth "
          "scrollHeight scrollTop scrollLeft")


@pytest.mark.parametrize("code,expected", [
    ("out('Text Comment HTMLScriptElement HTMLDivElement HTMLInputElement HTMLImageElement HTMLTemplateElement SVGElement "
     "DocumentFragment ShadowRoot NodeList Image DOMParser InputEvent'.split(' ').filter(name=>(0,eval)(name)!==window[name]))",
     []),
    ("out([document.createTextNode('x') instanceof Text,document.querySelector('script') instanceof HTMLScriptElement,"
     "document.body instanceof SVGAElement,new Image().tagName,new DOMParser().parseFromString('<p>x</p>','text/html').querySelector('p').textContent])",
     [True, True, False, "IMG", "x"]),
    ("const d=document.implementation.createHTMLDocument('T');d.body.innerHTML='<form></form><b>Porto</b>';"
     "document.querySelector('p').before(d.body.lastChild);"
     "out([d.title,d.body.childNodes.length,d===document,document.querySelector('b').textContent,"
     "document.implementation.hasFeature()])", ["T", 1, False, "Porto", True]),
    ("out([...new TextEncoder().encode('A\\u00e9\\u20ac\\ud83d\\ude00\\ud800')])",
     [65, 195, 169, 226, 130, 172, 240, 159, 152, 128, 239, 191, 189]),
    ("const d=new TextDecoder('UTF8'),b=x=>new Uint8Array(x);out([d.decode(b([239,187,191,65,195,169,240,159,152,128])),"
     "d.decode(b([240,159,152]),{stream:true}),d.decode(b([128])),d.decode(b([237,160,128,226,130,65]).buffer),d.decode()])",
     ["A\u00e9\U0001f600", "", "\U0001f600", "\ufffd\ufffd\ufffd\ufffdA", ""]),
    ("let e=[];for(const f of [()=>new TextDecoder('utf-8',{fatal:true}).decode(new Uint8Array([255])),"
     "()=>new TextDecoder('koi8-r')])try{f()}catch(x){e.push(x.name)}out(e)", ["TypeError", "RangeError"]),
    ("const a={d:new Date(5),m:new Map([[1,{x:2}]]),s:new Set([3]),b:new Uint8Array([4,5]),u:undefined,r:/x/gi,"
     "e:new RangeError('no')};a.self=a;const c=structuredClone(a);"
     "out([c!==a,c.self===c,c.d.getTime(),c.m.get(1).x,c.m.get(1)!==a.m.get(1),c.s.has(3),[...c.b],c.b.buffer!==a.b.buffer,"
     "'u' in c,String(c.r),c.e.name+c.e.message])",
     [True, True, 5, 2, True, True, [4, 5], True, True, "/x/gi", "RangeErrorno"]),
    ("out([()=>1,document.body,Symbol('x')].map(x=>{try{structuredClone({x});return 'copied'}catch(e){return e.name}}))",
     ["DataCloneError"] * 3),
    ("const c=new AbortController(),seen=[];c.signal.onabort=()=>seen.push('on');"
     "c.signal.addEventListener('abort',()=>seen.push('event'));const any=AbortSignal.any([c.signal]);c.abort('why');c.abort('no');"
     "try{any.throwIfAborted()}catch(e){seen.push(e)}"
     "out([seen,c.signal.reason,AbortSignal.abort().reason.name,c.signal instanceof AbortSignal])",
     [["event", "on", "why"], "why", "AbortError", True]),
    ("const c=new AbortController(),seen=[],keep=e=>{seen.push(e.name??e);if(seen.length===3)out(seen)};"
     "fetch('/a',{signal:c.signal}).catch(keep);c.abort('why');fetch('/b',{signal:c.signal}).catch(keep);"
     "fetch('/c',{signal:AbortSignal.abort()}).catch(keep)", ["why", "why", "AbortError"]),
    ("const h=new Headers([['B','1'],['a','2']]);h.append('b','3');h.set('c',4);h.delete('A');const each=[];"
     "h.forEach((v,k)=>each.push(k+v));out([[...h],[...h.keys()],[...new Headers(h).values()],h.has('C'),h.get('a'),each])",
     [[["b", "1, 3"], ["c", "4"]], ["b", "c"], ["1, 3", "4"], True, None, ["b1, 3", "c4"]]),
    ("const q=new URLSearchParams('b=2&a=1&b=3'),each=[];q.forEach((v,k)=>each.push(k+v));q.sort();"
     "const all=q.getAll('b');q.delete('b','3');"
     "out([each,all,q.has('b','3'),q.has('b','2'),q.size,[...q.keys()],[...q.values()],String(q)])",
     [["b2", "a1", "b3"], ["2", "3"], False, True, 2, ["a", "b"], ["1", "2"], "a=1&amp;b=2"]),
    ("const u=new URL('sveltekit-internal://');const d=new URL('Data:text/plain,a?b#c','https://a.test/');d.hash='x';"
     "const h=new URL('https://a.test/x');h.href='mailto:a@b.test';let asked='';try{new URL('a b')}catch(e){asked=e.name}"
     "out([u.href,u.protocol,u.origin,d.href,d.pathname,d.search,h.pathname,new URL('web+x://h:1/p').host,asked])",
     ["sveltekit-internal://", "sveltekit-internal:", "null", "data:text/plain,a?b#x", "text/plain,a", "?b", "a@b.test",
      "h:1", "TypeError"]),
    ("const c=new MessageChannel(),seen=[];c.port2.postMessage({n:1});c.port1.onmessage=e=>{seen.push(e.data.n);"
     "c.port1.postMessage('back')};c.port2.addEventListener('message',e=>{out([...seen,e.data]);c.port2.close();"
     "c.port2.postMessage({n:9})});c.port2.start();c.port2.postMessage({n:2});seen.push('later')", ["later", 1, 2, "back"]),
    ("const s=new CSSStyleSheet();s.replaceSync('p{color:red}');s.insertRule('b{}');"
     "document.adoptedStyleSheets=[...document.adoptedStyleSheets,s];s.replace('').then(x=>out([x===s,s.cssRules.length]))",
     [True, 0]),
    ("const p=document.querySelector('p');out([p.matches(':popover-open'),document.querySelectorAll('p:not(:popover-open)').length])",
     [False, 1]),
    ("const r=new ResizeObserver(()=>out('called'));r.observe(document.body);r.unobserve(document.body);r.disconnect();"
     "out('quiet')", "quiet"),
    ("const a=crypto.getRandomValues(new Uint8Array(8)),b=crypto.getRandomValues(new Uint8Array(8));"
     "out([a.join()!==b.join(),/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(crypto.randomUUID()),"
     "crypto.randomUUID()!==crypto.randomUUID()])", [True, True, True]),
    ("const e=document.querySelector('p');e.scrollTop=9;e.scrollIntoView();e.scrollTo(0,5);window.scrollTo(0,5);scrollBy(0,1);"
     "out(['%s'.split(' ').filter(n=>e[n]!==0),e.getClientRects().length,[scrollX,scrollY,pageXOffset,pageYOffset]])" % LAYOUT,
     [[], 0, [0, 0, 0, 0]]),
    ("const c=document.createElement('canvas'),x=c.getContext('2d');x.fillStyle='red';x.save();x.fillText('hidden',1,2);"
     "x.createLinearGradient(0,0,1,1).addColorStop(0,'red');"
     "out([x===c.getContext('2d'),x.canvas===c,x.measureText('abc').width,x.getImageData(0,0,2,3).data.length,"
     "x.getLineDash(),c.getContext('webgl')])", [True, True, 0, 24, [], None]),
    ("history.replaceState({a:undefined,b:[undefined,new Date(7)]},'','/x');const s=history.state;"
     "out([location.pathname,'a' in s,s.b.length,s.b[1].getTime()])", ["/x", True, 2, 7]),
    ("(()=>{'use strict';const push=history.pushState;history.scrollRestoration='manual';"
     "history.pushState=function(...args){args[2]+='?seen';return push.apply(this,args)};history.pushState({n:1},'','/w');"
     "out([location.href,history.state.n,history.scrollRestoration,history.length])})()",
     ["https://site.test/w?seen", 1, "manual", 2]),
    ("const c=document.createElement('td');out([c.colSpan,c.rowSpan]);c.colSpan=2;c.rowSpan='3';const read=[c.colSpan,c.rowSpan];"
     "c.setAttribute('colspan','x');c.setAttribute('rowspan','99999');out([read,c.colSpan,c.rowSpan,"
     "Object.assign(document.createElement('th'),{colSpan:4}).outerHTML])",
     [[2, 3], 1, 65534, '&lt;th colspan="4"&gt;&lt;/th&gt;']),
], ids=["window-classes", "class-use", "implementation", "encoder", "decoder", "decoder-errors", "clone", "clone-errors",
        "abort-signal", "abort-fetch", "headers", "query", "foreign-url", "message-channel", "style-sheet",
        "popover-state", "resize-observer", "crypto", "layout", "canvas", "history", "history-wrapped", "table-spans"])
def test_browser_name_answers_as_pages_expect(code, expected):
    # GIVEN a page that uses the name
    script = "try{" + code + "}catch(e){out(String(e))}"
    # WHEN the capture runs
    captured, text = capture(script)
    # THEN the page gets the expected values and nothing is left open
    assert (json.loads(text), captured["capture_status"], captured["errors"], captured["pending"]) == (
        expected, "settled", [], IDLE), "a missing or wrong name stops the whole page"


def test_storage_class_works_on_both_stores():
    # GIVEN code that calls the methods of the class on a store
    script = ("localStorage.setItem('k','v');Storage.prototype.setItem.call(localStorage,'j','w');"
              "out([localStorage instanceof Storage,Storage.prototype.getItem.call(localStorage,'k'),localStorage.j])")
    # WHEN the capture runs
    captured, text = capture(script)
    # THEN the store answers and the receipt still names it as temporary
    assert (json.loads(text), captured["errors"]) == (
        [True, "v", "w"], [{"category": "ephemeral_storage_only", "resource_url": None}]), "the class must act on the store"


@pytest.mark.parametrize("code,hash,recorded", [
    ("location='/next?key=1'", "", 1), ("location.href='https://other.test/'", "", 1), ("window.location='/next'", "", 1),
    ("document.location='/next'", "", 1), ("location.assign('/next')", "", 1), ("location.replace('/next')", "", 1),
    ("location.search='?page=2'", "", 1), ("location.reload()", "", 1), ("location.href=location.href", "", 1),
    ("location.href='/a b'", "", 1), ("String.prototype.trim=()=>'mailto:x';location='/next'", "", 1), ("location='/one';location='/two'", "", 1),
    ("location.href='/next#part'", "", 1), ("location.hash='part'", "#part", 0), ("location.href='#part'", "#part", 0),
    ("location.replace('https://site.test/#part')", "#part", 0), ("history.pushState(null,'','/#part')", "#part", 0),
    ("location.href='javascript:void(0)'", "", 0), ("location='mailto:a@b.test'", "", 0),
    ("link({href:'/next'}).firstChild.click()", "", 1), ("link({href:'#part'}).click()", "#part", 0), ("link({href:'#'}).click()", "", 0),
    ("link({href:'/file',download:''}).click()", "", 0), ("link({href:'/next',target:'_blank'}).click()", "", 0),
    ("const a=link({href:'/next'});a.addEventListener('click',e=>e.preventDefault());a.click()", "", 0),
    ("const m=document.createElement('meta');m.httpEquiv='refresh';m.content='0;url=/next';document.head.append(m)", "", 1),
    ("document.head.insertAdjacentHTML('beforeend','<meta http-equiv=Refresh content=\"3; URL=\\'/next\\'\">')", "", 1),
    ("document.head.insertAdjacentHTML('beforeend','<meta http-equiv=refresh content=300>')", "", 0),
], ids=["global", "href", "window", "document", "assign", "replace", "search", "reload", "same-address", "damaged", "replaced-trim", "other-page-fragment", "twice",
        "hash", "href-fragment", "replace-fragment", "push-state", "script-scheme", "mail-scheme", "link-click", "link-fragment", "link-empty-fragment", "link-download", "link-new-window", "link-handled",
        "meta-refresh", "meta-refresh-markup", "meta-reload"])
@pytest.mark.parametrize("mode", ["'use strict';", ""], ids=["strict", "sloppy"])
def test_page_that_sends_its_reader_elsewhere_never_looks_complete(mode, code, hash, recorded):
    # GIVEN a page whose script leaves for another document, or only moves inside this one
    script = "(()=>{%sconst link=o=>{const a=document.createElement('a');for(const k in o)a.setAttribute(k,o[k]);" \
             "a.innerHTML='<b>go</b>';document.body.append(a);return a};%s;setTimeout(()=>out([location.pathname,location.hash]),20)})()" % (mode, code)
    # WHEN the capture keeps the page
    captured, text = capture(script)
    # THEN one entry without the target says so, and a move inside the page stays complete
    assert (json.loads(text), captured["capture_status"], captured["errors"], captured["error_count"]) == (
        ["/", hash], ["settled", "partial"][recorded],
        [{"category": "page_redirect_not_followed", "resource_url": None}] * recorded, recorded), \
        "the page before a redirect must not pass as the whole answer"


def test_refresh_of_the_original_page_is_not_a_redirect_by_script():
    # GIVEN a readable page that already names a refresh, which acquisition judged before any script ran
    source = ('<html><head><meta http-equiv="refresh" content="0;url=/next"></head><body><p>Porto 25</p>'
              '<script>document.title="Fares"</script></body></html>')
    # WHEN the capture runs its script
    captured = render(source, "https://site.test/", lambda request: None, time.monotonic() + 10, soft_window=5)
    # THEN the page counts as complete
    assert (captured["capture_status"], captured["errors"], captured["pending"]) == ("settled", [], IDLE), \
        "only a refresh that a script adds may be reported"
