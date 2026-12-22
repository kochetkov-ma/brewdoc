"""Addressed readable workbook output and its additive inspection evidence."""

import hashlib
import json
import re
import struct
import zipfile

import pytest

import brewdoc
from python_calamine import CalamineWorkbook
from brewdoc import common
from brewdoc._inspection_common import INSPECTION_LIMITS
from brewdoc.inspection import readable_projection
from brewdoc.sheets import _render_book
from test_biff import compound_book, record, stream
from test_biff12 import _cell, _record, _row, _wide
from test_inspect_workbook import _ods
from test_spreadsheets import formula_book
from test_workbook_fidelity import FIXTURES, fidelity_book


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
           '| 1 | A1: 1.0 | B1: 2.0 |\n| 2 | A2: 3.0 | B2: 4.0 |\n'
           '| 3 | A3: 5.0 | B3: 6.0 |\n| 4 |  |  |\n'
           '| 5 | A5: This workbook contains 4 sheets: Visible, Hidden, VeryHidden and Chart | B5: [blank] |\n\n'
           'Explicit blanks: B5:XFD5 (16383 cells, first shown).\n',
        2: '<a id="brewdoc-sheet-000002"></a>\n## Sheet 2: "Hidden"\n',
        3: '<a id="brewdoc-sheet-000003"></a>\n## Sheet 3: "VeryHidden"\n',
        4: '<a id="brewdoc-sheet-000004"></a>\n## Sheet 4: "Chart"\n',
    }
    # WHEN direct and inspected conversions select the same sheets
    direct, tally = brewdoc.render_book(path, sheets=selection)
    code, receipt, markdown = brewdoc.run(path, sheets=selection)
    # THEN the original extent remains visible with only one addressed representative
    assert len(direct.encode()) <= 4096, "readable grid must fit within 4 KiB"
    assert (code, receipt["unit_keys"], tally["tables"], readable_projection(markdown),
            direct[direct.index('<a id="brewdoc-sheet-'):]) == (
        0, ["sheet/%06d" % n for n in ordinals], ordinals.count(1), direct,
        "\n".join(units[n] for n in ordinals),
    ), "sheet selection must preserve original keys and exact readable content"


@pytest.mark.parametrize("width, last, columns, notes", [
    (15, "Z", "LMNOPQRSTUVWXYZ", ""),
    (16, "AA", "L", "\nExplicit blanks: L1:AA1 (16 cells, first shown).\n"
                     "\nExplicit blanks: L2:AA2 (16 cells, first shown).\n"),
])
def test_ods_blank_only_rows_keep_distinct_numeric_column_ranges(tmp_path, width, last, columns, notes):
    # GIVEN two repeated rows with absent columns before the explicit blanks
    path = tmp_path / "tail.ODS"
    rows = ('<table:table-row table:number-rows-repeated="2"><table:table-cell table:number-columns-repeated="11"/>'
            f'<table:table-cell table:style-name="s" table:number-columns-repeated="{width}"/></table:table-row>')
    path.write_bytes(_ods(rows))
    with zipfile.ZipFile(path) as archive:
        assert archive.read("content.xml").count(rows.encode()) == 1, "one native row repeat is required"
    # WHEN the repeat crosses the minimum width and the Z to AA transition
    direct, _ = brewdoc.render_book(path)
    # THEN short rows remain expanded and each long row retains its own first cell
    expected = (f'Source range: L1:{last}2\n\n| Row | ' + " | ".join(columns) + " |\n"
                + "|" + " --- |" * (len(columns) + 1) + "\n"
                + "".join(f"| {r} |" + "".join(f" {c}{r}: [blank] |" for c in columns) + "\n"
                          for r in (1, 2)) + notes)
    assert direct[direct.index("Source range:"):] == expected, "only complete long repeats may fold"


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
        '| 5 | C5: offset | D5: #DIV/0! | E5: [blank] | F5: [missing cached result] |\n'
        '| 6 |  |  |  |  |\n| 7 |  | D7: 42.0 |  |  |\n', 1, 1,
    ), "every populated or metadata cell must retain its literal address beside the value"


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
        'Empty row and column gaps are omitted; source addresses are preserved.\n\n'
        'Stored numbers shown; date formats were not applied.\n\n'
        '| Row | C | AA | XFD |\n| --- | --- | --- | --- |\n'
        '| 5 | C5: offset |  |  |\n| 100 |  | AA100: 42.0 |  |\n'
        '| 1048576 |  |  | XFD1048576: 7.0 |\n'
    ), "large empty spans must remain bounded without renumbering populated source cells"


def body(markdown):
    """Return the readable sheets without metadata, contents or the inspection supplement."""
    readable = readable_projection(markdown)
    return readable[readable.index('<a id="brewdoc-sheet-'):]


def sheet_body(label, occupied, columns, rows, note=""):
    """Declare one complete readable sheet from its range, column letters and table rows."""
    return ('<a id="brewdoc-sheet-000001"></a>\n## Sheet 1: "%s"\n\n%sSource range: %s\n\n| Row | %s |\n%s\n%s' % (
        label, note, occupied, " | ".join(columns), "| --- " * (len(columns) + 1) + "|", rows))


DATE_ROWS = ("| 1 | A1: 2021-01-01 | B1: 15%s |\n| 2 | A2: 2021-01-02 | B2: 16%s |\n"
             "| 3 | A3: 10 days, 15:10:10 | B3: 17%s |\n")
FACT_ROWS = ('<row r="1"><c r="A1" s="1"><v>45366</v></c><c r="B1"><v>1</v></c><c r="C1"><v>2</v></c></row>'
             '<row r="2"><c r="A2" t="e"><v>#DIV/0!</v></c><c r="B2" s="1"/><c r="C2"><f>1+2</f></c></row>')


@pytest.mark.corpus
@pytest.mark.parametrize("source, expected", [
    pytest.param(lambda folder: FIXTURES / "xlsx/calamine-date.xlsx",
                 sheet_body("Sheet1", "A1:B3", "AB", DATE_ROWS % ((".0",) * 3)), id="xlsx"),
    pytest.param(lambda folder: FIXTURES / "xls/calamine-date.xls",
                 sheet_body("Sheet1", "A1:B3", "AB", DATE_ROWS % (("",) * 3)), id="xls"),
    pytest.param(lambda folder: FIXTURES / "xlsb/calamine-date.xlsb",
                 sheet_body("Sheet1", "A1:B3", "AB", DATE_ROWS % ((".0",) * 3)), id="xlsb"),
    pytest.param(lambda folder: FIXTURES / "ods/calamine-date.ods", sheet_body(
        "Sheet1", "A1:B4", "AB", "| 1 | A1: 2021-01-01 | B1: 15.0 |\n| 2 | A2: 2021-01-01T10:10:10 | B2: 16.0 |\n"
        "| 3 | A3: 10:10:10 | B3: 17.0 |\n| 4 | A4: 10:10:10.123456 | B4: 18.0 |\n"), id="ods"),
    pytest.param(lambda folder: fidelity_book(folder / "facts.xlsx", rows=FACT_ROWS, label="S"), sheet_body(
        "S", "A1:C2", "ABC", "| 1 | A1: 2024-03-15 | B1: 1.0 | C1: 2.0 |\n"
        "| 2 | A2: #DIV/0! | B2: [blank] | C2: [missing cached result] |\n"), id="late-native-facts"),
])
def test_cut_inspection_report_keeps_every_row_date_and_native_fact(tmp_path, monkeypatch, source, expected):
    # GIVEN a report limit that stops inspection early and a sheet above the dense display limit
    path = source(tmp_path)
    monkeypatch.setitem(INSPECTION_LIMITS, "report_bytes", 12_000)
    monkeypatch.setattr("brewdoc.sheets.MAX_DENSE_CELLS", 1)
    exhausted = brewdoc.inspect_document(path)["limits"]["exhausted"]
    assert {item["limit"] for item in exhausted} == {"report_bytes"}, "the report must be cut before rendering"
    # WHEN the service and the direct renderer convert the same source
    code, _receipt, markdown = brewdoc.run(path)
    direct, _tally = brewdoc.render_book(path)
    # THEN both show the complete sheet, because readable cells do not depend on report capacity
    assert (code, body(markdown), body(direct)) == (0, expected, expected), (
        "a full report must never remove rows, dates, errors, blanks or missing-cache markers")


@pytest.mark.corpus
@pytest.mark.parametrize("name", [
    "xlsx/calamine-merge_cells.xlsx", "xls/calamine-merge_cells.xls", "ods/calamine-merged_cells.ods",
    "xlsb/calamine-issues.xlsb", "xls/calamine-xls_formula.xls"])
def test_direct_scan_and_complete_report_render_identical_workbooks(name):
    # GIVEN a workbook whose cells the inspection report covers completely
    path = FIXTURES / name
    cells = [row["status"] for row in brewdoc.inspect_document(path)["coverage"] if row["capability"] == "cells"]
    assert cells == ["complete"], "the report route must supply every native cell"
    # WHEN the service uses the report and the direct renderer scans the source itself
    code, _receipt, markdown = brewdoc.run(path)
    direct, _tally = brewdoc.render_book(path)
    # THEN merges, blanks, errors and dates do not depend on the route
    assert (code, readable_projection(markdown)) == (0, direct), "both native fact sources must agree byte for byte"


@pytest.mark.parametrize("cell, row, shown", [
    ('<c r="B50001" t="inlineStr"><is><t>note</t></is></c>', 50001, "| 50001 |  | B50001: note |\n"),
    ('<c r="B1048576" s="1"/>', 1048576, "| 1048576 |  | B1048576: [blank] |\n"),
], ids=["note", "leftover-formatting"])
def test_distant_cell_keeps_the_date_format_of_nearby_cells(tmp_path, cell, row, shown):
    # GIVEN a two-column table and one distant cell that stretches its range above the dense display limit
    text = '<c r="%s" t="inlineStr"><is><t>%s</t></is></c>'
    path = fidelity_book(tmp_path / "plan.xlsx", label="Plan", rows=(
        '<row r="1">' + text % ("A1", "Task") + text % ("B1", "Start") + '</row><row r="2">' + text % ("A2", "Design")
        + '<c r="B2" s="1"><v>45366</v></c></row><row r="%d">%s</row>' % (row, cell)))
    # WHEN the sheet is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN the date stays a date and only the empty rows are left out
    occupied = "A1:B%d\n\nEmpty row and column gaps are omitted; source addresses are preserved." % row
    assert (code, body(markdown)) == (0, sheet_body(
        "Plan", occupied, "AB", "| 1 | A1: Task | B1: Start |\n| 2 | A2: Design | B2: 2024-03-15 |\n" + shown)), (
        "a distant cell must not turn dates into serial numbers")


def test_repeated_blank_rows_above_the_native_limit_are_disclosed_beside_complete_values(tmp_path):
    # GIVEN one value above a million styled blank rows, as spreadsheets store whole-sheet formatting
    path = tmp_path / "styled.ods"
    path.write_bytes(_ods(
        '<table:table-row><table:table-cell office:value-type="float" office:value="7"/></table:table-row>'
        '<table:table-row table:number-rows-repeated="1048000"><table:table-cell table:style-name="s" '
        'table:number-columns-repeated="1024"/></table:table-row>'))
    # WHEN the native scan refuses to expand the blanks
    code, _receipt, markdown = brewdoc.run(path)
    # THEN the value is kept and the sheet names the facts that could not be checked
    assert (code, body(markdown)) == (0, sheet_body(
        "Inputs", "A1:A1", "A", "| 1 | A1: 7.0 |\n", note=UNMARKED % "records limit 4000000 reached")), (
        "incomplete native facts must be visible without refusing a complete table")


UNMARKED = ("All stored values are shown, but formula errors, missing cached results, merged ranges and explicit blanks "
            "may be unmarked and appear empty or as 0: native %s.\n\n")


@pytest.mark.parametrize("cells, shown", [
    ('<c r="A1" s="1"><v>45366</v></c>%s<c r="J20000" s="1"/>', "2024-03-15"),
    ('<c r="A1" s="1"><v>45366</v></c>%s<c r="J20000" t="e"><v></v></c>', "45366.0"),
    ('<c r="A1" s="1"><v>45366</v></c>%s<c r="J20000" t="d"><v/></c>', "45366.0"),
    ('<c r="A1" s="1"><v>45366</v></c>%s<c r="J20000"><is><t>x</t></is></c>', "45366.0"),
], ids=["styled-only", "empty-error", "empty-date", "untyped-inline-text"])
def test_only_cells_that_calamine_never_allocates_are_left_out_of_the_load_limit(tmp_path, monkeypatch, cells, shown):
    # GIVEN a date and a distant cell without a visible value, in a rectangle above the load limit
    path = fidelity_book(tmp_path / "far.xlsx", rows='<row r="1">%s</row>' % (cells % '</row><row r="20000">'))
    monkeypatch.setattr("brewdoc.sheets.MAX_GRID_CELLS", 100)
    # WHEN the sheet is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN calamine is asked for typed values only when its own rectangle fits the limit
    assert (code, re.findall(r"A1: ([^ ]*)", body(markdown))) == (0, [shown]), (
        "a cell that calamine allocates must count towards the memory limit even when it looks blank")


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
        "Sheet1", "A1:B4", "AB", DATE_ROWS % ((".0",) * 3) + "| 4 | A4: #DIV/0! |  |\n")),
    (1048575, _record(5, _cell(1, struct.pack("<d", 7))), sheet_body(
        "Sheet1", "A1:B1048576\n\nEmpty row and column gaps are omitted; source addresses are preserved.\n\n"
        "Stored numbers shown; date formats were not applied.", "AB",
        "| 1 | A1: 44197.0 | B1: 15.0 |\n| 2 | A2: 44198.0 | B2: 16.0 |\n"
        "| 3 | A3: 10.6320601851852 | B3: 17.0 |\n| 1048576 |  | B1048576: 7.0 |\n")),
], ids=["error", "stored-values"])
def test_vba_module_sheet_does_not_detach_native_cells_from_their_xlsb_sheet(tmp_path, row, cell, expected):
    # GIVEN a module sheet that takes the first source ordinal but is absent from calamine's sheet list
    path = module_book(tmp_path / "module.xlsb", _row(row) + cell)
    # WHEN the data sheet needs native facts or stored values
    code, _receipt, markdown = brewdoc.run(path)
    # THEN they come from the sheet with that name
    assert (code, body(markdown)) == (0, expected), "a shifted ordinal must not empty the sheet or hide its errors"


@pytest.mark.corpus
def test_xlsb_with_more_styled_blanks_than_one_member_allows_keeps_its_values(tmp_path, monkeypatch):
    # GIVEN styled blanks that push the sheet part above the native member limit
    blanks = b"".join(_row(row) + b"".join(_record(1, _cell(column, b"")) for column in range(40))
                      for row in range(3, 60))
    path = module_book(tmp_path / "styled.xlsb", blanks, module=False)
    monkeypatch.setitem(common.ZIP_XML_LIMITS, "member_bytes", 20_000)
    # WHEN calamine can still load every value
    code, _receipt, markdown = brewdoc.run(path)
    # THEN the sheet is complete and names the unchecked facts instead of being refused
    assert (code, body(markdown)) == (0, sheet_body(
        "Sheet1", "A1:B3", "AB", DATE_ROWS % ((".0",) * 3), note=UNMARKED % "zip.member_bytes limit 20000 reached")), (
        "a complete table must not be refused because native facts could not be read")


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
    """Write an ODS formula error below an invalid repeat count."""
    path.write_bytes(_ods(
        '<table:table-row><table:table-cell office:value-type="float" office:value="7"/></table:table-row>'
        '<table:table-row><table:table-cell table:number-columns-repeated="0"/></table:table-row>'
        '<table:table-row><table:table-cell table:formula="of:=1/0" office:value-type="float" office:value="0" '
        'calcext:value-type="error"><text:p>#DIV/0!</text:p></table:table-cell></table:table-row>'))
    return path


def outside_book(path):
    """Write an XLSX error, a missing result and a number after the only row element."""
    return fidelity_book(path, label="Inputs", rows=(
        '<row r="1"><c r="A1"><v>1</v></c></row><c r="A2" t="e"><v>#DIV/0!</v></c>'
        '<c r="A3"><f>1+2</f></c><c r="A4"><v>5</v></c>'))


def trailing_book(path):
    """Write numbers, an error and a blank as BIFF8 with 100 bytes behind the container, which calamine ignores."""
    at = lambda row, column: struct.pack("<HHH", row, column, 0)
    path.write_bytes(compound_book(stream(
        record(0x0203, at(0, 0) + struct.pack("<d", 5)) + record(0x0205, at(0, 1) + b"\x07\1")
        + record(0x0201, at(1, 0)) + record(0x0203, at(1, 1) + struct.pack("<d", 6)))) + bytes(100))
    return path


@pytest.mark.corpus
@pytest.mark.parametrize("build, name, expected", [
    (recased_book, "case.xlsb", ("Sheet1", "A1:B5", "AB",
                                 DATE_ROWS % ((".0",) * 3) + "| 4 |  |  |\n| 5 | A5: 7.0 |  |\n")),
    (early_book, "early.ods", ("Inputs", "A1:A3", "A", "| 1 | A1: 7.0 |\n| 2 |  |\n| 3 | A3: 0.0 |\n")),
    (outside_book, "outside.xlsx", ("Inputs", "A1:A4", "A",
                                    "| 1 | A1: 1.0 |\n| 2 |  |\n| 3 |  |\n| 4 | A4: 5.0 |\n")),
    (trailing_book, "trailing.xls", ("Bob's input", "A1:B2", "AB", "| 1 | A1: 5.0 |  |\n| 2 |  | B2: 6.0 |\n")),
], ids=["part-in-another-letter-case", "invalid-repeat-count", "cells-outside-a-row", "bytes-behind-the-container"])
def test_sheet_that_the_native_reader_cannot_fully_read_keeps_values_with_a_notice(tmp_path, build, name, expected):
    # GIVEN a sheet that calamine loads although the native reader misses its part, some rows or some cells
    path = build(tmp_path / name)
    # WHEN it is converted
    code, _receipt, markdown = brewdoc.run(path)
    # THEN the sheet is complete, and its notice names no limit because none was reached
    assert (code, body(markdown)) == (0, sheet_body(
        *expected, note=UNMARKED % "reader could not fully read this sheet")), (
        "an error or a blank must not disappear without the notice")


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


@pytest.mark.parametrize("rows, limits, reason", [
    pytest.param('<row r="1"><c r="A1"><v>1</v></c><c r="B1" t="s"><v>99</v></c></row>'
                 '<row r="1048576"><c r="XFD1048576"><v>2</v></c></row>', {},
                 "unreadable cells in a range above 2000000 cells", id="unreadable-cell-in-huge-range"),
    pytest.param('<row r="2"><c r="A2"><v>1</v></c></row><c><v>7</v></c>', {},
                 "worksheet cell outside a row", id="cell-after-the-last-row"),
    pytest.param('<c r=""><v>7</v></c><row r="2"><c r="A2"><v>1</v></c></row>', {},
                 "worksheet cell outside a row", id="cell-before-the-first-row"),
    pytest.param('<row r="1">%s</row>' % ("<c><v>1</v></c>" * 20), {"document_elements": 30},
                 "OOXML document_elements limit exceeded: xl/worksheets/sheet1.xml: 30", id="sheet-part-above-limit"),
])
def test_sheet_that_could_lose_cells_is_refused_by_name(tmp_path, monkeypatch, rows, limits, reason):
    # GIVEN a sheet whose cells neither calamine nor the native scan can supply completely
    path = fidelity_book(tmp_path / "lost.xlsx", rows=rows, label="Big")
    monkeypatch.setattr(common, "ZIP_XML_LIMITS", {**common.ZIP_XML_LIMITS, **limits})
    # WHEN it is converted
    code, receipt, markdown = brewdoc.run(path)
    # THEN no partial table leaves the converter
    assert (code, receipt["reason"], markdown) == (
        1, "sheet 'Big' cannot be rendered completely: " + reason, ""), (
        "a possibly incomplete sheet must be refused with its name and limit")


class UnloadedWorkbook:
    """A workbook that lists its sheets and fails a test that loads one."""

    def __init__(self, path):
        self.book = CalamineWorkbook.from_path(path)

    from_path = classmethod(lambda cls, path: cls(path))
    __enter__ = lambda self: self
    __exit__ = lambda self, *exc: self.book.close()
    __getattr__ = lambda self, name: getattr(self.book, name)

    def get_sheet_by_name(self, name):
        """Refuse the allocation that the caller must avoid."""
        raise AssertionError("sheet loaded: " + name)


@pytest.mark.corpus
def test_xlsb_sheet_with_unknown_records_is_measured_before_calamine_loads_it(tmp_path, monkeypatch):
    # GIVEN a distant value in a short cell record that only calamine knows, in a range above the load limit
    path = module_book(tmp_path / "short.xlsb", _row(200) + _record(16, bytes(4) + struct.pack("<d", 7)), module=False)
    with CalamineWorkbook.from_path(str(path)) as book:
        assert book.get_sheet_by_name("Sheet1").end == (200, 1), "calamine must read the short record"
    monkeypatch.setattr("brewdoc.sheets.MAX_GRID_CELLS", 100)
    monkeypatch.setattr("brewdoc.sheets.CalamineWorkbook", UnloadedWorkbook)
    # WHEN it is converted
    code, receipt, _markdown = brewdoc.run(path)
    # THEN the sheet is refused before its rectangle is allocated
    assert (code, receipt["reason"]) == (
        1, "sheet 'Sheet1' cannot be rendered completely: unreadable cells in a range above 100 cells"), (
        "an unknown record can hide a cell that enlarges the allocation")


@pytest.mark.corpus
def test_xlsb_row_number_beyond_the_sheet_is_refused_instead_of_printed_empty(tmp_path):
    # GIVEN a sheet whose only row has a number at which calamine stops without an error
    path = tmp_path / "row.xlsb"
    with zipfile.ZipFile(FIXTURES / "xlsb/calamine-date.xlsb") as source, zipfile.ZipFile(path, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == "xl/worksheets/sheet1.bin":
                rows = _record(145) + _row(2_000_000) + _record(5, _cell(0, struct.pack("<d", 9)))
                data = data[:data.index(_record(145))] + rows + data[data.index(_record(146)):]
            target.writestr(info.filename, data)
    # WHEN it is converted
    code, receipt, markdown = brewdoc.run(path)
    # THEN the stored value is not lost silently
    assert (code, receipt["reason"], markdown) == (
        1, "sheet 'Sheet1' cannot be rendered completely: python-calamine stopped before its last stored cell", ""), (
        "a sheet with a stored value must never be printed empty")


FAR_ODS = ('<table:table-row><table:table-cell office:value-type="float" office:value="5"/></table:table-row>'
           '<table:table-row table:number-rows-repeated="59998"><table:table-cell/></table:table-row><table:table-row>'
           '<table:table-cell table:number-columns-repeated="99"/><table:table-cell table:style-name="s"/></table:table-row>')
FAR_XLS = record(0x0203, struct.pack("<HHHd", 0, 0, 0, 5)) + record(0x0201, struct.pack("<HHH", 59_999, 99, 0))


@pytest.mark.parametrize("name, source, label", [
    ("far.xls", compound_book(stream(FAR_XLS)), "Bob's input"), ("far.ods", _ods(FAR_ODS), "Inputs"),
], ids=["xls", "ods"])
def test_distant_blank_does_not_count_towards_the_load_limit(tmp_path, name, source, label):
    # GIVEN one value and a formatted blank so far away that their rectangle exceeds the load limit
    path = tmp_path / name
    path.write_bytes(source)
    # WHEN the renderer scans the source itself
    markdown, _tally = brewdoc.render_book(path)
    # THEN the sheet is shown, because calamine allocates nothing for the blank
    assert body(markdown) == sheet_body(
        label, "A1:CV60000\n\nEmpty row and column gaps are omitted; source addresses are preserved.", ("A", "CV"),
        "| 1 | A1: 5.0 |  |\n| 60000 |  | CV60000: [blank] |\n"), "leftover formatting must not refuse a small sheet"


def test_cells_of_unselected_ods_sheets_do_not_count_towards_the_limit(tmp_path, monkeypatch):
    # GIVEN a sheet with 20 cells before the selected one, and a limit of 10 records
    value = '<table:table-cell office:value-type="float" office:value="7"%s/>'
    path = tmp_path / "two.ods"
    path.write_bytes(_ods('<table:table-row>' + value % ' table:number-columns-repeated="20"' + '</table:table-row>'
                          '</table:table><table:table table:name="Second"><table:table-row>' + value % "" + '</table:table-row>'))
    monkeypatch.setattr("brewdoc._inspection_workbook.MAX_GRID_CELLS", 5)
    # WHEN only the second sheet is rendered
    markdown, _tally = brewdoc.render_book(path, sheets=("Second",))
    # THEN no limit notice of the first sheet stands above its value
    assert body(markdown) == sheet_body("Second", "A1:A1", "A", "| 1 | A1: 7.0 |\n").replace(
        "000001", "000002").replace("Sheet 1", "Sheet 2"), "an unselected sheet must not spend the limit"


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
        1, "sheet 'Inputs' cannot be rendered completely: unreadable cells in a range above 100 cells", ""), (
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
    assert "| 1 | A1: 7.0 |" in markdown.splitlines(), "a generated name must select the cells it stands for"


def test_service_reuses_independent_inspection_and_saves_exact_report_with_readable_output(tmp_path, monkeypatch):
    # GIVEN one exact addressed value and an independently constructed inspection report
    path = fidelity_book(tmp_path / "source.xlsx", rows='<row r="100"><c r="AA100"><v>42</v></c></row>', label="Inputs")
    report = brewdoc.inspect_document(path)
    assert report["schema"] == "brewdoc.inspection/1", "inspection must exist independently of rendering"
    monkeypatch.setattr("brewdoc.sheets._workbook_cell_findings",
                        lambda existing: tuple(item for item in existing["findings"]
                                               if item["document"] == existing["documents"][0]["id"]))
    # WHEN an existing report enters the private renderer and normal service output transaction
    private = _render_book(path, None, _inspection_report=report)
    markdown_out, report_out = tmp_path / "source.md", tmp_path / "inspection.json"
    code, receipt, markdown = brewdoc.run(path, markdown_out,
                                        artifact_outputs={"inspection/report": report_out})
    artifact = next(item for item in receipt["artifacts"] if item["key"] == "inspection/report")
    # THEN renderer contracts, default evidence, output bytes and report references remain exact
    assert (len(private), code, markdown_out.read_bytes(), json.loads(report_out.read_bytes())) == (
        4, 0, markdown.encode("utf-8"), report,
    ), "normal conversion must reuse the report and atomically save its exact deterministic bytes"
    assert artifact == {
        "key": "inspection/report", "kind": "inspection-report", "availability": "available", "count": 1,
        "location": "source", "media_type": "application/json", "byte_size": len(report_out.read_bytes()),
        "sha256": hashlib.sha256(report_out.read_bytes()).hexdigest(), "out": str(report_out),
    }, "the default report reference must identify the actual requested output bytes"
    assert (receipt["inspection"]["schema"], receipt["inspection"]["artifact"],
            receipt["inspection"]["source_sha256"], sum(receipt["inspection"]["coverage"].values())) == (
        "brewdoc.inspection/1", "inspection/report", hashlib.sha256(path.read_bytes()).hexdigest(), 14,
    ), "additive receipt inspection must identify source bytes and every capability status"
    assert re.findall(r"AA100: 42\.0", markdown) == ["AA100: 42.0"], (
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
        '| Row | C | D |\n| --- | --- | --- |\n| 5 | C5: joined |  |\n| 6 |  |  |\n'
    ), "merge metadata must retain its source extent without manufacturing populated covered cells"


@pytest.mark.parametrize("version,bof_id,formula_id", [(2, 0x0009, 6), (3, 0x0209, 0x0206),
                                                      (4, 0x0409, 0x0406)])
def test_unnamed_legacy_biff_uses_generated_display_without_inventing_source_identity(
        tmp_path, version, bof_id, formula_id):
    # GIVEN the valid standalone BIFF2-4 CFB source used by the native reader regressions
    from test_biff import compound_book, record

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
        'Source range: C5:C5\n\n| Row | C |\n| --- | --- |\n| 5 | C5: #DIV/0! |\n'
    ), "a missing source sheet name requires an explicitly generated heading instead of the literal name None"
    selected = brewdoc.render_book(path, sheets=(label,))
    assert (selected, tally["sheets"], code, receipt["file_ok"], receipt["unit_keys"],
            "C5: #DIV/0!" in normal, brewdoc.inspect_document(path)) == (
        (markdown, tally), 1, 0, True, ["sheet/000001"], True, report,
    ), "readable aliases must not be promoted into original source names or erase recoverable addressed cells"
