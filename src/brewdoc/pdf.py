"""PDF adapter: opens text-layer pages and assembles the blocks `_pdf_layout` reads from them."""

from __future__ import annotations

import io
from pathlib import Path

from brewdoc.common import BrewdocError, Rendered, Route, _assemble, new_tally, reading


def _from_header(path: Path):
    """The file, or its bytes from `%PDF-` on when others stand before it and offsets count from the header."""
    from brewdoc._pdf_xref import header_base

    with path.open("rb") as file:
        if file.read(1024).find(b"%PDF-") <= 0:
            return path
    data = path.read_bytes()
    base = header_base(data)
    return io.BytesIO(data[base:]) if base else path


def _render_pdf(path: Path, _sheets=None, *, preserve_unicode: bool = True) -> Rendered:
    """Release page caches and PDF resources; assemble global furniture and refuse nonempty textless PDFs."""
    # Imported per call so other routes and JavaScript workers never load pdfplumber.
    try:
        import pdfplumber
        from pdfminer.pdftypes import resolve1
        from brewdoc._pdf_filters import page_limit
        from brewdoc._pdf_layout import (PAGE_NUMBER_RE, _inline_layout, _late_trailers, _named_codes, _turned, furniture,
                                         kept_lines, render_page)
    except ImportError as exc:
        raise BrewdocError("BrewDoc installation is incomplete: %s" % exc, "Reinstall BrewDoc.") from exc

    tally = new_tally()
    pages, margins, notes, found, empty = [], [], [], [], 0
    with reading(path, "pdf"), page_limit() as unpacked, pdfplumber.open(_from_header(path)) as pdf:
        _late_trailers(pdf.doc)
        _named_codes(pdf.rsrcmgr)
        for page in pdf.pages:
            unpacked.turn(page.page_obj.contents)
            _inline_layout(page, found)
            page = _turned(page, found)
            if all(char.get("form") == "alone" for char in page.chars):     # the page prints nothing itself
                empty += all(char["text"] == "\u2610" for char in page.chars)
                image = bool(page.images)
                vector = bool(page.lines or page.rects or page.curves)
                content = ("image and vector drawing content present" if image and vector else
                           "image content present" if image else "vector drawing content present" if vector else
                           "no image or vector drawing objects detected")
                notes.append("Page %d: no extractable text; %s." % (len(pages) + 1, content))
            blocks, page_margins = render_page(page, tally, preserve_unicode=preserve_unicode, found=found)
            pages.append(blocks)
            margins.append(page_margins)
            page.flush_cache()          # a long book otherwise holds every char object
        tree = resolve1(pdf.doc.catalog.get("Pages"))
        if not isinstance(tree, dict) or isinstance(tree.get("Count"), int) and tree["Count"] > len(pages):
            found.append("The page tree is damaged: pages may be missing.")
    if not pages:
        raise BrewdocError("no pages: %s" % path)
    if empty == len(pages):
        raise BrewdocError(
            "no text layer: %d of %d pages carry zero characters in %s - this reader does no OCR"
            % (empty, len(pages), path))
    repeated = furniture(margins)
    for blocks in pages:
        for index, (kind, lines) in enumerate(blocks):
            if kind == "text":
                for line in lines:
                    if id(line) in repeated:
                        tally["dropped"]["page_numbers" if PAGE_NUMBER_RE.match(line) else "running_heads"] += 1
                blocks[index] = kind, kept_lines(lines, repeated)
        blocks[:] = [block for block in blocks if block[1]]
    units = [(number, "Page %d" % number, blocks)
             for number, blocks in enumerate(pages, 1)]
    return _assemble(path, ROUTE.name, ROUTE.unit_kind, len(pages), units, tally,
                     not_carried=(*ROUTE.not_carried, *notes), found=found,
                     preserve_unicode=preserve_unicode)


ROUTE = Route("pdf", "page", (".pdf",), _render_pdf,
              ("images, figures and the text drawn inside them",
               "a table that spans a page break",
               "text rotated out of the horizontal reading order"))


def render_pdf(path) -> tuple[str, dict]:
    """(Markdown, tally) for a PDF; refuses a document with no text layer, by name.
    Text folds to ASCII: `m²` prints as `m^2`, some signs as `[sum]` and the rest as `?`; `run()` keeps Unicode."""
    return _render_pdf(Path(path), preserve_unicode=False)[:2]
