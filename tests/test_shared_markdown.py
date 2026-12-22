"""Shared text layer: scripts, inline tokens, Office runs, lists, notes and unit assembly."""

from pathlib import Path

import io
import sys
import xml.etree.ElementTree as ET
import zipfile

import pytest

import brewdoc
from brewdoc import common, service
from brewdoc.common import TextRun

STRONG, STRUCK = (("**", True), ("**", False)), (("~~", True), ("~~", False))
SITE = "https://example.org/policy"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def rendered(blocks, *, escaped=True, found=()):
    """Assemble one chapter in memory and return its Markdown body below the unit line, outline and omissions."""
    result = common._assemble(Path(__file__), "doc", "chapter", 1, [(1, "Body", blocks)], common.new_tally(),
                              not_carried=("images",), preserve_unicode=True, escaped=escaped, found=found)
    return result[0].partition('## Chapter 1: "Body"\n\n')[2], result.outline, result.found


@pytest.mark.parametrize(("text", "before", "expected"), [
    pytest.param("_i", "x", "_i", id="subscript-of-a-letter"),
    pytest.param("_(n)", "x", "\\_(n)", id="group-can-close-emphasis"),
    pytest.param("_i", "*", "\\_i", id="after-a-marker"),
    pytest.param("_i", "", "\\_i", id="at-the-start"),
    pytest.param("_i", "_", "\\_i", id="escaped-character-before"),
])
def test_escaping_depends_on_the_character_already_written(text, before, expected):
    # GIVEN text that follows an already written character
    # WHEN it is escaped within exactly the bytes it needs
    escaped = common._escape_markdown_text(text, before=before, max_markdown_bytes=len(expected))
    # THEN the character decides about `_` and is not written again
    assert escaped == expected, "only an underscore that can act as emphasis needs a backslash"


@pytest.mark.parametrize(("parts", "expected"), [
    pytest.param([], "", id="nothing-written"),
    pytest.param(["ab", ""], "b", id="last-nonempty-text"),
    pytest.param(["a", ("**", False)], "*", id="after-a-marker"),
    pytest.param(["a", ("[", True)], "*", id="after-a-link-bracket"),
])
def test_last_character_looks_past_empty_text(parts, expected):
    # GIVEN the tokens written so far
    # WHEN the next text asks what precedes it
    character = common._last_character(parts)
    # THEN markers count as punctuation and empty text is skipped
    assert character == expected, "escaping needs the character that ends the written tokens"


@pytest.mark.parametrize(("text", "position", "before", "expected"), [
    pytest.param("6", "super", "0", "⁶", id="integer"),
    pytest.param("-6", "super", "0", "⁻⁶", id="signed-integer"),
    pytest.param(" 1 ", "super", "", " ¹ ", id="integer-needs-no-base-and-keeps-spaces"),
    pytest.param("2", "sub", "g", "₂", id="integer-below"),
    pytest.param("x", "super", "2", "^x", id="one-character"),
    pytest.param("n+1", "super", "2", "^(n+1)", id="group"),
    pytest.param("2^n", "super", "2", "^(2^n)", id="nested-from-the-inside"),
    pytest.param("nk", "super", "2", "^(nk)", id="letters-above"),
    pytest.param("max", "sub", "x", "_max", id="letters-below"),
    pytest.param("n+1", "sub", "b", "_(n+1)", id="group-below"),
    pytest.param("th", "super", "5", "th", id="ordinal"),
    pytest.param("TM", "super", "x", "TM", id="trademark-in-capitals"),
    pytest.param("rs.", "super", "M", "rs.", id="abbreviation"),
    pytest.param("®", "super", "d", "®", id="no-letter-or-digit"),
    pytest.param("n", "super", "", "n", id="no-base"),
    pytest.param("n", "super", " ", "n", id="space-is-no-base"),
    pytest.param("n ", "super", "x", "^n ", id="edge-space-stays-outside"),
])
def test_scripts_become_readable_plain_text(text, position, before, expected):
    # GIVEN raised or lowered text after its base character
    # WHEN it is written on the line
    written = common._script_text(text, position, before)
    # THEN digits use Unicode, other scripts a caret or underscore, and word endings stay
    assert written == expected, "a script must not merge with its base or change a word"


@pytest.mark.parametrize(("parts", "expected"), [
    pytest.param([STRUCK[0], "old", STRUCK[1], " new"], "~~old~~ new", id="struck"),
    pytest.param(["x", STRUCK[0], "(5)", STRUCK[1], "y"], "x ~~(5)~~ y", id="struck-inside-a-word"),
    pytest.param(["x", STRUCK[0], STRONG[0], "b", STRONG[1], STRUCK[1], "y"], "x ~~**b**~~ y", id="struck-strong"),
    pytest.param(["x", STRONG[0], STRUCK[0], "a", STRUCK[1], STRONG[1], "y"], "x~~a~~y", id="struck-outlives-strong"),
    pytest.param([STRUCK[0], "a", STRUCK[1], STRUCK[0], "b", STRUCK[1]], "~~ab~~", id="struck-neighbours"),
    pytest.param([STRUCK[0], "a", STRUCK[1], STRONG[0], STRUCK[0], "b", STRUCK[1], STRONG[1], "c"],
                 "~~a~~ ~~b~~c", id="struck-around-a-lost-marker"),
    pytest.param([STRUCK[0], "a", "\n", "\n", "(b)", STRUCK[1]], "~~a~~\n\n~~(b)~~", id="struck-paragraphs"),
    pytest.param(["a", STRUCK[0], " ", STRUCK[1], "b"], "a b", id="struck-space"),
    pytest.param([STRONG[0], ("*", True), ("*", False), STRUCK[0], "\u00a0$50 ", STRUCK[1], STRONG[1]],
                 "\u00a0**~~$50~~** ", id="struck-edge-spaces"),
    pytest.param([STRUCK[0], "a", ("*", True), STRONG[0], "b", STRONG[1], "(5)", STRONG[0], "(6)", STRONG[1],
                  ("*", False), STRUCK[1]], "~~a***b**(5)__(6)__*~~", id="strong-looks-past-struck-to-its-parent"),
    pytest.param([STRUCK[0], "a ", STRONG[0], " ", STRONG[1], STRUCK[1], "b"], "~~a~~ b",
                 id="struck-before-a-blank-marker"),
    pytest.param([("[", True), ("`", "bar()"), ("](/x)", False)], "[`bar()`](/x)", id="code-in-a-link"),
    pytest.param([("`", "x"), ("`", "y<z")], "`xy<z`", id="code-neighbours"),
    pytest.param([("`", "x"), STRONG[0], ("`", "y"), STRONG[1], "z"], "`xy`z", id="code-around-a-lost-marker"),
    pytest.param([("`", "`a` b")], "`` `a` b ``", id="code-with-backticks"),
    pytest.param([("`", "a\r\nb\nc")], "`a b c`", id="code-line-breaks"),
    pytest.param(["a", ("`", " \n "), "b"], "a b", id="blank-code"),
    pytest.param(["is ", ("$", "\\frac{1}{2}"), "."], "is $`\\frac{1}{2}`$.", id="formula"),
])
def test_inline_tokens_keep_struck_text_code_and_formulas(parts, expected):
    # GIVEN escaped text mixed with struck, code and formula tokens
    # WHEN they are resolved together with emphasis
    text = common._emphasis(parts)
    # THEN deletion marks always act, code and formulas stay verbatim and neighbours merge
    assert text == expected, "a reader must never see deleted text as current or a broken code span"


@pytest.mark.parametrize(("source", "expected"), [
    pytest.param(SITE, (("[", True), ("](https://example.org/policy)", False)), id="web"),
    pytest.param("a b?x=1&copy;=2", (("[", True), ("](a%20b?x=1&amp;copy;=2)", False)), id="relative"),
    pytest.param(" java\nscript:alert(1)", None, id="script"),
    pytest.param("data:text/html,x", None, id="data"),
    pytest.param(None, None, id="missing"),
])
def test_only_safe_targets_become_links(source, expected):
    # GIVEN a link target from a document
    # WHEN tokens for its label are requested
    tokens = common._link_tokens(source)
    # THEN web, mail and relative targets are quoted and all others keep only the label
    assert tokens == expected, "an active or missing target must not become a link"


def test_cleaning_characters_counts_like_sanitising_but_keeps_spaces():
    # GIVEN a run with edge spaces, a no-break space and a soft hyphen
    source, counted, sanitised = "  a\u00a0 so\u00adft ", common.new_tally(), common.new_tally()
    # WHEN it is cleaned alone and as a whole line
    actual = (common._clean_characters(source, counted, True),
              common.sanitise(source, sanitised, preserve_unicode=True), counted)
    # THEN only sanitising trims and collapses spaces, and both count the same losses
    assert actual == ("  a  soft ", " a soft", sanitised), "a run must keep the spaces that separate it from the next"


@pytest.mark.parametrize(("runs", "options", "text", "label"), [
    pytest.param([TextRun("bo", bold=True), TextRun("ld ", bold=True), TextRun("x")], {}, "**bold** x", "bold x",
                 id="split-bold"),
    pytest.param([TextRun("Plain "), TextRun("bold", bold=True), TextRun(" and "), TextRun("italic", italic=True),
                  TextRun(" and "), TextRun("struck price", strike=True), TextRun(", E = mc"),
                  TextRun("2", position="super"), TextRun(", 10"), TextRun("-6", position="super"), TextRun(" m.")], {},
                 "Plain **bold** and *italic* and ~~struck price~~, E = mc², 10⁻⁶ m.",
                 "Plain bold and italic and struck price, E = mc², 10⁻⁶ m.", id="inline-formats"),
    pytest.param([TextRun("2"), TextRun("n", italic=True, position="super"), TextRun("+1", position="super"),
                  TextRun(" x"), TextRun("max", position="sub")], {}, "2^(n+1) x_max", "2^(n+1) x_max",
                 id="split-script"),
    pytest.param([TextRun("See "), TextRun("the ", target=SITE), TextRun("policy", bold=True, target=SITE)], {},
                 "See [the **policy**](https://example.org/policy)", "See the policy", id="one-link"),
    pytest.param([TextRun("run", target="javascript:alert(1)"), TextRun(" "), TextRun(" ", target=SITE)], {},
                 "run", "run", id="unsafe-and-blank-links"),
    pytest.param([TextRun("grew 5%"), TextRun("[^1]", literal=True, position="super"), TextRun("[1]")], {},
                 "grew 5%[^1]\\[1\\]", "grew 5%[^1][1]", id="note-reference"),
    pytest.param([TextRun("snake"), TextRun("_case <b>")], {}, "snake_case &lt;b>", "snake_case <b>",
                 id="split-word"),
    pytest.param([TextRun(" one  two\n"), TextRun("three ")], {}, "one two\nthree", "one two three", id="break"),
    pytest.param([TextRun("caf\u00e9 so\u00adft x"), TextRun("2", position="super")], {"preserve_unicode": False},
                 "cafe soft x2", "caf\u00e9 soft x²", id="ascii"),
])
def test_office_runs_become_inline_markdown_and_a_plain_label(runs, options, text, label):
    # GIVEN the runs of one paragraph
    tally = common.new_tally()
    # WHEN they are written as text and as a label
    actual = common._run_text(runs, tally, **options), common._run_label(runs), tally["dropped"]["soft_hyphens"]
    # THEN split words, formats, scripts and links join, and only the text counts losses
    hyphens = sum(run.text.count("\u00ad") for run in runs)
    assert actual == (text, label, hyphens), "run boundaries must not show in the text, the label or the counters"


@pytest.mark.parametrize(("label", "expected"), [
    pytest.param("•", ("- ", ""), id="bullet"),
    pytest.param("3.", ("3. ", ""), id="number-with-dot"),
    pytest.param("3)", ("3. ", ""), id="number-with-bracket"),
    pytest.param("1.1", ("- ", "1.1 "), id="outline-number"),
    pytest.param("a)", ("- ", "a) "), id="letter"),
    pytest.param("01.", ("- ", "01. "), id="padded-number"),
    pytest.param("1234567890.", ("- ", "1234567890. "), id="longer-than-markdown-allows"),
    pytest.param("☐", ("- ", "☐ "), id="open-box"),
    pytest.param("☑", ("- ", "☑ "), id="checked-box"),
    pytest.param("☒", ("- ", "☒ "), id="crossed-box"),
])
def test_list_labels_become_markers_without_losing_text(label, expected):
    # GIVEN a label from an Office list
    # WHEN it is split into marker and text
    marker = common._list_marker(label)
    # THEN only a bullet or a plain number becomes Markdown and every other label is kept
    assert marker == expected, "a label Markdown cannot number must stay readable"


@pytest.mark.parametrize(("items", "expected"), [
    pytest.param([(0, "1. ", "First"), (1, "- ", "a) Sub a"), (1, "- ", "b) Sub b"), (0, "2. ", "Second")],
                 "1. First\n   - a) Sub a\n   - b) Sub b\n2. Second\n", id="nested"),
    pytest.param([(0, "- ", "Bullet"), (0, "5. ", "Five"), (0, "6. ", "Six"), (0, "- ", "Article 1"),
                  (1, "- ", "1.1 Due")], "- Bullet\n\n5. Five\n6. Six\n\n- Article 1\n  - 1.1 Due\n",
                 id="changed-type"),
    pytest.param([(2, "- ", "deep"), (0, "- ", "top"), (2, "- ", "low"), (1, "- ", "mid")],
                 "- deep\n\n* top\n  - low\n  * mid\n", id="uneven-levels"),
])
def test_flat_items_nest_like_an_html_list(items, expected):
    # GIVEN the items of one unbroken list with their levels
    # WHEN they are nested and rendered
    body = rendered(common._flat_list([(level, marker, [("text", [text])]) for level, marker, text in items]))[0]
    # THEN each level sits below its parent marker and another list type starts a new list
    assert body == expected, "Office lists need the spacing HTML lists have"


def test_a_list_item_keeps_its_further_blocks():
    # GIVEN an item with two paragraphs and a table
    blocks = [("text", ["One"]), ("text", ["more"]), ("table", [["a"], ["b"]])]
    # WHEN it is rendered before a second item
    body = rendered(common._flat_list([(0, "10. ", blocks), (0, "11. ", [("text", ["Two"])])]))[0]
    # THEN the blocks stay inside the item
    assert body == "10. One\n\n    more\n\n    | a |\n    | --- |\n    | b |\n\n11. Two\n", (
        "the blocks of an item must keep its indentation")


@pytest.mark.parametrize(("blocks", "expected"), [
    pytest.param([("text", ["See annex B."])], "[^2]: See annex B.\n", id="one-line"),
    pytest.param([("text", ["One", "two"]), ("text", ["Three"])], "[^2]: One\n    two\n\n    Three\n", id="paragraphs"),
    pytest.param([("table", [["a"], ["b"]])], "[^2]:\n    | a |\n    | --- |\n    | b |\n", id="table-first"),
    pytest.param([], "[^2]:\n", id="empty"),
])
def test_a_note_keeps_all_its_blocks_together(blocks, expected):
    # GIVEN the blocks of the second note of a document
    # WHEN the note is rendered
    body = rendered(common._note_blocks(2, blocks))[0]
    # THEN its number opens it and four spaces hold the rest
    assert body == expected, "text after the first line must stay part of the note"


@pytest.mark.parametrize(("fields", "expected"), [
    pytest.param({"name": "G", "alt": "Alt of frame"}, 'Chart: name="G"; alt="Alt of frame"', id="named"),
    pytest.param({"name": "", "alt": 'a "b" *c*'}, 'Chart: alt="a &quot;b&quot; \\*c\\*"', id="blank-name-and-quotes"),
    pytest.param({"name": None, "alt": " "}, "Chart", id="nothing-to-tell"),
])
def test_object_lines_name_only_what_is_known(fields, expected):
    # GIVEN the name and alternative text of an object that is not converted
    # WHEN its placeholder is written
    line = common._object_line("Chart", **fields)
    # THEN known fields are quoted safely and blank ones left out
    assert line == expected, "a placeholder must not show empty fields or open Markdown syntax"


def test_table_cells_keep_line_breaks_when_their_text_is_escaped():
    # GIVEN cells with a break, blank lines, a typed tag, a pipe and a number
    rows = [["N\ntwo", "\n a|b \n\n"], ["<br>", 1.5]]
    expected = ["| N<br>two | a\\|b |", "| --- | --- |", "| &lt;br> | 1.5 |"]
    # WHEN they are written within exactly the bytes they need
    table = common.markdown_table(rows, escape=common._escape_raw_text, preserve_unicode=True,
                                  max_markdown_bytes=len("\n".join(expected)))
    # THEN source breaks show as `<br>` and a typed one stays text
    assert table == expected, "a break in a cell must be visible and count toward the size limit"


@pytest.mark.parametrize(("code", "language", "expected"), [
    pytest.param(["x = 1"], "python", ["```python", "x = 1", "```"], id="language"),
    pytest.param(["```"], "c++", ["````c++", "```", "````"], id="longer-fence"),
    pytest.param(["x"], "a b`", ["```", "x", "```"], id="not-a-language"),
])
def test_fences_name_only_a_plain_language(code, language, expected):
    # GIVEN code lines and the language a document names
    # WHEN they are fenced
    fence = common._literal_fence(code, language)
    # THEN a plain language word follows the fence and anything else is dropped
    assert fence == expected, "a language must not break its own fence"


@pytest.mark.parametrize(("blocks", "escaped", "body", "outline"), [
    pytest.param([("text", ["## Terms"]), ("list", ["- a", "- # Card"], "> "), ("text", ["##### Deep"])], True,
                 "#### Terms\n\n> - a\n> - ### Card\n\n**Heading 5: Deep**\n",
                 ((1, 0, None), (3, 2, None), (6, 1, None), (8, 5, None)), id="escaped-headings"),
    pytest.param([("text", ["# typed\n<b> &lt;", "```"]), ("heading", ["# Real"]), ("list", ["- &lt;b>"]),
                  ("block", ["```sh", "# comment", "```"])], False,
                 "# typed\n&lt;b> &amp;lt;\n\\```\n\n### Real\n\n- &lt;b>\n\n```sh\n# comment\n```\n",
                 ((1, 0, None), (7, 1, None)), id="raw-text-with-generated-heading"),
    pytest.param([("title", "1. See\n[x](/y)", True), ("text", ["Body"])], True, "1\\. See [x](/y)\n\nBody\n",
                 ((1, 0, "1. See [x](/y)"), (3, -1, None)), id="repeated-title"),
    pytest.param([("title", "Plain", False), ("text", ["Body"])], True, "Body\n", ((1, 0, "Plain"),), id="title"),
    pytest.param([("block", ["```python", "```"])], True, "", ((1, 0, None),), id="empty-code"),
])
def test_assembly_reports_unit_title_and_heading_lines(blocks, escaped, body, outline):
    # GIVEN the blocks of one unit from an escaped or a raw route
    # WHEN they are assembled with an omission found in the document
    actual = rendered(blocks, escaped=escaped, found=["Page 2: unreadable"])
    # THEN generated headings get their level and the outline counts real body lines
    assert actual == (body, outline, ("Page 2: unreadable",)), "body-only output depends on exact line numbers"


def test_omissions_found_in_a_document_reach_its_file_and_receipt(tmp_path, monkeypatch):
    # GIVEN a mail route that reports one omission of its own
    path = tmp_path / "mail.eml"
    path.write_bytes(b"Subject: x\n\ny\n")
    monkeypatch.setitem(service.ROUTES, ".eml", common.Route(
        "eml", "chapter", (".eml",), lambda source, _sheets, _html_content: common._assemble(
            source, "eml", "chapter", 1, [(1, "x", [("text", ["y"])])], common.new_tally(),
            not_carried=("attachments",), escaped=True, found=("unreadable part 2",)), ("attachments",)))
    # WHEN the public API converts it
    code, receipt, markdown = brewdoc.run(path)
    # THEN the receipt and Known omissions both name it after the general omissions
    assert (code, receipt["not_carried"], "- attachments\n- unreadable part 2\n" in markdown) == (
        0, ["attachments", "unreadable part 2"], True), "a caller must see what this document lost"


def alternative(choice=None, fallback=None):
    """Write one `mc:AlternateContent` with the branches that are given."""
    branches = {"Choice": choice, "Fallback": fallback}
    return "<mc:AlternateContent>%s</mc:AlternateContent>" % "".join(
        "<mc:%s>%s</mc:%s>" % (name, content, name) for name, content in branches.items() if content is not None)


@pytest.mark.parametrize(("content", "expected"), [
    pytest.param(alternative("<x:t>new</x:t>", "<y:t>old</y:t>"), ["Fallback"], id="fallback-text"),
    pytest.param(alternative("<m:t>a+b</m:t>", "<y:pic/><y:t> </y:t>"), ["Choice"], id="formula-and-its-picture"),
    pytest.param(alternative("<x:ink/>", "<y:pic/>"), ["Fallback"], id="picture-of-ink"),
    pytest.param(alternative("<x:ink/>", "<y:imagedata/>"), ["Fallback"], id="legacy-picture"),
    pytest.param(alternative("<x:t>new</x:t>"), ["Choice"], id="choice-only"),
    pytest.param(alternative("", ""), ["Choice"], id="nothing-to-read"),
    pytest.param(alternative(fallback=""), ["Fallback"], id="fallback-only"),
    pytest.param(alternative(), [None], id="no-branch"),
    pytest.param(alternative("<x:t>new</x:t>", alternative("<x:t>inner</x:t>", "")), ["Fallback", "Choice"],
                 id="text-of-an-inner-choice"),
    pytest.param(alternative("<x:t>new</x:t>", alternative("<x:ink/>", "<y:pic/>")), ["Choice", "Fallback"],
                 id="picture-of-an-inner-fallback"),
    pytest.param(alternative("<x:t>new</x:t>", alternative("<x:t> </x:t>", "") + "<y:t>old</y:t>"),
                 ["Fallback", "Choice"], id="text-beside-an-inner-alternative"),
])
def test_alternative_content_reads_the_branch_that_holds_the_text(content, expected):
    # GIVEN one object in several versions, some of them nested
    root = ET.fromstring('<r xmlns:mc="%s" xmlns:x="urn:x" xmlns:y="urn:y" xmlns:m="urn:m">%s</r>' % (MC, content))
    # WHEN the branch of every alternative is chosen
    branches = common._alternate_branches(root)
    # THEN text wins over pictures and inner alternatives count by what they show themselves
    names = {None: None, **{element: element.tag.partition("}")[2] for element in root.iter()}}
    assert [names[branches[item]] for item in root.iter("{%s}AlternateContent" % MC)] == expected, (
        "a formula, drawing or its replacement must be read exactly once")


def test_alternatives_nest_deeper_than_python_recursion():
    # GIVEN more nested alternatives than Python can recurse, with text only in the innermost one
    levels = sys.getrecursionlimit() + 50
    opening, closing = alternative("", "|").split("|")
    root = ET.fromstring('<r xmlns:mc="%s">%s<t>deep</t>%s</r>' % (MC, opening * levels, closing * levels))
    # WHEN the branches are chosen
    branches = common._alternate_branches(root)
    # THEN every level reads the branch that leads to the text
    assert [branch.tag for branch in branches.values()] == ["{%s}Fallback" % MC] * levels, (
        "allowed XML depth must not end in a recursion error")


@pytest.mark.parametrize(("part", "limits", "expected"), [
    pytest.param("good.xml", {}, ("root", 16, 1, 3), id="readable"),
    pytest.param("missing.xml", {}, (None, 0, 0, 0), id="missing"),
    pytest.param("broken.xml", {}, (None, 0, 0, 0), id="malformed"),
    pytest.param("damaged.xml", {}, (None, 0, 0, 0), id="bad-checksum"),
    pytest.param("good.xml", {"document_characters": 2}, (None, 0, 0, 0), id="over-a-limit"),
])
def test_an_unreadable_optional_part_is_skipped_and_costs_nothing(part, limits, expected):
    # GIVEN a package with a readable part, a malformed part and one with a wrong checksum
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("good.xml", "<root>abc</root>")
        package.writestr("broken.xml", "<root>abc<child></root>")
        package.writestr("damaged.xml", "<root>before</root>")
    data = archive.getvalue().replace(b"before", b"after!")
    budget = common._ZipBudget(limits={**common.ZIP_XML_LIMITS, **limits})
    # WHEN an optional part is read
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        root = common._optional_xml_part(package, part, budget)
    # THEN only a readable part is returned and charged
    actual = (getattr(root, "tag", None), budget.consumed_bytes, budget.total_elements, budget.total_characters)
    assert actual == expected, "a damaged extra part must neither stop a conversion nor use up its limits"
