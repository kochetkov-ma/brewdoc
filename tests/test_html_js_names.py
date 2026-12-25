"""One row per browser name that stopped a sampled page, with the smallest behavior that lets the page go on."""

import json
import time

import pytest

from brewdoc.htmljs import render
from test_html_js_bootstrap import page_context
from test_html_js_builtins import answers, capture
from test_html_js_content import IDLE, native_supported

pytestmark = native_supported
LAYOUT = ("offsetWidth offsetHeight offsetTop offsetLeft clientWidth clientHeight clientTop clientLeft scrollWidth "
          "scrollHeight scrollTop scrollLeft")
NAMES = {
    "listeners-of-the-window": ("const stale=()=>out('stale'),ready=[];addEventListener('DOMContentLoaded',stale);window.removeEventListener('DOMContentLoaded',stale);"
        "window.addEventListener('load',stale);removeEventListener('load',stale);let count=0;addEventListener('stock',()=>count++,{once:true});"
        "dispatchEvent(new Event('stock'));window.dispatchEvent(new Event('stock'));addEventListener('load',()=>out([count,"
        "...['addEventListener','removeEventListener','dispatchEvent'].map(name=>(0,eval)(name)===window[name])]))", [1, True, True, True]),
    "fresh-history": ("out([history.length,history.state,location.pathname,typeof history.go,typeof history.back,typeof history.forward])",
        [1, None, "/", "undefined", "undefined", "undefined"]),
    "fresh-name": ("const initial=window.name;window.name=42;out([initial,typeof name,name,window.name])", ["", "string", "42", "42"]),
    "fresh-width": ("const seen=[typeof window.innerWidth,window.innerWidth,globalThis.innerWidth];window.innerWidth=320;seen.push(innerWidth);"
        "innerWidth=480;out([...seen,window.innerWidth])", ["number", 1024, 1024, 320, 480]),
    "anchor": ("history.replaceState(null,'','/path/page');"
        "out(['https://example.test:443/products?q=1#top','../products?q=1#top','https://[2606:4700:4700::1111]/products',"
        "'javascript:alert(1)','https://user:secret@example.test/','https://\u00e9xample.test/'].map(href=>{const a=document.createElement('a');"
        "a.href=href;try{return ['protocol','host','hostname','port','pathname','search','hash'].map(part=>a[part]).join('|')}catch(e){return e.name}}))",
        ["https:|example.test|example.test||/products|?q=1|#top", "https:|site.test|site.test||/products|?q=1|#top",
         "https:|[2606:4700:4700::1111]|[2606:4700:4700::1111]||/products||", "TypeError", "TypeError", "TypeError"]),
    "response-headers": ("const x=new XMLHttpRequest();x.onload=()=>out(x.responseText+':'+x.getAllResponseHeaders());x.open('GET','/data');x.send()",
        "article:content-type: text/plain\r\n"),
    "window-classes": ("out('Document Element Text Comment HTMLScriptElement HTMLDivElement HTMLInputElement HTMLImageElement HTMLTemplateElement SVGElement "
        "DocumentFragment ShadowRoot NodeList Image DOMParser InputEvent'.split(' ').filter(name=>(0,eval)(name)!==window[name]))",
        []),
    "class-use": ("out([document instanceof Document,document.createTextNode('x') instanceof Text,document.querySelector('script') instanceof HTMLScriptElement,"
        "document.body instanceof SVGAElement,new Image().tagName,new DOMParser().parseFromString('<p>x</p>','text/html').querySelector('p').textContent])",
        [True, True, True, False, "IMG", "x"]),
    "implementation": ("const d=document.implementation.createHTMLDocument('T');d.body.innerHTML='<form></form><b>Porto</b>';"
        "document.querySelector('p').before(d.body.lastChild);"
        "out([d.title,d.body.childNodes.length,d===document,document.querySelector('b').textContent,"
        "document.implementation.hasFeature()])", ["T", 1, False, "Porto", True]),
    "encoder": ("out([...new TextEncoder().encode('A\\u00e9\\u20ac\\ud83d\\ude00\\ud800')])",
        [65, 195, 169, 226, 130, 172, 240, 159, 152, 128, 239, 191, 189]),
    "decoder": ("const d=new TextDecoder('UTF8'),b=x=>new Uint8Array(x);out([d.decode(b([239,187,191,65,195,169,240,159,152,128])),"
        "d.decode(b([240,159,152]),{stream:true}),d.decode(b([128])),d.decode(b([237,160,128,226,130,65]).buffer),d.decode()])",
        ["A\u00e9\U0001f600", "", "\U0001f600", "\ufffd\ufffd\ufffd\ufffdA", ""]),
    "decoder-errors": ("let e=[];for(const f of [()=>new TextDecoder('utf-8',{fatal:true}).decode(new Uint8Array([255])),"
        "()=>new TextDecoder('koi8-r')])try{f()}catch(x){e.push(x.name)}out(e)", ["TypeError", "RangeError"]),
    "clone": ("const a={d:new Date(5),m:new Map([[1,{x:2}]]),s:new Set([3]),b:new Uint8Array([4,5]),u:undefined,r:/x/gi,"
        "e:new RangeError('no')};a.self=a;const c=structuredClone(a);"
        "out([c!==a,c.self===c,c.d.getTime(),c.m.get(1).x,c.m.get(1)!==a.m.get(1),c.s.has(3),[...c.b],c.b.buffer!==a.b.buffer,"
        "'u' in c,String(c.r),c.e.name+c.e.message])",
        [True, True, 5, 2, True, True, [4, 5], True, True, "/x/gi", "RangeErrorno"]),
    "clone-errors": ("out([()=>1,document.body,Symbol('x')].map(x=>{try{structuredClone({x});return 'copied'}catch(e){return e.name}}))",
        ["DataCloneError"] * 3),
    "abort-signal": ("const c=new AbortController(),seen=[];c.signal.onabort=()=>seen.push('on');"
        "c.signal.addEventListener('abort',()=>seen.push('event'));const any=AbortSignal.any([c.signal]);c.abort('why');c.abort('no');"
        "try{any.throwIfAborted()}catch(e){seen.push(e)}"
        "out([seen,c.signal.reason,AbortSignal.abort().reason.name,c.signal instanceof AbortSignal])",
        [["event", "on", "why"], "why", "AbortError", True]),
    "abort-fetch": ("const c=new AbortController(),seen=[],keep=e=>{seen.push(e.name??e);if(seen.length===3)out(seen)};"
        "fetch('/a',{signal:c.signal}).catch(keep);c.abort('why');fetch('/b',{signal:c.signal}).catch(keep);"
        "fetch('/c',{signal:AbortSignal.abort()}).catch(keep)", ["why", "why", "AbortError"]),
    "headers": ("const h=new Headers([['B','1'],['a','2']]);h.append('b','3');h.set('c',4);h.delete('A');const each=[];"
        "h.forEach((v,k)=>each.push(k+v));out([[...h],[...h.keys()],[...new Headers(h).values()],h.has('C'),h.get('a'),each])",
        [[["b", "1, 3"], ["c", "4"]], ["b", "c"], ["1, 3", "4"], True, None, ["b1, 3", "c4"]]),
    "query": ("const q=new URLSearchParams('b=2&a=1&b=3'),each=[];q.forEach((v,k)=>each.push(k+v));q.sort();"
        "const all=q.getAll('b');q.delete('b','3');"
        "out([each,all,q.has('b','3'),q.has('b','2'),q.size,[...q.keys()],[...q.values()],String(q)])",
        [["b2", "a1", "b3"], ["2", "3"], False, True, 2, ["a", "b"], ["1", "2"], "a=1&b=2"]),
    "foreign-url": ("const u=new URL('sveltekit-internal://');const d=new URL('Data:text/plain,a?b#c','https://a.test/');d.hash='x';"
        "const h=new URL('https://a.test/x');h.href='mailto:a@b.test';let asked='';try{new URL('a b')}catch(e){asked=e.name}"
        "out([u.href,u.protocol,u.origin,d.href,d.pathname,d.search,h.pathname,new URL('web+x://h:1/p').host,asked])",
        ["sveltekit-internal://", "sveltekit-internal:", "null", "data:text/plain,a?b#x", "text/plain,a", "?b", "a@b.test",
         "h:1", "TypeError"]),
    "message-channel": ("const c=new MessageChannel(),seen=[];c.port2.postMessage({n:1});c.port1.onmessage=e=>{seen.push(e.data.n);"
        "c.port1.postMessage('back')};c.port2.addEventListener('message',e=>{out([...seen,e.data]);c.port2.close();"
        "c.port2.postMessage({n:9})});c.port2.start();c.port2.postMessage({n:2});seen.push('later')", ["later", 1, 2, "back"]),
    "style-sheet": ("const s=new CSSStyleSheet();s.replaceSync('p{color:red}');s.insertRule('b{}');"
        "document.adoptedStyleSheets=[...document.adoptedStyleSheets,s];s.replace('').then(x=>out([x===s,s.cssRules.length]))",
        [True, 0]),
    "popover-state": ("const p=document.querySelector('p');out([p.matches(':popover-open'),document.querySelectorAll('p:not(:popover-open)').length])",
        [False, 1]),
    "resize-observer": ("let said='quiet';const r=new ResizeObserver(()=>said='called');r.observe(document.body);r.unobserve(document.body);"
        "r.disconnect();setTimeout(()=>out(said),20)", "quiet"),
    "crypto": ("const a=crypto.getRandomValues(new Uint8Array(8)),b=crypto.getRandomValues(new Uint8Array(8));"
        "out([a.join()!==b.join(),/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(crypto.randomUUID()),"
        "crypto.randomUUID()!==crypto.randomUUID()])", [True, True, True]),
    "layout": ("const e=document.querySelector('p');e.scrollTop=9;e.scrollIntoView();e.scrollTo(0,5);window.scrollTo(0,5);scrollBy(0,1);"
        "out(['%s'.split(' ').filter(n=>e[n]!==0),e.getClientRects().length,[scrollX,scrollY,pageXOffset,pageYOffset]])" % LAYOUT,
        [[], 0, [0, 0, 0, 0]]),
    "canvas": ("const c=document.createElement('canvas'),x=c.getContext('2d');x.fillStyle='red';x.save();x.fillText('hidden',1,2);"
        "x.createLinearGradient(0,0,1,1).addColorStop(0,'red');"
        "out([x===c.getContext('2d'),x.canvas===c,x.measureText('abc').width,x.getImageData(0,0,2,3).data.length,"
        "x.getLineDash(),c.getContext('webgl')])", [True, True, 0, 24, [], None]),
    "history": ("history.replaceState({a:undefined,b:[undefined,new Date(7)]},'','/x');const s=history.state;"
        "out([location.pathname,'a' in s,s.b.length,s.b[1].getTime()])", ["/x", True, 2, 7]),
    "history-wrapped": ("(()=>{'use strict';const push=history.pushState;history.scrollRestoration='manual';"
        "history.pushState=function(...args){args[2]+='?seen';return push.apply(this,args)};history.pushState({n:1},'','/w');"
        "out([location.href,history.state.n,history.scrollRestoration,history.length])})()",
        ["https://site.test/w?seen", 1, "manual", 2]),
    "table-spans": ("const c=document.createElement('td');const first=[c.colSpan,c.rowSpan];c.colSpan=2;c.rowSpan='3';const read=[c.colSpan,c.rowSpan];"
        "c.setAttribute('colspan','x');c.setAttribute('rowspan','99999');out([first,read,c.colSpan,c.rowSpan,"
        "Object.assign(document.createElement('th'),{colSpan:4}).outerHTML])",
        [[1, 1], [2, 3], 1, 65534, '<th colspan="4"></th>']),
    "inline-style": ("const p=document.createElement('p');p.setAttribute('style','display:block;color:red');out([getComputedStyle(p).getPropertyValue('color'),"
        "getComputedStyle(p).display])", ["red", "block"]),
    "storage-class": ("localStorage.setItem('k','v');Storage.prototype.setItem.call(localStorage,'j','w');"
        "out([localStorage instanceof Storage,Storage.prototype.getItem.call(localStorage,'k'),localStorage.j])", [True, "v", "w"]),
}


def test_browser_names_answer_as_pages_expect():
    # GIVEN a page that uses each name, and a host that answers one address with a cookie
    requests = []

    def fetch(record):
        """Record each request and answer only the readable address."""
        requests.append(record["url"])
        return {"status": 200, "final_url": record["url"], "body": b"article",
                "headers": (("Content-Type", "text/plain"), ("Set-Cookie", "secret=1"))} if record["url"].endswith("/data") else None

    # WHEN the capture runs
    captured, found, expected = answers(NAMES, fetch=fetch)
    # THEN each name gives the expected values, nothing is left open, and each incomplete surface is named once
    assert (found, captured["capture_status"], captured["errors"], captured["pending"], requests) == (
        expected, "partial", [{"category": name, "resource_url": None} for name in ("inline_style_only", "ephemeral_storage_only")],
        IDLE, ["https://site.test/data"]), "a missing or wrong name stops the whole page"


LINK = ("const link=o=>{const a=document.createElement('a');for(const k in o)a.setAttribute(k,o[k]);a.innerHTML='<b>go</b>';"
        "document.body.append(a);return a};")
LEAVES = {
    "global": "location='/next?key=1'", "href": "location.href='https://other.test/'", "window": "window.location='/next'",
    "document": "document.location='/next'", "assign": "location.assign('/next')", "replace": "location.replace('/next')",
    "search": "location.search='?page=2'", "reload": "location.reload()", "same-address": "location.href=location.href",
    "damaged": "location.href='/a b'", "replaced-trim": "String.prototype.trim=()=>'mailto:x';location='/next'",
    "other-page-fragment": "location.href='/next#part'", "link-click": "link({href:'/next'}).firstChild.click()",
    "meta-refresh": "const m=document.createElement('meta');m.httpEquiv='refresh';m.content='0;url=/next';document.head.append(m)",
    "meta-refresh-markup": "document.head.insertAdjacentHTML('beforeend','<meta http-equiv=Refresh content=\"3; URL=\\'/next\\'\">')",
}
MOVES = {
    "hash": ("location.hash='part'", "#part"), "href-fragment": ("location.href='#part'", "#part"),
    "replace-fragment": ("location.replace('https://site.test/#part')", "#part"),
    "push-state": ("history.pushState(null,'','/#part')", "#part"), "script-scheme": ("location.href='javascript:void(0)'", ""),
    "mail-scheme": ("location='mailto:a@b.test'", ""), "link-fragment": ("link({href:'#part'}).click()", "#part"),
    "link-empty-fragment": ("link({href:'#'}).click()", ""), "link-download": ("link({href:'/file',download:''}).click()", ""),
    "link-new-window": ("link({href:'/next',target:'_blank'}).click()", ""),
    "link-handled": ("const a=link({href:'/next'});a.addEventListener('click',e=>e.preventDefault());a.click()", ""),
    "meta-reload": ("document.head.insertAdjacentHTML('beforeend','<meta http-equiv=refresh content=300>')", ""),
}


def test_every_way_to_leave_the_page_is_recorded():
    # GIVEN each way in which a script sends its reader to another document
    found = {}
    for name, code in LEAVES.items():
        with page_context() as native:
            # WHEN a fresh page uses it
            native.eval("globalThis.probe=()=>{'use strict';%s%s;return location.pathname+location.hash}" % (LINK, code), "probe")
            native.save(["probe", "__smallShadow"])
            place = native.call("probe")
            native.call("__smallShadow")
            found[name] = place, json.loads(native.call("__smallErrors"))
    # THEN the page stays where it is and the receipt gets one entry
    assert found == {name: ("/", [{"category": "page_redirect_not_followed"}]) for name in LEAVES}, \
        "the page before a redirect must not pass as the whole answer"


@pytest.mark.parametrize("mode", ["'use strict';", ""], ids=["strict", "sloppy"])
def test_page_that_leaves_twice_is_partial_with_one_entry(mode):
    # GIVEN a page whose script sends its reader to two other documents
    # WHEN the capture keeps the page
    captured, text = capture(mode + "location='/one';location='/two';out(location.href)")
    # THEN one entry without the target says so
    assert (json.loads(text), captured["capture_status"], captured["errors"], captured["error_count"]) == (
        "https://site.test/", "partial", [{"category": "page_redirect_not_followed", "resource_url": None}], 1), \
        "a redirect must be reported once and without its address"


@pytest.mark.parametrize("mode", ["'use strict';", ""], ids=["strict", "sloppy"])
def test_page_that_moves_only_inside_itself_stays_complete(mode):
    # GIVEN a page that moves inside itself, opens another window or handles its own link
    rows = {name: (LINK + code + ";setTimeout(()=>{out([location.pathname,location.hash]);history.replaceState(null,'','/')},20)",
                   ["/", part]) for name, (code, part) in MOVES.items()}
    # WHEN the capture keeps the page
    captured, found, expected = answers(rows, mode)
    # THEN only the fragment changes
    assert (found, captured["capture_status"], captured["errors"], captured["error_count"]) == (expected, "settled", [], 0), \
        "a move inside the page must not look like a redirect"


def test_refresh_of_the_original_page_is_not_a_redirect_by_script():
    # GIVEN a readable page that already names a refresh, which acquisition judged before any script ran
    source = ('<html><head><meta http-equiv="refresh" content="0;url=/next"></head><body><p>Porto 25</p>'
              '<script>document.title="Fares"</script></body></html>')
    # WHEN the capture runs its script
    captured = render(source, "https://site.test/", lambda request: None, time.monotonic() + 10, soft_window=5)
    # THEN the page counts as complete
    assert (captured["capture_status"], captured["errors"], captured["pending"]) == ("settled", [], IDLE), \
        "only a refresh that a script adds may be reported"
