"""The closing source summary: what it says, what it leaves to the report and how short it stays."""

import base64
import json
import re
import zipfile

import pytest

import brewdoc
from brewdoc import _source_summary, inspection, service
from test_contract import OFFICE, PACKAGE, docx
from test_extraction_regressions import _image_button_pdf
from test_inspect_pdf import _pdf
from test_presentations import A, P, base_parts, pptx, slide
from test_spreadsheets import ZERO_SHEET_PROJECT, formula_book, rewrite_member, vba_book, vba_relationship

REPORT = "All details are in the report (%s entries)%s `--artifact inspection/report=report.json`."
ODF = " ".join('xmlns:%s="urn:oasis:names:tc:opendocument:xmlns:%s:1.0"' % (name, name)
               for name in ("office", "text", "table"))
NOTE = '<office:annotation><text:p>Remark</text:p></office:annotation>'
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PAGE = ('<html><head><title>Page</title><!-- build 7 --><script src="https://cdn.example/app.js"></script>'
        '<link rel="icon" href="https://cdn.example/icon"></head><body><p><a href="https://a.example/x">shown</a> '
        '<a href="/about">About</a> <a href="#top">Top</a></p><map><area href="map/1.html"></map>'
        '<iframe src="inner.html"></iframe><form><input name="query"></form>'
        '<script>go()</script><script>stop()</script></body></html>')


def web_page(path):
    """Write a page with shown, relative and hidden addresses, three scripts, a frame, a form field and a comment."""
    path.write_text(PAGE, encoding="utf-8")


def field(instruction):
    """Return a Word field with its instruction and the result that Word shows."""
    return ('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText>%s</w:instrText></w:r><w:r><w:fldChar '
            'w:fldCharType="separate"/></w:r><w:r><w:t>7</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
            % instruction)


def letter(path):
    """Write a text document with a header, a comment, deleted, hidden and imported text, fields and an unknown file."""
    run = "<w:r><w:rPr>%s</w:rPr><w:t>%s</w:t></w:r>"
    docx(path, "<w:p><w:pPr><w:rPr><w:vanish/></w:rPr></w:pPr><w:r><w:t>Body</w:t></w:r>%s</w:p><w:p>%s</w:p>"
         '<w:p><w:del><w:r><w:delText>gone</w:delText></w:r></w:del></w:p><w:altChunk xmlns:r="%s" r:id="rId9"/>' % (
             "".join(run % item for item in (
                 ("<w:vanish/>", "secret"), ('<w:vanish w:val="0"/>', " and more"), ("<w:webHidden/>", " 7"))),
             "".join(map(field, (" PAGE ", " DDEAUTO cmd.exe &quot;/k calc&quot; ", " MACROBUTTON Run Click ",
                                 " INCLUDETEXT other.docx "))), OFFICE))
    with zipfile.ZipFile(path, "a") as package:
        package.writestr("word/header1.xml",
                         '<w:hdr xmlns:w="%s"><w:p><w:r><w:t>Draft</w:t></w:r></w:p></w:hdr>' % WORD)
        package.writestr("word/comments.xml", '<w:comments xmlns:w="%s"><w:comment w:id="1"><w:p><w:r><w:t>Why?</w:t>'
                                              "</w:r></w:p></w:comment></w:comments>" % WORD)
        package.writestr("word/styles.xml", '<w:styles xmlns:w="%s"><w:style><w:rPr><w:vanish/></w:rPr></w:style>'
                                            "</w:styles>" % WORD)
        package.writestr("word/_rels/document.xml.rels", '<Relationships xmlns="%s"><Relationship Id="rId9" '
                         'Type="%s/aFChunk" Target="part.html"/></Relationships>' % (PACKAGE, OFFICE))
        package.writestr("word/part.html", "<p>imported</p>")
        package.writestr("word/embeddings/oleObject1.bin", b"payload")
        package.writestr("word/raw.dat", b"\x00\x01")


def broken_notes(path):
    """Write a text document whose footnote part cannot be parsed."""
    docx(path, "<w:p><w:r><w:t>Body</w:t></w:r></w:p>")
    with zipfile.ZipFile(path, "a") as package:
        package.writestr("word/footnotes.xml", "<w:footnotes>")


def slides(path):
    """Write one slide with a visible and a hidden shape."""
    shape = ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="Box"%s/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr/><p:txBody>'
             "<a:bodyPr/><a:p><a:r><a:t>%s</a:t></a:r></a:p></p:txBody></p:sp>")
    pptx(path, {**base_parts([("rId1", "slides/slide1.xml", False)]), "deck/slides/slide1.xml": slide(
        shape % (4, "", "Shown"), shape % (5, ' hidden="1"', "Secret"))})


def open_document(path, kind, body):
    """Write an ODF package with one content part."""
    media = "application/vnd.oasis.opendocument." + kind
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("mimetype", media)
        package.writestr("META-INF/manifest.xml", '<m:manifest xmlns:m="urn:oasis:names:tc:opendocument:xmlns:'
                         'manifest:1.0"><m:file-entry m:full-path="/" m:media-type="%s"/><m:file-entry '
                         'm:full-path="content.xml" m:media-type="text/xml"/></m:manifest>' % media)
        package.writestr("content.xml", '<office:document-content %s><office:body>%s</office:body>'
                                        "</office:document-content>" % (ODF, body))


def odf_letter(path):
    """Write a text with a deleted sentence, a comment, text after that comment and a hidden section."""
    open_document(path, "text", "<office:text><text:tracked-changes><text:changed-region><text:deletion><text:p>cut"
                  "</text:p></text:deletion></text:changed-region></text:tracked-changes><text:p>Body %s after</text:p>"
                  '<text:section text:display="none"><text:p>Secret</text:p></text:section></office:text>' % NOTE)


def odf_book(path):
    """Write a sheet with a comment and one hidden row."""
    cell = '<table:table-cell office:value-type="string"><text:p>%s</text:p>%s</table:table-cell>'
    open_document(path, "spreadsheet", '<office:spreadsheet><table:table table:name="Data"><table:table-row>%s'
                  '</table:table-row><table:table-row table:visibility="collapse">%s</table:table-row></table:table>'
                  "</office:spreadsheet>" % (cell % ("Shown", NOTE), cell % ("Low", "")))


def hidden_book(path):
    """Write a workbook whose second sheet is hidden and holds the formulas."""
    formula_book(path)
    rewrite_member(path, "xl/workbook.xml", b'<sheet name="Calc"', b'<sheet state="veryHidden" name="Calc"')


def macro_book(path):
    """Write a workbook with one macro project."""
    vba_book(path, vba_relationship("vbaProject.bin"), parts=(("xl/vbaProject.bin", ZERO_SHEET_PROJECT),))


def mail(path):
    """Write a message in plain text and HTML with two workbooks that both hide the sheet `Calc`."""
    hidden_book(path.with_suffix(".xlsx"))
    book = (b'Content-Type: application/octet-stream\r\nContent-Disposition: attachment; filename="plan.xlsx"\r\n'
            b"Content-Transfer-Encoding: base64\r\n\r\n" + base64.b64encode(path.with_suffix(".xlsx").read_bytes()))
    texts = b"\r\n--y\r\n".join((
        b'Content-Type: multipart/alternative; boundary=y\r\n', b"Content-Type: text/plain\r\n"
        b"Content-Disposition: inline\r\n\r\nHello", b"Content-Type: text/html\r\n\r\n<p>Hello <b>you</b></p>"))
    path.write_bytes(b"\r\n--x\r\n".join((
        b"MIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=x\r\n", texts + b"\r\n--y--", book, book))
        + b"\r\n--x--\r\n")


def action_pdf(path):
    """Write a page with a layer, a bookmark, one script in two places and links to a program and another file."""
    body = b"BT /F1 12 Tf 20 100 Td (Body) Tj ET"
    path.write_bytes(_pdf({
        1: b"<< /Type /Catalog /Pages 2 0 R /OpenAction 8 0 R /Outlines 6 0 R "
           b"/OCProperties << /OCGs [11 0 R] /D << /OFF [11 0 R] >> >> "
           b"/Names << /JavaScript << /Names [(start) 9 0 R] >> >> >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R "
           b"/Resources << /Font << /F1 5 0 R >> >> /AA << /O 9 0 R >> /Annots [10 0 R] >>",
        4: b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body),
        5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        6: b"<< /Type /Outlines /First 7 0 R /Last 7 0 R /Count 1 >>",
        7: b"<< /Title (First chapter) /Parent 6 0 R /A << /S /GoTo /D [3 0 R /Fit] >> >>",
        8: b"<< /S /GoToR /F (other.pdf) /D [0 /Fit] >>", 9: b"<< /S /JavaScript /JS (go\\(\\);) >>",
        10: b"<< /Type /Annot /Subtype /Link /Rect [0 0 9 9] /A << /S /Launch /F (tool.exe) >> >>",
        11: b"<< /Type /OCG /Name (Draft) >>"}))


def button_pdf(path):
    """Write a page with an image button that opens an address."""
    path.write_bytes(_image_button_pdf()[0])


@pytest.mark.parametrize(("name", "build", "options", "lines", "entries"), [
    pytest.param("page.html", web_page, {}, (
        "- Scripts: 3 (`https://cdn.example/app.js`, `line 1`)", "- Embedded pages and media: 1 (`iframe`)",
        "- Comments in the page source: 1", "- Links: 4, 2 not in the text (`https://cdn.example/icon`, `map/1.html`)",
        "- Form fields: 1 (`query`)"), 37, id="page"),
    pytest.param("page.html", web_page, {"links": False}, (
        "- Scripts: 3 (`https://cdn.example/app.js`, `line 1`)", "- Embedded pages and media: 1 (`iframe`)",
        "- Comments in the page source: 1", "- Links: 4, left out by --no-links", "- Form fields: 1 (`query`)"),
        37, id="page-without-links"),
    pytest.param("letter.docx", letter, {}, (
        '- Actions: 3 (`DDEAUTO cmd.exe "/k calc"`, `MACROBUTTON Run Click`, `INCLUDETEXT other.docx`)',
        "- Attachments: 1 (`word/embeddings/oleObject1.bin`)", "- Hidden text: 1",
        "- Text outside the body: deleted text, imported files, headers and footers, comments",
        "- Files inside that BrewDoc cannot read: 1 (`word/raw.dat`)"), 29, id="letter"),
    pytest.param("notes.docx", broken_notes, {}, (
        "- Source check incomplete: `word/footnotes.xml` (`XML unreadable: unbound prefix: line 1, column 0`)",),
        2, id="unreadable-part"),
    pytest.param("deck.pptx", slides, {}, ("- Hidden shapes: 1",), 6, id="slides"),
    pytest.param("letter.odt", odf_letter, {}, (
        "- Hidden text: 1", "- Text outside the body: deleted text, comments"), 10, id="odf-letter"),
    pytest.param("book.ods", odf_book, {}, (
        "- Hidden rows and columns: 1", "- Text outside the body: comments"), 11, id="odf-workbook"),
    pytest.param("book.xlsx", hidden_book, {}, ("- Hidden sheets: 1 (`Calc`)", "- Formulas: 5"), 30, id="workbook"),
    pytest.param("book.xlsx", hidden_book, {"sheets": ("Inputs",)}, (
        "- Hidden sheets: 1 (`Calc`)", "- Sheets left out by --sheet: 2 (`Calc`, `Empty`)", "- Formulas: 5"),
        30, id="workbook-one-sheet"),
    pytest.param("book.xlsm", macro_book, {}, ("- Macros: 1 (`xl/vbaProject.bin`)",), 8, id="workbook-macros"),
    pytest.param("mail.eml", mail, {}, (
        "- Attachments: 2 (`plan.xlsx`)", "- Hidden sheets: 2 (`Calc`)", "- Formulas: 10",
        "- Text outside the body: HTML version of the message"), 86, id="mail"),
    pytest.param("button.pdf", button_pdf, {}, (
        "- Links: 1, not in the text (`https://button.example.invalid/exact?source=image#fragment`)",
        "- Form fields: 1 (`image-button`)", "- Images: 1"), 12, id="pdf-button"),
    pytest.param("actions.pdf", action_pdf, {}, (
        "- Scripts: 1 (`page 1`)",
        "- Actions: 2 (`start a program or open a file: tool.exe`, `open another file: other.pdf`)",
        "- Layers: 1", "- Text outside the body: bookmarks"), 16, id="pdf-actions"),
])
def test_the_markdown_ends_with_one_line_per_kind_of_source_content(tmp_path, name, build, options, lines, entries):
    # GIVEN a document that holds more than its readable text
    path, report = tmp_path / name, tmp_path / "report.json"
    build(path)
    # WHEN it is converted with and without the summary
    code, receipt, markdown = brewdoc.run(path, artifact_outputs={"inspection/report": report}, **options)
    _code, _receipt, body = brewdoc.run(path, body_only=True, **options)
    # THEN the summary names what the text lacks, and --body-only has neither summary nor marker
    summary = markdown[len(inspection.readable_projection(markdown)):].lstrip("\n").split("\n", 1)[1]
    assert (code, summary, receipt["inspection"]["findings"], len(json.loads(report.read_bytes())["findings"]),
            "Source summary" in body, "brewdoc-inspection" in body) == (
        0, "\n".join(("## Source summary", "", *lines, "", REPORT % (entries, ":"), "")),
        entries, entries, False, False), "the summary must be short, and the report must keep every entry"


def summary_of(findings, coverage=(), kind="local"):
    """Summarize synthetic findings of one document; every finding gets the common fields."""
    empty = {"document": "document/000001", "location": {}, "target": None, "text": None, "details": {}}
    report = {"findings": [{**empty, **finding} for finding in findings], "coverage": list(coverage),
              "documents": [{"id": "document/000001"}], "source": {"kind": kind}}
    return _source_summary.source_summary(report, "")


def test_many_and_long_names_stay_within_two_kilobytes_and_no_line_disappears():
    # GIVEN thousands of links, attachments and gaps with long names outside ASCII
    long = "ж" * 300
    findings = [{"capability": "links", "kind": "href", "target": "https://a.example/%s/%d" % (long, number)}
                for number in range(3000)]
    findings += [{"capability": "attachments", "kind": "embedded-object", "target": "%s-%d" % (long, number)}
                 for number in range(500)]
    coverage = [{"status": "partial", "reason": "%s %d" % (long, number), "capability": "text", "locations": []}
                for number in range(90)]
    # WHEN they are summarized
    full = service._append_summary("x\n", summary_of(findings, coverage))
    # THEN the closing part is short and every kind keeps its complete count
    heads = [re.split(r" \(| ``?ж| `ж", line)[0] for line in full.splitlines() if line.startswith("- ")]
    cut = len(re.findall(" and [0-9]+ more", full))
    assert (len(full.encode("utf-8")) - 2 <= 2048, heads, cut, REPORT % ("3,500", ":") in full) == (
        True, ["- Source check incomplete:", "- Attachments: 500", "- Links: 3000, not in the text"], 3, True), (
        "a long name must neither break the limit nor hide a line")


def test_names_from_the_document_cannot_write_markdown_or_a_second_marker():
    # GIVEN names with line breaks, code marks, a heading and a comment
    findings = [{"capability": "macros", "kind": "vba_module", "details": {"module_name": "a`b\n# Title\n<!-- x -->"}},
                {"capability": "attachments", "kind": "embedded-object", "target": " \t "},
                {"capability": "hidden_structures", "kind": "sheet", "details": {"state": "hidden"},
                 "location": {"sheet": "x\r\n# y\u2028z\x01 "}}]
    # WHEN they are summarized
    summary = summary_of(findings)
    # THEN each stays one piece of code on its own line
    assert summary.splitlines()[2:5] == ["- Macros: 1 (``a`b # Title <!-- x -->``)", "- Attachments: 1 (`?`)",
                                         "- Hidden sheets: 1 (`x # y z  `)"], "a name is data and never Markdown"


@pytest.mark.parametrize("name", ["Digest 2019 Table 104.20 ", "Net\u00a0sales", " o\ufb03ce  co\u00adop\u200b"],
                         ids=["trailing-blank", "no-break-space", "ligature-and-invisible-characters"])
def test_a_sheet_name_copied_from_the_summary_selects_that_sheet(tmp_path, name):
    # GIVEN a workbook that hides a sheet whose name does not look the way it is stored
    path = tmp_path / "book.xlsx"
    hidden_book(path)
    rewrite_member(path, "xl/workbook.xml", b'name="Calc"', b'name="%s"' % name.encode())
    # WHEN the name between the code marks of the summary goes back into the selection
    shown = re.search(r"^- Hidden sheets: 1 \(`(.*)`\)$", brewdoc.run(path)[2], re.M)[1]
    code, receipt, _markdown = brewdoc.run(path, sheets=(shown,))
    # THEN it is the stored name and selects that one sheet
    assert (shown, code, receipt["unit_keys"]) == (name, 0, ["sheet/000002"]), "--sheet needs the stored name"


def test_a_part_name_of_a_text_document_is_shown_as_stored(tmp_path):
    # GIVEN a Word file with an attachment whose name holds a font code and a private-use character
    path = tmp_path / "letter.docx"
    docx(path, "<w:p><w:r><w:t>Body</w:t></w:r></w:p>")
    with zipfile.ZipFile(path, "a") as package:
        package.writestr("word/embeddings/a (cid:12) \ue001.bin", b"payload")
    # WHEN it is converted
    _code, _receipt, markdown = brewdoc.run(path)
    # THEN no rule for the glyphs of a PDF changes the name
    assert [line for line in markdown.split("\n") if line.startswith("- Attachments")] == [
        "- Attachments: 1 (`word/embeddings/a (cid:12) \ue001.bin`)"], "a wrong name cannot be found in the file"


def test_an_action_is_named_by_its_macro_and_a_link_or_a_jump_is_none():
    # GIVEN a button macro with its two records, three jumps or links and two actions that run something
    findings = [{"capability": "actions", "kind": "object-macro", "target": "defined-name-index:1"},
                {"capability": "actions", "kind": "object-macro-name", "target": "Recalculate"},
                {"capability": "actions", "kind": "pdf-action", "details": {"action": "GoTo"}},
                {"capability": "actions", "kind": "pdf-action", "details": {"action": "Launch"}, "target": "a.exe"},
                {"capability": "actions", "kind": "hlinkClick", "details": {"attributes": {"{r}id": "rId1"}}},
                *({"capability": "actions", "kind": "hlinkClick", "details": {"attributes": {"action": action}}}
                  for action in ("ppaction://hlinksldjump", "ppaction://program"))]
    # WHEN they are summarized
    summary = summary_of(findings)
    # THEN only what a click would start is listed
    assert summary.splitlines()[2:4] == [
        "- Actions: 3 (`Recalculate`, `start a program or open a file: a.exe`, "
        "`start a program or open a file`)", ""], (
        "links have their own line")


def test_a_macro_is_code_and_a_hidden_sheet_may_be_marked_by_either_attribute():
    # GIVEN the project, code name, empty module and module with code of a workbook, and sheets of both native readers
    findings = [{"capability": "macros", "kind": "vba-code-name", "text": "Sheet1"},
                {"capability": "macros", "kind": "macro-project", "target": "xl/vbaProject.bin"},
                *({"capability": "macros", "kind": "vba_module", "text": 'Attribute VB_Name = "x"\r\n' + code,
                   "details": {"module_name": name}} for name, code in (("Sheet1", "\r\n"), ("Tools", "Sub a()\r\n"))),
                *({"capability": "hidden_structures", "kind": "sheet", "location": {"sheet": name}, "details": details}
                  for name, details in (("A", {"state": "visible"}), ("B", {"state": "hidden"}),
                                        ("C", {"hidden": "very_hidden"}), ("D", {"hidden": "visible"})))]
    # WHEN they are summarized
    summary = summary_of(findings)
    # THEN only the module with code and the two hidden sheets are named
    assert summary.splitlines()[2:4] == ["- Macros: 1 (`Tools`)", "- Hidden sheets: 2 (`B`, `C`)"], (
        "a workbook without code has no macros, and no hidden sheet may be missed")


SCRIPT = "vnd.sun.star.script:Standard.Module1.Main?language=Basic"


@pytest.mark.parametrize(("findings", "expected"), [
    pytest.param([{"capability": "text", "kind": "xml-tail", "text": " after the comment",
                   "location": {"part": "content.xml", "xpath": "/{o}p[1]/{o}annotation[1]"}}], "",
                 id="text-after-a-comment"),
    pytest.param([{"capability": "text", "kind": "xml-text", "text": "Page 1", "location": {
        "part": "styles.xml", "xpath": "/{urn:oasis:names:tc:opendocument:xmlns:style:1.0}footer-first[1]/{o}p[1]"}}],
        "- Text outside the body: headers and footers", id="odf-footer"),
    pytest.param([{"capability": "links", "kind": "url_attribute", "target": "next.xhtml", "location": {
        "part": "OPS/a.xhtml", "member_ordinal": 4, "attribute": "href", "xpath": "/html[1]/body[1]/a[1]"}}],
        "", id="next-page-of-a-book"),
    pytest.param([{"capability": "forms", "kind": "form-control", "location": {"xpath": "/{w}sdt[1]"},
                   "details": {"qname": "{w}sdt"}},
                  {"capability": "forms", "kind": "form-property", "details": {
                      "property": "docPartObj", "control_location": {"xpath": "/{w}sdt[1]"}}}], "",
                 id="table-of-contents"),
    pytest.param([{"capability": "forms", "kind": "pdf-field", "location": {"object_id": 3}, "details": {"name": name}}
                  for name in ("city", "city", "street")], "- Form fields: 2 (`city`, `street`)",
                 id="pdf-fields-of-one-object"),
    pytest.param([{"capability": "actions", "kind": "event-listener", "details": {"attributes": {"{x}href": SCRIPT}}},
                  {"capability": "actions", "kind": "event-binding", "target": "ooo:script",
                   "location": {"attribute": "{s}language"}},
                  {"capability": "actions", "kind": "event-binding", "target": "dom:load",
                   "location": {"attribute": "{s}event-name"}},
                  {"capability": "links", "kind": "xml-url", "target": SCRIPT, "location": {"attribute": "{x}href"}}],
                 "- Actions: 1 (`%s`)" % SCRIPT, id="odf-macro-event"),
])
def test_a_part_of_the_file_has_one_line_or_none(findings, expected):
    # GIVEN the report entries that one part of a file gets
    # WHEN they are summarized
    summary = summary_of(findings)
    # THEN the part is named once and only if the text lacks it
    assert summary.partition("\n\n")[2].partition("All details")[0].strip() == expected, (
        "a repeated or needless line sends the reader to the wrong place")


def test_an_incomplete_check_comes_first_and_a_page_from_the_web_names_the_way_to_the_report():
    # GIVEN a page from the web with four reasons for an incomplete check: at five places, at two, in a sheet and at none
    pages = [{"kind": "pdf", "page": number} for number in range(1, 5)]
    coverage = [{"status": "partial", "reason": "stream is damaged", "capability": name, "locations": locations}
                for name, locations in (("text", pages), ("links", [{"header_name": "From"}, pages[0]]))]
    coverage += [{"status": "unavailable", "reason": reason, "capability": "text", "locations": locations}
                 for reason, locations in (("limit exceeded", [{"part": "a.xml"}, {"header_name": "To"}]),
                                           ("cut", [{"sheet": "Table\u00a01 "}]), ("no place", []))]
    findings = [{"capability": "formulas", "kind": "formula"}]
    # WHEN it is summarized
    summary = summary_of(findings, coverage, kind="snapshot")
    # THEN the reasons and places come first and the last line does not name an option that --url refuses
    assert summary == (
        "## Source summary\n\n- Source check incomplete: `page 1`, `page 2`, `page 3`, 2 more (`stream is damaged`), "
        "`a.xml`, `To` (`limit exceeded`), `Table\u00a01 ` (`cut`), `no place`\n- Formulas: 1\n\n"
        + REPORT % (1, ". Download the file and convert it with") + "\n"), "a gap must never be missed"


@pytest.mark.parametrize(("address", "text", "missing"), [
    pytest.param("https://a.org/x", "[shown](https://a.org/x)", False, id="link"),
    pytest.param("https://a.org/x/", "see **https://a.org/x**.", False, id="closing-slash"),
    pytest.param("https://a.org/a_b", "3https://a.org/a\\_b", False, id="escape-and-footnote-number"),
    pytest.param("https://a.org/long/name", "https://a.org/\nlong/name", False, id="line-break"),
    pytest.param("mailto:me@a.org", "write to me@\na.org", False, id="mail"),
    pytest.param("https://a.org/", "https://a.org/x", True, id="shorter-than-the-text"),
    pytest.param("https://a.org/x", "https://a.org/xy", True, id="other-address"),
    pytest.param("b c/d.html", "[shown](b%20c/d.html)", False, id="relative"),
    pytest.param("../d.odt", "[shown](d.odt)", False, id="relative-to-an-odf-package"),
    pytest.param("d.html", "[shown](https://base.org/e/d.html)", False, id="relative-to-the-base-of-a-page"),
    pytest.param("about", "a word about it", True, id="relative-like-a-word"),
])
def test_an_address_counts_as_shown_only_when_the_text_has_all_of_it(address, text, missing):
    # GIVEN one address of the source and the readable text
    # WHEN the summary looks for the address
    actual = _source_summary._missing_addresses([address], text, "https://base.org/e/f.html")
    # THEN only an address that a reader cannot find is written out
    assert actual == [address] * missing, "a wrong answer hides an address or repeats it"
