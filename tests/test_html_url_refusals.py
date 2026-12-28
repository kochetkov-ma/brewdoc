"""A URL refusal names its cause from a closed list, gives a next step and repeats no foreign text."""

import ast
import errno
import json
import os
import tempfile
import zipfile
from pathlib import Path

from brewdoc import _urlrefusal, htmljs, htmlurl, output, selfcheck
from brewdoc.common import BrewdocError
from brewdoc.service import LOCAL_ONLY
from test_cli import encrypt
from test_html_url import Socket, failing, ok, page_hop, pdf_bytes, serve
from test_inspect_pdf import _password_pdf
from test_presentations import P as PRESENTATION, base_parts, pptx
from test_workbook_fidelity import fidelity_book

FIXTURES = Path(__file__).parent / "fixtures"
PAGE = "https://example.com/page"
SECRET = "/private/secret-7f3a"
OFFICE = "application/vnd.openxmlformats-officedocument."
STORY = "<main><p>The ferry leaves at 9.</p></main>"
BLAMED = "A script of the page caused this. Use --render-js never to read the page without its scripts."
SHELL = '<div id="root"></div><script src="/app.js"></script>'
FED_SHELL = ('<html><head><title>Kettle</title><script type="application/ld+json">{"@type":"Product","description":"%s"}'
             '</script></head><body>%s</body></html>' % (" ".join(["A steel kettle for two litres of water."] * 8), SHELL))


BEFORE_CONNECTING = {
    "no-scheme": ("example.com", {}, "url", "URL scheme refused", "https://example.com/"),
    "port": ("http://example.com:8080/", {}, "url", "URL port refused", "443"),
    "credentials": ("https://user:pw@example.com/", {}, "url", "URL credentials refused", "Remove the user name"),
    "space": ("https://example.com/a b", {}, "url", "URL syntax refused", "%20"),
    "loopback": ("http://127.0.0.1/", {}, "dns", "URL private or special-use destination refused", "convert the file"),
    "timeout": (PAGE, {"timeout": -1}, "timeout", "URL timeout must be a finite positive number", "--timeout"),
    "sheet": (PAGE, {"sheets": ["Fares"]}, "options", LOCAL_ONLY, "download the file"),
    "artifact": (PAGE, {"artifact_outputs": {"k": "a.json"}}, "options", LOCAL_ONLY, "download the file"),
    "mode": (PAGE, {"render_js": "bogus"}, "options", 'render_js must be None, False, True, "auto" or "always"', "option"),
    "styles": (PAGE, {"fetch_css": 1}, "options", "fetch_css must be True or False", "option"),
    "post": (PAGE, {"allow_post": "yes"}, "options", "allow_post must be True or False", "option"),
}


def test_refusal_before_any_connection_names_the_cause_and_a_next_step(monkeypatch, tmp_path):
    # GIVEN addresses and options that no server needs to judge, an existing output and an observable network
    out, contacts, results = tmp_path / "kept.md", [], {}
    out.write_bytes(b"previous output")
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: contacts.append(args))
    monkeypatch.setattr(htmlurl, "_connect", lambda *args: contacts.append(args))
    # WHEN URL acquisition rejects each
    for name, (url, options, *_, step) in BEFORE_CONNECTING.items():
        code, receipt, markdown = htmlurl._run_url(url, out, **options)
        results[name] = (code, markdown, receipt["acquisition"]["refusal_stage"], receipt["reason"], step in receipt["hint"])
    # THEN the receipt shows the listed cause with a matching hint, and neither network nor output is touched
    assert (results, contacts, out.read_bytes()) == (
        {name: (1, "", stage, reason, True) for name, (_url, _options, stage, reason, _step) in BEFORE_CONNECTING.items()},
        [], b"previous output"), "a refusal must say what to change"


ANSWERS = {
    "png": (ok((("Content-Type", "image/png"),), b"\x89PNG"), "URL content type refused: image/png", "supported documents"),
    "unlisted-type": (ok((("Content-Type", "x-%s/evil" % SECRET),), b"x"), "URL content type refused: unlisted type",
                      "supported documents"),
    "missing-page": (dict(page_hop("<p>x</p>"), status=404), "URL HTTP status refused: 404", "no such page"),
    "forbidden": (dict(page_hop("<p>x</p>"), status=403), "URL HTTP status refused: 403", "save it as .html"),
    "server-fault": (dict(page_hop("<p>x</p>"), status=503), "URL HTTP status refused: 503", "Try again later"),
    "other-status": (dict(page_hop("<p>x</p>"), status=418), "URL HTTP status refused: 418", "Check the address"),
    "shell": (page_hop(SHELL), "URL page needs JavaScript; retry with --render-js auto", "--no-render-js"),
    "challenge": (page_hop("<p>Please enable cookies</p>"),
                  "URL captcha or bot challenge refused: generic (HTTP 200)", "save it as .html"),
    "charset": (ok((("Content-Type", "text/html; charset=iso-2022-kr"),), b"<p>x</p>"), "URL html encoding refused",
                "character set"),
    "empty": (page_hop("<body></body>"), "URL page has no readable text", "empty"),
    "base-port": (page_hop('<base href="https://example.com:8080/"><p>Fares</p>'), "URL page base refused",
                  "The page builds"),
    "base-scheme-beside-refresh": (page_hop('<base href="data:,"><p>Press refresh for new fares.</p>'),
                                   "URL page base refused", "The page builds"),
}


def test_refused_answer_names_the_cause_and_a_next_step(monkeypatch):
    # GIVEN answers that BrewDoc cannot convert
    results = {}
    # WHEN URL acquisition receives each
    for name, (hop, _reason, step) in ANSWERS.items():
        serve(htmlurl, monkeypatch, {PAGE: hop})
        code, receipt, markdown = htmlurl._run_url(PAGE)
        results[name] = (code, markdown, receipt["reason"], step in receipt["hint"], SECRET in json.dumps(receipt))
    # THEN cause and hint follow from the answer, never from the server's own words
    assert results == {name: (1, "", reason, True, False) for name, (_hop, reason, _step) in ANSWERS.items()}, \
        "a refused answer must be explained without repeating it"


def test_unreachable_server_is_named_after_ten_seconds_of_connecting(monkeypatch):
    # GIVEN a host whose only address never answers and a clock that each attempt advances to its limit
    clock, limits = [100.0], []

    class Silent(Socket):
        """Spend the whole socket timeout like a server that drops packets."""

        def settimeout(self, value):
            limits.append(value)
            super().settimeout(value)

        def connect(self, address):
            clock[0] += self.timeouts[-1]
            raise TimeoutError("synthetic silence")

    monkeypatch.setattr(htmlurl.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34",))
    monkeypatch.setattr(htmlurl.socket, "socket", lambda *args: Silent())
    assert limits == [], "no attempt precedes the call"
    # WHEN the default 30 s acquisition connects
    code, receipt, _markdown = htmlurl._run_url("http://example.com/")
    # THEN connecting stops at 10 s and the refusal names that phase instead of the whole deadline
    assert (code, limits, receipt["reason"], receipt["acquisition"]["refusal_stage"],
            receipt["hint"]) == (
        1, [10.0], "URL connect failed", "connect", "The server does not accept a connection. Check the address or try "
        "again later."), "an unreachable server must not cost the whole deadline"


INTERNAL = {
    "os-error": (lambda: OSError(errno.EIO, "synthetic " + SECRET), "connect"),
    "value-error": (lambda: ValueError("bad value " + SECRET), "connect"),
    "import-error": (lambda: ImportError("no module " + SECRET), "connect"),
    "unlisted-reason": (lambda: BrewdocError("foreign text " + SECRET), "connect"),
    "system-text-like-a-reason": (lambda: OSError("URL connect failed"), "connect"),
    "unlisted-stage": (lambda: htmlurl._error("not listed " + SECRET, "media"), "media"),
}


def test_text_outside_the_closed_list_never_reaches_the_receipt(monkeypatch):
    # GIVEN internal errors whose text could hold a path, a host answer or page content
    results = {}
    # WHEN each ends an acquisition
    for name, (make, _stage) in INTERNAL.items():
        monkeypatch.setattr(htmlurl, "_fetch", failing(make))
        code, receipt, _markdown = htmlurl._run_url(PAGE)
        results[name] = (code, receipt["reason"], receipt["acquisition"]["refusal_stage"], SECRET in json.dumps(receipt))
    # THEN only the stage is shown
    assert results == {name: (1, "URL acquisition refused during " + stage, stage, False)
                       for name, (_make, stage) in INTERNAL.items()}, "system and library messages must stay out of receipts"


OUTPUTS = {
    "scan": (lambda path: selfcheck.synthetic_pdf([""]), "page.md", "conversion",
             "no text layer: 1 of 1 pages carry zero characters", "OCR"),
    "damaged": (lambda path: b"%PDF-1.4\nbroken", "page.md", "conversion", "URL snapshot conversion or output refused",
                "convert it from disk"),
    "folder-name": (pdf_bytes, "folder/", "output", "output name is not a file name", "such as page.md"),
    "other-format": (pdf_bytes, "copy.pdf", "output", "output name has the ending of an input format", "ends in .md"),
    "folder": (pdf_bytes, "folder", "output", "output target is not a regular file", "Give a file name"),
    "parent-file": (pdf_bytes, "file/page.md", "output", "output parent is not a directory", "Choose another folder"),
    "full-disk": (pdf_bytes, "page.md", "output", "output write failed", "permissions"),
}


def test_failed_conversion_or_output_names_its_cause_without_a_temporary_path(monkeypatch, tmp_path):
    # GIVEN downloaded PDFs or --out paths that cannot be used, an existing output and a disk that rejects writes
    (tmp_path / "folder").mkdir()
    (tmp_path / "file").write_bytes(b"")
    (tmp_path / "page.md").write_bytes(b"previous output")
    monkeypatch.setattr(output.os, "fsync", failing(lambda: OSError(errno.ENOSPC, "No space", str(tmp_path / "x"))))
    private, results = (tempfile.gettempdir(), "brewdoc-url-", ".brewdoc-stage-", str(tmp_path)), {}
    # WHEN URL conversion fails for each
    for name, (build, out, *_, step) in OUTPUTS.items():
        serve(htmlurl, monkeypatch, {PAGE: ok((("Content-Type", "application/pdf"),), build(tmp_path))})
        code, receipt, _markdown = htmlurl._run_url(PAGE, os.path.join(tmp_path, out))
        text = json.dumps(receipt)
        results[name] = (code, receipt["acquisition"]["refusal_stage"], receipt["reason"], step in receipt["hint"],
                         [part for part in private if part in text])
    # THEN the refusal keeps the listed part, drops every path and leaves the earlier output alone
    assert (results, (tmp_path / "page.md").read_bytes()) == (
        {name: (1, stage, reason, True, []) for name, (_build, _out, stage, reason, _step) in OUTPUTS.items()},
        b"previous output"), "conversion refusals must be explained without paths"


def test_missing_temporary_folder_is_named_with_the_setting_that_repairs_it(monkeypatch):
    # GIVEN a page and a system without a writable folder for temporary files
    serve(htmlurl, monkeypatch, {PAGE: page_hop(STORY)})
    monkeypatch.setattr(output.tempfile, "TemporaryDirectory", failing(lambda: OSError(errno.ENOENT, "No usable", SECRET)))
    # WHEN the page is converted
    code, receipt, _markdown = htmlurl._run_url(PAGE, render_js=False)
    # THEN the refusal tells what to set and shows no path
    assert (code, receipt["reason"], receipt["hint"], SECRET in json.dumps(receipt)) == (
        1, "no folder for temporary files can be written", "Set TMPDIR to a folder that can be written.", False), \
        "a read-only container must not read like a network problem"


READERS = {
    "xls": ("spreadsheet unreadable: %s/a.xls: Workbook is password protected" % SECRET, "Workbook is password protected",
            "without a password"),
    "odf": ("ODF document is password-protected: encrypted part content.xml", "ODF document is password-protected",
            "without a password"),
    **{noun: ("%s is password-protected: %s" % (noun, SECRET), noun + " is password-protected", "without a password")
       for noun in ("document", "presentation", "spreadsheet", "VBA project part", "ODF", "EPUB")},
    "epub": ("EPUB is protected by DRM or encryption: %s.xhtml" % SECRET, "EPUB is protected by DRM or encryption",
             "without protection"),
    "empty": ("no readable text: %s/url-0.docx" % SECRET, "no readable text", "only images"),
    "installation": ("BrewDoc installation is incomplete: No module named '%s'" % SECRET,
                     "BrewDoc installation is incomplete", "Reinstall"),
    "html-limit": ("HTML Markdown byte limit exceeded: 9", "HTML Markdown byte limit exceeded: 9", "too large"),
    "epub-limit": ("EPUB markdown_bytes limit exceeded", "EPUB markdown_bytes limit exceeded", "too large"),
    "part-limit": ("OOXML xml_elements limit exceeded: %s.xml: 9" % SECRET, "OOXML xml_elements limit exceeded", "too large"),
    "large-sheet": ("sheet '%s' cannot be rendered completely: native cells limit 9 reached; select smaller sheets with "
                    "--sheet" % SECRET, "sheet cannot be rendered completely", "The sheet is too large"),
    "sheet-name-imitates": ("sheet 'no pages: %s' limit exceeded: 9' cannot be rendered completely: no slides: x" % SECRET,
                            "sheet cannot be rendered completely", "The sheet is damaged"),
    "foreign-sheet-text": ("EPUB member is missing: sheet '%s' cannot be rendered completely: 9" % SECRET,
                           "URL snapshot conversion or output refused", "convert it from disk"),
    "foreign-text": ("EPUB member is missing: %s limit exceeded: 9" % SECRET, "URL snapshot conversion or output refused",
                     "convert it from disk"),
}


def test_reader_refusal_is_named_without_text_of_the_document():
    # GIVEN refusal texts of the readers
    results = {}
    # WHEN each becomes a URL refusal
    for name, (text, _reason, step) in READERS.items():
        refusal = _urlrefusal.conversion_refusal(text)
        results[name] = (str(refusal), step in refusal.hint, SECRET in refusal.hint)
    # THEN the listed cause and a way out stay, the rest goes
    assert results == {name: (reason, True, False) for name, (_text, reason, _step) in READERS.items()}, \
        "a protected, empty or large document must not read as damaged"


def package(build, folder, *arguments, **options):
    """Return the bytes of a synthetic Office package with the list of part types that a download needs."""
    path = build(folder / "source", *arguments, **options)
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
    return path.read_bytes()


HUGE = ('<row r="1"><c r="A1"><v>1</v></c><c r="B1" t="s"><v>99</v></c></row>'
        '<row r="1048576"><c r="XFD1048576"><v>2</v></c></row>')
NO_SLIDES = base_parts([]) | {"deck/presentation.xml": '<p:presentation xmlns:p="%s"/>' % PRESENTATION}


EMPTY = "The document is empty. Open it in its own program to check it."
UNLOCK = "Open the file in its program, save a copy without a password and convert that copy."
DOCUMENTS = {
    "no-pages": ("application/pdf", lambda folder: selfcheck.synthetic_pdf([]), "no pages", EMPTY),
    "protected-pdf": ("application/pdf", lambda folder: _password_pdf()[0], "PDF document is password-protected", UNLOCK),
    **{"protected " + name: (media, lambda folder, name=name: encrypt(folder / "copy", FIXTURES / name).read_bytes(),
                             noun + " is password-protected", UNLOCK) for media, name, noun in (
        (OFFICE + "wordprocessingml.document", "docx/tika-testWORD.docx", "document"),
        (OFFICE + "spreadsheetml.sheet", "xlsx/calamine-any_sheets.xlsx", "spreadsheet"),
        ("application/vnd.oasis.opendocument.text", "odt/tika-testODTStyles2.odt", "ODF"),
        ("application/epub+zip", "epub/epubcheck-minimal.epub", "EPUB"))},
    "no-slides": (OFFICE + "presentationml.presentation", lambda folder: package(pptx, folder, NO_SLIDES), "no slides", EMPTY),
    "damaged-sheet": (OFFICE + "spreadsheetml.sheet", lambda folder: package(fidelity_book, folder, rows=HUGE, label="no pages: x"),
                      "sheet cannot be rendered completely",
                      "The sheet is damaged. Download the workbook, open it in its own program and save it again, or choose "
                      "other sheets with --sheet."),
}


def test_online_document_that_a_reader_refuses_names_its_own_cause(monkeypatch, tmp_path):
    # GIVEN servers that send documents BrewDoc cannot convert
    results = {}
    # WHEN URL acquisition converts each
    for name, (media, build, _reason, _hint) in DOCUMENTS.items():
        calls = serve(htmlurl, monkeypatch, {PAGE: ok((("Content-Type", media),), build(tmp_path))})
        code, receipt, markdown = htmlurl._run_url(PAGE)
        results[name] = (code, markdown, receipt["reason"], receipt["hint"], "brewdoc-url-" in json.dumps(receipt), calls)
    # THEN the cause and the next step are its own, and no temporary path shows
    assert results == {name: (1, "", reason, hint, False, [PAGE]) for name, (_media, _build, reason, hint) in DOCUMENTS.items()}, \
        "a listed refusal must not fall back to the generic text"


def test_search_page_in_the_default_mode_names_the_option_that_allows_its_request(monkeypatch):
    # GIVEN the one search page whose POST needs an explicit mode
    page = "https://hn.algolia.com/"
    request = {"url": "https://uj5wyc0l7x-dsn.algolia.net/1/indexes/Item_dev/query", "kind": "api", "method": "POST",
               "origin": "https://hn.algolia.com", "requested_with": False, "body": "{}",
               "content_type": "application/x-www-form-urlencoded"}
    calls = serve(htmlurl, monkeypatch, {page: page_hop(SHELL)})
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", lambda source, url, fetch, *args, **options: fetch(request))
    assert calls == [], "acquisition starts without a request"
    # WHEN the page's script asks for its search
    code, receipt, _markdown = htmlurl._run_url(page, render_js="implicit")
    # THEN no POST is sent and the refusal points to the option instead of blaming the script
    assert (code, receipt["reason"], receipt["hint"], calls) == (
        1, "URL page needs a search request; retry with --render-js auto", "--render-js auto allows this one search by POST.",
        [page]), "a stop without POST must name the way to allow the search"


UNSUPPORTED = "JS installed native prerequisites unsupported"
NO_START = {
    "not-installed": (lambda: htmljs.JSUnavailableError("JS runtime unavailable; install brewdoc[render-js]"), "always", STORY,
                      "JavaScript engine unavailable", "--render-js never"),
    "unsupported-system": (lambda: htmljs.JSUnavailableError(UNSUPPORTED), "always", STORY, "JavaScript engine unavailable",
                           "--render-js never"),
    "shell-without-engine": (lambda: htmljs.JSUnavailableError(UNSUPPORTED), "implicit", SHELL,
                             "URL page needs JavaScript and the engine is unavailable", "save it as .html"),
    "wrong-version": (lambda: BrewdocError("JS installed engine version refused"), "implicit", SHELL,
                      "JavaScript engine check failed", "--render-js never"),
    "foreign-text": (lambda: BrewdocError("text from elsewhere " + SECRET), "always", STORY, "JavaScript engine check failed",
                     "--render-js never"),
    "system-text": (lambda: OSError(SECRET), "always", STORY, "URL acquisition refused during prerequisites", "Try again later"),
}


def test_engine_that_cannot_start_is_named_as_the_cause(monkeypatch):
    # GIVEN pages and an engine check that fails for one reason each
    results = {}
    # WHEN each page needs the engine
    for name, (make, mode, html, _reason, step) in NO_START.items():
        calls = serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
        monkeypatch.setattr(htmljs, "_check_runtime", failing(make))
        code, receipt, _markdown = htmlurl._run_url(PAGE, render_js=mode)
        results[name] = (code, receipt["reason"], receipt["acquisition"]["refusal_stage"], step in receipt["hint"],
                         SECRET in json.dumps(receipt), calls)
    # THEN the reason names the engine, and only the default mode asks the server before it checks the engine
    assert results == {name: (1, reason, "prerequisites", True, False, [PAGE] * (mode == "implicit"))
                       for name, (_make, mode, _html, reason, _step) in NO_START.items()}, \
        "a missing engine must not read like a network problem"


STOPPED = {
    "crash": (lambda: BrewdocError("JS child crash refused"), STORY, "always", "JavaScript engine crashed"),
    "no-stop": (lambda: BrewdocError("JS child cancellation unproved"), STORY, "always", "JavaScript engine did not stop"),
    "limit": (lambda: BrewdocError("JS resource execution refused"), FED_SHELL, "implicit",
              "JavaScript limit or safety rule stopped the page"),
    "other-resource": (lambda: htmlurl.URLResourceError("JS resource response byte limit exceeded " + SECRET), STORY, "always",
                       "JavaScript capture failed"),
    "policy": (lambda: htmlurl.URLPolicyError("JS resource history origin invalid"), FED_SHELL, "implicit",
               "JavaScript capture failed"),
}


def test_engine_stop_refuses_a_readable_page_and_is_named_as_the_cause(monkeypatch):
    # GIVEN readable pages whose script run ends in an engine stop outside the four page quotas
    results = {}
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    # WHEN their scripts run
    for name, (make, html, mode, _reason) in STOPPED.items():
        serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
        monkeypatch.setattr(htmljs, "render", failing(make))
        code, receipt, markdown = htmlurl._run_url(PAGE, render_js=mode)
        results[name] = (code, receipt["acquisition"]["capture_status"], receipt["acquisition"]["refusal_stage"],
                         receipt["reason"], receipt["hint"], markdown)
    # THEN no partial result hides it, the listed reason is shown and the static mode is offered
    assert results == {name: (1, "refused", "javascript", reason, BLAMED, "")
                       for name, (_make, _html, _mode, reason) in STOPPED.items()}, \
        "integrity and containment failures must stay refusals and be explained in the reader's words"


def test_every_reason_that_url_code_raises_is_in_the_closed_list():
    # GIVEN every literal message that the URL modules pass to an error, and every reason for an engine message
    raised = set()
    for module in ("htmlurl", "_urlpage", "_urlpolicy"):
        tree = ast.parse(Path(htmlurl.__file__).with_name(module + ".py").read_text(encoding="utf-8"))
        for call in (node for node in ast.walk(tree) if isinstance(node, ast.Call)):
            name = getattr(call.func, "id", "")
            if name == "_error" or name.startswith("URL") and name.endswith("Error") or name == "BrewdocError":
                raised |= {node.value for node in ast.walk(call.args[0]) if isinstance(node, ast.Constant)
                           and isinstance(node.value, str) and len(node.value) > 9}
    assert {"URL connect failed", "URL page has no readable text"} <= raised, "the scan must see both raising forms"
    # WHEN they are looked up
    shown = {reason for stage in _urlrefusal._ENGINE.values() for reason in stage.values()}
    unlisted = (raised | shown) - set(_urlrefusal.REASONS)
    # THEN none would fall back to its stage unnoticed
    assert unlisted == set(), "every raised reason needs a listed next step"
