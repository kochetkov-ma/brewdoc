"""Unicode PDF text-layer contracts across rendering and publication."""

import hashlib
import json
import re

import pytest

from brewdoc import _pdf_lines, pdf, selfcheck, service
from brewdoc.cli import main
from brewdoc.inspection import readable_projection
from test_inspect_pdf import _pdf, _stream
from test_pdf_cells import grid, line
from test_pdf_pages_captions import page_heading
from test_pdf_regressions import rule, source_lines, symbol_pdf, text_op


def multilingual_pdf(commands):
    """Assign fixed-width Type 1 character codes with explicit Adobe Unicode names."""
    alphabet = sorted(char for char in set(commands) if not char.isascii())
    encoded = commands.translate({ord(char): code for code, char in enumerate(alphabet, 160)})
    objects = {int(number): body for number, body in
               re.findall(rb"(?ms)^(\d+) 0 obj\n(.*?)\nendobj\n", symbol_pdf(encoded))}
    names = " ".join(f"/uni{ord(char):04X}" for char in alphabet)
    widths = " ".join(["500"] * 256)
    objects[5] = (f"<< /Type /Font /Subtype /Type1 /BaseFont /CatalogSans "
                  f"/FirstChar 0 /LastChar 255 /Widths [{widths}] /Encoding << /Differences [160 {names}] >> "
                  "/FontDescriptor << /Type /FontDescriptor /FontName /CatalogSans /Flags 32 "
                  "/FontBBox [0 -200 500 800] /ItalicAngle 0 /Ascent 800 /Descent -200 "
                  "/CapHeight 700 /StemV 80 >> >>").encode()
    return _pdf(objects)


@pytest.mark.parametrize("source,legacy", [
    ("Книга Αθήνα café 東京", "????? ?[theta]??[alpha] cafe ??"),
    ("β πλάνο cafe\u0301", "[beta] [pi]???? cafe?"),
], ids=["multilingual", "greek-and-combining-mark"])
def test_pdf_prose_uses_unicode_only_on_registered_route(tmp_path, source, legacy):
    # GIVEN an explicitly decoded text layer
    path = tmp_path / "catalog.pdf"
    path.write_bytes(multilingual_pdf(text_op(80, 700, source)))
    assert source_lines(path) == [source], "the source font must decode each original character"
    # WHEN both entry points render the same document
    code, receipt, markdown = service.run(path)
    direct, _ = pdf.render_pdf(path)
    # THEN the registered route preserves prose and the direct wrapper retains its ASCII policy
    assert (direct.isascii(), selfcheck.chapter_lines(direct, "Page 1")) == (True, [legacy]), "legacy projection"
    assert (code, receipt["dropped"]["non_ascii_replaced"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 0, [source]), "Unicode source characters must survive without replacements"


def test_ordinary_greek_and_math_font_share_a_line_without_aliasing_prose(tmp_path):
    # GIVEN two fonts decoding the same Greek letters in different roles
    path = tmp_path / "greek.pdf"
    commands = text_op(80, 700, "β και π") + "BT /F2 10 Tf 130 700 Td (b=p+\\345) Tj ET\n"
    path.write_bytes(multilingual_pdf(commands))
    assert source_lines(path) == ["β και π β=π+∑"], "both fonts must decode Greek"
    # WHEN the registered route classifies the symbols
    code, receipt, markdown = service.run(path)
    # THEN every sign prints as the page shows it
    assert (code, receipt["dropped"]["non_ascii_replaced"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 0, ["β και π β=π+∑"]), "prose must remain independent of adjacent math"


@pytest.mark.parametrize("data,source,expected", [
    pytest.param(multilingual_pdf(grid((80, 170, 260), (700, 680, 660, 640))
                                  + line(686, (90, "Lot"), (180, "Temp"))
                                  + line(666, (90, "A"), (180, "−2")) + line(646, (90, "B"), (180, "−3"))),
                 ["Lot Temp", "A −2", "B −3"],
                 ["| Lot | Temp |", "| --- | --- |", "| A | −2 |", "| B | −3 |"], id="negative-records"),
    pytest.param(multilingual_pdf(text_op(80, 690, "Αθήνα και βήτα")).replace(b"CatalogSans", b"SymbolaBook"),
                 ["Αθήνα και βήτα"], ["Αθήνα και βήτα"], id="ordinary-font-prefix"),
    pytest.param(symbol_pdf("BT /F2 10 Tf 80 690 Td (b) Tj ET\n" + text_op(150, 670, "Phone")),
                 ["β", "Phone"], ["β", "Phone"], id="single-symbol"),
])
def test_symbols_do_not_turn_ordinary_rows_into_displayed_math(tmp_path, data, source, expected):
    # GIVEN Unicode text and isolated symbols without a display equation
    path = tmp_path / "symbols.pdf"
    path.write_bytes(data)
    assert source_lines(path) == source, "the font mappings must expose the authored characters"
    # WHEN classifying the complete page
    code, receipt, markdown = service.run(path)
    # THEN signs print as they are, and ordinary rows retain their structure
    assert (code, receipt["dropped"]["non_ascii_replaced"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 0, expected,
    ), "standalone symbols must not capture neighboring labels or records"


def test_pdf_utf8_table_layout_metadata_and_inspection_match_cli_bytes(tmp_path, capsysbinary):
    # GIVEN a captioned table and a separate unruled layout beneath a multilingual heading
    path, out = tmp_path / "測定.pdf", tmp_path / "catalog.md"
    heading = "Данные о цвете и коде по каждому городу за год"
    rows = [("Город", "Café", "Code"), ("東京", "Bleu", "123"), ("Париж", "Vert", "456")]
    commands = text_op(80, 745, heading) + text_op(80, 700, "Table 1. Цвет и код")
    commands += "".join(text_op(x, y, value) for y, row in zip((685, 670, 655, 600, 585), rows + rows[1:])
                        for x, value in zip((80, 200, 320), row))
    path.write_bytes(multilingual_pdf(commands))
    assert source_lines(path) == [heading, "Table 1. Цвет и код",
                                  *(" ".join(row) for row in rows + rows[1:])], "source text and order"
    # WHEN the API, standard output and file publication receive identical input
    code, receipt, markdown = service.run(path)
    stdout_code = main([str(path)])
    line, _, payload = capsysbinary.readouterr().out.partition(b"\n")
    file_code = main([str(path), "--out", str(out)])
    file_line = capsysbinary.readouterr().out
    # THEN the complete bytes agree and both hashes use the exact UTF-8 prefixes
    assert (code, stdout_code, file_code, json.loads(line), json.loads(file_line), payload, out.read_bytes()) == (
        0, 0, 0, receipt, dict(receipt, out=str(out)), markdown.encode(), markdown.encode()), "CLI byte contract"
    readable = readable_projection(markdown)
    body = (page_heading(1) + f"\n{heading}\n\nTable 1. Цвет и код\n\n"
            "| Город | Café | Code |\n| --- | --- | --- |\n| 東京 | Bleu | 123 |\n| Париж | Vert | 456 |\n\n"
            "```\n東京               Bleu            123\nПариж            Vert            456\n```\n")
    expected = [f'# "{path.name}"', f'| Source name | "{path.name}" |',
                f"| Rendered body bytes | {len(body.encode())} |",
                f"| Rendered body SHA-256 | {hashlib.sha256(body.encode()).hexdigest()} |"]
    fields = re.findall(r"^(?:# .*|\| (?:Source name|Rendered body [^|]+) \| .*\|)$", readable, re.M)
    assert (receipt["dropped"]["non_ascii_replaced"], fields, readable[readable.index(page_heading(1)):]) == (
        0, expected, body), "body bytes, headings and cells must preserve Unicode"
    assert markdown == readable, "a page that holds nothing else ends without a summary"


def at(x, y, text, size=12):
    """Print fixed-width text; every glyph is half an em wide."""
    return selfcheck._text_op(x, y, text, size)


def wide(x, y, text):
    """Print full-width text; every glyph is one em of 12 points wide."""
    return f"BT /F1 12 Tf 200 Tz {x} {y} Td ({text}) Tj 100 Tz ET "


@pytest.mark.parametrize(("commands", "expected"), [
    pytest.param(at(80, 700, "note") + at(104, 704, "7", 10), "note⁷", id="note-mark-almost-as-large-as-the-text"),
    pytest.param(at(80, 700, "GF\\(2") + at(104, 705, "8", 7) + at(108, 700, "\\)"), "GF(2⁸)", id="exponent"),
    pytest.param(at(80, 700, "let x") + at(110, 705, "(i)", 7), "let x^(i)", id="raised-text-in-brackets"),
    pytest.param(at(80, 700, "H") + at(86, 697, "2", 7) + at(90, 700, "O"), "H₂O", id="lowered-number"),
    pytest.param(at(80, 700, "1") + at(90, 705, "1", 7) + at(94, 700, "/") + at(100, 700, "2", 7), "1 1/2", id="slash-fraction"),
    pytest.param(at(82, 706, "1", 7) + rule(80, 703.5, 8) + at(82, 696, "2", 7) + at(94, 700, "of"), "1/2 of", id="barred-fraction"),
    pytest.param(at(80, 700, "word") + at(104, 704, "[2][3]", 8), "word[2][3]", id="reference-marks-stay"),
    pytest.param(at(80, 700, "L") + at(83, 703, "A", 8) + at(85, 700, "TEX"), "LATEX", id="logo-is-no-script"),
    pytest.param(at(80, 700, "•") + at(88, 702, "text", 8), "- text", id="bullet-carries-no-script"),
    pytest.param(at(80, 700, "ab ") + at(93, 700, "cd"), "ab cd", id="narrow-printed-space"),
    pytest.param(at(80, 700, "abcd") + at(86, 700, " "), "abcd", id="space-printed-elsewhere"),
    pytest.param(at(80, 700, "2") + at(86, 705, "128", 7), "2¹²⁸", id="more-small-digits-than-text"),
    pytest.param(at(80, 700, "e") + at(86, 705, "x", 8) + at(90, 709, "2", 5), "e^(x²)", id="exponent-of-an-exponent"),
    pytest.param(at(80, 700, "x") + at(86, 697, "12", 7) + at(86, 706, "34", 7), "x₁₂³⁴", id="raised-over-lowered-number"),
    pytest.param(at(80, 700, "GF.") + at(101.5, 704.2, "1", 9), "GF. ¹", id="note-mark-after-a-gap"),
    pytest.param("BT /F1 12 Tf 80 700 Td (255,390) Tj /F1 7 Tf 5 Ts (7) Tj ET ", "255,390⁷", id="text-rise"),
    pytest.param("BT /F1 12 Tf 80 700 Td (10) Tj 4 Ts (6) Tj ET ", "10⁶", id="text-rise-at-full-size"),
    pytest.param("BT /F1 12 Tf 80 700 Td (10) Tj 6 Ts (6) Tj 0 Ts ( mol) Tj ET ", "10⁶ mol", id="high-text-rise-at-full-size"),
    pytest.param("BT /F1 12 Tf 4 Ts 80 700 Td (106) Tj ET ", "106", id="whole-line-raised"),
    pytest.param(at(80, 700, "42", 28) + at(110, 711, "per", 8) + at(110, 701.5, "100 men", 8), "42\nper\n100 men",
                 id="two-small-rows-beside-a-figure"),
    pytest.param(at(76, 676, "1", 36) + at(96, 700, "990 parks") + at(96, 688, "34 lakes"), "990 parks\n1\n34 lakes",
                 id="drop-cap-beside-a-number"),
    pytest.param(at(80, 700, "one line of text") + at(104, 693.6, "0", 7) + at(80, 686, "by b") + at(110, 686, "or"),
                 "one line of text\nby b⁰ or", id="no-room-on-the-line-above"),
    pytest.param(at(80, 700, "90.6") + at(86, 698, "9"), "90.6\n9", id="number-printed-over-another"),
    pytest.param(at(80, 700, "Agencia") + at(93.5, 703, "ˆ", 8), "Ageˆncia", id="separate-accent"),
    pytest.param(at(80, 700, "P") + at(86, 696.4, "2", 7) + at(90, 700, "O") + at(93.7, 696.4, "5", 7), "P₂O₅", id="last-script-of-a-line-reaches-under-its-letter"),
    pytest.param(at(80, 700, "P") + at(86, 696.4, "2", 7) + at(90, 700, "O") + at(93.7, 696.4, "5", 7) + at(98, 700, "\\)"), "P₂O₅)", id="script-before-a-bracket-reaches-under-its-letter"),
    pytest.param(at(80, 700, "region") + at(236, 702, "117", 7), "region\n117", id="small-number-far-from-any-text"),
    pytest.param(at(80, 700, "log") + at(103, 706, "1", 7) + rule(101.5, 703.5, 20) + at(103, 696, "234", 7), "log 1/234",
                 id="fraction-behind-a-thin-space"),
    pytest.param(at(80, 700, "GF.") + at(102, 704.2, "1", 9), "GF. ¹", id="note-mark-a-third-of-an-em-away"),
    pytest.param(at(80, 700, "p", 17) + at(88.6, 697, "n", 13) + at(95.2, 700, "=", 17), "p_n=", id="subscript-just-over-0.76"),
    pytest.param(wide(80, 700, "準") + wide(91.4, 700, "」") + at(101.2, 705, "22", 7) + wide(106.1, 700, "（") + wide(117.4, 700, "以"),
                 "準」²²（以", id="mark-between-full-width-brackets"),
    pytest.param(wide(80, 700, "法") + at(91.3, 705, "8", 7) + at(94.5, 705, "0", 7) + wide(94.1, 700, "（") + at(105.5, 700, "2"),
                 "法⁸⁰（2", id="mark-inside-the-box-of-a-full-width-bracket"),
    pytest.param(at(80, 700, "1", 18) + at(91, 700, "2 cups", 9), "1 2 cups", id="small-text-beside-a-large-number"),
    pytest.param(at(80, 700, "24", 24) + at(106, 700, "2026", 8), "24 2026", id="small-number-beside-a-large-number"),
    pytest.param(at(80, 700, "$19", 28) + at(122, 700, "99", 12), "$19 99", id="touching-numbers-of-two-sizes"),
    pytest.param(at(80, 700, "$19.", 28) + at(136, 700, "99", 12), "$19.99", id="small-decimals-behind-their-point"),
    pytest.param(at(80, 700, "10", 18) + at(98, 700, "th", 9), "10th", id="small-ordinal-ending"),
    pytest.param(wide(80, 700, "、") + at(92, 705, "11", 7) + at(100.5, 700, " ") + wide(96, 700, "（") + wide(108, 700, "小"),
                 "、¹¹ （小", id="blank-printed-inside-the-box-of-a-bracket"),
])
def test_scripts_and_fractions_join_only_the_text_they_touch(tmp_path, commands, expected):
    # GIVEN glyphs of different size and height around one baseline
    path = tmp_path / "line.pdf"
    path.write_bytes(multilingual_pdf(commands))
    # WHEN the page is converted
    code, _receipt, markdown = service.run(path)
    # THEN their roles are visible in the text and no glyph starts a line of its own
    assert (code, selfcheck.chapter_lines(markdown, "Page 1")) == (0, expected.split("\n")), "no digit joins another number"


RAISED = b"BT /F1 12 Tf 80 640 Td (Limit 10) Tj 4 Ts (6) Tj 0 Ts ( units) Tj ET"
UPRIGHT = b"BT /F1 12 Tf 80 700 Td (The page has text) Tj ET /Outer Do"
SIDEWAYS = b"q 0 1 -1 0 800 0 cm BT /F1 12 Tf 80 720 Td (First line) Tj 0 -20 Td (Second line) Tj 0 -20 Td (Third line) Tj ET /Outer Do Q"


@pytest.mark.parametrize(("outer", "contents"), [
    pytest.param(RAISED, [UPRIGHT], id="one-page"),
    pytest.param(RAISED, [UPRIGHT, UPRIGHT, UPRIGHT], id="form-on-three-pages"),
    pytest.param(b"/Inner Do", [UPRIGHT, UPRIGHT], id="form-inside-a-form-on-two-pages"),
    pytest.param(RAISED, [SIDEWAYS], id="page-laid-out-again-to-stand-upright"),
])
def test_raised_digit_of_a_form_is_an_exponent_on_every_page(tmp_path, outer, contents):
    # GIVEN pages that draw the same form, in which only the text rise lifts the last digit
    resources = b"/Resources << /Font << /F1 5 0 R >> /XObject << %s >> >>"
    form = b"/Type /XObject /Subtype /Form /BBox [0 0 900 900] "
    first = 6
    kids = b" ".join(b"%d 0 R" % (first + 2 * at) for at in range(len(contents)))
    objects = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 2: b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(contents), kids),
               3: _stream(outer, form + resources % b"/Inner 4 0 R"), 4: _stream(RAISED, form + resources % b""),
               5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"}
    for number, content in enumerate(contents):
        objects[first + 2 * number] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 800 800] /Contents %d 0 R " % (first + 2 * number + 1)
                                       + resources % b"/Outer 3 0 R" + b" >>")
        objects[first + 2 * number + 1] = _stream(content)
    path = tmp_path / "forms.pdf"
    path.write_bytes(_pdf(objects))
    # WHEN the file is converted
    code, _receipt, markdown = service.run(path)
    # THEN no page prints the exponent as a digit of the number
    last = [selfcheck.chapter_lines(markdown, "Page %d" % number)[-1] for number in range(1, len(contents) + 1)]
    assert (code, last) == (0, ["Limit 10\u2076 units"] * len(contents)), "106 instead of a million is a wrong number"


@pytest.mark.parametrize(("cell", "expected"), [
    pytest.param(at(80, 674, "P") + at(86, 670.4, "2", 7) + at(90, 674, "O") + at(93.7, 670.4, "5", 7), "P₂O₅",
                 id="last-script-reaches-under-its-letter"),
    pytest.param(at(80, 674, "1", 18) + at(91, 674, "10", 9) + at(102, 674, "20", 9), "1 10 20", id="small-numbers-beside-a-large-one"),
    pytest.param(at(80, 674, "19", 18) + at(98, 674, "99", 9), "19 99", id="touching-numbers-of-two-sizes"),
    pytest.param(at(80, 674, "A", 12) + "BT /F1 7 Tf 1.5 Tc 87.5 674 Td (CTIVE) Tj 0 Tc ET " + at(118, 674, "2", 7) + at(123, 674, "0", 7), "ACTIVE 20",
                 id="letterspaced-small-print"),
])
def test_small_print_of_a_table_cell_keeps_its_role(tmp_path, cell, expected):
    # GIVEN a ruled table whose first cell holds glyphs of two sizes
    commands = grid((78, 128, 178), (712, 690, 668)) + at(80, 696, "Oxide") + at(134, 696, "Share") + at(134, 674, "10") + cell
    path = tmp_path / "cell.pdf"
    path.write_bytes(multilingual_pdf(commands))
    # WHEN the page is converted
    _code, _receipt, markdown = service.run(path)
    # THEN a script stays in its formula and a number stays apart
    assert selfcheck.chapter_lines(markdown, "Page 1") == [
        "| Oxide | Share |", "| --- | --- |", f"| {expected} | 10 |"], "small print joins only the text it belongs to"


@pytest.mark.parametrize(("commands", "expected"), [
    pytest.param(at(80, 700, "255,390") + at(122, 705, "7", 7), "255,390^7", id="note-mark"),
    pytest.param(at(80, 700, "-") + at(86, 705, "7", 7), "-^7", id="note-behind-a-dash"),
    pytest.param(at(80, 700, "10") + at(92, 705, "-6", 7), "10^(-6)", id="exponent"),
    pytest.param(at(80, 700, "H") + at(86, 697, "2", 7) + at(90, 700, "O"), "H_2O", id="lowered-number"),
    pytest.param(at(80, 700, "-7"), "-7", id="negative-number"),
])
def test_ascii_output_keeps_raised_digits_apart_from_numbers(tmp_path, commands, expected):
    # GIVEN raised or lowered digits beside a value
    path = tmp_path / "ascii.pdf"
    path.write_bytes(multilingual_pdf(commands))
    # WHEN the page is converted to ASCII
    markdown, _tally = pdf.render_pdf(path)
    # THEN folding makes no other value of them
    assert selfcheck.chapter_lines(markdown, "Page 1") == [expected], "`255,390` with note 7 is not `255,3907`"


@pytest.mark.parametrize(("text", "forward"), [
    ("בשעה 16:00, 8 שעות", ["16:00", "8"]), ("עמודים 1, 2, 3 בלבד", ["1", "2", "3"]),
    ("בשנים 1948 1967 2023", ["1948", "1967", "2023"]), ("סך 1,250 ועוד 30%", ["1,250", "30%"]),
    ("טלפון 03-5551234 בבוקר", ["03-5551234"]), ("גרסה Windows 11 חדשה", ["Windows 11"]),
    ("דגם AB-12 ירוק", ["AB-12"]), ("(מס 5) סעיף", ["5"]),
])
def test_right_to_left_lines_read_in_logical_order(text, forward):
    # GIVEN a line as a page shows it: letters from right to left, `forward` parts from left to right
    parts = re.findall("|".join(map(re.escape, sorted(forward, key=len, reverse=True))) + "|.", text)
    drawn = "".join(part if part in forward else part.translate(str.maketrans("()", ")(")) for part in reversed(parts))
    assert drawn != text, "the drawn order must differ from the reading order"
    # WHEN its glyphs arrive sorted by position
    actual = "".join(_pdf_lines._logical(list(drawn)))
    # THEN words, numbers and brackets read in order
    assert actual == text, "separate numbers follow the line and one number stays whole"


@pytest.mark.parametrize(("drawn", "stored", "expected"), [
    pytest.param("ןושאר 14-3 םוי", [15, 14, 13, 12, 11, 10, 8, 9, 7, 6, 5, 3, 2, 1], "יום 3-14 ראשון", id="days-of-a-month"),
    pytest.param("ב 2/55 א", [8, 7, 6, 5, 3, 4, 2, 1], "א 55/2 ב", id="number-of-a-resolution"),
    pytest.param("בא 14-3 דג", [1, 2, 3, 6, 7, 5, 4, 8, 9, 10], "גד 3-14 אב", id="words-stored-as-drawn"),
    pytest.param("ב 03-55 א", [9, 8, 3, 4, 5, 6, 7, 2, 1], "א 03-55 ב", id="number-with-a-hyphen"),
    pytest.param("ב 25°C", [6, 5, 1, 2, 3, 4], "25°C ב", id="degrees"),
    pytest.param("ב a@b.co.il א", [12, 11, 3, 4, 5, 6, 7, 8, 9, 10, 11, 2, 1], "א a@b.co.il ב", id="mail-address"),
])
def test_the_stored_order_decides_where_a_right_to_left_number_starts(drawn, stored, expected):
    # GIVEN glyphs sorted by position, each with its place in the file
    assert len(drawn) == len(stored), "one place for every glyph"
    # WHEN the line is read
    actual = "".join(_pdf_lines._logical(list(drawn), stored))
    # THEN a pair of numbers reads as the author wrote it
    assert actual == expected, "the page alone does not tell 14-3 from 3-14"


def test_a_vowel_mark_stays_on_the_letter_it_is_drawn_over():
    # GIVEN the drawn letters of a word whose first letter carries a mark inside its box
    boxes = [("ت", 0, 6), ("ع", 6, 11), ("م", 11, 16), ("ج", 16, 24), ("ُ", 19, 19)]
    chars = [{"text": text, "x0": x0, "x1": x1, "_source_index": 9 - i} for i, (text, x0, x1) in enumerate(boxes)]
    # WHEN the marks join their letters and the word is read, and when only the drawn order is known
    joined = _pdf_lines._with_marks(chars)
    actual = ["".join(_pdf_lines._logical([c["text"] for c in line])) for line in (joined, chars)]
    # THEN the mark does not wander to the end of the word
    assert actual == ["جُمعت", "جُمعت"], "the mark belongs to the first letter"


@pytest.mark.parametrize(("gaps", "expected"), [
    pytest.param([7, 7, 8, 7, 8, 7], False, id="typewriter-prose"),
    pytest.param([7, 7, 7, 14, 7, 14], True, id="fields-between-wide-word-gaps"),
    pytest.param([3, 40, 40, 40, 40, 45], True, id="row-of-numbers"),
])
def test_wide_gaps_are_measured_against_the_usual_word_gap(gaps, expected):
    # GIVEN words of 10 point type at these distances
    chars, x = [{"text": "a", "x0": 0, "x1": 5, "size": 10}], 5
    for gap in gaps:
        chars.append({"text": "a", "x0": x + gap, "x1": x + gap + 5, "size": 10})
        x += gap + 5
    # WHEN the line is tested for fields
    # THEN only gaps wider than the ones between its words separate them
    assert _pdf_lines.is_tabular({"chars": chars}, 2.5) is expected, "prose has no fields"
