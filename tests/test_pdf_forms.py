"""Form values of PDF pages: every kind printed once at its place, and every reason to leave one out."""

import re

import pytest

from brewdoc import pdf, selfcheck, service
from brewdoc.common import BrewdocError
from test_inspect_pdf import _pdf
from test_pdf_regressions import text_op

LABELS = text_op(72, 700, "Name") + text_op(300, 700, "Date") + text_op(72, 600, "End of the form")


def form_pdf(widgets, commands=LABELS, page="", extra=()):
    """A page with these widget entries; objects 6 and up are the widgets, then `extra`."""
    objects = {int(number): body for number, body in
               re.findall(rb"(?ms)^(\d+) 0 obj\n(.*?)\nendobj\n", selfcheck.synthetic_pdf([commands]))}
    entries = b" ".join(b"%d 0 R" % (6 + at) for at in range(len(widgets)))
    objects[3] = objects[3].replace(b"/Type /Page ", b"/Type /Page /Annots [%s] %s " % (entries, page.encode()), 1)
    objects.update((6 + at, ("<< /Subtype /Widget %s >>" % widget).encode("latin-1")) for at, widget in enumerate(widgets))
    objects.update((6 + len(widgets) + at, body.encode("latin-1")) for at, body in enumerate(extra))
    return _pdf(objects)


def body(path, content):
    """The lines of the first page as `run()` prints them."""
    path.write_bytes(content)
    return selfcheck.chapter_lines(service.run(path)[2], "Page 1")


BOX = "/Rect [110 696 280 712] "


@pytest.mark.parametrize("widget,extra,printed", [
    pytest.param("/FT /Tx /V (Ada Byron)", [], "Name Ada Byron Date", id="text"),
    pytest.param("/FT /Tx /V <FEFF0416002000E9>", [], "Name \u0416 \u00e9 Date", id="unicode"),
    pytest.param("/FT /Tx /V <FEFF05D005D105D2>", [], "Name \u05d0\u05d1\u05d2 Date", id="right-to-left"),
    pytest.param("/Parent 7 0 R", ["<< /FT /Tx /V (Ada) /Parent 6 0 R >>"], "Name Ada Date", id="value-of-the-parent-in-a-loop"),
    pytest.param("/V (Ada) /Parent 7 0 R", ["<< /FT /Tx /V (Eve) >>"], "Name Ada Date", id="own-value-before-that-of-the-parent"),
    pytest.param("/FT /Ch /V (a) /Opt [[(a) (Alpha)] [(b) (Beta)]]", [], "Name Alpha Date", id="choice-as-shown"),
    pytest.param("/FT /Ch /V [(a) (c)] /Opt [[(a) (Alpha)] (c)]", [], "Name Alpha, c Date", id="two-choices"),
    pytest.param("/FT /Ch /V (a) /I [1] /Opt [[(a) (First)] [(a) (Second)]]", [], "Name Second Date", id="selected-of-equal-choices"),
    pytest.param("/FT /Ch /V (a) /I [2] /Opt [[(a) (First)] [(a) (Second)] (b)]", [], "Name First Date", id="selection-of-another-value"),
    pytest.param("/FT /Btn /AS /Yes", [], "Name \u2612 Date", id="ticked"),
    pytest.param("/FT /Btn /AS /Off", [], "Name \u2610 Date", id="empty-box"),
    pytest.param("/FT /Btn /Ff 32768 /V /Two /AS /Off", [], "Name \u2610 Date", id="other-radio-button"),
    pytest.param("/FT /Btn /Ff 32768 /V /Two", [], "Name \u2610 Date", id="radio-button-without-a-state"),
    pytest.param("/FT /Btn /Ff 65536 /MK << /CA (Reset) >>", [], "Name Date", id="push-button"),
    pytest.param("/FT /Tx /Ff 8192 /V (secret)", [], "Name Date", id="password"),
    pytest.param("/FT /Tx /F 2 /V (hidden)", [], "Name Date", id="hidden"),
    pytest.param("/FT /Tx /F 32 /V (print only)", [], "Name Date", id="not-on-screen"),
    pytest.param("/FT /Tx /V ( )", [], "Name Date", id="blank"),
    pytest.param("/FT /Sig /V (signed)", [], "Name Date", id="signature"),
    pytest.param("/FT /Tx /V 7 0 R", ["8 0 R", "7 0 R"], "Name Date", id="references-to-each-other"),
    pytest.param("/FT /Tx /V 99 0 R", [], "Name Date", id="missing-object"),
])
def test_field_prints_what_a_viewer_shows(tmp_path, widget, extra, printed):
    # GIVEN a page with a field between two labels
    content = form_pdf([BOX + widget], extra=extra)
    # WHEN it is converted
    lines = body(tmp_path / "form.pdf", content)
    # THEN the value stands between its labels, and what a viewer hides is absent
    assert lines == [printed, "End of the form"], "the line of the field and the rest of the page"


@pytest.mark.parametrize("widgets,commands,expected", [
    pytest.param(["/Rect [60 696 280 712] /FT /Tx /V (Ada)"], LABELS, ["Name Ada Date", "End of the form"], id="label-inside-of-the-box"),
    pytest.param([BOX + "/FT /Tx /V (Ada)"] * 2, LABELS, ["Name Ada Date", "End of the form"], id="two-widgets-in-one-place"),
    pytest.param(["/Rect [60 698 70 708] /FT /Btn /AS /Off", "/Rect [286 698 296 708] /FT /Btn /AS /On"], LABELS,
                 ["\u2610 Name \u2612 Date", "End of the form"], id="boxes-before-their-labels"),
    pytest.param(["/Rect [72 640 540 690] /FT /Tx /Ff 4096 /V (First line\\nSecond line)"], text_op(72, 700, "Notes"),
                 ["Notes First line", "Second line"], id="lines-of-a-text-box"),
    pytest.param(["/Rect [110 660 280 712] /FT /Tx /Ff 4096 /V (First line\\nSecond line)"], LABELS,
                 ["Name First line Second line Date", "End of the form"], id="lines-before-more-text"),
    pytest.param(["/Rect [700 100 900 120] /FT /Tx /V (outside)"], LABELS, ["Name Date", "End of the form"], id="outside-of-the-page"),
    pytest.param(["/Rect [72 740 540 790] /FT /Tx /Ff 4096 /V (Line 1\\nLine 2\\nLine 3)"], "", ["Line 1", "Line 2", "Line 3"],
                 id="page-with-values-only"),
])
def test_values_print_once_and_in_reading_order(tmp_path, widgets, commands, expected):
    # GIVEN fields before, under and over the text of a page
    content = form_pdf(widgets, commands)
    # WHEN it is converted
    lines = body(tmp_path / "form.pdf", content)
    # THEN each value is there once, at its place, and none counts as a running head
    assert lines == expected, "lines of the page"


@pytest.mark.parametrize("page,commands,rect", [
    pytest.param("/Rotate 90", "BT /F1 10 Tf 0 1 -1 0 100 72 Tm (Name) Tj ET\n", "96 110 112 280", id="turned-page"),
    pytest.param("/CropBox [0 0 612 792]", text_op(72, 700, "Name"), "110 696 280 712", id="crop-box"),
])
def test_value_stands_beside_its_label_on_other_page_boxes(tmp_path, page, commands, rect):
    # GIVEN a page whose own coordinates differ from those on screen
    content = form_pdf(["/Rect [%s] /FT /Tx /V (Ada)" % rect], commands, page)
    # WHEN it is converted
    lines = body(tmp_path / "form.pdf", content)
    # THEN label and value share one line
    assert lines == ["Name Ada"], "one line"


GRID = "".join("%d %d m %d %d l S\n" % line for line in [
    *((72, y, 372, y) for y in (640, 660, 680, 700)), *((x, 640, x, 700) for x in (72, 172, 272, 372))])
HEADS = GRID + text_op(76, 686, "Item") + text_op(176, 686, "Qty") + text_op(276, 686, "Price")


@pytest.mark.parametrize("widgets,commands,expected", [
    pytest.param(["/Rect [174 662 270 678] /FT /Tx /V (3)", "/Rect [274 642 370 658] /FT /Tx /V (0.25)"],
                 HEADS + text_op(76, 666, "Bolt") + text_op(76, 646, "Nut"),
                 ["| Item | Qty | Price |", "| --- | --- | --- |", "| Bolt | 3 |  |", "| Nut |  | 0.25 |"], id="empty-cells"),
    pytest.param(["/Rect [%d %d %d %d] /FT /Tx /V (%d)" % (x, y, x + 96, y + 16, x + y) for y in (662, 642) for x in (174, 274)],
                 GRID + text_op(76, 666, "Income") + text_op(76, 646, "Tax"), ["Income 836 936", "Tax 816 916"], id="ruled-boxes-that-are-no-table"),
    pytest.param(["/Rect [420 662 500 678] /FT /Tx /V (late)"], HEADS + text_op(76, 666, "Bolt") + text_op(276, 666, "1.50"),
                 ["| Item | Qty | Price |", "| --- | --- | --- |", "| Bolt |  | 1.50 |", "|  |  |  |", "late"], id="box-beside-a-table"),
    pytest.param(["/Rect [100 694 200 712] /FT /Tx /V (12)"], text_op(72, 700, "Name ...................."),
                 ["Name .................... 12"], id="leader-dots-in-the-box"),
    pytest.param(["/Rect [60 650 300 712] /FT /Tx /V (Ada)"], text_op(72, 700, "Taxpayer name"), ["Taxpayer name Ada"], id="label-at-the-top-of-the-box"),
    pytest.param(["/Rect [90 696 280 712] /FT /Tx /V (Ada)"], text_op(72, 700, "Identification"), ["Identification Ada"], id="box-from-inside-of-a-word"),
    pytest.param(["/Rect [72 680 170 696] /FT /Tx /V (Ada)", "/Rect [300 680 400 696] /FT /Tx /V (May 1)"], LABELS,
                 ["Name Ada Date May 1", "End of the form"], id="labels-above"),
    pytest.param(["/Rect [72 709 170 725] /FT /Tx /V (Porto)", "/Rect [300 709 400 725] /FT /Tx /V (PT)"],
                 text_op(72, 734, "Street") + text_op(72, 700, "City") + text_op(300, 700, "State"),
                 ["Street", "City Porto State PT"], id="labels-below"),
    pytest.param(["/Rect [72 711 170 725] /FT /Tx /V (Porto)"], text_op(72, 700, "Form 7"), ["Porto", "Form 7"], id="footer-below-a-box"),
    pytest.param(["/Rect [110 696 280 712] /FT /Tx /V (Ada)", "/Rect [110 680 280 696] /FT /Tx /V (Byron)"], text_op(72, 700, "Name") + text_op(300, 684, "Date"),
                 ["Name Ada Byron", "Date"], id="second-box-of-one-label"),
    pytest.param(["/Rect [%d 696 %d 712] /FT /Tx /V (%d)" % (x, x + 40, x) for x in (120, 180, 240)], LABELS,
                 ["Name 120 180 240 Date", "End of the form"], id="several-boxes-after-one-label"),
])
def test_values_keep_the_layout_and_the_words_of_the_page(tmp_path, widgets, commands, expected):
    # GIVEN fields in a ruled table, on printed text and under their labels
    content = form_pdf(widgets, commands)
    # WHEN it is converted
    lines = body(tmp_path / "form.pdf", content)
    # THEN each value stands in its cell or after a whole word, and no table or line is new
    assert lines == expected, "lines of the page"


def test_value_in_a_stream_is_named_and_the_page_stays(tmp_path):
    # GIVEN a value stored as a stream, whose size nothing limits, beside a good one
    path = tmp_path / "form.pdf"
    path.write_bytes(form_pdf([BOX + "/FT /Tx /V 8 0 R", "/Rect [340 696 400 712] /FT /Tx /V (May 1)"],
                              extra=["<< /Length 3 /Filter /FlateDecode /DecodeParms 5 >>\nstream\nabc\nendstream"]))
    # WHEN the page is converted
    code, _, markdown = service.run(path)[:3]
    # THEN only that value is missing, and the report says so
    assert (code, selfcheck.chapter_lines(markdown, "Page 1"), markdown.count("a form value is damaged")) == (
        0, ["Name Date May 1", "End of the form"], 1), "exit code, page and notice"


def test_value_stands_after_a_right_to_left_label(tmp_path):
    # GIVEN a box on the left of a Hebrew label, whose last letter is its leftmost one
    content = form_pdf(["/Rect [200 696 290 712] /FT /Tx /V (Ada)"], text_op(300, 700, "dcba")).replace(
        b"/BaseFont /Helvetica", b"/BaseFont /Helvetica /Encoding << /Differences [97 /uni05E9 /uni05DC /uni05D5 /uni05DD] >>")
    # WHEN it is converted
    lines = body(tmp_path / "form.pdf", content)
    # THEN the value follows the word and does not split it
    assert lines == ["\u05e9\u05dc\u05d5\u05dd Ada"], "label and value"


DRAWING = "72 72 200 200 re f\n"


def test_drawing_with_empty_boxes_only_is_refused(tmp_path):
    # GIVEN a page without text whose only field is an empty box
    path = tmp_path / "form.pdf"
    path.write_bytes(form_pdf([BOX + "/FT /Btn /AS /Off"], DRAWING))
    # WHEN it is converted, THEN it is refused like the page without the field
    with pytest.raises(BrewdocError, match="no text layer: 1 of 1 pages"):
        pdf._render_pdf(path)


def test_value_on_a_drawing_keeps_the_notice_about_missing_text(tmp_path):
    # GIVEN a page without text and one filled field
    path = tmp_path / "form.pdf"
    path.write_bytes(form_pdf([BOX + "/FT /Tx /V (7)"], DRAWING))
    # WHEN it is converted
    markdown = pdf._render_pdf(path)[0]
    # THEN the value is printed, and the drawing is still reported
    assert (selfcheck.chapter_lines(markdown, "Page 1"), markdown.count("Page 1: no extractable text; vector drawing content present")) == (
        ["7"], 1), "value and notice"


def test_ascii_output_writes_boxes_in_brackets(tmp_path):
    # GIVEN a ticked and an empty box
    path = tmp_path / "form.pdf"
    path.write_bytes(form_pdf(["/Rect [60 698 70 708] /FT /Btn /AS /Off", "/Rect [286 698 296 708] /FT /Btn /AS /On"]))
    # WHEN the ASCII reader converts them
    markdown = pdf.render_pdf(path)[0]
    # THEN both signs keep their meaning
    assert selfcheck.chapter_lines(markdown, "Page 1") == ["[ ] Name [x] Date", "End of the form"], "ASCII signs"


@pytest.mark.parametrize("count,notices", [(3000, 0), (3001, 1)], ids=["at-the-limit", "above-the-limit"])
def test_more_fields_than_the_limit_are_named(tmp_path, count, notices):
    # GIVEN a page with thousands of boxes
    path = tmp_path / "form.pdf"
    path.write_bytes(form_pdf(["/Rect [%d %d %d %d] /FT /Btn /AS /Off" % (x, y, x + 6, y + 6) for x, y in
                               ((10 + 9 * (at % 60), 10 + 11 * (at // 60)) for at in range(count))], text_op(72, 780, "Boxes")))
    # WHEN it is converted
    markdown = pdf._render_pdf(path)[0]
    # THEN the limit prints the first ones and a notice for the rest
    assert (markdown.count("\u2610"), markdown.count("some values are missing")) == (3000, notices), "boxes and notices"
