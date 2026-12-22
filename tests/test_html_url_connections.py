"""One capture looks up each host once and keeps one connection per origin, without sending a request twice."""

import contextlib
import http.client
import io
import queue
import socket
import ssl
import threading

import pytest

from brewdoc import htmlurl
from brewdoc.common import BrewdocError
from inspection_contract import readable_markdown
from test_html_js_content import native_supported
from test_html_url import Socket

A, B = "https://a.test", "https://b.test"
PUBLIC = "93.184.216.34"
UNREAD = io.DEFAULT_BUFFER_SIZE  # Python takes this much at once: 8 KiB, and 128 KiB in newer versions.


def answer(body=b"ok", *headers, status="200 OK", length=True, version="1.1"):
    """Return the raw bytes of one HTTP answer."""
    lines = ["HTTP/%s %s" % (version, status), "Content-Type: text/plain", *headers]
    lines += ["Content-Length: %d" % len(body)] if length else []
    return "\r\n".join(lines).encode() + b"\r\n\r\n" + body


def secured(stream, server=False):
    """Encrypt one end of a socket pair for real, without a certificate."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    context.maximum_version = ssl.TLSVersion.TLSv1_2
    context.set_ciphers("AECDH-AES256-SHA:@SECLEVEL=0")
    return context.wrap_socket(stream, server_side=server)


class Server:
    """Answer requests on real socket pairs. An answer of None ends the connection without a word.
    A late answer to an address leaves only when the next request arrives on the same connection."""

    def __init__(self, monkeypatch, answers, addresses=None, late=None, tls=False):
        self.answers, self.addresses, self.late, self.tls = answers, addresses or {}, late or {}, tls
        self.lookups, self.seen, self.threads = [], [], []
        self.unsettled = queue.Queue()
        monkeypatch.setattr(htmlurl, "_dns_lookup", self.lookup)
        monkeypatch.setattr(htmlurl, "_connect", self.connect)

    def lookup(self, host, port, deadline):
        """Give a host's addresses. A second question gets a private one, like a rebinding attack."""
        self.lookups.append(host)
        return self.addresses.get(host, (PUBLIC,)) if self.lookups.count(host) == 1 else ("10.0.0.5",)

    def connect(self, url, address, deadline, connect_deadline=None):
        """Open one numbered connection."""
        ours, theirs = socket.socketpair()
        for stream, option in ((ours, socket.SO_RCVBUF), (theirs, socket.SO_SNDBUF)):
            stream.setsockopt(socket.SOL_SOCKET, option, 1 << 18)  # A whole answer fits, so sending never waits.
        thread = threading.Thread(target=self.serve, args=(theirs, len(self.threads) + 1, url), daemon=True)
        self.threads.append(thread)
        connection = http.client.HTTPConnection(url.split("/")[2], timeout=10)
        connection.auto_open = 0
        thread.start()
        connection.sock = secured(ours) if self.tls else ours
        connection.sock.settimeout(deadline - htmlurl.time.monotonic())
        return connection

    def serve(self, stream, number, url):
        """Record and answer requests until the client leaves or the answer ends the connection.
        A request is settled once its answer is sent and, if it is the last one, the connection is closed."""
        origin = "/".join(url.split("/")[:3])
        ends, held = False, b""
        stream = secured(stream, server=True) if self.tls else stream
        with contextlib.suppress(OSError), stream, stream.makefile("rb") as reader:
            while line := reader.readline():
                method, target, _ = line.decode().split()
                headers = dict(http.client.parse_headers(reader).items())
                body = reader.read(int(headers.get("Content-Length", 0)))
                self.unsettled.put(target)
                self.seen.append((number, method, origin + target, headers["Connection"], len(body)))
                reply = self.answers.get(origin + target, answer())
                ends = reply is None or b": close\r\n" in reply or b"Content-Length" not in reply
                stream.sendall(held + (reply or b""))
                held = self.late.get(origin + target, b"")
                if ends:
                    break
                self.unsettled.task_done()
        if ends:
            self.unsettled.task_done()

    def finished(self):
        """Say whether every connection has ended."""
        for thread in self.threads:
            thread.join(5)
        return not any(thread.is_alive() for thread in self.threads)


def asked(server, urls):
    """Fetch addresses one after the other as one capture, and return each body or reason."""
    budget = {"accepted_requests": 0, "decoded_bytes": 0, "connections": htmlurl._Connections()}
    results = []
    for url in urls:
        try:
            results.append(htmlurl._fetch(url, kind="api", budget=budget)["body"].decode())
        except BrewdocError as exc:
            results.append(str(exc))
        server.unsettled.join()
    budget["connections"].close()
    return results


@pytest.mark.parametrize("answers,urls,results,seen,lookups", [
    ({}, [A + "/1", A + "/2", A + "/3"], ["ok"] * 3, [(1, "/1"), (1, "/2"), (1, "/3")], ["a.test"]),
    ({}, [A + "/1", B + "/2", A + "/3", B + "/4"], ["ok"] * 4, [(1, "/1"), (2, "/2"), (1, "/3"), (2, "/4")],
     ["a.test", "b.test"]),
    ({}, [A + "/1", "http://a.test/2", A + "/3"], ["ok"] * 3, [(1, "/1"), (2, "/2"), (1, "/3")], ["a.test"]),
    ({A + "/1": answer(b"", "Location: /2", status="302 Found")}, [A + "/1", A + "/3"], ["ok"] * 2,
     [(1, "/1"), (1, "/2"), (1, "/3")], ["a.test"]),
    ({A + "/1": answer(b"no", status="404 Not Found")}, [A + "/1", A + "/2"], ["no", "ok"],
     [(1, "/1"), (1, "/2")], ["a.test"]),
    ({A + "/1": answer(b"", status="204 No Content")}, [A + "/1", A + "/2"], ["", "ok"],
     [(1, "/1"), (1, "/2")], ["a.test"]),
    ({A + "/1": answer(b"ok", "Connection: close")}, [A + "/1", A + "/2"], ["ok"] * 2,
     [(1, "/1"), (2, "/2")], ["a.test"]),
    ({A + "/1": answer(b"ok", "X-Then: close")}, [A + "/1", A + "/2"], ["ok"] * 2, [(1, "/1"), (2, "/2")], ["a.test"]),
    ({A + "/1": answer(b"ok", length=False)}, [A + "/1", A + "/2"], ["ok"] * 2, [(1, "/1"), (2, "/2")], ["a.test"]),
    ({A + "/1": answer(b"ok", version="1.0")}, [A + "/1", A + "/2"], ["ok"] * 2, [(1, "/1"), (2, "/2")], ["a.test"]),
    ({A + "/1": answer() + b"x" * (UNREAD + 11808)}, [A + "/1", A + "/2"], ["ok"] * 2, [(1, "/1"), (2, "/2")], ["a.test"]),
    ({A + "/1": answer(b"ok", "Content-Encoding: br")}, [A + "/1", A + "/2"], ["URL content encoding refused", "ok"],
     [(1, "/1"), (2, "/2")], ["a.test"]),
    ({A + "/2": None}, [A + "/1", A + "/2", A + "/3"], ["ok", "URL transport failed", "ok"],
     [(1, "/1"), (1, "/2"), (2, "/3")], ["a.test"]),
    ({A + "/1": answer(b"", "Location: https://inside.test/x", status="302 Found")}, [A + "/1", A + "/2"],
     ["URL private or special-use destination refused", "ok"], [(1, "/1"), (1, "/2")], ["a.test", "inside.test"]),
], ids=["same-host", "two-hosts", "two-schemes", "redirect", "error-page", "empty-answer", "server-says-close",
        "server-closes", "answer-ends-with-connection", "old-protocol", "unasked-bytes", "refused-answer",
        "dropped-request", "redirect-to-a-private-host"])
def test_one_capture_reuses_only_a_connection_that_is_certainly_free(monkeypatch, answers, urls, results, seen, lookups):
    # GIVEN a server that keeps connections open unless its answer ends them
    server = Server(monkeypatch, answers, {"inside.test": ("192.168.0.7",)})
    # WHEN one capture asks for several addresses
    bodies = asked(server, urls)
    # THEN each request is sent once, on a free connection or a new one
    assert (bodies, [(number, "/" + url.split("/", 3)[3]) for number, _, url, _, _ in server.seen], server.lookups,
            server.finished()) == (results, seen, lookups, True), \
        "reuse must neither repeat a request nor trust a used connection"


HINTS = b"HTTP/1.1 103 Early Hints\r\nLink: </a.css>; rel=preload\r\nContent-Length: 0\r\n\r\n"


@pytest.mark.parametrize("first,late,tls,body", [
    (HINTS, answer(b"window.first=1"), False, ""),
    (HINTS.replace(b"103 Early Hints", b"102 Processing"), answer(b"window.first=1"), False, ""),
    (answer() + b"x" * (UNREAD + 3808), b"", True, "ok"),
], ids=["early-hints", "processing", "unasked-bytes-inside-the-tls-layer"])
def test_a_file_never_gets_the_bytes_of_an_earlier_answer(monkeypatch, first, late, tls, body):
    # GIVEN a server that has more to say about the first address than its first answer
    server = Server(monkeypatch, {A + "/1": first, A + "/2": answer(b"window.second=2")}, late={A + "/1": late}, tls=tls)
    # WHEN the next file of the same host is requested
    bodies = asked(server, [A + "/1", A + "/2"])
    # THEN it comes over a new connection with its own body
    assert (bodies, [(number, url) for number, _, url, _, _ in server.seen], server.finished()) == (
        [body, "window.second=2"], [(1, A + "/1"), (2, A + "/2")], True), "one file must never hold another file's content"


def test_kept_connection_gets_the_time_limit_of_each_request(monkeypatch):
    # GIVEN a connection that a request with one second left has opened
    server, connections, limits = Server(monkeypatch, {}), htmlurl._Connections(), []
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    # WHEN requests with more and with less time use it
    for index, seconds in enumerate((1.0, 30.0, 4.0)):
        htmlurl._request("%s/%d" % (A, index), 100.0 + seconds, "*/*", connections=connections)
        limits.append(connections.idle["https", "a.test"].sock.gettimeout())
    connections.close()
    # THEN each has its own limit
    assert (limits, [number for number, *_ in server.seen], server.finished()) == ([1.0, 30.0, 4.0], [1, 1, 1], True), \
        "a style sheet's short limit must not end the wait for a script"


@pytest.mark.parametrize("size,result", [
    (b"2", "ok"), (b"0002", "ok"), (b"2 ", "ok"), (b"2;name=value", "ok"), (b"-1", "URL transport failed"),
    (b"-2", "URL transport failed"), (b"+2", "URL transport failed"), (b"0_2", "URL transport failed"),
    (b"0x2", "URL transport failed"), (b" 2", "URL transport failed"), (b"", "URL transport failed"),
], ids=["digit", "zeros", "padded", "extension", "minus-one", "minus-two", "plus", "underscore", "prefix", "space", "empty"])
def test_chunk_size_is_hexadecimal_digits_only(monkeypatch, size, result):
    # GIVEN a chunked answer that writes its chunk size in one way, and a second address of the same host
    chunked = answer(size + b"\r\nok\r\n0\r\n\r\n", "Transfer-Encoding: chunked", length=False)
    server = Server(monkeypatch, {A + "/1": chunked})
    assert int(b"-1", 16) == -1, "the standard library must accept the sizes that this test refuses"
    # WHEN both are read
    results = asked(server, [A + "/1", A + "/2"])
    # THEN only digits count, and the next request still succeeds
    assert (results, server.finished()) == ([result, "ok"], True), "http.client reads a negative size without a limit"


@pytest.mark.parametrize("header", [
    "chunked ", "chunked\t", "gzip, chunked", "identity"], ids=["blank", "tab", "two-codings", "not-chunked"])
def test_transfer_encoding_that_python_does_not_decode_is_refused(monkeypatch, header):
    # GIVEN a chunked answer whose header http.client does not take for chunked
    chunked = answer(b"2\r\nok\r\n0\r\n\r\n", "Transfer-Encoding: " + header, length=False)
    server = Server(monkeypatch, {A + "/1": chunked})
    assert server.seen == [], "nothing is requested yet"
    # WHEN the answer is read
    results = asked(server, [A + "/1"])
    # THEN no chunk size passes for text
    assert results == ["URL response framing refused"], "framing must never become content"


def test_chunk_size_check_is_not_the_only_limit(monkeypatch):
    # GIVEN a Python version that no longer calls the chunk size check, and a negative size before a long body
    monkeypatch.delattr(htmlurl._Response, "_read_next_chunk_size")
    monkeypatch.setattr(htmlurl, "_BODY_LIMIT", 20000)
    server = Server(monkeypatch, {A + "/1": answer(b"-1\r\n" + b"x" * 90000, "Transfer-Encoding: chunked", length=False)})
    assert server.seen == [], "nothing is requested yet"
    # WHEN the answer is read
    results = asked(server, [A + "/1"])
    # THEN the limit for one answer stops it
    assert results == ["URL response byte limit exceeded: 20000"], "no private method may be the only guard of memory"


def test_search_request_never_shares_a_connection(monkeypatch):
    # GIVEN a search service that already has an open connection
    server = Server(monkeypatch, {})
    connections = htmlurl._Connections()
    deadline = htmlurl.time.monotonic() + 10
    bodies = [htmlurl._request(A + "/1", deadline, "*/*", connections=connections, **options)["body"]
              for options in ({}, {"search_body": b"{}"}, {})]
    assert bodies == [b"ok"] * 3, "all three requests must succeed"
    # WHEN the capture ends
    connections.close()
    # THEN the search had a connection of its own, which was not kept
    assert (server.seen, server.finished()) == ([
        (1, "GET", A + "/1", "keep-alive", 0), (2, "POST", A + "/1", "close", 2), (1, "GET", A + "/1", "keep-alive", 0)], True), \
        "a request with a body must not depend on an older connection"


@native_supported
def test_twelve_modules_of_one_host_need_one_lookup_and_one_connection(monkeypatch):
    # GIVEN a page that imports twelve modules, each from the same host
    modules = {"%s/m%d.js" % (A, n): answer(b"window.n=(window.n||0)+1", "Content-Type: text/javascript").replace(
        b"Content-Type: text/plain\r\n", b"") for n in range(12)}
    page = ("<html><body><p>0</p><script type=module>%s;document.querySelector('p').textContent=window.n+' modules'"
            "</script></body></html>" % ";".join("import './m%d.js'" % n for n in range(12))).encode()
    server = Server(monkeypatch, {A + "/": answer(page).replace(b"text/plain", b"text/html"), **modules})
    # WHEN the page is rendered
    code, receipt, markdown = htmlurl._run_url(A + "/", render_js="always", body_only=True)
    # THEN every address is asked for once, on one connection, which ends with the capture
    assert (code, readable_markdown(markdown), receipt["acquisition"]["capture_status"], server.lookups,
            [(number, url) for number, _, url, _, _ in server.seen], server.finished()) == (
        0, "12 modules\n", "partial", ["a.test"],
        [(1, A + "/"), *[(1, "%s/m%d.js" % (A, n)) for n in range(12)]], True), \
        "a capture must not open one connection per file"


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_slow_answer_may_use_the_whole_remaining_time(monkeypatch, scheme):
    # GIVEN an address whose connect phase may take 3 of 30 seconds
    stream = Socket(PUBLIC)
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: stream)
    monkeypatch.setattr(htmlurl.truststore.SSLContext, "wrap_socket", lambda context, sock, **options: sock)
    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: 100.0)
    assert stream.timeouts == [], "no limit is set before connecting"
    # WHEN the connection is open
    connection = htmlurl._connect(scheme + "://a.test/1", PUBLIC, 130.0, 103.0)
    # THEN only the connect phase was limited to its share
    assert (connection.sock, stream.timeouts[0], stream.timeouts[-1]) == (stream, 3.0, 30.0), \
        "a server that thinks for some seconds must not fail"
