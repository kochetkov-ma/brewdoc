"""Synthetic URL acquisition tests keep network policy separate from local HTML."""

import importlib
import gzip
import hashlib
import http.client
import io
import platform
import re
import socket
import ssl
import time
import zipfile
from html.parser import HTMLParser

import pytest
import truststore

from brewdoc import run, selfcheck
from inspection_contract import readable_markdown, rendering_result
from brewdoc._urlrefusal import _STATUSES, REASONS
from brewdoc.common import BrewdocError
from brewdoc.service import ROUTES
from test_contract import docx, text_op, zero_tally, zones_book
from test_html import HTML_OMISSIONS, RUSSIAN
from test_html_timeout import CHAPTER, URL, _html_response


@pytest.fixture
def htmlurl():
    """Load acquisition only when a test needs its optional entry boundary."""
    return importlib.import_module("brewdoc.htmlurl")


class Response:
    """Expose bounded response reads without real sockets or ambient credentials."""

    will_close = True

    def __init__(self, body, headers=()):
        self.stream = io.BytesIO(body)
        self.headers = tuple(headers)
        self.read_sizes = []

    def getheaders(self):
        return self.headers

    def read(self, size):
        self.read_sizes.append(size)
        return self.stream.read(size)


class Targets(HTMLParser):
    """Record inert anchor/image/base targets from the independently parsed snapshot."""

    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        self.targets.extend((tag, name, value) for name, value in attrs
                            if tag in ("a", "img", "base") and name in ("href", "src"))


class Socket:
    """Record numeric connect, timeout and cleanup without operating-system I/O."""

    def __init__(self, peer="93.184.216.34"):
        self.peer = peer
        self.connections = []
        self.timeouts = []
        self.handshakes = []
        self.closed = False

    def settimeout(self, value):
        self.timeouts.append(value)

    def connect(self, address):
        self.connections.append(address)

    def getpeername(self):
        return self.peer, 443

    def close(self):
        self.closed = True

    def do_handshake(self):
        self.handshakes.append(self.timeouts[-1])


class Connection:
    """Capture one actual http.client request call while serving synthetic response bytes."""

    def __init__(self, response):
        self.response = response
        self.sock = Socket()
        self.requests = []

    def request(self, method, target, headers):
        self.requests.append((method, target, headers))

    def getresponse(self):
        return self.response

    def close(self):
        self.sock.close()


def test_explicit_url_canonicalizes_host_and_default_port_without_changing_resource():
    # GIVEN a mixed-case HTTPS host with the default port, query and local fragment
    source = "https://ExAmPle.COM:443/docs?token=secret#part"
    assert source.endswith("?token=secret#part"), "query and fragment identify the requested resource"
    # WHEN explicit URL acquisition validates the source
    htmlurl = importlib.import_module("brewdoc.htmlurl")
    normalized = htmlurl._validate_url(source)
    # THEN only the host and redundant default port are normalized
    assert normalized == "https://example.com/docs?token=secret#part", "URL normalization must preserve resource semantics"


@pytest.mark.parametrize("source,expected", [
    ("http://example.com:80", "http://example.com/"),
    ("https://example.com/a%2Fb?q=a%26b", "https://example.com/a%2Fb?q=a%26b"),
    ("https://bücher.example/東京", "https://xn--bcher-kva.example/東京"),
    ("https://[2606:4700:4700::1111]:443/", "https://[2606:4700:4700::1111]/"),
])
def test_valid_url_preserves_encoded_path_and_query(htmlurl, source, expected):
    # GIVEN absolute HTTP URLs with explicit stable normalization expectations
    assert source.startswith(("http://", "https://")), "valid cases must use an HTTP scheme"
    # WHEN validating without DNS or requests
    normalized = htmlurl._validate_url(source)
    # THEN Unicode hosts and default ports normalize while path and query stay exact
    assert normalized == expected, "normalization must not reinterpret escaped path or query delimiters"


@pytest.mark.parametrize("source", [
    "file:///etc/passwd", "ftp://example.com/a", "//example.com/a", "https:///a",
    "https://user:password@example.com/", "https://example.com:444/",
    "http://example.com:443/", "https://example.com/%GG", "https://example.com/%",
    "https://example.com/\nsecret", "https://example.com/\x00secret",
    "https://example.com\\@evil.example/", "https://127.1/", "https://2130706433/",
    "https://0177.0.0.1/", "https://0x7f000001/", "https://[fe80::1%25en0]/",
    "https://example.com:invalid/", "https://example.com:/",
    "https://example.com/" + "é" * 4096,
], ids=["file", "ftp", "relative", "missing-host", "userinfo", "nondefault-tls-port",
        "wrong-default-port", "malformed-escape", "unfinished-escape", "newline", "nul",
        "backslash-host", "short-ipv4", "decimal-ipv4", "octal-ipv4", "hex-ipv4",
        "scoped-ipv6", "invalid-port", "empty-port", "utf8-byte-limit"])
def test_unsafe_or_ambiguous_url_refuses_before_dns(htmlurl, monkeypatch, source):
    # GIVEN unsupported, ambiguous, malformed or over-budget destination text
    dns = []
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: dns.append(args))
    assert dns == [], "URL grammar checks must start before resolution"
    # WHEN acquisition validates the destination
    with pytest.raises(BrewdocError):
        htmlurl._validate_url(source)
    # THEN no rejected destination reaches a resolver
    assert dns == [], "syntax refusal must not resolve or connect"


@pytest.mark.parametrize(("source", "size"), [
    pytest.param("https://example.com/" + "a" * 9000, 9020, id="ascii-over-length"),
    pytest.param("https://example.com/" + "é" * 4100, 8220, id="two-byte-over-length"),
])
def test_over_length_main_url_refuses_with_a_hidden_source(htmlurl, source, size):
    # GIVEN a main URL over the 8192 encoded-byte limit
    assert len(source.encode("utf-8")) == size, "the URL must exceed the 8192-byte limit by a known size"
    # WHEN the URL boundary rejects it
    code, receipt, markdown = htmlurl._run_url(source)
    acquisition = receipt["acquisition"]
    # THEN both character classes refuse at url and never echo the source
    assert (code, receipt["source"], acquisition["requested_url"], acquisition["refusal_stage"],
            acquisition["capture_status"], acquisition["errors"], markdown) == (
        1, "[invalid URL]", None, "url", "refused", [{"category": "url", "resource_url": None}], "",
    ), "an over-long main URL must be hidden by the same encoded-byte limit that refuses it"


@pytest.mark.parametrize("address,expected", [
    ("1.1.1.1", True), ("8.8.8.8", True), ("93.184.216.34", True),
    ("2606:4700:4700::1111", True), ("2001:4860:4860::8888", True),
    ("0.0.0.0", False), ("0.1.2.3", False), ("10.0.0.1", False),
    ("100.64.0.1", False), ("127.0.0.1", False), ("169.254.169.254", False),
    ("172.16.0.1", False), ("192.168.0.1", False), ("192.0.0.9", False),
    ("192.0.2.1", False), ("198.18.0.1", False), ("198.51.100.1", False),
    ("203.0.113.1", False), ("224.0.0.1", False), ("240.0.0.1", False),
    ("255.255.255.255", False), ("::", False), ("::1", False),
    ("fc00::1", False), ("fe80::1", False), ("ff02::1", False),
    ("2001:db8::1", False), ("::ffff:127.0.0.1", False),
    ("::ffff:8.8.8.8", False), ("2002:7f00:1::", False),
    ("2001:0000:4136:e378:8000:63bf:3fff:fdd2", False),
    ("64:ff9b::7f00:1", False), ("fe80::1%en0", False), ("not-an-address", False),
])
def test_address_policy_has_stable_routable_and_transition_table(htmlurl, address, expected):
    # GIVEN explicit addresses independent of Python patch-level classification
    assert type(address) is str, "address policy input is numeric address text"
    # WHEN the fixed production policy classifies the address
    accepted = htmlurl._public_address(address)
    # THEN mapped, transition, special and private ranges cannot become public by interpreter drift
    assert accepted is expected, "the reviewed routability table must hold across Python patches"


@pytest.mark.parametrize("answers", [
    ("93.184.216.34", "127.0.0.1"), ("::1", "2606:4700:4700::1111"),
    ("93.184.216.34", "::ffff:169.254.169.254"), (),
])
def test_dns_mixed_or_empty_answers_refuse_the_whole_destination(htmlurl, monkeypatch, answers):
    # GIVEN one DNS result containing a private candidate or no candidate
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: answers)
    assert type(answers) is tuple, "resolution supplies one frozen candidate set"
    # WHEN resolving the public hostname
    with pytest.raises(BrewdocError) as refusal:
        htmlurl._resolve("example.com", 443, time.monotonic() + 30)
    # THEN refusing the whole answer set prevents selecting only its public member
    assert isinstance(refusal.value, htmlurl.URLPolicyError), "unsafe DNS candidates must be a containment refusal"


def test_dns_public_answers_are_canonicalized_without_a_second_lookup(htmlurl, monkeypatch):
    # GIVEN a single all-public dual-stack DNS answer
    calls = []
    answers = ("2606:4700:4700:0:0:0:0:1111", "93.184.216.34")
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: (calls.append(args), answers)[1])
    deadline = time.monotonic() + 30
    assert calls == [], "the resolver must start without ambient lookups"
    # WHEN the destination is resolved for a bounded connection
    resolved = htmlurl._resolve("example.com", 443, deadline)
    # THEN the approved frozen numeric answers are canonical and resolution occurs once
    assert (resolved, calls) == (
        ("2606:4700:4700::1111", "93.184.216.34"), [("example.com", 443, deadline)]
    ), "connection candidates must come from one validated DNS result"


@pytest.mark.parametrize("url,expected", [
    ("https://example.com/a?token=secret&token=two&empty=#local", "https://example.com/a?token=[redacted]&token=[redacted]&empty=[redacted]#[redacted]"),
    ("https://example.com/a?opaque-secret", "https://example.com/a?[redacted]"),
    ("https://example.com/a?=secret", "https://example.com/a?=[redacted]"),
])
def test_display_url_redacts_every_query_value_and_opaque_query_segment(htmlurl, url, expected):
    # GIVEN secret query values, including duplicates and unnamed segments
    assert "?" in url, "redaction cases must contain query data"
    # WHEN a URL is prepared for a receipt or refusal
    shown = htmlurl._display_url(url)
    # THEN no query value is published while named query structure remains visible
    assert shown == expected, "display URLs must not leak query credentials"


@pytest.mark.parametrize("url,expected", [
    ("https://example.com/#access_token=synthetic-secret", "https://example.com/#[redacted]"),
    ("https://user:password@example.com/a?q=secret#token=secret", "https://example.com/a?q=[redacted]#[redacted]"),
    ("https://example.com/#/account/secret", "https://example.com/#[redacted]"),
    ("https://example.com/#", "https://example.com/"),
])
def test_display_url_redacts_entire_nonempty_fragment_and_userinfo(htmlurl, url, expected):
    # GIVEN fragments that can carry credentials or application state.
    assert "#" in url, "Each case must exercise an explicit fragment delimiter."
    # WHEN the receipt displays a URL.
    shown = htmlurl._display_url(url)
    # THEN only the entire nonempty fragment is replaced, with userinfo omitted.
    assert shown == expected, "Display provenance must not reveal fragment tokens or credentials."


JS_ENVELOPE = {
    "mode": "javascript", "soft_window_seconds": 12.0, "soft_window_origin": "request",
    "engine": {"name": "quickjs-ng", "version": None, "dom_name": "linkedom", "dom_version": None},
    "unsupported_resources": ["stylesheets", "images", "subframes", "media", "service_workers",
                              "websockets", "web_rtc", "navigation", "layout", "canvas",
                              "closed_shadow_roots", "browser_state", "parser_blocking_order",
                              "async_script_order"], "render_js": "always"}
RAN_ENGINE = {"name": "quickjs-ng", "version": {"Windows": "0.18.0"}.get(platform.system(), "0.18.0.2"),
              "dom_name": "linkedom", "dom_version": "0.18.14"}
SETTLED = {"requests": 0, "timers": 0, "modules": 0, "promises": 0, "jobs": False}
FRAGMENT_SHOWN = "https://example.com/page?q=[redacted]#[redacted]"
PARTIAL_NOTICE = ". Partial page capture. Some content may be missing."


def expected_url_success(local, acquisition):
    """Combine the local rendering summary with the expected URL capture evidence."""
    suffix = {"partial": PARTIAL_NOTICE}.get(acquisition["capture_status"], "")
    return dict(local, source=acquisition["requested_url"], receipt_schema="brewdoc.receipt/2",
                reason=local["reason"] + suffix, acquisition=acquisition)


@pytest.mark.parametrize("render_js,runtime,shown,expected_render,kind,envelope", [
    (True, "https://example.com/page?q=secret#access_token=synthetic-secret", FRAGMENT_SHOWN,
     ["https://example.com/page?q=secret#access_token=synthetic-secret"], "javascript_dom",
     JS_ENVELOPE | {"engine": RAN_ENGINE, "capture_status": "partial", "error_count": 1, "pending": SETTLED,
                    "errors": [{"category": "script", "resource_url": FRAGMENT_SHOWN}]}),
    ("auto", "https://example.com/page?q=secret#access_token=synthetic-secret", FRAGMENT_SHOWN, [],
     "static_html", {"render_js": "auto"}),
    (False, "https://example.com/page?q=secret", "https://example.com/page?q=[redacted]", [], "static_html", {}),
])
def test_run_url_redacts_receipt_fragments_without_changing_runtime_or_identity(
        htmlurl, monkeypatch, tmp_path, render_js, runtime, shown, expected_render, kind, envelope):
    # GIVEN synthetic HTML and a requested URL carrying query and fragment secrets.
    from brewdoc import htmljs

    requested = "https://example.com/page?q=secret#access_token=synthetic-secret"
    body = b"<html><body><p>article</p></body></html>"
    snapshot = body.replace(b"<html>", b"<html><head></head>")
    local = tmp_path / "local.html"
    local.write_bytes(body)
    baseline = run(local)
    _, (code, receipt, markdown) = converted(tmp_path, runtime, ".html", snapshot)
    acquisition = static_page(shown, body, snapshot) | envelope | {
        "url_sha256": sha256(runtime.encode()), "counts": {"requests": 0, "promise_jobs": 0, "timer_callbacks": 0},
        "snapshot": {"kind": kind, "bytes": len(snapshot), "sha256": sha256(snapshot)}}
    seen = []
    rendered_urls = []
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)

    def fetch(url, **kwargs):
        seen.append(url)
        return {"status": 200, "redirects": (), "final_url": url, "body": body, "entity": body,
                "body_sha256": hashlib.sha256(body).hexdigest(),
                "entity_sha256": hashlib.sha256(body).hexdigest(),
                "headers": (("Content-Type", "text/html"),)}

    monkeypatch.setattr(htmlurl, "_fetch", fetch)

    def render(source, final_url, *args, **options):
        rendered_urls.append(final_url)
        return {
            "html": body.decode(), "capture_status": "partial", "error_count": 1,
            "errors": [{"category": "script", "resource_url": requested}],
            "pending": {"requests": 0, "timers": 0, "modules": 0, "promises": 0, "jobs": False},
            "counts": {"promise_jobs": 0, "timer_callbacks": 0},
        }

    monkeypatch.setattr(htmljs, "render", render)
    assert (baseline[0], code) == (0, 0), "The local HTML and expected snapshot must convert successfully."
    # WHEN the actual URL orchestration produces provenance and Markdown.
    result = htmlurl._run_url(requested, render_js=render_js)
    # THEN runtime/hash preserve JS state while every displayed URL, including nested errors, hides it.
    assert (rendering_result(result), seen, rendered_urls, run(local)) == (
        (0, expected_url_success(receipt, acquisition), markdown),
        [runtime], expected_render, baseline,
    ), "Only display fields may redact the fragment; existing local conversion must remain exact."


def test_duplicate_cors_headers_reach_the_js_policy_owner_unchanged(htmlurl, monkeypatch):
    # GIVEN an API response with ambiguous CORS grants.
    headers = (("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Origin", "https://other.test"))
    response = {"status": 200, "headers": headers, "entity": b"data", "body": b"data"}
    monkeypatch.setattr(htmlurl, "_request", lambda *args: dict(response))
    assert len(headers) == 2, "The ambiguity must contain two original header fields."
    # WHEN guarded acquisition completes its transport and byte policy.
    captured = htmlurl._fetch("https://example.com/data", kind="api", origin="https://other.test")
    # THEN the JS policy can decide same/cross-origin CORS without transport erasure.
    assert (captured["headers"], captured["body"]) == (
        headers + (("Content-Length", "4"),), b"data",
    ), "Transport must preserve duplicate CORS fields for the owning JS policy."


@pytest.mark.parametrize("policy", ["default-src 'none'", ""])
def test_js_main_response_csp_presence_marks_valid_dom_partial(htmlurl, monkeypatch, tmp_path, policy):
    # GIVEN valid captured HTML and a main-response CSP field, including empty policy.
    from brewdoc import htmljs

    url = "https://example.com/"
    body = b"<html><body><p>article</p></body></html>"
    snapshot = body.replace(b"<html>", b"<html><head></head>")
    _, (code, receipt, markdown) = converted(tmp_path, url, ".html", snapshot)
    acquisition = static_page(url, body, snapshot) | JS_ENVELOPE | {
        "engine": RAN_ENGINE, "capture_status": "partial", "pending": SETTLED,
        "errors": [{"category": "csp_policy_unsupported", "resource_url": None}], "error_count": 1,
        "counts": {"requests": 0, "promise_jobs": 0, "timer_callbacks": 0},
        "snapshot": {"kind": "javascript_dom", "bytes": len(snapshot), "sha256": sha256(snapshot)}}
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmlurl, "_fetch", lambda *args, **kwargs: {
        "status": 200, "redirects": (), "final_url": url, "body": body, "entity": body,
        "body_sha256": hashlib.sha256(body).hexdigest(), "entity_sha256": hashlib.sha256(body).hexdigest(),
        "headers": (("Content-Type", "text/html"), ("Content-Security-Policy", policy)),
    })
    monkeypatch.setattr(htmljs, "render", lambda *args, **options: {
        "html": body.decode(), "capture_status": "settled", "errors": [], "error_count": 0,
        "pending": {"requests": 0, "timers": 0, "modules": 0, "promises": 0, "jobs": False},
        "counts": {"promise_jobs": 0, "timer_callbacks": 0},
    })
    assert (len(body), code) == (40, 0), "The synthetic captured document must stay fixed and convert locally."
    # WHEN actual URL orchestration converts the valid DOM.
    result = htmlurl._run_url(url, render_js=True)
    # THEN unsupported CSP is visible instead of claiming settled browser policy.
    assert rendering_result(result) == (
        0, expected_url_success(receipt, acquisition), markdown,
    ), "Main-response CSP must mark useful DOM partial and still convert."


@pytest.mark.parametrize("render_js,envelope", [(False, {}), (True, JS_ENVELOPE)], ids=["static", "javascript"])
def test_url_refusal_pending_envelope_retains_unknown_promise_state(htmlurl, render_js, envelope):
    # GIVEN a URL rejected before any script execution.
    assert htmlurl._acquisition(render_js)["capture_status"] == "refused", "The initial envelope must start refused."
    # WHEN actual orchestration rejects a non-HTTP scheme.
    result = htmlurl._run_url("file:///private", render_js=render_js)
    # THEN unobserved promise state is null rather than implicitly complete.
    assert result == (1, invalid_url("URL scheme refused", **envelope), ""), \
        "Pre-execution refusals must retain the complete unknown-work envelope."


@pytest.mark.parametrize("encoding", ["identity", "gzip"])
def test_transferred_and_decoded_body_accept_the_exact_inclusive_limit(htmlurl, monkeypatch, encoding):
    # GIVEN a response whose decoded content reaches the allowed byte boundary
    body = b"a" * 64
    entities = {"identity": body, "gzip": gzip.compress(body, mtime=0)}
    entity = entities[encoding]
    response = Response(entity, (("Content-Encoding", encoding), ("Content-Length", str(len(entity)))))
    monkeypatch.setattr(htmlurl, "_BODY_LIMIT", 64)
    assert len(body) == 64, "the decoded body must sit exactly on the inclusive boundary"
    # WHEN the bounded response reader consumes the entity
    captured = htmlurl._read_response(response, time.monotonic() + 30)
    # THEN entity identity and decoded bytes both survive without truncation
    assert captured == (entity, body), "exact-limit bodies must retain original and decompressed bytes"


@pytest.mark.parametrize("entity,headers", [
    (b"a" * 65, (("Content-Encoding", "identity"),)),
    (gzip.compress(b"a" * 65, mtime=0), (("Content-Encoding", "gzip"),)),
    (b"x", (("Content-Encoding", "br"),)),
    (b"not-gzip", (("Content-Encoding", "gzip"),)),
    (b"a", (("Content-Length", "65"),)),
    (b"a", (("Content-Length", "1"), ("Content-Length", "2"))),
], ids=["entity-one-over", "decompressed-one-over", "unsupported-encoding", "corrupt-gzip",
        "declared-length-one-over", "conflicting-lengths"])
def test_response_entity_decompression_and_header_bounds_refuse(htmlurl, monkeypatch, entity, headers):
    # GIVEN an over-budget body, corrupt encoding or contradictory entity metadata
    response = Response(entity, headers)
    monkeypatch.setattr(htmlurl, "_BODY_LIMIT", 64)
    assert response.stream.tell() == 0, "the response must start unread"
    # WHEN the bounded response reader acquires bytes
    with pytest.raises(BrewdocError) as refusal:
        htmlurl._read_response(response, time.monotonic() + 30)
    # THEN the caller receives a hard failure rather than a truncated accepted document
    assert isinstance(refusal.value, BrewdocError), "invalid transport bytes must be a hard acquisition refusal"


def test_expired_body_deadline_refuses_before_another_read(htmlurl):
    # GIVEN unread entity bytes after the shared acquisition deadline
    response = Response(b"<p>late</p>")
    assert response.read_sizes == [], "deadline test must start with no response read"
    # WHEN attempting to read after the total deadline
    with pytest.raises(htmlurl.URLTimeoutError):
        htmlurl._read_response(response, time.monotonic() - 1)
    # THEN no late blocking body operation starts
    assert response.read_sizes == [], "an expired total budget must refuse before socket reads"


def test_https_redirect_downgrade_refuses_before_following_destination(htmlurl, monkeypatch):
    # GIVEN a public HTTPS response redirecting to cleartext HTTP
    calls = []
    hop = {"status": 302, "headers": (("Location", "http://example.com/plain"),),
           "entity": b"", "body": b""}
    monkeypatch.setattr(htmlurl, "_request", lambda url, *args: (calls.append(url), hop)[1])
    assert calls == [], "redirect acquisition must start without an outgoing hop"
    # WHEN the static fetch follows redirect policy
    with pytest.raises(BrewdocError):
        htmlurl._fetch("https://example.com/start")
    # THEN the insecure destination is never requested
    assert calls == ["https://example.com/start"], "HTTPS downgrade must stop before a second request"


@pytest.mark.parametrize("status", [300, 304, 400, 401, 403, 407, 429, 500])
def test_non_success_and_unapproved_redirect_statuses_refuse_without_retry(htmlurl, monkeypatch, status):
    # GIVEN an unsuccessful or unsupported status and a tempting Location header
    calls = []
    hop = {"status": status, "headers": (("Location", "https://example.com/other"),),
           "entity": b"<p>blocked</p>", "body": b"<p>blocked</p>"}
    monkeypatch.setattr(htmlurl, "_request", lambda url, *args: (calls.append(url), hop)[1])
    assert calls == [], "status refusal must start before acquisition"
    # WHEN static acquisition receives the status
    with pytest.raises(BrewdocError):
        htmlurl._fetch("https://example.com/start")
    # THEN there is one attempted hop and no retry or unsupported redirect
    assert calls == ["https://example.com/start"], "failed final statuses must refuse without retry"


def test_redirect_hops_are_bounded_instead_of_retrying_forever(htmlurl, monkeypatch):
    # GIVEN a redirect chain that never returns a document
    calls = []
    def redirect(url, *args):
        calls.append(url)
        return {"status": 302, "headers": (("Location", f"/hop{len(calls)}"),),
                "entity": b"", "body": b""}

    monkeypatch.setattr(htmlurl, "_request", redirect)
    assert calls == [], "redirect loop must start with no attempted requests"
    # WHEN static acquisition tries to follow the chain
    with pytest.raises(BrewdocError):
        htmlurl._fetch("https://example.com/start")
    # THEN at most ten redirect destinations are requested after the original page
    assert calls == ["https://example.com/start"] + [f"https://example.com/hop{index}" for index in range(1, 11)], "ten redirect hops are inclusive"


@pytest.mark.parametrize("headers,body,stage", [
    ((("Content-Type", "application/xml"),), b"<p>x</p>", "media"),
    ((), b"x", "media"),
    ((("Content-Type", "text/html"), ("Content-Type", "text/plain")), b"<p>x</p>", "media"),
    ((("Content-Type", "text/html; charset=shift_jis"),), b"<p>\x81</p>", "encoding"),
], ids=["xml", "missing-type", "duplicate-type", "invalid-shift-jis"])
def test_main_document_refuses_unsupported_ambiguous_or_undecodable_html(htmlurl, monkeypatch, headers, body, stage):
    # GIVEN successful transport carrying unsupported, ambiguous or undecodable HTML
    hop = {"status": 200, "headers": headers, "entity": body, "body": body}
    monkeypatch.setattr(htmlurl, "_request", lambda *args: hop)
    assert type(body) is bytes, "transport must supply raw bytes before document decoding"
    # WHEN the main-document policy accepts or refuses the resource
    with pytest.raises(BrewdocError) as refusal:
        htmlurl._fetch("https://example.com/page")
    # THEN each refusal names the media or encoding stage that rejected it
    assert getattr(refusal.value, "acquisition_stage", None) == stage, \
        "HTML media and decoding refusals must keep their stage"


def test_snapshot_resolves_inert_targets_against_final_page_and_source_base(htmlurl):
    # GIVEN a redirected page with a relative base, Unicode content and inert targets
    source = '<html><head><base href="../assets/"></head><body><a href="guide?q=1">café</a><img src="img.png"></body></html>'
    assert source.count("<base ") == 1, "this source must declare one effective base"
    # WHEN URL-only snapshot preparation freezes resolved inert references
    snapshot, effective_base = htmlurl._snapshot(source, "https://example.com/docs/final.html")
    targets = Targets()
    targets.feed(snapshot.decode("utf-8"))
    # THEN relative targets use the declared final-page base without any resource acquisition
    assert (effective_base, targets.targets) == (
        "https://example.com/assets/",
        [("base", "href", "https://example.com/assets/"),
         ("a", "href", "https://example.com/assets/guide?q=1"),
         ("img", "src", "https://example.com/assets/img.png")]
    ), "the frozen snapshot must retain an explicit base and resolved inert targets"


@pytest.mark.parametrize("base", ["file:///etc/", "javascript:alert(1)", "https://user:secret@example.com/", "https://example.com:444/"])
def test_snapshot_refuses_unsupported_or_unsafe_source_base(htmlurl, base):
    # GIVEN a source base that changes relative references into an unsupported destination
    source = f'<base href="{base}"><p>content</p>'
    assert source.startswith("<base "), "base refusal requires a source declaration"
    # WHEN snapshot preparation validates relative-reference resolution
    with pytest.raises(BrewdocError) as refusal:
        htmlurl._snapshot(source, "https://example.com/docs/page")
    # THEN unsupported bases do not become silently accepted snapshot provenance
    assert isinstance(refusal.value, htmlurl.URLPolicyError), "unsafe source bases must refuse snapshot preparation"


@pytest.mark.parametrize("base", [pytest.param("http://[", id="unparseable"),
                                  pytest.param("http://a b/", id="syntax-invalid")])
def test_invalid_source_base_is_ignored_by_static_url_capture(htmlurl, monkeypatch, base):
    # GIVEN acquired main HTML whose base cannot be parsed and whose link is relative
    body = f'<html><head><base href="{base}"></head><body><p>See <a href="guide?q=1">guide</a></p></body></html>'.encode()
    monkeypatch.setattr(htmlurl, "_fetch", lambda url, *, kind="html", **options: _html_response(body, **options))
    # WHEN static acquisition snapshots and converts the page
    code, receipt, markdown = htmlurl._run_url(URL, timeout=10)
    acquisition = receipt["acquisition"]
    # THEN the document URL stays the base, as browsers ignore an invalid base
    assert (code, readable_markdown(markdown).partition(CHAPTER)[2], acquisition["capture_status"], acquisition["refusal_stage"],
            acquisition["errors"], acquisition["effective_base_url"]) == (
        0, "See [guide](https://fixture.test/guide?q=1)\n", "static", None, [], URL,
    ), "an invalid <base href> must be ignored, not refuse the capture at snapshot"


def test_pinned_https_connection_verifies_hostname_and_keeps_tls_required(htmlurl, monkeypatch):
    # GIVEN one approved address and a different original HTTPS hostname
    stream = Socket()
    tls = []
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: stream)
    monkeypatch.setattr(truststore.SSLContext, "wrap_socket", lambda context, sock, *, server_hostname, **options:
                        (tls.append((server_hostname, type(context), context.check_hostname, context.verify_mode)),
                         sock)[1])
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    assert stream.connections == [], "pinning test must start without a socket connection"
    # WHEN the transport opens the approved numeric endpoint
    connection = htmlurl._connect("https://example.com/a", "93.184.216.34", 130.0)
    connection.close()
    # THEN the peer is pinned while original-host SNI and certificate verification remain enabled
    assert (stream.connections, stream.timeouts, tls, stream.closed) == (
        [("93.184.216.34", 443)], [30.0, 30.0, 30.0], [("example.com", truststore.SSLContext, True, ssl.CERT_REQUIRED)],
        True,
    ), "numeric connection must verify the original host against the OS trust store and close its socket"


def test_closed_connection_refuses_a_second_request_instead_of_reconnecting_by_name(htmlurl, monkeypatch):
    # GIVEN a pinned connection that is closed, and a recorder in place of a connect by host name
    reconnects = []
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: Socket())
    monkeypatch.setattr(http.client.HTTPConnection, "connect", lambda self: reconnects.append(self.host))
    connection = htmlurl._connect("http://example.com/a", "93.184.216.34", time.monotonic() + 30)
    connection.close()
    assert connection.sock is None, "the pinned socket must be gone"
    # WHEN another request uses it
    with pytest.raises(Exception) as refusal:
        connection.request("GET", "/a")
    # THEN it refuses without any connect that would skip the address checks
    assert (refusal.type, reconnects) == (http.client.NotConnected, []), "a request must never open its own connection"


def test_https_connection_offers_exactly_http11_alpn_on_the_context_it_wraps_with(htmlurl, monkeypatch):
    # GIVEN an approved address and recorders for ALPN offers and the wrapping TLS context
    stream = Socket()
    offers, wrapped = [], []
    offer = truststore.SSLContext.set_alpn_protocols
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: stream)
    monkeypatch.setattr(truststore.SSLContext, "set_alpn_protocols", lambda context, protocols:
                        (offers.append((context, list(protocols))), offer(context, protocols))[1])
    monkeypatch.setattr(truststore.SSLContext, "wrap_socket", lambda context, sock, **options:
                        (wrapped.append(context), sock)[1])
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    assert (offers, wrapped) == ([], []), "ALPN test must start before any TLS context exists"
    # WHEN the transport opens the approved HTTPS endpoint
    connection = htmlurl._connect("https://example.com/", "93.184.216.34", 130.0)
    connection.close()
    # THEN the one wrapping context offers only http/1.1, the protocol http.client speaks
    assert [(context is wrapped[0], protocols) for context, protocols in offers] == [(True, ["http/1.1"])], \
        "the TLS handshake must offer exactly ALPN http/1.1 so ClientHello-fingerprinting edges answer"


@pytest.mark.parametrize("peer", ["127.0.0.1", "8.8.8.8", "::ffff:93.184.216.34"])
def test_actual_peer_must_match_the_approved_numeric_destination(htmlurl, monkeypatch, peer):
    # GIVEN a socket reporting a private or different public peer after connect
    stream = Socket(peer)
    tls = []
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: stream)
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", lambda *args, **kwargs: tls.append(kwargs))
    assert stream.closed is False, "peer test must begin with an open fake socket"
    # WHEN production transport verifies the actual endpoint
    with pytest.raises(htmlurl.URLPolicyError):
        htmlurl._connect("https://example.com/", "93.184.216.34", time.monotonic() + 30)
    # THEN mismatch is a containment failure before TLS and the socket is closed
    assert (stream.connections, tls, stream.closed) == (
        [("93.184.216.34", 443)], [], True
    ), "a changed actual peer must never be accepted or sent to TLS"


def test_certificate_failure_closes_the_pinned_socket_without_plaintext_retry(htmlurl, monkeypatch):
    # GIVEN an approved peer whose TLS certificate verification fails
    stream = Socket()
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: stream)

    def reject_certificate(*args, **kwargs):
        raise ssl.SSLCertVerificationError("synthetic certificate mismatch")

    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", reject_certificate)
    assert stream.connections == [], "TLS refusal must start before connecting"
    # WHEN the pinned HTTPS connection validates its certificate
    with pytest.raises(ssl.SSLCertVerificationError):
        htmlurl._connect("https://example.com/", "93.184.216.34", time.monotonic() + 30)
    # THEN no retry or plaintext fallback occurs and the failed socket is closed
    assert (stream.connections, stream.closed) == (
        [("93.184.216.34", 443)], True
    ), "TLS verification failure must retain the failure and release the numeric connection"


def test_static_body_hashes_keep_transferred_gzip_separate_from_decoded_html(htmlurl, monkeypatch):
    # GIVEN a compressed entity with independently known decoded bytes
    body = b"<p>frozen</p>"
    entity = gzip.compress(body, mtime=0)
    hop = {"status": 200, "headers": (("Content-Type", "text/html"),
           ("Content-Encoding", "gzip")), "entity": entity, "body": body}
    monkeypatch.setattr(htmlurl, "_request", lambda *args: dict(hop))
    assert len(entity) == 33, "the synthetic gzip entity identity must remain stable"
    # WHEN acquisition records frozen response provenance
    captured = htmlurl._fetch("https://example.com/frozen")
    # THEN response and decoded hashes identify their respective bytes without relabeling the snapshot
    assert captured == dict(hop, headers=(("Content-Type", "text/html"), ("Content-Length", "13")),
        requested_url="https://example.com/frozen",
        final_url="https://example.com/frozen", entity_sha256=hashlib.sha256(entity).hexdigest(),
        body_sha256="097e091696d8a165038f7d132954453433b8f76f562f09fad5fade79adb0e395", redirects=()
    ), "gzip entity and decoded HTML hashes must describe distinct original byte streams"


def test_get_uses_one_dns_result_original_host_and_no_fragment_or_ambient_credentials(htmlurl, monkeypatch):
    # GIVEN a public DNS answer plus ambient proxy and credentials that URL mode must ignore
    response = Response(b"<p>public</p>", (("Content-Type", "text/html"),))
    response.status = 200
    connection = Connection(response)
    resolutions, connects = [], []
    monkeypatch.setenv("HTTPS_PROXY", "http://user:secret@127.0.0.1:3128")
    monkeypatch.setenv("HTTP_PROXY", "http://user:secret@127.0.0.1:3128")
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args:
                        (resolutions.append(args[:2]), ("93.184.216.34", "8.8.8.8"))[1])
    monkeypatch.setattr(htmlurl, "_connect", lambda url, address, deadline, connect_deadline=None:
                        (connects.append((url, address)), connection)[1])
    assert connection.requests == [], "no request may precede destination validation"
    # WHEN the true single-hop transport constructs and executes its GET
    captured = htmlurl._request("https://example.com/a?token=secret#local", time.monotonic() + 30, "text/html")
    # THEN numeric pinning and request identity exclude the fragment, proxies, cookies and authorization
    assert (resolutions, connects, connection.requests, captured, connection.sock.closed) == (
        [("example.com", 443)], [("https://example.com/a?token=secret#local", "93.184.216.34")],
        [("GET", "/a?token=secret", {"Host": "example.com", "User-Agent": htmlurl._USER_AGENT,
          "Accept": "text/html", "Accept-Encoding": "gzip", "Connection": "close"})],
        {"status": 200, "headers": (("Content-Type", "text/html"),),
         "entity": b"<p>public</p>", "body": b"<p>public</p>"}, True
    ), "the guarded GET must preserve Host while ignoring ambient proxy credentials and fragments"


def test_private_dns_hard_failure_preserves_existing_output_and_exact_safe_receipt(htmlurl, monkeypatch, tmp_path):
    # GIVEN an existing destination and a hostname that resolves to a private address
    out = tmp_path / "existing.md"
    out.write_bytes(b"previous output\n")
    requested = "https://example.com/page?token=secret"
    shown = "https://example.com/page?token=[redacted]"
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("127.0.0.1",))
    assert out.read_bytes() == b"previous output\n", "hard refusal must begin with retained prior output"
    # WHEN the URL orchestration applies its real DNS containment policy
    result = htmlurl._run_url(requested, out)
    expected = {
        "file_ok": False, "route": "html", "reason": "URL private or special-use destination refused",
        "source": shown, "out": None, "receipt_schema": "brewdoc.receipt/2",
        "unit_kind": "chapter", "units": 0, "tables": 0, "text_regions": 0,
        "columns_split": 0, "dropped": zero_tally()["dropped"], "broken_ligature_words": 0,
        "not_carried": HTML_OMISSIONS,
        "acquisition": {
            "mode": "static", "requested_url": shown, "final_url": None,
            "effective_base_url": None, "url_sha256": hashlib.sha256(requested.encode()).hexdigest(),
            "response": {"entity_bytes": None, "entity_sha256": None, "body_bytes": None, "body_sha256": None},
            "snapshot": {"kind": None, "bytes": None, "sha256": None}, "engine": None,
            "capture_status": "refused", "errors": [{"category": "dns", "resource_url": shown}],
            "error_count": 1, "pending": {"requests": None, "timers": None, "modules": None, "promises": None, "jobs": None},
            "counts": {"requests": 1, "promise_jobs": 0, "timer_callbacks": 0},
            "unsupported_resources": ["scripts", "stylesheets", "images", "subframes", "media", "browser_state"],
            "refusal_stage": "dns", "soft_window_seconds": None,
            "soft_window_origin": None, "timeout_seconds": 30.0, "http_status": None, "redirect_count": 0,
            "challenge": None, "charset": None, "charset_source": None, "render_js": None,
        },
        "hint": "Private addresses are refused. Save the page as .html and convert the file.",
    }
    # THEN the whole refusal is sanitized and no snapshot or output is published
    assert (result, out.read_bytes(), sorted(path.name for path in tmp_path.iterdir())) == (
        (1, expected, ""), b"previous output\n", ["existing.md"]
    ), "private-DNS refusal must preserve prior bytes and publish only the safe exact URL receipt"


def test_tls_handshake_receives_only_the_deadline_remaining_after_connect(htmlurl, monkeypatch):
    # GIVEN a connect that consumes 4.9 seconds of a five-second overall deadline
    clock = {"now": 100.0}
    stream = Socket()
    tls_options = []

    def slow_connect(address):
        stream.connections.append(address)
        clock["now"] = 104.9

    monkeypatch.setattr(stream, "connect", slow_connect)
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: stream)
    monkeypatch.setattr(truststore.SSLContext, "wrap_socket", lambda context, sock, **options:
                        (tls_options.append(options), sock)[1])
    assert clock["now"] == 100.0, "deadline regression must start with the complete five-second budget"
    # WHEN connect succeeds and production transport starts the TLS handshake
    connection = htmlurl._connect("https://example.com/", "93.184.216.34", 105.0)
    connection.close()
    # THEN explicit handshake receives only the remaining 100 ms and cannot reuse the connect timeout
    assert (tls_options, [round(value, 6) for value in stream.handshakes], stream.closed) == (
        [{"server_hostname": "example.com", "do_handshake_on_connect": False}], [0.1], True
    ), "TLS must recompute the overall deadline after numeric connect and before the blocking handshake"


def test_malformed_url_refusal_never_echoes_userinfo_like_path_secrets(htmlurl, tmp_path):
    # GIVEN invalid URL grammar that hides apparent credentials in a path
    out = tmp_path / "retained.md"
    out.write_bytes(b"prior output")
    assert out.read_bytes() == b"prior output", "redaction refusal must preserve a preexisting output"
    # WHEN the explicit URL boundary rejects the malformed destination
    result = htmlurl._run_url("https:///user:secret@example.com/?token=secret", out)
    # THEN malformed source text is represented by a placeholder rather than leaked in provenance
    assert (result, out.read_bytes()) == ((1, invalid_url(), ""), b"prior output"), \
        "invalid URL grammar must never publish path-embedded credentials or secret query values"


CONTENT_TYPES = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HTML_TYPE = ("Content-Type", "text/html")
OCTET = ("Content-Type", "application/octet-stream")
PENDING = {"requests": None, "timers": None, "modules": None, "promises": None, "jobs": None}
STATIC_RESOURCES = ["scripts", "stylesheets", "images", "subframes", "media", "browser_state"]
SECRET_URL = "https://example.com/start?token=secret"
SECRET_SHOWN = "https://example.com/start?token=[redacted]"
PRIVET_HTML = "<html><head></head><body><p>Привет</p></body></html>".encode()
MALFORMED_DISPOSITION = "attachment; ;filename*;filename*0*"
NUL_DISPOSITION = "attachment; filename*0*=utf-8\x00'';x%)"
REAL_SOCKET = socket.socket
PRIVET_META_HTML = '<html><head><meta charset="utf-8"></head><body><p>Привет</p></body></html>'.encode()


def sha256(data: bytes) -> str:
    """Return the hex SHA-256 digest of `data`."""
    return hashlib.sha256(data).hexdigest()


def pdf_bytes(path):
    """Return a one-page synthetic PDF."""
    return selfcheck.synthetic_pdf([text_op(72, 700, "Quarterly report")])


def packaged(path, build):
    """Add the content-types part that OOXML magic detection requires."""
    build(path)
    with zipfile.ZipFile(path, "a") as package:
        package.writestr("[Content_Types].xml", CONTENT_TYPES)
    return path.read_bytes()


def docx_bytes(path):
    """Return a one-paragraph DOCX package."""
    return packaged(path, lambda target: docx(target, "<w:p><w:r><w:t>Quarterly report</w:t></w:r></w:p>"))


def xlsx_bytes(path):
    """Return the one-sheet zones workbook package."""
    return packaged(path, zones_book)


def text_bytes(path):
    """Return one UTF-8 text line."""
    return "Quarterly report\n".encode()


def ok(headers, body):
    """Return one successful guarded response."""
    return {"status": 200, "headers": headers, "entity": body, "body": body}


def moved(location):
    """Return one 302 redirect response."""
    return {"status": 302, "headers": (("Location", location),), "entity": b"", "body": b""}


def serve(htmlurl, monkeypatch, hops):
    """Answer each guarded request from a URL -> response table and record request order."""
    calls = []
    monkeypatch.setattr(htmlurl, "_request", lambda url, *args, **options: (calls.append(url), dict(hops[url]))[1])
    return calls


def record_snapshots(htmlurl, monkeypatch):
    """Record the frozen snapshot name and bytes handed to local conversion."""
    snapshots = []
    convert = htmlurl.run

    def spy(path, out=None, **options):
        snapshots.append((path.name, path.read_bytes()))
        return convert(path, out, **options)

    monkeypatch.setattr(htmlurl, "run", spy)
    return snapshots


def converted(tmp_path, url, suffix, snapshot):
    """Convert `snapshot` locally under the `url-<sha16><suffix>` name URL mode must use."""
    folder = tmp_path / "expected"
    folder.mkdir()
    local = folder / ("url-%s%s" % (sha256(url.encode())[:16], suffix))
    local.write_bytes(snapshot)
    return local.name, rendering_result(run(local))


def document_acquisition(url, final_url, body, snapshot, requests=1, http_status=200, redirect_count=0):
    """Return the exact static acquisition envelope of one converted URL document."""
    return {"mode": "static", "requested_url": url, "final_url": final_url, "effective_base_url": None,
            "url_sha256": sha256(url.encode()),
            "response": {"entity_bytes": len(body), "entity_sha256": sha256(body),
                         "body_bytes": len(body), "body_sha256": sha256(body)},
            "snapshot": {"kind": "document", "bytes": len(snapshot), "sha256": sha256(snapshot)},
            "engine": None, "capture_status": "static", "errors": [], "error_count": 0,
            "pending": PENDING, "counts": {"requests": requests, "promise_jobs": 0, "timer_callbacks": 0},
            "unsupported_resources": STATIC_RESOURCES, "refusal_stage": None,
            "soft_window_seconds": None, "soft_window_origin": None, "timeout_seconds": 30.0,
            "http_status": http_status, "redirect_count": redirect_count, "challenge": None,
            "charset": None, "charset_source": None, "render_js": None}


def refused(route, shown, url, stage, resource_url, **changes):
    """Return the exact static refusal receipt for `route`; `changes` replace acquisition keys."""
    acquisition = {
        "mode": "static", "requested_url": shown, "final_url": None, "effective_base_url": None,
        "url_sha256": sha256(url.encode()),
        "response": {"entity_bytes": None, "entity_sha256": None, "body_bytes": None, "body_sha256": None},
        "snapshot": {"kind": None, "bytes": None, "sha256": None}, "engine": None,
        "capture_status": "refused", "errors": [{"category": stage, "resource_url": resource_url}],
        "error_count": 1, "pending": PENDING, "counts": {"requests": 1, "promise_jobs": 0, "timer_callbacks": 0},
        "unsupported_resources": STATIC_RESOURCES, "refusal_stage": stage,
        "soft_window_seconds": None, "soft_window_origin": None, "timeout_seconds": 30.0,
        "http_status": None, "redirect_count": 0, "challenge": None, "charset": None,
        "charset_source": None, "render_js": None}
    return {"file_ok": False, "route": route.name, "reason": "URL acquisition refused during %s" % stage,
            "source": shown, "out": None, "receipt_schema": "brewdoc.receipt/2",
            "unit_kind": route.unit_kind, "units": 0, "tables": 0, "text_regions": 0,
            "columns_split": 0, "dropped": zero_tally()["dropped"], "broken_ligature_words": 0,
            "not_carried": list(route.not_carried), "acquisition": acquisition | changes,
            "hint": "Try again later, or download the page and convert it from disk."}


def because(reason):
    """Return the receipt fields of a listed reason; test_html_url_refusals.py checks the hints themselves."""
    by_status = {"URL HTTP status refused: %d" % status: hint for status, hint in _STATUSES.items()}
    listed = (hint for template, hint in REASONS.items()
              if re.fullmatch(re.escape(template).replace("%s", ".+").replace("%d", r"\d+"), reason))
    return {"reason": reason, "hint": by_status.get(reason) or next(listed)}


def invalid_url(reason="URL host refused", **changes):
    """Return the exact HTML refusal of a URL rejected before any request; `changes` replace acquisition keys."""
    return dict(refused(ROUTES[".html"], "[invalid URL]", "", "url", None, requested_url=None, url_sha256=None,
                        counts={"requests": 0, "promise_jobs": 0, "timer_callbacks": 0}, **changes),
                **because(reason))


def failing(make):
    """Return a double that raises a fresh exception from `make` on every call."""
    def fail(*args, **options):
        raise make()
    return fail


def dial(attempts, *outcomes):
    """Record each connect address and slice, then run the next outcome in order."""
    pending = list(outcomes)

    def connect(url, address, deadline, connect_deadline=None):
        attempts.append((address, connect_deadline))
        return pending.pop(0)()

    return connect


def connect_failure(htmlurl):
    """Return a double for a connect-phase failure as the fallback loop receives it."""
    return failing(lambda: htmlurl._error("URL connect failed", "connect"))


def served(body, headers=(HTML_TYPE,)):
    """Return a fresh connection double answering 200 with `body`."""
    response = Response(body, headers)
    response.status = 200
    return Connection(response)


class Unsent(Connection):
    """Fail while sending request bytes, before any response exists."""

    def request(self, *args, **options):
        raise BrokenPipeError("synthetic send failure")


class Reset(Response):
    """Fail the first body read like a peer reset after response headers."""

    status = 200

    def read(self, size):
        raise ConnectionResetError("synthetic reset")


class Upload(Connection):
    """Record POST bytes so a re-sent search body is visible."""

    def request(self, method, target, body, headers):
        self.requests.append((method, target, body))


@pytest.mark.parametrize("url,headers,build,suffix", [
    ("https://example.com/files/report", (("Content-Type", "application/pdf"),), pdf_bytes, ".pdf"),
    ("https://example.com/files/report", (("Content-Type", DOCX_TYPE),), docx_bytes, ".docx"),
    ("https://example.com/files/zones", (("Content-Type", XLSX_TYPE),), xlsx_bytes, ".xlsx"),
    ("https://example.com/download", (OCTET, ("Content-Disposition", 'attachment; filename="Report.PDF"')),
     pdf_bytes, ".pdf"),
    ("https://example.com/download", (OCTET, ("Content-Disposition",
     "attachment; filename*=UTF-8''%D0%BE%D1%82%D1%87%D0%B5%D1%82.docx")), docx_bytes, ".docx"),
    ("https://example.com/files/zones.XLSX", (OCTET,), xlsx_bytes, ".xlsx"),
    ("https://example.com/files/data.xlsx", (OCTET, ("Content-Disposition", 'attachment; filename="report.pdf"')),
     pdf_bytes, ".pdf"),
    ("https://example.com/notes", (("Content-Type", "text/plain; charset=utf-8"),), text_bytes, ".txt"),
    ("https://example.com/notes", (("Content-Type", "Text/Markdown"),), text_bytes, ".md"),
], ids=["pdf", "docx", "xlsx", "octet-disposition", "octet-rfc2231", "octet-url-suffix",
        "disposition-before-url", "text-plain", "text-markdown"])
def test_url_document_converts_through_its_detected_route_from_a_frozen_document_snapshot(
        htmlurl, monkeypatch, tmp_path, url, headers, build, suffix):
    # GIVEN one document response and its local conversion under the expected snapshot name
    body = build(tmp_path / ("source" + suffix))
    name, (code, receipt, markdown) = converted(tmp_path, url, suffix, body)
    calls = serve(htmlurl, monkeypatch, {url: ok(headers, body)})
    snapshots = record_snapshots(htmlurl, monkeypatch)
    assert code == 0, "the synthetic document must convert as a local file"
    # WHEN static URL acquisition receives the document
    result = htmlurl._run_url(url)
    # THEN the unchanged bytes convert through the detected route with a document receipt
    assert (rendering_result(result), calls, snapshots) == (
        (0, dict(receipt, source=url, receipt_schema="brewdoc.receipt/2",
                 acquisition=document_acquisition(url, url, body, body)), markdown),
        [url], [(name, body)],
    ), "URL documents must route by media type and convert their frozen bytes like a local file"


def test_url_document_with_render_js_records_javascript_as_not_applied(htmlurl, monkeypatch, tmp_path):
    # GIVEN a PDF response, an available JS runtime and an observable JS capture
    from brewdoc import htmljs

    url = "https://example.com/files/report"
    body = pdf_bytes(tmp_path)
    name, (code, receipt, markdown) = converted(tmp_path, url, ".pdf", body)
    serve(htmlurl, monkeypatch, {url: ok((("Content-Type", "application/pdf"),), body)})
    renders = []
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", lambda *args, **options: renders.append(args))
    acquisition = document_acquisition(url, url, body, body) | JS_ENVELOPE | {"capture_status": "not_applied"}
    assert code == 0, "the synthetic PDF must convert as a local file"
    # WHEN JS acquisition receives a document
    result = htmlurl._run_url(url, render_js=True)
    # THEN no script runs and the receipt records JS as not applied
    assert (rendering_result(result), renders) == (
        (0, dict(receipt, source=url, receipt_schema="brewdoc.receipt/2", acquisition=acquisition), markdown), [],
    ), "documents must skip JS capture and say so in the receipt"


@pytest.mark.parametrize("headers,build,suffix,reason", [
    ((("Content-Type", "application/pdf"),), docx_bytes, ".pdf",
     "URL document does not match its media type: labelled a PDF (.pdf), holds a Word document (.docx)"),
    ((("Content-Type", DOCX_TYPE),), pdf_bytes, ".docx",
     "URL document does not match its media type: labelled a Word document (.docx), holds a PDF (.pdf)"),
    ((("Content-Type", XLSX_TYPE),), lambda path: zones_book(path).read_bytes(), ".xlsx",
     "URL .xlsx content does not match its media type"),
], ids=["pdf-claims-zip", "docx-claims-pdf", "xlsx-without-content-types"])
def test_url_document_magic_mismatch_refuses_at_media_with_the_claimed_route(
        htmlurl, monkeypatch, tmp_path, headers, build, suffix, reason):
    # GIVEN a response whose bytes contradict its claimed document type
    url = "https://example.com/files/report"
    body = build(tmp_path / ("source" + suffix))
    calls = serve(htmlurl, monkeypatch, {url: ok(headers, body)})
    assert calls == [], "acquisition starts without a request"
    # WHEN static URL acquisition classifies the response
    result = htmlurl._run_url(url)
    # THEN it refuses at media and reports the claimed document route and the failing URL
    assert (result, calls) == (
        (1, dict(refused(ROUTES[suffix], url, url, "media", url, http_status=200),
                 **because(reason)), ""), [url]), \
        "magic mismatch must refuse at media under the detected route"


def test_url_document_with_article_refuses_at_options_after_classification(htmlurl, monkeypatch, tmp_path):
    # GIVEN a PDF response requested in article mode
    url = "https://example.com/files/report"
    body = pdf_bytes(tmp_path)
    calls = serve(htmlurl, monkeypatch, {url: ok((("Content-Type", "application/pdf"),), body)})
    response = {"entity_bytes": len(body), "entity_sha256": sha256(body),
                "body_bytes": len(body), "body_sha256": sha256(body)}
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition classifies the document
    result = htmlurl._run_url(url, article=True)
    # THEN article mode refuses with the trusted option message under the PDF route
    assert (result, calls) == ((1, dict(
        refused(ROUTES[".pdf"], url, url, "options", None, final_url=url, response=response, http_status=200),
        **because("--article is an HTML-only option")), ""), [url]), \
        "--article with a document URL must refuse at options with the detected route"


def test_url_text_transcoded_past_the_document_cap_refuses_at_resource(htmlurl, monkeypatch):
    # GIVEN a 50-byte windows-1252 text body that transcodes to 100 UTF-8 bytes over a 64-byte cap
    url = "https://example.com/notes"
    body = b"\xe9" * 50
    calls = serve(htmlurl, monkeypatch, {url: ok((("Content-Type", "text/plain; charset=windows-1252"),), body)})
    monkeypatch.setattr(htmlurl, "_AGGREGATE_LIMIT", 64)
    response = {"entity_bytes": len(body), "entity_sha256": sha256(body),
                "body_bytes": len(body), "body_sha256": sha256(body)}
    assert len(body.decode("cp1252").encode("utf-8")) == 100, "the transcoded snapshot must exceed the cap"
    # WHEN static URL acquisition freezes the text snapshot
    result = htmlurl._run_url(url)
    # THEN the oversized UTF-8 snapshot refuses at resource under the text route
    assert (result, calls) == (
        (1, dict(refused(ROUTES[".txt"], url, url, "resource", url, final_url=url, response=response,
                         http_status=200), **because("URL text snapshot byte limit exceeded: 64")), ""), [url],
    ), "a transcoded text snapshot over the document cap must refuse at resource"


def test_main_document_response_reads_up_to_the_document_cap_chosen_from_headers(htmlurl, monkeypatch):
    # GIVEN a 100-byte PDF over the 64-byte page cap but within the 128-byte document cap
    body = b"%PDF-" + b"a" * 95
    connection = served(body, (("Content-Type", "application/pdf"), ("Content-Length", "100")))
    monkeypatch.setattr(htmlurl, "_BODY_LIMIT", 64)
    monkeypatch.setattr(htmlurl, "_AGGREGATE_LIMIT", 128)
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34",))
    monkeypatch.setattr(htmlurl, "_connect", lambda *args: connection)
    assert len(body) == 100, "the body must sit between the two caps"
    # WHEN the main document request reads the response
    captured = htmlurl._request("https://example.com/report", time.monotonic() + 30, htmlurl._ACCEPT["html"])
    # THEN the document cap applies before the first read and the body is complete
    assert captured == {"status": 200, "headers": (("Content-Type", "application/pdf"), ("Content-Length", "100")),
                        "entity": body, "body": body}, "document media must read under the 32 MiB document cap"


def test_main_document_fetch_accepts_a_document_body_over_the_page_cap(htmlurl, monkeypatch):
    # GIVEN a 100-byte PDF response over the 64-byte page cap
    body = b"%PDF-" + b"a" * 95
    hop = ok((("Content-Type", "application/pdf"),), body)
    monkeypatch.setattr(htmlurl, "_request", lambda *args: dict(hop))
    monkeypatch.setattr(htmlurl, "_BODY_LIMIT", 64)
    assert len(body) == 100, "the body must exceed the page cap"
    # WHEN the main document fetch validates the response size
    captured = htmlurl._fetch("https://example.com/report")
    # THEN the post-read check uses the document cap for the main document
    assert captured == dict(hop, headers=(("Content-Type", "application/pdf"), ("Content-Length", "100")),
                            requested_url="https://example.com/report", final_url="https://example.com/report",
                            entity_sha256=sha256(body), body_sha256=sha256(body), redirects=()), \
        "the main document must not be refused by the 8 MiB page cap"


@pytest.mark.parametrize("target", [
    "/files/report.pdf", "/files/budget%202026%2Epdf", "/files/%E6%B8%AC%E5%AE%9A.%50%44%46",
], ids=["literal", "escaped-dot", "escaped-extension"])
def test_redirect_to_an_octet_stream_document_routes_by_the_final_url_suffix(htmlurl, monkeypatch, tmp_path, target):
    # GIVEN a download URL redirecting to an octet-stream PDF path
    url = "https://example.com/download"
    final = "https://example.com" + target
    body = pdf_bytes(tmp_path)
    name, (code, receipt, markdown) = converted(tmp_path, url, ".pdf", body)
    calls = serve(htmlurl, monkeypatch, {url: moved(target), final: ok((OCTET,), body)})
    assert code == 0, "the synthetic PDF must convert as a local file"
    # WHEN static URL acquisition follows the redirect
    result = htmlurl._run_url(url)
    # THEN the final URL suffix routes the document and the snapshot keeps the requested URL hash
    assert (rendering_result(result), calls) == (
        (0, dict(receipt, source=url, receipt_schema="brewdoc.receipt/2",
                 acquisition=document_acquisition(url, final, body, body, requests=2, redirect_count=1)), markdown),
        [url, final],
    ), "a redirect to a document must convert it through the PDF route"


def test_url_success_records_the_final_main_document_status_and_redirect_count(htmlurl, monkeypatch, tmp_path):
    # GIVEN one redirect to a PDF answered with the non-200 success status 203
    url = "https://example.com/download"
    final = "https://example.com/files/report.pdf"
    body = pdf_bytes(tmp_path)
    _, (code, receipt, markdown) = converted(tmp_path, url, ".pdf", body)
    calls = serve(htmlurl, monkeypatch, {url: moved("/files/report.pdf"), final: dict(ok((OCTET,), body), status=203)})
    assert code == 0, "the synthetic PDF must convert as a local file"
    # WHEN static URL acquisition follows the redirect
    result = htmlurl._run_url(url)
    # THEN the receipt carries the final 203 status and one redirect
    assert (rendering_result(result), calls) == (
        (0, dict(receipt, source=url, receipt_schema="brewdoc.receipt/2",
                 acquisition=document_acquisition(url, final, body, body, requests=2, http_status=203,
                                                  redirect_count=1)), markdown),
        [url, final],
    ), "success receipts must record the final main-document status and redirect count"


@pytest.mark.parametrize("location,target", [
    ("/a b", "https://example.com/a%20b"),
    ("\t /a b\r\n", "https://example.com/a%20b"),
    ("/caf\xc3\xa9 menu", "https://example.com/café%20menu"),
    ("/a\xa0b", "https://example.com/a%A0b"),
    ("/x　y", "https://example.com/x%E3%80%80y"),
], ids=["raw-space", "outer-whitespace", "utf8-bytes", "invalid-utf8-byte", "ideographic-space"])
def test_redirect_location_whitespace_is_percent_encoded_before_validation(htmlurl, monkeypatch, location, target):
    # GIVEN a redirect whose Location carries raw whitespace or header-decoded bytes
    start = "https://example.com/start"
    calls = serve(htmlurl, monkeypatch, {start: moved(location), target: ok((HTML_TYPE,), b"<p>x</p>")})
    assert calls == [], "acquisition starts without a request"
    # WHEN static acquisition follows the redirect
    captured = htmlurl._fetch(start)
    # THEN the target is normalized like a browser and then fetched
    assert (calls, captured["final_url"], captured["redirects"]) == ([start, target], target, (start,)), \
        "Location whitespace must be percent-encoded instead of refusing the redirect"


TARGET = "URL redirect target refused"
UNPROVED = "URL document format not recognized"
DISPOSITION = "URL content disposition refused"
ENCODING = "URL html encoding refused"
LIMIT = "URL redirect limit exceeded after 10 hops (last status %d)"


def redirect_chain(last_status):
    """Return eleven redirects from SECRET_URL whose last hop answers `last_status`."""
    hops = {SECRET_URL: moved("/hop1")}
    hops.update({"https://example.com/hop%d" % index: moved("/hop%d" % (index + 1)) for index in range(1, 11)})
    hops["https://example.com/hop10"]["status"] = last_status
    return hops


@pytest.mark.parametrize("hops,stage,reason,resource_url,requests,http_status,redirect_count", [
    ({SECRET_URL: moved("/a%")}, "redirect", TARGET, SECRET_SHOWN, 1, 302, 0),
    ({SECRET_URL: moved("/a\\b")}, "redirect", TARGET, SECRET_SHOWN, 1, 302, 0),
    ({SECRET_URL: moved("https://user:pw@example.com/")}, "redirect", TARGET, SECRET_SHOWN, 1, 302, 0),
    ({SECRET_URL: moved("http://example.com/plain")}, "redirect", "URL HTTPS downgrade refused",
     SECRET_SHOWN, 1, 302, 0),
    ({SECRET_URL: moved("/next"), "https://example.com/next": dict(ok((HTML_TYPE,), b""), status=404)},
     "status", "URL HTTP status refused: 404", "https://example.com/next", 2, 404, 1),
    ({SECRET_URL: ok((("Content-Type", "application/zip"),), b"PK\x03\x04")}, "media", UNPROVED,
     SECRET_SHOWN, 1, 200, 0),
    ({SECRET_URL: ok((OCTET, ("Content-Disposition", 'attachment; filename="a.pdf"'),
                      ("Content-Disposition", 'attachment; filename="b.pdf"')), b"%PDF-")},
     "media", "URL duplicate content-disposition header refused", SECRET_SHOWN, 1, 200, 0),
    ({SECRET_URL: ok((("Content-Type", "text/html; charset=x-bogus"),), b"<p>x</p>")}, "encoding", ENCODING,
     SECRET_SHOWN, 1, 200, 0),
    ({SECRET_URL: ok((("Content-Type", "text/html; charset=iso-2022-kr"),), b"<p>x</p>")},
     "encoding", ENCODING, SECRET_SHOWN, 1, 200, 0),
    ({SECRET_URL: ok((("Content-Type", "text/html; charset=utf-8; charset=koi8-r"),), b"<p>x</p>")},
     "encoding", "URL charset declared more than once", SECRET_SHOWN, 1, 200, 0),
    ({SECRET_URL: ok((OCTET, ("Content-Disposition", MALFORMED_DISPOSITION)), b"%PDF-")}, "media", DISPOSITION,
     SECRET_SHOWN, 1, 200, 0),
    ({SECRET_URL: ok((OCTET, ("Content-Disposition", NUL_DISPOSITION)), b"%PDF-")}, "media", DISPOSITION,
     SECRET_SHOWN, 1, 200, 0),
    ({SECRET_URL: dict(ok((HTML_TYPE,), b"<p>blocked</p>"), status=403)}, "status",
     "URL HTTP status refused: 403", SECRET_SHOWN, 1, 403, 0),
    ({SECRET_URL: {"status": 302, "headers": (), "entity": b"", "body": b""}}, "redirect", TARGET,
     SECRET_SHOWN, 1, 302, 0),
    (redirect_chain(302), "redirect", LIMIT % 302, "https://example.com/hop10", 11, 302, 10),
    (redirect_chain(307), "redirect", LIMIT % 307, "https://example.com/hop10", 11, 307, 10),
], ids=["lone-percent", "backslash", "userinfo", "downgrade", "status-after-redirect", "unsupported-media",
        "duplicate-disposition", "unknown-charset", "replacement-charset", "two-charsets",
        "malformed-disposition", "nul-disposition", "status-403", "redirect-without-location",
        "redirect-limit", "redirect-limit-last-307"])
def test_url_refusal_reports_its_real_stage_and_redacted_failing_url(
        htmlurl, monkeypatch, hops, stage, reason, resource_url, requests, http_status, redirect_count):
    # GIVEN a static URL whose response chain fails one acquisition policy
    calls = serve(htmlurl, monkeypatch, hops)
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition runs
    result = htmlurl._run_url(SECRET_URL)
    # THEN the refusal names its stage, trusted status/redirect reason, main-document status and failing URL
    assert result == (1, dict(refused(ROUTES[".html"], SECRET_SHOWN, SECRET_URL, stage, resource_url, counts={
        "requests": requests, "promise_jobs": 0, "timer_callbacks": 0}, http_status=http_status,
        redirect_count=redirect_count), **because(reason)), ""), \
        "every refusal must carry its real stage, reason, main-document status and redacted resource URL"


@pytest.mark.parametrize("connect,stage,reason", [
    (failing(lambda: ConnectionRefusedError("synthetic refusal")), "connect", "URL transport failed"),
    (lambda *args: Unsent(None), "connect", "URL transport failed"),
    (lambda *args: Connection(Reset(b"", (HTML_TYPE,))), "bytes", "URL transport failed"),
    (failing(lambda: ssl.SSLCertVerificationError("synthetic certificate mismatch")), "tls",
     "URL TLS certificate refused"),
    (failing(lambda: ssl.SSLError("synthetic handshake failure")), "tls", "URL TLS failed"),
], ids=["tcp-refused", "request-send", "body-read", "certificate", "handshake"])
def test_transport_refusal_reports_its_phase_and_redacted_failing_url(htmlurl, monkeypatch, connect, stage, reason):
    # GIVEN one public address and a transport failing in one phase
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34",))
    monkeypatch.setattr(htmlurl, "_connect", connect)
    assert htmlurl._public_address("93.184.216.34") is True, "the address must pass destination policy"
    # WHEN URL acquisition runs
    result = htmlurl._run_url(SECRET_URL)
    # THEN connect, body-read and TLS failures keep distinct stages and name the URL
    assert result == (1, dict(refused(ROUTES[".html"], SECRET_SHOWN, SECRET_URL, stage, SECRET_SHOWN),
                              **because(reason)), ""), \
        "transport refusals must carry their phase and redacted resource URL"


def test_timeout_inside_fetch_names_the_redacted_url_being_fetched(htmlurl, monkeypatch):
    # GIVEN a redirect whose target request runs out of the overall deadline
    target = "https://example.com/next?token=secret"
    calls = []
    hops = {SECRET_URL: lambda: moved(target),
            target: failing(lambda: htmlurl._error("URL deadline exceeded", "timeout", htmlurl.URLTimeoutError))}
    monkeypatch.setattr(htmlurl, "_request", lambda url, *args, **options: (calls.append(url), hops[url]())[1])
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition runs
    result = htmlurl._run_url(SECRET_URL)
    # THEN the timeout names the redacted hop being fetched and the last received redirect
    assert (result, calls) == ((1, dict(refused(ROUTES[".html"], SECRET_SHOWN, SECRET_URL, "timeout",
                                                "https://example.com/next?token=[redacted]", counts={
                                                    "requests": 2, "promise_jobs": 0, "timer_callbacks": 0},
                                                http_status=302, redirect_count=1),
                                        **because("URL deadline exceeded")), ""),
                               [SECRET_URL, target]), "a fetch timeout must carry the URL it was fetching"


def test_sub_request_refusal_keeps_the_main_document_status_and_redirect_count(htmlurl, monkeypatch):
    # GIVEN a page reached by one redirect whose script request redirects to cleartext HTTP
    from brewdoc import htmljs

    url = "https://example.com/start"
    page = "https://example.com/page"
    script = "https://example.com/app.js"
    body = b"<html><body><p>article</p></body></html>"
    calls = serve(htmlurl, monkeypatch, {url: moved("/page"), page: ok((HTML_TYPE,), body),
                                         script: moved("http://example.com/app.js")})
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", lambda source, final_url, fetch, *args, **options: fetch(
        {"kind": "script", "url": script}))
    response = {"entity_bytes": len(body), "entity_sha256": sha256(body),
                "body_bytes": len(body), "body_sha256": sha256(body)}
    expected = dict(refused(ROUTES[".html"], url, url, "redirect", script, **JS_ENVELOPE, final_url=page,
                            response=response, counts={"requests": 3, "promise_jobs": 0, "timer_callbacks": 0},
                            http_status=200, redirect_count=1, charset="UTF-8", charset_source="default"),
                    reason="URL HTTPS downgrade refused",
                    hint="A script of the page caused this. Use --render-js never to read the page without its "
                         "scripts.")
    assert calls == [], "acquisition starts without a request"
    # WHEN JS acquisition fails on the script's redirect
    result = htmlurl._run_url(url, render_js=True)
    # THEN status and redirect count describe the 200 page after one redirect, not the 302 script
    assert (result, calls) == ((1, expected, ""), [url, page, script]), \
        "sub-request errors must not overwrite the main-document status or redirect count"


def test_search_request_policy_refusal_carries_the_url_stage(htmlurl, monkeypatch):
    # GIVEN a search body outside the approved search profile
    calls = []
    monkeypatch.setattr(htmlurl, "_request", lambda *args, **options: calls.append(args))
    assert calls == [], "acquisition starts without a request"
    # WHEN guarded acquisition validates the search request
    with pytest.raises(htmlurl.URLPolicyError) as refusal:
        htmlurl._fetch("https://example.com/query", kind="api", search_body="{}")
    # THEN the policy refusal carries the url stage before any request
    assert (getattr(refusal.value, "acquisition_stage", None), calls) == ("url", []), \
        "search policy refusals must not fall back to the caller's stage"


def test_connect_phase_failure_moves_to_the_next_address_with_a_sliced_deadline(htmlurl, monkeypatch):
    # GIVEN two public addresses whose first refuses TCP connect
    attempts = []
    connection = served(b"<p>public</p>")
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34", "8.8.8.8"))
    monkeypatch.setattr(htmlurl, "_connect", dial(attempts, connect_failure(htmlurl), lambda: connection))
    assert attempts == [], "no connect precedes the request"
    # WHEN one request runs with 30 seconds left
    captured = htmlurl._request("https://example.com/a", 130.0, "text/html")
    # THEN the first attempt gets a 3 s slice and the last gets the rest of the 10 s for connecting
    assert (attempts, [method for method, *_ in connection.requests], captured) == (
        [("93.184.216.34", 103.0), ("8.8.8.8", 110.0)], ["GET"],
        {"status": 200, "headers": (HTML_TYPE,), "entity": b"<p>public</p>", "body": b"<p>public</p>"},
    ), "a connect-phase failure must try the next validated address once"


def test_tcp_connect_timeout_on_the_first_address_falls_back_to_the_second_within_the_deadline(
        htmlurl, monkeypatch):
    # GIVEN two public addresses whose first socket times out on TCP connect
    dead, alive = Socket(), Socket("8.8.8.8")
    sockets = iter((dead, alive))
    connection = served(b"<p>public</p>")

    def time_out(address):
        dead.connections.append(address)
        raise TimeoutError("synthetic connect timeout")

    monkeypatch.setattr(dead, "connect", time_out)
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: next(sockets))
    monkeypatch.setattr(htmlurl.http.client, "HTTPConnection", lambda *args, **options: connection)
    monkeypatch.setattr(truststore.SSLContext, "wrap_socket", lambda context, sock, **options: sock)
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34", "8.8.8.8"))
    assert (dead.connections, alive.connections) == ([], []), "no connect precedes the request"
    # WHEN one request runs with 30 seconds left
    captured = htmlurl._request("https://example.com/a", 130.0, "text/html")
    # THEN the dead address uses its 3 s slice, the second gets the 10 s connect cap and serves the GET once
    assert (dead.connections, dead.timeouts, dead.closed, alive.connections, alive.timeouts, alive.closed,
            [method for method, *_ in connection.requests], captured) == (
        [("93.184.216.34", 443)], [3.0], True, [("8.8.8.8", 443)], [10.0, 30.0, 30.0], True, ["GET"],
        {"status": 200, "headers": (HTML_TYPE,), "entity": b"<p>public</p>", "body": b"<p>public</p>"},
    ), "a TCP connect timeout on one address must fall back to the next, not refuse at timeout"


def test_address_fallback_interleaves_families_and_stops_after_three_attempts(htmlurl, monkeypatch):
    # GIVEN three IPv6 and one IPv4 public address that all refuse TCP connect
    attempts = []
    refuse = connect_failure(htmlurl)
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: (
        "2606:4700:4700::1111", "2001:4860:4860::8888", "2606:4700:4700::1001", "93.184.216.34"))
    monkeypatch.setattr(htmlurl, "_connect", dial(attempts, refuse, refuse, refuse, refuse))
    assert attempts == [], "no connect precedes the request"
    # WHEN one request runs with 30 seconds left
    with pytest.raises(BrewdocError) as refusal:
        htmlurl._request("https://example.com/a", 130.0, "text/html")
    # THEN families interleave from the first answer, three attempts run and the stage stays connect
    assert (attempts, getattr(refusal.value, "acquisition_stage", None)) == (
        [("2606:4700:4700::1111", 103.0), ("93.184.216.34", 103.0), ("2001:4860:4860::8888", 110.0)], "connect",
    ), "address fallback must interleave families and cap attempts at three"


@pytest.mark.parametrize("make,stage", [
    (lambda htmlurl: ssl.SSLCertVerificationError("synthetic certificate mismatch"), "tls"),
    (lambda htmlurl: htmlurl._error("URL connection peer refused", "connect", htmlurl.URLPolicyError), "connect"),
    (lambda htmlurl: htmlurl._error("URL deadline exceeded", "timeout", htmlurl.URLTimeoutError), "timeout"),
], ids=["tls", "peer-mismatch", "overall-deadline"])
def test_failure_after_the_connect_phase_never_tries_another_address(htmlurl, monkeypatch, make, stage):
    # GIVEN two public addresses whose first fails after TCP connect or by policy
    attempts = []
    connection = served(b"<p>public</p>")
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34", "8.8.8.8"))
    monkeypatch.setattr(htmlurl, "_connect", dial(attempts, failing(lambda: make(htmlurl)), lambda: connection))
    assert attempts == [], "no connect precedes the request"
    # WHEN one request runs with 30 seconds left
    with pytest.raises(BrewdocError) as refusal:
        htmlurl._request("https://example.com/a", 130.0, "text/html")
    # THEN only the first sliced attempt runs and no request bytes are sent
    assert (attempts, getattr(refusal.value, "acquisition_stage", None), connection.requests) == (
        [("93.184.216.34", 103.0)], stage, [],
    ), "TLS, peer and deadline failures must never move to another address"


def test_search_post_is_sent_once_after_a_connect_phase_fallback(htmlurl, monkeypatch):
    # GIVEN two public addresses whose first refuses TCP connect and a search body
    attempts = []
    response = Response(b'{"hits":[]}', (("Content-Type", "application/json"),))
    response.status = 200
    connection = Upload(response)
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34", "8.8.8.8"))
    monkeypatch.setattr(htmlurl, "_connect", dial(attempts, connect_failure(htmlurl), lambda: connection))
    assert connection.requests == [], "no POST precedes the request"
    # WHEN the guarded POST runs
    captured = htmlurl._request("https://example.com/query", 130.0, "*/*", search_body=b'{"query":""}')
    # THEN the fallback happens before the POST, which is sent exactly once
    assert (attempts, connection.requests, captured["body"]) == (
        [("93.184.216.34", 103.0), ("8.8.8.8", 110.0)], [("POST", "/query", b'{"query":""}')], b'{"hits":[]}',
    ), "address fallback must end before request bytes so a POST is never re-sent"


def test_tcp_connect_failure_is_a_connect_stage_error_bounded_by_the_connect_slice(htmlurl, monkeypatch):
    # GIVEN a socket refusing TCP connect and a 3 s slice of a 30 s budget
    stream = Socket()

    def refuse(address):
        stream.connections.append(address)
        raise ConnectionRefusedError("synthetic refusal")

    monkeypatch.setattr(stream, "connect", refuse)
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: stream)
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    assert stream.connections == [], "connect starts without a socket connection"
    # WHEN the transport opens the numeric endpoint
    with pytest.raises(BrewdocError) as refusal:
        htmlurl._connect("https://example.com/", "93.184.216.34", 130.0, 103.0)
    # THEN the failure is a plain connect-stage error and the socket timeout is the slice
    assert (type(refusal.value), getattr(refusal.value, "acquisition_stage", None),
            stream.connections, stream.timeouts, stream.closed) == (
        BrewdocError, "connect", [("93.184.216.34", 443)], [3.0], True,
    ), "TCP connect failures must be retryable connect errors bounded by the slice"


class Checked(Socket):
    """Reject socket timeouts exactly like a real socket and accept a watchdog shutdown."""

    def settimeout(self, value):
        with REAL_SOCKET() as probe:
            probe.settimeout(value)
        super().settimeout(value)

    def shutdown(self, how):
        pass


@pytest.mark.parametrize("now,error,stage", [
    (103.5, "BrewdocError", "connect"),
    (103.0, "BrewdocError", "connect"),
    (130.5, "URLTimeoutError", "timeout"),
], ids=["slice-expired", "slice-exhausted-exactly", "deadline-expired"])
def test_exhausted_connect_budget_refuses_before_the_socket_gets_a_timeout(htmlurl, monkeypatch, now, error, stage):
    # GIVEN a 3 s connect slice of a 30 s budget and a clock that reaches `now` at socket creation
    stream = Checked()
    clock = [100.0]

    def opened(*args):
        clock[0] = now
        return stream

    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(htmlurl.socket, "socket", opened)
    assert (stream.connections, stream.timeouts) == ([], []), "connect starts without socket activity"
    # WHEN the transport opens the numeric endpoint with no connect budget left
    with pytest.raises(BrewdocError) as refusal:
        htmlurl._connect("http://example.com/", "93.184.216.34", 130.0, 103.0)
    # THEN the slice gives a retryable connect error, the deadline a timeout; the socket is never used
    assert (type(refusal.value), getattr(refusal.value, "acquisition_stage", None),
            stream.connections, stream.timeouts, stream.closed) == (
        getattr(htmlurl, error), stage, [], [], True,
    ), "an exhausted connect budget must refuse at its stage, never reach socket.settimeout"


def test_connect_slice_bounds_only_tcp_connect_while_tls_keeps_the_remaining_deadline(htmlurl, monkeypatch):
    # GIVEN an approved address, a 3 s connect slice and a 30 s overall budget
    stream = Socket()
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: stream)
    monkeypatch.setattr(truststore.SSLContext, "wrap_socket", lambda context, sock, **options: sock)
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    assert stream.timeouts == [], "connect starts without a socket timeout"
    # WHEN the transport connects and starts TLS
    connection = htmlurl._connect("https://example.com/", "93.184.216.34", 130.0, 103.0)
    connection.close()
    # THEN only TCP connect uses the slice; TLS keeps the full remaining deadline
    assert (stream.timeouts, stream.handshakes, stream.closed) == ([3.0, 30.0, 30.0], [30.0], True), \
        "the connect slice must not shorten the TLS handshake"


def test_main_document_request_offers_browser_accept_and_gzip_then_decodes_the_body(htmlurl, monkeypatch):
    # GIVEN a gzip-compressed HTML response behind one public address
    body = b"<p>public</p>"
    entity = gzip.compress(body, mtime=0)
    connection = served(entity, (HTML_TYPE, ("Content-Encoding", "gzip"), ("Content-Length", str(len(entity)))))
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34",))
    monkeypatch.setattr(htmlurl, "_connect", lambda *args: connection)
    assert len(entity) == 33, "the synthetic gzip entity must stay fixed"
    # WHEN static acquisition fetches the main document
    captured = htmlurl._fetch("https://example.com/page")
    # THEN the GET offers a browser-like Accept and gzip, and the body is decoded
    assert (connection.requests, captured) == (
        [("GET", "/page", {"Host": "example.com", "User-Agent": htmlurl._USER_AGENT,
                           "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                           "Accept-Encoding": "gzip", "Connection": "close"})],
        {"status": 200, "headers": (HTML_TYPE, ("Content-Length", "13")), "entity": entity, "body": body,
         "requested_url": "https://example.com/page", "final_url": "https://example.com/page",
         "entity_sha256": sha256(entity), "body_sha256": sha256(body), "redirects": ()},
    ), "the main request must negotiate documents and gzip like a browser"


@pytest.mark.parametrize("content_type,body", [
    ("text/plain", b"plain words"),
    ("text/html; charset=windows-1252", b"<p>caf\xe9</p>"),
    ("text/html", b'<meta charset="windows-1252"><p>caf\xe9</p>'),
], ids=["plain", "legacy-header", "legacy-declaration"])
def test_main_document_accepts_text_and_legacy_charset_html(htmlurl, monkeypatch, content_type, body):
    # GIVEN a text or legacy-charset HTML response
    hop = ok((("Content-Type", content_type),), body)
    monkeypatch.setattr(htmlurl, "_request", lambda *args: dict(hop))
    assert type(body) is bytes, "transport supplies raw bytes"
    # WHEN the main-document policy validates the response
    captured = htmlurl._fetch("https://example.com/page")
    # THEN the response is accepted with its original bytes
    assert captured == dict(hop, headers=(("Content-Type", content_type), ("Content-Length", str(len(body)))),
                            requested_url="https://example.com/page", final_url="https://example.com/page",
                            entity_sha256=sha256(body), body_sha256=sha256(body), redirects=()), \
        "text routes and declared legacy charsets must be accepted"


@pytest.mark.parametrize("content_type,body,suffix,snapshot", [
    ("text/html; charset=koi8-r", "<p>Привет</p>".encode("koi8_r"), ".html", PRIVET_HTML),
    ('text/html; charset="Windows-1251"', "<p>Привет</p>".encode("cp1251"), ".html", PRIVET_HTML),
    ("text/html; charset=windows-1251", '<meta charset="koi8-r"><p>Привет</p>'.encode("cp1251"),
     ".html", PRIVET_META_HTML),
    ("text/plain; charset=koi8-r", "Привет\n".encode("koi8_r"), ".txt", "Привет\n".encode()),
], ids=["koi8-r", "quoted-windows-1251", "header-over-meta", "plain-koi8-r"])
def test_url_header_charset_decodes_legacy_cyrillic_into_a_utf8_snapshot(
        htmlurl, monkeypatch, content_type, body, suffix, snapshot):
    # GIVEN a Cyrillic response declared by its HTTP charset label
    url = "https://example.com/news"
    serve(htmlurl, monkeypatch, {url: ok((("Content-Type", content_type),), body)})
    snapshots = record_snapshots(htmlurl, monkeypatch)
    assert (body.isascii(), body == snapshot) == (False, False), \
        "the non-ASCII response must differ from its UTF-8 snapshot"
    # WHEN static URL acquisition converts the page
    code, receipt, markdown = htmlurl._run_url(url)
    # THEN the header label decodes the page into a UTF-8 snapshot
    assert (code, receipt["acquisition"]["refusal_stage"], snapshots, readable_markdown(markdown).splitlines()[-1:]) == (
        0, None, [("url-%s%s" % (sha256(url.encode())[:16], suffix), snapshot)], ["Привет"],
    ), "header charsets must decode legacy pages instead of refusing them"


def page(text):
    """Return the UTF-8 static snapshot of one paragraph page without declarations."""
    return ("<html><head></head><body><p>%s</p></body></html>" % text).encode()


@pytest.mark.parametrize("content_type,body,snapshot,charset,source", [
    ("text/html; charset=koi8-r", "<p>Привет</p>".encode("koi8_r"), PRIVET_HTML, "KOI8-R", "header"),
    ("text/html", '<meta charset="windows-1251"><p>Привет</p>'.encode("cp1251"), PRIVET_META_HTML,
     "windows-1251", "meta"),
    ("text/html", "<p>Привет</p>".encode(), PRIVET_HTML, "UTF-8", "default"),
    ("text/html", b"\xef\xbb\xbf" + "<p>Привет</p>".encode(), PRIVET_HTML, "UTF-8", "bom"),
    ("text/html", ("<p>%s</p>" % RUSSIAN).encode("cp1251"), page(RUSSIAN), "windows-1251", "fallback"),
    ("text/html; charset=windows-1251", "<p>Привет</p>".encode(), PRIVET_HTML, "UTF-8", "fallback"),
    ("text/html; charset=utf-8", ("<p>" + "мир " * 50).encode() + b"\xff</p>", page("мир " * 50 + "\ufffd"),
     "UTF-8", "fallback"),
    ("text/html", b"<meta http-equiv><p>visible",
     b'<html><head><meta http-equiv=""></head><body><p>visible</p></body></html>', "UTF-8", "default"),
], ids=["header", "meta", "default", "bom", "undeclared-windows-1251", "header-windows-1251-on-utf8-body",
        "utf8-with-one-invalid-byte", "valueless-http-equiv"])
def test_url_html_receipt_names_the_decoding_charset_and_its_source_without_local_fallback_key(
        htmlurl, monkeypatch, tmp_path, content_type, body, snapshot, charset, source):
    # GIVEN an HTML response and the local conversion of its expected UTF-8 snapshot
    url = "https://example.com/news"
    name, (code, receipt, markdown) = converted(tmp_path, url, ".html", snapshot)
    calls = serve(htmlurl, monkeypatch, {url: ok((("Content-Type", content_type),), body)})
    snapshots = record_snapshots(htmlurl, monkeypatch)
    acquisition = document_acquisition(url, url, body, snapshot) | {
        "effective_base_url": url, "charset": charset, "charset_source": source,
        "snapshot": {"kind": "static_html", "bytes": len(snapshot), "sha256": sha256(snapshot)}}
    assert code == 0, "the expected snapshot must convert as a local file"
    # WHEN static URL acquisition decodes and converts the page
    result = htmlurl._run_url(url)
    # THEN acquisition names charset and source; receipt/2 has no top-level charset_fallback key
    assert (rendering_result(result), calls, snapshots) == (
        (0, dict(receipt, source=url, receipt_schema="brewdoc.receipt/2", acquisition=acquisition), markdown),
        [url], [(name, snapshot)],
    ), "URL HTML receipts must disclose the decoding charset only inside acquisition"


# Issue #66 page check and --render-js auto. Pages reduce D0 live captures of 2026-10-19 to their
# markers; synthetic project-authored markup (MIT), source site named beside each constant.
CAPTCHA = "URL captcha or bot challenge refused: %s (HTTP %d)"
LOGIN = "URL login page refused"
STATIC_SHELL = "URL page needs JavaScript; retry with --render-js auto"
JS_SHELL = "URL page content was not produced by the bounded JavaScript engine"
RENDER_JS_MODES = 'render_js must be None, False, True, "auto" or "always"'
PAGE = "https://example.com/page"
CAPTCHA_URL = "https://example.com/showcaptcha?cc=1"
ANTI_DDOS_URL = "https://example.com/anti-ddos/check"
PROSE = "Static pages keep their text without running scripts. " * 24
# https://market.yandex.ru/ card answered by a 302 to /showcaptcha
SMARTCAPTCHA = (
    '<!doctype html><html lang="ru"><meta charset="utf-8"><title>Вы не робот?</title>'
    '<link rel="stylesheet" href="/captcha_smart.min.css"><div id="root"><main>'
    '<form method="POST" action="/checkcaptcha?key=k&amp;retpath=r">'
    "<h1>Подтвердите, что запросы отправляли вы, а не робот</h1>"
    "<p>Нам очень жаль, но запросы с вашего устройства похожи на автоматические.</p>"
    '<button>Я не робот</button><p>Yandex SmartCaptcha</p></form></main></div><script src="/captcha.js"></script></html>')
# https://www.pcmag.com/ managed challenge
CLOUDFLARE = (
    '<!DOCTYPE html><html lang="en-US"><head><title>Just a moment...</title></head><body><div class="main-wrapper">'
    '<noscript><span id="challenge-error-text">Enable JavaScript and cookies to continue</span></noscript></div>'
    "<script>window._cf_chl_opt={cType:'managed'};var s=document.createElement('script');"
    "s.src='/cdn-cgi/challenge-platform/h/g/orchestrate/chl_page/v1';document.head.appendChild(s);</script>"
    "</body></html>")
CLOUDFLARE_BLOCK = ('<html><head><title>Attention Required! | Cloudflare</title></head><body>'
                    '<h1>Sorry, you have been blocked</h1>'
                    '<script src="/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1"></script></body></html>')
# https://techora.ru/ generic browser check
BROWSER_CHECK = (
    '<!doctype html><html lang="ru"><head><meta name="robots" content="noindex,nofollow">'
    "<title>Проверяем браузер</title></head><body><main><h1>Проверяем браузер</h1>"
    '<p id="status" role="status">Обычно это занимает меньше секунды.</p>'
    '<button id="continue" type="button">Продолжить</button></main><script>/* probe */</script></body></html>')
# https://www.panram.ru/ redirect to /anti-ddos/check
ANTI_DDOS = (
    '<!DOCTYPE html><html lang="ru"><head><meta charset="UTF-8"><title>Проверка браузера</title></head><body>'
    '<div class="loader"><h1 class="loader-header">Идет проверка вашего браузера</h1>'
    '<p class="loader-text">Пожалуйста подождите...</p><script>const cfg={"cookieCodeName":"ANTI_DDOS_CODE",'
    '"reportUrl":"/anti-ddos/report"};setTimeout(()=>{},100);</script></div></body></html>')
# https://acloserlisten.com/ proof-of-work 403
PROOF_OF_WORK = (
    "<!DOCTYPE html><title>Checking your browser...</title><noscript><p>Javascript required</p></noscript>"
    '<script>/* sha-256 proof of work */ e("Confirm you are human","We need to check you\'re not a robot '
    'before you can enter this site.")</script><div id=main><h1 id=head></h1><div id=body><div id=text></div>'
    "</div></div>")
# https://www.reuters.com/ DataDome 401
DATADOME = ('<html lang="en"><head><title>example.com</title></head><body style="margin:0">'
            '<p id="cmsg">Please enable JS and disable any ad blocker</p>'
            '<script data-cfasync="false" src="https://ct.captcha-delivery.com/c.js"></script></body></html>')
# https://www.avito.ru/ QRATOR proof-of-work 439 with Server: QRATOR, captured 2026-10-19
QRATOR_POW = (
    '<!DOCTYPE html><html lang="ru"><head><meta charset="UTF-8"><title>Доступ ограничен: проверка безопасности'
    '</title></head><body><div class="firewall-container"><h2 class="firewall-title">Доступ ограничен: '
    'проверка безопасности</h2><span id="pow-status-text">Выполняется проверка, подождите...</span></div>'
    "<script>fetch('/web/3/firewallPow/get', {method: 'POST'});</script></body></html>")
DDOS_GUARD = "<html><head><title>DDoS-Guard</title></head><body><p>Please wait.</p></body></html>"
HCAPTCHA = ('<html><head><title>Verify</title></head><body><form action="/verify" method="post">'
            '<div class="h-captcha" data-sitekey="k"></div></form>'
            '<script src="https://js.hcaptcha.com/1/api.js"></script></body></html>')
RECAPTCHA = ('<html><head><title>Verify</title></head><body><form action="/verify" method="post">'
             '<div class="g-recaptcha" data-sitekey="k"></div></form>'
             '<script src="https://www.google.com/recaptcha/api.js"></script></body></html>')
TURNSTILE = ('<html><head><title>Verify</title></head><body><form action="/verify" method="post">'
             '<div class="cf-turnstile" data-sitekey="k"></div></form>'
             '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js"></script></body></html>')
LOGIN_FORM = ('<html><head><title>%s</title></head><body><form action="/session" method="post">'
              '<input name="user"><input type="password" name="password"><button>Continue</button></form></body></html>')
# https://crates.io/crates/serde SvelteKit shell
CRATES_SHELL = (
    '<!doctype html><html lang="en"><head><title>crates.io: Rust Package Registry</title></head>'
    '<body data-sveltekit-preload-data="hover"><noscript>For full functionality of this site it is necessary to '
    'enable JavaScript.</noscript><div style="display: contents"><script>import("/_app/immutable/entry/start.js")'
    ".then(kit => kit.start());</script></div></body></html>")
# https://hn.algolia.com/?q=rust React shell
HN_SHELL = ('<!doctype html><html><head><title>HN Search</title></head><body><noscript>This page will only work '
            'with JavaScript enabled</noscript><main id="root"></main><script src="/public/main.js" defer="defer">'
            "</script></body></html>")
# https://www.dvnovosti.ru/ Vue shell with a Russian noscript message
VUE_SHELL = (
    '<!doctype html><html lang="ru"><body><div id="app"></div><noscript><form action="/noscript/" method="post">'
    "<p>В вашем браузере отключен JavaScript. Это ограничивает возможности сайта.</p>"
    '<button type="submit">Показать содержимое страницы</button></form></noscript>'
    '<script src="/build/client/client.js" defer></script></body></html>')
NEXT_SHELL = ('<html><head><title>Shop</title></head><body><div id="__next"></div>'
              '<script src="/_next/static/chunks/main.js"></script></body></html>')
RENDERED_HN = ('<html><head><title>HN Search</title></head><body><main id="root"><p>Rust results</p></main>'
               '<script src="/public/main.js" defer="defer"></script></body></html>')
# https://pikabu.ru/ article behind a DDoS-Guard proxy
DDOS_GUARD_ARTICLE = ('<html><head><title>Story</title></head><body><article><p>%s</p></article>'
                      '<script type="text/javascript" src="/.well-known/ddos-guard/check"></script></body></html>'
                      % PROSE)
RECAPTCHA_ARTICLE = ('<html><head><title>Story</title></head><body><article><p>%s</p></article>'
                     '<form action="/comment" method="post"><textarea name="text"></textarea>'
                     '<div class="g-recaptcha" data-sitekey="k"></div></form>'
                     '<script src="https://www.google.com/recaptcha/api.js"></script></body></html>' % PROSE)
ARTICLE = '<html><head><title>Story</title></head><body><article><p>%s</p></article></body></html>' % PROSE
SMALL_PAGE = ('<html><head><title>Hours</title></head><body><p>%s</p></body></html>'
              % ("Opening hours and contact details for the reading room. " * 7))
SMARTCAPTCHA_MENTION = ('<html><head><title>Forms</title></head><body>'
                        '<p>Our feedback form uses Yandex SmartCaptcha to stop spam.</p></body></html>')
SCRIPTED_NOTE = ('<html><head><title>Note</title></head><body><p>Short note.</p>'
                 '<script src="/analytics.js"></script></body></html>')
CLOUDFLARE_SCRIPT_ARTICLE = ('<html><head><title>News</title></head><body><article><p>%s</p></article>'
                             '<script src="/cdn-cgi/challenge-platform/scripts/jsd/main.js"></script></body></html>'
                             % PROSE)
MOMENT_ARTICLE = ('<html><head><title>Just a moment...</title></head><body><article><p>%s</p></article>'
                  "</body></html>" % PROSE)
SIGN_IN_LINKS = ('<html><head><title>Sign in</title></head><body><p>Continue with your '
                 '<a href="https://id.example/">identity provider</a>.</p></body></html>')
RECAPTCHA_V3 = "https://www.google.com/recaptcha/api.js?render=k"
GENERIC_SHELL = ('<html><head><title>App</title></head><body><div id="root"></div><p>Checking your browser before '
                 'you reach the app.</p><script src="/app.js"></script></body></html>')
DDOS_GUARD_SHELL = ('<html><head><title>App</title></head><body><div id="root"></div>'
                    '<script src="/.well-known/ddos-guard/check"></script></body></html>')
# Review R4: 500 visible chars beside an empty comment-widget mount, and 900 beside an enable-JS message.
APP_WIDGET_ARTICLE = ('<html><head><title>Story</title></head><body><article><p>%s</p></article><div id="app"></div>'
                      '<script src="/widget.js"></script></body></html>' % ("x" * 500))
ENABLE_JS_NOTE = ('<html><head><title>Story</title></head><body><p>%s</p><noscript>Please enable JavaScript to see '
                  'the comments.</noscript><script src="/comments.js"></script></body></html>' % ("x" * 900))
CABIN = ("A stunning, hand crafted cabin with your own private jacuzzi hot tub located in the beautiful "
         "North Georgia mountains.")
CABIN_REVIEW = ("Finley's Fort was spotless and quiet, the hot tub was warm every night and the host answered "
                "within minutes.")
# https://www.airbnb.com/rooms/ listing shell: page text only in Product JSON-LD, captured 2026-10-19
AIRBNB_SHELL = (
    '<html><head><title>Cabin</title><meta name="description" content="Tiny home">'
    '<script type="application/ld+json">{"@type": "Product", "name": "Cabin", "description": "<p>%s</p>", '
    '"review": [{"@type": "Review", "reviewBody": "%s"}]}</script><script type="application/ld+json">'
    '{"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "name": "Homes in Georgia"}]}</script>'
    '</head><body><div id="root"></div><script src="/a.js"></script></body></html>' % (CABIN, CABIN_REVIEW))
AIRBNB_DATA = ('<html><head><title>Cabin</title></head><body><h1>Cabin</h1><p>Tiny home</p><p>%s</p><p>%s</p>'
               '</body></html>' % (CABIN, CABIN_REVIEW))
TRACK = ("From the Soulhack album, released on Bad Panda Records in 2008 and shared under a Creative Commons license, "
         "this ambient electronic track has been streamed by listeners all over the world.")
# https://soundcloud.com/ track shell: page text only in noscript blocks, captured 2026-10-19
SOUNDCLOUD_SHELL = (
    '<html><head><meta property="og:title" content="Flickermood by Forss"><meta property="og:description" '
    'content="Stream Flickermood by Forss on desktop and mobile."></head><body><noscript><p>JavaScript is disabled'
    '</p><p>You need to enable JavaScript to use SoundCloud</p></noscript><div id="app"></div><noscript><article>'
    '<h1>Flickermood by Forss</h1><p>%s</p><dl><dt>Genre</dt><dd>Electronic</dd></dl>'
    '<ul><li>Comment by breakoutt: flow!!!</li></ul></article></noscript><script src="/a.js"></script></body></html>'
    % TRACK)
SOUNDCLOUD_DATA = ('<html><head><title>Flickermood by Forss</title></head><body><h1>Flickermood by Forss</h1>'
                   '<p>Stream Flickermood by Forss on desktop and mobile.</p><p>%s</p><p>Genre</p><p>Electronic</p>'
                   '<p>Comment by breakoutt: flow!!!</p></body></html>' % TRACK)
TAGLINE = "The Rust community's crate registry. " * 6
# https://crates.io/crates/serde shell: only a site tagline and an enable-JavaScript block, captured 2026-10-19
SLOGAN_SHELL = (
    '<html><head><title>crates.io: Rust Package Registry</title><meta name="description" content="%s">'
    '<meta property="og:description" content="%s"></head><body><noscript><p>%s</p></noscript><div id="root"></div>'
    '<script src="/a.js"></script></body></html>' % (TAGLINE, TAGLINE, "For full use enable JavaScript. " * 7))
NOISE_SHELL = (
    '<html><head><title>Shop</title><script type="application/ld+json">[{"@type": "WebSite", "name": "Shop", '
    '"potentialAction": {"@type": "SearchAction", "target": "/s?q={q}"}}, {"@type": "Organization", '
    '"name": "Shop Inc", "description": "%s"}]</script><script type="application/json">{"i18n": {"report": "%s"}}'
    '</script></head><body><div id="root"></div><script src="/a.js"></script></body></html>'
    % ("We sell things. " * 15, "Please provide details about your experience with this ad. " * 4))
BROKEN_LD_SHELL = ('<html><head><title>App</title><script type="application/ld+json">{bad</script></head><body>'
                   '<div id="root"></div><script src="/a.js"></script></body></html>')
LESSON = ("Learn JavaScript closures, scopes and modules with short examples that run in any browser console.",
          "Each lesson ends with a quiz, and every answer links back to the paragraph that explains it in detail.")
AWS_WAF_SDK = "https://a1b2.c3d4.us-east-1.token.awswaf.com/a1b2/c3d4/jsapi.js"
AWS_WAF_TOKEN = '<script src="https://a1b2.c3d4.us-east-1.token.awswaf.com/a1b2/c3d4/challenge.js"></script>'
AWS_WAF_GOKU = '<script>window.gokuProps = {"key": "k", "iv": "i", "context": "c"};</script>'
AWS_WAF_ARTICLE = ('<html><head><title>Story</title></head><body><article><p>%s</p></article>'
                   '<script src="https://a1b2.c3d4.us-east-1.token.awswaf.com/a1b2/c3d4/jsapi.js"></script>'
                   '</body></html>' % PROSE)


# https://www.imdb.com/ title page answered by an HTTP 202 AWS WAF challenge, captured 2026-10-19
def aws_waf(evidence):
    """Return an AWS WAF challenge shell whose only AWS evidence is the `evidence` script."""
    return ('<!DOCTYPE html><html lang="en"><head><title></title>%s</head><body><div id="challenge-container"></div>'
            "<noscript><h1>JavaScript is disabled</h1>In order to continue, we need to verify that you're not a "
            "robot. This requires JavaScript. Enable JavaScript and then reload the page.</noscript></body></html>"
            % evidence)


def article_shell(text):
    """Return an SPA shell whose embedded data is one broken and one Article JSON-LD block carrying `text`."""
    return ('<html><head><title>Notes</title><script type="application/ld+json">{bad</script>'
            '<script type="application/ld+json">{"@type": "Article", "articleBody": "%s"}</script></head><body>'
            '<div id="root"></div><script src="/a.js"></script></body></html>' % text)


def embedded(acquisition, snapshot):
    """Return `acquisition` as a partial embedded-data capture that keeps its javascript_required error."""
    return acquisition | {"capture_status": "partial", "error_count": 1,
                          "errors": [{"category": "javascript_required", "resource_url": PAGE}],
                          "snapshot": {"kind": "embedded_data", "bytes": len(snapshot), "sha256": sha256(snapshot)}}


def quote_shell(first, second):
    """Return an SPA shell whose only page text is a noscript quote of the paragraphs `first` and `second`."""
    return ('<html><head><title>Quote</title></head><body><div id="root"></div><noscript><blockquote><p>%s</p>'
            '<p>%s</p></blockquote></noscript><script src="/a.js"></script></body></html>' % (first, second))


def deep_shell(text):
    """Return an SPA shell whose JSON-LD array holds an Article with `text` before a 1,100-deep list."""
    return ('<html><head><title>Notes</title><script type="application/ld+json">[{"@type": "Article", '
            '"articleBody": "%s"}, %s1%s]</script></head><body><div id="root"></div><script src="/a.js"></script>'
            '</body></html>' % (text, "[" * 1100, "]" * 1100))


def rooted(text):
    """Return an app page with an empty `#root`, one script and `text` as its only visible text."""
    return ('<html><head><title>App</title></head><body><div id="root"></div><p>%s</p>'
            '<script src="/app.js"></script></body></html>' % text)


def captcha_shell(source):
    """Return an SPA shell with an empty `#root` that also loads the captcha script at `source`."""
    return ('<html><head><title>Shop</title><script src="%s"></script></head><body><div id="root"></div>'
            '<script src="/static/js/main.js"></script></body></html>' % source)


def page_hop(html, *headers):
    """Return one successful UTF-8 HTML response carrying `headers` after its media type."""
    return ok((HTML_TYPE, *headers), html.encode())


def static_page(url, body, snapshot):
    """Return the exact static acquisition of one converted UTF-8 HTML page."""
    return document_acquisition(url, url, body, snapshot) | {
        "effective_base_url": url, "charset": "UTF-8", "charset_source": "default",
        "snapshot": {"kind": "static_html", "bytes": len(snapshot), "sha256": sha256(snapshot)}}


def js_page(url, body, snapshot, render_js):
    """Return the exact acquisition of one page rendered by the settled capture double."""
    return static_page(url, body, snapshot) | JS_ENVELOPE | {
        "engine": RAN_ENGINE, "capture_status": "settled", "pending": SETTLED,
        "counts": {"requests": 1, "promise_jobs": 2, "timer_callbacks": 1},
        "snapshot": {"kind": "javascript_dom", "bytes": len(snapshot), "sha256": sha256(snapshot)},
        "render_js": render_js}


def page_refused(shown, body, stage, reason, *, redirect_count=0, **changes):
    """Return the exact refusal of a 2xx HTML page from PAGE stopped after decoding."""
    response = {"entity_bytes": len(body), "entity_sha256": sha256(body),
                "body_bytes": len(body), "body_sha256": sha256(body)}
    counts = {"requests": redirect_count + 1, "promise_jobs": 0, "timer_callbacks": 0}
    return dict(refused(ROUTES[".html"], PAGE, PAGE, stage, shown, **({
        "final_url": shown, "response": response, "http_status": 200, "redirect_count": redirect_count,
        "counts": counts, "charset": "UTF-8", "charset_source": "default"} | changes)), **because(reason))


def scripted(htmlurl, monkeypatch, hops, html):
    """Serve `hops`, a ready JS runtime and a settled capture of `html`; return the ordered event log."""
    from brewdoc import htmljs

    events = []
    monkeypatch.setattr(htmlurl, "_request", lambda url, *args, **options: (events.append(url), dict(hops[url]))[1])
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: events.append("runtime"))
    monkeypatch.setattr(htmljs, "render", lambda source, final_url, *args, **options: (
        events.append(("render", source, final_url)),
        {"html": html, "capture_status": "settled", "errors": [], "error_count": 0, "pending": dict(SETTLED),
         "counts": {"promise_jobs": 2, "timer_callbacks": 1}})[1])
    return events


@pytest.mark.parametrize("html,challenge,reason", [
    (CLOUDFLARE, "cloudflare", CAPTCHA % ("cloudflare", 200)),
    (CLOUDFLARE_BLOCK, "cloudflare", CAPTCHA % ("cloudflare", 200)),
    (LOGIN_FORM % "Login", "login", LOGIN),
    (LOGIN_FORM % "Log in", "login", LOGIN),
    (LOGIN_FORM % " Sign In ", "login", LOGIN),
], ids=["cloudflare-just-a-moment", "cloudflare-attention-required", "login", "log-in", "sign-in-padded"])
def test_existing_challenge_rule_refuses_titled_cloudflare_and_login_pages_at_the_challenge_stage(
        htmlurl, monkeypatch, html, challenge, reason):
    # GIVEN a 200 page carrying both halves of the existing Cloudflare or login evidence
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    expected = page_refused(PAGE, html.encode(), "challenge", reason, challenge=challenge)
    assert calls == [], "acquisition starts without a request"
    # WHEN static URL acquisition checks the page
    result = htmlurl._run_url(PAGE)
    # THEN it still refuses at the challenge stage after one request with the exact receipt
    assert (result, calls) == ((1, expected, ""), [PAGE]), \
        "the page check must keep refusing every page the old challenge rule refused"


@pytest.mark.parametrize("html", [
    CLOUDFLARE_SCRIPT_ARTICLE, MOMENT_ARTICLE,
    (LOGIN_FORM % "Account settings").replace("<form", "<p>Change it here</p><form"), SIGN_IN_LINKS,
], ids=["cloudflare-script-without-title", "title-without-cloudflare-marker", "password-form-other-title",
        "login-title-without-password"])
def test_existing_challenge_rule_converts_pages_with_only_half_of_its_evidence(htmlurl, monkeypatch, tmp_path, html):
    # GIVEN a 200 page with only one half of the existing Cloudflare or login evidence, in canonical markup
    body = html.encode()
    _, (code, receipt, markdown) = converted(tmp_path, PAGE, ".html", body)
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    assert code == 0, "the page must convert as a local file"
    # WHEN static URL acquisition checks the page
    result = htmlurl._run_url(PAGE)
    # THEN it converts with the exact static receipt
    assert (rendering_result(result), calls) == (
        (0, dict(receipt, source=PAGE, receipt_schema="brewdoc.receipt/2",
                 acquisition=static_page(PAGE, body, body)), markdown), [PAGE],
    ), "half of the challenge or login evidence must not refuse a page"


@pytest.mark.parametrize("hops,final,shown,challenge,reason,redirect_count,charset_source", [
    ({PAGE: moved("/showcaptcha?cc=1"), CAPTCHA_URL: page_hop(SMARTCAPTCHA)}, CAPTCHA_URL,
     "https://example.com/showcaptcha?cc=[redacted]", "yandex-smartcaptcha",
     CAPTCHA % ("yandex-smartcaptcha", 200), 1, "meta"),
    ({PAGE: page_hop(SMARTCAPTCHA)}, PAGE, PAGE, "yandex-smartcaptcha", CAPTCHA % ("yandex-smartcaptcha", 200), 0,
     "meta"),
    ({PAGE: page_hop(CLOUDFLARE)}, PAGE, PAGE, "cloudflare", CAPTCHA % ("cloudflare", 200), 0, "default"),
    ({PAGE: page_hop(BROWSER_CHECK)}, PAGE, PAGE, "generic", CAPTCHA % ("generic", 200), 0, "default"),
    ({PAGE: moved("/anti-ddos/check"), ANTI_DDOS_URL: page_hop(ANTI_DDOS)}, ANTI_DDOS_URL, ANTI_DDOS_URL,
     "generic", CAPTCHA % ("generic", 200), 1, "meta"),
    ({PAGE: page_hop(DDOS_GUARD, ("Server", "ddos-guard"))}, PAGE, PAGE, "ddos-guard",
     CAPTCHA % ("ddos-guard", 200), 0, "default"),
    ({PAGE: page_hop(HCAPTCHA)}, PAGE, PAGE, "hcaptcha", CAPTCHA % ("hcaptcha", 200), 0, "default"),
    ({PAGE: page_hop(RECAPTCHA)}, PAGE, PAGE, "recaptcha", CAPTCHA % ("recaptcha", 200), 0, "default"),
    ({PAGE: page_hop(TURNSTILE)}, PAGE, PAGE, "cloudflare", CAPTCHA % ("cloudflare", 200), 0, "default"),
    ({PAGE: page_hop(LOGIN_FORM % "Sign in")}, PAGE, PAGE, "login", LOGIN, 0, "default"),
    ({PAGE: page_hop(GENERIC_SHELL)}, PAGE, PAGE, "generic", CAPTCHA % ("generic", 200), 0, "default"),
    ({PAGE: page_hop(DDOS_GUARD_SHELL)}, PAGE, PAGE, "ddos-guard", CAPTCHA % ("ddos-guard", 200), 0, "default"),
], ids=["smartcaptcha-showcaptcha-redirect", "smartcaptcha-checkcaptcha-form", "cloudflare-200",
        "generic-russian-browser-check", "generic-anti-ddos-redirect", "ddos-guard-server-on-tiny-page",
        "hcaptcha-host-on-tiny-page", "recaptcha-host-on-tiny-page", "turnstile-host-on-tiny-page", "login",
        "generic-text-beats-shell", "ddos-guard-path-beats-shell"])
def test_static_page_check_refuses_captcha_challenge_and_login_pages_with_a_plain_reason(
        htmlurl, monkeypatch, hops, final, shown, challenge, reason, redirect_count, charset_source):
    # GIVEN a captcha, bot challenge or login page answered with HTTP 200
    calls = serve(htmlurl, monkeypatch, hops)
    expected = page_refused(shown, hops[final]["body"], "challenge", reason, redirect_count=redirect_count,
                            challenge=challenge, charset_source=charset_source)
    assert calls == [], "acquisition starts without a request"
    # WHEN static URL acquisition checks the decoded page
    result = htmlurl._run_url(PAGE)
    # THEN it refuses at challenge, names the challenge and keeps the main-document status
    assert (result, calls) == ((1, expected, ""), list(hops)), \
        "a captcha or login page must refuse with its name instead of converting as content"


@pytest.mark.parametrize("status,headers,html,stage,challenge,reason", [
    (403, (HTML_TYPE, ("Server", "cloudflare"), ("cf-mitigated", "challenge")), CLOUDFLARE, "challenge",
     "cloudflare", CAPTCHA % ("cloudflare", 403)),
    (403, (HTML_TYPE, ("cf-mitigated", "challenge")), "<p>blocked</p>", "challenge", "cloudflare",
     CAPTCHA % ("cloudflare", 403)),
    (401, (HTML_TYPE, ("x-datadome", "protected")), DATADOME, "challenge", "datadome", CAPTCHA % ("datadome", 401)),
    (403, (HTML_TYPE, ("x-datadome", "protected")), DATADOME, "challenge", "datadome", CAPTCHA % ("datadome", 403)),
    (403, (HTML_TYPE,), DATADOME, "challenge", "datadome", CAPTCHA % ("datadome", 403)),
    (403, (HTML_TYPE, ("Server", "nginx")), PROOF_OF_WORK, "challenge", "generic", CAPTCHA % ("generic", 403)),
    (404, (HTML_TYPE,), NEXT_SHELL, "status", None, "URL HTTP status refused: 404"),
    (403, (("Content-Type", "text/html; charset=x-bogus"), ("cf-mitigated", "challenge")), CLOUDFLARE,
     "status", None, "URL HTTP status refused: 403"),
    (439, (HTML_TYPE, ("Server", "QRATOR")), QRATOR_POW, "challenge", "qrator", CAPTCHA % ("qrator", 439)),
    (439, (HTML_TYPE,), "<p>blocked</p>", "challenge", "qrator", CAPTCHA % ("qrator", 439)),
    (429, (HTML_TYPE, ("Server", "qrator")), "<p>Too Many Requests</p>", "challenge", "qrator",
     CAPTCHA % ("qrator", 429)),
], ids=["cloudflare-managed-403", "cloudflare-mitigated-header", "datadome-401", "datadome-403",
        "datadome-script-host-403", "generic-proof-of-work-403", "shell-404-stays-status",
        "undecodable-403-stays-status", "qrator-avito-439", "qrator-status-439-without-server",
        "qrator-lowercase-server-429"])
def test_non_success_html_names_a_recognized_challenge_and_otherwise_keeps_the_status_refusal(
        htmlurl, monkeypatch, status, headers, html, stage, challenge, reason):
    # GIVEN a non-2xx HTML answer to the main document
    calls = serve(htmlurl, monkeypatch, {PAGE: dict(ok(headers, html.encode()), status=status)})
    expected = dict(refused(ROUTES[".html"], PAGE, PAGE, stage, PAGE, http_status=status, challenge=challenge),
                    **because(reason))
    assert calls == [], "acquisition starts without a request"
    # WHEN static URL acquisition receives it
    result = htmlurl._run_url(PAGE)
    # THEN a recognized challenge refuses at challenge; anything else keeps the plain status refusal
    assert (result, calls) == ((1, expected, ""), [PAGE]), \
        "non-2xx pages must name a recognized challenge with the HTTP status, never a page shell"


def test_non_success_html_on_an_unsupported_html_runtime_keeps_the_status_refusal(htmlurl, monkeypatch):
    # GIVEN a Cloudflare 403 challenge while the HTML runtime is unsupported but the parser imported
    from brewdoc import htmltext

    calls = serve(htmlurl, monkeypatch, {PAGE: dict(ok((HTML_TYPE, ("cf-mitigated", "challenge")),
                                                       CLOUDFLARE.encode()), status=403)})
    monkeypatch.setattr(htmltext, "_SUPPORTED_RUNTIME", False)
    expected = dict(refused(ROUTES[".html"], PAGE, PAGE, "status", PAGE, http_status=403),
                    **because("URL HTTP status refused: 403"))
    assert (calls, htmltext.LexborHTMLParser is None) == ([], False), \
        "the parser stays importable; only runtime support is off"
    # WHEN static URL acquisition receives it
    result = htmlurl._run_url(PAGE)
    # THEN the 2xx runtime guard also gates the error page check, so the plain status refusal stays
    assert (result, calls) == ((1, expected, ""), [PAGE]), \
        "an unsupported HTML runtime must never parse a non-2xx page to name its challenge"


def test_success_html_on_an_unsupported_html_runtime_refuses_at_prerequisites_before_decoding(htmlurl, monkeypatch):
    # GIVEN an ordinary 200 article while the HTML runtime is unsupported but the parser imported
    from brewdoc import htmltext

    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(ARTICLE)})
    monkeypatch.setattr(htmltext, "_SUPPORTED_RUNTIME", False)
    expected = page_refused(PAGE, ARTICLE.encode(), "prerequisites", "URL HTML parser unavailable",
                            charset=None, charset_source=None)
    assert (calls, htmltext.LexborHTMLParser is None) == ([], False), \
        "the parser stays importable; only runtime support is off"
    # WHEN static URL acquisition receives it
    result = htmlurl._run_url(PAGE)
    # THEN the "URL HTML parser unavailable" guard refuses after the response and before charset decoding
    assert (result, calls) == ((1, expected, ""), [PAGE]), \
        "an unsupported HTML runtime must refuse a 2xx page at prerequisites, never parse or convert it"


@pytest.mark.parametrize("html", [
    CRATES_SHELL, HN_SHELL, VUE_SHELL, NEXT_SHELL, rooted("x" * 150), rooted("x" * 199), ENABLE_JS_NOTE,
    captcha_shell(RECAPTCHA_V3), captcha_shell("https://js.hcaptcha.com/1/api.js?render=explicit"),
    captcha_shell("https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit"),
    captcha_shell(AWS_WAF_SDK), SLOGAN_SHELL, NOISE_SHELL,
    NOISE_SHELL.replace('"@type": "Organization"', '"@type": ["Thing", "Organization"]'), BROKEN_LD_SHELL,
    article_shell("x" * 199), quote_shell("x" * 60, "y" * 60), deep_shell("x" * 200),
    article_shell("x" * 200).replace("application/ld+json", "application/ld+json-extra"),
    '<meta name="description" content><noscript>enable javascript</noscript><script></script>',
], ids=["crates-enable-javascript", "hn-empty-root", "vue-russian-message", "next-empty-root",
        "empty-root-150-visible", "empty-root-199-visible", "enable-javascript-900-visible",
        "recaptcha-v3-host-on-shell", "hcaptcha-host-on-shell", "turnstile-host-on-shell", "aws-waf-sdk-on-shell",
        "embedded-tagline-and-javascript-block-only", "embedded-site-noise-only", "embedded-site-type-list-only",
        "embedded-broken-json-ld", "embedded-199-chars", "embedded-nested-quote-counted-once",
        "embedded-text-before-too-deep-json-ld", "unrelated-script-type", "valueless-description"])
def test_static_shell_page_refuses_at_javascript_required_and_names_the_auto_retry(htmlurl, monkeypatch, html):
    # GIVEN a 200 JavaScript shell: little visible text, a script and an empty root or enable-JS message
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    expected = page_refused(PAGE, html.encode(), "javascript_required", STATIC_SHELL)
    assert calls == [], "acquisition starts without a request"
    # WHEN static URL acquisition checks the decoded page
    result = htmlurl._run_url(PAGE)
    # THEN it refuses instead of reporting the empty shell as converted content
    assert (result, calls) == ((1, expected, ""), [PAGE]), \
        "a static JavaScript shell must refuse and point at --render-js auto"


@pytest.mark.parametrize("headers,html", [
    ((("Server", "ddos-guard"),), DDOS_GUARD_ARTICLE),
    ((("x-datadome", "protected"),), ARTICLE),
    ((("Server", "QRATOR"),), ARTICLE),
    ((), RECAPTCHA_ARTICLE),
    ((), SMALL_PAGE),
    ((), SMARTCAPTCHA_MENTION),
    ((), SCRIPTED_NOTE),
    ((), rooted("x" * 1000)),
    ((), rooted("x" * 999)),
    ((), rooted("x" * 200)),
    ((), APP_WIDGET_ARTICLE),
    ((), AWS_WAF_ARTICLE),
], ids=["ddos-guard-server-on-long-article", "datadome-header-on-200-article", "qrator-server-on-200-article",
        "comment-form-recaptcha",
        "small-page-without-script", "smartcaptcha-mentioned-in-text", "small-page-with-analytics-script",
        "empty-root-1000-visible", "empty-root-999-visible", "empty-root-200-visible",
        "empty-app-widget-500-visible", "aws-waf-sdk-on-long-article"])
def test_page_check_converts_ordinary_pages_with_weak_markers_or_little_text(
        htmlurl, monkeypatch, tmp_path, headers, html):
    # GIVEN an ordinary 200 page written in its own canonical snapshot markup
    body = html.encode()
    _, (code, receipt, markdown) = converted(tmp_path, PAGE, ".html", body)
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html, *headers)})
    assert code == 0, "the page must convert as a local file"
    # WHEN static URL acquisition checks and converts it
    result = htmlurl._run_url(PAGE)
    # THEN it converts with the exact static receipt
    assert (rendering_result(result), calls) == (
        (0, dict(receipt, source=PAGE, receipt_schema="brewdoc.receipt/2",
                 acquisition=static_page(PAGE, body, body)), markdown), [PAGE],
    ), "weak markers on long pages and short pages without shell evidence must not refuse"


@pytest.mark.parametrize("render_js,recorded", [("auto", "auto"), (True, "always"), ("always", "always")],
                         ids=["auto", "bare-flag", "always"])
def test_javascript_modes_render_a_static_shell_once_from_the_decoded_source(
        htmlurl, monkeypatch, tmp_path, render_js, recorded):
    # GIVEN a static shell whose JS capture produces content
    body = HN_SHELL.encode()
    snapshot = RENDERED_HN.encode()
    _, (code, receipt, markdown) = converted(tmp_path, PAGE, ".html", snapshot)
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(HN_SHELL)}, RENDERED_HN)
    assert code == 0, "the rendered snapshot must convert as a local file"
    # WHEN URL acquisition runs in auto or always mode
    result = htmlurl._run_url(PAGE, render_js=render_js)
    # THEN JS runs once on the decoded source, with no second request, and the receipt names the mode
    assert (rendering_result(result), events) == (
        (0, dict(receipt, source=PAGE, receipt_schema="brewdoc.receipt/2",
                 acquisition=js_page(PAGE, body, snapshot, recorded)), markdown),
        ["runtime", PAGE, ("render", HN_SHELL, PAGE)],
    ), "JS must run from the already decoded page and record render_js"


@pytest.mark.parametrize("placeholder", [
    '<div id="app"></div><span hidden>{}</span>',
    '<div id="app"><span aria-hidden="true">{}</span></div>',
    '<div id="app"><span style="display:none">{}</span></div>',
    '<style>.old{{display:none}}</style><div id="app"><span class="old">{}</span></div>',
], ids=["sibling", "aria", "inline", "stylesheet"])
def test_hidden_placeholders_do_not_mask_an_empty_app(htmlurl, monkeypatch, placeholder):
    # GIVEN enough hidden text to exceed the shell threshold
    html = placeholder.format("x" * 240) + '<script>start()</script>'
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(html)}, '<p>Actual news</p>')
    assert html.count("x" * 240) == 1, "the placeholder must be present in the fetched source"
    # WHEN auto checks the visible document
    code, receipt, markdown = rendering_result(htmlurl._run_url(PAGE, render_js="auto", body_only=True))
    # THEN the runtime receives the original source exactly once
    assert (code, receipt["acquisition"]["capture_status"], markdown, events) == (
        0, "settled", "Actual news\n", ["runtime", PAGE, ("render", html, PAGE)],
    ), "hidden text must not prevent the app from starting"


@pytest.mark.parametrize("sheet, inline, expected", [
    ("@media screen and (min-width:800px){.compact{display:none}}", "", "Desktop\n"),
    ("@media (max-width:799px){.compact{display:none}}", "", "Desktop\n\nMobile\n"),
    (".compact{display:none!important}", "display:block", "Desktop\n"),
    (".compact{display:none!important}", "display:block!important", "Desktop\n\nMobile\n"),
    (".compact{display:none} #item{display:block}", "", "Desktop\n\nMobile\n"),
    (".unused, p.compact{display:none}", "", "Desktop\n"),
    ("#item{display:block} #item{display:none}", "", "Desktop\n"),
    (".compact{display:block!important}", "display:none", "Desktop\n\nMobile\n"),
    (".compact{display:none} @supports (display:grid){.compact{display:grid}}", "", "Desktop\n\nMobile\n"),
    (".compact{display:none}" * 65, "", "Desktop\n\nMobile\n"),
    ("/* .compact{display:none} */", "", "Desktop\n\nMobile\n"),
    (".compact{display:none}", "/* note */ display:block", "Desktop\n\nMobile\n"),
    (".compact{background-image:url(foo;display:none;bar)}", "", "Desktop\n\nMobile\n"),
    (r".compact{display:none}</style><style>#item{d\69 splay:block}", "", "Desktop\n\nMobile\n"),
], ids=["desktop", "mobile", "important", "inline", "specificity", "compound", "order", "unhide",
        "unknown", "budget", "comment", "inline-comment", "embedded-semicolon", "escaped-override"])
def test_url_snapshot_respects_embedded_display_rules(htmlurl, monkeypatch, sheet, inline, expected):
    # GIVEN two versions of the same content and their embedded CSS
    html = f'<style>{sheet}</style><p>Desktop</p><p id="item" class="compact" style="{inline}">Mobile</p>'
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    assert calls == [], "the request must start with an empty network trace"
    # WHEN a static URL is converted at the existing capture width
    code, receipt, markdown = rendering_result(htmlurl._run_url(PAGE, body_only=True))
    # THEN only proven hidden content is suppressed without fetching more resources
    assert (code, receipt["acquisition"]["mode"], markdown, calls) == (
        0, "static", expected, [PAGE],
    ), "visibility must respect cascade order, active media and uncertainty"


@pytest.mark.parametrize("initial, rendered, expected", [
    ("", "A" * 200, (0, "settled", "Enable JavaScript\n\n" + "A" * 200 + "\n")),
    ("A" * 200, "A" * 200, (1, "refused", "")),
    ("", "A" * 199, (1, "refused", "")),
    ("", "A" * 200 + '<div id="root"></div>', (1, "refused", "")),
    ("", "A" * 200 + " Please enable cookies", (1, "refused", "")),
], ids=["content", "unchanged", "minimal", "empty-root", "challenge"])
def test_auto_accepts_substantial_new_content_beside_a_stale_notice(htmlurl, monkeypatch, initial, rendered, expected):
    # GIVEN a static JS notice remains in the DOM while the app loads
    header = '<script src="/app.js"></script><p>Enable JavaScript</p>'
    source = header + initial
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(source)}, header + rendered)
    assert events == [], "the shell check must start before rendering"
    # WHEN inspecting the captured body against the original text
    code, line, text = rendering_result(htmlurl._run_url(PAGE, render_js="auto", body_only=True))
    # THEN genuine shell and challenge evidence still takes priority
    assert (code, line["acquisition"]["capture_status"], text) == expected, "only useful new content clears a notice"


def test_auto_renders_a_shell_that_also_loads_a_recaptcha_script(htmlurl, monkeypatch, tmp_path):
    # GIVEN an SPA shell with an empty root that also loads reCAPTCHA v3, and a capture that fills it
    html = captcha_shell(RECAPTCHA_V3)
    body = html.encode()
    snapshot = RENDERED_HN.encode()
    _, (code, receipt, markdown) = converted(tmp_path, PAGE, ".html", snapshot)
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(html)}, RENDERED_HN)
    assert code == 0, "the rendered snapshot must convert as a local file"
    # WHEN URL acquisition runs in auto mode
    result = htmlurl._run_url(PAGE, render_js="auto")
    # THEN shell evidence beats the captcha script host, so JS runs once and the capture converts
    assert (rendering_result(result), events) == (
        (0, dict(receipt, source=PAGE, receipt_schema="brewdoc.receipt/2",
                 acquisition=js_page(PAGE, body, snapshot, "auto")), markdown),
        ["runtime", PAGE, ("render", html, PAGE)],
    ), "a captcha script host on a JavaScript shell must not stop auto mode from rendering"


@pytest.mark.parametrize("mode,startup", [("implicit", [PAGE]), ("auto", ["runtime", PAGE])])
def test_auto_keeps_an_ordinary_page_static(htmlurl, monkeypatch, tmp_path, mode, startup):
    # GIVEN an ordinary page and an observable JS runtime
    body = SMALL_PAGE.encode()
    _, (code, receipt, markdown) = converted(tmp_path, PAGE, ".html", body)
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(SMALL_PAGE)}, RENDERED_HN)
    assert code == 0, "the page must convert as a local file"
    # WHEN URL acquisition runs in auto mode
    result = htmlurl._run_url(PAGE, render_js=mode)
    # THEN only explicit Auto checks prerequisites and neither mode executes a script
    assert (rendering_result(result), events) == (
        (0, dict(receipt, source=PAGE, receipt_schema="brewdoc.receipt/2",
                 acquisition=static_page(PAGE, body, body) | {"render_js": "auto"}), markdown),
        startup,
    ), "auto must stay static when the page is not a JavaScript shell"


@pytest.mark.parametrize("render_js,recorded", [("auto", "auto"), (True, "always")], ids=["auto", "always"])
def test_javascript_modes_refuse_a_shell_that_the_engine_did_not_fill(htmlurl, monkeypatch, render_js, recorded):
    # GIVEN a static shell whose JS capture is still a shell
    body = HN_SHELL.encode()
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(HN_SHELL)}, HN_SHELL)
    expected = page_refused(PAGE, body, "javascript_required", JS_SHELL, **(JS_ENVELOPE | {
        "engine": RAN_ENGINE, "pending": SETTLED, "render_js": recorded,
        "counts": {"requests": 1, "promise_jobs": 2, "timer_callbacks": 1}}))
    assert events == [], "acquisition starts without events"
    # WHEN URL acquisition runs JS on it
    result = htmlurl._run_url(PAGE, render_js=render_js)
    # THEN it refuses with the JS shell reason and keeps the run's engine and work counts
    assert (result, events) == ((1, expected, ""), ["runtime", PAGE, ("render", HN_SHELL, PAGE)]), \
        "an empty JS capture must refuse instead of converting the shell"


@pytest.mark.parametrize("html,snapshot", [
    (AIRBNB_SHELL, AIRBNB_DATA), (SOUNDCLOUD_SHELL, SOUNDCLOUD_DATA),
    (article_shell("x" * 200), '<html><head><title>Notes</title></head><body><h1>Notes</h1><p>%s</p></body></html>'
     % ("x" * 200)),
    (article_shell("café " * 41).replace("application/ld+json", " Application/LD+JSON ; charset=utf-8"),
     '<html><head><title>Notes</title></head><body><h1>Notes</h1><p>%s</p></body></html>' % ("café " * 41).strip()),
    (quote_shell(*LESSON), '<html><head><title>Quote</title></head><body><h1>Quote</h1><p>%s</p><p>%s</p></body>'
     '</html>' % LESSON),
], ids=["json-ld-listing", "noscript-track", "json-ld-200-chars-beside-broken-block",
        "json-ld-mime-parameters", "noscript-nested-quote-mentioning-javascript"])
def test_static_shell_with_embedded_page_text_converts_a_partial_embedded_data_snapshot(
        htmlurl, monkeypatch, tmp_path, html, snapshot):
    # GIVEN a static shell whose JSON-LD or noscript blocks carry at least 200 chars of page text
    body = html.encode()
    _, (code, receipt, markdown) = converted(tmp_path, PAGE, ".html", snapshot.encode())
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    assert code == 0, "the embedded-data snapshot must convert as a local file"
    # WHEN static URL acquisition checks the decoded page
    result = htmlurl._run_url(PAGE)
    # THEN it converts title, description and body items as a partial capture that keeps the JS error
    acquisition = embedded(static_page(PAGE, body, snapshot.encode()), snapshot.encode())
    assert (rendering_result(result), calls) == (
        (0, expected_url_success(receipt, acquisition), markdown), [PAGE],
    ), "a shell with enough embedded page text must convert that text instead of refusing"


@pytest.mark.parametrize("render_js,recorded", [("auto", "auto"), (True, "always")], ids=["auto", "always"])
def test_javascript_modes_build_embedded_data_from_the_static_source_when_the_capture_is_still_a_shell(
        htmlurl, monkeypatch, tmp_path, render_js, recorded):
    # GIVEN a static JSON-LD shell whose JS capture is a different shell without embedded data
    body = AIRBNB_SHELL.encode()
    snapshot = AIRBNB_DATA.encode()
    _, (code, receipt, markdown) = converted(tmp_path, PAGE, ".html", snapshot)
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(AIRBNB_SHELL)}, HN_SHELL)
    assert code == 0, "the embedded-data snapshot must convert as a local file"
    # WHEN URL acquisition runs JS on it
    result = htmlurl._run_url(PAGE, render_js=render_js)
    # THEN one request and one render run, and the static source supplies the partial embedded-data snapshot
    acquisition = embedded(js_page(PAGE, body, snapshot, recorded), snapshot)
    assert (rendering_result(result), events) == (
        (0, expected_url_success(receipt, acquisition), markdown),
        ["runtime", PAGE, ("render", AIRBNB_SHELL, PAGE)],
    ), "a shell JS capture must fall back to embedded data from the static page, not the rendered DOM"


@pytest.mark.parametrize("evidence,render_js,changes,events", [
    (AWS_WAF_TOKEN + AWS_WAF_GOKU, None, {}, [PAGE]),
    (AWS_WAF_GOKU, None, {}, [PAGE]),
    (AWS_WAF_TOKEN + AWS_WAF_GOKU, "auto", {"render_js": "auto"}, ["runtime", PAGE]),
], ids=["token-host-and-goku-props", "goku-props-only", "auto-before-any-script"])
def test_aws_waf_202_challenge_refuses_at_the_challenge_stage_instead_of_javascript_required(
        htmlurl, monkeypatch, evidence, render_js, changes, events):
    # GIVEN an AWS WAF challenge shell answered with HTTP 202 and an observable JS runtime
    html = aws_waf(evidence)
    log = scripted(htmlurl, monkeypatch, {PAGE: dict(page_hop(html), status=202)}, RENDERED_HN)
    expected = page_refused(PAGE, html.encode(), "challenge", CAPTCHA % ("aws-waf", 202), challenge="aws-waf",
                            http_status=202, **changes)
    assert log == [], "acquisition starts without events"
    # WHEN URL acquisition checks the decoded page
    result = htmlurl._run_url(PAGE, render_js=render_js)
    # THEN it names the AWS WAF challenge with HTTP 202 and runs no script
    assert (result, log) == ((1, expected, ""), events), \
        "an AWS WAF challenge must refuse as a named challenge, never as a JavaScript shell"


@pytest.mark.parametrize("render_js,envelope,expected_events", [
    ("implicit", {"render_js": "auto"}, [PAGE]), ("auto", {"render_js": "auto"}, ["runtime", PAGE]),
    (True, JS_ENVELOPE, ["runtime", PAGE]),
], ids=["default", "auto", "always"])
def test_javascript_modes_refuse_a_challenge_before_running_any_script(
        htmlurl, monkeypatch, render_js, envelope, expected_events):
    # GIVEN a generic browser-check page and an observable JS runtime
    body = BROWSER_CHECK.encode()
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(BROWSER_CHECK)}, RENDERED_HN)
    expected = page_refused(PAGE, body, "challenge", CAPTCHA % ("generic", 200), challenge="generic",
                            **envelope)
    assert events == [], "acquisition starts without events"
    # WHEN URL acquisition runs in auto or always mode
    result = htmlurl._run_url(PAGE, render_js=render_js)
    # THEN the challenge refuses before any script runs
    assert (result, events) == ((1, expected, ""), expected_events), \
        "a challenge page must refuse before JS execution in both modes"


@pytest.mark.parametrize("render_js,envelope", [
    ("auto", {"render_js": "auto"}), (True, JS_ENVELOPE), ("always", JS_ENVELOPE),
], ids=["auto", "bare-flag", "always"])
def test_javascript_modes_check_the_runtime_before_any_request(htmlurl, monkeypatch, render_js, envelope):
    # GIVEN a missing JS runtime and an observable request seam
    from brewdoc import htmljs

    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(HN_SHELL)})
    monkeypatch.setattr(htmljs, "_check_runtime", failing(lambda: htmljs.JSUnavailableError(
        "JS runtime unavailable; install brewdoc[render-js]")))
    expected = dict(refused(ROUTES[".html"], PAGE, PAGE, "prerequisites", None,
                            counts={"requests": 0, "promise_jobs": 0, "timer_callbacks": 0}, **envelope),
                    **because("JavaScript engine unavailable"))
    assert calls == [], "acquisition starts without a request"
    # WHEN the caller explicitly requests auto or always mode
    result = htmlurl._run_url(PAGE, render_js=render_js)
    # THEN it refuses at prerequisites without any HTTP request
    assert (result, calls) == ((1, expected, ""), []), "explicit JS must refuse before HTTP"


@pytest.mark.parametrize("html", [
    HN_SHELL, '<main><p>Loading...</p></main><script src="app.js"></script>',
], ids=["empty-root", "loading-placeholder"])
def test_auto_without_a_runtime_refuses_an_empty_shell_after_one_request(htmlurl, monkeypatch, html):
    # GIVEN no installed runtime and a shell without usable text
    from brewdoc import htmljs

    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    monkeypatch.setattr(htmljs, "_check_runtime", failing(lambda: htmljs.JSUnavailableError("JS runtime unavailable")))
    expected = page_refused(PAGE, html.encode(), "prerequisites",
                            "URL page needs JavaScript and the engine is unavailable",
                            render_js="auto")
    assert calls == [], "acquisition starts without a request"
    # WHEN Auto detects missing content
    result = htmlurl._run_url(PAGE, render_js="implicit")
    # THEN a shell cannot pass as a complete page
    assert (result, calls) == ((1, expected, ""), [PAGE]), "missing runtime must not trigger a retry"


def test_auto_without_time_to_start_refuses_a_loading_placeholder(htmlurl, monkeypatch):
    # GIVEN a page whose only visible content is a loading indicator
    from brewdoc import htmljs

    html = '<main><p>Loading...</p></main><script src="app.js"></script>'
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    monkeypatch.setattr(htmljs, "_check_runtime", failing(lambda: htmlurl.URLTimeoutError("startup deadline")))
    assert calls == [], "acquisition starts without a request"
    # WHEN the HTML arrives but the runtime cannot start in time
    code, line, text = htmlurl._run_url(PAGE, render_js="implicit", body_only=True)
    # THEN a timeout cannot turn a placeholder into a usable page
    assert (calls, code, line["reason"], line["acquisition"]["refusal_stage"], text) == (
        [PAGE], 1, JS_SHELL, "javascript_required", "",
    ), "an empty timeout fallback must refuse"


@pytest.mark.parametrize("failure,expected", [
    (lambda js, url: js.JSUnavailableError("unsupported runtime"),
     (0, "Opening hours\n", "partial", "static_html", "javascript_unavailable", True)),
    (lambda js, url: url.URLTimeoutError("startup deadline"),
     (0, "Opening hours\n", "partial", "initial_html_timeout_fallback", "initial_html_timeout_fallback", True)),
    (lambda js, url: BrewdocError("engine identity differs"),
     (1, "", "refused", None, "prerequisites", False)),
], ids=["unavailable", "deadline", "integrity"])
def test_auto_preserves_useful_static_text_only_for_recoverable_startup_failures(
        htmlurl, monkeypatch, failure, expected):
    # GIVEN visible opening hours and a separate empty target for a script
    from brewdoc import htmljs

    html = ('<main><p>Opening hours</p><p id="hours"></p></main>'
            '<script>document.getElementById("hours").textContent="9 to 5"</script>')
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    monkeypatch.setattr(htmljs, "_check_runtime", failing(lambda: failure(htmljs, htmlurl)))
    assert calls == [], "acquisition starts without a request"
    # WHEN the engine fails after the complete HTML arrives
    code, line, text = rendering_result(htmlurl._run_url(PAGE, render_js="implicit", body_only=True))
    capture = line["acquisition"]
    # THEN a hard failure still refuses and a partial result carries a warning
    assert (calls, code, text, capture["capture_status"], capture["snapshot"]["kind"],
            capture["errors"][0]["category"], line["reason"].endswith(PARTIAL_NOTICE)) == (
        [PAGE], *expected,
    ), "Auto must preserve usable HTML only when startup failure allows recovery"


def test_auto_without_a_runtime_preserves_embedded_content_with_a_warning(htmlurl, monkeypatch, tmp_path):
    # GIVEN a listing whose product and review are available in JSON-LD
    from brewdoc import htmljs

    snapshot = AIRBNB_DATA.encode()
    _, (code, receipt, markdown) = converted(tmp_path, PAGE, ".html", snapshot)
    calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(AIRBNB_SHELL)})
    monkeypatch.setattr(htmljs, "_check_runtime", failing(lambda: htmljs.JSUnavailableError("JS runtime unavailable")))
    assert (code, calls) == (0, []), "the local listing must convert without requests"
    # WHEN Auto cannot start the engine
    result = htmlurl._run_url(PAGE, render_js="implicit")
    # THEN the receipt discloses the omission and the Markdown retains the original facts
    expected = embedded(static_page(PAGE, AIRBNB_SHELL.encode(), snapshot), snapshot)
    expected.update(render_js="auto", error_count=2)
    expected["errors"].insert(0, {"category": "javascript_unavailable", "resource_url": PAGE})
    assert (rendering_result(result), calls) == (
        (0, expected_url_success(receipt, expected), markdown), [PAGE],
    ), "Auto must preserve embedded page content without retrying"


@pytest.mark.parametrize("render_js", ["never", "AUTO", "", ["auto"]],
                         ids=["never", "upper-case-auto", "empty-string", "list"])
def test_unknown_render_js_mode_refuses_at_options_before_any_request(htmlurl, monkeypatch, render_js):
    # GIVEN a render_js value outside None, False, True, "auto" and "always", and an observable runtime
    events = scripted(htmlurl, monkeypatch, {PAGE: page_hop(HN_SHELL)}, RENDERED_HN)
    expected = dict(refused(ROUTES[".html"], PAGE, PAGE, "options", None, requested_url=None, url_sha256=None,
                            counts={"requests": 0, "promise_jobs": 0, "timer_callbacks": 0}),
                    **because(RENDER_JS_MODES))
    assert events == [], "acquisition starts without events"
    # WHEN a Python caller passes it to URL acquisition
    result = htmlurl._run_url(PAGE, render_js=render_js)
    # THEN it refuses at options before prerequisites or HTTP, and the receipt never echoes the value
    assert (result, events) == ((1, expected, ""), []), \
        "an unknown render_js mode must refuse instead of behaving like auto"


@pytest.mark.parametrize("mode,startup", [("implicit", []), ("auto", ["runtime"])])
def test_auto_on_a_document_keeps_the_static_receipt_and_runs_no_script(htmlurl, monkeypatch, tmp_path, mode, startup):
    # GIVEN a PDF response and an observable JS runtime
    url = "https://example.com/files/report"
    body = pdf_bytes(tmp_path)
    _, (code, receipt, markdown) = converted(tmp_path, url, ".pdf", body)
    events = scripted(htmlurl, monkeypatch, {url: ok((("Content-Type", "application/pdf"),), body)}, RENDERED_HN)
    assert code == 0, "the synthetic PDF must convert as a local file"
    # WHEN URL acquisition runs in auto mode
    result = htmlurl._run_url(url, render_js=mode)
    # THEN the document converts with the static receipt and render_js auto
    assert (rendering_result(result), events) == (
        (0, dict(receipt, source=url, receipt_schema="brewdoc.receipt/2",
                 acquisition=document_acquisition(url, url, body, body) | {"render_js": "auto"}), markdown),
        [*startup, url],
    ), "auto on a document must keep capture_status static and run no script"
