"""Raised and lowered text of one cell reads the same in every workbook format."""

import struct
import zipfile
from functools import partial
from xml.sax.saxutils import escape

import pytest

import brewdoc
from test_biff import compound_book, record, stream
from test_biff12 import _cell, _record, _row, _wide
from test_inspect_workbook import _ods
from test_workbook_addresses import body, edited, sheet_body
from test_workbook_fidelity import FIXTURES, fidelity_book

# Whether the cell style is raised, the runs with their position (None has the font of the cell) and the shown text.
CELLS = (
    (0, (("10", None), ("6", "super")), "10⁶"),
    (0, (("H", None), ("2", "sub"), ("O", "")), "H₂O"),
    (0, (("2", None), ("n+1", "super")), "2^(n+1)"),
    (0, (("5", None), ("th", "super")), "5th"),
    (0, (("x", ""), ("max", "sub")), "x_max"),
    (0, (("m", None), ("2", "super"), ("\n", ""), ("1", "super"), (" Note", "")), "m²<br>¹ Note"),
    (0, (("1974 ", None), ("20, 21", "super")), "1974 ²⁰, ²¹"),
    (0, (("a", None), ("n\n1", "super")), "a^(n<br>1)"),
    (0, (("7", "super"),), "7"),                     # without a base the position carries no value
    (0, (("a", "super"), ("b", "sub")), "ab"),
    (0, (("plain ", None), ("& bold", "")), "plain & bold"),
    (1, (("1", None), (" Note", "")), "¹ Note"),
    (1, (("8", None),), "8"),
    (0, (("", None), ("", "super")), None),          # an empty string is no filled cell
)
STORED = ["".join(text for text, _position in runs) for _raised, runs, _shown in CELLS]
FONTS = {"": 0, "super": 5, "sub": 6}                # BIFF has no font 4


def starts(runs, fonts):
    """List the start and font index of every run that has a font of its own."""
    return [(sum(len(text) for text, _position in runs[:index]), fonts[position])
            for index, (text, position) in enumerate(runs) if text and position is not None]


FONT = '<vertAlign val="%sscript"/>'
MARKS = {None: "", "": "<rPr><b/></rPr>", **{position: "<rPr>%s</rPr>" % (FONT % position) for position in ("super", "sub")}}


def xlsx_string(runs, beside):
    """Write one string as runs, or with `beside` its first plain text without a run and a phonetic guide at the end."""
    written = ['<r>%s<t xml:space="preserve">%s</t></r>' % (MARKS[position], escape(text)) for text, position in runs]
    if beside and runs[0][1] is None:
        written[0] = '<t xml:space="preserve">%s</t>' % escape(runs[0][0])
    return "".join(written) + '<rPh sb="0" eb="1"><t>guide</t></rPh>' * beside


def xlsx(path, shared, beside=False):
    """Store the cells as shared strings or inside the sheet."""
    items = [xlsx_string(runs, beside) for _raised, runs, _shown in CELLS]
    cells = ['<c r="A%d" s="%d" t="s"><v>%d</v></c>' % (row + 1, 5 * CELLS[row][0], row) if shared else
             '<c r="A%d" s="%d" t="inlineStr"><is>%s</is></c>' % (row + 1, 5 * CELLS[row][0], item)
             for row, item in enumerate(items)]
    fidelity_book(path, "".join('<row r="%d">%s</row>' % line for line in enumerate(cells, 1)), "S")
    kind = b"http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings"
    edited(path, path, [
        ("xl/styles.xml", b'<cellXfs count="5">', b"<fonts><font/><font>%s</font></fonts><cellXfs>" % (FONT % "super").encode()),
        ("xl/styles.xml", b"</cellXfs>", b'<xf numFmtId="0" fontId="1"/></cellXfs>'),
        ("xl/_rels/workbook.xml.rels", b"</Relationships>",
         b'<Relationship Id="r3" Type="%s" Target="sharedStrings.xml"/></Relationships>' % kind),
    ], [("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">%s</sst>'
         % "".join("<si>%s</si>" % item for item in items))])


def ods(path):
    """Store the cells with text and cell styles, one of which inherits its position from the common styles."""
    style = '<style:style style:name="%s" style:family="%s"%s><style:text-properties%s/></style:style>'
    place = ' style:text-position="%s"'
    names = {"": "Line", "super": "Up", "sub": "Down"}
    span = '<text:span text:style-name="%s">%s</text:span>'
    rows = "".join('<table:table-row><table:table-cell office:value-type="string"%s><text:p>%s</text:p>'
                   '</table:table-cell></table:table-row>' % (
                       ' table:style-name="Raised"' * raised, "".join(
                           escape(text) if position is None else span % (names[position], escape(text))
                           for text, position in runs).replace("\n", "<text:line-break/>"))
                   for raised, runs, _shown in CELLS)
    path.write_bytes(_ods(rows))
    edited(path, path, [("content.xml", b"</office:automatic-styles>", "".join((
        style % ("Line", "text", "", place % "0% 100%"), style % ("Up", "text", "", place % "super 58%"),
        style % ("Down", "text", ' style:parent-style-name="Low"', ""),
        style % ("Raised", "table-cell", "", place % "33% 58%"), "</office:automatic-styles>")).encode())],
        [("styles.xml", '<office:document-styles xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
          'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"><office:styles>%s</office:styles>'
          '</office:document-styles>' % (style % ("Low", "text", "", place % "-33% 58%")))])


def xls(path, version):
    """Store the cells as shared strings with 16-bit runs in BIFF8 and as rich cell records in BIFF5."""
    wide = version == 0x0600
    fonts = b"".join(record(0x0031, struct.pack("<HHHHHI", 200, 0, 0x7FFF, 400, position, 0) + b"\1" + b"\0" * wide + b"A")
                     for position in (0, 0, 0, 0, 1, 2))
    styles = b"".join(record(0x00E0, struct.pack("<HH", font, 0) + bytes(16)) for font in (0, 5))
    runs = [starts(runs, FONTS) for _raised, runs, _shown in CELLS]
    if wide:
        strings = b"".join(struct.pack("<HBH", len(text), 9, len(run)) + text.encode("utf-16le")
                           + b"".join(struct.pack("<HH", *item) for item in run) for text, run in zip(STORED, runs))
        table = record(0x00FC, struct.pack("<II", len(CELLS), len(CELLS)) + strings)
        cells = b"".join(record(0x00FD, struct.pack("<HHHI", row, 0, CELLS[row][0], row)) for row in range(len(CELLS)))
    else:
        table, cells = b"", b"".join(
            record(0x00D6, struct.pack("<HHHH", row, 0, CELLS[row][0], len(text)) + text.encode("cp1252")
                   + bytes((len(run),)) + b"".join(bytes(item) for item in run))
            for row, (text, run) in enumerate(zip(STORED, runs)))
    path.write_bytes(compound_book(stream(cells, globals_records=fonts + styles + table, version=version, sheet_name="S")))


def xlsb(path):
    """Replace the cells of the dated fixture and give its styles two more fonts and a raised cell style."""
    def font(position):
        return _record(43, struct.pack("<HHHH", 220, 0, 400, position) + bytes(13) + _wide("Calibri"))

    def rich(runs):
        own = starts(runs, {"": 0, "super": 1, "sub": 2})
        return (b"\1" + _wide("".join(text for text, _position in runs)) + struct.pack("<I", len(own))
                + b"".join(struct.pack("<HH", *item) for item in own))

    source = FIXTURES / "xlsb/calamine-date.xlsb"
    with zipfile.ZipFile(source) as archive:
        styles, sheet = archive.read("xl/styles.bin"), archive.read("xl/worksheets/sheet1.bin")
    first = styles.index(_record(617)[:2])
    count = struct.unpack_from("<I", styles, first + 3)[0]
    cells = b"".join(_row(row) + _record(62, struct.pack("<II", 0, raised * count) + rich(runs))
                     for row, (raised, runs, _shown) in enumerate(CELLS))
    edited(path, source, [
        ("xl/styles.bin", _record(612), font(1) + font(2) + _record(612)),
        ("xl/styles.bin", _record(618), _record(47, struct.pack("<HHH", 0, 0, 1) + bytes(10)) + _record(618)),
        ("xl/worksheets/sheet1.bin", sheet[sheet.index(_record(145)):sheet.index(_record(146))], _record(145) + cells)])


@pytest.mark.corpus
@pytest.mark.parametrize("build, name, label, notes", [
    (partial(xlsx, shared=True), "shared.xlsx", "S", ()), (partial(xlsx, shared=False), "inline.xlsx", "S", ()),
    (partial(xlsx, shared=True, beside=True), "beside.xlsx", "S", ()),
    (partial(xlsx, shared=False, beside=True), "inline-beside.xlsx", "S", ()),
    (ods, "styles.ods", "Inputs", ("Hidden sheet.",)), (partial(xls, version=0x0600), "biff8.xls", "S", ()),
    (partial(xls, version=0x0500), "biff5.xls", "S", ()), (xlsb, "records.xlsb", "Sheet1", ()),
], ids=["xlsx-shared", "xlsx-inline", "xlsx-shared-text-beside-runs", "xlsx-inline-text-beside-runs", "ods", "xls-8", "xls-5", "xlsb"])
def test_raised_and_lowered_text_of_a_cell_keeps_its_meaning(tmp_path, build, name, label, notes):
    # GIVEN exponents, indices, ordinals, footnote signs and text that is raised as a whole
    path = tmp_path / name
    build(path)
    # WHEN the workbook is converted and inspected
    markdown, _tally = brewdoc.render_book(path)
    values = [item["details"]["value"] for item in brewdoc.inspect_document(path)["findings"] if item["kind"] == "cell"]
    # THEN the table keeps 10⁶ apart from 106, and the report has the stored characters
    assert (body(markdown), values) == (sheet_body(
        label, (*notes, "Source range: A1:A%d" % (len(CELLS) - 1)), "A",
        "".join("| %d | %s |\n" % (row, shown) for row, (_raised, _runs, shown) in enumerate(CELLS[:-1], 1))), STORED), (
        "raised text of " + name)


@pytest.mark.parametrize("cells, columns, shown", [
    ('<table:table-cell office:value-type="string"><text:p>10<text:span text:style-name="Up">6</text:span></text:p>'
     '</table:table-cell><table:table-cell office:value-type="string"><text:p/></table:table-cell>', "A", "10⁶"),
    ('<table:table-cell office:value-type="string" office:string-value="106"><text:p>10<text:a text:style-name="Up">6'
     '</text:a></text:p></table:table-cell>', "A", "10⁶"),
    ('<table:table-cell office:value-type="string" office:string-value="other"><text:p>10<text:span text:style-name='
     '"Up">6</text:span></text:p></table:table-cell>', "A", "other"),
    ('<table:table-cell office:value-type="float" office:value="106"><text:p>10<text:span text:style-name="Up">6'
     '</text:span></text:p></table:table-cell>', "A", "106"),
    ('<table:table-cell office:value-type="string"><text:p>10 m<text:span text:style-name="Up">2</text:span> net</text:p>'
     '</table:table-cell>', "A", "10 m² net"),
    ('<table:table-cell office:value-type="string"><text:p>2<text:span text:style-name="Up">n<text:s/>+<text:s/>1</text:span>'
     '</text:p></table:table-cell>', "A", "2^(n + 1)"),
], ids=["empty-neighbour", "link", "other-stored-text", "number", "plain-text-behind", "blanks-inside"])
def test_ods_raised_text_changes_neither_stored_values_nor_the_used_range(tmp_path, cells, columns, shown):
    # GIVEN an ODS row with raised text beside an empty string, in a link, before plain text or below another stored value
    path = tmp_path / "row.ods"
    path.write_bytes(_ods("<table:table-row>%s</table:table-row>" % cells))
    edited(path, path, [("content.xml", b"</office:automatic-styles>", b'<style:style style:name="Up" style:family="text">'
                         b'<style:text-properties style:text-position="super 58%"/></style:style></office:automatic-styles>')])
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN only the displayed form of the stored text changes
    assert body(markdown) == sheet_body("Inputs", ("Hidden sheet.", "Source range: A1:A1"), columns, "| 1 | %s |\n" % shown), (
        "one stored ODS value")


@pytest.mark.corpus
def test_public_xls_keeps_footnote_signs_apart_from_the_years_before_them():
    # GIVEN the Census table whose header cells end with raised note numbers and whose notes start with them
    path = FIXTURES / "xls/census-st-est00int-01.xls"
    # WHEN it is rendered
    markdown, _tally = brewdoc.render_book(path)
    # THEN no year reads 20001, with the raised font in a run of the header and in the cell style of the note
    assert [line for line in body(markdown).split("\n") if line.startswith(("| 3 |", "| 64 |"))] == [
        "| 3 | Geographic Area | April 1, 2000¹ | Intercensal Estimates (as of July 1) |" + "  |" * 9
        + " April 1, 2010² | July 1, 2010³ |",
        "| 64 | ² The data source for April 1, 2010 is the 2010 Census count. |" + "  |" * 13], "raised signs of a public table"
