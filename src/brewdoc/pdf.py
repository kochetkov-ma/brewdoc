"""PDF adapter: opens text-layer pages and assembles the blocks `_pdf_layout` reads from them."""

from __future__ import annotations

from pathlib import Path

from brewdoc.common import BrewdocError, Rendered, Route, _assemble, new_tally, reading


def _render_pdf(path: Path, _sheets=None, *, preserve_unicode: bool = True) -> Rendered:
    """Release page caches and PDF resources; assemble global furniture and refuse nonempty textless PDFs."""
    # Imported per call so other routes and JavaScript workers never load pdfplumber.
    import pdfplumber
    from brewdoc._pdf_layout import _inline_layout, furniture, render_page

    tally = new_tally()
    pages, margins, notes, empty = [], [], [], 0
    with reading(path, "pdf"), pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            _inline_layout(page)
            if not page.chars:
                empty += 1
                image = bool(page.images)
                vector = bool(page.lines or page.rects or page.curves)
                content = ("image and vector drawing content present" if image and vector else
                           "image content present" if image else "vector drawing content present" if vector else
                           "no image or vector drawing objects detected")
                notes.append("Page %d: no extractable text; %s." % (len(pages) + 1, content))
            blocks, page_margins = render_page(page, tally, preserve_unicode=preserve_unicode)
            pages.append(blocks)
            margins.append(page_margins)
            page.flush_cache()          # a long book otherwise holds every char object
    if pages and empty == len(pages):
        raise BrewdocError(
            "no text layer: %d of %d pages carry zero characters in %s - this reader does no OCR"
            % (empty, len(pages), path))
    heads, numbers = furniture(margins)
    units = [(number, "Page %d" % number, blocks)
             for number, blocks in enumerate(pages, 1)]
    return _assemble(path, ROUTE.name, ROUTE.unit_kind, len(pages), units, tally,
                     not_carried=(*ROUTE.not_carried, *notes, *tally.get("_pdf_omissions", ())),
                     heads=heads, numbers=numbers,
                     preserve_unicode=preserve_unicode)


ROUTE = Route("pdf", "page", (".pdf",), _render_pdf,
              ("images, figures and the text drawn inside them",
               "a table that spans a page break",
               "text rotated out of the horizontal reading order"))


def render_pdf(path) -> tuple[str, dict]:
    """(Markdown, tally) for a PDF; refuses a document with no text layer, by name."""
    markdown, tally = _render_pdf(Path(path), preserve_unicode=False)[:2]
    tally.pop("_pdf_omissions", None)
    return markdown, tally
