import hashlib
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from inspection_contract import rendering_bytes, rendering_result

import brewdoc
from test_contract import NOT_APPLICABLE, schema_two, zero_tally


TRANSITIONAL = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
STRICT = "http://purl.oclc.org/ooxml/wordprocessingml/main"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


@pytest.mark.parametrize("namespace", [TRANSITIONAL, STRICT], ids=["transitional", "strict"])
def test_docx_ignores_near_match_namespaces_inside_valid_word_body(tmp_path, namespace):
    # GIVEN a valid Word body containing lookalike paragraphs and text namespaces
    source = ('<n:p xmlns:n="%s/"><n:r><n:t>wrong paragraph</n:t></n:r></n:p>' % namespace
              + '<w:p><w:r><w:t>kept</w:t><n:t xmlns:n="%s/">wrong text</n:t>' % namespace
              + '<w:T>wrong case</w:T><t>unqualified</t></w:r></w:p>')
    path = docx(tmp_path / "namespaces.docx", source, namespace)
    assert path.is_file() is True, "namespace coverage must use a readable synthetic package"
    # WHEN the public adapter follows exact expanded WordprocessingML names
    markdown, counts = brewdoc.render_doc(path)
    # THEN only exact namespace and local-name matches become rendered text
    assert (body(markdown), counts) == (
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\nkept\n',
        {**zero_tally(), "chapters": 1, "text_regions": 1},
    ), "namespace suffixes, unqualified tags and different local-name case must stay excluded"


def test_empty_docx_body_keeps_one_empty_chapter_and_exact_success_receipt(tmp_path):
    # GIVEN an empty main-story body with no heading or paragraph
    path = docx(tmp_path / "empty.docx", "")
    out = tmp_path / "empty.md"
    omissions = ["images, charts, diagrams and embedded objects - only names and alternative text",
                 "deleted and moved-away text, comments, page headers and footers",
                 "text styling other than bold, italic, strikethrough, superscript and subscript",
                 "a table's own formatting - only its cells, row by row"]
    expected = schema_two(
        path, '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n',
        **NOT_APPLICABLE, name="empty.docx", suffix=".docx", route="doc", unit="chapter",
        count=1, keys="chapter/000001", pages=0, sheets=0, chapters=1, tables=0, text_regions=0,
        omissions="\n".join("- " + item for item in omissions),
        contents='- [Chapter 1: "Body"](#brewdoc-chapter-000001)')
    receipt = {"file_ok": True, "route": "doc", "source": "empty.docx", "out": str(out),
               "reason": "doc rendered: 1 chapters, 0 tables, 0 text regions, 0 column splits",
               "receipt_schema": "brewdoc.receipt/1", "unit_kind": "chapter", "units": 1,
               "tables": 0, "text_regions": 0, "columns_split": 0, "broken_ligature_words": 0,
               "dropped": zero_tally()["dropped"], "not_carried": omissions, "artifacts": [],
               "markdown_schema": "brewdoc.markdown/2", "unit_keys": ["chapter/000001"]}
    assert out.exists() is False, "the empty-document output must start absent"
    # WHEN both adapter and service render the empty document
    rendered = brewdoc.render_doc(path)
    result = rendering_result(brewdoc.run(path, out), out)
    # THEN the empty Body chapter is navigable and counted without a text region
    assert (rendered, result, rendering_bytes(out.read_bytes())) == (
        (expected, {**zero_tally(), "chapters": 1}), (0, receipt, expected), expected.encode("ascii"),
    ), "empty DOCX must preserve complete metadata, body hashes, receipt and output bytes"


def package(path: Path, members: dict[str, str | bytes]) -> Path:
    """Write the supplied members as one synthetic DOCX package."""
    with zipfile.ZipFile(path, "w") as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)
    return path


def relationships(target="word/document.xml") -> str:
    """Return one package relationship naming the main document part."""
    return ('<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" '
            'Target="%s"/></Relationships>' % (PACKAGE, OFFICE, target))


def document(body: str, namespace=TRANSITIONAL, prefix="w") -> str:
    """Wrap main-story XML in a document using the selected WordprocessingML prefix."""
    return ('<%s:document xmlns:%s="%s"><%s:body>%s</%s:body></%s:document>'
            % (prefix, prefix, namespace, prefix, body, prefix, prefix))


def docx(path: Path, body: str, namespace=TRANSITIONAL, prefix="w") -> Path:
    """Write a minimal readable DOCX package."""
    return package(path, {"_rels/.rels": relationships(),
                          "word/document.xml": document(body, namespace, prefix)})


def body(markdown: str) -> str:
    """Return rendered units without the metadata and contents frame."""
    marker = '<a id="brewdoc-chapter-000001"></a>'
    return markdown[markdown.index(marker):]


def paragraph(text: str, style="", prefix="w") -> str:
    """Return one text paragraph with an optional direct style."""
    return paragraph_xml("<%s:t>%s</%s:t>" % (prefix, text, prefix), style, prefix)


def paragraph_xml(content: str, style="", prefix="w") -> str:
    """Return one paragraph around caller-supplied run XML."""
    properties = ("<%s:pPr><%s:pStyle %s:val=\"%s\"/></%s:pPr>"
                  % (prefix, prefix, prefix, style, prefix)) if style else ""
    return "<%s:p>%s<%s:r>%s</%s:r></%s:p>" % (
        prefix, properties, prefix, content, prefix, prefix)


def cell(text: str, span="", prefix="w") -> str:
    """Return one WordprocessingML table cell with optional cell properties."""
    return "<%s:tc>%s%s</%s:tc>" % (prefix, span, paragraph(text, prefix=prefix), prefix)


@pytest.mark.parametrize("namespace", [TRANSITIONAL, STRICT], ids=["transitional", "strict"])
def test_docx_cell_blocks_keep_inline_runs_and_selected_repetitions(tmp_path, namespace):
    # GIVEN independent blocks, inline wrappers and alternatives inside one outer table
    nested = ("<w:tbl><w:tr>" + cell("A") + cell("B") + "</w:tr><w:tr>"
              + cell("") + cell("B") + "</w:tr></w:tbl>")
    rows = [
        paragraph("before") + nested + paragraph("after"),
        "<w:p><w:r><w:t>inter</w:t></w:r><w:hyperlink><w:r><w:t>na</w:t></w:r></w:hyperlink>"
        "<w:r><w:t>tional</w:t></w:r></w:p>" + paragraph("42"),
        paragraph_xml("<w:t>a</w:t><w:tab/><w:t>b</w:t><w:br/><w:t>c</w:t><w:cr/><w:t>d</w:t>")
        + paragraph("") + paragraph("  ") + paragraph("e"),
        "<m:AlternateContent><m:Choice>" + paragraph("wrong") + "</m:Choice>"
        "<m:Fallback><w:tbl><w:tr>" + cell("kept") + cell("again") + "</w:tr></w:tbl></m:Fallback>"
        "<m:Fallback>" + paragraph("later") + "</m:Fallback></m:AlternateContent>",
        paragraph_xml("<w:t>ab</w:t><m:AlternateContent><m:Choice><w:t> only </w:t></m:Choice>"
                      "</m:AlternateContent><w:t>cd</w:t>"),
        paragraph_xml('<w:t>in</w:t><x:p xmlns:x="urn:other"><x:t>wrong</x:t><w:t>line</w:t></x:p>'),
        paragraph("wide\u2003") + paragraph("\u2003spaces") + paragraph("raw\n") + paragraph("break"),
    ]
    source = ('<w:tbl xmlns:m="http://schemas.openxmlformats.org/markup-compatibility/2006">'
              '<w:tr><w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr>'
              + paragraph("café") + paragraph("東京") + "</w:tc>" + cell("|") + "</w:tr>"
              + "".join(f"<w:tr><w:tc>{content}</w:tc></w:tr>" for content in rows) + "</w:tbl>")
    path = docx(tmp_path / "cells.docx", source.replace("w:", "word:"), namespace, "word")
    assert source.count("<w:tbl") == 3, "one outer table and two nested tables"
    # WHEN rendering through the Unicode service and ASCII wrapper
    code, receipt, markdown = rendering_result(brewdoc.run(path))
    legacy, tally = brewdoc.render_doc(path)
    # THEN nonempty paragraphs and nested rows are lines, with one outer span and one escaped pipe
    expected = ('<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\n'
                "| café<br>東京 |  | \\| |\n| --- | --- | --- |\n"
                "| before<br>A B<br>B<br>after |  |  |\n| international<br>42 |  |  |\n"
                "| a b<br>c<br>d<br>e |  |  |\n| kept again |  |  |\n| ab only cd |  |  |\n| inline |  |  |\n"
                "| wide<br>spaces<br>raw<br>break |  |  |\n")
    ascii_body = expected.replace("café<br>東京", "cafe<br>??").replace("wide<br>spaces", "wide?<br>?spaces")
    counts = {**zero_tally(), "chapters": 1, "tables": 1}
    assert (code, receipt["units"], receipt["tables"], receipt["text_regions"], receipt["dropped"],
            body(markdown), body(legacy), tally) == (
        0, 1, 1, 0, counts["dropped"], expected, ascii_body,
        {**counts, "dropped": {**counts["dropped"], "non_ascii_replaced": 4}},
    ), "flatten blocks once without splitting words or expanding inner dimensions"


@pytest.mark.corpus
@pytest.mark.parametrize("stem,digest,table_count,headings,regions,table", [
    ("tika-testWORD", "67797f5691cb5346201f1c40000a959f9f08d05d0b4493b4291e8d5f16e81e65", 2,
     ["Sample Word Document Title", "Heading Level 1"], 12,
     "| This is a table |  |\n| --- | --- |\n|  | Nested table<br>More of our nested table |\n"
     "| The table has things in it |  |\n"),
    ("poi-deep-table-cell", "31c5bfe1f68c98699cb356891de2e02fe223f633706d666c430ca79fd2cdf6bb",
     5000, ["Body"], 0, "| " + "<br>".join(f"Nested level {i}" for i in range(5000)) + " |\n| --- |\n"),
    ("libreoffice-negative-cell-margin-twips",
     "874b4a87e9230f42383ca7f15077081b4f9733d3d5c45bf8c0411f48b91b1108", 1, ["Body"], 0,
     "| ***Party time*** |  |  |\n| --- | --- | --- |\n"
     "| *Full Legal Name:* | **Appalatian Leather Co.**<br>-hereinafter **Foo**- "
     "| **Spaghetti Hurling Inc.**<br>-hereinafter **Baa** |\n"
     "|  |  |  |\n"),
], ids=["tika", "deep", "sibling"])
def test_docx_corpus_preserves_cell_boundaries(stem, digest, table_count, headings, regions, table):
    # GIVEN licensed package bytes and physical Word tables including nested levels
    path = Path(__file__).parent / "fixtures/docx" / (stem + ".docx")
    with zipfile.ZipFile(path) as package:
        root = ET.fromstring(package.read("word/document.xml"))
    assert (hashlib.sha256(path.read_bytes()).hexdigest(), len(list(root.iter(f"{{{TRANSITIONAL}}}tbl")))) == (
        digest, table_count), "fixture and nesting must match the reviewed XML"
    # WHEN projecting the readable chapters
    code, receipt, markdown = rendering_result(brewdoc.run(path))
    chapters = body(markdown)
    # THEN all rows and empty positions remain in the final chapter
    assert (code, receipt["units"], receipt["tables"], receipt["text_regions"],
            re.findall(r'^## Chapter \d+: "(.*)"$', chapters, re.M),
            "".join(re.findall(r"^\|.*\n", chapters.rsplit("## Chapter ", 1)[1], re.M))) == (
        0, len(headings), 1, regions, headings, table), "preserve chapter order and every block in its outer cell"


@pytest.mark.parametrize("namespace", [TRANSITIONAL, STRICT], ids=["transitional", "strict"])
def test_docx_preserves_blank_table_rows_and_their_column_spans(tmp_path, namespace):
    # GIVEN blank rows around data and a second table made entirely of blank cells
    blank = '<w:tr>' + cell("", '<w:tcPr><w:gridSpan w:val="2"/></w:tcPr>') + '</w:tr>'
    source = ("<w:tbl>" + blank + "<w:tr>" + cell("A") + "</w:tr>" + blank
              + "<w:tr>" + cell("B") + "</w:tr>" + blank + "</w:tbl>"
              + "<w:tbl>" + blank + "<w:tr/>" + blank + "</w:tbl>")
    path = docx(tmp_path / "blank.docx", source, namespace)
    assert source.count("<w:gridSpan ") == 5, "five physical blank rows must each span two columns"
    # WHEN rendering through the public service and legacy adapter
    code, receipt, markdown = rendering_result(brewdoc.run(path))
    legacy, tally = brewdoc.render_doc(path)
    # THEN a row without cells adds nothing and the first physical row stays the header
    expected = ('<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\n'
                "|  |  |\n| --- | --- |\n| A |  |\n|  |  |\n| B |  |\n|  |  |\n\n"
                "|  |  |\n| --- | --- |\n|  |  |\n")
    assert (code, receipt["tables"], body(markdown), body(legacy), tally) == (
        0, 2, expected, expected, {**zero_tally(), "chapters": 1, "tables": 2},
    ), "keep each blank row in place, including every row of an empty table"


def test_docx_keeps_main_story_paragraph_and_table_order(tmp_path):
    # GIVEN paragraph, table, and paragraph blocks in main-story order
    table = "<w:tbl><w:tr>%s%s</w:tr></w:tbl>" % (cell("A"), cell("B"))
    path = docx(tmp_path / "ordered.docx", paragraph("before") + table + paragraph("after"))

    # WHEN the public DOCX renderer reads the package
    markdown, tally = brewdoc.render_doc(path)

    # THEN the Markdown preserves block order and the table remains aligned
    assert body(markdown) == (
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\n'
        "before\n\n| A | B |\n| --- | --- |\n\nafter\n"
    ), "paragraphs and tables must follow their order in the main document body"
    assert (tally["chapters"], tally["tables"], tally["text_regions"]) == (1, 1, 2), (
        "the ordered synthetic document must count one chapter, one table, and two text regions"
    )


@pytest.mark.parametrize("first,second", [("Body", "Next"), ("First", "Body"), ("Body", "Body")])
def test_docx_preserves_empty_chapters_explicitly_named_body(tmp_path, first, second):
    # GIVEN consecutive headings without intervening or trailing prose
    source = paragraph(first, "Heading1") + paragraph(second, "Heading1")
    path = docx(tmp_path / "headings.docx", source)
    assert source.count('w:val="Heading1"') == 2, "both chapters must have explicit heading styles"
    # WHEN rendering through the service and the legacy adapter
    code, receipt, markdown = rendering_result(brewdoc.run(path))
    legacy, tally = brewdoc.render_doc(path)
    # THEN each heading owns a chapter even when its label matches the implicit default
    expected = (f'<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "{first}"\n\n'
                f'<a id="brewdoc-chapter-000002"></a>\n## Chapter 2: "{second}"\n')
    assert (code, receipt["unit_keys"], body(markdown), body(legacy), tally) == (
        0, ["chapter/000001", "chapter/000002"], expected, expected, {**zero_tally(), "chapters": 2},
    ), "keep both explicit headings in source order"


def test_docx_recognizes_only_title_and_heading_one_through_nine(tmp_path):
    # GIVEN supported heading styles around an unsupported Heading0 paragraph
    source = (paragraph("Document title", "Title") + paragraph("title body")
              + paragraph("First", "Heading1") + paragraph("first body")
              + paragraph("Ninth", "Heading9") + paragraph("Heading zero", "Heading0")
              + paragraph("ninth body"))
    path = docx(tmp_path / "headings.docx", source)

    # WHEN the document is rendered
    markdown, tally = brewdoc.render_doc(path)

    # THEN Title and Heading1 split chapters, Heading9 stays inside one and Heading0 remains body text
    expected = (
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Document title"\n\ntitle body\n\n'
        '<a id="brewdoc-chapter-000002"></a>\n## Chapter 2: "First"\n\nfirst body\n\n'
        "###### Ninth\n\nHeading zero\n\nninth body\n"
    )
    assert body(markdown) == expected, "Heading0 must not be promoted to a document chapter"
    assert tally["chapters"] == 2, "only Title and level 1 headings must create chapters"


def test_docx_treats_tabs_breaks_and_carriage_returns_as_text_controls(tmp_path):
    # GIVEN a heading and body paragraph containing tab, break, and carriage-return elements
    heading = paragraph_xml("<w:t>First</w:t><w:tab/><w:t>Second</w:t><w:br/>"
                            "<w:t>Third</w:t><w:cr/><w:t>Fourth</w:t>", "Title")
    prose = paragraph_xml("<w:t>one</w:t><w:tab/><w:t>two</w:t><w:br/>"
                          "<w:t>three</w:t><w:cr/><w:t>four</w:t>")
    path = docx(tmp_path / "controls.docx", heading + prose)

    # WHEN the document is rendered
    markdown, tally = brewdoc.render_doc(path)

    # THEN all three controls affect labels and lines through the same text-order walk
    assert body(markdown) == (
        '<a id="brewdoc-chapter-000001"></a>\n'
        '## Chapter 1: "First Second Third Fourth"\n\none two\nthree\nfour\n'
    ), "w:cr must behave like w:br, while w:tab becomes a space"
    assert tally["text_regions"] == 1, "the body paragraph must remain one text region"


def test_strict_docx_with_a_nonstandard_prefix_renders_like_transitional(tmp_path):
    # GIVEN Strict WordprocessingML whose namespace is bound to q instead of w
    source = (paragraph("Strict title", "Heading1", "q")
              + paragraph("strict body", prefix="q")
              + "<q:tbl><q:tr>%s%s</q:tr></q:tbl>" % (
                  cell("Left", prefix="q"), cell("Right", prefix="q")))
    path = docx(tmp_path / "strict.docx", source, STRICT, "q")

    # WHEN the public DOCX renderer reads the package
    markdown, tally = brewdoc.render_doc(path)

    # THEN namespace URI drives body, style, text, and table lookup
    assert body(markdown) == (
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Strict title"\n\n'
        "strict body\n\n| Left | Right |\n| --- | --- |\n"
    ), "Strict WordprocessingML must render independently of its XML prefix"
    assert (tally["chapters"], tally["tables"], tally["text_regions"]) == (1, 1, 1), (
        "Strict content must feed the same chapter, table, and text counters"
    )


def test_docx_grid_spans_default_invalid_and_nonpositive_values_to_one(tmp_path):
    # GIVEN cells with valid, absent, missing-value, malformed, zero, and negative spans
    valid = '<w:tcPr><w:gridSpan w:val="3"/></w:tcPr>'
    cases = (cell("valid", valid), cell("absent"),
             cell("missing", "<w:tcPr><w:gridSpan/></w:tcPr>"),
             cell("malformed", '<w:tcPr><w:gridSpan w:val="abc"/></w:tcPr>'),
             cell("zero", '<w:tcPr><w:gridSpan w:val="0"/></w:tcPr>'),
             cell("negative", '<w:tcPr><w:gridSpan w:val="-2"/></w:tcPr>'))
    table = "<w:tbl>%s</w:tbl>" % "".join("<w:tr>%s</w:tr>" % item for item in cases)
    path = docx(tmp_path / "spans.docx", table)

    # WHEN the table is rendered
    markdown, tally = brewdoc.render_doc(path)

    # THEN only the valid span expands; every invalid or nonpositive spelling occupies one column
    assert body(markdown) == (
        '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\n'
        "| valid |  |  |\n| --- | --- | --- |\n| absent |  |  |\n| missing |  |  |\n"
        "| malformed |  |  |\n| zero |  |  |\n| negative |  |  |\n"
    ), "an unusable gridSpan value must preserve one cell instead of failing or expanding it"
    assert tally["tables"] == 1, "the six-row source must remain one rendered table"


@pytest.mark.parametrize(
    ("name", "members", "reason"),
    [
        pytest.param("missing-rels.docx", {"word/document.xml": document("")},
                     "OOXML part is missing: _rels/.rels", id="missing-package-relationships"),
        pytest.param("malformed-rels.docx", {"_rels/.rels": "<",
                                             "word/document.xml": document("")},
                     "cannot parse OOXML part _rels/.rels: unclosed token: line 1, column 0",
                     id="malformed-package-relationships"),
        pytest.param("missing-office.docx", {"_rels/.rels":
                                             '<Relationships xmlns="%s"/>' % PACKAGE},
                     "OOXML office document relationship is missing",
                     id="missing-office-document-relationship"),
        pytest.param("missing-main.docx", {"_rels/.rels": relationships()},
                     "OOXML part is missing: word/document.xml", id="missing-main-part"),
        pytest.param("malformed-main.docx", {"_rels/.rels": relationships(),
                                             "word/document.xml": "<"},
                     "cannot parse OOXML part word/document.xml: unclosed token: line 1, column 0",
                     id="malformed-main-part"),
        pytest.param("missing-body.docx", {"_rels/.rels": relationships(),
                                           "word/document.xml":
                                           '<w:document xmlns:w="%s"/>' % TRANSITIONAL},
                     "no document body: {path} carries no <w:body> in word/document.xml",
                     id="missing-document-body"),
    ],
)
def test_docx_archive_and_xml_boundaries_return_exact_refusals(tmp_path, name, members, reason):
    # GIVEN a DOCX package broken at one required archive or XML boundary
    path = package(tmp_path / name, members)
    out = tmp_path / "must-not-exist.md"

    # WHEN the service is asked to render it to a file
    code, receipt, markdown = brewdoc.run(path, out)

    # THEN the refusal is empty, names its boundary, and never creates an output
    assert (code, receipt["file_ok"], receipt["route"], receipt["unit_kind"],
            receipt["units"], markdown) == (
        1, False, "doc", "chapter", 0, ""
    ), "a broken DOCX must return the document route's zero-unit refusal receipt"
    assert receipt["reason"] == reason.format(path=path), "the refusal must name the exact failed boundary"
    assert not out.exists(), "a refused DOCX must not leave an output file"


def test_non_zip_docx_returns_an_exact_refusal(tmp_path):
    # GIVEN a .docx path whose bytes are not a ZIP archive
    path = tmp_path / "not-zip.docx"
    path.write_bytes(b"not a ZIP archive")
    out = tmp_path / "must-not-exist.md"

    # WHEN the service is asked to render it to a file
    code, receipt, markdown = brewdoc.run(path, out)

    # THEN the archive reader's exact failure is carried by a zero-unit document refusal
    assert (code, receipt["file_ok"], receipt["route"], receipt["unit_kind"],
            receipt["units"], markdown) == (
        1, False, "doc", "chapter", 0, ""
    ), "a non-ZIP .docx must return the document route's zero-unit refusal receipt"
    assert receipt["reason"] == "document unreadable: %s: File is not a zip file" % path, (
        "the refusal must preserve the BadZipFile boundary and source path"
    )
    assert not out.exists(), "a non-ZIP .docx must not leave an output file"
