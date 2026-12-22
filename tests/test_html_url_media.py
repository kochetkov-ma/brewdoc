"""Ordinary server labels convert when the bytes prove the format; contradictions still refuse."""

import gzip
import io
import zipfile
import zlib
from pathlib import Path

import pytest

from brewdoc import htmlurl
from brewdoc.common import BrewdocError
from inspection_contract import readable_markdown
from test_contract import zones_book
from test_html_url import (DOCX_TYPE, XLSX_TYPE, HTML_TYPE, MALFORMED_DISPOSITION, OCTET, Connection, Response, converted, docx_bytes, moved,
                           ok, pdf_bytes, record_snapshots, serve)

FIXTURES = Path(__file__).parent / "fixtures"
HOST = "https://example.com"
MISMATCH = "URL document does not match its media type: labelled %s, holds %s"
LATIN = "text/%s; charset=windows-1252"
KOREAN = "요금 리스본 포르투 안내"
MAIL = b"From: a@x.test\r\nSubject: Fares\r\nMIME-Version: 1.0\r\nContent-Type: %s\r\n\r\n%s"
TEXT = "Lisbon to Porto costs 25 EUR."
HTML = ("<!doctype html><html><head><title>Fares</title></head><body><p>%s</p></body></html>" % TEXT).encode()
XHTML = ('<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml"><head><meta name="a"/><title/>'
         '<script src="/a.js"/></head><body><p>Lisbon to <a id="x"/>Porto costs <![CDATA[25 EUR]]>.</p>'
         '</body></html>').encode()


def typed(value):
    """Return one Content-Type header."""
    return ("Content-Type", value)


def named(value):
    """Return one Content-Disposition header with a file name."""
    return ("Content-Disposition", "attachment; filename=" + value)


def encoded(value, *more):
    """Return HTML headers with one Content-Encoding and any extra headers."""
    return (HTML_TYPE, ("Content-Encoding", value), *more)


def answer(monkeypatch, replies, statuses=None):
    """Serve raw headers and entities below the transport, so real response reading runs."""
    calls = []

    def connect(url, address, deadline, connect_deadline=None):
        """Open one recorded connection that answers its status, 200 by default."""
        calls.append(url)
        headers, entity = replies[url]
        response = Response(entity, headers)
        response.status = (statuses or {}).get(url, 200)
        return Connection(response)

    monkeypatch.setattr(htmlurl, "_dns_lookup", lambda *args: ("93.184.216.34",))
    monkeypatch.setattr(htmlurl, "_connect", connect)
    return calls


def fixture(name):
    """Return a builder of one licensed fixture's bytes."""
    return lambda path: (FIXTURES / name).read_bytes()


def macro_book(path):
    """Return a workbook with text and a macro project, the part that tells .xlsm from .xlsx."""
    stream = io.BytesIO(fixture("xlsx/calamine-date.xlsx")(path))
    with zipfile.ZipFile(stream, "a") as package:
        package.writestr("xl/vbaProject.bin", b"")
    return stream.getvalue()


def reordered(name):
    """Return a builder of one fixture package with its members in reverse, so its signature comes last."""
    def build(path):
        """Write the same members back to front."""
        stream = io.BytesIO()
        with zipfile.ZipFile(FIXTURES / name) as source, zipfile.ZipFile(stream, "w") as package:
            for member in reversed(source.namelist()):
                package.writestr(member, source.read(member))
        return stream.getvalue()
    return build


def archive(path):
    """Return a ZIP archive that holds no supported document."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as package:
        package.writestr("notes/readme.txt", "synthetic")
    return stream.getvalue()


def zipped(*names):
    """Return a builder of an uncompressed ZIP that holds one PDF under each name."""
    def build(path):
        """Store the PDFs, so their signature stands near the start of the archive."""
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as package:
            for name in names:
                package.writestr(name, pdf_bytes(path))
        return stream.getvalue()
    return build


def compound(name):
    """Return a compound file whose only root stream has `name`, as Word and Outlook write them."""
    def entry(title, kind, child, start, size):
        """Pack one 128-byte directory entry."""
        raw = title.encode("utf-16le") + b"\0\0"
        links = b"\xff" * 8 + child.to_bytes(4, "little")
        return (raw.ljust(64, b"\0") + len(raw).to_bytes(2, "little") + bytes((kind, 1)) + links
                + bytes(36) + start.to_bytes(4, "little") + size.to_bytes(8, "little"))

    end = 0xFFFFFFFE
    header = (bytes.fromhex("d0cf11e0a1b11ae1") + bytes(16) + b"\x3e\0\x03\0\xfe\xff\x09\0\x06\0" + bytes(6)
              + b"".join(value.to_bytes(4, "little") for value in (0, 1, 1, 0, 4096, end, 0, end, 0, 0))
              + b"\xff" * 432)
    fat = b"".join(value.to_bytes(4, "little") for value in (0xFFFFFFFD, end, 3, 4, 5, 6, 7, 8, 9, end))
    directory = (entry("Root Entry", 5, 1, end, 0) + entry(name, 2, 0xFFFFFFFF, 2, 4096)).ljust(512, b"\0")
    return header + fat.ljust(512, b"\xff") + directory + bytes(4096)


@pytest.mark.parametrize("headers,entity", [
    ((typed("application/xhtml+xml; charset=utf-8"),), XHTML),
    ((), HTML),
    ((typed(""),), b"\xef\xbb\xbf\n<!-- page --><p>" + TEXT.encode()),
    ((HTML_TYPE, HTML_TYPE), HTML),
    ((HTML_TYPE, *[("Content-Length", str(len(HTML)))] * 2), HTML),
    (encoded("x-gzip"), gzip.compress(HTML)),
    (encoded("gzip"), gzip.compress(HTML[:60]) + gzip.compress(HTML[60:])),
    (encoded("gzip"), gzip.compress(HTML) + bytes(8)),
    (encoded("deflate"), zlib.compress(HTML)),
    (encoded("deflate"), zlib.compress(HTML, wbits=-zlib.MAX_WBITS)),
    (encoded("none"), HTML),
    (encoded("utf-8"), HTML),
], ids=["xhtml", "missing-type", "empty-type-bom-comment", "same-type-twice", "same-length-twice", "x-gzip",
        "gzip-members", "gzip-zero-padding", "zlib-deflate", "bare-deflate", "encoding-none", "encoding-utf-8"])
def test_page_with_an_ordinary_wrong_label_converts_with_all_its_text(monkeypatch, headers, entity):
    # GIVEN a page whose label or framing differs from the standard but whose bytes are plain HTML
    calls = answer(monkeypatch, {HOST + "/fares": (headers, entity)})
    assert calls == [], "acquisition starts without a request"
    # WHEN the default mode acquires the page
    code, receipt, markdown = htmlurl._run_url(HOST + "/fares", render_js="implicit")
    # THEN one request yields the complete text
    assert (code, receipt["route"], receipt["acquisition"]["capture_status"],
            readable_markdown(markdown).splitlines()[-1], calls) == (
        0, "html", "static", TEXT, [HOST + "/fares"],
    ), "a wrong label must not refuse a readable page or drop its text"


@pytest.mark.parametrize("target,headers,build,suffix", [
    ("/a.pdf", (typed("application/x-pdf"),), pdf_bytes, ".pdf"),
    ("/a.pdf", (typed("binary/octet-stream"),), pdf_bytes, ".pdf"),
    ("/a.pdf", (typed("application/force-download"),), pdf_bytes, ".pdf"),
    ("/a.pdf", (typed("application/x-download"),), pdf_bytes, ".pdf"),
    ("/download?id=7", (OCTET,), pdf_bytes, ".pdf"),
    ("/download?id=7", (), pdf_bytes, ".pdf"),
    ("/zones.xlsx", (OCTET,), pdf_bytes, ".pdf"),
    ("/a.docx", (typed("application/zip"),), docx_bytes, ".docx"),
    ("/a", (typed("application/x-zip-compressed"),), fixture("docx/tika-testWORD.docx"), ".docx"),
    ("/a", (typed("application/msword"),), fixture("docx/tika-testWORD.docx"), ".docx"),
    ("/a", (typed("application/vnd.ms-excel"),), fixture("xlsx/calamine-date.xlsx"), ".xlsx"),
    ("/a", (OCTET,), macro_book, ".xlsm"),
    ("/a", (OCTET,), fixture("odt/tika-testODTStyles2.odt"), ".odt"),
    ("/a", (OCTET,), fixture("epub/epubcheck-minimal.epub"), ".epub"),
    ("/a", (OCTET,), reordered("epub/epubcheck-minimal.epub"), ".epub"),
    ("/a", (typed("application/epub+zip"),), reordered("epub/epubcheck-minimal.epub"), ".epub"),
    ("/a", (typed("application/vnd.oasis.opendocument.text"),), reordered("odt/tika-testODTStyles2.odt"), ".odt"),
    ("/a", (typed("application/vnd.ms-excel"),), fixture("xls/calamine-date.xls"), ".xls"),
    ("/a", (OCTET,), fixture("xls/calamine-date.xls"), ".xls"),
    ("/a.md", (typed("text/x-markdown"),), lambda path: b"# Fares\n", ".md"),
    ("/page.htm", (HTML_TYPE,), lambda path: HTML.replace(b"doctype", b"DOCTYPE"), ".html"),
    ("/report", (HTML_TYPE,), fixture("xls/calamine-date.xls"), ".xls"),
    ("/report", (typed(LATIN % "plain"),), fixture("xls/calamine-date.xls"), ".xls"),
    ("/report", (HTML_TYPE,), pdf_bytes, ".pdf"),
    ("/report", (typed(LATIN % "plain"),), pdf_bytes, ".pdf"),
    ("/report", (typed(LATIN % "html"),), docx_bytes, ".docx"),
    ("/a", (typed(XLSX_TYPE),), macro_book, ".xlsx"),
    ("/a", (OCTET, named("r.docx")), fixture("xlsx/calamine-date.xlsx"), ".xlsx"),
    ("/a", (OCTET, named("r.pptx")), macro_book, ".xlsm"),
    ("/r.xlsb", (OCTET,), fixture("xlsx/calamine-date.xlsx"), ".xlsx"),
    ("/a", (OCTET, named("r.ods")), fixture("odt/tika-testODTStyles2.odt"), ".odt"),
    ("/a", (OCTET, named("r.pdf; filename*0=a; filename*2=b")), pdf_bytes, ".pdf"),
], ids=["x-pdf", "binary", "force-download", "x-download", "pdf-without-suffix",
        "pdf-without-type", "pdf-under-another-name", "docx-as-zip", "docx-as-zip-without-suffix", "docx-as-doc",
        "xlsx-as-xls", "xlsm-without-suffix", "odt-without-suffix", "epub-without-suffix", "epub-mimetype-last",
        "epub-mimetype-last-right-label", "odt-mimetype-last-right-label", "xls-by-stream", "xls-as-binary",
        "x-markdown", "page-with-the-short-suffix", "xls-as-html", "xls-as-text", "pdf-as-html", "pdf-as-text",
        "docx-as-html", "xlsm-as-xlsx", "xlsx-named-docx", "xlsm-named-pptx", "xlsx-named-xlsb-by-url", "odt-named-ods",
        "pdf-with-a-broken-name"])
def test_document_with_an_ordinary_wrong_label_takes_the_route_its_bytes_prove(
        monkeypatch, tmp_path, target, headers, build, suffix):
    # GIVEN a document sent under a generic, old or missing label and its local conversion
    url = HOST + target
    body = build(tmp_path / ("source" + suffix))
    name, (code, receipt, markdown) = converted(tmp_path, url, suffix, body)
    serve(htmlurl, monkeypatch, {url: ok(headers, body)})
    snapshots = record_snapshots(htmlurl, monkeypatch)
    assert code == 0, "the same bytes must convert as a local file"
    # WHEN URL acquisition receives the document
    result = htmlurl._run_url(url)
    # THEN the unchanged bytes take the proved route
    assert (result[0], result[1]["route"], snapshots, readable_markdown(result[2])) == (
        0, receipt["route"], [(name, body)], markdown), "bytes that prove a format must outrank a wrong label"


@pytest.mark.parametrize("label,body", [
    ("text/plain; charset=UCS-2", TEXT.encode("utf-16-le")),
    ("text/plain", b"\xff\xfe" + TEXT.encode("utf-16-le")),
    ("text/plain", b"\xfe\xff" + TEXT.encode("utf-16-be")),
    ("text/plain", b"\xef\xbb\xbf" + bytes(9) + TEXT.encode()),
    ("text/html; charset=iso-2022-jp", HTML.replace(b"Fares", "運賃".encode("iso2022_jp"))),
    ("text/html", HTML.replace(b"Fares", b"Fares\0\1\2\3\4\5\6")),
    ("text/html", bytes(6) + HTML),
    ("text/plain", b"Fares\0\x01\x08\x0b\n" + TEXT.encode()),
    ("text/plain", (TEXT + "\n").encode() * 50 + bytes(9)),
    ("text/plain", b"N\x08NA\x08AM\x08ME\x08E\n     _\x08f_\x08a_\x08r_\x08e - " + TEXT.encode()),
    ("message/rfc822", MAIL % (b"text/plain; charset=iso-2022-kr", KOREAN.encode("iso2022_kr") + b"\r\n" + TEXT.encode())),
    ("message/rfc822", MAIL % (b"multipart/mixed; boundary=b", b"--b\r\n\r\n" + TEXT.encode() + b"\r\n--b\r\n"
     b"Content-Type: image/x-icon\r\nContent-Transfer-Encoding: binary\r\n\r\n" + bytes(range(32)) + b"\r\n--b--\r\n")),
], ids=["utf-16-charset", "utf-16le-mark", "utf-16be-mark", "utf-8-mark", "iso-2022-jp", "page-with-seven",
        "page-behind-nul", "four-control-bytes", "nine-late", "man-page", "korean-mail", "mail-with-binary-part"])
def test_text_with_control_characters_stays_text(monkeypatch, label, body):
    # GIVEN readable text that holds control bytes by its encoding or by accident
    calls = answer(monkeypatch, {HOST + "/fares": ((typed(label),), body)})
    assert any(byte < 32 and byte not in b"\t\n\f\r" for byte in body), "the body must hold control bytes"
    # WHEN URL acquisition receives it
    code, _receipt, markdown = htmlurl._run_url(HOST + "/fares", render_js="implicit")
    # THEN it converts as the text that it is
    assert (code, TEXT in markdown, calls) == (0, True, [HOST + "/fares"]), "a stray byte must not turn text into a file"


@pytest.mark.parametrize("target,headers,build,stage,reason,route", [
    ("/a", (typed("application/pdf"),), docx_bytes, "media",
     MISMATCH % ("a PDF (.pdf)", "a Word document (.docx)"), "pdf"),
    ("/a.docx", (typed(DOCX_TYPE),), fixture("xlsx/calamine-date.xlsx"), "media",
     MISMATCH % ("a Word document (.docx)", "a workbook (.xlsx)"), "doc"),
    ("/a", (typed(DOCX_TYPE),), fixture("xls/calamine-date.xls"), "media",
     MISMATCH % ("a Word document (.docx)", "a workbook (.xls)"), "doc"),
    ("/a", (typed("application/vnd.ms-excel.sheet.binary.macroenabled.12"),), macro_book, "media",
     MISMATCH % ("a workbook (.xlsb)", "a workbook (.xlsm)"), "sheet"),
    ("/a", (typed("application/epub+zip"),), fixture("odt/tika-testODTStyles2.odt"), "media",
     MISMATCH % ("a book (.epub)", "a text document (.odt)"), "epub"),
    ("/a", (typed("message/rfc822"),), pdf_bytes, "media",
     MISMATCH % ("a mail message (.eml)", "a PDF (.pdf)"), "eml"),
    ("/a", (typed("application/pdf"),), lambda path: HTML, "media",
     MISMATCH % ("a PDF (.pdf)", "a web page (.html)"), "pdf"),
    ("/a", (typed("application/pdf"),), lambda path: b"junk" + pdf_bytes(path), "media",
     "URL .pdf content does not match its media type", "pdf"),
    ("/a", (OCTET,), lambda path: zones_book(path).read_bytes(), "media", "URL document format not recognized", "html"),
    ("/a", (HTML_TYPE, typed("text/plain")), lambda path: HTML, "media", "URL duplicate content-type header refused",
     "html"),
    ("/a", (HTML_TYPE, ("Content-Length", "5"), ("Content-Length", "6")), lambda path: HTML, "bytes",
     "URL duplicate content-length header refused", "html"),
    ("/a", encoded("gzip", ("Content-Encoding", "gzip")), lambda path: gzip.compress(HTML), "bytes",
     "URL duplicate content-encoding header refused", "html"),
    ("/a", (HTML_TYPE, *[("Transfer-Encoding", "chunked")] * 2), lambda path: HTML, "bytes",
     "URL duplicate transfer-encoding header refused", "html"),
    ("/a", encoded("br"), lambda path: HTML, "encoding", "URL content encoding refused", "html"),
    ("/a", encoded("gzip"), lambda path: gzip.compress(HTML) + b"junk", "encoding",
     "URL content encoding damaged", "html"),
    ("/a", encoded("gzip"), lambda path: gzip.compress(HTML)[:-4], "encoding", "URL content encoding damaged", "html"),
    ("/a", encoded("deflate"), lambda path: zlib.compress(HTML) + bytes(8), "encoding",
     "URL content encoding damaged", "html"),
    ("/a", (typed("application/msword"),), lambda path: compound("WordDocument"), "media",
     "URL document format refused: old Office file", "html"),
    ("/a", (typed("application/vnd.ms-excel"),), lambda path: compound("__properties_version1.0"), "media",
     "URL document format refused: old Office file", "html"),
    ("/a", (OCTET,), lambda path: compound("PowerPoint Document"), "media",
     "URL document format refused: old Office file", "html"),
    ("/a.xls", (OCTET,), lambda path: compound("WordDocument"), "media",
     "URL document format refused: old Office file", "sheet"),
    ("/a", (OCTET,), lambda path: compound("Contents"), "media", "URL document format not recognized", "html"),
    ("/a", (OCTET,), lambda path: fixture("xls/calamine-date.xls")(path)[:-700], "media",
     "URL document format not recognized", "html"),
    ("/a", (typed(DOCX_TYPE),), lambda path: compound("EncryptedPackage"), "media",
     "URL document is password-protected", "doc"),
    ("/a.xlsx", (OCTET,), lambda path: compound("EncryptedPackage"), "media",
     "URL document is password-protected", "sheet"),
    ("/a.xls", (typed("application/vnd.ms-excel"),), lambda path: compound("EncryptedPackage"), "media",
     "URL document is password-protected", "sheet"),
    ("/a", (HTML_TYPE,), lambda path: compound("WordDocument"), "media",
     "URL document format refused: old Office file", "html"),
    ("/a", (typed(LATIN % "plain"),), lambda path: compound("EncryptedPackage"), "media",
     "URL document is password-protected", "html"),
    ("/a", (typed(LATIN % "html"),), lambda path: b"GIF89a\1\0\1\0\x80\0\0\0\0\0\xff\xff\xff!", "media",
     "URL document format not recognized", "html"),
    ("/a", (typed(LATIN % "markdown"),), lambda path: b"RIFF\x24\0\0\0WEBPVP8 \x18\0\0\0", "media",
     "URL document format not recognized", "html"),
    ("/a", (typed(LATIN % "plain"),), lambda path: b"ID3\4\0\0\0\0\0\x23TSSE", "media",
     "URL document format not recognized", "html"),
    ("/a", (typed("text/plain"),), lambda path: b"Fares\0\x01\x08\x0b\x1a\n" + TEXT.encode(), "media",
     "URL document format not recognized", "html"),
    ("/a", (typed("text/plain; charset=iso-2022-kr"),), lambda path: b"\0" + KOREAN.encode("iso2022_kr"), "encoding",
     "URL html encoding refused", "html"),
    ("/a", (OCTET,), zipped("a.pdf"), "media", "URL document format not recognized", "html"),
    ("/a", (OCTET,), zipped("a.pdf", "b.pdf"), "media", "URL document format not recognized", "html"),
    ("/a.pdf", (typed("application/pdf"),), zipped("a.pdf"), "media", "URL .pdf content does not match its media type",
     "pdf"),
    ("/a.zip", (typed("application/zip"),), zipped("a.pdf"), "media", "URL document format not recognized", "html"),
    ("/a.zip", (typed("application/zip"),), archive, "media", "URL document format not recognized", "html"),
    ("/a.xlsx", (OCTET,), lambda path: b"PK\x03\x04", "media", "URL document format not recognized", "sheet"),
    ("/a", (OCTET,), lambda path: HTML, "media", "URL document format not recognized", "html"),
    ("/a", (), lambda path: b"plain words", "media", "URL document format not recognized", "html"),
    ("/a", (OCTET, ("Content-Disposition", MALFORMED_DISPOSITION)), pdf_bytes, "media",
     "URL content disposition refused", "html"),
], ids=["pdf-claims-docx", "docx-claims-xlsx", "docx-claims-xls", "xlsb-claims-xlsm", "epub-claims-odt",
        "mail-claims-pdf", "pdf-claims-page", "pdf-behind-junk", "xlsx-without-type-list", "conflicting-types",
        "conflicting-lengths", "gzip-twice", "chunked-twice", "brotli", "gzip-trailing-junk", "gzip-truncated",
        "deflate-padding", "doc", "msg-as-xls", "ppt", "doc-named-xls", "unknown-ole", "truncated-xls",
        "protected-docx", "protected-xlsx", "protected-named-xls", "doc-as-html", "protected-as-text",
        "gif-as-html", "webp-as-markdown", "mp3-as-text", "five-control-bytes", "refused-charset",
        "zip-of-one-pdf", "zip-of-two-pdfs", "zip-says-pdf", "zip-of-one-pdf-says-zip", "plain-zip", "broken-xlsx", "html-as-binary", "text-without-type",
        "malformed-disposition"])
def test_contradictory_or_unproved_content_still_refuses_before_conversion(
        monkeypatch, tmp_path, target, headers, build, stage, reason, route):
    # GIVEN a response whose headers conflict or whose bytes prove no supported format
    url = HOST + target
    calls = answer(monkeypatch, {url: (headers, build(tmp_path / "source"))})
    monkeypatch.setattr(htmlurl, "run", lambda *args, **options: calls.append("conversion"))
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition receives it
    code, receipt, markdown = htmlurl._run_url(url, render_js="implicit")
    # THEN it refuses at its stage after one request and never reaches a reader
    assert (code, markdown, receipt["acquisition"]["refusal_stage"], receipt["reason"], receipt["route"], calls) == (
        1, "", stage, reason, route, [url]), "only bytes that prove a supported format may convert"


def test_pdf_behind_blank_bytes_converts_like_the_same_file_without_them(monkeypatch, tmp_path):
    # GIVEN a real PDF that a server script sends after stray line breaks
    url = HOST + "/a.pdf"
    body = fixture("pdf/eia-steo-table1.pdf")(tmp_path)
    name, (code, receipt, markdown) = converted(tmp_path, url, ".pdf", body)
    serve(htmlurl, monkeypatch, {url: ok((typed("application/pdf"),), b"\r\n\n" + body)})
    snapshots = record_snapshots(htmlurl, monkeypatch)
    assert (code, receipt["units"]) == (0, 1), "the plain file must convert"
    # WHEN URL acquisition receives it
    result = htmlurl._run_url(url)
    # THEN the snapshot starts at the header, so every offset in the file is right again
    assert (result[0], snapshots, readable_markdown(result[2])) == (0, [(name, body)], markdown), \
        "stray blanks must neither refuse a PDF nor empty its pages"


def test_many_gzip_members_decode_in_order():
    # GIVEN a gzip body of many small members, as block compressors write them
    body = bytes(range(256)) * 32
    entity = b"".join(gzip.compress(body[start:start + 2]) for start in range(0, len(body), 2))
    assert len(entity) > 65536, "members must cross a read window"
    # WHEN the bounded reader decodes it
    decoded = htmlurl._read_response(Response(entity, encoded("gzip")), float("inf"))
    # THEN every member joins at its place
    assert decoded == (entity, body), "member boundaries must neither lose nor repeat bytes"


@pytest.mark.parametrize("coding", ["gzip", "x-gzip", "deflate"])
def test_redirect_with_an_empty_body_under_a_coding_label_is_followed(monkeypatch, coding):
    # GIVEN a redirect without a body whose server still names a compression
    calls = answer(monkeypatch, {HOST + "/0": (encoded(coding, ("Location", "/1")), b""), HOST + "/1": ((HTML_TYPE,), HTML)},
                   {HOST + "/0": 302})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition follows it
    code, receipt, markdown = htmlurl._run_url(HOST + "/0")
    # THEN nothing is decoded and the target converts
    assert (code, receipt["reason"], calls) == (
        0, "html rendered: 1 chapters, 0 tables, 1 text regions, 0 column splits", [HOST + "/0", HOST + "/1"]), \
        "an empty body cannot be damaged"


def test_page_behind_ten_redirects_converts(monkeypatch):
    # GIVEN ten redirects before the page
    chain = {"%s/%d" % (HOST, index): moved("/%d" % (index + 1)) for index in range(10)}
    calls = serve(htmlurl, monkeypatch, chain | {HOST + "/10": ok((HTML_TYPE,), HTML)})
    assert calls == [], "acquisition starts without a request"
    # WHEN URL acquisition follows them
    code, receipt, markdown = htmlurl._run_url(HOST + "/0")
    acquisition = receipt["acquisition"]
    # THEN the page after the tenth hop converts and the receipt counts every hop
    assert (code, acquisition["redirect_count"], acquisition["counts"]["requests"],
            readable_markdown(markdown).splitlines()[-1], calls) == (
        0, 10, 11, TEXT, ["%s/%d" % (HOST, index) for index in range(11)],
    ), "ten redirects are inside the shared limit"


@pytest.mark.parametrize("header,name", [
    ("attachment", ""), ('attachment; filename="Report.PDF"', "Report.PDF"), ("filename=a.pdf", "a.pdf"),
    ('attachment;FileName = "a;b\\"c.pdf" ; size=3', 'a;b"c.pdf'), ('attachment; filename="a.pdf', '"a.pdf'),
    ("attachment; filename=a.pdf; filename=b.pdf", "a.pdf"), ("attachment; filename", ""),
    ("attachment; filename*=UTF-8''%e2%82%ac.xlsx; filename=a.pdf", "\u20ac.xlsx"),
    ("attachment; filename=a.pdf; filename*=utf-8'en'b.xlsx", "b.xlsx"), ("attachment; filename*=a%20b.pdf", "a b.pdf"),
    ("attachment; filename*1=df; filename*0=a.p", "a.pdf"), ("attachment; filename*0*=UTF-8''%41.p; filename*1=df", "A.pdf"),
    ("attachment; " + "; ".join("filename*%d=%d" % (part, part) for part in range(11)), "012345678910"),
    ("attachment; ;filename*;filename*0*", None), ("attachment; filename*=a.pdf; filename*0=b.pdf", None),
    ("filename*0=a.pdf; filename*0*=b.pdf; filename=c.pdf", "c.pdf"), ("filename*0=a.pdf; filename*00=b.pdf", ""),
    ("filename*1=a.pdf", ""), ("filename=c.pdf; filename*0=a.; filename*2=pdf", "c.pdf"),
    ("filename*=a.pdf; filename*=b.pdf", ""), ("attachment; filename*0*=utf-8\x00'';x%)", None),
    ("filename*0*=x'y; filename*0*=utf-8\x00'';x%)", None), ('attachment; filename="..docx"', "..docx"),
], ids=["none", "quoted", "no-type", "escaped", "open-quote", "twice", "no-value", "extended-first", "extended-last",
        "extended-without-label", "parts", "extended-parts", "eleven-parts", "whole-and-part", "whole-and-numbered",
        "same-part", "same-number", "missing-first-part", "missing-part", "whole-twice", "bad-label",
        "bad-label-in-a-repeated-part", "leading-dots"])
def test_file_name_follows_one_rule_on_every_python(header, name):
    # GIVEN one Content-Disposition value
    # WHEN its file name is read
    try:
        read = htmlurl._disposition_name(header)
    except ValueError:
        read = None
    # THEN the result comes from the header alone, and None stands for a refusal
    assert read == name, "the Python version must not change which file a header names"


@pytest.mark.parametrize("name,suffix", [
    ("r.docx", ".docx"), ("R.XLSM", ".xlsm"), ("folder/r.pptx", ".pptx"), ("..docx", None), ("...xlsm", None),
    (".docx", None), ("r.docx.", None), ("r.pdf", None), ("r", None),
])
def test_file_name_settles_only_what_the_bytes_leave_open(name, suffix):
    # GIVEN an Office package whose parts do not tell its format
    package = b"PK\x03\x04[Content_Types].xml"
    assert htmlurl._package_suffix(package) is None, "the bytes alone must leave the format open"
    # WHEN its name has to decide
    try:
        chosen = htmlurl._media_suffix(package, (OCTET, named(name)), HOST + "/a")[0]
    except BrewdocError:
        chosen = None
    # THEN one reading of the suffix holds on every Python, and None stands for a refusal
    assert chosen == suffix, "Python 3.14 changed what counts as a suffix"
