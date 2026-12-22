import pytest

from brewdoc import htmltext, render_html, run
from inspection_contract import rendering_result
from test_contract import zero_tally
from test_html import (ARTICLE_OMISSION, LINKS_OMISSION, disclosed_document, expected_refusal,
                       supported_html)


pytestmark = supported_html


@pytest.mark.parametrize("source,content", [
    pytest.param('<tr><th>Plant</th><th>Retail</th><th>Wholesale</th></tr>'
                 '<tr><td>Pepper</td><td style="visibility:hidden">€19</td><td>€17</td></tr>'
                 '<tr><td>Basil</td><td style="display:none" aria-hidden="true">€99</td>'
                 '<td>€34</td><td>€28</td></tr>',
                 '| Plant | Retail | Wholesale |\n| --- | --- | --- |\n'
                 '| Pepper |  | €17 |\n| Basil | €34 | €28 |\n', id="reserved-vs-removed-price"),
    pytest.param('<tr><td>June</td><td rowspan="2" colspan="2" aria-hidden="true"><p>Private</p></td>'
                 '<td>6</td></tr><tr><td>July</td><td>24</td></tr>',
                 '| June |  | 6 |\n| --- | --- | --- |\n| July |  | 24 |\n',
                 id="excluded-span-keeps-grid"),
    pytest.param('<tr><th rowspan="2">Zone</th><th>Sales</th></tr>'
                 '<tr style="visibility:hidden"><td>Draft</td></tr><tr><td>North</td><td>7</td></tr>',
                 '| Zone | Sales |\n| --- | --- |\n|  |  |\n| North | 7 |\n',
                 id="hidden-row-consumes-rowspan"),
])
def test_excluded_table_positions_preserve_neighboring_columns(tmp_path, source, content):
    # GIVEN hidden data beside visible records
    path = tmp_path / "sample.html"
    path.write_text(f"<table>{source}</table>", encoding="utf-8")
    assert path.read_text(encoding="utf-8") == f"<table>{source}</table>", "cell markup must reach the parser"
    # WHEN rendering the visible table
    result = render_html(path)
    # THEN only positions removed from layout disappear
    assert result == (disclosed_document(path, content, 0, (), tables=1),
                      dict(zero_tally(), chapters=1, tables=1)), "excluded cells must not shift visible values"


def test_fully_excluded_table_does_not_emit_an_empty_grid(tmp_path):
    # GIVEN a paragraph followed by a table whose only row is excluded
    path = tmp_path / "sample.html"
    source = b'<p>Kept</p><table><tr aria-hidden="true"><td>Secret</td></tr></table>'
    path.write_bytes(source)
    assert path.read_bytes() == source, "the table must have no visible origin cells"
    # WHEN rendering the surrounding prose
    result = render_html(path)
    # THEN preserving hidden positions does not add a table without visible records
    assert result == (disclosed_document(path, "Kept\n", 1, ()),
                      dict(zero_tally(), chapters=1, text_regions=1)), "excluded rows must not create a grid"


def test_reserved_cells_count_toward_table_limit(tmp_path, monkeypatch):
    # GIVEN two excluded cells that push the visible one over a scaled grid limit
    monkeypatch.setattr(htmltext, "_TABLE_CELL_LIMIT", 2)
    path, out = tmp_path / "sample.html", tmp_path / "table.md"
    path.write_bytes(b'<table><tr>' + b'<td aria-hidden="true">X</td>' * 2 + b'<td>1</td></tr></table>')
    out.write_bytes(b"prior")
    assert out.read_bytes() == b"prior", "destination must exist before refusal"
    # WHEN the visible cell needs a third position
    result = rendering_result(run(path, out), output=out)
    # THEN expansion fails before publishing any output
    assert (result, out.read_bytes()) == (
        (1, expected_refusal("HTML table cells limit exceeded: 2"), ""), b"prior",
    ), "reserved positions must obey the same table limit as visible cells"


@pytest.mark.parametrize("source,content", [
    pytest.param('<pre><div>// example</div><div>  <span>ru</span><span>n()</span></div>'
                 '<div hidden>secret</div><div>next()<br>last()</div></pre>',
                 '```\n// example\n  run()\nnext()\nlast()\n```\n', id="highlighted-lines"),
    pytest.param('<pre><span style="display:block">// foo</span><span style="display:block">run()</span></pre>',
                 '```\n// foo\nrun()\n```\n', id="block-spans"),
    pytest.param('<pre><div style="display:inline">ru</div><div style="display:inline">n()</div></pre>',
                 '```\nrun()\n```\n', id="inline-divs"),
    pytest.param('<h3>Call <code>emit()</code> once</h3>', '##### Call `emit()` once\n', id="mixed-heading"),
    pytest.param('<h3><code>emit()</code></h3>', '##### `emit()`\n', id="signature-heading"),
    pytest.param('<h3><code>f("x  y")</code></h3>', '##### `f("x  y")`\n', id="literal-spaces"),
    pytest.param('<h3><code style="white-space:pre">f("x\ty")</code></h3>',
                 '##### `f("x\ty")`\n', id="literal-tab"),
])
def test_code_keeps_its_lines_and_heading_context(tmp_path, source, content):
    # GIVEN a technical example or API heading with inline markup
    path = tmp_path / "sample.html"
    path.write_bytes(source.encode())
    assert path.read_bytes() == source.encode(), "literal input must reach the renderer unchanged"
    # WHEN converting the source to Markdown
    result = render_html(path)
    # THEN inline tokens stay together and block boundaries survive
    assert result == (disclosed_document(path, content, 1, ()),
                      dict(zero_tally(), chapters=1, text_regions=1)), "code needs its original line and heading"


_RELEASES = ('<aside>Related<article><table><tr><th>Version</th></tr><tr><td>12</td></tr>'
             '</table></article><a href="/news">More</a></aside>')
_VERSIONS = '| Version |\n| --- |\n| 12 |\n'


@pytest.mark.parametrize("source,article,omissions,content,regions,tables", [
    pytest.param(_RELEASES, False, (), _VERSIONS, 0, 1, id="only-data-article"),
    pytest.param(_RELEASES, True, (ARTICLE_OMISSION,), _VERSIONS, 0, 1, id="selected-article"),
    pytest.param('<main>News</main>' + _RELEASES, False, (), "News\n", 1, 0, id="secondary-article"),
])
def test_primary_article_keeps_tables_without_peripheral_links(tmp_path, source, article, omissions,
                                                              content, regions, tables):
    # GIVEN an article table between unrelated sidebar contents
    path = tmp_path / "sample.html"
    path.write_bytes(source.encode())
    assert path.read_bytes() == source.encode(), "the original landmark must be present"
    # WHEN selecting readable page content
    result = render_html(path, article=article)
    # THEN a competing main keeps the aside secondary
    assert result == (disclosed_document(path, content, regions, omissions, tables=tables),
                      dict(zero_tally(), chapters=1, text_regions=regions, tables=tables)), (
        "only a primary article may contribute its table")


@pytest.mark.parametrize("links,omissions,label", [
    pytest.param(True, (), "[Porto](/porto)", id="linked-card"),
    pytest.param(False, (LINKS_OMISSION,), "Porto", id="plain-card"),
])
def test_visible_button_labels_stay_with_their_card_and_row(tmp_path, links, omissions, label):
    # GIVEN two records with visible actions and private or hidden control data
    path = tmp_path / "sample.html"
    path.write_bytes(b'<main><h2><a href="/porto">Porto</a></h2><button value="secret">Reserve '
                     b'<span>seat</span><span hidden>Admin</span></button><button hidden>Remove</button>'
                     b'<table><tr><th>Lot</th><th>Action</th></tr><tr><td>A</td><td><input value="private">'
                     b'<button aria-label="Extra">Collect sample</button></td></tr></table></main>')
    content = f"#### {label}\n\nReserve seat\n\n| Lot | Action |\n| --- | --- |\n| A | Collect sample |\n"
    assert path.read_bytes().count(b"<button") == 3, "the example must include a hidden control"
    # WHEN converting with the selected link policy
    result = render_html(path, links=links)
    # THEN each label survives exactly once without control attributes or values
    assert result == (disclosed_document(path, content, 2, omissions, tables=1),
                      dict(zero_tally(), chapters=1, tables=1, text_regions=2)), (
        "the visible actions must identify their own records")


@pytest.mark.parametrize("source,content,regions", [
    pytest.param('<button value="secret"><img alt="Large photo" src="photo.jpg"> 2.8MB'
                 '<span hidden>Admin</span></button>',
                 '![Large photo](photo.jpg) 2.8MB\n', 1, id="alternative-and-size"),
    pytest.param('<button><img src="p" alt="The report"><h3>The report</h3><span>17:29</span></button>',
                 'The report 17:29\n', 1, id="repeated-image-title"),
    pytest.param('<button><img src="p" alt="The report"></button>',
                 '![The report](p)\n', 1, id="standalone-image"),
    pytest.param('<button style="visibility:collapse">draft</button>Kept', 'Kept\n', 1, id="collapsed-button"),
    pytest.param('<button><span style="visibility:collapse">draft</span>Send</button>',
                 'Send\n', 1, id="collapsed-child"),
    pytest.param('<button style="visibility:collapse;visibility:visible">Send</button>',
                 'Send\n', 1, id="collapse-overridden"),
    pytest.param('<article><h2>Porto</h2><button>Reserve</button></article>'
                 '<article><h2>Faro</h2><button>Reserve</button></article>',
                 '#### Porto\n\nReserve\n\n#### Faro\n\nReserve\n', 4, id="repeated-action"),
    pytest.param('<button><p>Train</p><p>Next stop</p></button>'
                 '<button><div><img alt="Bus"><p>Bus</p><p>Final stop</p></div></button>',
                 'Train Next stop\n\nBus Final stop\n', 2, id="sibling-records"),
    pytest.param('<button><span>Res</span><span>erve</span></button><button>Cancel</button>',
                 'Reserve Cancel\n', 1, id="inline-actions"),
    pytest.param('<a href="/u">Sue</a><div><button aria-controls="profile">Sue<img alt="leader"></button></div>',
                 '[Sue](/u)\n', 1, id="duplicate-profile-toggle"),
    pytest.param('<button aria-controls="profile"><span>Res</span><span>erve</span></button>',
                 'Reserve\n', 1, id="standalone-inline-toggle"),
    pytest.param('<button><span>01</span><span style="display:block"><span style="display:block">Scheduler</span>'
                 '<span>Queues items</span></span></button>',
                 '01 Scheduler Queues items\n', 1, id="grouped-label-fields"),
    pytest.param('<p>News</p><div role="toolbar"><button>Close</button></div>'
                 '<div role="menu"><button>Share</button></div><button aria-label="Extra"></button>',
                 'News\n', 1, id="optional-controls"),
])
def test_contextual_button_text_preserves_identity_without_menu_noise(tmp_path, source, content, regions):
    # GIVEN controls within a visible primary section
    path = tmp_path / "sample.html"
    path.write_text(f"<main>{source}</main>", encoding="utf-8")
    assert path.read_text(encoding="utf-8") == f"<main>{source}</main>", "control markup must remain intact"
    # WHEN rendering actions associated with their immediate content
    result = render_html(path)
    # THEN image alternatives and repeated labels belong to individual records
    assert result == (disclosed_document(path, content, regions, ()),
                      dict(zero_tally(), chapters=1, text_regions=regions)), (
        "contextual content must retain its owner without adding menu actions")
