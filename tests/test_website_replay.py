"""Check how the website replay matches requests, records gaps and compares results; only a local server answers."""

import gzip
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import threading

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "benchmarks/websites/replay.py"
SITE = "https://shop.example"
PLAIN = {"accept": "*/*"}


def load(script):
    """Load a tool from its file."""
    spec = importlib.util.spec_from_file_location("website_" + script.stem, script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def tool():
    """Load the replay tool."""
    return load(SCRIPT)


def test_capture_names_the_method_of_every_request():
    # GIVEN the options with which 0.14.0 and later versions send each kind of request
    options = {"page": {}, "file": {"method": "GET", "page_headers": None}, "question": {"method": "OPTIONS"}, "check": {"method": "HEAD"},
               "search-of-0.14.0": {"search_body": b"{}"}, "post": {"method": "POST", "body": b"{}"}, "post-without-body": {"method": "POST", "body": None}}
    # WHEN the capture tool names them
    capture = load(SCRIPT.with_name("capture.py"))
    found = {name: capture._method(chosen) for name, chosen in options.items()}
    # THEN each gets the method that leaves
    assert found == {"page": "GET", "file": "GET", "question": "OPTIONS", "check": "HEAD", "search-of-0.14.0": "POST",
                     "post": "POST", "post-without-body": "POST"}, "a POST must not pass as a GET in the evidence"


def gap(method, url, body=b"", sent=PLAIN):
    """Describe one request that a run could not answer."""
    return {"method": method, "url": url, "sent": sent,
            "request_body_sha256": hashlib.sha256(body).hexdigest() if body else ""}


def recorded(name, method="GET", path="/api", body=b"", sent=PLAIN):
    """Describe one recorded answer that carries its own name."""
    return {"name": name, "method": method, "url": SITE + path, "sent": sent,
            "request_body_sha256": hashlib.sha256(body).hexdigest() if body else ""}


@pytest.mark.parametrize("answers, requests, expected", [
    pytest.param([recorded("first"), recorded("second")], [("GET", "/api", PLAIN, b"")] * 3,
                 (["first", "second", "second"], [], 0, 0), id="answers-of-one-address-keep-their-order"),
    pytest.param([recorded("get"), recorded("head", "HEAD"), recorded("post", "POST", body=b"q=1")],
                 [("POST", "/api", PLAIN, b"q=1"), ("HEAD", "/api", PLAIN, b""), ("GET", "/api", PLAIN, b"")],
                 (["post", "head", "get"], [], 0, 0), id="method-and-body-choose-the-answer"),
    pytest.param([recorded("known", "POST", body=b"q=1")],
                 [("POST", "/api", PLAIN, b"q=2"), ("GET", "/other", PLAIN, b"")],
                 ([None, None], [gap("POST", SITE + "/api", b"q=2"), gap("GET", SITE + "/other")], 0, 0), id="unknown-requests-are-missing"),
    pytest.param([recorded("known", path="/api?t=1798320106755")], [("GET", "/api?t=1798320999999", PLAIN, b"")],
                 (["known"], [], 0, 0), id="a-clock-value-in-the-address-may-differ"),
    pytest.param([recorded("known"), recorded("json", sent={"accept": "application/json"})],
                 [("GET", "/api", {"accept": "application/json"}, b""), ("GET", "/api", {"accept": "text/csv"}, b"")],
                 (["json", "known"], [], 1, 0), id="other-headers-are-reported"),
    pytest.param([recorded("known", sent=None)], [("GET", "/api", PLAIN, b"")],
                 (["known"], [], 0, 1), id="headers-missing-in-the-recording-are-counted"),
])
def test_recording_answers_only_known_requests(tool, tmp_path, answers, requests, expected):
    # GIVEN recorded answers of one page
    recording = tool.Recording(answers, tmp_path)
    # WHEN the candidate sends its requests
    given = [recording.answer(method, SITE + path, sent, body) for method, path, sent, body in requests]
    # THEN each gets its own answer, and gaps and other headers are listed
    actual = ([answer and answer["name"] for answer in given], recording.missing,
              len(recording.differences), recording.unknown)
    assert actual == expected, "the answers, gaps or header differences are wrong"


def loose(url, body, recorded_url, recorded_body):
    """Describe one POST that matched only without its clock value."""
    return {"method": "POST", "url": SITE + url, "request_body_sha256": hashlib.sha256(body).hexdigest(),
            "recorded_url": SITE + recorded_url, "recorded_body_sha256": hashlib.sha256(recorded_body).hexdigest()}


@pytest.mark.parametrize("answers, requests, expected", [
    pytest.param([("old", "/api?t=1798320106755", b"q"), ("new", "/api?t=1798320999999", b"q"), ("old again", "/api?t=1798320106755", b"q")],
                 [("/api?t=1798320999999", b"q"), ("/api?t=1798320106755", b"q"), ("/api?t=1798320106755", b"q")],
                 (["new", "old", "old again"], [], []), id="the-exact-address-comes-first"),
    pytest.param([("one", "/api", b"id=1798320106755"), ("two", "/api", b"id=1798320999999")],
                 [("/api", b"id=1798320999999"), ("/api", b"id=1798320106755"), ("/api", b"id=1798320555555")],
                 (["two", "one", None], [gap("POST", SITE + "/api", b"id=1798320555555")], []), id="the-exact-body-chooses-the-answer"),
    pytest.param([("known", "/api?t=1798320106755", b"q")], [("/api?t=1798320999999", b"q")],
                 (["known"], [], [loose("/api?t=1798320999999", b"q", "/api?t=1798320106755", b"q")]), id="a-loosened-address-is-listed"),
    pytest.param([("known", "/api", b"id=T")], [("/api", b"id=1798320106755"), ("/api", b"id=1798320999999"), ("/api", b"id=1798320106755")],
                 (["known", None, "known"], [gap("POST", SITE + "/api", b"id=1798320999999")],
                  [loose("/api", b"id=1798320106755", "/api", b"id=T")] * 2), id="two-bodies-never-share-a-loosened-answer"),
])
def test_post_answers_belong_to_one_exact_body(tool, tmp_path, answers, requests, expected):
    # GIVEN recorded POST answers of one page
    recording = tool.Recording([recorded(name, "POST", path, body) for name, path, body in answers], tmp_path)
    # WHEN the candidate posts its bodies
    given = [recording.answer("POST", SITE + path, PLAIN, body) for path, body in requests]
    # THEN a clock value is ignored only as a last resort, and every such answer is listed
    actual = [answer and answer["name"] for answer in given], recording.missing, recording.loosened
    assert actual == expected, "the answers, gaps or loosened matches are wrong"


def without_post(_url, _out, *, render_js, timeout):
    """Stand in for a version that cannot send POST and only loads one empty script."""
    return ask(render_js, timeout, ("GET", "/app.js", None, {"Accept": "text/javascript"}))


def with_post(_url, _out, *, render_js, timeout, allow_post=False):
    """Stand in for a version that sends one more request with a body and a cookie when it is allowed to."""
    post = "POST", "/api", b"id=1798320106755", {"Cookie": "key=secret"}
    return ask(render_js, timeout, ("GET", "/app.js", None, {"Accept": "text/javascript"}), *[post] * allow_post)


def ask(render_js, timeout, *requests):
    """Send requests through the replaced connection and return what they gave as the receipt."""
    from brewdoc import htmlurl
    texts = []
    for method, path, body, headers in requests:
        connection = htmlurl._connect(SITE + path)
        connection.request(method, path, body=body, headers=headers)
        texts.append(connection.getresponse().read().decode())
        connection.close()
    return 0, {"render_js": render_js, "timeout": timeout, "texts": texts}, ""


def prepare(tool, folder, monkeypatch, candidate):
    """Store one page, let the stand-in play BrewDoc and return the call that replays the page."""
    from brewdoc import htmljs, htmlurl
    for module, name in ((htmlurl, "_connect"), (htmlurl, "_dns_lookup"), (htmlurl, "_SOFT_WINDOW"), (htmljs, "child_command")):
        monkeypatch.setattr(module, name, getattr(module, name))  # The tool replaces them for good.
    monkeypatch.setattr(htmlurl, "_run_url", candidate)
    answers = [{**recorded("script", path="/app.js", sent={"accept": "text/javascript"}), "body_sha256": hashlib.sha256(b"").hexdigest()},
               {**recorded("post", "POST", body=b"id=T"), "body_sha256": "stock"}]
    for name in ("pages", "bodies"):
        (folder / name).mkdir()
    (folder / "bodies/stock").write_bytes(b"stock 7")
    (folder / "bodies" / answers[0]["body_sha256"]).write_bytes(b"")
    (folder / "pages/shop.json").write_text(json.dumps(
        {"url": SITE, "recorded_ms": 0, "answers": [{**item, "status": 200, "headers": []} for item in answers]}), encoding="utf-8")
    return lambda *options: tool.replay_page(folder, "shop", folder, 1, 9, *options)


POST_ROW = loose("/api", b"id=1798320106755", "/api", b"id=T")
POST_HEADERS = {"request": f"POST {SITE}/api", "recorded": PLAIN, "sent": {"cookie": "hidden"}}


@pytest.mark.parametrize("candidate, options, texts, differences, reports", [
    pytest.param(without_post, [], [""], [], {}, id="old-version-as-before"),
    pytest.param(with_post, [], [""], [], {}, id="new-version-without-the-option"),
    pytest.param(with_post, [True], ["", "stock 7"], [POST_HEADERS], {"loosened": [POST_ROW], "empty_scripts": [SITE + "/app.js"]},
                 id="new-version-with-the-option"),
])
def test_page_sends_post_only_with_the_option(tool, tmp_path, monkeypatch, candidate, options, texts, differences, reports):
    # GIVEN a recorded page with an empty script and one POST answer
    import brewdoc
    run = prepare(tool, tmp_path, monkeypatch, candidate)
    # WHEN it is replayed
    run(*options)
    # THEN the POST is answered and the reports are written only with the option, and no file shows the cookie
    actual = [json.loads((tmp_path / name).read_text(encoding="utf-8")) for name in ("ran.json", "receipt.json")]
    assert actual == [
        {"version": brewdoc.__version__, "folder": str(Path(brewdoc.__file__).parent), "exit": 0, "missing": [],
         "headers_unknown": 0, "header_differences": differences, **reports},
        {"render_js": "implicit", "timeout": 9, "texts": texts}], "the requests or the reports are wrong"


def test_option_is_refused_for_a_version_without_post(tool, tmp_path, monkeypatch):
    # GIVEN a version that knows no POST WHEN the option is used THEN the error names version and reason
    import brewdoc
    with pytest.raises(SystemExit) as refused:
        prepare(tool, tmp_path, monkeypatch, without_post)(True)
    assert str(refused.value) == f"BrewDoc {brewdoc.__version__} cannot send POST: run it without --allow-post", "the error is unclear"


def test_answer_that_was_packed_twice_reaches_the_candidate_packed_twice(tool, tmp_path):
    # GIVEN a body that the recorder unpacked once and that is still packed, with and without a named coding
    packed = gzip.compress(b"text", mtime=0)
    (tmp_path / "body").write_bytes(packed)
    answer = {"status": 200, "body_sha256": "body", "headers": [["Content-Encoding", "gzip"], ["X-A", "1"]]}
    # WHEN it is written as the server sent it
    sent = [tool.wire({**answer, "headers": headers}, "GET", tmp_path) for headers in (answer["headers"], answer["headers"][1:])]
    # THEN only the named coding is applied again
    twice = gzip.compress(packed, mtime=0)
    assert sent == [b"HTTP/1.1 200 Recorded\r\nX-A: 1\r\nContent-Encoding: gzip\r\nContent-Length: %d\r\n\r\n%s" % (len(twice), twice),
                    b"HTTP/1.1 200 Recorded\r\nX-A: 1\r\nContent-Length: %d\r\n\r\n%s" % (len(packed), packed)], \
        "the replay must not repair what the candidate has to read"


@pytest.fixture
def site():
    """Serve every path as compressed text on this computer and list what was asked."""
    asked = []

    class Handler(BaseHTTPRequestHandler):
        """Answer with the path, and note method, path and the headers that differ between requests."""

        def answer(self):
            """Send one compressed answer."""
            asked.append((self.command, self.path, self.headers["Accept"], self.headers["X-Page"], self.headers["User-Agent"]))
            body = gzip.compress(self.path.encode(), mtime=0)
            self.send_response_only(404 if self.path == "/gone" else 200)
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(b"" if self.command == "HEAD" else body)

        do_GET = do_HEAD = do_OPTIONS = do_POST = do_DELETE = answer

        def log_message(self, *_args):
            """Keep the test output empty."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", asked
    server.shutdown()
    thread.join()
    server.server_close()


def stored(method, path, text, status=200):
    """Describe one answer of the local server as the store keeps it."""
    length = str(len(gzip.compress(path.encode(), mtime=0)))
    return {**gap(method, path, sent={"accept": "*/*", "x-page": "7"}), "recorded_at": "2026-12-27T08:00:00Z", "status": status,
            "headers": [["Content-Encoding", "gzip"], ["Content-Length", length]], "body_sha256": hashlib.sha256(text).hexdigest()}


@pytest.mark.parametrize("missing, public, answers, refused, lines, code", [
    pytest.param([("GET", "/new", b""), ("HEAD", "/new", b""), ("OPTIONS", "/gone", b""), ("GET", "/new", b"")], True,
                 [stored("GET", "/new", b"/new"), stored("HEAD", "/new", b""), stored("OPTIONS", "/gone", b"/gone", 404)], [],
                 ["REPLAY AGAIN {page}: 3 recorded, 0 impossible"], 0, id="each-gap-is-fetched-once"),
    pytest.param([("GET", "/old?t=1798320999999", b"")], True, [], [], ["INCOMPLETE {page}: 0 recorded, 0 impossible"], 1,
                 id="a-recorded-answer-is-never-replaced"),
    pytest.param([("POST", "/api", b"q=1"), ("DELETE", "/api", b"")], True, [], [],
                 ["INCOMPLETE {page}: 0 recorded, 2 impossible", "  POST {site}/api | not sent: it has a body or changes data",
                  "  DELETE {site}/api | not sent: it has a body or changes data"], 1, id="requests-that-change-data-are-listed"),
    pytest.param([("GET", "/new", b"", ("cookie", "hidden"))], True, [], [],
                 ["INCOMPLETE {page}: 0 recorded, 1 impossible", "  GET {site}/new | not sent: it carries a cookie"], 1,
                 id="a-request-with-a-cookie-is-never-recorded"),
    pytest.param([("GET", "/new", b"")], False, [], [("GET", "/new", "ValueError: not a public address")],
                 ["INCOMPLETE {page}: 0 recorded, 1 impossible", "  GET {site}/new | ValueError: not a public address"], 1,
                 id="private-addresses-get-no-request"),
])
def test_record_adds_only_the_missing_answers(tool, tmp_path, monkeypatch, site, missing, public, answers, refused, lines, code):
    # GIVEN two pages with one answer each, and a run that missed the same requests on both
    address, asked = site
    monkeypatch.setattr(tool, "is_public", {True: lambda _address: True, False: tool.is_public}[public])
    monkeypatch.setattr(tool, "now", lambda: "2026-12-27T08:00:00Z")
    monkeypatch.setattr(tool, "PAUSE", 0)
    sent = {"accept": "*/*", "x-page": "7"}
    old = {**gap("GET", f"{address}/old?t=1798320106755", sent=sent), "status": 200, "headers": [], "body_sha256": "0"}
    (tmp_path / "pages").mkdir()
    (tmp_path / "bodies").mkdir()
    page = json.dumps({"answers": [old]}).encode()
    names = ("shop", "twin")
    for name in names:
        (tmp_path / f"pages/{name}.json").write_bytes(page)
    (tmp_path / "manifest.json").write_text(json.dumps(
        {"format": tool.FORMAT, "files": {f"pages/{name}.json": tool.digest(page) for name in names}}), encoding="utf-8")
    gaps = [gap(method, address + path, body, sent | dict(more)) for method, path, body, *more in missing]
    run = {"pages": {"shop": {"missing": gaps}, "full": {"missing": []}, "twin": {"missing": gaps}}}
    # WHEN the gaps are recorded, and once more from the same run
    first = tool.record(tmp_path, run, False, 10)
    requests = list(asked)
    tool.record(tmp_path, run, False, 10)
    # THEN the server saw each new request once with the headers of the page, and both pages keep the old and the new answers
    bodies = {item["body_sha256"] for item in answers}
    actual = {"summary": first, "requests": requests, "later": asked[len(requests):],
              "pages": [json.loads((tmp_path / f"pages/{name}.json").read_text(encoding="utf-8")) for name in names],
              "files": tool.verify_store(tmp_path)["files"].keys(),
              "bodies": {path.name for path in (tmp_path / "bodies").iterdir()}}
    assert actual == {
        "summary": ([line.format(site=address, page=name) for name in names for line in lines], code),
        "requests": [(item["method"], item["url"], "*/*", "7", tool.CLIENT) for item in answers], "later": [],
        "pages": [{"answers": [old, *({**item, "url": address + item["url"]} for item in answers)],
                   "refused": [{**gap(method, address + path, sent=sent), "recorded_at": "2026-12-27T08:00:00Z", "refused": reason}
                               for method, path, reason in refused]}] * 2,
        "files": {"pages/shop.json", "pages/twin.json", *(f"bodies/{name}" for name in bodies)}, "bodies": bodies,
    }, "the requests, the store or the summary is wrong"


def result(*hits, cause=None, missing=()):
    """Describe a run of one page with the facts 'price' and 'stock'."""
    facts = [[[name], hit] for name, hit in zip(("price", "stock"), hits, strict=True)]
    return {"pages": {"shop": {"facts": facts, "cause": cause, "missing": list(missing)}}}


@pytest.mark.parametrize("before, after, expected", [
    pytest.param(result(True, False), result(True, False), ([], 0), id="same"),
    pytest.param(result(True, False), result(True, True), (["WON shop stock"], 0), id="won"),
    pytest.param(result(True, False), result(False, True), (["LOST shop price", "WON shop stock"], 1),
                 id="a-won-fact-does-not-hide-a-lost-one"),
    pytest.param(result(True, False), {"pages": {}},
                 (["LOST shop price", "CAUSE shop None -> page not replayed"], 1), id="absent-page"),
    pytest.param(result(True, True), result(True, True, cause="script", missing=["GET /api"]),
                 (["CAUSE shop None -> script", "INCOMPLETE shop 1 requests without a recorded answer"], 0),
                 id="cause-and-incomplete-recording"),
])
def test_comparison_lists_every_change_and_fails_on_a_lost_fact(tool, before, after, expected):
    # GIVEN two results WHEN they are compared THEN every change is named and only a loss gives exit code 1
    assert tool.compare(before, after) == expected, "the comparison lines or the exit code are wrong"
