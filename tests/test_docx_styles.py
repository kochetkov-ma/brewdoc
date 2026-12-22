"""Word heading levels, list kinds and literal labels from synthetic styles and numbering parts."""

import xml.etree.ElementTree as ET

import pytest

from brewdoc._docx_styles import WordParagraph, WordStyles
from test_documents import STRICT, TRANSITIONAL


def part(name, *children, namespace=TRANSITIONAL):
    """Parse one package part from its direct children."""
    return ET.fromstring('<w:%s xmlns:w="%s">%s</w:%s>' % (name, namespace, "".join(children), name))


def values(**settings):
    """Write one w:val element per setting, in order."""
    return "".join('<w:%s w:val="%s"/>' % item for item in settings.items())


def style(style_id, name, numbers="", *, kind="paragraph", default=0, outline="", **settings):
    """Declare one style with optional numbering and outline level."""
    return '<w:style w:type="%s" w:default="%d" w:styleId="%s">%s<w:pPr>%s%s</w:pPr></w:style>' % (
        kind, default, style_id, values(name=name, **settings),
        "<w:numPr>%s</w:numPr>" % numbers if numbers else "", outline and values(outlineLvl=outline))


def level(index, text, form="decimal", start=1, extra=""):
    """Declare one list level."""
    return '<w:lvl w:ilvl="%s">%s%s%s</w:lvl>' % (index, values(start=start, numFmt=form), extra, values(lvlText=text))


def plain_level(form, start):
    """Declare a first level from ready format XML."""
    return '<w:lvl w:ilvl="0">%s%s%s</w:lvl>' % (values(start=start), form, values(lvlText="(%1)"))


def abstract(key, *children):
    """Declare one shared list definition."""
    return '<w:abstractNum w:abstractNumId="%s">%s</w:abstractNum>' % (key, "".join(children))


def instance(key, definition, *overrides):
    """Declare one numbering instance."""
    return '<w:num w:numId="%s">%s%s</w:num>' % (key, values(abstractNumId=definition), "".join(overrides))


def override(index, content=""):
    """Override one level of an instance."""
    return '<w:lvlOverride w:ilvl="%s">%s</w:lvlOverride>' % (index, content)


def paragraph(properties="", namespace=TRANSITIONAL):
    """Build one paragraph from its direct properties."""
    return part("p", "<w:pPr>%s</w:pPr>" % properties, namespace=namespace)


def direct(number, index):
    """Number one paragraph without a style."""
    return "<w:numPr>%s</w:numPr>" % values(ilvl=index, numId=number)


OUTLINE = [level(0, "%1."), level(1, "%1.%2."), level(2, "%1.%2.%3.")]
MIXED = [level(0, "%1", "upperRoman"), level(1, "%1.%2", "lowerLetter")]
ITEMS = {"%d:%d" % (number, index): direct(number, index) for number in (1, 2, 7) for index in (0, 1, 2, 9)}
ITEMS.update({"1:x": direct(1, "x"), "2:x": direct(2, "x"), "x:0": direct("x", 0),
              "Unnamed": "<w:pStyle/>"})
ITEMS.update((name, values(pStyle=name)) for name in (
    "Clause", "Second", "Derived", "Off", "Broken", "Rootless", "Untyped"))
CUSTOM = ('<m:AlternateContent xmlns:m="http://schemas.openxmlformats.org/markup-compatibility/2006">'
         '<m:Choice Requires="w14"><w:numFmt w:val="custom" w:format="%s"/></m:Choice>'
         '<m:Fallback><w:numFmt w:val="upperRoman"/></m:Fallback></m:AlternateContent>')


@pytest.mark.parametrize("declared,properties,heading", [
    ([style("berschrift1", "heading 1")], values(pStyle="berschrift1"), 1),
    ([style("2", "Heading 2")], values(pStyle="2"), 2),
    ([style("Own", "Clause", basedOn="Mid"), style("Mid", "Mid", basedOn="T3"), style("T3", "heading 3")],
     values(pStyle="Own"), 3),
    ([style("A", "First", basedOn="B"), style("B", "Second", basedOn="A", outline="3")], values(pStyle="A"), 4),
    ([style("A", "First", basedOn="A")], values(pStyle="A"), 0),
    ([style("A", "Plain", basedOn="H", outline="9"), style("H", "heading 1")], values(pStyle="A"), 0),
    ([style("A", "Plain", basedOn="H"), style("H", "heading 1")], values(pStyle="A", outlineLvl=9), 0),
    ([style("H", "heading 1", outline="4")], values(pStyle="H", outlineLvl=7), 1),
    ([style("N", "Normal", default=1, outline="1")], "", 2),
    ([], values(outlineLvl=0), 1),
    ([style("A", "Plain", outline="10")], values(pStyle="A", outlineLvl="x"), 0),
    ([style("Titel", "Title")], values(pStyle="Titel"), 1),
    ([style("Sub", "Subtitle", basedOn="Titel"), style("Titel", "Title")], values(pStyle="Sub"), 0),
    ([style("T", "TOC Heading", basedOn="H"), style("H", "heading 1")], values(pStyle="T"), 0),
    ([style("", "heading 1")], "<w:pStyle/>", 0),
    ([], values(pStyle="Heading3"), 3),
    ([], values(pStyle="Title"), 1),
    ([], values(pStyle="Heading0"), 0),
], ids=["localized-id", "capitalized-name", "style-chain", "loop-with-outline", "self-loop", "style-outline-9",
        "direct-outline-9", "name-before-outline", "default-style", "direct-outline", "invalid-outline", "title",
        "title-not-inherited", "contents-heading", "empty-style-id", "undefined-heading", "undefined-title", "undefined-other"])
def test_heading_level_uses_names_before_outline_levels(declared, properties, heading):
    # GIVEN a styles part and one paragraph.
    reader = WordStyles(part("styles", *declared), None)
    # WHEN the paragraph is classified.
    result = reader.next_paragraph(paragraph(properties))
    # THEN the nearest declaration decides, and Title counts only on the paragraph's own style.
    assert result == WordParagraph(heading), "heading level must follow the style chain exactly"


@pytest.mark.parametrize("numbering,walk,labels", [
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 1:1 1:1 1:2 1:0 1:1", "1.|1.1.|1.2.|1.2.1.|2.|2.1."),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:1 1:0 1:2 1:1", "1.1.|2.|2.1.1.|2.2."),
    ([abstract(0, *OUTLINE), instance(1, 0), instance(2, 0)], "1:0 2:0 1:0", "1.|2.|3."),
    ([abstract(0, *OUTLINE), instance(1, 0), instance(2, 0, override(0, values(startOverride=5)))],
     "1:0 2:0 1:0 2:0", "1.|5.|6.|7."),
    ([abstract(0, *OUTLINE), instance(1, 0, override(1, values(startOverride=5)))],
     "1:0 1:1 1:1 1:0 1:1", "1.|1.5.|1.6.|2.|2.5."),
    ([abstract(0, *OUTLINE), instance(1, 0, override(0, values(startOverride=5)))],
     "1:1 1:0 1:1", "5.1.|5.|5.1."),       # known limit: Word's own numbers are not proven here
    ([abstract(0, *OUTLINE), instance(1, 0), instance(2, 0, override(1))], "1:0 2:1 1:1", "1.|1.0.|1.1."),
    ([abstract(0, *OUTLINE), instance(1, 0), instance(2, 0, override(0, level(0, "%1)", "upperLetter", 9)))],
     "1:0 2:0 1:0", "1.|B)|3."),
    ([abstract(0, *OUTLINE[:2], level(2, "%3)", extra=values(lvlRestart=0))), instance(1, 0)],
     "1:2 1:0 1:2 1:1 1:2", "1)|2.|2)|2.2.|3)"),
    ([abstract(0, *OUTLINE[:2], level(2, "%3)", extra=values(lvlRestart=1))), instance(1, 0)],
     "1:0 1:2 1:1 1:2 1:0 1:2", "1.|1)|1.2.|2)|2.|1)"),
    ([abstract(0, *MIXED, level(2, "%1.%2.%3", extra="<w:isLgl/>")), instance(1, 0)], "1:0 1:1 1:2", "I|I.a|1.1.1"),
    ([abstract(0, *MIXED, level(2, "%1.%2.%3", extra=values(isLgl=1))), instance(1, 0)], "1:2", "1.1.1"),
    ([abstract(0, *MIXED, level(2, "%1.%2.%3", extra=values(isLgl=0))), instance(1, 0)], "1:2", "I.a.1"),
    ([abstract(0, level(0, "Article %1.", "upperRoman"), level(1, "Section %1.%2", "decimalZero", 1, "<w:isLgl/>")),
      instance(1, 0)], "1:0 1:1", "Article I.|Section 1.01"),
    ([abstract(0, level(0, "Part", "none"), level(1, "§%1.%2", extra="<w:isLgl/>")), instance(1, 0)],
     "1:0 1:1", "Part|§.1"),
    ([abstract(0, level(0, "%1.", "hex"), level(1, "§%1.%2", extra="<w:isLgl/>")), instance(1, 0)],
     "1:0 1:1", "|§1.1"),
    ([abstract(0, level(0, "%1.", "x"), level(1, "§%1.%2", extra="<w:isLgl/>")), instance(1, 0)], "1:0 1:1", "|"),
    ([abstract(0, plain_level(CUSTOM % "001, 002, 003, ...", 1), level(1, "§%1.%2", extra="<w:isLgl/>")),
      instance(1, 0)], "1:0 1:1", "|"),
    ([abstract(0, plain_level(CUSTOM % "α, β, γ, ...", 1), level(1, "§%1.%2", extra="<w:isLgl/>")), instance(1, 0)],
     "1:0 1:1", "(α)|"),
    ([abstract(0, level(0, "%1.%2"), level(1, "%1-%2")), instance(1, 0)], "1:0 1:0 1:1", "||2-1"),
    ([abstract(0, level(0, "%1.", start=3), level(1, "%2)")), instance(2, 0, override(
        0, level(0, "%1)", "upperLetter", 9)), override(1, level(1, "%2)", extra=values(lvlRestart=0))))],
     "2:0 2:1 2:0 2:1", "C)|1)|D)|1)"),
    ([abstract(0, level(0, "%1.", "hex"), *OUTLINE[1:2], level(2, "%2-%3")), instance(1, 0)],
     "1:0 1:1 1:2", "||1-1"),
    ([abstract(0, level(0, "%1.", start="x"), level(1, "%1.%2."), level(2, "%3)")), instance(1, 0)],
     "1:0 1:1 1:2 1:2 1:0 1:2", "||1)|2)||1)"),
    ([abstract(0, *OUTLINE[1:2], level(2, "%2-%3")), instance(1, 0)], "1:1 1:2", "|1-1"),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 1:x 1:0", "1.||"),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 1:9 1:0", "1.||"),
    ([abstract(0, *OUTLINE[:1], level(1, "%2)")), instance(1, 0)], "1:0 1:1 1:x 1:1 1:0 1:1", "1.|1)||||1)"),
    ([abstract(0, *OUTLINE[:2], level(2, "%3)", extra=values(lvlRestart=0))), instance(1, 0)],
     "1:2 1:x 1:0 1:2", "1)|||"),
    ([abstract(0, *OUTLINE), instance(1, 0), instance(2, 0, override(0, values(startOverride=5)))],
     "1:0 1:x 2:0 1:0", "1.||5.|6."),
    ([abstract(0, *OUTLINE), instance(2, 0, override(0, values(startOverride=5)))], "2:x 2:0", "|"),
    ([abstract(0, *OUTLINE), abstract(3, *OUTLINE), instance(1, 0), instance(7, 3)],
     "1:0 7:0 1:x 7:0 1:0", "1.|1.||2.|"),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 x:0 1:0", "1.||"),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 Broken 1:0", "1.||"),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 Unnamed 1:0", "1.||"),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 Rootless 1:0", "1.||"),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 Untyped 1:0", "1.|2.|3."),
    ([abstract(0, *OUTLINE), instance(1, 0), instance("x", 0)], "1:0 Off 1:0 2:0 1:0", "1.||2.||"),
    ([abstract(0, *OUTLINE), instance(1, 0), instance(2, "x")], "1:0 2:0 1:0", "1.||"),
    ([abstract(0, *OUTLINE), instance(1, 0)], "1:0 2:0 1:0", "1.||2."),
    ([abstract(0, level(0, "•", "bullet"), level(1, "%2)")), instance(1, 0)], "1:1 x:0 1:0 1:1", "1)||•|"),
    ([abstract(0, *OUTLINE[:1], level(1, "%1-%2", start="x", extra=values(pStyle="Clause"))), instance(1, 0)],
     "1:0 Clause 1:0", "1.||2."),
    ([abstract(0, *OUTLINE[:1], level("x", "%1-%2", extra=values(pStyle="Clause"))), instance(1, 0)],
     "1:0 Clause 1:0", "1.||"),
    ([abstract(0, *OUTLINE[:1], level(1, "%1-%2", extra="<w:pStyle/>")), instance(1, 0)], "1:0 Clause 1:0", "1.||"),
    ([abstract(0, *OUTLINE), instance(1, 0, override(1, level(1, "%1-%2", extra=values(pStyle="Clause"))))],
     "1:0 Clause 1:0", "1.|2.|3."),        # known limit: only the shared definition links styles
    ([abstract(0, *OUTLINE[:1], level(1, "%2", extra=values(pStyle="Clause"))),
      instance(1, 0, override(1, level(1, "%1-%2")))], "1:0 Clause 1:0", "1.|1-1|2."),
    ([abstract(0, *OUTLINE[:1], level(1, "%2)")), instance(1, 0), instance(2, 0, override(1, values(startOverride="x")))],
     "1:0 1:1 2:0 1:1", "1.|1)|2.|"),
    ([abstract(0, level(0, "•", "bullet"), level(1, "%2)")), instance(1, 0)], "1:1 1:x 1:1 1:0", "1)|||•"),
    ([abstract(0, *OUTLINE), instance(1, 0), instance(2, 0, override(0, values(startOverride="x")))],
     "1:0 2:0 1:0", "1.||"),
    ([abstract(0, *OUTLINE), instance(1, 0), instance(2, 0, override("x", values(startOverride=5)))],
     "1:0 2:0 1:0", "1.||"),
    ([abstract(0, '<w:lvl w:ilvl="0"><w:lvlText w:val="%1."/></w:lvl>'), instance(1, 0)], "1:0 1:0", "0.|1."),
    ([abstract(0, *OUTLINE), instance(1, 0), instance(0, 0)],
     "Clause Derived Clause Second Off Clause", "1.|1.1.|2.|2.1.||3."),
    ([abstract(0, *OUTLINE[:1], level(1, "%1-%2", extra=values(pStyle="Clause"))), instance(1, 0)],
     "Clause Second", "1-1|1-2"),
    ([abstract(0, *OUTLINE), instance(7, 0), abstract(3, values(numStyleLink="Legal")), instance(1, 3)],
     "7:0 1:0 1:0 7:0", "1.|1.|2.|2."),
    ([abstract(0, values(styleLink="Gone"), *OUTLINE), abstract(3, values(numStyleLink="Gone")), instance(1, 3)],
     "1:0 1:1", "1.|1.1."),
], ids=["nested", "skipped-level-counts", "shared-definition", "start-override-once", "start-override-again-below",
        "start-override-after-skipped-level", "empty-override", "level-override", "never-restart", "restart-after-first-level", "legal", "legal-on",
        "legal-off", "legal-keeps-zero", "legal-keeps-none", "legal-named", "legal-unknown", "legal-custom",
        "legal-custom-letters", "deeper-placeholder", "override-ignores-start-and-restart",
        "unsupported-parent", "malformed-start", "undefined-parent", "malformed-level", "level-out-of-range",
        "restart-by-higher-level", "no-restart-below", "restart-by-other-override", "own-override-may-be-used",
        "other-list-unaffected", "unreadable-list", "unreadable-list-of-style",
        "unnamed-style", "unnamed-base-style", "untyped-style",
        "unreadable-instance", "unreadable-definition", "undefined-list", "no-restart-but-bullets",
        "linked-style-malformed-start", "linked-style-malformed-level", "linked-style-unnamed",
        "override-style-link-ignored", "linked-style-level-override",
        "damaged-in-other-instance", "bullet-needs-no-number", "malformed-start-override",
        "malformed-override-level", "missing-start", "style-numbering", "level-linked-style", "list-style-link",
        "list-style-by-definition"])
def test_labels_follow_shared_counters(numbering, walk, labels):
    # GIVEN list definitions and paragraph styles that use instance 1. In a walk, 2:1 is instance 2, level 1.
    declared = [style("Clause", "Clause", values(numId=1)), style("Second", "Second", values(ilvl=1), basedOn="Clause"),
                style("Derived", "Derived", basedOn="Second"), style("Off", "Off", values(numId=0), basedOn="Clause"),
                style("Legal", "Legal", values(numId=7), kind="numbering"),
                style("Broken", "Broken", values(numId="x")), style("Rootless", "Rootless", basedOn=""),
                style("Untyped", "Untyped", values(numId=1), kind="")]
    reader = WordStyles(part("styles", *declared), part("numbering", *numbering))
    # WHEN every paragraph is read in order.
    result = [reader.next_paragraph(paragraph(ITEMS[name])).label for name in walk.split()]
    # THEN every label is exact, and damaged or unsupported input gives none.
    assert result == labels.split("|"), "labels must be exact, and empty where they are unknown"


@pytest.mark.parametrize("form,number,label", [
    *((values(numFmt=form), number, label) for form, number, label in [
        ("decimal", 12, "(12)"), ("decimalZero", 7, "(07)"), ("decimalZero", 10, "(10)"),
        ("lowerLetter", 26, "(z)"), ("lowerLetter", 28, "(bb)"), ("upperLetter", 53, "(AAA)"),
        ("lowerRoman", 1994, "(mcmxciv)"), ("upperRoman", 49, "(XLIX)"), ("ordinal", 1, "(1st)"),
        ("ordinal", 22, "(22nd)"), ("ordinal", 103, "(103rd)"), ("ordinal", 112, "(112th)"), ("none", 3, "()"),
        ("japaneseCounting", 3, "(3)"), ("decimalEnclosedCircle", 3, "(3)"), ("cardinalText", 3, "(3)")]),
    (CUSTOM % "α, β, γ, ...", 2, "(β)"),
    ("", 7, "(7)"),
])
def test_number_formats_write_the_literal_label(form, number, label):
    # GIVEN one list level with a declared, alternative or missing number format.
    reader = WordStyles(None, part("numbering", abstract(0, plain_level(form, number)), instance(1, 0)))
    # WHEN its first paragraph is numbered.
    result = reader.next_paragraph(paragraph(direct(1, 0)))
    # THEN other digits and number words stay decimal, and the rest is literal.
    assert result == WordParagraph(0, "number", label, 0), "number format must produce the exact label"


@pytest.mark.parametrize("form,number", [
    *((values(numFmt=form), 3) for form in ("hex", "chicago", "russianLower", "hebrew1", "aiueo", "dollarText", "x", "")),
    (CUSTOM % "001, 002, 003, ...", 7), ("<w:numFmt/>", 3),
    (values(numFmt="lowerLetter"), 781), (values(numFmt="lowerLetter"), 0), (values(numFmt="upperRoman"), 4000),
    (values(numFmt="upperRoman"), 0),
])
def test_unsupported_formats_give_no_label(form, number):
    # GIVEN one list level whose literal number is unknown.
    reader = WordStyles(None, part("numbering", abstract(0, plain_level(form, number)), instance(1, 0)))
    # WHEN its first paragraph is numbered.
    result = reader.next_paragraph(paragraph(direct(1, 0)))
    # THEN no label is better than a wrong one, and the reader says so.
    assert result == WordParagraph(unnumbered=True), "an unknown number must be named, not guessed"


def test_text_boxes_and_notes_count_separately():
    # GIVEN one list with a start override used in the body and in two text boxes, one with an unreadable list.
    boxes = [part("txbxContent"), part("txbxContent")]
    numbering = [abstract(0, *OUTLINE), instance(1, 0, override(0, values(startOverride=4)))]
    reader = WordStyles(None, part("numbering", *numbering))
    # WHEN their paragraphs alternate in reading order.
    result = [reader.next_paragraph(paragraph(direct(number, 0)), story).label for number, story in (
        (1, None), (1, boxes[0]), (1, None), (1, boxes[0]), ("x", boxes[0]), (1, boxes[0]), (1, boxes[1]), (1, None))]
    # THEN each story counts on its own, starting with the override.
    assert result == ["4.", "4.", "5.", "5.", "", "", "4.", "6."], "a text box must not change the body list"


@pytest.mark.parametrize("namespace", [TRANSITIONAL, STRICT], ids=["transitional", "strict"])
@pytest.mark.parametrize("text,form,expected", [
    ("\uf0b7", "bullet", WordParagraph(2, "bullet", "•", 1)),
    ("☒", "bullet", WordParagraph(2, "bullet", "☒", 1)),
    ("\uf020", "bullet", WordParagraph(2)),
    ("Article %2 ", "decimal", WordParagraph(2, "number", "Article 1", 1)),
    ("Note:", "none", WordParagraph(2, "number", "Note:", 1)),
    ("", "none", WordParagraph(2)),
    ("", "x", WordParagraph(2)),
    ("\uf0b7", "x", WordParagraph(2, unnumbered=True)),
], ids=["bullet", "checkbox", "blank-bullet", "number", "text-only", "blank", "blank-of-unknown-format", "unknown-format"])
def test_list_kind_and_level(text, form, expected, namespace):
    # GIVEN a heading style on the second level of a list in either Word namespace.
    styles = part("styles", style("H", "heading 2", values(ilvl=1, numId=1)), namespace=namespace)
    numbering = part("numbering", abstract(0, level(1, text, form)), instance(1, 0), namespace=namespace)
    # WHEN a paragraph uses that style.
    result = WordStyles(styles, numbering).next_paragraph(paragraph(values(pStyle="H"), namespace))
    # THEN heading, list kind, label and level are independent facts.
    assert result == expected, "list kind must separate bullets, numbers and unmarked items"


@pytest.mark.parametrize("numbering", [
    None,
    part("styles"),
    part("numbering", instance(1, 0)),
    part("numbering", instance(2, 0), abstract(0, *OUTLINE)),
    part("numbering", instance(1, "x"), instance("x", 0), abstract("x", *OUTLINE)),
    part("numbering", instance(1, 0), abstract(0, level(9, "%1"), level("x", "%1"), "<w:lvl/>")),
    part("numbering", instance(1, 0, override("x"), override(9), "<w:lvlOverride/>"),
         abstract(0, values(numStyleLink=""))),
    part("numbering", instance(1, 0), abstract(0, values(numStyleLink="Loop"))),
    part("numbering", instance(1, 0), abstract(0, "<w:numStyleLink/>"), abstract(2, "<w:styleLink/>", *OUTLINE)),
    part("numbering", instance(1, 0), abstract(0, level(0, "%1" * 200))),
    part("numbering", instance(1, 0), abstract(0, plain_level(values(numFmt="decimal"), 2**31))),
], ids=["missing", "wrong-root", "missing-definition", "missing-instance", "malformed-ids", "malformed-levels",
        "malformed-overrides", "link-loop", "empty-links", "oversized-text", "oversized-start"])
@pytest.mark.parametrize("properties", [
    direct(1, 0), direct(1, 9), direct("9" * 5000, "x"), "<w:numPr/>", "",
], ids=["numbered", "level-out-of-range", "malformed-numbers", "empty", "plain"])
def test_missing_or_malformed_numbering_gives_no_information(numbering, properties):
    # GIVEN an optional part that is absent, damaged or beyond a limit.
    styles = part("styles", "<w:style/>", style("Loop", "Loop", values(numId=1), kind="numbering"))
    # WHEN a paragraph refers to it.
    result = WordStyles(styles, numbering).next_paragraph(paragraph(properties))
    # THEN reading continues without a heading or a label.
    assert result == WordParagraph(), "damaged optional parts must not refuse or invent labels"
