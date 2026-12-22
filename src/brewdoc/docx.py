"""DOCX adapter: OPC main part paragraphs and tables in reading order, stdlib only."""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.etree.ElementTree import Element

from brewdoc.common import (BrewdocError, Rendered, Route, _ZipBudget, _assemble,
                            _check_zip_members, _opc_main_part, _xml_part, new_tally,
                            reading, sanitise)

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
W_STRICT = "{http://purl.oclc.org/ooxml/wordprocessingml/main}"
W_NAMESPACES = (W, W_STRICT)
WORD_TAGS = {namespace + name: name for namespace in W_NAMESPACES
             for name in ("tbl", "tr", "tc", "p", "txbxContent", "t", "tab", "br", "cr")}
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
DOC_BODY = "Body"                     # the chapter of a document that declares no headings
HEADING_STYLE_RE = re.compile(r"(?:Heading[1-9]|Title)")


def _word_tag(element, local_name: str) -> bool:
    return element.tag == W + local_name or element.tag == W_STRICT + local_name


def _word_child(element, local_name: str):
    return next((child for child in element if _word_tag(child, local_name)), None)


def _word_value(element) -> str | None:
    return next((element.get(namespace + "val") for namespace in W_NAMESPACES
                 if element.get(namespace + "val") is not None), None)


def _doc_fragments(node: Element) -> Iterator[tuple[str, Element, bool]]:
    """Join inline runs within each Word block. Only explicit breaks yield empty strings."""
    current = []
    previous = (node, False)
    stack = [(iter((node,)), previous)]
    while stack:
        children, block = stack[-1]
        element = next(children, None)
        if element is None:
            stack.pop()
        elif element.tag == MC + "AlternateContent":
            fallback = next((child for child in element if child.tag == MC + "Fallback"), None)
            if fallback is not None:
                stack.append((iter(fallback), block))
        else:
            tag = WORD_TAGS.get(element.tag)
            if tag in ("p", "txbxContent", "tbl", "tr", "tc"):
                block = (element, block[1] or tag == "txbxContent")
            elif tag in ("tab", "br", "cr") or (tag == "t" and element.text):
                line_break = tag in ("br", "cr")
                if current and (block is not previous or line_break):
                    yield "".join(current), *previous
                    current.clear()
                if line_break:
                    yield "", *block
                else:
                    current.append(" " if tag == "tab" else element.text)
                    previous = block
            stack.append((iter(element), block))
    if current:
        yield "".join(current), *previous


def _doc_blocks(node: Element, tally: dict, *, preserve_unicode: bool) -> Iterator[str]:
    """Rejoin host runs across invisible boxes before whitespace cleanup."""
    pending = []
    previous = None
    probe = None
    for fragment, block, boxed in _doc_fragments(node):
        if fragment and boxed and block is not previous:
            if probe is None:
                probe = new_tally()
            if not sanitise(fragment, probe, preserve_unicode=preserve_unicode).strip():
                sanitise(fragment, tally, preserve_unicode=preserve_unicode)
                continue
        if pending and (block is not previous or not fragment):
            yield "".join(pending)
            pending.clear()
        if fragment:
            pending.append(fragment)
            previous = block
        else:
            yield ""
            previous = None
    if pending:
        yield "".join(pending)


def _doc_lines(node, tally: dict, *, preserve_unicode: bool, heading: bool = False) -> list[str]:
    """Clean each block once against the live tally. Labels retain original Unicode."""
    lines, current = [], []
    for fragment in _doc_blocks(node, tally, preserve_unicode=preserve_unicode):
        if fragment:
            text = sanitise(fragment, tally, preserve_unicode=preserve_unicode).strip()
            if text:
                current.append(fragment.strip() if heading else text)
        elif current:
            lines.append(" ".join(current))
            current.clear()
    if current:
        lines.append(" ".join(current))
    return lines


def _doc_style(node) -> str:
    properties = _word_child(node, "pPr")
    style = _word_child(properties, "pStyle") if properties is not None else None
    return (_word_value(style) or "") if style is not None else ""


def _doc_span(cell) -> int:
    """Use at least one column; missing or unusable grid spans fall back to one."""
    properties = _word_child(cell, "tcPr")
    span = _word_child(properties, "gridSpan") if properties is not None else None
    try:
        return max(1, int(_word_value(span))) if span is not None else 1
    except (TypeError, ValueError):
        return 1


def _doc_rows(table, tally: dict, *, preserve_unicode: bool) -> list[list[str]]:
    """Preserve direct rows with cells, including blank rows, and pad horizontal spans."""
    rows = []
    for row in table:
        if not _word_tag(row, "tr"):
            continue
        cells = []
        for cell in row:
            if not _word_tag(cell, "tc"):
                continue
            cells.append(" ".join(_doc_lines(cell, tally, preserve_unicode=preserve_unicode)).replace("\n", " "))
            cells += [""] * (_doc_span(cell) - 1)
        if cells:
            rows.append(cells)
    return rows


def _render_doc(path: Path, _sheets=None, *, preserve_unicode: bool = True) -> Rendered:
    """Render body paragraphs and tables as ordered heading chapters; close the ZIP before assembly."""
    tally = new_tally()
    budget = _ZipBudget()
    with reading(path, "document"), zipfile.ZipFile(path) as package:
        _check_zip_members(package, budget)
        part = _opc_main_part(package, budget)
        body = _word_child(_xml_part(package, part, budget), "body")
    if body is None:
        raise BrewdocError("no document body: %s carries no <w:body> in %s" % (path, part))
    chapters, heading, blocks = [], DOC_BODY, []
    explicit_heading = False
    for node in body:
        if _word_tag(node, "tbl"):
            rows = _doc_rows(node, tally, preserve_unicode=preserve_unicode)
            if rows:
                tally["tables"] += 1
                blocks.append(("table", rows))
        elif _word_tag(node, "p"):
            is_heading = bool(HEADING_STYLE_RE.fullmatch(_doc_style(node)))
            lines = _doc_lines(node, tally, preserve_unicode=preserve_unicode, heading=is_heading)
            if not lines:
                continue
            if is_heading:
                if blocks or explicit_heading:
                    chapters.append((heading, blocks))
                heading = re.sub(r"\s+", " ", " ".join(lines)).strip() or "Untitled"
                blocks = []
                explicit_heading = True
            else:
                tally["text_regions"] += 1
                blocks.append(("text", lines))
    if blocks or explicit_heading or not chapters:
        chapters.append((heading, blocks))
    units = [(ordinal, heading, chapter_blocks)
             for ordinal, (heading, chapter_blocks) in enumerate(chapters, 1)]
    return _assemble(path, ROUTE.name, ROUTE.unit_kind, len(units), units, tally,
                     not_carried=ROUTE.not_carried, preserve_unicode=preserve_unicode)


ROUTE = Route("doc", "chapter", (".docx",), _render_doc,
              ("images, charts and the text drawn inside them",
               "tracked changes, comments, footnotes, headers and footers",
               "a table's own formatting - only its cells, row by row"))


def render_doc(path) -> tuple[str, dict]:
    """Return legacy ASCII Markdown and tally for a DOCX file."""
    return _render_doc(Path(path), preserve_unicode=False)[:2]
