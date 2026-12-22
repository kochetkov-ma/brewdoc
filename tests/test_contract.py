import ast
import copy
import hashlib
import html
import importlib.metadata
import inspect
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from inspection_contract import rendering_bytes, rendering_result

import brewdoc
from brewdoc import common, selfcheck, service
from brewdoc.cli import main
from brewdoc.docx import ROUTE as DOC_ROUTE

from test_fixtures import FIXTURES, HTML_SUPPORTED, RECEIPTS, SUPPORTED, fixture_files, sources_rows

CLI_USAGE = """usage: brewdoc FILE [--out FILE.md] [options]
       brewdoc --url URL [--out FILE.md] [options]
       brewdoc --self-check | --version | --help"""
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"
HEADING = '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>%s</w:t></w:r></w:p>'
CELL = "<w:tc>%s<w:p><w:r><w:t>%s</w:t></w:r></w:p></w:tc>"
GROWTH_REGULATORS = (
    HEADING % "Growth regulators"
    + "<w:p><w:r><w:t>first line</w:t><w:br/><w:t>second line</w:t></w:r>"
    "<w:del><w:r><w:delText>struck out</w:delText></w:r></w:del></w:p><w:tbl><w:tr>"
    + CELL % ('<w:tcPr><w:gridSpan w:val="3"/></w:tcPr>', "Dose table") + "</w:tr>"
    + "".join("<w:tr>%s</w:tr>" % "".join(CELL % ("", text) for text in row)
              for row in (("Product", "Dose", "BBCH"), ("Moddus", "0.4", "31")))
    + "</w:tbl>"
)
# Characters this platform refuses inside a filename: Windows bans all nine, POSIX only the separator.
RESERVED_FILENAME_CHARS = '<>:"/\\|?*' if os.name == "nt" else "/"
PDF_NOT_CARRIED = ["images, figures and the text drawn inside them",
                   "a table that spans a page break",
                   "text rotated out of the horizontal reading order"]
PDF_OMISSIONS = "\n".join("- " + item for item in PDF_NOT_CARRIED)
NOT_APPLICABLE = {"formula": "not applicable", "formula_count": "not applicable",
                  "vba": "not applicable", "vba_count": "not applicable"}
ONE_PAGE = dict(NOT_APPLICABLE, route="pdf", unit="page", count=1, keys="page/000001", pages=1,
                sheets=0, chapters=0, tables=0, text_regions=1, omissions=PDF_OMISSIONS,
                contents="- [Page 1](#brewdoc-page-000001)")
HELLO = '<a id="brewdoc-page-000001"></a>\n## Page 1\n\nhello\n'
SCHEMA_TWO = """# "{name}"

<a id="brewdoc-metadata"></a>
## Metadata

| Field | Value |
| --- | --- |
| Markdown schema | brewdoc.markdown/2 |
| Source name | "{name}" |
| Source suffix | {suffix} |
| Source bytes | {source_bytes} |
| Source SHA-256 | {source_sha256} |
| Route | {route} |
| Unit kind | {unit} |
| Source unit count | {count} |
| Rendered unit count | {count} |
| Ordered selection keys | {keys} |
| Rendered body bytes | {body_bytes} |
| Rendered body SHA-256 | {body_sha256} |
| Pages | {pages} |
| Sheets | {sheets} |
| Chapters | {chapters} |
| Tables | {tables} |
| Text regions | {text_regions} |
| Column splits | 0 |
| Broken ligature words | 0 |
| Dropped control chars | 0 |
| Dropped soft hyphens | 0 |
| Dropped nbsp | 0 |
| Dropped pua glyphs | 0 |
| Dropped cid survivors | 0 |
| Dropped ligatures | 0 |
| Dropped running heads | 0 |
| Dropped page numbers | 0 |
| Dropped non ascii replaced | 0 |
| Formula capability | {formula} |
| Selected formula count | {formula_count} |
| VBA project capability | {vba} |
| VBA project count | {vba_count} |
| VBA source module capability | {vba} |
| VBA source module count | {vba_count} |

## Artifacts

None.

## Known omissions

{omissions}

<a id="brewdoc-contents"></a>
## Contents

{contents}

{body}"""


def schema_two(path: Path, body: str, **fields) -> str:
    """Return the whole expected schema 2 document for `path` around route `body`."""
    source, rendered = path.read_bytes(), body.encode("utf-8" if fields["route"] == "doc" else "ascii")
    return SCHEMA_TWO.format(
        **fields, body=body, source_bytes=len(source), body_bytes=len(rendered),
        source_sha256=hashlib.sha256(source).hexdigest(),
        body_sha256=hashlib.sha256(rendered).hexdigest())


def inspection_receipt(path: Path) -> dict:
    """Expected additive service evidence, bound to the independent inspection API."""
    report, references = brewdoc.inspect_document(path), brewdoc.list_document_artifacts(path)
    statuses = ("complete", "partial", "unavailable", "not_applicable")
    return {
        "inspection": {"schema": "brewdoc.inspection/1", "artifact": "inspection/report",
                       "not_carried_scope": "readable_projection",
                       "supplement_scope": "original_source_findings",
                       "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                       "source": report["source"], "documents": len(report["documents"]),
                       "components": len(report["components"]), "findings": len(report["findings"]),
                       "coverage": {status: sum(row["status"] == status for row in report["coverage"])
                                    for status in statuses}},
        "artifacts": [references[0].to_dict()], "artifacts_total": len(references),
    }


def zero_tally() -> dict:
    """Return a fresh render tally with every count at zero."""
    return {"pages": 0, "sheets": 0, "chapters": 0, "slides": 0, "tables": 0,
            "text_regions": 0, "columns_split": 0, "broken_ligature_words": 0, "dropped": {
                "control_chars": 0, "soft_hyphens": 0, "nbsp": 0, "pua_glyphs": 0,
                "cid_survivors": 0, "ligatures": 0, "running_heads": 0, "page_numbers": 0,
                "non_ascii_replaced": 0}}


def nonzero_tally() -> dict:
    """Give every counter a distinct starting value to expose accidental resets."""
    return {"pages": 1, "sheets": 2, "chapters": 3, "slides": 4, "tables": 5,
            "text_regions": 6, "columns_split": 7, "broken_ligature_words": 8, "dropped": {
                "control_chars": 9, "soft_hyphens": 10, "nbsp": 11, "pua_glyphs": 12,
                "cid_survivors": 13, "ligatures": 14, "running_heads": 15, "page_numbers": 16,
                "non_ascii_replaced": 17}}


def text_op(x: int, y: int, text: str) -> str:
    """Return one 10 pt text-showing operator at (x, y)."""
    return "BT /F1 10 Tf 1 0 0 1 %s %s Tm (%s) Tj ET\n" % (x, y, text)


def pdf(path: Path, *pages: str) -> Path:
    """Write a synthetic PDF with one content stream per page."""
    path.write_bytes(selfcheck.synthetic_pdf(list(pages)))
    return path


def three_page_pdf(path: Path) -> Path:
    """Write a manual with a title, captioned table, two-column prose and a page number."""
    rows = (("Zone", "Area", "Yield"), ("North", "12.5", "4.10"), ("South", "9.0", "3.75"))
    table = text_op(80, 700, "Table 1. Yield by zone.") + "".join(
        text_op(x, 685 - 15 * index, cell)
        for index, row in enumerate(rows) for x, cell in zip((80, 200, 320), row))
    columns = "".join(text_op(60, 600 - 12 * line, "left column line %d of the body text here" % line)
                      + text_op(330, 600 - 12 * line, "right column line %d of the body text" % line)
                      for line in range(12))
    return pdf(path, *(text_op(72, 760, "Seasonal Operations Manual") + table + columns
                       + text_op(300, 40, page) for page in "123"))


def docx(path: Path, body: str, main: str = "word/document.xml") -> Path:
    """Write a bare DOCX package whose main part is `main` and document body is `body`."""
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("_rels/.rels", '<Relationships xmlns="%s"><Relationship Id="rId1" '
                         'Type="%s/officeDocument" Target="%s"/></Relationships>'
                         % (PACKAGE, OFFICE, main))
        package.writestr(main,
                         '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://'
                         'schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>%s'
                         "</w:body></w:document>" % body)
    return path


def zones_book(path: Path) -> Path:
    """Write a one-sheet XLSX with text, numbers, a date-styled serial and an absent cell."""
    text = '<c r="%s" t="inlineStr"><is><t>%s</t></is></c>'
    rows = (text % ("A1", "Zone") + text % ("B1", "Area") + text % ("C1", "Sown"),
            text % ("A2", "North") + '<c r="B2"><v>12.5</v></c><c r="C2" s="1"><v>46221</v></c>',
            text % ("A3", "South") + '<c r="B3"><v>9.0</v></c>')
    relationship = '<Relationship Id="%s" Type="' + OFFICE + '/%s" Target="%s"/>'
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("_rels/.rels", '<Relationships xmlns="%s">%s</Relationships>' % (
            PACKAGE, relationship % ("rId1", "officeDocument", "xl/workbook.xml")))
        package.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="%s">%s%s'
                         "</Relationships>" % (
                             PACKAGE, relationship % ("rId1", "worksheet", "worksheets/sheet1.xml"),
                             relationship % ("rId2", "styles", "styles.xml")))
        package.writestr("xl/workbook.xml",
                         '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/'
                         'main" xmlns:r="%s"><sheets><sheet name="Zones" sheetId="1" r:id="rId1"/>'
                         "</sheets></workbook>" % OFFICE)
        package.writestr("xl/styles.xml",
                         '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/'
                         'main"><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14" '
                         'applyNumberFormat="1"/></cellXfs></styleSheet>')
        package.writestr("xl/worksheets/sheet1.xml",
                         '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/'
                         'main"><sheetData>%s</sheetData></worksheet>' % "".join(
                             '<row r="%d">%s</row>' % item for item in enumerate(rows, 1)))
    return path


def rezipped(path: Path, data: bytes, old: str, new: str) -> Path:
    """Write ZIP `data` to `path` with `old` replaced by `new` inside every member."""
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(path, "w") as package:
        for name in source.namelist():
            package.writestr(name, source.read(name).replace(old.encode(), new.encode()))
    return path


# Source text holding entity-shaped runs; ENTITY_SAFE is its one-pass body form on every route.
ENTITY_TEXT = "AT&T &amp; &copy; &#45; &#x2d; <b> a > b"
ENTITY_SAFE = "AT&T &amp;amp; &amp;copy; &amp;#45; &amp;#x2d; &lt;b> a > b"
ENTITY_XML = html.escape(ENTITY_TEXT, quote=False)


def test_public_api_is_exactly_the_package_exports():
    # GIVEN the package root
    # WHEN its declared exports are read
    exports = brewdoc.__all__
    # THEN they are the documented public surface, in order
    assert exports == [
        "ArtifactRef", "BrewdocError", "CellFormula", "FormulaArtifact", "__version__",
        "inspect_document", "list_book_artifacts", "list_document_artifacts", "read_book_artifact",
        "read_document_artifact", "read_formulas", "render_book",
        "render_doc", "render_epub", "render_html", "render_pdf", "render_presentation", "run",
        "self_check",
    ], "the public API must change only by a deliberate edit of brewdoc.__all__"


def test_the_package_root_offers_its_names_and_modules_before_any_reader_is_loaded():
    # GIVEN a fresh interpreter that imports only the package root
    code = """import json, sys, brewdoc
from unittest import mock
loaded = [name for name in sys.modules if name.startswith("brewdoc.")]
listed = [name for name in dir(brewdoc) if not name.startswith("__")]
with mock.patch("brewdoc.service.run", return_value="mocked"):
    results = [brewdoc.run("missing.pdf")]
results.append(brewdoc.run("missing.pdf")[0])
missing = [name for name in brewdoc.__all__ if getattr(brewdoc, name, None) is None]
unknown = [hasattr(brewdoc, name) for name in ("render_unknown", "service.run", "a.b")]
print(json.dumps([loaded, listed, results, brewdoc.service.ROUTES[".eml"].name, missing, unknown]))"""
    names = set(brewdoc.__all__) - {"__version__"}
    readers = {route.render.__module__.removeprefix("brewdoc.") for route in service.ROUTES.values()}
    # WHEN it asks for every public name, a submodule, unknown names and a function that a test replaces for a moment
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    # THEN each one is found on first use, the replacement ends and only the unknown names are missing
    assert (proc.stderr, json.loads(proc.stdout)) == ("", [
        [], sorted(names | readers | {"common", "inspection", "output", "selfcheck", "service"}), ["mocked", 1],
        "eml", [], [False, False, False]]), "callers must not notice when a module loads"


def test_type_checkers_read_the_same_public_names_as_the_loader():
    # GIVEN the imports in the package root that only type checkers and PyInstaller follow
    tree = ast.parse(Path(brewdoc.__file__).read_text(encoding="utf-8"))
    typed = {alias.name: node.module.removeprefix("brewdoc.") for node in ast.walk(tree)
             if isinstance(node, ast.ImportFrom) and node.module.startswith("brewdoc.") for alias in node.names}
    # WHEN they are compared with the table of the loader and the declared exports
    names = set(brewdoc.__all__) - {"__version__"}
    # THEN a public name can be neither untyped nor unknown at run time
    assert (typed, set(typed)) == (brewdoc._MODULES, names), "add a public name in all three places"


LOADED_MODULES = """import contextlib, io, json, sys
from brewdoc.cli import main
with (contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()),
      contextlib.suppress(SystemExit)):
    main(sys.argv[1:])
print(json.dumps(list(sys.modules)))"""


@pytest.mark.parametrize("argument,expected", [
    ("--version", ""),
    ("--help", ""),
    ("pdf/us-patent-223898-scan.pdf", "pdf _inspection_pdf _vendor.pdfplumber"),
    ("docx/libreoffice-negative-cell-margin-twips.docx", "docx _inspection_package"),
    ("pptx/poi-table_test.pptx", "pptx _inspection_package"),
    ("xlsx/calamine-date.xlsx", "sheets _inspection_package _inspection_workbook python_calamine"),
    ("xls/calamine-date.xls", "sheets _inspection_workbook python_calamine"),
    ("html/mdn-first-form-styled.html", "htmltext _inspection_html selectolax"),
    ("epub/epubcheck-minimal.epub", "epub _inspection_package _inspection_html selectolax"),
    ("eml/tika-testRFC822_dkim.eml", "eml _inspection_mail _inspection_html selectolax"),
    ("txt/nasa-giss-global-temperature-index.txt", "text _inspection_html selectolax"),
    ("odt/tika-testODTStyles2.odt", "odf _inspection_package"),
])
def test_a_run_loads_only_the_readers_of_its_own_format(argument, expected):
    # GIVEN every reader and native library, except a parser that this Python cannot load
    readers = {route.render.__module__.removeprefix("brewdoc.") for route in service.ROUTES.values()}
    watched = readers | {"_inspection_pdf", "_inspection_package", "_inspection_workbook", "_inspection_html",
                         "_inspection_mail", "selfcheck", "htmlurl", "_vendor.pdfplumber", "python_calamine"}
    watched |= {"selectolax"} if HTML_SUPPORTED else set()
    fixture = str(FIXTURES / argument) if "/" in argument else argument
    # WHEN a fresh interpreter runs one command
    proc = subprocess.run([sys.executable, "-c", LOADED_MODULES, fixture], capture_output=True, text=True, timeout=300)
    # THEN no reader of another format costs time or can stop the run
    loaded = {name.removeprefix("brewdoc.") for name in json.loads(proc.stdout)}
    assert loaded & watched == set(expected.split()) & watched, "a foreign reader slows every run of this format"


@pytest.mark.parametrize("anchors,invalid", [
    (("brewdoc-chapter-000001-fragment-000000",), "brewdoc-chapter-000001-fragment-000000"),
    (("brewdoc-chapter-000000-fragment-000001",), "brewdoc-chapter-000000-fragment-000001"),
    (("brewdoc-chapter-000002-fragment-000001",), "brewdoc-chapter-000002-fragment-000001"),
    (("source-forged-anchor",), "source-forged-anchor"),
    (("brewdoc-chapter-000001-fragment-000001", "brewdoc-chapter-000001-fragment-000001"),
     "brewdoc-chapter-000001-fragment-000001"),
], ids=["zero-fragment", "zero-chapter", "wrong-chapter", "source-forged", "duplicate"])
def test_generated_fragment_anchors_reject_invalid_or_duplicate_identity(tmp_path, anchors, invalid):
    # GIVEN an explicitly generated anchor block with invalid chapter or fragment identity
    path = tmp_path / "sample.epub"
    path.write_bytes(b"synthetic source identity")
    blocks = [("anchor", anchor) for anchor in anchors]
    assert path.read_bytes() == b"synthetic source identity", "assembly needs a stable source hash input"
    # WHEN common assembly validates the generated fragments belonging to chapter one
    with pytest.raises(brewdoc.BrewdocError) as raised:
        common._assemble(path, "epub", "chapter", 1, [(1, "One", blocks)], zero_tally(),
                         not_carried=(), preserve_unicode=True)
    # THEN zero ordinals, another unit, source-forged names and duplicate anchors are refused
    assert str(raised.value) == "invalid or duplicate generated fragment anchor: %r" % invalid, (
        "generated anchors must have positive current-unit identity and be unique")


class UnreachableTableCell:
    """Fail if assembly consumes a cell after an earlier payload exceeds its remaining budget."""

    def __str__(self):
        raise AssertionError("the exhausted output budget must stop before this later table cell")


def test_cumulative_markdown_budget_stops_before_consuming_a_later_table_cell(tmp_path):
    # GIVEN a first chapter using output space and a later table with an unreachable cell
    path = tmp_path / "sample.epub"
    path.write_bytes(b"synthetic source identity")
    table = [["Header" * 20, UnreachableTableCell()], ["body", "safe"]]
    units = [(1, "One", [("text", ["body " * 20])]), (2, "Two", [("table", table)])]
    assert len(table[0][0]) == 120, "the first table cell must exceed the remaining body budget"
    # WHEN table rendering consumes the remaining part of a small cumulative Markdown budget
    with pytest.raises(brewdoc.BrewdocError) as raised:
        common._assemble(path, "epub", "chapter", 2, units, zero_tally(), not_carried=(),
                         preserve_unicode=True, max_markdown_bytes=256)
    # THEN refusal precedes consumption of later cells rather than only checking the final join
    assert re.sub(r"\AMarkdown byte limit exceeded: maximum [0-9]+\Z", "LIMIT", str(raised.value)) == (
        "LIMIT"
    ), "cumulative output growth must refuse at the table boundary before later-cell expansion"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("run", (("path", inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.empty),
                 ("out", inspect.Parameter.POSITIONAL_OR_KEYWORD, None),
                 ("sheets", inspect.Parameter.KEYWORD_ONLY, None),
                 ("artifact_outputs", inspect.Parameter.KEYWORD_ONLY, None),
                 ("article", inspect.Parameter.KEYWORD_ONLY, False),
                 ("body_only", inspect.Parameter.KEYWORD_ONLY, False),
                 ("links", inspect.Parameter.KEYWORD_ONLY, True),
                 ("_inspection_source", inspect.Parameter.KEYWORD_ONLY, None))),
        ("render_html", (("path", inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.empty),
                         ("article", inspect.Parameter.KEYWORD_ONLY, False),
                         ("links", inspect.Parameter.KEYWORD_ONLY, True))),
        *((name, (("path", inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.empty),))
          for name in ("render_pdf", "render_doc", "render_presentation", "render_epub",
                       "inspect_document", "list_document_artifacts")),
        *((name, (("path", inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.empty),
                  ("sheets", inspect.Parameter.KEYWORD_ONLY, None)))
          for name in ("render_book", "list_book_artifacts", "read_formulas")),
        ("read_book_artifact", (
            ("path", inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.empty),
            ("key", inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.empty),
            ("sheets", inspect.Parameter.KEYWORD_ONLY, None))),
        ("read_document_artifact", (
            ("path", inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.empty),
            ("key", inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.empty))),
        ("self_check", ()),
    ],
)
def test_public_functions_preserve_positional_and_keyword_call_contracts(name, expected):
    # GIVEN an exported callable whose parameter names, kinds and defaults are public
    function = getattr(brewdoc, name)
    assert name in brewdoc.__all__, "the compatibility check must cover a declared export"
    # WHEN its Python call signature is inspected
    parameters = tuple((item.name, item.kind, item.default)
                       for item in inspect.signature(function).parameters.values())
    # THEN positional callers and optional keyword arguments retain their exact contract
    assert parameters == expected, "public parameter kinds and defaults must remain compatible"


@pytest.mark.skipif(not HTML_SUPPORTED, reason="HTML requires CPython 3.12-3.15")
def test_public_html_wrapper_and_uppercase_suffix_keep_exact_utf8_output(tmp_path):
    # GIVEN a synthetic Unicode source under an uppercase registered suffix
    path, out = tmp_path / "document.HTML", tmp_path / "document.md"
    path.write_bytes('<p>café 東京</p>'.encode("utf-8"))
    assert out.exists() is False, "the API equivalence destination must start absent"
    # WHEN the public wrapper and generic service render the same source
    api_markdown, tally = brewdoc.render_html(path)
    rc, line, markdown = rendering_result(brewdoc.run(path, out), out)
    # THEN the wrapper, route, exact tally and output bytes describe the same Unicode chapter
    assert (rc, line["route"], line["unit_kind"], line["units"], tally,
            selfcheck.chapter_lines(api_markdown, "Untitled"), markdown, rendering_bytes(out.read_bytes())) == (
        0, "html", "chapter", 1, {**zero_tally(), "chapters": 1, "text_regions": 1},
        ["café 東京"], api_markdown, api_markdown.encode("utf-8"),
    ), "render_html must share the registered case-insensitive route and lossless file output"


def test_the_route_table_finds_every_suffix_that_a_record_claims():
    # GIVEN the live route table, which names the module of each record
    table = service.ROUTES
    # WHEN every record is loaded and lists its own suffixes
    claimed = [(suffix, route.name) for route in dict.fromkeys(table.values()) for suffix in route.suffixes]
    # THEN no suffix is lost, claimed twice or answered by another record
    assert claimed == [(suffix, route.name) for suffix, route in table.items()], (
        "a new suffix belongs to its record and to the table")


def test_each_route_names_only_options_that_its_renderer_accepts():
    # GIVEN the options on every live route record
    declared = {route.name: route.options for route in service.ROUTES.values()}
    # WHEN they are compared with the signature of the renderer
    accepted = {route.name: tuple(name for name in route.options if name in inspect.signature(route.render).parameters)
                for route in service.ROUTES.values()}
    # THEN every option can be passed on, and only web pages and workbooks have public ones
    public = {name: options for name, options in declared.items() if any(not item.startswith("_") for item in options)}
    assert (accepted, public) == (declared, {
        "html": ("article", "links"), "sheet": ("sheets", "_zip_budget")}), (
        "a wrong option on a record would refuse or crash a conversion")


def test_every_supported_suffix_has_a_fixture_a_receipt_row_and_a_provenance_row():
    # GIVEN the supported suffixes taken from the live route table and the fixture listing
    fixtures = fixture_files(SUPPORTED)
    # WHEN the listing is reduced to covered suffixes, receipt rows and provenance rows
    covered = {Path(rel).suffix.lower() for rel in fixtures}
    documented = sorted({row["path"] for row in sources_rows()}.intersection(fixtures))
    # THEN all three cover exactly the supported formats; .htm is only another name of .html
    assert (covered, sorted(RECEIPTS), documented) == (set(SUPPORTED) - {".htm"}, fixtures, fixtures), (
        "every suffix in service.ROUTES needs a corpus fixture, a receipts.json row and a"
        " SOURCES.md row; add them with the route, not after it"
    )


def test_version_matches_package_metadata():
    # GIVEN the installed distribution metadata
    expected = importlib.metadata.version("brewdoc")
    # WHEN the package version is read
    # THEN both name one release
    assert brewdoc.__version__ == expected, "version drifted from pyproject"


def test_the_cli_self_check_prints_the_api_verdict_and_both_are_green(capsys):
    # GIVEN the in-process self-check result and its printed verdict
    code = brewdoc.self_check()
    verdict = capsys.readouterr().out
    # WHEN the package self-check runs in a fresh interpreter
    proc = subprocess.run([sys.executable, "-m", "brewdoc.cli", "--self-check"],
                          capture_output=True, text=True, timeout=300)
    # THEN both exit 0 and the CLI prints exactly the API verdict
    assert (code, proc.returncode, proc.stdout, proc.stderr) == (0, 0, verdict, ""), (
        "self-check stdout:\n%s\nstderr:\n%s" % (proc.stdout, proc.stderr)
    )


def test_cli_resolves_relative_paths_against_the_caller_s_cwd(tmp_path, monkeypatch, capsys):
    # GIVEN a cwd outside the package holding a workbook under a relative name
    monkeypatch.chdir(tmp_path)
    zones_book(tmp_path / "zones.xlsx")
    _code, receipt, markdown = brewdoc.run("zones.xlsx")
    package = Path(brewdoc.__file__).parent
    before = sorted(path.name for path in package.iterdir())
    # WHEN the CLI writes to a relative --out under a directory that does not exist yet
    code = main(["zones.xlsx", "--out", "nested/zones.md"])
    # THEN stdout is one receipt line, the file holds the API Markdown and the package is unchanged
    assert (code, capsys.readouterr().out, (tmp_path / "nested/zones.md").read_text("ascii"),
            sorted(path.name for path in package.iterdir())) == (
        0, json.dumps({**receipt, "out": "nested/zones.md"}, ensure_ascii=True, sort_keys=True)
        + "\n", markdown, before,
    ), "a relative --out is resolved against the caller's cwd, never against the package"


def test_cli_prints_the_api_refusal_receipt_and_exits_one(tmp_path, capsys):
    # GIVEN a path whose suffix no route reads and its API receipt
    path = tmp_path / "notes.csv"
    path.write_bytes(b"name,value\nexample,1\n")
    assert (path.is_file(), path.suffix in service.ROUTES) == (True, False), (
        "the refusal must concern an existing file with an unsupported suffix")
    receipt = brewdoc.run(path)[1]
    # WHEN the CLI is asked to render it
    code = main([str(path)])
    # THEN stdout is exactly that receipt line and nothing else
    assert (code, capsys.readouterr().out) == (
        1, json.dumps(receipt, ensure_ascii=True, sort_keys=True) + "\n",
    ), "a CLI refusal must print the same receipt the API returns"


@pytest.mark.parametrize(
    ("name", "build", "route", "reason"),
    [
        pytest.param(
            "scan.pdf", lambda path: path.write_bytes(selfcheck.synthetic_pdf(
                ["0 0 0 rg 100 100 200 200 re f\n"] * 2, font=False)), "pdf",
            "no text layer: 2 of 2 pages carry zero characters in {path} - this reader does no OCR",
            id="no-text-layer"),
        pytest.param(
            "brief.doc", lambda path: path.write_bytes(b"\xd0\xcf\x11\xe0"), "none",
            "unsupported suffix '.doc' in {path}: brewdoc reads "
            ".docx .eml .epub .htm .html .md .odp .ods .odt .pdf .pptx .txt .xls .xlsb .xlsm .xlsx",
            id="binary-word"),
        pytest.param("absent.pdf", lambda path: None, "pdf", "no such file: {path}",
                     id="missing-file"),
    ],
)
def test_a_refusal_names_what_it_could_not_read_and_where(tmp_path, name, build, route, reason):
    # GIVEN an image-only PDF, a binary Word file or a missing path
    path = tmp_path / name
    build(path)
    # WHEN it is read
    code, receipt, markdown = brewdoc.run(path)
    # THEN the receipt refuses it by name and no empty render stands in
    assert (code, receipt["file_ok"], receipt["route"], receipt["reason"], markdown) == (
        1, False, route, reason.format(path=path), "",
    ), "a refusal must say what it could not read and where"


@pytest.mark.parametrize(
    ("raw", "text", "broken", "dropped"),
    [
        pytest.param(
            "\xa0Wingdings bullet and (cid:190) survivor\n"
            "soft\xadhyphen oﬃce dišerent \x01control – ≥ 中\n",
            "- Wingdings bullet and survivor\nsofthyphen office diserent control - >= ?\n", 1,
            {"control_chars": 1, "soft_hyphens": 1, "nbsp": 1, "pua_glyphs": 1,
             "cid_survivors": 1, "ligatures": 1, "running_heads": 0, "page_numbers": 0,
             "non_ascii_replaced": 1}, id="every-class"),
        pytest.param("dišerent runoš and Stošic", "diserent runos and Stosic", 3,
                     zero_tally()["dropped"], id="broken-ff-ligature"),
    ],
)
def test_the_sanitiser_folds_to_ascii_and_counts_every_loss(raw, text, broken, dropped):
    # GIVEN a fresh tally and text carrying hygiene classes or an ff ligature lifted as U+0161
    tally = zero_tally()
    # WHEN the text is sanitised
    got = common.sanitise(raw, tally)
    # THEN the text is folded to ASCII, never repaired, and every loss is counted by name
    assert (got, tally) == (
        text, {**zero_tally(), "broken_ligature_words": broken, "dropped": dropped},
    ), "a loss is counted and named, never silent or guessed back"


@pytest.mark.parametrize("keep_layout", [False, True], ids=["normal", "fixed-layout"])
@pytest.mark.parametrize(
    ("raw", "normal", "fixed", "cid_count"),
    [
        pytest.param("", "", "", 0, id="empty"),
        pytest.param("(cid:190)", "", "", 1, id="cid-only"),
        pytest.param("(cid:190)(cid:2)", "", "", 2, id="multiple-cid-only"),
        pytest.param("a  (cid:190)(cid:2)  b", "a b", "a    b", 2, id="multiple-in-text"),
        pytest.param("a(cid:abc)(cid:190b", "a(cid:abc)(cid:190b", "a(cid:abc)(cid:190b",
                     0, id="unmatched"),
    ],
)
def test_sanitiser_cid_boundaries_preserve_all_existing_counts(
        raw, normal, fixed, cid_count, keep_layout):
    # GIVEN a complete tally with nonzero counts, including earlier CID losses
    tally = nonzero_tally()
    expected = {**nonzero_tally(), "dropped": {**nonzero_tally()["dropped"],
                                             "cid_survivors": 13 + cid_count}}
    # WHEN empty or marker-bearing text is sanitised in the requested layout mode
    actual = common.sanitise(raw, tally, keep_layout=keep_layout)
    # THEN only complete CID markers affect counts, and layout handling remains exact
    assert (actual, tally) == ((normal, fixed)[keep_layout], expected), (
        "empty and CID-only paths must preserve every counter and the selected whitespace policy"
    )


@pytest.mark.parametrize("keep_layout", [False, True], ids=["normal", "fixed-layout"])
@pytest.mark.parametrize(
    ("raw", "message"),
    [
        pytest.param(None, "expected string or bytes-like object, got 'NoneType'", id="none"),
        pytest.param(b"", "cannot use a string pattern on a bytes-like object", id="bytes"),
        pytest.param(0, "expected string or bytes-like object, got 'int'", id="integer"),
    ],
)
def test_sanitiser_invalid_text_raises_before_changing_counts(raw, message, keep_layout):
    # GIVEN ordinary invalid text and an otherwise complete tally
    tally = nonzero_tally()
    # WHEN the annotated text domain is violated
    with pytest.raises(TypeError) as raised:
        common.sanitise(raw, tally, keep_layout=keep_layout)
    # THEN the original exception and all existing counts survive unchanged
    assert (type(raised.value), str(raised.value), tally) == (TypeError, message, nonzero_tally()), (
        "invalid text must fail before either word or CID counts change"
    )


@pytest.mark.parametrize("keep_layout", [False, True], ids=["normal", "fixed-layout"])
@pytest.mark.parametrize("missing", ["dropped", "broken_ligature_words"])
def test_sanitiser_missing_top_level_counter_fails_without_mutation(missing, keep_layout):
    # GIVEN an ordinary tally missing one required top-level counter
    tally = nonzero_tally()
    tally.pop(missing)
    expected = copy.deepcopy(tally)
    # WHEN even empty text is passed with an incomplete tally
    with pytest.raises(KeyError) as raised:
        common.sanitise("", tally, keep_layout=keep_layout)
    # THEN the missing key is reported before any count changes
    assert (type(raised.value), str(raised.value), tally) == (KeyError, f"'{missing}'", expected), (
        "missing top-level counters must preserve the original dictionary state"
    )


@pytest.mark.parametrize("keep_layout", [False, True], ids=["normal", "fixed-layout"])
def test_sanitiser_missing_cid_counter_retains_the_prior_word_increment(keep_layout):
    # GIVEN a complete tally except for the CID counter
    tally = nonzero_tally()
    tally["dropped"].pop("cid_survivors")
    expected = copy.deepcopy(tally)
    expected["broken_ligature_words"] = 9
    # WHEN a broken word is counted before the missing CID counter is accessed
    with pytest.raises(KeyError) as raised:
        common.sanitise("dišerent(cid:190)", tally, keep_layout=keep_layout)
    # THEN the KeyError preserves the already completed word count
    assert (type(raised.value), str(raised.value), tally) == (KeyError, "'cid_survivors'", expected), (
        "counter validation must preserve the established word-before-CID update order"
    )


@pytest.mark.parametrize("keep_layout", [False, True], ids=["normal", "fixed-layout"])
@pytest.mark.parametrize(
    ("container", "counter", "expected_broken"),
    [("top", "broken_ligature_words", "invalid"), ("dropped", "cid_survivors", 9)],
)
def test_sanitiser_nonnumeric_counter_retains_exact_partial_state(
        container, counter, expected_broken, keep_layout):
    # GIVEN an ordinary dictionary containing one string counter
    tally = nonzero_tally()
    {"top": tally, "dropped": tally["dropped"]}[container][counter] = "invalid"
    expected = copy.deepcopy(tally)
    expected["broken_ligature_words"] = expected_broken
    # WHEN the counter is incremented for text carrying both loss classes
    with pytest.raises(TypeError) as raised:
        common.sanitise("dišerent(cid:190)", tally, keep_layout=keep_layout)
    # THEN the exception and completed earlier increments are unchanged
    assert (type(raised.value), str(raised.value), tally) == (
        TypeError, 'can only concatenate str (not "int") to str', expected,
    ), "invalid counters must fail at their original update without resetting other state"


def test_running_heads_and_page_numbers_are_dropped_and_counted(tmp_path):
    # GIVEN three pages sharing one running head and carrying their own page numbers
    lines = "".join(text_op(72, 700 - 14 * line, "body line %d of this page" % line)
                    for line in range(4))
    path = pdf(tmp_path / "manual.pdf", *(
        text_op(72, 740, "Running head of the manual") + lines + text_op(300, 40, foot)
        for foot in ("Page 1 of 3", "2", "3")))
    page = "\n" + " ".join("body line %d of this page" % line for line in range(4))
    # WHEN the document is rendered
    markdown, tally = brewdoc.render_pdf(path)
    # THEN the head stands once above the body lines and the rest of the furniture is counted
    assert (markdown[markdown.index('<a id="brewdoc-page-000001"></a>'):], tally["dropped"]) == (
        "\n".join('<a id="brewdoc-page-%06d"></a>\n## Page %d\n%s%s\n' % (number, number, head, page)
                  for number, head in ((1, "\nRunning head of the manual\n"), (2, ""), (3, ""))),
        {**zero_tally()["dropped"], "running_heads": 2, "page_numbers": 3},
    ), "furniture repeats on every page and buries the content a model must read"


def test_two_renders_of_one_document_are_identical(tmp_path):
    # GIVEN a three-page document with a captioned table, two-column prose and furniture
    path = three_page_pdf(tmp_path / "fixture.pdf")
    # WHEN it is rendered twice
    first, second = brewdoc.render_pdf(path), brewdoc.render_pdf(path)
    # THEN Markdown and tally are identical: no timestamp, set order or dict iteration order
    assert first == second, "the render must be deterministic"


def test_the_cli_usage_states_its_contract(monkeypatch, capsys):
    # GIVEN a wide, colourless terminal, so argparse prints usage on one plain line
    monkeypatch.setenv("COLUMNS", "240")
    monkeypatch.setenv("PYTHON_COLORS", "0")
    # WHEN a caller asks for --help
    with pytest.raises(SystemExit) as raised:
        main(["--help"])
    usage = capsys.readouterr().out.partition("\n\n")[0]
    # THEN it exits 0 and usage shows exactly the three ways to call it
    assert (raised.value.code, usage) == (
        0, CLI_USAGE,
    ), "usage must show a local file, a web address and the calls without input"


def test_cli_without_a_document_returns_usage_two_on_stdout(monkeypatch, capsys):
    # GIVEN a wide, colourless terminal and no document or self-check request
    monkeypatch.setenv("COLUMNS", "240")
    monkeypatch.setenv("PYTHON_COLORS", "0")
    # WHEN the CLI entry is invoked without arguments
    code = main([])
    captured = capsys.readouterr()
    # THEN usage is the entire stdout, stderr is empty and the return value is two
    assert (code, captured.out, captured.err) == (
        2, CLI_USAGE + "\n", "",
    ), "an omitted document must keep the non-raising stdout usage contract"


def test_unexpected_route_error_returns_the_full_refusal_and_preserves_output(tmp_path, monkeypatch):
    # GIVEN a readable PDF and an existing destination that a failing route must not publish
    path = pdf(tmp_path / "document.pdf", text_op(72, 700, "hello"))
    out = tmp_path / "document.md"
    out.write_bytes(b"previous Markdown\n")

    def fail_render(_path, _sheets):
        """Simulate an unexpected parser exception outside the BrewdocError wrapper."""
        raise ValueError("synthetic parser failure")

    monkeypatch.setitem(service.ROUTES, ".pdf", common.Route(
        "pdf", "page", (".pdf",), fail_render, tuple(PDF_NOT_CARRIED)))
    # WHEN the generic service reaches the failing route
    result = brewdoc.run(path, out)
    # THEN the defensive envelope is complete and the earlier destination is untouched
    assert (result, out.read_bytes(), sorted(item.name for item in tmp_path.iterdir())) == (
        (1, {"file_ok": False, "route": "pdf",
             "reason": f"pdf unreadable: {path}: ValueError: synthetic parser failure",
             "hint": "The file is damaged or has the wrong ending. Open it in its own program and save it again.",
             "source": "document.pdf", "out": None, "receipt_schema": "brewdoc.receipt/1",
             "unit_kind": "page", "units": 0, "tables": 0, "text_regions": 0,
             "columns_split": 0, "dropped": zero_tally()["dropped"],
             "broken_ligature_words": 0, "not_carried": PDF_NOT_CARRIED,
             **inspection_receipt(path)}, ""),
        b"previous Markdown\n", ["document.md", "document.pdf"],
    ), "unexpected route errors must return a full failure receipt before any output transaction"


@pytest.mark.parametrize(
    ("name", "build", "receipt"),
    [
        pytest.param("fixture.pdf", three_page_pdf, {
            "artifacts": [], "broken_ligature_words": 0, "columns_split": 3,
            "dropped": {**zero_tally()["dropped"], "running_heads": 2, "page_numbers": 3},
            "file_ok": True, "markdown_schema": "brewdoc.markdown/2",
            "not_carried": PDF_NOT_CARRIED, "receipt_schema": "brewdoc.receipt/1",
            "reason": "pdf rendered: 3 pages, 3 tables, 15 text regions, 3 column splits",
            "route": "pdf", "source": "fixture.pdf", "tables": 3, "unit_kind": "page",
            "units": 3, "text_regions": 15,
            "unit_keys": ["page/000001", "page/000002", "page/000003"],
        }, id="pdf"),
        pytest.param("zones.xlsx", zones_book, {
            "artifacts": [], "broken_ligature_words": 0, "columns_split": 0,
            "dropped": zero_tally()["dropped"], "file_ok": True,
            "markdown_schema": "brewdoc.markdown/2", "not_carried": [
                "cell formulas in Markdown content - only cached values are rendered",
                "formatting, colours, comments, link targets and data validation",
                "charts and embedded images", "readable VBA source modules"],
            "receipt_schema": "brewdoc.receipt/1",
            "reason": "sheet rendered: 1 sheets, 1 tables, 0 text regions, 0 column splits",
            "route": "sheet", "source": "zones.xlsx", "tables": 1, "unit_kind": "sheet",
            "units": 1, "text_regions": 0, "unit_keys": ["sheet/000001"],
        }, id="xlsx"),
        pytest.param("growth.docx", lambda path: docx(path, GROWTH_REGULATORS), {
            "artifacts": [], "broken_ligature_words": 0, "columns_split": 0,
            "dropped": zero_tally()["dropped"], "file_ok": True,
            "markdown_schema": "brewdoc.markdown/2", "not_carried": list(DOC_ROUTE.not_carried),
            "receipt_schema": "brewdoc.receipt/1",
            "reason": "doc rendered: 1 chapters, 1 tables, 1 text regions, 0 column splits",
            "route": "doc", "source": "growth.docx", "tables": 1, "unit_kind": "chapter",
            "units": 1, "text_regions": 1, "unit_keys": ["chapter/000001"],
        }, id="docx"),
    ],
)
def test_a_success_receipt_names_route_counts_output_and_omissions(tmp_path, name, build, receipt):
    # GIVEN a manual, a workbook or a Word file and an output path
    path = build(tmp_path / name)
    out = tmp_path / "out.md"
    # WHEN it is rendered through the public run path
    code, actual, _markdown = brewdoc.run(path, out)
    # THEN the exact receipt counts the route's own unit kind: pages, sheets or chapters
    assert (code, actual) == (0, {**receipt, "out": str(out), **inspection_receipt(path)}), (
        "the route line must name the route, unit counts, output and what it cannot carry"
    )


def test_cli_stdout_is_the_receipt_line_then_the_exact_out_file_bytes(tmp_path, capsys):
    # GIVEN a one-page PDF, its --out Markdown and its stdout-mode receipt
    path = pdf(tmp_path / "one.pdf", text_op(72, 700, "hello"))
    out = tmp_path / "one.md"
    assert main([str(path), "--out", str(out)]) == 0, "the --out render must succeed"
    capsys.readouterr()
    receipt = brewdoc.run(path)[1]
    # WHEN the CLI renders it without --out
    code = main([str(path)])
    # THEN stdout is one receipt line followed by exactly the --out file bytes
    line = json.dumps(receipt, ensure_ascii=True, sort_keys=True)
    assert (code, capsys.readouterr().out) == (
        0, line + "\n" + out.read_text(encoding="ascii")
    ), "stdout Markdown must equal the --out file, with no extra trailing blank line"


@pytest.mark.parametrize(
    ("name", "build", "fields", "body"),
    [
        pytest.param("one.pdf", lambda path: pdf(path, text_op(72, 700, "hello")),
                     dict(ONE_PAGE, name="one.pdf", suffix=".pdf"), HELLO, id="pdf"),
        pytest.param(
            "partial.pdf", lambda path: pdf(path, text_op(72, 700, "kept body"),
                                            "0 0 0 rg 100 100 20 20 re f\n"),
            dict(NOT_APPLICABLE, name="partial.pdf", suffix=".pdf", route="pdf", unit="page",
                 count=2, keys="page/000001, page/000002", pages=2, sheets=0, chapters=0,
                 tables=0, text_regions=1, omissions=PDF_OMISSIONS
                 + "\n- Page 2: no extractable text; vector drawing content present.",
                 contents="- [Page 1](#brewdoc-page-000001)\n- [Page 2](#brewdoc-page-000002)"),
            '<a id="brewdoc-page-000001"></a>\n## Page 1\n\nkept body\n\n'
            '<a id="brewdoc-page-000002"></a>\n## Page 2\n', id="pdf-empty-page"),
        pytest.param(
            "zones.xlsx", zones_book,
            dict(name="zones.xlsx", suffix=".xlsx", route="sheet", unit="sheet", count=1,
                 keys="sheet/000001", pages=0, sheets=1, chapters=0, tables=1, text_regions=0,
                 formula="available", formula_count="0", vba="unavailable", vba_count="unknown",
                 omissions="- cell formulas in Markdown content - only cached values are "
                           "rendered\n- formatting, colours, comments, link targets and data validation\n"
                           "- charts and embedded images\n- readable VBA source modules",
                 contents='- [Sheet 1: "Zones"](#brewdoc-sheet-000001)'),
            '<a id="brewdoc-sheet-000001"></a>\n## Sheet 1: "Zones"\n\n'
            "Source range: A1:C3\n\n| Row | A | B | C |\n| --- | --- | --- | --- |\n"
            "| 1 | Zone | Area | Sown |\n"
            "| 2 | North | 12.5 | 2026-07-18 |\n"
            "| 3 | South | 9 |  |\n", id="xlsx-date-and-empty-cell"),
        pytest.param(
            "growth.docx", lambda path: docx(path, GROWTH_REGULATORS),
            dict(NOT_APPLICABLE, name="growth.docx", suffix=".docx", route="doc",
                 unit="chapter", count=1, keys="chapter/000001", pages=0, sheets=0, chapters=1,
                 tables=1, text_regions=1,
                 omissions="\n".join("- " + item for item in DOC_ROUTE.not_carried),
                 contents='- [Chapter 1: "Growth regulators"](#brewdoc-chapter-000001)'),
            '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Growth regulators"\n\n'
            "first line\nsecond line\n\n| Dose table |  |  |\n| --- | --- | --- |\n"
            "| Product | Dose | BBCH |\n| Moddus | 0.4 | 31 |\n",
            id="docx-line-break-deleted-run-and-padded-span"),
    ],
)
def test_small_documents_match_the_whole_schema_two_contract(tmp_path, name, build, fields, body):
    # GIVEN one small source and its independent literal schema 2 document
    path = build(tmp_path / name)
    expected = schema_two(path, body, **fields)
    # WHEN it is read through the public run path
    code, _receipt, markdown = rendering_result(brewdoc.run(path))
    # THEN every byte matches the metadata-first frame and the route body
    assert (code, markdown) == (0, expected), "%s must match the whole schema 2 document" % name


@pytest.mark.parametrize(
    ("suffix", "name", "shown"),
    [
        pytest.param(".pdf", "doc.pdf", ".pdf", id="plain"),
        pytest.param(".p&lt;df", "doc.p&amp;lt;df", ".p&amp;lt;df", id="html-entity"),
        pytest.param(".p[x](y)", "doc.p\\[x\\](y)", ".p\\[x\\](y)",
                     id="markdown-link"),
        pytest.param(".pdf\u00e9", "doc.pdf&#233;", ".pdf&#233;", id="non-ascii"),
    ],
)
def test_source_suffix_row_is_ascii_and_escaped_like_the_source_name(
        tmp_path, suffix, name, shown):
    # GIVEN a one-page PDF saved under a suffix carrying HTML, Markdown or non-ASCII text
    path = pdf(tmp_path / ("doc" + suffix), text_op(72, 700, "hello"))
    # WHEN it is rendered directly, where no route check refuses the suffix
    markdown, _tally = brewdoc.render_pdf(path)
    # THEN the document is ASCII and the suffix is escaped like the name, leading dot kept
    assert markdown == schema_two(path, HELLO, **ONE_PAGE, name=name, suffix=shown), (
        "a source suffix must not inject HTML, Markdown or non-ASCII into the metadata table"
    )


def test_duplicate_and_empty_docx_chapters_have_distinct_keys(tmp_path):
    # GIVEN consecutive duplicate Word headings, so the first chapter has no body
    path = docx(tmp_path / "duplicate.docx",
                (HEADING % "Same") * 2 + "<w:p><w:r><w:t>body</w:t></w:r></w:p>")
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_doc(path)
    # THEN contents and body keep both chapters under distinct anchors, the first one empty
    assert markdown[markdown.index('<a id="brewdoc-contents"></a>'):] == (
        '<a id="brewdoc-contents"></a>\n## Contents\n\n'
        '- [Chapter 1: "Same"](#brewdoc-chapter-000001)\n'
        '- [Chapter 2: "Same"](#brewdoc-chapter-000002)\n\n'
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Same"\n\n'
        '<a id="brewdoc-chapter-000002"></a>\n## Chapter 2: "Same"\n\nbody\n'
    ), "duplicate DOCX labels must not collapse chapter identity or drop the empty chapter"


def test_docx_literal_anchor_content_cannot_forge_receipt_unit_keys(tmp_path):
    # GIVEN visible DOCX prose and a table cell that resemble private navigation anchors
    run = "<w:t>%s</w:t>"
    path = docx(tmp_path / "literal.docx", HEADING % "Actual" + "<w:p><w:r>%s</w:r></w:p>" % "".join(
        run % text for text in (
            '&lt;span id="brewdoc-chapter-999999"&gt;span&lt;/span&gt; ',
            "&lt;div id=brewdoc-page-999999&gt;div&lt;/div&gt; ",
            '&lt;a name="brewdoc-sheet-999999"&gt;name&lt;/a&gt; ',
            '&lt;span id="brewdoc&amp;#45;chapter-777777"&gt;entity&lt;/span&gt; ',
            '&lt;a name="&amp;#98;rewdoc-sheet-777777"&gt;encoded&lt;/a&gt;'))
        + "<w:tbl><w:tr>%s</w:tr></w:tbl>" % (CELL % ("", "".join(run % text for text in (
            '&lt;span id="brewdoc-sheet-888888"&gt;table&lt;/span&gt; ',
            "&lt;a name=brewdoc-chapter-888888&gt;cell&lt;/a&gt; ",
            '&lt;div id="brewdoc&amp;#45;page-666666"&gt;table-entity&lt;/div&gt;')))))
    # WHEN the public run path renders and receipts the document
    code, receipt, markdown = rendering_result(brewdoc.run(path))
    # THEN only the trusted renderer unit is navigable and every tag stays escaped text
    assert (code, receipt["unit_keys"], markdown[markdown.index('<a id="brewdoc-contents"></a>'):]) == (
        0, ["chapter/000001"],
        '<a id="brewdoc-contents"></a>\n## Contents\n\n'
        '- [Chapter 1: "Actual"](#brewdoc-chapter-000001)\n\n'
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Actual"\n\n'
        '&lt;span id="brewdoc-chapter-999999">span&lt;/span> '
        "&lt;div id=brewdoc-page-999999>div&lt;/div> "
        '&lt;a name="brewdoc-sheet-999999">name&lt;/a> '
        '&lt;span id="brewdoc&amp;#45;chapter-777777">entity&lt;/span> '
        '&lt;a name="&amp;#98;rewdoc-sheet-777777">encoded&lt;/a>\n\n'
        '| &lt;span id="brewdoc-sheet-888888">table&lt;/span> '
        "&lt;a name=brewdoc-chapter-888888>cell&lt;/a> "
        '&lt;div id="brewdoc&amp;#45;page-666666">table-entity&lt;/div> |\n| --- |\n',
    ), "source elements and id or name attributes must not forge contract anchors or unit keys"


def test_a_pipe_in_a_docx_table_cell_is_escaped_once_not_twice(tmp_path):
    # GIVEN a one-cell DOCX table whose cell text is a|b
    path = docx(tmp_path / "pipe.docx", "<w:tbl><w:tr>%s</w:tr></w:tbl>" % (CELL % ("", "a|b")))
    # WHEN the document is rendered
    markdown, _tally = brewdoc.render_doc(path)
    # THEN the pipe keeps exactly one escaping backslash, so the cell stays one column
    assert markdown[markdown.index('<a id="brewdoc-chapter-'):] == (
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\n| a\\|b |\n| --- |\n'
    ), "a DOCX table cell's pipe must be escaped once, not twice"


def test_a_pipe_in_a_source_name_is_escaped_once_by_the_metadata_row():
    # GIVEN a source name carrying the character a Markdown table splits cells on
    name = "a|b.pdf"
    # WHEN it is escaped and written as a metadata row, exactly as _assemble composes the two
    rows = common.markdown_table(
        [["Field", "Value"], ["Source name", '"%s"' % common._escape_markdown_text(name)]])
    # THEN the pipe keeps one backslash, so the row stays two cells wide on every platform
    assert rows == ["| Field | Value |", "| --- | --- |", '| Source name | "a\\|b.pdf" |'], (
        "text escaping must leave the pipe to markdown_table, the sole place it is escaped")


@pytest.mark.skipif(
    "|" in RESERVED_FILENAME_CHARS,
    reason="this platform reserves | in filenames, so a|b.pdf cannot exist on disk")
def test_a_pipe_in_a_source_filename_is_escaped_once_not_twice(tmp_path):
    # GIVEN a one-page PDF saved under a name carrying a pipe
    path = pdf(tmp_path / "a|b.pdf", text_op(72, 700, "hello"))
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_pdf(path)
    # THEN the metadata row keeps one backslash, so the name stays inside a two-cell row
    assert [line for line in markdown.splitlines() if line.startswith("| Source name |")] == [
        '| Source name | "a\\|b.pdf" |'
    ], "a source name's pipe must be escaped once, not twice; twice splits the metadata table"


@pytest.mark.parametrize(
    ("text", "options", "expected"),
    [
        pytest.param('AT&T &copy; snake_case *x* [y] <z> "q" a > b # 1. C:\\d', {},
                     'AT&T &amp;copy; snake_case \\*x\\* \\[y\\] &lt;z> "q" a > b # 1. C:\\\\d',
                     id="design-mix"),
        pytest.param('e.g. 3.5 - see "this" & that', {}, 'e.g. 3.5 - see "this" & that',
                     id="plain-prose"),
        pytest.param("Hello, world! (see: {a} ~5 ~/bin = 1 + 2; 50% #1 | ok)", {},
                     "Hello, world! (see: {a} ~5 ~/bin = 1 + 2; 50% #1 | ok)", id="inert-punctuation"),
        pytest.param("~~x~~ from ~5 to 10~ in REPORT~1.PDF \u00a0~6", {"preserve_unicode": True},
                     "\\~\\~x\\~\\~ from ~5 to 10\\~ in REPORT\\~1.PDF \u00a0~6", id="tilde"),
        # A bare address becomes a link, where a backslash would break it.
        pytest.param("https://example.org/~rwh/ 5/~ x", {}, "https://example.org/~rwh/ 5/\\~ x", id="tilde-address"),
        # GitHub reads `&#160;~ ` as a closing mark, because the reference ends in punctuation.
        pytest.param("5\u00a0~ x\t~", {"literal": True}, "5&#160;\\~ x&#9;\\~", id="tilde-after-a-reference"),
        pytest.param("a `b` c", {}, "a \\`b\\` c", id="backtick"),
        pytest.param("_lead trail_ a_b 1_2 __init__ tika-testWORD_various", {},
                     "\\_lead trail\\_ a_b 1_2 \\_\\_init\\_\\_ tika-testWORD_various",
                     id="underscore-intraword"),
        pytest.param("&amp; &#45; &#x2D; &a_1; &; &#; & x &a-b;", {},
                     "&amp;amp; &amp;#45; &amp;#x2D; &amp;a_1; &; &#; & x &a-b;", id="ampersand"),
        pytest.param("<&lt;", {}, "&lt;&amp;lt;", id="one-pass"),
        pytest.param("a\r\nb\tc", {}, "a  b c", id="line-breaks"),
        pytest.param("\x00\x01\x0b\x1b\x7f", {}, "&#0;&#1;&#11;&#27;&#127;", id="controls"),
        pytest.param("\x7f\x80\x85\x9f\xa0\u00e9", {"preserve_unicode": True},
                     "&#127;&#128;&#133;&#159;\xa0\u00e9", id="c1-controls-with-unicode"),
        pytest.param("caf\u00e9 &eacute;", {}, "caf&#233; &amp;eacute;", id="non-ascii"),
        # An entity is punctuation to CommonMark flanking, so `&#233;_&#233;` pairs can open emphasis.
        pytest.param("\u00e9_\u00e9 and caf\u00e9_x y_\u00e9", {},
                     "&#233;\\_&#233; and caf&#233;\\_x y\\_&#233;", id="ascii-route-underscore"),
        pytest.param("\u00e9_\u00e9 and caf\u00e9_x &\u00e9;", {"preserve_unicode": True},
                     "\u00e9_\u00e9 and caf\u00e9_x &\u00e9;", id="unicode-underscore"),
        pytest.param('say "hi"\tnow', {"quoted": True}, "say &quot;hi&quot; now", id="quoted"),
        pytest.param('a\n\tb "c"', {"literal": True}, "a&#10;&#9;b &quot;c&quot;", id="literal"),
        pytest.param("\r<&lt;", {"literal": True}, "&#13;&lt;&amp;lt;", id="literal-specials"),
    ],
)
def test_the_markdown_escaper_marks_only_inline_syntax(text, options, expected):
    # GIVEN source text in one of the escaper's plain, Unicode, quoted or literal modes
    # WHEN it is escaped for an inline Markdown field
    escaped = common._escape_markdown_text(text, **options)
    # THEN only inline syntax, entity-shaped runs, quotes in quoted modes and controls change
    assert escaped == expected, "the escaper must neutralise syntax and leave plain prose verbatim"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        pytest.param("# Title", "\\# Title", id="atx-heading"),
        pytest.param("> quote", "\\> quote", id="blockquote"),
        pytest.param("- item", "\\- item", id="dash-item"),
        pytest.param("+ item", "\\+ item", id="plus-item"),
        pytest.param("* item", "\\* item", id="star-item"),
        pytest.param("1. one", "1\\. one", id="ordered-dot"),
        pytest.param("2) two", "2\\) two", id="ordered-paren"),
        pytest.param("12.", "12\\.", id="ordered-bare"),
        pytest.param("  - x", "\\- x", id="indented-dash"),
        pytest.param("\t# tabbed", "\\# tabbed", id="tab-indent"),
        pytest.param("    indented code", "indented code", id="four-space-indent"),
        pytest.param("===", "\\===", id="setext-equals"),
        pytest.param("---", "\\---", id="setext-dash"),
        pytest.param("```", "\\`\\`\\`", id="backtick-fence"),
        pytest.param("~~~ x", "\\~\\~\\~ x", id="tilde-fence"),
        pytest.param("| a | b |", "\\| a | b |", id="leading-pipe"),
        pytest.param(":-- | --:", "\\:-- | --:", id="delimiter-row"),
        pytest.param(":-", "\\:-", id="pipeless-left-delimiter"),
        pytest.param(":-:", "\\:-:", id="pipeless-center-delimiter"),
        pytest.param("-:", "\\-:", id="pipeless-right-delimiter"),
        pytest.param("1.5 kg", "1.5 kg", id="decimal"),
        pytest.param(":-) smile", ":-) smile", id="colon-dash"),
        pytest.param("a - b # c", "a - b # c", id="mid-line"),
    ],
)
def test_a_source_line_cannot_open_a_markdown_block(line, expected):
    # GIVEN one source-derived line that may begin with block syntax
    assert line.splitlines() == [line], "line-start escaping applies to one line"
    # WHEN it is inline-escaped and then line-start escaped, as markup routes compose them
    escaped = common._escape_line_start(common._escape_markdown_text(line))
    # THEN a block opener at its start is neutralised and plain lines stay verbatim
    assert escaped == expected, "a source line must not open a heading, list, quote, fence or table"


@pytest.mark.parametrize(
    ("text", "options", "budget", "expected"),
    [
        pytest.param("_x_ a_b &amp; <", {}, 24, "\\_x\\_ a_b &amp;amp; &lt;", id="ascii-syntax"),
        pytest.param("\x85", {"preserve_unicode": True}, 6, "&#133;", id="unicode-c1-control"),
    ],
)
def test_the_escaper_budget_counts_the_minimal_escaped_size_exactly(text, options, budget, expected):
    # GIVEN text whose minimal escaped form is exactly `budget` UTF-8 bytes
    assert len(expected.encode("utf-8")) == budget, "the budget must equal the escaped size"
    # WHEN it is escaped under a budget equal to that size
    escaped = common._escape_markdown_text(text, **options, max_markdown_bytes=budget)
    # THEN the prospective check admits exactly the minimal form
    assert escaped == expected, "the budget must count only bytes the escaper writes"


@pytest.mark.parametrize(
    ("text", "options", "budget"),
    [
        pytest.param("_x_ a_b &amp; <", {}, 23, id="ascii-syntax"),
        pytest.param("\x85", {"preserve_unicode": True}, 5, id="unicode-c1-control"),
    ],
)
def test_the_escaper_budget_refuses_one_byte_below_the_escaped_size(text, options, budget):
    # GIVEN text with a budget one byte under its escaped form
    # WHEN it is escaped
    with pytest.raises(brewdoc.BrewdocError) as raised:
        common._escape_markdown_text(text, **options, max_markdown_bytes=budget)
    # THEN the prospective size check refuses it before materializing
    assert str(raised.value) == "Markdown byte limit exceeded: maximum %d" % budget, (
        "an escaped field larger than its budget must be refused")


@pytest.mark.skipif(not HTML_SUPPORTED, reason="HTML requires CPython 3.12-3.15")
def test_an_html_line_break_before_a_pipeless_delimiter_row_cannot_forge_a_table(tmp_path):
    # GIVEN an HTML paragraph whose break puts a pipeless `:-` delimiter row under one cell
    path = tmp_path / "forge.html"
    path.write_text("<p>a<br>:-</p>", encoding="utf-8")
    # WHEN only its body is rendered
    code, _receipt, markdown = rendering_result(brewdoc.run(path, body_only=True))
    # THEN the delimiter row is escaped, so GFM keeps one paragraph instead of a one-column table
    assert (code, markdown) == (0, "a\n\\:-\n"), "a source line must not complete a GFM table header"


def test_envelope_fields_are_inline_escaped_quoted_and_line_start_safe(tmp_path):
    # GIVEN a chapter label, omissions and navigation labels carrying Markdown and HTML syntax
    path = tmp_path / "notes_v1.2 (final).epub"
    path.write_bytes(b"synthetic source identity")
    label = 'Say "hi" & <b> e.g. 3.5 - x_y'
    heading = 'Chapter 1: "Say &quot;hi&quot; & &lt;b> e.g. 3.5 - x_y"'
    body = '<a id="brewdoc-chapter-000001"></a>\n## %s\n\nbody\n' % heading
    expected = schema_two(
        path, body, **NOT_APPLICABLE, name="notes_v1.2 (final).epub", suffix=".epub",
        route="epub", unit="chapter", count=1, keys="chapter/000001", pages=0, sheets=0,
        chapters=1, tables=0, text_regions=0,
        omissions="- \\- dash\n- 1\\. one\n- \\# hash\n- plain - prose, e.g. 3.5.",
        contents="- [%s](#brewdoc-chapter-000001)\n\n"
                 '<a id="brewdoc-publication-navigation"></a>\n### Publication navigation\n\n'
                 "- \\## Part\n  - [\\[x\\](#y)](#brewdoc-chapter-000001)" % heading)
    # WHEN common assembly builds the envelope
    rendered = common._assemble(
        path, "epub", "chapter", 1, [(1, label, [("text", ["body"])])], zero_tally(),
        not_carried=("- dash", "1. one", "# hash", "plain - prose, e.g. 3.5."),
        preserve_unicode=True,
        publication_navigation=((0, "## Part", None), (1, "[x](#y)", "brewdoc-chapter-000001")))
    # THEN labels escape inline syntax and quotes, and line-leading items cannot open blocks
    assert rendered == (expected, {**zero_tally(), "chapters": 1}, ("chapter/000001",), ()), (
        "envelope text must be minimally escaped, quoted where quoted and safe at line start")


@pytest.mark.skipif(
    any(character in RESERVED_FILENAME_CHARS for character in '"<>'),
    reason="this platform reserves quotes and angle brackets in filenames")
def test_a_quoted_source_name_escapes_its_quotes_and_markup(tmp_path):
    # GIVEN a one-page PDF whose name carries quotes, a tag and a link shape
    path = pdf(tmp_path / 'say "hi" <b> [x](y).pdf', text_op(72, 700, "hello"))
    name = "say &quot;hi&quot; &lt;b> \\[x\\](y).pdf"
    # WHEN it is rendered through the public run path
    code, _receipt, markdown = rendering_result(brewdoc.run(path))
    # THEN the quoted title and Source name rows keep the value inside its quotes
    assert (code, markdown) == (0, schema_two(path, HELLO, **ONE_PAGE, name=name, suffix=".pdf")), (
        "a source name must not close its quotes or open a tag or link")


def test_a_docx_heading_cannot_forge_a_contents_link_or_unit_anchor(tmp_path):
    # GIVEN a Word heading shaped like a closing link target and a chapter anchor
    forged = ('Real&quot;](#brewdoc-chapter-000009) '
              '&lt;a id=&quot;brewdoc-chapter-000009&quot;&gt;&lt;/a&gt;')
    path = docx(tmp_path / "forged.docx", HEADING % forged + "<w:p><w:r><w:t>b</w:t></w:r></w:p>")
    heading = ('Chapter 1: "Real&quot;\\](#brewdoc-chapter-000009) '
               '&lt;a id=&quot;brewdoc-chapter-000009&quot;>&lt;/a>"')
    # WHEN the public run path renders and receipts it
    code, receipt, markdown = rendering_result(brewdoc.run(path))
    # THEN the label stays inside one contents link and one heading, with one unit key
    assert (code, receipt["unit_keys"], markdown[markdown.index('<a id="brewdoc-contents"></a>'):]) == (
        0, ["chapter/000001"],
        '<a id="brewdoc-contents"></a>\n## Contents\n\n'
        "- [%s](#brewdoc-chapter-000001)\n\n"
        '<a id="brewdoc-chapter-000001"></a>\n## %s\n\nb\n' % (heading, heading),
    ), "a source heading must not close its contents link or forge a chapter anchor"


@pytest.mark.parametrize(
    ("fence", "escaped"),
    [
        pytest.param("```", "\\`\\`\\`", id="backtick-fence"),
        pytest.param("~~~~ x", "\\~\\~\\~\\~ x", id="tilde-fence-with-info"),
    ],
)
def test_a_docx_fence_line_cannot_swallow_the_next_chapter_heading(tmp_path, fence, escaped):
    # GIVEN two Word chapters whose first body paragraph is an unclosed fence opener
    paragraph = "<w:p><w:r><w:t>%s</w:t></w:r></w:p>"
    path = docx(tmp_path / "fence.docx", HEADING % "Intro" + paragraph % fence + paragraph % "First"
                + HEADING % "Next" + paragraph % "Second")
    # WHEN the public run path renders the full document
    code, _receipt, markdown = rendering_result(brewdoc.run(path))
    # THEN the fence run is escaped, so chapter 2's anchor and heading stay outside any code block
    assert (code, markdown[markdown.index('<a id="brewdoc-chapter-000001"></a>'):]) == (
        0, '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Intro"\n\n%s\n\nFirst\n\n'
           '<a id="brewdoc-chapter-000002"></a>\n## Chapter 2: "Next"\n\nSecond\n' % escaped,
    ), "source text must not open a code block over later generated headings"


@pytest.mark.parametrize(
    ("name", "build", "expected"),
    [
        pytest.param("one.pdf", lambda path: pdf(path, text_op(72, 700, ENTITY_TEXT)),
                     '<a id="brewdoc-page-000001"></a>\n## Page 1\n\n%s\n' % ENTITY_SAFE,
                     id="pdf"),
        pytest.param(
            "one.docx", lambda path: docx(path, "<w:p><w:r><w:t>%s</w:t></w:r></w:p>"
                                          "<w:tbl><w:tr>%s</w:tr></w:tbl>"
                                          % (ENTITY_XML, CELL % ("", ENTITY_XML))),
            '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\n%s\n\n| %s |\n| --- |\n'
            % (ENTITY_SAFE, ENTITY_SAFE), id="docx-prose-and-cell"),
        pytest.param(
            "zones.xlsx", lambda path: rezipped(path, zones_book(path).read_bytes(), "North",
                                                ENTITY_XML),
            '<a id="brewdoc-sheet-000001"></a>\n## Sheet 1: "Zones"\n\n'
            "Source range: A1:C3\n\n| Row | A | B | C |\n| --- | --- | --- | --- |\n"
            "| 1 | Zone | Area | Sown |\n"
            "| 2 | %s | 12.5 | 2026-07-18 |\n"
            "| 3 | South | 9 |  |\n" % ENTITY_SAFE, id="xlsx-cell"),
        pytest.param(
            "one.pptx", lambda path: rezipped(path, selfcheck.synthetic_pptx(), "North field",
                                              ENTITY_XML),
            '<a id="brewdoc-slide-000001"></a>\n## Slide 1: "Harvest plan"\n\n%s\n' % ENTITY_SAFE,
            id="pptx"),
        pytest.param(
            "one.odt", lambda path: rezipped(path, selfcheck._synthetic_odf("odt"),
                                             "caf\u00e9 \u6771\u4eac", ENTITY_XML),
            '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Title"\n\n%s\n' % ENTITY_SAFE,
            id="odt"),
        pytest.param(
            "one.odp", lambda path: rezipped(path, selfcheck._synthetic_odf("odp"),
                                             "caf\u00e9 \u6771\u4eac", ENTITY_XML),
            '<a id="brewdoc-slide-000001"></a>\n## Slide 1: "Title"\n\n%s\n' % ENTITY_SAFE,
            id="odp"),
        pytest.param(
            "one.html", lambda path: path.write_text("<p>%s</p>" % ENTITY_XML, encoding="utf-8"),
            '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Untitled"\n\n%s\n' % ENTITY_SAFE,
            id="html-markup-route-once",
            marks=pytest.mark.skipif(not HTML_SUPPORTED, reason="HTML requires CPython 3.12-3.15")),
    ],
)
def test_entity_shaped_source_text_is_escaped_once_on_every_body_route(
        tmp_path, name, build, expected):
    # GIVEN one route's document whose body text holds entity-shaped runs, a tag and `>`
    path = tmp_path / name
    build(path)
    assert sorted(tmp_path.iterdir()) == [path], "the route document must be the only input"
    # WHEN the public run path renders it
    code, _receipt, markdown = rendering_result(brewdoc.run(path))
    # THEN each entity-shaped run is escaped exactly once, `<` is an entity and `>` stays literal
    assert (code, markdown[markdown.index(expected.partition("\n")[0]):]) == (0, expected), (
        "source text that looks like an entity must stay visible text, never decode or double-escape")


def test_a_docx_main_part_is_resolved_through_its_package_relationship(tmp_path):
    # GIVEN a DOCX whose office relationship targets a part outside the conventional name
    path = docx(tmp_path / "relocated.docx", "<w:p><w:r><w:t>body</w:t></w:r></w:p>",
                main="parts/main.xml")
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_doc(path)
    # THEN the relationship, not the conventional part name, locates the document body
    assert markdown[markdown.index('<a id="brewdoc-chapter-'):] == (
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\nbody\n'
    ), "a DOCX main part must be read from _rels/.rels, not assumed at word/document.xml"


def test_a_docx_relationship_target_that_escapes_the_package_is_refused(tmp_path):
    # GIVEN a DOCX whose office relationship target climbs out of the package root
    path = docx(tmp_path / "escape.docx", "<w:p><w:r><w:t>body</w:t></w:r></w:p>",
                main="../outside.xml")
    # WHEN it is rendered
    with pytest.raises(common.BrewdocError) as error:
        brewdoc.render_doc(path)
    # THEN the refusal names the escaping target and no part is read
    assert str(error.value) == (
        "OOXML relationship target leaves the package: ../outside.xml"
    ), "the DOCX path must reject a relationship target that leaves the package root"


def test_fixed_layout_block_keeps_source_angle_brackets_and_ampersands_literal(tmp_path):
    # GIVEN two aligned three-column code rows and one prose line, all with < > &
    cells = [(72, 700, "if d > 0:"), (220, 700, "a < b"), (360, 700, "x & y"),
             (72, 688, "while c:"), (220, 688, "c > d"), (360, 688, "p & q"),
             (72, 600, "prose a < b & c > d")]
    path = pdf(tmp_path / "code.pdf", "".join(text_op(*cell) for cell in cells))
    # WHEN the PDF is rendered
    markdown, _tally = brewdoc.render_pdf(path)
    # THEN fenced code keeps source characters literally while prose stays escaped
    assert markdown[markdown.index('<a id="brewdoc-page-000001"></a>'):] == (
        '<a id="brewdoc-page-000001"></a>\n## Page 1\n\n```\n'
        "if d > 0:            a < b              x & y\n"
        "while c:             c > d              p & q\n"
        "```\n\nprose a &lt; b & c > d\n"
    ), "fenced code is literal Markdown, so HTML escaping there corrupts source text"


@pytest.mark.parametrize(
    ("name", "build", "options", "reason"),
    [
        pytest.param("one.pdf", lambda path: pdf(path, text_op(72, 700, "hello")),
                     {"sheets": ("Sheet1",)}, "--sheet works only with workbooks", id="pdf-sheet"),
        pytest.param("growth.docx", lambda path: docx(path, GROWTH_REGULATORS),
                     {"artifact_outputs": {"formula/sheet/000001": "calc.json"}},
                     "unknown artifact key: formula/sheet/000001", id="docx-artifact"),
    ],
)
def test_invalid_format_options_are_refused_before_any_output(
        tmp_path, monkeypatch, name, build, options, reason):
    # GIVEN a PDF or DOCX, a requested Markdown path and an invalid format option
    monkeypatch.chdir(tmp_path)
    path = build(tmp_path / name)
    # WHEN the option reaches the public run path
    code, receipt, markdown = brewdoc.run(path, tmp_path / "out.md", **options)
    # THEN the normal receipt reports exit 1 and nothing is written
    assert (code, receipt["file_ok"], receipt["reason"], markdown, sorted(tmp_path.iterdir())) == (
        1, False, reason, "", [path],
    ), "invalid sheet selections or unknown artifacts must be refused before any write"


def test_argparse_syntax_errors_keep_exit_two():
    # GIVEN a repeatable option without its required value
    # WHEN argparse processes the invalid token sequence
    with pytest.raises(SystemExit) as raised:
        main(["book.xlsx", "--sheet"])
    # THEN the established argparse usage code is preserved
    assert raised.value.code == 2, "CLI syntax errors must remain distinct from receipt failures"
