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
             for name in ("tbl", "tr", "tc", "p", "t", "tab", "br", "cr")}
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


def _doc_fragments(node: Element) -> Iterator[tuple[str, Element]]:
    """Yield text and its enclosing block. Only explicit breaks yield empty strings."""
    in_cell = _word_tag(node, "tc")
    stack = [(iter((node,)), node)]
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
            # Embedded textbox paragraphs stay inline within their enclosing paragraph.
            if in_cell and (tag in ("tbl", "tr", "tc") or (tag == "p" and not _word_tag(block, "p"))):
                block = element
            elif tag == "t" and element.text:
                yield element.text, block
            elif tag == "tab":
                yield " ", block
            elif tag in ("br", "cr"):
                yield "", block
            stack.append((iter(element), block))


def _doc_lines(node, tally: dict, *, preserve_unicode: bool) -> list[str]:
    """Read descendant Word text with tabs as spaces and breaks as lines.
    Sanitise through the shared tally and omit empty lines."""
    lines, current = [], []
    previous = node
    for fragment, block in _doc_fragments(node):
        if current and (block is not previous or not fragment):
            lines.append("".join(current))
            current = []
        if fragment:
            current.append(fragment)
            previous = block
    lines.append("".join(current))
    return [text for line in lines if (text := sanitise(line, tally, preserve_unicode=preserve_unicode).strip())]


def _doc_label(node) -> str:
    """Read a heading label without folding semantic Unicode before Markdown escaping."""
    label = "".join(fragment or " " for fragment, _ in _doc_fragments(node))
    return re.sub(r"\s+", " ", label).strip() or "Untitled"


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
    """Keep direct Word rows/cells in order; flatten nested text, pad spans and omit empty rows."""
    rows = []
    for row in table:
        if not _word_tag(row, "tr"):
            continue
        cells = []
        for cell in row:
            if not _word_tag(cell, "tc"):
                continue
            cells.append(" ".join(_doc_lines(cell, tally, preserve_unicode=preserve_unicode)))
            cells += [""] * (_doc_span(cell) - 1)
        if any(cells):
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
            lines = _doc_lines(node, tally, preserve_unicode=preserve_unicode)
            if not lines:
                continue
            if HEADING_STYLE_RE.fullmatch(_doc_style(node)):
                if blocks or explicit_heading:
                    chapters.append((heading, blocks))
                heading, blocks = _doc_label(node), []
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
