"""Headings, lists and paragraphs from styled PDF lines: every rule accepted once and refused once."""

import pytest

from brewdoc._pdf_lines import _baseline_lines
from brewdoc._pdf_structure import Line, one_line, structure, styled_line

WIDTH = 400
LINES = ["running text that fills the whole width of its column on this page", "with one word after the other until no room is left for the next",
         "so that every line but the last one ends near the edge of the text", "because a printer sets the lines of a paragraph to the same width"]
FULL, NEXT, THIRD, _ = LINES
INTRO = LINES * 2 + ["and stops here."]
OUTRO = LINES * 2 + ["and ends here."]


def paragraph(lines):
    """The block of a joined paragraph."""
    return "text", [" ".join(lines)]


def column(*lines):
    """The lines below a paragraph that proves the edge of their column."""
    return [prose(text, 28 + 12 * at) for at, text in enumerate(LINES[:3] + ["and stops."])] + list(lines)


PROOF = paragraph(LINES[:3] + ["and stops."])


def heading(text, depth=1):
    """The block of a heading as `_source_lines` writes it."""
    return "heading", ["#" * depth + " " + text]


def prose(text, top, *, x0=72, x1=None, size=10, bold=0, page=1, **marks):
    """One line; without `x1` a line of 40 or more characters fills the column."""
    end = x1 or (72 + WIDTH if len(text) >= 40 else x0 + len(text) * size / 2)
    return Line(text, x0, top, end, top + size, size, bold, len(text.replace(" ", "")), page, **marks)


def between(*title, step=20, below=8):
    """Two paragraphs with lines of another style between them, 20 points apart from the text."""
    top, lines = 100, []
    for text in INTRO:
        lines.append(prose(text, top))
        top += 12
    for text, style in title:
        top += style.pop("gap", step) - 12 if lines[-1].text == INTRO[-1] else 0
        lines.append(prose(text, top, **style))
        top += lines[-1].size * 1.2
    top += below
    for text in OUTRO:
        lines.append(prose(text, top))
        top += 12
    return lines


def titled(*rows):
    """Two paragraphs with lines 30 points apart between them, bold unless they are running text."""
    top = 100 + 12 * len(INTRO)
    return [*(prose(text, 100 + 12 * at) for at, text in enumerate(INTRO)),
            *(prose(text, top + 18 + 30 * at, bold=text not in LINES) for at, text in enumerate(rows)),
            *(prose(text, top + 18 + 30 * len(rows) + 12 * at) for at, text in enumerate(OUTRO))]


def alone(text, **style):
    """The title block, or the paragraph that stays, for one line between two paragraphs."""
    blocks = structure([[("text", between((text, style)))]])[0]
    assert (blocks[0], blocks[-1]) == (paragraph(INTRO), paragraph(OUTRO)), "the text around the line must stay"
    return blocks[1:-1]


@pytest.mark.parametrize("text,style,accepted", [
    ("Results", {"size": 11.5}, True),
    ("Results", {"size": 11.4}, False),
    ("Results", {"bold": 1}, True),
    ("Results", {"bold": 0.8}, False),
    ("Results", {"bold": 1, "size": 9}, False),
    ("2. SCOPE AND PURPOSE", {}, True),
    ("SCOPE AND PURPOSE", {}, False),
    ("2. SCOPE", {}, False),
    ("2. 适用范围和目的说明", {}, False),
    ("7 a", {"bold": 1}, False),
    ("Tax", {"bold": 1}, True),
    ("Rate 12.5 % of 2,000", {"bold": 1}, False),
    ("Table 2: Results", {"bold": 1}, False),
    ("第４表 分類指数", {"bold": 1}, False),
    ("Figure of merit", {"bold": 1}, True),
    ("\u2022 Results", {"bold": 1}, False),
    ("The results are final.", {"bold": 1}, True),
    ("Results of 2025. The rest", {"bold": 1}, True),
    ("A. Results of the year. The rest follows.", {"bold": 1}, False),
    ("Results, part one,", {"bold": 1}, False),
    (" ".join(["Word"] * 15) + ".", {"bold": 1}, True),
    (" ".join(["Word"] * 16) + ".", {"bold": 1}, False),
    ("3.1 Results.", {"bold": 1}, True),
    ("Main results:", {"bold": 1}, True),
    ("Results:", {"bold": 1}, False),
    ("Results:", {"size": 14}, True),
    ("Contact us at info@example", {"bold": 1}, False),
    ("Find it on www.example", {"bold": 1}, False),
    ("Taken from https://example", {"bold": 1}, False),
    ("* Results", {"bold": 1}, False),
    ("$ Results", {"bold": 1}, True),
    ("Results", {"bold": 1, "running": True}, False),
    ("Results 2025", {"bold": 1, "fields": True}, False),
    ("W" * 150, {"bold": 1}, True),
    ("W" * 151, {"bold": 1}, False),
    ("results of the year", {"bold": 1}, False),
    ("a question of time", {"bold": 1}, False),
    ("section 2 Results", {"bold": 1}, True),
])
def test_line_becomes_a_heading_only_with_a_title_style_and_no_guard_against_it(text, style, accepted):
    # GIVEN one line between two paragraphs
    # WHEN the page is structured
    blocks = alone(text, **style)
    # THEN it is a heading or stays the text it was, and nothing around it moves
    kinds = {"list" if text.startswith("\u2022") else "text"}
    assert [(kind, lines[0].lstrip("#- ")) for kind, lines, *_ in blocks] == [
        ("heading" if accepted else kinds.pop(), text.lstrip("\u2022 "))], "one block with the whole line"


@pytest.mark.parametrize("lines,expected", [
    pytest.param(between(("Very long title of the", {"bold": 1}), ("whole report", {"bold": 1})),
                 [paragraph(INTRO), heading("Very long title of the whole report"), paragraph(OUTRO)], id="two-lines"),
    pytest.param(between(("Total income", {"bold": 1}), ("4,727", {"bold": 1})),
                 [paragraph(INTRO), heading("Total income"), ("text", ["4,727"]), paragraph(OUTRO)], id="value-below-its-label"),
    pytest.param(titled("Income Taxes", LINES[0], "Income Taxes"),
                 [paragraph(INTRO), ("text", ["Income Taxes"]), ("text", [LINES[0]]), ("text", ["Income Taxes"]), paragraph(OUTRO)],
                 id="label-twice-on-a-page"),
    pytest.param(titled("Medicare", "Health", "Defense", "Other"),
                 [paragraph(INTRO), *(("text", [name]) for name in ("Medicare", "Health", "Defense", "Other")), paragraph(OUTRO)],
                 id="four-labels-without-text"),
    pytest.param(titled("Medicare", "Health", "Defense"),
                 [paragraph(INTRO), *map(heading, ("Medicare", "Health", "Defense")), paragraph(OUTRO)], id="three-titles-without-text"),
    pytest.param(between(*[("Bold words in a box", {"bold": 1})] * 4),
                 [paragraph(INTRO), ("text", ["Bold words in a box"] * 4), paragraph(OUTRO)], id="four-lines"),
    pytest.param(between(("Results", {"bold": 1, "gap": 12, "size": 10.5})),
                 [paragraph(INTRO), heading("Results"), paragraph(OUTRO)], id="no-gap-but-another-size"),
    pytest.param([prose(FULL + ".", 100), prose("Results", 112, bold=1), *(prose(t, 140 + 12 * i) for i, t in enumerate(OUTRO))],
                 [("text", [FULL + ". Results"]), paragraph(OUTRO)], id="no-gap-and-the-same-size"),
    pytest.param(between(("A bold start that fills the whole line up to here", {"bold": 1}), below=0),
                 [paragraph(INTRO), paragraph(["A bold start that fills the whole line up to here", *OUTRO])], id="run-in"),
    pytest.param([prose("3. SCOPE AND PURPOSE", 100), *(prose(t, 112 + 12 * i) for i, t in enumerate(INTRO))],
                 [heading("3. SCOPE AND PURPOSE"), paragraph(INTRO)], id="capitals-directly-above-the-text"),
    pytest.param([prose("3.1 Results.", 100, bold=1), *(prose(t, 112 + 12 * i) for i, t in enumerate(INTRO))],
                 [heading("3.1 Results.", 2), paragraph(INTRO)], id="numbered-with-a-period-directly-above-the-text"),
    pytest.param([prose("Results.", 100, bold=1), *(prose(t, 112 + 12 * i) for i, t in enumerate(INTRO))],
                 [("text", ["Results."]), paragraph(INTRO)], id="period-directly-above-the-text"),
    pytest.param([*(prose(t, 100 + 12 * i) for i, t in enumerate(INTRO)), prose("The End", 220, bold=1)],
                 [paragraph(INTRO), ("text", ["The End"])], id="last-line-of-the-document"),
    pytest.param([prose("1 Scope", 85, bold=1), prose("1.1 Terms", 100, bold=1), *(prose(t, 116 + 12 * i) for i, t in enumerate(INTRO))],
                 [heading("1 Scope"), heading("1.1 Terms"), paragraph(INTRO)], id="two-numbered-titles-in-a-row"),
    pytest.param([prose(t, 100 + 12 * i) for i, t in enumerate(LINES[:3] + ["\u2022 Milk"])],
                 [paragraph(LINES[:3]), ("list", ["- Milk"], "")], id="bullet-below-a-full-line"),
    pytest.param([*(prose(t, 100 + 12 * i) for i, t in enumerate(INTRO)), prose("\u2022 " + FULL, 220), prose("goes on", 237, x0=82)],
                 [paragraph(INTRO), ("list", ["- " + FULL + " goes on"], "")], id="item-with-a-wider-step"),
])
def test_place_of_a_line_decides_with_its_style(lines, expected):
    # GIVEN lines whose neighbours or place on the page speak for or against a title or an item
    # WHEN the page is structured
    blocks = structure([[("text", lines)]])[0]
    # THEN only a title that stands for itself is a heading, and hanging text stays with its item
    assert blocks == expected, "headings, items and the text around them"


@pytest.mark.parametrize("regions,expected", [
    pytest.param([[prose("ANNUAL REPORT", 30, size=14, margin=True)], [prose("Page 7", 34, x0=400, margin=True)],
                  between(("Results", {"bold": 1}))],
                 [("text", ["ANNUAL REPORT"]), ("text", ["Page 7"]), paragraph(INTRO), heading("Results"), paragraph(OUTRO)],
                 id="margin-line-beside-another"),
    pytest.param([[prose("Results", 80, size=14, margin=True), *(prose(t, 98 + 12 * i) for i, t in enumerate(INTRO))],
                  [prose("Methods", 80, x0=500, size=14, margin=True), *(prose(t, 98 + 12 * i) for i, t in enumerate(OUTRO))]],
                 [heading("Results"), paragraph(INTRO), heading("Methods"), paragraph(OUTRO)], id="titles-of-two-columns"),
])
def test_lines_of_other_regions_decide_about_a_title_in_the_margin(regions, expected):
    # GIVEN regions of one page with a line in its margin
    # WHEN the page is structured
    blocks = structure([[("text", lines) for lines in regions]])[0]
    # THEN a line beside another one is a running head, and the title of a column is a heading
    assert blocks == expected, "headings and the text around them"


def test_style_of_the_text_itself_makes_no_headings():
    # GIVEN a page set in bold type and one where bold lines are a fifth of the text
    heavy = [line._replace(bold=1) for line in between(("Results", {"size": 10.5}))]
    often = between(*[("Bold words that name a row of the form", {"bold": 1, "x1": 300}), (FULL, {})] * 20)
    # WHEN both are structured
    kinds = [{kind for kind, *_ in structure([[("text", lines)]])[0]} for lines in (heavy, often)]
    # THEN no line stands out as a title
    assert kinds == [{"text"}, {"text"}], "a common style is running text"


@pytest.mark.parametrize("text,outline,style,expected", [
    pytest.param("1 Scope", [(1, "Scope")], {}, heading("1 Scope"), id="body-size-by-outline"),
    pytest.param("1 Scope", [(1, "Scope")], {"size": 9}, ("text", ["1 Scope"]), id="smaller-than-the-body"),
    pytest.param("1 Scope", [(1, "Terms")], {}, ("text", ["1 Scope"]), id="other-title"),
    pytest.param("1 Scope", [(1, "Scope")], {"fields": True}, ("text", ["1 Scope"]), id="row-of-a-table"),
    pytest.param("Write to info@example", [(1, "Write to info@example")], {}, ("text", ["Write to info@example"]), id="mail-address"),
    pytest.param("2025", [(1, "2025")], {}, ("text", ["2025"]), id="number-alone"),
])
def test_outline_names_titles_of_body_size(text, outline, style, expected):
    # GIVEN a numbered line in the style of the text
    lines = between((text, style))
    # WHEN the outline names it, names another title, or the line is a footnote
    blocks = structure([[("text", lines)]], outline)[0]
    # THEN only a named line of body size is a heading
    assert blocks == [paragraph(INTRO), expected, paragraph(OUTRO)], "the outline is evidence for its own titles"


def test_matched_styles_exclude_smaller_titles_of_other_styles():
    # GIVEN three titles named by the outline, one larger and one smaller unnamed line
    titles = [("Scope", 12), ("Terms", 12), ("Method", 12), ("Annex", 14), ("Note", 11.6)]
    lines = [[("text", between((text, {"size": size, "page": at, "bold": 1})))] for at, (text, size) in enumerate(titles, 1)]
    pages = [[("text", [line._replace(page=at) for line in page[0][1]])] for at, page in enumerate(lines, 1)]
    # WHEN the document is structured
    middle = [blocks[1] for blocks in structure(pages, [(1, "Scope"), (1, "Terms"), (1, "Method")])]
    # THEN the larger line is a title and the smaller one stays text
    assert middle == [heading("Scope", 2), heading("Terms", 2), heading("Method", 2), heading("Annex"), ("text", ["Note"])], (
        "styles that the outline proves")


@pytest.mark.parametrize("size,tops,expected", [
    pytest.param(11, [100, 100, 101], ["heading", "text", "text"], id="running-head"),
    pytest.param(11, [100, 140, 101], ["heading"] * 3, id="titles-at-any-height"),
    pytest.param(20, [100, 100, 100], ["heading", "text", "text"], id="large-running-head"),
])
def test_style_at_one_height_on_every_page_is_one_title(size, tops, expected):
    # GIVEN one bold line per page above its text
    pages = [[("text", [prose("Part %s" % "abc"[at], top, size=size, bold=1, page=at + 1),
                        *(prose(text, 170 + 12 * i, page=at + 1) for i, text in enumerate(INTRO))])] for at, top in enumerate(tops)]
    # WHEN the document is structured
    kinds = [blocks[0][0] for blocks in structure(pages)]
    # THEN a line that never leaves its height is a running head after its first use
    assert kinds == expected, "first block of every page"


@pytest.mark.parametrize("titles,outline,expected", [
    pytest.param([("Report", 20), ("Scope", 14), ("Terms", 12), ("Detail", 14)], [], [1, 2, 3, 2], id="rank-of-the-style"),
    pytest.param([("Report", 20), ("1 Scope", 14), ("1.1 Terms", 14), ("Detail", 12)], [], [1, 2, 3, 3], id="number"),
    pytest.param([("3 Years", 20), ("1 Scope", 14), ("2 Terms", 14), ("Detail", 12)], [], [1, 2, 2, 3], id="number-in-the-top-title"),
    pytest.param([("Report", 20), ("Scope", 14), ("Terms", 14), ("Detail", 14)], [(1, "Scope"), (3, "Terms"), (1, "Detail")],
                 [1, 2, 4, 2], id="outline"),
    pytest.param([("Report", 20), ("1.1.1.1.1 Scope", 14), ("1.1.1 Terms", 14), ("Detail", 12)], [], [1, 6, 4, 6], id="at-most-six"),
])
def test_level_comes_from_outline_number_or_style(titles, outline, expected):
    # GIVEN four titles in one column
    lines = [line for at, (text, size) in enumerate(titles)
             for line in (prose(text, 100 + 200 * at, size=size, bold=1),
                          *(prose(t, 130 + 200 * at + 12 * i) for i, t in enumerate(INTRO)))]
    # WHEN the page is structured
    blocks = structure([[("text", lines)]], outline)[0]
    # THEN each depth follows the strongest evidence, below the title of the document
    assert [block for block in blocks if block[0] == "heading"] == [
        heading(text, depth) for (text, _), depth in zip(titles, expected)], "headings with their depth"


@pytest.mark.parametrize("lines,expected", [
    pytest.param([prose(FULL, 100), prose("goes on", 112)], [[FULL + " goes on"]], id="small-letter-and-no-room"),
    pytest.param([prose(FULL, 100), prose("Short name", 112)], [[FULL, "Short name"]], id="one-long-line-proves-no-edge"),
    pytest.param([prose(FULL, 100), prose("Short name", 112), prose(NEXT, 124)], [[FULL, "Short name", NEXT]], id="nor-do-two"),
    pytest.param(column(prose(FULL, 100), prose("Short name", 112), prose("Another short name", 124)),
                 [[FULL + " Short name", "Another short name"]], id="room-for-the-next-word"),
    pytest.param([prose("France", 100, x1=101), prose("Germany", 112, x1=112), prose("Italy", 124, x1=96)],
                 [["France", "Germany", "Italy"]], id="labels-in-a-narrow-column"),
    pytest.param([prose("Department of the Treasury", 100, x1=200), prose("1500 Pennsylvania Avenue NW", 112, x1=212),
                  prose("Washington, DC 20220", 124, x1=171), prose("United States", 136, x1=133)],
                 [["Department of the Treasury", "1500 Pennsylvania Avenue NW", "Washington, DC 20220", "United States"]], id="address"),
    pytest.param([prose("Eastern Avenue North", 100, x1=190), prose("de la Paz Boulevard", 112, x1=186)],
                 [["Eastern Avenue North", "de la Paz Boulevard"]], id="few-words-before-a-small-letter"),
    pytest.param(column(prose("Invoice of the first quarter for all of the branches", 100),
                        prose("Invoice of the second quarter for all of the branches", 112)),
                 [["Invoice of the first quarter for all of the branches", "Invoice of the second quarter for all of the branches"]],
                 id="same-first-word"),
    pytest.param(column(prose("Community groups share one budget for the whole of the year", 100),
                        prose("community work included, and they report", 112)),
                 [["Community groups share one budget for the whole of the year community work included, and they report"]],
                 id="same-word-inside-a-sentence"),
    pytest.param(column(prose("Total assets of all banks in the country 1,234", 100), prose("Net income of all banks in the country 5,678", 112)),
                 [["Total assets of all banks in the country 1,234", "Net income of all banks in the country 5,678"]], id="both-end-in-a-number"),
    pytest.param(column(prose("Total assets of all banks in the country 1,234", 100), prose("5,678 of the last year", 112)),
                 [["Total assets of all banks in the country 1,234", "5,678 of the last year"]], id="a-number-on-both-sides"),
    pytest.param(column(prose("合計１２", 100, x1=472), prose("３４人", 112)), [["合計１２", "３４人"]], id="a-wide-number-on-both-sides"),
    pytest.param(column(prose("合計（令和７年３月）", 100, x1=472), prose("総務省", 112)), [["合計（令和７年３月）", "総務省"]], id="wide-bracket"),
    pytest.param(column(prose("Total", 100, x0=270, x1=300), prose("Net sum", 112, x0=262, x1=300), prose("Tax", 124, x0=268, x1=300)),
                 [["Total", "Net sum", "Tax"]], id="labels-that-end-at-one-place"),
    pytest.param(column(prose("print the sum of all values with print_all(rows)", 100), prose("Return the sum", 112)),
                 [["print the sum of all values with print_all(rows)", "Return the sum"]], id="call-in-code"),
    pytest.param(column(prose("rows = read_all_rows_of_the_table(path, start)", 100), prose("return the_sum_of_all_values_in_these_rows", 112)),
                 [["rows = read_all_rows_of_the_table(path, start)", "return the_sum_of_all_values_in_these_rows"]], id="code"),
    pytest.param(column(prose(FULL, 100), prose(NEXT, 112), prose(THIRD, 129)), [[FULL + " " + NEXT], [THIRD]], id="gap"),
    pytest.param(column(prose(FULL, 100), prose(NEXT, 112), prose(THIRD, 127)), [[" ".join([FULL, NEXT, THIRD])]], id="small-gap"),
    pytest.param(column(prose("(3) MEASURES OF THE OTHER HOUSE.—If, following pas-", 100, x1=472, size=7.6), prose("sage of the act, it waits", 112)),
                 [["(3) MEASURES OF THE OTHER HOUSE.—If, following passage of the act, it waits"]], id="word-broken-between-two-sizes"),
    pytest.param(column(prose(FULL + ".", 100), prose(NEXT.capitalize(), 112, x0=84)), [[FULL + "."], [NEXT.capitalize()]], id="indent"),
    pytest.param(column(prose("Papers by Ann Bell, Tom Cole and by Carl D.", 100, x1=472), prose("Evans, who read the whole of the text", 112, x0=84),
                        prose("and wrote about it", 124, x0=84, x1=200)),
                 [["Papers by Ann Bell, Tom Cole and by Carl D. Evans, who read the whole of the text", "and wrote about it"]], id="reference"),
    pytest.param(column(prose("Rural Electrification and Telecommunications Fund", 100, x1=472), prose("Other", 112, x1=100),
                        prose("Foreign Agricultural Service", 124, x1=210)),
                 [["Rural Electrification and Telecommunications Fund", "Other", "Foreign Agricultural Service"]], id="records-with-capitals"),
    pytest.param(column(prose("write to the office of the town at any time", 100, x1=472), prose("Hill Street or call", 112, x1=170)),
                 [["write to the office of the town at any time Hill Street or call"]], id="capital-inside-a-sentence"),
    pytest.param(column(prose(FULL + ".", 100), prose(NEXT, 112, x0=79)), [[FULL + ". " + NEXT]], id="small-indent"),
    pytest.param(column(prose(FULL, 100), prose("Ends here.", 112), prose(NEXT, 124)), [[FULL + " Ends here."], [NEXT]], id="short-end"),
    pytest.param(column(prose(FULL, 100), prose(NEXT, 112, size=9)), [[FULL], [NEXT]], id="other-size"),
    pytest.param(column(prose(FULL, 100), prose(NEXT, 112, size=9.5)), [[FULL + " " + NEXT]], id="nearly-the-same-size"),
    pytest.param(column(prose("Scope ........................................ iv", 100), prose("Terms ........................................ v", 112)),
                 [["Scope ........................................ iv", "Terms ........................................ v"]], id="contents-lines"),
    pytest.param(column(prose("1. Scope ..................................... 3", 100), prose("2. Terms ..................................... 5", 112)),
                 [["1. Scope ..................................... 3", "2. Terms ..................................... 5"]],
                 id="numbered-contents-lines"),
    pytest.param(column(prose(FULL, 100, running=True), prose(NEXT, 112)), [[FULL], [NEXT]], id="running-head-kept-once"),
    pytest.param(column(prose("A word is cut in exam-", 100), prose("ple although there was room", 112), prose(NEXT, 124)),
                 [["A word is cut in example although there was room", NEXT]], id="hyphen-before-the-edge"),
    pytest.param([prose("A long entry of the contents that needs a second", 100), prose("line ........................ 5", 112)],
                 [["A long entry of the contents that needs a second line ........................ 5"]], id="wrapped-contents-line"),
    pytest.param(column(prose("Assets of all banks in the country in total", 100, fields=True), prose("and abroad", 112, fields=True)),
                 [["Assets of all banks in the country in total", "and abroad"]], id="rows-of-a-table"),
    pytest.param(column(prose("4 return the sum of all rows that hold a value", 100), prose("5 return nothing", 112), prose("6 end", 124)),
                 [["4 return the sum of all rows that hold a value", "5 return nothing", "6 end"]], id="numbered-lines-of-code"),
    pytest.param(column(prose("1,080 \u20ac", 100, x1=472), prose("(2,160) \u20ac", 112, x1=472)), [["1,080 \u20ac", "(2,160) \u20ac"]],
                 id="numbers-alone"),
    pytest.param([prose("Beside a picture lines end at the same", 100, x1=300), prose("Place although the text goes further down", 112, x1=300),
                  prose("Until it is wide again", 124, x1=300), prose(FULL, 136)],
                 [["Beside a picture lines end at the same Place although the text goes further down Until it is wide again " + FULL]],
                 id="justified-beside-a-picture"),
    pytest.param([prose("Beside a picture the text ends sooner", 100, x1=290), prose("than it does below that", 112, x1=230),
                  prose("picture.", 124), prose(FULL, 136)],
                 [["Beside a picture the text ends sooner than it does below that", "picture."], [FULL]], id="ragged-beside-a-picture"),
])
def test_lines_join_only_where_the_text_goes_on(lines, expected):
    # GIVEN printed lines of one column, most of them below a paragraph that proves its edge
    proof = [PROOF] if lines[0].top == 28 else []
    # WHEN the page is structured
    blocks = structure([[("text", lines)]])[0]
    # THEN a line joins the one before only when its first word had no room there, and in doubt the line break stays
    assert blocks == proof + [("text", texts) for texts in expected], "paragraphs with the printed lines that stay"


@pytest.mark.parametrize("texts,xs,expected", [
    pytest.param(["\u2022 Milk", "\u2022 Eggs"], [72, 72], [("list", ["- Milk", "- Eggs"], "")], id="bullets"),
    pytest.param(["\u2022 Milk"], [72], [("list", ["- Milk"], "")], id="one-bullet"),
    pytest.param(["・牛乳", "·x"], [72, 72], [("list", ["- 牛乳"], ""), ("text", ["·x"])], id="sign-without-a-space"),
    pytest.param(["o contrato", "o prazo"], [72, 72], [("text", ["o contrato", "o prazo"])], id="portuguese-article"),
    pytest.param(["\u2013 Milk", "\u2013 Eggs"], [72, 74], [("list", ["- Milk", "- Eggs"], "")], id="weak-signs-at-one-place"),
    pytest.param(["o Milk", "\u2013 Eggs"], [72, 72], [("text", ["o Milk", "\u2013 Eggs"])], id="two-different-weak-signs"),
    pytest.param(["\u2013 Milk", "\u2013 Eggs"], [72, 76], [("text", ["\u2013 Milk", "\u2013 Eggs"])], id="weak-signs-apart"),
    pytest.param(["- 5,426", "- 1,080"], [72, 72], [("text", ["- 5,426", "- 1,080"])], id="negative-numbers"),
    pytest.param(["- $5,426", "- $1,080"], [72, 72], [("text", ["- $5,426", "- $1,080"])], id="negative-dollars"),
    pytest.param(["\u2013 \u20ac5", "\u2013 \u20ac7"], [72, 72], [("text", ["\u2013 \u20ac5", "\u2013 \u20ac7"])], id="negative-euros"),
    pytest.param(["\u2014 \u96f6", "- \u81e8\u6642", "* \u4fee\u8a02"], [72, 72, 72],
                 [("text", ["\u2014 \u96f6", "- \u81e8\u6642", "* \u4fee\u8a02"])], id="signs-of-a-legend"),
    pytest.param(["* Milk", "* Eggs"], [72, 72], [("text", ["* Milk", "* Eggs"])], id="stars-of-notes"),
    pytest.param(["1. Milk", "2. Eggs"], [72, 72], [("list", ["1. Milk", "2. Eggs"], "")], id="numbers"),
    pytest.param(["1. Milk", "7. Eggs"], [72, 72], [("text", ["1. Milk", "7. Eggs"])], id="numbers-that-do-not-follow"),
    pytest.param(["1) Milk", "2) Eggs"], [72, 72], [("list", ["- 1\\) Milk", "- 2\\) Eggs"], "")], id="numbers-of-notes"),
    pytest.param(["ii. Milk", "iii. Eggs"], [72, 72], [("list", ["- ii. Milk", "- iii. Eggs"], "")], id="roman-numbers"),
    pytest.param(["(a) Milk", "(b) Eggs"], [72, 72], [("list", ["- (a) Milk", "- (b) Eggs"], "")], id="letters"),
    pytest.param(["\u2022 Food", "o Milk", "o Eggs", "\u2022 Drinks"], [72, 90, 90, 72],
                 [("list", ["- Food", "  - Milk", "  - Eggs", "- Drinks"], "")], id="levels"),
    pytest.param(["\u2022 Milk of the cows that live on this farm in", "summer", "Other text"], [72, 80, 72],
                 [("list", ["- Milk of the cows that live on this farm in summer"], ""), ("text", ["Other text"])], id="hanging-text"),
    pytest.param(["\u2022 Milk of the", "Farm", "Other text"], [72, 80, 72],
                 [("list", ["- Milk of the", "  Farm"], ""), ("text", ["Other text"])], id="hanging-line-in-doubt"),
])
def test_markers_make_lists_only_with_a_sure_sign_or_a_neighbour(texts, xs, expected):
    # GIVEN short lines with signs or numbers at their start
    lines = [prose(text, 100 + 12 * at, x0=x) for at, (text, x) in enumerate(zip(texts, xs))]
    # WHEN the page is structured
    blocks = structure([[("text", lines)]])[0]
    # THEN markers become list items, nested by their place, and other lines keep their signs
    assert blocks == expected, "list items and plain lines"


@pytest.mark.parametrize("left,right,elsewhere,expected", [
    pytest.param("the exam", "ple is clear", "", "the example is clear", id="soft-hyphen"),
    pytest.param("by phone at 206–231–", "3500 on workdays", "", "by phone at 206–231–3500 on workdays", id="dash-inside-a-number"),
    pytest.param("our page https://", "example.org has more", "", "our page https://example.org has more", id="web-address"),
    pytest.param("the old harbour –", "a quiet place", "", "the old harbour – a quiet place", id="dash-between-spaces"),
    pytest.param("in total 12", "080 people live", "", "in total 12 080 people live", id="soft-hyphen-between-numbers"),
    pytest.param("a co-", "operative bank", "one cooperative bank", "a cooperative bank", id="joined-word-elsewhere"),
    pytest.param("a co-", "operative bank", "one cooperative or co-operative bank", "a cooperative bank", id="both-forms-elsewhere"),
    pytest.param("a well-", "known bank", "one well-known bank", "a well-known bank", id="hyphenated-word-elsewhere"),
    pytest.param("a multi-", "source bank", "one multi source bank", "a multi-source bank", id="two-words-elsewhere"),
    pytest.param("a multi-", "source bank", "one multi bank", "a multisource bank", id="one-word-elsewhere"),
    pytest.param("a non-", "trivial bank", "", "a non-trivial bank", id="prefix"),
    pytest.param("an LLM-", "based bank", "", "an LLM-based bank", id="abbreviation"),
    pytest.param("an exam-", "ple is clear", "", "an example is clear", id="lower-case"),
    pytest.param("the Anglo-", "Saxon bank", "", "the Anglo-Saxon bank", id="upper-case"),
    pytest.param("a state-of-", "mind bank", "", "a state-of-mind bank", id="chain-before"),
    pytest.param("a step-", "by-step plan", "", "a step-by-step plan", id="chain-after"),
    pytest.param("years 1990-", "2000 and later", "", "years 1990-2000 and later", id="numbers"),
    pytest.param("see example.org/annual-", "report for the rest", "", "see example.org/annual-report for the rest", id="address"),
    pytest.param("see example.org/x or annual-", "report.pdf for the rest", "", "see example.org/x or annual-report.pdf for the rest", id="path-after"),
    pytest.param("write to first-", "last@example.org today", "", "write to first-last@example.org today", id="mail"),
    pytest.param("the covid-", "19virus is", "", "the covid-19virus is", id="digit-after"),
    pytest.param("the b2b-", "trade is", "", "the b2b-trade is", id="digit-before"),
    pytest.param("a life-", "threatening storm", "", "a life-threatening storm", id="word-before-a-hyphen"),
    pytest.param("a long-", "est day", "", "a longest day", id="syllable-after-such-a-word"),
    pytest.param("the weight-", "maintenance plan", "one weight-control plan", "the weight-maintenance plan", id="first-half-elsewhere"),
    pytest.param("a view-", "based plan", "one rule-based plan", "a view-based plan", id="second-half-elsewhere"),
    pytest.param("the per-", "formed work", "one per-page plan", "the performed work", id="short-half-elsewhere"),
    pytest.param("write to office@", "example.org today", "", "write to office@example.org today", id="mail-domain"),
    pytest.param("the command arc@", "command is", "", "the command arc@ command is", id="at-sign-in-code"),
    pytest.param("a long-", "term plan", "a long and a short-term plan.", "a long-term plan", id="both-halves-are-words"),
    pytest.param("both short-", "and long-term debt", "", "both short- and long-term debt", id="suspended-hyphen"),
    pytest.param("die Donau-", "Dampfschiffe fahren", "", "die Donau-Dampfschiffe fahren", id="german-noun"),
    pytest.param("die Verfas-", "sung gilt", "", "die Verfassung gilt", id="german-syllable"),
    pytest.param("на терри-", "тории страны", "", "на территории страны", id="russian"),
    pytest.param("مرحبا بكم في", "هذا الكتاب", "", "مرحبا بكم في هذا الكتاب", id="arabic"),
    pytest.param("ברוכים הבאים אל", "הספר הזה", "", "ברוכים הבאים אל הספר הזה", id="hebrew"),
    pytest.param("本月刊载有香港的统计数字，", "并附有说明", "", "本月刊载有香港的统计数字，并附有说明", id="chinese"),
    pytest.param("消費者物価指数の", "公表予定", "", "消費者物価指数の公表予定", id="japanese"),
    pytest.param("統計月刊", "Monthly Digest", "", "統計月刊 Monthly Digest", id="chinese-before-latin"),
])
def test_words_at_a_line_end_join_by_the_evidence_of_the_document(left, right, elsewhere, expected):
    # GIVEN three full lines, one that fills its column with the line after it, and other lines that may print the same words
    turned = any("\u0590" <= char <= "\u06ff" for char in left)
    proof = ["\u05d4\u05db\u05e8\u05d6\u05d4 " * 7 + "\u05e2\u05dc" + end for end in "\u05d0\u05d1."] if turned else ["Our bank.", "Your bank.", "Her bank."]
    lines = [prose(left, 100, x1=472, soft=left[-1] in "m2", dash=left[-1] in "–—"),
             prose(right, 112, x0=272 if turned else 72, x1=472 if turned else 272),
             *(prose(text, 160 + 40 * at, x1=472) for at, text in enumerate(proof))]
    other = [("text", [prose(elsewhere, 100)])] if elsewhere else []
    # WHEN the page is structured
    blocks = structure([[("text", lines), *other]])[0]
    # THEN hyphens go or stay, numbers and words never fuse, and only Chinese and Japanese join without a space
    assert blocks == [("text", [text]) for text in [expected, *proof] + [elsewhere] * len(other)], "one joined line"


@pytest.mark.parametrize("second,below,item", [
    ("5 of the act are kept by the same office", 12, ["  5 of the act are kept by the same office"]),
    ("payment is due", 12, [" payment is due"]),
    ("Payment is due", 18, []),
], ids=["number-that-had-room", "small-letter", "gap"])
def test_item_goes_on_at_the_place_of_its_marker_until_its_sentence_ends(second, below, item):
    # GIVEN an item that fills its column, and a line that starts below its marker
    first = "The reports that are named in this part and in article"
    lines = column(prose("(1) The office reads every report.", 100, x1=300), prose("(2) " + first, 112, x1=466), prose(second, 112 + below, x1=250))
    # WHEN the page is structured
    blocks = structure([[("text", lines)]])[0]
    # THEN the line stays in the item unless a gap sets it apart
    text = "- (2) " + first
    items = [text, *item] if item and item[0].startswith("  ") else [text + "".join(item)]
    assert blocks == [PROOF, ("list", ["- (1) The office reads every report.", *items], ""),
                      *([("text", [second])] if not item else [])], "items and the text behind them"


def test_indented_line_behind_an_item_without_hanging_text_opens_a_paragraph():
    # GIVEN an item whose text stands below its marker, and an indented line behind its last sentence
    lines = column(prose("\u2022 The reports that are named in this part and in the", 100, x1=472), prose("article are kept by the same office until the next year.", 112, x1=472),
                   prose("Otherwise the office sends them", 124, x0=84, x1=300))
    # WHEN the page is structured
    blocks = structure([[("text", lines)]])[0]
    # THEN the paragraph does not join the item
    assert blocks == [PROOF, ("list", ["- The reports that are named in this part and in the article are kept by the same office until the next year."], ""),
                      ("text", ["Otherwise the office sends them"])], "item and paragraph"


@pytest.mark.parametrize("sign,expected", [("-", "crossing the bridge"), ("\u2014", "cros-sing the bridge")], ids=["hyphen", "long-dash"])
def test_only_a_printed_hyphen_goes_when_ascii_text_shows_a_dash_like_one(sign, expected):
    # GIVEN a line that ends with a sign which ASCII output writes as `-`
    line = styled_line("cros-", _baseline_lines(glyphs("cros" + sign))[0], 1, 1)
    # WHEN the page is structured
    blocks = structure([[("text", column(line._replace(top=100, bottom=110, x1=472), prose("sing the bridge", 112, x1=200)))]])[0]
    # THEN the dash stays between both words
    assert blocks == [PROOF, ("text", [expected])], "one joined line"


def test_right_to_left_lines_start_at_their_right_side():
    # GIVEN a Hebrew list whose text hangs to the left of the bullets, and a title
    long = " ".join(["הכרזה על הקמת המדינה"] * 4)
    rows = [("מגילת העצמאות", 372, 472, 14), ("\u2022 " + long, 72, 472, 10), ("הלאומית", 420, 462, 10), ("\u2022 כתיבת המגילה", 392, 472, 10),
            (long, 72, 472, 10), ("ו" + long, 72, 472, 10), ("סוף.", 450, 472, 10)]
    lines = [Line(text, x0, 100 + 20 * at, x1, 110 + 20 * at, size, 0, len(text), 1) for at, (text, x0, x1, size) in enumerate(rows)]
    # WHEN the page is structured
    blocks = structure([[("text", lines)]])[0]
    # THEN the text below a bullet goes on with it, and the last line ends its paragraph
    assert blocks == [heading(rows[0][0]), ("list", ["- " + long + " הלאומית", "- כתיבת המגילה"], ""),
                      ("text", [" ".join([long, "ו" + long, "סוף."])])], "title, items and paragraph"


def test_other_blocks_and_every_letter_stay():
    # GIVEN a page with a bold table header, plain strings and Markdown signs in a title
    table = ("table", [["Results", "2025"], ["Total", "1,080"]])
    page = [table, ("text", ["outside of the page"]), ("text", between(("Results *of the year* #", {"bold": 1}))), ("math", ["```", "x", "```"])]
    # WHEN it is structured
    blocks = structure([page, []])
    # THEN only styled text changes, and the title is escaped
    assert blocks == [[table, page[1], paragraph(INTRO), heading("Results \\*of the year\\* \\#"), paragraph(OUTRO), page[3]], []], "whole page"


@pytest.mark.parametrize("count,expected", [
    (3000, [("text", [" ".join(["to go", "go on"] * 1500)])]),
    (3001, [("text", ["to go", "go on"] * 1500 + ["to go"])]),
], ids=["at-the-limit", "above-the-limit"])
def test_more_lines_than_a_page_holds_stay_as_printed(count, expected):
    # GIVEN one column of full lines
    lines = [prose("go on" if at % 2 else "to go", 100 + 12 * at, x1=472) for at in range(count)]
    # WHEN the page is structured
    blocks = structure([[("text", lines)]])[0]
    # THEN the work limit keeps the printed lines
    assert blocks == expected, "one joined paragraph or every line"


def glyphs(text, font="Sans", size=10, gaps=()):
    """Glyphs of 5 points each on one baseline; `gaps` gives the width of the space with that number."""
    x, spaces, out = 72.0, iter(gaps), []
    for index, char in enumerate(text):
        width = next(spaces, 5) if char == " " else 5
        out.append({"text": char, "x0": x, "x1": x + width, "top": 100.0, "doctop": 100.0, "bottom": 100.0 + size, "size": size, "upright": True,
                    "fontname": font, "matrix": (1, 0, 0, 1, x, -110.0), "_source_index": index})
        x += width
    return out


@pytest.mark.parametrize("left,right,fields", [("7", "Support", False), ("Total", "4,727", True)], ids=["number-and-title", "label-and-value"])
def test_parts_of_one_margin_line_become_one_line(left, right, fields):
    # GIVEN two parts of one printed line in the margin, cut at the gap between them
    first, second = (prose(text, 20, x0=x, x1=x + 50, bold=1, margin=True, row=4) for text, x in ((left, 72), (right, 200)))
    # WHEN what is left of the line is put together
    line = one_line(first, second)
    # THEN it spans both parts, and only a label with its value counts as a row
    assert line == second._replace(text=left + " " + right, x0=72, glyphs=first.glyphs + second.glyphs, fields=fields), "one line"


@pytest.mark.parametrize("chars,expected", [
    pytest.param(glyphs("Net income"), {"bold": 0}, id="plain"),
    pytest.param(glyphs("Net", "ABCDEF+Sans-BoldMT") + [dict(c, x0=c["x0"] + 20, x1=c["x1"] + 20, _source_index=9) for c in glyphs("a")],
                 {"bold": 0.75}, id="bold-share"),
    pytest.param(glyphs("exam\u00ad"), {"soft": True, "text": "exam"}, id="soft-hyphen"),
    pytest.param(glyphs("Income 2025", gaps=[30]), {"fields": True}, id="two-fields"),
    pytest.param([*glyphs("Your number "), *(dict(c, x0=c["x0"] + 60, x1=c["x1"] + 60, form="value", _source_index=20 + i) for i, c in enumerate(glyphs("12")))],
                 {"fields": True}, id="form-value"),
    pytest.param(glyphs("1.2 Income", gaps=[30]), {"fields": False}, id="number-and-title"),
    pytest.param(glyphs("a line that was stretched to fill", gaps=[12] * 6), {"fields": False}, id="stretched-line"),
    pytest.param(glyphs("the end. The next one starts", gaps=[4, 14, 4, 4, 4]), {"fields": False}, id="stretched-sentence-end"),
    pytest.param(glyphs("12 13 14 15 16 17 18", gaps=[12] * 6), {"fields": True}, id="row-of-numbers"),
])
def test_page_reader_gets_a_line_with_its_style(chars, expected):
    # GIVEN the glyphs of one line as the line reader groups them
    entry = _baseline_lines(chars)[0]
    text = entry["text"].replace("\u00ad", "")
    # WHEN the line is styled
    line = styled_line(text, entry, 3, True)
    # THEN it carries the place, the usual size, the bold share and the marks of its glyphs
    base = Line(text, chars[0]["x0"], 100.0, chars[-1]["x1"], 110.0, 10, 0, len([c for c in chars if c["text"] != " "]), 3, True)
    assert line == base._replace(**expected), "the whole line"
