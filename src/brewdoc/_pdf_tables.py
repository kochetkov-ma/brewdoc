"""Reconstruct local ruled components before joining glyphs into words."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from statistics import median, multimode

from pdfplumber.table import DEFAULT_SNAP_TOLERANCE
from pdfplumber.utils import extract_words

Box = tuple[float, float, float, float]
SNAP = DEFAULT_SNAP_TOLERANCE
SUBSCRIPT = 0.75  # Font size relative to the body of a cell.
CELL_GAP = 0.2  # Maximum within-word gap in em.
WORD_GAP = {"x_tolerance_ratio": 0.15}  # Preserve tight TeX word gaps.


@dataclass
class Resolved:
    matrix: list[list[str]]
    owned: list[dict[int, tuple[int, ...]]]
    ambiguous: bool

    @classmethod
    def checked(cls, matrix, owned, eligible, ambiguous=False) -> Resolved:
        """Require one destination for each eligible source glyph."""
        assigned = [i for row in owned for ids in row.values() for i in ids]
        return cls(matrix, owned, ambiguous or len(assigned) != len(eligible) or set(assigned) != eligible)


@dataclass
class Component:
    cells: list[Box]
    xs: list[float]
    ys: list[float]
    eligible: frozenset[int]
    glyphs: dict[Box, list]
    ambiguous: bool = False
    resolved: Resolved | None = None

    @property
    def bbox(self) -> Box:
        return self.xs[0], self.ys[0], self.xs[-1], self.ys[-1]


def _centre(char):
    """Use visible ink when a clipping rectangle cuts through a glyph."""
    left, top, right, bottom = char["x0"], char["top"], char["x1"], char["bottom"]
    clip = char.get("_clip")
    if clip and clip[0] < right and left < clip[2] and clip[1] < bottom and top < clip[3]:
        left, top = max(left, clip[0]), max(top, clip[1])
        right, bottom = min(right, clip[2]), min(bottom, clip[3])
    return (left + right) / 2, (top + bottom) / 2


def _intervals(cells, axis):
    return sorted({cell[i] for cell in cells for i in (axis, axis + 2)})


def _connected(cells):
    """Join opposite sides only where their covered intervals overlap."""
    sides = defaultdict(list)
    neighbours = defaultdict(set)
    for cell in cells:
        for side in range(4):
            axis = 1 - side % 2
            for other in sides[side ^ 2, cell[side]]:
                if cell[axis] < other[axis + 2] and other[axis] < cell[axis + 2]:
                    neighbours[cell].add(other)
                    neighbours[other].add(cell)
            sides[side, cell[side]].append(cell)
    visited = set()
    for cell in cells:
        if cell in visited or cell not in neighbours:
            continue
        pending, group = [cell], set()
        while pending:
            item = pending.pop()
            if item not in group:
                group.add(item)
                pending.extend(neighbours[item] - group)
        visited.update(group)
        yield sorted(group, key=lambda box: (box[1], box[0]))


def _separate_rules(page, cells, axis):
    """Undo snapping across gaps between multi-cell rules where perpendiculars also stop."""
    along = 1 - axis
    axes = (("x0", "x1", "h"), ("top", "bottom", "v"))
    near, far, cross = axes[axis]
    low, high, _ = axes[along]
    bars = defaultdict(set)
    for obj in page.rects + page.lines:
        if obj[far] - obj[near] <= SNAP < obj[high] - obj[low]:
            bars[obj[low], obj[high]].add((obj[near], obj[far]))
    for (left, right), spans in bars.items():
        ordered = sorted(spans)
        for (start, before), (after, end) in pairwise(ordered):
            if not 0 < after - before <= SNAP:
                continue
            if any(e["orientation"] == cross and left - SNAP <= e[low] <= right + SNAP
                   and e[near] < before and e[far] > after for e in page.edges):
                continue
            affected = [i for i, c in enumerate(cells) if left - SNAP <= c[along] and c[along + 2] <= right + SNAP
                        and (start < c[axis] < end or start < c[axis + 2] < end)]
            if not any(left + SNAP < cells[i][along] < right - SNAP for i in affected):
                continue
            for i in affected:
                box = list(cells[i])
                if start < box[axis + 2] < end:
                    box[axis + 2] = (start + before) / 2
                else:
                    box[axis] = (after + end) / 2
                cells[i] = tuple(box)


def _physical_cells(page):
    """Keep independent explicit outlines intact, including overlapping source claims."""
    outlines = [(r["x0"], r["top"], r["x1"], r["bottom"]) for r in page.rects
                if r.get("stroke") and min(r["width"], r["height"]) > SNAP]
    if outlines and len(outlines) == len(page.rects) and not page.lines and not page.curves:
        return sorted(set(outlines)), []
    # A standalone stroked box separated from filled rules must not snap onto them.
    separate = set()
    if outlines:
        separate = {box for box in outlines if not any(
            edge["object_type"] != "rect_edge" or not edge.get("stroke")
            for edge in page.edges if edge["x0"] < box[2] and edge["x1"] > box[0]
            and edge["top"] < box[3] and edge["bottom"] > box[1])}
        if separate:
            page = page.filter(lambda obj: obj["object_type"] != "rect"
                               or (obj["x0"], obj["top"], obj["x1"], obj["bottom"]) not in separate)
    finder = page.debug_tablefinder()
    for axis in (0, 1):
        _separate_rules(page, finder.cells, axis)
    return sorted(set(finder.cells) | separate), finder.edges


def _local_cells(cells):
    """Remove enclosing frames without dropping their descendants or siblings."""
    xs = {x: i for i, x in enumerate(_intervals(cells, 0))}
    ys = {y: i for i, y in enumerate(_intervals(cells, 1))}
    for left, top, right, bottom in cells:
        if xs[right] == xs[left] + 1 and ys[bottom] == ys[top] + 1:
            yield left, top, right, bottom
            continue
        inner = [c for c in cells if left <= c[0] and top <= c[1] and right >= c[2] and bottom >= c[3]
                 and c != (left, top, right, bottom)]
        if len(inner) < 2 or not any(_connected(inner)):
            yield left, top, right, bottom
        elif all(c[3] == bottom for c in inner) and any(c[1] == bottom for c in cells):
            # A row of nested header cells may cover only the centre of its enclosing band.
            tier = min(c[1] for c in inner)
            if tier > top:
                yield left, top, right, tier
            start, end = min(c[0] for c in inner), max(c[2] for c in inner)
            if left < start:
                yield left, tier, start, bottom
            if right > end:
                yield end, tier, right, bottom


def _assign(cells, positions):
    """Index the physical footprint by row before selecting source glyphs."""
    ys = _intervals(cells, 1)
    indices = {y: index for index, y in enumerate(ys)}
    rows = [[] for _ in ys]
    for cell in cells:
        for index in range(indices[cell[1]], indices[cell[3]]):
            rows[index].append(cell)
    glyphs = defaultdict(list)
    for x, y, char in positions:
        for cell in rows[bisect_right(ys, y) - 1]:
            if cell[0] <= x < cell[2]:
                glyphs[cell].append(char)
    return glyphs


def _lines(chars):
    """Cluster glyphs on a baseline before testing for repeated field alignments."""
    lines = []
    for char in sorted(chars, key=lambda c: (c["bottom"], c["x0"])):
        if not char["upright"] or not char["text"].strip():
            continue
        if not lines or char["bottom"] - lines[-1][0]["bottom"] > char["size"] * 0.4:
            lines.append([])
        lines[-1].append(char)
    return [sorted(line, key=lambda c: c["x0"]) for line in lines]


def _runs(line):
    """A gap wider than an em separates potential fields on an unruled baseline."""
    groups = []
    for char in line:
        if not groups or char["x0"] - groups[-1][-1]["x1"] > char["size"]:
            groups.append([])
        groups[-1].append(char)
    return [(g[0]["x0"], g[-1]["x1"]) for g in groups]


def _aligned(first, second):
    return min(abs(first[0] - second[0]), abs(first[1] - second[1]),
               abs(sum(first) - sum(second)) / 2) <= SNAP


def _open_body(positions, edges, xs, top, bottom):
    """Keep contiguous glyphs together across inferred cuts, never across active rules."""
    dividers = [e for e in edges if e["orientation"] == "v" and e["x0"] in xs]
    lines = _lines(c for x, y, c in positions if top <= y < bottom)
    centers = {}
    for line in lines:
        for word in extract_words(line, **WORD_GAP, return_chars=True):
            left, right = word["x0"], word["x1"]
            if bisect_right(xs, left) == bisect_right(xs, right):
                continue
            mid = (word["top"] + word["bottom"]) / 2
            if any(left < e["x0"] < right and e["top"] <= mid < e["bottom"] for e in dividers):
                continue
            for char in word["chars"]:
                centers[char["_source_index"]] = (left + right) / 2
    return [(centers.get(c["_source_index"], x), y, c) for x, y, c in positions]


def _extend(cells, edges, positions, others):
    """Admit open rows only along continuing dividers or a matching closing rule."""
    xs, ys = _intervals(cells, 0), _intervals(cells, 1)
    left, right, top, bottom = xs[0], xs[-1], ys[0], ys[-1]
    horizontal = [e for e in edges if e["orientation"] == "h"
                  and e["x0"] <= left + SNAP and e["x1"] >= right - SNAP]
    closing = min((e["top"] for e in horizontal if e["top"] > bottom + SNAP), default=None)
    tails = [e["bottom"] for e in edges if e["orientation"] == "v" and e["x0"] in xs
             and e["top"] <= bottom + SNAP and e["bottom"] > bottom + SNAP]
    end = max(tails, default=bottom)
    if closing and (end >= closing - SNAP or not tails):
        end = closing
    if end > bottom and not any(c[0] < right and c[2] > left and bottom <= c[1] < end for c in others):
        lines = _lines(c for x, y, c in positions if left <= x < right and bottom <= y < end)
        records = [_runs(line) for line in lines]
        supported = [line for line in records if len({bisect_right(xs, x) for x, _ in line}) >= 2]
        if len(supported) >= 2 and (tails or (
                len(supported) == len(lines) and all(_aligned(a, b) for a, b in zip(*supported[:2])))):
            cells.extend((x, bottom, stop, end) for x, stop in pairwise(xs))
    ys = _intervals(cells, 1)
    bounds = [(e["x0"], e["x1"]) for e in horizontal if e["top"] in (top, bottom, ys[-1])]
    if len(bounds) >= 2:
        start, end = max(b[0] for b in bounds), min(b[1] for b in bounds)
        if abs(start - left) <= SNAP:
            start = left
        if abs(end - right) <= SNAP:
            end = right
        for y, stop in pairwise(ys):
            band = [c for c in cells if c[1] <= y and c[3] >= stop]
            rules = [e for e in horizontal if e["top"] in (y, stop)]
            if not band or (len(rules) < 2 and y < bottom):
                continue
            for a, b in ((start, min(c[0] for c in band)), (max(c[2] for c in band), end)):
                if b - a > SNAP and not any(c[0] < b and c[2] > a and c[1] < stop and c[3] > y for c in others):
                    cells.append((a, y, b, stop))
    if ys[-1] > bottom and _intervals(cells, 0) == xs:
        # Exterior fields repeat on the same record baselines as the open body.
        neighbours = [c for c in others if c[1] < ys[-1] and c[3] > top]
        low = max((c[2] for c in neighbours if c[2] <= left), default=float("-inf"))
        high = min((c[0] for c in neighbours if c[0] >= right), default=float("inf"))
        lines = _lines(c for x, y, c in positions if low <= x < high and top <= y < ys[-1])
        runs = [_runs(line) for line in lines if any(left <= c["x0"] < right for c in line)]
        for side in (0, 1):
            fields = [[r for r in row if (r[1] < left if not side else r[0] > right)] for row in runs]
            fields = [row for row in fields if row]
            if len(fields) < 2 or not all(len(row) == len(fields[0]) for row in fields):
                continue
            columns = list(zip(*fields))
            if not all(any(_aligned(column[0], item) for item in column[1:]) for column in columns):
                continue
            spans = [(min(a for a, _ in column), max(b for _, b in column)) for column in columns]
            if any(a[1] >= b[0] for a, b in pairwise(spans)):
                continue
            cuts = [right if side else spans[0][0]]
            cuts.extend((a[1] + b[0]) / 2 for a, b in pairwise(spans))
            cuts.append(spans[-1][1] if side else left)
            cells.extend((a, y, b, stop) for a, b in pairwise(cuts) for y, stop in pairwise(ys))
    if ys[-1] > bottom:
        return _open_body(positions, edges, xs, bottom, ys[-1])
    return positions


def _partial_tiers(cells, edges, positions):
    """Split a band only when a divider changes coverage between populated tiers."""
    xs = set(_intervals(cells, 0)[1:-1])
    verticals = [(e["x0"], e["top"], e["bottom"]) for e in edges
                 if e["orientation"] == "v" and e["x0"] in xs]
    bands = defaultdict(list)
    for cell in cells:
        bands[cell[1], cell[3]].append(cell)
    for (top, bottom), band in bands.items():
        partial = [(x, y, stop) for x, y, stop in verticals
                   if (top + SNAP < y < bottom - SNAP or top + SNAP < stop < bottom - SNAP)
                   and any(c[0] < x < c[2] for c in band)]
        if not partial:
            continue
        tiers = []
        for y in sorted({y for x, y, c in positions if top <= y < bottom and c["text"].strip()
                         and any(cell[0] <= x < cell[2] for cell in band)}):
            dividers = sorted(x for x, start, stop in partial if start <= y < stop)
            if not tiers or tiers[-1][1] != dividers:
                start = max(v for _, a, b in partial for v in (a, b) if v <= y) if tiers else top
                tiers.append((start, dividers))
        if not tiers or not any(dividers for _, dividers in tiers):
            continue
        for cell in band:
            left, _, right, _ = cell
            cells.remove(cell)
            for (y, dividers), (stop, _) in zip(tiers, [*tiers[1:], (bottom, [])]):
                cuts = [left, *(x for x in dividers if left < x < right), right]
                cells.extend((a, y, b, stop) for a, b in pairwise(cuts))


def _aligned_fields(cells, glyphs):
    """Require two independent records with aligned, disjoint runs inside the same column."""
    by_span = defaultdict(list)
    xs = _intervals(cells, 0)
    for cell in cells:
        if any(cell[0] < x < cell[2] for x in xs):
            continue
        chars = glyphs.get(cell, ())
        lines = _lines(chars)
        if len(lines) == 1 and len(runs := _runs(lines[0])) == 2:
            # Explicit space glyphs are part of the text, not an alignment gap.
            spaces = sum(c["width"] for c in chars if not c["text"].strip()
                         and runs[0][1] <= c["x0"] < runs[1][0])
            if runs[1][0] - runs[0][1] - spaces > lines[0][0]["size"]:
                by_span[cell[0], cell[2]].append((cell, runs))
    for group in by_span.values():
        if len(group) < 2:
            continue
        left, right = zip(*(runs for _, runs in group))
        low, high = max(span[1] for span in left), min(span[0] for span in right)
        if low >= high or not all(_aligned(a[0], span) for a in (left, right) for span in a[1:]):
            continue
        split = (low + high) / 2
        for cell, _ in group:
            cells.remove(cell)
            cells.extend(((cell[0], cell[1], split, cell[3]), (split, cell[1], cell[2], cell[3])))


def components(page) -> list[Component]:
    """Discover side-connected grids without counting rejected candidates."""
    cells, edges = _physical_cells(page)
    if not cells:
        return []
    positions = [(*_centre(char), char) for char in page.chars]
    found = []
    local = list(_local_cells(cells))
    for group in _connected(local):
        if len(_intervals(group, 0)) < 3:
            continue
        # A partial box above the grid with an unrelated side is an independent label.
        if group[0][3] == group[1][1] and group[0][0] not in _intervals(group[1:], 0):
            group.pop(0)
        local_positions = _extend(group, edges, positions, local)
        _partial_tiers(group, edges, local_positions)
        glyphs = _assign(group, local_positions)
        before = len(group)
        _aligned_fields(group, glyphs)
        if len(group) != before:
            glyphs = _assign(group, local_positions)
        xs, ys = _intervals(group, 0), _intervals(group, 1)
        occupied = {cell for cell, chars in glyphs.items() if any(c["text"].strip() for c in chars)}
        columns = {cell[0] for cell in occupied}
        if len(columns) < 2:
            continue
        if len(ys) > 2 and len({cell[1] for cell in occupied}) == 1:
            lines = _lines(c for chars in glyphs.values() for c in chars)
            if not any(len(_runs(line)) >= 2 for line in lines):
                continue
        # A legend over plotted curves occupies only a corner of the axis grid.
        if len(occupied) * 2 < len(group) and any(
                sum(curve["x0"] < x < curve["x1"] for x in xs[1:-1]) >= 2
                and sum(curve["top"] < y < curve["bottom"] for y in ys[1:-1]) >= 2 for curve in page.curves):
            continue
        eligible = frozenset(c["_source_index"] for chars in glyphs.values() for c in chars if c["text"].strip())
        component = Component(group, xs, ys, eligible, glyphs)
        for other in found:
            if not other.eligible.isdisjoint(eligible):
                component.ambiguous = other.ambiguous = True
        found.append(component)
    return sorted(found, key=lambda item: (item.bbox[1], item.bbox[0]))


def _cuts_word(chars, edge):
    """Check both ink and tight gaps where an outer edge could detach a word fragment."""
    near = []
    for char in chars:
        if char["x0"] < edge < char["x1"]:
            return True
        gap = char["size"] * CELL_GAP
        if char["x0"] - gap <= edge <= char["x1"] + gap:
            near.append(char)
    return any(a["x1"] <= edge <= b["x0"] and b["x0"] - a["x1"] <= max(a["size"], b["size"]) * CELL_GAP
               for line in _lines(near) for a, b in pairwise(line))


def _paired_split(bands, captioned: bool) -> float | None:
    """Require two consistently aligned fields wrapping inside each ruled body interval."""
    if not all(bands):
        return None
    header = _lines(bands[0])
    if len(header) != 1 or len(heads := _runs(header[0])) != 2:
        return None
    body = [c for band in bands[1:] for c in band]
    if not captioned:
        fonts = {c["fontname"] for c in header[0]}
        dominant = multimode(c["fontname"] for c in body)
        if len(fonts) != 1 or len(dominant) != 1 or dominant[0] in fonts:
            return None
    em = median(c["size"] for c in body)
    max_pitch = 1.25 * median(c["height"] for c in body)
    low, high = heads[0][1], heads[1][0]
    tails = []
    for band in bands[1:]:
        lines = _lines(band)
        if len(lines) < 2 or any(b[0]["bottom"] - a[0]["bottom"] > max_pitch
                                 for a, b in pairwise(lines)):
            return None
        active = heads
        for index, line in enumerate(lines):
            runs = _runs(line)
            if index >= 2 and len(runs) == 1:
                active = [head for head in active if abs(runs[0][0] - head[0]) <= SNAP]
                tails.append(runs[0])
            if len(runs) != len(active) or any(abs(run[0] - head[0]) > SNAP for run, head in zip(runs, active)):
                return None
            if len(runs) == 2:
                low, high = max(low, runs[0][1]), min(high, runs[1][0])
    split = (low + high) / 2
    if high - low <= em or any(a < split < b for a, b in tails):
        return None
    return split


def paired_component(page, bbox, ys, captioned) -> Component | None:
    """Admit whole glyphs within ruled bands before assigning them to paired fields."""
    left, top, right, bottom = bbox
    positions = []
    bands = [[] for _ in ys[1:]]
    ink = [c for c in page.chars if c["text"].strip() and c["top"] < bottom and c["bottom"] > top]
    if any(c["x0"] < right and c["x1"] > left and (c["top"] < top or c["bottom"] > bottom) for c in ink):
        return None
    if _cuts_word(ink, left) or _cuts_word(ink, right):
        return None
    for char in page.chars:
        x, y = _centre(char)
        if left <= x < right and top <= y < bottom:
            positions.append((x, y, char))
            if char["text"].strip():
                band = bisect_right(ys, y) - 1
                if not char["upright"] or char["top"] < ys[band] or char["bottom"] > ys[band + 1]:
                    return None
                bands[band].append(char)
    split = _paired_split(bands, captioned)
    if split is None or any(c["x0"] < split < c["x1"] for band in bands for c in band):
        return None
    xs = [left, split, right]
    cells = [(x, y, stop, end) for y, end in pairwise(ys) for x, stop in pairwise(xs)]
    eligible = frozenset(c["_source_index"] for _, _, c in positions if c["text"].strip())
    return Component(cells, xs, ys, eligible, _assign(cells, positions))


def _records(cells, table, one_per_band=False):
    """Partition independently populated baselines, retaining centred stubs and wraps."""
    fields = defaultdict(list)
    for cell in cells:
        chars = table.glyphs.get(cell, ())
        column = table.xs.index(cell[0])
        # A broad band may omit the body dividers of its closed header.
        if column == 0 and cell[2] == table.xs[-1] and len(lines := _lines(chars)) > 1:
            runs = [_runs(line) for line in lines]
            if sum(len(row) >= 2 for row in runs) >= 2:
                for line, spans in zip(lines, runs):
                    for left, right in spans:
                        index = bisect_right(table.xs[1:-1], left + SNAP)
                        fields[index].extend(c for c in line if left <= c["x0"] < right)
                continue
        fields[column].extend(c for c in chars if c["text"].strip())
    if one_per_band:
        return [fields]
    starts = {c["_source_index"]: col for col, chars in fields.items() for c in chars}
    lines = _lines(c for chars in fields.values() for c in chars)
    rows = []
    for line in lines:
        groups = defaultdict(list)
        for char in line:
            groups[starts[char["_source_index"]]].append(char)
        rows.append(groups)
    anchors = [i for i, row in enumerate(rows) if len(row) >= 2]
    if len(anchors) < 2:
        return [fields]
    # Tightly wrapped centred headings lack the repeated field edges of a data band.
    height = median(c["size"] for line in lines for c in line)

    def independent(a, b):
        common = rows[a].keys() & rows[b].keys()
        if lines[b][0]["bottom"] - lines[a][0]["bottom"] > height * 1.25:
            return len(common) >= 2 or any(_aligned((rows[a][col][0]["x0"], rows[a][col][-1]["x1"]),
                                                    (rows[b][col][0]["x0"], rows[b][col][-1]["x1"])) for col in common)
        if len(common) < 2:
            return any(abs(rows[a][col][0]["x0"] - rows[b][col][0]["x0"]) <= height / 100
                       for col in common)
        # Compare tightly set records at sub-glyph precision to allow PDF coordinate rounding.
        return sum(min(abs(rows[a][col][0]["x0"] - rows[b][col][0]["x0"]),
                       abs(rows[a][col][-1]["x1"] - rows[b][col][-1]["x1"])) <= height / 100
                   for col in common) >= 2

    if not any(independent(a, b) for a, b in pairwise(anchors)):
        return [fields]
    data = [rows[i] for i in anchors]
    records = dict(zip(anchors, data))
    for i, row in enumerate(rows):
        if i in records:
            continue
        col, chars = next(iter(row.items()))
        prev = bisect_right(anchors, i) - 1
        if all("bold" in c["fontname"].lower() for c in chars):
            records[i] = row
            continue
        if all(col not in record for record in data):
            prev = 0
        elif prev < 0 or (prev + 1 < len(data) and (col not in data[prev] or
                lines[i][0]["bottom"] - lines[i - 1][0]["bottom"] > 2 * height
                and lines[anchors[prev + 1]][0]["bottom"] - lines[i][0]["bottom"] <= 2 * height)):
            prev += 1
        data[prev][col].extend(chars)
    for col, chars in fields.items():
        data[0][col].extend(c for c in chars if not c["upright"])
    return [records[i] for i in sorted(records)]


def _cell_text(chars, spaces):
    """Font changes shift tops within one baseline. Keep script gaps relative to its body size."""
    def spaced(line):
        # A narrow printed space still separates words. A script may occupy a reserved gap.
        markers = []
        for a, b in pairwise(line):
            start, stop = a["_source_index"] + 1, b["_source_index"]
            if start < stop and all(i in spaces for i in range(start, stop)):
                markers.append(spaces[start])
        return line + markers

    rotated = [c["matrix"][1] > 0 for c in chars if not c["upright"]]
    if rotated:
        words = extract_words(spaced(chars), x_tolerance_ratio=CELL_GAP, char_dir_rotated="btt" if all(rotated) else None)
    else:
        words = []
        lines = _lines(chars)
        script_limit = SUBSCRIPT * max(c["size"] for c in chars)
        for line in list(lines):
            if max(c["size"] for c in line) >= script_limit:
                continue
            # An isolated script belongs to the nearest overlapping body baseline.
            adjacent = [row for row in lines if row is not line and any(
                c["size"] >= script_limit and c["top"] < line[0]["bottom"] and line[0]["top"] < c["bottom"]
                for c in row)]
            if adjacent:
                closest = min(adjacent, key=lambda row: abs(row[0]["bottom"] - line[0]["bottom"]))
                closest.extend(line)
                lines.remove(line)
        for line in lines:
            height = max(c["size"] for c in line)
            words.extend(extract_words(spaced(sorted(line, key=lambda c: c["x0"])),
                                       x_tolerance=height * CELL_GAP, y_tolerance=height))
    return " ".join(word["text"] for word in words)


def resolve(page, table: Component, fold_subscripts, *, one_per_band=False) -> Resolved:
    """Rebuild words only from glyphs assigned to a single final cell."""
    bands = defaultdict(list)
    spaces = {c["_source_index"]: c for group in table.glyphs.values() for c in group if c["text"].isspace()}
    for cell in table.cells:
        bands[cell[1]].append(cell)
    matrix, owned = [], []
    for top in sorted(bands):
        for record in _records(bands[top], table, one_per_band):
            row, ids = [""] * (len(table.xs) - 1), {}
            for col, chars in record.items():
                if not chars:
                    continue
                text = _cell_text(chars, spaces)
                folded = fold_subscripts(page, table.bbox, text, chars)
                if folded != text and (folded == text[:1] + "^" + text[1:]
                                       or len(folded.split()) < len(text.split()) and len(_lines(chars)) == 1):
                    text = folded
                row[col] = text
                ids[col] = tuple(c["_source_index"] for c in chars)
            matrix.append(row)
            owned.append(ids)
    return Resolved.checked(matrix, owned, table.eligible, table.ambiguous)
