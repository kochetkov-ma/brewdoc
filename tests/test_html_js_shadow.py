"""Open shadow roots reach the output as a browser shows them, without running page code for it."""

import pytest

from brewdoc import htmlurl
from inspection_contract import readable_markdown
from test_html_js_content import native_supported
from test_html_url import page_hop, serve

pytestmark = native_supported
PAGE = "https://site.test/"
OPEN = "const open=(name,html,mode='open')=>document.querySelector(name).attachShadow({mode}).innerHTML=html;"


@pytest.mark.parametrize("body,script,expected", [
    ("<x-fares>old</x-fares><p>after</p>",
     "open('x-fares','<style>p{display:none}</style><link rel=stylesheet href=/a.css><p>Porto 25</p>')",
     "Porto 25\n\nafter\n"),
    ("<x-card><b slot=title>Fares</b><p>Porto 25</p><i slot=none>unused</i></x-card>",
     "open('x-card','<h2><slot name=title>Untitled</slot></h2><slot></slot><p><slot name=foot>End</slot></p>')",
     "#### **Fares**\n\nPorto 25\n\nEnd\n"),
    ("<x-outer><p>Porto 25</p></x-outer>",
     "open('x-outer','<h2>Fares</h2><x-inner><slot></slot></x-inner>');"
     "document.querySelector('x-outer').shadowRoot.querySelector('x-inner').attachShadow({mode:'open'})"
     ".innerHTML='<p>from</p><slot></slot><p>EUR</p>'",
     "#### Fares\n\nfrom\n\nPorto 25\n\nEUR\n"),
    ("<x-app>old</x-app>",
     "const def=(name,html)=>customElements.define(name,class extends HTMLElement{connectedCallback(){"
     "this.attachShadow({mode:'open'}).innerHTML=html}});def('x-row','<p>Porto 25</p>');def('x-list','<x-row></x-row>');"
     "def('x-app','<x-list></x-list>')", "Porto 25\n"),
    ("<p>Porto</p><x-mark>old</x-mark>", "open('x-mark','<img src=/a.png alt=\"Sold out\">')",
     "Porto\n\n![Sold out](https://site.test/a.png)\n"),
    ("<x-tip><p>Porto 25</p></x-tip>", "open('x-tip','<p>private</p>','closed')", "Porto 25\n"),
    ("<x-tip><p>Porto 25</p></x-tip>", "open('x-tip','<style>p{color:red}</style><div> </div>')", "Porto 25\n"),
    ("<x-live></x-live>",
     "customElements.define('x-live',class extends HTMLElement{connectedCallback(){this.attachShadow({mode:'open'})"
     ".innerHTML='<x-row><p>Porto 25</p></x-row>'}disconnectedCallback(){this.shadowRoot.innerHTML='gone'}});"
     "customElements.define('x-row',class extends HTMLElement{connectedCallback(){this.n=(this.n||0)+1;"
     "if(this.n>1)this.innerHTML='moved'}disconnectedCallback(){this.innerHTML='gone'}});"
     "new MutationObserver(()=>{document.body.innerHTML='seen'}).observe(document,{childList:true,subtree:true})",
     "Porto 25\n"),
], ids=["component", "slots", "nested", "only-components", "only-image-text", "closed", "without-text", "no-callbacks"])
def test_open_shadow_root_is_exported_as_a_browser_shows_it(monkeypatch, body, script, expected):
    # GIVEN a page whose component renders into a shadow root
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop("<html><body>%s<script>%s</script></body></html>" % (
        body, OPEN + script))})
    assert calls == [], "acquisition starts without a request"
    # WHEN the page is rendered
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="always", body_only=True)
    # THEN the visible content is there once and in order
    assert (code, receipt["acquisition"]["capture_status"], readable_markdown(markdown), calls) == (
        0, "settled", expected, [PAGE]), "a component's content must not be lost, doubled or changed by the export"


@pytest.mark.parametrize("script", [
    "document.querySelector('#e').ownerSVGElement=null",
    "Object.setPrototypeOf(document.querySelector('#e'),Object.create(Object.getPrototypeOf(document.querySelector('#e')),"
    "{ownerSVGElement:{value:null}}))",
], ids=["own", "inherited"])
@pytest.mark.parametrize("element", ["<div id=e hidden></div>", "<textarea id=e></textarea>", "<template id=e></template>"],
                         ids=["hidden", "textarea", "template"])
def test_element_that_claims_to_be_svg_does_not_swallow_the_page(monkeypatch, element, script):
    # GIVEN a page that puts the property of SVG elements on an empty HTML element
    serve(htmlurl, monkeypatch, {PAGE: page_hop("<html><body><p>Porto 25</p>%s<p>Sold out since May</p><script>%s</script>"
                                                "</body></html>" % (element, script))})
    assert "ownerSVGElement" in script, "the page must claim another element kind"
    # WHEN the page is rendered
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="always", body_only=True)
    # THEN the text after the element is still there
    assert (code, receipt["acquisition"]["capture_status"], readable_markdown(markdown)) == (
        0, "settled", "Porto 25\n\nSold out since May\n"), "a page must not hide text by naming a property"


def test_html_inside_an_svg_drawing_keeps_the_text_after_it(monkeypatch):
    # GIVEN a drawing that holds HTML with an empty hidden element, as diagram libraries write it
    script = ("document.querySelector('main').innerHTML='<svg><path d=\"M0 0\"/><foreignObject><div hidden></div>"
              "<p>Porto 25</p></foreignObject></svg><p>Sold out since May</p>'")
    serve(htmlurl, monkeypatch, {PAGE: page_hop("<html><body><main></main><script>%s</script></body></html>" % script)})
    assert "<div hidden></div>" in script, "the drawing must hold an empty HTML element"
    # WHEN the page is rendered
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="always", body_only=True)
    # THEN no text is lost
    assert (code, receipt["acquisition"]["capture_status"], readable_markdown(markdown)) == (
        0, "settled", "Porto 25\n\nSold out since May\n"), "an empty element in a drawing must stay closed"


def test_forged_link_inside_a_shadow_root_keeps_only_the_acquired_page(monkeypatch):
    # GIVEN a shadow root whose tree has a page-owned accessor in place of an internal link
    script = OPEN + ("open('x-card','<p>one</p><p>two</p>');const p=document.querySelector('x-card').shadowRoot.firstChild;"
                     "const next=Object.getOwnPropertySymbols(p).find(key=>key.description==='next'),real=p[next];"
                     "Object.defineProperty(p,next,{get(){return real},set(){}})")
    serve(htmlurl, monkeypatch, {PAGE: page_hop("<html><body><x-card>Porto</x-card><script>%s</script></body></html>" % script)})
    assert "defineProperty" in script, "the page must tamper with its own node"
    # WHEN the page is rendered
    code, receipt, markdown = htmlurl._run_url(PAGE, render_js="always", body_only=True)
    # THEN the guard rejects the tree and the original HTML remains
    assert (code, receipt["acquisition"]["snapshot"]["kind"], readable_markdown(markdown)) == (
        0, "initial_html_dom_fallback", "Porto\n"), "the export must not bypass the snapshot guard"
