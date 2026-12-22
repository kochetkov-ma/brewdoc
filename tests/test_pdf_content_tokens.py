"""PDF content tokens matched in one step must equal the byte scanner they bypass."""

import pytest

from brewdoc import _pdf_content
from brewdoc._inspection_common import InspectionContext, InspectionLimit


SCAN = _pdf_content._scan_token
EXACT = {"payload_bytes": 4, "nesting": 1, "decoded_bytes": 9, "retained_bytes": 21, "records": 3}


def _cursor(parts, limits):
    return _pdf_content._Cursor([{"source": {"object_id": index}, "data": part} for index, part in enumerate(parts)],
                                InspectionContext(limits=limits), {"kind": "pdf"})


def _spent(cursor):
    return cursor.pos, cursor.context.consumed, cursor.context.exhausted


@pytest.mark.parametrize(("parts", "limits", "scanned"), [
    pytest.param([], {}, [], id="no-segments"),
    pytest.param([b"q 1 0 0 1 72.5 -.5 cm\nT* d0 ' \" BI[]"], {}, [], id="operators"),
    pytest.param([b"+1 -0 007 5. .5 -0.0 +.25 " + b"9" * 99 + b"[]"], {}, [], id="numbers"),
    pytest.param([b"/ /F1+0/C2_0.a-b[/Im]<</K<</V 1>>>>"], {}, [], id="names-and-containers"),
    pytest.param([b"()(a%/<b\r\n\x0b\xff)<><4Aff>"], {}, [], id="strings"),
    pytest.param([b"(" + b"x" * 4093 + b")", b"(" + b"x" * 4094 + b")"], {}, [], id="native-buffer-boundary"),
    pytest.param([b"\x00\t\n\x0c\r 1\x00"], {}, [7], id="blanks"),
    pytest.param([b" (ab)"], EXACT, [], id="exact-limits"),
    pytest.param([b"true false null nullx "], {}, [0, 4, 10, 15, 21], id="words"),
    pytest.param([b"%c (\n1 %d\r2 %"], {}, [0, 6, 11], id="comments"),
    pytest.param([b"(\\))(a(b)c)(\\101)/A#42 1[]"], {}, [0, 4, 11, 17], id="escapes"),
    pytest.param([b"<123><4 1><41\n42>1 "], {}, [0, 5, 10, 18], id="irregular-hex"),
    pytest.param([b"9" * 100 + b" \x0bq /caf\xc3\xa9 @ "], {}, [0, 100, 103, 110, 112], id="irregular-tokens"),
    pytest.param([b"12", b"", b"3 (a", b"b)/N", b" <", b"4", b"1> Q"], {}, [0, 3, 8, 10, 15],
                 id="split-segments"),
])
def test_tokens_match_the_byte_scanner_and_use_it_only_for_irregular_source(monkeypatch, parts, limits, scanned):
    # GIVEN one source read to its end by the byte scanner alone
    expected = _cursor(parts, limits)
    tokens = [(token, repr(token[2])) for token in iter(lambda: SCAN(expected), None)]
    # WHEN the public token reader covers the same source and records each fallback position
    actual, fallbacks = _cursor(parts, limits), []
    monkeypatch.setattr(_pdf_content, "_scan_token", lambda cursor: fallbacks.append(cursor.pos) or SCAN(cursor))
    observed = [(token, repr(token[2])) for token in iter(lambda: _pdf_content._token(actual), None)]
    # THEN extents, native objects and charges agree and only irregular tokens used the scanner
    assert (observed, _spent(actual), fallbacks) == (tokens, _spent(expected), scanned), (
        "a plain token must keep the scanner's extent, value and charges")


@pytest.mark.parametrize(("parts", "limits"), [
    *(pytest.param([b" (ab)"], EXACT | {name: EXACT[name] - 1}, id="limit-" + name) for name in EXACT),
    pytest.param([b"  1234 "], {"decoded_bytes": 4}, id="limit-inside-number"),
    pytest.param([b"/Name", b"Tail Do "], {"payload_bytes": 6}, id="limit-inside-split-name"),
    pytest.param([b"q q "], {"records": 4}, id="limit-inside-second-token"),
    *(pytest.param([source], {}, id=repr(source)) for source in (
        b"1-2 ", b"1e3 ", b"1.2.3 ", b"+ ", b". ", b"q\x0bQ ", b"1\x0b2 ", b"'\" ", b"(a", b"(a(b)", b"<4", b"> ")),
])
def test_refused_tokens_keep_the_byte_scanner_failure(parts, limits):
    # GIVEN a source the byte scanner refuses after charging part of a token
    failures = _pdf_content.ContentError, InspectionLimit
    expected, actual = _cursor(parts, limits), _cursor(parts, limits)
    with pytest.raises(failures) as scanner:
        list(iter(lambda: SCAN(expected), None))
    # WHEN the public token reader reaches the same token
    with pytest.raises(failures) as reader:
        list(iter(lambda: _pdf_content._token(actual), None))
    # THEN the error, its location, the position and every partial charge agree
    assert ((type(reader.value), str(reader.value), vars(reader.value), _spent(actual))
            == (type(scanner.value), str(scanner.value), vars(scanner.value), _spent(expected))), (
        "a refusal must not depend on which reader met it")
