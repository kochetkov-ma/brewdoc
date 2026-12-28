"""Refuse HTML nested so deeply that the native parser takes minutes or its writer overruns the stack."""

from __future__ import annotations

import re

from brewdoc._html_runtime import LexborHTMLParser
from brewdoc._htmltree import _children
from brewdoc.common import BrewdocError

_DEPTH_LIMIT = 256
_ELEMENT_LIMIT = 200_000
# Real pages have some 40 levels. Writing nested templates needs about 100 bytes of stack for each.
_PARSER_DEPTH = 512
_LARGEST_STEP = 4096
_VOID = frozenset("area base basefont bgsound br col embed hr img input link meta param source track wbr".split())
_LINES = frozenset("p li dd dt".split())
_ROWS = frozenset("tbody thead tfoot".split())
_CELLS = _ROWS | {"tr", "td", "th"}
_BLOCKS = frozenset("""
    address article aside blockquote center details dialog dir div dl fieldset figcaption figure footer header hgroup
    li main menu nav ol p pre section summary ul dd dt""".split())
# A start tag closes one of these if only the elements of the second set are open inside it.
_CLOSES = {**dict.fromkeys(_BLOCKS, (frozenset({"p"}), frozenset())),
           "li": (frozenset({"li"}), frozenset({"p"})), "option": (frozenset({"option"}), frozenset()),
           **dict.fromkeys(("dd", "dt"), (frozenset({"dd", "dt"}), frozenset({"p"}))),
           **dict.fromkeys(("td", "th"), (frozenset({"td", "th"}), _LINES)),
           "tr": (frozenset({"tr"}), _LINES | {"td", "th"}),
           **dict.fromkeys(_ROWS, (_ROWS, _LINES | {"tr", "td", "th"}))}
# An end tag also closes these if they are still open inside its element.
_PASSED = {**dict.fromkeys(_BLOCKS | {"select"}, _LINES), **dict.fromkeys(_CELLS | {"table"}, _LINES | _CELLS)}
_RAW = frozenset("script style textarea title xmp iframe noembed noframes".split())
_FOREIGN = frozenset({"svg", "math", "select", "frameset"})  # a `<title>` or `<style>` in one may hold elements
_MARK = re.compile(r"<(?:(!--)|(/?)([A-Za-z][^ \t\n\f\r/>]*+)|[!?/])")
_COMMENT_END = re.compile(r"(?<=<!--)-?>|--!?>")
_TAG_END = re.compile(">")
_ATTRIBUTES = re.compile(r"""(?:[ \t\n\f\r/]++|[^ \t\n\f\r/>][^ \t\n\f\r/>=]*+(?:[ \t\n\f\r]*+=[ \t\n\f\r]*+
    (?:"[^"]*+(?:"|\Z)|'[^']*+(?:'|\Z)|[^ \t\n\f\r>"'][^ \t\n\f\r>]*+|(?=>|\Z)))?+)*+>""", re.X)


def _measure(html: str) -> int:
    """Return the depth of the parsed tree, template contents included, or refuse a tree beyond the limits."""
    elements, deepest, pending = 0, 0, [(LexborHTMLParser(html).root, 0)]
    while pending:
        node, depth = pending.pop()
        deepest, elements = max(deepest, depth), elements + 1
        if depth > _PARSER_DEPTH:
            raise BrewdocError("HTML depth limit exceeded: %d" % _DEPTH_LIMIT)
        if elements > _ELEMENT_LIMIT:
            raise BrewdocError("HTML element limit exceeded: %d" % _ELEMENT_LIMIT)
        roots = [node, *(node.template_fragments() if node.tag == "template" else ())]
        pending.extend((child, depth + 1) for root in roots for child in _children(root)
                       if child.tag and not child.tag.startswith("-"))
    return deepest


def _unwind(stack: list[str], targets, inner) -> None:
    """Close the innermost target if nothing but `inner` elements is open inside it."""
    index = len(stack) - 1
    while index >= 0 and stack[index] not in targets and stack[index] in inner:
        index -= 1
    if index >= 0 and stack[index] in targets:
        del stack[index:]


def _check_depth(html: str) -> None:
    """Refuse excessive nesting before the page is parsed as a whole.
    The count never falls below the real depth. Where it is high, parsing the part up to there decides."""
    if html.count("<") <= _PARSER_DEPTH:
        return
    stack, base, step, position, doubted, blind = [], 0, _PARSER_DEPTH, 0, False, False
    while mark := _MARK.search(html, position):
        comment, closing, name = mark.groups()
        blind = blind or html.startswith("<![CDATA[", mark.start())
        if blind:                                      # what is markup depends on the parser: count every start tag
            position = mark.end()
            if closing or name is None:
                continue
        else:
            end = (_ATTRIBUTES.match if name else (_COMMENT_END if comment else _TAG_END).search)(html, mark.end())
            if end is None:
                break                                  # the rest of the page is an unfinished comment or tag
            position = end.end()
            if name is None:
                continue
            name = name.lower()
            if closing:
                _unwind(stack, (name,), _PASSED.get(name, ()))
                continue
            if name in _CLOSES:
                _unwind(stack, *_CLOSES[name])
            if name in _VOID:
                continue
            if name in _CELLS and not (stack and stack[-1] in _ROWS | {"table", "tr", "template"}):
                name = ""                              # outside a table the parser ignores it, so it closes nothing
        stack.append(name)
        if name in _RAW and not blind:
            end = re.compile("</%s(?=[ \t\n\f\r/>])" % name, re.I).search(html, position)
            if not doubted and _FOREIGN.isdisjoint(stack):
                if end is None:
                    break
                position = end.start()
            else:
                blind = end is None or "<" in html[position:end.start()]
        if base + len(stack) > _PARSER_DEPTH + step:   # below that the parser is fast
            stack, base, doubted = [], _measure(html[:position] + "x"), True
            step = min(2 * step, _LARGEST_STEP)
    if doubted:
        _measure(html)
