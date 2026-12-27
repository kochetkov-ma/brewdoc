"""Check the finite public-search permission at the real parent and HTTP boundaries."""

import hashlib
import http.client
import io
import json
import socket
import threading
import time
from urllib.parse import urlencode

import pytest

from brewdoc import _urlpolicy, cli, htmljs, htmlurl
from test_html_timeout import _html_response


DOCUMENT = "https://hn.algolia.com/"
PUBLIC_KEY = "0123456789abcdef0123456789abcdef"
SEARCH = "https://uj5wyc0l7x-dsn.algolia.net/1/indexes/Item_dev/query?" + urlencode({
    "x-algolia-agent": "Synthetic search witness", "x-algolia-application-id": "UJ5WYC0L7X",
    "x-algolia-api-key": PUBLIC_KEY,
})
FORM = "application/x-www-form-urlencoded"
BODY = '''{ "query":"питон 🙂", "analyticsTags":[], "page":0, "hitsPerPage":1,
"minWordSizefor1Typo":4,"minWordSizefor2Typos":8,"advancedSyntax":true,
"ignorePlurals":false,"clickAnalytics":false,"minProximity":7,"numericFilters":[],
"tagFilters":[["story"]],"typoTolerance":true,"queryType":"prefixNone",
"restrictSearchableAttributes":["title"],"getRankingInfo":false }'''


@pytest.fixture
def trusted_search_key(monkeypatch):
    """Pin synthetic public input without replacing any real profile validator."""
    monkeypatch.setattr(_urlpolicy, "_SEARCH_KEY_SHA256", hashlib.sha256(PUBLIC_KEY.encode()).hexdigest(), raising=False)


def search_record(**changes):
    """Return a synthetic XHR record with original primitive body and explicit types."""
    return {"url": SEARCH, "kind": "api", "method": "POST", "body_present": True,
            "body": BODY, "xhr": True, "with_credentials": False, "headers_conflict": False,
            "headers": {"content-type": FORM}, "mode": "cors", "credentials": "same-origin",
            "redirect": "follow", **changes}


def api_response(url=SEARCH, body=b"synthetic reply", headers=()):
    """Supply unit response bytes unrelated to retained GET content oracles."""
    return {"status": 200, "headers": (("Access-Control-Allow-Origin", "*"), *headers),
            "body": body, "entity": body, "final_url": url}


def search_body(**changes):
    """Create synthetic schema cases separately from retained original sender bodies."""
    return json.dumps({**json.loads(BODY), **changes}, ensure_ascii=False, separators=(",", ":"))


def _serve_http(server, received, reply):
    """Read one real HTTP frame, retaining EOF cleanup when the request is refused."""
    with server, server.makefile("rb") as incoming:
        line = incoming.readline()
        if not line:
            return
        headers = []
        for header in incoming:
            if header == b"\r\n":
                break
            headers.append(header)
        length = int(next(header.split(b":", 1)[1] for header in headers
                          if header.lower().startswith(b"content-length:")))
        received.append((line, headers, incoming.read(length)))
        server.sendall(b"HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\nContent-Length: 15\r\n\r\n" + reply)


class SocketStub:
    """Record only whether the owner closed the connection."""

    closed = False

    def close(self):
        """Record the end of the connection."""
        self.closed = True


def test_post_redirect_is_hard_before_reading_a_truncated_entity(monkeypatch):
    # GIVEN real HTTP parsing has accepted redirect headers with one missing body byte.
    stream = io.BytesIO(b"HTTP/1.1 303 See Other\r\nLocation: https://fixture.test/follow\r\nContent-Length: 1\r\n\r\n")
    socket_stub = SocketStub()
    socket_stub.makefile = lambda mode: stream
    response = http.client.HTTPResponse(socket_stub)
    response.begin()
    requests, reads, timers = [], [], []
    original_read, original_timer = response.read1, threading.Timer
    assert (response.status, response.length, stream.read()) == (303, 1, b""), "the real parser must know the redirect before encountering EOF"

    class RedirectConnection:
        """Retain one HTTP emission and socket ownership without real network I/O."""

        sock = socket_stub

        def request(self, method, target, *, body=None, headers=None):
            requests.append((method, target, body))

        def getresponse(self):
            return response

        def close(self):
            response.close()
            self.sock.close()

    def read(size):
        """Record any entity read through the real HTTP response implementation."""
        reads.append(size)
        return original_read(size)

    def timer(*arguments):
        """Retain the actual owned watchdog so cleanup can be checked after refusal."""
        owned = original_timer(*arguments)
        timers.append(owned)
        return owned

    monkeypatch.setattr(response, "read1", read)
    monkeypatch.setattr(htmlurl, "_resolve", lambda *arguments: ["93.184.216.34"])
    monkeypatch.setattr(htmlurl, "_connect", lambda *arguments: RedirectConnection())
    monkeypatch.setattr(htmlurl.threading, "Timer", timer)
    # WHEN the guarded HTTP boundary receives a POST redirect with a truncated entity.
    with pytest.raises(htmlurl.URLPolicyError) as refused:
        htmlurl._request("https://fixture.test/search", time.monotonic() + 10,
                         "*/*", search_body=b"original query")
    # THEN known redirect policy wins without body reads, replay or leaked ownership.
    assert type(refused.value) is htmlurl.URLPolicyError, "a body-framing fault must not replace the known hard POST redirect refusal"
    assert (requests, reads, socket_stub.closed, [owned.is_alive() for owned in timers]) == (
        [("POST", "/search", b"original query")], [], True, [False],
    ), "a refused POST redirect must never read its entity or follow its Location and must join its watchdog"


OPTIONS, HEADERS = {"error": "request_options_unsupported"}, {"error": "request_headers_unsupported"}
OTHER_PROFILES = {
    "plaintext": {"url": SEARCH.replace("https:", "http:")}, "other-tenant": {"url": SEARCH.replace("uj5wyc0l7x-dsn", "other-dsn")},
    "other-index": {"url": SEARCH.replace("Item_dev", "Other")}, "encoded-path": {"url": SEARCH.replace("Item_dev", "%49tem_dev")},
    "other-app": {"url": SEARCH.replace("UJ5WYC0L7X", "OTHER")}, "other-key": {"url": SEARCH.replace(PUBLIC_KEY, "wrong-public-key")},
    "extra-query-key": {"url": SEARCH + "&extra=1"}, "duplicate-query-key": {"url": SEARCH + "&x-algolia-api-key=" + PUBLIC_KEY},
    "long-agent": {"url": SEARCH.replace("Synthetic+search+witness", "x" * 513)},
    "unprintable-agent": {"url": SEARCH.replace("Synthetic+search+witness", "%0A")},
    "fetch": {"xhr": False}, "script": {"kind": "script"}, "credentialed-xhr": {"with_credentials": True},
    "credentials": {"credentials": "include"}, "opaque": {"mode": "no-cors"}, "manual-redirect": {"redirect": "manual"},
}
OTHER_HEADERS = {
    "content-type": ({"content-type": "application/json"}, False), "accept": ({"content-type": FORM, "Accept": "text/html"}, False),
    "authorization": ({"content-type": FORM, "Authorization": "synthetic"}, False),
    "case-collision": ({"content-type": FORM, "Content-Type": FORM}, False), "repeated": ({"content-type": FORM}, True),
}
OTHER_BODIES = {
    "boolean-integer": search_body(page=True), "negative": search_body(page=-1), "no-hits": search_body(hitsPerPage=0),
    "integer-boolean": search_body(advancedSyntax=1), "query-type": search_body(query=0), "query-kind": search_body(queryType="prefixAll"),
    "typo-kind": search_body(typoTolerance="anything"), "array-member": search_body(analyticsTags=[1]),
    "nested-plain-array": search_body(analyticsTags=[["x"]]), "no-array": search_body(tagFilters="story"),
    "extra-field": search_body(unapproved="field"), "not-an-object": "[]", "malformed": "{",
    "duplicate-field": BODY.replace('"query":', '"query":"duplicate","query":', 1), "not-a-number": BODY.replace('"page":0', '"page":NaN'),
    "surrogate": BODY.replace('"query":"питон 🙂"', '"query":"\ud800"'),
}


def test_only_the_exact_search_request_may_be_sent(trusted_search_key):
    # GIVEN well-formed requests that each differ from the one permitted search in one point
    records = {**OTHER_PROFILES, **{name: {"headers": headers, "headers_conflict": conflict}
                                    for name, (headers, conflict) in OTHER_HEADERS.items()},
               **{name: {"body": body} for name, body in OTHER_BODIES.items()},
               "same-origin-mode": {"mode": "same-origin"}, "no-web-scheme": {"url": SEARCH.replace("https:", "ftp:")}}
    requested = []
    # WHEN the parent checks each, and the permitted one from another page
    found = {name: htmljs._host_response(search_record(**changes), requested.append, DOCUMENT, DOCUMENT)
             for name, changes in records.items()}
    found["other-page"] = htmljs._host_response(search_record(), requested.append, "https://elsewhere.test/", DOCUMENT)
    # THEN each fails alone with its reason, and nothing is sent
    assert found == {**dict.fromkeys(OTHER_PROFILES, OPTIONS), **dict.fromkeys(OTHER_HEADERS, HEADERS),
                     **dict.fromkeys(OTHER_BODIES, OPTIONS), "same-origin-mode": {"error": "cors_denied"},
                     "no-web-scheme": {"error": "ancillary_transport_failed"}, "other-page": OPTIONS}, \
        "no page may send any other body"
    assert requested == [], "a refused request must not reach the network"


def sized_body(size):
    """Build exact byte witnesses using ASCII padding in a supported query string."""
    empty = search_body(query="")
    return search_body(query="x" * (size - len(empty.encode("utf-8"))))


def test_forged_records_and_excessive_searches_refuse_the_whole_page(trusted_search_key):
    # GIVEN records that no worker writes, forbidden destinations and bodies one unit above each limit
    policy, resource = htmlurl.URLPolicyError, htmlurl.URLResourceError
    forged = {"object-body": {"body": {}}, "absent-body": {"body_present": False}, "integer-presence": {"body_present": 1},
              "integer-xhr": {"xhr": 1}, "integer-credentials": {"with_credentials": 0}, "integer-conflict": {"headers_conflict": 0},
              "address-type": {"url": 7}, "header-list": {"headers": []}, "header-value": {"headers": {"content-type": 1}},
              "unknown-kind": {"kind": "style"},
              "port": {"url": SEARCH.replace(".net/", ".net:444/")},
              "userinfo": {"url": SEARCH.replace("https://", "https://synthetic-user@")}}
    excessive = {"bytes": sized_body(16385), "depth": search_body(tagFilters=[[[["story"]]]]),
                 "entries": search_body(analyticsTags=["x"] * 254),
                 "parser-depth": search_body(tagFilters=[]).replace('"tagFilters":[]', '"tagFilters":' + "[" * 8000 + "]" * 8000)}
    requested, found = [], {}
    # WHEN the parent checks each
    for name, changes in {**forged, **{name: {"body": body} for name, body in excessive.items()}}.items():
        with pytest.raises(htmlurl.BrewdocError) as refused:
            htmljs._host_response(search_record(**changes), requested.append, DOCUMENT, DOCUMENT)
        found[name] = type(refused.value)
    # THEN none is softened into an unsupported option, and nothing is sent
    assert (found, requested) == ({**dict.fromkeys(forged, policy), **dict.fromkeys(excessive, resource)}, []), \
        "a broken protocol or limit must refuse the page"


def test_searches_at_every_limit_are_sent_unchanged(trusted_search_key):
    # GIVEN bodies exactly at the byte, depth and entry limits, and the other permitted values
    bodies = [BODY, sized_body(16384), search_body(tagFilters=[[["story"]]]), search_body(analyticsTags=["x"] * 253),
              search_body(typoTolerance="min", queryType="prefixLast"), search_body(typoTolerance="strict")]
    requested = []
    # WHEN the parent checks each
    answers = [htmljs._host_response(search_record(body=body), lambda record: (requested.append(record), api_response())[1],
                                     DOCUMENT, DOCUMENT)["body"] for body in bodies]
    # THEN the original text is sent, not a rewritten one
    assert (answers, requested) == (["synthetic reply"] * len(bodies), [
        {"url": SEARCH, "kind": "api", "origin": "https://hn.algolia.com", "requested_with": False,
         "method": "POST", "body": body, "content_type": FORM} for body in bodies]), "validation must not change the body"


FULL, SENT = 32 * 1048576, len(BODY.encode())


@pytest.mark.parametrize("budget,left,reply,expected", [
    ((149, FULL - SENT - 5), 10, b"reply", (b"reply", (150, FULL), [BODY.encode()])),
    ((150, 0), 10, b"", (htmlurl.URLResourceError, (150, 0), [])),
    ((0, FULL - SENT + 1), 10, b"", (htmlurl.URLResourceError, (0, FULL - SENT + 1), [])),
    ((0, FULL - SENT), 10, b"x", (htmlurl.URLResourceError, (1, FULL + 1), [BODY.encode()])),
    ((150, 0), -1, b"", (htmlurl.URLResourceError, (150, 0), [])),
    ((0, FULL), -1, b"", (htmlurl.URLResourceError, (0, FULL), [])),
    ((0, 0), -1, b"", (htmlurl.URLTimeoutError, (0, 0), [])),
], ids=["at-both-limits", "request-151", "sent-byte-too-many", "received-byte-too-many", "late-request-151",
        "late-byte-too-many", "late"])
def test_search_counts_against_the_shared_limits_of_the_page(budget, left, reply, expected, trusted_search_key, monkeypatch):
    # GIVEN what a page has used up already, and the time that is left
    calls = []
    monkeypatch.setattr(htmlurl, "_request", lambda *args, **options: (calls.append(options["search_body"]), {
        "status": 200, "headers": (), "entity": reply, "body": reply})[1])
    shared = dict(zip(("accepted_requests", "decoded_bytes"), budget))
    # WHEN it searches
    try:
        found = htmlurl._fetch(SEARCH, deadline=time.monotonic() + left, kind="api", origin="https://hn.algolia.com",
                               budget=shared, search_body=BODY)["body"]
    except htmlurl.BrewdocError as error:
        found = type(error)
    # THEN sent and received bytes count once, and a broken limit comes before a late request
    assert (found, tuple(shared.values()), calls) == expected, "a search must not get limits of its own"


def test_no_redirect_of_a_search_is_followed(trusted_search_key, monkeypatch):
    # GIVEN a server that answers a search with a redirect to a public address
    statuses, calls, found = [300, 303, 307, 399], [], []
    monkeypatch.setattr(htmlurl, "_request", lambda url, *args, **options: (calls.append(url), {
        "status": statuses[len(calls) - 1], "headers": (("Location", "https://example.test/target"),),
        "entity": b"", "body": b""})[1])
    # WHEN each redirect status arrives
    for _ in statuses:
        with pytest.raises(htmlurl.BrewdocError) as refused:
            htmlurl._fetch(SEARCH, deadline=time.monotonic() + 10, kind="api", origin="https://hn.algolia.com", search_body=BODY)
        found.append(type(refused.value))
    # THEN the body is sent once and never to another address
    assert (calls, found) == ([SEARCH] * 4, [htmlurl.URLPolicyError] * 4), "a redirect must not repeat or move a search"


KIND, ORIGIN, MARKER, POLICY, OWN = (
    "URL request kind refused", "URL request Origin refused", "URL controlled XHR marker refused",
    "URL search request policy refused", "URL child request policy refused")
REFUSED_OPTIONS = {
    "unknown-kind": ({"kind": "image"}, KIND),
    "origin-with-path": ({"origin": "https://hn.algolia.com/a"}, ORIGIN),
    "origin-with-query": ({"origin": "https://hn.algolia.com/?a"}, ORIGIN),
    "origin-with-fragment": ({"origin": "https://hn.algolia.com/#a"}, ORIGIN),
    "marker-type": ({"requested_with": 1}, MARKER), "marker-of-a-script": ({"kind": "script", "requested_with": True}, MARKER),
    "marker-without-origin": ({"origin": None, "requested_with": True}, MARKER),
    "search-with-marker": ({"requested_with": True}, POLICY), "search-of-a-script": ({"kind": "script"}, POLICY),
    "search-in-bytes": ({"search_body": BODY.encode()}, POLICY), "other-search": ({"search_body": "{}"}, POLICY),
    "own-header-that-names-a-user": ({"search_body": None, "page_headers": {"cookie": "a=1"}}, OWN),
    "own-header-with-a-search": ({"page_headers": {"x-client": "web"}}, OWN),
    "own-method": ({"search_body": None, "method": "DELETE"}, OWN),
}


def test_request_outside_the_rules_is_refused_before_any_connection(trusted_search_key, monkeypatch):
    # GIVEN the permitted search, each time with one option outside the rules
    calls, found = [], {}
    monkeypatch.setattr(htmlurl, "_request", lambda *args, **options: calls.append(args))
    # WHEN the parent is asked to send each
    for name, (changes, _reason) in REFUSED_OPTIONS.items():
        with pytest.raises(htmlurl.URLPolicyError) as refused:
            htmlurl._fetch(SEARCH, **{"kind": "api", "origin": "https://hn.algolia.com", "search_body": BODY, **changes})
        found[name] = (str(refused.value), refused.value.acquisition_stage)
    # THEN each names its own rule at the url stage, and nothing is sent
    assert (found, calls) == ({name: (reason, "url") for name, (_changes, reason) in REFUSED_OPTIONS.items()}, []), \
        "no caller may widen what a request can carry"


def test_answer_without_clear_permission_stays_hidden(trusted_search_key):
    # GIVEN answers to a permitted search that do not allow the page to read them
    allow = "Access-Control-Allow-Origin"
    answers = [(), ((allow, "https://other.test"),), ((allow, "*"), (allow.lower(), "*"))]
    requested = []

    def fetch(record):
        """Send each permitted search and return the next answer."""
        requested.append(record["url"])
        return {"status": 200, "headers": answers[len(requested) - 1], "body": b"private response", "final_url": SEARCH}

    # WHEN the page searches
    found = [htmljs._host_response(search_record(), fetch, DOCUMENT, DOCUMENT) for _ in answers]
    # THEN it learns only that access was denied
    assert (found, requested) == ([{"error": "cors_denied"}] * 3, [SEARCH] * 3), "a page must not read a private answer"


@pytest.mark.parametrize("url,shown", [
    (DOCUMENT + "data", {"content-type": "text/plain", "x-total": "3", "access-control-allow-origin": "*",
                         "access-control-expose-headers": "Set-Cookie, Set-Cookie2"}),
    ("https://other.test/data", {"content-type": "text/plain"}),
], ids=["same-site", "other-site"])
def test_page_never_sees_a_cookie_header(url, shown):
    # GIVEN an answer with cookies that another site even exposes by CORS
    headers = (("Content-Type", "text/plain"), ("Set-Cookie", "a=1"), ("set-cookie2", "b=2"), ("X-Total", "3"),
               ("Access-Control-Allow-Origin", "*"), ("Access-Control-Expose-Headers", "Set-Cookie, Set-Cookie2"))
    requested = []
    # WHEN the page asks for it
    response = htmljs._host_response({"url": url}, lambda request: (requested.append(request), {
        "status": 418, "headers": headers, "final_url": request["url"], "body": b"x"})[1], DOCUMENT, DOCUMENT)
    # THEN status, text and every other permitted header arrive without the cookies
    assert (response, requested) == (
        {"body": "x", "status": 418, "headers": shown, "url": url, "redirected": False},
        [{"url": url, "kind": "api", "origin": "https://hn.algolia.com", "requested_with": False}]), \
        "a browser hides cookie headers from scripts"


@pytest.mark.parametrize("flags,expected", [
    ([], (1, "refused", [(DOCUMENT, None)])),
    (["--render-js", "auto"], (0, "settled", [(DOCUMENT, None), (SEARCH, BODY.encode())])),
], ids=["implicit", "explicit-auto"])
def test_search_post_requires_explicit_javascript(flags, expected, trusted_search_key, monkeypatch, capsys):
    # GIVEN a script-only page and one valid search request behind a synthetic transport
    shell = b'<div id="app"></div><script>start()</script>'
    replies = {DOCUMENT: api_response(DOCUMENT, shell, (("Content-Type", "text/html"),)), SEARCH: api_response()}
    calls = []

    def request(url, *args, **options):
        calls.append((url, options.get("search_body")))
        return replies[url]

    def render(source, url, acquire, deadline, **options):
        reply = htmljs._host_response(search_record(), acquire, url, url)
        return {"html": "<p>" + reply["body"] + "</p>", "capture_status": "settled",
                "errors": [], "pending": {}, "counts": {}}

    monkeypatch.setattr(htmlurl, "_request", request)
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", render)
    assert calls == [], "transport starts unused"
    # WHEN the CLI acquires the same page with or without explicit script permission
    code = cli.main(["--url", DOCUMENT, *flags])
    receipt = json.loads(capsys.readouterr().out.partition("\n")[0])
    # THEN only explicit modes can submit the original search body
    assert (code, receipt["acquisition"]["capture_status"], calls) == expected, "implicit capture must never send a POST"


def test_admitted_search_reaches_real_http_with_original_utf8_bytes_and_form_header(trusted_search_key, monkeypatch):
    # GIVEN a complete synthetic search and a real http.client socketpair edge.
    client, server = socket.socketpair()
    connection = htmlurl.http.client.HTTPConnection("uj5wyc0l7x-dsn.algolia.net", 443)
    connection.sock = client
    received = []
    reply = b"synthetic reply"

    thread = threading.Thread(target=_serve_http, args=(server, received, reply), daemon=True)
    monkeypatch.setattr(htmlurl, "_resolve", lambda *args: ("93.184.216.34",))
    monkeypatch.setattr(htmlurl, "_connect", lambda *args: connection)
    original_fetch = htmlurl._fetch
    providers = {"html": lambda url, **options: _html_response(b"<p>Initial article</p>", **options), "api": original_fetch}

    def fetch(url, **options):
        """Keep initial HTML synthetic and send the admitted API through actual transport."""
        response = providers[options.get("kind", "html")](url, **options)
        return {**response, "final_url": url}

    def render(source, url, acquire, deadline, *, soft_window):
        """Use the existing parent callback signature before any new transport keyword."""
        response = htmljs._host_response(search_record(), acquire, DOCUMENT, DOCUMENT)
        assert response.get("body") == "synthetic reply", "an admitted POST must reach guarded HTTP before returning content"
        return {"html": "<html><body><p>synthetic reply</p></body></html>", "capture_status": "settled",
                "errors": [], "pending": {}, "counts": {}}

    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", render)
    monkeypatch.setattr(htmlurl, "_fetch", fetch)
    assert len(reply) == 15, "the controlled response must have complete framing"
    thread.start()
    # WHEN original request bytes cross orchestration, parent policy and the HTTP edge.
    try:
        code, receipt, markdown = htmlurl._run_url(DOCUMENT, render_js=True)
    finally:
        client.close()
        server.close()
        thread.join(2)
    # THEN method, byte length, original form payload and owned transport are exact.
    assert (code, receipt["acquisition"]["capture_status"], len(received), thread.is_alive(), client.fileno()) == (
        0, "settled", 1, False, -1,
    ), "the admitted original search must emit one HTTP request and close both owned endpoints"
    line, headers, body = received[0]
    assert (line, body, {header.split(b":", 1)[0].lower(): header.split(b":", 1)[1].strip() for header in headers}) == (
        b"POST " + SEARCH.partition(".net")[2].encode() + b" HTTP/1.1\r\n", BODY.encode("utf-8"),
        {b"host": b"uj5wyc0l7x-dsn.algolia.net", b"user-agent": htmlurl._USER_AGENT.encode(),
         b"accept": htmlurl._ACCEPT["api"].encode(), b"accept-encoding": b"gzip", b"connection": b"close",
         b"origin": b"https://hn.algolia.com", b"content-type": FORM.encode(),
         b"content-length": str(len(BODY.encode("utf-8"))).encode()},
    ), "guarded POST must preserve original UTF-8/form bytes and host-controlled headers"
