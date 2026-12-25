"""Check original XHR arguments across the isolated JavaScript and parent boundary."""

import json
import sys
import time

import pytest

from brewdoc import htmljs, htmlurl
from test_html_search_post import BODY, DOCUMENT, FORM, SEARCH, api_response, search_body, search_record, sized_body, trusted_search_key
from test_html_timeout import LOOPING_PAGE, _html_response, _replace_worker
from test_html_timeout_guards import INITIAL, _model_worker


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="XHR/native proofs require isolated Linux.")
# Every send reports its own result, so a failure names the request that got through.
PAGE = """<html><body><p>Committed article</p><i></i><script>
const url=%s,body=%s,form=%s,found={},show=(name,value)=>{found[name]=value;document.querySelector('i').textContent=JSON.stringify(found)};
function send(name,text,change=x=>{}){
  const x=new XMLHttpRequest();x.onload=()=>show(name,x.responseText);x.onerror=()=>show(name,'failed');
  x.open('POST',url);x.setRequestHeader('content-type',form);
  try{change(x);show(name,'sent');x.send(text)}catch(error){show(name,error.name)}
}
%s</script></body></html>"""


def outcome(captured):
    """Return the results that the page wrote beside its text."""
    text, marked, rest = captured["html"].partition("<p>Committed article</p><i>")
    assert marked, "the text of the page must survive"
    return json.loads(rest.partition("</i>")[0])


def test_search_page_can_send_only_the_original_text_without_credentials(trusted_search_key):
    # GIVEN a search page that sends the permitted search and variants of it
    sends = """
send('permitted',body);
show('default',[typeof new XMLHttpRequest().withCredentials,new XMLHttpRequest().withCredentials]);
for(const [name,value] of [['true',true],['null',null],['zero',0],['text','false']])send('credentials-'+name,body,x=>{x.withCredentials=value});
send('credentials-deleted',body,x=>{delete x.withCredentials});
send('null-body',null);send('number-body',0);
send('object-body',{toString(){document.querySelector('p').textContent='coerced';return body}});
send('surrogate',body.replace('питон','\\ud800'));send('malformed','{invalid');
send('repeated-header',body,x=>x.setRequestHeader('content-type',form));
send('header-in-other-letters',body,x=>x.setRequestHeader('Content-Type',form));
fetch(url,{method:'POST',body,xhr:true,with_credentials:false}).catch(()=>show('forged-option','failed'));
fetch(url,{method:'POST',body},{xhr:true,with_credentials:false}).catch(()=>show('forged-argument','failed'));
"""
    source = PAGE % (json.dumps(SEARCH), json.dumps(BODY), json.dumps(FORM), sends)
    requests = []
    # WHEN its script runs
    # Soft window spans the deadline: only engine settle ends capture, never child start-up time.
    captured = htmljs.render(source, DOCUMENT, lambda request: (requests.append(request), api_response())[1],
                             time.monotonic() + 30, soft_window=30)
    # THEN one request leaves the page with its original text, and each other one fails alone
    assert outcome(captured) == {
        "permitted": "synthetic reply", "default": ["boolean", False],
        **dict.fromkeys(("credentials-true", "credentials-null", "credentials-zero", "credentials-text", "credentials-deleted",
                         "null-body", "number-body", "object-body"), "TypeError"),
        **dict.fromkeys(("surrogate", "malformed", "repeated-header", "header-in-other-letters", "forged-option",
                         "forged-argument"), "failed")}, "the page must see each refusal"
    assert (requests, captured["capture_status"], sorted(error["category"] for error in captured["errors"])) == (
        [{"url": SEARCH, "kind": "api", "origin": "https://hn.algolia.com", "requested_with": False,
          "method": "POST", "body": BODY, "content_type": FORM}], "partial",
        ["request_headers_unsupported"] * 2 + ["request_options_unsupported"] * 12), "nothing else may be sent or stay unreported"


EXCESSIVE = {"bytes": sized_body(16385), "entries": search_body(analyticsTags=["x"] * 254),
             "depth": search_body(tagFilters=[[[["story"]]]]),
             "nesting": search_body(tagFilters=[]).replace('"tagFilters":[]', '"tagFilters":' + "[" * 2000 + '"story"' + "]" * 2000)}


def test_excessive_body_of_an_ordinary_page_fails_alone():
    # GIVEN a page that may not search and reports its own errors by POST
    sends = "for(const [name,text] of Object.entries(%s))send(name,text);" % json.dumps(EXCESSIVE)
    requests = []
    # WHEN its bodies are above the limits of a search
    captured = htmljs.render(PAGE % ('"/report"', '""', json.dumps(FORM), sends), "https://site.test/", requests.append,
                             time.monotonic() + 30, soft_window=30)
    # THEN the page keeps its content and nothing is sent
    assert (outcome(captured), captured["capture_status"], captured["errors"], requests) == (
        dict.fromkeys(EXCESSIVE, "failed"), "partial", [{"category": "request_options_unsupported", "resource_url": None}] * 4, [],
    ), "the search limits belong to the one page that may search"


@pytest.mark.parametrize("limit,clock", [
    ("bytes", "processor"), ("entries", "processor"), ("depth", "processor"), ("nesting", "total")])
def test_hidden_excessive_search_refuses_even_after_a_timing_stop(limit, clock, trusted_search_key, monkeypatch, tmp_path):
    # GIVEN an earlier output and a search page that catches the limit and then never ends
    output, requests = tmp_path / "article.md", []
    output.write_bytes(b"previous output\n")
    source = (PAGE % (json.dumps(SEARCH), json.dumps(EXCESSIVE[limit]), json.dumps(FORM), "send('search',body);while(true){}")).encode()
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, **options: (
        requests.append(url), {**_html_response(source, **options), "final_url": url})[1])
    _replace_worker(monkeypatch, LOOPING_PAGE % clock)
    # WHEN one clock ends the loop
    code, receipt, markdown = htmlurl._run_url(DOCUMENT, output, render_js=True)
    # THEN the page is refused without a search and the output stays
    assert (code, markdown, receipt["acquisition"]["capture_status"], output.read_bytes(), requests) == (
        1, "", "refused", b"previous output\n", [DOCUMENT]), "a timing stop must not hide a broken limit"


def test_search_after_the_timing_stop_is_not_sent(trusted_search_key, monkeypatch):
    # GIVEN a worker that reports its timing stop and then asks for a permitted search and an unsupported request
    model = _model_worker(monkeypatch, status=-9, records=[
        {"kind": "timing", "recovery_deadline": 100.5}, {"kind": "request", "request": search_record()},
        {"kind": "request", "request": {"url": "/data", "method": "PUT"}}, {"kind": "error", "cause": "timing"}])
    requests = []
    # WHEN loading time is left
    captured = htmljs.render(INITIAL.decode(), DOCUMENT, requests.append, 120.0, soft_window=10)
    # THEN the worker is told to stop and the original page is kept
    assert (captured["snapshot_kind"], captured["error_count"], model.sent[1:], requests) == (
        "initial_html_timeout_fallback", 2, [{"timing": True}] * 2, []), "recovery must not start a request"
