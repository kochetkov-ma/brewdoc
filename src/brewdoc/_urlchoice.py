"""Choice between the page as loaded, its embedded data and the page after its scripts. It never requests."""

from __future__ import annotations

import re
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterator

from brewdoc import htmltext
from brewdoc._urlpage import (_EMBEDDED_TEXT_LIMIT, _SPARSE_TEXT_LIMIT, _embedded_snapshot, _main_area, _page_body,
                              _page_units, _snapshot)
from brewdoc.common import BrewdocError

_MARK = re.compile(r"<\w+>")
_NUMBERS = re.compile(r"<\w+>|\d+|\D+")
# A new text of any length may stand for so many words; a longer passage needs one of at least half its length.
_SHORT_CHANGE = 12
# Runs without a common anchor are split again only so often, which keeps the work in proportion to the page.
_SPLITS = 4


def _anchors(old: list, new: list) -> list[tuple[int, int]]:
    """Pair items that stand exactly once on both sides, as many as keep their order."""
    counts = Counter(new)
    places = {item: index for index, item in enumerate(new) if counts[item] == 1}
    counts = Counter(old)
    ends, tails, links = [], [], {}
    for index, item in enumerate(old):
        if counts[item] == 1 and (place := places.get(item)) is not None:
            rank = bisect_left(ends, place)
            links[index, place] = tails[rank - 1] if rank else None
            ends[rank:rank + 1], tails[rank:rank + 1] = [place], [(index, place)]
    chain, pair = [], tails[-1] if tails else None
    while pair is not None:
        chain.append(pair)
        pair = links[pair]
    return chain[::-1]


def _changes(old: list, new: list, splits: int = _SPLITS) -> Iterator[tuple[list, list]]:
    """Yield the runs in which two sequences differ, in linear time on any page."""
    size = min(len(old), len(new))
    start = next((index for index in range(size) if old[index] != new[index]), size)
    size -= start
    end = next((index for index in range(size) if old[-1 - index] != new[-1 - index]), size)
    old, new = old[start:len(old) - end], new[start:len(new) - end]
    if not old and not new:
        return
    pairs = _anchors(old, new) if splits and old and new else []
    if not pairs:
        yield old, new
        return
    left = right = 0
    for index, place in (*pairs, (len(old), len(new))):
        yield from _changes(old[left:index], new[right:place], splits - 1)
        left, right = index + 1, place + 1


def _words(units: list[tuple[str, ...]]) -> list[str]:
    """Return the words and marks of text units, with digits apart from the letters around them."""
    return [part for unit in units for word in unit for part in _NUMBERS.findall(word)]


def _changed_in_place(old: list[str], new: list[str]) -> bool:
    """Tell whether a new text stands for the old one, with every link, picture, row and cell of it."""
    return (bool(new) and Counter(filter(_MARK.fullmatch, old)) <= Counter(filter(_MARK.fullmatch, new))
            and (len(old) <= _SHORT_CHANGE or 2 * len(new) >= len(old)))


def _lost(old: list[tuple[str, ...]], new: list[tuple[str, ...]]) -> bool:
    """Tell whether a part of the old text is gone. A changed value and a part at another place are not lost."""
    gone, added = [], Counter()
    for before, after in _changes(old, new):
        before, after = _words(before), _words(after)
        edited = 2 * (Counter(before) & Counter(after)).total() >= len(before)
        for left, right in _changes(before, after) if edited else [(before, after)]:
            if not left or not _changed_in_place(left, right):
                gone.append(Counter(left))
                added.update(right)
    for part in gone:
        if not part <= added:
            return True
        added -= part
    return False


def _scripts_lost_text(static: str, scripted: str, final_url: str, route_url: str, before_styles, styles) -> bool:
    """Tell whether scripts took words, links, table cells or numbers from a main section with substantial text.
    Both pages are read as after scripts, so closed details do not count."""
    def body(html: str, sheets, route: str | None):
        """Return the body that conversion would read."""
        return _page_body(_snapshot(html, final_url, sheets=sheets and sheets.copy(), scripting=True,
                                    route_url=route)[0])
    loaded = body(static, before_styles, None)
    area = loaded and _main_area(loaded)
    before = _page_units(area or loaded)[0]
    if sum(len(word) + 1 for unit in before for word in unit) < _SPARSE_TEXT_LIMIT:
        return False
    try:
        shown = body(scripted, styles, route_url)
    except BrewdocError:
        return True
    return _lost(before, _page_units(area and shown and _main_area(shown) or shown)[0])


def _shell_content(static: str) -> tuple[str, str] | None:
    """Return what a shell offers without its scripts, and the snapshot kind of that.
    React may send the content hidden, for a script that only shows it. Else this is the embedded data."""
    parser = htmltext.LexborHTMLParser(static)
    if parser.body is not None and "<template" in static:
        htmltext._show_streamed(parser.body)
        page = parser.html
        if sum(len(word) for unit in _page_units(_page_body(page))[0] for word in unit) >= _EMBEDDED_TEXT_LIMIT:
            return page, "initial_html_content_fallback"
    summary = _embedded_snapshot(static)
    return (summary, "embedded_data") if summary else None


def _stands_for(scripted: bytes, content: str) -> bool:
    """Tell whether a page after its scripts holds half of what the shell offered, or twice as much text as that."""
    held, shown = (Counter(word.lower() for word in _words(_page_units(_page_body(page))[0]))
                   for page in (content, scripted))
    return 2 * (held & shown).total() >= held.total() or shown.total() >= 2 * held.total()
