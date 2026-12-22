"""Memory limits of the PDF route: what pages may unpack, and a report that goes on past one large stream."""

import base64
import tracemalloc
import zlib

import pytest
from pdfminer.pdftypes import PDFStream
from pdfminer.psparser import LIT

from brewdoc import _pdf_filters, service
from brewdoc.common import BrewdocError
from brewdoc.inspection import _inspect_document
from brewdoc.pdf import render_pdf
from inspection_contract import readable_markdown
from test_inspect_pdf import _pdf, _stream

TEXT = b"BT /F1 12 Tf 72 700 Td (Harvest plan) Tj ET\n"
LINK = "https://link.example.invalid/"
FLATE = b"/Filter /FlateDecode"
FORM = b"/Type /XObject /Subtype /Form /BBox [0 0 612 792] "
ROOM = 1 << 16                                     # the page limit of these tests; one stream of LARGE bytes passes it
LARGE = ROOM + 1024


def blank(size, head=TEXT):
    return head + b" " * (size - len(head))


def runs(size):
    return b"".join(b"\x00%c" % value for value in TEXT) + b"\x81 " * (size // 128) + b"\x80"


def growing_lzw():
    """Three times a clear code and 251 codes that each repeat the last text with one blank more."""
    codes = [256, 32, *range(258, 508)] * 3 + [257]
    bits = "".join(format(code, "09b") for code in codes)
    return bytes(int(bits[at:at + 8].ljust(8, "0"), 2) for at in range(0, len(bits), 8))


def rows(size):
    return zlib.compress((b"\x00" + b" " * 63) * (size // 64))


LINES = TEXT * 1_600                                # more than one block of the decoders
LITTLE = 200_000                                   # room for LINES, not for the lists that pdfminer makes of them
ZEROS = b"\x00" * 8 + LINES + b"\x00" * 8 + LINES[:-1]


def spaced(data):
    return b"\r\n".join(data[at:at + 72] for at in range(0, len(data), 72))


def png(columns, tags, cut=0):
    data = b"".join(b"%c" % tags[at // columns % len(tags)] + LINES[at:at + columns] for at in range(0, len(LINES), columns))
    return zlib.compress(data[:len(data) - len(data) % (columns + 1) - cut])


def document(resources=b"", contents=b"4 0 R", **objects):
    """One page with a line of text and a link; keyword `o7` replaces or adds object 7."""
    found = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>", 2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %s /Annots [6 0 R] "
           b"/Resources << /Font << /F1 5 0 R >> %s >> >>" % (contents, resources),
        4: _stream(TEXT), 5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        6: b"<< /Type /Annot /Subtype /Link /Rect [0 0 9 9] /A << /S /URI /URI (%s) >> >>" % LINK.encode()}
    found.update((int(name[1:]), body) for name, body in objects.items())
    return found | {number: b"null" for number in range(1, max(found)) if number not in found}


def packed(size, extra=b"", head=TEXT):
    return _stream(zlib.compress(blank(size, head)), extra + FLATE)


def xref_stream(objects, tail):
    """The same file with a compressed cross-reference stream that ends in `tail` blank rows."""
    source = _pdf(objects)
    body, number = source[:source.index(b"xref\n0 ")], max(objects) + 1
    offsets = [0] + [body.index(b"%d 0 obj\n" % n) if n == 1 else body.index(b"\n%d 0 obj\n" % n) + 1
                     for n in range(1, number)] + [len(body)]
    table = b"".join(b"\x01" + at.to_bytes(4, "big") + b"\x00\x00" for at in offsets) + b"\x00" * tail
    return (body + b"%d 0 obj\n" % number + _stream(zlib.compress(table), b"/Type /XRef /Size %d /W [1 4 2] /Root 1 0 R "
            % (number + 1) + FLATE) + b"\nendobj\nstartxref\n%d\n%%%%EOF" % len(body))


def object_stream(tail):
    """The same page with its catalog in a compressed object stream that ends in `tail` blanks."""
    objects = document()
    inner = b"1 0 " + objects.pop(1) + b" " * tail
    body, offsets = b"%PDF-1.5\n", {}
    objects[7] = _stream(zlib.compress(inner), b"/Type /ObjStm /N 1 /First 4 " + FLATE)
    for number, value in sorted(objects.items()):
        offsets[number] = len(body)
        body += b"%d 0 obj\n" % number + value + b"\nendobj\n"
    offsets[8] = len(body)
    table = b"\x00" * 7 + b"\x02" + (7).to_bytes(4, "big") + b"\x00\x00" + b"".join(
        b"\x01" + offsets[number].to_bytes(4, "big") + b"\x00\x00" for number in range(2, 9))
    return (body + b"8 0 obj\n" + _stream(table, b"/Type /XRef /Size 9 /W [1 4 2] /Root 1 0 R")
            + b"\nendobj\nstartxref\n%d\n%%%%EOF" % len(body))


def nested(count, size=0):
    """Object 4 draws form 10, which draws form 11, down to a form that only shows text."""
    forms = {}
    for number in range(10, 10 + count):
        last = number == 9 + count
        head = TEXT if last else b"/X Do\n"
        forms["o%d" % number] = _stream(zlib.compress(blank(size, head)), FORM + FLATE + (
            b" /Resources << /Font << /F1 5 0 R >> /XObject << %s >> >>" % (b"" if last else b"/X %d 0 R" % (number + 1))))
    return document(b"/XObject << /X 10 0 R >>", o4=_stream(TEXT + b"/X Do\n"), **forms)


TRUETYPE = b"<< /Type /Font /Subtype /TrueType /BaseFont /X /FirstChar 32 /LastChar 33 /Widths [500 500] %s >>"
CID = (b"<< /Type /Font /Subtype /Type0 /BaseFont /X /Encoding /Identity-H /DescendantFonts [<< /Type /Font "
       b"/Subtype /CIDFontType2 /BaseFont /X /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
       b"/FontDescriptor << /Type /FontDescriptor /FontName /X /Flags 4 /FontBBox [0 0 1 1] /FontFile2 7 0 R >> >>] >>")
PREDICTOR = b"/DecodeParms << /Predictor 12 /Columns 63 >> "
MANY = {"o%d" % number: packed(ROOM // 3) for number in range(10, 16)}


def test_page_data_stays_below_its_limit_in_memory(tmp_path):
    # GIVEN a small file with one content stream of 200 MiB
    path = tmp_path / "bomb.pdf"
    packer = zlib.compressobj()
    data = packer.compress(TEXT) + b"".join(packer.compress(b" " * (1 << 20)) for _ in range(200)) + packer.flush()
    path.write_bytes(_pdf(document(o4=_stream(data, FLATE))))
    # WHEN the page is read
    tracemalloc.start()
    try:
        with pytest.raises(BrewdocError) as refused:
            render_pdf(path)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    # THEN the refusal names the limit and no more than the limit and one copy of it was ever held
    assert (str(refused.value), peak < 2 * _pdf_filters.PAGE_LIMIT + (8 << 20)) == (
        "PDF unpacked bytes limit exceeded on page 1: 67108864", True), "a small file must not take unlimited memory"


@pytest.mark.parametrize("where,source", [
    pytest.param("on page 1", _pdf(document(o4=packed(LARGE))), id="one-stream"),
    pytest.param("on page 1", _pdf(document(contents=b"[%s]" % b" ".join(b"%d 0 R" % n for n in range(10, 16)), **MANY)),
                 id="many-streams"),
    pytest.param("on page 1", _pdf(document(o4=_stream(zlib.compress(zlib.compress(blank(LARGE))),
                                                       b"/Filter [/FlateDecode /FlateDecode]"))), id="flate-in-flate"),
    pytest.param("on page 1", _pdf(document(o4=_stream(base64.a85encode(zlib.compress(blank(LARGE))) + b"~>",
                                                       b"/Filter [/ASCII85Decode /FlateDecode]"))), id="flate-in-ascii85"),
    pytest.param("on page 1", _pdf(document(o4=_stream(zlib.compress(b"z" * (LARGE // 4) + b"~>"),
                                                       b"/Filter [/FlateDecode /ASCII85Decode]"))), id="ascii85-in-flate"),
    pytest.param("on page 1", _pdf(document(o4=_stream(runs(LARGE), b"/Filter /RunLengthDecode"))), id="run-length"),
    pytest.param("on page 1", _pdf(document(o4=_stream(growing_lzw(), b"/Filter /LZWDecode"))), id="lzw"),
    pytest.param("on page 1", _pdf(document(o4=_stream(rows(LARGE), PREDICTOR + FLATE))), id="predictor"),
    pytest.param("on page 1", _pdf(document(o4=_stream(zlib.compress(b"\x00 "), b"/DecodeParms << /Predictor 12 "
                                                       b"/Columns 900000000 >> " + FLATE))), id="predictor-columns"),
    pytest.param("on page 1", _pdf(document(o4=_stream(b"\xff" * 9, b"/Filter /CCITTFaxDecode /DecodeParms "
                                                       b"<< /K -1 /Columns 900000000 >>"))), id="fax-columns"),
    pytest.param("on page 1", _pdf(document(o4=_stream(zlib.compress(blank(3 * LARGE))[:-9], FLATE))), id="damaged-flate"),
    pytest.param("on page 1", _pdf(document(b"/XObject << /X 10 0 R >>", o10=packed(LARGE, FORM))), id="form"),
    pytest.param("on page 1", _pdf(nested(8, ROOM // 3)), id="nested-forms"),
    pytest.param("on page 1", _pdf(document(o5=TRUETYPE % b"/ToUnicode 7 0 R", o7=packed(LARGE))), id="character-map"),
    pytest.param("on page 1", _pdf(document(o5=CID, o7=packed(LARGE))), id="font-file"),
    pytest.param("while the file is opened", xref_stream(document(), LARGE), id="cross-reference-stream"),
    pytest.param("while the file is opened", object_stream(LARGE), id="object-stream"),
])
def test_page_data_over_the_limit_is_refused_by_name(tmp_path, monkeypatch, where, source):
    # GIVEN a file whose data unpacks to more than the page limit
    path = tmp_path / "large.pdf"
    path.write_bytes(source)
    monkeypatch.setattr(_pdf_filters, "PAGE_LIMIT", ROOM)
    # WHEN both public calls read it
    code, line, markdown = service.run(path)
    with pytest.raises(BrewdocError) as refused:
        render_pdf(path)
    # THEN both refuse with the same cause and the receipt tells what to do
    reason = "PDF unpacked bytes limit exceeded %s: %d" % (where, ROOM)
    assert (code, line["file_ok"], line["reason"], line["hint"], markdown, str(refused.value)) == (
        1, False, reason, "The document is too large or too complex. Split it.", "", reason), (
        "data over the limit must be refused by name")


@pytest.mark.parametrize("source,text", [
    pytest.param(_pdf(document(o4=packed(ROOM))), ["Harvest plan"], id="exactly-the-limit"),
    pytest.param(_pdf(document(o4=_stream(blank(LARGE)))), ["Harvest plan"], id="not-packed"),
    pytest.param(_pdf(document(o4=_stream(base64.a85encode(blank(ROOM // 3)), b"/Filter /ASCII85Decode"))),
                 ["Harvest plan"], id="ascii85-without-end"),
    pytest.param(_pdf(document(o4=_stream(blank(ROOM // 3).hex().encode(), b"/Filter /ASCIIHexDecode"))),
                 ["Harvest plan"], id="ascii-hex-without-end"),
    pytest.param(_pdf(document(o4=_stream(zlib.compress(b"\x00" + TEXT.ljust(63) + (b"\x00" + b" " * 63) * 300 + b"\x00 "),
                                          PREDICTOR + FLATE))), ["Harvest plan"], id="predictor-short-row"),
    pytest.param(object_stream(ROOM // 2), ["Harvest plan"], id="object-stream"),
    pytest.param(xref_stream(document(), ROOM // 2), ["Harvest plan"], id="cross-reference-stream"),
    pytest.param(_pdf(document(b"/XObject << /I 10 0 R >>", o4=_stream(TEXT + b"/I Do\n"), o10=packed(
        LARGE, b"/Type /XObject /Subtype /Image /Width 256 /Height 260 /BitsPerComponent 8 /ColorSpace /DeviceGray ")),
    ), ["Harvest plan"], id="image"),
    pytest.param(_pdf(document(b"/XObject << /X 10 0 R >>", o4=_stream(TEXT + b"/X Do\n"),
                               o10=_stream(b"/X Do\n", FORM + b"/Resources << /XObject << /X 10 0 R >> >>"))),
                 ["Harvest plan"], id="form-that-names-itself"),
    pytest.param(_pdf(document(b"/XObject << %s >>" % b" ".join(b"/X%d %d 0 R" % (n, n) for n in range(10, 16)),
                               o4=_stream(b"/X10 Do\n"), **{name: body.replace(b"<< ", b"<< /Resources << /Font << /F1 5 0 R >> >> "
                                                            + FORM, 1) for name, body in MANY.items()})),
                 ["Harvest plan"], id="forms-listed-but-not-drawn"),
    pytest.param(_pdf(document(contents=b"4 0 R", o2=b"<< /Type /Pages /Kids [%s] /Count 6 >>" % b" ".join(
        b"%d 0 R" % number for number in range(20, 26)), **MANY, **{
            "o%d" % (number + 10): document(contents=b"%d 0 R" % number)[3] for number in range(10, 16)})),
                 ["Harvest plan"] * 6, id="many-pages"),
])
def test_page_data_within_the_limit_still_converts(tmp_path, monkeypatch, source, text):
    # GIVEN a file that never needs more than the page limit at one time
    path = tmp_path / "healthy.pdf"
    path.write_bytes(source)
    monkeypatch.setattr(_pdf_filters, "PAGE_LIMIT", ROOM)
    # WHEN it is converted
    code, line, markdown = service.run(path)
    # THEN every page keeps its text
    lines = [item for item in readable_markdown(markdown).splitlines() if item == "Harvest plan"]
    assert (code, line["units"], lines) == (0, len(text), text), "the limit must not refuse a healthy file"


def unpacked(stream):
    """The bytes of a stream, or the kind of error for data that pdfminer refuses."""
    try:
        return stream.get_data()
    except Exception as exc:
        return type(exc)


@pytest.mark.parametrize("filters,parameters,data", [
    pytest.param(["FlateDecode"], [None], zlib.compress(TEXT), id="flate"),
    pytest.param(["FlateDecode"], [None], zlib.compress(TEXT)[:-7], id="flate-cut"),
    pytest.param(["FlateDecode"], [None], zlib.compress(TEXT)[:-1] + b"!", id="flate-checksum"),
    pytest.param(["FlateDecode"], [None], b"x\x9c" + b"\xff" * 20, id="flate-damaged"),
    pytest.param(["Fl"], [None], b"", id="flate-empty"),
    pytest.param(["LZWDecode"], [None], bytes.fromhex("801048443808"), id="lzw"),
    pytest.param(["LZWDecode"], [None], bytes.fromhex("8010484438"), id="lzw-cut"),
    pytest.param(["RunLengthDecode"], [None], b"\x02ABC\xfeD", id="run-length-without-end"),
    pytest.param(["ASCIIHexDecode", "ASCII85Decode"], [None, None], (base64.a85encode(TEXT)).hex().encode(), id="chain"),
    pytest.param(["FlateDecode"], [{"Predictor": 12, "Columns": 3}], zlib.compress(b"\x02ABC\x02\x01\x01\x01\x02\x01"),
                 id="predictor-short-row"),
    pytest.param(["FlateDecode"], [{"Predictor": 2, "Columns": 3}], zlib.compress(b"A\x01\x01B\x01\x01"), id="tiff"),
    pytest.param([], [], TEXT, id="no-filter"),
    pytest.param(["FlateDecode"], [None], zlib.compress(LINES)[:-4], id="long-flate-without-checksum"),
    pytest.param(["FlateDecode"], [None], zlib.compress(LINES)[:-1] + b"!", id="long-flate-checksum"),
    pytest.param(["FlateDecode"], [None], zlib.compress(LINES)[:-60], id="long-flate-cut"),
    pytest.param(["LZWDecode"], [None], growing_lzw()[:-2], id="long-lzw-without-end"),
    pytest.param(["RunLengthDecode"], [None], (b"\x2b" + TEXT) * 1_600, id="long-run-length-without-end"),
    pytest.param(["ASCII85Decode"], [None], b"<~" + spaced(base64.a85encode(ZEROS)) + b"~>\n", id="long-ascii85"),
    pytest.param(["ASCII85Decode"], [None], spaced(base64.a85encode(ZEROS)), id="long-ascii85-without-end"),
    pytest.param(["ASCII85Decode"], [None], base64.a85encode(ZEROS) + b"~", id="long-ascii85-half-end"),
    pytest.param(["ASCIIHexDecode"], [None], spaced(LINES.hex().encode()), id="long-ascii-hex-without-end"),
    pytest.param(["ASCIIHexDecode"], [None], LINES.hex().encode()[:-1] + b">", id="long-ascii-hex-odd"),
    pytest.param(["ASCIIHexDecode"], [None], LINES.hex().encode()[:-1], id="long-ascii-hex-odd-without-end"),
    pytest.param(["FlateDecode"], [{"Predictor": 12, "Columns": 63}], png(63, range(5)), id="long-predictor"),
    pytest.param(["FlateDecode"], [{"Predictor": 12, "Columns": 63}], png(63, range(5), 9), id="long-predictor-short-row"),
    pytest.param(["FlateDecode"], [{"Predictor": 15, "Columns": 21, "Colors": 3}], png(63, (2, 2, 0)), id="long-predictor-colors"),
    pytest.param(["FlateDecode"], [{"Predictor": 15, "Columns": 63, "BitsPerComponent": 1}], png(7, (0, 2)), id="long-predictor-bits"),
    pytest.param(["FlateDecode"], [{"Predictor": 2, "Columns": 44}], zlib.compress(LINES), id="long-tiff"),
    pytest.param(["FlateDecode"], [{"Predictor": 2, "Columns": 63}], zlib.compress(LINES), id="long-tiff-short-row"),
    pytest.param(["FlateDecode"], [{"Predictor": 2, "Columns": 88, "BitsPerComponent": 4}], zlib.compress(LINES), id="long-tiff-bits"),
])
@pytest.mark.parametrize("room", [pytest.param(_pdf_filters.PAGE_LIMIT, id="full-room"), pytest.param(LITTLE, id="little-room")])
def test_limited_streams_unpack_to_the_bytes_of_pdfminer(caplog, monkeypatch, filters, parameters, data, room):
    # GIVEN the same stream twice, and the room that other streams of the page leave
    attributes = {"Filter": [LIT(name) for name in filters], "DecodeParms": parameters}
    plain, limited = PDFStream(attributes, data), PDFStream(attributes, data)
    monkeypatch.setattr(_pdf_filters, "PAGE_LIMIT", room)
    # WHEN pdfminer unpacks one alone and one within the page limit
    expected = unpacked(plain), [record.getMessage() for record in caplog.records]
    caplog.clear()
    with _pdf_filters.page_limit():
        actual = unpacked(limited), [record.getMessage() for record in caplog.records]
    # THEN bytes, warnings and errors agree, damaged data included
    assert actual == expected, "the limit must not change what a stream holds"


IMAGE = b"/Type /XObject /Subtype /Image /Width 100 /Height 10 /BitsPerComponent 8 /ColorSpace /DeviceGray "
IMAGES = {"o%d" % number: packed(30_000 + number, IMAGE, b"") for number in range(10, 20)}
SOURCE_LIMITS = {"payload_bytes": 32_000, "decoded_bytes": 256_000, "retained_bytes": 1 << 20}
KIDS = b" ".join(b"%d 0 R" % number for number in range(40, 71))
PAGES = {"o%d" % (number + 100): packed(9_000, head=TEXT) for number in range(40, 71)} | {
    "o%d" % number: document(contents=b"%d 0 R" % (number + 100))[3] for number in range(40, 71)}


@pytest.mark.parametrize("source,limits,pages,links,gaps", [
    pytest.param(document(b"/XObject << /I 10 0 R >>", o4=_stream(TEXT + b"/I Do\n"), o10=packed(40_000, IMAGE, b"")),
                 SOURCE_LIMITS, 1, 1, {name: ("PDF image was not unpacked: inspection payload_bytes limit exceeded: 32000", [10])
                                       for name in ("images", "inventory")}, id="one-image"),
    pytest.param(document(b"/XObject << %s >>" % b" ".join(b"/I%d %d 0 R" % (n, n) for n in range(10, 20)),
                          o4=_stream(TEXT + b"".join(b"/I%d Do\n" % n for n in range(10, 20))), **IMAGES),
                 SOURCE_LIMITS, 1, 1, {name: ("PDF image was not unpacked: inspection decoded_bytes limit exceeded: 256000", [18, 19])
                                       for name in ("images", "inventory")}, id="ten-images"),
    pytest.param(nested(20), None, 1, 1, {name: ("inspection nesting limit exceeded: 16", None)
                                          for name in ("images", "inventory")}, id="nested-forms"),
])
def test_report_keeps_text_and_links_beside_images_it_cannot_unpack(tmp_path, source, limits, pages, links, gaps):
    # GIVEN a page with text, a link and images or forms past a limit of the inspection
    path = tmp_path / "images.pdf"
    path.write_bytes(_pdf(source))
    # WHEN the file is inspected
    report, _payloads = _inspect_document(path, _limits=limits)
    # THEN only the images are a gap, and the gap names the limit and the image
    open_rows = {item["capability"]: (item["reason"], [place["object_id"] for place in item["locations"]] if gaps["images"][1] else None)
                 for item in report["coverage"] if item["status"] in ("partial", "unavailable")}
    found = [sum(item["kind"] == kind for item in report["findings"]) for kind in ("pdf-page-text", "pdf-uri")]
    assert (found[0], found[1] > 0, open_rows) == (pages, bool(links), gaps), "one image must not cost the rest of the report"


def test_report_reads_page_text_before_images_that_use_up_the_records(tmp_path):
    # GIVEN a page whose drawing needs more records than the inspection has left
    path = tmp_path / "drawing.pdf"
    path.write_bytes(_pdf(document(o4=_stream(TEXT + b"10 20 m " * 2_000))))
    # WHEN the file is inspected
    report, _payloads = _inspect_document(path, _limits={"records": 2_000})
    # THEN the text is there and the limit is named
    assert ([item["text"] for item in report["findings"] if item["kind"] == "pdf-page-text"],
            [item["limit"] for item in report["limits"]["exhausted"]]) == (["Harvest plan\n"], ["records"]), (
        "work on images must not cost the page its text")


def test_report_keeps_the_pages_that_fit(tmp_path):
    # GIVEN 31 pages that unpack to more than the whole inspection may
    path = tmp_path / "pages.pdf"
    path.write_bytes(_pdf(document(o2=b"<< /Type /Pages /Kids [%s] /Count 31 >>" % KIDS, **PAGES)))
    # WHEN the file is inspected
    report, _payloads = _inspect_document(path, _limits=SOURCE_LIMITS)
    texts = [item["location"]["page"] for item in report["findings"] if item["kind"] == "pdf-page-text"]
    links = {item["location"]["page"] for item in report["findings"] if item["target"] == LINK and "page" in item["location"]}
    # THEN every page keeps its links and each page in front of the limit its text
    assert (texts, sorted(links)) == (list(range(1, 29)), list(range(1, 32))), "a full budget must only cost what follows"
