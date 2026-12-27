"""One row per browser name that stopped a sampled page, with the smallest behavior that lets the page go on."""

import json
import re
import time

import pytest

from brewdoc._urljs import importmap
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
    "html-document": ("const own=(kind,name)=>Object.getOwnPropertyDescriptor(kind.prototype,name);"
        "out([document instanceof HTMLDocument,typeof (own(Document,'getElementsByTagName')||own(HTMLDocument,'getElementsByTagName')).value,"
        "(own(Document,'cookie')||own(HTMLDocument,'cookie')).get.call(document)])", [True, "function", ""]),
    "once-while-running": ("let n=0;const t=new EventTarget(),stock=()=>t.dispatchEvent(new Event('stock'));"
        "t.addEventListener('stock',()=>{if(++n<3)stock()},{once:true});stock();stock();out(n)", 1),
    "node-filter": ("out(['ELEMENT','TEXT','CDATA_SECTION','PROCESSING_INSTRUCTION','COMMENT'].map(kind=>NodeFilter['SHOW_'+kind]))",
        [1, 4, 8, 64, 128]),
    "append-of-each-parent": ("out([Document,DocumentFragment,Element].map(kind=>{const {configurable,enumerable,writable,value}="
        "Object.getOwnPropertyDescriptor(kind.prototype,'append');return [configurable,enumerable,writable,typeof value]}))",
        [[True, True, True, "function"]] * 3),
    "platform": ("out([typeof navigator.platform,navigator.platform.indexOf('Win')])", ["string", -1]),
    "referrer": ("out([document.referrer,document.referrer.split('?')[0]])", ["", ""]),
    "screen": ("out([window.screen===screen,...['width','height','availWidth','availHeight'].map(name=>Number.isInteger(screen[name])),"
        "screen.colorDepth,screen.pixelDepth])", [True, True, True, True, True, 24, 24]),
    "font-face": ("const f=new FontFace('Inter','url(/inter.woff2)',{weight:'700'});out([f.family,f.weight,f.status])",
        ["Inter", "700", "unloaded"]),
    "post-message": ("const seen=[];addEventListener('message',e=>{seen.push(e.data.n,e.origin===location.origin,e.source===window);out(seen)},"
        "{once:true});postMessage({n:1},'*');seen.push('later')", ["later", 1, True, True]),
    # Whether a database opens is the choice of the browser, but the request must answer later and never throw.
    "indexed-db": ("const r=indexedDB.open('stock',1),seen=[r.readyState],end=()=>{seen.push(r.readyState);out(seen)};"
        "r.addEventListener('success',end);r.addEventListener('error',end)", ["pending", "done"]),
    # A browser rounds the start to whole milliseconds, so both clocks may differ by one.
    "timing": ("out([Math.abs(performance.timing.navigationStart-performance.timeOrigin)<=1,"
        "performance.getEntriesByType('navigation').map(e=>[e.entryType,e.type]),performance.getEntriesByType('unknown')])",
        [True, [["navigation", "navigate"]], []]),
    "digest": ("const hex=b=>[...new Uint8Array(b)].map(n=>n.toString(16).padStart(2,'0')).join('');"
        "crypto.subtle.digest('SHA-256',new TextEncoder().encode('abc')).then(b=>out([b instanceof ArrayBuffer,hex(b)]))",
        [True, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"]),
    "stream": ("const s=new ReadableStream({start(c){c.enqueue('a');c.enqueue('b');c.close()}}),r=s.getReader(),seen=[s.locked];"
        "(async()=>{for(let i=0;i<3;i++){const {done,value}=await r.read();seen.push([done,value??null])}out(seen)})()",
        [True, [False, "a"], [False, "b"], [True, None]]),
    "stream-read-while-pulling": ("let n=0;const r=new ReadableStream({async pull(c){await null;c.enqueue(++n)}},{highWaterMark:0}).getReader();"
        "Promise.all([r.read(),r.read(),r.read()]).then(all=>out(all.map(x=>x.value)))", [1, 2, 3]),
    "focus-state": ("const p=document.querySelector('p');out([':focus',':hover, :focus',':focus-visible'].map(s=>p.matches(s)))", [False] * 3),
}
STEP_7 = ("html-document", "node-filter", "append-of-each-parent", "platform", "referrer", "screen", "font-face", "post-message", "indexed-db",
          "timing", "digest", "stream", "stream-read-while-pulling", "focus-state")
STOCK = "const seen=[],stock=(target,options)=>target.dispatchEvent(new Event('stock',options));"
DOM_REPAIRS = {
    "capture-order": (STOCK + "const p=document.querySelector('p'),on=(name,target,capture)=>target.addEventListener('stock',"
        "e=>seen.push(name+' '+e.eventPhase),capture);on('body',document.body);on('body-capture',document.body,true);on('p',p);"
        "on('p-capture',p,{capture:true});on('window-capture',window,true);stock(p,{bubbles:true});out(seen)",
        ["window-capture 1", "body-capture 1", "p-capture 2", "p 2", "body 3"]),
    "capture-without-bubbling": (STOCK + "const p=document.querySelector('p');document.addEventListener('stock',()=>seen.push('capture'),true);"
        "document.addEventListener('stock',()=>seen.push('bubble'));p.addEventListener('stock',()=>seen.push('p'));stock(p);out(seen)",
        ["capture", "p"]),
    "capture-stops-the-event": (STOCK + "const p=document.querySelector('p');document.body.addEventListener('stock',e=>{seen.push('body');"
        "e.stopPropagation()},true);p.addEventListener('stock',()=>seen.push('p'));stock(p,{bubbles:true});out(seen)", ["body"]),
    "listener-of-both-phases": (STOCK + "const t=new EventTarget(),f=()=>seen.push(1);t.addEventListener('stock',f);t.addEventListener('stock',f,true);"
        "stock(t);t.removeEventListener('stock',f);stock(t);out(seen.length)", 3),
    "signal": (STOCK + "const c=new AbortController(),t=new EventTarget(),f=()=>seen.push('called');t.addEventListener('stock',f,{signal:c.signal});"
        "stock(t);c.abort();stock(t);t.addEventListener('stock',()=>seen.push('too late'),{signal:c.signal});stock(t);out(seen)", ["called"]),
    "load-of-an-element": ("const seen=[],l=document.createElement('link');l.rel='stylesheet';l.href='/a.css';"
        "document.addEventListener('load',e=>seen.push('document '+e.target.rel),true);"
        "l.addEventListener('load',e=>{seen.push('link '+e.eventPhase);out(seen)});document.head.append(l)", ["document stylesheet", "link 2"]),
    "select-value": ("const s=document.createElement('select');s.innerHTML='<option value=a>Pear<option>Plum';const seen=[s.value];"
        "for(const value of ['Plum','a','none']){s.value=value;seen.push(s.value)}out(seen)", ["a", "Plum", "a", ""]),
    "parsed-fragment": ("const d=text=>new DOMParser().parseFromString(text,'text/html');"
        "out([d('<b>x</b> y').documentElement.outerHTML,d('x').body.textContent,d('').body.textContent])",
        ["<html><head></head><body><b>x</b> y</body></html>", "x", ""]),
    "question-mark-comment": ("const d=document.createElement('div');d.innerHTML='<ul><?mark$1$></ul>';const c=d.firstChild.firstChild;"
        "out([c?.nodeType,c?.data,d.innerHTML])", [8, "?mark$1$", "<ul><!--?mark$1$--></ul>"]),
    "svg-names": ("const d=document.createElement('div');d.innerHTML='<svg><linearGradient></linearGradient></svg>';const s=d.firstChild;"
        "out([document.createElementNS('http://www.w3.org/2000/svg','path').tagName,s.tagName,s.nodeName,s.firstChild.tagName,d.tagName])",
        ["path", "svg", "svg", "linearGradient", "DIV"]),
    "node-iterator": ("const d=document.createElement('div'),seen=[];d.innerHTML='<b>1</b><!--c--><u>x</u><i>2</i>';"
        "const it=document.createNodeIterator(d,133,null);let n;"
        "while(n=it.nextNode()){seen.push(n.nodeName);if(['U','#comment'].includes(n.nodeName))n.remove()}out([seen,d.innerHTML])",
        [["DIV", "B", "#text", "#comment", "U", "I", "#text"], "<b>1</b><i>2</i>"]),
    "tree-walker-moves": ("const d=document.createElement('div');d.innerHTML='<b>1</b><!--c--><i>2</i>';const w=document.createTreeWalker(document,129),"
        "step=()=>w.nextNode()?.nodeName??null;w.currentNode=d;const kept=w.currentNode===d;"
        "out([kept,step(),step(),step(),step(),w.currentNode.nodeName])", [True, "B", "#comment", "I", None, "I"]),
    "live-children": ("const d=document.createElement('div'),c=d.children,n=d.childNodes;d.append('a',document.createElement('i'));"
        "const grown=[c.length,n.length,c[0]===d.lastChild];d.textContent='';out([grown,c.length,n.length,c===d.children,n===d.childNodes])",
        [[1, 2, True], 0, 0, True, True]),
    "attributes-of-a-custom-element": ("const seen=[];customElements.define('x-seen',class extends HTMLElement{static get observedAttributes(){"
        "seen.push('asked');return ['n']}attributeChangedCallback(...change){seen.push(change.slice(0,3))}});seen.push('defined');"
        "document.createElement('x-seen').setAttribute('n','1');out(seen)", ["asked", "defined", ["n", None, "1"]]),
    "event-on-its-way": (STOCK + "const b=document.body,p=document.querySelector('p');b.addEventListener('stock',function(e){"
        "seen.push(this===b,e.currentTarget===b,e.target===p,e.composedPath().length)},{once:true});const e=new Event('stock',{bubbles:true});"
        "p.dispatchEvent(e);e.preventDefault();out([...seen,e.target===p,e.currentTarget,e.eventPhase,e.composedPath().length,e.defaultPrevented])",
        [True, True, True, 5, True, None, 0, 0, False]),
    "event-out-of-a-shadow-tree": (STOCK + "const h=document.createElement('x-box'),r=h.attachShadow({mode:'open'});r.innerHTML='<b></b>';document.body.append(h);"
        "r.addEventListener('stock',e=>seen.push('root '+e.target.localName));document.body.addEventListener('stock',e=>seen.push('body '+e.target.localName),{once:true});"
        "stock(r.firstChild,{bubbles:true});r.firstChild.dispatchEvent(new CustomEvent('stock',{bubbles:true,composed:true}));h.remove();out(seen)",
        ["root b", "root b", "body x-box"]),
    "observed-attributes-of-a-derived-class": ("class Base extends HTMLElement{static get observedAttributes(){return this.fields}attributeChangedCallback(n){seen.push(n)}}"
        "class A extends Base{static fields=['a']}class B extends A{static fields=['b']}const seen=[];customElements.define('x-one',A);customElements.define('x-two',B);"
        "for(const x of ['x-one','x-two'])for(const n of ['a','b'])document.createElement(x).setAttribute(n,'');out(seen)", ["a", "b"]),
    "walker-with-a-filter": ("const d=document.createElement('div');d.innerHTML='<b>1<i>2</i></b><u>3<s>4</s></u>';const w=document.createTreeWalker(d,1,"
        "{acceptNode:n=>n.localName==='b'?2:n.localName==='u'?3:1});"
        "out([w.nextNode().localName,w.nextNode(),w.parentNode()===d,w.previousNode()])", ["s", None, True, None]),
    "options-of-a-select": ("const s=document.createElement('select');s.innerHTML='<option disabled>Pick<option> Red  pear <optgroup><option value=p>Plum</optgroup>';"
        "const seen=[s.selectedIndex,s.value,s.options[1].selected];s.options[2].selected=true;seen.push(s.value,s.selectedIndex);s.selectedIndex=-1;"
        "seen.push(s.value);s.append(document.createElement('option'));out([...seen,s.selectedIndex])", [1, "Red pear", True, "p", 2, "", 1]),
    "parent-window": ("out([window.parent===window,parent===window])", [True, True]),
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
    captured, found, expected = answers({name: row for name, row in NAMES.items() if name not in STEP_7}, fetch=fetch)
    # THEN each name gives the expected values, nothing is left open, and each incomplete surface is named once
    assert (found, captured["capture_status"], captured["errors"], captured["pending"], requests) == (
        expected, "partial", [{"category": name, "resource_url": None} for name in ("inline_style_only", "ephemeral_storage_only")],
        IDLE, ["https://site.test/data"]), "a missing or wrong name stops the whole page"


step_7 = pytest.mark.xfail(strict=True, reason="step 7")


@pytest.mark.parametrize("row", [
    *(pytest.param(NAMES[name], id=name, marks=step_7) for name in STEP_7),
    *(pytest.param(row, id=name) for name, row in DOM_REPAIRS.items()),
])
def test_name_or_dom_behavior_follows_the_web_standard(row):
    # GIVEN a page with the smallest use of one name or one behavior of the document
    # WHEN the capture runs it alone
    captured, found, expected = answers({"row": row})
    # THEN the page gets the value that a browser gives, and nothing fails or stays open
    assert (found, captured["errors"], captured["pending"]) == (expected, [], IDLE), "the page must go on as in a browser"


def test_listener_that_dispatches_its_own_event_without_end_keeps_the_page():
    # GIVEN a listener that sends its own event again each time
    script = ("const t=new EventTarget();let n=0;t.addEventListener('stock',()=>{n++;t.dispatchEvent(new Event('stock'))});"
              "t.dispatchEvent(new Event('stock'));out(n>1)")
    # WHEN the capture runs it
    captured, text = capture(script)
    # THEN the script goes on after the full stack, as in a browser, and the receipt names one failed callback
    assert (text, captured["capture_status"], captured["errors"], captured["pending"]) == (
        "true", "partial", [{"category": "javascript_callback_failed", "resource_url": None}], IDLE), \
        "endless nesting may fail a listener but must not end the engine"


def test_import_map_gives_modules_their_addresses():
    # GIVEN a page whose modules use names that only its import map explains, one of them by its beginning
    source = ('<html><body><p>pending</p><script type="importmap">{"imports":{"stock":"/lib/stock.js","tools/":"/lib/"}}</script>'
              '<script type="module">import {name} from "stock";const {unit}=await import("tools/unit.js");'
              'document.querySelector("p").textContent=name+" "+unit</script></body></html>')
    modules = {"https://site.test/lib/stock.js": b"export const name='Rope'", "https://site.test/lib/unit.js": b"export const unit='40 m'"}
    asked = []
    # WHEN the capture runs them
    captured = render(source, "https://site.test/", lambda request: (asked.append(request["url"]), {
        "status": 200, "final_url": request["url"], "headers": (("Content-Type", "text/javascript"),), "body": modules[request["url"]]})[1],
        time.monotonic() + 10, soft_window=5)
    # THEN each name is requested at its mapped address and the page shows both values
    assert (captured["html"], captured["capture_status"], captured["errors"], asked) == (
        source.replace(">pending<", ">Rope 40 m<"), "partial", [], list(modules)), "modules must load through the import map of the page"


def test_import_map_resolves_names_as_the_html_standard():
    # GIVEN the map of a page with a scope, a name by its beginning, a blocked name and a later map
    base, lib = "https://site.test/app/", "https://site.test/lib/"
    tables = importmap.merge(importmap.read(json.dumps({"imports": {
        "stock": "/lib/stock.js", "tools/": "/lib/", "tools/deep/": "/lib/d/", "off": None, "bad": "stock.js", "/app/old.js": "./new.js"},
        "scopes": {"/lib/": {"stock": "/lib/own.js"}}}), base), importmap.read('{"imports":{"stock":"/no.js","late":"https://cdn.test/late.js"}}', base))
    page, blocked = base + "main.js", "module name is blocked by the import map"
    rows = {"name": ("stock", page), "scope": ("stock", lib + "a.js"), "beginning": ("tools/a/b.js", page), "longest-beginning": ("tools/deep/c.js", page),
            "address": ("./old.js", page), "later-map": ("late", page), "relative": ("../x.js", page), "blocked": ("off", page), "not-an-address": ("bad", page),
            "leaves-its-folder": ("tools/../../x.js", page), "unknown": ("unknown", page), "broken-address": ("https://[", page)}
    # WHEN each name is resolved
    found = {}
    for name, row in rows.items():
        try:
            found[name] = importmap.resolve(tables, *row)
        except ValueError as exc:
            found[name] = str(exc)
    # THEN it gets the address that a browser requests, or the reason why it has none
    assert found == {
        "name": lib + "stock.js", "scope": lib + "own.js", "beginning": lib + "a/b.js", "longest-beginning": lib + "d/c.js", "address": base + "new.js",
        "later-map": "https://cdn.test/late.js", "relative": "https://site.test/x.js", "blocked": blocked, "not-an-address": blocked,
        "leaves-its-folder": blocked, "unknown": "bare module specifiers are unsupported", "broken-address": "bare module specifiers are unsupported",
    }, "a wrong address would load other code than a browser does"
    assert [importmap.read(text, base) for text in ("{", "[]", "[" * 100000)] == [{}] * 3, "a damaged map must not stop the page"


def test_loops_over_the_children_of_a_large_page_stay_linear():
    # GIVEN 20,000 elements and the loops in which pages read a list while they change it
    loops = {
        "read": "for(let i=0;i<d.children.length;i++)n+=+!!d.children[i].localName",
        "insert": "for(let i=0;i<d.children.length;i+=2)d.insertBefore(make(),d.children[i]);n=d.childNodes.length",
        "remove-from-the-end": "for(let i=d.childNodes.length-1;i>=20000;i--)d.childNodes[i].remove();n=d.children.length",
        "remove-from-the-start": "while(d.childNodes.length){d.removeChild(d.childNodes[0]);n++}",
    }
    source = ("<html><body><p></p><script>const d=document.createElement('div'),make=()=>document.createElement('b'),seen=[];"
              "for(let i=0;i<20000;i++)d.append(make())</script>%s</body></html>" % "".join(
                  "<script>{let n=0;%s;seen.push(n);document.querySelector('p').textContent=seen}</script>" % code for code in loops.values()))
    # WHEN each loop runs as one step, whose processor time is limited
    captured = render(source, "https://site.test/", lambda request: None, time.monotonic() + 40, soft_window=30)
    # THEN no loop reaches the limit
    assert (re.search("<p>(.*?)</p>", captured["html"])[1], captured["capture_status"], captured["errors"]) == (
        "20000,40000,20000,20000", "settled", []), "a list that is built again after each change makes such a loop quadratic"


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
