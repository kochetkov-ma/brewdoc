# PDF files

BrewDoc reads the text layer of a PDF page by page and rebuilds columns, tables and captions from the position of the letters and lines.

## What you get

A table in a PDF, page 5 of [federal-register-2020-17221.pdf](../../tests/fixtures/pdf/federal-register-2020-17221.pdf):

![Table "Estimated costs" as printed in the PDF, with five columns and three rows](../images/pdf-table.png)

The same table after `brewdoc federal-register-2020-17221.pdf --body-only`:

```markdown
| Action | Labor cost | Parts cost | Cost per product | Cost on U.S. operators |
| --- | --- | --- | --- | --- |
| FCC OPS installation and verification .. | 1 work-hour × $85 per hour = $85 ...... | $0 .......................... | $85 ........................ | $6,205. |
| AFM revisions ....................................... | 1 work-hour × $85 per hour = $85 ...... | $0 .......................... | $85 ........................ | $6,205. |
| MDS installation and verification, INOP marker removal. | 1 work-hour × $85 per hour = $85 ...... | $0 .......................... | $85 ........................ | $6,205. |
```

- **Pages.** Every page starts with a line such as `## Page 3`. A page without text stays in the list and is named in the output.
- **Columns.** Text in columns is read down each column, then to the right.
- **Tables.** Printed lines decide the cells first, aligned text second. Empty cells stay empty. A merged cell prints its text once.
- **Captions.** A caption such as `Table 2` stays with its table.

## What is lost

- Pictures, figures and text that is part of a picture.
- Rotated text such as margin labels. Rotated column headers inside a table are kept.
- The link between two parts of a table that runs over a page break. Each part becomes its own table.

## Limits

- **No OCR.** A PDF without any text is refused: `no text layer: 5 of 5 pages carry zero characters`. Run an OCR program first and convert its PDF.
- A PDF with a password or without pages is refused.
- Size and count limits are on the [limits page](../limits.md#every-file).

## Known problems

- When BrewDoc cannot prove the cells of a table, it prints the text as a block that keeps the layout. The receipt names the page and the reason.
- Some justified paragraphs come out as such a block too, with every word in place.
- A table without lines can stay plain text.
- A letter that the font does not name prints as `[font-glyph:FONT:CODE]`. BrewDoc does not guess it.
- Raised and lowered digits lose their position: `10⁶` prints as `106`, and the receipt does not warn. One case is marked: a raised note after a dash in a table prints as `-^7`, while `-7` is a negative number.
- Text that is covered or cut off on the page can still appear, because it is in the text layer.
- PDF is the slowest format. See [Results](../benchmarks.md#speed-and-memory).

Up: [All formats](README.md) · Next: [Word](word.md) · [Receipt](../receipt.md)
