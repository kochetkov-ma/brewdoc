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
from inspection_contract import rendering_result
import test_docx_structure as word
import test_odf_structure as odf
import test_pptx_structure as slides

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
    pytest.param("~", "5", "\\~", id="tilde-can-close"),
    pytest.param("~5", "\n", "~5", id="tilde-after-a-break"),
])
def test_escaping_depends_on_the_character_already_written(text, before, expected):
    # GIVEN text that follows an already written character
    # WHEN it is escaped within exactly the bytes it needs
    escaped = common._escape_markdown_text(text, before=before, max_markdown_bytes=len(expected))
    # THEN the character decides about `_` and `~` and is not written again
    assert escaped == expected, "only a character that can act as Markdown needs a backslash"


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
    pytest.param("20, 21", "super", " ", "²⁰, ²¹", id="note-numbers-after-a-blank"),
    pytest.param("1; 3 ", "sub", "", "₁; ₃ ", id="numbers-at-the-start"),
    pytest.param("20, 21", "super", "x", "^(20, 21)", id="numbers-after-a-base"),
    pytest.param("20, x", "super", " ", "20, x", id="mixed-list-without-a-base"),
    pytest.param("x", "super", "2", "^x", id="one-character"),
    pytest.param("n+1", "super", "2", "^(n+1)", id="group"),
    pytest.param("2^n", "super", "2", "^(2^n)", id="nested-from-the-inside"),
    pytest.param("nk", "super", "2", "^(nk)", id="letters-above"),
    pytest.param("max", "sub", "x", "_max", id="letters-below"),
    pytest.param("n+1", "sub", "b", "_(n+1)", id="group-below"),
    pytest.param("(n+1)", "sub", "b", "_(n+1)", id="group-with-its-own-brackets"),
    pytest.param("(a)(b)", "super", "x", "^((a)(b))", id="two-bracketed-groups"),
    pytest.param("th", "super", "5", "th", id="ordinal"),
    pytest.param("TM", "super", "x", "TM", id="trademark-in-capitals"),
    pytest.param("rs.", "super", "M", "rs.", id="abbreviation"),
    pytest.param("[1]", "super", "x", "[1]", id="note-mark"),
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
    pytest.param([STRUCK[0], "from ~5 GB ", ("`", "~/x"), STRUCK[1]], "~~from \\~5 GB `~/x`~~", id="struck-about"),
    pytest.param(["a ~", STRUCK[0], "b", STRUCK[1]], "a \\~~~b~~", id="struck-after-a-tilde"),
    pytest.param(["~5 ", STRONG[0], " ~/bin", STRONG[1], STRONG[0], " ~6", STRONG[1]], "~5 **\\~/bin ~6**",
                 id="tilde-behind-a-marker"),
    pytest.param([STRONG[0], "~~old~~", STRONG[1]], "**~~old~~**", id="finished-deletion-behind-a-marker"),
    pytest.param([STRUCK[0], "a", STRUCK[1], STRONG[0], "(b)", STRONG[1]], "~~a~~(b)",
                 id="github-looks-past-struck-to-open-strong"),
    pytest.param([STRONG[0], "a ~", STRONG[1], " b"], "a ~ b", id="github-looks-past-a-tilde-to-close-strong"),
    pytest.param([STRONG[0], "Price:", STRONG[1], "\u20ac5"], "Price:\u20ac5", id="github-reads-a-symbol-as-a-letter"),
    pytest.param([STRUCK[0], "(5)", STRUCK[1], "\u20ac6"], "~~(5)~~ \u20ac6", id="struck-before-a-symbol"),
    pytest.param([("[", True), STRUCK[0], "a", "\n", "\n", "b", STRUCK[1], ("](/x)", False)],
                 "[~~a~~](/x)\n\n[~~b~~](/x)", id="link-across-paragraphs"),
    pytest.param(["a", STRONG[0], " ", "\n", "x", STRONG[1]], "a \n**x**", id="break-after-an-opening-space"),
    pytest.param([STRONG[0], "x", "\n", STRONG[1], " y"], "**x**\ny", id="break-before-a-closing-space"),
    pytest.param(["a", STRONG[0], "\n", "\n", "x", STRONG[1]], "a\n\n**x**", id="two-breaks"),
    pytest.param([("[", True), ("`", "bar()"), ("](/x)", False)], "[`bar()`](/x)", id="code-in-a-link"),
    pytest.param([("`", "x"), ("`", "y<z")], "`xy<z`", id="code-neighbours"),
    pytest.param([("`", "x"), STRONG[0], ("`", "y"), STRONG[1], "z"], "`xy`z", id="code-around-a-lost-marker"),
    pytest.param([("`", "`a` b")], "`` `a` b ``", id="code-with-backticks"),
    pytest.param([("`", "a\r\nb\nc")], "`a b c`", id="code-line-breaks"),
    pytest.param(["a", ("`", " \n "), "b"], "a b", id="blank-code"),
    pytest.param(["is ", ("$", "\\frac{1}{2}"), "."], "is $`\\frac{1}{2}`$.", id="formula"),
])
def test_inline_tokens_keep_struck_text_code_formulas_and_breaks(parts, expected):
    # GIVEN escaped text mixed with struck, code and formula tokens
    # WHEN they are resolved together with emphasis
    text = common._emphasis(parts)
    # THEN deletion marks always act, code and formulas stay verbatim, neighbours merge and no break is lost
    assert text == expected, "a reader must never see deleted text as current or a broken code span"


@pytest.mark.parametrize(("line", "expected"), [
    pytest.param(":-:| --- |  ", "\\:-:| --- |  ", id="table-delimiter-row"),
    pytest.param(":-%sx" % (" " * 400_000), ":-%sx" % (" " * 400_000), id="long-gap-in-linear-time"),
])
def test_only_a_whole_delimiter_row_is_escaped(line, expected):
    # GIVEN a line that starts like the delimiter row of a table
    # WHEN it becomes the start of a Markdown line
    actual = common._escape_line_start(line)
    # THEN only a complete row gets a backslash, however long its gaps are
    assert actual == expected, "source text must not open a table or stall on a long gap"


def test_neighbouring_code_is_joined_once(monkeypatch):
    # GIVEN a count of all characters that are quoted as code
    sizes, quote = [], common._code_span
    monkeypatch.setattr(common, "_code_span", lambda code: sizes.append(len(code)) or quote(code))
    # WHEN a thousand code elements follow each other
    text = common._emphasis([("`", "x")] * 1000)
    # THEN each is quoted once alone and once in the joined span
    assert (text, sum(sizes)) == ("`%s`" % ("x" * 1000), 2000), "joining must not copy the text again for every element"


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


@pytest.mark.parametrize(("source", "preserve_unicode", "expected", "controls"), [
    pytest.param("line one\u2028line two\x85\u2029end", True, "line one\nline two\n\nend", 0, id="separators"),
    pytest.param("line one\u2028two", False, "line one\ntwo", 0, id="separator-in-ascii"),
    pytest.param("\u062e\u0627\u0646\u0647\u200c\u0647\u0627", True, "\u062e\u0627\u0646\u0647\u200c\u0647\u0627", 0,
                 id="persian-word"),
    pytest.param("\u0915\u094d\u200d\u0937", True, "\u0915\u094d\u200d\u0937", 0, id="joiner-after-a-vowel-sign"),
    pytest.param("\U0001f468\u200d\U0001f469\u200d\U0001f467 \u2764\ufe0f\u200d\U0001f525", True,
                 "\U0001f468\u200d\U0001f469\u200d\U0001f467 \u2764\ufe0f\u200d\U0001f525", 0, id="emoji"),
    pytest.param("\u200ca\u200c\u200cb\u200d 1\u200d2", True, "a\u200cb 12", 4, id="joiners-outside-words"),
    pytest.param("a\u200cb", False, "ab", 1, id="joiner-in-ascii"),
    pytest.param("N\u00b7m 10\u207b\u2076 v\u208b \u22125 \u2612 \u2611 \u2610", False,
                 "N-m 10-6 v- -5 [x] [x] [ ]", 0, id="signs-and-boxes-in-ascii"),
    pytest.param("caf\u00e9\t\t\u20ac5\n\u20ac 6", True, "caf\u00e9 \u20ac5\n\u20ac 6", 0, id="tabs-in-printable-text"),
])
def test_cleaning_keeps_breaks_joined_words_and_signs(source, preserve_unicode, expected, controls):
    # GIVEN text with line separators, joiners, formula signs or form boxes
    tally = common.new_tally()
    # WHEN it is cleaned as Unicode or for the ASCII functions
    cleaned = common.sanitise(source, tally, preserve_unicode=preserve_unicode)
    # THEN nothing that carries meaning is dropped, and only real losses are counted
    assert (cleaned, tally["dropped"]) == (expected, {**common.new_tally()["dropped"], "control_chars": controls}), (
        "a break, a joined word or a sign must not change the text a reader sees")


@pytest.mark.parametrize(("text", "depth", "expected"), [
    pytest.param("I. \n\n Down #", 2, ["## I. Down \\#"], id="heading-with-breaks"),
    pytest.param("C #", 6, ["###### C \\#"], id="deep-heading"),
    pytest.param("one \n# two", None, ["one", "\\# two"], id="paragraph"),
    pytest.param("[^1]: see annex", None, ["[^1]\\: see annex"], id="note-reference-is-no-note"),
])
def test_only_a_paragraph_keeps_its_line_breaks(text, depth, expected):
    # GIVEN escaped text with breaks
    # WHEN it becomes the lines of a heading or a paragraph
    lines = common._source_lines(text, depth)
    # THEN a heading stays whole on one line and no line opens another block
    assert lines == expected, "text after a break in a heading must not fall out of the heading"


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
    pytest.param([TextRun("5"), TextRun("t", bold=True, position="super"), TextRun("h", position="super")], {},
                 "5th", "5th", id="partly-bold-script"),
    pytest.param([TextRun("See "), TextRun("the ", target=SITE), TextRun("policy", bold=True, target=SITE)], {},
                 "See [the **policy**](https://example.org/policy)", "See the policy", id="one-link"),
    pytest.param([TextRun("fact"), TextRun("[1]", position="super", target=SITE), TextRun("[2]", position="super")],
                 {}, "fact[\\[1\\]](https://example.org/policy)\\[2\\]", "fact[1][2]", id="linked-note-mark"),
    pytest.param([TextRun("run", target="javascript:alert(1)"), TextRun(" "), TextRun(" ", target=SITE)], {},
                 "run", "run", id="unsafe-and-blank-links"),
    pytest.param([TextRun("grew 5%"), TextRun("[^1]", literal=True, position="super"), TextRun("[1]")], {},
                 "grew 5%[^1]\\[1\\]", "grew 5%[^1][1]", id="note-reference"),
    pytest.param([TextRun("snake"), TextRun("_case <b>")], {}, "snake_case &lt;b>", "snake_case <b>",
                 id="split-word"),
    pytest.param([TextRun(" one  two\n"), TextRun("three ")], {}, "one two\nthree", "one two three", id="break"),
    pytest.param([TextRun("all bold", bold=True)], {}, "**all bold**", "all bold", id="one-bold-run"),
    pytest.param([TextRun("(cid:12) \ue001 šest")], {}, "(cid:12) - šest", "(cid:12) - šest", id="font-code"),
    pytest.param([TextRun("one\n  \ufb01ve \u20ac")], {}, "one\nfive \u20ac", "one five \u20ac", id="one-plain-run"),
    pytest.param([TextRun("caf\u00e9 so\u00adft x"), TextRun("2", position="super"), TextRun("\u00b73\u22c5y")],
                 {"preserve_unicode": False}, "cafe soft x^2\\*3\\*y", "caf\u00e9 soft x²\u00b73\u22c5y", id="ascii"),
    pytest.param([TextRun("10"), TextRun("-6", position="super"), TextRun(" H"), TextRun("2", position="sub"),
                  TextRun("O"), TextRun("4", position="super", bold=True), TextRun(" 10⁶ m² Ca²⁺ Na⁺ x₁² xᵢ 1ᵉʳ 2½")],
                 {"preserve_unicode": False}, "10^(-6) H_2O^4 10^6 m^2 Ca^(2+) Na+ x_1^2 x_i 1er 2 1/2",
                 "10⁻⁶ H₂O⁴ 10⁶ m² Ca²⁺ Na⁺ x₁² xᵢ 1ᵉʳ 2½", id="scripts-in-ascii"),
    pytest.param([TextRun("x"), TextRun("½", position="super"), TextRun("y x"), TextRun("½", position="sub"),
                  TextRun(" ¾"), TextRun("2", position="super"), TextRun(" 2½² x²½ ¼½ ½2 ⅓")],
                 {"preserve_unicode": False}, "x^(1/2)y x\\_(1/2) (3/4)^2 (2 1/2)^2 x^2 1/2 1/4 1/2 (1/2)2 1/3",
                 "x^½y x_½ ¾² 2½² x²½ ¼½ ½2 ⅓", id="fractions-in-ascii"),
    pytest.param([TextRun("x½ ½x a/½ a÷½ ¾^2 (a)½ ½(a) 2½kg 2"), TextRun("½", bold=True),
                  TextRun("kg (½) 3-½, ½-inch")], {"preserve_unicode": False},
                 "x(1/2) (1/2)x a/(1/2) a/(1/2) (3/4)^2 (a)(1/2) (1/2)(a) (2 1/2)kg 2 **1/2**kg (1/2) 3-1/2, 1/2-inch",
                 "x½ ½x a/½ a÷½ ¾^2 (a)½ ½(a) 2½kg 2½kg (½) 3-½, ½-inch", id="fractions-beside-operands-in-ascii"),
    pytest.param([TextRun("1⁄2 2¹⁄₂ ¹⁄₂² mv²⁄₂ 10²⁄3")], {"preserve_unicode": False},
                 "1/2 2 1/2 (1/2)^2 mv^2/\\_2 10^2/3", "1⁄2 2¹⁄₂ ¹⁄₂² mv²⁄₂ 10²⁄3", id="fraction-slashes-in-ascii"),
    pytest.param([TextRun("1,250½kg 1.250½ 3.5.2½ 1,½ 12.05.2024 1,250¹⁄₂kg (a+b)²⁄₂ [a]²⁄₂")],
                 {"preserve_unicode": False}, "(1,250 1/2)kg 1.250 1/2 3.5.2 1/2 1,1/2 12.05.2024 (1,250 1/2)kg"
                 " (a+b)^2/\\_2 \\[a\\]^2/\\_2", "1,250½kg 1.250½ 3.5.2½ 1,½ 12.05.2024 1,250¹⁄₂kg (a+b)²⁄₂ [a]²⁄₂",
                 id="whole-numbers-and-squares-in-ascii"),
    *(pytest.param([TextRun(before), TextRun("3", position="super"), TextRun("/"), TextRun("16", position="sub"),
                    TextRun("-inch")], {"preserve_unicode": unicode}, text, label, id=name)
      for name, before, unicode, text, label in [
          ("raised-and-lowered-fraction-in-ascii", "", False, "3/16-inch", "³/₁₆-inch"),
          ("raised-and-lowered-mixed-number-in-ascii", "2", False, "2 3/16-inch", "2³/₁₆-inch"),
          ("cube-over-a-lowered-number-in-ascii", "x", False, "x^3/\\_(16)-inch", "x³/₁₆-inch"),
          ("raised-and-lowered-fraction", "2 ", True, "2 ³/₁₆-inch", "2 ³/₁₆-inch")]),
    pytest.param([TextRun("é 7/8/2024 a/1 1.2/3 snake_case C:/a/1 1/2x x1/2 2^1/2 (a)1/2")],
                 {"preserve_unicode": False}, "e 7/8/2024 a/1 1.2/3 snake_case C:/a/1 1/2x x1/2 2^1/2 (a)1/2",
                 "é 7/8/2024 a/1 1.2/3 snake_case C:/a/1 1/2x x1/2 2^1/2 (a)1/2", id="ordinary-slashes-in-ascii"),
    pytest.param([TextRun("1", position="super"), TextRun(" Note ² in 1974 "), TextRun("20, 21", position="super")],
                 {"preserve_unicode": False}, "1 Note 2 in 1974 20, 21", "¹ Note ² in 1974 ²⁰, ²¹",
                 id="scripts-without-a-base-in-ascii"),
])
def test_office_runs_become_inline_markdown_and_a_plain_label(runs, options, text, label):
    # GIVEN the runs of one paragraph
    tally = common.new_tally()
    # WHEN they are written as text and as a label
    actual = common._run_text(runs, tally, **options), common._run_label(runs), tally["dropped"]["soft_hyphens"]
    # THEN split words, formats, scripts and links join, and only the text counts losses
    hyphens = sum(run.text.count("\u00ad") for run in runs)
    assert actual == (text, label, hyphens), "run boundaries must not show in the text, the label or the counters"


@pytest.mark.parametrize(("write", "expected"), [
    pytest.param(lambda text, tally: common._run_text([TextRun(text)], tally), "a (cid:12) - šest", id="one-run"),
    pytest.param(lambda text, tally: common._run_text([TextRun(text, bold=True)], tally), "**a (cid:12) - šest**",
                 id="formatted-run"),
    pytest.param(lambda text, tally: common._run_text([TextRun(text)], tally, preserve_unicode=False),
                 "a (cid:12) - sest", id="ascii"),
    pytest.param(lambda text, tally: common._plain_line(text, tally, True), "a (cid:12) - šest", id="description"),
])
def test_office_text_keeps_font_codes_and_real_words(write, expected):
    # GIVEN a typed `(cid:12)`, a private-use character and a Czech word
    tally = common.new_tally()
    # WHEN an Office helper writes them
    actual = write("a (cid:12) \ue001 šest", tally)
    # THEN only the private-use character, whose font is gone, is replaced and counted
    counted = common.new_tally()
    counted["dropped"]["pua_glyphs"] = 1
    assert (actual, tally) == (expected, counted), "damage of PDF fonts must not be looked for in typed text"


@pytest.mark.parametrize("write", [
    pytest.param(lambda folder, text: word.word(folder / "a.docx", word.par(text) + word.par(
        word.drawing("wordprocessingShape", 'descr="%s"' % text))), id="docx"),
    pytest.param(lambda folder, text: slides.deck(folder, slides.shape("N", slides.par(text)), slides.drawing(
        "cxnSp", 'descr="%s"' % text)), id="pptx"),
    pytest.param(lambda folder, text: odf.source(folder / "a.odt", odf.p(text) + "<draw:rect>%s</draw:rect>"
                                                 % odf.alt("", text)), id="odt"),
])
def test_office_files_keep_font_codes_and_real_words(tmp_path, write):
    # GIVEN a paragraph and a shape description with the same typed text
    path = write(tmp_path, "a (cid:12) \ue001 šest")
    # WHEN the public service renders the file
    code, receipt, markdown = rendering_result(brewdoc.run(path))
    # THEN both keep the code and the word, and only the private-use characters are counted
    lines = [line for line in markdown.split("\n") if "(cid:" in line]
    dropped = {**common.new_tally()["dropped"], "pua_glyphs": 2}
    assert (code, lines, receipt["dropped"], receipt["broken_ligature_words"]) == (
        0, ["a (cid:12) - šest", 'Shape: alt="a (cid:12) - šest"'], dropped, 0), "typed text is not a damaged PDF font"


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
    pytest.param([(0, "2. ", "Two"), (1, "1. ", "Sub"), (0, "3. ", "Three"), (0, "1. ", "One"), (0, "2. ", "Again"),
                  (0, "4. ", "Four")], "2. Two\n   1. Sub\n3. Three\n\n1) One\n2) Again\n\n4. Four\n",
                 id="restarted-and-skipped-numbers"),
])
def test_flat_items_nest_like_an_html_list(items, expected):
    # GIVEN the items of one unbroken list with their levels
    # WHEN they are nested and rendered
    body = rendered(common._flat_list([(level, marker, [("text", [text])]) for level, marker, text in items]))[0]
    # THEN each level sits below its parent marker, and another type or number starts a new list
    assert body == expected, "Office lists need the spacing HTML lists have and must show their own numbers"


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
    # GIVEN cells with a break, blank lines, a typed tag, a pipe, a number, leading tildes and a struck second line
    rows = [["N\ntwo", "\n a|b \n\n"], ["<br>", 1.5], ["~\n~", "~5\n~6"], ["keep\n~~old~~"]]
    expected = ["| N<br>two | a\\|b |", "| --- | --- |", "| &lt;br> | 1.5 |", "| ~<br>\\~ | ~5<br>~6 |",
                "| keep<br>~~old~~ |  |"]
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
                 "#### Terms\n\n> - a\n> - ### Card\n\n###### Deep\n",
                 ((1, 0, None), (3, 2, None), (6, 1, None), (8, 5, None)), id="escaped-headings"),
    pytest.param([("text", ["# typed\n```", "<b> &lt;"]), ("heading", ["# Real"]), ("list", ["- &lt;b>"]),
                  ("block", ["```sh", "# comment", "```"])], False,
                 "# typed\n\\```\n&lt;b> &amp;lt;\n\n### Real\n\n- &lt;b>\n\n```sh\n# comment\n```\n",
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
        "eml", "chapter", (".eml",), lambda source, _sheets: common._assemble(
            source, "eml", "chapter", 1, [(1, "x", [("text", ["y"])])], common.new_tally(),
            not_carried=("attachments",), escaped=True, found=("unreadable part 2",)), ("attachments",)))
    # WHEN the public API converts it
    code, receipt, markdown = brewdoc.run(path)
    # THEN the receipt and Known omissions both name it after the general omissions
    assert (code, receipt["not_carried"], "- attachments\n- unreadable part 2\n" in markdown) == (
        0, ["attachments", "unreadable part 2"], True), "a caller must see what this document lost"


@pytest.mark.parametrize(("name", "signature", "text", "reason"), [
    pytest.param("a.docx", "d0cf11e0a1b11ae1", "EncryptedPackage\0", "document is password-protected: %s", id="word"),
    pytest.param("a.pptx", "d0cf11e0a1b11ae1", "EncryptedPackage\0", "presentation is password-protected: %s",
                 id="powerpoint"),
    pytest.param("a.docx", "d0cf11e0a1b11ae1", "WordDocument\0 on the EncryptedPackage stream",
                 "document unreadable: %s: File is not a zip file", id="old-format-about-encryption"),
    pytest.param("a.docx", "fffe", "EncryptedPackage\0", "document unreadable: %s: File is not a zip file",
                 id="no-ole-file"),
])
def test_a_protected_office_file_is_refused_as_such(tmp_path, name, signature, text, reason):
    # GIVEN a file that is no ZIP package and holds one stream name or text
    path = tmp_path / name
    path.write_bytes(bytes.fromhex(signature) + bytes(504) + text.encode("utf-16-le"))
    # WHEN the public API reads it
    code, receipt, markdown = brewdoc.run(path)
    # THEN only the stream of an encrypted package is called a password
    assert (code, receipt["reason"], markdown) == (1, reason % path, ""), (
        "a reader must learn that a password, not damage, stops the conversion")


@pytest.mark.parametrize(("heads", "numbers", "kept", "dropped"), [
    pytest.param(set(), set(), ["Report 7", "7", "Text"], (0, 0), id="none-known"),
    pytest.param({"Report #"}, set(), ["7", "Text"], (1, 0), id="running-head"),
    pytest.param(set(), {"7"}, ["Report 7", "Text"], (0, 1), id="page-number"),
])
def test_only_known_page_furniture_is_dropped(heads, numbers, kept, dropped):
    # GIVEN lines of a page with a running head and a page number
    tally = common.new_tally()
    # WHEN the known ones are dropped
    lines = common._drop_furniture(["Report 7", "7", "Text"], heads, numbers, tally)
    # THEN every dropped line is counted and all others stay
    assert (lines, tally["dropped"]["running_heads"], tally["dropped"]["page_numbers"]) == (kept, *dropped), (
        "a line may only disappear when it is known furniture, and never without a count")


@pytest.mark.parametrize(("text", "expected"), [
    pytest.param("di\u0161erent \u0161ort o\u0161", 3, id="inside-start-end"),
    pytest.param("a\u0161b\u0161c \u0161 1\u01612 \u0161\u0161a", 3, id="repeated-and-alone"),
    pytest.param("a" * 200_000 + " di\u0161er", 1, id="long-word"),
])
def test_broken_ligature_words_are_counted_once_in_linear_time(text, expected):
    # GIVEN words in which a broken font wrote one letter for `ff`
    tally = common.new_tally()
    # WHEN the text is cleaned
    common.sanitise(text, tally, preserve_unicode=True)
    # THEN each run of letters around the letter counts once
    assert tally["broken_ligature_words"] == expected, "the counter must not change or stall on a very long word"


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
    pytest.param("good.xml", {}, ("root", 48, 3, 9), id="readable"),
    pytest.param("missing.xml", {}, (None, 0, 0, 0), id="missing"),
    pytest.param("broken.xml", {}, (None, 69, 6, 9), id="malformed"),
    pytest.param("damaged.xml", {}, (None, 0, 0, 0), id="bad-checksum"),
    pytest.param("good.xml", {"document_characters": 2}, (None, 48, 3, 0), id="over-a-limit"),
    pytest.param("broken.xml", {"consumed_bytes": 50}, (None, 46, 4, 6), id="stopped-at-the-limit"),
])
def test_an_unreadable_optional_part_is_skipped_and_still_counts(part, limits, expected):
    # GIVEN a package with a readable part, a malformed part and one with a wrong checksum
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("good.xml", "<root>abc</root>")
        package.writestr("broken.xml", "<root>abc<child></root>")
        package.writestr("damaged.xml", "<root>before</root>")
    data = archive.getvalue().replace(b"before", b"after!")
    budget = common._ZipBudget(limits={**common.ZIP_XML_LIMITS, **limits})
    # WHEN an optional part is read three times
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        root = [common._optional_xml_part(package, part, budget) for _read in range(3)][-1]
    # THEN only a readable part is returned, and every byte read counts until the limit stops the next read
    actual = (getattr(root, "tag", None), budget.consumed_bytes, budget.total_elements, budget.total_characters)
    assert actual == expected, "a damaged extra part must not stop a conversion, and many must not run without a limit"
