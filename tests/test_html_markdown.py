import pytest

import brewdoc
from inspection_contract import rendering_result
from test_html import CHAPTER, supported_html

pytestmark = supported_html
PARAGRAPHS = '<tr><td><p>Region</p></td><td><p>Q1</p></td></tr><tr><td><p>North</p></td><td><p>5</p></td></tr>'


@pytest.mark.parametrize("source,expected", [
    pytest.param('<p>2<sup>n+1</sup>, log<sub>2</sub>8, 2<sup>nk</sup>, 2<sup>2<sup>n</sup></sup>, '
                 'x<sub>max</sub></p>',
                 '2^(n+1), log₂8, 2^(nk), 2^(2^n), x_max', id="scripts-keep-their-level"),
    pytest.param('<p>Brand<sup>®</sup>, M<sup>rs.</sup>, Price<sup>*</sup>, 5<sup>th</sup>, word<sup>[1]</sup></p>',
                 'Brand®, Mrs., Price\\*, 5th, word\\[1\\]', id="marks-are-no-exponents"),
    pytest.param('<p>(a<sub>n</sub>)<sub>i</sub> + b<sub>n+1</sub></p>', '(a_n)\\_i + b\\_(n+1)',
                 id="generated-underscores-stay-literal"),
    pytest.param('<p>add <math><mfrac><mn>1</mn><mn>2</mn></mfrac></math> cup</p>', 'add 1/2 cup',
                 id="formula-as-linear-text"),
    pytest.param('<p>Assume <math><semantics><mi>A</mi><annotation encoding="application/x-tex">\\frac{A}{2}'
                 '</annotation></semantics></math> holds</p>', 'Assume $`\\frac{A}{2}`$ holds',
                 id="formula-as-its-tex"),
    pytest.param('<p>Before <math display="block"><mi>y</mi><mo>=</mo><mn>1</mn></math> after</p>',
                 'Before\n\ny=1\n\nafter', id="display-formula-is-a-paragraph"),
    pytest.param('<p>Use <code>foo</code>, <a href="/x"><code>bar()</code></a>, <code>&lt;div&gt;</code> and '
                 '<code>`a`</code></p>', 'Use `foo`, [`bar()`](/x), `<div>` and `` `a` ``', id="inline-code"),
    pytest.param('<p><code><a href="/x">f</a>()</code> <code>a<b>b</b></code><code>c</code> <code>\n  npm\n  run'
                 '</code></p>', '[`f`](/x)`()` `abc` `npm run`', id="code-around-links-and-neighbours"),
    pytest.param('<p><code>2<sup><a href="/n">10</a></sup> x<sub><i></i></sub></code></p>', '`2^`[`10`](/n) `x`',
                 id="linked-power-in-code"),
    pytest.param('<p>Call <code>one<br>two</code></p>', 'Call\n\n```\none\ntwo\n```',
                 id="code-with-a-break-is-a-fence"),
    pytest.param('<table><tr><th>Flag</th></tr><tr><td><code>--a|b</code></td></tr><tr><td><pre>x\n</pre></td></tr>'
                 '</table>', '| Flag |\n| --- |\n| `--a\\|b` |\n| `x` |', id="code-in-cells"),
    pytest.param('<p>Section 4 <del>shall</del> <ins>may</ins> apply, <s>$50</s> $30, x<del>(5)</del>y</p>',
                 'Section 4 ~~shall~~ may apply, ~~$50~~ $30, x ~~(5)~~ y', id="deleted-text-is-struck"),
    pytest.param('<p>from ~5 to 10~</p>', 'from ~5 to 10\\~', id="typed-tildes-strike-nothing"),
    pytest.param('<p>A</p><hr><p>B</p>', 'A\n\n***\n\nB', id="rule-line"),
    pytest.param('<pre><code class="hljs language-python">x = 1\n</code></pre><div class="highlight-sh notranslate">'
                 '<div class="highlight"><pre>ls\n</pre></div></div><pre class="language-none">z</pre>',
                 '```python\nx = 1\n```\n\n```sh\nls\n```\n\n```\nz\n```',
                 id="fence-language-without-a-blank-last-line"),
    pytest.param('<pre class="wide sourceCode numberSource r striped">x</pre><pre class="sourceCode numberLines wide">'
                 'y</pre><div class="highlight-wrapper"><pre class="wide sourceCode">z</pre></div>',
                 '```r\nx\n```\n\n```\ny\n```\n\n```\nz\n```', id="bare-language-only-right-behind-source-code"),
    pytest.param('<table>' + PARAGRAPHS + '</table>', '| Region | Q1 |\n| --- | --- |\n| North | 5 |',
                 id="headerless-data-table"),
    pytest.param('<table border="0">' + PARAGRAPHS + '</table>', 'Region\n\nQ1\n\nNorth\n\n5',
                 id="borderless-layout-table"),
    pytest.param('<table><tr><td><p>Menu</p><p>Home</p></td><td><p>Text</p></td></tr>' + PARAGRAPHS + '</table>',
                 'Menu\n\nHome\n\nText\n\nRegion\n\nQ1\n\nNorth\n\n5', id="page-columns-in-a-table"),
    pytest.param('<table><tr><th>A</th><th>B</th></tr><tr><td><ul><li>red</li><li>green</li></ul></td>'
                 '<td>x<br><br>y<ol start="3"><li>c</li></ol></td></tr></table>',
                 '| A | B |\n| --- | --- |\n| red<br>green | x<br>y<br>3. c |', id="breaks-in-cells"),
    pytest.param('<table><tr><th colspan="100">Total</th></tr><tr><td rowspan="9">a</td><td>b</td></tr></table>',
                 '| Total |  |\n| --- | --- |\n| a | b |', id="spans-add-no-empty-columns-or-rows"),
    pytest.param('<table><thead><tr><th rowspan="3">A</th><th>B</th></tr></thead><tr><td>c</td><td>d</td></tr>'
                 '</table>', '| A | B |\n| --- | --- |\n| c | d |', id="row-span-ends-with-its-row-group"),
    pytest.param('<table><tr><th>A</th></tr><tr><td><b>one<br><br>two</b></td></tr><tr><td><ul><li>'
                 '<input type="checkbox" checked>done</li></ul></td></tr></table>',
                 '| A |\n| --- |\n| **one<br>two** |\n| [x] done |', id="blank-lines-and-tasks-in-cells"),
    pytest.param('<p>Report</p><img alt="Chart" src="data:image/png;base64,%s"><p>Total 42</p>' % ("A" * 1048577),
                 'Report\n\nChart\n\nTotal 42', id="embedded-image-over-1-mib"),
    pytest.param('<center>One</center><center>Two</center><span style="display:block">Three</span>'
                 '<span style="display:block">Four</span><xmp>raw <b></xmp>',
                 'One\n\nTwo\n\nThree\n\nFour\n\n```\nraw <b>\n```', id="blocks-by-element-or-style"),
    pytest.param('<dialog>Cookie</dialog><dialog open>Shown</dialog>', 'Shown', id="closed-dialog"),
    pytest.param('<span id="find">Search</span><ul><li><a href="/fb" aria-label="Facebook"><i></i></a></li>'
                 '<li><a href="/none"><svg></svg></a></li><li><a href="/s" aria-labelledby="find"></a></li></ul>',
                 'Search\n\n- [Facebook](/fb)\n- [Search](/s)', id="icon-links-use-their-name"),
    pytest.param('<article><a href="/a" aria-label="Red shoes, new"></a><h3><a href="/a">Red shoes</a></h3></article>',
                 '##### [Red shoes](/a)', id="overlay-link-repeats-no-name"),
    pytest.param('<base href="https://example.com/docs/"><p><a href=" guide.html ">g</a> <a href="/top">t</a> '
                 '<a href="#f">f</a> <a href="mailto:a@b.test">m</a></p><img alt="P" src="p.png">',
                 '[g](https://example.com/docs/guide.html) [t](https://example.com/top) '
                 '[f](https://example.com/docs/#f) [m](mailto:a@b.test)\n\n![P](https://example.com/docs/p.png)',
                 id="base-and-trimmed-links"),
    pytest.param('<base href="https://example.com/%s/"><a href="p">p</a>' % ("a" * 2028), '[p](p)',
                 id="base-over-2048-characters"),
    pytest.param('<b id="long">%s</b><a href="/b" aria-label="Own" aria-labelledby="long lost"></a>' % ("x" * 201),
                 '**%s** [Own](/b)' % ("x" * 201), id="unusable-reference-keeps-the-own-name"),
    pytest.param('<ol reversed><li>a</li><li>b</li></ol>', '2. a\n1. b', id="list-counting-down"),
    pytest.param('<ul><li>One</li><ul><li>Nested</li></ul><li>Two</li></ul><ol><li>a</li><ol><li>b</li></ol></ol>',
                 '- One\n  - Nested\n- Two\n\n1. a\n   1. b', id="list-directly-in-a-list"),
    pytest.param('<img alt="Set" src="data:image/gif;base64,R0" srcset="a.jpg 1x, b.jpg 2x"><p>In'
                 '<img alt="Icon">line</p>', '![Set](a.jpg)\n\nIn Icon line', id="images-without-an-own-address"),
    pytest.param('<h2>Title<a class="headerlink" href="#title">¶</a></h2><p>See <a href="#n">1</a></p>'
                 '<h3><a href="#b" aria-label="Heading link"><svg></svg></a>Deeper</h3>',
                 '#### Title\n\nSee [1](#n)\n\n##### Deeper', id="heading-permalinks"),
    pytest.param('<dl><dt id="run">run()<a href="https://e.test/api#run">¶</a></dt></dl><p>Kings<a href="#n4">§</a> '
                 'ruled</p>', 'run()\n\nKings[§](#n4) ruled', id="permalink-of-a-definition-beside-a-note-mark"),
    pytest.param('<?xml version="1.0"?><p>a<?pi x?>b</p>', 'ab', id="processing-instructions"),
    pytest.param('<blockquote><p>Text</p><footer>Author</footer></blockquote>', '> Text\n>\n> Author',
                 id="footer-of-a-quote"),
    pytest.param('<p><a href="/tv">TV</a><a href="/s" aria-label="Search"><svg></svg></a>now</p>',
                 '[TV](/tv) [Search](/s) now', id="named-link-between-words"),
    pytest.param('<ul><li><input type="checkbox" checked> done</li><li><label><input type="checkbox">open</label></li>'
                 '<li>text <input type="checkbox"></li></ul>', '- [x] done\n- [ ] open\n- text', id="task-list"),
])
def test_html_keeps_its_meaning_in_markdown(tmp_path, source, expected):
    # GIVEN a page whose meaning depends on markup
    path = tmp_path / "sample.html"
    path.write_text(source, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == source, "the markup must reach the reader unchanged"
    # WHEN it converts
    code, _receipt, markdown = rendering_result(brewdoc.run(path))
    # THEN the body holds exactly the Markdown of that meaning
    assert (code, markdown.partition(CHAPTER)[2]) == (0, expected + "\n"), (
        "a reader of the Markdown must understand what a reader of the page sees")


@pytest.mark.parametrize("source,expected", [
    pytest.param('<p>Out</p><h1>Title</h1><p>By line</p><article><p>Text</p></article><p>After</p>',
                 '### Title\n\nText', id="title-before-the-article"),
    pytest.param('<header><h1>Title</h1></header><main><p>Text</p></main>', '### Title\n\nText',
                 id="title-in-the-page-header"),
    pytest.param('<h1>Site</h1><h1>Title</h1><article><p>Text</p></article>', 'Text', id="two-titles-are-ambiguous"),
    pytest.param('<h1>Title</h1><main></main><p>Text</p>', '### Title\n\nText', id="title-alone-is-no-article"),
    pytest.param('<article><p>Text</p></article><h1>Related</h1>', 'Text', id="title-after-the-article"),
    pytest.param('<article><nav><p>Part 2</p></nav><p>Text</p></article>', 'Part 2\n\nText', id="menu-without-links"),
    pytest.param('<main><nav><a href="/a">Menu</a></nav><math><semantics><annotation>x</annotation></semantics></math>'
                 '</main>', '[Menu](/a)', id="menu-of-an-article-without-readable-content"),
    pytest.param('<article><h1>Title</h1><nav><a href="/a">Menu</a></nav><p>Text</p></article>', '### Title\n\nText',
                 id="menu-in-the-article"),
    pytest.param('<main><nav><h1>Title</h1><a href="/a">Part</a></nav></main>', '### Title\n\n[Part](/a)',
                 id="index-page-keeps-its-menu"),
    pytest.param('<p>Menu</p><section><h1>Shop</h1><p>Intro</p><article>Red</article><article>Blue</article></section>',
                 '### Shop\n\nIntro\n\nRed\n\nBlue', id="cards-keep-the-page-around-them"),
    pytest.param('<p>Menu</p><section><h1>Q</h1><p>Ad</p><article>Answer</article><article>Reply</article></section>',
                 '### Q\n\nAnswer\n\nReply', id="articles-with-most-of-the-text-stand-alone"),
])
def test_article_mode_keeps_the_title_and_drops_menus(tmp_path, source, expected):
    # GIVEN a page whose title, menus or cards stand around the main content
    path = tmp_path / "sample.html"
    path.write_text(source, encoding="utf-8")
    assert path.read_text(encoding="utf-8") == source, "the page structure must reach the reader unchanged"
    # WHEN only its article is wanted
    code, _receipt, markdown = rendering_result(brewdoc.run(path, article=True))
    # THEN the title and the whole content remain without site navigation
    assert (code, markdown.partition(CHAPTER)[2]) == (0, expected + "\n"), (
        "an article without its title, or with a menu inside, is not what the reader asked for")


@pytest.mark.parametrize("name", ["page.htm", "PAGE.HTM"])
def test_the_short_suffix_reads_like_html(tmp_path, name):
    # GIVEN the same page under the usual and the short suffix
    usual, short = tmp_path / "usual.html", tmp_path / name
    for path in (usual, short):
        path.write_text('<title>T</title><p>x<sup>n</sup></p><script>var a = 1</script>', encoding="utf-8")
    assert usual.read_bytes() == short.read_bytes(), "only the names may differ"
    # WHEN both convert
    results = [brewdoc.run(path, body_only=True) for path in (usual, short)]
    # THEN route, body and inspection coverage are the same
    assert [(code, receipt["route"], markdown.partition("<!--")[0], receipt["inspection"]["coverage"])
            for code, receipt, markdown in results] == [
        (0, "html", "x^n\n\n", results[0][1]["inspection"]["coverage"])] * 2, (
        "a page saved by an old program must read like any other page")
