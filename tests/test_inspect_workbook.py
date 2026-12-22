"""Exact native workbook metadata absent from calamine's cached-value projection."""

import hashlib
import io
import json
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
from xml.sax.saxutils import escape

import brewdoc

from brewdoc._inspection_common import InspectionContext, InspectionLimit
from brewdoc._inspection_workbook import _inspect_ods, _shift_formula, inspect_workbook
from brewdoc.inspection import _inspect_document, inspection_markdown, readable_projection
from test_workbook_fidelity import fidelity_book

XML_SST_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
XML_SST_RELATION = ('<Relationship Id="strings" '
                    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" '
                    'Target="sharedStrings.xml"/>').encode()


def _inspect(data, name="source.xlsx", *, limits=None, parents=()):
    """Run the workbook overlay on occurrence-preserving admitted member bytes."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = tuple((ordinal, info.filename, archive.read(info))
                        for ordinal, info in enumerate(archive.infolist(), 1))
    context = InspectionContext(limits=limits)
    parent = None
    for package in parents:
        parent = context.document(package, "parent.ods", parent=parent, location={"kind": "source"})
    document = context.document(data, name, parent=parent, location={"kind": "source"})
    inspect_workbook(data, name, context, document, members=members)
    return context


def _rewrite(data, replacements):
    """Replace literal synthetic members without changing unrelated members."""
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(output, "w") as target:
        for info in source.infolist():
            target.writestr(info.filename, replacements.get(info.filename, source.read(info)))
    return output.getvalue()


def _cells(context):
    return {item["location"]["cell"]: item for item in context.findings if item["kind"] == "cell"}


def _shared_string_book(path, *, orphan_type="application/xml", orphan_root="sst"):
    """Write one related SST after a separately declared orphan XML resource."""
    rows = '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1"><v>42</v></c></row>'
    fidelity_book(path, rows=rows, label="Inputs")
    original = path.read_bytes()
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    with zipfile.ZipFile(io.BytesIO(original)) as source, zipfile.ZipFile(path, "w") as target:
        target.writestr("xl/orphanStrings.xml", '<' + orphan_root + ' xmlns="' + namespace
                        + '"><si><t>ORPHAN-STRING</t></si></' + orphan_root + '>')
        for info in source.infolist():
            payload = source.read(info)
            if info.filename == "xl/_rels/workbook.xml.rels":
                payload = payload.replace(b"</Relationships>", XML_SST_RELATION + b"</Relationships>")
            target.writestr(info, payload)
        target.writestr("xl/sharedStrings.xml", '<sst xmlns="' + namespace
                        + '"><si><t>ACTIVE-STRING</t></si></sst>')
        target.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                        '<Default Extension="xml" ContentType="application/xml"/>'
                        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                        '<Override PartName="/xl/workbook.xml" ContentType="'
                        + {".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
                           ".xlsm": "application/vnd.ms-excel.sheet.macroEnabled.main+xml"}[path.suffix] + '"/>'
                        '<Override PartName="/xl/worksheets/sheet1.xml" '
                        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                        '<Override PartName="/xl/styles.xml" '
                        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                        '<Override PartName="/xl/sharedStrings.xml" ContentType="' + XML_SST_MEDIA + '"/>'
                        '<Override PartName="/xl/orphanStrings.xml" ContentType="' + orphan_type + '"/></Types>')
    return path


@pytest.mark.parametrize("suffix", [".xlsx", ".xlsm"])
@pytest.mark.parametrize("orphan_type,orphan_root,coverage", [
    ("application/xml", "sst", "complete"),
    ("application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml", "sst", "partial"),
    ("application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml", "unsupported", "partial"),
], ids=["generic-resource", "typed-extra-sst", "typed-unsupported-extra"])
def test_public_xml_shared_strings_bind_only_to_the_owning_workbook_relationship(
        tmp_path, suffix, orphan_type, orphan_root, coverage):
    # GIVEN an earlier orphan XML resource containing a different string at index zero
    path = _shared_string_book(tmp_path / ("strings" + suffix), orphan_type=orphan_type, orphan_root=orphan_root)
    with zipfile.ZipFile(path) as archive:
        payloads = {part: archive.read(part) for part in ("xl/orphanStrings.xml", "xl/sharedStrings.xml")}
        parts = archive.namelist()
    assert (parts.index("xl/orphanStrings.xml"), parts.index("xl/sharedStrings.xml")) == (0, 6), (
        "the orphan must physically precede the actual related string table")
    # WHEN public inspection binds source cache indices through the workbook's real relationship
    report = brewdoc.inspect_document(path)
    cell = _cells_from_report(report)["A1"]
    # THEN native cache evidence stays correct before and after optional typed-value enrichment
    assert (cell["location"], cell["details"]["value"], cell["details"].get("source_cached_value"),
            cell["details"]["raw_value"], cell["details"]["value_type"]) == (
        {"kind": "workbook-cell", "part": "xl/worksheets/sheet1.xml", "member_ordinal": 6,
         "sheet": "Inputs", "sheet_ordinal": 1, "cell": "A1", "qualified_cell": "'Inputs'!A1"},
        "ACTIVE-STRING", "ACTIVE-STRING", "0", "string",
    ), "an orphan table must never shift a native shared-string cache or its original cell location"
    assert [(item["text"], item["location"]["part"], item["location"]["member_ordinal"])
            for item in report["findings"] if item["text"] == "ORPHAN-STRING"] == [
        ("ORPHAN-STRING", "xl/orphanStrings.xml", 1),
    ], "orphan text must remain independently recoverable at its original package occurrence"
    assert [row["status"] for row in report["coverage"]
            if row["document"] == "document/000001" and row["capability"] == "cells"] == [coverage], (
        "generic XML resources and extra declared shared-string parts have distinct native coverage")
    assert {item["location"]["part"]: brewdoc.read_document_artifact(path, item["artifact"])
            for item in report["components"] if item["byte_size"] is not None
            and item["location"].get("part") in payloads} == payloads, (
        "both active and orphan payloads must round-trip as their exact original bytes")
    assert brewdoc.inspect_document(path) == report, "repeated source findings and artifact references must be deterministic"


@pytest.mark.parametrize("suffix", [".xlsx", ".xlsm"])
@pytest.mark.parametrize("replacement", [
    b"",
    XML_SST_RELATION.replace(b"sharedStrings.xml", b"absent.xml"),
    XML_SST_RELATION + XML_SST_RELATION.replace(b'Id="strings"', b'Id="strings2"'),
    XML_SST_RELATION.replace(b'/>', b' TargetMode="External"/>'),
], ids=["missing-relationship", "missing-target", "duplicate-relationships", "external-target"])
def test_public_xml_shared_string_missing_or_ambiguous_owner_cannot_invent_native_cache(tmp_path, suffix, replacement):
    # GIVEN an otherwise recoverable source whose active string relationship cannot identify one owner
    path = _shared_string_book(tmp_path / ("unresolved" + suffix))
    with zipfile.ZipFile(path) as archive:
        original = archive.read("xl/_rels/workbook.xml.rels")
    assert original.count(XML_SST_RELATION) == 1, "the source must initially contain one actual string relationship"
    path.write_bytes(_rewrite(path.read_bytes(), {
        "xl/_rels/workbook.xml.rels": original.replace(XML_SST_RELATION, replacement),
    }))
    # WHEN independent inspection reports source evidence without choosing an arbitrary table
    report = brewdoc.inspect_document(path)
    # THEN the unresolved string cell stays unreported while independent numeric cells survive
    assert [(item["location"]["cell"], item["details"]["value"])
            for item in report["findings"] if item["kind"] == "cell"] == [("B1", 42.0)], (
        "optional calamine values cannot manufacture a native cache for an unresolved shared-string owner")
    assert [row["status"] for row in report["coverage"]
            if row["document"] == "document/000001" and row["capability"] == "cells"] == ["partial"], (
        "missing, duplicate and external string owners must remain explicitly incomplete")
    assert brewdoc.inspect_document(path) == report, "unresolved ownership findings and source artifacts must be deterministic"


@pytest.mark.parametrize("suffix", [".xlsx", ".xlsm"])
@pytest.mark.parametrize("duplicate_part", ["xl/sharedStrings.xml", "xl/_rels/workbook.xml.rels"])
@pytest.mark.parametrize("duplicate_kind", ["identical", "unreadable"])
def test_public_xml_duplicate_shared_string_members_keep_occurrences_without_guessing_owner(
        tmp_path, suffix, duplicate_part, duplicate_kind):
    # GIVEN two physical occurrences of the active table or its relationship member
    path = _shared_string_book(tmp_path / ("duplicate" + suffix))
    with zipfile.ZipFile(path) as archive:
        original = archive.read(duplicate_part)
    duplicate = {"identical": original, "unreadable": b"<unclosed>"}[duplicate_kind]
    with zipfile.ZipFile(path, "a") as archive, pytest.warns(UserWarning, match="Duplicate name:"):
        archive.writestr(duplicate_part, duplicate)
    with zipfile.ZipFile(path) as archive:
        ordinals = [ordinal for ordinal, info in enumerate(archive.infolist(), 1) if info.filename == duplicate_part]
    assert len(ordinals) == 2, "the source must retain exactly two original physical member occurrences"
    # WHEN public inspection preserves occurrence provenance and rejects ambiguous active ownership
    report = brewdoc.inspect_document(path)
    # THEN neither first nor last duplicate can supply a fabricated source-cache cell
    assert [(item["location"]["cell"], item["details"]["value"])
            for item in report["findings"] if item["kind"] == "cell"] == [("B1", 42.0)] * {
                ("xl/sharedStrings.xml", "identical"): 1, ("xl/sharedStrings.xml", "unreadable"): 1,
                ("xl/_rels/workbook.xml.rels", "identical"): 2, ("xl/_rels/workbook.xml.rels", "unreadable"): 1,
            }[duplicate_part, duplicate_kind], (
        "an ambiguous active member cannot resolve index zero even when duplicate payloads are identical")
    assert [(item["location"]["member_ordinal"], brewdoc.read_document_artifact(path, item["artifact"]))
            for item in report["components"] if item["location"].get("part") == duplicate_part
            and item["byte_size"] is not None] == [(ordinals[0], original), (ordinals[1], duplicate)], (
        "each duplicate occurrence must retain its exact source ordinal and retrievable payload")
    assert [row["status"] for row in report["coverage"]
            if row["document"] == "document/000001" and row["capability"] == "cells"] == ["partial"], (
        "duplicate package evidence must remain incomplete even when every duplicate payload is retained")
    assert brewdoc.inspect_document(path) == report, "duplicate occurrence identities and artifact keys must be deterministic"


@pytest.mark.parametrize("suffix", [".xlsx", ".xlsm"])
def test_public_xml_shared_string_target_with_unsupported_root_keeps_bytes_without_native_guess(tmp_path, suffix):
    # GIVEN a correctly related part whose XML cannot provide the declared shared-string schema
    path = _shared_string_book(tmp_path / ("unsupported" + suffix))
    unsupported = b'<unknown xmlns="urn:example:unsupported"><si><t>UNSUPPORTED-STRING</t></si></unknown>'
    path.write_bytes(_rewrite(path.read_bytes(), {"xl/sharedStrings.xml": unsupported}))
    with zipfile.ZipFile(path) as archive:
        original = archive.read("xl/sharedStrings.xml")
    assert original == unsupported, "the active relationship must actually target the unsupported XML source"
    # WHEN public inspection preserves generic XML evidence without treating it as a decoded SST
    report = brewdoc.inspect_document(path)
    # THEN the native string cell is unavailable while the unsupported source remains retrievable
    assert [(item["location"]["cell"], item["details"]["value"])
            for item in report["findings"] if item["kind"] == "cell"] == [("B1", 42.0)], (
        "matching local child names inside an unsupported XML namespace cannot prove a native cell cache")
    assert [brewdoc.read_document_artifact(path, item["artifact"]) for item in report["components"]
            if item["location"].get("part") == "xl/sharedStrings.xml" and item["byte_size"] is not None] == [unsupported], (
        "unsupported source XML must remain byte-exact evidence after native semantic extraction refuses it")
    assert [(row["status"], row["reason"], row["locations"]) for row in report["coverage"]
            if row["document"] == "document/000001" and row["capability"] == "cells"] == [(
        "partial", "unsupported shared-string target root; list index out of range", [
            {"kind": "package", "part": "xl/sharedStrings.xml", "member_ordinal": 7},
            {"kind": "workbook-cell", "part": "xl/worksheets/sheet1.xml", "member_ordinal": 6,
             "sheet": "Inputs", "sheet_ordinal": 1, "cell": "A1", "qualified_cell": "'Inputs'!A1"},
        ],
    )], (
        "the unsupported active root must produce an explicit failure at its original package occurrence")


@pytest.mark.parametrize("suffix", [".xlsx", ".xlsm"])
def test_source_cells_keep_offset_errors_missing_cache_shared_formulas_and_merge(tmp_path, suffix):
    # GIVEN explicit sparse cells, a hidden row/column and a shared formula definition
    rows = ('<row r="5" hidden="1"><c r="C5" t="inlineStr"><is><t>offset</t></is></c>'
            '<c r="D5" t="e"><v>#DIV/0!</v></c><c r="E5" s="1"/>'
            '<c r="F5"><f>1+2</f></c><c r="G5"><f t="shared" si="7" ref="G5:G6">'
            'A5+$B$2+SUM(C$3)+"A1"</f><v>3</v></c></row>'
            '<row r="6"><c r="G6"><f t="shared" si="7"/><v>4</v></c></row>'
            '<row r="100"><c r="AA100"><v>42</v></c></row>')
    path = fidelity_book(tmp_path / ("source" + suffix), rows=rows, label="Bob's Inputs")
    with zipfile.ZipFile(path) as archive:
        worksheet = archive.read("xl/worksheets/sheet1.xml").decode()
    assert '<c r="D5" t="e"><v>#DIV/0!</v></c>' in worksheet, "native source must contain an error cache"
    worksheet = worksheet.replace("<sheetData>", '<cols><col min="4" max="4" hidden="1"/></cols><sheetData>')
    worksheet = worksheet.replace("</worksheet>", '<mergeCells><mergeCell ref="C5:C6"/></mergeCells></worksheet>')
    data = _rewrite(path.read_bytes(), {"xl/worksheets/sheet1.xml": worksheet})
    # WHEN independent inspection reads all native metadata before a readable selection
    context = _inspect(data, "source" + suffix)
    cells = _cells(context)
    # THEN errors, blanks, absent caches and shared references remain distinguishable
    actual = {address: (item["location"]["qualified_cell"], item["details"]["value"],
                        item["details"]["value_type"], item["details"]["formula"],
                        item["details"]["cached_value_state"], item["details"]["error"],
                        item["details"]["merge_origin"], item["details"]["merge_range"])
              for address, item in cells.items()}
    assert actual == {
        "C5": ("'Bob''s Inputs'!C5", "offset", "string", None, "not_formula", None, "C5", "C5:C6"),
        "D5": ("'Bob''s Inputs'!D5", "#DIV/0!", "error", None, "not_formula", "#DIV/0!", None, None),
        "E5": ("'Bob''s Inputs'!E5", None, "blank", None, "not_formula", None, None, None),
        "F5": ("'Bob''s Inputs'!F5", None, "blank", "1+2", "missing", None, None, None),
        "G5": ("'Bob''s Inputs'!G5", 3.0, "number", 'A5+$B$2+SUM(C$3)+"A1"', "present", None, None, None),
        "G6": ("'Bob''s Inputs'!G6", 4.0, "number", 'A6+$B$2+SUM(C$3)+"A1"', "present", None, None, None),
        "AA100": ("'Bob''s Inputs'!AA100", 42.0, "number", None, "not_formula", None, None, None),
    }, "source-addressed records must retain every populated or metadata-bearing cell exactly"
    assert [(item["kind"], item["location"]["sheet"], item["details"].get("row"),
             item["details"].get("min")) for item in context.findings
            if item["kind"] in ("hidden-row", "hidden-column")] == [
        ("hidden-row", "Bob's Inputs", None, None), ("hidden-column", "Bob's Inputs", None, "4"),
    ], "row and column hiding must remain independent metadata"


def test_native_workbook_names_hidden_sheet_external_targets_and_determinism(tmp_path):
    # GIVEN a very-hidden source sheet and a hidden external defined expression
    path = fidelity_book(tmp_path / "hidden.xlsx", rows='<row r="5"><c r="C5"><v>5</v></c></row>')
    with zipfile.ZipFile(path) as archive:
        workbook = archive.read("xl/workbook.xml").decode()
    assert 'name="東京"' in workbook, "the original Unicode sheet name must be present"
    workbook = workbook.replace('sheetId="1"', 'state="veryHidden" sheetId="1"')
    workbook = workbook.replace("</workbook>", '<definedNames><definedName name="remote" hidden="1" '
                                'localSheetId="0">\'[remote.xlsx]Inputs\'!$C$5</definedName>'
                                '</definedNames></workbook>')
    data = _rewrite(path.read_bytes(), {"xl/workbook.xml": workbook})
    # WHEN the same original bytes are inspected twice
    first, second = _inspect(data), _inspect(data)
    # THEN named expressions and hidden source state retain exact stable provenance
    assert first.report({}) == second.report({}), "repeated independent workbook reports must be identical"
    assert [(item["kind"], item["text"], item["details"]) for item in first.findings
            if item["kind"] == "defined-name"] == [(
        "defined-name", "'[remote.xlsx]Inputs'!$C$5",
        {"source_attributes": {"name": "remote", "hidden": "1", "localSheetId": "0"}},
    )], "defined names must retain hidden state, scope and original external expression"
    assert [(item["location"]["sheet_ordinal"], item["details"]["state"],
             item["details"]["occupied_range"]) for item in first.findings
            if item["kind"] == "sheet"] == [(1, "veryHidden", "C5:C5")], (
        "hidden source sheet ordinal and occupied range must survive independently of readable selection")


def _ods(rows):
    output = io.BytesIO()
    content = ('<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
               'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
               'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
               'xmlns:calcext="urn:org:documentfoundation:names:experimental:calc:xmlns:calcext:1.0" '
               'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0">'
               '<office:automatic-styles><style:style style:name="hidden" style:family="table">'
               '<style:table-properties table:display="false"/></style:style></office:automatic-styles>'
               '<office:body><office:spreadsheet><table:table table:name="Inputs" table:style-name="hidden">'
               + rows + '</table:table><table:named-expressions><table:named-expression table:name="limit" '
               'table:expression="of:=1+2" table:base-cell-address="$Inputs.$A$1"/>'
               '</table:named-expressions></office:spreadsheet></office:body></office:document-content>')
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        archive.writestr("content.xml", content)
        archive.writestr("META-INF/manifest.xml",
                         '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
                         '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
                         '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                         '</manifest:manifest>')
    return output.getvalue()


@pytest.mark.corpus
def test_ods_hidden_selection_summarizes_visible_blanks_without_changing_report(tmp_path):
    # GIVEN one styled repeat after the sentence in Visible!A5
    path = Path(__file__).parent / "fixtures/ods/calamine-any_sheets.ods"
    table = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
    with zipfile.ZipFile(path) as archive:
        sheet = ET.fromstring(archive.read("content.xml")).find(".//" + table + "table")
    cell = sheet.findall(table + "table-row")[4][1]
    assert (hashlib.sha256(path.read_bytes()).hexdigest(), sheet.get(table + "name"), cell.tag, cell.attrib) == (
        "1aef869b5e34ad735010ca37a27fcf081824fd45d2af351542a74d03e3fed01d", "Visible", table + "table-cell",
        {table + "number-columns-repeated": "16383", table + "style-name": "ce1"},
    ), "the source must explicitly repeat the styled blank from B5 to XFD5"
    # WHEN only Hidden is selected and the original inspection evidence is saved
    artifact = tmp_path / "report.json"
    code, receipt, markdown = brewdoc.run(path, sheets=["Hidden"], artifact_outputs={"inspection/report": artifact})
    payload = artifact.read_bytes()
    findings = json.loads(payload)["findings"]
    appended = markdown[len(readable_projection(markdown)):]
    # THEN only the supplement folds all 16,383 records in their original position
    assert (code, receipt["inspection"]["findings"], len(payload), hashlib.sha256(payload).hexdigest()) == (
        0, 16432, 11653292, "54586c517ca067688504161e5d2d74e110f6c7f7977d0992fd3a2d44f2d5c96a",
    ), "selection and presentation must preserve the full ordered report"
    assert len(appended.encode()) <= 24 * 1024, "the bound supplement must fit in 24 KiB"
    summary = dict(findings[38], kind="explicit blank cells B5:XFD5 (16383)", details={
        "document": "document/000001", "first": "finding/000039", "last": "finding/016421",
        "range": "B5:XFD5", "count": 16383, "shared": findings[38]["details"],
    })
    assert appended.split("\n", 2)[2] == inspection_markdown({
        "findings": findings[:38] + [summary] + findings[16421:],
    }), "all 49 other items must surround one summary with original location and shared details"


def _unchanged(rows):
    return rows


def _summarized_row(rows):
    return [rows[0], dict(rows[1], kind="explicit blank cells A1:P1 (16)", details={
        "document": "document/000001", "first": "finding/000002", "last": "finding/000017",
        "range": "A1:P1", "count": 16, "shared": rows[1]["details"],
    }), *rows[17:]]


@pytest.mark.parametrize("width,parents,records,display,fences", [
    pytest.param(15, (), _unchanged, _unchanged, 15, id="short"),
    pytest.param(16, (), _unchanged, _summarized_row, 1, id="complete"),
    pytest.param(16, (_ods(""),), _unchanged, _unchanged, 16, id="embedded"),
    pytest.param(16, (), lambda rows: rows[:8] + rows[9:], _unchanged, 15, id="missing-H1"),
    pytest.param(16, (), lambda rows: rows + [dict(rows[8], id="finding/000020")],
                 _unchanged, 17, id="duplicate-H1-after-repeat"),
])
def test_ods_supplement_folds_only_root_repeats_with_safe_fences(width, parents, records, display, fences):
    # GIVEN a native repeat whose style can close a normal Markdown fence
    repeat = f'<table:table-cell table:style-name="```" table:number-columns-repeated="{width}"/>'
    source = _ods("<table:table-row>" + repeat + "</table:table-row>")
    report = _inspect(source, "source.ods", parents=parents).report({})
    assert [row["location"]["cell"] for row in report["findings"][1:width + 1]] == [
        letter + "1" for letter in "ABCDEFGHIJKLMNOP"[:width]
    ], "the original repeat must start after the sheet finding with H1 at index eight"
    # WHEN the admitted sequence has a gap, duplicate or unambiguous addresses
    report["findings"] = records(report["findings"])
    expected = inspection_markdown({"findings": display(report["findings"])})
    markdown = inspection_markdown(report)
    # THEN only complete and unambiguous root repeats may share one fenced item
    assert (markdown, markdown.count("\n````json\n"), markdown.count("\n````\n")) == (
        expected, fences, fences,
    ), "unsafe repeats must remain verbatim and style text cannot close a fence"


def test_ods_note_stays_beside_the_value_of_its_cell(tmp_path):
    # GIVEN notes in a text cell, a bare cell, a paragraph and an error cell
    note = '<office:annotation><text:p>see</text:p><text:p>below</text:p></office:annotation>'
    text = '<table:table-cell office:value-type="string">%s</table:table-cell>'
    path = tmp_path / "notes.ods"
    path.write_bytes(_ods("<table:table-row>" + text % (note + "<text:p>value</text:p>")
                          + "<table:table-cell>%s</table:table-cell>" % note + text % ("<text:p>a%sb</text:p>" % note)
                          + '<table:table-cell calcext:value-type="error">%s<text:p>#DIV/0!</text:p></table:table-cell>'
                          % note + text % "<text:p>plain</text:p>" + "</table:table-row>"))
    # WHEN the workbook is inspected and rendered
    cells = _cells(_inspect(path.read_bytes(), "notes.ods"))
    markdown, _receipt = brewdoc.render_book(path)
    # THEN the note is a detail of its cell and no part of the value, error or readable text
    fields = ("source_cached_value", "value", "raw_value", "value_type", "note")
    assert {address: tuple(item["details"].get(field) for field in fields) for address, item in cells.items()} == {
        "A1": ("value", "value", "value", "string", "see\nbelow"), "B1": (None, None, "", "blank", "see\nbelow"),
        "C1": ("ab", "ab", "ab", "string", "see\nbelow"), "D1": (None, "#DIV/0!", "#DIV/0!", "error", "see\nbelow"),
        "E1": ("plain", "plain", "plain", "string", None)}, "values and notes"
    assert markdown.endswith("| 1 | value |  | ab | #DIV/0! | plain |\n\nExplicit blanks: B1.\n"), "readable row"


def test_xlsx_phonetic_guide_is_no_part_of_the_cell_text(tmp_path):
    # GIVEN a shared string and an inline string that both carry a pronunciation
    guided = "<t>東京</t>%s", "<r><t>課</t></r><r><t>長</t></r>%s"
    shared, inline = (text % '<rPh sb="0" eb="2"><t>%s</t></rPh><phoneticPr fontId="1"/>' % guide
                      for text, guide in zip(guided, ("トウキョウ", "カチョウ")))
    data = _shared_string_book(tmp_path / "source.xlsx").read_bytes()
    namespace = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    data = _rewrite(data, {
        "xl/sharedStrings.xml": "<sst %s><si>%s</si></sst>" % (namespace, shared),
        "xl/worksheets/sheet1.xml": '<worksheet %s><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
                                    '<c r="B1" t="inlineStr"><is>%s</is></c></row></sheetData></worksheet>'
                                    % (namespace, inline)})
    # WHEN the workbook is inspected
    cells = _cells(_inspect(data))
    # THEN the native text equals the shown text and an inline guide stays with its cell
    fields = ("source_cached_value", "value", "phonetic")
    assert {address: tuple(item["details"].get(field) for field in fields) for address, item in cells.items()} == {
        "A1": ("東京", "東京", None), "B1": ("課長", "課長", "カチョウ")}, "phonetic guides"


def test_ods_source_repeats_formula_error_visibility_and_merge_are_addressed():
    # GIVEN repeated empty rows and columns preceding source cells and a formula error
    data = _ods('<table:table-column table:number-columns-repeated="3" table:visibility="collapse"/>'
                '<table:table-row table:number-rows-repeated="4"><table:table-cell/></table:table-row>'
                '<table:table-row table:visibility="collapse"><table:table-cell table:number-columns-repeated="2"/>'
                '<table:table-cell office:value-type="string" table:number-rows-spanned="2">'
                '<text:p>offset</text:p></table:table-cell><table:table-cell office:value-type="string" '
                'calcext:value-type="error" table:formula="of:=1/0"><text:p>#DIV/0!</text:p></table:table-cell></table:table-row>'
                '<table:table-row><table:table-cell table:number-columns-repeated="2"/>'
                '<table:covered-table-cell/></table:table-row>')
    assert b'table:number-rows-repeated="4"' in data, "source must use native repeat coordinates"
    # WHEN native ODS structure is inspected without rendering a selected sheet
    context = _inspect(data, "source.ods")
    cells = _cells(context)
    # THEN offset values and errors retain exact source addresses and merge provenance
    assert {key: (cells[key]["details"]["value"], cells[key]["details"]["formula"],
                  cells[key]["details"]["error"], cells[key]["details"]["merge_range"])
            for key in ("C5", "D5", "C6")} == {
        "C5": ("offset", None, None, "C5:C6"),
        "D5": ("#DIV/0!", "of:=1/0", "#DIV/0!", None),
        "C6": (None, None, None, "C5:C6"),
    }, "ODS repeated structures must not erase addressed error or merge information"
    assert [(item["kind"], item["text"]) for item in context.findings if item["capability"] == "names"] == [
        ("named-expression", "of:=1+2"),
    ], "ODS named expressions must be preserved as original formula strings"


@pytest.mark.parametrize("source,cell_status,formula_status", [
    ("missing-shared-master", "complete", "partial"),
    ("invalid-error-index", "unavailable", "unavailable"),
    ("malformed-sheet", "unavailable", "unavailable"),
])
def test_unreadable_native_cell_evidence_cannot_claim_complete(tmp_path, source, cell_status, formula_status):
    # GIVEN a specific malformed cell or sheet source that cached values cannot repair
    variants = {
        "missing-shared-master": '<row r="5"><c r="C5"><f t="shared" si="99"/><v>3</v></c></row>',
        "invalid-error-index": '<row r="5"><c r="C5" t="s"><v>99</v></c></row>',
        "malformed-sheet": '<row r="5"><c r="C5"',
    }
    path = fidelity_book(tmp_path / "malformed.xlsx", rows=variants[source])
    assert path.is_file() is True, "the malformed source must exist before inspection"
    # WHEN the workbook scanner encounters incomplete native evidence
    context = _inspect(path.read_bytes())
    # THEN the affected cell/formula capability remains explicitly incomplete
    assert {item["capability"]: item["status"] for item in context.coverage.values()
            if item["capability"] in ("cells", "formulas")} == {
        "cells": cell_status, "formulas": formula_status,
    }, "native parse failures must not be overwritten by a final complete coverage update"


@pytest.mark.parametrize("axis", ["rows", "columns"])
@pytest.mark.parametrize("span", [-1, 0])
def test_ods_invalid_spans_stop_before_endpoint_conversion(monkeypatch, axis, span):
    # GIVEN an invalid span at A1 and a bounded lookup that cannot loop on negative columns
    attribute = f'table:number-{axis}-spanned="{span}"'
    data = _ods(f'<table:table-row><table:table-cell {attribute}/></table:table-row>')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        content = archive.read("content.xml")
    assert content.count(attribute.encode()) == 1, "one malformed span must reach native inspection"
    monkeypatch.setattr("brewdoc._inspection_workbook.column_letters", {1: "A"}.__getitem__)
    context = InspectionContext()
    document = context.document(data, "source.ods", parent=None, location={"kind": "source"})
    # WHEN inspecting the original content member
    _inspect_ods(((2, "content.xml", content),), context, document)
    # THEN the invalid span leaves a coverage gap without inventing a cell
    assert (_cells(context), context.coverage[document, "cells"]) == ({}, {
        "document": document, "capability": "cells", "status": "unavailable",
        "reason": "invalid ODS cell span",
        "locations": [{"kind": "package", "part": "content.xml", "member_ordinal": 2}],
    }), "nonpositive spans must stop the sheet before constructing an endpoint"


def test_ods_repeated_populated_cells_share_the_operation_record_limit():
    # GIVEN a compact ODS record that expands into more cells than admitted
    data = _ods('<table:table-row table:number-rows-repeated="50"><table:table-cell '
                'table:number-columns-repeated="50" office:value-type="float" office:value="1"/>'
                '</table:table-row>')
    assert b'table:number-columns-repeated="50"' in data, "compact source must encode repeated populated cells"
    # WHEN the shared operation has a small remaining record budget
    with pytest.raises(InspectionLimit, match="records limit exceeded"):
        _inspect(data, "source.ods", limits={"records": 100})
    # THEN expansion is refused before materializing thousands of findings


def test_distant_cell_does_not_spend_the_shared_record_limit_on_empty_cells(tmp_path):
    # GIVEN two cells whose rectangle holds 900,000 cells
    path = fidelity_book(tmp_path / "far.xlsx", rows=(
        '<row r="1"><c r="A1"><v>1</v></c></row><row r="90000"><c r="J90000"><v>2</v></c></row>'))
    # WHEN the source is inspected
    report = brewdoc.inspect_document(path)
    # THEN the skipped overlay is named and embedded documents keep their share of the records
    assert ([item["details"]["reason"] for item in report["findings"] if item["kind"] == "typed-cache-unavailable"],
            report["limits"]["consumed"]["records"] < 1000) == (
        ["dense native sheet range exceeds 100000 cells"], True), (
        "empty cells of one sheet must not exhaust the limit shared by every nested document")


ODS_SEVEN = '<table:table-cell office:value-type="float" office:value="7"/>'
ODS_RENT = '<table:table-cell office:value-type="string">%s<text:p>Rent</text:p></table:table-cell>'


@pytest.mark.parametrize("cell, after, value, shown", [
    ("<table:table-cell>%s</table:table-cell>", ODS_SEVEN, None, "| 1 | 1 |  | 7 |\n\nExplicit blanks: B1.\n"),
    ("<table:table-cell>%s</table:table-cell>", "", None, "| 1 | 1 |\n\nExplicit blanks: B1.\n"),
    (ODS_RENT, ODS_SEVEN, "Rent", "| 1 | 1 | Rent | 7 |\n"), (ODS_RENT, "", "Rent", "| 1 | 1 | Rent |\n"),
], ids=["comment-only-inside", "comment-only-at-the-edge", "comment-and-text-inside", "comment-and-text-at-the-edge"])
def test_ods_comment_is_reported_beside_the_cell_and_never_as_its_value(tmp_path, cell, after, value, shown):
    # GIVEN a cell with a comment, followed by another value or by nothing
    comment = "<office:annotation><text:p>Ask Bob about Q3</text:p></office:annotation>"
    path = tmp_path / "comment.ods"
    path.write_bytes(_ods('<table:table-row><table:table-cell office:value-type="float" office:value="1"/>'
                          + cell % comment + after + "</table:table-row>"))
    # WHEN the workbook is converted and inspected
    markdown, _tally = brewdoc.render_book(path)
    findings = brewdoc.inspect_document(path)["findings"]
    # THEN the comment stays in the report as its own text while the cell keeps only its content
    assert (markdown.rpartition("--- |\n")[2],
            [item["details"]["value"] for item in findings
             if item["kind"] == "cell" and item["location"]["cell"] == "B1"],
            [item["text"] for item in findings if item["kind"] == "xml-text"]) == (
        shown, [value], ["Ask Bob about Q3"]), "a comment must not be presented as a cell value or lost"


def test_ods_comment_of_repeated_cells_is_recorded_once_and_not_with_the_formula(tmp_path):
    # GIVEN one commented formula cell that the source repeats over two rows and two columns
    path = tmp_path / "repeated.ods"
    path.write_bytes(_ods(
        '<table:table-row table:number-rows-repeated="2"><table:table-cell table:number-columns-repeated="2" '
        'table:formula="of:=1+1" office:value-type="float" office:value="2"><office:annotation><text:p>Ask Bob</text:p>'
        '</office:annotation><text:p>2</text:p></table:table-cell></table:table-row>'))
    # WHEN the workbook is inspected
    findings = brewdoc.inspect_document(path)["findings"]
    # THEN the first cell carries the comment and no other record repeats it
    assert [(item["kind"], item["location"]["cell"], item["details"].get("note")) for item in findings
            if item["kind"] in ("cell", "formula")] == [
        ("cell", "A1", "Ask Bob"), ("formula", "A1", None), ("cell", "B1", None), ("formula", "B1", None),
        ("cell", "A2", None), ("formula", "A2", None), ("cell", "B2", None), ("formula", "B2", None)], (
        "a repeated comment multiplies the report without adding evidence")


def test_hyperlinks_find_every_relationship_with_their_identifier(tmp_path):
    # GIVEN links to a unique, a repeated and a missing relationship
    path = fidelity_book(tmp_path / "links.xlsx", rows='<row r="1"><c r="A1"><v>1</v></c></row>')
    with zipfile.ZipFile(path) as archive:
        members = [(info.filename, archive.read(info)) for info in archive.infolist()]
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    links = '<hyperlinks xmlns:r="%s">%s</hyperlinks>' % (office, "".join(
        '<hyperlink ref="A1" r:id="%s"/>' % key for key in ("one", "two", "none")))
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members:
            archive.writestr(name, data.replace(b"</worksheet>", links.encode() + b"</worksheet>"))
        archive.writestr("xl/worksheets/_rels/sheet1.xml.rels", (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' % "".join(
                '<Relationship Id="%s" Type="%s/hyperlink" Target="https://a.invalid/%d" TargetMode="External"/>' % (key, office, index)
                for index, key in enumerate(("one", "two", "two")))))
    # WHEN the workbook is inspected
    report = brewdoc.inspect_document(path)
    # THEN each match is a link and the missing one is named
    assert ([item["target"] for item in report["findings"] if item["kind"] == "cell-hyperlink"],
            [row["reason"] for row in report["coverage"] if row["capability"] == "links"]) == (
        ["https://a.invalid/0", "https://a.invalid/1", "https://a.invalid/2"],
        ["relationship reference is missing or ambiguous; cell hyperlink relationship missing"]), "an index must keep repeated identifiers"


def test_typed_values_never_push_the_native_inventory_out_of_the_report(tmp_path):
    # GIVEN a report limit that admits every native record but not a second copy of its long texts
    path = fidelity_book(tmp_path / "texts.xlsx", rows="".join(
        '<row r="%d"><c r="A%d" t="str"><v>%s</v></c></row>' % (row, row, "x" * 120) for row in range(1, 1001)))
    used = _inspect_document(path)[0]["limits"]["consumed"]["report_bytes"]
    # WHEN the same source is inspected within that limit
    report, _payloads = _inspect_document(path, _limits={"report_bytes": used + 66_000})
    # THEN all source cells stay in the report and the skipped overlay is named
    assert (sum(item["kind"] == "cell" for item in report["findings"]),
            [item["details"]["reason"] for item in report["findings"] if item["kind"] == "typed-cache-unavailable"],
            [row["status"] for row in report["coverage"] if row["capability"] == "cells"]) == (
        1000, ["typed values exceed the remaining report allowance"], ["complete"]), (
        "an optional overlay must not evict recorded source evidence")


@pytest.mark.parametrize("cell, shown", [
    ('<c r="A1"><f>1+2</f><v/></c>', "| 1 | [missing cached result] | 1 |\n"),
    ('<c r="A1"><f>1+2</f></c>', "| 1 | [missing cached result] | 1 |\n"),
    ('<c r="A1" t="str"><f>""</f><v/></c>', "| 1 | 1 |\n"),
    ('<c r="A1" s="1"><v/></c>', "| 1 | 1 |\n\nExplicit blanks: A1.\n"),
], ids=["empty-value", "no-value", "empty-string-result", "no-formula"])
def test_formula_with_an_empty_value_element_is_a_missing_result(tmp_path, cell, shown):
    # GIVEN a formula whose writer stored an empty value element, beside the neighbouring forms
    path = fidelity_book(tmp_path / "formula.xlsx", rows='<row r="1">%s<c r="B1"><v>1</v></c></row>' % cell)
    # WHEN the sheet is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN only a formula without any stored result is reported as missing
    assert markdown.rpartition("--- |\n")[2] == shown, (
        "an uncalculated formula must not look like an empty cell")


@pytest.mark.parametrize("formula,origin,destination,expected", [
    ("'Input A1'!A5+$B$2", "G5", "G6", "'Input A1'!A6+$B$2"),
    ("'Bob''s A1'!C$3", "D4", "AA100", "'Bob''s A1'!Z$3"),
])
def test_shared_formula_translation_preserves_quoted_sheet_names(formula, origin, destination, expected):
    # GIVEN a relative cell reference after a quoted sheet name containing cell-like text
    assert formula.count("!") == 1, "the source must contain exactly one qualified sheet reference"
    # WHEN a shared formula is translated to its follower cell
    actual = _shift_formula(formula, origin, destination)
    # THEN only the cell reference changes and the original sheet name remains literal
    assert actual == expected, "quoted sheet names must not be mistaken for shared A1 cell references"


def test_formula_hyperlink_and_empty_string_cache_remain_distinct_from_blanks(tmp_path):
    # GIVEN an inert hyperlink formula and a present empty string cache beside an explicit blank
    rows = ('<row r="5"><c r="C5" t="str"><f>HYPERLINK("javascript:original(1)","label")</f>'
            '<v>label</v></c><c r="D5" t="str"><f>""</f><v/></c><c r="E5"/></row>')
    path = fidelity_book(tmp_path / "links.xlsx", rows=rows)
    assert b'javascript:original(1)' in path.read_bytes(), "the original unsafe target must exist literally in the source"
    # WHEN static native inspection recovers formulas without evaluating them
    context = _inspect(path.read_bytes())
    cells = _cells(context)
    # THEN literal hyperlink targets and present empty strings remain exact
    assert [(item["location"]["cell"], item["target"]) for item in context.findings
            if item["kind"] == "formula-hyperlink"] == [("C5", "javascript:original(1)")], (
        "hyperlink formula source must expose its exact target without executing or filtering it")
    assert {key: (cells[key]["details"]["value"], cells[key]["details"]["value_type"],
                  cells[key]["details"]["cached_value_state"]) for key in ("D5", "E5")} == {
        "D5": ("", "string", "present"), "E5": (None, "blank", "not_formula"),
    }, "a present empty formula string cache must not be conflated with an explicit blank cell"


def test_embedded_odf_directory_uses_native_caches_and_preserves_original_scope(monkeypatch):
    # GIVEN two original member scopes and a spreadsheet without contiguous ZIP source bytes
    source = _ods('<table:table-row table:number-rows-repeated="4"><table:table-cell/></table:table-row>'
                  '<table:table-row table:visibility="collapse"><table:table-cell table:number-columns-repeated="2"/>'
                  '<table:table-cell office:value-type="float" office:value="2" table:number-rows-spanned="2" '
                  'table:formula="of:=1+1"/><table:table-cell office:value-type="string" '
                  'calcext:value-type="error" table:formula="of:=1/0">'
                  '<text:p>#DIV/0!</text:p></table:table-cell><table:table-cell table:formula="of:=2+2"/>'
                  '<table:table-cell office:value-type="date" office:date-value="2024-02-29"/>'
                  '<table:table-cell office:value-type="time" office:time-value="PT1H2M3S"/></table:table-row>'
                  '<table:table-row><table:table-cell table:number-columns-repeated="2"/>'
                  '<table:covered-table-cell/></table:table-row>'
                  '<table:table-row table:number-rows-repeated="93"><table:table-cell/></table:table-row>'
                  '<table:table-row><table:table-cell table:number-columns-repeated="26"/>'
                  '<table:table-cell office:value-type="float" office:value="42"/></table:table-row>')
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        content = archive.read("content.xml")
    members = ((7, "Object A/content.xml", content), (8, "Object B/content.xml", content))
    context = InspectionContext()
    parent = context.document(source, "parent.odt", parent=None, location={"kind": "source"})
    child = context.document_parts("Object A/", "application/vnd.oasis.opendocument.spreadsheet",
                                   parent=parent, location={"kind": "manifest", "prefix": "Object A/"},
                                   component=None, source_members=())
    assert context.payloads == {}, "the overlay must start with no newly registered physical payloads"
    monkeypatch.setattr("brewdoc._inspection_workbook._cached_values",
                        lambda *args: pytest.fail("directory overlay must never invoke calamine"))
    monkeypatch.setattr("brewdoc._inspection_workbook.zipfile.ZipFile",
                        lambda *args, **kwargs: pytest.fail("directory overlay must never rebuild a ZIP"))
    # WHEN native inspection receives the original scoped members without fabricated ZIP bytes
    inspect_workbook(None, "Object A/", context, child, members=members, prefix="Object A/",
                     contiguous_source=False, media_type="application/vnd.oasis.opendocument.spreadsheet")
    cells = _cells(context)
    # THEN all native caches, locations and formula states remain within the selected directory
    assert {address: (item["details"]["value"], item["details"]["value_type"],
                     item["details"]["cached_value_state"], item["details"]["merge_range"],
                     item["location"]["part"], item["location"]["member_ordinal"])
            for address, item in cells.items()} == {
        "C5": (2.0, "number", "present", "C5:C6", "Object A/content.xml", 7),
        "D5": ("#DIV/0!", "error", "present", None, "Object A/content.xml", 7),
        "E5": (None, "blank", "missing", None, "Object A/content.xml", 7),
        "F5": ("2024-02-29", "date", "not_formula", None, "Object A/content.xml", 7),
        "G5": ("PT1H2M3S", "time", "not_formula", None, "Object A/content.xml", 7),
        "C6": (None, "blank", "not_formula", "C5:C6", "Object A/content.xml", 7),
        "AA100": (42.0, "number", "not_formula", None, "Object A/content.xml", 7),
    }, "child source caches must be decoded directly without mixing identical sibling sheets"
    assert (context.payloads, context.consumed["retained_bytes"],
            [(item["text"], item["location"]["part"]) for item in context.findings
             if item["kind"] == "named-expression"]) == (
        {}, 0, [("of:=1+2", "Object A/content.xml")],
    ), "semantic overlay must not retain or inventory the already admitted bytes a second time"


def test_xls_parent_cache_preserves_same_address_in_embedded_ods(tmp_path):
    # GIVEN an XLS Book stream and a second stream with a different Inputs!A1 value
    from test_biff import compound_book, record, stream

    child = _ods('<table:table-row><table:table-cell office:value-type="float" office:value="97"/>'
                 '</table:table-row>')
    standalone = _cells(_inspect(child, "nested.ods"))["A1"]
    assert (standalone["location"]["qualified_cell"], standalone["details"]["value"]) == (
        "'Inputs'!A1", 97.0), "the child must expose its own numeric cache"
    number = record(0x0203, struct.pack("<HHHd", 0, 0, 0, 1.0))
    parent = bytearray(compound_book(stream(number, sheet_name="Inputs")))
    # Add eight regular sectors starting at sector 10 and link the Book's right sibling.
    struct.pack_into("<8I", parent, 512 + 4 * 10, *range(11, 18), 0xFFFFFFFE)
    struct.pack_into("<I", parent, 1024 + 128 + 72, 2)
    entry = 1024 + 256
    label = "nested.ods\0".encode("utf-16le")
    parent[entry:entry + len(label)] = label
    struct.pack_into("<HBBIII", parent, entry + 64, len(label), 2, 0, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)
    struct.pack_into("<IQ", parent, entry + 116, 10, 4096)
    parent.extend(child.ljust(4096, b"\0"))
    path = tmp_path / "parent.xls"
    path.write_bytes(parent)
    # WHEN the parent's typed caches are applied after recursive child inspection
    report = brewdoc.inspect_document(path)
    cells = [item for item in report["findings"] if item["kind"] == "cell"]
    # THEN each occurrence keeps its own value and the child's complete native evidence
    assert ([(item["document"], item["location"]["qualified_cell"], item["details"]["value"])
             for item in cells], cells[-1]["details"]) == ([
        ("document/000001", "'Inputs'!A1", 1.0), ("document/000002", "'Inputs'!A1", 97.0),
    ], standalone["details"]), "parent and child cache coordinates must stay document-local"


def test_xls_vba_project_marker_without_directory_cannot_claim_complete_macros():
    # GIVEN real CFB streams containing a valid BIFF workbook and a PROJECT marker without VBA dir
    from test_biff import stream
    from test_compound import compound_fixture
    from brewdoc._compound import read_compound

    workbook = stream(b"", sheet_name="S")
    data = bytearray(compound_fixture())
    directory = 1024
    encoded = "Workbook\0".encode("utf-16le")
    data[directory + 128:directory + 128 + len(encoded)] = encoded
    struct.pack_into("<H", data, directory + 128 + 64, len(encoded))
    struct.pack_into("<I", data, directory + 128 + 72, 2)
    struct.pack_into("<Q", data, directory + 128 + 120, len(workbook))
    struct.pack_into("<Q", data, directory + 120, 128)
    encoded = "PROJECT\0".encode("utf-16le")
    data[directory + 256:directory + 256 + len(encoded)] = encoded
    struct.pack_into("<HBBIII", data, directory + 256 + 64, len(encoded), 2, 1,
                     0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)
    struct.pack_into("<IQ", data, directory + 256 + 116, 1, 3)
    struct.pack_into("<I", data, 1536 + 4, 0xFFFFFFFE)
    data[2048:2048 + len(workbook)] = workbook
    data[2112:2115] = b"abc"
    source = bytes(data)
    precondition = read_compound(source, InspectionContext(), "precondition")
    assert [(item["name"], item["data"]) for item in precondition[1:]] == [
        ("Workbook", workbook), ("PROJECT", b"abc"),
    ], "actual CFB inventory must expose both original streams before semantic inspection"
    # WHEN the workbook reader recognizes VBA evidence independently of a dir stream
    context = InspectionContext()
    document = context.document(source, "source.xls", parent=None, location={"kind": "source"})
    inspect_workbook(source, "source.xls", context, document)
    # THEN missing VBA metadata is explicit and its original payload remains retrievable
    assert (context.coverage[(document, "macros")]["status"],
            context.coverage[(document, "macros")]["reason"],
            [item for item in context.payloads.values() if item == b"abc"]) == (
        "unavailable", "VBA metadata dir stream missing", [b"abc"],
    ), "malformed macro-bearing XLS content must not become a complete zero-macro report"


@pytest.mark.parametrize("formula,expected", [
    ("SUM(A:A)+SUM(1:1)", "SUM(B:B)+SUM(2:2)"),
    ("SUM($A:$B)+SUM($1:$3)+SUM(A:$C)+SUM(1:$3)", "SUM($A:$B)+SUM($1:$3)+SUM(B:$C)+SUM(2:$3)"),
    ("LOG10.name+A1", "LOG10.name+B2"),
    ("模型A1+A1模型+LOG10.данные+A1", "模型A1+A1模型+LOG10.данные+B2"),
    ("A1\u0301+A1?name+A1", "A1\u0301+A1?name+B2"),
    ("'Budget A1'!A1+'Bob''s A1'!$B2", "'Budget A1'!B2+'Bob''s A1'!$B3"),
    ("SUM(A1:B2!C5)", "SUM(A1:B2!D6)"),
    ("'[external.xlsx]Budget A1'!A1+[1]A1:B2!C5", "'[external.xlsx]Budget A1'!B2+[1]A1:B2!D6"),
    ('SUM(Table1[[#Headers],[A1]])+A1+LOG10.name+LOG10(2)+"A1"',
     'SUM(Table1[[#Headers],[A1]])+B2+LOG10.name+LOG10(2)+"A1"'),
    ("SUM(Table1[Column']A1])+A1", "SUM(Table1[Column']A1])+B2"),
])
def test_public_shared_formula_translation_preserves_complete_reference_and_name_tokens(tmp_path, formula, expected):
    # GIVEN a shared formula master and follower offset by one original row and column
    rows = ('<row r="5"><c r="C5"><f t="shared" si="1" ref="C5:D6">'
            + escape(formula) + '</f><v>1</v></c></row>'
            '<row r="6"><c r="D6"><f t="shared" si="1"/><v>2</v></c></row>')
    path = fidelity_book(tmp_path / "shared.xlsx", rows=rows, label="Inputs")
    with zipfile.ZipFile(path) as archive:
        source = archive.read("xl/worksheets/sheet1.xml")
    assert escape(formula).encode() in source, "the exact master expression must exist in the original XML"
    # WHEN independent inspection and normal conversion resolve the follower's relative references
    report = brewdoc.inspect_document(path)
    cells = _cells_from_report(report)
    code, receipt, markdown = brewdoc.run(path)
    # THEN row/column axes shift while strings, sheet qualifiers and full defined names stay literal
    assert (cells["C5"]["details"]["formula"], cells["D6"]["details"]["formula"],
            code, receipt["file_ok"], expected in markdown) == (
        formula, expected, 0, True, True,
    ), "shared formula evidence and default Markdown must preserve the exact translated token semantics"


def test_shared_formula_without_cell_addresses_is_shifted_by_position(tmp_path):
    # GIVEN a shared formula whose definition and follower leave out their cell address
    path = fidelity_book(tmp_path / "shared.xlsx", label="Inputs", rows=(
        '<row><c><v>1</v></c><c><f t="shared" ref="B1:B2" si="0">A1*2</f><v>2</v></c></row>'
        '<row><c><v>5</v></c><c><f t="shared" si="0"/><v>10</v></c></row>'))
    # WHEN the workbook is inspected
    report = brewdoc.inspect_document(path)
    # THEN every cell keeps its value and formula, and nothing is reported as unread
    assert ({address: (item["details"]["value"], item["details"]["formula"])
             for address, item in _cells_from_report(report).items()},
            {row["capability"]: row["status"] for row in report["coverage"]
             if row["capability"] in ("cells", "formulas")}) == (
        {"A1": (1.0, None), "B1": (2.0, "A1*2"), "A2": (5.0, None), "B2": (10.0, "A2*2")},
        {"cells": "complete", "formulas": "complete"}), "cells without an address"


def test_unreadable_cell_address_costs_only_its_own_cell(tmp_path):
    # GIVEN an unreadable address before a formula cell that leaves its address out
    path = fidelity_book(tmp_path / "odd.xlsx", label="Inputs", rows=(
        '<row r="1"><c r="A1"><v>1</v></c><c r="??"><v>5</v></c><c><f>A1</f><v>2</v></c></row>'
        '<row r="2"><c r="A2"><v>3</v></c></row>'))
    # WHEN the workbook is inspected
    report = brewdoc.inspect_document(path)
    # THEN the other cells stay in the report beside the reason
    assert ({address: (item["details"]["value"], item["details"]["formula"])
             for address, item in _cells_from_report(report).items()},
            [(row["status"], row["reason"]) for row in report["coverage"] if row["capability"] == "cells"]) == (
        {"A1": (1.0, None), "B1": (2.0, "A1"), "A2": (3.0, None)},
        [("partial", "invalid workbook cell address: ??")]), "one unreadable address must not end the inspection"


def _cells_from_report(report):
    return {item["location"]["cell"]: item for item in report["findings"] if item["kind"] == "cell"}


@pytest.mark.parametrize("formula", ['of:=("#N/A")', 'of:="#N/A"&""', 'of:=NA()', 'of:=1/0'])
def test_public_ods_string_cache_never_uses_formula_syntax_to_guess_error_type(tmp_path, formula):
    # GIVEN an explicit standard ODF string cache without any separate error discriminator
    attributes = ('office:value-type="string" office:string-value="#N/A" table:formula="'
                  + escape(formula, {'"': '&quot;'}) + '"')
    path = tmp_path / "string-result.ods"
    path.write_bytes(_ods('<table:table-row><table:table-cell ' + attributes
                          + '><text:p>displayed result</text:p></table:table-cell></table:table-row>'))
    with zipfile.ZipFile(path) as archive:
        source = archive.read("content.xml").decode()
    assert attributes in source, "the source must declare the exact string cache and unevaluated formula"
    # WHEN public inspection and normal conversion read the original stored result
    report = brewdoc.inspect_document(path)
    details = _cells_from_report(report)["A1"]["details"]
    code, receipt, markdown = brewdoc.run(path)
    # THEN formula text cannot change the source cache type or make its string token a proven error
    assert (details["value"], details["value_type"], details["formula"], details["error"],
            details["cached_value_state"], code, receipt["file_ok"], "--- |\n| 1 | #N/A |\n\n" in markdown) == (
        "#N/A", "string", formula, None, "present", 0, True, True,
    ), "standard ODF strings and formula source must survive without formula evaluation or error inference"
    assert brewdoc.inspect_document(path) == report, "repeated reports must preserve all string-cache fields exactly"


def test_public_ods_missing_and_empty_string_or_error_caches_stay_distinct(tmp_path):
    # GIVEN typed formula cells with absent caches, explicit empty caches and a declared cached error
    cells = ('<table:table-cell office:value-type="string" table:formula="of:=[.B1]"/>'
             '<table:table-cell office:value-type="string" office:string-value="" table:formula="of:=[.C1]"/>'
             '<table:table-cell office:value-type="string" table:formula="of:=[.D1]"><text:p/></table:table-cell>'
             '<table:table-cell office:value-type="string" calcext:value-type="error" table:formula="of:=NA()"/>'
             '<table:table-cell office:value-type="string" calcext:value-type="error" '
             'office:string-value="#N/A" table:formula="of:=[.A1]"/>')
    path = tmp_path / "cache-states.ods"
    path.write_bytes(_ods('<table:table-row>' + cells + '</table:table-row>'))
    with zipfile.ZipFile(path) as archive:
        source = archive.read("content.xml").decode()
    assert cells in source, "all five cache representations must occur exactly in the admitted source"
    # WHEN public inspection reads cache presence without evaluating any formula
    report = brewdoc.inspect_document(path)
    actual = {address: (item["details"]["value"], item["details"]["value_type"],
                        item["details"]["error"], item["details"]["cached_value_state"])
              for address, item in _cells_from_report(report).items()}
    # THEN an empty string result is present while a missing typed result stays absent
    assert actual == {
        "A1": (None, "string", None, "missing"),
        "B1": ("", "string", None, "present"),
        "C1": ("", "string", None, "present"),
        "D1": (None, "error", None, "missing"),
        "E1": ("#N/A", "error", "#N/A", "present"),
    }, "native string and error types must preserve missing, empty and token-valued cache distinctions"
    assert brewdoc.inspect_document(path) == report, "typed cache states and original source attributes must be deterministic"


@pytest.mark.parametrize("attributes,text,expected_value,expected_type,expected_error,expected_cache", [
    ('office:value-type="string"', "#N/A is literal text", "#N/A is literal text", "string", None, "not_formula"),
    ('office:value-type="string"', "Err: sample text", "Err: sample text", "string", None, "not_formula"),
    ('office:value-type="string"', "#N/A", "#N/A", "string", None, "not_formula"),
    ('office:value-type="string" table:formula="of:=&quot;#N/A&quot;"', "#N/A", "#N/A", "string", None, "present"),
    ('office:value-type="float" office:value="42.5"', "#N/A is formatted text", 42.5, "number", None, "not_formula"),
    ('office:value-type="string" calcext:value-type="error" table:formula="of:=1/0"',
     "#DIV/0!", "#DIV/0!", "error", "#DIV/0!", "present"),
    ('office:value-type="string" calcext:value-type="error" office:string-value="#N/A" table:formula="of:=NA()"',
     "formatted error", "#N/A", "error", "#N/A", "present"),
    ('office:value-type="string" calcext:value-type="error" office:string-value="" table:formula="of:=NA()"',
     "#N/A", "#N/A", "error", "#N/A", "present"),
    ('office:value-type="string" calcext:value-type="string" office:string-value="#N/A" table:formula="of:=NA()"',
     "formatted text", "#N/A", "string", None, "present"),
])
def test_public_ods_error_tokens_require_explicit_native_error_type(
        tmp_path, attributes, text, expected_value, expected_type, expected_error, expected_cache):
    # GIVEN explicit native ODS types and cached source text that may resemble calculation errors
    data = _ods('<table:table-row><table:table-cell ' + attributes + '><text:p>' + text
                + '</text:p></table:table-cell></table:table-row>')
    path = tmp_path / "error-evidence.ods"
    path.write_bytes(data)
    with zipfile.ZipFile(path) as archive:
        original = archive.read("content.xml").decode()
    assert attributes in original, "the declared native value/cache/formula evidence must be present"
    # WHEN the public report and normal workbook projection read the original native cache
    report = brewdoc.inspect_document(path)
    details = _cells_from_report(report)["A1"]["details"]
    code, receipt, markdown = brewdoc.run(path)
    # THEN ordinary strings remain strings while actual computed error caches preserve their exact tokens
    assert (details["value"], details["value_type"], details["error"], details["cached_value_state"],
            code, receipt["file_ok"], "--- |\n| 1 | %s |\n\n" % expected_value in markdown) == (
        expected_value, expected_type, expected_error, expected_cache, 0, True, True,
    ), "error-looking source text must not override native string or numeric cache semantics"


def test_public_ods_deep_row_groups_preserve_cells_order_and_inherited_hidden_state(tmp_path):
    # GIVEN valid row-group nesting within the existing admitted XML depth budget
    row = ('<table:table-row><table:table-cell office:value-type="string">'
           '<text:p>deep source</text:p></table:table-cell></table:table-row>')
    tail = ('<table:table-row><table:table-cell office:value-type="string">'
            '<text:p>visible sibling</text:p></table:table-cell></table:table-row>')
    groups = '<table:table-row-group table:display="false">' + '<table:table-row-group>' * 1099
    path = tmp_path / "deep.ods"
    path.write_bytes(_ods(groups + row + '</table:table-row-group>' * 1100 + tail))
    with zipfile.ZipFile(path) as archive:
        original = archive.read("content.xml")
    assert original.count(b"<table:table-row-group") == 1100, "the source must have valid deep group structure"
    # WHEN native inspection and normal conversion traverse the admitted source iteratively
    report = brewdoc.inspect_document(path)
    code, receipt, markdown = brewdoc.run(path)
    # THEN source order and inherited visibility survive without a recursion failure or lowered limit
    assert ([(item["location"]["cell"], item["details"]["value"]) for item in report["findings"]
             if item["kind"] == "cell"],
            [(item["details"]["row"], item["details"]["repeated"]) for item in report["findings"]
             if item["kind"] == "hidden-row"],
            code, receipt["file_ok"], "\n\nHidden sheet.\n\nSource range: A1:A2\n\nHidden rows: 1.\n\n| Row | A |\n| --- | --- |\n"
            "| 1 | deep source |\n| 2 | visible sibling |\n\n" in markdown,
            report["limits"]["exhausted"]) == (
        [("A1", "deep source"), ("A2", "visible sibling")], [(1, 1)], 0, True, True, [],
    ), "valid admitted ODS row groups must preserve all source cells and exact inherited hidden state"


def test_public_ods_malformed_row_group_does_not_bypass_native_xml_validation(tmp_path):
    # GIVEN mismatched row-group XML and a pre-existing Markdown destination
    path = tmp_path / "malformed.ods"
    path.write_bytes(_ods('<table:table-row-group><table:table-row><table:table-cell '
                          'office:value-type="string"><text:p>unclosed row</text:p>'
                          '</table:table-cell></table:table-row-group>'))
    out = tmp_path / "source.md"
    out.write_bytes(b"original Markdown\n")
    with zipfile.ZipFile(path) as archive:
        source = archive.read("content.xml")
    assert b"</table:table-row-group>" in source, "the source must retain the actual mismatched closing tag"
    # WHEN original native XML validation runs before iterative row traversal
    report = brewdoc.inspect_document(path)
    code, receipt, markdown = brewdoc.run(path, out)
    # THEN malformed evidence remains unavailable and refusal preserves the destination
    assert ([item for item in report["findings"] if item["kind"] == "cell"],
            [item["status"] for item in report["coverage"] if item["capability"] == "cells"],
            code, receipt["file_ok"], markdown, out.read_bytes()) == (
        [], ["unavailable"], 1, False, "", b"original Markdown\n",
    ), "iterative valid-depth support must not accept malformed XML or replace failed Markdown outputs"
