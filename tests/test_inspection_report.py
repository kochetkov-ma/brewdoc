"""The inspection report is copied without JSON, measured in slices and built only on request."""

import hashlib
import json

import pytest

import brewdoc
from brewdoc import _inspection_common, inspection, service
from brewdoc._inspection_common import InspectionContext, json_bytes

REPORT, PAYLOAD = "inspection/report", "inspection/payload/000001"


class Label(str):
    """Text of a parser that is not a plain string."""


def test_recorded_evidence_equals_its_json_round_trip():
    # GIVEN evidence with unsorted keys, tuples, a text subclass and a list that its reader still changes
    context = InspectionContext()
    shared = [1, (2.5, None)]
    details = {"zeta": {"b": True, "a": Label("text")}, "alpha": shared, "empty": ({}, ())}
    expected = json.dumps({
        "artifact": None, "capability": "links", "component": None,
        "details": {"alpha": [1, [2.5, None]], "empty": [{}, []], "zeta": {"a": "text", "b": True}},
        "document": "document/000001", "id": "finding/000001", "kind": "link",
        "location": {"kind": "node", "path": [0, 3]}, "target": "\u00e9", "text": None})
    # WHEN the reader records it and changes its own list afterwards
    context.finding("document/000001", "links", "link", {"path": (0, 3), "kind": "node"}, target="\u00e9", **details)
    shared.append("later")
    # THEN order, plain types and values are those of the JSON text, and the later change stays out
    assert (json.dumps(context.findings[0]), type(context.findings[0]["details"]["zeta"]["a"])) == (expected, str), (
        "a recorded finding must equal its JSON round trip")


@pytest.mark.parametrize(("findings", "listed", "limits", "keys", "kept"), [
    pytest.param(0, 0, lambda size: None, None, [PAYLOAD, REPORT], id="all-by-default"),
    pytest.param(64, 64, lambda size: None, (), [], id="one-full-slice-and-nothing-asked"),
    pytest.param(65, 65, lambda size: None, (REPORT,), [REPORT], id="a-second-slice-and-the-report-asked"),
    pytest.param(200, 200, lambda size: None, (PAYLOAD, "unknown"), [PAYLOAD], id="only-the-payload-asked"),
    pytest.param(1, 1, lambda size: {"report_bytes": size + 1}, None, [PAYLOAD, REPORT], id="one-byte-below-the-limit"),
    pytest.param(1, 1, lambda size: {"report_bytes": size}, None, [PAYLOAD, REPORT], id="exactly-at-the-limit"),
    pytest.param(1, 0, lambda size: {"report_bytes": size - 1}, None, [REPORT], id="one-byte-above-the-limit"),
    pytest.param(1, 0, lambda size: {"report_bytes": 8192}, None, [REPORT], id="far-above-the-limit"),
])
def test_report_reference_describes_the_bytes_that_are_kept_only_on_request(
        tmp_path, monkeypatch, findings, listed, limits, keys, kept):
    # GIVEN a source with one payload and a number of findings, whose diagnostics can pass a small report limit
    source = tmp_path / "source.txt"
    source.write_bytes(b"source")

    def scan(data, name, context, document):
        context.payload(document, "script-source", {"kind": "source"}, data, "text/plain")
        for index in range(findings):
            context.finding(document, "links", "link", {"index": index}, target="https://example.com/\u00e9")
        context.problem(document, ("links",), "x" * 1024, {"kind": "boundary", "detail": "y" * 7000})

    monkeypatch.setattr(inspection, "_dispatch", scan)
    # A report names its own limit, so it is measured under a limit with as many digits as the tested ones.
    size = len(json_bytes(inspection._inspect_document(source, _limits={"report_bytes": 99_999})[0]))
    # WHEN the caller asks for all, some or none of the artifact bytes
    report, payloads = inspection._inspect_document(source, keys=keys, _limits=limits(size))
    # THEN the reference always has size and hash of the same bytes, and only requested bytes are there
    body = json_bytes(report)
    reference = inspection.inspection_artifacts(report, payloads)[0]
    assert (len(report["findings"]), reference.byte_size, reference.sha256, dict(payloads),
            _inspection_common.serialize_report(report, False)) == (
        listed, len(body), hashlib.sha256(body).hexdigest(),
        {key: {REPORT: body, PAYLOAD: b"source"}[key] for key in kept}, (reference, b"")), (
        "size, hash and kept bytes must belong to one report")


def test_conversion_neither_copies_findings_through_json_nor_builds_the_whole_report(tmp_path, monkeypatch):
    # GIVEN two pages that differ only in the number of links, and a record of JSON texts and of kept artifact bytes
    sources = [tmp_path / name for name in ("few.html", "many.html")]
    for source, links in zip(sources, (200, 400)):
        source.write_text("<p>" + '<a href="https://example.com/a">b</a> ' * links, encoding="utf-8")
    sizes = [len(brewdoc.read_document_artifact(source, REPORT)) for source in sources]
    parsed, written, kept = [], [], []
    loads, inspect = json.loads, service._inspect_document

    def counted_loads(*args, **options):
        parsed.append(1)
        return loads(*args, **options)

    def measured(value):
        written.append(len(json_bytes(value)))
        return json_bytes(value)

    def observed(path, **options):
        report, payloads = inspect(path, **options)
        kept.append(list(payloads))
        return report, payloads

    monkeypatch.setattr(json, "loads", counted_loads)
    monkeypatch.setattr(service, "_inspect_document", observed)
    for module in (inspection, _inspection_common):
        monkeypatch.setattr(module, "json_bytes", measured)
    # WHEN both are converted without asking for the report
    counts = []
    for source, size in zip(sources, sizes):
        parsed.clear()
        written.clear()
        code, receipt, _markdown = brewdoc.run(source)
        counts.append((code, receipt["artifacts"][0]["byte_size"] == size, len(parsed),
                       sum(length > size // 2 for length in written)))
    # THEN twice the findings need no more parsing, no text holds half of the report and no bytes are kept
    assert (counts, kept) == ([(0, True, counts[0][2], 0)] * 2, [[], []]), (
        "neither findings nor report may pass through one JSON text")
