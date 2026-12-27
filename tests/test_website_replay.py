"""Check how the website replay matches requests and compares two results, without a candidate or a network."""

import hashlib
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "benchmarks/websites/replay.py"
SITE = "https://shop.example"
PLAIN = {"accept": "*/*"}


@pytest.fixture(scope="module")
def tool():
    """Load the replay tool from its file."""
    spec = importlib.util.spec_from_file_location("website_replay", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
                 ([None, None], [f"POST {SITE}/api", f"GET {SITE}/other"], 0, 0), id="unknown-requests-are-missing"),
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
