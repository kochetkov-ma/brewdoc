"""DOCX fallback selection preserves independent repetition and ordinary content."""

import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import zipfile

import pytest

import brewdoc
from brewdoc.cli import main
from inspection_contract import rendering_result
from test_contract import NOT_APPLICABLE, schema_two, zero_tally
from test_documents import STRICT, TRANSITIONAL, cell, docx, paragraph, paragraph_xml


MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
OMISSIONS = [
    "images, charts, diagrams and embedded objects - only names and alternative text",
    "deleted and moved-away text, comments, page headers and footers",
    "text styling other than bold, italic, strikethrough, superscript and subscript",
    "a table's own formatting - only its cells, row by row",
]
BODY_START = '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Body"\n\n'


def textbox(text):
    """Wrap a synthetic paragraph in an ordinary Word textbox."""
    return "<w:txbxContent>" + paragraph(text) + "</w:txbxContent>"


def choice(content, requires="w", prefix="mc"):
    """Declare a Choice whose requirement must not trigger extension interpretation."""
    return '<%s:Choice Requires="%s">%s</%s:Choice>' % (prefix, requires, content, prefix)


def fallback(content, prefix="mc"):
    """Declare one direct fallback branch."""
    return "<%s:Fallback>%s</%s:Fallback>" % (prefix, content, prefix)


def alternative(*branches, prefix="mc", namespace=MC):
    """Bind an explicit compatibility namespace around synthetic branch content."""
    return '<%s:AlternateContent xmlns:%s="%s">%s</%s:AlternateContent>' % (
        prefix, prefix, namespace, "".join(branches), prefix)


def expected_result(path, rendered_body, *, label="Body", regions=1, tables=0,
                    non_ascii=0, soft_hyphens=0, shown_name="sample.docx"):
    """Build the existing full receipt and schema from independent expected body bytes."""
    receipt = {
        "file_ok": True, "route": "doc", "reason":
        "doc rendered: 1 chapters, %d tables, %d text regions, 0 column splits" % (tables, regions),
        "source": path.name, "out": None, "receipt_schema": "brewdoc.receipt/1",
        "unit_kind": "chapter", "units": 1, "tables": tables, "text_regions": regions,
        "columns_split": 0, "broken_ligature_words": 0,
        "dropped": {**zero_tally()["dropped"], "non_ascii_replaced": non_ascii, "soft_hyphens": soft_hyphens},
        "not_carried": OMISSIONS, "artifacts": [], "markdown_schema": "brewdoc.markdown/2",
        "unit_keys": ["chapter/000001"],
    }
    markdown = schema_two(
        path, rendered_body, **NOT_APPLICABLE, name=shown_name, suffix=".docx", route="doc",
        unit="chapter", count=1, keys="chapter/000001", pages=0, sheets=0, chapters=1,
        tables=tables, text_regions=regions,
        omissions="\n".join("- " + item for item in OMISSIONS),
        contents='- [Chapter 1: "%s"](#brewdoc-chapter-000001)' % label)
    markdown = markdown.replace("| Dropped non ascii replaced | 0 |",
                                "| Dropped non ascii replaced | %d |" % non_ascii)
    markdown = markdown.replace("| Dropped soft hyphens | 0 |", f"| Dropped soft hyphens | {soft_hyphens} |")
    return 0, receipt, markdown


@pytest.mark.parametrize("namespace,prefix", [(TRANSITIONAL, "mc"), (STRICT, "compat")],
                         ids=["transitional", "strict-prefix-alias"])
def test_first_direct_qualified_fallback_is_selected_once(tmp_path, namespace, prefix):
    # GIVEN two supported-looking Choices and two different direct fallback branches
    content = alternative(
        choice(textbox("Wrong one"), prefix=prefix), choice(textbox("Wrong two"), prefix=prefix),
        fallback(textbox("Kept"), prefix), fallback(textbox("Later"), prefix), prefix=prefix)
    source = paragraph_xml('<w:t>before </w:t>' + content + '<w:t> after</w:t>')
    path = docx(tmp_path / "sample.docx", source, namespace)
    assert (source.count(":Choice "), source.count(":Fallback>")) == (2, 4), (
        "the input must contain two Choices and two separately closed direct fallbacks")
    # WHEN the public reader renders one logical alternative
    actual = rendering_result(brewdoc.run(path))
    # THEN the whole host paragraph precedes the text box of the first direct fallback
    assert actual == expected_result(path, BODY_START + "before after\n\nKept\n", regions=2), (
        "fallback selection must use qualified names, survive prefix aliases and preserve surrounding text")


@pytest.mark.parametrize("branches", [
    choice(textbox("Only branch"), requires="unknown"),
    choice(alternative(fallback(textbox("Only branch")))),
], ids=["choice-only", "fallback-under-choice-only"])
def test_alternatives_without_a_direct_fallback_keep_choice_content(tmp_path, branches):
    # GIVEN an alternative with no direct fallback between two ordinary paragraphs
    content = alternative(branches)
    path = docx(tmp_path / "sample.docx", paragraph("before") + paragraph_xml(content) + paragraph("after"))
    root = ET.fromstring('<root xmlns:w="%s">%s</root>' % (TRANSITIONAL, content))
    assert root[0].find("{%s}Fallback" % MC) is None, "the outer alternative must have no direct fallback"
    # WHEN the reader finds text in the Choice alone
    actual = rendering_result(brewdoc.run(path))
    # THEN that text is kept in its place
    assert actual == expected_result(path, BODY_START + "before\n\nOnly branch\n\nafter\n", regions=3), (
        "text that exists only in a Choice must not disappear")


def test_nested_fallback_selection_preserves_surrounding_text_order(tmp_path):
    # GIVEN a nested alternative inside the selected outer fallback
    inner = alternative(choice(textbox("Wrong inner")), fallback(textbox("inner")))
    content = alternative(choice(textbox("Wrong outer")),
                          fallback('<w:t>before </w:t>' + inner + '<w:t> after</w:t>'))
    path = docx(tmp_path / "sample.docx", paragraph_xml(content))
    assert content.count(":AlternateContent ") == 2, "the input must contain outer and nested alternatives"
    # WHEN both selected branches are traversed in source order
    actual = rendering_result(brewdoc.run(path))
    # THEN nested selection keeps the host text whole and the inner box after it
    assert actual == expected_result(path, BODY_START + "before after\n\ninner\n", regions=2), (
        "nested fallbacks must preserve depth-first content order without consuming either Choice")


@pytest.mark.parametrize("namespace", [TRANSITIONAL, STRICT], ids=["transitional", "strict"])
@pytest.mark.parametrize("left,right,space", [("", "", ""), ("\u2003", "\n", "\u2003 ")], ids=["adjacent", "padded"])
def test_textbox_boundaries_separate_visible_blocks_without_splitting_runs(tmp_path, namespace, left, right, space):
    # GIVEN the same embedded paragraphs in a heading, body paragraph and cell
    box = (f"<w:txbxContent><w:p><w:r><w:t>{left}in</w:t></w:r><w:r><w:t>side</w:t></w:r></w:p>"
           + paragraph("box" + right) + "</w:txbxContent>")
    selected = alternative(choice(textbox("wrong")), fallback(box))
    content = (f"<w:t>before{left}</w:t>" + selected + f"<w:t>{right}af</w:t>" + textbox(" ")
               + '<w:t xml:space="preserve">ter </w:t>' + textbox("") + "<w:t>inter</w:t>" + textbox("\u00ad")
               + alternative(choice(textbox("hidden"))) + "<w:t>national</w:t><w:br/><w:t>end</w:t>")
    gap = '<w:t xml:space="preserve"> one \u00ad</w:t>' + textbox(" ") + "<w:t>two</w:t>"
    source = (paragraph_xml(content, "Heading1") + paragraph_xml(content + gap)
              + "<w:tbl><w:tr><w:tc>" + paragraph_xml(content) + "</w:tc></w:tr></w:tbl>")
    path = docx(tmp_path / "sample.docx", source, namespace)
    assert source.count("<mc:Fallback>") == 3, "each context must select one visible textbox"
    # WHEN rendering the main story
    actual = rendering_result(brewdoc.run(path))
    # THEN every host stays whole and its visible box paragraphs follow as blocks or cell lines
    host = f"before{space}after international"
    label, boxes = " ".join(f"{host} end".split()), ("inside", "box", "hidden")
    expected = (f'<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "{label}"\n\n' + "\n\n".join(boxes)
                + f"\n\n{host}\nend one two\n\n" + "\n\n".join(boxes)
                + f"\n\n| {'<br>'.join((host, 'end', *boxes))} |\n| --- |\n")
    assert actual == expected_result(path, expected, label=label, regions=7, tables=1, soft_hyphens=4), (
        "text boxes must neither split their host nor disappear, while empty boxes add nothing")


def test_heading_label_uses_the_same_selected_fallback_as_heading_text(tmp_path):
    # GIVEN different Choice and Fallback labels inside a Heading1 paragraph
    content = alternative(choice("<w:t>Wrong title</w:t>"), fallback("<w:t>Chosen title</w:t>"))
    path = docx(tmp_path / "sample.docx", paragraph_xml(content, "Heading1") + paragraph("body"))
    assert content.count("Chosen title") == 1, "the selected heading label must have one physical source"
    # WHEN a heading defines the chapter label and contents entry
    actual = rendering_result(brewdoc.run(path))
    # THEN both navigation and body heading retain the same exact selected label
    expected = '<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Chosen title"\n\nbody\n'
    assert actual == expected_result(path, expected, label="Chosen title"), (
        "heading-label traversal must obey fallback selection just like paragraph extraction")


def test_table_cell_text_selects_fallback_without_changing_column_alignment(tmp_path):
    # GIVEN a two-column table with alternatives in one header and one data cell
    header = paragraph_xml(alternative(choice(textbox("Wrong header")), fallback(textbox("A"))))
    data = paragraph_xml(alternative(choice(textbox("Wrong cell")), fallback(textbox("x"))))
    source = ("<w:tbl><w:tr><w:tc>" + header + "</w:tc><w:tc>" + paragraph("B")
              + "</w:tc></w:tr><w:tr><w:tc>" + data + "</w:tc><w:tc>" + paragraph("y")
              + "</w:tc></w:tr></w:tbl>")
    path = docx(tmp_path / "sample.docx", source)
    assert source.count("<w:tc>") == 4, "the selected text must belong to four independent table cells"
    # WHEN the existing direct row/cell reader flattens each selected cell's text
    actual = rendering_result(brewdoc.run(path))
    # THEN header and data values retain their source columns and exact table count
    assert actual == expected_result(path, BODY_START + "| A | B |\n| --- | --- |\n| x | y |\n",
                                     regions=0, tables=1), (
        "fallback selection must flow into table cells without deduplicating rows or shifting columns")


@pytest.mark.parametrize("source,rendered,regions,textboxes", [
    (paragraph("Repeat") + paragraph("Repeat"), "Repeat\n\nRepeat\n", 2, 0),
    (paragraph_xml(textbox("Repeat")) + paragraph_xml(textbox("Repeat")), "Repeat\n\nRepeat\n", 2, 2),
    (paragraph_xml(textbox("Repeat") + textbox("Repeat")), "Repeat\n\nRepeat\n", 2, 2),
], ids=["separate-paragraphs", "separate-textbox-paragraphs", "textboxes-in-one-paragraph"])
def test_identical_independent_paragraphs_and_textboxes_are_retained(tmp_path, source, rendered, regions, textboxes):
    # GIVEN two physically independent repetitions without an alternative wrapper
    path = docx(tmp_path / "sample.docx", source)
    assert (source.count("<w:txbxContent>"), source.count("Repeat")) == (textboxes, 2), (
        "the input must carry two separate text sources, not one logical alternative")
    # WHEN ordinary Word content is rendered
    actual = rendering_result(brewdoc.run(path))
    # THEN each independent repetition remains in its original paragraph position
    assert actual == expected_result(path, BODY_START + rendered, regions=regions), (
        "alternative selection must not become text-value deduplication")


@pytest.mark.parametrize("source,rendered,regions", [
    (paragraph_xml(textbox("Solo")), "Solo\n", 1),
    (paragraph_xml('<w:t>one</w:t><w:tab/><w:t>two</w:t><w:br/><w:t>three</w:t>'), "one two\nthree\n", 1),
    (paragraph_xml(alternative(choice(textbox("Choice")), fallback(textbox("Fallback")), namespace=MC + "/")),
     "Choice\n\nFallback\n", 2),
], ids=["ordinary-textbox", "ordinary-text-controls", "near-match-compatibility-namespace"])
def test_ordinary_content_without_qualified_alternatives_stays_exact(tmp_path, source, rendered, regions):
    # GIVEN a textbox, text controls or lookalike names outside the exact compatibility namespace
    path = docx(tmp_path / "sample.docx", source)
    assert path.is_file() is True, "the unchanged-control input must be a readable synthetic DOCX"
    # WHEN the public reader follows ordinary qualified Word text
    actual = rendering_result(brewdoc.run(path))
    # THEN full bytes and receipts preserve the existing ordinary-content behavior
    assert actual == expected_result(path, BODY_START + rendered, regions=regions), (
        "only exact compatibility AlternateContent names may trigger fallback selection")


def test_deep_selected_fallbacks_do_not_depend_on_python_recursion(tmp_path):
    # GIVEN more selected fallback levels than the current Python recursion allowance
    levels = sys.getrecursionlimit() + 50
    opening = '<mc:AlternateContent xmlns:mc="%s"><mc:Fallback>' % MC
    closing = "</mc:Fallback></mc:AlternateContent>"
    content = opening * levels + textbox("Deep") + closing * levels
    path = docx(tmp_path / "sample.docx", paragraph_xml(content))
    assert content.count("<mc:AlternateContent ") == levels, "every selected level must be physically present"
    # WHEN the public reader traverses the accepted XML depth
    actual = rendering_result(brewdoc.run(path))
    # THEN fallback handling retains exact content without a recursive-walker failure
    assert actual == expected_result(path, BODY_START + "Deep\n"), (
        "selected fallback traversal must remain iterative at valid XML depths")


@pytest.mark.parametrize("namespace", [TRANSITIONAL, STRICT], ids=["transitional", "strict"])
def test_docx_unicode_reaches_api_stdout_and_file_with_ascii_wrapper(tmp_path, capsysbinary, namespace):
    # GIVEN a heading, fallback paragraph and table with distinct Unicode forms
    content = alternative(choice(textbox("Wrong")), fallback(textbox("Москва café e\u0301")))
    table = ("<w:tbl><w:tr>" + cell("城市") + cell("文字") + "</w:tr><w:tr>"
             + cell("東京") + cell("𐌲") + "</w:tr></w:tbl>")
    source = paragraph("Δείγμα", "Heading1") + paragraph_xml(content) + table
    path = docx(tmp_path / "sample.docx", source, namespace)
    out = tmp_path / "sample.md"
    assert source.count("<w:tc>") == 4, "four cells must supply distinct Unicode values"
    # WHEN rendering through the service, both CLI modes and the compatibility wrapper
    result = brewdoc.run(path)
    stdout_code = main([str(path)])
    line, _, payload = capsysbinary.readouterr().out.partition(b"\n")
    file_code = main([str(path), "--out", str(out)])
    file_line = capsysbinary.readouterr().out
    legacy = brewdoc.render_doc(path)
    # THEN UTF-8 bytes determine the body digest and both CLI projections match the service
    expected = ('<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "Δείγμα"\n\n'
                "Москва café e\u0301\n\n| 城市 | 文字 |\n| --- | --- |\n| 東京 | 𐌲 |\n")
    assert rendering_result(result) == expected_result(path, expected, label="Δείγμα", tables=1), (
        "Unicode must survive the contents, heading, fallback and table with zero replacements")
    _, receipt, markdown = result
    assert (stdout_code, json.loads(line), payload, file_code, json.loads(file_line), out.read_bytes()) == (
        0, receipt, markdown.encode("utf-8"), 0, dict(receipt, out=str(out)), markdown.encode("utf-8")
    ), "CLI stdout and --out must match the service byte for byte"
    label = "&#916;&#949;&#943;&#947;&#956;&#945;"
    ascii_body = ('<a id="brewdoc-chapter-000001"></a>\n## Chapter 1: "%s"\n\n'
                  "?????? cafe e?\n\n| ?? | ?? |\n| --- | --- |\n| ?? | ? |\n") % label
    _, old_receipt, old_markdown = expected_result(path, ascii_body, label=label, tables=1, non_ascii=20)
    assert legacy == (old_markdown, {**zero_tally(), "chapters": 1, "tables": 1, "text_regions": 1,
                                     "dropped": old_receipt["dropped"]}), (
        "direct render_doc must preserve ASCII output and count each replacement")


@pytest.mark.corpus
def test_licensed_textbox_alternative_renders_once_with_exact_receipt():
    # GIVEN the unchanged Apache-2.0 Tika fixture with two representations of one textbox
    path = Path(__file__).parent / "fixtures/docx/tika-testWORD_various.docx"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        "f7761e3893d795ed09f12f89a16d3265c3919da549adf00127b0f7094bccd0ee"
    ), "the corpus regression must preserve the licensed fixture's recorded bytes"
    with zipfile.ZipFile(path) as package:
        root = ET.fromstring(package.read("word/document.xml"))
    alternatives = root.findall(".//{%s}AlternateContent" % MC)
    assert len(alternatives) == 1, "the licensed document must contain one logical alternative"
    branches = tuple((node.tag, tuple(text.text for text in node.findall(".//{%s}t" % TRANSITIONAL)))
                     for node in alternatives[0])
    assert (len(alternatives), branches) == (1, (
        ("{%s}Choice" % MC, ("Here is a text box",)),
        ("{%s}Fallback" % MC, ("Here is a text box",)),
    )), "the source must contain exactly two alternative representations of one textbox"
    # WHEN the public service renders the real main-story content
    actual = rendering_result(brewdoc.run(path))
    # THEN the logical textbox appears once while every other body region and receipt field survives
    expected_body = BODY_START + (
        "Footnote appears here[^1]\n\nHere is a text box\n\n"
        "**Bold** *italic* underline superscript subscript ~~strikethrough~~\n\n"
        "*ita*~~*li*~~*c*\n\n*ita*~~*li*~~*c*\n\n*unde*~~*r*~~*line*\n\n"
        "Here is a list:\n\n- Bullet 1\n- Bullet 2\n- Bullet 3\n\nHere is a numbered list:\n\n"
        "1. Number bullet 1\n2. Number bullet 2\n3. Number bullet 3\n\nKeyword1 Keyword2\n\n"
        "[This is a hyperlink](http://tika.apache.org/)\n\nSubject is here\n\n"
        "| Row 1 Col 1 | Row 1 Col 2 | Row 1 Col 3 |\n| --- | --- | --- |\n"
        "| Row 2 Col 1 | Row 2 Col 2 | Row 2 Col 3 |\n\nSuddenly some Japanese text:\n\nゾルゲと尾崎、淡々と最期\n\n"
        "（ＧＨＱ）\n\nAnd then some Gothic text:\n\n𐌲𐌿𐍄𐌹𐍃𐌺\n\nHere is a citation:\n\n(Kramer)\n\n"
        "Figure 1 This is a caption for Figure 1\n\nRow 1 column 1\n\nRow 2 column 1\n\n"
        "Row 1 column 2\n\nRow 2 column 2\n\n[^1]: This is a footnote.\n")
    assert actual == expected_result(
        path, expected_body, regions=30, tables=1,
        shown_name="tika-testWORD_various.docx"), (
        "the licensed duplicate must disappear without dropping independent document text or changing counters")
