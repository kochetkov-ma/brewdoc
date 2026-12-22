"""Check how the speed comparison derives its lists, runs processes and judges blocks."""

import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest


pytestmark = pytest.mark.skipif(os.name != "posix", reason="the comparison needs wait4 and load averages")
BENCHMARKS = Path(__file__).resolve().parents[1] / "benchmarks"
SCALE_PAYLOADS = {
    "scale-docx-1000": "4a8a0ea1215308de614cbd68d5c4ecfb3bbd799ee36f3d6f5c2ffb67688c5a4d",
    "scale-html-table-10000": "7f82542dbc3e87cc50437b0b49dbd8909cc926289e6a32e82f641cbe3b8ee835",
    "scale-html-table-90000": "7ff46853b91868b467f9a08bde49b7bcfcb4d62ea3955a03591a3a9ca1efb5f5",
    "scale-ods-10000": "8965641180fbe3ae7f51c65b86111ad2fab8344f725fc91df84d8a50847c9a53",
    "scale-pptx-200": "cd942b2b43bbd613ebe660fc8fda98ca179fee5e591759fe41f687d8a1ae9d9b",
    "scale-xlsx-10000": "24550b56bb5c683c5cdb45c8f997f5128bf4b999c2154445f46e8f34897c124e",
    "scale-xlsx-5000-1-sparse": "c93ae87c49a5c3439b02f48252b99cde22cb5de5510c8e34a45620fe397b1c2b",
    "scale-xlsx-merged-1000": "cb5d529a29ff797374a0884c39d735c5f4e31307cad779786a3f3f883740def5",
    "scale-xlsx-unmerged-1000": "2868bfdbf496767f56882577bf716f12abb9aa4501956deadcec3eff47492d66",
}
CONVERTED = """open('document.md', 'w').write('body'); print('{"file_ok": true}')"""
COUNTING_WRAPPER = ("import os, sys; open(sys.argv[1], 'w').write('  1234  instructions retired'); "
                    "os.execv(sys.argv[2], sys.argv[2:])")


@pytest.fixture
def latency(monkeypatch):
    """Import the benchmark the way its own directory resolves it."""
    monkeypatch.syspath_prepend(BENCHMARKS)
    return importlib.import_module("compare_latency")


def payload_hash(path):
    """Hash uncompressed members in order, so another zlib build cannot change the result."""
    if not zipfile.is_zipfile(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    with zipfile.ZipFile(path) as package:
        members = [(name, hashlib.sha256(package.read(name)).hexdigest()) for name in package.namelist()]
    return hashlib.sha256(json.dumps(members).encode()).hexdigest()


def make_block(latency, variant, loads, limit, seconds, instructions=100, content="same", last="converted"):
    """Build one block through the real discard rule; only the last sample may have another outcome."""
    return latency.close_block(variant, loads, [
        {"case": "doc", "mode": "complete", "sample": sample, "wall_seconds": value * 2, "cpu_seconds": value,
         "peak_memory_bytes": 10, "instructions": instructions, "returncode": 0, "outputs": {"markdown": content},
         "outcome": last if sample == len(seconds) - 1 else "converted"}
        for sample, value in enumerate(seconds)], limit)


@pytest.mark.parametrize("selected", [(), ("scale-docx-1000", "md-calamine-readme")], ids=["everything", "two-ids"])
def test_lists_follow_the_revision_and_the_manifest(latency, tmp_path, selected):
    # GIVEN the package files in Git and the documents in the manifest
    listed = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "HEAD", "src/brewdoc"],
                                     cwd=latency.ROOT, text=True).splitlines()
    documents = json.loads((BENCHMARKS / "corpus.json").read_text(encoding="utf-8"))["documents"]
    available = sorted([*(item["id"] for item in documents), *SCALE_PAYLOADS])
    assert "src/brewdoc/__init__.py" in listed, "Git must list the package"
    # WHEN the comparison exports that revision and selects its inputs
    tree = latency.export_tree("HEAD", tmp_path / "A")
    cases = latency.select_inputs(tmp_path / "inputs", selected)
    # THEN no fixed module or input count decides what is measured
    own = [name for name in tree["dependencies"] if name.startswith("brewdoc==")]
    assert (sorted(tree["files"]), [case["id"] for case in cases], latency.imported_version(tmp_path / "A"), own) == (
        sorted(listed), sorted(selected) or available, tree_version(tmp_path / "A"), []), "lists must match sources"


def tree_version(root):
    """Read the declared version without importing the package."""
    text = (root / "src/brewdoc/__init__.py").read_text(encoding="utf-8")
    return text.split('__version__ = "')[1].split('"')[0]


@pytest.mark.parametrize("change,message", [
    (lambda case: Path(case["path"]).write_bytes(b"other!"), "Input changed: doc"),
    (lambda case: case.update(size_bytes=7), "Input changed: doc"),
], ids=["equal-size-bytes", "recorded-size"])
def test_changed_input_is_refused(latency, tmp_path, change, message):
    # GIVEN a recorded document that no longer has its recorded identity
    source = tmp_path / "doc.txt"
    source.write_bytes(b"before")
    case = {"id": "doc", "path": str(source), "size_bytes": 6, "sha256": hashlib.sha256(b"before").hexdigest()}
    assert latency.verify_inputs([case]) is None, "the unchanged document must pass"
    change(case)
    # WHEN the inputs are verified again
    with pytest.raises(ValueError) as error:
        latency.verify_inputs([case])
    # THEN the run stops and names the document
    assert str(error.value) == message, "the refusal must name the changed document"


def test_scale_documents_keep_their_content(latency, tmp_path):
    # GIVEN the pinned content of every generated document
    assert len(SCALE_PAYLOADS) == 9, "every recipe must be pinned"
    # WHEN the documents are generated
    cases = latency.generate_inputs(tmp_path / "inputs")
    # THEN results stay comparable between releases
    assert {case["id"]: payload_hash(Path(case["path"])) for case in cases} == SCALE_PAYLOADS, "recipes must not drift"


@pytest.mark.parametrize("code,seconds,outcome,returncode,instructions,outputs", [
    (CONVERTED, 60, "converted", 0, 1234, (b'{"file_ok": true}\n', b"", b"body")),
    ("""print('{"file_ok": false}'); raise SystemExit(1)""", 60, "refused", 1, 1234,
     (b'{"file_ok": false}\n', b"", None)),
    ("print('reason'); raise SystemExit(1)", 60, "failed", 1, 1234, (b"reason\n", b"", None)),
    ("""print('{"file_ok": true}')""", 60, "failed", 0, 1234, (b'{"file_ok": true}\n', b"", None)),
    ("import signal; signal.alarm(20); signal.pause()", 0.2, "timeout", -9, None, (b"", b"", None)),
], ids=["converted", "refused", "no-receipt", "no-markdown", "deadline"])
def test_process_record_keeps_cost_outcome_and_output(latency, tmp_path, code, seconds, outcome, returncode,
                                                      instructions, outputs):
    # GIVEN a command under an instruction counter with a known report
    (tmp_path / "outputs").mkdir()
    prefix = [sys.executable, "-c", COUNTING_WRAPPER, str(tmp_path / "counter.txt")]
    # WHEN it runs to its end or to the deadline
    row = latency.measure([sys.executable, "-c", code], {}, tmp_path, seconds, (prefix, latency.COUNTERS[0][1]))
    # THEN one record holds every measurement and the exact output bytes
    kept = tuple(digest and (tmp_path / "outputs" / digest).read_bytes() for digest in row["outputs"].values())
    assert (row["outcome"], row["returncode"], row["instructions"], kept,
            [type(row[name]) for name in ("wall_seconds", "cpu_seconds", "peak_memory_bytes")]) == (
        outcome, returncode, instructions, outputs, [float, float, int]), "the record must describe this process"


@pytest.mark.parametrize("loads,limit,seconds_a,seconds_b,instructions_b,last_b,expected", [
    ((1.0, 1.5, 1.2), 2.5, (2.0, 2.0), (1.0, 1.0), 50, "converted", ([False] * 4, 4, "faster")),
    ((1.0, 1.5, 1.2), 2.5, (1.0, 1.0), (2.0, 2.0), 200, "converted", ([False] * 4, 4, "slower")),
    ((1.0, 1.5, 1.2), 2.5, (2.0, 2.0), (1.0, 1.0), 101, "converted", ([False] * 4, 4, "unproven")),
    ((1.0, 1.5, 1.2), 2.5, (2.0, 2.0), (1.0, 2.0), 50, "converted", ([False] * 4, 4, "unproven")),
    ((1.0, 2.6, 1.2), 2.5, (2.0, 2.0), (1.0, 1.0), 50, "converted", ([False, True, False, False], 2, "unproven")),
    ((90.0, 90.0, 90.0), 0, (2.0, 2.0), (1.0, 1.0), 50, "converted", ([False] * 4, 4, "faster")),
    ((1.0, 1.5, 1.2), 2.5, (2.0, 2.0), (1.0, 1.0, 1.0), 50, "failed", ([False] * 4, 4, "unproven")),
], ids=["faster", "slower", "instructions-disagree", "noisy", "busy-inside-block", "limit-off", "one-failed-run"])
def test_only_quiet_blocks_of_conversions_prove_a_change(latency, loads, limit, seconds_a, seconds_b, instructions_b,
                                                         last_b, expected):
    # GIVEN blocks A, B, B, A where the first B block saw the given load
    quiet = (0.5, 0.5)
    blocks = [make_block(latency, "A", quiet, limit, seconds_a),
              make_block(latency, "B", loads, limit, seconds_b, instructions_b, last=last_b),
              make_block(latency, "B", quiet, limit, seconds_b, instructions_b, last=last_b),
              make_block(latency, "A", quiet, limit, seconds_a)]
    # WHEN the run is summarized
    record, = latency.summarize(blocks, {"doc": {"format": "txt", "group": "core"}})
    # THEN discarded samples leave the statistics and cannot prove a change
    assert ([block["discarded"] for block in blocks], record["cpu_seconds"]["B"]["n"], record["speed"]) == expected, \
        "only accepted conversions may support a speed claim"


def test_summary_reports_changed_output_without_a_counter(latency):
    # GIVEN one sample per block, different Markdown and no instruction counter
    blocks = [make_block(latency, variant, (0.5, 0.5), 0, (seconds,), None, content) for variant, seconds, content in (
        ("A", 2.0, "old"), ("B", 1.0, "new"), ("B", 1.0, "new"), ("A", 2.0, "old"))]
    # WHEN the run is summarized
    summary = latency.summarize(blocks, {"doc": {"format": "txt", "group": "core"}})
    # THEN the change of output and the missing evidence are both visible
    pair = {"change_percent": {"wall_seconds": -50.0, "cpu_seconds": -50.0, "peak_memory_bytes": 0.0,
                               "instructions": None}, "cpu_noise_percent": None}
    assert summary == [{
        "case": "doc", "mode": "complete", "format": "txt", "group": "core",
        "outcome": {"A": ["converted"], "B": ["converted"]}, "output": "changed",
        "wall_seconds": {"A": {"n": 2, "minimum": 4.0, "median": 4.0}, "B": {"n": 2, "minimum": 2.0, "median": 2.0}},
        "cpu_seconds": {"A": {"n": 2, "minimum": 2.0, "median": 2.0}, "B": {"n": 2, "minimum": 1.0, "median": 1.0}},
        "peak_memory_bytes": dict.fromkeys("AB", {"n": 2, "minimum": 10, "median": 10.0}),
        "instructions": dict.fromkeys("AB", {"n": 0, "minimum": None, "median": None}),
        "pairs": [pair, pair], "speed": "unproven"}], "the full record must be exact"
