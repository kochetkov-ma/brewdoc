"""Linear text and TeX of MathML and Office formulas."""

import re
import xml.etree.ElementTree as ET

import pytest

from brewdoc._formula import formula_tex, linear_formula, office_formula
from brewdoc.common import new_tally, sanitise

TRANSITIONAL = "http://schemas.openxmlformats.org/officeDocument/2006/math"
STRICT = "http://purl.oclc.org/ooxml/officeDocument/math"
HALF = "<mfrac><mn>1</mn><mn>2</mn></mfrac>"
SUM = "<mrow><mi>a</mi><mo>+</mo><mi>b</mi></mrow>"
SQUARE = "<msup><mi>x</mi><mn>2</mn></msup>"
PLUS_ONE = "<mo>+</mo><mn>1</mn>"
CASES = "<mfenced open='{' close=''><mtable><mtr><mtd><mn>0</mn></mtd></mtr><mtr><mtd><mn>1</mn></mtd></mtr></mtable></mfenced>"
ROWS = "<mtable><mtr><mtd><mi>a</mi></mtd></mtr><mtr><mtd><mi>b</mi></mtd></mtr></mtable>"
TO_ZERO = "<mrow><mi>x</mi><mo>→</mo><mn>0</mn></mrow>"
OF_X = "<mi>f</mi><mo>(</mo><mi>x</mi><mo>)</mo>"
DEPTH = 16_384


def _math(content):
    """Copy a small MathML source into nodes the way the HTML and EPUB readers do."""
    def copy(element):
        children = [part for child in element for part in (copy(child), ("", child.tail or "", [], {}))]
        return element.tag, element.text or "", children, dict(element.attrib)
    return copy(ET.fromstring(f"<math>{content}</math>"))


def _office(content, namespace=TRANSITIONAL):
    """Parse one Office formula; «x» abbreviates a math run."""
    runs = re.sub("«(.*?)»", r"<r><t>\1</t></r>", content)
    return ET.fromstring(f'<oMath xmlns="{namespace}" xmlns:m="{namespace}" xmlns:w="urn:w">{runs}</oMath>')


@pytest.mark.parametrize(("source", "expected"), [
    pytest.param(HALF, "1/2", id="fraction"),
    pytest.param(f"<mfrac>{SUM}<mn>2</mn></mfrac>", "(a+b)/2", id="fraction-sum"),
    pytest.param(f"\n<mfrac>\n<mn>1</mn>\n{SUM}\n</mfrac>\n", "1/(a+b)", id="fraction-indented-source"),
    pytest.param("<mfrac><mrow><mn>1</mn><mn>2</mn></mrow><mn>5</mn></mfrac>", "12/5", id="fraction-split-digits"),
    pytest.param(f"<mfrac>{HALF}<mn>3</mn></mfrac>", "(1/2)/3", id="fraction-in-fraction"),
    pytest.param(f"<mn>2</mn>{HALF}", "2 1/2", id="mixed-number"),
    pytest.param(f"<mn>2</mn>{HALF}<mtext> cups</mtext>", "(2 1/2) cups", id="mixed-number-before-text"),
    pytest.param(f"<mrow><mo>−</mo><mn>2</mn></mrow>{HALF}<mi>x</mi>", "−(2 1/2)x", id="mixed-number-before-letter"),
    pytest.param(f"<mn>2</mn>{HALF}<mo>%</mo>", "(2 1/2)%", id="mixed-number-before-percent"),
    pytest.param("<mn>2</mn><mo>&#x2064;</mo><mfrac><mn>3</mn><mn>4</mn></mfrac>", "2 3/4", id="mixed-number-marked"),
    pytest.param(f"{HALF}<mi>x</mi>", "(1/2)x", id="fraction-before-operand"),
    pytest.param(f"<mrow><mi>y</mi><mo>+</mo>{HALF}</mrow><mi>x</mi>", "y+(1/2)x", id="fraction-ending-a-group"),
    pytest.param(f"<msup><mrow><mi>a</mi><mo>+</mo>{HALF}</mrow><mrow/></msup><mi>x</mi>", "(a+1/2)x",
                 id="fraction-ending-an-unscripted-base"),
    pytest.param(f"<mi>x</mi>{HALF}", "x(1/2)", id="fraction-after-operand"),
    pytest.param(f"<mn>3</mn><mo>/</mo>{HALF}", "3/(1/2)", id="fraction-after-slash"),
    pytest.param(f"<mo>√</mo><mfrac>{SUM}<mi>c</mi></mfrac>", "√((a+b)/c)", id="fraction-after-a-typed-root"),
    pytest.param(f"<mn>2</mn><mo>^</mo><mo>−</mo>{HALF}<mi>x</mi>", "2^(−1/2)x",
                 id="signed-fraction-after-a-typed-caret"),
    pytest.param(f"<mi>x</mi><mo>_</mo>{HALF}<mi>y</mi>", "x_(1/2)y", id="fraction-after-a-typed-underscore"),
    pytest.param(f"{HALF}<mo>^</mo><mn>2</mn>", "(1/2)^2", id="fraction-before-a-typed-caret"),
    pytest.param(f"<mn>2</mn><mo>^</mo><mo>−</mo>{HALF}<mo>^</mo><mn>2</mn>", "2^−(1/2)^2",
                 id="signed-fraction-between-typed-carets"),
    pytest.param(f"<mn>3</mn><mo>/</mo><mo>−</mo>{HALF}", "3/(−1/2)", id="signed-fraction-after-slash"),
    pytest.param(f"<mn>2</mn><mo>^</mo><mo>&#x2062;</mo><mo>−</mo>{HALF}", "2^·(−1/2)",
                 id="signed-fraction-after-a-caret-and-invisible-times"),
    pytest.param(f"<mn>2</mn><mo>&#x2062;</mo>{HALF}", "2(1/2)", id="fraction-after-invisible-times"),
    pytest.param(f"{HALF}<mo>|</mo><mi>x</mi><mo>|</mo>", "(1/2)|x|", id="fraction-before-bars"),
    pytest.param("<mo>(</mo><mfrac linethickness='0'><mi>n</mi><mi>k</mi></mfrac><mo>)</mo>", "(n; k)",
                 id="stack-without-a-line"),
    pytest.param(f"<mfrac linethickness='0'><mi>n</mi><mi>k</mi></mfrac>{PLUS_ONE}", "(n; k)+1",
                 id="stack-before-operator"),
    pytest.param(SQUARE, "x^2", id="superscript"),
    pytest.param("<msub><mi>x</mi><mn>0</mn></msub>", "x_0", id="subscript"),
    pytest.param(f"{SQUARE}<mn>3</mn>", "x^2·3", id="digit-after-script"),
    pytest.param(f"{SQUARE}<mi>dx</mi>", "x^2 dx", id="word-after-script"),
    pytest.param(f"{SQUARE}<mo>·</mo><mi>y</mi>", "x^2·y", id="source-dot-after-script"),
    pytest.param("<msup><mi>2x</mi><mn>2</mn></msup><mfrac><mn>1</mn><mi>2x</mi></mfrac>", "(2x)^2(1/(2x))",
                 id="token-of-digit-and-letter"),
    pytest.param("<msup><mi>x</mi><mn>23</mn></msup>", "x^(23)", id="long-superscript"),
    pytest.param(f"<msup>{SUM}<mn>2</mn></msup>", "(a+b)^2", id="script-on-sum"),
    pytest.param("<mo>(</mo><mi>a</mi><msup><mo>)</mo><mn>2</mn></msup>", "(a)^2", id="script-on-closing-bracket"),
    pytest.param(f"<msup>{SQUARE}<mn>3</mn></msup>", "(x^2)^3", id="script-on-script"),
    pytest.param("<msup><mn>2</mn><msup><mn>2</mn><mi>n</mi></msup></msup>", "2^(2^n)", id="script-in-script"),
    pytest.param("<msubsup><mi>x</mi><mi>i</mi><mrow><mo>−</mo><mn>1</mn></mrow></msubsup>", "x_i^(−1)",
                 id="both-scripts"),
    pytest.param("<msup><mi>f</mi><mo>′</mo></msup><mo>(</mo><mi>x</mi><mo>)</mo>", "f′(x)", id="prime"),
    pytest.param("<msup><mn>20</mn><mo>∘</mo></msup><mi>C</mi>", "20°C", id="degree"),
    pytest.param(f"<mn>22</mn><msup>{HALF}<mo>∘</mo></msup><mo>&gt;</mo><mn>22</mn><mfrac><mn>1</mn><msup><mn>2</mn><mo>∘</mo></msup></mfrac>",
                 "22 1/2°>22 1/(2°)", id="degree-on-mixed-number"),
    pytest.param("<mmultiscripts><mi>C</mi><none/><none/><mprescripts/><mn>6</mn><mn>14</mn></mmultiscripts>",
                 "_6^(14) C", id="scripts-before-base"),
    pytest.param("<mo>→</mo><mmultiscripts><mi>N</mi><mprescripts/><none/><mn>14</mn></mmultiscripts>", "→ ^(14) N",
                 id="scripts-before-base-after-operator"),
    pytest.param("<mover><mi>x</mi><mn>2</mn></mover>", "over(x, 2)", id="above-operand"),
    pytest.param("<munder><mi>x</mi><mn>2</mn></munder>", "under(x, 2)", id="below-operand"),
    pytest.param("<mover><mo>→</mo><mi>f</mi></mover><mi>B</mi>", "→^f B", id="above-operator"),
    pytest.param(f"<munder><mo>lim</mo>{TO_ZERO}</munder>{OF_X}", "lim_(x→0) f(x)", id="limit"),
    pytest.param("<munderover><mo>∑</mo><mrow><mi>i</mi><mo>=</mo><mn>1</mn></mrow><mi>n</mi></munderover>"
                 "<msub><mi>a</mi><mi>i</mi></msub>", "∑_(i=1)^n a_i", id="sum"),
    pytest.param(f"<msubsup><mo>∫</mo><mn>0</mn><mn>1</mn></msubsup>{OF_X}<mspace width='0.2em'/><mi>dx</mi>",
                 "∫_0^1 f(x) dx", id="integral"),
    pytest.param(f"<mn>3</mn><mfenced>{SUM}</mfenced>", "3(a+b)", id="product-with-fence"),
    pytest.param("<mfenced open='[' close=']' separators=';'><mn>1</mn><mn>2</mn></mfenced>", "[1;2]",
                 id="declared-fence"),
    pytest.param("<mfenced open='' close='|'><mi>y</mi></mfenced>", "y|", id="one-sided-fence"),
    pytest.param("<mo>[</mo><mn>0</mn><mfenced open='|' close=''><mi>a</mi></mfenced>"
                 "<mfenced open='|' close=''><mi>b</mi></mfenced><mo>]</mo>", "[0|a|b]", id="fence-as-divider"),
    pytest.param("<mtable><mtr><mtd><mi>y</mi></mtd><mtd><mo>=</mo><mi>T</mi><mfenced open='(' close=''><mi>a</mi></mfenced>"
                 "</mtd></mtr><mtr><mtd/><mtd><mfenced open='' close=')'><mrow><mo>+</mo><mi>b</mi></mrow></mfenced></mtd></mtr>"
                 "</mtable>",
                 "y=T(a; , +b)", id="fence-split-over-lines"),
    pytest.param(f"<mfenced open='{{' close=''>{ROWS}</mfenced>{PLUS_ONE}", "({a; b)+1", id="open-fence-before-operator"),
    pytest.param(f"<mrow><mo>{{</mo>{ROWS}</mrow>{PLUS_ONE}", "({a; b)+1", id="open-bracket-before-operator"),
    pytest.param(f"<mrow><mo>[</mo>{ROWS}<mo>]</mo></mrow>{PLUS_ONE}", "[a; b]+1", id="closed-brackets-before-operator"),
    pytest.param("<mtable><mtr><mtd><mn>1</mn></mtd><mtd><mn>2</mn></mtd></mtr>"
                 "<mtr><mtd><mn>3</mn></mtd><mtd><mn>4</mn></mtd></mtr></mtable>", "1, 2; 3, 4", id="matrix"),
    pytest.param("<mtable><mtr><mtd/><mtd><mn>2</mn></mtd><mtd/></mtr></mtable>", ", 2", id="blank-cells"),
    pytest.param(f"<mn>1</mn><mo>+</mo>{ROWS}", "1+(a; b)", id="matrix-after-operator"),
    pytest.param("<mtable><mtr><mtd><mi>a</mi></mtd><mtd><mo>=</mo><mi>b</mi></mtd><mtd><mtext>(1)</mtext></mtd></mtr>"
                 "<mtr><mtd/><mtd><mo>≤</mo><mi>c</mi></mtd></mtr></mtable>", "a=b, (1); ≤c", id="aligned-equations"),
    pytest.param(f"<mtable><mtr><mtd><mi>x</mi></mtd><mtd><mo>=</mo>{CASES}</mtd></mtr></mtable>", "x={0; 1",
                 id="aligned-cases"),
    pytest.param(f"<mtable><mtr><mtd><mi>x</mi></mtd><mtd><mo>=</mo>{CASES}</mtd></mtr>"
                 "<mtr><mtd><mi>y</mi></mtd><mtd><mo>=</mo><mn>2</mn></mtd></mtr></mtable>", "(x={0; 1); y=2",
                 id="aligned-cases-before-a-row"),
    pytest.param("<mtable><mtr><mtd><mi>u</mi></mtd><mtd><mo>=</mo></mtd><mtd><mn>0</mn></mtd></mtr>"
                 "<mtr><mtd><mi>A</mi></mtd><mtd><msup><mo>→</mo><mi>f</mi></msup></mtd><mtd><mi>B</mi></mtd></mtr></mtable>",
                 "u=0; A→^f, B", id="relation-in-its-own-cell"),
    pytest.param(f"<mtable><mtr><mtd>{ROWS}</mtd><mtd><mi>c</mi></mtd></mtr></mtable>", "(a; b), c", id="matrix-in-cell"),
    pytest.param("<mo>[</mo><mn>1</mn><mo>,</mo><mspace width='1em'/><mn>2</mn><mo>]</mo>", "[1,2]",
                 id="list-is-not-a-matrix-row"),
    pytest.param("<msqrt><mi>a</mi></msqrt>", "√(a)", id="square-root"),
    pytest.param("<mroot><mi>a</mi><mn>3</mn></mroot>", "root(3, a)", id="cube-root"),
    pytest.param("<mi>x</mi><mi>sin</mi><mo>&#x2061;</mo><mi>x</mi>", "x sin x", id="function-name"),
    pytest.param("<mi>lim&#x2061;</mi><mfenced><mi>x</mi></mfenced>", "lim(x)", id="function-with-invisible-mark"),
    pytest.param("<msub><mi>log</mi><mn>2</mn></msub><mn>8</mn>", "log_2 8", id="function-with-script"),
    pytest.param("<mi>sin</mi><mo>&#x2061;</mo><mo>−</mo><mi>x</mi>", "sin −x", id="function-of-negative"),
    pytest.param("<mover><mi>x</mi><mo>^</mo></mover>", "x\u0302", id="accent-on-one-letter"),
    pytest.param(f"<mover>{SUM}<mo>¯</mo></mover>", "bar(a+b)", id="bar"),
    pytest.param(f"<mover>{SUM}<mo>^</mo></mover>", "hat(a+b)", id="hat"),
    pytest.param("<mover><mi>v</mi><mo>\u20d1</mo></mover>", "overrightharpoon(v)", id="harpoon"),
    pytest.param("<mover><mrow><mi>A</mi><mi>B</mi></mrow><mo>→</mo></mover>", "vec(AB)", id="vector"),
    pytest.param(f"<munder><munder>{SUM}<mo>⏟</mo></munder><mi>n</mi></munder>", "underbrace(a+b)_n", id="brace"),
    pytest.param("<mn>2</mn><mo>&#x2062;</mo><mi>x</mi><mphantom><mi>y</mi></mphantom>", "2x", id="invisible-parts"),
    pytest.param("<mn>2</mn><mo>&#x2062;</mo><mn>3</mn>", "2·3", id="invisible-times-between-numbers"),
    pytest.param("<mn>2</mn><mo>&#x2062;</mo><mo>−</mo><mn>3</mn>", "2·(−3)", id="invisible-times-before-sign"),
    pytest.param("<msub><mi>a</mi><mrow><mn>1</mn><mo>&#x2063;</mo><mn>2</mn></mrow></msub>", "a_(1,2)",
                 id="invisible-comma"),
    pytest.param("<maction selection='2'><mi>a</mi><mi>b</mi></maction>", "b", id="selected-child"),
    pytest.param("<maction selection='0'><mi>a</mi><mi>b</mi></maction>", "a", id="invalid-selection"),
    pytest.param("<mi>a</mi><mspace linebreak='newline'/><mi>b</mi>", "a; b", id="line-break"),
    pytest.param("<menclose notation='radical'><mi>x</mi></menclose>", "√(x)", id="radical-enclosure"),
    pytest.param("<apply><power/><ci>x</ci><cn>2</cn></apply>", "power(x, 2)", id="content-markup"),
    pytest.param("<mtext>area 10<sup>6</sup></mtext>", "area 10^6", id="script-in-text"),
    pytest.param("<mi>𝐴</mi><mi>𝜙</mi><mi>𝐯</mi><mi>𝒜</mi>", "Aϕ𝐯𝒜", id="styled-letters"),
    pytest.param("<menclose>a<mi>b</mi>c</menclose><mfrac><mi>d</mi></mfrac>", "abcd", id="unknown-in-order"),
    pytest.param("<mi>x</mi><mtext>&#160;if </mtext><mi>y</mi>\n<mo>&gt;</mo>\n<mn>5</mn><mtext>kg</mtext>",
                 "x if y>5 kg", id="words"),
    pytest.param("<semantics><mi>A</mi><annotation encoding='StarMath 5.0'>a</annotation></semantics>", "A",
                 id="annotation-is-not-text"),
])
def test_mathml_keeps_its_value_in_linear_text(source, expected):
    # GIVEN a MathML formula whose layout carries meaning
    node = _math(source)
    # WHEN it is written without two-dimensional layout
    actual = linear_formula(node)
    # THEN grouping, order and separators stay readable
    assert actual == expected, "linear MathML must keep the value of the formula"


@pytest.mark.parametrize(("source", "expected"), [
    # The "tika" rows repeat the formulas of Apache Tika's testWORD_omml.docx in order.
    pytest.param("«A=»«π»«r»<sSup><e>«r»</e><sup>«2»</sup></sSup>", "A=πrr^2", id="tika-superscript"),
    pytest.param("«x+y»", "x+y", id="tika-run"),
    pytest.param("«z»", "z", id="tika-letter"),
    pytest.param("«a»<w:hyperlink>«b»</w:hyperlink>«c»", "abc", id="tika-hyperlink"),
    pytest.param("", "", id="tika-empty"),
    pytest.param("«f»<d><dPr/><e>«x»</e></d>", "f(x)", id="tika-default-brackets"),
    pytest.param("«g»<d><dPr/><e><d><dPr/><e>«a+b»</e></d>«c»</e></d>", "g((a+b)c)", id="tika-nested-brackets"),
    pytest.param('<d><dPr><begChr m:val="["/><sepChr m:val=";"/><endChr m:val="]"/></dPr><e>«1»</e><e>«2»</e></d>',
                 "[1;2]", id="tika-separator"),
    pytest.param('<d><dPr><begChr m:val=""/><endChr m:val="|"/></dPr><e>«y»</e></d>', "y|", id="tika-one-sided"),
    pytest.param("<d><dPr/><e><sSup><e>«r»</e><sup>«2»</sup></sSup></e></d>", "(r^2)", id="tika-bracketed-script"),
    pytest.param("<d><dPr/></d>", "()", id="tika-empty-brackets"),
    pytest.param("<sSub><sSubPr/><e>«x»</e><sub>«0»</sub></sSub>", "x_0", id="tika-subscript"),
    pytest.param("<f><fPr/><num>«x+y»</num><den>«2»</den></f>", "(x+y)/2", id="tika-fraction"),
    pytest.param('<f><fPr><type m:val="noBar"/></fPr><num>«n»</num><den>«k»</den></f>', "n; k", id="tika-no-bar"),
    pytest.param('<nary><naryPr><chr m:val="∑"/></naryPr><sub>«i»</sub><sup>«n»</sup><e>«a»</e></nary>',
                 "∑_i^n a", id="tika-sum"),
    pytest.param("<nary><naryPr/><sub/><sup/><e>«t»</e></nary>", "∫ t", id="tika-default-operator"),
    pytest.param('<rad><radPr><degHide m:val="1"/></radPr><deg/><e>«u»</e></rad>', "√(u)", id="tika-square-root"),
    pytest.param("<rad><radPr/><deg>«3»</deg><e>«v»</e></rad>", "root(3, v)", id="tika-cube-root"),
    pytest.param("<m><mPr/><mr><e>«a»</e><e>«b»</e></mr><mr><e>«c»</e><e>«d»</e></mr></m>", "a, b; c, d",
                 id="tika-matrix"),
    pytest.param("<eqArr><eqArrPr/><e>«p»</e><e>«q»</e></eqArr>", "p; q", id="tika-equation-array"),
    pytest.param("<d><dPr/><e><m><mPr/>"
                 "<mr><e><sSub><e>«σ»</e><sub>«2006»</sub></sSub></e><e><sSub><e>«σ»</e><sub>«2006,2007»</sub></sSub></e>"
                 "<e><sSub><e>«σ»</e><sub>«2006,2008»</sub></sSub></e></mr>"
                 "<mr><e><sSub><e>«σ»</e><sub>«2006,2007»</sub></sSub></e><e><sSub><e>«σ»</e><sub>«2007»</sub></sSub></e>"
                 "<e><sSub><e>«σ»</e><sub>«2007,2008»</sub></sSub></e></mr>"
                 "<mr><e><sSub><e>«σ»</e><sub>«2006,2008»</sub></sSub></e><e><sSub><e>«σ»</e><sub>«2007,2008»</sub></sSub></e>"
                 "<e><sSub><e>«σ»</e><sub>«2008»</sub></sSub></e></mr></m></e></d>",
                 "(σ_(2006), σ_(2006,2007), σ_(2006,2008); σ_(2006,2007), σ_(2007), σ_(2007,2008); "
                 "σ_(2006,2008), σ_(2007,2008), σ_(2008))", id="tika-bracketed-matrix"),
    pytest.param("<func><funcPr/><fName>«sin»</fName><e>«x»</e></func>", "sin x", id="tika-function"),
    pytest.param("<func><fName><limLow><e>«lim»</e><lim>«n→∞»</lim></limLow></fName><e>«a»</e></func>",
                 "lim_(n→∞) a", id="tika-limit"),
    pytest.param("<limUpp><e>«b»</e><lim>«c»</lim></limUpp>", "over(b, c)", id="tika-upper-limit"),
    pytest.param('<acc><accPr/><e>«w»</e></acc><acc><accPr><chr m:val="\u20d7"/></accPr><e>«v»</e></acc>',
                 "\u0175v\u20d7", id="tika-accents"),
    pytest.param('<d><dPr><begChr m:val="{"/><endChr m:val="}"/></dPr><e>«s»</e></d>', "{s}", id="tika-braces"),
    pytest.param("<func><funcPr/><fName>«cos»</fName><e><d><e>«y»</e></d></e></func>", "cos(y)",
                 id="tika-function-with-brackets"),
    pytest.param("«2»<f><num>«1»</num><den>«2»</den></f>«x»", "(2 1/2)x", id="mixed-number-before-letter"),
    pytest.param("<sSubSup><e>«x»</e><sub>«i»</sub><sup>«2»</sup></sSubSup>«3»", "x_i^2·3", id="both-scripts"),
    pytest.param("<sPre><sub>«6»</sub><sup>«14»</sup><e>«C»</e></sPre>", "_6^(14) C", id="scripts-before-base"),
    pytest.param('<nary><naryPr><chr m:val="∏"/><supHide/></naryPr><sub>«i»</sub><sup>«n»</sup><e>«a»</e></nary>',
                 "∏_i a", id="hidden-limit"),
    pytest.param('<bar><barPr><pos m:val="top"/></barPr><e>«x+y»</e></bar><bar><e>«z»</e></bar>',
                 "bar(x+y)z\u0332", id="bars"),
    pytest.param("<groupChr><e>«a+b»</e></groupChr>", "underbrace(a+b)", id="default-group-character"),
    # Word writes this arrow without a position; the sample is texmath's issue 153.
    pytest.param('«A»<box><e><groupChr><groupChrPr><chr m:val="→"/><vertJc m:val="bot"/></groupChrPr><e>«yields»</e>'
                 "</groupChr></e></box>«B»", "A→^(yields) B", id="text-over-arrow"),
    pytest.param('<groupChr><groupChrPr><chr m:val="→"/><pos m:val="top"/></groupChrPr><e>«e»</e></groupChr>', "→_e",
                 id="text-under-arrow"),
    pytest.param("<limUpp><e><groupChr><groupChrPr><chr m:val='︷'/><pos m:val='top'/></groupChrPr><e>«a+b»</e></groupChr>"
                 "</e><lim>«n»</lim></limUpp>", "overbrace(a+b)^n", id="word-2007-brace"),
    pytest.param("<limLow><e>«min»</e><lim>«x»</lim></limLow>«y»", "min_x y", id="limit-of-italic-word"),
    pytest.param('<r><t>a</t><w:sym w:font="Symbol" w:char="F0B1"/><t>b</t><w:noBreakHyphen/><t>c</t></r>', "a±b‑c",
                 id="symbols-in-run"),
    pytest.param('<r><w:sym w:font="Symbol" w:char="FFFFFFFF"/><t>x</t></r>', "x", id="malformed-symbol"),
    pytest.param("<eqArr><e>«a&amp;=1»</e><e>«b&amp;=2»</e></eqArr>", "a=1; b=2", id="alignment-marks"),
    pytest.param('<phant><phantPr><show m:val="0"/></phantPr><e>«x»</e></phant><phant><e>«y»</e></phant>', "y",
                 id="phantom"),
    pytest.param('«v=»<r><rPr><nor/></rPr><t>speed of </t></r><r><rPr><sty m:val="p"/></rPr><t>light</t></r>',
                 "v=speed of light", id="upright-words"),
    pytest.param("«x»<w:del>«y»</w:del><w:ins>«z»</w:ins><ctrlPr>«q»</ctrlPr>", "xz", id="tracked-changes"),
])
def test_office_formula_matches_the_mathml_notation(source, expected):
    # GIVEN an Office formula with declared or missing properties
    element = _office(source)
    # WHEN it is mapped to MathML names and written
    actual = linear_formula(office_formula(element))
    # THEN brackets, defaults and hidden parts follow the declared properties
    assert actual == expected, "linear Office formulas must keep declared brackets and defaults"


@pytest.mark.parametrize(("source", "expected"), [
    pytest.param("«x²·3»", "x^2*3", id="product-is-no-minus"),
    pytest.param("«2×»<sSup><e>«10»</e><sup>«−3»</sup></sSup>", "2 times 10^(-3)", id="times-is-no-letter"),
    pytest.param("«10⁻⁶»", "10^(-6)", id="typed-exponent"),
    pytest.param("«2½ + ½²=a/½»", "2 1/2 + (1/2)^2=a/(1/2)", id="typed-fractions"),
    pytest.param("<sSup><e>«x»</e><sup>«½»</sup></sSup>", "x^(1/2)", id="typed-fraction-as-exponent"),
    pytest.param("«√½=2^½ + √2½»", "sqrt(1/2)=2^(1/2) + sqrt(2 1/2)", id="typed-fractions-behind-a-typed-root-or-caret"),
    pytest.param("«¾^2=3/−½»", "(3/4)^2=3/(-1/2)", id="typed-fractions-before-a-caret-and-behind-a-signed-slash"),
    pytest.param("<r><rPr><nor/></rPr><t>at 2½ h, 3+2¹⁄₂, 1,250½ kg</t></r>",
                 "at (2 1/2) h, 3+2 1/2, (1,250 1/2) kg",
                 id="mixed-numbers-in-plain-text"),
    pytest.param("«abẋ+abc»<acc><accPr><chr val='&#x308;'/></accPr><e>«x»</e></acc>", "ab dot(x)+abc ddot(x)",
                 id="accents-behind-more-letters"),
    pytest.param("<nary><naryPr><chr val='∑'/></naryPr><sub>«i=1»</sub><sup>«n»</sup><e>«α»<sSub><e>«x»</e><sub>«i»</sub></sSub></e></nary>",
                 "sum_(i=1)^n alpha x_i", id="sum-and-greek"),
    pytest.param("<rad><deg/><e>«2πΔ»</e></rad>", "sqrt(2 pi Delta)", id="root-and-names-side-by-side"),
    pytest.param("«m»<acc><accPr><chr val='&#x308;'/></accPr><e>«x»</e></acc>«+cẋ=Λŷ»", "m ddot(x)+c dot(x)=Lambda hat(y)",
                 id="accents-behind-a-letter"),
    pytest.param("«∀x∈A∪∅»", "forall x in A union emptyset", id="words-between-operands"),
    pytest.param("«a≮b⊕c»", "a[not less-than]b[circled plus]c", id="other-signs-by-their-unicode-name"),
])
def test_ascii_formula_keeps_its_value(source, expected):
    # GIVEN an Office formula with signs that ASCII text does not have
    tally = new_tally()
    # WHEN it is written for the ASCII functions and folded like all their text
    actual = sanitise(linear_formula(office_formula(_office(source)), ascii_tally=tally), tally)
    # THEN every sign has a form that reads the same and none is lost
    assert (actual, tally["dropped"]["non_ascii_replaced"]) == (expected, 0), "ASCII must not turn a formula into another one"


@pytest.mark.parametrize(("source", "expected", "lost"), [
    pytest.param("«coût≤ℵ»", "cout<=?", 2, id="accent-in-a-word-and-unnamed-letter"),
    pytest.param("«한=й»", "?=?", 2, id="letters-of-other-scripts"),
])
def test_ascii_formula_counts_what_it_cannot_write(source, expected, lost):
    # GIVEN letters that have no form of their own in ASCII
    tally = new_tally()
    # WHEN the formula is written for the ASCII functions and folded like all their text
    actual = sanitise(linear_formula(office_formula(_office(source)), ascii_tally=tally), tally)
    # THEN words stay readable, and every loss counts once
    assert (actual, tally["dropped"]["non_ascii_replaced"]) == (expected, lost), "a loss must never go uncounted"


def test_strict_formula_reads_like_a_transitional_one():
    # GIVEN a formula in the ISO Strict namespace
    element = _office("<f><num>«a+b»</num><den>«2»</den></f>", STRICT)
    # WHEN it is mapped and written
    actual = linear_formula(office_formula(element))
    # THEN the other namespace changes nothing
    assert actual == "(a+b)/2", "Strict and Transitional formulas must read alike"


@pytest.mark.parametrize(("source", "expected"), [
    pytest.param("<semantics><mi>x</mi><annotation encoding='application/x-tex'>\n \\frac{1}{2}\n  x </annotation>"
                 "</semantics>", "\\frac{1}{2} x", id="collapsed"),
    pytest.param("<mrow><semantics><mi>x</mi><annotation encoding='application/x-tex'>5\\% % half\n+ 1</annotation>"
                 "</semantics></mrow>", "5\\% + 1", id="comment"),
    pytest.param("<semantics><mi>x</mi><annotation encoding='application/x-tex'> \n</annotation></semantics>", None,
                 id="blank"),
    pytest.param("<semantics><mi>x</mi><annotation encoding='application/x-tex'>\\text{`x}</annotation></semantics>",
                 None, id="backtick"),
    pytest.param("<semantics><mi>x</mi><annotation encoding='StarMath 5.0'>x</annotation></semantics>", None,
                 id="other-notation"),
    pytest.param("<mi>y</mi><semantics><mi>x</mi><annotation encoding='application/x-tex'>x</annotation></semantics>",
                 None, id="part-of-the-formula"),
    pytest.param("<mi>x</mi>", None, id="absent"),
])
def test_tex_is_used_only_when_it_can_replace_the_whole_formula(source, expected):
    # GIVEN a formula with or without a source annotation
    node = _math(source)
    # WHEN its TeX is requested
    actual = formula_tex(node)
    # THEN one quotable line is returned, or None selects the linear form
    assert actual == expected, "TeX must be complete, on one line and free of backticks"


def _deep_mathml():
    node = ("mi", "x", [], {})
    for _level in range(DEPTH - 1):
        node = ("msqrt", "", [node], {})
    return node


def _deep_office():
    levels = (DEPTH - 4) // 2
    return office_formula(_office("<box>" + "<d><e>" * levels + "«x»" + "</e></d>" * levels + "</box>"))


def _deep_accents():
    node = ("mi", "x", [], {})
    for _level in range(DEPTH - 1):
        node = ("mover", "", [node, ("mo", "¯", [], {})], {})
    return node


@pytest.mark.parametrize(("build", "expected"), [
    pytest.param(_deep_mathml, "√(" * (DEPTH - 1) + "x" + ")" * (DEPTH - 1), id="mathml"),
    pytest.param(_deep_office, "(" * ((DEPTH - 4) // 2) + "x" + ")" * ((DEPTH - 4) // 2), id="office"),
    pytest.param(_deep_accents, "x" + "\u0304" * (DEPTH - 1), id="accents"),
])
def test_deepest_accepted_formula_does_not_use_python_recursion(build, expected):
    # GIVEN a formula nested to the 16,384 levels that Office XML may have
    node = build()
    # WHEN it is written
    actual = linear_formula(node)
    # THEN every level is kept
    assert actual == expected, "nesting must not depend on the recursion limit"
