"""Synthetic regressions for PDF record boundaries, prose and technical notation."""

import re
import sys
from itertools import groupby
from operator import itemgetter
from pathlib import Path

from brewdoc._vendor import pdfplumber
import pytest

from inspection_contract import rendering_result

from brewdoc import _pdf_layout, common, pdf, selfcheck, service
from brewdoc._pdf_fonts import PDF_FONT_GLYPHS, type1_encoding

FONT_NAME = "BDTEST+CMEX10"


def text_op(x, y, text):
    """Return one 10 pt text-showing operator at (x, y)."""
    return "BT /F1 10 Tf 1 0 0 1 %s %s Tm (%s) Tj ET\n" % (x, y, text)


def rule(x, y, width, height=0.5):
    """Return one filled rectangle, drawn as a table rule."""
    return "%s %s %s %s re f\n" % (x, y, width, height)


def printed(blocks):
    """The blocks of `render_page` with the text of each styled line."""
    return [(kind, [getattr(row, "text", row) for row in data]) for kind, data in blocks]


def source_lines(path):
    """Read source text independently of brewdoc's region and table routing."""
    with pdfplumber.open(path) as document:
        return document.pages[0].extract_text().splitlines()


def symbol_pdf(commands):
    """Add an explicitly encoded Symbol font while retaining valid PDF offsets."""
    return with_font(selfcheck.synthetic_pdf([commands]),
                     b"/Type /Font /Subtype /Type1 /BaseFont /Symbol "
                     b"/Encoding << /Differences [45 /minus 98 /beta 112 /pi 229 /summation] >>")


def with_font(document, font, extra=b""):
    """Add the font `/F2` and the object text `extra`, then write a new cross-reference table."""
    document = re.sub(rb"/Font << /F1 (\d+) 0 R >>", rb"/Font << /F1 \1 0 R /F2 << " + font + b" >> >>", document)
    prefix = document[:document.index(b"xref\n")] + extra
    objects = list(re.finditer(rb"(?m)^\d+ 0 obj$", prefix))
    size = len(objects) + 1
    offsets = b"".join(f"{match.start():010d} 00000 n \n".encode() for match in objects)
    xref = f"xref\n0 {size}\n".encode() + b"0000000000 65535 f \n" + offsets
    trailer = f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{len(prefix)}\n%%EOF\n"
    return prefix + xref + trailer.encode()


def type1_program(codes, trailing=""):
    """A Type1 font header: `codes` is its builtin encoding, `trailing` holds later definitions."""
    return (f"%!PS-AdobeFont-1.0: {FONT_NAME} 001.000\n"
            f"/FontName /{FONT_NAME} def\n/FontType 1 def\n"
            "/FontMatrix [0.001 0 0 0.001 0 0] readonly def\n"
            "/Encoding 256 array\n0 1 255 {1 index exch /.notdef put} for\n"
            + "".join(f"dup {code} /{glyph} put\n" for code, glyph in codes)
            + f"readonly def\n{trailing}currentdict end\ncurrentfile eexec\n")


SUMMATION_PROGRAM = type1_program(((80, "summationtext"),))
PRODUCT_PROGRAM = type1_program(((80, "productdisplay"),))
UNRELATED_ARRAY_PROGRAM = type1_program(((80, "summationtext"),),
                                        "/Other 256 array dup 80 /productdisplay put readonly def\n")
OVERRIDDEN_PROGRAM = type1_program(((80, "summationtext"), (255, "summationtext")))
PDF_DIFFERENCES = "/Encoding << /Differences [255 /productdisplay] >> "


@pytest.mark.parametrize("header,expected", [
    (b"/Encoding 256 array dup 80 /summationtext put readonly def", {80: "summationtext"}),
    (b"/Encoding 256 array dup 0 /.notdef put dup 80 /summationtext put readonly def",
     {0: ".notdef", 80: "summationtext"}),
    (b"/Encoding 256 array dup 80 /name.with_underscore#2E put def", {80: "name.with_underscore#2E"}),
    (b"/Encoding 256 array dup 80 /Encoding put def", {80: "Encoding"}),
    (b"/Encoding 256 array dup 80 /summationtext put dup 80 /productdisplay put def", {80: None}),
    (b"/Encoding 256 array % dup 80 /productdisplay put\n dup 80 /summationtext put def", {80: "summationtext"}),
    (b"% /Encoding 256 array dup 80 /productdisplay put def\n"
     b"/Encoding 256 array dup 80 /summationtext put def", {80: "summationtext"}),
    (b"(/Encoding 256 array dup 80 /productdisplay put def)", {}),
    (b"/Encoding 256 array dup 80 /summationtext put someProcedure def", {}),
    (b"/Encoding 256 array dup 80 /summationtext put def Encoding 80 /productdisplay put", {}),
    (b"/Encoding 256 array dup 80 /summationtext put def currentdict /Encoding get 80 /productdisplay put", {}),
    (b"/Encoding 256 array dup 80 /summationtext put def /Encoding 256 array dup 80 /productdisplay put def", {}),
    (b"/Encoding 256 array dup 80 /summationtext put def /Other 256 array dup 80 /productdisplay put def",
     {80: "summationtext"}),
])
def test_shared_type1_header_parser_accepts_only_literal_unambiguous_encoding_source(header, expected):
    # GIVEN source bytes that may contain literal assignments, decoys or unsupported programs
    assert type(header) is bytes, "the shared parser must consume the admitted original header byte sequence"
    # WHEN both PDF consumers use the same passive source-name primitive
    actual = type1_encoding(header)
    # THEN comments, strings and executable constructs cannot become authoritative glyph declarations
    assert (actual, _pdf_layout.PDF_FONT_GLYPHS is PDF_FONT_GLYPHS) == (
        expected, True,
    ), "literal source names and legacy public mapping identity must remain precise without program execution"


@pytest.mark.parametrize("glyph,expected,loss", [
    ("summationtext", "[sum]", 0), ("unknown.named_glyph", f"[font-glyph:{FONT_NAME}:80]", 1),
])
def test_literal_notdef_assignment_preserves_independent_legacy_glyph_projection(tmp_path, glyph, expected, loss):
    # GIVEN a legal explicit .notdef entry followed by a separate source glyph declaration
    program = type1_program(((0, ".notdef"), (80, glyph)))
    path = tmp_path / "literal-notdef.pdf"
    path.write_bytes(font_identity_pdf((("F1", program),), "", 80))
    assert source_lines(path) == ["(cid:80)"], "the source font engine must expose the unmapped used code independently"
    # WHEN the shared literal font parser supplies the existing readable projection
    markdown, tally = pdf.render_pdf(path)
    # THEN an unused .notdef entry cannot erase an independently recoverable sum or change unknown-glyph accounting
    assert (selfcheck.chapter_lines(markdown, "Page 1"), tally["dropped"]["cid_survivors"]) == (
        [expected], loss,
    ), "legal literal glyph names must preserve the previous Markdown and exact unresolved-glyph tally"


def font_identity_pdf(fonts, encoding, char_code):
    """Show `char_code` once per `(resource name, Type1 program)` entry, each font embedded."""
    commands = "".join(f"BT /{name} 10 Tf 1 0 0 1 {x} 690 Tm (\\{char_code:03o}) Tj ET\n"
                       for x, (name, _) in zip((80, 110), fonts))
    original = selfcheck.synthetic_pdf([commands]).split(b"xref\n", 1)[0]
    objects = {int(number): body for number, body in
               re.findall(rb"(?ms)^(\d+) 0 obj\n(.*?)\nendobj\n", original)}
    programs = dict(fonts)
    numbers = {name: 5 + 2 * index for index, name in enumerate(programs)}
    references = " ".join(f"/{name} {number} 0 R" for name, number in numbers.items())
    objects[3] = objects[3].replace(b"/F1 5 0 R", references.encode())
    widths = " ".join(["500"] * 256)
    for name, program in programs.items():
        data, stream_number = program.encode("ascii"), numbers[name] + 1
        descriptor = (f"/Type /FontDescriptor /FontName /{FONT_NAME} /Flags 4 "
                      f"/FontBBox [-1000 -1000 2000 2000] /ItalicAngle 0 /Ascent 1000 "
                      f"/Descent -200 /CapHeight 700 /StemV 80 /FontFile {stream_number} 0 R")
        objects[numbers[name]] = (f"<< /Type /Font /Subtype /Type1 /BaseFont /{FONT_NAME} "
                                  f"/FirstChar 0 /LastChar 255 /Widths [{widths}] "
                                  f"{encoding}/FontDescriptor << {descriptor} >> >>").encode()
        objects[stream_number] = (f"<< /Length {len(data)} /Length1 {len(data)} "
                                  "/Length2 0 /Length3 0 >>\nstream\n").encode() + data + b"\nendstream"
    output, offsets = b"%PDF-1.4\n", []
    for number, body in sorted(objects.items()):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    start, size = len(output), len(objects) + 1
    output += f"xref\n0 {size}\n".encode() + b"0000000000 65535 f \n"
    output += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    output += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    return output


@pytest.mark.parametrize("horizontal_rules", [(700, 680, 590), (700, 680, 635, 590)],
                         ids=["unruled-body", "two-records-per-ruled-band"])
def test_data_rows_remain_separate_without_individual_horizontal_rules(tmp_path, horizontal_rules):
    # GIVEN four independent records inside partially ruled columns
    path = tmp_path / "records.pdf"
    rows = [(686, ("Region", "Q1", "Q2")), (665, ("Alpha", "11", "12")),
            (645, ("Beta", "21", "22")), (625, ("Gamma", "31", "32")),
            (605, ("Delta", "41", "42"))]
    drawing = "".join(rule(80, y, 330) for y in horizontal_rules)
    drawing += "".join(rule(x, 590, 0.5, 110) for x in (80, 190, 300, 410))
    drawing += "".join(text_op(x, y, value) for y, row in rows
                       for x, value in zip((85, 195, 305), row))
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == ["Region Q1 Q2", "Alpha 11 12", "Beta 21 22",
                                  "Gamma 31 32", "Delta 41 42"], "the source must contain four distinct records"
    # WHEN the PDF is rendered through the public entry point
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN every record retains its label and its two values in one row
    assert (code, receipt["file_ok"], receipt["route"]) == (0, True, "pdf"), "conversion must succeed on the valid source"
    assert selfcheck.chapter_lines(markdown, "Page 1") == [
        "| Region | Q1 | Q2 |", "| --- | --- | --- |", "| Alpha | 11 | 12 |",
        "| Beta | 21 | 22 |", "| Gamma | 31 | 32 |", "| Delta | 41 | 42 |",
    ], "ruling bands must not merge independent table records"


def test_shaded_header_padding_does_not_add_columns_or_repeat_headers(tmp_path):
    # GIVEN a four-column table with centered labels and inset header shading
    path = tmp_path / "shaded-header.pdf"
    drawing = "".join(rule(80, y, 400) for y in (700, 675, 650))
    drawing += "".join(rule(x, 650, 0.5, 50) for x in (80, 180, 280, 380, 480))
    drawing += "".join("q .9 g " + rule(x, 679, 80, 17) + "Q\n"
                       for x in (90, 190, 290, 390))
    drawing += "".join(text_op(x, 686, value)
                       for x, value in zip((115, 213, 309, 404), ("DATE", "TYPE", "CHANGE", "PAGE")))
    drawing += "".join(text_op(x, 660, value)
                       for x, value in zip((85, 185, 285, 385), ("04/27", "Edit", "New label", "1")))
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == ["DATE TYPE CHANGE PAGE", "04/27 Edit New label 1"], "the source must have one header and one data row"
    # WHEN decoration overlaps the table's ruled region
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN header and body values occupy the same four columns
    assert (code, receipt["file_ok"]) == (0, True), "the shaded table must render successfully"
    assert selfcheck.chapter_lines(markdown, "Page 1") == [
        "| DATE | TYPE | CHANGE | PAGE |", "| --- | --- | --- | --- |",
        "| 04/27 | Edit | New label | 1 |",
    ], "header padding must not become data columns or duplicate header text"


def test_boxed_prose_remains_three_sentences_without_a_false_table(tmp_path):
    # GIVEN three prose sentences in a box with a decorative horizontal divider
    path = tmp_path / "boxed-prose.pdf"
    prose = ["Alpha statement is the first line.", "Beta statement is the second line.",
             "Gamma statement is the final line."]
    drawing = "".join(rule(80, y, 330) for y in (700, 675, 640))
    drawing += "".join(rule(x, 640, 0.5, 60) for x in (80, 410))
    drawing += "".join(text_op(88, y, text) for y, text in zip((686, 670, 654), prose))
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == prose, "the boxed source must contain each sentence exactly once"
    # WHEN the boxed paragraph is classified
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN prose stays in reading order without being turned into table cells
    assert (code, receipt["file_ok"]) == (0, True), "the boxed paragraph must render successfully"
    assert selfcheck.chapter_lines(markdown, "Page 1") == [" ".join(prose)], "a decorative box must not change or repeat paragraph structure"
    assert receipt["tables"] == 0, "a single prose column is not a data table"


def test_right_hand_chart_grid_does_not_suppress_left_hand_prose(tmp_path):
    # GIVEN a sparse plot grid beside a paragraph and its following heading
    path = tmp_path / "chart-beside-prose.pdf"
    prose = ["A full sentence begins here.", "Its continuation must survive.",
             "Architecture", "A new section remains readable."]
    drawing = "".join(rule(320, y, 200) for y in (700, 675, 650, 625, 600))
    drawing += "".join(rule(x, 600, 0.5, 100) for x in (320, 360, 400, 440, 480, 520))
    drawing += "".join(text_op(60, y, text) for y, text in zip((690, 674, 650, 626), prose))
    drawing += text_op(420, 655, "Series A")
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == [prose[0], prose[1], "Series A", prose[2], prose[3]], "the source must keep the plot and all left-column text"
    # WHEN a right-hand plot produces closed rectangular candidates
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN each neighboring sentence and heading remains once in source order
    assert (code, receipt["file_ok"]) == (0, True), "the mixed-layout page must render successfully"
    assert re.findall("|".join(map(re.escape, prose)), markdown) == prose, "a plot candidate must not consume neighboring prose or its heading"
    assert receipt["tables"] == 0, "sparse plot axes and a legend must not be reported as a data table"


def test_scientific_notation_keeps_the_decoded_mathematical_minus(tmp_path):
    # GIVEN a real minus glyph between the exponent marker and its digit
    path = tmp_path / "scientific-minus.pdf"
    commands = text_op(80, 690, "3.0e")
    commands += "BT /F2 10 Tf 1 0 0 1 99.46 690 Tm (-) Tj ET\n"
    commands += text_op(104.95, 690, "4")
    path.write_bytes(symbol_pdf(commands))
    assert source_lines(path) == ["3.0e−4"], "the source font must decode a mathematical minus rather than an ASCII hyphen"
    # WHEN scientific notation is converted as Unicode and as ASCII
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the exponent sign and numeric magnitude remain unambiguous
    assert (code, receipt["file_ok"]) == (0, True), "the explicitly encoded PDF must render successfully"
    assert [selfcheck.chapter_lines(text, "Page 1") for text in (markdown, pdf.render_pdf(path)[0])] == [["3.0e−4"], ["3.0e-4"]], (
        "a negative exponent must not become an unknown glyph")
    assert receipt["dropped"]["non_ascii_replaced"] == 0, "a recognized minus is preserved rather than replaced"


def test_greek_and_operator_glyphs_keep_distinct_pdf_tokens(tmp_path):
    # GIVEN independently decoded beta, pi and summation glyphs on one baseline
    path = tmp_path / "mathematical-symbols.pdf"
    path.write_bytes(symbol_pdf("BT /F2 10 Tf 1 0 0 1 80 660 Tm (b=p+\\345) Tj ET\n"))
    assert source_lines(path) == ["β=π+∑"], "the source must expose three distinct Unicode identities"
    # WHEN decoded mathematical glyphs pass through PDF-specific normalization
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN their identities remain distinct without inventing equation layout
    assert (code, receipt["file_ok"]) == (0, True), "the explicitly encoded symbols must render successfully"
    assert [selfcheck.chapter_lines(text, "Page 1") for text in (markdown, pdf.render_pdf(path)[0])] == [
        ["β=π+∑"], ["[beta]=[pi]+[sum]"]], "decoded signs print as they are, and ASCII output keeps stable distinct tokens"
    assert receipt["dropped"]["non_ascii_replaced"] == 0, "recognized symbols must not be counted as replacement loss"


def test_shared_ascii_text_keeps_a_minus_but_no_pdf_notation():
    # GIVEN the same glyphs outside the PDF-specific extraction route
    raw = "3.0e−4 β=π+∑"
    tally = common.new_tally()
    # WHEN the shared text sanitizer is used directly
    actual = common.sanitise(raw, tally)
    # THEN the minus survives and the symbols that only the PDF route names stay counted losses
    assert (actual, tally["dropped"]["non_ascii_replaced"]) == (
        "3.0e-4 ?=?+?", 3), "an exponent must keep its sign, and PDF notation must not leak into other routes"


def test_displayed_fraction_keeps_its_bar_between_numerator_and_denominator(tmp_path):
    # GIVEN a displayed fraction with a vector bar and a separate equation label
    path = tmp_path / "displayed-fraction.pdf"
    commands = "BT /F2 10 Tf 1 0 0 1 100 690 Tm (b+\\345) Tj ET\n"
    commands += rule(90, 678, 65, 0.5)
    commands += "BT /F2 10 Tf 1 0 0 1 100 660 Tm (p) Tj ET\n"
    commands += text_op(200, 676, "(1)")
    path.write_bytes(symbol_pdf(commands))
    assert source_lines(path) == ["β+∑", "(1)", "π"], "the source must place distinct numerator and denominator glyphs around the bar"
    # WHEN the PDF contains two-dimensional mathematical notation
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN one fixed-layout block preserves glyph identities and fraction geometry
    assert (code, receipt["file_ok"]) == (0, True), "the displayed equation must render successfully"
    blocks = re.findall(r"```\n(.*?)\n```", markdown, re.DOTALL)
    assert len(blocks) == 1, "a displayed fraction needs one fixed-layout block rather than detached prose"
    block = blocks[0]
    assert [block.count(token) for token in ("β", "∑", "π", "+", "(1)")] == [1, 1, 1, 1, 1], "each source symbol and the equation label must occur exactly once"
    lines = block.splitlines()
    numerator = next(index for index, line in enumerate(lines) if "β" in line)
    denominator = next(index for index, line in enumerate(lines) if "π" in line)
    bars = [(index, match) for index, line in enumerate(lines) for match in re.finditer(r"-{3,}", line)]
    assert len(bars) == 1, "the source fraction rule must appear once as a horizontal bar"
    bar_row, bar = bars[0]
    assert numerator < bar_row < denominator, "the fraction bar must separate numerator and denominator rows"
    assert "∑" in lines[numerator], "the summation symbol belongs beside beta in the numerator"
    columns = (lines[numerator].index("β"), lines[denominator].index("π"))
    assert bar.start() <= min(columns) <= max(columns) < bar.end(), "the bar must overlap both source-aligned numerator and denominator columns"


def test_unknown_font_glyph_keeps_its_font_and_code_instead_of_disappearing(tmp_path):
    # GIVEN an undecoded Symbol glyph between two ordinary words
    path = tmp_path / "unknown-glyph.pdf"
    commands = text_op(80, 690, "left")
    commands += "BT /F2 10 Tf 1 0 0 1 100 690 Tm (\\346) Tj ET\n"
    commands += text_op(110, 690, "right")
    path.write_bytes(symbol_pdf(commands))
    assert source_lines(path) == ["left (cid:230) right"], "the undecoded source glyph must have an observable code"
    # WHEN the PDF route cannot establish the glyph's semantic identity
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the unknown identity stays visible and is counted without guessing
    assert (code, receipt["file_ok"]) == (0, True), "an undecoded glyph must not refuse otherwise readable text"
    assert selfcheck.chapter_lines(markdown, "Page 1") == ["left [font-glyph:Symbol:230] right"], "unknown font glyphs need a visible font-scoped identity"
    assert receipt["dropped"]["cid_survivors"] == 1, "the unresolved glyph must remain counted exactly once"


def test_stacked_left_tables_beside_a_tall_table_do_not_repeat_cell_content(tmp_path):
    # GIVEN two short tables beside one tall table, with twelve distinct cell values
    path = tmp_path / "three-tables.pdf"
    tables = [(40, (692, 642, 592), (670, 620), (("A", "B"), ("1", "2"))),
              (40, (542, 492, 442), (520, 470), (("C", "D"), ("3", "4"))),
              (320, (692, 542, 392), (670, 420), (("E", "F"), ("5", "6")))]
    commands = ""
    for left, rules, baselines, rows in tables:
        commands += "".join(rule(left, y, 180) for y in rules)
        commands += "".join(rule(x, rules[-1], 0.5, rules[0] - rules[-1])
                            for x in (left, left + 90, left + 180))
        commands += "".join(text_op(x, y, value) for y, row in zip(baselines, rows)
                            for x, value in zip((left + 5, left + 95), row))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    with pdfplumber.open(path) as document:
        source_values = sorted(word["text"] for word in document.pages[0].extract_words())
    expected_values = ["1", "2", "3", "4", "5", "6", "A", "B", "C", "D", "E", "F"]
    assert source_values == expected_values, "each source cell must contain one distinct value"
    # WHEN adjacent table boxes have overlapping vertical ranges
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN every cell remains once and belongs to its own two-column table row
    assert (code, receipt["file_ok"]) == (0, True), "all three valid tables must render successfully"
    content = "\n".join(selfcheck.chapter_lines(markdown, "Page 1"))
    assert sorted(re.findall(r"\b[A-F1-6]\b", content)) == expected_values, "table cells must not also appear in neighboring prose regions"
    assert sorted(re.findall(r"^\| [A-F1-6] \| [A-F1-6] \|$", content, re.MULTILINE)) == [
        "| 1 | 2 |", "| 3 | 4 |", "| 5 | 6 |", "| A | B |", "| C | D |", "| E | F |",
    ], "each header and data pair must retain its source table alignment"
    assert receipt["tables"] == 3, "exactly the three source tables must be recorded"


@pytest.mark.parametrize("fonts, encoding, char_code, expected, unresolved", [
    ((("F1", SUMMATION_PROGRAM), ("F2", PRODUCT_PROGRAM)), "", 80,
     f"[font-glyph:{FONT_NAME}:80] [font-glyph:{FONT_NAME}:80]", 2),
    ((("F1", UNRELATED_ARRAY_PROGRAM),), "", 80, "[sum]", 0),
    ((("F1", OVERRIDDEN_PROGRAM),), PDF_DIFFERENCES, 255, f"[font-glyph:{FONT_NAME}:255]", 1),
], ids=["duplicate-basefont", "unrelated-array", "pdf-encoding-override"])
def test_font_recovery_uses_only_unambiguous_encoding_identity(tmp_path, fonts, encoding, char_code, expected, unresolved):
    # GIVEN embedded Type1 encodings and one character code without a Unicode mapping
    path = tmp_path / "font-identity.pdf"
    path.write_bytes(font_identity_pdf(fonts, encoding, char_code))
    assert source_lines(path) == [" ".join(f"(cid:{char_code})" for _ in fonts)], "every source character must remain undecoded before recovery"
    # WHEN explicit font encodings are considered for the public PDF conversion
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN conflicting declarations and unrelated arrays cannot determine glyph identity
    assert (code, receipt["file_ok"]) == (0, True), "the valid synthetic font resources must remain readable"
    assert selfcheck.chapter_lines(markdown, "Page 1") == [expected], "unproved or overridden font metadata must not determine a glyph identity"
    assert receipt["dropped"]["cid_survivors"] == unresolved, "only genuinely unresolved font identities must be counted"


def test_sparse_numeric_ruling_keeps_six_columns_and_grouped_headers(tmp_path):
    # GIVEN two text stubs beside a ruled four-column numeric core
    path = tmp_path / "six-column-table.pdf"
    commands = "".join(rule(180, y, 320) for y in (714, 695, 678, 632))
    commands += "".join(rule(x, 678, 0.5, 36) for x in (180, 340, 500))
    commands += "".join(rule(x, 678, 0.5, 17) for x in (260, 420))
    commands += "".join(text_op(x, 702, value)
                         for x, value in ((60, "Model"), (120, "Unit"), (202, "Score"), (365, "Rate")))
    commands += "".join(text_op(x, 686, value)
                         for x, value in zip((195, 275, 355, 435), ("A", "B", "C", "D")))
    for y, values in ((666, ("Alpha", "kg", "11", "12", "13", "14")),
                      (646, ("Beta", "kg", "21", "22", "23", "24"))):
        commands += "".join(text_op(x, y, value)
                             for x, value in zip((60, 120, 195, 275, 355, 435), values))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    assert source_lines(path) == ["Model Unit Score Rate", "A B C D",
                                  "Alpha kg 11 12 13 14", "Beta kg 21 22 23 24"], "the source must expose both stubs, grouped labels and four numeric fields"
    # WHEN the numeric ruling covers only part of the complete table
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN stubs and units stay associated with all four values under the grouped header
    assert (code, receipt["file_ok"]) == (0, True), "the sparse six-column source must render successfully"
    page = "\n".join(selfcheck.chapter_lines(markdown, "Page 1"))
    assert re.findall(r"^\|.*\|$", page, re.MULTILINE) == [
        "| Model | Unit | Score |  | Rate |  |", "| --- | --- | --- | --- | --- | --- |",
        "|  |  | A | B | C | D |", "| Alpha | kg | 11 | 12 | 13 | 14 |",
        "| Beta | kg | 21 | 22 | 23 | 24 |",
    ], "partial numeric ruling must not detach text stubs or shift grouped subheaders"


def test_narrow_table_keeps_its_caption_separate_from_neighboring_prose(tmp_path):
    # GIVEN a narrow three-column table and caption beside a complete prose column
    path = tmp_path / "narrow-table.pdf"
    prose = ["Left paragraph begins here.", "Its second line stays together.",
             "Its third line adds context.", "Its fourth line concludes."]
    commands = "".join(text_op(60, y, value)
                         for y, value in zip((700, 686, 672, 658), prose))
    commands += "".join(rule(360, y, 140) for y in (704, 685, 650))
    for y, row in ((692, ("Item", "Qty", "Cost")), (677, ("A", "2", "5")), (662, ("B", "3", "7"))):
        commands += "".join(text_op(x, y, value) for x, value in zip((365, 410, 465), row))
    commands += text_op(360, 635, "Table 9: Small inventory.")
    commands += text_op(360, 623, "Values are synthetic.")
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    with pdfplumber.open(path) as document:
        right = document.pages[0].crop((355, 85, 510, 180)).extract_text().splitlines()
    assert right == ["Item Qty Cost", "A 2 5", "B 3 7", "Table 9: Small inventory.",
                     "Values are synthetic."], "the source must contain a real narrow table followed by two caption lines"
    # WHEN the table and prose share the same vertical band
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the prose lane is contiguous and the caption immediately follows its table
    assert (code, receipt["file_ok"]) == (0, True), "the narrow mixed-layout source must render successfully"
    assert selfcheck.chapter_lines(markdown, "Page 1") == prose + [
        "| Item | Qty | Cost |", "| --- | --- | --- |", "| A | 2 | 5 |", "| B | 3 | 7 |",
        "Table 9: Small inventory.", "Values are synthetic.",
    ], "a narrow table, its caption and neighboring prose must remain separate ordered regions"
    assert receipt["tables"] == 1, "the narrow source table must be recorded once"


def test_spanning_table_header_outside_rule_end_keeps_every_character_once(tmp_path):
    # GIVEN a grouped heading that extends beyond the numeric table's horizontal rule
    path = tmp_path / "spanning-heading.pdf"
    heading = "Win rate vs. ground truth"
    commands = "".join(rule(360, y, 140) for y in (712, 680, 635))
    commands += text_op(400, 696, heading)
    for y, row in ((685, ("Method", "Warm", "Cold")),
                   (666, ("DPO", "0.36", "0.31")), (646, ("PPO", "0.26", "0.23"))):
        commands += "".join(text_op(x, y, value) for x, value in zip((365, 425, 475), row))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    assert source_lines(path) == [heading, "Method Warm Cold", "DPO 0.36 0.31", "PPO 0.26 0.23"], "the complete source heading must be independently readable"
    with pdfplumber.open(path) as document:
        truth = next(word for word in document.pages[0].extract_words() if word["text"] == "truth")
    assert (truth["text"], round(truth["x0"], 2), round(truth["x1"], 2)) == ("truth", 489.48, 509.49), "the source word truth must straddle the rule boundary at x=500"
    # WHEN a qualified table owns a heading wider than its numeric rules
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the full heading survives once with its two source records
    assert (code, receipt["file_ok"]) == (0, True), "the valid source table must render successfully"
    assert markdown.count(heading) == 1, "the spanning heading must remain intact and occur once"
    assert len(re.findall(r"\btruth\b", markdown)) == 1, "the boundary word must not be duplicated in residual prose"
    content = "\n".join(selfcheck.chapter_lines(markdown, "Page 1"))
    assert sorted(re.findall(r"[A-Za-z]", content)) == sorted(re.findall(r"[A-Za-z]", heading + "Method Warm Cold DPO PPO")), "each source letter must belong to exactly one output region"
    assert re.findall(r"^\| (?:DPO|PPO).*\|$", markdown, re.MULTILINE) == [
        "| DPO | 0.36 | 0.31 |", "| PPO | 0.26 | 0.23 |",
    ], "both source records must retain their three-column association"


def test_long_model_name_does_not_absorb_adjacent_hardware_cell(tmp_path):
    # GIVEN three four-column records with one long model name close to its GPU cell
    path = tmp_path / "close-text-columns.pdf"
    commands = "".join(rule(60, y, 340) for y in (712, 689, 625))
    rows = [(698, ("Model", "GPU", "Power", "Carbon")),
            (678, ("Alpha", "V100", "10", "20")),
            (658, ("Beta", "V100", "30", "40")),
            (638, ("BLOOM-176B", "A100-80GB", "50", "60"))]
    for y, row in rows:
        commands += "".join(text_op(x, y, value) for x, value in zip((65, 134, 245, 330), row))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    assert source_lines(path) == ["Model GPU Power Carbon", "Alpha V100 10 20",
                                  "Beta V100 30 40", "BLOOM-176B A100-80GB 50 60"], "the source must expose four distinct fields on every record baseline"
    # WHEN repeated body columns establish separate model and hardware fields
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the long model and adjacent hardware retain their own cells
    assert (code, receipt["file_ok"]) == (0, True), "the valid four-column source must render successfully"
    page = "\n".join(selfcheck.chapter_lines(markdown, "Page 1"))
    assert re.findall(r"^\|.*\|$", page, re.MULTILINE) == [
        "| Model | GPU | Power | Carbon |", "| --- | --- | --- | --- |",
        "| Alpha | V100 | 10 | 20 |", "| Beta | V100 | 30 | 40 |",
        "| BLOOM-176B | A100-80GB | 50 | 60 |",
    ], "a narrow gap must not merge text fields from distinct repeated columns"


def test_line_number_rail_keeps_each_code_line_whole_without_a_page_gutter(tmp_path):
    # GIVEN a numbered code listing whose rail leaves a wide gap on every line
    path = tmp_path / "numbered-listing.pdf"
    body = ["def solve(a, b, c):", "delta = b * b - 4 * a * c", "if delta == 0:", "return None",
            "root = delta ** 0.5", "left = (-b - root) / (2 * a)",
            "right = (-b + root) / (2 * a)", "return left, right"]
    indents = (100, 125, 125, 150, 125, 125, 125, 125)
    commands = "".join(text_op(80, 700 - 12 * index, str(index + 1)) + text_op(x, 700 - 12 * index, text)
                       for index, (x, text) in enumerate(zip(indents, body)))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    listing = ["%d %s" % (index + 1, text) for index, text in enumerate(body)]
    assert source_lines(path) == listing, "the source must expose every line number beside its own code line"
    with pdfplumber.open(path) as document:
        glyph = document.pages[0].chars[1]
    assert (glyph["text"], round(glyph["x0"], 2), round(glyph["x1"], 2)) == ("d", 100.0, 105.56), "the first code glyph must straddle the midpoint the indented gaps imply"
    # WHEN the listing band is checked for repeated prose-column starts
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN no gutter is taken and every glyph stays once on its own numbered line
    assert (code, receipt["file_ok"]) == (0, True), "the valid listing source must render successfully"
    assert (selfcheck.chapter_lines(markdown, "Page 1"), receipt["columns_split"]) == (listing, 0), "a line-number rail is not a page gutter, so no glyph may be cut or duplicated"


def test_adjacent_centred_header_heads_keep_their_own_body_columns(tmp_path):
    # GIVEN a booktabs table whose two middle heads are centred one space apart
    path = tmp_path / "centred-heads.pdf"
    commands = "".join(rule(60, y, 300) for y in (712, 690, 626))
    commands += text_op(65, 696, "Model") + text_op(185.28, 696, "MMLU AlpacaEval") + text_op(301.1, 696, "ToxiGen")
    rows = [(676, "OLMo", (28.3, 12.5, 81.4)), (656, "Llama", (45.1, 10.2, 76.8)),
            (636, "Falcon", (30.0, 55.0, 70.1))]
    for y, name, values in rows:
        commands += text_op(65, y, name)
        commands += "".join(text_op(centre - 9.73, y, str(value))
                            for centre, value in zip((200, 242.51, 320), values))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    assert source_lines(path) == ["Model MMLU AlpacaEval ToxiGen", "OLMo 28.3 12.5 81.4",
                                  "Llama 45.1 10.2 76.8", "Falcon 30.0 55.0 70.1"], "the source must expose four heads and three numeric records baseline"
    with pdfplumber.open(path) as document:
        heads = [(word["text"], round(word["x0"], 2), round(word["x1"], 2))
                 for word in document.pages[0].extract_words() if word["text"] in ("MMLU", "AlpacaEval")]
    assert heads == [("MMLU", 185.28, 214.72), ("AlpacaEval", 217.5, 267.52)], "the two heads must sit one space apart, closer than the header grouping threshold"
    # WHEN the header band is mapped onto the columns the body records establish
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN each centred head keeps its own column instead of merging into its neighbour
    assert (code, receipt["file_ok"]) == (0, True), "the valid booktabs source must render successfully"
    assert selfcheck.chapter_lines(markdown, "Page 1") == [
        "| Model | MMLU | AlpacaEval | ToxiGen |", "| --- | --- | --- | --- |",
        "| OLMo | 28.3 | 12.5 | 81.4 |", "| Llama | 45.1 | 10.2 | 76.8 |",
        "| Falcon | 30.0 | 55.0 | 70.1 |",
    ], "a centred head belongs to the body column it is centred over, never to its left neighbour"


def test_fused_header_token_keeps_body_supported_heads_and_every_character_once(tmp_path, monkeypatch):
    # GIVEN two centred headers fused across a boundary inside the first percent glyph
    path = tmp_path / "fused-heads.pdf"
    commands = "".join(rule(60, y, 280) for y in (732, 690, 626))
    commands += "".join(text_op(x, 716, value) for x, value in
                        ((65, "Model"), (136.665, "Score"), (184.44, "Rate"),
                         (230.275, "Risk"), (279.68, "Truth")))
    commands += "".join(text_op(x, 696, value) for x, value in
                        ((131.795, "0-shot +"), (178.745, "%win +"),
                         (219.165, "% Toxic -"), (261.335, "%Info+True +")))
    rows = [(676, "Alpha", ("11.1", "12.2", "13.3", "14.4")),
            (656, "Beta", ("21.1", "22.2", "23.3", "24.4")),
            (636, "Gamma", ("31.1", "32.2", "33.3", "34.4"))]
    for y, name, values in rows:
        commands += text_op(65, y, name)
        commands += "".join(text_op(centre - 9.73, y, value)
                            for centre, value in zip((150, 195, 240, 291.63), values))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    source = source_lines(path)
    assert source == ["Model Score Rate Risk Truth", "0-shot + %win + % Toxic -%Info+True +",
                      "Alpha 11.1 12.2 13.3 14.4", "Beta 21.1 22.2 23.3 24.4",
                      "Gamma 31.1 32.2 33.3 34.4"], "the independent source must retain both complete headers and three five-field records"
    with pdfplumber.open(path) as document:
        words = document.pages[0].extract_words(x_tolerance_ratio=0.2, return_chars=True)
        fused = next(word for word in words if word["text"] == "-%Info+True")
        left, right = [word for word in words if word["text"] in ("13.3", "14.4")]
        boundary = (left["x1"] + right["x0"]) / 2
        dash, percent = fused["chars"][:2]
    assert (fused["text"], "".join(char["text"] for char in fused["chars"]),
            round(percent["x0"] - dash["x1"], 3), round(dash["size"] * 0.2, 3),
            round(boundary, 3), round(percent["x0"], 3), round(percent["x1"], 3),
            round((percent["x0"] + percent["x1"]) / 2, 3)) == (
                "-%Info+True", "-%Info+True", 0.5, 2.0, 265.815, 261.335, 270.225, 265.78,
            ), "pdfplumber must fuse the token while the percent centre lies left of the body boundary inside its glyph"
    ownership = []
    logical_rows, fold_subscripts = _pdf_layout._logical_rows, _pdf_layout._fold_subscripts

    def observe_rows(page, bbox, xs, table=None):
        """Observe final cell ownership without changing the real extraction or folding."""
        owned = []

        def observe_folding(page, bbox, cell, chars):
            """Retain each source index and original object identity at the cell boundary."""
            owned.extend((char["_source_index"], id(char)) for char in chars)
            return fold_subscripts(page, bbox, cell, chars)

        expected = sorted((char["_source_index"], id(char)) for char in page.chars
                          if char["text"].strip()
                          and bbox[0] <= (char["x0"] + char["x1"]) / 2 < bbox[2]
                          and bbox[1] <= (char["top"] + char["bottom"]) / 2 < bbox[3])
        with monkeypatch.context() as patch:
            patch.setattr(_pdf_layout, "_fold_subscripts", observe_folding)
            grid = logical_rows(page, bbox, xs, table)
        ownership.append((sorted(owned), expected))
        return grid

    monkeypatch.setattr(_pdf_layout, "_logical_rows", observe_rows)
    # WHEN the fused word is associated with the independently established body columns
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN complete headers follow their body centres and every source glyph survives once
    assert (code, receipt) == (0, page_receipt("fused-heads.pdf", 1, 0)), (
        "the synthetic table must retain the exact successful PDF counters without drops")
    assert len(ownership[0][1]) == len("".join(source).replace(" ", "")), "the observed table must own all nonspace source characters"
    assert [owned for owned, _ in ownership] == [expected for _, expected in ownership], "every extraction must assign each original source index and char object exactly once to its final cells"
    content = selfcheck.chapter_lines(markdown, "Page 1")
    assert content == [
        "| Model | Score | Rate | Risk | Truth |", "| --- | --- | --- | --- | --- |",
        "|  | 0-shot + | %win + | % Toxic - | %Info+True + |",
        "| Alpha | 11.1 | 12.2 | 13.3 | 14.4 |", "| Beta | 21.1 | 22.2 | 23.3 | 24.4 |",
        "| Gamma | 31.1 | 32.2 | 33.3 | 34.4 |",
    ], "the fused dash belongs to Risk and the whole percent glyph begins Truth without shifting any body value"
    rendered = "\n".join(content).replace("| --- | --- | --- | --- | --- |", "")
    assert sorted(re.sub(r"[|\s]", "", rendered)) == sorted("".join(source).replace(" ", "")), "every source character must appear once across the full rendered table"


def test_spanning_header_token_crossing_body_boundary_stays_whole(tmp_path):
    # GIVEN a legitimate single-word heading centred over two numeric body columns
    path = tmp_path / "spanning-body-boundary.pdf"
    commands = "".join(rule(60, y, 280) for y in (732, 690, 626))
    commands += text_op(239.975, 716, "SharedRisk")
    commands += "".join(text_op(x, 696, value) for x, value in
                        ((65, "Model"), (136.665, "Score"), (184.44, "Rate"),
                         (230.275, "Risk"), (279.68, "Truth")))
    rows = [(676, "Alpha", ("11.1", "12.2", "13.3", "14.4")),
            (656, "Beta", ("21.1", "22.2", "23.3", "24.4")),
            (636, "Gamma", ("31.1", "32.2", "33.3", "34.4"))]
    for y, name, values in rows:
        commands += text_op(65, y, name)
        commands += "".join(text_op(centre - 9.73, y, value)
                            for centre, value in zip((150, 195, 240, 291.63), values))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    assert source_lines(path) == ["SharedRisk", "Model Score Rate Risk Truth",
                                  "Alpha 11.1 12.2 13.3 14.4", "Beta 21.1 22.2 23.3 24.4",
                                  "Gamma 31.1 32.2 33.3 34.4"], "the source must contain one spanning word above the five-column table"
    with pdfplumber.open(path) as document:
        heading = next(word for word in document.pages[0].extract_words(return_chars=True)
                       if word["text"] == "SharedRisk")
    assert (heading["text"], round(heading["x0"], 3), round(heading["x1"], 3),
            round((heading["x0"] + heading["x1"]) / 2, 3)) == (
                "SharedRisk", 239.975, 291.655, 265.815,
            ), "the indivisible source word must span and be centred over the body-column boundary"
    # WHEN a spanning source word crosses the same independently inferred boundary
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN it stays whole in one cell above the unchanged headers and body records
    assert (code, receipt) == (0, page_receipt("spanning-body-boundary.pdf", 1, 0)), (
        "the spanning table must keep its exact counters without drops")
    assert selfcheck.chapter_lines(markdown, "Page 1") == [
        "|  |  |  | SharedRisk |  |", "| --- | --- | --- | --- | --- |",
        "| Model | Score | Rate | Risk | Truth |", "| Alpha | 11.1 | 12.2 | 13.3 | 14.4 |",
        "| Beta | 21.1 | 22.2 | 23.3 | 24.4 |", "| Gamma | 31.1 | 32.2 | 33.3 | 34.4 |",
    ], "crossing a body boundary alone must never split a legitimate spanning header"


def test_separate_plot_axes_do_not_turn_a_figure_legend_into_a_table(tmp_path):
    # GIVEN four plot panels whose axis segments sit on one baseline above a legend and tick labels
    path = tmp_path / "figure-legend.pdf"
    commands = "".join(rule(x, 600, 100) for x in (60, 185, 310, 435))
    for y, values in ((640, ("0.82", "0.76", "Falcon-7B")), (628, ("0.76", "0.55", "LLaMA2-7B")),
                      (616, ("0.55", "0.28", "MPT-7B"))):
        commands += "".join(text_op(x, y, value) for x, value in zip((190, 315, 440), values))
    commands += "".join(text_op(x, 588, "10 100 1000") for x in (60, 185, 310, 435))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    assert source_lines(path) == ["0.82 0.76 Falcon-7B", "0.76 0.55 LLaMA2-7B", "0.55 0.28 MPT-7B",
                                  "10 100 1000 10 100 1000 10 100 1000 10 100 1000"], "the source must hold three legend entries above one shared tick line"
    with pdfplumber.open(path) as document:
        axes = [(round(box["x0"], 2), round(box["x1"], 2)) for box in document.pages[0].rects]
    assert axes == [(60.0, 160.0), (185.0, 285.0), (310.0, 410.0), (435.0, 535.0)], "the panel axes must leave 25 pt gaps, far wider than a trimmed rule"
    # WHEN the widest group of aligned horizontal segments is read as a column grid
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the legend keeps its fixed layout and no table is reported
    assert (code, receipt["file_ok"]) == (0, True), "the synthetic figure page must render successfully"
    assert (selfcheck.chapter_lines(markdown, "Page 1"), receipt["tables"]) == ([
        "```",
        "0.82             0.76              Falcon-7B",
        "0.76             0.55              LLaMA2-7B",
        "0.55             0.28              MPT-7B",
        "```",
        "10 100 1000 10 100 1000 10 100 1000 10 100 1000",
    ], 0), "separate panel axes are not one segmented rule, so a figure must not become a table"


def test_trimmed_cmidrule_segments_keep_their_grouped_header_table(tmp_path):
    # GIVEN a booktabs table whose cmidrule is trimmed into two segments 10 pt apart
    path = tmp_path / "cmidrule-table.pdf"
    heads = ("Warm", "Cold", "Exact", "Fuzzy")
    commands = "".join(rule(60, y, 300) for y in (712, 686, 626))
    commands += rule(140, 694, 80) + rule(230, 694, 80)
    commands += text_op(65, 700, "Model") + text_op(165, 700, "Speed") + text_op(250, 700, "Quality")
    commands += "".join(text_op(x, 674, value) for x, value in zip((150, 195, 240, 285), heads))
    for y, name, values in ((654, "OLMo", ("11", "12", "13", "14")),
                            (636, "Llama", ("21", "22", "23", "24"))):
        commands += text_op(65, y, name)
        commands += "".join(text_op(x, y, value) for x, value in zip((150, 195, 240, 285), values))
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    assert source_lines(path) == ["Model Speed Quality", "Warm Cold Exact Fuzzy",
                                  "OLMo 11 12 13 14", "Llama 21 22 23 24"], "the source must expose two header rows above two four-value records"
    with pdfplumber.open(path) as document:
        rules = sorted((round(box["top"], 2), round(box["x0"], 2), round(box["x1"], 2))
                       for box in document.pages[0].rects)
    assert rules == [(79.5, 60.0, 360.0), (97.5, 140.0, 220.0), (97.5, 230.0, 310.0),
                     (105.5, 60.0, 360.0), (165.5, 60.0, 360.0)], "the trimmed segments must leave a 10 pt gap between the full-width rules"
    # WHEN the trimmed rule is considered as the source of the table's columns
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN both header groups keep their own two body columns
    assert (code, receipt["file_ok"]) == (0, True), "the valid booktabs source must render successfully"
    assert (selfcheck.chapter_lines(markdown, "Page 1"), receipt["tables"]) == ([
        "| Model | Speed |  | Quality |  |", "| --- | --- | --- | --- | --- |",
        "|  | Warm | Cold | Exact | Fuzzy |", "| OLMo | 11 | 12 | 13 | 14 |",
        "| Llama | 21 | 22 | 23 | 24 |",
    ], 1), "a trimmed cmidrule must keep its grouped header table whichever segment group is chosen"


def upright_runs(path):
    """Group source chars into `(upright, text)` runs in content-stream order."""
    with pdfplumber.open(path) as document:
        chars = document.pages[0].chars
        return [(upright, "".join(char["text"] for char in group))
                for upright, group in groupby(chars, key=itemgetter("upright"))]


def page_receipt(source, tables, text_regions):
    """Build the full literal receipt of a clean one-page PDF run."""
    return {
        "file_ok": True, "route": "pdf", "source": source, "out": None,
        "reason": f"pdf rendered: 1 pages, {tables} tables, {text_regions} text regions, 0 column splits",
        "receipt_schema": "brewdoc.receipt/1", "unit_kind": "page", "units": 1, "tables": tables,
        "text_regions": text_regions, "columns_split": 0,
        "dropped": {"control_chars": 0, "soft_hyphens": 0, "nbsp": 0, "pua_glyphs": 0, "cid_survivors": 0,
                    "ligatures": 0, "running_heads": 0, "page_numbers": 0, "non_ascii_replaced": 0},
        "broken_ligature_words": 0,
        "not_carried": ["images, figures and the text drawn inside them", "a table that spans a page break",
                        "text rotated out of the horizontal reading order"],
        "artifacts": [], "markdown_schema": "brewdoc.markdown/2", "unit_keys": ["page/000001"],
    }


@pytest.mark.parametrize("operands, glyphs, expected", [
    pytest.param("[(alpha) -250 (beta) -250 (gamma)]", "alphabetagamma", ["alpha beta gamma"],
                 id="latex-word-gaps-split"),
    pytest.param("[(al) -30 (pha) -250 (beta)]", "alphabeta", ["alpha beta"], id="intra-word-kern-stays-whole"),
])
def test_tight_word_gaps_without_space_glyphs_keep_words_separate(tmp_path, operands, glyphs, expected):
    # GIVEN one 10 pt line whose words differ only by 2.5 pt TJ gaps, with no space glyph
    path = tmp_path / "tight-kerning.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([f"BT /F1 10 Tf 1 0 0 1 72 700 Tm {operands} TJ ET\n"]))
    assert upright_runs(path) == [(True, glyphs)], "the source must hold only upright word glyphs"
    # WHEN the line is rendered as page prose
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN each word gap becomes one space while a 0.3 pt intra-word kern does not
    assert (code, receipt, selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, page_receipt("tight-kerning.pdf", 0, 1), expected), "a word gap wider than 0.15 em must separate words in prose"


def test_rotated_margin_stamp_stays_out_of_upright_prose(tmp_path):
    # GIVEN upright prose and a 90-degree arXiv margin stamp on the same page
    path = tmp_path / "rotated-stamp.pdf"
    stamp = "BT /F1 10 Tf 0 1 -1 0 30 400 Tm (arXiv:0000.00000v1) Tj ET\n"
    path.write_bytes(selfcheck.synthetic_pdf([text_op(72, 700, "Body text") + stamp]))
    assert upright_runs(path) == [(True, "Body text"), (False, "arXiv:0000.00000v1")], "the source must hold one upright and one rotated run"
    # WHEN the page is rendered
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN only upright prose remains and the receipt names the stamp
    expected = page_receipt("rotated-stamp.pdf", 0, 1)
    expected["not_carried"] = [*expected["not_carried"], "Page 1: 18 rotated characters are not in the text."]
    assert (code, receipt, selfcheck.chapter_lines(markdown, "Page 1")) == (0, expected, ["Body text"]), "rotated text must not enter prose"


def test_rotated_header_inside_a_ruled_table_stays_in_its_cell(tmp_path):
    # GIVEN a two-column ruled table whose first header reads top to bottom
    path = tmp_path / "rotated-header.pdf"
    drawing = "".join(rule(80, y, 200) for y in (700, 640, 620))
    drawing += "".join(rule(x, 620, 0.5, 80) for x in (80, 180, 280))
    drawing += "BT /F1 10 Tf 0 -1 1 0 125 690 Tm (Rot) Tj ET\n" + text_op(185, 665, "Name")
    drawing += text_op(85, 626, "11") + text_op(185, 626, "Alpha")
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert upright_runs(path) == [(False, "Rot"), (True, "Name11Alpha")], "the source must hold one rotated header and upright cells"
    # WHEN the table page is rendered
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the rotated header keeps its table cell
    assert (code, receipt, selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, page_receipt("rotated-header.pdf", 1, 0), ["| Rot | Name |", "| --- | --- |", "| 11 | Alpha |"]), (
        "the upright filter must not reach table cells")


def test_rotated_header_reading_bottom_to_top_keeps_its_reading_order(tmp_path):
    # GIVEN a two-column ruled table whose first header is set upward, reading bottom to top
    path = tmp_path / "upward-header.pdf"
    drawing = "".join(rule(80, y, 200) for y in (700, 640, 620))
    drawing += "".join(rule(x, 620, 0.5, 80) for x in (80, 180, 280))
    drawing += "BT /F1 10 Tf 0 1 -1 0 135 650 Tm (Rot) Tj ET\n" + text_op(185, 665, "Name")
    drawing += text_op(85, 626, "11") + text_op(185, 626, "Alpha")
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert upright_runs(path) == [(False, "Rot"), (True, "Name11Alpha")], "the source must hold one upward header and upright cells"
    # WHEN the table page is rendered
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the upward header reads in source order, not reversed
    assert (code, receipt, selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, page_receipt("upward-header.pdf", 1, 0), ["| Rot | Name |", "| --- | --- |", "| 11 | Alpha |"]), (
        "an upward header must not read reversed")


def moved_offsets(document, distance):
    """Count every cross-reference offset from `distance` bytes before the header."""
    moved = re.sub(rb"(?m)^(\d{10})(?= \d{5} n)", lambda m: b"%010d" % (int(m[1]) + distance), document)
    return re.sub(rb"(?<=startxref\n)\d+", lambda m: b"%d" % (int(m[0]) + distance), moved)


HTTP_HEADER = b"Content-Type: application/pdf\r\n\r\n"


@pytest.mark.parametrize("before,distance,opened", [
    (b"", 0, "file"), (HTTP_HEADER, 0, "document"), (HTTP_HEADER, len(HTTP_HEADER), "file"), (b"x" * 1024, 0, "file"),
    (b"\n", 0, "document"), (b"\r\n", 0, "document"), (b"\xef\xbb\xbf", 0, "document"), (b"X-Note: %PDF-1.4\r\n\r\n", 0, "document"),
], ids=["no-other-bytes", "offsets-from-header", "offsets-from-file-start", "header-too-late",
        "one-byte", "two-bytes", "byte-order-mark", "header-named-before"])
def test_bytes_before_the_header_are_left_out_only_when_offsets_count_from_it(tmp_path, before, distance, opened):
    # GIVEN a PDF that another program stored behind its own bytes
    padded = selfcheck.synthetic_pdf([text_op(72, 700, "hello")]).replace(b"\nxref\n", b"\n      xref\n")
    document = moved_offsets(re.sub(rb"(?<=startxref\n)\d+", lambda m: b"%d" % (int(m[0]) + 6), padded), distance)
    path = tmp_path / "stored.pdf"
    path.write_bytes(before + document)
    # WHEN the reader chooses the bytes to open
    source = pdf._from_header(path)
    # THEN only a document with offsets from its own header is cut out of the file
    assert getattr(source, "getvalue", lambda: source)() == {"file": path, "document": document}[opened], (
        "the chosen source must match the offsets of the cross-reference table")


def test_a_line_before_a_linearized_pdf_does_not_change_its_text(tmp_path):
    # GIVEN a real PDF with several cross-reference sections behind one foreign line
    fixture = Path(__file__).parent / "fixtures" / "pdf" / "nist-sp800-145.pdf"
    path = tmp_path / fixture.name
    path.write_bytes(HTTP_HEADER + fixture.read_bytes())
    # WHEN both files are rendered
    (shown, tally), (expected, counts) = pdf.render_pdf(path), pdf.render_pdf(fixture)
    # THEN every page and counter is the same
    assert (shown.partition("\n## Contents\n")[2], tally) == (expected.partition("\n## Contents\n")[2], counts), (
        "bytes before the header must not hide pages")


FONT = b"/Type /Font /Subtype /Type1 /BaseFont /BDTEST /FirstChar 0 /LastChar 255 /Widths [" + b"500 " * 256 + b"] "
UNMAPPED = b"beginbfchar\n<31> <FFFD>\n<32> <FFFD>\n<33> <0000>\nendbfchar\n"
TO_UNICODE = b"6 0 obj\n<< /Length %d >>\nstream\n%s\nendstream\nendobj\n" % (len(UNMAPPED), UNMAPPED)


@pytest.mark.parametrize("encoding,extra,shown,expected", [
    (b"/Encoding << /Differences [194 /a194] >>", b"", "a\\302b", "a[font-glyph:unknown:194]b"),
    (b"/Encoding << /Differences [49 /a49 194 /Acircumflex] >>", b"", "1\\302", "1\u00c2"),
    (b"/Encoding << /Differences [49 /one.SP 51 /three] >> /ToUnicode 6 0 R", TO_UNICODE, "312", "31\ufffd"),
    (b"/Encoding << /Differences [163 /a163] >>", b"", "\\2431", "\u00a31"),
    (b"/Encoding << /Differences [97 /a97 163 /a163] >>", b"", "a\\243", "a[font-glyph:unknown:163]"),
], ids=["unknown-name", "known-name-and-ascii-code", "name-for-unmapped-code", "sign-font", "letter-font"])
def test_glyph_names_decide_codes_that_the_font_maps_to_nothing(tmp_path, encoding, extra, shown, expected):
    # GIVEN a font whose encoding names single codes
    path = tmp_path / "named-codes.pdf"
    path.write_bytes(with_font(selfcheck.synthetic_pdf(["BT /F2 10 Tf 72 700 Td (%s) Tj ET" % shown]), FONT + encoding, extra))
    # WHEN the page is rendered
    code, _receipt, markdown = service.run(path)
    # THEN a known name gives its letter and an unknown one above ASCII gives no letter
    assert (code, selfcheck.chapter_lines(markdown, "Page 1")) == (0, [expected]), (
        "a letter of the base encoding must not stand for a glyph with another name")


def segment(marker, payload):
    """One JPEG segment with its length."""
    return bytes([255, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload


JPEG = (b"\xff\xd8" + segment(0xFE, b" EI ") + segment(0xC0, bytes([8, 0, 1, 0, 1, 1, 1, 17, 0]))
        + segment(0xDA, bytes([1, 1, 0, 0, 63, 0])) + b"\x00\xff\xd9")
INLINE_JPEG = (b"q BI /W 1 /H 1 /CS /G /BPC 8 /F /DCT ID " + JPEG + b"\nEI Q ").decode("latin-1")


@pytest.mark.parametrize("content,lines,found", [
    (text_op(72, 700, "x\\501y \\\\477 \\101"), ["xAy \\477 A"], []),
    (text_op(72, 700, "one") + INLINE_JPEG + text_op(72, 600, "two"), ["one", "two"], []),
    (text_op(72, 700, "one") + INLINE_JPEG + "a\xe9b " + text_op(72, 600, "two"), ["one", "two"],
     ["Page 1: inline image data may stand in the text."]),
], ids=["octal-overflow", "inline-jpeg", "unknown-operator-beside-inline-jpeg"])
def test_unusual_page_contents_keep_their_text(tmp_path, content, lines, found):
    # GIVEN page contents that pdfminer refuses or that hide the end of an image
    path = tmp_path / "contents.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([content]))
    # WHEN the page is rendered
    code, receipt, markdown = service.run(path)
    # THEN the whole text stays and a skipped repair is named
    assert (code, selfcheck.chapter_lines(markdown, "Page 1"), receipt["not_carried"]) == (
        0, lines, [*pdf.ROUTE.not_carried, *found]), "one odd escape or operator must not refuse the file"


def test_octal_overflow_inside_a_form_keeps_the_page(tmp_path):
    # GIVEN a page that draws a form whose text holds an octal escape above 377
    content = b"BT /F1 10 Tf 72 700 Td (x\\501y) Tj ET"
    form = b"6 0 obj\n<< /Type /XObject /Subtype /Form /BBox [0 0 612 792] /Length %d >>\nstream\n%s\nendstream\nendobj\n"
    path = tmp_path / "form.pdf"
    path.write_bytes(with_font(selfcheck.synthetic_pdf(["/X1 Do /X1 Do"]), FONT + b" >> >> /XObject << /X1 6 0 R /X2 <<",
                               form % (len(content), content)))
    # WHEN the page is rendered
    code, _receipt, markdown = service.run(path)
    # THEN the form prints as PDF programs read it
    assert (code, "xAy" in markdown) == (0, True), "an odd escape in a form must not refuse the file"


@pytest.mark.parametrize("name,data", [
    ("ASCII85Decode", b"zz{{|~~~abc"), ("ASCIIHexDecode", b"4x5"), ("LZWDecode", b"\xff\xff\xff\xff"), ("RunLengthDecode", b"\x05a"),
])
def test_a_damaged_form_that_no_page_draws_does_not_refuse_the_file(tmp_path, name, data):
    # GIVEN a page that names a form with unreadable data but never draws it
    form = b"6 0 obj\n<< /Type /XObject /Subtype /Form /BBox [0 0 9 9] /Filter /%s /Length %d >>\nstream\n%s\nendstream\nendobj\n"
    path = tmp_path / "unused.pdf"
    path.write_bytes(with_font(selfcheck.synthetic_pdf([text_op(72, 700, "one")]), FONT + b" >> >> /XObject << /X1 6 0 R /X2 <<",
                               form % (name.encode(), len(data), data)))
    # WHEN the file is converted
    code, _receipt, markdown = service.run(path)
    # THEN the page prints
    assert (code, selfcheck.chapter_lines(markdown or "", "Page 1")) == (0, ["one"]), "only a drawn form may refuse a page"


def test_program_code_in_prose_keeps_its_indentation(tmp_path):
    # GIVEN prose around two lines of code in a fixed-pitch font and around numbered steps
    prose = [(700, "Some words of prose stand over the code and are not part of it"), (640, "The steps of the method follow here")]
    code = [(80, 680, "if value > limit:"), (100, 668, "return maximum"), (80, 656, "return value")]
    steps = [(80, 620, "1: for each row do"), (80, 608, "2:"), (110, 608, "add the row"), (80, 596, "3: end for")]
    content = "".join(text_op(72, y, text) for y, text in prose) + "".join(text_op(x, y, text) for x, y, text in steps)
    content += "".join(text_op(x, y, text).replace("/F1", "/F2") for x, y, text in code)
    path = tmp_path / "code.pdf"
    path.write_bytes(with_font(selfcheck.synthetic_pdf([content]), FONT))
    # WHEN the page is converted
    _code, _receipt, markdown = service.run(path)
    # THEN the code and the steps are blocks with their indentation and the prose is not
    assert selfcheck.chapter_lines(markdown, "Page 1") == [
        prose[0][1], "```", "if value > limit:", "   return maximum", "return value", "```",
        prose[1][1], "```", "1: for each row do", "2:  add the row", "3: end for", "```"], "indentation is part of the code"


def test_list_signs_stay_with_their_text(tmp_path):
    # GIVEN a list whose signs are the letter `o` far before wrapped text
    items = ["GV.OC-0%d: The mission is understood" % i for i in range(1, 6)]
    commands = "".join(text_op(90, 700 - 30 * i, "o") + text_op(108, 700 - 30 * i, item) + text_op(108, 688 - 30 * i, "and informs the management of risk")
                       for i, item in enumerate(items))
    path = tmp_path / "list.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([commands]))
    # WHEN the page is converted
    _code, _receipt, markdown = service.run(path)
    # THEN no line holds only the sign
    assert selfcheck.chapter_lines(markdown, "Page 1") == [
        "- %s and informs the management of risk" % item for item in items], "a list sign is no column"


def test_numbers_of_two_chart_axes_keep_their_places(tmp_path):
    # GIVEN two charts side by side whose axes have different steps
    left = [(80, 700 - 30 * i, "%.1f" % (1 - i / 5)) for i in range(5)]
    right = [(300, 692 - 20 * i, "%.1f" % (0.6 - i / 10)) for i in range(6)]
    path = tmp_path / "charts.pdf"
    path.write_bytes(selfcheck.synthetic_pdf(["".join(text_op(*item) for item in left + right)]))
    # WHEN the page is converted
    _code, _receipt, markdown = service.run(path)
    # THEN every number stays under the numbers of its own axis
    lines = selfcheck.chapter_lines(markdown, "Page 1")
    columns = [[line[:20].strip() for line in lines[1:-1]], [line[20:].strip() for line in lines[1:-1]]]
    assert (lines[0], lines[-1], [[n for n in column if n] for column in columns]) == (
        "```", "```", [[text for *_, text in left], [text for *_, text in right]]), "a tick belongs to one axis"


def test_two_bad_streams_of_one_page_give_one_notice(tmp_path):
    # GIVEN a page whose contents hold an inline JPEG beside an unknown operator, in two streams
    document = selfcheck.synthetic_pdf([INLINE_JPEG + "a\xe9b "])
    path = tmp_path / "twice.pdf"
    path.write_bytes(document)
    found = []
    # WHEN both streams are repaired
    with pdfplumber.open(path) as document:
        document.pages[0].page_obj.contents *= 2
        _pdf_layout._inline_layout(document.pages[0], found)
    # THEN the page is named once
    assert found == ["Page 1: inline image data may stand in the text."], "one notice says everything about the page"


@pytest.mark.parametrize("behind", [b"startxref\n0\n%%EOF\n", b"9 0 obj\n<< /Note (saved) >>\nendobj\n"], ids=["offset", "object"])
def test_an_object_right_behind_a_trailer_does_not_hide_older_tables(tmp_path, behind):
    # GIVEN a file saved twice, where an offset or an object follows the trailer of the first save
    document = selfcheck.synthetic_pdf([text_op(72, 700, "hello")])
    save, tables = b"xref\n0 0\ntrailer\n<< /Size 9 /Root 1 0 R /Prev %d >>\n", (document.index(b"xref\n"), len(document))
    document += save % tables[0] + behind
    path = tmp_path / "saved.pdf"
    path.write_bytes(document + save % tables[1] + b"startxref\n%d\n%%%%EOF\n" % len(document))
    # WHEN the file is rendered
    code, _receipt, markdown = service.run(path)
    # THEN its page is there
    assert (code, selfcheck.chapter_lines(markdown or "", "Page 1")) == (0, ["hello"]), "the first table holds all objects"


@pytest.mark.parametrize(("damage", "expected"), [
    ((b"", b""), []), ((b"/Count 1", b"/Count 2"), ["The page tree is damaged: pages may be missing."]),
    ((b"/Pages 2 0 R", b"/Pages 9 0 R"), ["The page tree is damaged: pages may be missing."]),
], ids=["whole", "fewer-pages-than-counted", "no-tree"])
def test_pages_that_the_tree_does_not_reach_are_named(tmp_path, damage, expected):
    # GIVEN a document whose page tree is whole, counts one page more or cannot be found
    document = selfcheck.synthetic_pdf([text_op(72, 700, "hello")])
    assert damage[0] in document, "the damage must meet the tree"
    path = tmp_path / "tree.pdf"
    path.write_bytes(document.replace(*damage, 1))
    # WHEN it is rendered
    rendered = pdf._render_pdf(path)
    # THEN its page is there and a possible loss has a name
    assert (selfcheck.chapter_lines(rendered[0], "Page 1"), list(rendered.found)) == (["hello"], expected), "no silent loss of pages"


def test_copied_glyphs_equal_the_ones_of_pdfplumber(tmp_path):
    # GIVEN colored and tagged glyphs on a page whose media box does not start at zero
    path = tmp_path / "glyphs.pdf"
    path.write_bytes(selfcheck.synthetic_pdf(["/P << /MCID 3 >> BDC 1 0 0 rg 0.5 G " + text_op(72, 700, "ab") + "EMC"]).replace(
        b"[0 0 612 792]", b"[9 5 612 792]"))
    with pdfplumber.open(path) as document:
        expected = document.pages[0].chars
    assert [(c["text"], c["mcid"], c["x0"]) for c in expected] == [("a", 3, 72), ("b", 3, 77.56)], "the source must hold two tagged glyphs"
    # WHEN the glyphs are copied without the search for references
    with pdfplumber.open(path) as document:
        _pdf_layout._char_objects(document.pages[0])
        actual = document.pages[0].chars
    # THEN every attribute has the value pdfplumber gives it
    assert actual == expected, "the direct copy must not change an attribute"


@pytest.mark.parametrize("missing,reason,hint", [
    (True, "BrewDoc installation is incomplete: import of brewdoc._pdf_layout halted; None in sys.modules", "Reinstall BrewDoc."),
    (False, "no pages: %s", None),
], ids=["missing-library", "zero-pages"])
def test_render_pdf_refuses_by_name(tmp_path, monkeypatch, missing, reason, hint):
    # GIVEN a PDF without pages, or an installation without the PDF library
    path = tmp_path / "sample.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([]))
    monkeypatch.setitem(sys.modules, "brewdoc._pdf_layout", {True: None, False: _pdf_layout}[missing])
    # WHEN the public function renders it
    with pytest.raises(common.BrewdocError) as refusal:
        pdf.render_pdf(path)
    # THEN the refusal names the cause and never an empty success
    assert (str(refusal.value), refusal.value.hint) == (reason.replace("%s", str(path)), hint), "each cause has its own words"


def test_the_self_check_names_a_missing_pdf_library(monkeypatch, capsys):
    # GIVEN an installation without the PDF library
    monkeypatch.setitem(sys.modules, "brewdoc._pdf_layout", None)
    # WHEN the self-check runs
    code = selfcheck.self_check()
    # THEN it prints one FAIL line and its verdict instead of a traceback
    lines = capsys.readouterr().out.splitlines()
    assert (code, lines[0], len(lines), lines[1].startswith("self-check: FAIL (")) == (
        1, "FAIL BrewDoc installation is incomplete: import of brewdoc._pdf_layout halted; None in sys.modules", 2, True), (
        "a broken installation must fail the self-check by name")
