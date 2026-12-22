"""Workbook adapter: cached sheet values, sheet selection, OOXML formulas and VBA projects."""

from __future__ import annotations

import contextlib
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from itertools import chain
from pathlib import Path

from python_calamine import CalamineWorkbook

from brewdoc._inspection_workbook import (MAX_GRID_CELLS, ODS_BLANK_MIN, OUTSIDE_ROW, _address, _calamine_panic_types,
                                         _calamine_points, _cell_marker, _coordinate, _encrypted_xls,
                                         _ods_blank_runs, _scan_grid, _workbook_cell_findings, _xlsx_formulas,
                                         column_letters)
from brewdoc.common import (CAPABILITY_FIELDS, ArtifactRef, BrewdocError, Rendered, Route,
                            _ZipBudget, _assemble, _check_zip_members, _local_name, _opc_main_part,
                            _relationship_elements, _relationship_part, _relationships,
                            _resolve_ooxml_part,
                            _unit_anchor, _unit_key, _xml_part, _zip_member_bytes, cell_text,
                            new_tally, reading, sanitise)

FORMULA_SCHEMA = "brewdoc.formulas/1"
FORMULA_SUFFIXES = (".xlsm", ".xlsx")
VBA_SUFFIXES = (".xlsb", ".xlsm")
# Larger ranges omit empty rows and columns from the table; no value depends on this.
MAX_DENSE_CELLS = 100_000
STORED_NUMBERS = "Stored numbers shown; date formats were not applied."
UNMARKED_FACTS = ("All stored values are shown, but formula errors, missing cached results, merged ranges and explicit "
                  "blanks may be unmarked and appear empty or as 0: %s.")
UNREAD = "native reader could not fully read this sheet"

VBA_PROJECT_KEY = "vba/project/000001"
VBA_RELATIONSHIP_TYPE = "http://schemas.microsoft.com/office/2006/relationships/vbaProject"
# The two project fixtures top out at 17,920 bytes; 16 MiB is the passive-read boundary.
MAX_VBA_PROJECT_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class CellFormula:
    """A passive OOXML formula attached to one source cell."""

    sheet: str
    cell: str
    formula: str
    attributes: tuple[tuple[str, str], ...]

    def to_dict(self) -> dict:
        """Return a JSON-ready formula without changing its source text."""
        return {"attributes": dict(self.attributes), "cell": self.cell,
                "formula": self.formula, "sheet": self.sheet}


@dataclass(frozen=True, slots=True)
class FormulaArtifact:
    """All recoverable formulas from one source worksheet."""

    key: str
    source_name: str
    source_sha256: str
    source_ordinal: int
    sheet: str
    formulas: tuple[CellFormula, ...]


def _sheet_cell_text(cell, tally: dict) -> str:
    """Keep exposed datetime precision and Unicode with the named text cleanup."""
    text = cell.isoformat() if isinstance(cell, datetime) else cell_text(cell, preserve_unicode=True)
    return sanitise(text, tally, preserve_unicode=True)


def _sheet_grid(rows, tally: dict) -> list[list[str]]:
    """Trim trailing empty columns of nonempty grids; preserve leading/interior blanks and ragged rows.
    Sanitise every input cell into the shared tally, including cells later trimmed."""
    grid = [[_sheet_cell_text(cell, tally) for cell in row] for row in rows]
    width = max((index + 1 for row in grid for index, cell in enumerate(row) if cell), default=0)
    return [row[:width] for row in grid] if width else []


def _blank_tail(cut: int, ends: list[tuple[int, int]]) -> tuple[int, list[str]]:
    """Keep short tails visible across every row, then describe longer ones in source order."""
    for end in sorted({column for _, column in ends}):
        if end - cut + 1 >= ODS_BLANK_MIN:
            break
        cut = max(cut, end)
    return cut, [
        "Explicit blanks: %s:%s (%d cells, first shown)." % (
            _address(row, cut), _address(row, end), end - cut + 1)
        for row, end in ends if end > cut
    ]


def _span(points) -> int:
    """Count the cells of the rectangle that contains every given point."""
    rows, columns = [row for row, _column in points], [column for _row, column in points]
    return (max(rows) - min(rows) + 1) * (max(columns) - min(columns) + 1) if points else 0


def _addressed_grid(sheet, records: list[dict], points: Iterator[tuple[int, int]], tally: dict,
                    runs: tuple[range, ...], stored: dict, markers: dict
                    ) -> tuple[list[list[str]], str | None, bool, bool, list[str]]:
    """Add generated axes and literal source addresses without expanding distant empty areas."""
    values = {}
    merge_bounds = []
    numbers = set()
    top, left, bottom, right = 0, 0, -1, -1
    if sheet is not None and sheet.start is not None:
        (top, left), (bottom, right) = sheet.start, sheet.end

    def keep_stored(point: tuple[int, int], value) -> None:
        """Fill a cell outside calamine's range; inside it, a cell calamine read as empty stays empty."""
        if point not in values:
            inside = top < point[0] <= bottom + 1 and left < point[1] <= right + 1
            values[point] = "" if inside else _sheet_cell_text(value, tally)
            if type(value) in (int, float) and not inside:
                numbers.add(point)         # a stored number carries no date format

    if sheet is not None:
        for row, cells in enumerate(sheet.to_python(), top + 1):
            for column, value in enumerate(cells, left + 1):
                if value not in (None, ""):
                    values[(row, column)] = _sheet_cell_text(value, tally)
    for point, value in stored.items():
        keep_stored(point, value)
    values.update(markers)
    numbers.difference_update(markers)
    cut = max((column for _, column in values), default=0) if runs else 0
    starts = {run.start: run for run in runs}
    ends = []
    stop = 0
    for index, record in enumerate(records):
        if record["kind"] != "cell":
            continue
        details = record["details"]
        point = next(points)
        if runs and index >= stop:
            row, column = point
            cut = max(cut, column)
            run = starts.get(index)
            if run and not any((row, c) in values for c in range(column, column + len(run))):
                ends.append((row, column + len(run) - 1))
                stop = run.stop
        if details.get("merge_range"):
            merge_bounds.extend(_coordinate(address) for address in details["merge_range"].split(":"))
        marker = _cell_marker(details)
        if marker is None:
            keep_stored(point, details.get("value"))
        else:
            values[point] = marker
            numbers.discard(point)
    if not values:
        return [], None, False, False, []
    row_indices, columns = set(), set()
    for row, column in chain(values, merge_bounds):
        row_indices.add(row)
        columns.add(column)
    row_numbers = sorted(row_indices)
    first_row, last_row = row_numbers[0], row_numbers[-1]
    first_column, last_column = min(columns), max(columns)
    occupied = "%s:%s" % (_address(first_row, first_column), _address(last_row, last_column))
    sparse = (last_row - first_row + 1) * (last_column - first_column + 1) > MAX_DENSE_CELLS
    notes = []
    if ends:
        for _, column in merge_bounds:
            cut = max(cut, column)
        cut, notes = _blank_tail(cut, ends)
    else:
        cut = last_column
    if sparse:
        column_numbers = sorted(column for column in columns if column <= cut)
        sparse = (len(row_numbers), len(column_numbers)) != (last_row - first_row + 1, cut - first_column + 1)
    else:
        row_numbers = range(first_row, last_row + 1)
        column_numbers = range(first_column, cut + 1)
    # One line per cell is shorter than a large table that is mostly empty.
    if len(row_numbers) * len(column_numbers) > max(MAX_DENSE_CELLS, 4 * len(values)):
        return ([["Row", "Column", "Cell"], *[
            [str(row), column_letters(column), "%s: %s" % (_address(row, column), values[row, column])]
            for row, column in sorted(point for point in values if point[1] <= cut)]],
                occupied, True, bool(numbers), notes)
    grid = [["Row", *(column_letters(column) for column in column_numbers)]]
    for row in row_numbers:
        cells = [str(row)]
        for column in column_numbers:
            point = (row, column)
            cells.append("%s: %s" % (_address(row, column), values[point])
                         if point in values else "")
        grid.append(cells)
    return grid, occupied, sparse, bool(numbers), notes


def _sheet_selection(sheets) -> tuple | None:
    """Freeze a public sheet selection once; None keeps every sheet."""
    if sheets is None:
        return None
    if isinstance(sheets, (str, bytes)) or not isinstance(sheets, Iterable):
        raise BrewdocError("sheet selection must be a sequence of names")
    return tuple(sheets)


def _select_sheets(available, sheets) -> tuple[tuple[int, str], ...]:
    """Validate a selection and retain each sheet's one-based source ordinal."""
    available = tuple(available)
    if sheets is None:
        requested = available
    else:
        requested = sheets
        if not requested:
            raise BrewdocError("sheet selection is empty")
        if any(not isinstance(name, str) for name in requested):
            raise BrewdocError("sheet selection names must be strings")
        seen = set()
        for name in requested:
            if name in seen:
                raise BrewdocError("duplicate sheet selection: %s" % name)
            seen.add(name)
        unknown = [name for name in requested if name not in available]
        if unknown:
            raise BrewdocError("unknown sheet selection: %s; available sheets: %s"
                               % (", ".join(unknown), ", ".join(available)))
    ordinals = {name: index for index, name in enumerate(available, 1)}
    return tuple((ordinals[name], name) for name in requested)


def _complete_cells(report: dict | None) -> bool:
    """Accept report cells only when no limit or reader failure could have cut them."""
    return (report is not None and not report["limits"]["exhausted"]
            and any(row["document"] == report["documents"][0]["id"] and row["capability"] == "cells"
                    and row["status"] == "complete" for row in report["coverage"]))


def _sheet_values(book, path: Path, name: str, alias: str | None, cells: list, blanks: set, scan, ordinal: int):
    """Load calamine values, or refuse a sheet whose cells could be lost; None means complete stored values."""
    limit = None if scan is None or ordinal in scan.finished else scan.stopped()
    suffix = path.suffix.lower()
    if scan is not None and ordinal in scan.unplaced:
        raise BrewdocError("sheet '%s' cannot be rendered completely: %s" % (name, OUTSIDE_ROW))
    # Every ZIP reader marks a sheet as finished, the XLS reader only as found.
    # A native error can end one early or skip a cell without any limit.
    early = scan is not None and ordinal not in (scan.declared if suffix == ".xls" else scan.finished)
    unread = early or scan is not None and ordinal in scan.lost
    gap = limit or (UNREAD if early or unread and suffix != ".xls" else None)
    lost, exact = bool(limit or unread), ()
    if alias is not None:
        try:
            if suffix in (".ods", ".xls"):
                allocated = [point for point in cells if point not in blanks]
            elif lost or scan is not None and None in scan.lost or _span(cells) > MAX_GRID_CELLS:
                allocated = exact = _calamine_points(path, alias)
                lost = not allocated.issubset(cells)
            else:
                allocated = cells
        except BrewdocError as exc:
            raise BrewdocError("sheet '%s' cannot be rendered completely: %s" % (name, exc)) from exc
        if _span(allocated) <= MAX_GRID_CELLS:
            sheet = book.get_sheet_by_name(alias)
            edges = [] if sheet.start is None else [(row + 1, column + 1) for row, column in (sheet.start, sheet.end)]
            if _span([*exact, *edges]) != _span(edges):
                raise BrewdocError("sheet '%s' cannot be rendered completely: "
                                   "python-calamine stopped before its last stored cell" % name)
            if _span(edges) <= MAX_GRID_CELLS:
                return sheet, gap
            lost = True                          # calamine found distant cells that the native scan did not
    if lost:
        raise BrewdocError("sheet '%s' cannot be rendered completely: %s" % (
            name, limit or "unreadable cells in a range above %d cells" % MAX_GRID_CELLS))
    return None, gap


@contextlib.contextmanager
def _workbook(path: Path):
    """Open a workbook with calamine; its own error types become one BrewdocError."""
    with reading(path, "spreadsheet"):
        if path.suffix.lower() == ".xls" and _encrypted_xls(path):
            raise ValueError("Workbook is password protected")     # calamine decodes XOR bytes as text
        try:
            with CalamineWorkbook.from_path(str(path)) as book:
                yield book
        except _calamine_panic_types() as exc:
            raise BrewdocError("spreadsheet unreadable: %s: %s: %s" % (path, type(exc).__name__, exc)) from exc


def _render_book(path: Path, sheets, *, _zip_budget: _ZipBudget | None = None,
                 _inspection_report: dict | None = None) -> Rendered:
    """Render addressed selected values while inspection retains the complete source workbook."""
    budget = _ZipBudget() if _zip_budget is None else _zip_budget
    tally = new_tally()
    suffix = path.suffix.lower()
    with _workbook(path) as book:
        book_names = tuple(book.sheet_names)
        if sheets is not None:
            _select_sheets(sheets, sheets)
        scan = None if _complete_cells(_inspection_report) else _scan_grid(path, sheets)
        findings = _workbook_cell_findings(_inspection_report) if scan is None else scan.findings
        source_locations = {}
        native_ordinals = {}
        by_sheet = defaultdict(list)
        for item in findings:
            location = item["location"]
            ordinal = location.get("sheet_ordinal")
            if ordinal is None:
                if item["details"].get("sheet_ordinal"):   # XLSB counts VBA modules that calamine leaves out
                    native_ordinals[item["details"]["sheet"]] = item["details"]["sheet_ordinal"]
                continue
            by_sheet[location.get("sheet"), ordinal].append(item)
            if item["kind"] in ("sheet", "sheet-declaration"):
                source_locations[ordinal] = location
        stored_names = {location["sheet"] for location in source_locations.values() if location["sheet"] is not None}
        source_ordinals, original_names, aliases = {}, {}, {}
        for ordinal, location in sorted(source_locations.items()):
            original = location["sheet"]
            alias = original if original in book_names else None
            if original is None and ordinal <= len(book_names) and book_names[ordinal - 1] not in stored_names:
                alias = book_names[ordinal - 1]
            display = (original if original is not None else alias or location.get("display_sheet")
                       or "[unnamed source sheet %d]" % ordinal)
            source_ordinals[display], original_names[display], aliases[display] = ordinal, original, alias
        available = tuple(sorted(source_ordinals, key=source_ordinals.get))
        available += tuple(name for name in book_names
                           if name not in source_ordinals and name not in aliases.values())
        selected = _select_sheets(available, sheets)
        source_units = max(len(available), max(source_ordinals.values(), default=0))
        units = []
        for ordinal, name in selected:
            ordinal = source_ordinals.get(name, ordinal)
            original = original_names.get(name, name)
            native = original, native_ordinals.get(original, ordinal)
            records = by_sheet[native]
            points = [_coordinate(item["location"]["cell"]) for item in records if item["kind"] == "cell"]
            stored = {} if scan is None else scan.stored[native]
            markers = {} if scan is None else scan.markers[native]
            details = (item["details"] for item in records if item["kind"] == "cell")
            blanks = {point for point, item in zip(points, details) if _cell_marker(item) == "[blank]"}
            blanks.update(point for point, text in markers.items() if text == "[blank]")
            alias = aliases.get(name, name)
            sheet, gap = _sheet_values(book, path, name, alias if alias in book_names else None,
                                       [*points, *stored, *markers], blanks, scan, native[1])
            runs = ()
            if records and suffix == ".ods":
                root = records[0]["document"]
                runs = _ods_blank_runs(records, document=root, suffix=suffix)
            rows, occupied, sparse, numbers, notes = _addressed_grid(
                sheet, records, iter(points), tally, runs, stored, markers)
            blocks = []
            if original is None:
                blocks.append(("text", ["Source sheet name: not stored. The heading is a generated display label."]))
            if gap:
                blocks.append(("text", [UNMARKED_FACTS % gap]))
            if rows:
                tally["tables"] += 1
                blocks.append(("text", ["Source range: " + occupied]))
                if sparse:
                    blocks.append(("text", ["Empty row and column gaps are omitted; source addresses are preserved."]))
                if numbers and suffix != ".ods":         # ODS stores dates as text, never as serial numbers
                    blocks.append(("text", [STORED_NUMBERS]))
                blocks.append(("table", rows))
                blocks.extend(("text", [note]) for note in notes)
            units.append((ordinal, name, blocks))
    artifacts = _book_artifacts(path, sheets, budget)
    return _assemble(path, ROUTE.name, ROUTE.unit_kind, source_units, units, tally,
                     not_carried=ROUTE.not_carried, artifacts=artifacts,
                     capabilities=_book_capabilities(suffix, artifacts),
                     preserve_unicode=True)


ROUTE = Route("sheet", "sheet", (".ods", ".xls", ".xlsb", ".xlsm", ".xlsx"), _render_book,
              ("cell formulas in Markdown content - only cached values are rendered",
               "formatting, colours, comments and data validation",
               "charts and embedded images",
               "readable VBA source modules"))


def render_book(path, *, sheets=None) -> tuple[str, dict]:
    """Render cached values for selected sheets with full-source ordinal navigation."""
    return _render_book(Path(path), _sheet_selection(sheets))[:2]


def _book_capabilities(suffix: str, artifacts: tuple[ArtifactRef, ...]) -> tuple:
    """Workbook formula and VBA rows; a reader the format lacks reports an unknown count."""
    unknown = ("unavailable", "unknown")
    formulas = sum(item.count for item in artifacts if item.kind == "formula")
    projects = sum(item.kind == "vba-project" for item in artifacts)
    values = ("available", str(formulas)) if suffix in FORMULA_SUFFIXES else unknown
    values += ("available", str(projects)) if suffix in VBA_SUFFIXES else unknown
    return tuple(zip(CAPABILITY_FIELDS, values + unknown))


def _sheet_relation_id(element: ET.Element, name: str) -> str:
    for key, value in element.attrib.items():
        if _local_name(key) == "id":
            return value
    raise BrewdocError("worksheet relationship is missing for sheet %s" % name)


def _sheet_formulas(root: ET.Element, sheet: str) -> Iterator[tuple[str, ET.Element]]:
    """Yield formulas with addresses, or refuse one whose address nothing states."""
    for address, formula in _xlsx_formulas(root):
        if address is None:
            raise BrewdocError("sheet '%s' has a formula outside a row and without an address" % sheet)
        yield address, formula


def _formula_cells(root: ET.Element, sheet: str) -> tuple[CellFormula, ...]:
    """Read formula elements, including empty shared followers."""
    return tuple(CellFormula(sheet, address, "".join(formula.itertext()),
                             tuple(sorted(formula.attrib.items())))
                 for address, formula in _sheet_formulas(root, sheet))


def _read_formula_artifacts(path: Path, sheets, references=False,
                            _zip_budget: _ZipBudget | None = None) -> tuple:
    """Read full artifacts or count-only `ArtifactRef`s with stable source ordinals."""
    suffix = path.suffix.lower()
    if suffix not in FORMULA_SUFFIXES:
        raise BrewdocError("formula artifacts unavailable for '%s'; supported suffixes: %s"
                           % (suffix, " ".join(FORMULA_SUFFIXES)))
    budget = _ZipBudget() if _zip_budget is None else _zip_budget
    with reading(path, "formula artifact"):
        digest = None if references else hashlib.sha256(path.read_bytes()).hexdigest()
        with zipfile.ZipFile(path) as package:
            _check_zip_members(package, budget)
            workbook_part = _opc_main_part(package, budget)
            workbook = _xml_part(package, workbook_part, budget)
            entries = []
            for ordinal, element in enumerate(
                    (node for node in workbook.iter() if _local_name(node.tag) == "sheet"), 1):
                name = element.attrib.get("name")
                if name is None:
                    raise BrewdocError("OOXML worksheet name is missing")
                entries.append((ordinal, name, _sheet_relation_id(element, name)))
            selected = _select_sheets((name for _ordinal, name, _relation in entries), sheets)
            by_name = {name: (ordinal, relation) for ordinal, name, relation in entries}
            relationships = _relationships(package, _relationship_part(workbook_part), budget)
            artifacts = []
            for _selected_ordinal, name in selected:
                ordinal, relation_id = by_name[name]
                relationship = relationships.get(relation_id)
                if relationship is None:
                    raise BrewdocError("worksheet relationship %s is missing for sheet %s"
                                       % (relation_id, name))
                if not relationship.attrib.get("Type", "").endswith("/worksheet"):
                    continue
                if relationship.attrib.get("TargetMode") == "External":
                    raise BrewdocError("worksheet relationship is external for sheet %s" % name)
                target = _resolve_ooxml_part(
                    workbook_part, relationship.attrib.get("Target", ""))
                root = _xml_part(package, target, budget)
                key = "formula/sheet/%06d" % ordinal
                if references:
                    count = sum(1 for _formula in _sheet_formulas(root, name))
                    if count:
                        artifacts.append(ArtifactRef(
                            key, "formula", "available", count,
                            "#" + _unit_anchor(_unit_key("sheet", ordinal)), "application/json"))
                else:
                    formulas = _formula_cells(root, name)
                    if formulas:
                        artifacts.append(FormulaArtifact(
                            key, path.name, digest, ordinal, name, formulas))
            return tuple(artifacts)


def read_formulas(path, *, sheets=None) -> tuple[FormulaArtifact, ...]:
    """Read formula-bearing OOXML sheets as immutable keyed artifacts."""
    return _read_formula_artifacts(Path(path), _sheet_selection(sheets))


def _vba_relationship(package: zipfile.ZipFile, workbook_part: str,
                      _zip_budget: _ZipBudget) -> str | None:
    """Return the package part of the single internal VBA relationship, or None."""
    relationships = tuple(
        relationship for relationship in _relationship_elements(
            package, _relationship_part(workbook_part), _zip_budget)
        if relationship.attrib.get("Type") == VBA_RELATIONSHIP_TYPE
    )
    if len(relationships) > 1:
        raise BrewdocError("multiple VBA project relationships")
    if not relationships:
        return None
    relationship = relationships[0]
    if relationship.attrib.get("TargetMode") == "External":
        raise BrewdocError("VBA project relationship is external")
    return _resolve_ooxml_part(workbook_part, relationship.attrib.get("Target", ""))


def _vba_member(package: zipfile.ZipFile, package_part: str,
                 _zip_budget: _ZipBudget | None = None) -> bytes:
    """Read exact project bytes within the VBA and operation bounds."""
    budget = _ZipBudget() if _zip_budget is None else _zip_budget
    _check_zip_members(package, budget)
    matches = tuple(info for info in package.infolist() if info.filename == package_part)
    if not matches:
        raise BrewdocError("OOXML part is missing: %s" % package_part)
    if len(matches) > 1:
        raise BrewdocError("OOXML part occurs more than once: %s" % package_part)
    info = matches[0]
    if info.flag_bits & 1:
        raise BrewdocError("VBA project part is encrypted: %s" % package_part)
    return _zip_member_bytes(
        package, info, budget, max_bytes=MAX_VBA_PROJECT_BYTES,
        limit_error="VBA project part exceeds %d bytes: %s" % (MAX_VBA_PROJECT_BYTES, package_part))


def _vba_project(path: Path, _zip_budget: _ZipBudget | None = None) -> bytes | None:
    """Read the related opaque VBA project as exact bytes without parsing its streams."""
    budget = _ZipBudget() if _zip_budget is None else _zip_budget
    with reading(path, "VBA artifact"), zipfile.ZipFile(path) as package:
        _check_zip_members(package, budget)
        package_part = _vba_relationship(package, _opc_main_part(package, budget), budget)
        return None if package_part is None else _vba_member(package, package_part, budget)


def _workbook_suffix(path: Path) -> str:
    """Return a workbook suffix or refuse the artifact capability before any read."""
    suffix = path.suffix.lower()
    if suffix not in ROUTE.suffixes:
        raise BrewdocError("workbook artifacts unavailable for '%s'" % suffix)
    return suffix


def _book_artifacts(path: Path, sheets, _zip_budget: _ZipBudget) -> tuple[ArtifactRef, ...]:
    """Inventory selected formula sheets and the workbook-level VBA project; None selects all."""
    suffix = _workbook_suffix(path)
    artifacts = (_read_formula_artifacts(path, sheets, references=True, _zip_budget=_zip_budget)
                 if suffix in FORMULA_SUFFIXES else ())
    project = _vba_project(path, _zip_budget) if suffix in VBA_SUFFIXES else None
    if project is None:
        return artifacts
    return artifacts + (ArtifactRef(
        VBA_PROJECT_KEY, "vba-project", "available", 1, "#brewdoc-metadata",
        "application/vnd.ms-office.vbaProject", len(project), hashlib.sha256(project).hexdigest()),)


def _list_book_artifacts(path: Path, sheets, _zip_budget: _ZipBudget) -> tuple[ArtifactRef, ...]:
    """Validate native sheet selection and inventory within the caller's budget."""
    _workbook_suffix(path)
    sheets = _sheet_selection(sheets)
    with _workbook(path) as book:
        _select_sheets(book.sheet_names, sheets)      # the value reader validates every format
    return _book_artifacts(path, sheets, _zip_budget)


def list_book_artifacts(path, *, sheets=None) -> tuple[ArtifactRef, ...]:
    """List selected formula sheets and the workbook-level opaque VBA project."""
    return _list_book_artifacts(Path(path), sheets, _ZipBudget())


def _formula_json(path: Path, artifact: FormulaArtifact) -> bytes:
    """Serialize one formula-bearing sheet as versioned deterministic ASCII JSON."""
    payload = {
        "formulas": [formula.to_dict() for formula in artifact.formulas],
        "schema": FORMULA_SCHEMA,
        "sheet": {"key": _unit_key("sheet", artifact.source_ordinal),
                  "name": artifact.sheet, "ordinal": artifact.source_ordinal},
        "source": {"bytes": path.stat().st_size, "name": path.name,
                   "sha256": artifact.source_sha256, "suffix": path.suffix.lower()},
    }
    return (json.dumps(payload, ensure_ascii=True, sort_keys=True) + "\n").encode("ascii")


def _artifact_payloads(path: Path, sheets, references: tuple[ArtifactRef, ...],
                       keys: tuple[str, ...], _zip_budget: _ZipBudget | None = None) -> tuple[bytes, ...]:
    """Serialize listed artifacts by key: formula JSON or exact VBA project bytes."""
    budget = _ZipBudget() if _zip_budget is None else _zip_budget
    kinds = [next((item.kind for item in references if item.key == key), None) for key in keys]
    formulas = ({item.key: item for item in _read_formula_artifacts(path, sheets, _zip_budget=budget)}
                if "formula" in kinds else {})
    payloads = []
    for key, kind in zip(keys, kinds):
        payload = (_formula_json(path, formulas[key]) if kind == "formula" and key in formulas
                   else _vba_project(path, budget) if kind == "vba-project" else None)
        if payload is None:
            raise BrewdocError("workbook artifact not found: %s" % key)
        payloads.append(payload)
    return tuple(payloads)


def read_book_artifact(path, key: str, *, sheets=None) -> bytes:
    """Return deterministic formula JSON or exact opaque VBA project bytes by key."""
    path = Path(path)
    sheets = _sheet_selection(sheets)
    budget = _ZipBudget()
    return _artifact_payloads(path, sheets, _list_book_artifacts(path, sheets, budget), (key,), budget)[0]
