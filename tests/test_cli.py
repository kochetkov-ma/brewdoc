import json
import os
import shlex
import struct
import subprocess
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

import brewdoc
from brewdoc import cli, htmlurl, output, service
from brewdoc.common import new_tally

from test_contract import HEADING, docx, pdf, zones_book
from test_presentations import base_parts, picture, pptx, relationship, relationships, slide
from test_spreadsheets import formula_book, zero_sheet_book

ONE_FILE = ("\nhint: One file per run. Quote names with spaces, repeat --sheet for each sheet, "
            "save with --out FILE.md.\n")
NO_DASH = ("output name is not a file name: -\n"
           "hint: Leave out --out to print the Markdown on stdout after the receipt line.\n")
KEY_AND_FILE = "\nhint: Give a key and a file, for example --artifact inspection/report=report.json\n"
LOCAL_FILES = ("--sheet and --artifact are for local files only\n"
               "hint: Leave them out, or download the file and convert it from disk.\n")
SEE_HELP = "\nhint: Run brewdoc --help\n"


def help_text(monkeypatch, capsys) -> str:
    """Return `brewdoc --help` as an 80-column terminal without colours shows it."""
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("PYTHON_COLORS", "0")
    with pytest.raises(SystemExit) as raised:
        cli.main(["--help"])
    assert raised.value.code == 0, "--help must succeed"
    return capsys.readouterr().out


def refusal(source: str, route: str, unit_kind: str, reason: str, hint: str, not_carried=()) -> dict:
    """Return the complete receipt of a document refused before it was opened."""
    return {"file_ok": False, "route": route, "reason": reason, "hint": hint, "source": source, "out": None,
            "receipt_schema": "brewdoc.receipt/1", "unit_kind": unit_kind, "units": 0, "tables": 0,
            "text_regions": 0, "columns_split": 0, "dropped": new_tally()["dropped"],
            "broken_ligature_words": 0, "not_carried": list(not_carried)}


def test_help_fits_80_columns_and_names_every_option_format_and_default(monkeypatch, capsys):
    # GIVEN the option names, formats, default timeout and version that the code uses
    options = [name for action in cli.build_parser()._actions for name in action.option_strings]
    facts = [*options, " ".join(service.ROUTES), "default %g" % htmlurl._DEFAULT_TIMEOUT,
             "/blob/v%s/FORMATS.md" % brewdoc.__version__]
    # WHEN a caller asks for help on an 80-column terminal
    text = help_text(monkeypatch, capsys)
    # THEN no line is wider and no fact is missing
    words = " ".join(text.split())
    assert ([line for line in text.splitlines() if len(line) > 80], [fact for fact in facts if fact not in words]) == (
        [], []), "help must fit the terminal and state what the code does"


def test_help_examples_parse_to_what_they_promise(monkeypatch, capsys):
    # GIVEN the example commands of the help text without their notes
    examples = help_text(monkeypatch, capsys).partition("examples:\n")[2].partition("\n\n")[0].splitlines()
    commands = [shlex.split(line.strip().partition("   ")[0])[1:] for line in examples]
    parser = cli.build_parser()
    defaults = vars(parser.parse_args([]))
    # WHEN each one is parsed
    parsed = [{name: value for name, value in vars(parser.parse_args(command)).items() if value != defaults[name]}
              for command in commands]
    # THEN every option has the described effect
    assert parsed == [
        {"document": "report.pdf", "out": ["report.md"]},
        {"document": "report.pdf", "body_only": True, "out": ["report.md"]},
        {"document": "book.xlsx", "sheet": ["Q1", "Q2"], "out": ["q.md"]},
        {"document": "page.html", "article": True, "out": ["page.md"]},
        {"url": ["https://example.com/"], "out": ["page.md"]},
        {"document": "a.docx", "out": ["a.md"], "artifact": ["inspection/report=a.json"]},
    ], "a copied example must run as described"


@pytest.mark.parametrize("module", ["brewdoc", "brewdoc.cli", "brewdoc._standalone"])
def test_every_module_entry_prints_the_version(module):
    # GIVEN one of the ways to start the CLI with Python
    command = [sys.executable, "-m", module, "--version"]
    # WHEN a fresh interpreter is asked for the version
    process = subprocess.run(command, capture_output=True, text=True, timeout=300)
    # THEN stdout is only the program name and version
    assert (process.returncode, process.stdout, process.stderr) == (0, "brewdoc %s\n" % brewdoc.__version__, ""), (
        "every entry must answer --version")


@pytest.mark.parametrize("words", [["-o", "note.md"], ["-o=note.md"], ["--output", "note.md"], ["--output=note.md"],
                                   ["--o", "note.md"], ["--ou", "note.md"]], ids=" ".join)
def test_other_names_of_out_write_the_same_file_and_receipt(tmp_path, monkeypatch, capsys, words):
    # GIVEN a text document converted once with --out
    monkeypatch.chdir(tmp_path)
    (tmp_path / "note.txt").write_bytes(b"note\n")
    code = cli.main(["note.txt", "--out", "note.md"])
    receipt = capsys.readouterr().out
    assert (code, (tmp_path / "note.md").read_bytes()) == (0, b"note\n"), "--out must write the document"
    (tmp_path / "note.md").unlink()
    # WHEN the other name is used
    code = cli.main(["note.txt", *words])
    # THEN receipt and file are the same
    assert (code, capsys.readouterr().out, (tmp_path / "note.md").read_bytes()) == (0, receipt, b"note\n"), (
        "-o, --output and the abbreviations must mean --out")


@pytest.mark.parametrize(("arguments", "request_seen"), [
    pytest.param(["-old report.txt"], ("-old report.txt", None, None), id="document"),
    pytest.param(["--", "-o"], ("-o", None, None), id="after-double-dash"),
    pytest.param(["a.xlsx", "--sheet", "-overdue items", "-o", "a.md"], ("a.xlsx", "a.md", ["-overdue items"]), id="sheet"),
])
def test_names_that_start_with_a_dash_are_not_read_as_options(monkeypatch, capsys, arguments, request_seen):
    # GIVEN an observable conversion
    calls = []

    def convert(document, out, *, sheets, **options):
        """Record the names that reach the service."""
        calls.append((document, out, sheets))
        return 0, {}, ""

    monkeypatch.setattr(cli, "run", convert)
    # WHEN a document or sheet name begins with a dash
    code = cli.main(arguments)
    # THEN the service receives the name unchanged
    assert (code, calls, capsys.readouterr().err) == (0, [request_seen], ""), "-o must not swallow a name"


@pytest.mark.parametrize(("arguments", "message"), [
    pytest.param(["a.txt", "b.txt"], "unrecognized arguments: b.txt" + ONE_FILE, id="two-files"),
    pytest.param(["a.txt", "b.txt", "c.txt", "--out", "all.md"], "unrecognized arguments: b.txt c.txt" + ONE_FILE, id="glob"),
    pytest.param(["-old a.txt", "b.txt"], "unrecognized arguments: b.txt" + ONE_FILE, id="dash-name-and-file"),
    pytest.param(["a.txt", "\u0444\x1b[2J\x07.txt"], "unrecognized arguments: \u0444\\x1b[2J\\x07.txt" + ONE_FILE,
                 id="control-codes"),
    pytest.param(["a.txt", "--ar=\x1b[2J"], "ambiguous option: --ar=\\x1b[2J could match --artifact, --article\n",
                 id="argparse-control-codes"),
    pytest.param(["a.txt", "--ouput", "a.md"], "unrecognized arguments: --ouput a.md\nhint: Did you mean --output?\n",
                 id="mistyped"),
    pytest.param(["--sheets=Q1", "a.txt"], "unrecognized arguments: --sheets=Q1\nhint: Did you mean --sheet?\n",
                 id="mistyped-with-value"),
    pytest.param(["a.txt", "-out=a.md"], "unrecognized arguments: -out=a.md\nhint: Did you mean --out?\n", id="one-dash-out"),
    pytest.param(["a.txt", "-output=a.md"], "unrecognized arguments: -output=a.md\nhint: Did you mean --output?\n",
                 id="one-dash-output"),
    pytest.param(["a.txt", "-out"], "unrecognized arguments: -out\nhint: Did you mean --out?\n", id="one-dash-bare"),
    pytest.param(["a.txt", "-oa.md"], "unrecognized arguments: -oa.md" + SEE_HELP, id="joined-value"),
    pytest.param(["a.txt", "--links"], "unrecognized arguments: --links" + SEE_HELP, id="opposite-links"),
    pytest.param(["a.txt", "--no-article"], "unrecognized arguments: --no-article" + SEE_HELP, id="opposite-article"),
    pytest.param(["a.txt", "--noarticle"], "unrecognized arguments: --noarticle" + SEE_HELP, id="opposite-joined"),
    pytest.param(["a.txt", "--nolinks"], "unrecognized arguments: --nolinks\nhint: Did you mean --no-links?\n", id="same-side"),
    pytest.param(["a.txt", "--out", "-"], NO_DASH, id="out-dash"),
    pytest.param(["--url", "https://example.com/", "-o", "-"], NO_DASH, id="url-out-dash"),
    pytest.param(["a.txt", "--out", "new/"], "output name is not a file name: new/\n"
                 "hint: Use --out new/a.md\n", id="out-folder"),
    pytest.param(["a.txt", "--out="], "output name is not a file name: \nhint: Use --out a.md\n", id="out-empty"),
    pytest.param(["--url", "https://example.com/", "--out", "new/."], "output name is not a file name: new/.\n"
                 "hint: Use --out " + os.path.join("new/.", "page.md") + "\n", id="url-out-folder"),
    pytest.param(["a.txt", "--out", "new/B.DOCX"], "output name has the ending of an input format: new/B.DOCX\n"
                 "hint: Use --out new/B.md\n", id="out-document-name"),
    pytest.param(["a.txt", "--out", "b.docx. "], "output name has the ending of an input format: b.docx. \n"
                 "hint: Use --out b.md\n", id="out-document-name-on-windows"),
    pytest.param(["a.txt", "--out", "a.md", "-o", "b.md"], "--out was given 2 times\nhint: One Markdown file per run.\n",
                 id="two-outputs"),
    pytest.param(["a.txt", "--artifact", "inspection/report=-"], "output name is not a file name: -\n"
                 "hint: Use --artifact inspection/report=FILE\n", id="artifact-dash"),
    pytest.param(["a.txt", "--artifact", "inspection/report=new/"], "output name is not a file name: new/\n"
                 "hint: Use --artifact inspection/report=FILE\n", id="artifact-folder"),
    pytest.param(["a.txt", "--artifact", "inspection/report=b.pdf"], "output name has the ending of an input format: b.pdf\n"
                 "hint: Use --artifact inspection/report=b.pdf.bin\n", id="artifact-document-name"),
    pytest.param(["a.txt", "--artifact", "k=b.pdf."], "output name has the ending of an input format: b.pdf.\n"
                 "hint: Use --artifact k=b.pdf.bin\n", id="artifact-document-name-on-windows"),
    pytest.param(["a.txt", "--artifact", "report.json"], "malformed artifact assignment: report.json" + KEY_AND_FILE,
                 id="artifact-without-key"),
    pytest.param(["a.txt", "--artifact", "inspection/report="],
                 "malformed artifact assignment: inspection/report=" + KEY_AND_FILE, id="artifact-without-file"),
    pytest.param(["a.txt", "--artifact", "k=a.json", "--artifact", "k=b.json"],
                 "duplicate artifact key: k\nhint: Name each key once.\n", id="artifact-key-twice"),
    pytest.param(["--url", "https://example.com/", "--sheet", "Q"], LOCAL_FILES, id="url-sheet"),
    pytest.param(["--url", "https://example.com/", "--artifact", "k=a.json"], LOCAL_FILES, id="url-artifact"),
    pytest.param(["--url", "https://a.example/", "--url", "https://b.example/"], "--url was given 2 times\n"
                 "hint: One address per run. Run brewdoc once for each address.\n", id="two-addresses"),
    pytest.param(["a.txt", "--self-check"], "a document cannot be combined with --self-check\n", id="check-document"),
    pytest.param(["--self-check", "--out", "a.md"], "--out cannot be combined with --self-check\n", id="check-out"),
    pytest.param(["--self-check", "--sheet", "Q"], "--sheet cannot be combined with --self-check\n", id="check-sheet"),
    pytest.param(["--self-check", "--artifact", "inspection/report=a.json"],
                 "--artifact cannot be combined with --self-check\n", id="check-artifact"),
])
def test_wrong_options_exit_two_with_a_hint_before_any_work(tmp_path, monkeypatch, capsys, arguments, message):
    # GIVEN three documents, no colours and observable work boundaries
    monkeypatch.setenv("PYTHON_COLORS", "0")
    monkeypatch.chdir(tmp_path)
    names = ["a.txt", "b.txt", "c.txt"]
    for name in names:
        (tmp_path / name).write_bytes(b"text\n")
    calls = []
    monkeypatch.setattr(cli, "run", lambda *args, **options: calls.append("local"))
    monkeypatch.setattr(cli, "self_check", lambda: calls.append("self-check"))
    monkeypatch.setattr(htmlurl, "_run_url", lambda *args, **options: calls.append("url"))
    # WHEN the command line cannot be carried out
    with pytest.raises(SystemExit) as raised:
        cli.main(arguments)
    captured = capsys.readouterr()
    # THEN stderr names the mistake and the known fix, and nothing was read or written
    actual = (raised.value.code, captured.out, captured.err.partition("brewdoc: error: ")[2], calls,
              sorted(item.name for item in tmp_path.iterdir()))
    assert actual == (2, "", message, [], names), "a usage error must stop before any work"


@pytest.mark.parametrize(("name", "route", "unit_kind"), [
    pytest.param("docs", service.NO_ROUTE, "none", id="plain"),
    pytest.param("docs.pdf", service.ROUTES[".pdf"], "page", id="document-suffix"),
])
def test_folder_given_as_document_is_named_in_the_receipt(tmp_path, monkeypatch, capsys, name, route, unit_kind):
    # GIVEN a folder with one document inside
    monkeypatch.chdir(tmp_path)
    (tmp_path / name).mkdir()
    (tmp_path / name / "note.txt").write_bytes(b"note\n")
    # WHEN the folder is given as the document
    code = cli.main([name, "--out", "all.md"])
    captured = capsys.readouterr()
    # THEN the receipt says so and no output appears
    expected = refusal(name, route.name, unit_kind, "document is a folder: %s" % name,
                       "One file per run. Run brewdoc once for each file in the folder.", route.not_carried)
    assert (code, json.loads(captured.out), captured.err, [item.name for item in tmp_path.iterdir()]) == (
        1, expected, "", [name]), "a folder is not a missing file"


@pytest.mark.parametrize(("terminal", "name", "code", "error"), [
    pytest.param(True, "missing.txt", 1, "brewdoc: error: no such file: missing.txt\nhint: Check the name and the folder.\n",
                 id="terminal"),
    pytest.param(True, "\u0444\x1b[2J.txt", 1, "brewdoc: error: no such file: \u0444\\x1b[2J.txt\n"
                 "hint: Check the name and the folder.\n", id="control-codes"),
    pytest.param(True, "note.txt", 0, "", id="terminal-success"),
    pytest.param(False, "missing.txt", 1, "", id="captured"),
])
def test_only_a_refusal_on_a_terminal_adds_cause_and_hint_on_stderr(tmp_path, monkeypatch, capsys, terminal, name, code, error):
    # GIVEN one existing document and a stderr that is or is not a terminal
    monkeypatch.chdir(tmp_path)
    (tmp_path / "note.txt").write_bytes(b"note\n")
    receipt = json.dumps(brewdoc.run(name, "note.md")[1], sort_keys=True) + "\n"
    monkeypatch.setattr(sys.stderr, "isatty", lambda: terminal)
    # WHEN the CLI converts or refuses the named document
    actual = cli.main([name, "--out", "note.md"])
    captured = capsys.readouterr()
    # THEN stdout is only the receipt, and stderr is for people alone
    assert (actual, captured.out, captured.err) == (code, receipt, error), (
        "scripts must see an empty stderr, people the cause and the next step")


def text_file(data: bytes):
    """Build a file from bytes that no reader needs to understand."""
    return lambda path: path.write_bytes(data)


NAME_SHEETS = "Name each sheet once, exactly as in the file. Upper and lower case count."
NO_TEXT = "The document is empty or holds only images, drawings or hidden parts."
EMBEDDED = ("BrewDoc does not read the embedded documents in this file. Open it in Word, copy the text into a new document "
            "and convert that.")
OCR = "The pages are images. Run an OCR program first, then convert its PDF."
UNSUPPORTED = "unsupported suffix '%s' in %s: brewdoc reads " + service.SUFFIXES


@pytest.mark.parametrize(("name", "build", "options", "reason", "hint"), [
    pytest.param("reprot.txt", None, {}, "no such file: reprot.txt", "Did you mean report.txt?", id="mistyped"),
    pytest.param("REPORT.docx", None, {}, "no such file: REPORT.docx", "Did you mean report.txt?", id="other-ending"),
    pytest.param("letter.txt", None, {}, "no such file: letter.txt", "Check the name and the folder.", id="missing"),
    pytest.param("folder/lettr.docx", lambda path: path.with_name("letter.docx").write_bytes(b""), {},
                 "no such file: %s" % Path("folder/lettr.docx"), "Did you mean %s?" % Path("folder/letter.docx"),
                 id="mistyped-in-a-folder"),
    pytest.param("link.docx", lambda path: path.symlink_to("nowhere.docx"), {}, "no such file: link.docx",
                 "Check the name and the folder.", id="broken-link"),
    pytest.param("https://example.com/a.txt", None, {}, "no such file: %s" % Path("https://example.com/a.txt"),
                 "This is a web address. Put --url before it.", id="web-address"),
    pytest.param("-", None, {}, "no such file: -", "Standard input is not supported. Save the data to a file first.", id="stdin"),
    pytest.param("old.doc", text_file(b""), {}, UNSUPPORTED % (".doc", "old.doc"), "Save it as .docx first.", id="old-word"),
    pytest.param("a.CSV", text_file(b""), {}, UNSUPPORTED % (".csv", "a.CSV"), "It is plain text already and needs no conversion.",
                 id="plain-text"),
    pytest.param("a.xhtml", text_file(b""), {}, UNSUPPORTED % (".xhtml", "a.xhtml"), "Open it in a browser and save it as .html.",
                 id="xhtml"),
    pytest.param("scan", text_file(b"%PDF"), {}, UNSUPPORTED % ("", "scan"),
                 "Add its real type to the file name, for example scan.pdf.", id="no-ending"),
    pytest.param("password.docx", text_file(b"no zip"), {}, "document unreadable: password.docx: File is not a zip file",
                 "The file is damaged or has the wrong ending. Open it in its own program and save it again.", id="damaged"),
    pytest.param("latin.txt", text_file(b"\xcf"), {}, "text unreadable: latin.txt: 'utf-8' codec can't decode byte 0xcf in "
                 "position 0: unexpected end of data", "Save it as UTF-8 in a text editor.", id="not-utf-8"),
    pytest.param("scan.pdf", lambda path: pdf(path, ""), {}, "no text layer: 1 of 1 pages carry zero characters in scan.pdf - "
                 "this reader does no OCR", OCR, id="scan"),
    pytest.param("empty.txt", text_file(b"\xef\xbb\xbf \n"), {}, "no readable text: empty.txt", NO_TEXT, id="empty-text"),
    pytest.param("empty.docx", lambda path: docx(path, "<w:p/>"), {}, "no readable text: empty.docx", NO_TEXT, id="empty-word"),
    pytest.param("chunk.docx", lambda path: docx(path, "<w:altChunk/><w:p/>"), {}, "no readable text: chunk.docx", EMBEDDED,
                 id="embedded-text-word"),
    pytest.param("report.txt", None, {"sheets": ("A",)}, "--sheet works only with workbooks", "Leave out --sheet.", id="sheet"),
    pytest.param("report.txt", None, {"article": True}, "--article is an HTML-only option", "Leave out --article.", id="article"),
    pytest.param("report.txt", None, {"links": False}, "--no-links is an HTML-only option", "Leave out --no-links.", id="links"),
    pytest.param("book.xlsx", formula_book, {"sheets": ("calc",), "artifact_outputs": {"formula/sheet/000002": "calc.json"}},
                 "unknown sheet selection: calc; available sheets: Inputs, Calc, Empty", NAME_SHEETS, id="sheet-name-not-artifact"),
    pytest.param("report.txt", None, {"artifact_outputs": {"inspection": "a.json"}}, "unknown artifact key: inspection",
                 "The receipt lists the formula/ and vba/ keys. All others are in the report: "
                 "--artifact inspection/report=report.json", id="artifact-key"),
    pytest.param("report.txt", None, {"out": "report.txt"}, "Markdown output aliases the source: report.txt",
                 "This would replace the document. Choose another name.", id="output-is-source"),
    pytest.param("report.txt", None, {"out": "a.docx"}, "output name has the ending of an input format: a.docx",
                 "Use --out a.md", id="output-document-name"),
    pytest.param("report.txt", None, {"out": "a.html"}, "output name has the ending of an input format: a.html",
                 "Use --out a.md", id="output-web-page-name"),
    pytest.param("report.txt", None, {"artifact_outputs": {"inspection/report": "a.docx"}},
                 "output name has the ending of an input format: a.docx", "Use --artifact inspection/report=a.docx.bin",
                 id="artifact-document-name"),
    pytest.param("report.txt", None, {"out": "folder"}, "output target is not a regular file: folder",
                 "It is a folder. Use --out %s" % Path("folder/report.md"), id="output-folder"),
    pytest.param("report.txt", None, {"out": "a.md", "artifact_outputs": {"inspection/report": "a.md"}},
                 "Markdown and artifact outputs collide: a.md", "Give every output its own file.", id="output-twice"),
    pytest.param("report.txt", None, {"out": "a\0.md"}, "output name is not a file name: 'a\\x00.md'",
                 "Leave out the null character.", id="output-null-character"),
])
def test_every_refusal_names_one_cause_and_one_next_step(tmp_path, monkeypatch, name, build, options, reason, hint):
    # GIVEN a folder with one readable text file, one empty folder and the named document
    monkeypatch.chdir(tmp_path)
    (tmp_path / "report.txt").write_bytes(b"report\n")
    (tmp_path / "folder").mkdir()
    (build or (lambda path: None))(tmp_path / name)
    before = sorted(item.name for item in tmp_path.rglob("*"))
    # WHEN the request cannot be carried out
    code, receipt, markdown = brewdoc.run(name, **options)
    # THEN the receipt has the cause and the next step, and nothing was written
    assert (code, receipt["file_ok"], receipt["reason"], receipt["hint"], markdown,
            sorted(item.name for item in tmp_path.rglob("*"))) == (1, False, reason, hint, "", before), (
        "a refusal must tell what is wrong and what to do")


def picture_deck(path):
    """Write a presentation whose only content is one picture."""
    parts = base_parts([("rId1", "slides/one.xml", False)])
    parts["deck/slides/one.xml"] = slide(picture("rImage"))
    parts["deck/slides/_rels/one.xml.rels"] = relationships(relationship("rImage", "image", "../media/a.bin"))
    parts["deck/media/a.bin"] = b"pixels"
    return pptx(path, parts)


@pytest.mark.parametrize(("name", "build", "tables", "regions"), [
    pytest.param("heading.docx", lambda path: docx(path, HEADING % "Only heading"), 0, 0, id="heading"),
    pytest.param("cell.docx", lambda path: docx(
        path, "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>1</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"), 1, 0, id="table"),
    pytest.param("picture.pptx", picture_deck, 0, 1, id="picture"),
    pytest.param("book.xlsm", zero_sheet_book, 0, 0, id="workbook-without-cells"),
    pytest.param("mail.eml", text_file(b""), 0, 0, id="mail-without-text"),
])
def test_a_document_with_any_content_of_its_own_converts(tmp_path, name, build, tables, regions):
    # GIVEN a document without a paragraph of body text
    build(tmp_path / name)
    # WHEN it is converted
    code, receipt, _markdown = brewdoc.run(tmp_path / name)
    # THEN it succeeds
    assert (code, receipt["file_ok"], receipt["tables"], receipt["text_regions"]) == (0, True, tables, regions), (
        "headings, tables, pictures, sheets and mail headers are content")


def raising(error: Exception):
    """Return a function that fails with `error`."""
    def fail(*arguments, **options):
        raise error
    return fail


@pytest.mark.parametrize(("owner", "call"), [
    pytest.param(service.os, "stat", id="closed-folder"), pytest.param(Path, "open", id="closed-file")])
def test_a_document_closed_to_the_user_gives_a_receipt_instead_of_an_exception(tmp_path, monkeypatch, owner, call):
    # GIVEN a document whose folder or bytes the user may not read
    path = tmp_path / "a.docx"
    path.write_bytes(b"")
    # WHEN it is converted
    with monkeypatch.context() as patch:
        patch.setattr(owner, call, raising(PermissionError(13, "Permission denied", str(path))))
        result = brewdoc.run(path)
    # THEN the receipt names the path and the system's reason once
    expected = refusal("a.docx", "doc", "chapter", "cannot read: %s: Permission denied" % path,
                       "Check the path and its permissions.", service.ROUTES[".docx"].not_carried)
    assert result == (1, expected, ""), "a closed document must refuse, not raise"


def test_an_output_that_cannot_be_written_names_the_folder_and_not_the_stage(tmp_path, monkeypatch):
    # GIVEN a target folder that rejects new files
    path = tmp_path / "note.txt"
    path.write_bytes(b"note\n")
    monkeypatch.setattr(output, "open", raising(PermissionError(13, "Permission denied", ".brewdoc-stage-0")), raising=False)
    # WHEN the Markdown is written there
    code, receipt, _markdown = brewdoc.run(path, tmp_path / "note.md")
    # THEN cause and hint speak about the folder
    assert (code, receipt["reason"], receipt["hint"]) == (
        1, "output write failed: %s: Permission denied" % tmp_path.resolve(),
        "Check the permissions and the free space, or choose another folder."), "the random stage name helps nobody"


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="this user may open every folder")
def test_a_closed_output_folder_is_a_write_error_and_not_a_damaged_document(tmp_path):
    # GIVEN a readable document and an output folder that the user may not enter
    path, closed = tmp_path / "note.txt", tmp_path / "closed"
    path.write_bytes(b"note\n")
    closed.mkdir()
    closed.chmod(0)
    # WHEN the Markdown should go there
    code, receipt, _markdown = brewdoc.run(path, closed / "new" / "note.md")
    closed.chmod(0o700)
    # THEN the receipt names the folder, not the document
    assert (code, receipt["reason"], receipt["hint"], list(closed.iterdir())) == (
        1, "output write failed: %s: Permission denied" % (closed.resolve() / "new"),
        "Check the permissions and the free space, or choose another folder.", []), "the document is fine"


PROTECTED = "The file is protected. Convert a copy without protection."
DAMAGED = "The file is damaged or has the wrong ending. Open it in its own program and save it again."
SHEET_TOO_LARGE = "The sheet is too large or too complex. Split it, or choose other sheets with --sheet."


@pytest.mark.parametrize(("reason", "hint"), [
    pytest.param("document is password-protected: %s", PROTECTED, id="word"),
    pytest.param("spreadsheet unreadable: %s: Workbook is password protected", PROTECTED, id="workbook"),
    pytest.param("pdf unreadable: %s: PDFPasswordIncorrect", PROTECTED, id="pdf"),
    pytest.param("EPUB is protected by DRM or encryption: %s", PROTECTED, id="book"),
    pytest.param("EPUB malformed XML: %s: password-protected.xhtml: unsupported.png", DAMAGED, id="part-names"),
    pytest.param("EPUB member is missing: limit exceeded.xhtml", DAMAGED, id="part-limit"),
    pytest.param("EPUB member is missing: codec can't decode.xhtml", DAMAGED, id="part-codec"),
    pytest.param("EPUB member is missing: HTML requires CPython", DAMAGED, id="part-python"),
    pytest.param("EPUB member is missing: x: PDFPasswordIncorrect", DAMAGED, id="part-pdf"),
    pytest.param("cannot parse OOXML part ppt/unsupported.xml: syntax error", DAMAGED, id="part-before-colon"),
    pytest.param("multiple notes relationships in ppt/unsupported.xml", DAMAGED, id="part-without-colon"),
    pytest.param("worksheet relationship is missing for sheet limit exceeded", DAMAGED, id="sheet-relationship"),
    pytest.param("EPUB XInclude is unsupported: %s", "The file uses a feature that BrewDoc does not support. "
                 "Save it in another format.", id="unsupported"),
    pytest.param("EPUB members limit exceeded: %s", "The document is too large or too complex. Split it.", id="limit"),
    pytest.param("sheet 'Data' cannot be rendered completely: cells limit exceeded", SHEET_TOO_LARGE, id="sheet-limit"),
    pytest.param("sheet 'Q\n1' has a formula outside a row and without an address",
                 "The file is damaged or has the wrong ending. Open it in its own program and save it again.",
                 id="sheet-damaged"),
    pytest.param("sheet 'disk is encrypted' cannot be rendered completely: 9", SHEET_TOO_LARGE, id="sheet-protected"),
    pytest.param("sheet 'unsupported\ndevices' cannot be rendered completely: 9", SHEET_TOO_LARGE, id="sheet-feature"),
])
def test_the_hint_follows_the_words_of_the_reader_and_not_names_from_the_document(tmp_path, monkeypatch, reason, hint):
    # GIVEN a reader that refuses the document
    path = docx(tmp_path / "password.docx", HEADING % "Title")
    reason = reason.replace("%s", str(path))
    monkeypatch.setitem(service.ROUTES, ".docx", replace(
        service.ROUTES[".docx"], render=raising(brewdoc.BrewdocError(reason))))
    # WHEN it is converted
    code, receipt, _markdown = brewdoc.run(path)
    # THEN the next step fits the cause
    assert (code, receipt["reason"], receipt["hint"]) == (1, reason, hint), "a wrong next step wastes time"


def encrypt(path: Path, source: Path, only: str | None = None, method: int | None = None) -> Path:
    """Copy a package and mark its members as encrypted, as `zip -P` does; method 99 is AES."""
    data = bytearray(source.read_bytes())
    with zipfile.ZipFile(source) as package:
        members, entry = package.infolist(), package.start_dir
    for info in members:
        if only in (None, info.filename):
            for flags in (entry + 8, info.header_offset + 6):
                data[flags] |= 1
                struct.pack_into("<H", data, flags + 2, info.compress_type if method is None else method)
        entry += 46 + sum(struct.unpack_from("<3H", data, entry + 28))
    path.write_bytes(data)
    return path


@pytest.mark.parametrize(("source", "only", "method", "reason"), [
    pytest.param("docx/tika-testWORD.docx", None, None, "document is password-protected: %s", id="docx"),
    pytest.param("docx/tika-testWORD.docx", None, 99, "document is password-protected: %s", id="docx-aes"),
    pytest.param("docx/tika-testWORD.docx", "word/document.xml", None, "document is password-protected: %s",
                 id="docx-text-only"),
    pytest.param("pptx/python-pptx-test.pptx", None, None, "presentation is password-protected: %s", id="pptx"),
    pytest.param("xlsx/calamine-any_sheets.xlsx", None, None, "spreadsheet is password-protected: %s", id="xlsx"),
    pytest.param("xlsx/calamine-any_sheets.xlsx", "xl/worksheets/sheet1.xml", None,
                 "spreadsheet is password-protected: %s", id="xlsx-one-sheet"),
    pytest.param("xlsm/calamine-vba.xlsm", None, None, "spreadsheet is password-protected: %s", id="xlsm"),
    pytest.param("xlsm/calamine-vba.xlsm", "xl/vbaProject.bin", None,
                 "VBA project part is password-protected: xl/vbaProject.bin", id="xlsm-macros-only"),
    pytest.param("xlsb/calamine-issues.xlsb", None, None, "spreadsheet is password-protected: %s", id="xlsb"),
    pytest.param("xlsb/calamine-issues.xlsb", "xl/sharedStrings.bin", None, "spreadsheet is password-protected: %s",
                 id="xlsb-strings-only"),
    pytest.param("ods/calamine-any_sheets.ods", None, None, "spreadsheet is password-protected: %s", id="ods"),
    pytest.param("odt/tika-testODTStyles2.odt", None, None, "ODF is password-protected: %s", id="odt"),
    pytest.param("odp/docling-odf_presentation_01.odp", None, None, "ODF is password-protected: %s", id="odp"),
    pytest.param("epub/epubcheck-minimal.epub", None, None, "EPUB is password-protected: mimetype", id="epub"),
])
def test_an_encrypted_package_is_refused_as_protected_and_not_as_damaged(tmp_path, capsys, source, only, method, reason):
    # GIVEN a package with every member, or one that its reader needs, encrypted
    source = Path(__file__).parent / "fixtures" / source
    path = encrypt(tmp_path / ("copy" + source.suffix), source, only, method)
    # WHEN the command and the function convert it
    command = cli.main([str(path)]), json.loads(capsys.readouterr().out)
    results = [(code, receipt["reason"], receipt["hint"]) for code, receipt in (command, brewdoc.run(path)[:2])]
    # THEN both name the protection and the way out
    assert results == [(1, reason.replace("%s", str(path)), PROTECTED)] * 2, (
        "saving a protected file again does not help")


def test_a_missing_library_blames_the_installation_and_not_the_document(tmp_path, monkeypatch):
    # GIVEN a PDF route whose library cannot be imported
    path = pdf(tmp_path / "a.pdf", "")
    monkeypatch.setitem(service.ROUTES, ".pdf", replace(
        service.ROUTES[".pdf"], render=raising(ModuleNotFoundError("No module named 'pdfminer'"))))
    # WHEN the document is converted
    code, receipt, _markdown = brewdoc.run(path)
    # THEN the installation is named
    assert (code, receipt["reason"], receipt["hint"]) == (
        1, "BrewDoc installation is incomplete: No module named 'pdfminer'", "Reinstall BrewDoc."), (
        "a broken installation must not look like a damaged file")


def test_a_reader_that_cannot_load_refuses_only_its_own_format(tmp_path, monkeypatch):
    # GIVEN a workbook reader that cannot be imported, a workbook and a text
    monkeypatch.setitem(service.ROUTES, ".xlsx", "sheets.ROUTE")
    monkeypatch.setitem(sys.modules, "brewdoc.sheets", None)
    workbook, text = tmp_path / "a.xlsx", tmp_path / "a.txt"
    zones_book(workbook)
    text.write_text("words", encoding="utf-8")
    # WHEN both are converted
    results = [(code, line["route"], line["reason"], line.get("hint"))
               for code, line, _markdown in map(brewdoc.run, (workbook, text))]
    # THEN the workbook names the installation and the text converts
    assert results == [
        (1, "none", "BrewDoc installation is incomplete: import of brewdoc.sheets halted; None in sys.modules",
         "Reinstall BrewDoc."),
        (0, "text", "text passed through without normalization", None)], "one broken library must not stop every format"


def test_the_receipt_lists_useful_artifacts_and_counts_all(tmp_path):
    # GIVEN a workbook with formulas on two sheets and the full lists of both artifact functions
    path = formula_book(tmp_path / "book.xlsx")
    source = brewdoc.list_document_artifacts(path)
    formulas = brewdoc.list_book_artifacts(path)
    extra, saved = source[1].key, tmp_path / "extra.bin"
    # WHEN one other artifact is requested by its key
    code, receipt, _markdown = brewdoc.run(path, artifact_outputs={extra: saved})
    # THEN the receipt lists formulas, the report and the requested item, and counts the rest
    listed = [(item["key"], item["out"]) for item in receipt["artifacts"]]
    assert (code, listed, receipt["artifacts_total"], saved.read_bytes()) == (
        0, [*((item.key, None) for item in formulas), ("inspection/report", None), (extra, str(saved))],
        len(formulas) + len(source), brewdoc.read_document_artifact(path, extra)), (
        "a receipt must stay short without hiding how much there is")


def test_missing_stdout_ends_with_exit_one_and_no_traceback(tmp_path, monkeypatch, capsys):
    # GIVEN a convertible document and a process that was started without stdout
    (tmp_path / "note.txt").write_bytes(b"note\n")
    monkeypatch.setattr(sys, "stdout", None)
    # WHEN the Markdown has nowhere to go
    code = cli.main([str(tmp_path / "note.txt")])
    # THEN the run fails quietly
    assert (code, capsys.readouterr().err) == (1, ""), "undelivered Markdown is a failure, not a crash"


@pytest.mark.parametrize(("out", "hint"), [
    pytest.param("folder", "It is a folder. Use --out %s" % Path("folder/page.md"), id="folder"),
    pytest.param("a.docx", "Use --out a.md", id="document-name"),
    pytest.param("", "Use --out page.md", id="empty"),
])
def test_output_hints_for_a_web_page_never_show_its_temporary_file_name(tmp_path, monkeypatch, out, hint):
    # GIVEN a downloaded page in a temporary file and an output name that cannot be used
    monkeypatch.chdir(tmp_path)
    (tmp_path / "url-0123456789abcdef.txt").write_bytes(b"text\n")
    (tmp_path / "folder").mkdir()
    # WHEN the URL route converts it
    code, receipt, _markdown = brewdoc.run("url-0123456789abcdef.txt", out, _inspection_source={"snapshot": {}})
    # THEN the suggestion has a neutral name
    assert (code, receipt["hint"]) == (1, hint), "a temporary name means nothing to the caller"
