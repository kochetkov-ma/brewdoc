"""Synthetic physical cells, merged labels and partially ruled records."""

import pytest

from test_pdf_regressions import rule, source_lines, text_op

from brewdoc import selfcheck, service


def grid(xs, ys):
    return ("".join(rule(xs[0], y, xs[-1] - xs[0]) for y in ys)
            + "".join(rule(x, ys[-1], 0.5, ys[0] - ys[-1]) for x in xs))


def line(y, *fields):
    return "".join(text_op(x, y, value) for x, value in fields)


@pytest.mark.parametrize("drawing", [
    pytest.param(
        "".join(f"{x} {y} 80 28 re S\n" for x in (60, 140) for y in (672, 644, 614, 586))
        + "400 100 m 490 100 l S\n", id="outlines-beside-decoration"),
    pytest.param(
        grid((60, 140, 220), (700, 672, 644)) + grid((60, 140, 220), (642, 614, 586)),
        id="filled-rule-gap"),
])
def test_independent_grids_retain_the_empty_strip_between_them(tmp_path, drawing):
    # GIVEN two disjoint grids with only two points between them
    labels = (("Tray", "Count"), ("Blue", "23"), ("Stop", "Gate"), ("West", "14"))
    drawing += "".join(line(y, (66, a), (146, b)) for y, (a, b) in zip((682, 654, 624, 596), labels))
    path = tmp_path / "strips.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == ["Tray Count", "Blue 23", "Stop Gate", "West 14"], "the source contains both grids"
    # WHEN rendering closely adjacent outlines
    code, receipt, markdown = service.run(path)
    # THEN neither a decorative line nor edge snapping may join them
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 2, ["| Tray | Count |", "| --- | --- |", "| Blue | 23 |",
               "| Stop | Gate |", "| --- | --- |", "| West | 14 |"],
    ), "both physical grids must retain an independent header"


@pytest.mark.parametrize("gap", [1, 2, 3])
def test_side_by_side_grids_keep_their_vertical_gap(tmp_path, gap):
    # GIVEN two adjacent grids whose aligned horizontal rules stop at the gap
    drawing = (grid((60, 140, 220), (700, 672, 644)) + grid((220 + gap, 300 + gap, 380 + gap), (700, 672, 644))
               + line(682, (66, "Tray"), (146, "Count"), (228, "Stop"), (308, "Gate"))
               + line(654, (66, "Blue"), (146, "23"), (228, "West"), (308, "14")))
    path = tmp_path / "adjacent.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == ["Tray Count Stop Gate", "Blue 23 West 14"], "the tables share both baselines"
    # WHEN rendering gaps within the default snap tolerance
    code, receipt, markdown = service.run(path)
    # THEN the separate grids retain independent headers
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 2, ["| Tray | Count |", "| --- | --- |", "| Blue | 23 |",
               "| Stop | Gate |", "| --- | --- |", "| West | 14 |"],
    ), "an empty vertical strip keeps the grids independent"


def test_exterior_fields_stop_at_a_neighbouring_closed_grid(tmp_path):
    # GIVEN an open body beside an independent fully ruled table sharing its baselines
    drawing = (grid((60, 140, 220), (700, 680)) + rule(140, 620, 0.5, 60) + rule(60, 620, 160)
               + grid((350, 430, 510), (700, 680, 660, 640, 620))
               + line(686, (70, "Min"), (150, "Max"), (360, "Name"), (440, "Unit"))
               + line(666, (70, "A"), (150, "11"), (360, "Lamp"), (440, "lx"))
               + line(646, (70, "B"), (150, "22"), (360, "Oil"), (440, "m"))
               + line(626, (70, "C"), (150, "33"), (360, "Cord"), (440, "Ft")))
    path = tmp_path / "neighbors.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == [
        "Min Max Name Unit", "A 11 Lamp lx", "B 22 Oil m", "C 33 Cord Ft",
    ], "the baselines of the two tables must align"
    # WHEN recovering exterior fields from repeated positions
    code, receipt, markdown = service.run(path)
    # THEN the right hand table retains exclusive ownership of all its records
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 2, ["| Min | Max |", "| --- | --- |", "| A | 11 |", "| B | 22 |", "| C | 33 |",
               "| Name | Unit |", "| --- | --- |", "| Lamp | lx |", "| Oil | m |", "| Cord | Ft |"],
    ), "physical cells must take precedence over aligned exterior fields"


@pytest.mark.parametrize("scale,offset,boundary", [(1, 0, 200), (0.8, 70, 235)])
@pytest.mark.parametrize("separator,expected", [
    pytest.param(rule(0, 640, 0.2, 20), "| 27 | kg |", id="C2-active-rule"),
    pytest.param("", "| 27kg |  |", id="C3-span"),
])
def test_touching_value_and_unit_follow_only_the_active_ruling(tmp_path, scale, offset, boundary, separator, expected):
    # GIVEN the same sub-point gap with or without a vertical rule in the last band
    path = tmp_path / "mass.pdf"
    drawing = f"q {scale} 0 0 {scale} {offset} 0 cm\n" + grid((80, 320), (700, 680, 660, 640))
    drawing += f"q 1 0 0 1 {boundary} 0 cm\n" + rule(0, 660, 0.2, 40) + separator + "Q\n"
    drawing += line(686, (90, "Mass"), (boundary + 8, "Unit")) + line(666, (90, "15"), (boundary + 8, "g"))
    drawing += line(646, (boundary - 11.5, "27"), (boundary + 0.55, "kg")) + "Q\n"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == ["Mass Unit", "15 g", "27kg"], "plain extraction must fuse the touching glyphs"
    # WHEN rendering original glyphs under the physical grid
    code, receipt, markdown = service.run(path)
    # THEN the same text belongs to two fields or one spanning field
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 1, ["| Mass | Unit |", "| --- | --- |", "| 15 | g |", expected],
    ), "only a separator crossing the record may divide its glyphs"


@pytest.mark.parametrize("start,height,rows", [
    (640, 20, ["| 18kg |  | 11 |", "| 27 | kg | 22 |", "| 42kg |  | 33 |"]),
    (660, 20, ["| 18 | kg | 11 |", "| 27kg |  | 22 |", "| 42kg |  | 33 |"]),
    (640, 40, ["| 18 | kg | 11 |", "| 27 | kg | 22 |", "| 42kg |  | 33 |"]),
    (656, 6, ["| 18kg |  | 11 |", "| 27kg |  | 22 |", "| 42kg |  | 33 |"]),
])
def test_divider_coverage_changes_inside_one_physical_band(tmp_path, start, height, rows):
    # GIVEN three tightly set value-unit pairs with a partial divider
    drawing = (grid((60, 220, 300), (700, 680, 620)) + rule(140, 680, .5, 20) + rule(140, start, .5, height)
               + line(686, (70, "Mass"), (150, "Unit"), (230, "Total"))
               + line(666, (128.5, "18"), (140.55, "kg"), (230, "11"))
               + line(646, (128.5, "27"), (140.55, "kg"), (230, "22"))
               + line(626, (128.5, "42"), (140.55, "kg"), (230, "33")))
    path = tmp_path / "coverage.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == ["Mass Unit Total", "18kg 11", "27kg 22", "42kg 33"], "plain text joins all pairs"
    # WHEN rendering the independent baselines
    code, receipt, markdown = service.run(path)
    # THEN a separator applies only where it crosses a record
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 1, ["| Mass | Unit | Total |", "| --- | --- | --- |", *rows],
    ), "a divider cannot create a record or split a word outside its coverage"


@pytest.mark.parametrize("drawing,source,expected", [
    pytest.param(
        grid((80, 180, 280), (700, 680, 660)) + line(686, (90, "Item"), (190, "Amount"))
        + line(666, (90, "Glass Jar"), (190, "12 345")).replace("10 Tf", "10 Tf 50 Tz"),
        ["Item Amount", "Glass Jar 12 345"],
        ["| Item | Amount |", "| --- | --- |", "| Glass Jar | 12 345 |"], id="C1-condensed-spaces"),
    pytest.param(
        grid((80, 180, 280, 380), (700, 680, 600)) + line(686, (90, "Lot"), (190, "Stock"), (290, "Ordered"))
        + line(666, (117.215, "Alpha"), (190, "19")) + line(646, (119.715, "Beta"), (290, "8"))
        + line(626, (111.935, "Lambda"), (190, "20")),
        ["Lot Stock Ordered", "Alpha 19", "Beta 8", "Lambda 20"],
        ["| Lot | Stock | Ordered |", "| --- | --- | --- |", "| Alpha | 19 |  |", "| Beta |  | 8 |",
         "| Lambda | 20 |  |"], id="R1-centred-alternating-blanks"),
    pytest.param(
        grid((60, 220, 300), (700, 680, 660, 640)) + rule(140, 680, .5, 20)
        + line(686, (70, "Item"), (150, "Rate"), (230, "Total"))
        + line(666, (70, "Big"), (150, "Box"), (230, "11")) + line(646, (70, "Old"), (150, "Book"), (230, "22")),
        ["Item Rate Total", "Big Box 11", "Old Book 22"],
        ["| Item | Rate | Total |", "| --- | --- | --- |", "| Big Box |  | 11 |", "| Old Book |  | 22 |"],
        id="S1-repeated-span"),
    pytest.param(
        grid((60, 220, 300), (700, 680, 640)) + rule(140, 680, .5, 20) + rule(140, 640, .5, 20)
        + line(686, (70, "Mass"), (150, "Unit"), (230, "Total"))
        + line(666, (70, "Big"), (230, "11")) + line(646, (128.5, "27"), (140.55, "kg"), (230, "22")),
        ["Mass Unit Total", "Big 11", "27kg 22"],
        ["| Mass | Unit | Total |", "| --- | --- | --- |", "| Big |  | 11 |", "| 27 | kg | 22 |"],
        id="C2-partial-divider"),
    pytest.param(
        grid((80, 280), (700, 680, 615)) + rule(180, 680, .5, 20) + line(686, (90, "Name"), (190, "Code"))
        + line(666, (90, "Spot"), (277.5, "i")) + line(646, (90, "Light"), (277.5, "i")),
        ["Name Code", "Spot i", "Light i"],
        ["| Name | Code |", "| --- | --- |", "| Spot | i |", "| Light | i |"], id="R3-near-right-edge"),
    pytest.param(
        grid((80, 180, 280, 380), (700, 680, 600)) + line(686, (90, "Lot"), (190, "Stock"), (290, "Ordered"))
        + line(666, (90, "Alpha"), (190, "19")) + line(646, (90, "Beta"), (290, "8"))
        + line(626, (90, "Gamma"), (190, "20")),
        ["Lot Stock Ordered", "Alpha 19", "Beta 8", "Gamma 20"],
        ["| Lot | Stock | Ordered |", "| --- | --- | --- |", "| Alpha | 19 |  |", "| Beta |  | 8 |",
         "| Gamma | 20 |  |"], id="R1-alternating-blanks"),
    pytest.param(
        grid((80, 180, 280), (700, 680, 660, 640)) + line(686, (90, "Lot"), (190, "Count"))
        + line(666, (90, "Alpha"), (190, "12    345")) + line(646, (90, "Beta"), (190, "23    456")),
        ["Lot Count", "Alpha 12 345", "Beta 23 456"],
        ["| Lot | Count |", "| --- | --- |", "| Alpha | 12 345 |", "| Beta | 23 456 |"], id="C1-long-space"),
    pytest.param(
        grid((80, 180, 280), (700, 680, 610)) + line(686, (90, "Item"), (190, "Count"))
        + line(666, (90, "Glass"), (190, "12")) + line(654, (90, "test"))
        + line(642, (90, "tubes")) + line(628, (90, "Plates"), (190, "20")),
        ["Item Count", "Glass 12", "test", "tubes", "Plates 20"],
        ["| Item | Count |", "| --- | --- |", "| Glass test tubes | 12 |", "| Plates | 20 |"],
        id="R2-multiple-continuations"),
    pytest.param(
        grid((80, 140, 220, 300), (700, 680)) + rule(80, 610, 220) + rule(220, 610, .5, 70)
        + line(686, (90, "Item"), (150, "Size"), (230, "Count"))
        + line(666, (90, "Filter"), (150, "M"), (230, "12"))
        + line(642, (95, "Laboratory")) + line(630, (90, "glass"), (150, "S"), (230, "20")),
        ["Item Size Count", "Filter M 12", "Laboratory", "glass S 20"],
        ["| Item | Size | Count |", "| --- | --- | --- |", "| Filter | M | 12 |",
         "| Laboratory glass | S | 20 |"], id="R3-open-word"),
    pytest.param(
        grid((80, 205, 330), (700, 680, 660, 640, 620))
        + line(686, (90, "East"), (215, "West"))
        + line(666, (90, "2 500,45"), (215, "5 200.10"))
        + line(646, (90, "3 400,80"), (215, "7 125.90"))
        + line(626, (90, "1 001,25"), (215, "4 390.00")),
        ["East West", "2 500,45 5 200.10", "3 400,80 7 125.90", "1 001,25 4 390.00"],
        ["| East | West |", "| --- | --- |", "| 2 500,45 | 5 200.10 |",
         "| 3 400,80 | 7 125.90 |", "| 1 001,25 | 4 390.00 |"], id="C1-spaced-numbers"),
    pytest.param(
        grid((80, 140, 200, 260, 320, 380, 440), (700, 680, 660, 640))
        + line(686, (150, "Bin"), (270, "Stock"), (330, "Pending"))
        + line(666, (150, "A"), (270, "21")) + line(646, (150, "B"), (330, "30")),
        ["Bin Stock Pending", "A 21", "B 30"],
        ["|  | Bin |  | Stock | Pending |  |", "| --- | --- | --- | --- | --- | --- |",
         "|  | A |  | 21 |  |  |", "|  | B |  |  | 30 |  |"], id="C4-empty-columns"),
    pytest.param(
        grid((80, 350, 440), (700, 680, 660, 640)) + rule(170, 660, 0.5, 40) + rule(260, 660, 0.5, 40)
        + line(686, (90, "Part"), (180, "Qty"), (270, "Rate"), (360, "Amount"))
        + line(666, (90, "Plate"), (180, "3"), (270, "40"), (360, "120"))
        + line(646, (266, "Assembly subtotal"), (360, "120")),
        ["Part Qty Rate Amount", "Plate 3 40 120", "Assembly subtotal 120"],
        ["| Part | Qty | Rate | Amount |", "| --- | --- | --- | --- |", "| Plate | 3 | 40 | 120 |",
         "| Assembly subtotal |  |  | 120 |"], id="S1-right-aligned-subtotal"),
    pytest.param(
        grid((80, 170, 350, 440), (700, 660, 640)) + rule(170, 680, 180) + rule(260, 640, 0.5, 40)
        + line(686, (235, "Dimensions")) + line(676, (90, "Product"), (360, "Weight"))
        + line(666, (180, "Width"), (270, "Height"))
        + line(646, (90, "Widget"), (180, "120"), (270, "45"), (360, "8")),
        ["Dimensions", "Product Weight", "Width Height", "Widget 120 45 8"],
        ["| Product | Dimensions |  | Weight |", "| --- | --- | --- | --- |",
         "|  | Width | Height |  |", "| Widget | 120 | 45 | 8 |"], id="S2-header-tiers"),
    pytest.param(
        grid((80, 180, 280), (700, 680, 640)) + rule(180, 660, 100)
        + line(686, (90, "Rack"), (190, "Sample")) + line(666, (190, "Granite"))
        + line(656, (90, "North")) + line(646, (190, "Basalt")),
        ["Rack Sample", "Granite", "North", "Basalt"],
        ["| Rack | Sample |", "| --- | --- |", "| North | Granite |", "|  | Basalt |"], id="S3-vertical-label"),
    pytest.param(
        grid((80, 180, 280), (700, 680, 620)) + line(686, (90, "Stop"), (190, "Route"))
        + line(666, (90, "Hill"), (190, "Blue")) + line(646, (90, "Bay"), (190, "Red"))
        + line(626, (90, "Lake"), (190, "Green")),
        ["Stop Route", "Hill Blue", "Bay Red", "Lake Green"],
        ["| Stop | Route |", "| --- | --- |", "| Hill | Blue |", "| Bay | Red |", "| Lake | Green |"],
        id="R1-unruled-records"),
    pytest.param(
        grid((80, 170, 300, 390), (700, 680, 650, 630)) + line(686, (90, "Lot"), (180, "Item"), (310, "Count"))
        + line(668, (90, "A"), (180, "Blue"), (310, "30")) + line(656, (180, "filters"))
        + line(636, (90, "B"), (180, "Trays"), (310, "15")),
        ["Lot Item Count", "A Blue 30", "filters", "B Trays 15"],
        ["| Lot | Item | Count |", "| --- | --- | --- |", "| A | Blue filters | 30 |", "| B | Trays | 15 |"],
        id="R2-wrapped-description"),
    pytest.param(
        grid((80, 170, 260), (700, 680, 666, 650, 630)) + line(686, (90, "Item"), (180, "Stock"))
        + line(670, (90, "Optics")) + line(655, (90, "Prisms"), (180, "7"))
        + line(636, (90, "Lenses"), (180, "5")),
        ["Item Stock", "Optics", "Prisms 7", "Lenses 5"],
        ["| Item | Stock |", "| --- | --- |", "| Optics |  |", "| Prisms | 7 |", "| Lenses | 5 |"],
        id="R2-ruled-heading"),
    pytest.param(
        grid((160, 240, 320), (700, 680)) + rule(240, 620, 0.5, 60) + rule(160, 620, 160)
        + line(686, (80, "Station"), (170, "Min"), (250, "Max"), (345, "Unit"))
        + line(666, (80, "Hill"), (170, "10"), (250, "21"), (345, "C"))
        + line(646, (80, "Lake"), (170, "13"), (250, "25"), (345, "C"))
        + line(626, (80, "Bay"), (170, "18"), (250, "31"), (345, "C")),
        ["Station Min Max Unit", "Hill 10 21 C", "Lake 13 25 C", "Bay 18 31 C"],
        ["| Station | Min | Max | Unit |", "| --- | --- | --- | --- |", "| Hill | 10 | 21 | C |",
         "| Lake | 13 | 25 | C |", "| Bay | 18 | 31 | C |"], id="R3-partial-body"),
    pytest.param(
        grid((160, 240, 320), (700, 680)) + rule(240, 620, 0.5, 60) + rule(160, 620, 160)
        + line(686, (80, "Station"), (170, "Line"), (250, "Zone"), (345, "Access"))
        + line(666, (80, "Hill"), (170, "Red"), (250, "North"), (345, "Open"))
        + line(646, (80, "Lake"), (170, "Blue"), (250, "East"), (345, "Closed"))
        + line(626, (80, "Bay"), (170, "Green"), (250, "West"), (345, "Open")),
        ["Station Line Zone Access", "Hill Red North Open", "Lake Blue East Closed", "Bay Green West Open"],
        ["| Station | Line | Zone | Access |", "| --- | --- | --- | --- |", "| Hill | Red | North | Open |",
         "| Lake | Blue | East | Closed |", "| Bay | Green | West | Open |"], id="R3-text-fields"),
])
def test_physical_cell_positions_and_record_boundaries(tmp_path, drawing, source, expected):
    # GIVEN independently positioned labels, values and rules
    path = tmp_path / "records.pdf"
    path.write_bytes(selfcheck.synthetic_pdf([drawing]))
    assert source_lines(path) == source, "the text layer must expose the authored baselines"
    # WHEN rendering the complete page through the registered route
    code, receipt, markdown = service.run(path)
    # THEN structural blanks, merged labels and wrapped text retain their record associations
    assert (code, receipt["tables"], selfcheck.chapter_lines(markdown, "Page 1")) == (
        0, 1, expected,
    ), "every source field must appear once in its intended logical cell"
