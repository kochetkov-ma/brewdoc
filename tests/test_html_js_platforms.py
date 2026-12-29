"""Exercise an installed native worker without network access or sibling fixtures."""

import hashlib
import http.client
import io
import json
import platform
import signal
import subprocess
import sys

import pytest

from brewdoc import cli, htmljs, htmlurl
from brewdoc._urljs import HEAP_LIMIT
from brewdoc.inspection import readable_projection


pytestmark = pytest.mark.skipif(
    sys.implementation.name != "cpython" or sys.version_info >= (3, 16) or sys.maxsize < 2**32
    or (sys.platform, platform.machine().lower()) not in {
        ("win32", "amd64"), ("darwin", "arm64"), ("linux", "x86_64"), ("linux", "aarch64"),
    },
    reason="Native capture requires a supported CPython and platform.",
)
PAGE = "https://fixture.test/catalog"
PRICE = "https://fixture.test/items/price"
SEAT = b'{"seat":"window"}'
# The largest body that may leave, and different in every part, so a lost or swapped piece on the way shows.
LARGEST = "".join("%08d" % part for part in range(131072)).encode()
# A refused worker exits by itself or, on a busy host, through the parent's own cancellation.
STOPPED = (0, 0x42524443 if sys.platform == "win32" else -signal.SIGKILL)
# Freed at once: only the peak of the process that runs it stays above the worker limit.
PEAK = 'b"x" * htmljs.PROCESS_LIMIT'
# glibc gives this larger stack to the next thread, as on a host with `ulimit -s 16384`.
LARGE_STACK = """import threading
threading.stack_size(16 * 1048576)
finished = threading.Thread(target=int)
finished.start()
finished.join()
threading.stack_size(0)"""
# The worker lowers its limit below any running interpreter: macOS may compress a large block before its peak counts.
HEAVY_WORKER = """command = htmljs.child_command
source = '\\n'.join((
    "import sys", "from brewdoc import htmljs", "capture = htmljs._capture",
    "def limited(*arguments):", "    htmljs.PROCESS_LIMIT = 1048576", "    return capture(*arguments)",
    "htmljs._capture = limited", "htmljs._worker_fd(int(sys.argv[1]), int(sys.argv[2]))"))
htmljs.child_command = lambda operation, *operands: (
    [sys.executable, "-I", "-c", source, *operands] if operation == "js" else command(operation, *operands))"""
CAPTURE = """
body = b'<html><body><p id="offer">Loading...</p><script>document.getElementById("offer").textContent="30 EUR"</script></body></html>'
page = {"status": 200, "headers": (("Content-Type", "text/html"),), "body": body, "entity": body}
htmlurl._request = lambda *args, **options: page
code, receipt, markdown = htmlurl._run_url("https://fixture.test/", render_js="always", body_only=True)
print(json.dumps([code, receipt["acquisition"]["capture_status"], markdown]))
"""
# Each step holds more memory, one shows the price, and the page goes on while the last condition is true.
# The worker saves a new copy of a page only for a quarter more text, so the price is longer than the placeholder.
FILL = """const held=[];let step=0;(function more(){%s;
    if(++step===%d)document.getElementById("offer").textContent="Seat 30 EUR, by the window";if(%s)setTimeout(more,0)})()"""
TEXT = 'for(let n=0;n<25;n++)held.push("x".repeat(1048576)+held.length)'
OBJECTS = "for(let n=0;n<100000;n++)held.push({seat:n,free:[n]})"
BUFFER = "held.push(new Uint8Array(8*1048576).fill(1))"
ROOMY = HEAP_LIMIT // (8 * 1048576) - 4  # Buffers that leave 32 MiB for the page itself.
HEAP = {"kind": "limit", "name": "heap", "script_host": None, "script_line": None}
ENGINE = {"name": "quickjs-ng", "version": {"Windows": "0.18.0"}.get(platform.system(), "0.18.0.2"),
          "dom_name": "linkedom", "dom_version": "0.18.14"}


class Stream:
    """Take the place of a socket: keep what is sent and give one answer."""

    def __init__(self, answer):
        self.answer, self.sent = answer, bytearray()

    def sendall(self, data):
        self.sent += data

    def makefile(self, mode):
        return io.BufferedReader(io.BytesIO(self.answer))

    def close(self):
        """The answer ends by itself."""


def _serve(monkeypatch, script):
    body = ('<html><body><main><p id="offer">Loading...</p></main><script>'
            + script + '</script></body></html>').encode()
    responses = {PAGE: ("text/html", body), PRICE: ("text/plain", b"Seat 30 EUR")}
    calls = []

    def request(url, *args, **kwargs):
        calls.append(url)
        media, payload = responses[url]
        return {"status": 200, "headers": (("Content-Type", media),), "body": payload, "entity": payload}

    monkeypatch.setattr(htmlurl, "_request", request)
    return calls


@pytest.mark.parametrize("flags,mode,status,timers,urls,expected", [
    ([], "auto", "settled", 1, [PAGE, PRICE], "Seat 30 EUR\n"),
    (["--no-render-js"], None, "static", 0, [PAGE], "Loading...\n"),
    (["--render-js", "auto"], "auto", "settled", 1, [PAGE, PRICE], "Seat 30 EUR\n"),
    (["--render-js"], "always", "settled", 1, [PAGE, PRICE], "Seat 30 EUR\n"),
], ids=["default", "static", "auto", "always"])
def test_native_worker_renders_a_delayed_price_after_routing(
        monkeypatch, capsys, flags, mode, status, timers, urls, expected):
    # GIVEN a loading placeholder and a price available only after a same-origin route change
    calls = _serve(monkeypatch, 'history.pushState(null,"","/items/");'
                   'setTimeout(()=>fetch("price").then(r=>r.text()).then(t=>'
                   'document.getElementById("offer").textContent=t),20)')
    assert calls == [], "The transport starts unused."
    # WHEN the CLI selects a page capture mode
    code = cli.main(["--url", PAGE, "--body-only", *flags])
    output = capsys.readouterr()
    line, _, body = output.out.partition("\n")
    acquisition = json.loads(line)["acquisition"]
    # THEN only real script execution can request and publish the correct record
    assert (code, acquisition["render_js"], acquisition["capture_status"], acquisition["engine"],
            acquisition["counts"]["timer_callbacks"], calls, readable_projection(body), output.err) == (
        0, mode, status, {"static": None, "settled": ENGINE}[status], timers, urls, expected, "",
    ), "The worker must retain the route, callback and price in the same capture."


@pytest.mark.parametrize("flags,bodies,cause,entry,expected", [
    ([], [SEAT, LARGEST], None,
     {"sent": 2, "not_sent": 0, "destinations": [{"host": "fixture.test", "path": "/items/price"}]}, "Seat 30 EUR, 1048576 bytes\n"),
    (["--no-allow-post"], [], {"kind": "request_method", "name": "POST", "script_host": "fixture.test", "script_line": 1}, None, "Loading...\n"),
], ids=["default", "no-allow-post"])
def test_native_worker_sends_the_post_of_a_page_unless_forbidden(monkeypatch, capsys, flags, bodies, cause, entry, expected):
    # GIVEN a page that gets its text by a JSON POST and then sends a body of the largest allowed size
    script = """const post=body=>fetch("/items/price",{method:"POST",headers:{"Content-Type":"application/json"},body}).then(r=>r.text());
        const largest=Array.from({length:131072},(_,part)=>String(part).padStart(8,"0")).join("");
        post(JSON.stringify({seat:"window"})).then(text=>post(largest).then(()=>{
            document.getElementById("offer").textContent=text+", "+largest.length+" bytes"}))"""
    answers = {PAGE: (b"text/html", b'<main><p id="offer">Loading...</p></main><script>%s</script>' % script.encode()),
               PRICE: (b"text/plain", b"Seat 30 EUR")}
    streams = []

    def connect(url, *_):
        connection = http.client.HTTPConnection("fixture.test")
        connection.sock = Stream(b"HTTP/1.1 200 OK\r\nContent-Type: %s\r\nConnection: close\r\n\r\n%s" % answers[url])
        streams.append(connection.sock)
        return connection

    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *_: ("93.184.216.34",))
    monkeypatch.setattr(htmlurl, "_connect", connect)
    assert streams == [], "The transport starts unused."
    # WHEN the CLI converts the page without a choice or with POST forbidden
    code = cli.main(["--url", PAGE, "--body-only", *flags])
    line, _, body = capsys.readouterr().out.partition("\n")
    acquisition = json.loads(line)["acquisition"]
    sent = [bytes(stream.sent).partition(b"\r\n\r\n") for stream in streams]
    # THEN each body leaves once and whole and the receipt names its place, or the script asks in vain and nothing leaves
    assert (code, [(head.split(b"\r\n")[0], hashlib.sha256(left).hexdigest()) for head, _, left in sent],
            acquisition["first_cause"], acquisition.get("post"), readable_projection(body)) == (
        0, [(b"GET /catalog HTTP/1.1", hashlib.sha256(b"").hexdigest()),
            *((b"POST /items/price HTTP/1.1", hashlib.sha256(left).hexdigest()) for left in bodies)], cause, entry, expected,
    ), "The installed worker must hand over a POST with every byte of its body, and none against the choice of the user."


@pytest.mark.parametrize("fault,expected", [
    ('document.write("x".repeat(8*1024*1024+1))', (1, "refused", "javascript", None, "", True)),
    ("for(let n=0;n<401;n++)setTimeout(()=>{},10000)",
     (0, "partial", None, "initial_html_timer_fallback", "Loading...\n", False)),
], ids=["hard-violation", "page-limit"])
def test_native_worker_reaps_a_runaway_script_after_a_caught_fault(monkeypatch, tmp_path, fault, expected):
    # GIVEN a script that catches a hard violation or a page limit and then spins forever
    calls = _serve(monkeypatch, "try{" + fault + "}catch(e){}while(true){}")
    destination = tmp_path / "offer.md"
    destination.write_bytes(b"previous")
    htmljs._check_runtime()
    processes = []
    launch = subprocess.Popen

    def record(*args, **kwargs):
        child = launch(*args, **kwargs)
        processes.append(child)
        return child

    monkeypatch.setattr(subprocess, "Popen", record)
    assert (destination.read_bytes(), calls) == (b"previous", []), "Preflight must leave output and transport alone."
    # WHEN native execution reaches its CPU limit
    code, receipt, body = htmlurl._run_url(PAGE, out=destination, render_js="always", body_only=True)
    acquisition = receipt["acquisition"]
    # THEN the worker is reaped before returning and only the page limit replaces the destination
    assert (code, acquisition["capture_status"], acquisition["refusal_stage"], acquisition["snapshot"]["kind"],
            readable_projection(body), destination.read_bytes() == b"previous", calls,
            [child.returncode in STOPPED for child in processes]) == (*expected, [PAGE], [True]), \
        "The parent must reap its only worker without a crash and never publish an interrupted result."


@pytest.mark.parametrize("script,expected", [
    (FILL % (BUFFER, ROOMY, "step<%d" % ROOMY), ("settled", None)),
    (FILL % (TEXT, 8, "true"), ("partial", HEAP)),
    (FILL % (OBJECTS, 8, "true"), ("partial", HEAP)),
], ids=["touched-buffers-below-the-limit", "endless-text", "endless-small-objects"])
def test_page_that_fills_the_script_memory_keeps_its_text(monkeypatch, script, expected):
    # GIVEN a page that shows its price while its scripts hold much memory, and then stops or never stops taking more
    calls = _serve(monkeypatch, script)
    htmljs._check_runtime()
    processes = []
    launch = subprocess.Popen

    def record(*args, **kwargs):
        processes.append(launch(*args, **kwargs))
        return processes[-1]

    monkeypatch.setattr(subprocess, "Popen", record)
    assert (calls, processes) == ([], []), "The transport and the worker start unused."
    # WHEN the installed worker renders the page
    code, receipt, body = htmlurl._run_url(PAGE, render_js="always", body_only=True)
    acquisition = receipt["acquisition"]
    # THEN memory below the limit changes nothing, and a full memory costs only what came after the price
    assert (code, acquisition["capture_status"], acquisition["first_cause"], acquisition["snapshot"]["kind"],
            readable_projection(body), calls, [child.returncode in STOPPED for child in processes]) == (
        0, *expected, "javascript_dom", "Seat 30 EUR, by the window\n", [PAGE], [True]), \
        "A page may use the script memory up to its limit, and beyond it the worker must hand over the text shown before."


@pytest.mark.parametrize("before,expected", [
    (PEAK, [0, "settled", "30 EUR\n"]),
    (LARGE_STACK, [0, "settled", "30 EUR\n"]),
    (HEAVY_WORKER, [1, "refused", ""]),
], ids=["caller-memory", "caller-stack", "worker-memory"])
def test_limits_count_the_worker_and_not_what_its_caller_did(before, expected):
    # GIVEN a separate process where the caller held much memory or ended a thread with a larger stack, or a heavy worker
    script = "import json, sys\nfrom brewdoc import htmljs, htmlurl\n" + before + CAPTURE
    # WHEN that process renders a small page
    child = subprocess.run([sys.executable, "-I", "-c", script], capture_output=True, text=True, timeout=60)
    code, status, markdown = json.loads(child.stdout)
    # THEN the caller's own memory and stacks never refuse the page, while the worker's memory always does
    assert ([code, status, readable_projection(markdown)], child.stderr) == (expected, ""), (
        "Only the worker itself may count against its limits.")
