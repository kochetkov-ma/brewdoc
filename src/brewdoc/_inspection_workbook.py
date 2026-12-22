"""Source-addressed workbook records independent of the readable sheet selection."""

from __future__ import annotations

import contextlib
import io
import math
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path, PurePosixPath

from python_calamine import CalamineWorkbook

from brewdoc._inspection_common import InspectionContext, InspectionLimit, json_bytes
from brewdoc._merge_index import MergeIndex
from brewdoc._number_format import BUILTIN, PLAIN, format_number, odf_duration, odf_number, parse_format
from brewdoc._odf_styles import OdfStyles
from brewdoc.common import (BrewdocError, TextRun, _ZipBudget, _local_name as _tag_name, _opc_main_part,
                            _relationship_part, _relationships, _resolve_ooxml_part, _resolved_runs, _xml_part,
                            _xml_preflight, _zip_member_bytes)

_local_name = lru_cache(maxsize=1024)(_tag_name)    # a sheet repeats a few tags for millions of elements
WORKBOOK_CAPABILITIES = ("cells", "formulas", "names", "hidden_structures", "text")
TABLE_NS = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
OFFICE_NS = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
CALCEXT_NS = "urn:org:documentfoundation:names:experimental:calc:xmlns:calcext:1.0"
STYLE_NS = "urn:oasis:names:tc:opendocument:xmlns:style:1.0"
TEXT_NS = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
DRAWING_TAG = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
ODS_MEDIA = "application/vnd.oasis.opendocument.spreadsheet"
XML_SST_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
XML_SST_RELATIONS = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings",
                     "http://purl.oclc.org/ooxml/officeDocument/relationships/sharedStrings")
ODF_FAMILIES = {"span": "text", "a": "text", "p": "paragraph", "h": "paragraph"}
SHEET_ROOTS = ("worksheet", "macrosheet", "dialogsheet")
CELL_RE = re.compile(r"\$?([A-Za-z]{1,3})\$?([1-9][0-9]*)\Z")
MAX_ROW, MAX_COLUMN = 1048576, 16384
# The record that opens the workbook part of BIFF2, 3 and 4, or of BIFF5 and 8.
GLOBALS_BOF = re.compile(rb"\x09(?:[\x00\x02\x04][\x04\x06]\x00|\x08[\x08\x10]\x00\x00[\x05\x06]\x05\x00)")
# The encryption record as XOR in BIFF5, XOR in BIFF8, and RC4. UTF-16 text with a slash starts with the same bytes.
FILEPASS = re.compile(rb"\x2F\x00(?:\x04\x00|\x06\x00\x00\x00|..\x01\x00[\x01-\x04]\x00)", re.DOTALL)
# Filled cells of all selected sheets. python-calamine also allocates every empty cell between them.
MAX_GRID_CELLS = 2_000_000
MISSING_RESULT = "[missing cached result]"
XLSX_ESCAPE = re.compile(r"_x([0-9A-Fa-f]{4})_")
# Record types that hold rows or cells: numbers in XLSB, text in XLS.
CELL_RECORDS = frozenset((*range(19), 62, *("0x%04X" % kind for kind in (
    1, 2, 3, 4, 5, 6, 7, 0x7E, 0xBD, 0xBE, 0xD6, 0xFD, 0x201, 0x203, 0x204, 0x205, 0x206, 0x207, 0x27E, 0x406))))
# The report charges the same rectangle to the record limit it shares with every embedded document.
MAX_REPORT_GRID_CELLS = 100_000
ODS_BLANK_MIN = 16
FORMULA_TOKEN = re.compile(r'"(?:""|[^"])*"|' + r"'(?:''|[^'])*'|[^\x00-#%-\-/:->@[\]^`{-\x7f]+|\s+|.", re.DOTALL)
FORMULA_COLUMN = re.compile(r"\$?[A-Za-z]{1,3}\Z")
FORMULA_ROW = re.compile(r"\$?[1-9][0-9]*\Z")


def column_letters(column: int) -> str:
    """Convert a one-based source column to Excel letters."""
    result = ""
    while column:
        column, digit = divmod(column - 1, 26)
        result = chr(65 + digit) + result
    return result


def _coordinate(address: str) -> tuple[int, int]:
    """Return the original Excel row and column after validating the source address."""
    match = CELL_RE.fullmatch(address)
    if match is None:
        raise ValueError("invalid workbook cell address: %s" % address)
    column = 0
    for character in match[1].upper():
        column = column * 26 + ord(character) - 64
    row = int(match[2])
    if column > MAX_COLUMN or row > MAX_ROW:
        raise ValueError("workbook cell address exceeds Excel bounds: %s" % address)
    return row, column


def _address(row: int, column: int) -> str:
    return column_letters(column) + str(row)


def _qualified(sheet: str, address: str) -> str:
    return "'%s'!%s" % (sheet.replace("'", "''"), address)


def _location(base: dict, sheet: str, ordinal: int | None, address: str | None = None) -> dict:
    location = {**base, "kind": "workbook-cell" if address else "workbook-sheet",
                "sheet": sheet, "sheet_ordinal": ordinal}
    if address is not None:
        location.update(cell=address, qualified_cell=_qualified(sheet, address))
    return location


def _attrs(element: ET.Element) -> dict[str, str]:
    return {_local_name(key): value for key, value in element.attrib.items()}


def _descendants(root: ET.Element, name: str):
    return (node for node in root.iter() if _local_name(node.tag) == name)


def _child(root: ET.Element, name: str) -> ET.Element | None:
    return next((node for node in root if _local_name(node.tag) == name), None)


def _xml(payload: bytes | None, part: str, context: InspectionContext,
         document: str, ordinal: int) -> ET.Element | None:
    location = {"kind": "package", "part": part, "member_ordinal": ordinal}
    if payload is None:
        context.problem(document, WORKBOOK_CAPABILITIES, "workbook member unreadable", location)
        return None
    try:
        _xml_preflight(payload, part, context.zip_budget)
        return ET.fromstring(payload)
    except InspectionLimit:
        raise
    except (BrewdocError, ET.ParseError) as exc:
        context.problem(document, WORKBOOK_CAPABILITIES, str(exc), location)
        return None


def _json_value(value):
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return repr(value)
    return value


def _calamine_panic_types() -> tuple[type[BaseException], ...]:
    """Return loaded PyO3 panic classes without including process-control exceptions."""
    # The binding does not export PyO3's BaseException-derived panic type.
    return tuple(
        error for error in BaseException.__subclasses__()
        if error.__module__ == "pyo3_runtime" and error.__name__ == "PanicException")


def _cached_values(data: bytes, context: InspectionContext, document: str) -> dict:
    """Overlay typed caches atomically; optional binding failures preserve native evidence."""
    cache_errors = (Exception,) + _calamine_panic_types()
    values = {}
    bounds = {}
    for item in context.findings:
        if item["document"] != document or item["kind"] != "cell":
            continue
        try:
            row, column = _coordinate(item["location"]["cell"])
        except ValueError:                        # a merge reference that is no address has a record too
            continue
        sheet_name = item["location"]["sheet"]
        top, left, bottom, right = bounds.get(sheet_name, (row, column, row, column))
        bounds[sheet_name] = min(top, row), min(left, column), max(bottom, row), max(right, column)
    try:
        with CalamineWorkbook.from_filelike(io.BytesIO(data)) as book:
            for sheet_name in book.sheet_names:
                if sheet_name not in bounds:
                    continue
                top, left, bottom, right = bounds[sheet_name]
                location = {"kind": "workbook-sheet", "sheet": sheet_name}
                if (bottom - top + 1) * (right - left + 1) > MAX_REPORT_GRID_CELLS:
                    context.finding(document, "inventory", "typed-cache-unavailable", location,
                                    reason="dense native sheet range exceeds %d cells" % MAX_REPORT_GRID_CELLS)
                    continue
                sheet = book.get_sheet_by_name(sheet_name)
                if sheet.start is None or sheet.end is None:
                    continue
                top, left = sheet.start
                bottom, right = sheet.end
                count = (bottom - top + 1) * (right - left + 1)
                if count > context.remaining("records"):
                    context.finding(document, "inventory", "typed-cache-unavailable", location,
                                    reason="dense cached grid exceeds remaining record allowance")
                    continue
                context.charge("records", count, location)
                for row_offset, row in enumerate(sheet.to_python()):
                    for column_offset, value in enumerate(row):
                        if value != "" and value is not None:
                            values[(sheet_name, top + row_offset + 1,
                                    left + column_offset + 1)] = _json_value(value)
    except InspectionLimit:
        raise
    except cache_errors as exc:
        context.finding(document, "inventory", "typed-cache-unavailable", {"kind": "source"},
                        reason="%s: %s" % (type(exc).__name__, exc),
                        reader="python-calamine", optional=True)
        return {}
    return values


def _formula_tokens(formula: str) -> list[str]:
    """Keep nested structured references and their escaped brackets in one literal token."""
    tokens, position = [], 0
    while position < len(formula):
        if formula[position] != "[":
            match = FORMULA_TOKEN.match(formula, position)
            tokens.append(match.group())
            position = match.end()
            continue
        start, depth = position, 1
        position += 1
        while position < len(formula) and depth:
            if formula[position] == "'" and position + 1 < len(formula) and formula[position + 1] in "[]#'":
                position += 2
                continue
            if formula[position] == "[":
                depth += 1
            elif formula[position] == "]":
                depth -= 1
            position += 1
        tokens.append(formula[start:position])
    return tokens


def _shift_formula(formula: str, origin: str, destination: str) -> str:
    """Translate A1 cell and whole-axis tokens without rewriting names, strings or sheet qualifiers."""
    source_row, source_column = _coordinate(origin)
    target_row, target_column = _coordinate(destination)
    row_delta, column_delta = target_row - source_row, target_column - source_column
    tokens = _formula_tokens(formula)

    def neighbor(index: int, step: int) -> int:
        """Return the next non-whitespace token index without wrapping source boundaries."""
        while 0 <= index + step < len(tokens):
            index += step
            if not tokens[index].isspace():
                return index
        return -1

    def token(index: int) -> str:
        """Keep a missing neighbor distinct from the last source token."""
        return tokens[index] if index >= 0 else ""

    def column(value: str) -> int:
        """Decode a column token without evaluating its enclosing formula."""
        number = 0
        for character in value.removeprefix("$").upper():
            number = number * 26 + ord(character) - 64
        return number

    def axis(value: str, *, rows: bool) -> str:
        """Shift a relative axis while preserving absolute markers and source bounds."""
        original = int(value.removeprefix("$")) if rows else column(value)
        maximum = MAX_ROW if rows else MAX_COLUMN
        if not 1 <= original <= maximum:
            return value
        shifted = original if value.startswith("$") else original + (row_delta if rows else column_delta)
        if not 1 <= shifted <= maximum:
            return "#REF!"
        return ("$" if value.startswith("$") else "") + (str(shifted) if rows else column_letters(shifted))

    output = []
    for index, value in enumerate(tokens):
        output.append(value)
        if not value or value[0] in "\"'[" or value.isspace():
            continue
        previous, following = neighbor(index, -1), neighbor(index, 1)
        if token(following) in ("!", "(") or token(following).startswith("["):
            continue
        end = neighbor(following, 1) if token(following) == ":" else -1
        if token(previous) != "!" and end >= 0 and token(neighbor(end, 1)) == "!":
            continue
        kind = FORMULA_COLUMN if FORMULA_COLUMN.fullmatch(value) else FORMULA_ROW
        before_axis = neighbor(previous, -1) if token(previous) == ":" else -1
        if kind.fullmatch(value) and ((end >= 0 and kind.fullmatch(token(end)))
                                     or (before_axis >= 0 and kind.fullmatch(token(before_axis)))):
            output[-1] = axis(value, rows=kind is FORMULA_ROW)
            continue
        match = CELL_RE.fullmatch(value)
        if match is None:
            continue
        try:
            _coordinate(value)
        except ValueError:
            continue
        marker = value.find(match[2])
        output[-1] = axis(value[:marker].rstrip("$"), rows=False) + axis(
            ("$" if marker > 0 and value[marker - 1] == "$" else "") + match[2], rows=True)
        if "#REF!" in output[-1]:
            output[-1] = "#REF!"
    return "".join(output)


def _add_merge(merges: MergeIndex, span: str, grid_only: bool = False) -> None:
    """Index one A1 range. An unreadable one fails every cell that no earlier range covers, but not in the grid."""
    first, _, last = span.partition(":")
    try:
        (top, left), (bottom, right) = _coordinate(first), _coordinate(last or first)
    except ValueError as exc:
        if not grid_only:
            merges.add(1, MAX_ROW, 1, MAX_COLUMN, exc.with_traceback(None))     # drop the frames it keeps
    else:
        merges.add(top, bottom, left, right, span)


def _merge(merges: MergeIndex, row: int, column: int) -> tuple[str | None, str | None]:
    """Return the origin and text of the first merged range over a cell."""
    span = merges.find(row, column)
    if isinstance(span, ValueError):
        raise ValueError(*span.args)
    return (span.partition(":")[0], span) if span is not None else (None, None)


def _cell_record(context: InspectionContext, document: str, location: dict, *, value,
                 value_type: str, formula: str | None = None, cache: str = "not_formula",
                 error: str | None = None, merge_origin=None, merge_range=None, style=None,
                 note: str | None = None, **details) -> None:
    context.cell(document, location, style=style, value=value, value_type=value_type,
                 formula=formula, cached_value_state=cache, error=error,
                 merge_origin=merge_origin, merge_range=merge_range, **details, **({"note": note} if note else {}))
    if formula is not None:
        context.finding(document, "formulas", "formula", location, text=formula,
                        cached_value_state=cache, **details)


def _relations(roots: list[tuple[int, str, ET.Element]], source: str) -> list[dict]:
    return [{**node.attrib, "member_ordinal": ordinal}
            for ordinal, part, root in roots if part == _relationship_part(source)
            for node in _descendants(root, "Relationship")]


def _xlsx_text(item: ET.Element) -> str:
    """Join the text of one string item without its phonetic guides and extensions."""
    return "".join(node.text or "" for part in item if _local_name(part.tag) in ("t", "r")
                   for node in _descendants(part, "t"))


def _xlsx_position(font: ET.Element) -> str:
    """Return "super", "sub" or "" for the font of a run or of a cell style."""
    mark = _child(font, "vertAlign")
    return "" if mark is None else {"superscript": "super", "subscript": "sub"}.get(mark.attrib.get("val"), "")


def _xlsx_runs(item: ET.Element, context: InspectionContext) -> str | tuple:
    """Return the text of a string item, or its (text, position) runs if the grid must write a raised one."""
    if context.grid_only and len(item) > 1:
        parts = [part for part in item if _local_name(part.tag) in ("t", "r")]      # text also stands beside the runs
        fonts = [_child(part, "rPr") for part in parts]
        positions = [None if font is None else _xlsx_position(font) for font in fonts]      # None is the cell's font
        if any(positions) or context.raised and None in positions:
            return tuple(("".join(node.text or "" for node in _descendants(part, "t")), position)
                         for part, position in zip(parts, positions))
    return _xlsx_text(item)


def _xlsx_value(cell: ET.Element, strings: Sequence,
                context: InspectionContext) -> tuple[object, str, str | None, str | None]:
    kind = cell.attrib.get("t", "n")
    cached = _child(cell, "v")
    raw = "".join(cached.itertext()) if cached is not None else None
    if kind == "inlineStr":
        inline = _child(cell, "is")
        return _xlsx_runs(cell if inline is None else inline, context), "string", None, raw
    if kind == "str" and raw is not None:
        return raw, "string", None, raw
    if raw is None or raw == "":
        return None, "blank", None, raw
    if kind == "e":
        return raw, "error", raw, raw
    if kind == "s":
        index = int(raw)
        if index < 0:
            raise ValueError("negative shared string index")
        return strings[index], "string", None, raw
    if kind in ("str", "d"):
        return raw, "string" if kind == "str" else "date", None, raw
    if kind == "b":
        if raw not in ("0", "1"):
            raise ValueError("invalid boolean cache: %s" % raw)
        return raw == "1", "boolean", None, raw
    if kind not in ("n", ""):
        raise ValueError("unsupported cell value type: %s" % kind)
    number = float(raw)
    return _json_value(number), "number", None, raw


def _xlsx_rows(root: ET.Element) -> Iterator[tuple[int | None, ET.Element]]:
    """Yield rows with their numbers, an omitted one following the row before, and None with a cell outside a row."""
    number, stack = 0, [root]
    while stack:
        node = stack.pop()
        name = _local_name(node.tag)
        if name == "row":
            number = int(node.attrib.get("r", number + 1))
            yield number, node
        elif name == "c":
            yield None, node
        else:
            stack.extend(reversed(node))


def _row_cells(row: ET.Element, number: int) -> Iterator[tuple[str, ET.Element]]:
    """Yield the cells of one row with addresses, an omitted one following the last readable one."""
    stated, column = [], 0
    for cell in _descendants(row, "c"):
        address = cell.attrib.get("r")
        if address:
            stated.append(address)
        else:
            while stated:                              # most files omit none, so nothing is decoded for them
                with contextlib.suppress(ValueError):  # the caller reports an unreadable address
                    column = _coordinate(stated.pop())[1]
                    stated.clear()
            column += 1
            address = _address(number, column)
        yield address, cell


def _xlsx_cells(root: ET.Element) -> Iterator[tuple[str | None, ET.Element]]:
    """Yield every cell with its address, or None for one outside a row that states no address."""
    for number, node in _xlsx_rows(root):
        if number is None:
            yield node.attrib.get("r") or None, node
        else:
            yield from _row_cells(node, number)


def _xlsx_formulas(root: ET.Element) -> Iterator[tuple[str | None, ET.Element]]:
    """Yield worksheet formulas with the addresses of their cells, as _xlsx_cells gives them."""
    return ((address, formula) for address, cell in _xlsx_cells(root) if (formula := _child(cell, "f")) is not None)


def _xlsx_sheet(root: ET.Element, base: dict, sheet: str, ordinal: int | None,
                strings: list[str], context: InspectionContext,
                document: str, relations: list[dict], *, state="visible", sheet_type="worksheet") -> None:
    """Preserve source cells, shared formulas, errors, merges and visibility metadata."""
    ranges = [node.attrib["ref"] for node in _descendants(root, "mergeCell") if "ref" in node.attrib]
    merges = MergeIndex()
    for span in ranges:
        _add_merge(merges, span, context.grid_only)
    count = sum(1 for _cell in _descendants(root, "c"))
    context.check("records", context.consumed["records"] + count, base)
    shared = {}
    for origin, formula in _xlsx_formulas(root):
        if origin and formula.attrib.get("t") == "shared" and formula.text:
            key = formula.attrib.get("si")
            if key in shared:
                context.problem(document, ("formulas",), "duplicate shared formula definition", base)
            shared[key] = (origin, "".join(formula.itertext()), dict(formula.attrib))
    occupied = []
    seen = set()
    for source_row, row in _xlsx_rows(root):
        if source_row is None:
            if context.grid_only and not len(row):       # without a child it has no value to miss
                continue
            context.problem(document, ("cells", "formulas"), "worksheet cell outside a row",
                            _location(base, sheet, ordinal, row.attrib.get("r") or None))
            continue
        row_location = _location(base, sheet, ordinal) | {"row": source_row}
        if row.attrib.get("hidden") in ("true", "1"):
            context.finding(document, "hidden_structures", "hidden-row", row_location, **row.attrib)
        for address, cell in _row_cells(row, source_row):
            address = address.replace("$", "").upper()
            location = _location(base, sheet, ordinal, address)
            try:
                cell_row, column = _coordinate(address)
                occupied.append((cell_row, column))
                if address in seen:
                    context.problem(document, ("cells", "formulas"), "duplicate cell address", location)
                seen.add(address)
                value, value_type, error, raw = _xlsx_value(cell, strings, context)
                formula_node = _child(cell, "f")
                formula = None
                details = {"source_attributes": dict(cell.attrib), "raw_value": raw}
                guides = list(_descendants(cell, "rPh")) if cell.attrib.get("t") == "inlineStr" else ()
                if guides:                       # the package inspection records those of shared strings
                    details["phonetic"] = "".join(map(_xlsx_text, guides))
                cache = "not_formula"
                if formula_node is not None:
                    formula = "".join(formula_node.itertext())
                    details["formula_attributes"] = dict(formula_node.attrib)
                    details["source_formula"] = formula
                    cache = "missing" if raw is None or raw == "" and value_type == "blank" else "present"
                    if formula_node.attrib.get("t") == "shared":
                        definition = shared.get(formula_node.attrib.get("si"))
                        if definition is None:
                            context.problem(document, ("formulas",), "shared formula master missing", location)
                        else:
                            origin, expression, attributes = definition
                            formula = _shift_formula(expression, origin, address)
                            details["shared_master"] = {"cell": origin, "formula": expression,
                                                        "attributes": attributes}
                    if "[" in formula or "|" in formula:
                        context.finding(document, "external_references", "formula-reference", location,
                                        text=formula)
                    hyperlink = re.match(r'(?i)^\s*(?:_xlfn\.)?HYPERLINK\s*\(\s*"((?:""|[^"])*)"', formula)
                    if hyperlink:
                        context.finding(document, "links", "formula-hyperlink", location,
                                        target=hyperlink[1].replace('""', '"'), text=formula)
                origin, span = _merge(merges, cell_row, column)
                _cell_record(context, document, location, value=value, value_type=value_type,
                             formula=formula, cache=cache, error=error, style=cell.attrib.get("s"),
                             merge_origin=origin, merge_range=span, **details)
                if formula is not None and "macro" in sheet_type.lower():
                    context.finding(document, "macros", "xlm-formula", location, text=formula)
            except (ValueError, IndexError) as exc:
                context.problem(document, ("cells", "formulas"), str(exc), location)
    for span in ranges:
        first = span.split(":", 1)[0]
        location = _location(base, sheet, ordinal, first)
        context.finding(document, "cells", "merge", location, merge_origin=first, merge_range=span)
        if first not in seen and not context.grid_only:
            _cell_record(context, document, location, value=None, value_type="blank",
                         merge_origin=first, merge_range=span, source="merge-metadata")
    for node in _descendants(root, "col"):
        if node.attrib.get("hidden") in ("true", "1"):
            context.finding(document, "hidden_structures", "hidden-column", _location(base, sheet, ordinal),
                            **node.attrib)
    targets = defaultdict(list)
    for relation in relations:
        targets[relation.get("Id")].append(relation)
    for node in _descendants(root, "hyperlink"):
        attributes = _attrs(node)
        location = _location(base, sheet, ordinal) | {"range": attributes.get("ref")}
        links = targets.get(attributes.get("id"), ())
        for relation in links:
            context.finding(document, "links", "cell-hyperlink", location,
                            target=relation.get("Target"), source_attributes=attributes,
                            relationship=relation)
        if attributes.get("location"):
            context.finding(document, "links", "cell-hyperlink", location,
                            target=attributes["location"], source_attributes=attributes)
        if attributes.get("id") and not links:
            context.problem(document, ("links",), "cell hyperlink relationship missing", location)
    dimension = next(_descendants(root, "dimension"), None)
    occupied_range = (dimension.attrib.get("ref") if dimension is not None else
                      _address(min(row for row, _ in occupied), min(col for _, col in occupied)) + ":"
                      + _address(max(row for row, _ in occupied), max(col for _, col in occupied))
                      if occupied else None)
    context.finding(document, "hidden_structures", "sheet", _location(base, sheet, ordinal),
                    state=state, sheet_type=sheet_type, occupied_range=occupied_range)
    if "macro" in sheet_type.lower():
        context.finding(document, "macros", "xlm-sheet", _location(base, sheet, ordinal),
                        sheet_type=sheet_type, state=state)


def _xlsx_formats(roots: list, relations: list, workbook_part: str, workbook: ET.Element) -> tuple:
    """Read the format codes, the raised fonts, the format and font of each cell style and the 1904 date flag."""
    codes, fonts, styles = {}, {}, []
    targets = {_resolve_ooxml_part(workbook_part, relation.get("Target", "")) for relation in relations
               if relation.get("Type", "").endswith("/styles") and relation.get("TargetMode") != "External"}
    for _ordinal, part, root in roots:
        if part in targets:
            codes = {int(node.attrib["numFmtId"]): node.attrib.get("formatCode", "")
                     for node in next(_descendants(root, "numFmts"), ())}
            fonts = {index: position for index, font in enumerate(next(_descendants(root, "fonts"), ()))
                     if (position := _xlsx_position(font))}
            styles = [(int(node.attrib.get("numFmtId", 0)), int(node.attrib.get("fontId", 0)))
                      for node in next(_descendants(root, "cellXfs"), ())]
    flag = next((node.attrib.get("date1904") for node in _descendants(workbook, "workbookPr")), None)
    return codes, fonts, styles, flag in ("1", "true")


def _xlsx_strings(roots: list, members: tuple, workbook_part: str, relations: list,
                  context: InspectionContext, document: str) -> list:
    """Resolve shared-string indices only through their owning workbook's unique relationship."""
    declarations = [node for _ordinal, part, root in roots if part == "[Content_Types].xml" for node in root]
    overrides = {node.attrib.get("PartName", "").lstrip("/") for node in declarations
                 if _local_name(node.tag) == "Override"}
    tables = {node.attrib.get("PartName", "").lstrip("/") for node in declarations
              if _local_name(node.tag) == "Override" and node.attrib.get("ContentType") == XML_SST_MEDIA}
    extensions = {node.attrib.get("Extension", "").lower() for node in declarations
                  if _local_name(node.tag) == "Default" and node.attrib.get("ContentType") == XML_SST_MEDIA}
    tables.update(part for _ordinal, part, _payload in members
                  if part not in overrides and part.rsplit(".", 1)[-1].lower() in extensions)
    matches = [relation for relation in relations if relation.get("Type") in XML_SST_RELATIONS]
    location = {"kind": "package", "part": workbook_part}
    if not matches:
        if tables:
            context.problem(document, ("cells",), "shared-string relationship missing", location)
        return []
    owners = [ordinal for ordinal, part, _payload in members if part == _relationship_part(workbook_part)]
    if len(matches) != 1 or len(owners) != 1 or matches[0].get("TargetMode") == "External":
        context.problem(document, ("cells",), "shared-string relationship ambiguous or external", location)
        return []
    try:
        target = _resolve_ooxml_part(workbook_part, matches[0].get("Target", ""))
    except BrewdocError as exc:
        context.problem(document, ("cells",), str(exc), location)
        return []
    for extra in sorted(tables - {target}):
        context.problem(document, ("cells",), "extra declared shared-string part",
                        {"kind": "package", "part": extra})
    sources = [(ordinal, root) for ordinal, part, root in roots if part == target]
    physical = [(ordinal, payload) for ordinal, part, payload in members if part == target]
    if len(physical) != 1 or len(sources) != 1:
        context.problem(document, ("cells",), "shared-string target missing or ambiguous", location | {"target": target})
        return []
    ordinal, root = sources[0]
    if root.tag not in ("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sst",
                        "{http://purl.oclc.org/ooxml/spreadsheetml/main}sst"):
        context.problem(document, ("cells",), "unsupported shared-string target root",
                        {"kind": "package", "part": target, "member_ordinal": ordinal})
        return []
    return [_xlsx_runs(item, context) for item in root if _local_name(item.tag) == "si"]


def _inspect_xlsx(members: tuple, data: bytes, context: InspectionContext, document: str) -> None:
    roots = []
    for member_ordinal, part, payload in members:
        if part.endswith((".xml", ".rels")):
            root = _xml(payload, part, context, document, member_ordinal)
            if root is not None:
                roots.append((member_ordinal, part, root))
    workbooks = [(ordinal, part, root) for ordinal, part, root in roots
                 if _local_name(root.tag) == "workbook"]
    if not workbooks:
        context.problem(document, WORKBOOK_CAPABILITIES, "workbook XML missing", {"kind": "source"})
        return
    visited = set()
    for workbook_ordinal, workbook_part, workbook in workbooks:
        relations = _relations(roots, workbook_part)
        context.cell_formats(lambda: _xlsx_formats(roots, relations, workbook_part, workbook))
        strings = _xlsx_strings(roots, members, workbook_part, relations, context, document)
        for ordinal, sheet in enumerate(_descendants(workbook, "sheet"), 1):
            attributes = _attrs(sheet)
            name = attributes.get("name", "[unnamed sheet]")
            base = {"part": workbook_part, "member_ordinal": workbook_ordinal}
            if "name" not in attributes:
                context.problem(document, WORKBOOK_CAPABILITIES, "worksheet name missing", base)
            context.finding(document, "hidden_structures", "sheet-declaration",
                            _location(base, name, ordinal), state=attributes.get("state", "visible"),
                            source_attributes=attributes)
            matches = [relation for relation in relations if relation.get("Id") == attributes.get("id")]
            if len(matches) != 1:
                context.problem(document, WORKBOOK_CAPABILITIES,
                                "worksheet relationship missing or ambiguous", _location(base, name, ordinal))
            for relation in matches:
                if relation.get("TargetMode") == "External":
                    context.problem(document, WORKBOOK_CAPABILITIES, "external worksheet", base)
                    continue
                try:
                    target = _resolve_ooxml_part(workbook_part, relation.get("Target", ""))
                except BrewdocError as exc:
                    context.problem(document, WORKBOOK_CAPABILITIES, str(exc), base)
                    continue
                sheets = [(member, part, root) for member, part, root in roots if part == target]
                if len(sheets) != 1:
                    context.problem(document, WORKBOOK_CAPABILITIES, "worksheet member missing or ambiguous",
                                    _location(base, name, ordinal))
                for member, part, root in sheets:
                    visited.add(member)
                    if _local_name(root.tag) not in (*SHEET_ROOTS, "chartsheet"):
                        context.problem(document, WORKBOOK_CAPABILITIES, "worksheet target is not a sheet part",
                                        _location(base, name, ordinal))
                    _xlsx_sheet(root, {"part": part, "member_ordinal": member}, name, ordinal,
                                strings, context, document, _relations(roots, part),
                                state=attributes.get("state", "visible"),
                                sheet_type=relation.get("Type", "").rsplit("/", 1)[-1])
        for name_ordinal, name in enumerate(_descendants(workbook, "definedName"), 1):
            location = {"kind": "package", "part": workbook_part, "member_ordinal": workbook_ordinal,
                        "name_ordinal": name_ordinal}
            text = "".join(name.itertext())
            context.finding(document, "names", "defined-name", location, text=text,
                            source_attributes=dict(name.attrib))
            if "[" in text or "|" in text:
                context.finding(document, "external_references", "named-reference", location, text=text,
                                source_attributes=dict(name.attrib))
            if name.attrib.get("xlm") in ("true", "1") or name.attrib.get("vbProcedure") in ("true", "1"):
                context.finding(document, "macros", "macro-name", location, text=text,
                                source_attributes=dict(name.attrib))
    for member, part, root in roots:
        if _local_name(root.tag) in SHEET_ROOTS and member not in visited:
            _xlsx_sheet(root, {"part": part, "member_ordinal": member}, part, None,
                        [], context, document, _relations(roots, part), sheet_type="unreferenced")
        for node in root.iter():
            if _local_name(node.tag) in ("externalBook", "ddeLink", "oleLink", "ddeItem", "oleItem"):
                context.finding(document, "external_references", _local_name(node.tag),
                                {"kind": "package", "part": part, "member_ordinal": member},
                                source_attributes=dict(node.attrib), text="".join(node.itertext()))
    for capability in WORKBOOK_CAPABILITIES:
        context.cover(document, capability, "complete", "all source workbook cells and metadata scanned")


def _odf_attr(node: ET.Element, name: str, namespace: str = TABLE_NS, default=None):
    return node.attrib.get("{%s}%s" % (namespace, name), default)


def _odf_aside(node: ET.Element) -> bool:
    """Recognize comments, drawings and phonetic guides, whose text is not the cell's own."""
    return _local_name(node.tag) in ("annotation", "ruby-text") or node.tag.startswith(DRAWING_TAG)


def _odf_text(node: ET.Element, context: InspectionContext, location: dict) -> str:
    """Preserve ODF paragraph boundaries and explicit repeated spaces, but leave out what is not the text itself."""
    return "".join(text for text, _position in _odf_runs(node, context, location)).rstrip("\n")


def _odf_runs(node: ET.Element, context: InspectionContext, location: dict) -> list[tuple[str, str]]:
    """Return the text of a node in pieces, each with the position "super", "sub" or "" that its styles give it."""
    pieces = []
    raised = context.raised if context.grid_only else None
    stack = [(node, False, "")]
    while stack:
        child, closing, outer = stack.pop()
        name = _local_name(child.tag)
        if not closing and _odf_aside(child):
            pieces.append((child.tail or "", outer))
            continue
        if closing:
            if name in ("p", "h"):
                pieces.append(("\n", ""))
            if child.tail:
                pieces.append((child.tail, outer))
            continue
        position = outer
        if raised:
            style = _odf_attr(child, "style-name", TABLE_NS if child is node else TEXT_NS)
            family = ODF_FAMILIES.get(name, "table-cell")
            position = raised.formatted(TextRun("", position=outer), None, family, style)[0].position
        if name == "s":
            count = int(_odf_attr(child, "c", TEXT_NS, "1"))
            if count < 1:
                raise ValueError("invalid ODS repeated space count")
            context.charge("decoded_bytes", count, location)
            pieces.append((" " * count, position))
        elif name == "tab":
            pieces.append(("\t", position))
        elif name == "line-break":
            pieces.append(("\n", position))
        if child.text:
            pieces.append((child.text, position))
        stack.append((child, True, outer))
        stack.extend((item, False, position) for item in reversed(child))
    return pieces


def _odf_note(cell: ET.Element, context: InspectionContext, location: dict) -> str | None:
    """Return the comment paragraphs of one cell, which are no part of its value."""
    return "\n".join(_odf_text(node, context, location) for note in _descendants(cell, "annotation")
                     for node in _descendants(note, "p")) or None


def _odf_value(cell: ET.Element, context: InspectionContext,
               location: dict) -> tuple[object, str, str | None, str | None]:
    """Read stored ODF cache types without interpreting formula source."""
    kind = _odf_attr(cell, "value-type", OFFICE_NS)
    formula = _odf_attr(cell, "formula")
    runs = _odf_runs(cell, context, location)
    text = "".join(piece for piece, _position in runs).rstrip("\n")
    raw = _odf_attr(cell, "value", OFFICE_NS)
    string_value = _odf_attr(cell, "string-value", OFFICE_NS)
    if _odf_attr(cell, "value-type", CALCEXT_NS) == "error":
        error = string_value or text or None
        return error, "error", error, error
    if string_value is None:
        string_value = text if any(next(_descendants(child, "p"), None) is not None for child in cell
                                   if not _odf_aside(child)) else None
    if kind in ("float", "percentage", "currency"):
        return _json_value(float(raw)) if raw is not None else None, "number", None, raw
    if kind == "boolean":
        value = _odf_attr(cell, "boolean-value", OFFICE_NS)
        if value is None and formula is not None:
            return None, "boolean", None, None
        if value not in ("true", "false", "1", "0"):
            raise ValueError("invalid ODS boolean value")
        return value in ("true", "1"), "boolean", None, value
    if kind in ("date", "time"):
        value = _odf_attr(cell, kind + "-value", OFFICE_NS)
        return value, kind, None, value
    if kind == "string" or string_value is not None:
        if string_value == text and any(position for _piece, position in runs):
            return tuple(runs), "string", None, string_value
        return string_value, "string", None, string_value
    if kind is not None and kind != "void":
        raise ValueError("unsupported ODS cell type: %s" % kind)
    return None, "blank", None, None if formula else ""


def _odf_rows(table: ET.Element, hidden: bool = False):
    """Visit admitted row groups iteratively, preserving source order and inherited visibility."""
    stack = [(iter(table), hidden)]
    while stack:
        children, inherited_hidden = stack[-1]
        child = next(children, None)
        if child is None:
            stack.pop()
            continue
        name = _local_name(child.tag)
        if name == "table-row":
            yield child, inherited_hidden or _odf_attr(child, "visibility", default="visible") != "visible"
        elif name in ("table-header-rows", "table-rows", "table-row-group"):
            stack.append((iter(child), inherited_hidden or _odf_attr(child, "display") == "false"))


def _odf_sheet(table: ET.Element, base: dict, ordinal: int,
               context: InspectionContext, document: str, styles: dict, *,
               names: tuple[str, ...] | None = None) -> None:
    sheet = _odf_attr(table, "name", default="[unnamed sheet]")
    row_number, last_row, last_column = 1, 0, 0
    merges = MergeIndex()
    style = styles.get(_odf_attr(table, "style-name"), {})
    context.finding(document, "hidden_structures", "sheet", _location(base, sheet, ordinal),
                    state="hidden" if style.get("display") == "false" else "visible",
                    source_attributes=dict(table.attrib))
    for row, hidden in _odf_rows(table) if names is None or sheet in names else ():
        repeat_rows = int(_odf_attr(row, "number-rows-repeated", default="1"))
        if repeat_rows < 1:
            raise ValueError("invalid ODS repeated row count")
        context.charge("records", 1, _location(base, sheet, ordinal) | {"row": row_number})
        if hidden:
            context.finding(document, "hidden_structures", "hidden-row", _location(base, sheet, ordinal),
                            row=row_number, repeated=repeat_rows, source_attributes=dict(row.attrib))
        row_cells, blank_ranges = [], []
        active = 0
        column = 1
        for cell in row:
            if _local_name(cell.tag) not in ("table-cell", "covered-table-cell"):
                continue
            repeat_columns = int(_odf_attr(cell, "number-columns-repeated", default="1"))
            if repeat_columns < 1:
                raise ValueError("invalid ODS repeated column count")
            location = _location(base, sheet, ordinal, _address(row_number, column))
            try:
                value, kind, error, raw = _odf_value(cell, context, location)
                formula, note = _odf_attr(cell, "formula"), _odf_note(cell, context, location)
                metadata = (bool(set(_attrs(cell)) - {"number-columns-repeated"}) or kind != "blank"
                            or _local_name(cell.tag) == "covered-table-cell" or _child(cell, "annotation") is not None)
                if (kind == "blank" and formula is None
                        and not {"number-columns-spanned", "number-rows-spanned"} & _attrs(cell).keys()
                        and context.blank_block(sheet, ordinal, (
                            row_number, column, row_number + repeat_rows - 1, column + repeat_columns - 1),
                            metadata and _local_name(cell.tag) == "table-cell")):
                    column += repeat_columns
                    continue
                if value is None and formula is None and not metadata:
                    blank_ranges.append((column, repeat_columns, cell))
                else:
                    row_cells.append((column, repeat_columns, cell, value, kind, error, raw, formula, note))
                    active += repeat_columns
            except ValueError as exc:
                context.problem(document, ("cells", "formulas"), str(exc), location)
            column += repeat_columns
        context.check("records", context.consumed["records"] + active * repeat_rows,
                      _location(base, sheet, ordinal) | {"row": row_number})
        for first_column, count, cell in blank_ranges:
            address = _address(row_number, first_column)
            context.finding(document, "cells", "blank-range",
                            _location(base, sheet, ordinal, address),
                            range=address + ":" + _address(row_number + repeat_rows - 1, first_column + count - 1),
                            value=None, value_type="blank", source_attributes=dict(cell.attrib))
        dimensions = {}
        for source_row in range(row_number, row_number + repeat_rows) if row_cells else ():
            for first_column, count, cell, value, kind, error, raw, formula, note in row_cells:
                # Defer validation until the first occurrence to retain preceding findings on failure.
                if cell not in dimensions:
                    width = int(_odf_attr(cell, "number-columns-spanned", default="1"))
                    height = int(_odf_attr(cell, "number-rows-spanned", default="1"))
                    if width < 1 or height < 1:
                        raise ValueError("invalid ODS cell span")
                    dimensions[cell] = width, height
                width, height = dimensions[cell]
                cache = "not_formula" if formula is None else "missing" if raw is None else "present"
                repetition = {"row": row_number, "rows": repeat_rows, "column": first_column, "columns": count}
                for source_column in range(first_column, first_column + count):
                    address = _address(source_row, source_column)
                    location = _location(base, sheet, ordinal, address)
                    if width > 1 or height > 1:
                        _add_merge(merges, address + ":" + _address(source_row + height - 1, source_column + width - 1))
                    origin, merge_range = _merge(merges, *_coordinate(address))
                    _cell_record(context, document, location, value=value, value_type=kind,
                                 formula=formula, cache=cache, error=error, merge_origin=origin,
                                 merge_range=merge_range, raw_value=raw, source_attributes=cell.attrib,
                                 source_repetition=repetition, style=cell,      # repeated cells share one comment
                                 note=note if (source_row, source_column) == (row_number, first_column) else None)
                last_row, last_column = source_row, max(last_column, first_column + count - 1)
        row_number += repeat_rows
    column = 1
    for node in table.iter():
        name = _local_name(node.tag)
        if name == "table-column":
            count = int(_odf_attr(node, "number-columns-repeated", default="1"))
            if _odf_attr(node, "visibility", default="visible") != "visible":
                context.finding(document, "hidden_structures", "hidden-column", _location(base, sheet, ordinal),
                                first_column=column, last_column=column + count - 1,
                                source_attributes=dict(node.attrib))
            column += count
    context.finding(document, "cells", "occupied-range", _location(base, sheet, ordinal),
                    occupied_range="A1:" + _address(last_row, last_column) if last_row else None)


def _inspect_ods(members: tuple, context: InspectionContext, document: str, *, prefix: str = "",
                 names: tuple[str, ...] | None = None) -> None:
    """Inspect native ODS members in one exact original directory scope; `names` limits the cell rows read."""
    roots, nodes = [], []
    selected = {prefix + "content.xml", prefix + "styles.xml"}
    content = [(ordinal, part, payload) for ordinal, part, payload in members if part == prefix + "content.xml"]
    if len(content) != 1:
        context.problem(document, WORKBOOK_CAPABILITIES, "ODS content.xml missing or ambiguous",
                        {"kind": "package", "part": prefix + "content.xml"})
    for ordinal, part, payload in members:
        if part in selected:
            root = _xml(payload, part, context, document, ordinal)
            if root is not None:
                roots.append((ordinal, part, root))
                nodes.extend(_descendants(root, "style"))
    styles = {_odf_attr(node, "name", STYLE_NS): _attrs(properties) for node in nodes
              if (properties := _child(node, "table-properties")) is not None}
    if context.grid_only and any(_odf_attr(properties, "text-position", STYLE_NS, "0")[:1] not in "0"
                                 for node in nodes for properties in node):
        parts = {part: root for _ordinal, part, root in roots}
        if prefix + "content.xml" in parts:
            context.raised = OdfStyles(parts[prefix + "content.xml"], parts.get(prefix + "styles.xml"))
    found = False
    for ordinal, part, root in roots:
        for spreadsheet in _descendants(root, "spreadsheet"):
            found = True
            for sheet_ordinal, table in enumerate((node for node in spreadsheet
                                                   if _local_name(node.tag) == "table"), 1):
                try:
                    _odf_sheet(table, {"part": part, "member_ordinal": ordinal}, sheet_ordinal,
                               context, document, styles, names=names)
                except ValueError as exc:
                    context.problem(document, WORKBOOK_CAPABILITIES, str(exc),
                                    {"kind": "package", "part": part, "member_ordinal": ordinal})
        for node in root.iter():
            name = _local_name(node.tag)
            location = {"kind": "package", "part": part, "member_ordinal": ordinal}
            if name in ("named-expression", "named-range"):
                attributes = _attrs(node)
                context.finding(document, "names", name, location,
                                text=attributes.get("expression", attributes.get("cell-range-address")),
                                source_attributes=dict(node.attrib))
            if name in ("dde-link", "dde-source", "table-source", "cell-range-source"):
                context.finding(document, "external_references", name, location,
                                source_attributes=dict(node.attrib), text="".join(node.itertext()))
    if not found:
        context.problem(document, WORKBOOK_CAPABILITIES, "ODS spreadsheet body missing", {"kind": "source"})
    for capability in WORKBOOK_CAPABILITIES:
        context.cover(document, capability, "complete", "all source ODS cells and metadata scanned")


def _is_book(entry: dict) -> bool:
    return entry["kind"] == "stream" and entry["name"].casefold() in ("workbook", "book")


def _shown_book(streams: Sequence[dict]) -> dict | None:
    """Return the workbook stream of the file itself. A file for two Excel versions holds Book beside Workbook."""
    own = [entry for entry in streams if _is_book(entry) and "/" not in entry["path"]]
    return max(own, key=lambda entry: entry["name"].casefold(), default=None)


def _xls_books(streams: Sequence[dict]) -> dict[str, list[dict]]:
    """Group compound streams by workbook. An embedded one owns its storage, the file itself has the key ""."""
    owners = {""}
    for entry in streams:
        if _is_book(entry):
            storage = entry["path"].rpartition("/")[0]
            owners.add(entry["path"] if storage == "@orphan" else storage)
    groups = {owner: [] for owner in sorted(owners)}
    for entry in streams:
        owner = entry["path"]
        while owner not in groups:
            owner = owner.rpartition("/")[0]
        groups[owner].append(entry)
    return groups


def _encrypted_xls(path: Path) -> bool:
    """Tell whether an XLS workbook stream is encrypted; an unreadable file is left to calamine."""
    from brewdoc._biff import find_filepass
    from brewdoc._compound import read_compound

    try:
        data = path.read_bytes()
    except OSError:
        return False
    book = _shown_book(read_compound(data, _GridScan(), "document/000001"))
    if book is not None and book["data"] is not None:
        return find_filepass(book["data"]) is not None
    # python-calamine also opens containers that the strict reader refuses. Streams start at multiples of 64 bytes.
    start = next((match.start() for match in GLOBALS_BOF.finditer(data, 512) if match.start() % 64 == 0), None)
    offset = None if start is None else find_filepass(data, start)
    return offset is not None and FILEPASS.match(data, offset) is not None


def _inspect_xls(data: bytes, name: str, context: InspectionContext, document: str, scan_embedded) -> str | None:
    """Inspect a compound file's workbook and, as separate documents, embedded ones. Return the shown stream."""
    from brewdoc._biff import inspect_biff_stream
    from brewdoc._compound import read_compound
    from brewdoc._ole import inspect_compound_payloads
    from brewdoc._vba import inspect_vba

    documents = {}
    entries = read_compound(data, context, document)
    for storage, streams in _xls_books(entries).items():
        books = [entry for entry in streams if _is_book(entry) and entry["data"] is not None]
        parent = storage
        while parent and (parent == storage or parent not in documents):
            parent = parent.rpartition("/")[0]
        owner, source = documents.get(parent, document), name
        if storage and books:
            location, component = books[0]["location"], books[0]["component"]
            source = storage + ".xls"
            try:
                child = context.document(books[0]["data"], source, parent=owner, location=location, component=component)
            except InspectionLimit as exc:
                context.problem(owner, ("attachments",), str(exc), location)
                continue
            context.finding(owner, "attachments", "embedded-document", location,
                            component=component, artifact=books[0]["artifact"], target=source)
            context.cover(child, "inventory", "complete", "all streams of the embedded workbook inspected")
            owner = child
        elif not storage and not books:
            context.problem(document, WORKBOOK_CAPABILITIES, "CFB workbook stream missing", {"kind": "source"})
        documents[storage] = owner
        for entry in books:
            inspect_biff_stream(entry["data"], entry["name"], context, owner, streams=entries, storage=storage)
        if any(entry["name"].casefold() in ("dir", "vba", "_vba_project", "project")
               or "vba" in entry["path"].casefold().split("/") for entry in streams):
            inspect_vba(data, source, context, owner, streams=streams)
        inspect_compound_payloads(streams, source, context, owner, scan_embedded=scan_embedded)
    shown = _shown_book(entries)
    return shown and shown["name"]


def inspect_workbook(data: bytes | None, name: str, context: InspectionContext, document: str,
                     *, members=(), prefix: str = "", contiguous_source: bool = True,
                     media_type: str | None = None, scan_embedded=None) -> None:
    """Inspect source workbook structures; ODF directory scopes use native caches without file bytes."""
    suffix = ".ods" if media_type == ODS_MEDIA else PurePosixPath(name).suffix.lower()
    if data is None and contiguous_source:
        raise ValueError("contiguous workbook source bytes are missing")
    if not contiguous_source and suffix != ".ods":
        raise ValueError("member-scope workbook inspection requires ODS media type")
    if prefix and (not prefix.endswith("/") or prefix.startswith("/")
                   or any(part in ("", ".", "..") for part in prefix[:-1].split("/"))):
        raise ValueError("invalid embedded workbook directory prefix")
    start = len(context.findings)
    stream = None
    if suffix == ".xls":
        stream = _inspect_xls(data, name, context, document, scan_embedded)
    elif suffix == ".xlsb":
        from brewdoc._biff12 import inspect_biff12

        inspect_biff12(data, name, context, document, members=members)
    elif suffix in (".xlsx", ".xlsm"):
        _inspect_xlsx(tuple(members), data, context, document)
    elif suffix == ".ods":
        _inspect_ods(tuple(members), context, document, prefix=prefix)
    else:
        raise ValueError("unsupported workbook inspection suffix: %s" % suffix)
    typed = _cached_values(data, context, document) if contiguous_source else {}
    overlays = []
    for index in range(start, len(context.findings)):
        item = context.findings[index]
        if (item["document"] != document or item["kind"] != "cell"
                or item["details"].get("value_type") in ("error", "blank")):
            continue
        location = item["location"]
        if location.get("stream") != stream:         # python-calamine reads one stream of a file for two versions
            continue
        row, column = _coordinate(location["cell"])
        key = (location["sheet"], row, column)
        if key in typed:
            overlays.append((item["details"], typed[key]))
    # Each record was charged 63 bytes above its size; a larger overlay would evict the whole inventory.
    growth = sum(22 + len(json_bytes(value)) for _details, value in overlays)
    if growth > context.remaining("report_bytes") + 63 * len(context.findings):
        context.finding(document, "inventory", "typed-cache-unavailable", {"kind": "source"},
                        reason="typed values exceed the remaining report allowance")
        return
    for details, value in overlays:
        details["source_cached_value"] = details.get("value")
        details["value"] = value


def _ods_blank_width(findings: Sequence[dict], start: int, row: int, column: int) -> int:
    """Prove a complete horizontal XML repeat from consecutive original records."""
    first = findings[start]
    location, details = first["location"], first["details"]
    repeat = details.get("source_repetition")
    attrs = details.get("source_attributes")
    if (not isinstance(repeat, dict) or repeat.keys() != {"column", "columns", "row", "rows"}
            or not all(type(n) is int and n > 0 for n in repeat.values()) or not isinstance(attrs, dict)):
        return 0
    width = repeat["columns"]
    if (column != repeat["column"] or width < ODS_BLANK_MIN or start + width > len(findings)
            or column + width - 1 > MAX_COLUMN
            or not repeat["row"] <= row < repeat["row"] + repeat["rows"] <= MAX_ROW + 1):
        return 0
    style = attrs.get(f"{{{TABLE_NS}}}style-name")
    if (not isinstance(style, str) or not style.strip()
            or attrs != {f"{{{TABLE_NS}}}style-name": style, f"{{{TABLE_NS}}}number-columns-repeated": str(width)}):
        return 0
    sheet, ordinal = location.get("sheet"), location.get("sheet_ordinal")
    member = location.get("member_ordinal")
    identity = re.fullmatch(r"finding/([0-9]{6,7})", first.get("id") or "")
    if (not identity or int(identity[1]) < 1 or not isinstance(sheet, str)
            or type(ordinal) is not int or ordinal < 1 or type(member) is not int or member < 1):
        return 0
    base = {"part": "content.xml", "member_ordinal": member}
    number = int(identity[1])
    expected = {"document": first["document"], "capability": "cells", "kind": "cell",
                "component": None, "artifact": None, "text": None, "target": None,
                "details": {"value_type": "blank", "value": None, "raw_value": "",
                            "cached_value_state": "not_formula", "formula": None, "error": None,
                            "merge_origin": None, "merge_range": None,
                            "source_attributes": attrs, "source_repetition": repeat}}
    for offset in range(width):
        item = findings[start + offset]
        expected["id"] = "finding/%06d" % (number + offset)
        expected["location"] = _location(base, sheet, ordinal, _address(row, column + offset))
        if (item != expected or type(item["location"]["sheet_ordinal"]) is not int
                or type(item["location"]["member_ordinal"]) is not int
                or any(type(n) is not int for n in item["details"]["source_repetition"].values())):
            return 0
    return width


def _column_mask(left: int, width: int) -> int:
    return ((1 << width) - 1) << (left - 1)


def _ods_block_span(blocked: dict, sheet: tuple, span: str) -> None:
    """Mark overlapping column bits on at most two row subtrees per level."""
    if not isinstance(span, str):
        raise TypeError("invalid ODS range")
    first, _, last = span.partition(":")
    top, left = _coordinate(first)
    if not last:
        key = sheet, top + MAX_ROW - 1
        if key in blocked:
            blocked[key] |= 1 << (left - 1)
        return
    bottom, right = _coordinate(last)
    if top > bottom or left > right:
        raise ValueError("invalid ODS range")
    mask = _column_mask(left, right - left + 1)
    top, bottom = top + MAX_ROW - 1, bottom + MAX_ROW - 1
    while top <= bottom:
        if top % 2 and (sheet, top) in blocked:
            blocked[sheet, top] |= mask
        if not bottom % 2 and (sheet, bottom) in blocked:
            blocked[sheet, bottom] |= mask
        top, bottom = (top + 1) // 2, (bottom - 1) // 2


def _ods_blank_runs(findings: Sequence[dict], *, document: str, suffix: str) -> tuple[range, ...]:
    """Return source index ranges for unambiguous repeats in the root ODS only."""
    if suffix != ".ods":
        return ()
    candidates, spans = [], []
    seen, blocked = {}, {}
    index = 0
    try:
        while index < len(findings):
            start = index
            item = findings[index]
            index += 1
            if (item["document"] != document or item["capability"] != "cells"
                    or item["kind"] not in ("cell", "blank-range")):
                continue
            location, details = item["location"], item["details"]
            sheet = location["sheet"], location["sheet_ordinal"]
            if item["kind"] == "blank-range":
                spans.append((sheet, details["range"]))
                continue
            if details.get("merge_range"):
                spans.append((sheet, details["merge_range"]))
            width = 0
            if details.get("value_type") == "blank":
                row, column = _coordinate(location["cell"])
                width = _ods_blank_width(findings, start, row, column)
            if not width:
                spans.append((sheet, location["cell"]))
                continue
            index = start + width
            # Sparse row tree stores only paths to candidates, even for whole-sheet blank ranges.
            node = MAX_ROW + row - 1
            mask = _column_mask(column, width)
            for shift in range(node.bit_length()):
                blocked.setdefault((sheet, node >> shift), 0)
            previous = seen.get((sheet, node), 0)
            blocked[sheet, node] |= previous & mask
            seen[sheet, node] = previous | mask
            candidates.append((range(start, index), sheet, node, mask))
        if candidates:
            for sheet, span in spans:
                _ods_block_span(blocked, sheet, span)
    except (KeyError, TypeError, ValueError):
        return ()
    return tuple(run for run, sheet, node, mask in candidates
                 if not any(blocked[sheet, node >> n] & mask for n in range(node.bit_length())))


@dataclass(slots=True)
class GridSheet:
    """What the readable grid needs from one sheet. A block is (top, left, bottom, right)."""

    name: str | None
    ordinal: int
    display: str | None = None
    rows: dict[int, dict[int, object]] = field(default_factory=dict)
    blanks: list[tuple[int, int, int, int]] = field(default_factory=list)
    merges: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)
    hidden_rows: list[tuple[int, int]] = field(default_factory=list)
    hidden_columns: list[tuple[int, int]] = field(default_factory=list)
    finished: bool = False
    lost: dict[str | None, str] = field(default_factory=dict)  # reasons by address of an unread cell, None if unknown
    gap: str | None = None


def _unescape(text: str) -> str:
    """Decode the _xHHHH_ escapes of an XLSX string. Half of a surrogate pair cannot be written as UTF-8."""
    text = XLSX_ESCAPE.sub(lambda match: chr(int(match[1], 16)), text)
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _cell_text(runs: Sequence[tuple[str, str]]) -> str:
    """Write raised and lowered runs by the rule of all formats. A cell that is raised as a whole stays: without a base
    its position carries no value, and its number stays readable."""
    if any(position for _text, position in runs) and any(not position and text.strip() for text, position in runs):
        runs = [(run.text, run.position) for run in _resolved_runs(
            TextRun(text, position=position) for text, position in runs)]
    return "".join(text for text, _position in runs)


class _GridScan(InspectionContext):
    """Collect values, formats and structure of the selected sheets without report records."""

    grid_only = True

    def __init__(self, selection: tuple[str, ...] | None = None, *, escaped: bool = False):
        super().__init__(limits={"source_bytes": 2**63, "records": 4 * MAX_GRID_CELLS})
        self.selection, self.escaped = selection, escaped
        self.sheets: dict[int, GridSheet] = {}
        self.cells = 0
        self.styles, self.date1904 = (), False
        self.fonts, self.raised = {}, {}           # raised and lowered fonts and cell styles by index, or `OdfStyles`
        self.failure = self.unformatted = None

    def component(self, *args, **kwargs) -> str:
        """Leave the package inventory to the inspection report."""
        return ""

    def payload(self, *args, **kwargs) -> str:
        """Leave retained source bytes to the inspection report."""
        return ""

    def problem(self, document, capabilities, reason, location) -> None:
        """Mark a cell as lost until it is read after all, and keep the first reason that concerns a whole part."""
        record = location.get("record_type")
        if "cells" in capabilities and location.get("sheet_ordinal") is not None and (
                "cell" in location or record is None or record in CELL_RECORDS and "chart_offset" not in location):
            self.sheet(location).lost.setdefault(location.get("cell"), reason)
        if "cells" in capabilities and "cell" not in location and record is None:
            self.failure = self.failure or ": ".join(filter(None, (location.get("part"), reason)))
        super().problem(document, capabilities, reason, location)

    def cell_formats(self, load) -> None:
        """Load the format of every cell style. Damaged formats leave plain numbers and a visible notice."""
        try:
            codes, self.fonts, styles, self.date1904 = load()
            self.styles = tuple(parse_format(codes.get(item, BUILTIN.get(item, ""))) for item, _font in styles)
            self.raised = {index: self.fonts[font] for index, (_item, font) in enumerate(styles) if font in self.fonts}
        except (ValueError, LookupError, struct.error, BrewdocError) as exc:
            self.unformatted = "native number formats are unreadable: %s" % exc

    def sheet(self, location: dict) -> GridSheet:
        """Return the sheet of a source location."""
        ordinal = location["sheet_ordinal"]
        if ordinal not in self.sheets:
            self.sheets[ordinal] = GridSheet(location.get("sheet"), ordinal, location.get("display_sheet"))
        return self.sheets[ordinal]

    def _selected(self, name: str | None) -> bool:
        return self.selection is None or name is None or name in self.selection

    def cell(self, document, location, *, style=None, component=None, **fields) -> str:
        """Keep a number as its display text, a missing result as its marker and any other value as stored."""
        if location.get("sheet_ordinal") is None or not self._selected(location["sheet"]):
            return ""
        self.charge("records", 1, location)
        row, column = _coordinate(location["cell"])
        sheet = self.sheet(location)
        sheet.lost.pop(location["cell"], None)
        merge, value, kind = fields["merge_range"], fields["value"], fields["value_type"]
        if merge:
            self._keep_merge(sheet, merge)
        if fields["cached_value_state"] == "missing":
            value = MISSING_RESULT
        elif kind == "blank":
            if not merge and column not in sheet.rows.get(row, ()):
                self.blank_block(sheet.name, sheet.ordinal, (row, column, row, column), True)
            return ""
        elif value is None or value == "":
            return ""
        elif kind == "number":
            value = self._number(value, style, fields, location)
        elif kind == "time":
            value = odf_duration(value)
        elif type(value) is tuple:                 # runs; those without a font of their own have that of the cell
            value = _cell_text([(_unescape(text) if self.escaped and "_x" in text else text,
                                 self.raised.get(int(style or 0), "") if position is None else position)
                                for text, position in value])
        elif self.escaped and kind == "string" and "_x" in value:
            value = _unescape(value)
        self.cells += 1
        if self.cells > MAX_GRID_CELLS:
            self._exhaust("cells", MAX_GRID_CELLS, location)
            raise InspectionLimit("workbook grid exceeds %d cells" % MAX_GRID_CELLS)
        sheet.rows.setdefault(row, {})[column] = value
        return ""

    def _number(self, value, style, fields: dict, location: dict) -> str:
        """Show a number with the unit of its cell style or, in ODS, of its value type."""
        raw = fields.get("raw_value", value)
        if isinstance(style, ET.Element):
            return odf_number(raw, _odf_attr(style, "value-type", OFFICE_NS), _odf_attr(style, "currency", OFFICE_NS),
                              _odf_text(style, self, location))
        index = int(style or 0)
        return format_number(raw, self.styles[index] if 0 <= index < len(self.styles) else PLAIN, self.date1904)

    def _keep_merge(self, sheet: GridSheet, span: str) -> None:
        """Keep a merged range once. A reference that is no address leaves a visible notice."""
        if span not in sheet.merges:
            first, _, last = span.partition(":")
            try:
                sheet.merges[span] = *_coordinate(first), *_coordinate(last or first)
            except ValueError as exc:
                sheet.gap = "merged range is unreadable: %s" % exc

    def blank_block(self, sheet, ordinal, bounds, explicit) -> bool:
        """Keep explicit blanks as blocks and join neighbours in the same rows."""
        if explicit and ordinal is not None and self._selected(sheet):
            blanks = self.sheet({"sheet": sheet, "sheet_ordinal": ordinal}).blanks
            top, left, bottom, right = bounds
            if blanks and blanks[-1][0] == top and blanks[-1][2:] == (bottom, left - 1):
                blanks[-1] = top, blanks[-1][1], bottom, right
            else:
                blanks.append(bounds)
        return True

    def finding(self, document, capability, kind, location, **fields) -> str:
        """Keep sheet identity, merged ranges and hidden parts. Every other record is for the report."""
        ordinal = fields.get("sheet_ordinal", location.get("sheet_ordinal"))
        if ordinal is None or capability not in ("cells", "hidden_structures"):
            return ""
        sheet = self.sheet({**location, "sheet": fields.get("sheet", location.get("sheet")), "sheet_ordinal": ordinal})
        if "occupied_range" in fields:             # every ZIP reader reports it after the last cell
            sheet.finished = True
        if kind == "merge":
            self._keep_merge(sheet, fields.get("merge_range") or fields.get("range") or "")
        elif kind == "hidden-row" or kind == "row" and fields["hidden"]:
            row = location.get("row") or fields["row"]
            sheet.hidden_rows.append((row, row + fields.get("repeated", 1) - 1))
        elif kind == "hidden-column" or kind in ("column", "columns") and fields["hidden"]:
            with contextlib.suppress(KeyError, ValueError):      # the report keeps a damaged XLSX range
                first, last = ((fields["min"], fields["max"]) if "min" in fields else
                               (fields["first_column"], fields["last_column"]))
                if kind == "column":               # XLS stores letters and may count one column past the last
                    first, last = _coordinate(first + "1")[1], min(_coordinate(last + "1")[1], 256)
                sheet.hidden_columns.append((int(first), int(last)))
        return ""

    def stopped(self) -> str | None:
        """Name the reader failure or last limit that stopped the native scan."""
        if self.exhausted:
            return "native %(limit)s limit %(maximum)d reached" % self.exhausted[-1]
        return self.failure and "native reader failed: " + self.failure


def _workbook_sheets(package: zipfile.ZipFile, suffix: str, budget: _ZipBudget) -> tuple[str, list, dict]:
    """Return the workbook part, the name and relationship id of every sheet in source order, and all relationships."""
    workbook = _opc_main_part(package, budget)
    if suffix == ".xlsb":
        from brewdoc._biff12 import _wide, iter_biff12

        sheets = []
        for kind, payload, _where, _component in iter_biff12(
                _zip_member_bytes(package, workbook, budget), _GridScan(), "", {}):
            if kind == 156:
                relation, end = _wide(payload, 8, nullable=True)
                sheets.append((_wide(payload, end)[0], relation))
    else:
        nodes = _descendants(_xml_part(package, workbook, budget), "sheet")
        sheets = [(attributes.get("name"), attributes.get("id")) for attributes in map(_attrs, nodes)]
    return workbook, sheets, _relationships(package, _relationship_part(workbook), budget)


def _grid_parts(package: zipfile.ZipFile, suffix: str, sheets: tuple[str, ...] | None) -> dict[str, str]:
    """Map archive names to the parts that hold the selected cells, their strings and formats."""
    if suffix == ".ods":
        return {"content.xml": "content.xml", "styles.xml": "styles.xml"}
    workbook, entries, relations = _workbook_sheets(package, suffix, _ZipBudget())
    names = {relation: name for name, relation in entries}
    if sheets is None or not set(sheets) <= set(names.values()):   # a generated name selects no known part
        sheets = tuple(names.values())
    parts = ["[Content_Types].xml", "_rels/.rels", workbook, _relationship_part(workbook)]
    parts += [_resolve_ooxml_part(workbook, item.attrib.get("Target", "")) for key, item in relations.items()
              if item.attrib.get("TargetMode") != "External" and (
                  names.get(key) in sheets if key in names else
                  item.attrib.get("Type", "").endswith(("/sharedStrings", "/styles")))]
    # Part names match in any letter case and with either separator, but an exact name wins.
    spelled = {part.replace("\\", "/").lower(): part for part in parts}
    stored = set(package.namelist())
    found = {name: spelled.get(name.replace("\\", "/").lower()) for name in stored}
    return {name: part for name, part in found.items() if part and (name == part or part not in stored)}


def _scan_grid(path: Path, sheets: tuple[str, ...] | None = None) -> _GridScan:
    """Read the grid of the selected sheets from the source, independently of the inspection report."""
    suffix = path.suffix.lower()
    scan, location = _GridScan(sheets, escaped=suffix in (".xlsm", ".xlsx")), {"kind": "source"}
    document = scan.document(b"", path.name, parent=None, location=location)
    try:
        if suffix == ".xls":
            from brewdoc._biff import inspect_biff_stream
            from brewdoc._compound import read_compound

            book = _shown_book(read_compound(path.read_bytes(), scan, document))
            if book is not None and book["data"] is not None:
                inspect_biff_stream(book["data"], book["name"], scan, document)
            return scan
        members = []
        with zipfile.ZipFile(path) as package:
            try:
                parts = _grid_parts(package, suffix, sheets)
            except (BrewdocError, ValueError, struct.error) as exc:
                parts, scan.failure = None, str(exc)       # every part is read, and this stays the first cause
            for ordinal, info in enumerate(package.infolist(), 1):
                part = info.filename if parts is None else parts.get(info.filename)
                if part is None or not part.endswith((".xml", ".rels", ".bin")):
                    continue
                try:
                    payload = _zip_member_bytes(package, info, scan.zip_budget)
                except (BrewdocError, zipfile.BadZipFile, RuntimeError, OSError, EOFError, zlib.error) as exc:
                    payload = None
                    scan.failure = scan.failure or "%s: %s" % (part, exc)
                members.append((ordinal, part, payload))
        if suffix == ".xlsb":
            from brewdoc._biff12 import inspect_biff12

            inspect_biff12(b"", path.name, scan, document, members=members)
        elif suffix == ".ods":
            _inspect_ods(tuple(members), scan, document, names=sheets)
        else:
            _inspect_xlsx(tuple(members), b"", scan, document)
    except InspectionLimit:
        pass                                      # `exhausted` already names the limit
    except Exception as exc:                      # the report path also records a reader failure and goes on
        scan.failure = "%s: %s" % (type(exc).__name__, exc)
    return scan
