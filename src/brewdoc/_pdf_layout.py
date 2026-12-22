"""PDF page layout: each region routed by its own ruling, via pdfplumber."""

from __future__ import annotations

import re
import statistics
import unicodedata
from collections import Counter
from copy import copy
from itertools import groupby, pairwise

from pdfminer.encodingdb import name2unicode
from pdfminer.layout import LTChar
from pdfminer.pdfinterp import PDFPageInterpreter
from pdfminer.pdftypes import PDFStream, dict_value, list_value, resolve1, stream_value
from pdfminer.psparser import KWD, LIT, PSException, PSLiteral
from pdfminer.utils import apply_matrix_pt, get_bound
from pdfplumber.page import PDFPageAggregatorWithMarkedContent
from pdfplumber.utils import extract_text, extract_words, get_bbox_overlap, resolve_and_decode
from pdfplumber.utils.exceptions import PdfminerException

from brewdoc._inspection_common import InspectionContext, InspectionLimit
from brewdoc._pdf_content import ContentError, iter_content
from brewdoc._pdf_fonts import PDF_FONT_GLYPHS, type1_encoding
from brewdoc._pdf_forms import add_form_values
from brewdoc._pdf_lines import (MARGIN_BAND, SUBSCRIPT, WIDE_GAP, WORD_GAP, _baseline_lines, _clean, _gaps, _line_chars, _lines, _runs, _split_runs,
                                _tabular_run, _text_lines, is_tabular, space_unit)
from brewdoc._pdf_tables import SNAP as RULE_SNAP
from brewdoc._pdf_tables import AMOUNT, YEAR, Component, Resolved, _bold, _continues, _cuts_number, components, paired_component, resolve
from brewdoc.common import CID_RE, head_key

# Layout thresholds, measured on real documents.
HIST_BINS = 60           # char x-histogram resolution for the gutter search
GUTTER_RATIO = 0.25      # a gutter bin holds at most this share of the median column bin
GUTTER_MIN_BINS = 2      # a real gutter is several bins wide; one bin is noise
GUTTER_BAND = (0.35, 0.65)   # a gutter sits near the middle; a margin is not a gutter
GUTTER_MIN_CHARS = 40    # below this a region has no histogram worth reading
WIDE_TABLE = 0.60        # a lined table this wide means the page is a table, not two columns
BLANK_BAND = 1.6         # a vertical gap this many line-heights wide separates two regions
MIN_TABULAR_LINES = 2    # one aligned line is a heading, not a table
COLUMN_TOLERANCE = 3.0   # two column starts this close are the same column
MIN_SHARED_COLUMNS = 2   # two-column prose shares one start (the gutter); a table shares more
MIN_REGION = 4.0         # a band thinner than this holds no line
MIN_RULE_COLUMNS = 4     # a rule cut into fewer pieces is an underline, not a column grid
GRID_ROW_COLUMNS = 3     # a row filling this many columns is using the grid
GRID_ROW_SHARE = 3       # and one row in this many must, or the band is prose beside a rule
TABLE_CAPTION_RE = re.compile(r"^\s*table\s+\d+", re.I)
MATH_FONT_RE = re.compile(r"(?:CMMI|CMSY|CMEX)B?\d*|Symbol(?:MT)?")
LIST_SIGN_RE = re.compile("[o\u2022\u25cf\u25cb\u25aa\u25a0\u25e6\u2023\u2013\u2212\uf0b7*-]|\\(?(?:\\d{1,3}|[a-zA-Z]|[ivx]{1,4})[.)]")
PAGE_NUMBER_RE = re.compile(r"^(?:page\s+)?\d+(?:\s*(?:of|/)\s*\d+)?$", re.I)
REPEATS_AS_HEAD = 3      # a first/last line this many pages share is furniture, not content

TEXT_TABLE = {"vertical_strategy": "text", "horizontal_strategy": "text"}

TEX_SIGNS = (162, 163, 165, 167)         # cent, pound, yen and section, where TeX sign fonts agree with the standard
PDF_GLYPHS = {"−": "-", "α": "[alpha]", "β": "[beta]", "θ": "[theta]", "π": "[pi]",
              "ϕ": "[phi-symbol]", "σ": "[sigma]", "τ": "[tau]", "∇": "[nabla]",
              "∈": "[in]", "≻": "[succeeds]", "∑": "[sum]", "∏": "[product]",
              "∼": "~", "∗": "*", "ˆ": "^", "′": "[prime]", "·": "[middle-dot]",
              "×": "[times]", "†": "[dagger]", "‡": "[double-dagger]", "̸": "[overlay:0338]"}


def detect_gutter(chars, width: float) -> float | None:
    """The x of a two-column gutter, or None. Relative density: a running head or a figure
    caption crosses the gutter, so a zero-run test misses real ones."""
    if len(chars) < GUTTER_MIN_CHARS:
        return None
    x0 = min(c["x0"] for c in chars)
    span = max(c["x1"] for c in chars) - x0
    if span < 0.5 * width:
        return None
    histogram = [0] * HIST_BINS
    for char in chars:
        histogram[min(int((char["x0"] - x0) / span * HIST_BINS), HIST_BINS - 1)] += 1
    filled = [count for count in histogram if count]
    if not filled:
        return None
    threshold = statistics.median(filled) * GUTTER_RATIO
    index = 0
    while index < HIST_BINS:
        if histogram[index] > threshold:
            index += 1
            continue
        end = index
        while end < HIST_BINS and histogram[end] <= threshold:
            end += 1
        centre = (index + end) / 2 / HIST_BINS
        if end - index >= GUTTER_MIN_BINS and GUTTER_BAND[0] <= centre <= GUTTER_BAND[1]:
            return x0 + span * centre
        index = end
    return None


def aligned_columns(band, unit: float) -> int:
    """How many column starts the band's lines share: a table shares as many as it has columns,
    two-column prose shares exactly one (the gutter)."""
    starts, threshold = [], max(4.0, WIDE_GAP * unit)
    for line in band:
        chars = _line_chars(line)
        starts.append([b["x0"] for a, b in pairwise(chars) if b["x0"] - a["x1"] >= threshold])
    flat = sorted(x for line in starts for x in line)
    shared, cluster = 0, []
    for x in flat + [None]:
        if cluster and (x is None or x - cluster[0] > COLUMN_TOLERANCE):
            if len(cluster) * 2 >= len(band) and len(cluster) >= MIN_TABULAR_LINES:
                shared += 1
            cluster = []
        if x is not None:
            cluster.append(x)
    return shared


def _prose_gutters(band, width: float) -> list[float]:
    """Find repeated prose-column starts without treating numeric columns as page flow."""
    lines = [_line_chars(line) for line in band]
    count = sum(map(len, lines))
    if count < GUTTER_MIN_CHARS or sum(
            c.get("_source_text", c["text"]).isdigit() for line in lines for c in line) > count * 0.12:
        return []
    threshold = max(8, width * 0.015)
    gaps = [(right["x0"], left["x1"], index) for index, line in enumerate(lines)
            for left, right in pairwise(line) if right["x0"] - left["x1"] >= threshold]
    clusters = []
    for gap in sorted(gaps):
        if not clusters or gap[0] - clusters[-1][0][0] > COLUMN_TOLERANCE:
            clusters.append([])
        clusters[-1].append(gap)
    gutters = []
    for group in clusters:
        rows = {gap[2] for gap in group}
        if len(rows) < max(3, len(band) * 0.35):
            continue
        gutter = (min(gap[0] for gap in group) + max(gap[1] for gap in group)) / 2
        # A series of numeric values beside prose labels reads across each row.
        if all(next(char for char in lines[row] if char["x0"] >= gutter)["text"].isdigit()
               for row in rows):
            continue
        # A left segment that is a bare integer on every line is a line-number rail, not a column.
        if not all("".join(char["text"] for char in lines[row] if char["x1"] <= gutter).isdigit()
                   for row in rows):
            gutters.append(gutter)
    return gutters


def _crop(page, x0, top, x1, bottom, *, narrow=False):
    """Keep narrow residual strips even when too small for structure detection."""
    px0, ptop, px1, pbottom = page.bbox
    box = (max(x0, px0), max(top, ptop), min(x1, px1), min(bottom, pbottom))
    span = min(box[2] - box[0], box[3] - box[1])
    if span <= 0 or (not narrow and span < MIN_REGION):
        return None
    return page.crop(box)


def _line_crop(page, rows):
    """Crop to the glyphs of these lines alone; a script may reach beyond the first or the last line."""
    ids = {char["_source_index"] for line in rows for char in line["chars"]}
    part = page.filter(lambda obj: obj["object_type"] != "char" or obj["_source_index"] in ids or obj["text"].isspace())
    return _crop(part, min(line["x0"] for line in rows) - 1, min(line["top"] for line in rows) - 1,
                 max(line["x1"] for line in rows) + 1, max(line["bottom"] for line in rows) + 1)


def _bands(lines) -> list[list]:
    if not lines:
        return []
    pitch = statistics.median([line["bottom"] - line["top"] for line in lines]) or 1.0
    bands = [[lines[0]]]
    for previous, current in pairwise(lines):
        if current["top"] - previous["bottom"] > BLANK_BAND * pitch:
            bands.append([current])
        else:
            bands[-1].append(current)
    return bands


def _layout_block(page, band, tally: dict, *, preserve_unicode: bool = True) -> list[str]:
    crop = _line_crop(page, band)
    text = _clean((crop or page).extract_text(layout=True, **WORD_GAP) or "", tally,
                  keep_layout=True, preserve_unicode=preserve_unicode)
    rows = [row for row in text.split("\n") if row.strip()]
    return ["```", *rows, "```"] if rows else []


def _clean_rows(grid, tally: dict, *, preserve_unicode: bool) -> list[list[str]]:
    """Clean every cell and join its wrapped lines with spaces, because no source break separates them."""
    rows = [[_clean(cell or "", tally, preserve_unicode=preserve_unicode).strip().replace("\n", " ")
             for cell in row] for row in grid]
    return [[""] * len(rows[0]), *rows] if rows and not getattr(grid, "headed", False) and _is_record(rows) else rows


class Grid(list):
    """Rows of a table whose first row the page may mark as a header by weight, shading or its only inner rule."""

    headed = False


def _form(cell):
    """The shape of a value: digits as one 0, without sign, currency, brackets and note marks."""
    text = re.sub(r"[\s\u2070-\u209f\u00b2\u00b3\u00b9\u2020\u2021*]", "", cell)
    if re.fullmatch(r"[-\u2013\u2014]|N/?A", text, re.I):
        return "0"
    if not AMOUNT.fullmatch(text) or YEAR.fullmatch(text):
        return ""
    text = re.sub(r"[$\u20ac\u00a3\u00a5\u20b9]|Rs\.?|kr\.?|CHF|EUR|USD|GBP|SEK|NOK|DKK|PLN|INR", "", text, flags=re.I)
    return re.sub(r"\d[\d.,]*", "0", re.sub(r"^[-+\u2212\u2013(<>~]+|\)$", "", text))


def _is_record(rows) -> bool:
    """A labelled first row is a record when most of its other cells are amounts of the same form as the cells below."""
    fields = [(col, cell) for col, cell in enumerate(rows[0]) if col and cell.strip()]
    if not rows[0][0].strip() or not fields:
        return False
    below = [Counter(_form(row[col]) for row in rows[1:] if row[col].strip()).most_common(1) for col, _ in fields]
    amounts = sum(bool(form) and form[0][0] == _form(cell) != "" for (_, cell), form in zip(fields, below))
    return amounts * 2 >= len(fields)


def _caption_table(page, band, start: int, end: int, tally: dict, *,
                   preserve_unicode: bool = True) -> list[list] | None:
    rows = band[start:end]
    crop = _line_crop(page, rows)
    if crop is None:
        return None
    tables = crop.find_tables(TEXT_TABLE)
    if not tables or _cuts_number(sorted({x for c in tables[0].cells for x in (c[0], c[2])}), _lines(crop.chars)):
        return None
    # The text strategy lays a row edge on every baseline, so widely leaded tables gain empty rows.
    grid = [row for row in tables[0].extract() if any(cell and cell.strip() for cell in row)]
    if len(grid) < MIN_TABULAR_LINES or max((len(row) for row in grid), default=0) < 2:
        return None
    return _clean_rows(grid, tally, preserve_unicode=preserve_unicode)


def _band_blocks(page, band, flags: list[bool], tally: dict, margins: list[str],
                 columns: list[float] | None, source=None, *, preserve_unicode: bool = True) -> list[tuple]:
    """Route a band by supported table structure, updating tally and margin candidates."""
    source = source if source is not None else page
    blocks = []
    tally["text_regions"] += 1
    start, end = _tabular_run(flags)
    captioned = any(TABLE_CAPTION_RE.match(line["text"] or "") for line in band[:start])
    # The caption route needs the tabular lines in ONE run; a table with wrapped rows has them on
    # both sides of a prose line, and the rule grid reads that shape instead.
    grid = (_caption_table(source, band, start, end, tally, preserve_unicode=preserve_unicode)
            if captioned and end - start >= MIN_TABULAR_LINES and sum(flags) == end - start
            else None)

    def lines(entries):
        return _text_lines(page, entries, tally, margins, preserve_unicode=preserve_unicode)

    if grid:
        head = lines(band[:start])
        tail = lines(band[end:])
        blocks += [("text", head), ("table", grid), ("text", tail)]
        tally["tables"] += 1
    elif end - start >= MIN_TABULAR_LINES:
        ruled = _rule_table(source, band, columns) if columns else None
        if ruled:
            first, last, cells = ruled
            blocks += [("text", lines(band[:first])),
                       ("table", _clean_rows(cells, tally, preserve_unicode=preserve_unicode)),
                       ("text", lines(band[last:]))]
            tally["tables"] += 1
        else:
            blocks.append(("block", _layout_block(source, band, tally, preserve_unicode=preserve_unicode)))
    else:
        blocks.append(("text", lines(band)))
    return [block for block in blocks if block[1]]


def _column_bands(lines, width):
    """Keep a left column flowing past a blank band when its source precedes the right column."""
    groups = []
    for band in _bands(lines):
        if groups:
            above = [c for line in groups[-1] for c in line["chars"]]
            below = [c for line in band for c in line["chars"]]
            if max(c["_source_index"] for c in above) > min(c["_source_index"] for c in below):
                gutter = detect_gutter(above + below, width)
                if gutter is not None:
                    first = [c["_source_index"] for c in above if c["x1"] <= gutter]
                    left = [c["_source_index"] for c in below if c["x1"] <= gutter]
                    right = [c["_source_index"] for c in above if c["x0"] >= gutter]
                    if first and left and right and max(first) < min(left) and max(left) < min(right):
                        groups[-1].extend(band)
                        continue
        groups.append(band)
    return groups


def _prose_field(column):
    """Keep repeated numeric values with their labels even when units follow the amount."""
    numbers = sum(bool(re.match(r"(?:[A-Z]{2,3})?\W*\d", value)) for value in column)
    if numbers * 2 >= len(column):
        return False
    return sum(sum(any(c.isalpha() for c in word) for word in value.split()) >= 2 for value in column) >= 2


def _unique_gap(rows) -> tuple[float, float] | None:
    """Require one continuous gap at least a median glyph height wide."""
    chars = sorted((c for row in rows for c in row), key=lambda c: c["x0"])
    if not chars:
        return None
    height = statistics.median(c["height"] for c in chars)
    end, gap = chars[0]["x1"], None
    for char in chars:
        if char["x0"] - end >= height:
            if gap is not None:
                return None
            gap = end, char["x0"]
        end = max(end, char["x1"])
    return gap


def _inner_gutter(rows) -> float | None:
    """Verify aligned prose on baselines occupied on both sides of the gap."""
    gap = _unique_gap(rows)
    if gap is None:
        return None
    cut = sum(gap) / 2
    pairs = [([c for c in row if c["x1"] <= cut], [c for c in row if c["x0"] >= cut])
             for row in rows if row and row[0]["x1"] <= cut <= row[-1]["x0"]]
    aligned = sum(right[0]["x0"] - gap[1] <= COLUMN_TOLERANCE for _, right in pairs)
    if len(pairs) < 3 or aligned * 3 < 2 * len(pairs):
        return None
    fields = [[" ".join(w["text"] for w in extract_words(side, **WORD_GAP)) for side in pair] for pair in pairs]
    if _numeric_records(fields) >= MIN_TABULAR_LINES or not all(map(_prose_field, zip(*fields))):
        return None
    return cut


def _table_title(band, box, width):
    """A distinct centered line following all column runs belongs above the adjacent wide grid."""
    if box is None or box[2] - box[0] < WIDE_TABLE * width or len(band) < 3:
        return False
    line = band[-1]
    height = line["bottom"] - line["top"]
    ink = _line_chars(line)
    if (not ink or abs(line["x0"] + line["x1"] - box[0] - box[2]) > 2 * COLUMN_TOLERANCE
            or not 0 <= box[1] - line["bottom"] <= height
            or line["top"] - max(row["bottom"] for row in band[:-1]) < height * 0.4
            or max(_gaps(ink), default=0) >= height):
        return False
    previous = {(c["fontname"], round(c["size"], 1)) for c in _line_chars(band[-2])}
    return (all((c["fontname"], round(c["size"], 1)) not in previous for c in ink)
            and min(c["_source_index"] for c in ink) > max(
                c["_source_index"] for row in band[:-1] for c in row["chars"]))


def _column_crops(crop, rows, cuts):
    bounds = [crop.bbox[0], *cuts, crop.bbox[2]]
    top, bottom = min(line["top"] for line in rows) - 1, max(line["bottom"] for line in rows) + 1
    ids = {c["_source_index"] for line in rows for c in line["chars"]}
    for left, right in pairwise(bounds):
        part = crop.filter(lambda obj: obj["object_type"] != "char" or (
            (obj["_source_index"] in ids or obj["text"].isspace()) and left <= (obj["x0"] + obj["x1"]) / 2 < right))
        column = _crop(part, left, top, right, bottom, narrow=True)
        if column is not None and column.chars:
            yield column


def _prose_columns(crop, rows, gutters, recover):
    """Commit a second cut only if every physical glyph reaches exactly one crop."""
    if recover and len(rows) >= 3:
        ink = [_line_chars(row) for row in rows]
        left = _inner_gutter([[c for c in row if c["x1"] <= gutters[0]] for row in ink])
        right = _inner_gutter([[c for c in row if c["x0"] >= gutters[0]] for row in ink])
        cuts = sorted(x for x in (left, gutters[0], right) if x is not None)
        if len(cuts) == 2:
            parts = list(_column_crops(crop, rows, cuts))
            eligible = {c["_source_index"] for row in ink for c in row}
            owned = [c["_source_index"] for part in parts for c in part.chars if c["text"].strip()]
            if len(owned) == len(eligible) and set(owned) == eligible:
                return parts, len(cuts)
    return _column_crops(crop, rows, gutters), len(gutters)


def _charts(lines) -> list[tuple[int, int]]:
    """Line ranges of charts: numbers over one another in equal steps at equal distances, as an axis has them."""
    ticks = []
    for index, line in enumerate(lines):
        if any(c.isdigit() for c in line["text"]):
            for run in _split_runs(_line_chars(line)):
                text = "".join(c["text"] for c in run).replace("\u2212", "-")
                if re.fullmatch(r"-?\d+(?:\.\d+)?%?", text):
                    ticks.append((run[-1]["x1"], run[0]["top"], float(text.rstrip("%")), index))

    def labels(index):
        """A chart holds short labels; a line of prose beside it belongs to another column."""
        return 0 <= index < len(lines) and all(
            len(run) <= 30 or not any(c["text"].isalpha() for c in run) for run in _split_runs(_line_chars(lines[index])))

    spans, ticks = [], sorted(ticks)
    axes = [[tick] for tick in ticks[:1]]
    for a, b in pairwise(ticks):
        axes[-1].append(b) if b[0] - a[0] <= 1 else axes.append([b])
    for axis in axes:
        axis, start = sorted(axis, key=lambda tick: tick[1]), 0
        for stop in range(1, len(axis) + 1):
            step = axis[start][2] - axis[start + 1][2] if stop > start + 1 else 0
            if stop < len(axis) and (stop == start + 1 or abs(axis[stop - 1][2] - axis[stop][2] - step) < 1e-6
                                     and abs(axis[stop][1] - axis[stop - 1][1] - axis[start + 1][1] + axis[start][1]) <= 1):
                continue
            pitch = axis[start + 1][1] - axis[start][1] if stop > start + 1 else 0
            # Years and row numbers count by one and mostly downwards; an axis rises.
            if stop - start >= 4 and step > 0 and step != 1:
                first, last = axis[start][3], axis[stop - 1][3]
                while labels(last + 1) and lines[last + 1]["top"] - axis[stop - 1][1] <= 3 * pitch:
                    last += 1
                first -= labels(first - 1) and axis[start][1] - lines[first - 1]["top"] <= 1.5 * pitch
                rows = [(line["top"], left, right) for line in lines[first:last + 1] for left, right in _runs(_line_chars(line))]
                # The placed text joins rows closer than 3 pt; numbers printed over each other must not mix.
                mixed = any(0 < abs(b[0] - a[0]) <= 3 and a[1] < b[2] and b[1] < a[2] for i, a in enumerate(rows) for b in rows[i + 1:i + 20])
                if not mixed and all(map(labels, range(first, last + 1))):
                    spans.append((first, last + 1))
            start = max(start + 1, stop - 1)
    merged = []
    for first, last in sorted(spans):
        if merged and first <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(last, merged[-1][1])
        else:
            merged.append((first, last))
    return merged


def _fixed_pitch(chars) -> frozenset:
    """Fonts whose Latin letters are all equally wide, unless most of the page is set in them."""
    widths = {}
    for char in chars:
        text = char["text"]
        if len(text) == 1 and text.isascii() and text.isalpha() and char["size"]:
            widths.setdefault(char["fontname"], {}).setdefault(text, (char["x1"] - char["x0"]) / char["size"])
    fonts = {font for font, found in widths.items()
             if len(found) >= 8 and max(found.values()) - min(found.values()) <= 0.01}
    share = sum(char["fontname"] in fonts for char in chars) if fonts else 0
    return frozenset(fonts) if share < 0.8 * len(chars) else frozenset()


def _listing(band, fixed) -> list[bool]:
    """Lines of program code: fixed-pitch glyphs with line numbers or indentation, or numbered as `1:`, `2:`."""
    flags, last = [], None
    for line in band:
        number = re.match(r"(\d{1,4})(:?)(?!\S)", line["text"])
        follows = number and last is not None and int(number[1]) == last + 1
        ink = _line_chars(line)[len(number[0]) if number else 0:]
        code = 2 * sum(c["fontname"] in fixed for c in ink) > len(ink) and line["text"][0] not in "\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
        flags.append(bool(code or follows and (number[2] or number.end() == len(line["text"].rstrip()) and flags[-1])
                          or number and number[2] and int(number[1]) == 1))
        last = int(number[1]) if number and (flags[-1] or not last) else last if code else None
    out = []
    for flag, group in groupby(zip(flags, band), key=lambda item: item[0]):
        rows = [line for _, line in group]
        # Without numbers or indentation nothing of the code is lost as text.
        shaped = len(rows) > 1 and (max(row["x0"] for row in rows) - min(row["x0"] for row in rows) > 3
                                    or all(re.match(r"\d", row["text"]) for row in rows))
        out += [flag and shaped] * len(rows)
    return out


def _text_region(page, crop, tally: dict, margins: list[str],
                 columns: list[float] | None = None, split: bool = True, *,
                 preserve_unicode: bool = True, next_table=None, fixed=frozenset()) -> list[tuple]:
    """Render bands in column order while preserving the prepared crop's object exclusions."""
    # Bands first, then a gutter search inside each: a two-column half usually sits under a
    # full-width abstract or table, and a whole-page histogram sees the two mixed.
    bars = [bar for bar in crop.lines + crop.rects if 2 < bar["width"] < 60 and bar["height"] <= 1]
    lines = _baseline_lines(crop.chars, bars)
    if not lines:
        return []
    unit, blocks = space_unit(lines), []
    bands, done = [], 0
    for first, last in [*_charts(lines), (len(lines), len(lines))]:
        bands += [(False, band) for band in (_column_bands(lines[done:first], page.width) if split else _bands(lines[done:first]))]
        bands += [(True, lines[first:last])] if last > first else []
        done = last
    for chart, band in bands:
        if chart:
            # The numbers of an axis mean nothing without their place.
            tally["text_regions"] += 1
            blocks.append(("block", _layout_block(crop, band, tally, preserve_unicode=preserve_unicode)))
            continue
        # A wide unlined table's column whitespace looks like a gutter; alignment across the
        # band tells them apart.
        gutters = _prose_gutters(band, page.width) if split else []
        recover = len(gutters) == 1 and not columns and not any(TABLE_CAPTION_RE.match(row["text"]) for row in band)
        title = band[-1] if gutters and band[-1] is lines[-1] and _table_title(band, next_table, page.width) else None
        if not gutters and split and aligned_columns(band, unit) < MIN_SHARED_COLUMNS:
            chars = [char for line in band for char in line["chars"]]
            gutter = detect_gutter(chars, page.width)
            if gutter is not None and sum(line["x1"] > gutter for line in band) >= MIN_TABULAR_LINES:
                gutters = [gutter]
        code = dict(zip(map(id, band), _listing(band, fixed)))
        if gutters:
            # Line numbers and list signs stand before their text and are no column.
            left = [("".join(c["text"] for c in ink if c["x1"] <= gutters[0]), code[id(line)]) for line in band
                    if (ink := _line_chars(line)) and not any(a["x0"] < gutters[0] < b["x1"] and b["x0"] - a["x1"] <= 0.6 * a["size"]
                                                              for a, b in pairwise(ink))]
            if (any(code.values()) and 2 * sum(text.rstrip(":").isdigit() for text, listed in left if listed) > sum(code.values())
                    or any(text for text, _ in left) and all(not text or LIST_SIGN_RE.fullmatch(text) for text, _ in left)):
                gutters = gutters[1:] if not any(code.values()) else []

        def spanning(line):
            """End a column run when its proposed gutter cuts continuous text."""
            if not gutters or line is title:
                return True
            ink = _line_chars(line)
            return any(line["x0"] < x < line["x1"] and not any(
                left["x1"] <= x <= right["x0"] and right["x0"] - left["x1"] > left["size"] * 0.6
                for left, right in pairwise(ink)) for x in gutters)

        for across, entries in groupby(band, spanning):
            rows = list(entries)
            if across:
                for listed, part in groupby(rows, lambda line: code[id(line)]):
                    part = list(part)
                    if listed:
                        tally["text_regions"] += 1
                        blocks.append(("block", _layout_block(crop, part, tally, preserve_unicode=preserve_unicode)))
                        continue
                    flags = [is_tabular(line, unit) for line in part]
                    blocks += _band_blocks(page, part, flags, tally, margins, columns, crop,
                                           preserve_unicode=preserve_unicode)
                continue
            parts, splits = _prose_columns(crop, rows, gutters, recover)
            tally["columns_split"] += splits
            for column in parts:
                blocks += _text_region(page, column, tally, margins, columns, split=False,
                                       preserve_unicode=preserve_unicode, fixed=fixed)
    return blocks


def _inside(char, box):
    return (box[0] <= (char["x0"] + char["x1"]) / 2 < box[2]
            and box[1] <= (char["top"] + char["bottom"]) / 2 < box[3])


def _page_tables(page, physical=None, math_boxes=()) -> list:
    """Resolve physical claims first and use text alignment only for unclaimed records."""
    kept, claimed = [], set()
    if physical is None:
        physical = components(page)
    for table in physical:
        if not table.ambiguous:
            _logical_rows(page, table.bbox, table.xs, table)
        kept.append((table.bbox, table.eligible, table.resolved))
        claimed.update(table.eligible)
    remaining = page.filter(lambda obj: obj["object_type"] != "char" or obj["_source_index"] not in claimed)
    horizontal, paired = _horizontal_tables(remaining)
    words = remaining.extract_words(**WORD_GAP) if horizontal else []
    bounds = [table.bbox for table in physical] + [table._brewdoc_bounds for table in horizontal]
    for table in horizontal:
        # Exterior fields may extend to the next independent grid, never through it.
        left, top, right, bottom = table._brewdoc_bounds
        neighbors = [b for b in bounds if b[1] < bottom and b[3] > top]
        start = max((b[2] for b in neighbors if b[2] <= left), default=page.bbox[0])
        stop = min((b[0] for b in neighbors if b[0] >= right), default=page.bbox[2])
        local = [word for word in words if _inside(word, (start, top, stop, bottom))]
        xs, ys = _table_grid(remaining, table, local)
        if len(xs) < 3:
            continue
        bbox = (xs[0], ys[0], xs[-1], ys[-1])
        eligible = frozenset(char["_source_index"] for char in page.chars
                             if char["text"].strip() and _inside(char, bbox))
        if not eligible or not eligible.isdisjoint(claimed) or _cuts_number(
                xs, _lines(c for c in page.chars if c["_source_index"] in eligible), least=0.2):  # words stay whole here
            continue
        grid = _logical_rows(page, bbox, xs, table)
        if sum(sum(bool(cell.strip()) for cell in row) >= 2 for row in grid) < 2:
            continue
        kept.append((bbox, eligible, table.resolved))
        claimed.update(eligible)
    reserved = [*math_boxes, *(box for box, _, _ in kept)]
    for table in _paired_tables(page, paired, reserved):
        if not table.eligible.isdisjoint(claimed):
            continue
        result = resolve(table, one_per_band=True)
        if not result.ambiguous:
            kept.append((table.bbox, table.eligible, result))
            claimed.update(table.eligible)
    shades = _shaded_rows(page.root_page) if kept else ()
    for box, eligible, result in kept:
        if result is not None and not result.ambiguous:
            result.matrix = Grid(result.matrix)
            result.matrix.headed = _headed(page, box, eligible, shades)
    return sorted(kept, key=lambda item: (item[0][1], item[0][0]))


def _shaded_rows(page):
    """Extents of filled boxes that touch side by side, such as a shaded table header."""
    rows = []
    for rect in sorted((r for r in page.rects if not r.get("stroke") and r["height"] > RULE_SNAP), key=lambda r: (round(r["top"]), r["x0"])):
        last = rows[-1] if rows else None
        if last and abs(last[1] - rect["top"]) <= 1 and abs(last[3] - rect["bottom"]) <= 1 and rect["x0"] - last[2] <= 1:
            last[2] = max(last[2], rect["x1"])
        else:
            rows.append([rect["x0"], rect["top"], rect["x1"], rect["bottom"]])
    return [tuple(row) for row in rows if row[2] - row[0] < page.width * 0.98]


def _headed(page, box, eligible, shades):
    """The page marks the first line as a header: bold over plain text, shaded over unshaded, or the only inner rule."""
    lines = _lines(c for c in page.chars if c["_source_index"] in eligible)
    if len(lines) < 2:
        return False
    first, last, wide = lines[0], lines[-1], box[2] - box[0]

    def middle(line):
        return (min(c["top"] for c in line) + max(c["bottom"] for c in line)) / 2

    if _bold(first) and not any(map(_bold, lines[1:])):
        return True
    shaded = [(top, bottom) for left, top, right, bottom in shades if min(right, box[2]) - max(left, box[0]) >= 0.8 * wide]
    # Shading that returns further down marks every second record or a total, not the header.
    if any(top <= middle(first) <= bottom < middle(last) for top, bottom in shaded) and not any(
            middle(first) < top < box[3] - 1 for top, _ in shaded):
        return True
    inner = {round(e["top"]) for e in page.edges if e["orientation"] == "h" and e["x1"] - e["x0"] >= 0.9 * wide
             and e["x0"] < box[2] and e["x1"] > box[0] and middle(first) < e["top"] < middle(last)}
    return len(inner) == 1 and max(c["bottom"] for c in first) - 1 <= min(inner) <= min(c["top"] for c in lines[1]) + 1


def _competing_rule(edge, box):
    left, top, right, bottom = box
    if edge["orientation"] == "v":
        return (edge["height"] > RULE_SNAP and left < edge["x0"] < right
                and edge["top"] < bottom and edge["bottom"] > top)
    return (edge["width"] > RULE_SNAP and left < edge["x1"] and edge["x0"] < right
            and top + RULE_SNAP < edge["top"] < bottom - RULE_SNAP
            and (abs(edge["x0"] - left) > RULE_SNAP or abs(edge["x1"] - right) > RULE_SNAP))


def _paired_tables(page, candidates, reserved):
    """Keep caption evidence outside the candidate's glyph and rule footprint."""
    if not candidates:
        return
    lines = page.extract_text_lines(**WORD_GAP)
    if not lines:
        return
    reach = BLANK_BAND * statistics.median(line["bottom"] - line["top"] for line in lines)
    captions = [line for line in lines if TABLE_CAPTION_RE.match(line["text"])]
    for box, ys in candidates:
        if (any(get_bbox_overlap(box, other) for other in reserved)
                or any(get_bbox_overlap(box, other) for other, _ in candidates if other is not box)
                or any(_competing_rule(edge, box) for edge in page.edges)):
            continue
        left, top, right, bottom = box
        adjacent = sum(line["x0"] < right and left < line["x1"] and (
            0 <= top - line["bottom"] <= reach or 0 <= line["top"] - bottom <= reach) for line in captions)
        if table := paired_component(page, box, ys, adjacent == 1):
            yield table


def _horizontal_bounds(page, group):
    """A blank band between successive equal-width rules separates unrelated grids."""
    tops = _snap([edge["top"] for edge in group])
    if len(tops) < 2:
        return
    left, right = group[0]["x0"], group[0]["x1"]
    chars = [c for c in page.chars if c["text"].strip() and _inside(c, (left, tops[0], right, tops[-1]))]
    if not chars:
        return
    reach = BLANK_BAND * statistics.median(c["height"] for c in chars)
    start = 0
    for index, (top, bottom) in enumerate(pairwise(tops)):
        if bottom - top <= reach:
            continue
        inside = [c for c in chars if top <= (c["top"] + c["bottom"]) / 2 < bottom]
        if inside and min(c["top"] for c in inside) - top <= reach and bottom - max(
                c["bottom"] for c in inside) <= reach:
            continue
        if start < index:
            yield (left, tops[start], right, top), tops[start:index + 1]
        start = index + 1
    if start < len(tops) - 1:
        yield (left, tops[start], right, tops[-1]), tops[start:]


def _horizontal_tables(page):
    """Retain local rule positions for paired fields alongside numeric candidates."""
    groups = []
    for edge in page.edges:
        if edge["orientation"] != "h" or edge["width"] <= 0:
            continue
        group = next((group for group in groups if abs(group[0]["x0"] - edge["x0"]) <= RULE_SNAP
                      and abs(group[0]["x1"] - edge["x1"]) <= RULE_SNAP), None)
        if group is None:
            group = []
            groups.append(group)
        group.append(edge)
    found, paired = [], []
    for bbox, ys in (item for group in groups for item in _horizontal_bounds(page, group)):
        if len(ys) >= 4 and bbox[2] - bbox[0] >= WIDE_TABLE * page.width:
            paired.append((bbox, ys))
        crop = _crop(page, *bbox)
        for table in crop.find_tables(TEXT_TABLE) if crop is not None else []:
            if _numeric_records(table.extract()) < 2:
                continue
            table._brewdoc_bounds = bbox
            found.append(table)
    return found, paired


def _numeric_records(grid) -> int:
    """Require multiple independently populated numeric fields for alignment-only grids."""
    return sum(sum(bool(re.fullmatch(r"[+\-$]?\d[\d,.%]*", (cell or "").strip()))
                   for cell in row) >= 2 for row in grid)


def _table_grid(page, table, words):
    """Refine alignment-only columns within matching horizontal rules."""
    bbox = table._brewdoc_bounds
    xs = [column.bbox[0] for column in table.columns] + [max(bbox[2], table.bbox[2])]
    xs[0] = min(bbox[0], xs[0])
    ys = [bbox[1], bbox[3]]
    crop = _crop(page, xs[0], ys[0], xs[-1], ys[-1])
    if crop is not None and len(xs) <= 5:
        candidates = crop.find_tables(TEXT_TABLE)
        for candidate in candidates:
            if len(candidate.columns) >= len(xs) and _numeric_records(candidate.extract()) >= 2:
                xs = [xs[0]] + [column.bbox[0] for column in candidate.columns[1:]] + [xs[-1]]
    derived = _body_columns(page, (xs[0], ys[0], xs[-1], ys[-1]), xs, words=words)
    if len(derived) >= len(xs):
        xs = derived
        table._brewdoc_body_grid = True
    for word in words:
        if ys[0] <= (word["top"] + word["bottom"]) / 2 <= ys[-1]:
            if word["x0"] < xs[0] < word["x1"]:
                xs[0] = word["x0"]
            if word["x0"] < xs[-1] < word["x1"]:
                xs[-1] = word["x1"]
    return xs, ys


def _body_columns(page, bbox, structural, *, words=None) -> list[float]:
    """Use repeated record anchors to retain close numeric fields and adjacent text stubs."""
    if words is None:
        words = page.extract_words(**WORD_GAP)
    words = [word for word in words if bbox[1] <= (word["top"] + word["bottom"]) / 2 <= bbox[3]]
    if not words:
        return []
    height = statistics.median(word["bottom"] - word["top"] for word in words)
    bands = []
    for word in sorted(words, key=lambda item: (item["top"], item["x0"])):
        if not bands or word["top"] - bands[-1][0]["top"] > max(1, height * 0.4):
            bands.append([])
        bands[-1].append(word)
    numeric = re.compile(r"[+\-$]?\d[\d,./%]*(?:[A-Za-z*]+)?$")
    records = [band for band in bands if sum(bool(numeric.fullmatch(word["text"]))
               and bbox[0] <= (word["x0"] + word["x1"]) / 2 <= bbox[2] for word in band) >= 2]
    if len(records) < 2:
        return []
    anchors, centres = [], []
    for row, band in enumerate(records):
        groups = []
        for word in sorted(band, key=lambda item: item["x0"]):
            if (groups and word["x0"] - groups[-1]["x1"] <= height * 0.6
                    and not numeric.fullmatch(word["text"]) and not numeric.fullmatch(groups[-1]["text"])):
                groups[-1]["text"] += " " + word["text"]
                groups[-1]["x1"] = word["x1"]
            else:
                groups.append(dict(word))
        for index, group in enumerate(groups):
            number = numeric.fullmatch(group["text"])
            anchor = group["x1"] if number else group["x0"]
            item = (anchor, row, group["x0"], group["x1"], index)
            anchors.append(item)
            if not number:
                centres.append(((group["x0"] + group["x1"]) / 2, *item[1:]))

    def supported(anchors):
        """Keep independently repeated anchors within the existing record bounds."""
        clusters = []
        for anchor in sorted(anchors):
            if not clusters or anchor[0] - clusters[-1][0][0] > COLUMN_TOLERANCE:
                clusters.append([])
            clusters[-1].append(anchor)
        return [group for group in clusters
                if len({anchor[1] for anchor in group}) >= max(2, len(records) * 0.5)
                and (bbox[0] <= statistics.median(anchor[0] for anchor in group) <= bbox[2]
                     or len({anchor[1] for anchor in group}) >= len(records) * 0.75)]

    stable = supported(anchors)
    owned = {(anchor[1], anchor[4]) for group in stable for anchor in group}
    stable += supported([anchor for anchor in centres if (anchor[1], anchor[4]) not in owned])
    stable.sort(key=lambda group: statistics.median(anchor[2] for anchor in group))
    if len(stable) < 2:
        return []
    intervals = [(statistics.median(anchor[2] for anchor in group), statistics.median(anchor[3] for anchor in group))
                 for group in stable]
    gaps = [right[0] - left[1] for left, right in pairwise(intervals) if right[0] > left[1]]
    reach = max(height * 4, statistics.median(gaps) * 3) if gaps else height * 4
    intervals = [span for span in intervals if bbox[0] - reach <= span[0] and span[1] <= bbox[2] + reach]
    if len(intervals) < 2:
        return []
    # A single label centered vertically beside aligned records is a spanning first field.
    local = [[w for w in band if bbox[0] <= (w["x0"] + w["x1"]) / 2 < bbox[2]] for band in bands]
    middle = (statistics.median(w["top"] for w in records[0] if bbox[0] <= (w["x0"] + w["x1"]) / 2 < bbox[2])
              + statistics.median(w["top"] for w in records[-1] if bbox[0] <= (w["x0"] + w["x1"]) / 2 < bbox[2])) / 2
    labels = [band for band in local if band and abs(band[0]["top"] - middle) <= height * 0.4
              and all(bbox[0] - RULE_SNAP <= word["x0"] and word["x1"] + height * 0.6 < intervals[0][0]
                      for word in band)]
    if len(labels) == 1 and len(intervals) >= 3:
        intervals.insert(0, (min(word["x0"] for word in labels[0]), max(word["x1"] for word in labels[0])))
    boundaries = [min(bbox[0], intervals[0][0] - 1)]
    for left, right in pairwise(intervals):
        if left[1] >= right[0]:
            return []
        candidates = [x for x in structural[1:-1] if left[1] < x < right[0]]
        boundaries.append(min(candidates, key=lambda x: abs(x - (left[1] + right[0]) / 2))
                          if candidates else (left[1] + right[0]) / 2)
    return boundaries + [max(bbox[2], intervals[-1][1] + 1)]


def _structural_page(page):
    """Remove shading rectangles while retaining stroked borders and thin filled rules."""
    return page.filter(lambda obj: obj["object_type"] != "rect" or obj.get("stroke")
                       or min(obj["width"], obj["height"]) <= RULE_SNAP)


def _pdf_font_encodings(page) -> dict:
    """Read only explicit names in embedded Type1 encoding headers, never glyph programs."""
    fonts = resolve1(page.page_obj.resources.get("Font", {}))
    encodings, seen = {}, set()
    for reference in fonts.values():
        font = resolve1(reference)
        name = getattr(font.get("BaseFont"), "name", "")
        if name in seen:
            encodings[name] = {}
            continue
        seen.add(name)
        if "Encoding" in font:
            continue
        descriptor = resolve1(font.get("FontDescriptor", {}))
        stream = resolve1(descriptor.get("FontFile"))
        if not stream or not hasattr(stream, "get_data"):
            continue
        length = resolve1(stream.get("Length1", 0))
        if not isinstance(length, int) or length <= 0:
            continue
        header = stream.get_data()[:length]
        encodings[name] = type1_encoding(header)
    return encodings


def _math_font(font: str) -> bool:
    return MATH_FONT_RE.fullmatch(font.rsplit("+", 1)[-1]) is not None


def _math_glyph(char) -> bool:
    text = char["_source_text"]
    return not char["_unresolved"] and (_math_font(char["fontname"])
                                         or (text in PDF_GLYPHS and unicodedata.category(text) == "Sm"))


def _pdf_page(page, *, preserve_unicode: bool = True):
    """Prepare private character copies before any text cache, preserving source identities."""
    encodings = _pdf_font_encodings(page)
    prepared = page.filter(lambda obj: True)
    chars = []
    for index, source in enumerate(page.chars):
        char = dict(source, _source_index=index, _source_text=source["text"], _unresolved=None)
        text, font = char["text"], char["fontname"]
        cid = CID_RE.fullmatch(text)
        if cid:
            code = int(text[5:-1])
            glyph = encodings.get(font, {}).get(code)
            char["text"] = PDF_FONT_GLYPHS.get(glyph, "[font-glyph:%s:%s]" % (font, code))
            char["_unresolved"] = None if glyph in PDF_FONT_GLYPHS else "cid_survivors"
        elif len(text) == 1 and unicodedata.category(text) == "Co":
            char["text"] = "[font-glyph:%s:U+%04X]" % (font, ord(text))
            char["_unresolved"] = "pua_glyphs"
        elif not preserve_unicode:
            char["text"] = "".join(PDF_GLYPHS.get(glyph, glyph) for glyph in text)
        chars.append(char)
    prepared.objects["char"] = chars
    return prepared


def _math_regions(page) -> list:
    """Find displayed math from source glyphs, neighboring tiers and fraction rules."""
    prose, worded = [], []
    for line in page.extract_text_lines():
        ink = [char for char in line["chars"] if char["text"].strip()]
        ordinary = sum(char["_source_text"].isalpha() and not _math_font(char["fontname"]) for char in ink)
        box = line["x0"], line["top"], line["x1"], line["bottom"] + 2
        if ordinary >= 35 and ordinary >= len(ink) * 0.6:
            prose.append(box)
        if ordinary >= 20:
            worded.append(box)
    # The small parts of a fraction inside a line of prose reach over and under that line.
    fractions = [(edge["x0"] - 1, edge["top"], edge["x1"] + 1, box[3] - box[1] - 2) for edge in page.edges
                 if worded and edge["orientation"] == "h" and 4 <= edge["width"] <= 60
                 for box in worded if box[1] < edge["top"] < box[3] and box[0] - 60 <= edge["x0"] and edge["x1"] <= box[2] + 60]
    chars, levels = [], {}
    for char in page.chars:
        if not char["upright"] or not char["text"].strip():
            continue
        x = (char["x0"] + char["x1"]) / 2
        y = (char["top"] + char["bottom"]) / 2
        if any(left <= x <= right and abs(y - bar) <= height and char["size"] <= SUBSCRIPT * height for left, bar, right, height in fractions):
            continue
        level = levels.get(y)
        if level is None:
            level = levels[y] = [(box[0], box[2]) for box in prose if box[1] <= y <= box[3]]
        if not any(left <= x <= right for left, right in level):
            chars.append(char)
    if not chars:
        return []
    height = statistics.median(char["height"] for char in chars)
    tiers = []
    for char in sorted(chars, key=lambda item: (item["top"], item["x0"])):
        if not tiers or char["top"] - tiers[-1][0]["top"] > max(0.8, height * 0.2):
            tiers.append([])
        tiers[-1].append(char)
    groups, current = [], []
    for index, tier in enumerate(tiers):
        math = sum(_math_glyph(char) for char in tier)
        ordered = sorted(tier, key=lambda item: item["x0"])
        text = "".join(char["_source_text"] for char in ordered)
        dominant = math and (math * 3 >= len(tier) or len(tier) <= 12)
        label = re.fullmatch(r"\(\d+\)", text) is not None
        previous_bottom = max(char["bottom"] for char in current[-1]) if current else None
        close = (previous_bottom is not None and tier[0]["top"] - previous_bottom <= height * 2.5
                 and not any(previous_bottom < box[1] < tier[0]["top"] for box in prose))
        ordinary = sum(char["_source_text"].isalpha() for char in tier)
        folio = text.isdigit() and tier[0]["top"] > page.bbox[3] - page.height * MARGIN_BAND
        short_tier = bool(current) and len(tier) <= 18 and not (not math and ordinary >= 8) and not folio
        # A long mathematical baseline can intersect both its numerator and denominator.
        bridge = (math and close and tier[0]["top"] < previous_bottom and index + 1 < len(tiers)
                  and tiers[index + 1][0]["top"] < max(c["bottom"] for c in tier)
                  and any(_math_font(c["fontname"]) for c in tiers[index + 1])
                  and not any(a["fontname"] == b["fontname"] and not _math_font(a["fontname"])
                              and a["text"].isalpha() and b["text"].isalpha()
                              and b["x0"] - a["x1"] > a["size"] * WORD_GAP["x_tolerance_ratio"]
                              for a, b in pairwise(ordered)))
        if (dominant or label or short_tier or bridge) and (not current or close):
            current.append(tier)
        else:
            if current:
                groups.append(current)
            current = [tier] if dominant else []
    if current:
        groups.append(current)
    regions = []
    for group in groups:
        ink = [char for tier in group for char in tier]
        if len(group) < 2:
            continue
        bbox = (min(char["x0"] for char in ink), min(char["top"] for char in ink),
                max(char["x1"] for char in ink), max(char["bottom"] for char in ink))
        if bbox[2] - bbox[0] <= height * 4:
            continue
        bars = []
        for edge in page.edges:
            if edge["orientation"] != "h" or edge["width"] < 4 or edge["width"] >= bbox[2] - bbox[0]:
                continue
            y = edge["top"]
            overlap = [char for char in ink if char["x0"] < edge["x1"] and char["x1"] > edge["x0"]]
            if (any(char["bottom"] <= y for char in overlap) and any(char["top"] >= y for char in overlap)
                    and bbox[1] < y < bbox[3]
                    and not any(abs(y - bar["top"]) <= RULE_SNAP
                                and abs(edge["x0"] - bar["x0"]) <= RULE_SNAP for bar in bars)):
                bars.append(edge)
        if not bars and sum(_math_glyph(char) for char in ink) < 2:
            continue
        if bars:
            bbox = (min(bbox[0], min(bar["x0"] for bar in bars)), bbox[1],
                    max(bbox[2], max(bar["x1"] for bar in bars)), bbox[3])
        regions.append((bbox, ink, bars))
    return regions


def _math_block(chars, bars, tally: dict, *, preserve_unicode: bool = True) -> list[str]:
    """Use one expanded x grid for every measured math tier and source fraction bar."""
    unit = statistics.median(char["width"] for char in chars if char["width"] > 0) or 1
    left = min([char["x0"] for char in chars] + [bar["x0"] for bar in bars])
    rows = []
    for char in sorted(chars, key=lambda item: (item["top"], item["x0"])):
        if not rows or char["top"] - rows[-1][0] > 0.8:
            rows.append((char["top"], []))
        runs = rows[-1][1]
        previous = runs[-1][-1] if runs else None
        plain = char["text"].isalpha() and char.get("_source_text", char["text"]) == char["text"]
        if (previous is not None and plain and not char.get("_unresolved")
                and previous["text"].isalpha()
                and previous.get("_source_text", previous["text"]) == previous["text"]
                and not previous.get("_unresolved")
                and all(abs(char[key] - previous[key]) <= 1e-6 for key in ("top", "bottom", "size"))
                and char["fontname"] == previous["fontname"]
                and abs(char["x0"] - previous["x1"]) <= 1e-6):
            runs[-1].append(char)
        else:
            runs.append([char])
    rows = [(y, [(round((run[0]["x0"] - left) / unit), "".join(char["text"] for char in run))
                 for run in runs]) for y, runs in rows]
    reservations = {}
    for _, tokens in rows:
        widths = Counter()
        for anchor, text in tokens:
            widths[anchor] += len(text)
        for anchor, width in widths.items():
            reservations[anchor] = max(reservations.get(anchor, 0), width)
    for bar in bars:
        for x in (bar["x0"], bar["x1"]):
            reservations.setdefault(round((x - left) / unit), 0)
    positions, previous, end = {}, 0, 0
    for anchor in sorted(reservations):
        positions[anchor] = max(anchor, end + max(0, anchor - previous - 1))
        end = positions[anchor] + reservations[anchor]
        previous = anchor
    out = []
    for y, tokens in rows:
        text = ""
        for anchor, token in sorted(tokens, key=lambda item: item[0]):
            text += " " * max(0, positions[anchor] - len(text)) + token
        out.append((y, _clean(text, tally, keep_layout=True, preserve_unicode=preserve_unicode)))
    for bar in bars:
        start, stop = (positions[round((x - left) / unit)] for x in (bar["x0"], bar["x1"]))
        out.append((bar["top"], " " * start + "-" * max(3, stop - start)))
    return ["```", *(text for _, text in sorted(out, key=lambda item: item[0])), "```"]


def _snap(values) -> list[float]:
    # Single-linkage on consecutive values: a separator drawn as overlapping segments stays one.
    clusters: list[list[float]] = []
    for value in sorted(values):
        if clusters and value - clusters[-1][-1] <= RULE_SNAP:
            clusters[-1].append(value)
        else:
            clusters.append([value])
    return [statistics.median(cluster) for cluster in clusters]


def _fold_subscripts(source, box, text: str, chars=None) -> str:
    """Fold center-owned script glyphs only when their tolerance cannot reach the next body line."""
    chars = source.chars if chars is None else chars
    chars = [char for char in chars if _inside(char, box)]
    # A rotated glyph's size is its advance, not its font size.
    ink = [char for char in chars if char["text"].strip() and char["upright"]]
    if not ink:
        return text
    body = max(char["size"] for char in ink)
    small = [char for char in ink if char["size"] < SUBSCRIPT * body]
    lines = sorted({round(char["top"], 1) for char in ink if char["size"] >= SUBSCRIPT * body})
    if not small or not lines:
        return text
    # A raised note on a dash would otherwise read as a negative value.
    dash, *digits = sorted(ink, key=lambda char: char["x0"])
    mark = dash.get("_source_text", dash["text"])
    if (len(mark) == 1 and unicodedata.category(mark) == "Pd"
            and text == dash["text"] + "".join(c["text"] for c in digits)
            and all(c["text"].isdecimal() and c["size"] < SUBSCRIPT * dash["size"] and c["x0"] >= dash["x1"]
                    and c["bottom"] < (dash["top"] + dash["bottom"]) / 2 for c in digits)):
        return text[0] + "^" + text[1:]
    reach = max(min(abs(char["top"] - line) for line in lines) for char in small) + 0.5
    pitch = min((later - earlier for earlier, later in pairwise(lines)), default=reach + 1)
    if reach >= pitch:
        return text
    return extract_text(chars, y_tolerance=reach, **WORD_GAP).replace("\n", " ") or text


def _unused(lines, xs: list[float]) -> set[int]:
    # Grid boundaries a row's own glyphs sit astride: running text, not a column. Only a glyph
    # counts - a closed cell or an inter-word gap proves nothing.
    chars = [char for line in lines for char in _line_chars(line)]
    return {index for index in range(1, len(xs) - 1)
            if any(char["x0"] < xs[index] < char["x1"] for char in chars)}


def _unmerge(words, xs: list[float], cells: list[str], unused: set[int]) -> list[str]:
    # Rebuilt from the words, not the cut cells, since a cut can fall inside a word.
    if not unused:
        return list(cells)
    out, index = [], 0
    while index < len(cells):
        end = index + 1
        while end < len(cells) and end in unused:
            end += 1
        if end == index + 1:
            out.append(cells[index])
            index = end
            continue
        left, right = xs[index] - 0.5, xs[min(end, len(xs) - 1)] + 0.5
        out.append(" ".join(word["text"] for word in words
                            if left <= word["x0"] and word["x1"] <= right))
        out += [""] * (end - index - 1)
        index = end
    return out


def _table_cells(source, table, xs, words) -> list[list[str]]:
    """Rebuild crossing words in the segmented-rule fallback."""
    lines = source.extract_text_lines()
    grid = []
    for row, raw in zip(table.rows, table.extract(), strict=True):
        cells = [_fold_subscripts(source, box, cell) if box and cell else (cell or "")
                 for box, cell in zip(row.cells, raw)]
        top, bottom = row.bbox[1] - 1, row.bbox[3] + 1

        def within(items):
            return [item for item in items if item["top"] >= top and item["bottom"] <= bottom]

        grid.append(_unmerge(within(words), xs, cells, _unused(within(lines), xs)))
    return grid


def _trim(grid: list[list[str]]) -> list[list[str]]:
    width = max((len(row) for row in grid), default=0)
    rows = [row + [""] * (width - len(row)) for row in grid]
    keep = [index for index in range(width) if any(row[index].strip() for row in rows)]
    return [[row[index] for index in keep] for row in rows if any(cell.strip() for cell in row)]


def _logical_rows(page, bbox, xs, table=None) -> list[list[str]]:
    """Separate data baselines and attach only compatible wrapped cell continuations."""
    if isinstance(table, Component):
        table.resolved = resolve(table)
        return table.resolved.matrix
    crop = page.filter(lambda obj: obj["object_type"] != "char" or _inside(obj, bbox))
    # pdfplumber reads rotated glyphs top to bottom; a header set upward reads bottom to top.
    upward = [char["matrix"][1] > 0 for char in crop.chars if not char["upright"]]
    words = crop.extract_words(x_tolerance_ratio=0.2, return_chars=True,
                               char_dir_rotated="btt" if upward and all(upward) else None)
    words = [word for word in words if bbox[0] <= (word["x0"] + word["x1"]) / 2 <= bbox[2]
             and bbox[1] <= (word["top"] + word["bottom"]) / 2 <= bbox[3]]
    if not words:
        return []
    height = statistics.median(word["bottom"] - word["top"] for word in words)
    tolerance = max(1.0, height * 0.4)
    bands = []
    for word in sorted(words, key=lambda item: (item["top"], item["x0"])):
        if not bands or abs(word["top"] - bands[-1][0]["top"]) > tolerance:
            bands.append([])
        bands[-1].append(word)
    def column_at(x):
        return sum(x >= boundary for boundary in xs[1:-1])

    def body_band(band):
        """Separate populated numeric records from bold or oversized header baselines."""
        chars = [char for word in band for char in word["chars"]]
        numeric = any(re.fullmatch(r"[+\-$]?\d[\d,./%]*", word["text"]) for word in band)
        occupied = {column_at((word["x0"] + word["x1"]) / 2) for word in band}
        return (numeric and len(occupied) >= 2
                and not all("bold" in char["fontname"].lower() for char in chars)
                and statistics.median(char["size"] for char in chars) <= height * 1.25)

    body_top = next((band[0]["top"] for band in bands if body_band(band)), bands[0][0]["top"])
    verticals = [edge for edge in page.edges if edge["orientation"] == "v"]
    inferred = getattr(table, "_brewdoc_body_grid", False)
    centres, body_gaps = {}, {}
    if table is not None:  # Repeated body spans anchor the headings above them.
        spans = []
        for band in bands:
            if band[0]["top"] < body_top:
                continue
            cells = {}
            for word in band:
                column = column_at(word["x0"] + 1 if inferred else (word["x0"] + word["x1"]) / 2)
                low, high = cells.get(column, (word["x0"], word["x1"]))
                cells[column] = (min(low, word["x0"]), max(high, word["x1"]))
            spans.append(cells)
        for column in {index for cells in spans for index in cells}:
            centres[column] = statistics.median((cells[column][0] + cells[column][1]) / 2
                                                for cells in spans if column in cells)
            body_gaps[column] = min((cells[column + 1][0] - cells[column][1] for cells in spans
                                     if column in cells and column + 1 in cells), default=0.0)

    def headed(word):
        """Body column a header span is centred over, or None when it is centred over none."""
        centre = (word["x0"] + word["x1"]) / 2
        column = min(centres, key=lambda index: abs(centres[index] - centre), default=None)
        return column if column is not None and abs(centres[column] - centre) <= COLUMN_TOLERANCE else None

    def recover_header(word, gaps):
        """Split only one supported source gap into two complete, body-centred heads."""
        if not inferred or headed(word) is not None:
            return [word]
        chars, candidates = word["chars"], []
        for index, (left_char, right_char) in enumerate(pairwise(chars), 1):
            if (id(left_char), id(right_char)) not in gaps:
                continue
            fragments = [dict(word, chars=part, x0=min(char["x0"] for char in part),
                              x1=max(char["x1"] for char in part), top=min(char["top"] for char in part),
                              bottom=max(char["bottom"] for char in part))
                         for part in (chars[:index], chars[index:])]
            left, right = map(headed, fragments)
            if left is not None and right == left + 1 and body_gaps[left] > height * 0.4:
                candidates.append(fragments)
        if len(candidates) != 1:
            return [word]
        for fragment in candidates[0]:
            fragment["text"] = extract_text(fragment["chars"], x_tolerance_ratio=0.2)
        return candidates[0]

    rows = []
    for band in bands:
        ordered_words = sorted(band, key=lambda item: item["x0"])
        header = table is not None and band[0]["top"] < body_top
        if header:
            # Contiguous character edges can differ by sub-micropoint rounding residue.
            gaps = {(id(left), id(right)) for word in ordered_words
                    for left, right in pairwise(word["chars"])
                    if right["x0"] - left["x1"] > 1e-6}
            grouped = []
            for word in ordered_words:
                aim = headed(grouped[-1]) if grouped else None
                # a head aimed further right keeps its own cell, unless the body columns touch
                split = (aim is not None and body_gaps[aim] > height * 0.4
                         and column_at((word["x0"] + word["x1"]) / 2) > aim)
                if grouped and word["x0"] - grouped[-1]["x1"] <= height * 0.4 and not split:
                    grouped[-1]["text"] += " " + word["text"]
                    grouped[-1]["x1"] = word["x1"]
                    grouped[-1]["chars"] += word["chars"]
                else:
                    grouped.append(dict(word, chars=list(word["chars"])))
            ordered_words = [fragment for word in grouped for fragment in recover_header(word, gaps)]
        middle = statistics.median((word["top"] + word["bottom"]) / 2 for word in band)
        unused = {index for index, boundary in enumerate(xs[1:-1], 1)
                  if not any(abs(edge["x0"] - boundary) <= RULE_SNAP
                             and edge["top"] <= middle <= edge["bottom"] for edge in verticals)
                  and (any(word["x0"] + 1 < boundary < word["x1"] - 1
                           and re.search(r"[A-Za-z]", word["text"]) for word in band)
                       or any(left["x1"] <= boundary <= right["x0"]
                              and right["x0"] - left["x1"] <= height * 0.6
                              and re.search(r"[A-Za-z]", left["text"]) and re.search(r"[A-Za-z]", right["text"])
                              for left, right in pairwise(ordered_words)))}
        for word in ordered_words:
            column = column_at(word["x0"] + 1 if inferred else (word["x0"] + word["x1"]) / 2)
            if header and (aim := headed(word)) is not None:
                column = aim
            anchor = band[0]["top"]
            if not inferred:
                while column in unused:
                    column -= 1
            row = next((row for row in rows if abs(row["anchor"] - anchor) <= tolerance), None)
            if row is None:
                row = {"cells": [""] * (len(xs) - 1), "anchor": anchor, "top": word["top"],
                       "bottom": word["bottom"], "standalone": False, "left": {}, "chars": {}}
                rows.append(row)
            row["cells"][column] = (row["cells"][column] + " " + word["text"]).strip()
            row["chars"].setdefault(column, []).extend(word["chars"])
            row["left"][column] = min(row["left"].get(column, word["x0"]), word["x0"])
            row["top"] = min(row["top"], word["top"])
            row["bottom"] = max(row["bottom"], word["bottom"])
            row["standalone"] |= any("bold" in char["fontname"].lower() or char["size"] > height * 1.25
                                     for char in word["chars"])
    rows.sort(key=lambda row: row["anchor"])
    rules = _snap([edge["top"] for edge in page.edges if edge["orientation"] == "h"
                   and edge["x0"] <= xs[0] + RULE_SNAP and edge["x1"] >= xs[-1] - RULE_SNAP])
    spanning = set()
    for row in rows:
        if (row["standalone"] or not row["cells"][0] or any(row["cells"][1:])
                or not any(c.isalpha() for c in row["cells"][0])):
            continue
        above = max((y for y in rules if y <= row["top"]), default=None)
        below = min((y for y in rules if y >= row["bottom"]), default=None)
        if above is None or below is None:
            continue
        group = [other for other in rows if above <= other["top"] and other["bottom"] <= below]
        records = [other for other in group if sum(bool(cell) for cell in other["cells"][1:]) >= 2]
        right = max(c["x1"] for c in row["chars"][0])
        if (len(records) >= 2 and all(not other["cells"][0] or other["left"][0] > right for other in records)
                and sum(not any(other["cells"][1:]) for other in group) == 1
                and records[0]["top"] < row["top"] < records[-1]["bottom"]):
            records[0]["cells"][0] = (row["cells"][0] + " " + records[0]["cells"][0]).strip()
            records[0]["chars"][0] = row["chars"][0] + records[0]["chars"].get(0, [])
            records[0]["left"][0] = row["left"][0]
            spanning.add(id(row))
    rows = [row for row in rows if id(row) not in spanning]
    out, owned = [], []
    # Labels may run up to the first column that holds anything.
    limit = xs[next((column for column in range(1, len(xs) - 1) if any(row["cells"][column] for row in rows)), 1)]
    for index, row in enumerate(rows):
        filled = [column for column, cell in enumerate(row["cells"]) if cell]
        previous = rows[index - 1] if index else None
        following = rows[index + 1] if index + 1 < len(rows) else None
        if len(filled) == 1 and not row["standalone"]:
            column = filled[0]
            if (out and previous and (column or _continues(
                    previous["chars"].get(0) or row["chars"][0], row["chars"][0], limit, False, hang=False)
                    or following is not None and not following["cells"][0])
                    and row["top"] - previous["bottom"] <= height
                    and out[-1][column] and sum(bool(cell) for cell in out[-1]) >= 2
                    and abs(row["left"][column] - previous["left"].get(column, row["left"][column])) <= height * 3
                    and not any(edge["orientation"] == "h" and previous["bottom"] <= edge["top"] <= row["top"]
                                and edge["x0"] <= xs[column] + RULE_SNAP
                                and edge["x1"] >= xs[column + 1] - RULE_SNAP for edge in page.edges)):
                out[-1][column] += " " + row["cells"][column]
                owned[-1].setdefault(column, []).extend(row["chars"][column])
                continue
            if (not column and following and following["top"] - row["bottom"] <= height
                    and following["cells"][column] and sum(bool(cell) for cell in following["cells"]) >= 2
                    and _continues(row["chars"][0], following["chars"][0], limit, False, hang=False)):
                following["cells"][column] = row["cells"][column] + " " + following["cells"][column]
                following["chars"].setdefault(column, []).extend(row["chars"][column])
                continue
        out.append(row["cells"])
        owned.append(row["chars"])
    for cells, columns in zip(out, owned):
        for column, chars in columns.items():
            cells[column] = _fold_subscripts(page, bbox, cells[column], chars)
    if table is not None:
        ids = [{col: tuple(c["_source_index"] for c in chars if c["text"].strip())
                for col, chars in row.items()} for row in owned]
        expected = {c["_source_index"] for c in crop.chars if c["text"].strip()}
        table.resolved = Resolved.checked(out, ids, expected)
    return out


def _one_rule(edges: list) -> bool:
    """True when the edges are one segmented rule, not separate figures sharing a baseline."""
    ordered = sorted(edges, key=lambda edge: edge["x0"])
    reach = ordered[0]["x1"]
    for edge in ordered[1:]:
        if edge["x0"] > reach + RULE_SNAP:
            return False
        reach = max(reach, edge["x1"])
    return True


def _rule_columns(page) -> tuple[list[float], float, float] | None:
    # A rule emitted as one segment per column carries the grid in its segment ends. The opening
    # rule is the topmost of the same width: caption and running head sit above it.
    groups: dict[int, list] = {}
    for edge in page.edges:
        if edge["orientation"] == "h":
            groups.setdefault(int(edge["top"] / RULE_SNAP), []).append(edge)
    groups = {key: group for key, group in groups.items() if _one_rule(group)}
    spans = {key: _snap([edge["x0"] for edge in group] + [edge["x1"] for edge in group])
             for key, group in groups.items()}
    best = None
    for key in sorted(spans):
        if len(spans[key]) >= MIN_RULE_COLUMNS and (best is None or len(spans[key]) > len(best[0])):
            best = (spans[key], key)
    if best is None:
        return None
    xs, chosen = best
    same = [key for key, span in spans.items()
            if abs(span[0] - xs[0]) <= RULE_SNAP and abs(span[-1] - xs[-1]) <= RULE_SNAP]
    opening = min(min(edge["top"] for edge in groups[key]) for key in same if key <= chosen)
    closing = max(max(edge["bottom"] for edge in groups[key]) for key in same)
    return xs, opening, closing


def _rule_rows(band, xs: list[float], opening: float) -> tuple[int, int]:
    # Past a page break the continuation carries only the closing rule, so try below first.
    def fits(line):
        return line["x0"] >= xs[0] - RULE_SNAP and line["x1"] <= xs[-1] + RULE_SNAP
    below = _tabular_run([fits(line) and line["top"] >= opening - RULE_SNAP for line in band])
    if below[1] - below[0] >= MIN_TABULAR_LINES:
        return below
    return _tabular_run([fits(line) and line["bottom"] <= opening + RULE_SNAP for line in band])


def _rule_table(page, band, columns: tuple[list[float], float, float]):
    """Read bands adjoining a rule grid, preserving merged words and source-word bounds."""
    # Must adjoin the ruling: short prose lines fit any grid. Outer boundaries come from the
    # words, since pdfplumber drops a column whose boundary lies beyond the last word.
    grid, opening, closing = columns
    reach = BLANK_BAND * (statistics.median([line["bottom"] - line["top"] for line in band]) or 1.0)
    if band[0]["top"] - closing > reach or opening - band[-1]["bottom"] > reach:
        return None
    start, end = _rule_rows(band, grid, opening)
    rows = band[start:end]
    if len(rows) < MIN_TABULAR_LINES:
        return None
    left, right = min(line["x0"] for line in rows), max(line["x1"] for line in rows)
    inner = [x for x in grid if left + RULE_SNAP < x < right - RULE_SNAP]
    if len(inner) < MIN_RULE_COLUMNS - 2:
        return None
    crop = _line_crop(page, rows)
    words = crop.extract_words() if crop is not None else []
    if not words:
        return None
    xs = [min(word["x0"] for word in words)] + inner + [max(word["x1"] for word in words)]
    found = crop.find_tables({"vertical_strategy": "explicit", "horizontal_strategy": "text",
                              "explicit_vertical_lines": xs})
    if not found:
        return None
    cells = _trim(_table_cells(crop, found[0], xs, words))
    # A real table fills three or more columns on roughly half its rows; prose beside a rule
    # reaches a few percent and belongs in a fixed-width block.
    gridded = sum(1 for row in cells if sum(1 for cell in row if cell.strip()) >= GRID_ROW_COLUMNS)
    if not cells or gridded * GRID_ROW_SHARE < len(cells):
        return None
    return start, end, cells


def _local_caption(page, bbox):
    """Extend a narrow table through a unique adjacent caption beside independent prose."""
    if bbox[2] - bbox[0] >= WIDE_TABLE * page.width:
        return None
    words = page.extract_words(**WORD_GAP)
    if not words:
        return None
    height = statistics.median(word["bottom"] - word["top"] for word in words)
    starts = [word for word in words if word["text"].lower() == "table"
              and bbox[3] <= word["top"] <= bbox[3] + height * BLANK_BAND
              and abs(word["x0"] - bbox[0]) <= height]
    if len(starts) != 1:
        return None
    start = starts[0]
    neighbours = [word for word in words if bbox[1] <= word["top"] <= start["bottom"]
                  and word["x1"] < start["x0"]]
    if len({round(word["top"], 1) for word in neighbours}) < 2:
        return None
    separator = max((max(word["x1"] for word in neighbours) + min(bbox[0], start["x0"])) / 2,
                    start["x0"] - height * 0.5)
    side = page.filter(lambda obj: obj["object_type"] != "char"
                       or (obj["x0"] + obj["x1"]) / 2 >= separator)
    lines = sorted(side.extract_text_lines(**WORD_GAP), key=lambda line: (line["top"], line["x0"]))
    caption = []
    for line in lines:
        if line["top"] < start["top"] - 1e-6:
            continue
        if not caption:
            if not TABLE_CAPTION_RE.match(line["text"]):
                return None
        elif (line["top"] - caption[-1]["bottom"] > height * BLANK_BAND
              or abs(line["x0"] - start["x0"]) > height * 0.5):
            break
        source = [word for word in words if abs(word["top"] - line["top"]) <= height * 0.4]
        left = max((word["x1"] for word in source if word["x1"] <= separator), default=None)
        right = min((word["x0"] for word in source if word["x0"] >= separator), default=None)
        if (any(word["x0"] < separator < word["x1"] for word in source)
                or (left is not None and right is not None and right - left <= height * 0.6)):
            break
        caption.append(line)
    if not caption:
        return None
    bottom = max(line["bottom"] for line in caption)
    # Keep side prose through the last baseline before full-width source flow resumes.
    for word in words:
        if (word["x1"] < separator and word["top"] <= bottom
                and word["bottom"] > bottom):
            bottom = word["bottom"]
    extent = (min(bbox[0], min(line["x0"] for line in caption)), bbox[1],
              max(bbox[2], max(line["x1"] for line in caption)), bottom)
    return extent, caption


def render_page(page, tally: dict, *, preserve_unicode: bool = False,
                found: list[str] | None = None) -> tuple[list[tuple], list[str]]:
    """Render qualified table boxes and preserve the text beside them in column order.
    Omissions seen on this page are added to `found`."""
    page = _structural_page(_pdf_page(page, preserve_unicode=preserve_unicode))
    physical = components(page, found)
    ruled = {i for table in physical for i in table.eligible}
    mathematics = _math_regions(page.filter(lambda obj: obj["object_type"] != "char"
                                            or obj["_source_index"] not in ruled) if ruled else page)
    math_chars = {char["_source_index"] for _, chars, _ in mathematics for char in chars}
    math_bars = [bar for _, _, bars in mathematics for bar in bars]

    def outside_math(obj):
        """Reserve only the characters and source bars owned by displayed math."""
        if obj["object_type"] == "char":
            return obj["_source_index"] not in math_chars
        return not (obj["object_type"] in ("line", "rect") and obj["height"] <= RULE_SNAP
                    and any(abs(obj["top"] - bar["top"]) <= RULE_SNAP
                            and abs(obj["x0"] - bar["x0"]) <= RULE_SNAP
                            and abs(obj["x1"] - bar["x1"]) <= RULE_SNAP for bar in math_bars))

    page = page.filter(outside_math)
    tables = _page_tables(page, physical, [box for box, _, _ in mathematics])
    columns, margins, fixed = _rule_columns(page), [], _fixed_pitch(page.chars)
    regions = [(bbox, (chars, bars), "math") for bbox, chars, bars in mathematics]
    claimed = {i for _, eligible, _ in tables for i in eligible}
    conflicts = []
    for bbox, eligible, result in tables:
        if result is None or result.ambiguous:
            ids = set(eligible)
            for other in conflicts.copy():
                if not other.isdisjoint(ids):
                    ids.update(other)
                    conflicts.remove(other)
            conflicts.append(ids)
            continue
        caption = _local_caption(page, bbox)
        if caption:
            ids = {c["_source_index"] for line in caption[1] for c in line["chars"]}
            if ids.isdisjoint(claimed):
                claimed.update(ids)
                regions.append((caption[0], (result.matrix, caption[1]), "caption"))
                continue
        regions.append((bbox, result.matrix, "table"))
    if conflicts:
        if found is not None:
            found.append(f"Page {page.page_number}: ambiguous table geometry; content preserved as layout text.")
        for ids in conflicts:
            source = page.filter(lambda obj: obj["object_type"] == "char" and obj["_source_index"] in ids)
            lines = source.extract_text_lines(**WORD_GAP)
            bbox = (min(c["x0"] for c in source.chars), min(c["top"] for c in source.chars),
                    max(c["x1"] for c in source.chars), max(c["bottom"] for c in source.chars))
            regions.append((bbox, (source, lines), "layout"))
    counted = set()

    def count_chars(chars):
        """Count unresolved glyphs only at final source-character ownership."""
        for char in chars:
            index = char["_source_index"]
            if index not in counted and char["_unresolved"]:
                tally["dropped"][char["_unresolved"]] += 1
            counted.add(index)

    count_chars(c for c in page.chars if c["_source_index"] in claimed)

    def crop_region(box, *, residual=False):
        """Assign boundary-crossing characters by their centers before clipping geometry."""
        filtered = page.filter(lambda obj: obj["object_type"] != "char" or
                               (_inside(obj, box) and (not residual or
                                (obj["upright"] and obj["_source_index"] not in counted))))
        return _crop(filtered, *box, narrow=residual)

    def text_region(box, next_table=None):
        """Emit residual upright text; rotated stamps and labels stay out of the reading order."""
        crop = crop_region(box, residual=True)
        if crop is None or not any(c["text"].strip() for c in crop.chars):
            return []
        count_chars(crop.chars)
        return _text_region(page, crop, tally, margins, columns,
                            preserve_unicode=preserve_unicode, next_table=next_table, fixed=fixed)

    def object_block(box, cells, kind):
        """Emit one table or math object and account for its source characters once."""
        if kind == "math":
            count_chars(cells[0])
            tally["text_regions"] += 1
            return text_region(box) + [("math", _math_block(*cells, tally, preserve_unicode=preserve_unicode))]
        if kind == "layout":
            tally["text_regions"] += 1
            return [("block", _layout_block(*cells, tally, preserve_unicode=preserve_unicode))] + text_region(box)
        tally["tables"] += 1
        caption = cells[1] if kind == "caption" else None
        grid = cells[0] if caption is not None else cells
        blocks = [("table", _clean_rows(grid, tally, preserve_unicode=preserve_unicode))]
        if caption is not None:
            tally["text_regions"] += 1
            blocks.append(("text", _text_lines(page, caption, tally, margins, preserve_unicode=preserve_unicode)))
        return blocks + text_region(box)

    def render_region(box, items):
        """Partition disjoint columns before carving stacked objects within each column."""
        if not items:
            return text_region(box)
        crop = crop_region(box)
        gutter = detect_gutter(crop.chars, box[2] - box[0]) if crop is not None else None
        if (gutter is not None and all(not (bbox[0] < gutter < bbox[2]) for bbox, _, _ in items)
                and all(bbox[2] - bbox[0] < WIDE_TABLE * (box[2] - box[0]) for bbox, _, _ in items)):
            tally["columns_split"] += 1
            words = crop.extract_words() if any(kind == "caption" for _, _, kind in items) else ()
            local = any(kind == "caption" and any(word["x0"] < gutter < word["x1"]
                        and word["top"] >= bbox[3] for word in words)
                        for bbox, _, kind in items)
            if not local:
                return (render_region((box[0], box[1], gutter, box[3]),
                                      [item for item in items if item[0][2] <= gutter])
                        + render_region((gutter, box[1], box[2], box[3]),
                                        [item for item in items if item[0][0] >= gutter]))
        ordered = sorted(items, key=lambda item: (item[0][1], item[0][0]))
        top, bottom = ordered[0][0][1], ordered[0][0][3]
        group = []
        for item in ordered:
            if item[0][1] >= bottom and group:
                break
            group.append(item)
            bottom = max(bottom, item[0][3])
        next_table = group[0][0] if len(group) == 1 and group[0][2] == "table" else None
        blocks = text_region((box[0], box[1], box[2], top), next_table)
        groups = []
        for item in sorted(group, key=lambda item: item[0][0]):
            if not groups or item[0][0] >= max(other[0][2] for other in groups[-1]):
                groups.append([])
            groups[-1].append(item)
        if len(groups) > 1 and any(len(column) > 1 for column in groups):
            left = box[0]
            for column in groups:
                start = min(item[0][0] for item in column)
                end = max(item[0][2] for item in column)
                blocks += text_region((left, top, start, bottom))
                blocks += render_region((start, top, end, bottom), column)
                left = end
            blocks += text_region((left, top, box[2], bottom))
            return blocks + render_region((box[0], bottom, box[2], box[3]), ordered[len(group):])
        left = box[0]
        for bbox, cells, kind in sorted(group, key=lambda item: item[0][0]):
            blocks += text_region((left, top, bbox[0], bottom))
            blocks += text_region((bbox[0], top, bbox[2], bbox[1]))
            blocks += object_block(bbox, cells, kind)
            blocks += text_region((bbox[0], bbox[3], bbox[2], bottom))
            left = max(left, bbox[2])
        blocks += text_region((left, top, box[2], bottom))
        blocks += render_region((box[0], bottom, box[2], box[3]), ordered[len(group):])
        return blocks

    blocks = render_region(page.bbox, regions)
    # Decoded runs outside the media box have no visible crop.
    remaining = [char for char in page.chars if char["upright"] and char["_source_index"] not in counted
                 and char["text"].strip()]
    if remaining:
        count_chars(remaining)
        tally["text_regions"] += 1
        blocks.append(("text", _clean(extract_text(remaining, **WORD_GAP), tally,
                                      preserve_unicode=preserve_unicode).splitlines()))
    return [block for block in blocks if block[1]], margins


def furniture(margins: list[list[str]]) -> tuple[set[str], set[str]]:
    """(running heads as head_key forms, page numbers) from every page's margin candidates."""
    counts = Counter(head_key(text) for page in margins for text in set(page))
    numbers = {text for page in margins for text in page if PAGE_NUMBER_RE.match(text)}
    heads = {key for key, count in counts.items() if count >= REPEATS_AS_HEAD}
    return heads, numbers


def _traced_layout(page, contents):
    """Track rectangular text clips and the text rise in the same interpreter pass that emits glyphs."""
    states = []

    class Interpreter(PDFPageInterpreter):
        clip = None

        def get_current_state(self):
            return super().get_current_state(), self.clip

        def set_current_state(self, state):
            saved, self.clip = state
            super().set_current_state(saved)

        def dup(self):
            child = super().dup()
            child.clip = self.clip
            return child

        def do_W(self):
            if [part[0] for part in self.curpath] != ["m", "l", "l", "l", "h"]:
                return
            points = [page.point2coord(apply_matrix_pt(self.ctm, part[1:])) for part in self.curpath[:4]]
            if any(x != u and y != v for (x, y), (u, v) in zip(points, points[1:] + points[:1])):
                return
            self.clip = get_bbox_overlap(self.clip or page.bbox, get_bound(points))

        do_W_a = do_W

        def do_TJ(self, seq):
            before = len(self.device.cur_item)
            super().do_TJ(seq)
            states.extend([(self.clip, self.textstate.rise)] * (len(self.device.cur_item) - before))

    source = copy(page.page_obj)
    source.contents = contents
    device = PDFPageAggregatorWithMarkedContent(page.pdf.rsrcmgr, pageno=page.page_number)
    try:
        Interpreter(page.pdf.rsrcmgr, device).process_page(source)
    except Exception as exc:
        raise PdfminerException(exc) from exc
    page._layout = device.get_result()
    # Without LAParams pdfplumber visits glyphs in emission order, including nested forms.
    for char, (clip, rise) in zip(page.chars, states, strict=True):
        if clip is not None:
            char["_clip"] = clip
        if rise:
            # pdfminer moves the box of a raised glyph, but not its origin.
            a, b, c, d, x, y = char["matrix"]
            char["matrix"], char["_rise"] = (a, b, c, d, x + rise * c, y + rise * d), rise


def _late_trailers(document):
    """Read the tables again when an object follows a trailer at once, which pdfminer takes for no trailer."""
    parser = document._parser
    if parser.fallback or all(table.get_trailer() for table in document.xrefs):
        return
    handle, tables = parser.do_keyword, []

    def do_keyword(position, word):
        """Hand out a trailer that waits below `N G obj`."""
        if word is KWD(b"obj") and len(parser.curstack) == 3 and isinstance(parser.curstack[0][1], dict):
            parser.add_results(parser.pop(3)[0])
        else:
            handle(position, word)

    parser.do_keyword = do_keyword
    try:
        document.read_xref_from(parser, document.find_xref(parser), tables)
    except (PSException, RecursionError):
        return                      # the tables behind the trailer are damaged; the ones before it stay
    finally:
        parser.do_keyword = handle
    document.xrefs[:] = tables


def _named_codes(manager):
    """Correct each loaded font by the glyph names of its encoding, where pdfminer guesses or gives U+FFFD."""
    load, done = manager.get_font, set()

    def get_font(objid, spec):
        font = load(objid, spec)
        if objid in done:
            return font
        if objid:
            done.add(objid)
        encoding, letters = resolve1(spec.get("Encoding")), getattr(font, "cid2unicode", None)
        if letters is None or not isinstance(encoding, dict):
            return font
        mapped, names, code = getattr(font.unicode_map, "cid2unichr", {}), {}, 0
        for item in list_value(encoding.get("Differences", [])):
            if isinstance(item, int):
                code = item
            elif isinstance(item, PSLiteral):
                names[code] = item.name
                code += 1
        # A TeX font without letters holds signs, and these stand at the codes of the base encoding.
        kept = () if any(code < 128 and chr(code).isalpha() for code in names) else TEX_SIGNS
        for code, name in names.items():
            try:
                letter = name2unicode(name)
            except (KeyError, ValueError):
                # pdfminer keeps the letter of the base encoding; old TeX fonts name ASCII codes `a49` for `1`.
                if code > 127 and name != ".notdef" and code not in kept:
                    letters.pop(code, None)
            else:
                if mapped.get(code) in ("", "\0", "\ufffd"):
                    mapped[code] = letter
        return font

    manager.get_font = get_font


_GLYPH = ("adv", "height", "matrix", "mcid", "size", "tag", "upright", "width", "x0", "x1", "y0", "y1", "fontname")


def _char_objects(page):
    """Copy glyph attributes as they are; pdfplumber searches each one for references, and glyphs hold none."""
    general = page.process_object
    left, top = page.mediabox[:2]

    def convert(item):
        if type(item) is not LTChar or isinstance(item.fontname, bytes):
            return general(item)
        char = {key: getattr(item, key) for key in _GLYPH}
        char["object_type"], char["page_number"], char["text"] = "char", page.page_number, item.get_text()
        char["ncs"] = resolve_and_decode(item.ncs.name)
        state = item.graphicstate
        for key, value in (("stroking_color", state.scolor), ("non_stroking_color", state.ncolor)):
            char[key] = value if isinstance(value, tuple) else (value,)
        char["top"], char["bottom"] = page.height - item.y1 + top, page.height - item.y0 + top
        char["doctop"] = page.initial_doctop + char["top"]
        if left:
            char["x0"], char["x1"] = item.x0 + left, item.x1 + left
        return char

    page.process_object = convert


def _low_octal(data: bytes) -> bytes:
    """Write octal escapes above 377 as PDF programs read them, without the overflow bit; pdfminer refuses the page."""
    if not re.search(rb"\\[4-7][0-7]{2}", data):
        return data
    return re.sub(rb"(?s)\\(?:[^4-7]|([4-7])(?=[0-7]{2}))",
                  lambda escape: b"\\%d" % (int(escape[1]) - 4) if escape[1] else escape[0], data)


def _repair_forms(resources):
    """Repair the octal escapes of every form that these resources reach, once for each form; tell whether one moves text."""
    waiting, rises = [resources], False
    while waiting:
        for item in dict_value(dict_value(waiting.pop()).get("XObject", {})).values():
            form = resolve1(item)
            if not isinstance(form, PDFStream) or form.attrs.get("Subtype") is not LIT("Form") or hasattr(form, "_repaired"):
                continue
            form._repaired = True
            waiting.append(form.attrs.get("Resources", {}))
            try:
                form.data = _low_octal(form.get_data())
            except Exception:       # damaged data raises any error; pdfminer refuses the page if it draws this form
                continue
            rises |= b"Ts" in form.data
    return rises


def _inline_layout(page, found):
    """Recover text clips and repair page contents for pdfminer layout only: octal escapes, false JPEG terminators."""
    _char_objects(page)
    traced = _repair_forms(page.page_obj.resources)
    original = page.page_obj.contents
    contents = list(original)
    notice = "Page %d: inline image data may stand in the text." % page.page_number
    for index, item in enumerate(original):
        stream = stream_value(item)
        data = stream.get_data()
        traced |= b"W" in data and b"re" in data or b"Ts" in data
        repaired = _low_octal(data)
        if repaired != data:
            contents[index] = copy(stream)
            contents[index].data = data = repaired
        if b"\xff\xd8" not in data or b"BI" not in data or data.count(b"EI") < 2:
            continue
        # Normalize CRLF only for framing, preserving offsets into the original stream.
        framed = re.sub(rb"ID\r\n(?=\xff\xd8)", b" ID ", data)
        layout = None
        try:
            for record in iter_content([{"source": {}, "data": framed}], InspectionContext(), {},
                                       resolve_color=lambda name: None, version=(1, 7), decode=None):
                if record["operator"] != "BI" or record["attributes"].get("Filter") not in (
                        "/DCT", "/DCTDecode", ["/DCT"], ["/DCTDecode"]):
                    continue
                start, end = record["payload_span"]
                for match in re.finditer(rb"EI(?=\s)", data[start:end]):
                    if layout is None:
                        layout = bytearray(data)
                    layout[start + match.start()] = 0
        except (ContentError, InspectionLimit, UnicodeDecodeError):
            found += [notice] * (notice not in found)
            continue
        if layout is not None:
            contents[index] = copy(stream)
            contents[index].data = bytes(layout)
    if traced or contents != original:
        _traced_layout(page, contents)
    add_form_values(page, found, lambda: components(_structural_page(_pdf_page(page))))
