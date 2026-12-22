"""Text lines of a PDF page: glyphs on one baseline, the gaps between them and their text."""

from __future__ import annotations

import re
import statistics
import unicodedata
from bisect import bisect_left
from collections import defaultdict
from itertools import groupby, pairwise

from pdfplumber.utils import extract_text, extract_words
from pdfplumber.utils.text import LIGATURES

from brewdoc.common import _ascii_notation, _script_text, sanitise

WORD_GAP = {"x_tolerance_ratio": 0.15}  # Preserve tight TeX word gaps.
WIDE_GAP = 2.5           # an inter-word gap this many space-widths wide is a column boundary
MIN_WIDE_GAPS = 2        # a tabular line has at least this many of them
DEFAULT_SPACE = 2.5      # the space width assumed when a region has no gap to measure
MARGIN_BAND = 0.08       # the share of page height a running head or folio sits in
SUBSCRIPT = 0.75           # a smaller glyph is a script or a note mark, relative to the body of its line
MARK = 0.92                # a raised mark that touches its word may be this large
BULLETS = "\u2022\u25cf\u25cb\u25aa\u25a0\u25e6\u2023"
_MIRROR = str.maketrans("()[]{}<>\u00ab\u00bb", ")(][}{><\u00bb\u00ab")


def _baseline(char):
    """Text origin from the page top: glyph boxes differ by font descent, origins do not."""
    matrix = char.get("matrix")
    return -matrix[5] if matrix else char["bottom"]


def _lines(chars, bars=()):
    """Cluster glyphs around the origins that carry most ink, then return scripts and tall delimiters to them."""
    body, tall, ink = [], [], defaultdict(float)
    for char in chars:
        if not char["upright"] or not char["text"].strip():
            continue
        if "CMEX" in char["fontname"]:
            tall.append(char)
            continue
        base = round(_baseline(char), 1)
        body.append((base, char))
        ink[base, round(char["size"], 1)] += char["size"]
    anchors = []
    for base, size in sorted(ink, key=lambda k: (-ink[k], k)):
        spot = bisect_left(anchors, base)
        if all(abs(base - a) > size * 0.4 for a in anchors[max(0, spot - 1):spot + 1]):
            anchors.insert(spot, base)
    lines, home = [[] for _ in anchors], {}
    for base, char in body:
        line = home.get(base)
        if line is None:
            spot = bisect_left(anchors, base)
            line = home[base] = lines[min(range(max(0, spot - 1), min(len(anchors), spot + 1)),
                                          key=lambda i: abs(anchors[i] - base))]
        line.append(char)
    lost = defaultdict(list)
    for char in tall:
        # These glyphs hang from their origin; the line they enclose sits up to two em below it.
        hosts = [(abs(anchor - _baseline(char) - 0.8 * char["size"]), i) for i, anchor in enumerate(anchors)
                 if 0 <= anchor - _baseline(char) <= 2 * char["size"]
                 and any(-char["size"] <= c["x0"] - char["x1"] <= char["size"] or -char["size"] <= char["x0"] - c["x1"] <= char["size"]
                         for c in lines[i] if c["size"] >= SUBSCRIPT * char["size"])]
        lines[min(hosts)[1]].append(char) if hosts else lost[round(_baseline(char), 1)].append(char)
    lines = [sorted(line, key=lambda c: c["x0"]) for line in lines if line]
    if lost:
        lines += [sorted(line, key=lambda c: c["x0"]) for line in lost.values()]
        lines.sort(key=lambda line: statistics.median(map(_baseline, line)))
    return _attach_scripts(lines, bars)


def _marks(run, host, size):
    """A raised run that touches its word is a mark even when it is nearly as large as the text."""
    return (size <= MARK * host["size"] and 0.1 * host["size"] <= _baseline(host) - _baseline(run[0]) <= 0.6 * host["size"]
            and (-0.2 * host["size"] <= run[0]["x0"] - host["x1"] <= 0.15 * host["size"]
                 or 0 <= host["x0"] - run[-1]["x1"] <= 0.6 * host["size"]))


def _attach_scripts(lines, bars=()):
    """Move a small run to the neighbouring line whose larger glyph it overlaps and follows."""
    moved = [[] for _ in lines]

    def plain(bar, size):
        """A bar divides two plain parts only when no larger sign stands over or under it."""
        return not any((c["size"] > 1.05 * size or "CMEX" in c["fontname"]) and bar["x0"] - 1 <= (c["x0"] + c["x1"]) / 2 <= bar["x1"] + 1
                       and abs((c["top"] + c["bottom"]) / 2 - bar["top"]) <= size * (2 if "CMEX" in c["fontname"] else 1)
                       for line in lines for c in line)

    largest = [max(c["size"] for c in line) for line in lines]
    for index, line in enumerate(lines):
        # Only a line with a larger neighbour can hold its scripts.
        reach = max(largest[max(0, index - 2):index + 3])
        if min(c["size"] for c in line) > MARK * reach:
            moved[index].extend(line)
            continue
        for run in _split_runs(line):
            size = max(c["size"] for c in run)
            # The parts of a barred fraction may be long, and the bar carries their distance to the line.
            bar = next((bar for bar in bars if bar["x1"] - bar["x0"] < 20 * size
                        and bar["x0"] - 1 <= (run[0]["x0"] + run[-1]["x1"]) / 2 <= bar["x1"] + 1
                        and min(abs(run[0]["top"] - bar["top"]), abs(run[0]["bottom"] - bar["top"])) <= size / 2
                        and plain(bar, size)), None)
            spans = [(run[0]["x0"], run[-1]["x1"])] + ([(bar["x0"], bar["x1"])] if bar else [])
            hosts = [(abs(_baseline(c) - _baseline(run[0])), other)
                     for other in range(max(0, index - 2), min(len(lines), index + 3)) if other != index
                     for c in lines[other]
                     if (bar or len(run) <= 8) and c["text"] not in BULLETS and (size < SUBSCRIPT * c["size"] or _marks(run, c, size))
                     and c["top"] < run[0]["bottom"] and run[0]["top"] < c["bottom"]
                     and any(-0.2 * c["size"] <= left - c["x1"] <= 0.3 * c["size"]
                             or -0.2 * c["size"] <= c["x0"] - right <= 0.6 * c["size"] for left, right in spans)]
            target = min(hosts)[1] if hosts else index
            moved[target].extend(run)
    return [sorted(line, key=lambda c: c["x0"]) for line in moved if line]


def _split_runs(line):
    """A gap wider than an em separates potential fields on an unruled baseline."""
    groups = []
    for char in line:
        if not groups or char["x0"] - groups[-1][-1]["x1"] > char["size"]:
            groups.append([])
        groups[-1].append(char)
    return groups


def _runs(line):
    return [(g[0]["x0"], g[-1]["x1"]) for g in _split_runs(line)]


def _scripts(line):
    """Mark small glyphs set off the baseline that most of the line's ink shares."""
    sizes = defaultdict(list)
    for char in line:
        sizes[round(char["size"], 1)].append(char)
    body = max(sizes.values(), key=len)
    large = max(sizes)
    if len(body) < 3 and large > round(body[0]["size"], 1):
        body = sizes[large]
    size, base = body[0]["size"], statistics.median(_baseline(c) for c in body)
    marks = {}
    for char in line:
        shift = _baseline(char) - base
        if char["size"] < SUBSCRIPT * size and abs(shift) >= 0.1 * size or char["size"] <= MARK * size and shift <= -0.2 * size:
            marks[char["_source_index"]] = "super" if shift < 0 else "sub"
    for a, char, b in zip(line, line[1:], line[2:]):
        # A letter kerned over both neighbours, as in the LaTeX logo, is drawn small and is no script.
        if marks.get(char["_source_index"]) and char["text"].isalpha() and a["text"].isalpha() and b["text"].isalpha() and (
                a["_source_index"] not in marks and b["_source_index"] not in marks and a["x1"] > char["x0"] + 0.1 * size and char["x1"] > b["x0"] + 0.1 * size):
            del marks[char["_source_index"]]
    for at, char in enumerate(line):
        # A raised number, a slash and a small number are one fraction.
        if char["text"] in "/\u2044" and char["_source_index"] not in marks:
            above, below = at, at + 1
            while above and line[above - 1]["text"].isdigit() and marks.get(line[above - 1]["_source_index"]) == "super":
                above -= 1
            while below < len(line) and line[below]["text"].isdigit() and line[below]["size"] < 0.85 * size:
                below += 1
            if above < at and below > at + 1:
                for part in line[above:below]:
                    marks[part["_source_index"]] = "part"
    return marks


def _spaced(line, spaces):
    """A narrow printed space separates the two glyphs it was printed between, never others at its position."""
    markers = []
    for a, b in pairwise(line):
        start, stop = a["_source_index"] + 1, b["_source_index"]
        if start < stop and all(i in spaces for i in range(start, stop)):
            markers.append(spaces[start])
    return line + markers


def _line_text(line, spaces, tolerance, bars=()):
    """Words of one line with raised and lowered runs written as scripts and barred pairs as fractions."""
    marks, line = _scripts(line), list(line)
    for bar in bars if marks else ():
        parts = [[c for c in line if marks.get(c["_source_index"]) == kind and bar["x0"] - 1 <= (c["x0"] + c["x1"]) / 2 <= bar["x1"] + 1
                  and (c["bottom"] <= bar["top"] + 0.35 * c["size"] if kind == "super" else c["top"] >= bar["top"] - 0.35 * c["size"])]
                 for kind in ("super", "sub")]
        whole = parts[0] + parts[1]
        # A larger sign over or under the bar means more than two plain parts: leave those lines apart.
        if all(parts) and not any(c not in whole and bar["x0"] - 1 <= (c["x0"] + c["x1"]) / 2 <= bar["x1"] + 1 for c in line):
            left, right = min(c["x0"] for c in whole), max(c["x1"] for c in whole)
            text = "/".join("".join(c["text"] for c in part) for part in parts)
            if any(c not in whole and -0.3 * c["size"] <= c["x0"] - right <= 0.3 * c["size"] and c["text"].isalnum() for c in line):
                text = "(" + text + ")"
            token = dict(parts[0][0], text=text, x0=left, x1=right)
            for char in whole:
                line.remove(char)
                marks.pop(char["_source_index"])
            line = sorted([*line, token], key=lambda c: c["x0"])
    units = []
    for word in extract_words(_spaced(line, spaces), y_tolerance=2 * max(c["size"] for c in line),
                              return_chars=True, **tolerance):
        units += [" "] if units else []
        text = ""
        for kind, group in groupby(word["chars"], key=lambda c: marks.get(c["_source_index"])):
            parts = [LIGATURES.get(c["text"], c["text"]) for c in group]
            # A set exponent of a printed 1e-12 stays part of that number.
            if kind == "part":
                parts = [" "] * text[-1:].isdigit() + ["".join(parts).replace("\u2044", "/")]
            elif kind and not re.search(r"\d[eE][-+\u2212\u2013]?$", text):
                parts = [_script_text("".join(parts), kind, text)]
            units += parts
            text += "".join(parts)
    return "".join(_logical(units))


def _direction(unit):
    """R for right-to-left letters, L for left-to-right letters and digits, M for marks, N for the rest."""
    kinds = {unicodedata.bidirectional(c) for c in unit}
    if kinds & {"R", "AL"}:
        return "R"
    if kinds & {"L", "EN", "AN"}:
        return "L"
    return "M" if kinds == {"NSM"} else "N"


def _logical(units):
    """Turn glyph texts sorted by position into reading order when a line holds right-to-left letters."""
    kinds = [_direction(unit) for unit in units]
    if "R" not in kinds:
        return units
    letters = sum(len(u) for u, k in zip(units, kinds) if k == "L" and any(c.isalpha() for c in u))
    base = "R" if kinds.count("R") > letters else "L"
    other = "L" if base == "R" else "R"
    # Marks sit on the letter to their right in drawing order.
    levels, index = [], 0
    while index < len(units):
        if kinds[index] != other:
            levels.append((base, [units[index]]))
            index += 1
            continue
        end, last, word = index, index, False
        while end < len(units) and kinds[end] != base:
            if kinds[end] == other:
                between = units[last + 1:end]
                # Separate numbers follow the line's direction; one separator or a Latin word before them joins.
                if base == "R" and between and not word and not (
                        len(between) == 1 and between[0] in ".,:/+-" and units[last].isdigit() and units[end].isdigit()):
                    break
                word, last = word or any(c.isalpha() for c in units[end]), end
            end += 1
        if base == "R" and units[last].isdigit() and units[last + 1:last + 2] in (["%"], ["\u2030"], ["\u00b0"]):
            last += 1
        levels.append((other, units[index:last + 1]))
        index = last + 1

    def right_to_left(run):
        """Reverse letters, keep digit groups, mirror brackets and fold presentation forms."""
        out, digits = [], []
        for unit in run:
            if unit.isdigit() or digits and unit in ".,:/" :
                digits.append(unit)
                continue
            out += [digits] if digits else []
            digits = []
            out.append([unit])
        out += [digits] if digits else []
        text = [u for group in reversed(out) for u in group]
        for i in range(len(text) - 1):
            if _direction(text[i]) == "M" and _direction(text[i + 1]) == "R":
                text[i], text[i + 1] = text[i + 1], text[i]
        return [unicodedata.normalize("NFKC", u) if any("\ufb1d" <= c <= "\ufdff" or "\ufe70" <= c <= "\ufefc" for c in u)
                else u for u in text]

    def mirrored(text):
        """Files store a bracket by its shape or by its meaning, one kind at a time; the order tells which."""
        for pair in ("()", "[]", "{}", "\u00ab\u00bb"):
            order = [u for u in text if u in pair]
            if order and (order[0] == pair[1] and pair[0] in order or len(order) == 1):
                text = [u.translate(_MIRROR) if u in pair else u for u in text]
        return text

    if base == "L":
        return [u for level, run in levels for u in (mirrored(right_to_left(run)) if level == "R" else run)]
    out, run = [], []
    for level, part in reversed(levels):
        if level == "L":
            out += right_to_left(list(reversed(run))) + part
            run = []
        else:
            run += part
    return mirrored(out + right_to_left(list(reversed(run))))


def _baseline_lines(chars, bars=()) -> list[dict]:
    """Lines by text origin in the shape pdfplumber gives, with scripts on their body line."""
    spaces, out = {c["_source_index"]: c for c in chars if c["text"].isspace()}, []
    for ink in _lines(chars, bars):
        out.append({"text": _line_text(ink, spaces, WORD_GAP, bars), "chars": ink,
                    "x0": ink[0]["x0"], "x1": max(c["x1"] for c in ink),
                    "top": min(c["top"] for c in ink), "bottom": max(c["bottom"] for c in ink)})
    return out


def _clean(text: str, tally: dict, *, preserve_unicode: bool, keep_layout: bool = False) -> str:
    """Sanitise page text; ASCII output keeps a raised or lowered digit apart from the number before it."""
    return sanitise(text if preserve_unicode else _ascii_notation(text), tally, keep_layout, preserve_unicode=preserve_unicode)


def _line_chars(line) -> list:
    return sorted((c for c in line["chars"] if c["text"].strip()), key=lambda c: c["x0"])


def _gaps(chars) -> list[float]:
    return [b["x0"] - a["x1"] for a, b in pairwise(chars) if b["x0"] - a["x1"] > 0]


def space_unit(lines) -> float:
    """The width of one word space in this region: the median inter-char gap, at any font size."""
    gaps = [gap for line in lines for gap in _gaps(_line_chars(line))]
    return statistics.median(gaps) if gaps else DEFAULT_SPACE


def is_tabular(line, unit: float) -> bool:
    """A line with several column-wide gaps. Not the two-column test: see `aligned_columns`."""
    chars = _line_chars(line)
    if len(chars) < 3 or sum(unicodedata.bidirectional(c["text"][0]) in ("R", "AL") for c in chars) * 2 > len(chars):
        return False
    size = statistics.median(c["size"] for c in chars)
    words = sorted(gap for gap in _gaps(chars) if gap > 0.15 * size)
    # Typewriter and justified prose has wide word gaps; a usual gap above an em separates fields.
    usual = words[len(words) // 2] if len(words) >= 4 else 0
    threshold = max(4.0, WIDE_GAP * unit, size, 1.8 * usual if usual <= size else 0)
    return sum(1 for gap in _gaps(chars) if gap >= threshold) >= MIN_WIDE_GAPS


def _tabular_run(flags: list[bool]) -> tuple[int, int]:
    """Return the longest half-open true run, retaining the earliest run when lengths tie."""
    best, start, index = (0, 0), 0, 0
    while index < len(flags):
        if not flags[index]:
            index += 1
            continue
        start = index
        while index < len(flags) and flags[index]:
            index += 1
        if index - start > best[1] - best[0]:
            best = (start, index)
    return best


def _prose_runs(entry):
    """Separate overlapping source runs before geometric sorting interleaves their letters."""
    chars = entry["chars"]
    if not any(left["_source_index"] > right["_source_index"] for left, right in pairwise(chars)):
        return [entry["text"]]
    source = {char["_source_index"]: char for char in chars}
    runs, body = [[]], SUBSCRIPT * max(char["size"] for char in chars)
    # Raised and lowered marks may overlap each other; only body text proves a second run.
    if not any(a["_source_index"] > b["_source_index"] for a, b in pairwise([c for c in chars if c["size"] >= body])):
        return [entry["text"]]
    for index in sorted(source):
        char = source[index]
        if char["size"] < body:
            continue
        if runs[-1] and char["x1"] <= runs[-1][-1]["x0"]:
            runs.append([])
        runs[-1].append(char)
    if any(min(first[-1]["x1"], second[-1]["x1"]) - max(first[0]["x0"], second[0]["x0"])
           >= min(first[0]["size"], second[0]["size"]) for first, second in pairwise(runs)):
        for char in chars:
            if char["size"] < body:
                min(runs, key=lambda run: min(abs(c["_source_index"] - char["_source_index"]) for c in run)).append(char)
        return [extract_text(run, **WORD_GAP) for run in runs]
    return [entry["text"]]


def _text_lines(page, band, tally: dict, margins: list[str], *, preserve_unicode: bool = True) -> list[str]:
    # Registered on the rendered strings: a column split turns one running head into two.
    height = page.bbox[3] - page.bbox[1]
    top, bottom = page.bbox[1] + MARGIN_BAND * height, page.bbox[3] - MARGIN_BAND * height
    out = []
    for entry in band:
        for run in _prose_runs(entry):
            text = _clean(run, tally, preserve_unicode=preserve_unicode).strip()
            if not text:
                continue
            if entry["top"] <= top or entry["bottom"] >= bottom:
                margins.append(text)
            out.append(text)
    return out
