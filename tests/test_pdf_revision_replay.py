"""Unchanged PDF content is decoded once per file while every revision keeps its own evidence."""

import zlib

import pytest

from brewdoc import _inspection_pdf
from brewdoc._pdf_xref import PDFSource
from brewdoc.inspection import _inspect_document
from test_inspect_pdf import _pdf, _stream, _table_revision, _xref_stream_entry


TEXT = b"BT /F1 9 Tf (AB) Tj ET"
PAGE = b"<< /Type /Page /Parent 2 0 R /Resources 7 0 R /Contents %s >>"
PAGES = b"<< /Type /Pages /Count 2 /Kids [%s] /MediaBox [0 0 99 99] >>"
CATALOG = b"<< /Type /Catalog /Pages 2 0 R /Version /%s >>"
FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /%s >>"
UNICODE = b"begincmap 1 beginbfchar <41> <00%s> endbfchar endcmap"
FORM = b"/Type /XObject /Subtype /Form /BBox [0 0 9 9] /Resources 7 0 R"
UNRELATED = {12: b"<< /Producer (old) >>"}
IMAGES, READ_TEXT, VIEW = _inspection_pdf._image_occurrences, _inspection_pdf._page_text, PDFSource.view
UNSHARED = {"_image_occurrences": lambda *a, replays, **k: IMAGES(*a, **k), "_page_text": lambda *a: READ_TEXT(*a[:-1], None)}


def _objects(**changes):
    return {1: CATALOG % b"1.7", 2: PAGES % b"3 0 R 4 0 R", 3: PAGE % b"5 0 R", 4: PAGE % b"[6 0 R]",
            5: _stream(TEXT), 6: _stream(b"BT /F1 9 Tf (second page) Tj ET"),
            7: b"<< /Font << /F1 8 0 R >> /ColorSpace << /CS0 10 0 R >> /XObject << /Fm0 11 0 R >> >>",
            8: FONT % b"ToUnicode 9 0 R", 9: _stream(UNICODE % b"58"), 10: b"/DeviceRGB",
            11: _stream(b"BT /F1 9 Tf (form) Tj ET", FORM), 12: b"null"} | {int(key[1:]): body for key, body in changes.items()}


def _revised(objects, older):
    """Save a file whose second revision replaces each older body with the current one."""
    return _table_revision(_pdf(objects | older), [(key, 0, objects[key]) for key in older])[0]


def _inspect(path, limits, monkeypatch, caplog, **replaced):
    """Return the whole result, its warnings and how many programs and text operators were decoded."""
    programs, shown = [], []
    tokenize, show = _inspection_pdf.iter_content, _inspection_pdf._TextDevice.render_string
    caplog.clear()
    with monkeypatch.context() as patch:
        patch.setattr(_inspection_pdf, "iter_content", lambda *a, **k: programs.append(1) or tokenize(*a, **k))
        patch.setattr(_inspection_pdf._TextDevice, "render_string", lambda *a: shown.append(1) or show(*a))
        for name, value in replaced.items():
            patch.setattr(_inspection_pdf, name, value)
        return (_inspect_document(path, _limits=limits), caplog.messages[:]), (len(programs), len(shown))


@pytest.mark.parametrize(("objects", "older", "decoded"), [
    pytest.param(_objects(), UNRELATED, (3, 3), id="unrelated-object"),
    pytest.param(_objects(), {1: CATALOG % b"1.6"}, (3, 3), id="other-version"),
    pytest.param(_objects(), {1: CATALOG % b"9.9"}, (6, 3), id="unsupported-version"),
    pytest.param(_objects(), {2: PAGES % b"4 0 R 3 0 R"}, (3, 3), id="page-order"),
    pytest.param(_objects(), {5: _stream(TEXT.replace(b"AB", b"BA"))}, (4, 4), id="changed-content"),
    pytest.param(_objects(), {9: _stream(UNICODE % b"59")}, (3, 6), id="same-length-unicode-map"),
    pytest.param(_objects(o8=FONT % b"Encoding 12 0 R", o12=b"<< /Differences [65 /X] >>"),
                 {12: b"<< /Differences [65 /Y] >>"}, (3, 6), id="referenced-encoding"),
    pytest.param(_objects(o5=_stream(b"/CS0 cs BT /F1 9 Tf (A) 1 2 3 scn Tj ET")), {10: b"/DeviceCMYK"}, (3, 5),
                 id="colour-space-operands"),
    pytest.param(_objects(o3=PAGE % b"[5 0 R 12 0 R]", o12=_stream(b"/Fm0 Do")), {1: CATALOG % b"1.6"}, (3, 6),
                 id="form-drawn-by-second-stream"),
    pytest.param(_objects(o3=PAGE % b"[5 0 R 6 0 R]", o12=_stream(TEXT + b"BT /F1 9 Tf (second page) Tj ET")), {3: PAGE % b"12 0 R"},
                 (4, 6), id="same-bytes-in-one-stream"),
    pytest.param(_objects(o3=PAGE % b"[5 0 R 12 0 R]", o5=_stream(TEXT[:-4]), o12=_stream(TEXT[-4:])),
                 {5: _stream(TEXT[:-3]), 12: _stream(TEXT[-3:])}, (4, 3), id="same-bytes-split-inside-operator"),
    pytest.param(_objects(o7=b"<< /Font << /F1 8 0 R /F2 12 0 R >> >>", o12=FONT % b"Encoding << /Differences [65 /X] >>"),
                 {7: b"<< /Font << /F2 8 0 R /F1 12 0 R >> >>"}, (3, 6), id="font-names-swapped"),
    pytest.param(_objects(o3=PAGE % b"[12 0 R 5 0 R]", o12=_stream(b"/Fm0 Do ")), {1: CATALOG % b"1.6"}, (3, 6),
                 id="form-drawn-by-first-stream"),
    pytest.param(_objects(o5=_stream(TEXT.hex().encode() + b">", b"/Filter 12 0 R"), o12=b"/ASCIIHexDecode"),
                 {1: CATALOG % b"1.6"}, (3, 4), id="indirect-filter"),
    pytest.param(_objects(o5=_stream(b"BI /W 1 /H 1 /CS /CS0 /BPC 8 ID abc EI " + TEXT)), UNRELATED, (4, 3), id="inline-image"),
    pytest.param(_objects(o5=_stream(TEXT + b" (open")), UNRELATED, (4, 3), id="broken-program"),
    pytest.param(_objects(o5=_stream(b"/P0 g " + TEXT)), UNRELATED, (3, 4), id="logged-warning"),
    pytest.param(_objects(o5=_stream(TEXT.replace(b"F1", b"Nope"))), UNRELATED, (3, 4), id="fallback-font"),
    pytest.param(_objects(o5=_stream(TEXT.replace(b"AB", b"\x01"))), UNRELATED, (3, 4), id="unmapped-glyph"),
])
def test_revisions_share_only_content_that_decodes_alike(tmp_path, monkeypatch, caplog, objects, older, decoded):
    # GIVEN an older revision that differs from the current one in one object
    path = tmp_path / "revised.pdf"
    path.write_bytes(_revised(objects, older))
    expected, _full = _inspect(path, None, monkeypatch, caplog, **UNSHARED)
    # WHEN inspection may reuse programs and text it already decoded for this file
    actual, work = _inspect(path, None, monkeypatch, caplog)
    # THEN reports, payloads, charges and warnings equal full decoding and only equal content is shared
    assert (actual, work) == (expected, decoded), "sharing must save work without changing any revision's evidence"


def test_reused_object_stream_cannot_lend_its_old_font_to_a_later_revision(tmp_path, monkeypatch, caplog):
    # GIVEN a supplement font whose compressed container is replaced while its cross-reference row stays the same
    objects = _objects(o9=b"null")
    fonts = [_stream(b"8 0 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Differences [65 /%s] >> >>\n" % glyph,
                     b"/Type /ObjStm /N 1 /First 4") for glyph in (b"X", b"Y")]
    supplement = _stream(_xref_stream_entry(2, 13, 0), b"/Type /XRef /Size 15 /Root 1 0 R /W [1 4 2] /Index [8 1]")
    hybrid, _metadata = _table_revision(_pdf(objects), ((13, 0, fonts[0]), (14, 0, supplement)), supplement=14)
    path = tmp_path / "reused.pdf"
    path.write_bytes(_table_revision(hybrid, ((13, 0, fonts[1]),))[0])
    expected, _full = _inspect(path, None, monkeypatch, caplog, **UNSHARED)
    # WHEN three revisions resolve three different fonts for the same page content
    actual, work = _inspect(path, None, monkeypatch, caplog)
    texts = [item["text"] for item in actual[0][0]["findings"]
             if item["kind"] == "pdf-page-text" and item["location"]["object_id"] == 3]
    # THEN each revision reports text from its own font
    assert (actual, work, texts) == (expected, (3, 9), ["YB\n", "XB\n", "AB\n"]), "equal rows must not imply equal fonts"


@pytest.mark.parametrize(("counter", "missing", "decoded"), [
    pytest.param("records", 322, (5, 141), id="records-in-text-after-storing-stopped"),
    pytest.param("decoded_bytes", 200, (3, 142), id="decoded-bytes-in-text"),
    pytest.param("records", 1000, (4, 102), id="records-in-unstored-program"),
    pytest.param("decoded_bytes", 1000, (4, 102), id="decoded-bytes-in-program"),
    pytest.param("retained_bytes", 63500, (4, 102), id="retained-bytes-in-program"),
])
def test_limit_reached_inside_a_replay_stops_where_full_decoding_stops(
        tmp_path, monkeypatch, caplog, counter, missing, decoded):
    # GIVEN a limit that the second revision of a long page reaches while its content is replayed
    path = tmp_path / "limited.pdf"
    path.write_bytes(_revised(_objects(o5=_stream(b"BT /F1 9 Tf " + b"(AB) Tj " * 100 + b"ET")), {}))
    total = _inspect(path, None, monkeypatch, caplog)[0][0][0]["limits"]["consumed"][counter]
    limits = {counter: total - missing}
    expected, _full = _inspect(path, limits, monkeypatch, caplog, **UNSHARED)
    # WHEN the replay cannot be charged as a whole
    actual, work = _inspect(path, limits, monkeypatch, caplog)
    # THEN decoding resumes operator by operator and stops with the same charges, position and evidence
    assert (actual, work) == (expected, decoded), "a replay must not move the point where a limit stops inspection"


def test_four_revisions_are_open_at_once_and_share_their_stream_bytes(tmp_path, monkeypatch):
    # GIVEN nine revisions that all keep the page content of the first one
    source, views, opened, contents = _pdf(_objects()), [], [], []
    for _revision in range(8):
        source, _metadata = _table_revision(source, [(12, 0, UNRELATED[12])])
    path = tmp_path / "nine.pdf"
    path.write_bytes(source)

    def read_text(pdf, page_rows, objects, *rest):
        opened.append(sum(not view.closed for view in views))
        contents.append(objects[5].rawdata)
        return READ_TEXT(pdf, page_rows, objects, *rest)
    monkeypatch.setattr(PDFSource, "view", lambda *a: views.append(VIEW(*a)) or views[-1])
    monkeypatch.setattr(_inspection_pdf, "_page_text", read_text)
    # WHEN findings of every revision come before its page content
    _inspect_document(path)
    # THEN neither open graphs nor copies of a stream grow with the number of revisions
    assert (opened, len({id(data) for data in contents})) == ([4, 3, 2, 1, 4, 3, 2, 1, 1], 1), "revisions must bound memory"


def test_changed_object_moves_no_occurrence_of_an_older_revision(tmp_path):
    # GIVEN two forms that share resources and a later revision that changes only the annotation using one of them
    objects = {1: b"<< /Type /Catalog >>", 2: b"<< /XObject << /X1 4 0 R >> >>",
               3: _stream(b"q Q", b"/Type /XObject /Subtype /Form /BBox [0 0 9 9] /Resources 2 0 R"),
               4: _stream(b"/X1 Do", b"/Type /XObject /Subtype /Form /BBox [0 0 9 9] /Resources 2 0 R"),
               5: b"<< /AP << /N << /On 3 0 R >> >> >>"}
    alone, revised = tmp_path / "alone.pdf", tmp_path / "revised.pdf"
    alone.write_bytes(_pdf(objects))
    revised.write_bytes(_revised(objects | {5: objects[5].replace(b"On", b"Off")}, {5: objects[5]}))
    # WHEN the older revision is inspected behind the newer one
    shown = [[(item["location"]["object_id"], item["location"]["dictionary_path"]) for item in _inspect_document(path)[0]["findings"]
              if item["kind"] == "pdf-form-occurrence" and item["location"]["revision"] == revision]
             for path, revision in ((alone, 0), (revised, 1))]
    # THEN it reports what it reports as the only revision
    assert shown == [[(4, "Object/Resources/XObject/X1"), (3, "Object/AP/N/On"), (4, "Object/Resources/XObject/X1")]] * 2, (
        "work done for another revision must not change what this one shows")


@pytest.mark.parametrize(("body", "limits", "reason"), [
    pytest.param(zlib.compress(b" " * 50_000), {"payload_bytes": 20_000}, "payload_bytes limit exceeded", id="over-the-limit"),
    pytest.param(zlib.compress(b" " * 50_000)[:-9], None, "Flate stream", id="damaged"),
])
def test_unreadable_stream_is_unpacked_once_for_all_revisions(tmp_path, monkeypatch, body, limits, reason):
    # GIVEN three revisions beside one stream that cannot be unpacked
    source, unpacked, unpack = _pdf(_objects(o12=_stream(body, b"/Filter /FlateDecode"), o13=b"null")), [], _inspection_pdf._filtered
    for number in (1, 2):
        source, _metadata = _table_revision(source, [(13, 0, b"%d" % number)])
    path = tmp_path / "refused.pdf"
    path.write_bytes(source)
    monkeypatch.setattr(_inspection_pdf, "_filtered", lambda *a: unpacked.append(1) or unpack(*a))
    # WHEN every revision asks for it
    report, _payloads = _inspect_document(path, _limits=limits)
    text = next(item for item in report["coverage"] if item["capability"] == "text")
    # THEN it is refused again from memory and the gap stays named
    assert (len(unpacked), reason in text["reason"], text["status"] == "complete") == (1, True, False), "a refusal must cost once"
