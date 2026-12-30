# EPUB books

BrewDoc reads the chapters of an EPUB 2 or 3 book in reading order, with the book's own contents list.

## What you get

The output for [epubcheck-minimal.epub](../../tests/fixtures/epub/epubcheck-minimal.epub), written with `--body-only`:

```markdown
# Loomings

Call me Ishmael.
```

- **Chapters.** Without `--body-only` each one starts with a line such as `## Chapter 3: "I: A Not Unnatural Enterprise"`, named by the contents list of the book.
- **Contents.** The default output links every entry of the book's contents list, with its levels.
- **Book data.** Title, authors, languages and identifiers stand in the metadata table.
- **Text.** Lists, tables, quotes, code, notes, links and formulas print as on the [HTML page](html.md#what-you-get). Notes stay links, as in the book.
- **Pictures.** `![The Standard Ebooks logo.](../images/logo.png)`. A picture without a description is left out.

## What is lost

- Page layout, fonts and styles.
- Scripts, forms, audio and video.
- The pictures themselves, and drawings in SVG apart from their text.
- Hidden text. Where it or a picture stood, numbers and words stay apart as on the [HTML page](html.md#what-is-lost).
- Page lists and landmarks. Only the contents list is used.

## Limits

- A book protected by DRM is refused. Protected fonts are no problem.
- 4,096 files and 4,096 chapters per book, 8 MiB per chapter, 32 MiB of read text, 8 MiB of Markdown. See [EPUB limits](../limits.md#epub).

## Known problems

- A book with a fixed page layout converts, but its text follows the order in the file, not on the page. The receipt says so.
- When a book holds several versions of itself, only the first is read.
- Books with SVG pages in the reading order or with `xml:base` are refused.
- With `--body-only` a link to another chapter can lead nowhere, because the chapter marks are gone.

Up: [All formats](README.md) · Next: [Mail and text](mail-and-text.md) · [Receipt](../receipt.md)
