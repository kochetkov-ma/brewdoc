import json
import os
import shlex
import subprocess
import sys

import pytest

import brewdoc
from brewdoc import cli, htmlurl, service
from brewdoc.common import new_tally

ONE_FILE = ("\nhint: One file per run. Quote names with spaces, repeat --sheet for each sheet, "
            "save with --out FILE.md.\n")
NO_DASH = "--out - is not supported\nhint: Leave out --out to print the Markdown on stdout after the receipt line.\n"
SEE_HELP = "\nhint: Run brewdoc --help\n"


def help_text(monkeypatch, capsys) -> str:
    """Return `brewdoc --help` as an 80-column terminal without colours shows it."""
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("PYTHON_COLORS", "0")
    with pytest.raises(SystemExit) as raised:
        cli.main(["--help"])
    assert raised.value.code == 0, "--help must succeed"
    return capsys.readouterr().out


def refusal(source: str, route: str, unit_kind: str, reason: str, not_carried=()) -> dict:
    """Return the complete receipt of a document refused before it was opened."""
    return {"file_ok": False, "route": route, "reason": reason, "source": source, "out": None,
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
        {"document": "report.pdf", "out": "report.md"},
        {"document": "report.pdf", "body_only": True, "out": "report.md"},
        {"document": "book.xlsx", "sheet": ["Q1", "Q2"], "out": "q.md"},
        {"document": "page.html", "article": True, "out": "page.md"},
        {"url": ["https://example.com/"], "out": "page.md"},
        {"document": "a.docx", "out": "a.md", "artifact": ["inspection/report=a.json"]},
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
    pytest.param(["a.txt", "--out", "new/"], "--out needs a file name, not a folder: new/\n"
                 "hint: Use --out new/a.md\n", id="out-folder"),
    pytest.param(["--url", "https://example.com/", "--out", "new/."], "--out needs a file name, not a folder: new/.\n"
                 "hint: Use --out " + os.path.join("new/.", "page.md") + "\n", id="url-out-folder"),
    pytest.param(["a.txt", "--out", "new/B.DOCX"], "--out writes Markdown, not a .docx file: new/B.DOCX\n"
                 "hint: Use --out new/B.md\n", id="out-document-name"),
    pytest.param(["a.txt", "--artifact", "inspection/report=-"], "--artifact needs a file name: inspection/report=-\n"
                 "hint: Use --artifact inspection/report=FILE\n", id="artifact-dash"),
    pytest.param(["a.txt", "--artifact", "inspection/report=new/"], "--artifact needs a file name: inspection/report=new/\n"
                 "hint: Use --artifact inspection/report=FILE\n", id="artifact-folder"),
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
    reason = "document is a folder: %s; convert one file per run" % name
    assert (code, json.loads(captured.out), captured.err, [item.name for item in tmp_path.iterdir()]) == (
        1, refusal(name, route.name, unit_kind, reason, route.not_carried), "", [name]), "a folder is not a missing file"


@pytest.mark.parametrize(("terminal", "name", "code", "error"), [
    pytest.param(True, "missing.txt", 1, "brewdoc: error: no such file: missing.txt\n", id="terminal"),
    pytest.param(True, "\u0444\x1b[2J.txt", 1, "brewdoc: error: no such file: \u0444\\x1b[2J.txt\n", id="control-codes"),
    pytest.param(True, "note.txt", 0, "", id="terminal-success"),
    pytest.param(False, "missing.txt", 1, "", id="captured"),
])
def test_only_a_refusal_on_a_terminal_adds_one_line_on_stderr(tmp_path, monkeypatch, capsys, terminal, name, code, error):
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
        "scripts must see an empty stderr, people one safe line")


def test_missing_stdout_ends_with_exit_one_and_no_traceback(tmp_path, monkeypatch, capsys):
    # GIVEN a convertible document and a process that was started without stdout
    (tmp_path / "note.txt").write_bytes(b"note\n")
    monkeypatch.setattr(sys, "stdout", None)
    # WHEN the Markdown has nowhere to go
    code = cli.main([str(tmp_path / "note.txt")])
    # THEN the run fails quietly
    assert (code, capsys.readouterr().err) == (1, ""), "undelivered Markdown is a failure, not a crash"
