"""Edges, joints, padding and header rows of ruled PDF tables, and the work limits of their search."""

from brewdoc._vendor import pdfplumber
import pytest

from test_pdf_cells import grid, line
from test_pdf_regressions import rule, source_lines, with_font

from brewdoc import _pdf_layout, _pdf_tables, selfcheck, service

BOLD = b"/Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold"
XS, YS = (60, 160, 260, 360), (700, 680, 660, 640)
PRICES = (("Beans", "2.50", "3.10"), ("Rice", "1.20", "1.35"), ("Salt", "0.40", "0.45"))


def page_rows(tmp_path, drawing, *, bold=False):
    """Render one synthetic page to (exit code, table count, body lines)."""
    path = tmp_path / "page.pdf"
    data = selfcheck.synthetic_pdf([drawing])
    path.write_bytes(with_font(data, BOLD) if bold else data)
    code, receipt, markdown = service.run(path)
    return path, (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1"))


def body(rows, top=685, xs=XS, step=20):
    return "".join(line(top - step * i, *((x + 6, value) for x, value in zip(xs, row) if value)) for i, row in enumerate(rows))


def segments(xs, ys):
    """Horizontal rules drawn as one touching piece per column, without vertical rules."""
    return "".join(rule(a, y, b - a) for y in ys for a, b in zip(xs, xs[1:]))


def test_joints_of_touching_rule_pieces_are_the_columns_of_a_table(tmp_path):
    # GIVEN rules drawn piece by piece whose joints are the only column marks
    rows = [("Goods", "Old", "New"), *PRICES]
    path, result = page_rows(tmp_path, segments(XS, (700, 680, 620)) + body(rows))
    assert source_lines(path) == [" ".join(row) for row in rows], "the source holds one header and three records"
    # WHEN the page is rendered THEN every joint is a column edge
    assert result == (0, 1, ["| Goods | Old | New |", "| --- | --- | --- |",
                             *("| %s |" % " | ".join(row) for row in PRICES)]), "joints must give three columns"


def test_header_wider_than_the_open_column_below_it_keeps_all_its_letters(tmp_path):
    # GIVEN an outer column without an outer rule whose header text is wider than its values
    drawing = "".join(rule(160, y, 200) for y in (700, 670)) + "".join(rule(x, 610, 0.5, 90) for x in (160, 260, 360))
    drawing += line(688, (366, "Change since the")) + line(676, (166, "Old"), (266, "New"), (366, "last report"))
    drawing += "".join(line(y, (100, a), (166, b), (266, c), (380, d)) for y, a, b, c, d in (
        (655, "Beans", "2.50", "3.10", "0.60"), (635, "Rice", "1.20", "1.35", "0.15"), (617, "Salt", "0.40", "0.45", "0.05")))
    path, (code, tables, lines) = page_rows(tmp_path, drawing)
    assert source_lines(path)[:2] == ["Change since the", "Old New last report"], "the header takes two lines"
    # WHEN the page is rendered THEN the outer edge stands beside the header and not inside it
    assert (code, tables, [row for row in lines if "Change" in row or "Beans" in row]) == (
        0, 1, ["|  | Old | New | Change since the last report |", "| Beans | 2.50 | 3.10 | 0.60 |"]), "no letter may leave the header"


def test_narrow_empty_strip_beside_a_cell_is_padding(tmp_path):
    # GIVEN a grid whose second divider is drawn twice, six points apart
    path, result = page_rows(tmp_path, grid((60, 160, 166, 260, 360), YS)
                             + body([("Goods", "Old", "New"), *PRICES[:2]], xs=(60, 166, 260)))
    assert source_lines(path)[0] == "Goods Old New", "the strip between the dividers is empty"
    # WHEN the page is rendered THEN the strip is no column
    assert result == (0, 1, ["| Goods | Old | New |", "| --- | --- | --- |", "| Beans | 2.50 | 3.10 |",
                             "| Rice | 1.20 | 1.35 |"]), "padding must join its neighbour"


@pytest.mark.parametrize(("before", "bold", "head", "header"), [
    pytest.param("", False, PRICES[0], ["|  |  |  |", "| --- | --- | --- |", "| Beans | 2.50 | 3.10 |"], id="record-first"),
    pytest.param("", True, PRICES[0], ["| Beans | 2.50 | 3.10 |", "| --- | --- | --- |"], id="bold-first-row"),
    pytest.param("q .8 g 60 680 300 20 re f Q\n", False, PRICES[0], ["| Beans | 2.50 | 3.10 |", "| --- | --- | --- |"], id="shaded-first-row"),
    pytest.param("", False, ("Goods", "2024", "2025"), ["| Goods | 2024 | 2025 |", "| --- | --- | --- |"], id="years-are-no-amounts"),
    pytest.param("", False, ("", "7.50", "8.50"), ["|  | 7.50 | 8.50 |", "| --- | --- | --- |"], id="empty-first-cell"),
])
def test_first_record_never_becomes_the_header_of_the_records_below(tmp_path, before, bold, head, header):
    # GIVEN a closed grid whose first row may be a record, a marked header or a row of titles
    first = body([head])
    drawing = before + grid(XS, YS) + (first.replace("/F1", "/F2") if bold else first) + body(PRICES[1:], top=665)
    path, result = page_rows(tmp_path, drawing, bold=bold)
    assert source_lines(path)[0] == " ".join(filter(None, head)), "the first row is printed as given"
    # WHEN the page is rendered THEN only a first record gets an empty header row above it
    assert result == (0, 1, [*header, "| Rice | 1.20 | 1.35 |", "| Salt | 0.40 | 0.45 |"]), "a value may not head other values"


@pytest.mark.parametrize(("drawing", "lines"), [
    pytest.param(grid(XS, YS) + line(685, (66, "Only a title"), (166, "beside it")), ["Only a title beside it"], id="empty-frame"),
    pytest.param(segments((60, 160, 243, 360), (700, 680, 640))
                 + body([("Measure", "Last year"), ("Births", "1 080"), ("Deaths", "1 064")], xs=(60, 228)),
                 ["Measure Last year", "Births 1 080", "Deaths 1 064"], id="edge-inside-a-number"),
])
def test_grid_that_proves_no_columns_stays_text(tmp_path, drawing, lines):
    # GIVEN rules that hold no table or that would cut a number set with a space
    path, (code, tables, rendered) = page_rows(tmp_path, drawing)
    assert source_lines(path) == lines, "the page prints whole numbers"
    # WHEN the page is rendered THEN its text stays text
    assert (code, tables, [" ".join(row.split()) for row in rendered if row != "```"]) == (0, 0, lines), "no edge may be guessed"


@pytest.mark.parametrize(("limit", "notice"), [
    ("MAX_RULES", "Page 1: more than 5 rules; ruled tables stay text."),
    ("MAX_SEGMENTS", "Page 1: more than 5 touching pieces of rules; their tables stay text."),
])
def test_page_above_a_work_limit_names_it_and_keeps_its_text(tmp_path, monkeypatch, limit, notice):
    # GIVEN a page of touching rule pieces and a limit that it exceeds
    rows = [("Goods", "Old", "New"), *PRICES]
    path, (_, tables, _) = page_rows(tmp_path, segments(XS, (700, 680, 620)) + body(rows))
    assert tables == 1, "below the limit the pieces are a table"
    # WHEN its tables are searched above the limit
    monkeypatch.setattr(_pdf_tables, limit, 5)
    found = []
    with pdfplumber.open(path) as document:
        tables = _pdf_tables.components(document.pages[0], found)
    # THEN no table is guessed and the notice names the page and the limit
    assert (tables, found) == ([], [notice]), "a skipped search must be named"


class Rule(dict):
    """A rule that counts how often a step reads it."""

    reads = 0

    def __getitem__(self, key):
        Rule.reads += 1
        return super().__getitem__(key)


def stair(steps):
    """Two closed cells per step, each step one cell lower and further right, as (cells, rules)."""
    cells = [(20.0 * col, 20.0 * row, 20.0 * col + 20, 20.0 * row + 20) for row in range(steps) for col in (row, row + 1)]
    rules = [Rule(orientation=way, x0=a, x1=b, top=c, bottom=d) for left, top, right, bottom in cells for way, a, b, c, d in (
        ("h", left, right, top, top), ("h", left, right, bottom, bottom), ("v", left, left, top, bottom), ("v", right, right, top, bottom))]
    return cells, rules


@pytest.mark.parametrize(("limit", "done"), [(1560, True), (1559, False)])
def test_open_places_of_a_grid_cost_a_bounded_number_of_steps(monkeypatch, limit, done):
    # GIVEN 40 steps of closed cells that leave 1,560 of 1,640 places open, drawn with 320 rules
    cells, rules = stair(40)
    before = list(cells)
    monkeypatch.setattr(_pdf_tables, "MAX_OPEN", limit)
    drawn = _pdf_tables._drawn(rules)
    # WHEN the grid is completed
    monkeypatch.setattr(Rule, "reads", 0)
    result = _pdf_tables._complete(cells, drawn, [], [], [])
    # THEN each place reads up to four numbers of the rules beside it, not all 320 rules, and above the limit no cell changes
    assert (result, cells, Rule.reads < 1560 * 4) == (done, before, True), "work must follow the places, not places times rules"


@pytest.mark.parametrize(("limit", "done", "kept"), [(20_000, True, (0, 1, 3, 4, 5)), (0, False, (0, 1, 2, 3, 4, 5))])
def test_grid_above_the_limit_gets_back_the_cell_that_a_taller_header_replaces(monkeypatch, limit, done, kept):
    # GIVEN six closed cells, dividers that rise above them and no rule above the third cell
    cells = [(x, y, x + 20.0, y + 20.0) for y in (40.0, 60.0) for x in (20.0, 40.0, 60.0)]
    before = list(cells)
    rules = [dict(orientation="v", x0=x, x1=x, top=20.0, bottom=80.0) for x in (20.0, 40.0, 60.0, 80.0)]
    rules += [dict(orientation="h", x0=20.0, x1=stop, top=y, bottom=y) for y, stop in ((40.0, 60.0), (60.0, 80.0), (80.0, 80.0))]
    monkeypatch.setattr(_pdf_tables, "MAX_OPEN", limit)
    # WHEN the grid is completed without text in the open places
    result = _pdf_tables._complete(cells, _pdf_tables._drawn(rules), [], [], [])
    # THEN the replaced cell is gone only when the step ran to its end
    assert (result, cells) == (done, [before[at] for at in kept]), "a stopped step may not lose a cell"


def test_open_places_above_the_limit_leave_the_closed_cells_and_a_notice(tmp_path, monkeypatch):
    # GIVEN a closed grid whose header stands between dividers that rise above it
    risen = "".join(rule(x, 680, 0.5, 20) for x in XS) + line(685, (66, "Goods"), (166, "Old"), (266, "New"))
    path, result = page_rows(tmp_path, risen + grid(XS, (680, 660, 640, 620)) + body(PRICES, top=665))
    rows = ["| %s |" % " | ".join(row) for row in PRICES]
    assert result == (0, 1, ["| Goods | Old | New |", "| --- | --- | --- |", *rows]), "below the limit the header belongs to the table"
    # WHEN the grid has more open places than the limit
    monkeypatch.setattr(_pdf_tables, "MAX_OPEN", 2)
    code, receipt, markdown = service.run(path)
    # THEN the header stays text, the closed cells stay a table and the notice names page and limit
    notice = "Page 1: more than 2 open places in the lines of a table; text outside its closed cells stays text."
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1"), notice in markdown) == (
        0, 1, ["Goods Old New", "|  |  |  |", "| --- | --- | --- |", *rows], True), "a limited step must keep the text and say so"


def test_rules_of_a_page_are_joined_once_for_all_its_tables(tmp_path, monkeypatch):
    # GIVEN a page with six small closed grids
    calls, joined = [], _pdf_tables._joined
    monkeypatch.setattr(_pdf_tables, "_joined", lambda edges, *keys: calls.append(keys) or joined(edges, *keys))
    small = "".join(grid(XS, (top, top - 20, top - 40)) + body(PRICES[:2], top=top - 15) for top in range(740, 140, -100))
    # WHEN the page is rendered
    _, (code, tables, _) = page_rows(tmp_path, small)
    # THEN its rules are joined once per direction, not once per table
    assert (code, tables, calls) == (0, 6, [("top", "x0", "x1"), ()]), "the work per table may not grow with the page"


def test_short_rules_are_read_once_per_line_of_glyphs(tmp_path, monkeypatch):
    # GIVEN twelve lines of prose, each with twenty short rules
    sizes, spans = [], _pdf_layout._joined_spans
    monkeypatch.setattr(_pdf_layout, "_joined_spans", lambda parts: sizes.append(len(kept := list(parts))) or spans(kept))
    prose = "the quick brown fox jumps over the lazy dog again and again"
    drawing = "".join(line(700 - 40 * row, (60, prose)) + "".join(rule(60 + 12 * k, 703 - 40 * row, 8, 0.4) for k in range(20)) for row in range(12))
    # WHEN the page is rendered
    path, (code, tables, rendered) = page_rows(tmp_path, drawing)
    # THEN the rules are looked up once per line, not once per glyph, and only those of that line
    assert source_lines(path) == [prose] * 12, "the page prints twelve equal lines"
    assert (code, tables, len(sizes), max(sizes) <= 40) == (0, 0, 12, True), "glyphs of one line must share the lookup"


def shades(*tops, height=20):
    return "".join(f"q .8 g 60 {top} 300 {height} re f Q\n" for top in tops)


PAIRS = (("Fruit", "Color", "Origin"), ("Tempora co", "red", "Spain"), ("Voluptatem", "green", "Italy"), ("Etincidunt", "blue", "France"),
         ("Dolor ipsum", "black", "Greece"))
EMPTY_HEAD = ("", "", "")
EXEMPT = [("Kind", "Exempt"), ("Interest", "payees 1"), ("Rent", "payees 2"), ("Fees", "payees 3")]
LABELLED = [("Beans", "2.50", "3.10", "9.9"), ("Rice", "1.20", "1.35", "8.8"), ("Salt", "0.40", "0.45", "7.7"), ("Peas", "0.70", "0.75", "6.6")]


@pytest.mark.parametrize(("drawing", "rows"), [
    pytest.param(grid((60, 160, 360), (700, 680, 660, 640, 620, 600)) + body([("Goods", "Price"), *PRICES], xs=XS),
                 [("Goods", "Price", ""), *PRICES, EMPTY_HEAD], id="empty-cell-in-a-column-of-two-fields"),
    pytest.param(segments(XS, (700, 680)) + segments((60, 110, 160, 210, 260, 310, 360), (660, 640, 620))
                 + "".join(rule(x, 620, 0.5, 80) for x in XS) + body([("Goods", "Old", "New"), *PRICES]),
                 [("Goods", "Old", "New"), *PRICES], id="pieces-that-miss-inner-rows"),
    pytest.param(grid((60, 130, 230, 330), (700, 680, 640, 600)) + body(PAIRS, xs=(60, 130, 230)), list(PAIRS), id="rule-after-every-second-record"),
    pytest.param(shades(680, 640) + grid(XS, (700, 680, 660, 640, 620)) + body([*PRICES, ("Peas", "0.70", "0.75")]),
                 [EMPTY_HEAD, *PRICES, ("Peas", "0.70", "0.75")], id="every-second-record-shaded"),
    pytest.param(grid(XS, YS) + body([("Beans", "$2.50", "$3.10"), *PRICES[1:]]),
                 [EMPTY_HEAD, ("Beans", "$2.50", "$3.10"), *PRICES[1:]], id="currency-in-the-first-record"),
    pytest.param(segments((60, 160, 360), (700, 680, 660, 640, 620, 600)) + body([*EXEMPT, ("", "payees 4")], xs=(60, 160))
                 + line(605, (97, "for settlement")), [*EXEMPT, ("for settlement", "payees 4")],
                 id="label-that-ends-close-to-its-value"),
    pytest.param(segments((160, 260, 360, 460), (700, 680, 600)) + body(LABELLED, xs=(60, 166, 266, 366)), [("",) * 4, *LABELLED],
                 id="labels-left-of-the-rules"),
    pytest.param(rule(268, 720, 0.5, 40) + grid((60, 160, 360), (700, 660, 640, 620, 600)) + rule(255, 660, 0.5, 18)
                 + line(685, (215, "Price of the goods"))
                 + line(665, (66, "Goods"), (215, "Old"), (300, "New")) + body(PRICES, top=645, xs=(60, 209, 294)),
                 [("", "Price of the goods", ""), ("Goods", "Old", "New"), *PRICES], id="divider-of-another-table-above"),
    pytest.param(grid((60, 160, 260), (700, 680, 660, 640, 620)) + rule(105, 680, 0.5, 20)
                 + body([("From", "To", "Tax"), *(("1", "50", "2.10"), ("51", "90", "3.20"), ("91", "99", "4.30"))], xs=(60, 110, 160)),
                 [("From", "To", "Tax"), ("1", "50", "2.10"), ("51", "90", "3.20"), ("91", "99", "4.30")], id="divider-only-in-the-header"),
])
def test_every_value_keeps_its_own_record_and_column(tmp_path, drawing, rows):
    # GIVEN a ruled table whose rules, shading or gaps are ambiguous beside clear text
    path, result = page_rows(tmp_path, drawing)
    assert source_lines(path) == [" ".join(filter(None, row)) for row in rows if any(row)], "the page prints one record per line"
    # WHEN the page is rendered THEN each record is one row with its values in place
    head, *records = ["| %s |" % " | ".join(row) for row in rows]
    assert result == (0, 1, [head, "|" + " --- |" * len(rows[0]), *records]), "a value may not leave its label or header"


@pytest.mark.parametrize("drawing", [
    pytest.param(grid((60, 80, 105, 130, 155, 180), (690, 665, 640, 615, 590))
                 + "".join(rule(x, 690, 0.5, 20) for x in (60, 80, 105, 130, 155, 180))
                 + line(695, (84, "Negative Triples")) + line(670, (84, "Positive")), id="legend-over-chart-lines"),
    pytest.param(grid((60, 75, 95, 115, 140, 165), (700, 690, 665, 640, 615, 590)) + line(692, (85, "Negative Triples"))
                 + line(680, (85, "Positive Triples")), id="legend-inside-chart-cells"),
    pytest.param("".join(f"{x} {y} 38 18 re S\n" for x in (60, 99) for y in (680, 660)) + line(685, (66, "CLS"), (106, "E1"))
                 + line(665, (66, "Tok"), (106, "one")), id="touching-boxes-of-a-diagram"),
])
def test_drawing_stays_text_with_whole_words(tmp_path, drawing):
    # GIVEN rules that belong to a chart or a diagram
    path, (code, tables, rendered) = page_rows(tmp_path, drawing)
    lines = source_lines(path)
    # WHEN the page is rendered THEN its text stays text with whole words
    assert (code, tables, [" ".join(row.split()) for row in rendered if row != "```"]) == (0, 0, lines), "a drawing is no table"


WIDE = (60, 160, 220, 280, 340, 400)
METALS = [("Iron", "5.1", "5.2", "5.3", "5.4"), ("Zinc", "6.1", "6.2", "6.3", "6.4"), ("Gold", "7.1", "7.2", "7.3", "7.4")]
AREAS = [("North", "1.1", "1.2", "1.3", "1.4"), ("South", "2.1", "2.2", "2.3", "2.4")]
YEARS, WORDS = ("Area", "2021", "2022", "2023", "2024"), ("Area", "Spring", "Summer", "Autumn", "Winter")


@pytest.mark.parametrize(("above", "gap", "header"), [
    pytest.param(METALS, 18, YEARS, id="years"),
    pytest.param(METALS, 18, WORDS, id="words"),
    pytest.param([*METALS, ("Table 2. Sales",)], 8, YEARS, id="title-between"),
    pytest.param([("Metal", *YEARS[1:]), *METALS], 18, YEARS, id="header-in-both"),
])
def test_table_above_a_grid_with_its_own_header_stays_apart(tmp_path, above, gap, header):
    # GIVEN records without rules above a grid of the same columns whose first ruled row is a header
    top = 672 + gap + 14 * len(above)
    path, (code, tables, rendered) = page_rows(tmp_path, segments(WIDE, (680, 660, 620)) + body(above, top=top, xs=WIDE, step=14)
                                               + body([header, *AREAS], top=665, xs=WIDE, step=16))
    assert source_lines(path) == [" ".join(row) for row in (*above, header, *AREAS)], "the page prints one record per line"
    # WHEN the page is rendered THEN the grid alone is the table under its own header
    grid_rows = ["| %s |" % " | ".join(row) for row in (header, *AREAS)]
    assert (code, tables, [row for row in rendered if row.startswith("|")]) == (
        0, 1, [grid_rows[0], "|" + " --- |" * 5, *grid_rows[1:]]), "another table may not enter the grid"


def test_records_above_the_first_rule_belong_to_the_grid_below(tmp_path):
    # GIVEN a title and two records above the first of the rules that state the columns
    rows = [*PRICES, ("Peas", "0.70", "0.75"), ("Corn", "0.90", "0.95")]
    path, result = page_rows(tmp_path, segments(XS, (680, 660, 640, 620)) + line(725, (60, "Dry goods")) + body(rows, top=705))
    assert source_lines(path) == ["Dry goods", *(" ".join(row) for row in rows)], "the page prints one record per line"
    # WHEN the page is rendered THEN the records above continue the grid and their title stays text
    assert result == (0, 1, ["Dry goods", "|  |  |  |", "| --- | --- | --- |", *("| %s |" % " | ".join(row) for row in rows)]), "no record may be torn"


YIELDS = [("North", "1.5", "2.5"), ("South", "4.5", "5.5"), ("West", "7.5", "8.5")]
YIELD_ROWS = ["|  |  |  |", "| --- | --- | --- |", *("| %s |" % " | ".join(row) for row in YIELDS)]
NO_WIDTHS = (b"/Type /Font /Subtype /Type1 /BaseFont /CMMI10 /FirstChar 0 /LastChar 255 /Widths [" + b"0 " * 256
             + b"] /FontDescriptor << /Type /FontDescriptor /FontName /CMMI10 /Flags 4 /FontBBox [0 -200 1000 800] /Ascent 800 /Descent -200 >>")
UPWARDS, DOWNWARDS = ("BT /F1 10 Tf 0 %d %d 0 %%s %%s Tm (%%s) Tj ET\n" % turn for turn in ((1, -1), (-1, 1)))
SIZELESS = "".join("BT /F1 0 Tf 380 %d Td (%s) Tj ET\n" % (y, "hidden" * 8) for y in range(630, 700, 14))


@pytest.mark.parametrize(("drawing", "tables", "expected"), [
    pytest.param(rule(60, 700, 300) + rule(60, 600, 300) + body(YIELDS) + UPWARDS % (70, 606, "Pct"),
                 1, [*YIELD_ROWS, "| Pct |  |  |"], id="turned-label-under-a-label"),
    pytest.param(rule(100, 700, 400) + rule(100, 515, 400) + line(674, (240, "Units")) + line(584, (240, "22"), (320, "3,100"))
                 + line(554, (320, "4.5")) + line(524, (240, "1.5"), (320, "3,200")) + DOWNWARDS % (112, 692, "Zone"),
                 1, ["| Zone |  |", "| --- | --- |", "| Units |  |", "| 22 | 3,100 |", "|  | 4.5 |", "| 1.5 | 3,200 |"], id="turned-label-over-a-label"),
    pytest.param(grid(XS, (700, 680)), 0, [], id="cells-without-text"),
    pytest.param("".join(line(500 - 14 * i, *((100 + 30 * at, sign) for at, sign in enumerate("xyzwx"))) for i in range(3)).replace("/F1", "/F2"),
                 0, ["```", *["x     y     z     w     x"] * 3, "```"], id="signs-without-width"),
    pytest.param(grid(XS, YS) + body(YIELDS) + SIZELESS, 1, [*YIELD_ROWS, *["hidden" * 8] * 5], id="mostly-text-of-size-zero"),
])
def test_part_of_a_page_without_measurable_text_does_not_refuse_the_file(tmp_path, drawing, tables, expected):
    # GIVEN a page whose label, cells, formula or line height offer nothing to measure, and a plain page after it
    path = tmp_path / "page.pdf"
    path.write_bytes(with_font(selfcheck.synthetic_pdf([drawing, line(700, (60, "Second page"))]), NO_WIDTHS))
    # WHEN the file is rendered
    code, receipt, markdown = service.run(path)
    # THEN both pages are read
    actual = code, receipt.get("tables"), *(selfcheck.chapter_lines(markdown, "Page %d" % page) for page in (1, 2))
    assert actual == (0, tables, expected, ["Second page"]), "one odd part may not cost the whole file"
