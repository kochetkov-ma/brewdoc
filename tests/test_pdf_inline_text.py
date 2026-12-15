"""PDF text ownership across inline images and clipped drawing contexts."""

from io import BytesIO

import pypdfium2 as pdfium
import pytest
from PIL import Image

from brewdoc import selfcheck, service
from test_pdf_cells import grid, line
from test_pdf_regressions import source_lines, text_op


@pytest.mark.parametrize("comment,header", [
    (b"OK\x0b(", "/DCT ID "), (b"EI\x0b(", "/DCT ID "), (b"EI\x0b(", "[/DCTDecode] ID\r\n"),
], ids=["control", "false-end", "crlf"])
def test_inline_jpeg_comment_cannot_hide_following_text(tmp_path, comment, header):
    # GIVEN an inline JPEG between two independent text objects
    data = BytesIO()
    Image.new("L", (8, 8), 90).save(data, format="JPEG", comment=comment)
    inline = "q 20 0 0 20 80 660 cm BI /W 8 /H 8 /BPC 8 /CS /G /F " + header
    stream = (text_op(80, 700, "Sample inventory.") + inline + data.getvalue().decode("latin-1")
              + "\nEI Q\n" + text_op(80, 640, "Sample verified."))
    path = tmp_path / "inventory.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([stream]))
    expected = ["Sample inventory.", "Sample verified."]
    with pdfium.PdfDocument(path) as document:
        assert document[0].get_textpage().get_text_bounded().splitlines() == expected, "PDFium must see both labels"
    # WHEN rendering the original source through the registered route
    code, receipt, markdown = service.run(path)
    # THEN marker-like bytes inside the comment never terminate the image
    assert (code, receipt["text_regions"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 2, expected,
    ), "both labels must be emitted once in source order"


@pytest.mark.parametrize("clip,records", [
    ("81 653 98 26 re W n", ["| Blue filters | 5 |", "| Trays | 7 |"]),
    ("81 633 98 18 re W* n", ["| Blue | 5 |", "| filters Trays | 7 |"]),
], ids=["upper-cell", "lower-cell"])
def test_clipped_line_follows_its_visible_cell_across_a_row_rule(tmp_path, clip, records):
    # GIVEN identical glyph centers below the rule, with the line clipped to opposite sides
    drawing = ("q 1 0 0 1 30 25 cm\n" + grid((80, 180, 280), (700, 680, 652, 632))
               + line(686, (90, "Item"), (190, "Stock")) + line(669, (90, "Blue"), (190, "5"))
               + f"q {clip}\n" + line(648, (90, "filters")) + "Q\n"
               + line(638, (90, "Trays"), (190, "7")) + "Q\n")
    path = tmp_path / "clipped.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == ["Item Stock", "Blue 5", "filters", "Trays 7"], "the text positions must match"
    # WHEN rendering the clipped line and the following unclipped row
    code, receipt, markdown = service.run(path)
    # THEN the clip assigns the complete source line without leaking past graphics-state restoration
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 1, ["| Item | Stock |", "| --- | --- |", *records],
    ), "the clipped continuation must attach once to the record that owns its visible ink"
