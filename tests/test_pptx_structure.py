"""PowerPoint structure in Markdown: pictures, formulas, symbols, lists, inline formats, titles, objects and notes."""

import zipfile

import pytest

from brewdoc import common
from brewdoc.pptx import _render_presentation, render_presentation
from test_presentations import (A, P, base_parts, body, group, notes, paragraph, picture, pptx, relationship,
                                relationships, shape, slide, table)

MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
MATH = ('<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><m:f><m:num><m:r><m:t>a+b</m:t>'
        '</m:r></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath>')
IMAGE = 'Image: name="Photo"; size=120x80 EMU; alt="Alt"; caption="Caption"; '
SITE = "https://example.org/policy"
LINKS = (relationship("rWeb", "hyperlink", SITE, "External"), relationship("rSlide", "slide", "two.xml"),
         relationship("rInside", "hyperlink", "two.xml"),
         relationship("rNote", "hyperlink", "#_ftn1", "External"),
         relationship("rScript", "hyperlink", "javascript:alert(1)", "External"),
         relationship("rTwice", "hyperlink", SITE, "External"), relationship("rTwice", "hyperlink", "b", "External"))
LAYOUT, MASTER = "deck/slideLayouts/one.xml", "deck/slideMasters/one.xml"
LAYOUT_LINKS = "deck/slideLayouts/_rels/one.xml.rels"
NONE, DOT, TABS = "<a:buNone/>", '<a:buChar char="•"/>', "<a:tabLst><a:tab/></a:tabLst>"
PHOTO = "deck/media/photo.png"
TO_PHOTO = relationship("rPic", "image", "../media/photo.png")


def run(text, attributes="", inside=""):
    """Build one run with direct formatting and links or fonts inside its properties."""
    return "<a:r><a:rPr%s>%s</a:rPr><a:t>%s</a:t></a:r>" % (attributes and " " + attributes, inside, text)


def par(*runs, level=0, bullet=""):
    """Build one paragraph with a level and an optional bullet element; plain text becomes a run."""
    return '<a:p><a:pPr lvl="%d">%s</a:pPr>%s</a:p>' % (
        level, bullet, "".join(item if item.startswith("<") else run(item) for item in runs))


def auto(scheme, start=""):
    """Build an automatic number."""
    return '<a:buAutoNum type="%s"%s/>' % (scheme, start and ' startAt="%s"' % start)


def link(key):
    """Build the link of a run."""
    return '<a:hlinkClick r:id="%s"/>' % key


def content(*paragraphs, kind="", styles=""):
    """Build a placeholder with attributes `kind` and a list style of its own."""
    return shape("Content", *paragraphs, placeholder="x").replace('<p:ph type="x"/>', "<p:ph %s/>" % kind).replace(
        "<a:lstStyle/>", "<a:lstStyle>%s</a:lstStyle>" % styles)


def frame(uri, attributes):
    """Build a graphic frame without convertible content."""
    return ('<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="9" %s/></p:nvGraphicFramePr><a:graphic>'
            '<a:graphicData uri="http://schemas.openxmlformats.org/%s"/></a:graphic></p:graphicFrame>' % (attributes, uri))


def alternative(choice, *fallback):
    """Build one object in a new and, optionally, an old version."""
    return '<mc:AlternateContent xmlns:mc="%s"><mc:Choice Requires="a14">%s</mc:Choice>%s</mc:AlternateContent>' % (
        MC, choice, "".join("<mc:Fallback>%s</mc:Fallback>" % item for item in fallback))


def drawing(name, attributes, inside=""):
    """Build a connector, an ink drawing or a group with a name and descriptions."""
    return "<p:%s><p:nvPr><p:cNvPr id='8' %s/></p:nvPr>%s</p:%s>" % (name, attributes, inside, name)


def deck(tmp_path, *items, relations=(), hidden="", parts=()):
    """Write a presentation with one slide."""
    package = base_parts([("rId1", "slides/one.xml", False)])
    package["deck/slides/one.xml"] = slide(*items).replace("<p:sld ", '<p:sld show="%s" ' % (hidden or "1"), 1)
    package["deck/slides/_rels/one.xml.rels"] = relationships(*relations)
    return pptx(tmp_path / "one.pptx", {**package, **dict(parts)})


def text_of(rendered):
    """Return the slide text below its unit line."""
    return body(rendered[0]).split("\n", 3)[3]


@pytest.mark.parametrize(("picture_xml", "relations"), [
    pytest.param(picture("rPic").replace('<a:blip r:embed="rPic"/>', ""), (), id="no-blip"),
    pytest.param(picture(""), (), id="blank-id"),
    pytest.param(picture("rPic"), (), id="no-relationship"),
    pytest.param(picture("rPic"), (relationship("rPic", "image", ""),), id="blank-target"),
    pytest.param(picture("rPic"), (relationship("rPic", "image", "../media/none.png"),), id="no-part"),
    pytest.param(picture("rPic"), (relationship("rPic", "image", "NULL"),), id="null-target"),
])
def test_an_unusable_picture_keeps_its_slide(tmp_path, picture_xml, relations):
    # GIVEN a picture without usable image data before a paragraph
    path = deck(tmp_path, picture_xml, shape("Body", paragraph("Body")), relations=relations)
    # WHEN the slide is rendered
    text = text_of(_render_presentation(path))
    # THEN its name and descriptions stay, its data is named as missing and the text follows
    assert text == IMAGE + "source=missing; bytes=unknown\n\nBody\n", "one picture must not cost the whole presentation"


@pytest.mark.parametrize("wrap", [
    pytest.param(alternative, id="no-fallback"),
    pytest.param(lambda item: alternative(group(alternative("", item)), " "), id="fallback-inside-a-choice"),
])
@pytest.mark.parametrize("relations", [
    pytest.param([relationship("rPic", "chart", "../media/photo.png")], id="wrong-type"),
    pytest.param([relationship("rPic", "image", "../../../outside.png")], id="leaves-the-package"),
    pytest.param([TO_PHOTO, TO_PHOTO], id="id-twice"),
    pytest.param([TO_PHOTO], id="damaged-data"),
])
def test_a_picture_that_readers_may_leave_out_never_refuses(tmp_path, relations, wrap):
    # GIVEN a picture that only a newer reader is offered, with an unusable relationship or a wrong checksum
    path = deck(tmp_path, wrap(picture("rPic")), shape("Body", paragraph("Body")), relations=relations)
    with zipfile.ZipFile(path, "a", zipfile.ZIP_STORED) as package:
        package.writestr(PHOTO, "photo")
    path.write_bytes(path.read_bytes().replace(b"photo.pngphoto", b"photo.pngPHOTO"))
    # WHEN the slide is rendered
    text = text_of(_render_presentation(path))
    # THEN the slide stays complete and the picture keeps its place, name and descriptions
    assert text == IMAGE + "source=missing; bytes=unknown\n\nBody\n", (
        "a presentation that converts without this picture must convert with it")


@pytest.mark.parametrize(("items", "expected"), [
    pytest.param([alternative(
        content(par(run("The mean is "), "<a14:m xmlns:a14='urn:a14'>%s</a14:m>" % MATH), par("Second"), kind='idx="1"'),
        content(par(" "), kind='idx="1"').replace("<p:spPr/>", "<p:spPr><a:pic/></p:spPr>"))],
        "- The mean is (a+b)/2\n- Second\n", id="formula-with-a-picture-fallback"),
    pytest.param([shape("Body", par("Before ", "<m:oMathPara xmlns:m='urn:m'>%s%s</m:oMathPara>" % (MATH, MATH), "after"))],
                 "Before\n\n(a+b)/2\n\n(a+b)/2\n\nafter\n", id="display-formulas"),
    pytest.param([shape("Body", par("p ", run("\uf0a3", inside='<a:sym typeface="Symbol"/>'), " 0.05, ",
                                    run("\uf0e0", inside='<a:latin typeface="Wingdings"/>'),
                                    run(" word", inside='<a:sym typeface="Wingdings"/>')))],
                 "p ≤ 0.05, → word\n", id="symbol-fonts"),
    pytest.param([shape("Body", par(run("bold", 'b="1"'), " 10", run("-6", 'baseline="30000"'), " H",
                                    run("2", 'baseline="-25%"'), run(" old", 'strike="sngStrike"'), " ",
                                    run("plain", 'b="0" i="false" strike="noStrike"'), run(" 1", 'baseline="0"'), " ",
                                    run("it", 'i="true"')))],
                 "**bold** 10⁻⁶ H₂ ~~old~~ plain 1 *it*\n", id="direct-formats"),
    pytest.param([shape("Body", par(run("the ", inside=link("rWeb")), run("policy", 'b="1"', link("rWeb")), " ",
                                    run("next", inside=link("rSlide")), " ", run("in", inside=link("rInside")), " ",
                                    run("note", inside=link("rNote")), " ",
                                    run("run", inside=link("rScript")), " ", run("two", inside=link("rTwice")), " ",
                                    run("none", inside=link("rNone"))))],
                 "[the **policy**](%s) next in note run two none\n" % SITE, id="links"),
    pytest.param([shape("Body", par("# typed"), par("1. typed"), par("**not bold** &lt;b>"))],
                 "\\# typed\n\n1\\. typed\n\n\\*\\*not bold\\*\\* &lt;b>\n", id="typed-syntax"),
    pytest.param([content(par("a"), par("b", bullet="<a:buNone/>"), kind='idx="1"'), content(par("c"), kind='type="body"')],
                 "- a\n\nb\n\nc\n", id="placeholders-without-a-layout"),
    pytest.param([shape("Left", par("a", bullet='<a:buChar char="•"/>')), shape("Right", par("b", bullet='<a:buBlip/>')),
                  shape("Steps", par("c", bullet=auto("arabicPeriod")), par("Text"), par("☑", bullet='<a:buChar char=" "/>'))],
                 "- a\n\n* b\n\n1. c\n\nText\n\n☑\n", id="neighbouring-lists"),
    pytest.param([shape("Left", par("a", bullet=DOT)), shape("Right", par("b", level=1, bullet=DOT), par("c", bullet=DOT),
                                                             par("d", level=1, bullet=auto("arabicPeriod"))),
                  shape("Next", par("e", bullet=DOT))],
                 "- a\n\n* b\n\n- c\n  1. d\n\n* e\n", id="neighbouring-list-from-a-deeper-level"),
    pytest.param([shape("Tasks", *(par(text, bullet='<a:buFont typeface="%s"/><a:buChar char="%s"/>' % item) for text, item in (
        ("open", ("Wingdings", "\uf0a8")), ("done", ("Wingdings", "þ")), ("no", ("Wingdings", "ý")),
        ("dot", ("Wingdings", "§")), ("other font", ("Arial", "þ")))))],
        "- ☐ open\n- ☑ done\n- ☒ no\n- dot\n- other font\n", id="check-box-bullets"),
    pytest.param([table([[("H", {})], [("CELL", {})]]).replace(paragraph("CELL"), "".join((
        par("One", bullet=auto("arabicParenR")), par("Two", bullet=auto("arabicParenR")), par("dot", bullet='<a:buChar char="•"/>'),
        "<a:p>%s<a:br/>%s</a:p>" % (run("typed &lt;br>"), run("a|b", inside=link("rWeb"))))))],
        "| H |\n| --- |\n| 1) One<br>2) Two<br>dot<br>typed &lt;br><br>[a\\|b](%s) |\n" % SITE, id="cell-lines"),
    pytest.param([frame("drawingml/2006/chart", 'name="G" descr="Alt of frame"'),
                  group(frame("drawingml/2006/diagram", 'name="D" descr="a &quot;b&quot;" title="Flow"')),
                  frame("presentationml/2006/ole", ""), frame("office/drawing/2014/chartex", 'name="C"')],
                 'Chart: name="G"; alt="Alt of frame"\n\nDiagram: name="D"; alt="a &quot;b&quot;"; caption="Flow"\n\n'
                 'Object\n\nChart: name="C"\n',
                 id="objects"),
    pytest.param([picture("", name="a*b", descr='say "x"\n<i>')],
                 'Image: name="a\\*b"; size=120x80 EMU; alt="say &quot;x&quot; &lt;i>"; caption="Caption"; '
                 'source=missing; bytes=unknown\n', id="picture-names"),
    pytest.param([shape("Steps", par(" ", bullet=auto("arabicParenR")), par("a", bullet=auto("arabicParenR"))),
                  table([[("H", {})], [("CELL", {})]]).replace(paragraph("CELL"), par(" ", bullet=auto("arabicParenR")))],
                 "2. a\n\n| H |\n| --- |\n|  |\n", id="numbers-without-text"),
])
def test_slide_content_becomes_markdown(tmp_path, items, expected):
    # GIVEN shapes with one kind of structure or formatting
    path = deck(tmp_path, *items, relations=LINKS)
    # WHEN the slide is rendered
    text = text_of(_render_presentation(path))
    # THEN the text is complete and its structure reads as in every other format
    assert text == expected, "slide text must keep its meaning, order and structure"


UNPRINTED, UNNAMED = "alternative text of shapes with text", "shapes without text or alternative text"
ALT, FILL = 'name="N" descr="Alt text" title="Title"', "<p:spPr><a:blipFill/></p:spPr>"


@pytest.mark.parametrize(("item", "expected", "regions", "found"), [
    pytest.param(shape("N").replace('name="N"', ALT), 'Shape: name="N"; alt="Alt text"; caption="Title"\n\n', 1, [], id="shape"),
    pytest.param(group(drawing("cxnSp", 'name="A*" title="To &quot;B&quot;"')), 'Shape: name="A\\*"; caption="To &quot;B&quot;"\n\n', 1, [],
                 id="connector"),
    pytest.param(drawing("contentPart", 'name="Ink" descr="Signed"'), 'Shape: name="Ink"; alt="Signed"\n\n', 1, [], id="ink"),
    pytest.param(drawing("grpSp", 'descr="Flow"', shape("Box", par("a")) + drawing("cxnSp", 'name="L"')),
                 'Shape: alt="Flow"\n\na\n\n', 2, [UNNAMED + ": 1"], id="group"),
    pytest.param(group(shape("Box", par(" "))) + drawing("cxnSp", 'name="L" descr=" "') + content(par(" "), kind='idx="1"'),
                 "", 0, [UNNAMED + ": 2"], id="names-only"),
    pytest.param(shape("N", par("Alt"), par("text")).replace('name="N"', 'descr="Alt  text"'), "Alt\n\ntext\n\n", 1, [], id="same-text"),
    pytest.param(shape("N", par("Text")).replace('name="N"', ALT).replace("<p:spPr/>", FILL), "Text\n\n", 1,
                 ["picture fills: 1", UNPRINTED + ": 1"], id="shape-with-text"),
    pytest.param(content(par("Name"), kind='type="title"').replace('name="Content"', ALT), "", 0, [UNPRINTED + ": 1"], id="title"),
    pytest.param(table([[("H", {}), ("I", {"hMerge": "1"})], [("a", {"vMerge": "true"}), (" ", {"vMerge": "1"})]]).replace(
        "<p:nvGraphicFramePr/>", "<p:nvGraphicFramePr><p:cNvPr %s/></p:nvGraphicFramePr>" % ALT),
        "| H |  |\n| --- | --- |\n|  |  |\n\n", 0, [UNPRINTED + ": 1", "merged-away cells with text: 2"], id="table"),
])
def test_drawings_print_their_alternative_text_and_the_receipt_counts_the_rest(tmp_path, item, expected, regions, found):
    # GIVEN a drawing with or without text and alternative text before a paragraph
    path = deck(tmp_path, item, shape("Body", par("Body")))
    # WHEN the slide is rendered
    rendered = _render_presentation(path)
    # THEN alternative text stands in for missing text only, and nothing is lost silently
    assert (text_of(rendered), rendered[1]["text_regions"] - 1, list(rendered.found)) == (expected + "Body\n", regions, found), (
        "a drawing must be printed or counted")


@pytest.mark.parametrize(("paragraphs", "expected"), [
    pytest.param([(0, auto("arabicPeriod", "2")), (0, auto("arabicPeriod", "2")), (0, auto("arabicPeriod", "4"))],
                 ["2. ", "3. ", "4. "], id="start"),
    pytest.param([(0, auto("arabicPeriod")), (0, ""), (0, auto("arabicPeriod"))], ["1. ", "", "1. "], id="text-between"),
    pytest.param([(0, auto("arabicPeriod")), (1, ""), (0, auto("arabicPeriod"))], ["1. ", "", "2. "], id="deeper-text-between"),
    pytest.param([(0, auto("arabicPeriod")), (0, None), (0, auto("arabicPeriod"))], ["1. ", "2. "], id="blank-between"),
    pytest.param([(0, auto("arabicPeriod")), (1, auto("alphaLcPeriod")), (1, auto("alphaLcPeriod")), (0, auto("arabicPeriod")),
                  (1, auto("alphaLcPeriod"))], ["1. ", "   - a. ", "   - b. ", "2. ", "   - a. "], id="nested"),
    pytest.param([(0, auto("arabicPeriod")), (0, auto("romanUcParenBoth", "4"))], ["1. ", "- (IV) "], id="other-scheme"),
    pytest.param([(0, auto("alphaUcParenR", "26")), (0, auto("alphaUcParenR", "26"))], ["- Z) ", "- "], id="after-z"),
    pytest.param([(0, auto("circleNumDbPlain", "3")), (0, auto("thaiAlphaPeriod")), (0, auto("arabicPeriod", "x")),
                  (0, auto("thaiNumPeriod", "5"))], ["- 3 ", "- ", "- ", "5. "], id="other-digits-and-unknown-labels"),
])
def test_automatic_numbers_are_those_powerpoint_shows(tmp_path, paragraphs, expected):
    # GIVEN numbered paragraphs, plain ones and paragraphs without characters but with tab stops
    path = deck(tmp_path, shape("Body", *(par("" if bullet is None else "x", level=level, bullet=TABS if bullet is None else bullet)
                                          for level, bullet in paragraphs)))
    # WHEN the slide is rendered
    lines = [line for line in text_of(_render_presentation(path)).split("\n") if line]
    # THEN counting follows level, scheme and start, and an unknown label stays a bullet
    assert lines == [label + "x" for label in expected], "a wrong number is worse than none"


def layout(*shapes):
    """Build a slide layout."""
    return slide(*shapes).replace("p:sld ", "p:sldLayout ").replace("/p:sld>", "/p:sldLayout>")


def styles(*bullets):
    """Build list level properties for the first levels."""
    return "".join("<a:lvl%dpPr>%s</a:lvl%dpPr>" % (level, bullet, level) for level, bullet in enumerate(bullets, 1))


MASTER_XML = ('<p:sldMaster xmlns:p="%s" xmlns:a="%s"><p:cSld><p:spTree>%s</p:spTree></p:cSld><p:txStyles><p:bodyStyle>%s'
              '</p:bodyStyle></p:txStyles></p:sldMaster>') % (
    P, A, content(kind='type="body" idx="1"', styles=styles(auto("arabicPeriod"))), styles(DOT, DOT))
INHERITED = {
    LAYOUT_LINKS: relationships(relationship("rM", "slideMaster", "../slideMasters/one.xml")),
    LAYOUT: layout(content(kind='type="ftr" idx="4"', styles=styles(DOT)), content(kind='type="body" idx="4"', styles=styles(NONE)),
                   content(kind='type="pic"', styles=styles(NONE)), content(kind='idx="1"'),
                   content(kind='type="body" idx="2"', styles=styles(auto("alphaLcPeriod")))),
    MASTER: MASTER_XML}
TO_LAYOUT = relationship("rL", "slideLayout", "../slideLayouts/one.xml")


@pytest.mark.parametrize(("shape_xml", "parts", "expected", "unreadable"), [
    pytest.param(content(par("x"), kind='type="body" idx="4"'), {}, "x\n", [], id="layout-turns-bullets-off"),
    pytest.param(content(par("x"), kind='idx="4"'), {}, "x\n", [], id="index-shared-with-a-footer"),
    pytest.param(content(par("x"), kind='type="body" idx="99"'), {}, "x\n", [], id="first-of-the-same-type"),
    pytest.param(content(par("Title"), kind='type="title"') + content(par("x"), kind='type="ctrTitle"'), {}, "x\n", [],
                 id="second-title"),
    pytest.param(content(par("x"), kind='type="chart"'), {}, "1. x\n", [], id="unknown-type-without-index"),
    pytest.param(content(par("x"), kind='type="subTitle" idx="2"'), {}, "- a. x\n", [], id="same-index"),
    pytest.param(content(par("x"), kind='idx="99"'), {}, "1. x\n", [], id="same-type-then-master-shape"),
    pytest.param(content(par("x"), par("y", level=1), kind='idx="1"'), {}, "1. x\n   - y\n", [], id="master-text-style"),
    pytest.param(content(par("x"), kind='idx="1"', styles=styles(DOT)), {}, "- x\n", [], id="own-list-style"),
    pytest.param(content(par("x", bullet=NONE), kind='idx="1"'), {}, "x\n", [], id="own-paragraph"),
    pytest.param(shape("Box", par("x")), {LAYOUT: "<broken"}, "x\n", [], id="text-box-needs-no-layout"),
    pytest.param(content(par("x"), kind='idx="1"'), {LAYOUT: "<broken"}, "x\n", ["slide layout"], id="damaged-layout"),
    pytest.param(content(par("x"), kind='idx="1"'), {LAYOUT: "<wrong/>"}, "x\n", ["slide layout"], id="not-a-layout"),
    pytest.param(content(par("x"), kind='idx="2"'), {MASTER: "<broken"}, "- a. x\n", ["slide master"], id="damaged-master"),
    pytest.param(content(par("x"), kind='idx="1"'), {MASTER: MASTER_XML.replace(">", ">" + " " * 9_000, 1)}, "x\n", ["slide master"],
                 id="master-over-a-limit"),
    pytest.param(content(par("x"), kind='idx="2"'), {LAYOUT_LINKS: relationships(
        relationship("rM", "slideMaster", "../../../outside.xml"))}, "- a. x\n", ["slide master"], id="master-outside-the-package"),
    pytest.param(content(par("x"), kind='idx="2"'), {"deck/slides/_rels/one.xml.rels": relationships(
        relationship("rL", "slideLayout", "../../../outside.xml"))}, "x\n", ["slide layout"], id="layout-outside-the-package"),
])
def test_bullets_come_from_the_nearest_style_and_damage_never_refuses(
        tmp_path, monkeypatch, shape_xml, parts, expected, unreadable):
    # GIVEN a slide whose layout and master declare bullets, or are damaged, and limits its other parts just fit
    monkeypatch.setitem(common.ZIP_XML_LIMITS, "document_characters", 8_000)
    path = deck(tmp_path, shape_xml, relations=[TO_LAYOUT], parts={**INHERITED, **parts})
    # WHEN the slide is rendered
    rendered = _render_presentation(path)
    # THEN paragraph, shape, layout and master decide in this order and an unusable part is only named
    assert (text_of(rendered), rendered.found) == (expected, tuple("unreadable part: " + part for part in unreadable)), (
        "a slide must keep its text without its layout and get no bullet the layout turns off")


@pytest.mark.parametrize("limit", ["consumed_bytes", "total_elements", "total_characters"])
def test_optional_parts_never_use_up_the_limits_of_later_slides(tmp_path, monkeypatch, limit):
    # GIVEN a budget that two slides use up without layout and photo, the second one larger than these
    parts = base_parts([("rId1", "slides/one.xml", False), ("rId2", "slides/two.xml", False)])
    for name, count in (("one", 1), ("two", 500)):
        parts["deck/slides/%s.xml" % name] = slide(content(*[par("x")] * count, kind='idx="1"'), alternative(picture("rPic")))
        parts["deck/slides/_rels/%s.xml.rels" % name] = relationships(TO_LAYOUT, TO_PHOTO)
    path, spent = pptx(tmp_path / "two.pptx", {**parts, LAYOUT: "<broken"}), []
    charge = common._ZipBudget.charge
    monkeypatch.setattr(common._ZipBudget, "charge", lambda self, key, amount, part: (
        charge(self, key, amount, part), spent.append(getattr(self, key)) if key == limit and part != LAYOUT else None))
    _render_presentation(path)
    monkeypatch.setitem(common.ZIP_XML_LIMITS, limit, spent[-1])
    # WHEN the same slides have a readable layout and photo
    rendered = _render_presentation(pptx(tmp_path / "limited.pptx", {**parts, **INHERITED, PHOTO: "photo" * 900}))
    # THEN both slides convert, because every required part is read first
    assert (rendered[1]["text_regions"], rendered.found) == (4, ("unreadable part: slide layout",)), (
        "an optional part must not make a presentation refuse that converts without it")


@pytest.mark.parametrize(("damaged", "unread"), [
    pytest.param([], [], id="readable"), pytest.param([MASTER], [], id="damaged-master"),
    pytest.param([LAYOUT], [LAYOUT_LINKS, MASTER], id="damaged-layout"),
])
def test_every_part_is_read_once_and_stays_charged(tmp_path, monkeypatch, damaged, unread):
    # GIVEN two slides with one layout and master, two linked shapes in the notes, and optional parts that may be damaged
    names, budgets, charges = ("one", "two"), [], []
    parts = base_parts([("rId%s" % name, "slides/%s.xml" % name, False) for name in names])
    linked = content(par(run("x", inside=link("rWeb"))), kind='type="body"')
    for name in names:
        parts["deck/slides/%s.xml" % name] = slide(content(par("x"), kind='idx="1"'), content(par("y"), kind='idx="2"'))
        parts["deck/slides/_rels/%s.xml.rels" % name] = relationships(
            TO_LAYOUT, relationship("rNotes", "notesSlide", "../notesSlides/%s.xml" % name))
        parts["deck/notesSlides/%s.xml" % name] = notes(linked, linked)
        parts["deck/notesSlides/_rels/%s.xml.rels" % name] = relationships(*LINKS)
    parts = {**parts, **INHERITED, **dict.fromkeys(damaged, "<broken" + " " * 200)}
    charge = common._ZipBudget.charge
    monkeypatch.setattr(common._ZipBudget, "charge", lambda self, key, amount, part: (
        charge(self, key, amount, part), budgets.append(self), charges.append((part, amount)) if key == "consumed_bytes" else None))
    # WHEN the slides are rendered
    _render_presentation(pptx(tmp_path / "two.pptx", parts))
    # THEN no part is read again, and a failed read counts like any other
    sizes = sorted((name, len(text.encode())) for name, text in parts.items() if name not in unread)
    assert (sorted(charges), budgets[-1].consumed_bytes) == (sizes, sum(size for _name, size in sizes)), (
        "many shapes or damaged parts must not multiply the work of one presentation")


@pytest.mark.parametrize(("background", "found"), [
    pytest.param("<p:bgPr><a:blipFill><a:blip/></a:blipFill><a:effectLst/></p:bgPr>", ("picture backgrounds: 1",), id="picture"),
    pytest.param("<p:bgPr><a:solidFill/><a:effectLst/></p:bgPr>", (), id="color"),
    pytest.param('<p:bgRef idx="1001"/>', (), id="theme"),
])
def test_a_picture_behind_a_slide_is_counted(tmp_path, background, found):
    # GIVEN a slide with text on a background of its own
    xml = slide(shape("Body", par("Text"))).replace("<p:spTree>", "<p:bg>%s</p:bg><p:spTree>" % background, 1)
    # WHEN the slide is rendered
    rendered = _render_presentation(deck(tmp_path, parts={"deck/slides/one.xml": xml}))
    # THEN only a picture, which may hold content, is named in the receipt
    assert (text_of(rendered), rendered.found) == ("Text\n", found), "a picture must not disappear without a word"


@pytest.mark.parametrize(("title", "hidden", "label", "markdown", "repeated"), [
    pytest.param([run("Sales", 'b="1"'), "<a:br/>", run("H"), run("2", 'baseline="-25000"'), "</a:p><a:p>",
                  run("2026", inside=link("rScript")), run(" ", 'strike="sngStrike"')], "", "Sales H₂ 2026",
                 "Sales H₂ 2026", False, id="plain"),
    pytest.param([run("Read "), run("the policy", inside=link("rWeb"))], "0", "Read the policy (hidden)",
                 "Read [the policy](%s) (hidden)" % SITE, True, id="link"),
    pytest.param([run("Old", 'strike="dblStrike"'), run(" new", inside=link("rSlide"))], "", "Old new",
                 "~~Old~~ new", True, id="struck"),
    pytest.param([" "], "false", "Untitled (hidden)", None, False, id="blank"),
])
def test_titles_label_their_slide_and_repeat_only_hidden_markup(tmp_path, title, hidden, label, markdown, repeated):
    # GIVEN a slide title with line breaks, scripts, a link or struck text
    path = deck(tmp_path, content("<a:p>%s</a:p>" % "".join(item if item.startswith("<") else run(item) for item in title),
                                  kind='type="title"'), relations=LINKS, hidden=hidden)
    # WHEN the slide is rendered
    rendered = _render_presentation(path)
    # THEN the unit line quotes plain text, and markup it cannot show follows it once
    expected = ['<a id="brewdoc-slide-000001"></a>', '## Slide 1: "%s"' % label] + ["", markdown] * repeated
    assert (body(rendered[0]).rstrip().split("\n"), rendered.outline) == (
        expected, ((1, 0, markdown), *[(3, -1, None)] * repeated)), "a title must stay complete and appear once"


def test_date_footer_and_slide_number_are_counted_instead_of_repeated(tmp_path):
    # GIVEN a slide with the three repeating placeholders, one of them blank, and a text
    path = deck(tmp_path, *(content(par(text), kind='type="%s"' % kind) for kind, text in (
        ("dt", "1/2/2026"), ("ftr", "Confidential"), ("ftr", " "), ("sldNum", "7"))), shape("Body", par("Text")))
    # WHEN the slide is rendered
    rendered = _render_presentation(path)
    # THEN only the text is printed and the receipt counts what was dropped
    dropped = {key: count for key, count in rendered[1]["dropped"].items() if count}
    assert (text_of(rendered), dropped) == ("Text\n", {"running_heads": 2, "page_numbers": 1}), (
        "text that repeats on every slide must be dropped visibly")


def test_ascii_output_keeps_the_value_of_formulas(tmp_path):
    # GIVEN a formula with signs that ASCII lacks in the title, on its own line, in a cell and in the notes of a slide
    formula = MATH.replace("a+b", "2½·√2≮π")
    grid = table([[("cell", {})]]).replace(paragraph("cell"), par(formula))
    path = deck(tmp_path, content(par(formula, " 10⁶"), kind='type="title"'),
                shape("Body", par("m", run("2", 'baseline="30000"'), "<m:oMathPara xmlns:m='urn:m'>%s</m:oMathPara>" % formula)),
                grid,
                relations=[relationship("rNotes", "notesSlide", "../notesSlides/notes.xml")],
                parts={"deck/notesSlides/notes.xml": notes(content(par(formula), kind='type="body"'))})
    # WHEN the legacy wrapper renders it
    markdown, tally = render_presentation(path)
    # THEN each place names the signs, and nothing counts as lost
    text = "(2 1/2\\*sqrt 2\\[not less-than\\]pi)/2"
    assert (body(markdown).split("\n", 1)[1], tally["dropped"]["non_ascii_replaced"]) == (
        '## Slide 1: "%s 10^6"\n\nm^2\n\n%s\n\n| %s |\n| --- |\n\nSpeaker notes:\n\n%s\n' % (text, text, text, text), 0), (
        "another value must never replace a formula")


@pytest.mark.parametrize(("inside", "relations", "expected", "found"), [
    pytest.param(link("rWeb"), relationships(LINKS[0]),
                 "Speaker notes:\n\nSee [policy](%s)\n\n1. First\n2. Second\n" % SITE, (), id="read"),
    pytest.param(link("rWeb"), "<broken", "Speaker notes:\n\nSee policy\n\n1. First\n2. Second\n",
                 ("unreadable part: relationships",), id="damaged"),
    pytest.param("", "<broken", "Speaker notes:\n\nSee policy\n\n1. First\n2. Second\n", (), id="nothing-lost"),
])
def test_speaker_notes_keep_paragraphs_lists_and_links(tmp_path, inside, relations, expected, found):
    # GIVEN notes with a run that may be a link, a numbered list and their own relationships
    spoken = notes(content(par("See ", run("policy", inside=inside)), par("First", bullet=auto("arabicPeriod")),
                           par("Second", bullet=auto("arabicPeriod")), kind='type="body"'))
    path = deck(tmp_path, relations=[relationship("rNotes", "notesSlide", "../notesSlides/notes.xml")],
                parts={"deck/notesSlides/notes.xml": spoken, "deck/notesSlides/_rels/notes.xml.rels": relations})
    # WHEN the slide is rendered
    rendered = _render_presentation(path)
    # THEN every paragraph is a block of its own and damaged relationships cost only the link
    assert (text_of(rendered), rendered.found) == (expected, found), "notes must read like the slide text"
