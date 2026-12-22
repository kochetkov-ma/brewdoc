"""Scripts wait for styles that BrewDoc never requests, and call the node getters of the base class directly."""

import json
import time

import pytest

from brewdoc import htmlurl
from brewdoc.htmljs import render
from inspection_contract import readable_markdown
from test_html_js_builtins import capture
from test_html_js_content import IDLE, native_supported
from test_html_url import ok, page_hop, serve

pytestmark = native_supported
LINK = "const link=(rel,href='/a.css')=>{const l=document.createElement('link');l.rel=rel;l.href=href;" \
       "l.addEventListener('load',()=>seen.push('load '+rel));l.onerror=()=>seen.push('error');return l};const seen=[];"


@pytest.mark.parametrize("script,expected,failed", [
    ("for(const rel of ['stylesheet','preload','modulepreload','alternate Stylesheet','icon'])"
     "document.head.append(link(rel));setTimeout(()=>out(seen),40)",
     ["load stylesheet", "load preload", "load modulepreload", "load alternate Stylesheet"], []),
    ("const l=link('stylesheet','');document.head.append(l);setTimeout(()=>{l.href='/b.css';setTimeout(()=>{"
     "l.remove();document.body.append(l);setTimeout(()=>out(seen),40)},40)},20)", ["load stylesheet"], []),
    ("const l=link('stylesheet');l.onload=()=>{const n=link('preload');n.onload=()=>out(seen);document.head.append(n)};"
     "setTimeout(()=>document.head.append(l),20)", ["load stylesheet", "load preload"], []),
    ("const l=link('stylesheet');l.onload=()=>{throw new Error('page')};document.head.append(l);"
     "setTimeout(()=>out(seen),40)", ["load stylesheet"],
     [{"category": "javascript_callback_failed", "resource_url": None}]),
], ids=["each-kind", "once-with-address", "from-the-last-callback", "failing-handler"])
def test_inserted_style_reports_load_once_without_a_request(script, expected, failed):
    # GIVEN a page that inserts links and waits for their events
    # WHEN the capture runs with a host that fails every request
    captured, text = capture(LINK + script)
    # THEN each style or preload link reports load once
    assert (json.loads(text), captured["errors"], captured["pending"]) == (expected, failed, IDLE), \
        "code that waits for a style must go on although BrewDoc loads no styles"


@pytest.mark.parametrize("start", ["setTimeout(add,0)", "setTimeout(add,60)", "requestAnimationFrame(add)"])
def test_script_inserted_by_the_last_callback_still_runs(start):
    # GIVEN a callback that inserts a script and leaves nothing else to do
    script = "const add=()=>{const s=document.createElement('script');s.textContent=\"out('ran')\";" \
             "document.head.append(s)};" + start
    # WHEN the page is captured
    captured, text = capture(script)
    # THEN the capture runs that script before it calls the page settled
    assert (json.loads(text), captured["capture_status"]) == ("ran", "settled"), "a found script must not be dropped"


@pytest.mark.parametrize("node", ["root", "root.firstChild", "root.lastChild", "root.firstChild.nextSibling", "document",
                                  "fragment", "root.attributes[0]"],
                         ids=["element", "text", "comment", "script", "document", "fragment", "attribute"])
def test_base_node_members_equal_the_members_of_the_node(node):
    # GIVEN members read from Node.prototype, as Svelte does
    script = """const fragment=document.createDocumentFragment();fragment.append('a',document.createElement('b'));
const root=document.createElement('div');root.id='r';root.innerHTML='text<i>x</i><!--c-->';
root.replaceChild(document.createElement('script'),root.children[0]);root.children[0].textContent='code';
const node=%s,differ=[],same=(a,b)=>a===b||Array.isArray(a)&&a.length===b.length&&a.every((x,i)=>x===b[i]);
for(const name of ['childNodes','firstChild','lastChild','nextSibling','previousSibling','textContent','nodeValue',
  'nodeName','parentElement','isConnected'])
  if(!same(Object.getOwnPropertyDescriptor(Node.prototype,name).get.call(node),node[name]))differ.push(name);
if(!same(String(Node.prototype.cloneNode.call(node,true)),String(node.cloneNode(true))))differ.push('cloneNode');
if(Node.prototype.contains.call(node,node.lastChild)!==node.contains(node.lastChild))differ.push('contains');
out(differ)""" % node
    # WHEN page code calls them on any node
    captured, text = capture(script)
    # THEN each answers as the member of the node itself
    assert (json.loads(text), captured["capture_status"]) == ([], "settled"), "a base member must not answer empty"


def test_base_node_methods_change_the_tree():
    # GIVEN the changing methods of Node.prototype and a class that overrides a getter with the base one
    script = """const p=Node.prototype,box=document.createElement('div'),el=n=>document.createElement(n);
const a=el('a'),b=el('b'),i=el('i');p.appendChild.call(box,b);p.insertBefore.call(box,a,b);p.replaceChild.call(box,i,b);
p.removeChild.call(box,a);const text=Object.getOwnPropertyDescriptor(p,'textContent');text.set.call(i,'x');
customElements.define('x-own',class extends HTMLElement{get textContent(){return 'own '+text.get.call(this)}});
const own=el('x-own');own.append('y');out([box.innerHTML,own.textContent])"""
    # WHEN page code uses them
    captured, text = capture(script)
    # THEN they act on the node and an override does not call itself
    assert (json.loads(text), captured["capture_status"]) == (["&lt;i&gt;x&lt;/i&gt;", "own y"], "settled"), \
        "base methods must not drop changes silently"


def test_page_that_never_stops_inserting_styles_does_not_look_complete():
    # GIVEN a page that answers each loaded style with one more
    source = ("<html><body><p>Porto 25</p><script>const add=()=>{const l=document.createElement('link');l.rel='stylesheet';"
              "l.href='/a.css';l.addEventListener('load',add);document.head.append(l)};add()</script></body></html>")
    # WHEN the capture window ends
    captured = render(source, "https://site.test/", lambda request: None, time.monotonic() + 10, soft_window=0.5)
    # THEN the text is kept and the receipt says that the page was still at work
    assert ("Porto 25" in captured["html"], captured["capture_status"], captured["errors"], captured["pending"]) == (
        True, "partial", [{"category": "capture_timeout", "resource_url": None}], IDLE), "work without an end is not a finished page"


@pytest.mark.parametrize("script,expected", [
    ("const seen=[],io=new IntersectionObserver((list,own)=>seen.push(own===io,...list.map(e=>"
     "[e.target.id,e.isIntersecting,e.intersectionRatio])));for(const id of ['one','two'])io.observe(box(id));"
     "seen.push('later');setTimeout(()=>out(seen),40)", ["later", True, ["one", True, 1], ["two", True, 1]]),
    ("const seen=[],io=new IntersectionObserver(list=>seen.push(...list.map(e=>e.target.id)));"
     "const off=box('hidden');off.hidden=true;box('inside','<i id=child></i>').style.display='none';"
     "for(const t of [off,child,document.createElement('p'),box('gone'),box('quit'),box('left')])io.observe(t);"
     "gone.remove();io.unobserve(quit);const other=new IntersectionObserver(()=>seen.push('other'));other.observe(quit);"
     "other.disconnect();setTimeout(()=>out(seen),40)", ["left"]),
    ("const seen=[];for(const name of ['a','b'])new IntersectionObserver(()=>seen.push(name)).observe(box('same'));"
     "setTimeout(()=>out(seen),40)", ["a", "b"]),
    ("let pages=0;const end=box('end'),more=()=>new IntersectionObserver(()=>{if(++pages<500)more();out(pages)}).observe(end);"
     "more()", 1),
    ("requestAnimationFrame(()=>new IntersectionObserver(()=>out('late')).observe(box('end')))", "late"),
], ids=["one-batch", "only-visible", "two-observers", "endless-feed", "from-the-last-frame"])
def test_visible_target_is_reported_once(script, expected):
    # GIVEN a page that waits until its elements come into view
    helper = ("const box=(id,html='')=>{if(document.getElementById(id))return document.getElementById(id);"
              "const e=document.createElement('div');e.id=id;e.innerHTML=html;document.body.append(e);return e};"
              "for(const id of ['child','gone','quit'])"
              "Object.defineProperty(globalThis,id,{get:()=>document.getElementById(id)});")
    # WHEN the capture runs without a layout
    captured, text = capture(helper + script)
    # THEN every connected and visible target is in view once, so an endless feed stays finite
    assert (json.loads(text), captured["errors"], captured["pending"]) == (expected, [], IDLE), \
        "lazy content must load, but only once per element"


@pytest.mark.parametrize("more,requests", [
    ("add(++n)", []),
    ("fetch('/more?'+(++n)).then(r=>r.text()).then(add)", ["https://site.test/more?%d" % n for n in range(1, 6)]),
], ids=["local-rows", "requested-rows"])
@pytest.mark.parametrize("observer", ["io", "new IntersectionObserver(load)"], ids=["one-observer", "observer-per-row"])
def test_feed_that_watches_its_newest_row_keeps_its_first_rows(monkeypatch, observer, more, requests):
    # GIVEN a feed that asks for more rows whenever its last row comes into view
    script = ("let n=0;const list=document.querySelector('ul'),add=t=>{const row=document.createElement('li');"
              "row.textContent='row '+t;list.append(row);%s.observe(row);if(n===5)setTimeout(()=>io.observe(list),40)},load=()=>{%s},"
              "io=new IntersectionObserver(load);io.observe(list.lastElementChild)" % (observer, more))
    calls = serve(htmlurl, monkeypatch, {"https://site.test/": page_hop(
        "<html><body><ul><li>row 0</li></ul><script>%s</script></body></html>" % script), **{
        url: ok((("Content-Type", "text/plain"),), b"%d" % n) for n, url in enumerate(requests, 1)}})
    assert calls == [], "acquisition starts without a request"
    # WHEN the page is rendered
    code, receipt, markdown = htmlurl._run_url("https://site.test/", render_js="always", body_only=True)
    # THEN loading stops early, the rows stay and the receipt names the cut once
    acquisition = receipt["acquisition"]
    assert (code, readable_markdown(markdown), acquisition["capture_status"], acquisition["errors"], calls) == (
        0, "".join("- row %d\n" % n for n in range(6)), "partial",
        [{"category": "scroll_loading_limited", "resource_url": None}], ["https://site.test/", *requests]), \
        "an endless feed must not cost the page its rows"
