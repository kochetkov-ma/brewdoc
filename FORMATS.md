# Formats

Supported extensions cover the profiles below, not every possible file. Readable PDF needs a text layer;
unreadable, malformed and unsupported input is refused by name. Python installs include pdfplumber,
python-calamine and `truststore==0.10.5` for `--url` TLS. The HTML parser and JavaScript
engine have conditional dependencies. Other routes use those or stdlib.

## Supported readable projections

The table and format sections describe readable conversion. Independent static inspection
has its own [coverage and artifact contract](#static-inspection), including content omitted here.

| Input | Reader | Content |
|---|---|---|
| `.pdf` | pdfplumber | Anchored pages; each region routes by its own ruling; text layer required |
| `.docx` | stdlib ZIP/XML | Ordered paragraphs/tables; duplicate and empty heading-created chapters |
| `.pptx` | stdlib ZIP/XML | Declared slides, text/tables/notes and picture metadata; hidden/empty slides retained |
| `.epub` | stdlib ZIP/XML | EPUB 2/3 static XHTML; every declared spine item, including empty/non-linear content |
| `.xlsx` `.xlsm` `.xls` `.xlsb` `.ods` | python-calamine | Cached values; exact selected sheets in caller order with full-source ordinals |
| `.html` `.htm` | selectolax Lexbor | Local static body/fragment in DOM order; one chapter; CPython 3.12-3.14 |
| `.md` `.txt` | stdlib UTF-8 decoding | Exact source bytes; no generated envelope or units |
| `.odt` `.odp` | stdlib ZIP/XML | ODT heading chapters; declared ODP slides, text and tables |
| `.eml` | stdlib email; existing HTML renderer for HTML body | Selected headers, one MIME body and attachment names |

Parsed document routes emit brewdoc.markdown/2: quoted title, deterministic metadata, artifact inventory,
known omissions, linked contents and anchored units. Empty physical pages/sheets/chapters/slides
stay navigable. Local receipts use brewdoc.receipt/1 with route, unit kind and count:
routes are pdf, doc, presentation, sheet, epub, html, odt, odp and eml. Text uses route text, kind none,
zero units and brewdoc.markdown/passthrough/1.
PDF page/000001, DOCX/EPUB/HTML/ODT/EML chapter/000001, PPTX/ODP slide/000001,
workbook sheet/000001.
Unsupported suffixes use route/kind none; other refusals retain their route/kind and zero units.
`run` and the CLI write generated output as UTF-8 without BOM and with LF newlines.
Direct `render_pdf`, `render_doc` and `render_presentation` wrappers retain ASCII output.
Text preserves its source UTF-8 bytes and newlines.
MiB means 1,048,576 bytes. Local conversion never acquires external resources.

## Static inspection

Normal `run` and CLI conversion inspect original bytes independently of the readable projection
for all 15 extensions. Findings appear under Links, Active content and Extracted content when
present. Scripts, formulas, targets and other active content are literal data. Inspection never
executes code, evaluates formulas, follows discovered links or fetches resources.
`not_carried` and Known omissions describe only the readable projection.

`inspect_document(path)` returns deterministic `brewdoc.inspection/1` JSON data.
`list_document_artifacts(path)` lists the report and admitted payloads;
`read_document_artifact(path, key)` returns exact bytes for a listed key.
These APIs do not depend on successful readable conversion. Existing `list_book_artifacts`,
`read_book_artifact`, typed formulas and workbook keys retain their separate contracts.

```sh
brewdoc file.pdf --artifact inspection/report=inspection.json --out file.md
```

Use the report's artifact inventory to choose an exact payload key, then request
`--artifact KEY=PATH` or call `read_document_artifact(path, key)`.
`--artifact` works on every supported local route. `--sheet` remains workbook-only.
All requests and output collisions are validated before writes. If readable conversion fails,
including a textless PDF, available requested inspection artifacts can still be written.
The receipt retains the readable refusal and an existing Markdown destination stays untouched.

Each source document has fixed coverage rows for inventory, text, links, scripts, actions,
forms, attachments, images, cells, formulas, names, external_references, hidden_structures
and macros. Status is `complete`, `partial`, `unavailable` or `not_applicable`, with a reason
and source locations. Success of readable conversion does not imply complete inspection.
Malformed, encrypted, unsupported and resource-limited content keeps explicit failure evidence.
Admitted unknown payloads remain retrievable opaque bytes; byte retention does not claim inspection.

The report records source name, suffix, size and SHA-256 when the complete source is admitted,
plus document/component identities, findings, artifact hashes, limits and counters.
Local input is identified as `local`. Explicit `--url` conversion identifies its frozen
snapshot and acquisition provenance. The URL receipt also reports the capture mode.
Embedded ODF directory documents reference original package members through `source_members`.
They have null byte size and hash because no contiguous child file exists. No synthetic ZIP is implied.

| Inspection allowance | Maximum |
|---|---:|
| Original source; individual payload | 32 MiB each |
| Decoded bytes; retained payload bytes across the operation | 256 MiB each |
| Records; document occurrences; nesting | 1,000,000; 128; 16 |
| Serialized report | 64 MiB |

Format-specific limits also apply. A limit leaves partial or unavailable coverage rather
than silently declaring completeness. These are admission limits, not a process memory cap.
No new formats, OCR, decryption or runtime component installation are added.

## Markdown escaping

Since 0.6.0 the schema stays brewdoc.markdown/2 with minimal escaping. HTML, EPUB and EML
escape source text inline: `\`, backtick, `*`, `[` and `]` get a backslash; `<` becomes `&lt;`;
control characters become numeric entities; `_` is escaped unless a letter or digit sits on
both sides; `&` becomes `&amp;` only before an entity-shaped run (`#?\w+;`). Other punctuation,
including `>`, `#`, `-`, `.`, `!`, `~~` and `|` outside tables, stays literal, except that a `!`
directly before a generated link becomes `\!`, so the link cannot become an image. On these routes a
source line also loses leading blanks and escapes a block opener at its start: `#`, `>`, `+`,
`-`, `|`, a setext `=` run, `~~~`, an ordered marker such as `1.` and a table delimiter row.
A trailing `#` run in a heading is escaped. Table cells escape `|` on every route.
Link and image targets also write `&` as `&amp;` before an entity-shaped run.

HTML and EPUB emphasis uses `*` markers, or `_` when `*` cannot open or close under CommonMark
flanking rules; a run where neither can is written without markers. Adjacent runs of the same
kind merge. Edge spaces of emphasis and link labels move outside the markers and brackets.
A safe link whose label is empty or only whitespace is written as that plain text.

Quoted envelope fields (title, source name, unit labels) also write `"` as `&quot;` and turn
CR, LF and TAB into spaces. PDF, DOCX, PPTX, workbook, ODT and ODP bodies are raw: `<`
becomes `&lt;`, `&` becomes `&amp;` before an entity-shaped run, and a `` ``` `` or `~~~` run
after at most three leading spaces gets a backslash, so source text cannot open a code block
that swallows later units. They get no other line-start escaping, so source text such as `## X`
or `- item` can render as Markdown structure.
Generated unit anchors and keys still cannot be forged by source text.

## Body-only output

`--body-only` or `run(path, body_only=True)` keeps readable unit content. It removes the quoted
title, Metadata, Artifacts, Known omissions, Contents and unit anchors. Unit headings such as
`## Page 1` stay only when the document has more than one unit; zero units give an empty projection.
Lines inside fences are never removed. EPUB fragment anchors stay, so chapter links and the
Publication navigation link can dangle. Text pass-through is unchanged. Receipt, exit codes,
refusals and limits are those of the full rendering. Inspection findings still follow the body
in generated UTF-8 output. It composes with `--article` and `--url`;
with `--self-check` it is a usage error (exit 2).

## UTF-8 text

`.md` and `.txt` decode strict UTF-8 and return identical re-encoded bytes, including BOM,
CRLF/bare CR/LF, whitespace, syntax and final-newline presence. Empty input succeeds.
No normalization, parser, generated metadata, anchors, text/table counting or size cap is added.
Invalid UTF-8 and UTF-16/32 BOM input refuse readable output. Sheet/article options refuse.
The local receipt remains brewdoc.receipt/1 with empty unit keys and readable omissions.
Inspection is separate in the receipt and retrievable report; no supplement is appended to the bytes.
`--out` contains only source bytes; stdout places the JSON receipt before those bytes.

## PDF

The CLI and `run()` preserve decoded Unicode in PDF text, captions and tables. The direct
`render_pdf()` wrapper retains its ASCII output. The text layer can include clipped or
overprinted text and can lack reliable character mappings. BrewDoc performs no OCR and
does not reconstruct images, figures or text drawn only inside them.

When other bytes, such as saved HTTP headers, stand before `%PDF-` within the first 1,024 bytes,
BrewDoc reads the document from that header on and keeps those bytes in the inspection report.
A glyph without a readable character prints as `[font-glyph:FONT:CODE]`. When a font gives a code
up to 127 only a number for a name, BrewDoc prints the character of the base encoding, which can
differ from the page. A PDF without pages is refused.

BrewDoc processes each page independently. Separate grids can share an enclosing frame.
Physical rules take precedence over inferred alignment. Within ruled tables, glyphs are
assigned to cells before words are joined. Repeated alignment across records can supply
missing boundaries. A space inside a value alone does not create a column.

Empty fields keep their positions, including entirely empty structural columns. Merged
cells show their text once in the first covered row and column, leaving the other positions
empty. Each header tier occupies a separate row. Distinct records can share a ruled band,
and wrapped text can continue within a record. Tables and rows never join across pages.

When competing table interpretations claim the same glyphs or cell assignments fail
validation, BrewDoc preserves the affected text in a layout block. The page number and
reason appear in Markdown **Known omissions** and the receipt's `not_carried` list.
`--body-only` keeps the receipt disclosure. Ambiguous source layouts can still affect
reading order, table structure and mathematical notation.

Horizontal rules and nearby captions such as Table N can identify partially ruled tables.
An unambiguous local caption stays with its table, separate from neighboring prose.
Wide tables with a two-field header and at least two horizontally bounded body records
can retain paired wrapped fields without a vertical divider. Recognition requires consistent
field starts, a clear gap, closely spaced wrapped lines and a nearby caption or distinct
header font. Each supported band becomes one record. Missing horizontal record rules,
competing rules or ambiguous field boundaries can prevent recognition.
A missing record rule with no visible break can make distinct records indistinguishable
from an ordinary wrapped record.
Repeated centered fields can keep their own column beside numeric records. Unruled
tabular bands can remain layout text. Prose columns split at gaps in text density, reading
down each column before moving right. One additional gutter can be recovered in a column
run when repeated prose and unambiguous glyph assignments support it. A distinct centered
title immediately above a wide table can remain after the preceding columns. These are
local layout heuristics and cannot resolve every interleaved or unruled layout.
Prose, layout and caption text split words at glyph gaps above 0.15 of the font size
(pdfplumber `x_tolerance_ratio=0.15`), so tightly kerned text such as LaTeX output keeps its spaces.
Characters that are not upright (rotated stamps, margin labels such as arXiv identifiers) are
dropped from that text and from its tallies. Rotated column headers inside detected tables stay
in their cells and keep their reading order.
Raised and lowered text stays visible, so a note mark never changes a number: `255,390⁷`, `H₂O`,
`10⁻⁶` and, for letters, `x^(i)` or `V_IL`. `render_pdf()` writes `255,390^7` and `H_2O`. A fraction
with a drawn bar or a slash prints as `1/2`. Lines of Arabic and Hebrew text print in reading order,
with their numbers and Latin words from left to right.
Broken font ligatures are counted and folded where recognized.
Physically contiguous unchanged ASCII letters retain one display token in math blocks.

In a mixed document, textless pages retain their anchors. Markdown Known omissions names
each original page with no extractable text and whether image/vector drawing objects are
present. These facts do not identify scans, blank pages or lost text and do not add
textless-page notes to the receipt. A nonempty wholly textless PDF still refuses.

## Static HTML

Requires CPython 3.12-3.14 and this exact conditional dependency:

```text
selectolax==1.0.2; python_version < '3.15' and platform_python_implementation == 'CPython'
```

Overall Python support stays >=3.12. Other runtimes retain the HTML API/route but refuse with
html/chapter, zero units and empty Markdown; self-check verifies that and other routes.
Requested inspection artifacts follow the independent artifact contract above.
A missing/broken parser on supported CPython fails HTML and self-check. No alternate parser.

By default, HTML renders the recovered body/fragment without page chrome. `header` and `footer` elements
are dropped unless they sit inside `article`, `aside`, `main`, `nav`, `section` or role main.
`nav` and `aside` elements and roles navigation, banner, contentinfo and complementary on other
elements are dropped unless they sit inside `main`, `article` or role main. A landmark that
contains a main is kept. A `header` or role banner that contains an `h1` is kept, since it
carries the page title; footers have no such exception. Only the first `role` token that names
an ARIA 1.2 role counts: `role="note navigation"` is a note and stays. Any role other than the
four landmark roles keeps the element. First nonempty head title labels chapter/000001,
with entities decoded and Unicode kept, otherwise Untitled. `.htm` is another name of `.html`; `.xhtml` is refused.
The readable adapter has no legacy artifacts; generic inspection artifacts remain available.

Both default and article mode can recover a sole article inside a sidebar. The exact
path is `body > aside > article > table`. The aside must have no role or role
`complementary`, the article must have no landmark role listed above, and the data
table needs content in at least two rows. A visible main or another visible article
disables this exception. Only the article comes back from the sidebar.

Charset precedence: a BOM (UTF-8, UTF-16BE, UTF-16LE), then the HTTP header label for `--url`,
then the first declaring meta (`charset`, or http-equiv content-type) in the first 1,024 bytes,
then UTF-8. Labels follow the WHATWG Encoding Standard, after trimming whitespace and quotes,
ASCII case-insensitive. A meta label for UTF-16 means UTF-8. GBK and gb18030 labels decode like
the WHATWG gb18030 decoder: byte 0x80 is U+20AC anywhere, including at the end of input, the 20
two-byte codes Python maps to Private Use characters get the WHATWG characters, and `A8 BC` and
`81 35 F4 37` give U+1E3F and U+E7C7. Other sequences use Python's gb18030 tables.
Deviations: unknown, empty or malformed labels and the replacement and x-user-defined encodings
refuse. The meta prescan also differs from WHATWG: a meta inside `title`, `script`, `style`,
`textarea` or another raw-text element is not seen; http-equiv content needs `;` before
`charset`; an unquoted content label followed by other text refuses; a meta whose `charset`
names an unknown label refuses instead of being skipped; x-user-defined refuses instead of
meaning windows-1252. In single-byte encodings a byte Python leaves undefined decodes to
U+0080+n for 0x80-0x9F (written as numeric entities) and to U+FFFD for 0xA0 and above.
That matches WHATWG except windows-1255 0xCA (U+FFFD, not U+05BA); KOI8-U 0xAE/0xBE and
x-mac-cyrillic follow Python's tables. Multi-byte decoding is strict: invalid bytes refuse.

Since 0.7.0, local and URL HTML fall back when the chosen charset does not fit the bytes.
A single-byte label from the header or a meta gives way to UTF-8 when the body is valid UTF-8
with non-ASCII bytes. When UTF-8 fails (a UTF-8 label or the default), UTF-8 stays, with U+FFFD
for each invalid sequence, when valid non-ASCII characters outnumber invalid sequences. Otherwise
the first meta within 16 KiB naming a charset other than UTF-8 or UTF-16 applies. Otherwise byte
statistics on the first 64 KiB choose windows-1252 when at most half of the high bytes sit next
to another high byte. Else, when at least 80% of the high bytes are Cyrillic letters 0xC0-0xFF,
windows-1251 applies if bytes 0xE0-0xFF are at least as frequent as 0xC0-0xDF, else KOI8-R.
Other bodies, such as CJK text, still refuse as in 0.6.0. A BOM, or a multi-byte label other
than UTF-8, with invalid bytes still refuses. When the U+FFFD, UTF-8 or statistics rule decides,
a local brewdoc.receipt/1 adds `charset_fallback` with the charset name, such as
`"windows-1251"`; a late meta is not a fallback. URL receipts report `charset` and
`charset_source` instead.

Prose/headings/lists/emphasis retain recovered DOM order. In prose and table cells,
a `sup` element containing one plain text node of ASCII digits with an optional leading
`+`, `-` or `−` uses Unicode superscripts. For example, `10<sup>24</sup>` becomes `10²⁴`.
In headings, `code` stays inline as ordinary escaped text when collapsing and trimming
whitespace would leave it unchanged. Otherwise, `code` and `pre` outside tables use
literal fences longer than any source backtick run. Angle brackets, ampersands, line
breaks, tabs and repeated spaces survive. Inside `pre`, adjacent block lines share one
break and paragraphs use two. Explicit newlines and `br` add their own breaks.
Supported inline `display` declarations can join or separate lines. Cell code uses
`Code: text="..."` with escaped literals; LF/tab/CR become &#10;/&#9;/&#13;.
Emphasis and safe links balance around each nonempty segment across fences;
code-only emphasis produces no delimiter paragraph.

Since 0.7.0, the `[Link target]` records of 0.6.0 are standard Markdown links. A safe anchor
whose content starts with an image wraps that image, `[![alt](src)](destination)`, inline in
prose; a second image in the same anchor, or an image after link text, stays a separate image
block. A safe anchor enclosing only fenced code, or consumed inside a fence or cell code, adds one
`[text](destination)` after the fence, in DOM order, in paragraphs or its original cell. The
label is the anchor's literal text with whitespace runs collapsed to one space; whitespace-only
text uses the destination as its label. Empty, hidden/excluded, unsafe or missing-target anchors
and anchors holding only images without alt text add no link. Separate anchors with identical
URLs stay distinct; nested code/pre does not duplicate them. Each link line after a fence counts
once in text_regions; cell links add no regions/tables. EPUB records are unchanged.

`--no-links`, `run(path, links=False)` or `render_html(path, links=False)` keeps anchor text and
drops every `href` from the readable DOM after the limits are checked: linked images stay plain
images and code anchors add no link line. `run` and CLI inspection retain original destinations
in the default findings supplement and `inspection/report`. The readable omission in
receipt `not_carried` and Markdown Known omissions adds `link destinations: omitted by --no-links`
after any article entry, also on HTML refusals and article fallback. Other routes refuse it with
exit 1 and `--no-links is an HTML-only option`, including a `--url` that returns a document (stage
`options`). With `--self-check` it is a usage error (exit 2).

Lists are plain nested Markdown with `- ` or `N. ` markers; nested items indent by the parent
marker width and tight items stay tight. A list right after a sibling list of the same type
switches to `* ` or `N) ` markers, so CommonMark keeps the two lists apart. Ordered items count
from `start`, down under `reversed` (default: visible item count); an item `value` renumbers it
and later items. `start` and `value` read only optionally signed ASCII digits; other values keep
the default. Each rendered number is clamped to 0..999999999, the CommonMark marker range.
Later blocks of an item (fences, tables, quotes) indent by the marker width; a first block that
cannot share the marker line follows a bare marker line. A nested list that cannot interrupt its
parent paragraph gets one blank line before it. Blockquotes prefix each line with `> `; nesting stacks `> > `.
No list or quote records are emitted. Emitted paragraphs, literal blocks and link targets count
once in text_regions; bare marker lines and empty fragments do not.

Tables retain captions and recovered head/body/foot row/cell order. The first grid row
becomes the Markdown header even when every cell is a `td`. Spans expand to rectangular
grids with origin content once and empty continuations. On row groups, rows and cells,
`aria-hidden=true`, inline `visibility:hidden` and `visibility:collapse` leave blank positions,
including spans. They count toward the table limit even when no visible cells remain
and no grid is emitted. The `hidden` attribute and `display:none` remove positions.
Nested tables remain in their cell as labelled records with origin coordinates and spans.
Cells apply the same page-chrome rules. A table with no visible `th` or caption counts
as layout when a visible cell holds a paragraph, `div`, heading, list, table, blockquote
or `pre`. Its cells render as ordinary blocks in source order, so nested data tables
render as tables. Its positions still count toward the table limit.

The reader skips form values and control subtrees, including `input`, `select`, `option`,
`optgroup`, `datalist`, `textarea`, `output`, `progress` and `meter`. It keeps visible
`button` labels in headings, `article`, `main`, `section`, list items, paragraphs, figures, `dt`, `dd`,
table cells and captions. Roles `main`, `article`, `listitem` and `heading` also qualify.
Menu, navigation, toolbar and dialog ancestors exclude labels, as do button roles
`menuitem`, `presentation` or `none`. Labels use visible text and images with distinct
alt text. A button with `aria-controls` can repeat the preceding link's name, in which
case the reader keeps the link alone. Other repeated actions can remain.
An element such as a `div` with `role=button` still renders as ordinary prose.
Form, fieldset, legend, label, details and summary text stays, including closed
details in static HTML. Scripted snapshots use the [URL rules](#url-acquisition).

Only normalized HTTP/HTTPS/mailto/relative/fragment targets become links. Other targets are inert.
An image with nonempty alt text becomes `![alt](target)` in source position, inline in table
cells; data, unsupported or missing targets give `![alt]()`. Images without alt text are dropped;
image title attributes are not carried. Brewdoc never fetches image or link targets, though a
Markdown viewer may load external images. Source IDs never become output anchors.

HTML receipts list the following `not_carried` entries in order.

1. dynamic browser content, scripts and stylesheets
2. graphical SVG content and canvas pixels
3. active media and embeds
4. text styling and layout inside code and formulas
5. form controls and values except contextual button labels and task list checkboxes
6. images without alt text
7. navigation, footer and aside landmarks and headers without a page title, outside main or article content

Comments/head/scripts/styles/templates/active embeds are excluded. The `hidden` attribute,
`aria-hidden=true` and effective inline `display:none`, `visibility:hidden` or
`visibility:collapse` suppress subtree content, with table positions handled as above.
Inline declarations respect supported values/order/!important. Local HTML ignores stylesheets.
[URL acquisition](#url-acquisition) also checks a subset of embedded display rules.
Unknown nonexcluded elements retain children. SVG title/description/text, canvas fallback and
body noscript remain; graphical SVG, canvas pixels, MathML, active media and dynamic content are
omitted. This is static conversion, not browser-complete extraction.

Inclusive limits, exceeded before output writes: raw input 8 MiB; depth 256 with root at 1;
200,000 recovered elements including excluded subtrees; 1 MiB UTF-8 per decoded attribute;
32 MiB included decoded text before whitespace reduction; 100,000 expanded table positions
including nested tables; final UTF-8 Markdown/envelope 64 MiB. Postparse admission is not a
native-parser memory-safety guarantee.

### Article selection

Introduced in 0.4.0. Use a channel listed as available in
[that release](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.4.0).
Since 0.6.0, selection falls back to the whole page instead of refusing.
Use `run(path, article=True)`, `render_html(path, article=True)`, local `--article`, or combine
`--article` with `--url` and optionally `--render-js`. Other document formats refuse with
exit 1, including a `--url` that returns a document (stage `options`); combining it with
self-check is a usage error with exit 2. Local APIs stay offline; URL selection uses the frozen snapshot.

Selection walks the body in DOM order and skips hidden subtrees and the page-chrome landmark
subtrees defined above. Candidates are `main` elements or role main that are not inside an
article or another main, and outer `article` elements outside any main; `role=article` and class
names do not select. When mains exist, the mains are the roots and render whole, including their
articles; articles outside every main are not selected. Without a main, the outer articles are
the roots. Several roots, such as peer articles or multiple mains, render in DOM order; nested
articles stay inside their outer article. Forms, controls and role=button no longer exclude
candidates.

When no root exists or the roots add no text region or table (for example only an empty quote,
an empty list item or hidden content), the whole page renders with the default clean
profile and the success receipt adds `article_fallback: true`; that is never a refusal. A hidden
`html` or `body` element renders nothing. Selected content keeps the static HTML rendering rules
and limits above; complete-tree and complete-body table budgets are checked first and still
refuse. The head-title/Untitled rule remains; headings do not become a replacement title and no
author, date or other metadata is inferred. There is no score or generic readability extraction.

When roots are selected, the receipt `not_carried` and the Markdown Known omissions add this exact
entry; a fallback omits it. Article-mode refusal receipts on the HTML route also carry it; a refusal
under another route, such as a local PDF or a `--url` PDF response, does not:

```text
body content outside the selected article or main subtree; complete page coverage is not claimed
```

Single-article pages and semantically marked documentation suit selection best. The corpus
includes MDN document structure for article/navigation separation, MDN flexbox with three peer
articles rendered in order, and an MDN form page and unmarked Apache HTTPD documentation that
fall back. These fixtures establish bounded behavior, not general website coverage.

## Python package compatibility

The [0.11.1 platform workflow](https://github.com/kochetkov-ma/brewdoc/blob/v0.11.1/.github/workflows/js-platforms.yml)
targets standard 64-bit CPython 3.12.14. It installs the wheel without extras and checks
static output, Auto and Always on a delayed price after a route change. It also checks
worker cleanup and preservation of an existing output file after a CPU quota refusal.

| Test environment | Architectures |
|---|---|
| Windows Server 2025 | x64 |
| Debian 12 (glibc) and Ubuntu 24.04 (glibc) | x86_64, aarch64 |
| Alpine 3.23 (musl) | x86_64, aarch64 |
| macOS 15 | arm64 |

These are configured checks for one interpreter version. The Windows x64 standalone
build includes JavaScript in 0.11.0. Its 0.10.0 predecessor supports only static HTML.

### Historical package checks

The following compatibility evidence predates the 0.5.0 changes.
CPython 3.12.14 retains the local macOS full-suite baseline and existing CI smoke checks.
Declared Python >=3.12 support and the CPython 3.12-3.14 HTML parser constraint are not proof
of every OS/minor combination. The following source-package cells passed in
[CI run 38431645006](https://github.com/kochetkov-ma/brewdoc/actions/runs/38431645006) for
[PR #57](https://github.com/kochetkov-ma/brewdoc/pull/57):

| Observed target | CPython | Passed package cases | Optional JS result |
|---|---|---|---|
| Ubuntu 22.04, x64, glibc 2.35 | 3.13.15 | Wheel and sdist, base and render-js extra | Module/DOM executed |
| macOS 15.7.9, ARM64 | 3.14.7 | Wheel and sdist, base and render-js extra | Module/DOM executed |
| Windows Server 2025 Datacenter, x64 | 3.14.7 | Wheel and sdist, base and render-js extra | Explicit refusal before requests |

All three cells used the same verified wheel/sdist pair in four independent installations each.
Each installation converted 11 original documents and passed self-check 38 and article API/CLI
checks. These are selected tested patches, not a claim about newer Python versions. This matrix
concerns source-built Python packages; standalone binaries have separate bundled-runtime
targets. CI evidence alone does not establish channel publication.
Other OS/minor combinations, free-threaded CPython and other architectures remain untested here.

## EPUB

Local .epub uses stdlib ZIP/XML without an HTML parser/native runtime. Accepts package 2.0/3.0,
one rootfile/manifest and a nonempty spine. Qualified XHTML needs exactly one direct body.
XML is strict UTF-8/UTF-16 with consistent BOM/declaration. Internal DTD subsets, entity declarations,
XInclude and XHTML base/xml:base refuse; bare HTML/NCX doctypes are never fetched.

Spine order includes linear=no as Auxiliary content. Repeated references refuse; entries sharing
an XHTML fallback retain separate ordinals. Required unsupported media needs a declared local XHTML
fallback. EPUB3 requires declared TOC navigation; EPUB2 its spine-declared NCX. Nested/repeated
navigation stays in source preorder after Contents. A navigation item in the spine represents its
consumed TOC once while retaining other content/chapter; TOC-only chapters link to Publication navigation.

Labels choose first matching navigation label, XHTML title, included heading, then Chapter N.
Headings remain; chapter/000001 keys and generated fragment anchors replace source IDs. Duplicate
IDs refuse. Required navigation resolves to available spine content; unresolved ordinary body links
become inert records. HTTP(S)/mailto links remain without fetching.

Paragraphs/headings/emphasis/lists/quotes/tables/tails retain XML order. h1-h4 map to levels 3-6;
deeper headings are labelled bold text. Ordered lists keep starts/reversed order/explicit values.
`start`, `value` and spans read optionally signed ASCII digits. Item numbers clamp to
0..999999999 and a negative span counts as 1, so a huge number does not refuse by itself; spans
still count toward the table budgets.
Lists and quotes use the plain nested Markdown and `> ` prefixes described for static HTML.
As in static HTML, a `sup` element containing only ASCII digits with an optional leading `+`, `-`
or `−` uses Unicode superscripts in text, table cells, navigation and chapter labels, so
`10<sup>6</sup>` becomes `10⁶`. Inside `code` and `pre` the digits stay unchanged.
Header, footer and aside content stays: EPUB has no landmark drop. Body/heading code uses safe
fences retaining XML-normalized literals and balanced emphasis/links. Cell code keeps escaped
Code records and numeric LF/tab/CR entities without monospace layout. Tables keep group order,
captions, spans and empty continuations; nested tables remain coordinate records in their origin cell.

An image with nonempty alt text becomes `![alt](src)` in source position; images without alt text
are dropped. SVG preserves title/description/image-reference metadata. Form controls are dropped;
label and other form text stays as prose. Pixels, graphical SVG/unsupported MathML/SVG semantics,
CSS/layout/pagination/fonts, scripts, active media and navigation beyond TOC are omitted.
hidden/aria-hidden=true omit subtrees; CSS is not evaluated. No archive extraction, network, JS,
OCR or DRM decryption occurs.

Titles/creators/languages/identifiers follow existing metadata in that order, retaining declaration
order, duplicates, empty values and Unicode. A declared unique identifier must resolve. Source/body
hash meanings remain. The readable EPUB adapter has no legacy artifacts;
generic inspection artifacts remain available. `--sheet` is workbook-only.
Malformed/missing required content, unsafe paths, ambiguous names, duplicate members/IDs, encrypted
reading text/unsupported encryption, fixed layout and multiple rootfiles refuse the entire book.
Recognized IDPF/Adobe font obfuscation is accepted only for existing declared fonts, never read/decoded.
Hard readable refusals return zero units and empty Markdown. Requested inspection artifacts
follow the independent artifact contract above.

| Inclusive budget | Maximum |
|---|---:|
| Compressed source; declared expanded total; actual bytes read | 32 MiB each |
| ZIP members including directories | 1,024 |
| Declared/observed bytes per consumed member | 8 MiB |
| XML elements per parse; across parses | 65,536; 262,144 |
| XML depth, root at 1; spine items | 64; 512 |
| Table columns; slots/table; slots/publication | 256; 65,536; 262,144 |
| Complete UTF-8 Markdown | 8 MiB |

Every physical reread/logical parse and nested grid consumes its aggregate budget. Expat checks
XML depth/elements before tree construction; ZIP central-directory allocation precedes member admission. Intermediate
strings/output rollback also consume memory. These are policy limits, not capacity or memory caps.

## URL acquisition

`--url` fetches a public HTTP(S) page or supported document, then converts a frozen
snapshot of UTF-8 HTML, UTF-8 text or unchanged document bytes. Local HTML and APIs remain
offline. The snapshot resolves relative links and images without fetching them.
It uses the first `base[href]`. An absent or empty base follows the final HTTP URL
or, for a JavaScript DOM, the current same-document route. A nonempty relative base
in the initial page stays anchored to the final HTTP URL across history changes.
The snapshot ignores a base that fails to parse. Unsupported schemes, credentials
or a non-default port cause refusal.
The default clean body retains source order.
`--article` selects content under the [article contract](#article-selection).
Local files and static capture do not execute scripts.

Only the `javascript_dom` snapshot hides `noscript` and closed `details` content
from readable output while retaining it for inspection. The first direct `summary`
remains eligible. Any `open` attribute, including `open="false"`, opens a disclosure.

URL shell checks and readable output ignore hidden text without changing the HTML sent to JS.
BrewDoc uses neither a browser nor Readability. By default it checks embedded `<style>` rules
for `display` at 1024 CSS pixels. It supports comma lists and up to three combinations of
tags, IDs and classes per selector, connected by spaces or `>`. Source order, specificity,
inline styles and `!important` apply. Media support covers screen/all and a single
min/max-width in integer pixels. Limits are 65,536 CSS characters, 64 active display
selectors of up to 256 characters each and 4,096 matches. Unsupported display rules,
ambiguous media or excess work disable the stylesheet check.

`--fetch-css` opts into linked stylesheets for URL HTML without requiring JS. It ignores
alternate, disabled, non-CSS and inactive links, including print styles. Up to four distinct
stylesheet URLs from the initial HTML may be fetched. Links resolve against the document
base and must keep the final page's origin through redirects. When JS is already selected,
links inside `noscript` are ignored. Repeated links and redirect targets reuse cached
responses in source order, ignoring fragments. Redirect loops and references back to the
page or its redirects stop CSS acquisition. No imports, images or fonts are fetched.
Only UTF-8 `text/css` is accepted, with 64 KiB total decoded CSS including redirect bodies.
Each transferred and decompressed response must fit the remaining allowance.
The fetch budget is one quarter of the remaining timeout, capped at one second.
Applying the linked set removes `stylesheets` from `unsupported_resources`. If acquisition
or application fails, BrewDoc falls back to embedded rules, marks the capture partial
and records `stylesheet_unavailable` with a null `resource_url` when the error list has
space. Non-HTML documents skip stylesheet acquisition.

URL cleanup also skips `ins.adsbygoogle` with both `data-ad-client` and `data-ad-slot`,
`itemscope` elements typed as schema.org `WPAdBlock` (HTTP or HTTPS), and
`#onetrust-banner-sdk[role=dialog][aria-modal=true]`. This filter requires a body and at most
64 matches. It protects `html`, `body` and containers holding `main`, a main landmark or a schema.org
`Product`. If no readable body text would remain, the snapshot keeps these ad or consent
elements. Their text still does not count toward shell detection.

Only public destinations/default ports 80/443 pass. All DNS answers, peers and redirects are
validated. Since 0.7.1, TLS verifies certificates/hostnames with the operating system verifier
through truststore 0.10.5: Security framework on macOS, CryptoAPI on Windows, OpenSSL default
paths on Linux. There is no bundled CA list; a root only in the OS store, such as GlobalSign Root
R46 on macOS, now passes, and a store that lacks the issuing root refuses at `tls`. The macOS and
Windows verifiers may fetch missing intermediates themselves, outside brewdoc's address checks.
HTTPS offers ALPN `http/1.1`, the protocol actually spoken; since 0.7.0 this lets WordPress.com
edges that answered 403 to a ClientHello without ALPN serve the page. GET excludes ambient
credentials/cookies/proxy environment. At most five redirects; downgrades, unsupported
schemes/private/special-use addresses refuse. Location values have tabs and line breaks removed and
spaces, controls and other whitespace percent-encoded as UTF-8; raw non-UTF-8 bytes become `%XX`; a
lone `%` or `\` refuses. The main request sends `Accept: text/html,application/xhtml+xml,*/*;q=0.8`
and every request sends `Accept-Encoding: gzip`; identity and bounded gzip responses are accepted.

No request is re-sent. A host's validated addresses are tried in alternating families, starting
with the first answer's, at most three attempts. Only a TCP connect failure moves to the next
address: earlier attempts get at most 3 seconds each, the last one the rest of the budget.
Nothing moves on after TLS starts, so request bytes, including the search POST, go out once.

The response Content-Type picks the route; magic bytes must match:

| Media type | Route suffix | Magic |
|---|---|---|
| text/html | .html | none; HTML charset rules |
| application/pdf | .pdf | starts `%PDF-` |
| OOXML word, presentation and spreadsheet types; ms-excel macro-enabled and binary sheets | .docx .pptx .xlsx .xlsm .xlsb | ZIP with `[Content_Types].xml` |
| application/vnd.ms-excel | .xls | OLE header |
| OpenDocument spreadsheet, text, presentation; application/epub+zip | .ods .odt .odp .epub | ZIP with first member `mimetype` |
| message/rfc822; text/plain; text/markdown | .eml .txt .md | none |
| application/octet-stream | Content-Disposition filename suffix, else the suffix of the percent-decoded last path segment of the final URL | that suffix's magic |

octet-stream admits only .pdf, .docx, .pptx, .xlsx, .xlsm, .xlsb, .xls, .ods, .odt, .odp and
.epub. A missing or duplicate Content-Type, a duplicate Content-Disposition, any other type
(including application/xhtml+xml, application/x-pdf and application/zip), an unknown suffix or a
magic mismatch refuses at `media`. So does a malformed octet-stream Content-Disposition,
including one with a NUL character. text/plain and text/markdown bodies are never sniffed: HTML
served as text/plain converts as text, so its markup appears verbatim.
Text bodies decode with the header charset (BOM first), without the HTML fallback, and freeze as
UTF-8. HTML is limited to
8 MiB transferred/decompressed; other main responses to 32 MiB. Adapters validate the snapshot
fully. Runtimes without the HTML parser still acquire documents; an HTML response refuses at
`prerequisites` after its request.

Since 0.7.0, decoded URL HTML is checked before conversion. Captcha, bot challenge and login
pages refuse at stage `challenge` with
`URL captcha or bot challenge refused: <name> (HTTP <status>)` or `URL login page refused`;
receipt `challenge` names cloudflare, ddos-guard, aws-waf, yandex-smartcaptcha, hcaptcha,
recaptcha, datadome, qrator, generic or login. Any of the following is sufficient.

- A `cf-mitigated: challenge` header or a Cloudflare challenge script with a title
  containing “Just a moment” or “Attention required”.
- The exact path `/showcaptcha` or a form action containing `/checkcaptcha` identifies
  `yandex-smartcaptcha`. BrewDoc checks the final HTTP path and, after JavaScript,
  the current same-document path. A match in a query or fragment alone does not count.
  The receipt's `final_url` still identifies the HTTP destination.
- A password field in a form with the exact page title Login, Log in or Sign in, in any case.

DataDome and QRATOR count only on a non-2xx answer: an `x-datadome` header or a
captcha-delivery.com reference (datadome); HTTP 439 or a `Server: QRATOR` header (qrator). Weak
evidence counts only when the visible body text, without script, style, noscript and template, is
under 1,000 characters: `Server: ddos-guard`, `/.well-known/ddos-guard/`, `token.awswaf.com` or
`gokuProps` (aws-waf, since 0.7.1; such as IMDb or Binance pages answered with HTTP 202), hCaptcha,
reCAPTCHA or Turnstile hosts, and phrases such as "checking your browser", "please enable cookies"
or "Проверяем браузер" (generic). Generic challenge phrases and enable-JavaScript notices
are checked in the title, visible body text and non-hidden body `noscript` text. This
fallback text does not count toward the visible character limits.

A page with under 1,000 visible characters and a script can be a JavaScript shell.
Evidence includes an enable-JavaScript notice or, below 200 characters, an empty
`#root`, `#app`, `#__next` or `#__nuxt`. With one populated `main` or, absent mains,
one populated `article`, peripheral roots outside that section do not count.
A single mention beginning a paragraph with “How to enable JavaScript” or “Guide to
enable JavaScript” can be instructional. The first article needs a nonempty `h1`
or `h2` and at least two nonempty paragraphs for that exception.
Shell evidence beats the AWS WAF SDK host `token.awswaf.com` and the
hCaptcha, reCAPTCHA and Turnstile hosts: such a page is a shell, not a challenge; other weak
evidence, including `gokuProps`, still names a challenge. Static acquisition refuses it at
`javascript_required` with `URL page needs JavaScript; retry with --render-js auto`. After JS
capture, the same enable-JavaScript notice alone no longer signals a shell if the visible
body gained at least 200 non-whitespace characters and no app root remains empty.
For a `noscript` notice, shorter direct text can also qualify when the initially
textless page fills the same sole, empty body-level `main`, custom element or `div`
with an ID. A loading label does not qualify. Challenge checks still apply after JS.
A remaining shell without enough embedded data refuses with
`URL page content was not produced by the bounded JavaScript engine`.

Since 0.7.1, a page that is still a shell, statically or after JS capture, first tries its static
HTML's embedded data. The title is `head title`, else `og:title`; the description is the
`description` meta, else `og:description`. Body text comes in document order from JSON-LD and
noscript. The script type `application/ld+json` matches case-insensitively, ignoring
surrounding whitespace and parameters such as `charset=utf-8`.
JSON-LD objects with `@type` give string headline, name, description, articleBody,
text and reviewBody fields, HTML removed. Objects whose `@type`, a string or a list, names WebSite,
Organization, BreadcrumbList, ListItem or SearchAction are skipped with their children; an invalid
or too deeply nested JSON-LD block is ignored whole. Noscript gives the text of innermost h1-h4, p,
li, dt, dd and blockquote blocks; a block holding "enable JavaScript", "JavaScript enabled",
"включите JavaScript", "отключен JavaScript" or "JavaScript is disabled", in any case, drops.
Repeated texts and copies of the title or description drop. With at least 200 body characters, the
snapshot has the title as heading, then the description and body texts as paragraphs. The capture
is partial, snapshot kind `embedded_data`, and adds a `javascript_required` error carrying the
redacted final URL. The exit code is 0. Otherwise the refusal above stands. In the 2026-10 pilot this read an
Airbnb listing, a SoundCloud track and a Bluesky profile (static mode); crates.io and a dvnovosti
story still refuse. Embedded data is a summary, not the rendered page. A non-2xx HTML answer with
recognized challenge evidence refuses at `challenge`; otherwise, including a shell or an
undecodable error page, it keeps `URL HTTP status refused: <status>` at `status`. The non-2xx check
needs the HTML parser; outside CPython 3.12-3.14 every such answer refuses at `status`. 0.6.0
recognized only titled Cloudflare and login pages; other captcha and shell pages answered with 200
converted as near-empty successes. These are fixed markers, not a general bot detector; brewdoc
never solves a challenge.

--timeout is a positive finite waiting budget within clock range, default 30 seconds. One budget
covers prerequisites/DNS/connections/TLS/redirects/body/scripts/resources/JS waiting. Ready content
returns immediately; there is no separate five-second network ceiling. JS capture also stops at a
soft window of min(12, timeout/2) seconds from request start. Recovery is bounded to one second,
cleanup to another 1.1 seconds. Local conversion/output follow; total CLI duration need not equal
the wait budget. A longer timeout can help when a connection or download runs out of
time. It can extend the JS window only up to the 12-second cap. The default already
reaches that cap. Extra time cannot add unsupported browser features.

Python package 0.11.1 targets standard 64-bit CPython 3.12-3.14 for JavaScript.
On Windows x64, BrewDoc checks the SHA-256 of its bundled QuickJS-NG 0.18.0 DLL
before loading it. On macOS arm64 and Linux x86_64 or aarch64 with glibc or musl,
plain `brewdoc` selects `quickjs-ng==0.18.0.2`.
`brewdoc[render-js]` remains a compatibility alias with no extra dependencies.
The engine uses bundled LinkeDOM 0.18.14. Conversion downloads no browser or runtime.
Intel Macs, 32-bit and free-threaded Python are outside the JavaScript targets.
Execution is a separate process without filesystem/shell APIs or reused
browser state; native limits are not an OS sandbox against engine vulnerabilities. Documents are
never passed to JS: their capture status is `not_applied` with `always` and `static` with `auto`.

Since 0.11.0, plain `--url` defaults to Auto with GET requests only. It checks
the initial HTML for executable scripts and signs of missing content. On a match,
it checks the engine and runs JS without refetching the main page. Other pages stay
static. Use `--no-render-js` or `--render-js never` to disable scripts. Releases
through 0.10.1 default to static capture.

If the default mode needs an absent engine or the platform lacks support, it can
return usable static HTML or the embedded summary as a partial capture with
`javascript_unavailable` in the error list. An empty shell without enough embedded
text refuses at `prerequisites`. Engine integrity failures still refuse output.

Explicit `--render-js auto` and `--render-js always` check engine prerequisites before
HTTP. Explicit Auto uses the same content checks as the default. Bare `--render-js`
means `--render-js always` and runs JS on every admitted HTML page, even one that
converts statically and could hit an engine quota. Detected challenges and logins refuse before JS.
Receipt `render_js` is `auto`, `always` or null. `mode` names what ran.

Auto also looks for these patterns. They can miss updates and never override challenges.

- Below 200 visible body characters, an inline classic script can write quoted markup
  such as `"<p>"` via `document.write` or `writeln`. An external script with “JavaScript
  must be enabled” in `noscript` also qualifies.
- A single `main`, or a single `article` when no main exists, is checked separately
  from surrounding navigation. Below 200 characters there, an external script and a
  lone loading paragraph can qualify. `Loading…` and `Loading...` work alone. In
  `Loading orders…`, “orders” must match the section's sole visible `h1`.
- A non-async external module or deferred classic script can accompany a single
  empty visible `main`. On a textless page a non-async external script can follow
  an empty body-level custom element or `div` with an ID. A module can have intervening
  `link` hints with `rel=modulepreload` alone and nonempty `href`. BrewDoc skips those hints.
- Below 200 characters in the primary section or, without one, the body, inline
  scripts and modules can fill a visible empty or loading container via `innerHTML`,
  `textContent` or `innerText`. The target may contain only text and comments.
  For this check, `Loading…` qualifies and `Loading<span>…</span>` does not.
  Direct `document.getElementById` or `document.querySelector`
  calls use literal IDs or simple ID/class selectors with names up to 256 ASCII
  characters. More than 16 distinct selectors disable this check. Inside a primary
  section, updates in navigation, asides, footers or buttons do not qualify.

The same container check accepts simple stored references in classic inline scripts
up to 16,384 characters. The entire script must consist of up to 16 `const` bindings
followed by up to 16 literal writes, immediate or in simple `queueMicrotask` or
`setTimeout` callbacks. Computed selectors and general program flow are unsupported.

The engine starts with `document.readyState` set to `loading`. It dispatches
`readystatechange` at `interactive`, then `DOMContentLoaded` bubbles from the document
to the window. At `complete`, another `readystatechange` precedes the window's `load` event.
Both `document.onreadystatechange` and `window.onload` work alongside event listeners.
Scripts can use global `Document`, `Element`, `addEventListener`, `removeEventListener`
and `dispatchEvent`. Event targets and listener receivers can differ from a browser.
`window.name` starts as an empty string on each capture.

The finite subset supports DOM mutations, classic scripts, relative/dynamic module imports,
Promise jobs, function timers, animation frames, GET fetch and async GET XHR. Only
explicit Auto and Always allow the HN Algolia search POST via async XHR.
Documents from https://hn.algolia.com may query
https://uj5wyc0l7x-dsn.algolia.net/1/indexes/Item_dev/query with original public application/key
query, string JSON body and application/x-www-form-urlencoded header. Other POST/fetch POST,
cookies and user credentials are unsupported. Search POSTs are never redirected, re-sent or
rewritten. Search UTF-8 body is limited to 16,384 bytes, JSON depth four and 256 total array
entries. Unsupported options keep partial content without sending; security/resource overflow is
a hard refusal.

Capture normally finishes with no host request in flight or queued, no newly added script,
no queued Promise job and no one-shot timer due within 500 ms. In both `auto` and `always`,
a later one-shot callback matching the short-page container check can keep capture open
only when due before the soft deadline. Its selector must still match the original node
with no child elements and either no text or a recognized loading label.
Stored references require a matching callback in the same initial script.

The timer check considers the target and its ancestors. The `hidden` attribute,
`aria-hidden=true` or an effective inline `display:none`, `visibility:hidden` or
`visibility:collapse` ends the wait for that target. Supported declarations follow
source order and `!important`. For example, `display:none;display:block` permits
waiting. This check does not compute stylesheet rules or layout.

Other late timers, intervals, animation frames, unresolved promises and pending modules do
not hold capture open. Pending work makes the capture partial. At the soft window,
requests not yet served stay pending. Since 0.7.0 no
initial or page-inserted script source fetch and no module import starts after the soft window:
the unfetched sources and imports count as pending requests, later scripts of that batch do not
run, and an import failed this way adds no `script_execution_failed`. Animation frames
run on each pass and do not count toward the 200 fired-timer budget. At most 200 timers may be
pending at once; creating a 201st is a hard quota refusal. A sub-request refused by
destination policy or a resource quota refuses the capture, and one that hits the deadline stops
it. Any other sub-request failure, such as DNS, connect, TLS, transport, a refused media type (a
script served as text/plain) or encoding, adds `ancillary_transport_failed` with its redacted
resource_url and keeps the capture partial; a main-document TLS failure still refuses at `tls`.
A sub-request with an invalid URL, such as `fetch('http://[')` or one over 8,192 UTF-8 bytes,
rejects inside the page like a browser TypeError, adds `ancillary_transport_failed` and capture
continues. Since 0.7.0 so does a fetch, XHR, script or import whose URL is not HTTP(S), such as
`data:`, `mailto:` or `ftp:`, without sending a request; a script with such a source fails alone.
The engine ignores an unparseable or non-HTTP(S) base in the initial document.
The snapshot base rules above still apply.

Script and module responses and `<script type>` values accept every WHATWG JavaScript MIME type
essence, such as `text/javascript`, `application/x-javascript` or `text/jscript`, in any ASCII
case. Other `type` values stay inert; other response types are a refused media type as above.

Changing `location.hash` updates the fragment and queues a window `hashchange` event.
Same-origin `history.pushState` and `replaceState` update `location`, `document.location`
and `document.URL` without navigation or events. There is no traversal. History length
starts at one and increases on push. State starts at null. Each call copies a tree
of plain objects, dense arrays, strings, finite numbers, booleans and null. Limits
are depth 16 with the root at zero, 1,024 values and 65,536 combined UTF-8 bytes
for keys and strings. Cycles, shared objects and accessors are rejected.

Scripts can insert or remove a `base` element and change its `href` by property
assignment or `setAttribute`. The first `base[href]` governs `document.baseURI`
and relative history updates. Removing the last base or clearing its `href` restores
the current route. A new absolute HTTP(S) URL or root-relative path such as `/catalog/`
can take effect after a history change. If BrewDoc first sees a changed path-relative
base such as `catalog/` while the route differs from the HTTP URL, it refuses capture at
`javascript` before using that ambiguous base. This check also applies to the final
snapshot when the page makes no further requests.

Each `fetch` call, XHR `open` and script discovery batch captures its own base,
including the base for inline modules. Later changes leave earlier requests intact.
The host rechecks the raw base attribute or same-origin route and validates
each destination. The receipt reports the redacted snapshot base in `effective_base_url`
and the HTTP destination in `final_url`.

LinkeDOM provides `MutationObserver`.
`innerWidth` starts at 1024 CSS pixels, is writable through window/global and resets next
capture. Inline style reads mark partial without CSS/layout computation.
`localStorage` and `sessionStorage` use separate empty stores discarded after capture.
They share a hard limit of 200 keys and 65,536 UTF-8 bytes for keys and values. Any access
marks the capture partial with `ephemeral_storage_only`. There are no storage events.
Host requests validate destinations. Cross-origin API bodies require accepted CORS.
No authenticated fetch, arbitrary request headers or cookie model. Scripts follow parsing;
async/defer/event order is approximate. Layout/iframes/workers/WebSockets/media/browser CSP
enforcement are outside the subset.

Shims: `self` is window; `document.currentScript` is the running classic script or null;
`document.cookie` reads "" and ignores writes; `console` log/info/warn/error/debug do nothing.
`URL` and `URLSearchParams` accept absolute http(s) URLs or relative ones against an http(s)
base; other schemes throw TypeError, and only href, pathname, search and hash are writable.
The document reports `hidden=false` and `visibilityState="visible"`. Root `clientWidth`
tracks `innerWidth`. `matchMedia` checks screen/all and a single min/max-width in integer
pixels against the current width. Print and unsupported queries return false. Listeners
receive no change events. `requestIdleCallback` uses a cancellable zero-delay timer under
the same quotas, with `didTimeout=false` and up to 50 ms reported by `timeRemaining()`.
There is no crypto, MessageChannel or IntersectionObserver. BrewDoc never scrolls or
clicks to reveal lazy content. Known limits: crates.io calls
`new URL('a://')`, so with `auto` or `always` it refuses at `javascript_required` with
`URL page content was not produced by the bounded JavaScript engine`; bundlephobia needs crypto
and keeps its server-rendered content. A shell page whose content needs more than the bounded
engine provides refuses instead of converting. A fallback below still converts a page whose
static HTML holds the content: in one run, Wikipedia's World War II page exhausted the native
heap with `always` and converted from its original HTML as initial_html_heap_fallback.
Since 0.7.0 a script, style, title or textarea element created with an upper-case name, such as
`createElement('STYLE')`, converts like its lower-case form.

| JS budget | Maximum |
|---|---:|
| Host requests | 100 |
| Per response/snapshot | 8 MiB |
| Main document (non-HTML) response | 32 MiB |
| Aggregate decoded responses/outgoing search bodies | 32 MiB |
| Native heap; child process memory; OS-thread stack | 64 MiB; 256 MiB; 1 MiB |
| Native invocation; Promise jobs; pending timers | 250 ms thread CPU per call; 2,000; 200 |
| Fired timer callbacks, then original HTML fallback | 200 |
| Child CPU | 45 seconds |

On Windows x64, a Job Object limits the worker to one process, 256 MiB of
committed memory and 45 seconds of user CPU time. Closing the last job handle
terminates the worker. Before JS execution, a probe checks the job limits, private pipe
and guard page on a thread with a 1 MiB stack reservation.

On Linux and macOS, BrewDoc checks the guarded thread stack and probes native
fault handlers on an alternate signal stack in a separate process. Linux also
limits the worker's address space to 256 MiB. A native crash on any platform
refuses capture.

Charge search bodies once before sending. Increased timeout does not enlarge these budgets.
Timing-only expiry stops scripts/network after complete validated HTML exists. Cooperative recovery
returns current DOM partial with capture_timeout/pending work; a soft-window finish adds no
capture_timeout. Parent-cancelled unresponsive workers without hard failures use acquired
original HTML as initial_html_timeout_fallback, without refetch; JS completion/unobserved work is
unknown. Since 0.7.0 a worker that reports native heap exhaustion, a refused DOM snapshot
inspection (for example, page code replacing serializer methods) or more than 200 fired timer
callbacks (animation frames not counted) and then exits cleanly also uses the original HTML, as
initial_html_heap_fallback, initial_html_dom_fallback or initial_html_timer_fallback, instead of
refusing. Incomplete main responses, security/native faults, child crashes (including a Linux
address-space limit hit before the heap signal), a worker whose stop cannot be proved
(`JS child cancellation unproved`), the child memory cap and other quotas, including the pending
timer count, refuse without output and take precedence. Ordinary script/API errors can produce
useful partial DOM.

After checking the rendered page for challenges, BrewDoc can select the original HTML
as `initial_html_content_fallback` if the route and linked stylesheet results remain
unchanged. This returns a partial snapshot without replaying scripts or mixing views.

- A sole `main` or `article` that supplied all visible body text becomes empty or
  shows only `Loading…` or `Loading...`. Both documents must contain exactly one
  such section, counting hidden sections too. A `base[href]` inside either section
  or any child element in the rendered section, even a hidden one, blocks recovery.
  After clearing the section's contents, the complete parsed documents must serialize
  identically. A changed base, section attribute or surrounding control prevents a match.
- A script fails to load or execute, or a Promise rejection goes unhandled. The
  receipt must record that failure. The page passes shell checks but still has
  “JavaScript must be enabled” and a labelled link in `noscript`. The base, head
  text and serialized body after visibility filtering must match the initial view.
  This check allows fewer than 1,000 collapsed body characters and at most 200
  traversed nodes. It accepts only `div`, `p`, `span`, `br`, `img`, `a`, `noscript`,
  comments and body-level custom elements. A `role` or `contenteditable` attribute
  rules out this fallback.

URL receipts use brewdoc.receipt/2 with acquisition: redacted requested/final/base URLs, response/
snapshot identities, mode, capture status, effective timeout_seconds and explicit omissions.
Under `acquisition`, `snapshot.kind` identifies the selected DOM, original HTML or
embedded summary. A JS capture can use `javascript_dom`, `initial_html_timeout_fallback`,
`initial_html_heap_fallback`, `initial_html_dom_fallback`, `initial_html_timer_fallback`
or `initial_html_content_fallback`. Original HTML fallbacks mark capture partial and
count their own name as an error category. The receipt retains up to 16 error entries.
A static or JS capture of a shell can instead use `embedded_data` as described above.

Since 0.10.0, a successful URL conversion with `acquisition.capture_status` set to
`partial` appends `. Partial page capture. Some content may be missing.` to the
top-level `reason`. The JSON receipt remains the first line on stdout, including
with `--out`. The warning adds no text to Markdown and the exit code stays 0.
Use `acquisition.errors` and `acquisition.pending` to investigate. Pending work
alone can make a capture partial even when the error list is empty.

Since 0.7.0, acquisition also always has these keys:

| Key | Value |
|---|---|
| `http_status` | Final main-document HTTP status, including 200; on a refusal the last received status; null without a response |
| `redirect_count` | Main-document redirects followed, 0-5 |
| `challenge` | cloudflare, ddos-guard, aws-waf, yandex-smartcaptcha, hcaptcha, recaptcha, datadome, qrator, generic or login on a `challenge` refusal; else null |
| `charset`, `charset_source` | HTML decoding charset (WHATWG name) and its source: bom, header, meta, default or fallback; null for documents and before decoding |
| `render_js` | `auto` by default or on explicit Auto, `always` for forced execution or null when scripts are disabled |

Sub-request failures never change `http_status` or `redirect_count`. refusal_stage adds
`challenge` and `javascript_required`. Refusals at `status`, `redirect`, `challenge` and
`javascript_required` keep their fixed reason, such as `URL HTTP status refused: 403` or
`URL redirect limit exceeded after 5 hops (last status 302)`; other network stages report
`URL acquisition refused during <stage>`.
Document snapshots have kind `document`, capture status `static` or `not_applied`, no base URL and
the detected route. JS soft_window_seconds is min(12, timeout_seconds/2) with soft_window_origin
request; before 0.6.0 it equalled timeout_seconds. Query values/nonempty fragments are
redacted. Snapshot names are url-<first 16 URL SHA-256 hex><suffix>; Markdown identity names
those snapshot bytes. Every refusal names its real stage; its error record carries the redacted
URL that failed, or the final URL once fetched, and null before network stages and for every
`options` refusal, including `--article` after a document fetch. Local receipts
remain brewdoc.receipt/1. Exit 0 partial means valid conversion, not complete JS or
primary-content recovery. Frozen conversion is deterministic; live acquisition is mutable. No 90%
coverage or general browser compatibility is claimed.

Combining `--url` with a document or self-check, using `--fetch-css`, `--render-js`,
`--no-render-js` or `--timeout` without `--url`, or passing an invalid timeout or JS
mode produces exit 2 before acquisition. The two script flags are mutually exclusive.
--url with --sheet/--artifact refuses at `options` with exit 1 before HTTP. --article with a
document response refuses at `options` with the document route. The internal URL entry refuses
an unknown `render_js` mode at `options` with exit 1. Hard refusal preserves existing
destinations. Route structure/Markdown limits apply.

## Container documents

Since 0.9.1, the CLI and `run()` preserve decoded Unicode in DOCX headings, paragraphs
and tables, and in PPTX slide text, tables, picture metadata and speaker notes.
Control-character, ligature and whitespace cleanup still applies. Generated Markdown
uses UTF-8 bytes. Direct `render_doc()` and `render_presentation()` retain ASCII output.

DOCX accepts Transitional and Strict WordprocessingML. Main-story paragraphs and tables
retain source order. Title and Heading1 through Heading9 start chapters. Tabs become spaces
and explicit line breaks remain in prose. Text from nonempty text boxes appears in source
order, separated by spaces from surrounding text. BrewDoc does not reconstruct the boxes'
positions on the page. Words split across inline runs stay joined.

Tables retain every row with cells, even when all cells are empty. The first row becomes
the Markdown header even if blank. A spanning cell puts its text in the first column
of the span and leaves the rest empty. Invalid or nonpositive spans use one column. Nested tables
flatten into parent cells. Spaces separate nonempty paragraphs and nested cell text
within each outer cell. Inner table dimensions and empty inner cell positions are lost.
The reader omits images, headers, footers, footnotes, comments, tracked-change
reconstruction, list layout, style inheritance and vertical merge reconstruction.

For namespace-qualified `mc:AlternateContent`, only the first direct qualified `mc:Fallback`
is read. Choices are skipped; an alternative without a fallback contributes no text.
Nested fallbacks retain source order. This is not a `Requires` resolver or full MCE support.

PPTX follows relationships/declared slide order, including hidden/empty slides. Title placeholders
label units, otherwise Untitled; headings are ## Slide N: "<title>" with slide/000001 keys.
render_presentation tallies slides without a Slides metadata row. Grouped shape XML, paragraphs/runs
and table rows/cells retain order; merge continuations remain empty. Body notes follow content;
other notes placeholders are omitted. Pictures have no pixels and use this exact placeholder:

```text
Image: name="<name>"; size=<cx>x<cy> EMU; alt="<descr|none>"; caption="<title|none>"; source=<embedded|external>; bytes=<n|unknown>
```

Embedded counts come from package members; external pictures are never fetched. Charts/SmartArt/
audio/video/objects/animations/transitions, master-only text, styling/positioning are omitted.
Required package/presentation/slide relationships and XML must resolve inside the archive; malformed,
missing or invalid referenced picture/notes parts refuse. Optional absent relationships are accepted.
EPUB images with alt text become Markdown image links; DOCX images remain omitted.

### ZIP/XML reader limits

Since 0.4.1, these inclusive limits apply to Brewdoc-owned DOCX/PPTX reads and
workbook relationship, formula and VBA reads. PPTX embedded picture reads are
included. The cell rescan for [large workbooks](#workbook-projection-and-artifacts) has the
same maxima with separate counters. It reads only the selected sheets. XLS and ODS keep
all sheets in one part, so unselected sheets count toward the limits. BrewDoc can check a
sheet's size again before loading its values. That check has its own counters and accepts an
XLSB sheet part up to 256 MiB.
Native python-calamine value parsing is outside this envelope.

| Budget | Maximum |
|---|---:|
| ZIP members per archive, including directories, duplicates and ignored members | 4,096 |
| Declared/observed bytes per consumed member | 32 MiB |
| Actual decompressed bytes returned across one public operation | 256 MiB |
| XML elements per member parse; across the operation | 2,097,152; 4,194,304 |
| XML depth, root at 1 | 16,384 |
| Expanded text and attribute-value characters per member parse; across the operation | 33,554,432; 67,108,864 |

Characters are Unicode code points in expanded character data, including tails,
and parser-reported attribute values. Attribute names, namespace declarations and
empty-valued attribute counts have no separate character budget.
Every physical reread and logical XML parse counts
again, including archive reopenings and workbook inventory/artifact retrieval
within one `run` or artifact API call. Preflight and tree construction count as
one logical parse. Separate public calls start fresh budgets.

Consumed members must use ZIP_STORED or ZIP_DEFLATED. Previously readable selected
BZIP2/LZMA members and documents exceeding any budget now refuse; ignored members
do not receive the compression or member-byte check. The existing 16 MiB VBA
project limit remains stricter. No source-file, Markdown or formula-JSON size cap
is added by this envelope. EPUB retains its separate limits above.

Returned bytes are checked before Brewdoc retains an oversized chunk. XML depth,
elements and expanded characters are checked before ElementTree construction.
Bounded inert doctypes/internal entities retain OOXML behavior; EPUB's stricter
entity and encoding rules do not apply here. No external entities are fetched.
Limit/compression failures name the member and budget where applicable. If the rescan
stops at a limit, the sheet normally keeps all its values and says so. It is refused by name
only if python-calamine's values cannot be loaded, for example when an XLSX sheet part itself
exceeds a limit above. For a refusal, `run`
returns exit 1, zero units and empty Markdown; requested available inspection artifacts
follow the independent contract above. Raising readable APIs
raise `BrewdocError`. Complete successful output is preserved, with no truncation.

These are selected-reader policy limits, not a process memory cap or universal
security guarantee. ZipFile allocates its central directory before member
admission. Codec buffers, Expat token/entity expansion and callback dictionaries
or names allocated before counters, native calamine buffers/cell grids, raw source
hashing, formula serialization, Markdown assembly and output staging/rollback
are outside the guarantee. Source identity and concurrent file mutation handling
are unchanged. A file below these limits can still require substantial memory/time.

## Workbook projection and artifacts

Readable grids use generated `Row` and spreadsheet-letter column headers, with source
row numbers and literal A1 addresses. The first source row remains data. Source sheet
ordinals and occupied ranges survive selection; sparse distant cells do not imply a filled
rectangle. Source error values, missing cached results and explicit blanks remain distinct
with three exceptions: a sheet with the `All stored values are shown` notice and an unreadable XLS
record, both described below, and an error in an XLSB short cell record (types 12-18), which
appears empty without that notice.
Merge ranges are retained without inventing values for covered cells. `--sheet` selects
only the readable projection and legacy artifacts; inspection still reads all source sheets,
including hidden structures.

When the inspection report cannot hold every cell of a large workbook, BrewDoc scans the
source cells again for the readable grid. Dates need python-calamine's typed values, which
BrewDoc reads for sheets whose filled cells span at most 2,000,000 cells, counting the empty
cells between them. Beyond that, XLSX, XLSM, XLSB and XLS dates appear as stored numbers and
the sheet says `Stored numbers shown; date formats were not applied.`

Complete large workbooks need more time and memory than in 0.11.0, which dropped rows. On
macOS ARM64, the measured peak for one sheet with 2 million cells was about 2.3 GiB for XLS
and 1.9 GiB for XLSB.

If the scan cannot finish or cannot read a cell but the values can be loaded, the sheet has
a notice that starts with `All stored values are shown, but` and gives the reason. Formula
errors and missing results can then appear empty or as 0. In XLS the notice appears only when
the scan stops early. Other unreadable XLS records leave the `cells` coverage in the
inspection report `partial`. If the values cannot be loaded within the limits, conversion
refuses with `sheet '<name>' cannot be rendered completely: <reason>`.

For root `.ods` workbooks, complete horizontal repeats of at least 16 identical styled explicit
blank cells can be summarized. Eligibility uses consecutive, matching native `content.xml`
cell findings with consecutive addresses and matching repetition details. The recorded source
attributes must consist of the ODF table namespace's `style-name` and `number-columns-repeated`,
with a nonempty style. Conflicting findings, merges and incomplete repeats prevent folding.
The readable grid folds only a safe right tail of at least 16 cells, keeping its first cell
and an inclusive `Explicit blanks: B5:XFD5 (16383 cells, first shown).` range note, for example.
Other values or merge boundaries can shorten or prevent folding. Occupied source ranges
retain their original extent, and absent cells remain distinct from explicit blanks.

The Extracted content supplement independently summarizes each eligible complete repeat,
including unselected sheets, with its inclusive range, count, first and last finding IDs
and shared details. The original findings, coverage, limits and receipt inspection counts
remain intact. Request `--artifact inspection/report=inspection.json` or use
`read_document_artifact(path, "inspection/report")` to recover the exact full report bytes.

The following table describes the existing workbook artifact API, not native inspection:

| Input | Formulas | VBA | Constraint |
|---|---|---|---|
| .xlsx | brewdoc.formulas/1 JSON per selected formula-bearing sheet | Unavailable | No evaluation, rewriting or inferred dependencies |
| .xlsm | Same as .xlsx | Related vbaProject.bin when present | Exact opaque bytes |
| .xlsb | Unavailable through pinned binding | Related vbaProject.bin when present | Exact opaque bytes |
| .xls/.ods | Unavailable through pinned binding | Unavailable | Cached values still render |

That API exposes opaque VBA projects. Independent inspection also recovers supported native
formula records and readable VBA source with source locations; unsupported records keep explicit
coverage limits. Projects and modules never execute.
Stable explicit keys select artifacts; typed formula APIs enumerate selected formula sheets.
Artifact requests do not change Markdown bytes. Numbers stay as stored (for example 85.0);
within the span limit above, dates use ISO days and exposed datetime values retain their full
`isoformat()` precision.
No timezone or unexposed time is inferred from source formatting. Workbook cells and labels
preserve ordinary Unicode, with the existing named control/ligature cleanup and whitespace handling.
ODS text without a value type and XLSB rich text can come out as empty cells without a notice,
as in 0.11.0. The inspection report keeps that text.
Formula Markdown contains cached values, not recalculated results.

## OpenDocument text and presentations

ODT/ODP require unique `mimetype`, `META-INF/manifest.xml` and `content.xml` members,
matching qualified media types and the expected office body. Missing, duplicate, malformed
or consumed encrypted content refuses. Optional styles/settings/metadata are ignored.
The readable adapter never fetches external resources, decrypts or executes macros.

ODT keeps ordered paragraphs, heading chapters, section/list descendants and tables.
Inline spans, hyperlink labels, tails, `text:s` space counts, tabs and line breaks retain
text; list numbering, notes, comments and tracked-change history are omitted. ODT drawing text,
bibliography containers and fields outside that inline vocabulary are not read.
ODP keeps direct page order, including hidden/empty slides, grouped text and frame tables.
The first nonempty title-class frame labels a slide, otherwise its declared name or Untitled.
Masters and automatic headers/footers are omitted. Images, charts, equations, embedded objects,
styles, positioning and layout are not carried. This is qualified text extraction, not full
ODF conformance validation or fidelity.

Tables expand explicit row/cell repeats and covered cells, retaining merged owner text once.
Malformed/nonpositive counts and contradictory merged grids refuse. The shared
[ZIP/XML reader limits](#zipxml-reader-limits) apply to all selected ODF reads and parses.
Additional inclusive expansion limits are 256 columns, 65,536 slots per table, 262,144 slots
per operation and 33,554,432 expanded characters per operation. Empty slots and
every repeated text copy count. Space counts and repeats are checked before materialization.
No source-size or final-Markdown cap is added; these limits do not bound process memory.

## MIME email

EML emits one chapter. Its first decoded Subject labels it, otherwise Untitled.
From, To, Cc, Date, Subject and Message-ID appear in that fixed order; repeated values retain
source order within each name. Encoded words decode strictly and headers unfold without
address/date normalization. Names and headers are literal data, never active Markdown or paths.

Stdlib body selection prefers plain over HTML, even when HTML occurs first. An empty plain
body stays empty. Related-root selection follows stdlib; attachment dispositions are excluded,
while a filename alone does not exclude an inline text body. Only the selected body decodes,
with its declared charset or ASCII when absent. Invalid selected text, unknown charset/transfer
encoding, consumed structure defects and base64 defects refuse. Literal quoted-printable
recovery follows stdlib. Plain bodies retain literal text with CRLF/bare CR normalized to LF.
Missing supported body is stated explicitly.

Selected HTML uses the existing offline HTML renderer, its clean profile including the landmark
drop, and its 8 MiB UTF-8 input and structural limits; it needs the same supported parser
runtime. No article selection is applied.
Named inline parts and attachment names appear in MIME order, with unnamed attachment markers.
The readable attached-message inventory stops at `message/rfc822`. Attachment payloads,
nested-message bodies, unselected alternatives and non-body inline resources are omitted
from that projection. The readable text also omits Bcc, routing and signature fields.
No decryption or signature verification occurs.

Independent inspection inventories MIME parts and admits recoverable payloads.
It recognizes a blank line between headers and body even when adjacent lines use
different CR, LF or CRLF endings. This preserves the body bytes and link offsets.

The parser admits at most 1,024 retained MIME nodes before constructing the next node.
Root depth one is checked against a maximum of 64 before body selection. Parser recursion
failure is a named refusal. The stdlib parser can recurse and retain encoded payloads before
that depth check. There is no EML raw-size, attachment-size, decoded-plain-body or final-output
cap; node/depth checks do not guarantee streaming, constant memory or process memory safety.

## Excluded

CSV/TSV are intentionally unsupported/unplanned; agent systems can read their text tables directly.

## Deferred

Not currently planned: .doc/.ppt readable adapters (including Word 97 piece tables) and .rtf.
The CFB inspection reader does not add these supported input formats.

## Never

OCR or ML layout models. Local conversion never uses networking; deliberate --url acquisition
is the exception. Missing PDF text layers are named refusals, not guessed content.
