# Source review of all 55 documents

[Summary and capture method](README.md) · [Input catalog](../../CATALOG.md) · [Review criteria](../../METHODOLOGY.md#review-source-content-and-report-results)

Each input ID links to its source annotation. The findings cover the named locations.
**Success** means the checked text, values and associations had no material issue.
**Warning** means a limitation, uncertainty or expected refusal matters for reuse.
**Failure** means unusable content for the stated purpose or an unexpected execution
failure. No input received that verdict. These labels describe the readable output,
even where inspection separately preserves a missing detail.

Only six PDFs changed their Markdown. The first table describes the differences.
For every other file the finding applies to both versions. All rows except the
image-only patent produced Markdown in both passes of each version. The
[annotation scope](../../annotations/README.md) may differ from the checks here.
For example, the Herland text comparison covers every paragraph, while the
manual narrative review samples three chapters.

## 0.9.0 results by extension

| Extension | Inputs | Core | Feature probes | Success | Warning |
|---|---:|---:|---:|---:|---:|
| PDF | 9 | 9 | 0 | 3 | 6 |
| DOCX | 6 | 0 | 6 | 1 | 5 |
| ODT | 1 | 0 | 1 | 1 | 0 |
| PPTX | 4 | 0 | 4 | 3 | 1 |
| ODP | 1 | 0 | 1 | 0 | 1 |
| HTML | 7 | 1 | 6 | 4 | 3 |
| EPUB | 2 | 1 | 1 | 2 | 0 |
| EML | 1 | 0 | 1 | 1 | 0 |
| MD | 1 | 0 | 1 | 1 | 0 |
| TXT | 1 | 0 | 1 | 1 | 0 |
| ODS | 5 | 0 | 5 | 2 | 3 |
| XLS | 5 | 1 | 4 | 2 | 3 |
| XLSB | 3 | 0 | 3 | 3 | 0 |
| XLSM | 3 | 0 | 3 | 3 | 0 |
| XLSX | 6 | 1 | 5 | 3 | 3 |
| **Total** | **55** | **13** | **42** | **30** | **25** |

## Changes in the six PDFs

| Input | 0.8.0 | 0.9.0 | Normalized receipt |
|---|---|---|---|
| LLaMA | Chart ticks became a table and Table 11 put the family label beside 33B. | The label starts at 7B, the false table is gone and the boxed prompt reads across the page. | Changed |
| Direct Preference Optimization | A denominator lost terms and the proof repeated factors. | Both equations recover those terms and the Table 3 caption stays together. | Changed |
| OLMo | Metric arrows became question marks and a sentence ending came before its paragraph. | The arrows and two-column continuation are readable. The footnote ambiguity remains. | Changed |
| EIA energy markets | A 17th column split labels and dotted leaders. Wrapped labels added rows. | The 16 fields align across 22 data rows, including all 330 numbers. This was the only change in verdict. | Unchanged |
| Federal Register | Wrapped headers and labor costs split across rows and fields. | Both cost segments now have five fields. Some adjacent prose still interleaves. | Changed |
| NIST cloud computing | Typographic quotes became ASCII. | Original quotes return. The definitions and erratum retain their meaning. | Unchanged |

## Core documents

| Input and annotation | Source locations reviewed | 0.8.0 | 0.9.0 | Finding |
|---|---|---|---|---|
| [pdf-arxiv-2302.13971v1](../../annotations/pdf-arxiv-2302.13971v1.json) | pp. 6–8, Tables 8, 10 and 11, Figure 2 and adjacent prose. p. 27 boxed prompt | warning | warning | Table 11 now groups eight scores across four model sizes under the correct family label. Figure 2 no longer creates a spurious grid and the boxed prompt reads across the page. Table 10 remains aligned text with its caption, and left-column prose separates Table 11 from its caption. |
| [pdf-arxiv-2305.18290v3](../../annotations/pdf-arxiv-2305.18290v3.json) | pp. 9–10, Tables 1–2. pp. 16–17, derivation after Eq. 17 and Lemma 1 proof. p. 22, Table 3 | warning | warning | The missing exponential terms are restored, duplicated factors are removed and the caption is continuous. Table 3 still emits both prompts before both responses, obscuring individual pairings. |
| [pdf-arxiv-2402.00838v4](../../annotations/pdf-arxiv-2402.00838v4.json) | p. 3, Tables 1–2 and neighboring columns. p. 8, Table 4 and footnote 7. p. 19, Figure 4 and following bullets | warning | warning | The five Dolma fields, totals, metric arrows and two-column continuation are readable. The unavailable TruthfulQA score and superscript footnote 7 in Table 4 still appear as `-7`, which can be mistaken for a score. |
| [pdf-eia-steo-table1](../../annotations/pdf-eia-steo-table1.json) | p. 1, two header tiers, all 22 numeric rows, wrapped fuel and income labels, notes a–d and forecast explanation | warning | success | One descriptor, twelve quarterly columns and three annual columns align with the grouped headers. All 330 numeric entries keep their order and the wrapped labels stay with the right series. The notes explain the source shading. |
| [pdf-fbi-nics-background-checks-2015-11](../../annotations/pdf-fbi-nics-background-checks-2015-11.json) | p. 1, banner, grouped headers, 55 geography rows, Rentals blanks, totals and notes | warning | warning | The 25-column grid retains distinct geography records, blank rental fields and the 2,236,457 total. The title banner becomes the Markdown header above the two actual header tiers, so direct header-based import needs adjustment. |
| [pdf-federal-register-2020-17221](../../annotations/pdf-federal-register-2020-17221.json) | pp. 4–6, running heads and both Estimated Costs segments. pp. 7–14, procedure references and annotated image figures | warning | warning | Both cost segments now have five fields, with the three and two actions aligned to their costs. Page 7 still interleaves neighboring prose columns. Image-only procedure text is unavailable, leaving no body text on p. 8. |
| [pdf-nist-sp800-145](../../annotations/pdf-nist-sp800-145.json) | p. 2, publication identifier and title. p. 4, errata. pp. 6–7, definition, service and deployment models and note 3 | success | success | The four-field erratum keeps its date and quoted page correction. The definition, continuation of PaaS, deployment models and footnote remain readable in order, with the original typographic quotes restored. |
| [pdf-us-patent-223898-scan](../../annotations/pdf-us-patent-223898-scan.json) | pp. 1–5, image-only drawing, patent text and correction pages. CLI refusal and absent Markdown | warning | warning | All five pages lack a text layer. The explicit no-OCR refusal correctly produces no Markdown. |
| [pdf-us-senate-expenditures](../../annotations/pdf-us-senate-expenditures.json) | p. 1, grouped service dates, compensation rows and wrapped travel records ending 0004, 0005, 0032 and 0045 | success | success | Seven fields preserve blank compensation dates, service start and end dates, and the sampled wrapped descriptions with their amounts. The 46 blank positions are unchanged. |
| [xls-census-st-est00int-01](../../annotations/xls-census-st-est00int-01.json) | ST-EST00INT-01.xls!A1:N70, merges A1:N1, A2:N2, A3:A4, B3:B4, C3:L3, M3:M4, N3:N4, A69:N69, A70:N70, A63:N63, A64:N64, A65:N65, A66:N66, A67:N67, A68:N68 | warning | warning | All 980 positions match after whitespace cleanup, including 751 numbers. The 15 merges are in inspection. Footnote markers touch the years in B3, M3 and N3, making dates such as `20001` ambiguous. A63, A65 and A70 lose whitespace only. |
| [xlsx-census-nst-est2024-pop](../../annotations/xlsx-census-nst-est2024-pop.json) | NST-EST2024-POP!A1:G68, merges A64:G64, A65:G65, A66:G66, A67:G67, A68:G68, A63:G63, A1:G1, A2:G2, A3:A4, B3:B4, C3:G3, H3:AJ3 | warning | warning | All 476 value-grid positions match after whitespace cleanup, including 347 numbers. Explicit blanks H3:AJ3 widen the seven-column dataset to 36 columns. Inspection retains all 11 merges and original spacing at A63:A64. |
| [html-apache-httpd-allowmethods](../../annotations/html-apache-httpd-allowmethods.json) | Body chapter 1, header links and breadcrumb through footer, six headings, both tables (rows 1–5 and 1–6), all ten code elements, four images and language button | success | success | Both two-column tables preserve all 22 cells. The syntax pipe and line break survive escaping. Both Location examples retain indentation, the TRACE caution and footer survive, and only the two images with alt text appear. The static output omits the language toggle as declared. |
| [epub-standardebooks-herland](../../annotations/epub-standardebooks-herland.json) | Package and navigation, spine items 1–16 and all 1,410 paragraphs in XML order. Manual checks cover front and back matter, narrative samples in chapters I, VI and XII, and chapter VI verse | success | success | All chapter labels and ordered paragraph text match after accounting for Markdown markup and layout whitespace. The verse, quoted passages, U+FEFF before em dashes, nonbreaking spaces in the colophon and two logo descriptions survive. Image pixels were not evaluated. |

## Feature probes by extension

### Documents and presentations

| Input and annotation | Source locations reviewed | 0.8.0 | 0.9.0 | Finding |
|---|---|---|---|---|
| [docx-libreoffice-negative-cell-margin-twips](../../annotations/docx-libreoffice-negative-cell-margin-twips.json) | word/document.xml, body blocks 1–2, all three table rows, last-row gridSpan=2, trailing empty paragraph | warning | warning | The Body chapter retains both populated rows, the two names and the empty first-row fields. The wholly empty third row and its two-column span disappear, so the table shape is incomplete. |
| [docx-poi-deep-table-cell](../../annotations/docx-poi-deep-table-cell.json) | word/document.xml, body block 1, all 5,000 nested tables and the complete sequence of level labels 0–4999 | warning | warning | Every level number appears once in order. Flattening produces one uninterrupted cell with adjacent labels joined at each boundary, losing the hierarchy and word separation. |
| [docx-poi-table-alignment](../../annotations/docx-poi-table-alignment.json) | word/document.xml, body blocks 1–12, tables at 1, 3, 5, 7, 9 and 11, all 54 cells and six alignment properties | success | success | All six 3×3 matrices retain the same spelling and cell order, from Loren to ex. Direct alignment differences are formatting outside the readable contract. |
| [docx-poi-three-col-head](../../annotations/docx-poi-three-col-head.json) | word/document.xml, body paragraphs 1–10, Heading1 at block 3, page break at 9, word/header1.xml | warning | warning | The two chapters preserve all five populated body paragraphs in order, including the final paragraph after the page break. The three distinct header labels are absent from readable output under the documented main-story limit. |
| [docx-tika-testword](../../annotations/docx-tika-testword.json) | word/document.xml, body blocks 1–23, title and headings 1–6, table 12 including nested R2C2, link paragraphs 15–16 and 23, header1.xml and footer1.xml | warning | warning | Four chapters preserve heading order, link labels and the outer 3×2 grid. The nested 2×2 table collapses into one field with `tableMore` across its cell boundary. The separate header and footer are documented omissions. |
| [docx-tika-testword-various](../../annotations/docx-tika-testword-various.json) | word/document.xml, blocks 1–43, alternate text box 1, lists 7–14, table 22, Japanese and Gothic 24–28, caption 33, columns 37–40 and word/footnotes.xml | warning | warning | The text box appears once, both lists and all six table cells survive, and the column paragraphs keep XML order. The ASCII projection replaces 12 Japanese and six Gothic characters with question marks and joins the text box to the next phrase. |
| [odt-tika-openoffice2](../../annotations/odt-tika-openoffice2.json) | content.xml, first text body, both paragraphs and the explicit text:s element between “for” and “the” | success | success | The Body chapter keeps the full sentence, version and word boundary “for the Mac.” The trailing empty paragraph adds no text. |
| [pptx-poi-table-test](../../annotations/pptx-poi-table-test.json) | ppt/presentation.xml relationships, slide 1, first shape, all 18 cells of the 6×3 table | success | success | The untitled slide retains the full six-row, three-column empty grid. No values were invented. |
| [pptx-poi-testppt](../../annotations/pptx-poi-testppt.json) | ppt/presentation.xml relationships, slides 1–3, title, subtitle and all body paragraphs including blank placeholders | success | success | The title and subtitle, complete test paragraph and ordered word list through Investment survive. Both blank title placeholders yield untitled slides, with two nonbreaking spaces normalized. |
| [pptx-python-pptx-test](../../annotations/pptx-python-pptx-test.json) | ppt/presentation.xml relationships, slide 1, centered title and subtitle placeholders | success | success | The single slide uses “Presentation Title Text” as its heading and keeps “Subtitle Text” once below it. |
| [pptx-tika-testppt-various2](../../annotations/pptx-tika-testppt-various2.json) | ppt/presentation.xml relationships, slides 1–10, slide 2 table, notesSlides 1–3, image5.jpg and image9.emf, hidden slide 9 and footer on slide 10 | warning | warning | All ten slides retain order, the 3×5 grid keeps blanks, and both populated notes survive. Both picture placeholders match EMU sizes and byte counts. As documented, charts, SmartArt and embedded objects have no readable representation. |
| [odp-tika-master-footer](../../annotations/odp-tika-master-footer.json) | content.xml, page1 title and subtitle frames, empty slide body and notes, styles.xml Default master footer | warning | warning | The declared empty page1 slide remains addressable. The only meaningful phrase belongs to the master footer, which the readable projection explicitly excludes. |

### HTML, EPUB, email and raw text

| Input and annotation | Source locations reviewed | 0.8.0 | 0.9.0 | Finding |
|---|---|---|---|---|
| [html-mdn-document-structure](../../annotations/html-mdn-document-structure.json) | Body chapter 1, header, navigation and search form, five article paragraphs across two subsections, Related aside and copyright footer | warning | warning | The article and all five related links retain their order and the ellipsis. Landmark and control filtering removes four navigation links, the search controls and the copyright footer, limiting use as a complete page outline. |
| [html-mdn-first-form-styled](../../annotations/html-mdn-first-form-styled.json) | Body chapter 1, POST form, all three label associations, text and email inputs, textarea and submit button | warning | warning | Name, E-mail and Message remain in order. The declared control omission leaves no field types, associations, submission target or Send your message button text. The labels alone convey only part of the form. |
| [html-mdn-flexbox0](../../annotations/html-mdn-flexbox0.json) | Body chapter 1, header and three articles, all four paragraphs | success | success | The heading and all three article titles remain in order. Each repeated paragraph appears in its own article with PBR&B intact, followed by the distinct final paragraph. CSS layout is outside this static text check. |
| [html-mdn-items-sold-headers](../../annotations/html-mdn-items-sold-headers.json) | Body chapter 1, heading, August 2016 caption, table rows 1–7, all 40 source cells and five spans | success | success | The 7×7 grid retains both header tiers, all 25 city-by-product values and ten empty positions. Clothes and Accessories cover the correct products, and the two country labels each appear once beside their first city. |
| [html-mdn-planets-data](../../annotations/html-mdn-planets-data.json) | Body chapter 1, linked caption, table rows 1–10, all 106 source cells, six spans, four superscripts and Pluto note | warning | warning | The 10×12 grid preserves all nine records, 19 blank positions, signed temperatures, °C and both links. Flattening superscripts changes 10²⁴ kg and 10⁶ km to `1024kg` and `106km`. The mass and distance scales require source verification. |
| [html-mdn-timetable-caption](../../annotations/html-mdn-timetable-caption.json) | Body chapter 1, heading and Florence’s timetable caption, rows 1–5 and columns 1–8 | success | success | All 40 cells stay aligned. Thirteen lessons occupy the correct weekdays and periods. The 16 blanks include the corner and both weekend columns. |
| [epub-epubcheck-minimal](../../annotations/epub-epubcheck-minimal.json) | Package metadata and navigation, spine item 1, content_001.xhtml heading and sole paragraph | success | success | The publication title, language and NOID match the package. The content 001 navigation label targets the single chapter, with Loomings followed by Call me Ishmael. |
| [eml-tika-rfc822-dkim](../../annotations/eml-tika-rfc822-dkim.json) | Root message, all seven source headers and complete plain-text body from Hi. through Joe | success | success | All five supported headers keep their literal values, including the date offset and message ID. Blank lines in the body survive. Received and DKIM-Signature are declared exclusions. Signature validity was not tested. |
| [md-calamine-readme](../../annotations/md-calamine-readme.json) | Entire UTF-8 source, lines 1–419 from the title through the MIT license | success | success | All 13,296 readable bytes match the source, including code fences, lists, Unicode and the final LF. |
| [txt-nasa-giss-global-temperature-index](../../annotations/txt-nasa-giss-global-temperature-index.json) | Entire source, lines 1–176, including the 1880–2026 fixed-width series and conversion example | success | success | All 17,039 readable bytes match the source, including column spacing, signs, missing-value markers and the absence of a terminal newline. |

### ODS and XLS workbooks

| Input and annotation | Source locations reviewed | 0.8.0 | 0.9.0 | Finding |
|---|---|---|---|---|
| [ods-calamine-any-sheets](../../annotations/ods-calamine-any-sheets.json) | Visible!A1:B5, B5:XFD5. Hidden (empty value grid). VeryHidden (empty value grid). Chart (empty value grid) | warning | warning | All four sheet names and seven populated cells survive. Styled blanks in B5:XFD5 expand a two-column dataset to 16,384 columns. The chart has no readable rendering. |
| [ods-calamine-date](../../annotations/ods-calamine-date.json) | Sheet1!A1:B4 | success | success | All eight values match. A2 retains 2021-01-01T10:10:10 and A4 retains 10:10:10.123456, as stored in content.xml. |
| [ods-calamine-issues](../../annotations/ods-calamine-issues.json) | datatypes!A1:A6. Sheet1!A2:A2. issue2!A1:B3. issue5!A1:A1. issue6!A1:A4, A5:A6. spc_chrs!A1:A8 | success | success | All six sheets retain their order, including Sheet1 starting at A2. The five cached results, midnight datetime, symbols and accented text match. The explicit blank at issue6!A6 is distinguished from A5. |
| [ods-calamine-merged-cells](../../annotations/ods-calamine-merged-cells.json) | Sheet1!A1:C3, merges A2:A3 | warning | warning | All seven strings retain their positions. The grid shows A3 as blank under A2. The vertical A2:A3 relationship is explicit only in the inspection section. |
| [ods-calamine-special-cells](../../annotations/ods-calamine-special-cells.json) | sheet1!A1:A5 | warning | warning | All five strings retain their words. The readable grid flattens A1's line break and normalizes repeated or edge spaces in A2:A5. Inspection preserves the exact strings. |
| [xls-calamine-any-sheets](../../annotations/xls-calamine-any-sheets.json) | Visible!A1:B5. Hidden (empty value grid). VeryHidden (empty value grid). Chart!A1:B3 | warning | warning | All four sheet names, seven populated cells on Visible and six numeric cells on Chart survive. The readable grid omits chart graphics and sheet visibility distinctions. |
| [xls-calamine-date](../../annotations/xls-calamine-date.json) | Sheet1!A1:B3 | success | success | All six cells retain the two calendar dates, the 10 days, 15:10:10 duration in A3 and integer values 15 through 17. |
| [xls-calamine-merge-cells](../../annotations/xls-calamine-merge-cells.json) | Sheet1!A1:C2, merges A1:B1, A2:A4, B2:D4 | warning | warning | All four strings remain at their source addresses and the range extends through D4. The three merged regions are documented in inspection but appear as separate cells in the grid. |
| [xls-calamine-xls-formula](../../annotations/xls-calamine-xls-formula.json) | Sheet1!A1:A4. Sheet2!A1:A1 | success | success | Both grids retain all five numeric values. Sheet1!A2:A4 show the three cached results 20.0, 110.0 and 65.0. Inspection records the formulas, including references to Sheet2!A1. |

### XLSB, XLSM and XLSX workbooks

| Input and annotation | Source locations reviewed | 0.8.0 | 0.9.0 | Finding |
|---|---|---|---|---|
| [xlsb-calamine-date](../../annotations/xlsb-calamine-date.json) | Sheet1!A1:B3 | success | success | All six cells match, including dates on January 1 and 2, 2021, the 10 days, 15:10:10 duration and three numeric values. |
| [xlsb-calamine-issue127](../../annotations/xlsb-calamine-issue127.json) | Sheet1 (empty value grid). Sheet2 (empty value grid). Sheet3 (empty value grid). Sheet4 (empty value grid). Sheet5 (empty value grid). Sheet6 (empty value grid). Sheet7 (empty value grid). Sheet8 (empty value grid) | success | success | The eight empty worksheets remain ordered and named, with no invented data grid. |
| [xlsb-calamine-issues](../../annotations/xlsb-calamine-issues.json) | datatypes!A1:A6. issue2!A1:B3. Sheet1!A2:A2. issue5!A1:A1. issue6!A1:A4, A5:A6. spc_chrs!A1:A8 | success | success | All six sheets retain their order, date, boolean, five cached formula results and Unicode symbols in spc_chrs!A6:A8. Sheet1 starts at A2 and issue6!A6 is explicitly blank. |
| [xlsm-calamine-issue221](../../annotations/xlsm-calamine-issue221.json) | Sheet1!A1:B2 | success | success | All four address-labelled strings match their source coordinates. The package contains no VBA project. |
| [xlsm-calamine-issue3](../../annotations/xlsm-calamine-issue3.json) | Sheet1!A1:B1. Sheet2 (empty value grid). Sheet3 (empty value grid) | success | success | Sheet1 retains 1.0 and a in adjacent cells. Sheet2 and Sheet3 remain separate empty sheets. |
| [xlsm-calamine-vba](../../annotations/xlsm-calamine-vba.json) | Sheet1 (empty value grid). Sheet2 (empty value grid). Sheet3 (empty value grid). xl/vbaProject.bin, VBA/testVBA | success | success | Three empty worksheets remain in order. The artifact inventory identifies the 15,360-byte VBA project and inspection includes the testVBA module. No code was executed. |
| [xlsx-calamine-any-sheets](../../annotations/xlsx-calamine-any-sheets.json) | Visible!A1:B5. Hidden (empty value grid). VeryHidden (empty value grid). Chart (empty value grid) | warning | warning | All four sheet headings and seven populated cells survive. The readable grid omits the chart and hidden states. Inspection distinguishes hidden, veryHidden and chartsheet declarations. |
| [xlsx-calamine-date](../../annotations/xlsx-calamine-date.json) | Sheet1!A1:B3 | success | success | All six values match, including two ISO calendar dates, the multi-day duration in A3 and the three numeric values in B1:B3. |
| [xlsx-calamine-inventory-table](../../annotations/xlsx-calamine-inventory-table.json) | Sheet1!A1:C5 | success | success | All 15 cells in Table1 match. Item, Type and Quantity retain four records, with quantities 50, 200, 60 and 100 in source order. |
| [xlsx-calamine-merge-cells](../../annotations/xlsx-calamine-merge-cells.json) | Sheet1!A1:C2, merges A1:B1, A2:A4, B2:D4 | warning | warning | All four strings and the extent through D4 survive. The grid flattens three merges into separate cells, with the original spans recoverable in inspection. |
| [xlsx-calamine-temperature-table](../../annotations/xlsx-calamine-temperature-table.json) | Sheet1!A1:B3. Sheet2!A1:B3 | success | success | Both named tables retain all 12 positions. The original headers, 22.2222 and 72.0 on Sheet1, and 12.5 and 64.0 on Sheet2 remain correctly associated. |
