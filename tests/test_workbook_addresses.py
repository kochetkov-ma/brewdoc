"""Addressed readable workbook output and its additive inspection evidence."""

import hashlib
import json
import re
import struct
import zipfile
from functools import partial
from pathlib import Path

import pytest
from python_calamine import CalamineWorkbook

import brewdoc
from brewdoc import common
from brewdoc._inspection_common import INSPECTION_LIMITS, InspectionContext
from brewdoc._inspection_workbook import inspect_workbook
from brewdoc.inspection import readable_projection
from test_biff import compound_book, compound_tree, record, stream
from test_biff12 import _cell, _record, _row, _wide
from test_inspect_workbook import _ods
from test_spreadsheets import formula_book
from test_workbook_fidelity import FIXTURES, fidelity_book


def body(markdown):
    """Return the readable sheets without metadata, contents or the inspection supplement."""
    readable = readable_projection(markdown)
    return readable[readable.index('<a id="brewdoc-sheet-'):]


def sheet_body(label, notes, columns="", rows="", after=""):
    """Declare one complete readable sheet from its notes, column letters, table rows and closing line."""
    table = ("| Row | %s |\n%s|\n%s" % (" | ".join(columns), "| --- " * (len(columns) + 1), rows),) * bool(columns)
    return '<a id="brewdoc-sheet-000001"></a>\n' + "\n\n".join(('## Sheet 1: "%s"' % label, *notes, *table)) + after


@pytest.mark.corpus
@pytest.mark.parametrize("selection, ordinals", [
    (None, (1, 2, 3, 4)), (("Chart", "Visible"), (4, 1)), (("Hidden",), (2,)),
])
def test_ods_styled_blank_tail_preserves_full_range_and_selected_ordinals(selection, ordinals):
    # GIVEN seven values and a styled repeat ending at the last worksheet column
    path = FIXTURES / "ods/calamine-any_sheets.ods"
    with zipfile.ZipFile(path) as archive:
        content = archive.read("content.xml")
    assert (hashlib.sha256(path.read_bytes()).hexdigest(), content.count(
        b'<table:table-cell table:number-columns-repeated="16383" table:style-name="ce1"/>')) == (
        "1aef869b5e34ad735010ca37a27fcf081824fd45d2af351542a74d03e3fed01d", 1,
    ), "fixture must contain the original single styled repeat"
    units = {
        1: '<a id="brewdoc-sheet-000001"></a>\n## Sheet 1: "Visible"\n\n'
           'Source range: A1:XFD5\n\n| Row | A | B |\n| --- | --- | --- |\n'
           '| 1 | 1 | 2 |\n| 2 | 3 | 4 |\n| 3 | 5 | 6 |\n| 4 |  |  |\n'
           '| 5 | This workbook contains 4 sheets: Visible, Hidden, VeryHidden and Chart |  |\n\n'
           'Explicit blanks: B5:XFD5.\n',
        2: '<a id="brewdoc-sheet-000002"></a>\n## Sheet 2: "Hidden"\n\nHidden sheet.\n\nEmpty sheet.\n',
        3: '<a id="brewdoc-sheet-000003"></a>\n## Sheet 3: "VeryHidden"\n\nHidden sheet.\n\nEmpty sheet.\n',
        4: '<a id="brewdoc-sheet-000004"></a>\n## Sheet 4: "Chart"\n\nEmpty sheet.\n',
    }
    # WHEN direct and inspected conversions select the same sheets
    direct, tally = brewdoc.render_book(path, sheets=selection)
    code, receipt, markdown = brewdoc.run(path, sheets=selection)
    # THEN the original extent remains visible as one blank range
    assert len(direct.encode()) <= 4096, "readable grid must fit within 4 KiB"
    assert (code, receipt["unit_keys"], tally["tables"], readable_projection(markdown),
            direct[direct.index('<a id="brewdoc-sheet-'):]) == (
        0, ["sheet/%06d" % n for n in ordinals], ordinals.count(1), direct,
        "\n".join(units[n] for n in ordinals),
    ), "sheet selection must preserve original keys and exact readable content"


@pytest.mark.parametrize("width, last", [(15, "Z"), (16, "AA")])
def test_ods_blank_only_rows_become_one_range_across_the_z_to_aa_boundary(tmp_path, width, last):
    # GIVEN two repeated rows with absent columns before the explicit blanks
    path = tmp_path / "tail.ODS"
    rows = ('<table:table-row table:number-rows-repeated="2"><table:table-cell table:number-columns-repeated="11"/>'
            f'<table:table-cell table:style-name="s" table:number-columns-repeated="{width}"/></table:table-row>')
    path.write_bytes(_ods(rows))
    with zipfile.ZipFile(path) as archive:
        assert archive.read("content.xml").count(rows.encode()) == 1, "one native row repeat is required"
    # WHEN the sheet without any value is rendered
    direct, _ = brewdoc.render_book(path)
    # THEN it is named empty and its blanks are one block
    assert body(direct) == sheet_body("Inputs", (
        "Hidden sheet.", "Empty sheet.", f"Source range: L1:{last}2", f"Explicit blanks: L1:{last}2.")) + "\n", (
        "absent columns must not join the explicit blanks")


@pytest.mark.parametrize("suffix", [".xlsx", ".xlsm"])
def test_offset_cells_keep_source_rows_generated_columns_errors_and_missing_caches(tmp_path, suffix):
    # GIVEN an offset value, an error, an explicit blank and a formula without cached result
    rows = ('<row r="5"><c r="C5" t="inlineStr"><is><t>offset</t></is></c>'
            '<c r="D5" t="e"><v>#DIV/0!</v></c><c r="E5" s="1"/><c r="F5"><f>1+2</f></c></row>'
            '<row r="7"><c r="D7"><v>42</v></c></row>')
    path = fidelity_book(tmp_path / ("offset" + suffix), rows=rows, label="Bob's Inputs")
    assert path.suffix == suffix, "the source must exercise the selected supported workbook extension"
    # WHEN the public renderer generates readable source-addressed cells
    markdown, tally = brewdoc.render_book(path)
    body = markdown[markdown.index('<a id="brewdoc-sheet-'):]
    # THEN generated headers do not consume the first source row as a table header
    assert (body, tally["sheets"], tally["tables"]) == (
        '<a id="brewdoc-sheet-000001"></a>\n## Sheet 1: "Bob\'s Inputs"\n\n'
        'Source range: C5:F7\n\n| Row | C | D | E | F |\n| --- | --- | --- | --- | --- |\n'
        '| 5 | offset | #DIV/0! |  | [missing cached result] |\n'
        '| 6 |  |  |  |  |\n| 7 |  | 42 |  |  |\n\nExplicit blanks: E5.\n', 1, 1,
    ), "row numbers and column letters must give every value its source address"


def test_column_aa_far_row_and_large_sparse_ranges_do_not_allocate_blank_rectangle(tmp_path):
    # GIVEN widely separated values that would require billions of empty table cells
    rows = ('<row r="5"><c r="C5" t="inlineStr"><is><t>offset</t></is></c></row>'
            '<row r="100"><c r="AA100"><v>42</v></c></row>'
            '<row r="1048576"><c r="XFD1048576"><v>7</v></c></row>')
    path = fidelity_book(tmp_path / "sparse.xlsx", rows=rows, label="Inputs")
    with zipfile.ZipFile(path) as archive:
        worksheet = archive.read("xl/worksheets/sheet1.xml").decode()
    assert '<c r="XFD1048576">' in worksheet, (
        "the source must contain a real far corner rather than only a declared large dimension")
    # WHEN source records are projected without allocating the dense empty rectangle
    markdown, _tally = brewdoc.render_book(path)
    # THEN original coordinates survive with explicit sparse gap disclosure
    assert markdown[markdown.index('<a id="brewdoc-sheet-'):] == (
        '<a id="brewdoc-sheet-000001"></a>\n## Sheet 1: "Inputs"\n\n'
        'Source range: C5:XFD1048576\n\n'
        'Runs of more than 3 empty rows or columns are omitted.\n\n'
        '| Row | C | AA | XFD |\n| --- | --- | --- | --- |\n'
        '| 5 | offset |  |  |\n| 100 |  | 42 |  |\n| 1048576 |  |  | 7 |\n'
    ), "large empty spans must remain bounded without renumbering populated source cells"


DATE_ROWS = "| 1 | 2021-01-01 | 15 |\n| 2 | 2021-01-02 | 16 |\n| 3 | 255:10:10 | 17 |\n"
FACT_ROWS = ('<row r="1"><c r="A1" s="1"><v>45366</v></c><c r="B1"><v>1</v></c><c r="C1"><v>2</v></c></row>'
             '<row r="2"><c r="A2" t="e"><v>#DIV/0!</v></c><c r="B2" s="1"/><c r="C2"><f>1+2</f></c></row>')


@pytest.mark.corpus
@pytest.mark.parametrize("source, expected", [
    pytest.param(lambda folder: FIXTURES / "xlsx/calamine-date.xlsx",
                 sheet_body("Sheet1", ("Source range: A1:B3",), "AB", DATE_ROWS), id="xlsx"),
    pytest.param(lambda folder: FIXTURES / "xls/calamine-date.xls",
                 sheet_body("Sheet1", ("Source range: A1:B3",), "AB", DATE_ROWS), id="xls"),
    pytest.param(lambda folder: FIXTURES / "xlsb/calamine-date.xlsb",
                 sheet_body("Sheet1", ("Source range: A1:B3",), "AB", DATE_ROWS), id="xlsb"),
    pytest.param(lambda folder: FIXTURES / "ods/calamine-date.ods", sheet_body(
        "Sheet1", ("Source range: A1:B4",), "AB", "| 1 | 2021-01-01 | 15 |\n| 2 | 2021-01-01T10:10:10 | 16 |\n"
        "| 3 | 10:10:10 | 17 |\n| 4 | 10:10:10.123456 | 18 |\n"), id="ods"),
    pytest.param(lambda folder: fidelity_book(folder / "facts.xlsx", rows=FACT_ROWS, label="S"), sheet_body(
        "S", ("Source range: A1:C2",), "ABC", "| 1 | 2024-03-15 | 1 | 2 |\n"
        "| 2 | #DIV/0! |  | [missing cached result] |\n", "\nExplicit blanks: B2.\n"), id="late-native-facts"),
])
def test_cut_inspection_report_keeps_every_row_date_and_native_fact(tmp_path, monkeypatch, source, expected):
    # GIVEN a report limit that stops inspection early
    path = source(tmp_path)
    monkeypatch.setitem(INSPECTION_LIMITS, "report_bytes", 12_000)
    exhausted = brewdoc.inspect_document(path)["limits"]["exhausted"]
    assert {item["limit"] for item in exhausted} == {"report_bytes"}, "the report must be cut before rendering"
    # WHEN the service and the direct renderer convert the same source
    code, _receipt, markdown = brewdoc.run(path)
    direct, _tally = brewdoc.render_book(path)
    # THEN both show the complete sheet, because readable cells do not depend on report capacity
    assert (code, body(markdown), body(direct)) == (0, expected, expected), (
        "a full report must never remove rows, dates, errors, blanks or missing-cache markers")


@pytest.mark.parametrize("cell, shown", [
    ('<c r="J20000" t="inlineStr"><is><t>note</t></is></c>', sheet_body(
        "Plan", ("Source range: A1:J20000", "Runs of more than 3 empty rows or columns are omitted."), "AJ",
        "| 1 | 2024-03-15 |  |\n| 20000 |  | note |\n")),
    *((cell, sheet_body("Plan", ("Source range: A1:J20000",), "A", "| 1 | 2024-03-15 |\n",
                        "\nExplicit blanks: J20000.\n"))
      for cell in ('<c r="J20000" s="1"/>', '<c r="J20000" t="e"><v></v></c>', '<c r="J20000" t="d"><v/></c>')),
], ids=["note", "leftover-formatting", "empty-error", "empty-date"])
def test_distant_cell_keeps_the_date_format_of_nearby_cells(tmp_path, monkeypatch, cell, shown):
    # GIVEN a date and one distant cell that stretches the range far above the limit of filled cells
    path = fidelity_book(tmp_path / "plan.xlsx", label="Plan", rows=(
        '<row r="1"><c r="A1" s="1"><v>45366</v></c></row><row r="20000">%s</row>' % cell))
    monkeypatch.setattr("brewdoc._inspection_workbook.MAX_GRID_CELLS", 2)
    # WHEN the sheet is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN the date stays a date, because only filled cells count towards the limit
    assert (code, body(markdown)) == (0, shown), "a distant cell must not turn dates into serial numbers"


def test_a_million_styled_blank_rows_are_one_range_beside_the_value(tmp_path):
    # GIVEN one value above a million styled blank rows, as spreadsheets store whole-sheet formatting
    path = tmp_path / "styled.ods"
    path.write_bytes(_ods(
        '<table:table-row><table:table-cell office:value-type="float" office:value="7"/></table:table-row>'
        '<table:table-row table:number-rows-repeated="1048000"><table:table-cell table:style-name="s" '
        'table:number-columns-repeated="1024"/></table:table-row>'))
    # WHEN the sheet is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN the blanks are complete without spending any cell limit
    assert (code, body(markdown)) == (0, sheet_body(
        "Inputs", ("Hidden sheet.", "Source range: A1:AMJ1048001"), "A", "| 1 | 7 |\n",
        "\nExplicit blanks: A2:AMJ1048001.\n")), "a repeated blank block must be neither expanded nor lost"


UNMARKED = ("All stored values are shown, but formula errors, missing cached results, units, raised or lowered text, "
            "merged ranges and explicit blanks may be unmarked and appear empty or as 0: %s.")
MISSING = ("Values may be missing%s: %s. Also, formula errors, missing cached results, units, raised or lowered text, "
           "merged ranges and explicit blanks may be unmarked and appear empty or as 0.")


def edited(path, source, edits=(), members=(), without=()):
    """Copy an archive with one replacement in each named member, with added or replaced members and without some."""
    with zipfile.ZipFile(source) as archive:
        parts = {name: archive.read(name) for name in archive.namelist() if name not in without}
    for name, old, new in edits:
        assert parts[name].count(old) == 1, "the source must have one insertion point in " + name
        parts[name] = parts[name].replace(old, new)
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in {**parts, **dict(members)}.items():
            archive.writestr(name, data)
    return path


def module_book(path, sheet_records, *, module=True):
    """Add sheet records, and a VBA module sheet before the data sheet, to the public dated XLSB fixture."""
    first = _record(143)
    module_sheet = _record(156, struct.pack("<II", 2, 99) + b"\xff" * 4 + _wide("Module1")) if module else b""
    with zipfile.ZipFile(FIXTURES / "xlsb/calamine-date.xlsb") as source, zipfile.ZipFile(path, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            replacement = {"xl/workbook.bin": (first, first + module_sheet),
                           "xl/worksheets/sheet1.bin": (_record(146), sheet_records + _record(146))}.get(info.filename)
            if replacement is not None:
                assert data.count(replacement[0]) == 1, "the fixture must have one insertion point in " + info.filename
                data = data.replace(*replacement)
            target.writestr(info.filename, data)
    return path


@pytest.mark.corpus
@pytest.mark.parametrize("row, cell, expected", [
    (3, _record(3, _cell(0, b"\x07")), sheet_body(
        "Sheet1", ("Source range: A1:B4",), "AB", DATE_ROWS + "| 4 | #DIV/0! |  |\n")),
    (1048575, _record(5, _cell(1, struct.pack("<d", 7))), sheet_body(
        "Sheet1", ("Source range: A1:B1048576", "Runs of more than 3 empty rows or columns are omitted."), "AB",
        DATE_ROWS + "| 1048576 |  | 7 |\n")),
], ids=["error", "distant-value"])
def test_vba_module_sheet_does_not_detach_native_cells_from_their_xlsb_sheet(tmp_path, row, cell, expected):
    # GIVEN a module sheet that takes the first source ordinal but is absent from calamine's sheet list
    path = module_book(tmp_path / "module.xlsb", _row(row) + cell)
    # WHEN the data sheet is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN its cells come from the sheet with that name
    assert (code, body(markdown)) == (0, expected), "a shifted ordinal must not empty the sheet or hide its errors"


def recased_book(path):
    """Add an error and a blank to the dated XLSB fixture, then store its sheet part in another letter case."""
    cells = _row(3) + _record(3, _cell(0, b"\x07")) + _record(1, _cell(1, b""))
    cells += _row(4) + _record(5, _cell(0, struct.pack("<d", 7)))
    with zipfile.ZipFile(module_book(path.with_name("plain.xlsb"), cells, module=False)) as source:
        with zipfile.ZipFile(path, "w") as target:
            for info in source.infolist():
                target.writestr(info.filename.replace("worksheets/sheet1", "Worksheets/Sheet1"), source.read(info))
    return path


def early_book(path):
    """Write an ODS percentage above an invalid repeat count and a formula error below it."""
    path.write_bytes(_ods(
        '<table:table-row><table:table-cell office:value-type="percentage" office:value="0.07"/></table:table-row>'
        '<table:table-row><table:table-cell table:number-columns-repeated="0"/></table:table-row>'
        '<table:table-row><table:table-cell table:formula="of:=1/0" office:value-type="float" office:value="0" '
        'calcext:value-type="error"><text:p>#DIV/0!</text:p></table:table-cell></table:table-row>'))
    return path


def outside_book(path):
    """Write an XLSX error, a missing result and a number after the only row element."""
    return fidelity_book(path, label="Inputs", rows=(
        '<row r="1"><c r="A1"><v>1</v></c></row><c r="A2" t="e"><v>#DIV/0!</v></c>'
        '<c r="A3"><f>1+2</f></c><c r="A4"><v>5</v></c>'))


def cut_book(path, sheet_type=0, extra=b""):
    """Write a BIFF8 sheet without its end record, so that zeros follow its last row. calamine does not notice."""
    source = stream(record(0x0203, struct.pack("<HHHd", 0, 0, 0, 5)) + extra, sheet_name="In", sheet_type=sheet_type)[:-4]
    assert len(source) % 4 == 0, "calamine reads the zeros as whole empty records"
    path.write_bytes(compound_book(source))
    return path


def trailing_book(path):
    """Write numbers, an error and a blank as BIFF8 with 100 bytes behind the container, which calamine ignores."""
    at = lambda row, column: struct.pack("<HHH", row, column, 0)
    path.write_bytes(compound_book(stream(
        record(0x0203, at(0, 0) + struct.pack("<d", 5)) + record(0x0205, at(0, 1) + b"\x07\1")
        + record(0x0201, at(1, 0)) + record(0x0203, at(1, 1) + struct.pack("<d", 6)))) + bytes(100))
    return path


@pytest.mark.corpus
@pytest.mark.parametrize("build, name, expected", [
    (recased_book, "case.xlsb", sheet_body("Sheet1", ("Source range: A1:B5",), "AB",
                                           DATE_ROWS + "| 4 | #DIV/0! |  |\n| 5 | 7 |  |\n", "\nExplicit blanks: B4.\n")),
    (early_book, "early.ods", sheet_body("Inputs", (
        "Hidden sheet.", UNMARKED % "native reader failed: content.xml: invalid ODS repeated column count",
        "Source range: A1:A3"), "A", "| 1 | 7% |\n| 2 |  |\n| 3 | 0 |\n")),
    (lambda path: edited(path, FIXTURES / "xlsb/calamine-date.xlsb", without=("[Content_Types].xml",)), "types.xlsb",
     sheet_body("Sheet1", ("Source range: A1:B3",), "AB", DATE_ROWS)),
    (lambda path: edited(path, FIXTURES / "xlsb/calamine-date.xlsb", [
        ("[Content_Types].xml", b"application/vnd.ms-excel.worksheet", b"application/octet-stream")]), "type.xlsb",
     sheet_body("Sheet1", ("Source range: A1:B3",), "AB", DATE_ROWS)),
    (lambda path: edited(path, FIXTURES / "xlsb/calamine-date.xlsb", [
        ("xl/_rels/workbook.bin.rels", b"</Relationships>", b'<Relationship Id="s9" Type="http://schemas.openxmlformats.org/'
         b'officeDocument/2006/relationships/sharedStrings" Target="../../../x.bin" TargetMode="External"/></Relationships>')]),
     "linked.xlsb", sheet_body("Sheet1", ("Source range: A1:B3",), "AB", DATE_ROWS)),
    (lambda path: edited(path, fidelity_book(path.with_name("one.xlsx"), '<row r="1"><c r="A1"><v>1</v></c></row>', "S"),
                         members=[("xl/worksheets/SHEET1.XML", "<worksheet/>")]), "two.xlsx",
     sheet_body("S", ("Source range: A1:A1",), "A", "| 1 | 1 |\n")),
    (outside_book, "outside.xlsx", sheet_body("Inputs", (
        MISSING % (" at A2, A3", "worksheet cell outside a row"), "Source range: A1:A4"), "A",
        "| 1 | 1 |\n| 2 |  |\n| 3 |  |\n| 4 | 5 |\n")),
    (trailing_book, "trailing.xls", sheet_body("Bob's input", (
        UNMARKED % "native reader failed: truncated CFB sector", "Source range: A1:B2"), "AB",
        "| 1 | 5 |  |\n| 2 |  | 6 |\n")),
    (cut_book, "cut.xls", sheet_body("In", (
        MISSING % ("", "XLS sheet stops before its end record"), "Source range: A1:A1"), "A", "| 1 | 5 |\n")),
    (partial(cut_book, extra=record(0x0809, struct.pack("<HH", 0x0600, 0x20) + bytes(12)) + record(0x000A)), "drawn.xls",
     sheet_body("In", (MISSING % ("", "XLS sheet stops before its end record"), "Source range: A1:A1"), "A", "| 1 | 5 |\n")),
    (partial(cut_book, sheet_type=2), "chart.xls", sheet_body("In", ("Chart sheet, no cells.",)) + "\n"),
], ids=["part-in-another-letter-case", "invalid-repeat-count", "no-content-types", "wrong-content-type",
        "strings-outside-the-package",
        "part-name-in-two-letter-cases", "cells-outside-a-row", "bytes-behind-the-container", "sheet-without-its-end", "sheet-with-a-chart-without-its-end",
        "chart-sheet-without-its-end"])
def test_unusual_sources_keep_every_value_and_name_what_native_reading_missed(tmp_path, build, name, expected):
    # GIVEN a package that calamine reads although it is damaged, or a sheet that the native reader reads only in part
    path = build(tmp_path / name)
    # WHEN it is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN the sheet is complete, or a notice stands above the values of calamine and tells whether one may be missing
    assert (code, body(markdown)) == (0, expected), "an error or a blank must not disappear without the notice"


@pytest.mark.corpus
def test_xlsb_without_content_types_reads_as_the_intact_workbook(tmp_path):
    # GIVEN a workbook with shared strings, errors, dates and several sheets, and its copy without content types
    source = FIXTURES / "xlsb/calamine-issues.xlsb"
    path = edited(tmp_path / "issues.xlsb", source, without=("[Content_Types].xml",))
    # WHEN both are rendered
    actual, expected = (body(brewdoc.render_book(book)[0]) for book in (path, source))
    # THEN the relationships are enough to find every part, so no notice stands above the first sheet
    first = sheet_body("datatypes", ("Source range: A1:A6",), "A", "| 1 | 1 |\n| 2 | 1.5 |\n| 3 | ab |\n| 4 | false |\n"
                       "| 5 | test |\n| 6 | 2016-10-20 |\n")
    assert (actual, actual[:len(first)]) == (expected, first), "an XLSB must not lose its strings, dates or errors"


def test_text_that_only_looks_like_a_lost_pdf_glyph_stays_in_cells_and_sheet_names(tmp_path):
    # GIVEN a hidden sheet whose name and cells hold a glyph marker, a private-use character and a Czech word
    name = "Font (cid:12) \ue001"
    path = fidelity_book(tmp_path / "glyphs.xlsx", '<row r="1"><c r="A1" t="str"><v>see (cid:12)\u00a0here</v></c>'
                         '<c r="B1" t="str"><v>\ue001 šest</v></c></row>', name)
    edited(path, path, [("xl/workbook.xml", b'sheetId="1"', b'sheetId="1" state="hidden"')])
    # WHEN it is converted
    code, receipt, markdown = brewdoc.run(path)
    # THEN all of it is printed as stored, the summary has the name that --sheet accepts, and only real losses count
    assert (code, body(markdown), [line for line in markdown.split("\n") if line.startswith("- Hidden sheets")],
            receipt["broken_ligature_words"], {key: count for key, count in receipt["dropped"].items() if count}) == (
        0, sheet_body(name, ("Hidden sheet.", "Source range: A1:B1"), "AB", "| 1 | see (cid:12) here | \ue001 šest |\n"),
        ["- Hidden sheets: 1 (`%s`)" % name], 0, {"nbsp": 1}), "a workbook has characters, no glyphs without a name"


@pytest.mark.corpus
@pytest.mark.parametrize("selection, lines", [
    (None, ["- Hidden sheets: 2 (`Sheet2`, `Sheet3`)"]),
    (("Sheet1", "Sheet3", "Sheet4", "Sheet5", "Sheet6"), [
        "- Hidden sheets: 2 (`Sheet2`, `Sheet3`)", "- Sheets left out by --sheet: 3 (`Sheet2`, `Sheet7`, `Sheet8`)"]),
], ids=["all", "selected"])
def test_summary_names_the_hidden_and_unselected_sheets_of_an_xlsb(tmp_path, selection, lines):
    # GIVEN an XLSB of eight sheets with a hidden and a very hidden one
    path = edited(tmp_path / "hidden.xlsb", FIXTURES / "xlsb/calamine-issue127.xlsb", [
        ("xl/workbook.bin", struct.pack("<II", 0, number) + _wide("rId%d" % number) + name,
         struct.pack("<II", state, number) + _wide("rId%d" % number) + name)
        for number, state in ((2, 1), (3, 2)) for name in (_wide("Sheet%d" % number),)])
    # WHEN it is converted and inspected
    code, _receipt, markdown = brewdoc.run(path, sheets=selection)
    places = [(item["location"]["part"], item["location"]["sheet"], item["location"]["sheet_ordinal"])
              for item in brewdoc.inspect_document(path)["findings"] if item["kind"] == "sheet"]
    # THEN each name stands once in the summary and each sheet record has its name and place
    assert (code, [line for line in markdown.split("\n") if line.startswith(("- Hidden sheets", "- Sheets left"))],
            places) == (0, lines, [("xl/workbook.bin", "Sheet%d" % number, number) for number in range(1, 9)]), (
        "a reader must learn which sheets the text or the workbook hides")


def test_extension_of_a_string_item_is_no_text_of_its_cell(tmp_path):
    # GIVEN plain and raised inline strings whose extension list holds a text element
    extension = "<extLst><ext><t>HIDDEN</t></ext></extLst>"
    raised = '<r><t>m</t></r><r><rPr><vertAlign val="superscript"/></rPr><t>2</t></r>'
    path = fidelity_book(tmp_path / "extension.xlsx", '<row r="1">%s</row>' % "".join(
        '<c r="%s1" t="inlineStr"><is>%s%s</is></c>' % (column, text, extension)
        for column, text in (("A", "<t>plain</t>"), ("B", raised))), "Data")
    # WHEN the workbook is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN only the runs and the text of each item are shown
    assert (code, body(markdown)) == (0, sheet_body("Data", ("Source range: A1:B1",), "AB", "| 1 | plain | m² |\n")), (
        "Excel does not show the text of an extension")


def test_unselected_sheets_do_not_spend_the_budget_of_a_selected_sheet(tmp_path, monkeypatch):
    # GIVEN a workbook whose sheets together exceed the element limit that the selected sheet fits
    path = formula_book(tmp_path / "book.xlsx")
    complete = body(brewdoc.render_book(path, sheets=("Calc",))[0])
    monkeypatch.setitem(common.ZIP_XML_LIMITS, "total_elements", 40)
    exhausted = brewdoc.inspect_document(path)["limits"]["exhausted"]
    assert {item["limit"] for item in exhausted} == {"zip.total_elements"}, "all sheets together must exceed the limit"
    # WHEN only that sheet is requested
    code, _receipt, markdown = brewdoc.run(path, sheets=("Calc",))
    # THEN it is identical to the unlimited result, with no notice about other sheets
    assert (code, body(markdown)) == (0, complete), "a selected sheet must not depend on the size of the others"


def cut_part(path, change):
    """Change the sheet part of the dated XLSB fixture."""
    part = "xl/worksheets/sheet1.bin"
    with zipfile.ZipFile(FIXTURES / "xlsb/calamine-date.xlsb") as archive:
        sheet = change(archive.read(part))
    return edited(path.with_suffix(".xlsb"), FIXTURES / "xlsb/calamine-date.xlsb", members=[(part, sheet)])


FAR_ROWS = ('<row r="1"><c r="A1"><v>1</v></c><c r="B1" t="s"><v>99</v></c></row>'
            '<row r="1048576"><c r="XFD1048576"><v>2</v></c></row>')


@pytest.mark.corpus
@pytest.mark.parametrize("build, limits, reason", [
    pytest.param(lambda path: fidelity_book(path, rows=FAR_ROWS, label="Sheet1"), {},
                 "unreadable cells in a range above 2000000 cells", id="unreadable-cell-in-huge-range"),
    pytest.param(lambda path: fidelity_book(path, label="Sheet1", rows=(
                     '<row r="1"><c r="A1"><v>1</v></c></row><row r="2001"><c r="ALL2001" t="s"><v>99</v></c></row>')), {},
                 "unreadable cells in a range above 2000000 cells", id="distant-unreadable-cell"),
    *(pytest.param(lambda path, change=change: cut_part(path, change), {},
                   "XLSB sheet part stops before the end of its cells", id=name) for name, change in (
        ("xlsb-cut-behind-a-row", lambda sheet: (
            sheet[:sheet.index(_record(145))] + _record(145) + _row(0) + _record(5, _cell(0, bytes(8))))),
        ("xlsb-empty-part", lambda sheet: b""),
        ("xlsb-end-of-cells-lost", lambda sheet: sheet.replace(_record(146), b"")),
        ("xlsb-link-to-another-part", lambda sheet: _record(159, bytes(8)) + _record(160)))),
    pytest.param(lambda path: edited(path, FIXTURES / "xlsx/calamine-date.xlsx", [
                     ("xl/_rels/workbook.xml.rels", b"worksheets/sheet1.xml", b"styles.xml")]), {},
                 "worksheet target is not a sheet part", id="xlsx-link-to-another-part"),
    pytest.param(lambda path: edited(path.with_suffix(".xlsb"), FIXTURES / "xlsb/calamine-date.xlsb",
                                     without=("_rels/.rels",)), {},
                 "native reader failed: OOXML part is missing: _rels/.rels", id="xlsb-without-its-root-link"),
    pytest.param(lambda path: fidelity_book(
                     path, rows='<row r="2"><c r="A2"><v>1</v></c></row><c><v>7</v></c>', label="Sheet1"), {},
                 "worksheet cell outside a row", id="cell-after-the-last-row"),
    pytest.param(lambda path: fidelity_book(
                     path, rows='<c r=""><v>7</v></c><row r="2"><c r="A2"><v>1</v></c></row>', label="Sheet1"), {},
                 "worksheet cell outside a row", id="cell-before-the-first-row"),
    pytest.param(lambda path: fidelity_book(path, rows='<row r="1">%s</row>' % ("<c><v>1</v></c>" * 20), label="Sheet1"),
                 {"document_elements": 30}, "native zip.document_elements limit 30 reached; select smaller sheets with --sheet",
                 id="xlsx-part-above-limit"),
    pytest.param(lambda path: module_book(path.with_suffix(".xlsb"), _row(3) + b"".join(
                     _record(1, _cell(column, b"")) for column in range(2000)), module=False), {"member_bytes": 20_000},
                 "native zip.member_bytes limit 20000 reached; select smaller sheets with --sheet", id="xlsb-part-above-limit"),
])
def test_sheet_that_could_lose_cells_is_refused_by_name(tmp_path, monkeypatch, build, limits, reason):
    # GIVEN a sheet whose cells neither calamine nor the native scan can supply completely
    path = build(tmp_path / "lost.xlsx")
    monkeypatch.setattr(common, "ZIP_XML_LIMITS", {**common.ZIP_XML_LIMITS, **limits})
    # WHEN it is converted
    code, receipt, markdown = brewdoc.run(path)
    # THEN no partial table leaves the converter, and only a sheet above a limit is called too large
    hint = {True: "The sheet is too large or too complex. Split it, or choose other sheets with --sheet.",
            False: "The sheet is damaged. Open the workbook in its own program and save it again, or choose other sheets "
                   "with --sheet."}[bool(limits)]
    assert (code, receipt["reason"], receipt["hint"], markdown) == (
        1, "sheet 'Sheet1' cannot be rendered completely: " + reason, hint, ""), (
        "a possibly incomplete sheet must be refused with its name, limit and next step")


@pytest.mark.parametrize("sheets, expected", [
    (None, (1, "sheet 'Calc' cannot be rendered completely: native cells limit 6 reached; "
               "select smaller sheets with --sheet")),
    (("Inputs",), (0, "sheet rendered: 1 sheets, 1 tables, 0 text regions, 0 column splits")),
], ids=["whole-workbook", "one-sheet"])
def test_filled_cells_above_the_limit_are_refused_unless_a_smaller_sheet_is_selected(
        tmp_path, monkeypatch, sheets, expected):
    # GIVEN three filled cells on the first sheet and four on the second, with a limit between
    path = formula_book(tmp_path / "book.xlsx")
    monkeypatch.setattr("brewdoc._inspection_workbook.MAX_GRID_CELLS", 6)
    # WHEN the workbook or only its first sheet is converted
    code, receipt, _markdown = brewdoc.run(path, sheets=sheets)
    # THEN unselected sheets do not count and the refusal names the way out
    assert (code, receipt["reason"]) == expected, "the cell limit must refuse and never cut a sheet"


@pytest.mark.corpus
def test_xlsb_row_number_beyond_the_sheet_is_refused_instead_of_printed_empty(tmp_path):
    # GIVEN a sheet whose only row has a number at which calamine stops without an error
    path = tmp_path / "row.xlsb"
    with zipfile.ZipFile(FIXTURES / "xlsb/calamine-date.xlsb") as source, zipfile.ZipFile(path, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == "xl/worksheets/sheet1.bin":
                rows = _record(145) + _row(1_048_576) + _record(5, _cell(0, struct.pack("<d", 9)))
                data = data[:data.index(_record(145))] + rows + data[data.index(_record(146)):]
            target.writestr(info.filename, data)
    # WHEN it is converted
    code, receipt, markdown = brewdoc.run(path)
    # THEN the stored value is neither lost silently nor given an address that no sheet has
    assert (code, receipt["reason"], markdown) == (
        1, "sheet 'Sheet1' cannot be rendered completely: BIFF12 cell coordinates exceed the worksheet bounds", ""), (
        "a sheet with a stored value must never be printed empty")


@pytest.mark.corpus
def test_short_xlsb_cells_keep_their_errors_in_the_table(tmp_path):
    # GIVEN an error and a value in the short records that name no column
    path = module_book(tmp_path / "short.xlsb", _row(3) + _record(5, _cell(0, struct.pack("<d", 4)))
                       + _record(14, bytes(4) + b"\x07") + _record(16, bytes(4) + struct.pack("<d", 5)), module=False)
    # WHEN the workbook is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN both stand behind the cell before them, although calamine returns the error as an empty string
    assert (code, body(markdown)) == (0, sheet_body(
        "Sheet1", ("Source range: A1:C4",), "ABC",
        "| 1 | 2021-01-01 | 15 |  |\n| 2 | 2021-01-02 | 16 |  |\n| 3 | 255:10:10 | 17 |  |\n| 4 | 4 | #DIV/0! | 5 |\n")), (
        "an error in a short record must not look like an empty cell")


def number_stream(*numbers, version=0x0600):
    """Write numbers into column A and an error behind the last, on a sheet with the same name in every workbook."""
    return stream(b"".join(record(0x0203, struct.pack("<HHHd", row, 0, 0, number)) for row, number in enumerate(numbers))
                  + record(0x0205, struct.pack("<HHHBB", len(numbers), 0, 0, 7, 1)), version=version)


@pytest.mark.parametrize("entries, documents", [
    ([("Workbook", number_stream(1), 2, None), ("MBD01", None, None, 3), ("Workbook", number_stream(5, 6), None, None)],
     [("book.xls", None, [1, "#DIV/0!"], ["MBD01.xls"]), ("MBD01.xls", 1, [5, 6, "#DIV/0!"], [])]),
    ([("MBD01", None, 3, 2), ("Workbook", number_stream(5, 6), None, None), ("Workbook", number_stream(1), None, None)],
     [("book.xls", None, [1, "#DIV/0!"], ["MBD01.xls"]), ("MBD01.xls", 1, [5, 6, "#DIV/0!"], [])]),
    ([("Workbook", number_stream(1), 2, None), ("MBD01", None, None, 3), ("Workbook", number_stream(5, 6), 4, None),
      ("MBD02", None, None, 5), ("Workbook", number_stream(7, 8, 9), None, None)],
     [("book.xls", None, [1, "#DIV/0!"], ["MBD01.xls"]), ("MBD01.xls", 1, [5, 6, "#DIV/0!"], ["MBD01/MBD02.xls"]),
      ("MBD01/MBD02.xls", 2, [7, 8, 9, "#DIV/0!"], [])]),
    ([("Book", number_stream(5, 6, version=0x0500), 2, None), ("Workbook", number_stream(1), None, None)],
     [("book.xls", None, [5, 6, "#DIV/0!", 1, "#DIV/0!"], [])]),
], ids=["host-first", "embedded-first", "two-levels", "one-file-for-two-excel-versions"])
def test_xls_table_holds_only_the_workbook_of_the_file_and_the_report_names_every_embedded_one(
        tmp_path, entries, documents):
    # GIVEN several workbook streams whose sheets have the same name and share addresses
    path = tmp_path / "book.xls"
    path.write_bytes(compound_tree(*entries))
    # WHEN the file is converted and inspected
    code, _receipt, markdown = brewdoc.run(path)
    report = brewdoc.inspect_document(path)
    ids = [None, *(item["id"] for item in report["documents"])]
    found = [(item["name"], ids.index(item["parent"]) or None,
              [cell["details"]["value"] for cell in report["findings"]
               if (cell["document"], cell["kind"]) == (item["id"], "cell")],
              [part["target"] for part in report["findings"]
               if (part["document"], part["kind"]) == (item["id"], "embedded-document")])
             for item in report["documents"]]
    # THEN the table is that of the file alone, and each embedded workbook is a complete document of its own
    assert (code, body(markdown), found, {row["status"] for row in report["coverage"]}) == (0, sheet_body(
        "Bob's input", ("Source range: A1:A2",), "A", "| 1 | 1 |\n| 2 | #DIV/0! |\n"), documents, {"complete"}), (
        "cells of an embedded workbook must be neither shown as the file's own nor lost")


def test_embedded_workbook_above_the_document_limit_is_named_and_keeps_the_cells_of_the_file():
    # GIVEN a file with an embedded workbook and a limit that admits one document
    source = compound_tree(("MBD01", None, 3, 2), ("Workbook", number_stream(5), None, None),
                           ("Workbook", number_stream(1), None, None))
    context = InspectionContext(limits={"documents": 1})
    document = context.document(source, "book.xls", parent=None, location={"kind": "source"})
    # WHEN the file is inspected
    inspect_workbook(source, "book.xls", context, document)
    # THEN the omission is explicit and nothing of the embedded workbook is attributed to the file
    attachments = context.coverage[document, "attachments"]
    assert ([item["details"]["value"] for item in context.findings if item["kind"] == "cell"],
            attachments["status"], [item["path"] for item in attachments["locations"]]) == (
        [1.0, "#DIV/0!"], "unavailable", ["MBD01/Workbook"]), "a limit must never mix or silently drop documents"


SHAPE = ('<draw:%s xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0">'
         '<draw:text-box><text:p>BOX</text:p></draw:text-box></draw:%s>')
FRAME, CUSTOM = SHAPE % ("frame", "frame"), SHAPE % ("custom-shape", "custom-shape")
COMMENT = "<office:annotation><text:p>Ask Bob</text:p></office:annotation>"
RUBY = "<text:ruby><text:ruby-base>BASE</text:ruby-base><text:ruby-text>GUIDE</text:ruby-text></text:ruby>"
ONE = '<table:table-cell office:value-type="float" office:value="1"/>'
STRING, EURO = ' office:value-type="string"', ' office:value-type="currency" office:currency="EUR" office:value="12"'


@pytest.mark.parametrize("after, tail", [(ONE, " 1 |"), ("", "")], ids=["inside", "edge"])
@pytest.mark.parametrize("attributes, content, shown, others", [
    ("", "<text:p>untyped</text:p>", "untyped", ()), ("", COMMENT + "<text:p>Rent</text:p>", "Rent", ("Ask Bob",)),
    ("", FRAME, "", ("BOX",)), ("", CUSTOM, "", ("BOX",)), ("", CUSTOM + "<text:p>Rent</text:p>", "Rent", ("BOX",)),
    ("", "<text:p>Left" + FRAME + "Right</text:p>", "LeftRight", ("BOX",)),
    ("", "<text:p>" + RUBY + "</text:p>", "BASE", ("GUIDE",)),
    (STRING, FRAME + "<text:p>Rent</text:p>", "Rent", ("BOX",)), (EURO, FRAME + "<text:p>12 EUR</text:p>", "12 EUR", ("BOX",)),
], ids=["untyped", "comment", "frame", "shape", "shape-before-text", "shape-in-text", "ruby", "typed", "currency"])
def test_ods_cell_shows_its_own_text_without_shapes_comments_and_phonetic_guides(
        tmp_path, attributes, content, shown, others, after, tail):
    # GIVEN a cell whose text calamine leaves out or mixes with the text of a shape, above a row that keeps its column
    path = tmp_path / "text.ods"
    path.write_bytes(_ods("<table:table-row>%s<table:table-cell%s>%s</table:table-cell>%s</table:table-row>"
                          "<table:table-row>%s</table:table-row>" % (ONE, attributes, content, after, ONE * 2)))
    # WHEN it is converted and inspected
    code, _receipt, markdown = brewdoc.run(path)
    report = [item["text"] for item in brewdoc.inspect_document(path)["findings"]
              if item["kind"] in ("xml-text", "xml-tail")]
    # THEN the table holds the text of the cell and nothing else, and the report keeps the rest
    assert (code, body(markdown).split("\n")[-3]) == (0, "| 1 | 1 | %s |%s" % (shown, tail)), (
        "own text must be neither lost nor joined with other text")
    assert report == list(others), (
        "text left out of the cell must be in the inspection report exactly once")


def test_styled_ods_cell_that_holds_only_a_shape_is_an_explicit_blank(tmp_path):
    # GIVEN a formatted cell without text of its own under a shape
    path = tmp_path / "shape.ods"
    path.write_bytes(_ods('<table:table-row>%s<table:table-cell table:style-name="s">%s</table:table-cell>'
                          '</table:table-row>' % (ONE, FRAME)))
    # WHEN it is converted
    markdown, _tally = brewdoc.render_book(path)
    # THEN it is listed like every other formatted cell without a value
    assert body(markdown) == sheet_body("Inputs", ("Hidden sheet.", "Source range: A1:B1"), "A", "| 1 | 1 |\n",
                                        "\nExplicit blanks: B1.\n"), "a shape must not turn a blank cell into text"


def test_empty_cell_outside_a_row_refuses_nothing_but_stays_in_the_report(tmp_path):
    # GIVEN cell elements without any content before and after the rows
    path = fidelity_book(tmp_path / "stray.xlsx", label="Inputs",
                         rows='<c/><row r="1"><c r="A1"><v>1</v></c></row><c r="B9" s="1"/>')
    # WHEN the workbook is converted and inspected
    code, _receipt, markdown = brewdoc.run(path)
    coverage = {item["reason"] for item in brewdoc.inspect_document(path)["coverage"] if item["capability"] == "cells"}
    # THEN the table is complete without a notice, and the report still names the irregular cells
    assert (code, body(markdown), coverage) == (0, sheet_body(
        "Inputs", ("Source range: A1:A1",), "A", "| 1 | 1 |\n"), {"worksheet cell outside a row"}), (
        "a cell without a value cannot be a lost value")


@pytest.mark.corpus
@pytest.mark.parametrize("after, tail", [(b"", ""), (_record(5, _cell(2, struct.pack("<d", 6))), " 6 |")],
                         ids=["edge", "inside"])
def test_xlsb_rich_text_is_shown_although_calamine_leaves_the_cell_empty(tmp_path, after, tail):
    # GIVEN a cell with formatted text behind a number
    path = module_book(tmp_path / "rich.xlsb", _row(3) + _record(5, _cell(0, struct.pack("<d", 5)))
                       + _record(62, _cell(1, b"\0" + _wide("Rich text"))) + after, module=False)
    # WHEN the workbook is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN its text stands in its cell
    assert (code, body(markdown).split("\n")[-2]) == (0, "| 4 | 5 | Rich text |" + tail), (
        "formatted text must not look like an empty cell")


B1 = struct.pack("<HHH", 0, 1, 0)
CHART = record(0x0809, struct.pack("<HH", 0x0600, 0x20) + bytes(12)) + record(0x0203, b"\0") + record(0x000A)


@pytest.mark.parametrize("version, extra, shown, notes, report", [
    (0x0500, record(0x00D6, B1 + struct.pack("<H", 4) + b"rich\x01\x01\x02"), "rich", (), ("complete", "rich")),
    (0x0600, record(0x00D6, B1 + struct.pack("<HB", 4, 0) + b"rich" + struct.pack("<HHH", 1, 1, 2)), "rich", (),
     ("complete", "rich")),
    (0x0600, record(0x0003, B1 + b"\0" + struct.pack("<d", 7)), "", (
        MISSING % ("", "unsupported BIFF cell record 0x0003"),), ("partial",)),
    (0x0500, record(0x007E, B1 + struct.pack("<I", 7 << 2 | 2)), "", (
        MISSING % ("", "unsupported legacy BIFF cell record 0x007E"),), ("partial",)),
    (0x0600, record(0x0203, B1 + struct.pack("<d", float("inf"))), "inf", (
        UNMARKED % "native reader could not fully read this sheet",), ("partial",)),
    (0x0600, record(0x0203, B1 + struct.pack("<d", 2)) + CHART, "2", (), ("partial", 2)),
], ids=["rich-text-5", "rich-text-8", "biff2-number-in-biff8", "unknown-number", "infinite-number", "damaged-chart"])
def test_xls_rich_text_is_read_and_a_cell_record_of_unknown_layout_is_named(
        tmp_path, version, extra, shown, notes, report):
    # GIVEN one more cell record between two numbers, or a chart with a damaged one
    number = "<HHHd"
    path = tmp_path / "record.xls"
    path.write_bytes(compound_book(stream(record(0x0203, struct.pack(number, 0, 0, 0, 1)) + extra
                                          + record(0x0203, struct.pack(number, 0, 2, 0, 3)), version=version)))
    # WHEN the workbook is converted and inspected
    markdown, _tally = brewdoc.render_book(path)
    evidence = brewdoc.inspect_document(path)
    coverage = [item["status"] for item in evidence["coverage"] if item["capability"] == "cells"]
    values = [item["details"]["value"] for item in evidence["findings"] if item["kind"] == "cell"]
    # THEN its text is in both, or a notice and the report say that a cell may be missing
    assert (body(markdown), (*coverage, *values)) == (sheet_body(
        "Bob's input", (*notes, "Source range: A1:C1"), "ABC", "| 1 | 1 | %s | 3 |\n" % shown), (*report[:1], 1, *report[1:], 3)), (
        "a cell record must never disappear or be decoded with a guessed layout")


FAR_ODS = ('<table:table-row><table:table-cell office:value-type="float" office:value="5"/></table:table-row>'
           '<table:table-row table:number-rows-repeated="59998"><table:table-cell/></table:table-row><table:table-row>'
           '<table:table-cell table:number-columns-repeated="99"/><table:table-cell table:style-name="s"/></table:table-row>')
FAR_XLS = record(0x0203, struct.pack("<HHHd", 0, 0, 0, 5)) + record(0x0201, struct.pack("<HHH", 59_999, 99, 0))


@pytest.mark.parametrize("name, source, expected", [
    ("far.xls", compound_book(stream(FAR_XLS)), ("Bob's input", ("Source range: A1:CV60000",))),
    ("far.ods", _ods(FAR_ODS), ("Inputs", ("Hidden sheet.", "Source range: A1:CV60000"))),
], ids=["xls", "ods"])
def test_distant_blank_is_a_note_and_adds_no_empty_rows(tmp_path, name, source, expected):
    # GIVEN one value and a formatted blank so far away that their rectangle exceeds the load limit
    path = tmp_path / name
    path.write_bytes(source)
    # WHEN the sheet is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN the table holds the value and the blank stands below it
    assert body(markdown) == sheet_body(*expected, "A", "| 1 | 5 |\n", "\nExplicit blanks: CV60000.\n"), (
        "leftover formatting must not refuse or stretch a small sheet")


def test_ods_sheet_that_native_reading_leaves_early_is_refused_above_the_load_limit(tmp_path, monkeypatch):
    # GIVEN values below an invalid repeat count that ends native reading, in a range above the load limit
    path, value = tmp_path / "early.ods", '<table:table-cell office:value-type="float" office:value="%d"/>'
    path.write_bytes(_ods("".join("<table:table-row>%s</table:table-row>" % cells for cells in (
        value % 1 + '<table:table-cell table:number-columns-repeated="150"/>' + value % 2,
        '<table:table-cell table:number-columns-repeated="0"/>' + value % 3))))
    monkeypatch.setattr("brewdoc.sheets.MAX_GRID_CELLS", 100)
    # WHEN it is converted from stored values
    code, receipt, markdown = brewdoc.run(path)
    # THEN the rows after the invalid count are not dropped silently
    assert (code, receipt["reason"], markdown) == (
        1, "sheet 'Inputs' cannot be rendered completely: native reader failed: content.xml: "
           "invalid ODS repeated column count", ""), (
        "stored values from an unfinished native read must never pass as a complete sheet")


def test_selected_ods_sheet_without_a_stored_name_keeps_its_cells(tmp_path):
    # GIVEN a table that has no name attribute
    named, path = tmp_path / "named.ods", tmp_path / "unnamed.ods"
    named.write_bytes(_ods('<table:table-row><table:table-cell office:value-type="float" office:value="7"/>'
                           "</table:table-row>"))
    with zipfile.ZipFile(named) as source, zipfile.ZipFile(path, "w") as target:
        for info in source.infolist():
            target.writestr(info.filename, re.sub(rb' table:name="[^"]*"', b"", source.read(info)))
    # WHEN it is selected by the name that the converter lists
    markdown, _tally = brewdoc.render_book(path, sheets=("[unnamed sheet]",))
    # THEN reading only the selected sheet still finds it
    assert "| 1 | 7 |" in markdown.splitlines(), "a generated name must select the cells it stands for"


def test_service_saves_the_exact_independent_report_beside_the_readable_output(tmp_path):
    # GIVEN one exact addressed value and an independently constructed inspection report
    path = fidelity_book(tmp_path / "source.xlsx", rows='<row r="100"><c r="AA100"><v>42</v></c></row>', label="Inputs")
    report = brewdoc.inspect_document(path)
    assert report["schema"] == "brewdoc.inspection/1", "inspection must exist independently of rendering"
    # WHEN the service writes the Markdown and the report in one transaction
    markdown_out, report_out = tmp_path / "source.md", tmp_path / "inspection.json"
    code, receipt, markdown = brewdoc.run(path, markdown_out,
                                        artifact_outputs={"inspection/report": report_out})
    artifact = next(item for item in receipt["artifacts"] if item["key"] == "inspection/report")
    # THEN default evidence, output bytes and report references remain exact
    assert (code, markdown_out.read_bytes(), json.loads(report_out.read_bytes())) == (
        0, markdown.encode("utf-8"), report,
    ), "normal conversion must save the exact deterministic bytes of the independent report"
    assert artifact == {
        "key": "inspection/report", "kind": "inspection-report", "availability": "available", "count": 1,
        "location": "source", "media_type": "application/json", "byte_size": len(report_out.read_bytes()),
        "sha256": hashlib.sha256(report_out.read_bytes()).hexdigest(), "out": str(report_out),
    }, "the default report reference must identify the actual requested output bytes"
    assert (receipt["inspection"]["schema"], receipt["inspection"]["artifact"],
            receipt["inspection"]["source_sha256"], sum(receipt["inspection"]["coverage"].values())) == (
        "brewdoc.inspection/1", "inspection/report", hashlib.sha256(path.read_bytes()).hexdigest(), 14,
    ), "additive receipt inspection must identify source bytes and every capability status"
    assert body(markdown) == sheet_body("Inputs", ("Source range: AA100:AA100",), ("AA",), "| 100 | 42 |\n"), (
        "default inspected conversion must include the addressed cached value in the readable sheet")


def test_merge_metadata_preserves_source_range_without_inventing_covered_values(tmp_path):
    # GIVEN a source merge with a single explicit origin and no covered cell values
    path = fidelity_book(tmp_path / "merged.xlsx", rows='<row r="5"><c r="C5" t="inlineStr"><is><t>joined</t></is></c></row>', label="Inputs")
    with zipfile.ZipFile(path) as archive:
        members = [(info.filename, archive.read(info)) for info in archive.infolist()]
    worksheet = next(data for name, data in members if name == "xl/worksheets/sheet1.xml")
    assert b'<c r="C5"' in worksheet, "source origin must exist before merge metadata is added"
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members:
            replacement = data.replace(b"</worksheet>", b'<mergeCells><mergeCell ref="C5:D6"/></mergeCells></worksheet>')
            archive.writestr(name, replacement)
    # WHEN normal rendering accounts for the original merge extent
    markdown, _tally = brewdoc.render_book(path)
    # THEN covered coordinates stay empty while the full source range remains explicit
    assert markdown[markdown.index('<a id="brewdoc-sheet-'):] == (
        '<a id="brewdoc-sheet-000001"></a>\n## Sheet 1: "Inputs"\n\nSource range: C5:D6\n\n'
        'Merged: C5:D6.\n\n| Row | C |\n| --- | --- |\n| 5 | joined |\n'
    ), "merge metadata must retain its source extent without manufacturing populated covered cells"


@pytest.mark.corpus
@pytest.mark.parametrize("name", ["xls/calamine-any_sheets.xls", "xlsx/calamine-any_sheets.xlsx"])
def test_hidden_chart_and_empty_sheets_are_named_instead_of_left_blank(name):
    # GIVEN a workbook with a hidden, a very hidden and a chart sheet, none with cells of its own
    path = FIXTURES / name
    # WHEN the three sheets are rendered
    markdown, _tally = brewdoc.render_book(path, sheets=("Hidden", "VeryHidden", "Chart"))
    # THEN each says what it is, and the cached numbers of an XLS chart are not shown as cells
    notes = ("Hidden sheet.\n\nEmpty sheet.", "Very hidden sheet.\n\nEmpty sheet.", "Chart sheet, no cells.")
    assert body(markdown) == "\n".join(
        '<a id="brewdoc-sheet-%06d"></a>\n## Sheet %d: "%s"\n\n%s\n' % (ordinal, ordinal, label, note)
        for ordinal, label, note in zip((2, 3, 4), ("Hidden", "VeryHidden", "Chart"), notes)), "sheet states"


def structured_book(path, rows, extra):
    """Add worksheet elements after the cells of a small workbook."""
    with zipfile.ZipFile(fidelity_book(path, rows=rows, label="S")) as archive:
        members = [(info.filename, archive.read(info)) for info in archive.infolist()]
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members:
            archive.writestr(name, data.replace(b"</sheetData>", b"</sheetData>" + extra))
    return path


def cells(row, values, blanks="", hidden=""):
    """Write one source row from numbers by column letter and the letters of explicit blanks."""
    return '<row r="%d"%s>%s%s</row>' % (
        row, hidden, "".join('<c r="%s%d"><v>%d</v></c>' % (column, row, value) for column, value in values.items()),
        "".join('<c r="%s%d" s="1"/>' % (column, row) for column in blanks))


@pytest.mark.parametrize("rows, extra, expected", [
    pytest.param(
        cells(1, {"A": 1}, "BC") + cells(2, {"A": 2}, "E") + cells(3, {"C": 3}, hidden=' hidden="1"')
        + cells(4, {}, "E", ' hidden="1"') + cells(5, {}, "E"),
        b'<cols><col min="2" max="2" hidden="1"/><col min="27" max="28" hidden="1"/></cols>'
        b'<mergeCells><mergeCell ref="A1:C1"/><mergeCell ref="A2:A3"/></mergeCells>',
        sheet_body("S", ("Source range: A1:E5", "Merged: A1:C1, A2:A3.", "Hidden rows: 3:4. Hidden columns: B, AA:AB."),
                   "ABC", "| 1 | 1 |  |  |\n| 2 | 2 |  |  |\n| 3 |  |  | 3 |\n", "\nExplicit blanks: E2, E4:E5.\n"),
        id="merges-hidden-parts-and-blanks"),
    pytest.param(
        '<row r="1"><c r="A1" s="1"/><c r="B1" s="1"/><c r="C1" s="1"/><c r="B1"><v>5</v></c></row>' + cells(2, {}, "D")
        + '<row r="3"><c r="A3" s="1"/><c r="A3"><v>6</v></c><c r="B3" s="1"/></row>', b"",
        sheet_body("S", ("Source range: A1:D3",), "AB", "| 1 |  | 5 |\n| 2 |  |  |\n| 3 | 6 |  |\n",
                   "\nExplicit blanks: A1, C1, D2, B3.\n"), id="blanks-beside-and-below-a-value-that-repeats-one"),
    pytest.param(
        cells(1, {"A": 1}) + cells(2, {"A": 45351}).replace("<c ", '<c s="1" '),
        b'<mergeCells><mergeCell ref="bogus"/><mergeCell ref="B1:C1"/><mergeCell ref="$B$1:$C$1"/></mergeCells>',
        sheet_body("S", (UNMARKED % "merged range is unreadable: invalid workbook cell address: bogus", "Source range: A1:C2",
                         "Merged: B1:C1."), "A", "| 1 | 1 |\n| 2 | 2024-02-29 |\n"), id="unreadable-and-repeated-merge"),
    pytest.param(
        "".join(cells(row, {"A": row, "E": row, "I" if row == 1 else "C": row}) for row in range(1, 6)), b"",
        sheet_body("S", ("Source range: A1:I5",), "ABCDEFGHI", "| 1 | 1 |  |  |  | 1 |  |  |  | 1 |\n" + "".join(
            "| %d | %d |  | %d |  | %d |  |  |  |  |\n" % ((row,) * 4) for row in range(2, 6))), id="a-third-filled-stays-a-table"),
    pytest.param(
        cells(1, {"A": 1, "E": 2}) + cells(5, {"A": 3}) + cells(10, {"J": 4}), b"",
        sheet_body("S", ("Source range: A1:J10", "Runs of more than 3 empty rows or columns are omitted."), "ABCDEJ",
                   "| 1 | 1 |  |  |  | 2 |  |\n| 2 |  |  |  |  |  |  |\n| 3 |  |  |  |  |  |  |\n| 4 |  |  |  |  |  |  |\n"
                   "| 5 | 3 |  |  |  |  |  |\n| 10 |  |  |  |  |  | 4 |\n"), id="three-empty-stay-four-are-omitted"),
    pytest.param(
        "".join(cells(row, {}, "A") for row in range(1, 50, 2)), b"",
        sheet_body("S", ("Empty sheet.", "Source range: A1:A49", "Explicit blanks: %s and 5 more ranges." % ", ".join(
            "A%d" % row for row in range(1, 40, 2)))) + "\n", id="twenty-ranges-then-a-count"),
    pytest.param(
        "".join(cells(row, {column: row}) for row, column in enumerate("ABCDEFG", 1)), b"",
        sheet_body("S", ("Source range: A1:G7",), ("Column", "Value"), "".join(
            "| %d | %s | %d |\n" % (row, column, row) for row, column in enumerate("ABCDEFG", 1))), id="one-line-per-cell"),
])
def test_sheet_structure_becomes_notes_around_a_table_of_values(tmp_path, monkeypatch, rows, extra, expected):
    # GIVEN a sheet with merges, hidden parts, explicit blanks or gaps, and a low limit for sparse tables
    path = structured_book(tmp_path / "notes.xlsx", rows, extra)
    monkeypatch.setattr("brewdoc.sheets.MAX_DENSE_CELLS", 40)
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN notes describe the structure and cells hold only values
    assert body(markdown) == expected, "structure must be told once beside the table"


def structured_xls(path):
    """Write a merge over A1 and a blank B1, hidden rows 2 and 3, hidden columns C and IV and a blank B4 as BIFF8."""
    number = lambda row, column, value: record(0x0203, struct.pack("<HHHd", row, column, 0, value))
    hidden = [record(0x0208, struct.pack("<HHHHHHI", row, 0, 3, 255, 0, 0, 0x20)) for row in (1, 2)]
    path.write_bytes(compound_book(stream(
        b"".join(record(0x007D, struct.pack("<HHHHHH", first, last, 2048, 0, 1, 0)) for first, last in ((2, 2), (255, 256)))
        + b"".join(hidden) + number(0, 0, 1) + record(0x0201, struct.pack("<HHH", 0, 1, 0)) + number(1, 0, 2)
        + record(0x0201, struct.pack("<HHH", 3, 1, 0)) + number(3, 2, 3)
        + record(0x00E5, struct.pack("<HHHHH", 1, 0, 0, 0, 1)))))


def structured_xlsb(path):
    """Add a merge over A4:B4, a hidden row 4, a hidden column C and a blank B5 to the dated fixture."""
    number = lambda column, value: _record(5, _cell(column, struct.pack("<d", value)))
    module_book(path, _record(60, struct.pack("<IIIIH", 2, 2, 2048, 0, 1)) + _row(3, hidden=True) + number(0, 4)
                + _row(4) + _record(1, _cell(1, b"")) + number(2, 5) + _record(176, struct.pack("<IIII", 3, 3, 0, 1)),
                module=False)


def structured_ods(path):
    """Write the same structure as structured_xls with ODF spans and visibility."""
    number = '<table:table-cell office:value-type="float" office:value="%d"%s/>'
    path.write_bytes(_ods(
        '<table:table-column table:number-columns-repeated="2"/><table:table-column table:visibility="collapse"/>'
        '<table:table-row>' + number % (1, ' table:number-columns-spanned="2"') + '<table:covered-table-cell/></table:table-row>'
        '<table:table-row table:visibility="collapse">' + number % (2, "") + '</table:table-row>'
        '<table:table-row table:visibility="collapse"><table:table-cell/></table:table-row>'
        '<table:table-row><table:table-cell/><table:table-cell table:style-name="s"/>' + number % (3, "") + '</table:table-row>'))


@pytest.mark.corpus
@pytest.mark.parametrize("build, name, expected", [
    (structured_xls, "notes.xls", sheet_body(
        "Bob's input", ("Source range: A1:C4", "Merged: A1:B1.", "Hidden rows: 2:3. Hidden columns: C, IV."), "ABC",
        "| 1 | 1 |  |  |\n| 2 | 2 |  |  |\n| 3 |  |  |  |\n| 4 |  |  | 3 |\n", "\nExplicit blanks: B4.\n")),
    (structured_xlsb, "notes.xlsb", sheet_body(
        "Sheet1", ("Source range: A1:C5", "Merged: A4:B4.", "Hidden rows: 4. Hidden columns: C."), "ABC",
        DATE_ROWS.replace(" |\n", " |  |\n") + "| 4 | 4 |  |  |\n| 5 |  |  | 5 |\n", "\nExplicit blanks: B5.\n")),
    (structured_ods, "notes.ods", sheet_body(
        "Inputs", ("Hidden sheet.", "Source range: A1:C4", "Merged: A1:B1.", "Hidden rows: 2:3. Hidden columns: C."), "ABC",
        "| 1 | 1 |  |  |\n| 2 | 2 |  |  |\n| 3 |  |  |  |\n| 4 |  |  | 3 |\n", "\nExplicit blanks: B4.\n")),
], ids=["xls", "xlsb", "ods"])
def test_structure_notes_do_not_depend_on_the_workbook_format(tmp_path, build, name, expected):
    # GIVEN a merge, hidden rows, a hidden column and a blank in the records of one format
    path = tmp_path / name
    build(path)
    # WHEN the sheet is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN it has the same notes as an XLSX sheet, and hidden values are shown
    assert body(markdown) == expected, "structure of " + name


UNIT_VALUES = (1234.5, 45351, 0.125, -1234.5, 501)
UNIT_CODES = ("0.0%", '"$"#,##0.00', "00000")


def unit_xlsx(path):
    """Write five numbers with a general, a date, a percent, a currency and a zero-filled format."""
    book = fidelity_book(path, rows='<row r="1">%s</row>' % "".join(
        '<c r="%s1" s="%d"><v>%s</v></c>' % ("ABCDE"[style], style, value) for style, value in enumerate(UNIT_VALUES)))
    with zipfile.ZipFile(book) as archive:
        members = [(info.filename, archive.read(info)) for info in archive.infolist()]
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members:
            for old, code in zip(("yyyy-mm-dd hh:mm:ss.000000", "hh:mm:ss.000000", "[h]:mm:ss"), UNIT_CODES):
                data = data.replace(b'formatCode="%s"' % old.encode(), b"formatCode='%s'" % code.encode())
            archive.writestr(name, data)
    return path


def unit_xls(path):
    """Write the same five numbers and formats as BIFF8 with 1904 dates, and a chart with another date flag."""
    formats = b"".join(record(0x041E, struct.pack("<HHB", 164 + index, len(code), 0) + code.encode())
                       for index, code in enumerate(UNIT_CODES))
    styles = b"".join(record(0x00E0, struct.pack("<HH", 0, code) + bytes(16)) for code in (0, 14, 164, 165, 166))
    numbers = b"".join(record(0x0203, struct.pack("<HHHd", 0, style, style, value))
                       for style, value in enumerate(UNIT_VALUES))
    chart = record(0x0809, struct.pack("<HH", 0x0600, 0x20) + bytes(12)) + record(0x0022, b"\0\0") + record(0x000A)
    path = path.with_suffix(".xls")
    path.write_bytes(compound_book(stream(numbers + chart, globals_records=record(0x0022, b"\1\0") + formats + styles)))
    return path


@pytest.mark.parametrize("build, day", [(unit_xlsx, "2024-02-29"), (unit_xls, "2028-03-01")], ids=["xlsx", "xls-1904"])
def test_numbers_show_the_unit_of_their_cell_format(tmp_path, build, day):
    # GIVEN five stored numbers with five number formats
    path = build(tmp_path / "units.xlsx")
    # WHEN the sheet is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN each keeps every stored digit and gains its date, percent sign, currency or leading zeros
    assert markdown.endswith("--- |\n| 1 | 1234.5 | %s | 12.5%% | -$1234.5 | 00501 |\n" % day), "units of five formats"


@pytest.mark.parametrize("stored, style, shown", [
    ("12345678901234567890", 0, "12345678901234567890"), ("0.1000000000000000055", 0, "0.1"), ("1E+20", 0, "1" + "0" * 20),
    ("45351", -1, "45351"), ("45351", 99, "45351"),
], ids=["twenty-digits", "float-noise", "exponent", "negative-style", "absent-style"])
def test_xlsx_numbers_keep_their_stored_digits_without_a_known_style(tmp_path, stored, style, shown):
    # GIVEN a number whose digits exceed a float, or whose style number does not exist
    path = fidelity_book(tmp_path / "digits.xlsx", rows='<row r="1"><c r="A1" s="%d"><v>%s</v></c></row>' % (style, stored))
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN no digit is lost and no other style is used
    assert markdown.endswith("--- |\n| 1 | %s |\n" % shown), "stored number " + stored


@pytest.mark.corpus
@pytest.mark.parametrize("name, part, old, new", [
    ("xlsb/calamine-date.xlsb", "xl/workbook.bin", b"\x99\1\x0c\x20", b"\x99\1\x0c\x21"),
    ("xlsx/calamine-date.xlsx", "xl/workbook.xml", b'date1904="false"', b'date1904="1"'),
], ids=["xlsb", "xlsx"])
def test_dates_of_1904_workbooks_start_four_years_later(tmp_path, name, part, old, new):
    # GIVEN the dated fixture with the 1904 flag, which is the lowest bit of the XLSB workbook properties
    path = edited(tmp_path / Path(name).name, FIXTURES / name, [(part, old, new)])
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN dates move by 1462 days and elapsed time does not
    assert body(markdown) == sheet_body("Sheet1", ("Source range: A1:B3",), "AB", (
        "| 1 | 2025-01-02 | 15 |\n| 2 | 2025-01-03 | 16 |\n| 3 | 255:10:10 | 17 |\n")), "dates of " + name


def test_damaged_number_formats_leave_plain_numbers_below_a_notice(tmp_path):
    # GIVEN a style part whose format identifier is no number
    path = fidelity_book(tmp_path / "styles.xlsx", rows='<row r="1"><c r="A1" s="1"><v>45351</v></c></row>', label="S")
    with zipfile.ZipFile(path) as archive:
        members = [(info.filename, archive.read(info)) for info in archive.infolist()]
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members:
            archive.writestr(name, data.replace(b'numFmtId="164"', b'numFmtId="x"'))
    # WHEN the sheet is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN the stored number stays and the missing unit is disclosed
    assert body(markdown) == sheet_body("S", (
        UNMARKED % "native number formats are unreadable: invalid literal for int() with base 10: 'x'",
        "Source range: A1:A1"), "A", "| 1 | 45351 |\n"), "a serial number must not pass as a plain value unnoticed"


def test_blank_that_repeats_the_address_of_a_value_does_not_hide_it(tmp_path):
    # GIVEN a value and then a formatted blank with the same address, as in a public XLSB file
    path = fidelity_book(tmp_path / "twice.xlsx", label="S",
                         rows='<row r="1"><c r="A1"><v>3.74779174368999E-22</v></c><c r="A1" s="1"/></row>')
    # WHEN the sheet is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN the value stays and the address is not also listed as blank
    assert body(markdown) == sheet_body("S", ("Source range: A1:A1",), "A", "| 1 | 3.74779174368999E-22 |\n"), (
        "a repeated blank record must not erase a stored value")


@pytest.mark.parametrize("stored, shown", [
    ("_x0041_", "A"), ("_x005F_x0041_", "_x0041_"), ("_xD83D__xDE00_", "\U0001f600"), ("_xD83D_", "\ufffd"),
    ("a_x000D_\nb", "a<br>b"), ("_x41_", "_x41_"),
    ('x</t></is></c><c r="B1" t="inlineStr"><is><r><t>_x005F_x0041_</t></r><r><rPr><vertAlign val="superscript"/></rPr>'
     '<t>_x0032_</t></r></is></c><c r="C1" t="inlineStr"><is><t>c', "x | _x0041_² | c"),
], ids=["letter", "escaped-escape", "surrogate-pair", "half-pair", "carriage-return", "too-short", "in-raised-text"])
def test_xlsx_character_escapes_are_decoded_in_readable_text(tmp_path, stored, shown):
    # GIVEN a string with the _xHHHH_ escapes that spreadsheets store for special characters
    path = fidelity_book(tmp_path / "escapes.xlsx", rows=(
        '<row r="1"><c r="A1" t="inlineStr"><is><t>%s</t></is></c></row>' % stored))
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN the reader sees the character and an escaped underscore stays text
    assert markdown.endswith("--- |\n| 1 | %s |\n" % shown), "escape %s" % stored


@pytest.mark.parametrize("version,bof_id,formula_id", [(2, 0x0009, 6), (3, 0x0209, 0x0206),
                                                      (4, 0x0409, 0x0406)])
def test_unnamed_legacy_biff_uses_generated_display_without_inventing_source_identity(
        tmp_path, version, bof_id, formula_id):
    # GIVEN the valid standalone BIFF2-4 CFB source used by the native reader regressions
    header = struct.pack("<HH", 0, 0x10)
    cell = struct.pack("<HH", 4, 2) + bytes(3 if version == 2 else 2)
    tokens = bytes.fromhex("4404c002")
    formula = cell + struct.pack("<d", 42) + bytes(1 if version == 2 else 2)
    formula += struct.pack("<B" if version == 2 else "<H", len(tokens)) + tokens
    source = (record(bof_id, header) + record(formula_id, formula)
              + record(0x0005 if version == 2 else 0x0205, cell + b"\7\1") + record(0x000A))
    path = tmp_path / ("unnamed-biff%d.xls" % version)
    path.write_bytes(compound_book(source))
    with CalamineWorkbook.from_path(str(path)) as book:
        names = book.sheet_names
    report = brewdoc.inspect_document(path)
    assert (names, [(item["location"]["sheet"], item["location"]["qualified_cell"],
                     item["location"]["sheet_name_state"]) for item in report["findings"]
                    if item["kind"] == "cell"]) == (
        [], [(None, None, "not_stored"), (None, None, "not_stored")],
    ), "the actual source and installed reader must expose no stored source name or Calamine alias"
    # WHEN public rendering and normal conversion use the source ordinal for the unnamed sheet
    markdown, tally = brewdoc.render_book(path)
    code, receipt, normal = brewdoc.run(path)
    label = "[unnamed BIFF sheet at byte 0]"
    # THEN the display is explicitly generated while original inspection identities remain absent
    assert markdown[markdown.index('<a id="brewdoc-sheet-'):] == (
        '<a id="brewdoc-sheet-000001"></a>\n## Sheet 1: "\\[unnamed BIFF sheet at byte 0\\]"\n\n'
        'Source sheet name: not stored. The heading is a generated display label.\n\n'
        'Source range: C5:C5\n\n| Row | C |\n| --- | --- |\n| 5 | #DIV/0! |\n'
    ), "a missing source sheet name requires an explicitly generated heading instead of the literal name None"
    selected = brewdoc.render_book(path, sheets=(label,))
    assert (selected, tally["sheets"], code, receipt["file_ok"], receipt["unit_keys"],
            body(normal), brewdoc.inspect_document(path)) == (
        (markdown, tally), 1, 0, True, ["sheet/000001"], body(markdown), report,
    ), "readable aliases must not be promoted into original source names or erase recoverable addressed cells"
