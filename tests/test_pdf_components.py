"""Independent ruled grids, residual prose and conflicting cell claims."""

import re

import pdfplumber
import pytest

from brewdoc import pdf, selfcheck, service
from inspection_contract import rendering_result
from test_contract import PDF_NOT_CARRIED, zero_tally
from test_pdf_cells import grid as ruled_grid, line
from test_pdf_regressions import rule, source_lines, symbol_pdf, text_op


def grid(left, top, rows, width=80):
    """Draw closed cells separately so their individual outlines survive in the source."""
    return "".join(f"{left + i * width} {top - 28 * (j + 1)} {width} 28 re S\n"
                   + text_op(left + i * width + 6, top - 28 * j - 18, value)
                   for j, row in enumerate(rows) for i, value in enumerate(row))


LAB = (("Tray", "Count"), ("Blue", "23"))
ROUTE = (("Stop", "Gate"), ("West", "14"))
FOOT = (("Shift", "Staff"), ("Night", "32"))
LAB_LINES = ["| Tray | Count |", "| --- | --- |", "| Blue | 23 |"]
ROUTE_LINES = ["| Stop | Gate |", "| --- | --- |", "| West | 14 |"]
FOOT_LINES = ["| Shift | Staff |", "| --- | --- |", "| Night | 32 |"]
FRAMED = "40 525 400 205 re S\n" + grid(65, 710, LAB) + grid(65, 620, ROUTE, 110)
OPEN_CORNER = grid(60, 700, (("Tray", "Count", "Shelf"), ("Blue", "23"))) + text_op(226, 654, "Keep dry.")


@pytest.mark.parametrize("drawing,lines", [
    pytest.param(text_op(85, 720, "Lot A") + "q 1 g 80 716 90 18 re f Q\n" + text_op(60, 720, "Inspect Lot A"),
                 ["Lot A", "Inspect Lot A"], id="overpainted-label"),
    pytest.param("q 40 791 200 1 re W n\n" + text_op(60, 720, "First pass") + "Q\n"
                 + text_op(60, 720, "Second pass"), ["First pass", "Second pass"], id="clipped-layer"),
    pytest.param(text_op(60, 720, "Reference") + text_op(60, -35, "Appendix"),
                 ["Reference", "Appendix"], id="outside-media-box"),
])
def test_independent_source_layers_remain_separate(tmp_path, drawing, lines):
    # GIVEN separate source runs whose text remains extractable even when painted over or clipped
    path = tmp_path / "layers.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    with pdfplumber.open(path) as document:
        source = "".join(char["text"] for char in document.pages[0].chars)
    assert source == "".join(lines), "the authored source must contain both runs in order"
    # WHEN rendering text near the same baseline or beyond the visible page
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN each independent run remains readable once
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 0, lines,
    ), "the reader must not interleave or discard independent source layers"


def test_full_width_heading_ends_the_preceding_prose_columns(tmp_path):
    # GIVEN two repeated paragraph starts followed by a heading crossing their gutter
    left = ["Inspect the lamp.", "Record the glow.", "Replace the bulb."]
    right = ["Check the lens.", "Clean the rim.", "Store the case."]
    heading = "Laboratory observations and operating instructions"
    drawing = "".join(text_op(60, y, a) + text_op(220, y, b)
                      for y, a, b in zip((700, 685, 670), left, right))
    path = tmp_path / "heading.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing + text_op(60, 655, heading)]))
    with pdfplumber.open(path) as document:
        source = document.pages[0].extract_text().splitlines()
    assert source == [*(a + " " + b for a, b in zip(left, right)), heading], "source has one complete heading"
    # WHEN rendering both columns and the last baseline
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN no boundary glyph is divided or repeated
    assert (code, receipt["columns_split"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 1, [*left, *right, heading],
    ), "the heading must follow both columns and remain intact"


@pytest.mark.parametrize("drawing,source,expected", [
    (text_op(70, 700, "Instrument configuration")
     + text_op(70, 670, "The calibration procedure determines")
     + text_op(325, 700, "which units are required.")
     + text_op(325, 670, "Store all results safely."),
     ["Instrument configuration which units are required.",
      "The calibration procedure determines Store all results safely."],
     ["Instrument configuration", "The calibration procedure determines",
      "which units are required.", "Store all results safely."]),
    (text_op(70, 700, "Instrument configuration")
     + text_op(325, 700, "Calibration procedure")
     + text_op(325, 685, "Optical instruments"),
     ["Instrument configuration Calibration procedure", "Optical instruments"],
     ["Instrument configuration", "Calibration procedure", "Optical instruments"]),
    (text_op(70, 700, "Store the optical lens,")
     + text_op(325, 700, "including the case.")
     + text_op(70, 685, "Record all results."),
     ["Store the optical lens, including the case.", "Record all results."],
     ["Store the optical lens, including the case.", "Record all results."]),
], ids=["continued-left-paragraph", "independent-right-heading", "single-right-phrase"])
def test_short_bands_respect_independent_column_flow(tmp_path, drawing, source, expected):
    # GIVEN short runs beside a candidate page gutter
    path = tmp_path / "short-flow.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == source, "the baseline projection must establish the two source lines"
    # WHEN rendering columns and their successors
    code, _, markdown = rendering_result(service.run(path))
    # THEN a column continues below a blank gap when the source places its continuation before the other column
    assert (code, selfcheck.chapter_lines(markdown, "Page 1")) == (0, expected), "preserve independent reading order"


@pytest.mark.parametrize("extra", ["", ruled_grid((310, 390, 470, 530), (700, 680, 660, 640))],
                         ids=["horizontal-neighbor", "closed-neighbor"])
def test_horizontal_record_anchors_do_not_entangle_neighboring_tables(tmp_path, extra):
    # GIVEN independent grids sharing all their baselines
    def instrument(x, label):
        return ("".join(rule(x, y, 220) for y in (700, 680, 640))
                + line(686, (x + 8, label), (x + 88, "Min"), (x + 168, "Max"))
                + line(666, (x + 8, "Low"), (x + 88, "11"), (x + 168, "12"))
                + line(646, (x + 8, "High"), (x + 88, "21"), (x + 168, "22")))

    path = tmp_path / "adjacent.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([instrument(60, "Lamp") + instrument(310, "Lens") + extra]))
    assert source_lines(path) == ["Lamp Min Max Lens Min Max", "Low 11 12 Low 11 12", "High 21 22 High 21 22"], (
        "the source must contain both sets of records on the same three baselines")
    # WHEN anchoring columns from the unclaimed words
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN each rule group keeps its own records, without orphaned values
    rows = ["| --- | --- | --- |", "| Low | 11 | 12 |", "| High | 21 | 22 |"]
    assert (code, receipt["tables"], receipt["text_regions"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 2, 0, ["| Lamp | Min | Max |", *rows, "| Lens | Min | Max |", *rows],
    ), "neighboring fields must not become exterior columns of another grid"


def test_equal_width_horizontal_rules_do_not_join_distant_records(tmp_path):
    # GIVEN independent horizontal grids with matching widths and an intervening paragraph
    labels = ("Lamp", "Lens")
    grids = ["".join(rule(60, y, 250) for y in (top, top - 20, top - 60))
             + "".join(text_op(x, top - 14 - 20 * j, value)
                       for j, row in enumerate(((label, "Min", "Max"), ("Low", "11", "12"), ("High", "21", "22")))
                       for x, value in zip((70, 160, 240), row)) for top, label in zip((700, 500), labels)]
    path = tmp_path / "instruments.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([grids[0] + text_op(60, 570, "Calibration notes.") + grids[1]]))
    with pdfplumber.open(path) as document:
        source = document.pages[0].extract_text().splitlines()
    assert source == ["Lamp Min Max", "Low 11 12", "High 21 22", "Calibration notes.",
                      "Lens Min Max", "Low 11 12", "High 21 22"], "the grids have three independent source rows each"
    # WHEN horizontal support stops across a blank band
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the paragraph remains between the tables
    rows = ["| --- | --- | --- |", "| Low | 11 | 12 |", "| High | 21 | 22 |"]
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 2, ["| Lamp | Min | Max |", *rows, "Calibration notes.", "| Lens | Min | Max |", *rows],
    ), "horizontal discovery must stay local to each group of records"


def test_long_formula_crossing_two_symbol_tiers_stays_in_one_display(tmp_path):
    # GIVEN a long middle baseline intersecting both adjacent symbol tiers
    path = tmp_path / "tiers.pdf"
    commands = ("BT /F2 10 Tf 120 707 Td (b=p+) Tj ET\n" + text_op(80, 700, "exp(f(x))exp(r(x,y))")
                + "BT /F2 10 Tf 185 698 Td (b) Tj ET\nBT /F2 10 Tf 120 691 Td (b+p) Tj ET\n")
    path.write_bytes(symbol_pdf(commands))
    assert source_lines(path) == ["β=π+", "exp(f(x))exp(r(x,y)) β", "β+π"], "source has three intact tiers"
    # WHEN rendering the entire expression
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the final parentheses stay on the middle tier
    rows = [line.replace(" ", "") for line in selfcheck.chapter_lines(markdown, "Page 1")]
    assert (code, receipt["text_regions"], rows) == (
        0, 1, ["```", "[beta]=[pi]+", "exp(f(x))exp(r(x,y))[beta]", "[beta]+[pi]", "```"],
    ), "one display must contain each tier in order"


def test_single_centered_label_precedes_repeated_fields_between_horizontal_rules(tmp_path):
    # GIVEN a separate group label centered between the two middle records
    path = tmp_path / "racks.pdf"
    drawing = "".join(rule(60, y, 270) for y in (730, 710, 630)) + text_op(190, 716, "Min") + text_op(270, 716, "Max")
    drawing += "".join(text_op(x, y, value) for y, row in zip((696, 676, 656, 636),
                       (("1A", "11", "15"), ("2A", "21", "25"), ("3A", "31", "35"), ("4A", "41", "45")))
                       for x, value in zip((125, 190, 270), row))
    path.write_bytes(selfcheck.synthetic_pdf([drawing + text_op(65, 666, "Green")]))
    assert source_lines(path) == ["Min Max", "1A 11 15", "2A 21 25", "Green", "3A 31 35", "4A 41 45"], (
        "the group occupies its own source baseline between records")
    # WHEN repeated fields anchor the body columns
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN the group occupies an independent first field of the first record
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 1, ["|  |  | Min | Max |", "| --- | --- | --- | --- |", "| Green | 1A | 11 | 15 |",
               "|  | 2A | 21 | 25 |", "|  | 3A | 31 | 35 |", "|  | 4A | 41 | 45 |"],
    ), "a centered stub must not merge into the neighboring record field"


@pytest.mark.parametrize("drawing,lines,tables,regions", [
    pytest.param(FRAMED, LAB_LINES + ROUTE_LINES, 2, 0, id="G1-enclosing-frame"),
    pytest.param("q 0.8 0 0 0.8 65 45 cm\n" + FRAMED + "40 450 400 75 re S\n"
                 + grid(40, 525, FOOT, 120) + "Q\n",
                 LAB_LINES + ROUTE_LINES + FOOT_LINES, 3, 0, id="G2-frame-with-footer"),
    pytest.param(grid(60, 700, LAB) + grid(220, 644, ROUTE),
                 LAB_LINES + ROUTE_LINES, 2, 0, id="G3-touching-corners"),
    pytest.param(grid(60, 700, LAB) + grid(60, 642, ROUTE),
                 LAB_LINES + ROUTE_LINES, 2, 0, id="G3-two-point-gap"),
    pytest.param(OPEN_CORNER, ["| Tray | Count | Shelf |", "| --- | --- | --- |", "| Blue | 23 |  |", "Keep dry."],
                 1, 1, id="G4-open-corner"),
    pytest.param(grid(50, 700, LAB) + grid(300, 680, ROUTE, 95),
                 LAB_LINES + ROUTE_LINES, 2, 0, id="G5-staggered-columns"),
    pytest.param("60 702 160 19 re S\n" + text_op(66, 708, "Store samples upright.") + grid(60, 700, LAB),
                 ["Store samples upright.", *LAB_LINES], 1, 1, id="G3-boxed-prose"),
])
def test_independent_cell_footprints_preserve_page_order(tmp_path, drawing, lines, tables, regions):
    # GIVEN individually outlined cells with known content and any surrounding prose
    path = tmp_path / "inventory.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    with pdfplumber.open(path) as document:
        source = "".join(char["text"] for char in document.pages[0].chars)
    assert source.replace(" ", "") == re.sub(r"[ |-]", "", "".join(lines)), "source must carry each visible glyph once"
    # WHEN closed cells share an envelope or approach a neighboring object
    code, receipt, markdown = rendering_result(service.run(path))
    # THEN no frame or missing corner acquires text, and each grid has its own separator
    assert (code, receipt["tables"], receipt["text_regions"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, tables, regions, lines,
    ), "ordered Markdown must preserve the exact grids and residual prose"


def test_open_corner_excludes_prose_glyphs_from_cell_ownership(tmp_path, monkeypatch):
    # GIVEN five physical cells followed by prose in the missing sixth position
    path = tmp_path / "corner.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([OPEN_CORNER]))
    with pdfplumber.open(path) as document:
        source = "".join(char["text"] for char in document.pages[0].chars)
    assert source == "TrayCountShelfBlue23Keep dry.", "operator order must establish independent source identities"
    assigned, fold = [], pdf._fold_subscripts

    def observe(page, bbox, text, chars):
        assigned.append(tuple(char["_source_index"] for char in chars))
        return fold(page, bbox, text, chars)

    # WHEN final typography receives the original cell glyphs
    monkeypatch.setattr(pdf, "_fold_subscripts", observe)
    code, _, _ = service.run(path)
    # THEN only the five source cells are folded, exactly once each
    assert (code, sorted(assigned)) == (
        0, [(0, 1, 2, 3), (4, 5, 6, 7, 8), (9, 10, 11, 12, 13), (14, 15, 16, 17), (18, 19)],
    ), "unruled corner glyphs must never enter a table cell"


def test_crossing_closed_cells_with_shared_text_disclose_layout_fallback(tmp_path):
    # GIVEN two offset grids whose bottom-right and top-left cells both claim the same word
    path = tmp_path / "conflict.pdf"
    drawing = (grid(60, 700, (("Test", "Unit"), ("Power", "Watt")))
               + grid(134, 670, (("", "Hours"), ("Peak", "12")), 95))
    path.write_bytes(selfcheck.synthetic_pdf([text_op(60, 700, "Summary"), drawing]))
    with pdfplumber.open(path) as document:
        page = document.pages[1]
        word = next(word for word in page.extract_words() if word["text"] == "Watt")
        claims = [rect["width"] for rect in page.rects
                  if rect["x0"] <= word["x0"] and word["x1"] <= rect["x1"]
                  and rect["top"] <= word["top"] and word["bottom"] <= rect["bottom"]]
    assert claims == [80, 95], "two nonidentical closed source cells must each cover the entire shared word"
    # WHEN rendering both complete and body-only Markdown
    full = rendering_result(service.run(path))
    body = rendering_result(service.run(path, body_only=True))
    direct, tally = pdf.render_pdf(path)
    # THEN only the disputed page becomes layout text and both receipts explain why
    note = "Page 2: ambiguous table geometry; content preserved as layout text."
    lines = ["```", "Test       Unit", "Power      Watt        Hours", "          Peak         12", "```"]
    actual = [(code, receipt["tables"], receipt["text_regions"], receipt["not_carried"],
               selfcheck.chapter_lines(markdown, "Page 1"), selfcheck.chapter_lines(markdown, "Page 2"))
              for code, receipt, markdown in (full, body)]
    omissions = full[2].split("## Known omissions\n\n")[1].split("\n\n")[0]
    assert (direct.count(note), tally) == (1, {**zero_tally(), "pages": 2, "text_regions": 2}), (
        "the direct wrapper must disclose fallback without leaking private tally fields")
    assert (actual, omissions, body[2].count(note)) == (
        [(0, 0, 2, [*PDF_NOT_CARRIED, note], ["Summary"], lines)] * 2,
        "\n".join("- " + item for item in [*PDF_NOT_CARRIED, note]), 0,
    ), "ambiguous cell claims require a single readable layout block and a page-specific disclosure"
