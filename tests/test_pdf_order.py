"""Reading order of PDF pages: columns, rows, running heads and turned text."""

import re
from collections import Counter

from brewdoc._vendor import pdfplumber
import pytest

from brewdoc import _pdf_columns, _pdf_layout, common, selfcheck, service
from test_inspect_pdf import _pdf
from test_pdf_regressions import printed

LEFT = ["The council opened on 7 June and heard", "two letters about the old harbour.", "The first letter lists the price of",
        "timber and paint for the summer.", "The other one thanks 9 sailors."]
RIGHT = ["Visitors wanted a longer market day", "beside the bridge in the lower town.", "The clerk offered a reply before",
         "the first of July and left the room", "at 18.45 after a short debate."]
JOINED_LEFT = [" ".join(LEFT[:2]), *LEFT[2:]]
JOINED_RIGHT = [" ".join(RIGHT[:3]), *RIGHT[3:]]
FIGURES = [["Harbour", "2024", "2025", "Growth"], ["Alder", "2,310", "2,415", "4.5%"], ["Birch", "640", "702", "9.7%"],
           ["Old mill", "1,125", "1,080", "-4.0%"], ["Cedar", "415", "530", "27.7%"], ["All", "4,490", "4,727", "5.3%"]]
DETAILS = [["Vessel", "Grey heron"], ["Home port", "Upper quay"], ["Owner", "Family Alder"], ["Built in", "Lower yard"],
           ["Crew", "Four sailors"]]


def rows(lines, places):
    """Draw lines from top to bottom, and each one from left to right."""
    return "".join(selfcheck._text_op(x, 700 - 15 * row, text) for row, line in enumerate(lines) for x, text in zip(places, line))


@pytest.mark.parametrize(("lines", "places", "expected"), [
    pytest.param(FIGURES, (60, 230, 330, 430), [" ".join(line) for line in FIGURES], id="table-without-rules"),
    pytest.param(DETAILS, (60, 300), [" ".join(line) for line in DETAILS], id="labels-and-values"),
    pytest.param(list(zip(LEFT, RIGHT)), (60, 300), [*JOINED_LEFT, *JOINED_RIGHT], id="columns-of-prose"),
    pytest.param(list(zip(LEFT, RIGHT)), (60, 262), [*JOINED_LEFT, *JOINED_RIGHT], id="close-columns-of-prose"),
])
def test_level_lines_are_columns_only_when_sentences_run_on(tmp_path, lines, places, expected):
    # GIVEN level lines on both sides of a gap, drawn row by row
    path = tmp_path / "level.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([rows(lines, places)]))
    # WHEN the page is converted
    code, _receipt, markdown = service.run(path)
    # THEN prose reads column by column, and a value stays on the line of its label
    assert (code, selfcheck.chapter_lines(markdown, "Page 1")) == (0, expected), "a value without its label has no meaning"


FORM = [["1", "Wages and tips", ". . . . . . .", "1"], ["2", "Tax withheld from the wages above", ". . .", "2"],
        ["3", "Total of both lines", ". . . . .", "3"], ["4", "Balance due", ". . . . . . .", "4"]]


def test_line_numbers_and_leaders_stay_on_the_row_of_their_label(tmp_path):
    # GIVEN form rows whose dots lead from a label to the line number of the amount box
    path = tmp_path / "form.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([rows(FORM, (60, 90, 270, 340))]))
    # WHEN the page is converted
    code, _receipt, markdown = service.run(path)
    # THEN no number leaves its row
    lines = [line.split() for line in selfcheck.chapter_lines(markdown, "Page 1") if line != "```"]
    assert (code, lines) == (0, [" ".join(row).split() for row in FORM]), "a torn row puts a number beside the wrong label"


def test_titles_of_two_lines_stay_with_the_row_of_numbers_below(tmp_path):
    # GIVEN two titles of two lines each, set directly on a row of years
    page = rows([["Average yearly", "Payments sent"], ["Growth", "in the year"], ["2004-2009 2009-2014", "2020"]], (60, 330))
    path = tmp_path / "titles.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([page]))
    # WHEN the page is converted
    code, receipt, _markdown = service.run(path)
    # THEN the titles are no columns of prose
    assert (code, receipt["columns_split"]) == (0, 0), "titles must stay with the table that they name"


def test_values_drawn_out_of_order_stay_beside_their_labels(tmp_path):
    # GIVEN two labels and two numbers on one line, drawn neither from left to right nor over each other
    text = selfcheck._text_op
    line = text(300, 500, "Customer") + text(120, 500, "30064443") + text(400, 500, "47774") + text(60, 500, "Invoice")
    path = tmp_path / "pairs.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([line]))
    # WHEN the page is converted
    code, _receipt, markdown = service.run(path)
    # THEN every number follows its own label
    assert (code, selfcheck.chapter_lines(markdown, "Page 1")) == (0, ["Invoice 30064443 Customer 47774"]), (
        "a gap inside a run is no text printed over another text")


@pytest.mark.parametrize(("feet", "kept", "dropped"), [
    pytest.param(["1", "2", "3"], [], (0, 3), id="page-numbers"),
    pytest.param(["950126", "71", "8"], ["950126", "71", "8"], (0, 0), id="unrelated-numbers"),
    pytest.param(["Invoice No. 1001", "Invoice No. 1002", "Invoice No. 1003"],
                 ["Invoice No. 1001", "Invoice No. 1002", "Invoice No. 1003"], (0, 0), id="numbered-documents"),
    pytest.param(["Harbour report"] * 3, ["Harbour report"], (2, 0), id="head-kept-once"),
])
def test_only_margin_lines_that_repeat_or_count_pages_are_dropped(tmp_path, feet, kept, dropped):
    # GIVEN three pages with one margin line each, and values in the text that look like page numbers
    path = tmp_path / "feet.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([
        selfcheck._text_op(60, 500, "Open incidents:") + selfcheck._text_op(60, 400, str(number))
        + selfcheck._text_op(300, 20, foot) for number, foot in enumerate(feet, 1)]))
    # WHEN the file is converted
    code, receipt, markdown = service.run(path)
    # THEN the values stay, and the receipt counts every dropped line
    lines = [line for number in (1, 2, 3) for line in selfcheck.chapter_lines(markdown, "Page %d" % number)]
    assert (code, Counter(lines), (receipt["dropped"]["running_heads"], receipt["dropped"]["page_numbers"])) == (
        0, Counter(["Open incidents:"] * 3 + ["1", "2", "3"] + kept), dropped), "a value must not go with the page number"


PAIRS = [("Invoice date", "12 March 2026"), ("Customer number", "4711"), ("Pay by", "12/31")]


@pytest.mark.parametrize(("pages", "expected", "dropped"), [
    pytest.param([PAIRS], [[" ".join(pair) for pair in PAIRS]], (0, 0), id="one-page"),
    pytest.param([[("Unit", "(%)")]] * 3, [["Unit (%)"]] * 3, (0, 0), id="unit-on-every-page"),
    pytest.param([[("Total", str(number))] for number in (101, 102, 103)],
                 [["Total 101"], ["Total 102"], ["Total 103"]], (0, 0), id="values-that-grow-with-the-page"),
    pytest.param([[("3", "Harbour report")], [("4", "Harbour report")], [("5", "Harbour report")]],
                 [["Harbour report"], [], []], (2, 3), id="page-number-before-the-head"),
    pytest.param([[("Harbour report", "%d / 12" % number)] for number in (1, 2, 3)],
                 [["Harbour report"], [], []], (2, 3), id="page-number-behind-the-head"),
])
def test_value_in_the_margin_stays_on_the_line_of_its_label(tmp_path, pages, expected, dropped):
    # GIVEN pairs of texts on common lines at the top of every page
    path = tmp_path / "margin.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([
        "".join(selfcheck._text_op(x, 770 - 13 * row, text) for row, pair in enumerate(pairs) for x, text in zip((72, 300), pair))
        + selfcheck._text_op(72, 500, "Body") for pairs in pages]))
    # WHEN the file is converted
    code, receipt, markdown = service.run(path)
    # THEN a value is never taken for a page number or a repeated head
    assert (code, [selfcheck.chapter_lines(markdown, "Page %d" % number) for number in range(1, len(pages) + 1)],
            (receipt["dropped"]["running_heads"], receipt["dropped"]["page_numbers"])) == (
        0, [[*lines, "Body"] for lines in expected], dropped), "a lost value is an error, a repeated head only noise"


def boxes_of(*texts):
    """Boxes from (x, top, text) with glyphs 5 points wide, in the order in which the file draws them."""
    glyphs = [{"text": sign, "x0": x + 5 * at, "x1": x + 5 * at + 5, "top": top, "bottom": top + 10, "size": 10,
               "matrix": (1, 0, 0, 1, x + 5 * at, 700 - top), "fontname": "F1", "upright": True}
              for x, top, text in texts for at, sign in enumerate(text)]
    for index, glyph in enumerate(glyphs):
        glyph["_source_index"] = index
    return _pdf_columns.page_boxes(glyphs)


def test_amounts_of_a_chart_are_no_column_of_their_own():
    # GIVEN labels and their amounts four points lower, each side drawn as a whole
    labels = ["Corporation taxes", "Excise taxes levied", "Customs duties paid", "Other small receipts"]
    boxes = boxes_of(*((60, 20 * row, text) for row, text in enumerate(labels)),
                     *((300, 20 * row + 4, "$%d Billion" % (109 - row)) for row in range(4)))
    # WHEN the page is ordered
    leaves, cuts = _pdf_columns.reading_order(boxes, 10)
    # THEN labels and amounts stay in one region
    assert (leaves, cuts) == ([boxes], 0), "an amount without its label has no meaning"


def test_amounts_drawn_under_their_common_title_are_no_column():
    # GIVEN short labels beside amounts under a title of their own, each side drawn as a whole
    labels = ["Customs", "Excise", "Others", "Estates"]
    boxes = boxes_of(*((60, 20 * row, text) for row, text in enumerate(labels)),
                     (300, 0, "Total receipts"), *((300, 20 * row + 4, "$%d Billion" % (77 - row)) for row in range(1, 4)))
    # WHEN the page is ordered
    leaves, cuts = _pdf_columns.reading_order(boxes, 10)
    # THEN labels and amounts stay in one region
    assert (leaves, cuts) == ([boxes], 0), "a title above the amounts makes them no text"


@pytest.mark.parametrize(("step", "charts"), [(12, 1), (2.5, 0)], ids=["legend-lines", "chained-lines"])
def test_chart_is_laid_out_only_while_its_lines_stay_apart(step, charts):
    # GIVEN a vertical axis and a legend whose lines stand apart or run into each other over several steps
    boxes = boxes_of(*((60, 40 * row, str(40 - 10 * row)) for row in range(5)),
                     *((x, 30 + step * at, "legend") for at, x in enumerate((200, 260, 200))))
    # WHEN charts are looked for
    found = [box for box in _pdf_columns.charts(boxes, 10) if box.item is not None]
    # THEN only a chart whose lines stay apart is laid out as a block
    assert len(found) == charts, "lines closer than three points would print letter over letter"


@pytest.mark.parametrize(("shifts", "charts"), [
    pytest.param((0, 0, 0, 0, 0), 0, id="label-for-every-number"),
    pytest.param((None, 0, 0, 0, None), 0, id="labels-for-most-numbers"),
    pytest.param((0, 0, None, None, None), 1, id="labels-for-two-numbers"),
    pytest.param((-2.2, -1.6, 2, -0.8, 1), 1, id="table-beside-the-axis"),
])
def test_numbers_behind_labels_of_their_line_are_a_list_and_no_axis(shifts, charts):
    # GIVEN numbers in equal steps with codes behind them, and texts before them at the same or at other heights
    boxes = boxes_of(*((60, 40 * row + shift, "Team number %d" % row) for row, shift in enumerate(shifts) if shift is not None),
                     *((300, 40 * row, str(90 - 10 * row)) for row in range(5)), *((400, 40 * row, "A%d" % row) for row in range(5)))
    # WHEN charts are looked for
    found = [box for box in _pdf_columns.charts(boxes, 10) if box.item is not None]
    # THEN a list keeps its labels, and an axis with a table beside it stays a chart
    assert len(found) == charts, "a number without its label has no meaning"


@pytest.mark.parametrize(("count", "below", "charts"), [
    pytest.param(5, [], 0, id="columns-of-a-table"),
    pytest.param(5, [(60, "Total"), (300, "350")], 0, id="total-below-the-columns"),
    pytest.param(5, [(120, "North"), (200, "South")], 1, id="labels-of-a-horizontal-axis"),
    pytest.param(4, [(120, "North"), (200, "South")], 1, id="second-axis-ends-higher"),
])
def test_two_level_axes_are_a_chart_only_above_a_horizontal_axis(count, below, charts):
    # GIVEN two columns of numbers that fall in equal steps on the same lines, and texts under them
    boxes = boxes_of(*((x, 20 * row, str(first - step * row)) for x, first, step, rows in ((60, 2024, 2, 5), (300, 90, 10, count)) for row in range(rows)),
                     *((x, 100, text) for x, text in below))
    # WHEN charts are looked for
    found = [box for box in _pdf_columns.charts(boxes, 10) if box.item is not None]
    # THEN years stay beside their amounts, and a chart with two axes stays a chart
    assert len(found) == charts, "a table must not lose its rows to a chart with two axes"


@pytest.mark.parametrize("labels", [
    pytest.param(("Alder team", "Birch team", "Cedar team", "Willow team", "Aspen team"), id="names"),
    pytest.param(("2020", "2021", "2022", "2023", "2024"), id="rising-years"),
    pytest.param(("2024", "2023", "2022", "2021", "2020"), id="falling-years"),
    pytest.param(("2024", "2022", "2020", "2018", "2016"), id="every-second-year"),
    pytest.param(("01.03.2024", "02.03.2024", "03.03.2024", "04.03.2024", "05.03.2024"), id="dates"),
    pytest.param(("18-25", "26-35", "36-50", "51-65", "66-99"), id="ranges"),
])
def test_ranking_prints_every_number_beside_its_label(tmp_path, labels):
    # GIVEN a list without rules whose numbers fall in equal steps
    lines = [[label, *rest] for label, rest in zip(labels, (("90", "A"), ("80", "B"), ("70", "C"), ("60", "D"), ("50", "F")), strict=True)]
    path = tmp_path / "ranking.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([rows(lines, (72, 250, 330))]))
    # WHEN the page is converted
    code, _receipt, markdown = service.run(path)
    # THEN each line holds its label and both values
    printed_lines = [" ".join(line.split()) for line in selfcheck.chapter_lines(markdown, "Page 1") if line != "```"]
    assert (code, printed_lines) == (0, [" ".join(line) for line in lines]), "a list must not lose its labels to a chart"


def test_dense_page_is_ordered_with_bounded_work(monkeypatch):
    # GIVEN a page of numbers in many columns, whose rows are joined column by column
    boxes = boxes_of(*((30 + 60 * column, 12 * row, "%d.%d" % (row + 10, column)) for row in range(30) for column in range(8)))
    passes, strips = [], _pdf_columns._strips
    monkeypatch.setattr(_pdf_columns, "_strips", lambda region, *rest: passes.append(len(region)) or strips(region, *rest))
    # WHEN the page is ordered, then ordered again with a work limit below its size
    first = _pdf_columns.reading_order(boxes, 10)
    count = len(passes)
    monkeypatch.setattr(_pdf_columns, "MAX_WORK", len(boxes) - 1)
    second = _pdf_columns.reading_order(boxes, 10)
    # THEN all columns join in one step, and above the limit the lines stay as printed
    assert (count, first, second) == (2, ([boxes], 0), ([boxes], None)), "work must not grow with every joined column"


class Edge(float):
    """The right edge of a box, which counts how often a strip is compared with it."""
    seen = 0

    def __le__(self, other):
        Edge.seen += 1
        return float(self) <= other


def test_open_strips_count_as_work(monkeypatch):
    # GIVEN 200 letters on a diagonal, where every gap stays open as a strip down to the end of the page
    boxes = boxes_of(*((10 * at, 12 * at, "a") for at in range(200)))
    for box in boxes:
        box.x1 = Edge(box.x1)
    monkeypatch.setattr(Edge, "seen", 0)
    monkeypatch.setattr(_pdf_columns, "MAX_WORK", 1000)
    # WHEN the page is ordered with a limit that one look at each letter does not reach
    ordered = _pdf_columns.reading_order(boxes, 10)
    # THEN the comparisons end at the limit and the lines stay as printed
    assert (Edge.seen, ordered) == (3249, ([boxes], None)), "strips that stay open must not cost more than the limit"


def test_sideways_page_reads_like_an_upright_page(tmp_path):
    # GIVEN three lines that run from the bottom to the top of the page
    page = "".join("BT /F1 10 Tf 0 1 -1 0 %d 100 Tm (%s) Tj ET\n" % (100 + 15 * at, line) for at, line in enumerate(LEFT[:3]))
    path = tmp_path / "sideways.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([page]))
    # WHEN the page is converted
    code, receipt, markdown = service.run(path)
    # THEN the lines keep their order and nothing is reported as left out
    assert (code, selfcheck.chapter_lines(markdown, "Page 1"), [n for n in receipt["not_carried"] if n.startswith("Page")]) == (
        0, JOINED_LEFT[:2], []), "a page set sideways must not come out empty"


def low_font_pdf(commands):
    """A page whose font F2 places the boxes of its glyphs 15 pt below the baseline at 10 pt."""
    objects = {int(number): body for number, body in
               re.findall(rb"(?ms)^(\d+) 0 obj\n(.*?)\nendobj\n", selfcheck.synthetic_pdf([commands]))}
    objects[3] = objects[3].replace(b"/F1 5 0 R", b"/F1 5 0 R /F2 6 0 R")
    objects[6] = (b"<< /Type /Font /Subtype /Type1 /BaseFont /Low /FirstChar 0 /LastChar 255 /Widths [" + b"500 " * 256
                  + b"] /Encoding /WinAnsiEncoding /FontDescriptor << /Type /FontDescriptor /FontName /Low /Flags 32 /FontBBox [0 0 500 700] "
                  b"/ItalicAngle 0 /Ascent 700 /Descent -1500 /CapHeight 700 /StemV 80 >> >>")
    return _pdf(objects)


def paragraph(cap, size, x, beside, below):
    """A first letter `size` high whose foot stands on the last of the lines `beside` it, then the lines `below`."""
    foot = 700 - 12 * (len(beside) - 1)
    lines = [selfcheck._text_op(x, 700 - 12 * at, text) for at, text in enumerate(beside)]
    lines += [selfcheck._text_op(72, foot - 12 - 12 * at, text) for at, text in enumerate(below)]
    return selfcheck._text_op(72, foot, cap, size) + "".join(lines)


BELOW = ["and the office reads every one of them again before the end of the next year,", "as the law asks."]


@pytest.mark.parametrize("commands,expected", [
    pytest.param(paragraph("T", 28, 91, ["his report names the stores that were open in the north of the country at noon", "in March, in April and in the first days of the warm and dry month of May,"], BELOW),
                 ["This report names the stores that were open in the north of the country at noon in March, in April and in the first days of the warm and dry month of May, "
                  + " ".join(BELOW)], id="letter-over-two-lines"),
    pytest.param(paragraph("T", 43, 101, ["his report names the stores that were open in the north of the", "country in March, in April and in the first days of the warm month",
                                          "of May, when the river was low and the bridges were open to all,"], BELOW),
                 ["This report names the stores that were open in the north of the country in March, in April and in the first days of the warm month "
                  "of May, when the river was low and the bridges were open to all, " + " ".join(BELOW)], id="letter-over-three-lines"),
    pytest.param(paragraph("A ", 28, 93, ["report names the stores that were open in the north of the country at noon", "in March, in April and in the first days of the warm and dry month of May,"], BELOW),
                 ["A report names the stores that were open in the north of the country at noon in March, in April and in the first days of the warm and dry month of May, "
                  + " ".join(BELOW)], id="letter-that-is-a-word"),
    pytest.param(paragraph("B", 28, 96, ["name of the owner and of the person who lives in the house", "city and number of the street"], []),
                 ["B city and number of the street", "name of the owner and of the person who lives in the house"], id="label-of-a-field"),
    pytest.param("".join(selfcheck._text_op(72, 700 - 24 * at, "\\267") + "".join(
        "BT /F2 10 Tf 1 0 0 1 90 %d Tm (%s) Tj ET\n" % (700 - 24 * at - 12 * below, text) for below, text in enumerate(item)) for at, item in enumerate([
            ("Hold the tube with two hands and place one or both of your elbows on", "the bench to steady it."),
            ("Press the air out of the tube before you fill it. If a bubble forms a", "cap, the water flows out."),
            ("Close the tube and write down the hour and the number of the shelf in", "the red book.")])),
                 ["- Hold the tube with two hands and place one or both of your elbows on the bench to steady it.",
                  "- Press the air out of the tube before you fill it. If a bubble forms a cap, the water flows out.",
                  "- Close the tube and write down the hour and the number of the shelf in the red book."], id="bullet-above-the-boxes-of-its-line"),
])
def test_lines_of_a_paragraph_keep_their_printed_order(tmp_path, commands, expected):
    # GIVEN lines beside a letter several lines high, or beside a bullet whose box stands above theirs
    path = tmp_path / "paragraph.pdf"
    path.write_bytes(low_font_pdf(commands))
    # WHEN the page is converted
    code, _receipt, markdown = service.run(path)
    # THEN a first letter opens its word and its line stands first; a label further away joins no word, but still leads its foot line
    assert (code, selfcheck.chapter_lines(markdown, "Page 1")) == (0, expected), "a line changed its place"


@pytest.mark.parametrize("lines", [list(zip(LEFT, RIGHT)), FIGURES, FORM], ids=["prose", "figures", "form"])
def test_every_glyph_stands_in_the_text_once(tmp_path, lines):
    # GIVEN a page that is read by column or by row
    path = tmp_path / "glyphs.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([rows(lines, (60, 262, 380, 480))]))
    # WHEN the page is rendered
    with pdfplumber.open(path) as document:
        page = document.pages[0]
        source = Counter(char["text"] for char in page.chars if not char["text"].isspace())
        blocks, _margins = _pdf_layout.render_page(page, common.new_tally(), preserve_unicode=True)
    # THEN the count of every sign equals the source
    parts = [cell for _kind, data in printed(blocks) for row in data if row != "```" for cell in ([row] if isinstance(row, str) else row)]
    assert Counter(sign for part in parts for sign in part if not sign.isspace()) == source, "a glyph is lost or doubled"


def test_page_with_too_many_runs_keeps_its_printed_order(monkeypatch):
    # GIVEN two clear columns and a work limit below their number of runs
    glyphs = [{"text": "word"[at], "x0": x + 6 * at, "x1": x + 6 * at + 5, "top": top, "bottom": top + 10, "size": 10,
               "matrix": (1, 0, 0, 1, x + 6 * at, 700 - top), "fontname": "F1", "upright": True, "_source_index": at}
              for top in range(0, 120, 12) for x in (60, 300) for at in range(4)]
    for index, glyph in enumerate(glyphs):
        glyph["_source_index"] = index
    boxes = _pdf_columns.page_boxes(glyphs)
    monkeypatch.setattr(_pdf_columns, "MAX_BOXES", len(boxes) - 1)
    # WHEN the page is ordered
    leaves, cuts = _pdf_columns.reading_order(boxes, 10)
    # THEN no step runs whose work grows faster than the page
    assert (leaves, cuts) == ([boxes], None), "a page above the limit keeps the order of its lines"


def test_page_above_the_work_limit_is_named_in_the_receipt(tmp_path, monkeypatch):
    # GIVEN two columns on a page with more pieces of text than the limit allows
    path = tmp_path / "limit.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([rows(list(zip(LEFT, RIGHT)), (60, 300))]))
    monkeypatch.setattr(_pdf_columns, "MAX_BOXES", 5)
    # WHEN the page is converted
    code, receipt, markdown = service.run(path)
    # THEN its lines print across the page, and the receipt says so
    assert (code, selfcheck.chapter_lines(markdown, "Page 1")[0].split() == [*LEFT[0].split(), *RIGHT[0].split()],
            [note for note in receipt["not_carried"] if note.startswith("Page")]) == (
        0, True, ["Page 1: too many pieces of text to look for columns; its lines are read across the page."]), (
        "a reader must learn that columns may be mixed")


def test_rendered_page_leaves_no_copies_of_its_glyphs(tmp_path, monkeypatch):
    # GIVEN a page with a text layer, whose working copies are recorded
    path = tmp_path / "copies.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([rows(FIGURES, (60, 230, 330, 430))]))
    copies, structural = [], _pdf_layout._structural_page
    monkeypatch.setattr(_pdf_layout, "_structural_page", lambda page: copies.append(structural(page)) or copies[-1])
    # WHEN the page is rendered
    with pdfplumber.open(path) as document:
        page = document.pages[0]
        count = len(page.chars)
        _pdf_layout.render_page(page, common.new_tally(), preserve_unicode=True)
        # THEN the copies are empty and the page itself is untouched
        held = [["_objects" in vars(part) for part in (copy, copy.parent_page)] for copy in copies]
        assert (held, "_objects" in vars(page), len(page.chars)) == ([[False, False]], True, count), (
            "each copy holds itself, so its glyphs would wait for the garbage collector")
