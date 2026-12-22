"""Text lines of a PDF page: glyphs on one baseline, the gaps between them and their text."""

from __future__ import annotations

import statistics
from itertools import pairwise

from pdfplumber.utils import extract_text

from brewdoc.common import sanitise

WORD_GAP = {"x_tolerance_ratio": 0.15}  # Preserve tight TeX word gaps.
WIDE_GAP = 2.5           # an inter-word gap this many space-widths wide is a column boundary
MIN_WIDE_GAPS = 2        # a tabular line has at least this many of them
DEFAULT_SPACE = 2.5      # the space width assumed when a region has no gap to measure
MARGIN_BAND = 0.08       # the share of page height a running head or folio sits in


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
    if len(chars) < 3:
        return False
    threshold = max(4.0, WIDE_GAP * unit)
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
    runs = [[]]
    for index in sorted(source):
        char = source[index]
        if runs[-1] and char["x1"] <= runs[-1][-1]["x0"]:
            runs.append([])
        runs[-1].append(char)
    if any(min(first[-1]["x1"], second[-1]["x1"]) - max(first[0]["x0"], second[0]["x0"])
           >= min(first[0]["size"], second[0]["size"]) for first, second in pairwise(runs)):
        return [extract_text(run, **WORD_GAP) for run in runs]
    return [entry["text"]]


def _text_lines(page, band, tally: dict, margins: list[str], *, preserve_unicode: bool = True) -> list[str]:
    # Registered on the rendered strings: a column split turns one running head into two.
    height = page.bbox[3] - page.bbox[1]
    top, bottom = page.bbox[1] + MARGIN_BAND * height, page.bbox[3] - MARGIN_BAND * height
    out = []
    for entry in band:
        for run in _prose_runs(entry):
            text = sanitise(run, tally, preserve_unicode=preserve_unicode).strip()
            if not text:
                continue
            if entry["top"] <= top or entry["bottom"] >= bottom:
                margins.append(text)
            out.append(text)
    return out
