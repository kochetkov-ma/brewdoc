"""Unicode PDF text-layer contracts across rendering and publication."""

import hashlib
import json
import re

import pytest

from brewdoc import pdf, selfcheck, service
from brewdoc.cli import main
from brewdoc.inspection import readable_projection
from test_inspect_pdf import _pdf
from test_pdf_cells import grid, line
from test_pdf_pages_captions import page_heading
from test_pdf_regressions import source_lines, symbol_pdf, text_op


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
    # THEN only mathematical glyphs use their existing tokens
    assert (code, receipt["dropped"]["non_ascii_replaced"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 0, ["β και π [beta]=[pi]+[sum]"]), "prose must remain independent of adjacent math"


@pytest.mark.parametrize("data,source,expected", [
    pytest.param(multilingual_pdf(grid((80, 170, 260), (700, 680, 660, 640))
                                  + line(686, (90, "Lot"), (180, "Temp"))
                                  + line(666, (90, "A"), (180, "−2")) + line(646, (90, "B"), (180, "−3"))),
                 ["Lot Temp", "A −2", "B −3"],
                 ["| Lot | Temp |", "| --- | --- |", "| A | −2 |", "| B | −3 |"], id="negative-records"),
    pytest.param(multilingual_pdf(text_op(80, 690, "Αθήνα και βήτα")).replace(b"CatalogSans", b"SymbolaBook"),
                 ["Αθήνα και βήτα"], ["Αθήνα και βήτα"], id="ordinary-font-prefix"),
    pytest.param(symbol_pdf("BT /F2 10 Tf 80 690 Td (b) Tj ET\n" + text_op(150, 670, "Phone")),
                 ["β", "Phone"], ["[beta]", "Phone"], id="single-symbol"),
])
def test_symbols_do_not_turn_ordinary_rows_into_displayed_math(tmp_path, data, source, expected):
    # GIVEN Unicode text and isolated symbols without a display equation
    path = tmp_path / "symbols.pdf"
    path.write_bytes(data)
    assert source_lines(path) == source, "the font mappings must expose the authored characters"
    # WHEN classifying the complete page
    code, receipt, markdown = service.run(path)
    # THEN only actual mathematical fonts supply aliases, and ordinary rows retain their structure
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
    boundary = f"<!-- brewdoc-inspection/1 readable-bytes={len(readable.encode())} sha256={hashlib.sha256(readable.encode()).hexdigest()} -->"
    assert markdown[len(readable):].splitlines()[:3] == ["", boundary, "## Source summary"], (
        "the marker must bind the UTF-8 prefix")
