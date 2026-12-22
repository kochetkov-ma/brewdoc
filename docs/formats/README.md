# Formats

BrewDoc reads 15 file endings, with `.htm` as a second name of `.html`. Each page below says what you get, what is lost, which limits apply and which problems are known.

| Format | Kept | Lost |
|---|---|---|
| [PDF](pdf.md) `.pdf` | Headings, lists, tables, captions, form values, in reading order | Scans, pictures |
| [Word](word.md) `.docx` | Headings, numbers, lists, tables, links, notes, formulas | Pictures, comments, page headers |
| [Slides](slides.md) `.pptx` `.odp` | Titles, lists, tables, speaker notes | Pictures, chart values |
| [Spreadsheets](spreadsheets.md) `.xlsx` `.xlsm` `.xlsb` `.xls` `.ods` | Every filled cell, dates, units, merged ranges | Formulas in the text, colors, charts |
| [OpenDocument text](opendocument.md) `.odt` | Same as Word | Same as Word |
| [HTML](html.md) `.html` `.htm` | Headings, lists, tables, links, code, formulas | Menus, forms, scripts |
| [EPUB](epub.md) `.epub` | Chapters in book order, contents, notes | Page layout, pictures |
| [Mail and text](mail-and-text.md) `.eml` `.md` `.txt` | Main headers, message text, names of attached files | Attached files |

## The same in every format

- **Order.** The Markdown follows the order of the document.
- **Text stays text.** A typed `#`, `*` or `<` is escaped, so it never becomes a heading, emphasis or HTML. In PDF and workbook text `#` and `*` stay as typed, so a line that starts with `#` can look like a heading.
- **Notation.** Powers and indexes print as `10⁶`, `H₂O` or `2^(n+1)`, a formula as `(a+b)/2`, a line break in a table cell as `<br>`. In a PDF a formula of several lines keeps its printed layout.
- **Losses are named.** The [receipt](../receipt.md) lists under `not_carried` what the Markdown leaves out.
- **No guessing.** A damaged, protected or unreadable file is refused with a reason and a hint.

Not supported: `.doc`, `.ppt`, `.rtf`, `.csv` and pictures. Save old Office files as `.docx` or `.pptx`. CSV is plain text already.

A web address can point to a page or to any of these files, see [Websites](../web.md).

Up: [BrewDoc](../../README.md) · Next: [PDF](pdf.md) · [All limits](../limits.md)
