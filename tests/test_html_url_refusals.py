"""A URL refusal names its cause from a closed list, gives a next step and repeats no foreign text."""

import ast
import errno
import json
import os
import tempfile
import zipfile
from pathlib import Path

import pytest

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


@pytest.mark.parametrize("url,options,stage,reason,step", [
    ("example.com", {}, "url", "URL scheme refused", "https://example.com/"),
    ("http://example.com:8080/", {}, "url", "URL port refused", "443"),
    ("https://user:pw@example.com/", {}, "url", "URL credentials refused", "Remove the user name"),
    ("https://example.com/a b", {}, "url", "URL syntax refused", "%20"),
    ("http://127.0.0.1/", {}, "dns", "URL private or special-use destination refused", "convert the file"),
    (PAGE, {"timeout": -1}, "timeout", "URL timeout must be a finite positive number", "--timeout"),
    (PAGE, {"sheets": ["Fares"]}, "options", LOCAL_ONLY, "download the file"),
    (PAGE, {"render_js": "bogus"}, "options", 'render_js must be None, False, True, "auto" or "always"', "option"),
], ids=["no-scheme", "port", "credentials", "space", "loopback", "timeout", "sheet", "mode"])
def test_refusal_before_any_connection_names_the_cause_and_a_next_step(url, options, stage, reason, step):
    # GIVEN an address or option that no server needs to judge
    # WHEN URL acquisition rejects it
    code, receipt, markdown = htmlurl._run_url(url, **options)
    # THEN the receipt shows the listed cause and the caller has a matching hint
    assert (code, markdown, receipt["reason"], receipt["acquisition"]["refusal_stage"], step in receipt["hint"]) == (
        1, "", reason, stage, True), "a refusal must say what to change"


@pytest.mark.parametrize("hop,options,reason,step", [
    (ok((("Content-Type", "image/png"),), b"\x89PNG"), {}, "URL content type refused: image/png", "supported documents"),
    (ok((("Content-Type", "x-%s/evil" % SECRET),), b"x"), {}, "URL content type refused: unlisted type",
     "supported documents"),
    (dict(page_hop("<p>x</p>"), status=404), {}, "URL HTTP status refused: 404", "no such page"),
    (dict(page_hop("<p>x</p>"), status=403), {}, "URL HTTP status refused: 403", "save it as .html"),
    (dict(page_hop("<p>x</p>"), status=503), {}, "URL HTTP status refused: 503", "Try again later"),
    (dict(page_hop("<p>x</p>"), status=418), {}, "URL HTTP status refused: 418", "Check the address"),
    (page_hop(SHELL), {}, "URL page needs JavaScript; retry with --render-js auto", "--no-render-js"),
    (page_hop("<p>Please enable cookies</p>"), {}, "URL captcha or bot challenge refused: generic (HTTP 200)",
     "save it as .html"),
    (ok((("Content-Type", "text/html; charset=x-bogus"),), b"<p>x</p>"), {}, "URL html encoding refused",
     "character set"),
    (page_hop("<body></body>"), {}, "URL page has no readable text", "empty"),
    (page_hop('<base href="https://example.com:8080/"><p>Fares</p>'), {}, "URL page base refused", "The page builds"),
    (page_hop('<base href="data:,"><p>Press refresh for new fares.</p>'), {}, "URL page base refused",
     "The page builds"),
], ids=["png", "unlisted-type", "missing-page", "forbidden", "server-fault", "other-status", "shell", "challenge",
        "charset", "empty", "base-port", "base-scheme-beside-refresh"])
def test_refused_answer_names_the_cause_and_a_next_step(monkeypatch, hop, options, reason, step):
    # GIVEN one answer that BrewDoc cannot convert
    calls = serve(htmlurl, monkeypatch, {PAGE: hop})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition receives it
    code, receipt, markdown = htmlurl._run_url(PAGE, **options)
    # THEN cause and hint follow from the answer, never from the server's own words
    assert (code, markdown, receipt["reason"], step in receipt["hint"], SECRET in json.dumps(receipt)) == (
        1, "", reason, True, False), \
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


@pytest.mark.parametrize("make,stage,reason", [
    (lambda: OSError(errno.EIO, "synthetic " + SECRET), "connect", "URL acquisition refused during connect"),
    (lambda: ValueError("bad value " + SECRET), "connect", "URL acquisition refused during connect"),
    (lambda: ImportError("no module " + SECRET), "connect", "URL acquisition refused during connect"),
    (lambda: BrewdocError("foreign text " + SECRET), "connect", "URL acquisition refused during connect"),
    (lambda: OSError("URL connect failed"), "connect", "URL acquisition refused during connect"),
    (lambda: htmlurl._error("not listed " + SECRET, "media"), "media", "URL acquisition refused during media"),
], ids=["os-error", "value-error", "import-error", "unlisted-reason", "system-text-like-a-reason", "unlisted-stage"])
def test_text_outside_the_closed_list_never_reaches_the_receipt(monkeypatch, make, stage, reason):
    # GIVEN an internal error whose text could hold a path, a host answer or page content
    monkeypatch.setattr(htmlurl, "_fetch", failing(make))
    # WHEN it ends an acquisition
    code, receipt, _markdown = htmlurl._run_url(PAGE)
    # THEN only the stage is shown
    assert (code, receipt["reason"], receipt["acquisition"]["refusal_stage"],
            SECRET in json.dumps(receipt)) == (1, reason, stage, False), \
        "system and library messages must stay out of receipts"


@pytest.mark.parametrize("build,out,stage,reason,step", [
    (lambda path: selfcheck.synthetic_pdf([""]), "page.md", "conversion", "no text layer: 1 of 1 pages carry zero characters",
     "OCR"),
    (lambda path: b"%PDF-1.4\nbroken", "page.md", "conversion", "URL snapshot conversion or output refused",
     "convert it from disk"),
    (pdf_bytes, "folder/", "output", "output name is not a file name", "such as page.md"),
    (pdf_bytes, "copy.pdf", "output", "output name has the ending of an input format", "ends in .md"),
    (pdf_bytes, "folder", "output", "output target is not a regular file", "Give a file name"),
    (pdf_bytes, "file/page.md", "output", "output parent is not a directory", "Choose another folder"),
    (pdf_bytes, "page.md", "output", "output write failed", "permissions"),
], ids=["scan", "damaged", "folder-name", "other-format", "folder", "parent-file", "full-disk"])
def test_failed_conversion_or_output_names_its_cause_without_a_temporary_path(
        monkeypatch, tmp_path, build, out, stage, reason, step):
    # GIVEN a downloaded PDF and an --out path, one of which cannot be used, on a disk that rejects writes
    serve(htmlurl, monkeypatch, {PAGE: ok((("Content-Type", "application/pdf"),), build(tmp_path))})
    (tmp_path / "folder").mkdir()
    (tmp_path / "file").write_bytes(b"")
    monkeypatch.setattr(output.os, "fsync", failing(lambda: OSError(errno.ENOSPC, "No space", str(tmp_path / "x"))))
    # WHEN URL conversion fails
    code, receipt, _markdown = htmlurl._run_url(PAGE, os.path.join(tmp_path, out))
    text = json.dumps(receipt)
    # THEN the refusal keeps the listed part and drops every path
    assert (code, receipt["reason"], receipt["acquisition"]["refusal_stage"],
            step in receipt["hint"],
            [part in text for part in (tempfile.gettempdir(), "brewdoc-url-", ".brewdoc-stage-", str(tmp_path))]) == (
        1, reason, stage, True, [False] * 4), "conversion refusals must be explained without paths"


@pytest.mark.parametrize("text,reason,step", [
    ("spreadsheet unreadable: %s/a.xls: Workbook is password protected" % SECRET, "Workbook is password protected",
     "without a password"),
    ("ODF document is password-protected: encrypted part content.xml", "ODF document is password-protected",
     "without a password"),
    *(("%s is password-protected: %s" % (noun, SECRET), noun + " is password-protected", "without a password")
      for noun in ("document", "presentation", "spreadsheet", "VBA project part", "ODF", "EPUB")),
    ("EPUB is protected by DRM or encryption: %s.xhtml" % SECRET, "EPUB is protected by DRM or encryption",
     "without protection"),
    ("no readable text: %s/url-0.docx" % SECRET, "no readable text", "only images"),
    ("BrewDoc installation is incomplete: No module named '%s'" % SECRET, "BrewDoc installation is incomplete",
     "Reinstall"),
    ("HTML Markdown byte limit exceeded: 9", "HTML Markdown byte limit exceeded: 9", "too large"),
    ("EPUB markdown_bytes limit exceeded", "EPUB markdown_bytes limit exceeded", "too large"),
    ("OOXML xml_elements limit exceeded: %s.xml: 9" % SECRET, "OOXML xml_elements limit exceeded", "too large"),
    ("no pages: %s/url-0.pdf" % SECRET, "no pages", "document is empty"),
    ("no slides: %s/url-0.pptx" % SECRET, "no slides", "document is empty"),
    ("pdf unreadable: %s/url-0.pdf: PDFPasswordIncorrect" % SECRET, "PDF document is password-protected", "without a password"),
    ("sheet '%s' cannot be rendered completely: 9 cells" % SECRET, "sheet cannot be rendered completely",
     "The sheet is damaged"),
    ("sheet '%s' cannot be rendered completely: native cells limit 9 reached; select smaller sheets with --sheet" % SECRET,
     "sheet cannot be rendered completely", "The sheet is too large"),
    ("sheet 'no pages: %s' limit exceeded: 9' cannot be rendered completely: no slides: x" % SECRET,
     "sheet cannot be rendered completely", "The sheet is damaged"),
    ("EPUB member is missing: sheet '%s' cannot be rendered completely: 9" % SECRET,
     "URL snapshot conversion or output refused", "convert it from disk"),
    ("EPUB member is missing: %s limit exceeded: 9" % SECRET, "URL snapshot conversion or output refused",
     "convert it from disk"),
], ids=["xls", "odf", "protected-docx", "protected-pptx", "protected-xlsx", "protected-macros", "protected-odt",
        "protected-epub", "epub", "empty", "installation", "html-limit", "epub-limit", "part-limit", "no-pages", "no-slides",
        "protected-pdf", "damaged-sheet", "large-sheet", "sheet-name-imitates", "foreign-sheet-text", "foreign-text"])
def test_reader_refusal_is_named_without_text_of_the_document(text, reason, step):
    # GIVEN the refusal text of a reader
    assert text not in _urlrefusal.REASONS, "a reader has its own words"
    # WHEN it becomes a URL refusal
    refusal = _urlrefusal.conversion_refusal(text)
    # THEN the listed cause and a way out stay, the rest goes
    assert (str(refusal), step in refusal.hint, SECRET in refusal.hint) == (reason, True, False), \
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


@pytest.mark.parametrize("media,build,reason,hint", [
    ("application/pdf", lambda folder: selfcheck.synthetic_pdf([]), "no pages",
     "The document is empty. Open it in its own program to check it."),
    ("application/pdf", lambda folder: _password_pdf()[0], "PDF document is password-protected",
     "Open the file in its program, save a copy without a password and convert that copy."),
    *((media, lambda folder, name=name: encrypt(folder / "copy", FIXTURES / name).read_bytes(),
       noun + " is password-protected",
       "Open the file in its program, save a copy without a password and convert that copy.") for media, name, noun in (
        (OFFICE + "wordprocessingml.document", "docx/tika-testWORD.docx", "document"),
        (OFFICE + "spreadsheetml.sheet", "xlsx/calamine-any_sheets.xlsx", "spreadsheet"),
        ("application/vnd.oasis.opendocument.text", "odt/tika-testODTStyles2.odt", "ODF"),
        ("application/epub+zip", "epub/epubcheck-minimal.epub", "EPUB"))),
    (OFFICE + "presentationml.presentation", lambda folder: package(pptx, folder, NO_SLIDES), "no slides",
     "The document is empty. Open it in its own program to check it."),
    (OFFICE + "spreadsheetml.sheet", lambda folder: package(fidelity_book, folder, rows=HUGE, label="no pages: x"),
     "sheet cannot be rendered completely",
     "The sheet is damaged. Download the workbook, open it in its own program and save it again, or choose other sheets "
     "with --sheet."),
], ids=["no-pages", "protected-pdf", "protected-docx", "protected-xlsx", "protected-odt", "protected-epub", "no-slides",
        "damaged-sheet"])
def test_online_document_that_a_reader_refuses_names_its_own_cause(monkeypatch, tmp_path, media, build, reason, hint):
    # GIVEN a server that sends a document BrewDoc cannot convert
    calls = serve(htmlurl, monkeypatch, {PAGE: ok((("Content-Type", media),), build(tmp_path))})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition converts it
    code, receipt, markdown = htmlurl._run_url(PAGE)
    # THEN the cause and the next step are its own, and no temporary path shows
    assert (code, markdown, receipt["reason"], receipt["hint"], "brewdoc-url-" in json.dumps(receipt), calls) == (
        1, "", reason, hint, False, [PAGE]), "a listed refusal must not fall back to the generic text"


@pytest.mark.parametrize("mode,reason,step", [
    ("implicit", "URL page needs a search request; retry with --render-js auto", "--render-js auto"),
    ("auto", "URL search request policy refused", "--render-js never"),
], ids=["default", "explicit-auto"])
def test_search_page_in_the_default_mode_names_the_option_that_allows_its_request(monkeypatch, mode, reason,
                                                                                 step):
    # GIVEN the one search page whose POST needs an explicit mode; explicit mode sends a body outside the profile
    page = "https://hn.algolia.com/"
    request = {"url": "https://uj5wyc0l7x-dsn.algolia.net/1/indexes/Item_dev/query", "kind": "api", "method": "POST",
               "origin": "https://hn.algolia.com", "requested_with": False, "body": "{}",
               "content_type": "application/x-www-form-urlencoded"}
    calls = serve(htmlurl, monkeypatch, {page: page_hop(SHELL)})
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", lambda source, url, fetch, *args, **options: fetch(request))
    assert calls == [], "acquisition starts without a request"
    # WHEN the page's script asks for its search
    code, receipt, _markdown = htmlurl._run_url(page, render_js=mode)
    # THEN no POST is sent and only the default mode points to the option
    assert (code, receipt["reason"], step in receipt["hint"], calls) == (1, reason, True, [page]), \
        "a GET-only stop must name the way to allow the search"


@pytest.mark.parametrize("make,mode,html,stage,reason,step", [
    (lambda: htmljs.JSUnavailableError("JS runtime unavailable; install brewdoc[render-js]"), "always", STORY,
     "prerequisites", "JavaScript engine unavailable", "--render-js never"),
    (lambda: htmljs.JSUnavailableError("JS installed native prerequisites unsupported"), "always", STORY,
     "prerequisites", "JavaScript engine unavailable", "--render-js never"),
    (lambda: htmljs.JSUnavailableError("JS installed native prerequisites unsupported"), "implicit", SHELL,
     "prerequisites", "URL page needs JavaScript and the engine is unavailable", "save it as .html"),
    (lambda: BrewdocError("JS installed engine version refused"), "implicit", SHELL, "prerequisites",
     "JavaScript engine check failed", "--render-js never"),
    (lambda: BrewdocError("text from elsewhere " + SECRET), "always", STORY, "prerequisites",
     "JavaScript engine check failed", "--render-js never"),
    (lambda: OSError(SECRET), "always", STORY, "prerequisites", "URL acquisition refused during prerequisites",
     "Try again later"),
], ids=["not-installed", "unsupported-system", "shell-without-engine", "wrong-version", "foreign-text", "system-text"])
def test_engine_that_cannot_start_is_named_as_the_cause(monkeypatch, make, mode, html, stage, reason, step):
    # GIVEN a page and an engine check that fails for one reason
    serve(htmlurl, monkeypatch, {PAGE: page_hop(html)})
    monkeypatch.setattr(htmljs, "_check_runtime", failing(make))
    # WHEN the page needs the engine
    code, receipt, _markdown = htmlurl._run_url(PAGE, render_js=mode)
    # THEN the reason names the engine and the hint a way that works without it
    assert (code, receipt["reason"], receipt["acquisition"]["refusal_stage"],
            step in receipt["hint"], SECRET in json.dumps(receipt)) == (1, reason, stage, True, False), \
        "a missing engine must not read like a network problem"


@pytest.mark.parametrize("message,reason", [
    ("JS child crash refused", "JavaScript engine crashed"),
    ("JS child cancellation unproved", "JavaScript engine did not stop"),
    ("JS resource execution refused", "JavaScript limit or safety rule stopped the page"),
    ("JS resource capture invalid " + SECRET, "JavaScript capture failed"),
], ids=["crash", "no-stop", "limit", "other"])
def test_engine_that_stops_is_named_as_the_cause(monkeypatch, message, reason):
    # GIVEN a readable page whose script run ends in one engine refusal
    serve(htmlurl, monkeypatch, {PAGE: page_hop(STORY)})
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", failing(lambda: BrewdocError(message)))
    # WHEN scripts are forced
    code, receipt, _markdown = htmlurl._run_url(PAGE, render_js="always")
    # THEN the listed reason is shown and the static mode is offered
    assert (code, receipt["reason"], receipt["hint"]) == (
        1, reason, BLAMED), "an engine stop must be explained in the reader's words"


def test_script_that_asks_for_a_private_address_is_blamed_on_the_script(monkeypatch):
    # GIVEN a public page whose script asks for a loopback address
    serve(htmlurl, monkeypatch, {PAGE: page_hop(STORY)})
    monkeypatch.setattr(htmlurl, "_request", (lambda known: lambda url, *args, **options: known(url) if url == PAGE
                                              else htmlurl._resolve("127.0.0.1", 80, args[0]))(htmlurl._request))
    monkeypatch.setattr(htmljs, "_check_runtime", lambda **options: None)
    monkeypatch.setattr(htmljs, "render", lambda source, url, fetch, *args, **options: fetch(
        {"kind": "script", "url": "https://127.0.0.1/a.js"}))
    # WHEN scripts are forced
    code, receipt, _markdown = htmlurl._run_url(PAGE, render_js="always")
    # THEN the hint offers the page without its scripts instead of calling the page private
    assert (code, receipt["reason"], receipt["hint"]) == (
        1, "URL private or special-use destination refused", BLAMED), "the hint must fit the request that failed"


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
