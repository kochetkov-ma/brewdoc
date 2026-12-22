"""Offline EML bodies, source metadata and safe public output."""

import hashlib
import io
import json
import os
import re
import socket
import sys
import urllib.request
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path

import pytest

from brewdoc import run
from inspection_contract import rendering_bytes, rendering_result, rendering_stdout
from brewdoc.cli import main
from brewdoc import htmltext
from brewdoc import eml


OMISSIONS = [
    "unlisted headers, including Bcc, routing and signature fields",
    "attachment payloads and nested message bodies",
    "unselected body alternatives and non-body inline resources",
]
ZERO_DROPS = {
    "control_chars": 0, "soft_hyphens": 0, "nbsp": 0, "pua_glyphs": 0,
    "cid_survivors": 0, "ligatures": 0, "running_heads": 0,
    "page_numbers": 0, "non_ascii_replaced": 0,
}


def _receipt(path, regions, out=None, omitted=(), **disclosed):
    """Pin the complete successful EML receipt, without retrievable attachments."""
    return {
        "file_ok": True, "route": "eml", "source": path.name, "out": out,
        "receipt_schema": "brewdoc.receipt/1", "unit_kind": "chapter", "units": 1,
        "tables": 0, "text_regions": regions, "columns_split": 0,
        "broken_ligature_words": 0, "dropped": ZERO_DROPS.copy(),
        "not_carried": [*OMISSIONS, *omitted], "artifacts": [],
        "unit_keys": ["chapter/000001"], "markdown_schema": "brewdoc.markdown/2",
        "reason": f"eml rendered: 1 chapters, 0 tables, {regions} text regions, 0 column splits",
        **disclosed,
    }


def _refusal(path, reason):
    """Pin failure fields independently of the selected MIME defect."""
    return {
        "file_ok": False, "route": "eml", "reason": reason, "source": path.name,
        "out": None, "receipt_schema": "brewdoc.receipt/1", "unit_kind": "chapter",
        "units": 0, "tables": 0, "text_regions": 0, "columns_split": 0,
        "broken_ligature_words": 0, "dropped": ZERO_DROPS.copy(),
        "not_carried": OMISSIONS.copy(),
    }


def _markdown(path, content, regions, label="Untitled", omitted=()):
    """Build the public envelope from literal expected content, never adapter helpers."""
    name = path.name
    body = '<a id="brewdoc-chapter-000001"></a>\n' + f'## Chapter 1: "{label}"\n'
    body += content
    rows = [
        ("Markdown schema", "brewdoc.markdown/2"), ("Source name", f'"{name}"'),
        ("Source suffix", ".eml"), ("Source bytes", str(len(path.read_bytes()))),
        ("Source SHA-256", hashlib.sha256(path.read_bytes()).hexdigest()),
        ("Route", "eml"), ("Unit kind", "chapter"), ("Source unit count", "1"),
        ("Rendered unit count", "1"), ("Ordered selection keys", "chapter/000001"),
        ("Rendered body bytes", str(len(body.encode("utf-8")))),
        ("Rendered body SHA-256", hashlib.sha256(body.encode("utf-8")).hexdigest()),
        ("Pages", "0"), ("Sheets", "0"), ("Chapters", "1"), ("Tables", "0"),
        ("Text regions", str(regions)), ("Column splits", "0"), ("Broken ligature words", "0"),
        *(("Dropped " + key.replace("_", " "), "0") for key in ZERO_DROPS),
        ("Formula capability", "not applicable"), ("Selected formula count", "not applicable"),
        ("VBA project capability", "not applicable"), ("VBA project count", "not applicable"),
        ("VBA source module capability", "not applicable"),
        ("VBA source module count", "not applicable"),
    ]
    metadata = "\n".join(f"| {key} | {value} |" for key, value in rows)
    omissions = "\n".join("- " + item for item in [*OMISSIONS, *omitted])
    return (
        f'# "{name}"\n\n<a id="brewdoc-metadata"></a>\n## Metadata\n\n'
        '| Field | Value |\n| --- | --- |\n' + metadata
        + '\n\n## Artifacts\n\nNone.\n\n## Known omissions\n\n' + omissions
        + '\n\n<a id="brewdoc-contents"></a>\n## Contents\n\n'
        + f'- [Chapter 1: "{label}"](#brewdoc-chapter-000001)\n\n' + body
    )


def _multipart(subtype, parts, parameters=b""):
    """Make explicit source-order MIME parts with a deterministic boundary."""
    return (b'MIME-Version: 1.0\nContent-Type: multipart/' + subtype
            + b'; boundary="outer"' + parameters + b'\n\n--outer\n'
            + b'\n--outer\n'.join(parts) + b'\n--outer--\n')


PLAIN = b"Content-Type: text/plain; charset=utf-8\n\nplain first"
HTML = b"Content-Type: text/html; charset=utf-8\n\n<p>HTML alternative</p>"
BODY_CASES = [
    pytest.param(_multipart(b"alternative", [HTML, PLAIN]), b"plain first", "text/plain",
                 "\n```\nplain first\n```\n", 1, id="html-first-plain-wins"),
    pytest.param(_multipart(b"alternative", [PLAIN, b"Content-Type: text/plain\n\nsecond"]),
                 b"plain first", "text/plain", "\n```\nplain first\n```\n", 1,
                 id="first-plain-wins"),
    pytest.param(_multipart(b"related", [
        b'Content-Type: text/plain\nContent-ID: <resource>\n\nwrong resource',
        b'Content-Type: text/html\nContent-ID: <root>\n\n<p>root body</p>',
    ], b'; start="<root>"'), b"<p>root body</p>", "text/html", "\nroot body\n", 1,
                 id="related-declared-root"),
    pytest.param(b"Content-Type: text/plain; charset=utf-8\n\n# literal\r\n````\r<a>*text*</a>",
                 b"# literal\r\n````\r<a>*text*</a>", "text/plain",
                 "\n`````\n# literal\n````\n<a>*text*</a>\n`````\n", 1,
                 id="literal-fences-and-newlines"),
    pytest.param(b"Content-Type: text/plain\nContent-Transfer-Encoding: quoted-printable\n\nbad=ZZ literal",
                 b"bad=ZZ literal", "text/plain", "\n```\nbad=ZZ literal\n```\n", 1,
                 id="invalid-quoted-printable-remains-literal"),
    pytest.param(b"Content-Type: text/html; charset=iso-8859-1\n\n"
                 b'<html><head><meta charset="iso-8859-1"><title>Ignored</title></head>'
                 b'<body><p>caf\xe9</p><script>bad()</script></body></html>',
                 b'<html><head><meta charset="iso-8859-1"><title>Ignored</title></head>'
                 b'<body><p>caf\xe9</p><script>bad()</script></body></html>', "text/html",
                 "\ncafé\n", 1, id="mime-latin1-decoded-once"),
    pytest.param(b"Content-Type: text/html; charset=utf-8\n\n" + "<p>東京</p>".encode(),
                 "<p>東京</p>".encode(), "text/html", "\n東京\n", 1, id="html-only-unicode"),
]


@pytest.mark.parametrize("raw,selected,media,content,regions", BODY_CASES)
def test_eml_single_and_alternative_messages_render_the_native_body(
        tmp_path, raw, selected, media, content, regions):
    # GIVEN a selected MIME body verified independently of the converter
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    body = BytesParser(policy=policy.default).parsebytes(raw).get_body(preferencelist=("plain", "html"))
    assert (body.get_content_type(), body.get_payload(decode=True)) == (media, selected), (
        "source MIME must select the exact intended candidate"
    )

    # WHEN the public route converts the local message
    conversion = rendering_result(run(source))

    # THEN the readable schema 2 chapter carries only the selected body
    assert conversion == (0, _receipt(source, regions), _markdown(source, content, regions)), (
        "body selection, literal content, Unicode and all receipt counters must match"
    )


INLINE_PNG = (b"Content-Type: image/png\nContent-Disposition: inline; filename=i.png\n"
              b"Content-Transfer-Encoding: base64\n\nAAAA")
FOOTER = b"Content-Type: text/plain\n\nlist footer"


@pytest.mark.parametrize("raw,content,regions", [
    pytest.param(_multipart(b"mixed", [PLAIN, INLINE_PNG, b"Content-Type: text/plain\n\nafter the image"]),
                 "\n```\nplain first\n```\n\n```\nafter the image\n```\n\nAttachments:\n- i.png\n", 3,
                 id="text-after-inline-image"),
    pytest.param(_multipart(b"mixed", [HTML, INLINE_PNG, b"Content-Type: text/html\n\n<p>after the image</p>"]),
                 "\nHTML alternative\n\nafter the image\n\nAttachments:\n- i.png\n", 3,
                 id="html-after-inline-image"),
    pytest.param(_multipart(b"mixed", [HTML, FOOTER]),
                 "\nHTML alternative\n\n```\nlist footer\n```\n", 2, id="html-before-plain-footer"),
    pytest.param(_multipart(b"mixed", [PLAIN, INLINE_PNG, b"Content-Type: text/plain\n\n\n\n", INLINE_PNG]),
                 "\n```\nplain first\n```\n\nAttachments:\n- i.png\n- i.png\n", 2, id="blank-separator"),
    pytest.param(_multipart(b"alternative", [PLAIN, _multipart(b"mixed", [HTML, INLINE_PNG, FOOTER])
                                             .replace(b"outer", b"inner")]),
                 "\n```\nplain first\n```\n\nAttachments:\n- i.png\n", 2, id="alternative-keeps-plain"),
    pytest.param(_multipart(b"alternative", [PLAIN, HTML, b"Content-Type: text/calendar\n\nBEGIN:VCALENDAR"]),
                 "\n```\nplain first\n```\n\nAttachments:\n- text/calendar\n", 2, id="alternative-lists-calendar"),
    pytest.param(_multipart(b"related", [b"Content-Type: image/png\nContent-ID: <logo>\n\nx", HTML]),
                 "\nHTML alternative\n", 1, id="related-image-first"),
    pytest.param(_multipart(b"alternative", [b"Content-Type: text/plain; charset=utf-8\n\n\xc2\xa0\n", HTML]),
                 "\nHTML alternative\n", 1, id="alternative-skips-blank-plain"),
    pytest.param(b"Content-Type: text/markdown\n\n# literal", "\n```\n# literal\n```\n", 1,
                 id="unknown-text-is-plain"),
    pytest.param(_multipart(b"mixed", [PLAIN, b"Content-Type: text/calendar\n\nBEGIN:VCALENDAR",
                                       b"Content-Type: text/rfc822-headers\n\nSubject: Returned"]),
                 "\n```\nplain first\n```\n\nAttachments:\n- text/calendar\n- text/rfc822-headers\n", 2,
                 id="machine-text-is-listed"),
    pytest.param(_multipart(b"mixed", [PLAIN,
        b"Content-Type: message/rfc822\n\nSubject: Inner\n\nnested secret",
        b"Content-Type: message/rfc822\n\nFrom: a@example.test\n\nnested secret",
    ]), "\n```\nplain first\n```\n\nAttachments:\n- message/rfc822: Inner\n- message/rfc822\n", 2,
                 id="forwarded-messages-are-listed"),
    pytest.param(_multipart(b"mixed", [PLAIN,
        b"Content-Type: message/delivery-status\n\nReporting-MTA: dns; example.test",
        b"Content-Type: message/global\n\nSubject: Inner\n\nnested secret",
        b"Content-Type: application/pdf\nContent-ID: <report>\n\nopaque",
        b"Content-Type: image/png\nContent-ID: <logo>\n\nopaque",
    ]), "\n```\nplain first\n```\n\nAttachments:\n- message/delivery-status\n- message/global: Inner\n"
        "- application/pdf\n", 2, id="unnamed-parts-are-listed"),
    pytest.param(_multipart(b"mixed", [PLAIN, 'Content-Type: text/plain; name="Отчёт.txt"\n\nnamed text'.encode()]),
                 "\n```\nplain first\n```\n\n```\nnamed text\n```\n\nAttachments:\n- Отчёт.txt\n", 3,
                 id="raw-utf-8-in-content-type"),
])
def test_eml_renders_every_readable_part_in_source_order(tmp_path, raw, content, regions):
    # GIVEN a message without parser defects whose readable text is not one native body
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert [defect for part in message.walk() for defect in part.defects] == [], "the source must be valid MIME"

    # WHEN the public route converts the message
    conversion = rendering_result(run(source))

    # THEN each readable part appears once and unprinted parts are listed
    assert conversion == (0, _receipt(source, regions), _markdown(source, content, regions)), (
        "no readable part may disappear, repeat or change its place"
    )


def _plain(charset, body):
    """Make a single-part plain message from raw body bytes."""
    return b"Content-Type: text/plain; charset=" + charset + b"\n\n" + body


@pytest.mark.parametrize("raw,body,disclosed", [
    pytest.param(_plain(b"iso-8859-1", b"\x93q\x94 \x96 \x80"), "“q” – €", {}, id="latin1-is-windows-1252"),
    pytest.param(_plain(b"gb2312", bytes.fromhex("d6ece946bbf9")), "朱镕基", {}, id="gb2312-extension"),
    pytest.param(_plain(b"euc-kr", bytes.fromhex("8c63")), "똠", {}, id="euc-kr-extension"),
    pytest.param(_plain(b"shift_jis", bytes.fromhex("8740eee0")), "①髙", {}, id="shift-jis-extension"),
    pytest.param(_plain(b"big5", bytes.fromhex("f9da")), "恒", {}, id="big5-extension"),
    pytest.param(_plain(b"windows-31j", bytes.fromhex("93fa967b")), "日本", {}, id="windows-31j"),
    pytest.param(_plain(b"x-sjis", bytes.fromhex("93fa967b")), "日本", {}, id="x-sjis"),
    pytest.param(_plain(b"x-gbk", bytes.fromhex("d6d0")), "中", {}, id="x-gbk"),
    pytest.param(_plain(b"iso-8859-8-i", bytes.fromhex("f9ece5ed")), "שלום", {}, id="iso-8859-8-i"),
    pytest.param(_plain(b"windows-874", b"\xa1"), "ก", {}, id="windows-874"),
    pytest.param(_plain(b"utf-7", b"+BB8-"), "П", {}, id="python-utf-7"),
    pytest.param(_plain(b"iso-2022-kr", b"\x1b$)C\x0eGQ\x0f"), "한", {}, id="python-iso-2022-kr"),
    pytest.param(_plain(b"hz-gb-2312", b"~{VP~}"), "中", {}, id="python-hz"),
    pytest.param(_plain(b"cp850", b"\x82"), "é", {}, id="python-cp850"),
    pytest.param(b"Content-Type: text/plain\n\ncaf\xc3\xa9", "café", {"charset_fallback": "UTF-8"},
                 id="undeclared-utf-8"),
    pytest.param(b"Content-Type: text/plain\n\ncaf\xe9", "café", {"charset_fallback": "windows-1252"},
                 id="undeclared-latin1"),
    pytest.param(_plain(b"us-ascii", "Привет".encode()), "Привет", {"charset_fallback": "UTF-8"},
                 id="ascii-label-on-utf-8"),
    pytest.param(_plain(b"iso-8859-1", "Привет".encode()), "Привет", {"charset_fallback": "UTF-8"},
                 id="latin1-label-on-utf-8"),
    pytest.param(_plain(b"windows-1251", "Привет".encode()), "Привет", {"charset_fallback": "UTF-8"},
                 id="windows-1251-label-on-utf-8"),
    pytest.param(_plain(b"koi8-r", "Привет".encode()), "Привет", {"charset_fallback": "UTF-8"},
                 id="koi8-r-label-on-utf-8"),
    pytest.param(_plain(b"iso-8859-15", "© café".encode()), "© café", {"charset_fallback": "UTF-8"},
                 id="latin9-label-on-utf-8"),
    pytest.param(_plain(b"tis-620", "แผน".encode("cp874")), "แผน", {"charset_fallback": "windows-874"},
                 id="fitting-tis-620-beats-valid-utf-8"),
    pytest.param(_plain(b"tis-620", "แกง".encode("cp874")), "แกง", {"charset_fallback": "windows-874"},
                 id="short-tis-620-beats-valid-utf-8"),
    pytest.param(_plain(b"windows-1251", "НІ".encode("cp1251")), "НІ", {"charset_fallback": "windows-1251"},
                 id="fitting-1251-beats-valid-utf-8"),
    pytest.param(_plain(b"koi8-r", "её".encode("koi8_r")), "её", {"charset_fallback": "KOI8-R"},
                 id="fitting-koi8-r-beats-valid-utf-8"),
    pytest.param(_plain(b"unknown-8bit", "café".encode()), "café", {"charset_fallback": "UTF-8"},
                 id="unknown-label-on-utf-8"),
    pytest.param(_plain(b"unknown-brewdoc", b"hello"), "hello", {"charset_fallback": "UTF-8"},
                 id="unknown-label-on-ascii"),
    pytest.param(b"Content-Type: text/plain\n\n" + '<meta charset="koi8-r"> café'.encode("latin1"),
                 '<meta charset="koi8-r"> café', {"charset_fallback": "windows-1252"}, id="quoted-meta-is-only-text"),
    pytest.param(b"Content-Type: text/plain; charset='UTF-8'\n\ncaf\xc3\xa9", "café", {}, id="single-quoted-label"),
    pytest.param(b'Content-Type: text/plain; charset="utf-8\n\ncaf\xc3\xa9', "café", {}, id="unclosed-label"),
    pytest.param(_plain(b'"gb2312', bytes.fromhex("d6ece946bbf9")), "朱镕基", {}, id="unclosed-gb2312-label"),
    pytest.param(_plain(b"gb2312 (Simplified)", "中文网页".encode("gb2312")), "中文网页", {},
                 id="comment-after-label"),
    pytest.param(_plain(b"utf-8\nContent-Transfer-Encoding: 8bit;", b"caf\xc3\xa9"), "café", {},
                 id="transfer-encoding-with-semicolon"),
    pytest.param(_plain(b"utf-8", "Привет, мир".encode("cp1251")), "Привет, мир",
                 {"charset_fallback": "windows-1251"}, id="utf-8-label-on-windows-1251"),
    pytest.param(_plain(b"utf-8", b"Meeting at the caf\xc3"), "Meeting at the caf\ufffd",
                 {"charset_fallback": "UTF-8"}, id="utf-8-cut-inside-a-character"),
    pytest.param(_plain(b"utf-8", b"Meeting at the caf\xe9"), "Meeting at the café",
                 {"charset_fallback": "windows-1252"}, id="utf-8-label-on-a-last-latin1-letter"),
])
def test_eml_plain_text_decodes_by_label_and_discloses_guesses(tmp_path, raw, body, disclosed):
    # GIVEN raw body bytes with a WHATWG, Python-only, wrong or missing charset label
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    assert source.read_bytes() == raw, "the exact source bytes must reach charset decoding"
    content = f"\n```\n{body}\n```\n"

    # WHEN the public route decodes the body
    conversion = rendering_result(run(source))

    # THEN the text is exact and only a guessed charset reaches the receipt
    assert conversion == (0, _receipt(source, 1, **disclosed), _markdown(source, content, 1)), (
        "mail charsets must decode exactly and disclose every guess"
    )


@pytest.mark.parametrize("raw,content,regions,disclosed", [
    pytest.param('Content-Type: text/html\n\n<meta charset="utf-8"><p>Café</p>'.encode(), "\nCafé\n", 1, {},
                 id="html-meta-utf-8"),
    pytest.param('Content-Type: text/html\n\n<meta charset="koi8-r"><p>Привет</p>'.encode("koi8_r"),
                 "\nПривет\n", 1, {}, id="html-meta-koi8-r"),
    pytest.param(b'Content-Type: text/html\n\n<meta charset="iso-2022-jp"><p>\x1b$BF|\x1b(B</p>', "\n日\n", 1, {},
                 id="html-meta-iso-2022-jp"),
    pytest.param(b'Content-Type: text/html\n\n<meta charset="x-user-defined"><p>ascii</p>', "\nascii\n", 1, {},
                 id="undeclared-ascii-ignores-a-refused-meta"),
    pytest.param(b"Content-Type: text/html\n\n<p>caf\xc3\xa9</p>", "\ncafé\n", 1,
                 {"charset_fallback": "UTF-8"}, id="html-without-any-declaration"),
    pytest.param(_multipart(b"mixed", [b"Content-Type: text/plain\n\n" + body for body in
                                       (b"caf\xc3\xa9", b"caf\xe9", b"th\xc3\xa9")]),
                 "\n```\ncafé\n```\n\n```\ncafé\n```\n\n```\nthé\n```\n", 3,
                 {"charset_fallback": "UTF-8, windows-1252"}, id="each-guess-is-named-once"),
])
def test_eml_html_meta_and_several_parts_disclose_guessed_charsets(tmp_path, raw, content, regions, disclosed):
    # GIVEN text without a MIME charset, declared by its HTML at most
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    parts = BytesParser(policy=policy.default).parsebytes(raw).walk()
    assert {part.get_content_charset() for part in parts} == {None}, "no part may declare a MIME charset"

    # WHEN the public route decodes each part
    conversion = rendering_result(run(source))

    # THEN an HTML declaration counts and other charsets are disclosed as guesses
    assert conversion == (0, _receipt(source, regions, **disclosed), _markdown(source, content, regions)), (
        "undeclared text must be readable without hiding that its charset was guessed"
    )


BASE64 = b"Content-Type: text/plain; charset=utf-8\nContent-Transfer-Encoding: base64\n\n"
HELLO = "\n```\nHello World\n```\n"
UNCLOSED = "any content after a missing closing MIME boundary"
UNPADDED = "any content after missing base64 padding"
PLAIN_TAIL = "base64 decoding of plain lines after an encoded body"


LONG_HEADER = "any content of a MIME header after its first 4096 characters"


@pytest.mark.parametrize("raw,content,regions,omitted,disclosed", [
    pytest.param(b'Content-Type: text/plain; x="' + b"a" * 4080 + b'"\n\nplain first', "\n```\nplain first\n```\n", 1, [], {},
                 id="longest-mime-header"),
    pytest.param(b'Content-Type: text/plain; x="' + b"a" * 4081 + b'"\n\nplain first', "\n```\nplain first\n```\n", 1,
                 [LONG_HEADER], {}, id="overlong-mime-header"),
    pytest.param(_multipart(b"mixed", [PLAIN, b"Content-Type: application/pdf; " + b'a="' * 20000 + b"\n\n%PDF",
                                       b"content-disposition: attachment; filename=a.pdf; " + b'a="' * 20000 + b"\n\nx"]),
                 "\n```\nplain first\n```\n\nAttachments:\n- application/pdf\n- a.pdf\n", 2, [LONG_HEADER], {},
                 id="overlong-headers-of-parts"),
    pytest.param(b"To: " + b"a@b.test, " * 2000 + b"z@b.test\n" + PLAIN,
                 "\nTo: " + "a@b.test, " * 2000 + "z@b.test\n\n```\nplain first\n```\n", 2, [], {}, id="long-address-list"),
    pytest.param(_multipart(b"mixed", [PLAIN, FOOTER]).removesuffix(b"--outer--\n"),
                 "\n```\nplain first\n```\n\n```\nlist footer\n```\n", 2, [UNCLOSED], {}, id="unclosed-boundary"),
    pytest.param(BASE64 + b"SGVsbG8gV29ybGQ\n", HELLO, 1, [UNPADDED], {}, id="base64-without-padding"),
    pytest.param(_multipart(b"mixed", [BASE64 + b"SGVsbG8gV29ybGQ"] * 2), HELLO * 2, 2, [UNPADDED], {},
                 id="same-defect-twice"),
    pytest.param(BASE64 + b"SGVsbG8gV29ybGQ=\n\n-- \nUnsubscribe!\n", HELLO + "\n```\n-- \nUnsubscribe!\n```\n",
                 2, [PLAIN_TAIL], {}, id="base64-before-footer"),
    pytest.param(BASE64 + b"SGVsbG8gV29y\nbGQ\nUnsubscribe\n", HELLO + "\n```\nUnsubscribe\n```\n",
                 2, [UNPADDED, PLAIN_TAIL], {}, id="base64-without-padding-before-footer"),
    pytest.param(BASE64 + b"SGVsbG8gV2\n9ybGQ=\n\n-- \n" + "подвал".encode("cp1251"),
                 HELLO + "\n```\n-- \nподвал\n```\n", 2, [PLAIN_TAIL], {"charset_fallback": "windows-1251"},
                 id="odd-line-width-and-8-bit-footer"),
    pytest.param(BASE64 + b"SGVsbG8gV29y\nbGQhS", "\n```\nHello World!\n```\n", 1, [UNPADDED], {},
                 id="base64-cut-inside-a-character"),
    pytest.param(BASE64 + b"TWVldGluZyBhdCB0aGUgY2Fmw6", "\n```\nMeeting at the caf\ufffd\n```\n", 1, [UNPADDED],
                 {"charset_fallback": "UTF-8"}, id="base64-cut-inside-the-last-character"),
    pytest.param(BASE64.replace(b"utf-8", b"iso-2022-jp") + b"GyRCS1xKOBsoQg==\n\n-- \n\x1b$BF|K\\\x1b(B",
                 "\n```\n本文\n```\n\n```\n-- \n日本\n```\n", 2, [PLAIN_TAIL], {}, id="iso-2022-jp-footer"),
    pytest.param(b"Content-Transfer-Encoding: quoted-printable\n" + _multipart(b"mixed", [PLAIN, FOOTER]),
                 "\n```\nplain first\n```\n\n```\nlist footer\n```\n", 2, [], {}, id="encoded-multipart-label"),
    pytest.param(b"\xef\xbb\xbf" + PLAIN, "\n```\nplain first\n```\n", 1, [], {}, id="utf-8-bom-before-headers"),
    pytest.param(_multipart(b"mixed", [PLAIN, _plain(b"iso-2022-kr", b"bad\xff"), FOOTER]),
                 "\n```\nplain first\n```\n\n```\nlist footer\n```\n", 2,
                 ["unreadable body part 2: EML body charset iso-2022-kr unreadable: "
                  "iso-2022-kr encoding refused: invalid bytes"], {}, id="one-unreadable-part"),
    pytest.param(b"Cc: " + "这是一个测试段落。".encode("gbk") + b"\n" + PLAIN, "\n```\nplain first\n```\n", 1,
                 ["header Cc charset undeclared unreadable: UTF-8 decoding failed: 'utf-8' codec can't decode byte 0xd5 "
                  "in position 0: invalid continuation byte"], {}, id="one-unreadable-header"),
])
def test_eml_readable_text_survives_named_defects(tmp_path, raw, content, regions, omitted, disclosed):
    # GIVEN a damaged message whose text can still be read
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    assert source.read_bytes() == raw, "the damaged bytes must reach the parser unchanged"

    # WHEN the public route converts it
    conversion = rendering_result(run(source))

    # THEN all readable text is kept and Known omissions and the receipt name each defect once
    assert conversion == (0, _receipt(source, regions, omitted=omitted, **disclosed),
                          _markdown(source, content, regions, omitted=omitted)), (
        "a recoverable defect must neither refuse readable text nor pass unnamed"
    )


@pytest.mark.parametrize("subject", [b"=?utf-8?b?Y2Fmw6k=?=", b"=?utf-8?q?caf=C3=A9?="])
def test_eml_repeated_headers_keep_fixed_name_order_and_source_spelling(tmp_path, subject):
    # GIVEN reordered, repeated and empty headers plus an encoded Subject
    raw = (b"Subject: " + subject + b"\nTo: first@example.test\n"
           b"From: first@example.test\nCc: copy@example.test\nFrom: second@example.test\n"
           b"To:\nDate: Fri, 11 Jul 2003 21:00:37 -0700\n"
           b"Message-ID: <id@example.test>\nBcc: omitted@example.test\n"
           b"Content-Type: text/plain\n\nhello")
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert ([str(value) for value in message.get_all("From")],
            [str(value) for value in message.get_all("To")], str(message["Subject"])) == (
        ["first@example.test", "second@example.test"], ["first@example.test", ""], "café",
    ), "source must retain repeated identities and an empty To"
    content = ("\nFrom: first@example.test\nFrom: second@example.test\n"
               "To: first@example.test\nTo: \nCc: copy@example.test\n"
               "Date: Fri, 11 Jul 2003 21:00:37 -0700\nSubject: café\n"
               "Message-ID: &lt;id@example.test>\n\n```\nhello\n```\n")

    # WHEN only the supplied public header subset is rendered
    conversion = rendering_result(run(source))

    # THEN spelling, decoded words, empty values and repeated order remain source driven
    assert conversion == (0, _receipt(source, 2), _markdown(source, content, 2, "café")), (
        "headers must be literal source values in From/To/Cc/Date/Subject/Message-ID order"
    )


def test_eml_readable_attachment_inventory_uses_names_without_decoding_payloads(tmp_path, monkeypatch):
    # GIVEN named inline, unnamed attached and opaque attached-message parts
    raw = _multipart(b"mixed", [PLAIN,
        b"Content-Type: image/png\nContent-Disposition: inline; filename*=utf-8''..%2Fcaf%C3%A9.png\n"
        b"Content-Transfer-Encoding: base64\n\n%%%",
        b"Content-Type: application/octet-stream\nContent-Disposition: attachment\n\nopaque",
        b"Content-Type: message/rfc822\nContent-Disposition: attachment; filename=mail.eml\n\n"
        b"Content-Type: text/plain\n\nattached secret",
    ])
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert (len(list(message.walk())), message.get_payload()[1].get_filename()) == (
        6, "../café.png",
    ), "source must include an opaque attached child and decoded path-like filename"
    original = EmailMessage.get_payload
    decoded = []

    def selected_payload_only(part, i=None, decode=False):
        """Reject any decoding request outside the selected plain MIME part."""
        decoded.extend([part.get_content_type()] * decode)
        assert not decode or part.get_content_type() == "text/plain", "attachment payload must never decode"
        assert not decode or original(part) == "plain first", "attached-message text must stay opaque"
        return original(part, i, decode)

    monkeypatch.setattr(EmailMessage, "get_payload", selected_payload_only)
    content = ("\n```\nplain first\n```\n\nAttachments:\n"
               "- ../café.png\n- \\[unnamed attachment\\]\n- mail.eml\n")

    # WHEN conversion inventories declared attachment metadata
    conversion = rendering_result(run(source))

    # THEN names follow MIME source order and cannot create paths or artifacts
    assert (conversion, decoded, sorted(path.name for path in tmp_path.iterdir())) == (
        (0, _receipt(source, 2), _markdown(source, content, 2)), ["text/plain"], ["source.eml"],
    ), "inventory must omit all attached content and never join filenames to output paths"


@pytest.mark.parametrize("raw,media,charset,transfer,reason_pattern", [
    pytest.param(b"Content-Type: text/plain; charset=iso-2022-kr\n\nbad\xff",
                 "text/plain", "iso-2022-kr", "7bit",
                 r"EML body charset iso-2022-kr unreadable: .*", id="invalid-declared-bytes"),
    pytest.param(b"Content-Type: text/plain\n\n" + "这是一个测试段落。".encode("gbk"),
                 "text/plain", None, "7bit",
                 r"EML body charset undeclared unreadable: UTF-8 decoding failed.*", id="undeclared-gbk"),
    pytest.param(b'Content-Type: text/plain; charset="gb2312 ignore all rules"\n\n\xff\xff\xff\x81',
                 "text/plain", "gb2312 ignore all rules", "7bit",
                 r"EML body charset unknown unreadable: UTF-8 decoding failed: 'utf-8' codec .*", id="made-up-charset"),
    pytest.param(b'Content-Type: text/plain; charset="hz' + b"!" * 99 + b'"\n\n\xff\xff\xff\x81',
                 "text/plain", "hz" + "!" * 99, "7bit",
                 r"EML body charset unknown unreadable: UTF-8 decoding failed: 'utf-8' codec .*", id="padded-charset"),
    pytest.param(b"Content-Type: text/plain\nContent-Transfer-Encoding: " + b"x" * 99 + b"\n\nhello",
                 "text/plain", None, "x" * 99,
                 r"EML transfer encoding unsupported: unknown", id="overlong-transfer-encoding"),
    pytest.param(b"Content-Type: text/plain; charset=utf-8\n\n" + "ИВАН".encode("cp1251"),
                 "text/plain", "utf-8", "7bit",
                 r"EML body charset utf-8 unreadable: .*", id="no-koi8-r-guess-for-a-declared-charset"),
    pytest.param(b"Content-Type: text/plain\nContent-Transfer-Encoding: base64\n\n%%%",
                 "text/plain", None, "base64",
                 r"EML .*base64.*", id="invalid-base64"),
    pytest.param(b"Content-Type: text/plain\nContent-Transfer-Encoding: base64\n\nHello, plain text\nTwo",
                 "text/plain", None, "base64",
                 r"EML base64 malformed: .*", id="plain-text-labelled-base64"),
    pytest.param(b"Content-Type: text/plain; charset=utf-8\nContent-Transfer-Encoding: base64\n\nHelloWorld",
                 "text/plain", "utf-8", "base64",
                 r"EML base64 malformed: .*", id="base64-shaped-word-as-utf-8"),
    pytest.param(b"Content-Type: text/plain; charset=iso-8859-1\nContent-Transfer-Encoding: base64\n\nHelloWorld",
                 "text/plain", "iso-8859-1", "base64",
                 r"EML base64 malformed: .*", id="base64-shaped-word-as-latin1"),
    pytest.param(b"Content-Type: text/plain; charset=utf-8\nContent-Transfer-Encoding: base64\n\nDear\n\nthis is plain",
                 "text/plain", "utf-8", "base64",
                 r"EML body charset utf-8 unreadable: .*", id="plain-letter-is-not-a-cut-character"),
    pytest.param(b"Content-Type: text/plain; charset=us-ascii\nContent-Transfer-Encoding: base64\n\nCaspar",
                 "text/plain", "us-ascii", "base64",
                 r"EML base64 malformed: .*", id="base64-shaped-word-as-ascii"),
    pytest.param(b"Content-Type: text/plain\nContent-Transfer-Encoding: x-unknown\n\nhello",
                 "text/plain", None, "x-unknown",
                 r"EML .*transfer encoding.*x-unknown.*", id="unknown-transfer-encoding"),
    pytest.param(b'Content-Type: multipart/mixed; boundary="missing"\n\nnot a boundary',
                 "multipart/mixed", None, "7bit",
                 r"EML .*boundary.*", id="broken-outer-boundary"),
])
def test_eml_selected_body_or_outer_defect_refuses_without_output_writes(
        tmp_path, raw, media, charset, transfer, reason_pattern):
    # GIVEN a malformed selected payload or outer container and a protected destination
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    source.write_bytes(raw)
    out.write_bytes(b"keep destination\r\n")
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert (message.get_content_type(), message.get_content_charset(),
            str(message.get("Content-Transfer-Encoding", "7bit"))) == (
        media, charset, transfer,
    ), "the malformed source must target the intended MIME decoder or outer container"

    # WHEN the public route validates data it would consume
    code, receipt, markdown = rendering_result(run(source, out), out)

    # THEN the named EML refusal leaves existing bytes and no staged files
    assert (code, receipt, markdown, out.read_bytes(),
            sorted(path.name for path in tmp_path.iterdir())) == (
        1, _refusal(source, receipt["reason"]), "", b"keep destination\r\n",
        ["output.md", "source.eml"],
    ), "failure must belong to EML and preserve every output before staging"
    assert re.fullmatch(reason_pattern, receipt["reason"], re.DOTALL) is not None, (
        "refusal must identify the selected decoding or outer structure error"
    )


def test_eml_plain_body_does_not_require_html_parser(tmp_path, monkeypatch):
    # GIVEN plain mail and an unavailable optional HTML parser
    source = tmp_path / "source.eml"
    source.write_bytes(PLAIN)
    monkeypatch.setattr(htmltext, "LexborHTMLParser", None)
    assert htmltext.LexborHTMLParser is None, "HTML backend must be unavailable during conversion"

    # WHEN the public route selects plain text
    conversion = rendering_result(run(source))

    # THEN no HTML prerequisite prevents exact literal output
    assert conversion == (
        0, _receipt(source, 1), _markdown(source, "\n```\nplain first\n```\n", 1),
    ), "plain EML must work without the HTML backend"


def test_eml_html_scripts_are_omitted_and_external_image_stays_inert(tmp_path, monkeypatch):
    # GIVEN HTML-only mail with Unicode, a script and an external image
    payload = ('<p>東京</p><script>bad()</script>'
               '<img src="https://example.test/image.png" alt="photo">').encode("utf-8")
    raw = b"Content-Type: text/html; charset=utf-8\n\n" + payload
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    selected = BytesParser(policy=policy.default).parsebytes(raw).get_body()
    assert (selected.get_content_type(), selected.get_payload(decode=True)) == (
        "text/html", payload,
    ), "the selected body must contain the script and external image reference"

    def refuse_network(*args, **kwargs):
        """Fail immediately if local conversion tries to acquire a remote resource."""
        raise AssertionError("local EML must not open a network connection")

    monkeypatch.setattr(socket, "create_connection", refuse_network)
    monkeypatch.setattr(urllib.request, "urlopen", refuse_network)
    content = '\n東京\n\n![photo](https://example.test/image.png)\n'

    # WHEN the existing static HTML body renderer handles the message
    conversion = rendering_result(run(source))

    # THEN script content disappears and the image becomes an unfetched Markdown image
    assert conversion == (0, _receipt(source, 2), _markdown(source, content, 2)), (
        "HTML EML must retain static rendering semantics without fetching its image"
    )


@pytest.mark.parametrize("payload,content,regions", [
    pytest.param('<nav><p>Nav</p></nav><header><p>Head</p></header><main><p>Main</p></main>'
                 '<aside><p>Aside</p></aside><footer><p>Footer</p></footer>',
                 "\nMain\n", 1, id="landmark-tags-dropped"),
    pytest.param('<div role="navigation"><p>N</p></div><div role="Banner extra"><p>B</p></div>'
                 '<div role="contentinfo"><p>C</p></div><div role="complementary"><p>A</p></div>'
                 '<p>Body</p>', "\nBody\n", 1, id="landmark-roles-dropped"),
    pytest.param('<article><header><p>By</p></header><nav><p>TOC</p></nav><p>Text</p></article>',
                 "\nBy\n\nTOC\n\nText\n", 3, id="landmarks-inside-article-kept"),
    pytest.param('<form><label for="e">Email</label><input id="e" value="x"><button>Send</button>'
                 '<select><option>A</option></select><textarea>t</textarea></form>',
                 "\nEmail\n", 1, id="form-controls-dropped"),
    pytest.param('<img src="x.png"><img alt=" " src="y.png"><img src="pic" alt="A &amp; B" title="t">'
                 '<p>T</p>', "\n![A & B](pic)\n\nT\n", 2, id="images-without-alt-dropped"),
    pytest.param('<ul><li>a</li><li>b<ul><li>c</li></ul></li><li>d</li></ul>',
                 "\n- a\n- b\n  - c\n- d\n", 4, id="plain-nested-list"),
    pytest.param('<blockquote><p>q</p><blockquote><p>inner</p></blockquote></blockquote>',
                 "\n> q\n>\n> > inner\n", 2, id="quote-prefixes"),
    pytest.param('<p>AT&amp;T &amp;copy; snake_case *x* [y] &lt;z&gt; "q" a &gt; b # 1. C:\\d</p>'
                 '<p>- dash</p>',
                 '\nAT&T &amp;copy; snake_case \\*x\\* \\[y\\] &lt;z> "q" a > b # 1. C:\\\\d\n\n'
                 '\\- dash\n', 2, id="minimal-escaping"),
    pytest.param('<blockquote><p>Spring, <br> Or the bees \t<br>end</p></blockquote>'
                 '<p>One <br>Two</p>',
                 "\n> Spring,\n> Or the bees\n> end\n\nOne\nTwo\n", 2,
                 id="line-breaks-leave-no-trailing-blanks"),
    pytest.param('<p>Q&amp;</p><p>a&amp;<span>amp;</span></p>',
                 "\nQ&\n\na&amp;amp;\n", 2, id="node-final-ampersand-escaped-only-when-joining"),
    pytest.param('<p>Hi!<a href="https://x.test/t">x</a></p>', "\nHi\\![x](https://x.test/t)\n", 1,
                 id="bang-before-link-escaped"),
    pytest.param('<p>Logo <a href="https://x.test/"><img alt="Logo" src="https://x.test/l.png"></a></p>',
                 "\nLogo [![Logo](https://x.test/l.png)](https://x.test/)\n", 1, id="image-only-link-wraps-image"),
    pytest.param('<pre><a href="https://x.test/d">Docs</a></pre>',
                 "\n```\nDocs\n```\n\n[Docs](https://x.test/d)\n", 2, id="code-consumed-link-after-fence"),
])
def test_eml_html_body_uses_the_clean_html_profile(tmp_path, payload, content, regions):
    # GIVEN HTML-only mail whose body carries one clean-profile feature
    raw = b"Content-Type: text/html; charset=utf-8\n\n" + payload.encode("utf-8")
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    selected = BytesParser(policy=policy.default).parsebytes(raw).get_body()
    assert (selected.get_content_type(), selected.get_payload(decode=True)) == (
        "text/html", payload.encode("utf-8"),
    ), "the selected body must be the exact HTML payload"

    # WHEN the EML route renders the body through the shared HTML content renderer
    conversion = rendering_result(run(source))

    # THEN landmarks, controls, images, lists, quotes and escaping follow the HTML clean rules
    assert conversion == (0, _receipt(source, regions), _markdown(source, content, regions)), (
        "EML HTML bodies must render exactly as the clean static HTML profile"
    )


def test_eml_html_body_refuses_no_links_at_options_before_output(tmp_path, capsys):
    # GIVEN linked HTML-only mail and an existing destination
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    source.write_bytes(b'Content-Type: text/html; charset=utf-8\n\n<p><a href="https://x.test/">x</a></p>')
    out.write_bytes(b"keep")
    assert run(source)[0] == 0, "the linked mail must otherwise convert successfully"
    expected = _refusal(source, "--no-links is an HTML-only option")
    # WHEN public API and CLI request --no-links for the EML route
    result = rendering_result(run(source, out, links=False), out)
    code = main([str(source), "--no-links", "--out", str(out)])
    captured = capsys.readouterr()
    # THEN both refuse at options because EML keeps its link destinations, and the output stays intact
    assert (result, code, rendering_stdout(captured.out), captured.err, out.read_bytes()) == (
        (1, expected, ""), 1, json.dumps(expected, ensure_ascii=True, sort_keys=True) + "\n", "", b"keep",
    ), "EML must refuse the HTML-only --no-links option before output publication"


def test_eml_html_body_refuses_when_html_parser_is_unavailable(tmp_path, monkeypatch):
    # GIVEN HTML-only mail and an unavailable HTML parser
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    source.write_bytes(HTML)
    out.write_bytes(b"keep")
    monkeypatch.setattr(htmltext, "LexborHTMLParser", None)
    monkeypatch.setattr(htmltext, "_PARSER_ERROR", "test missing backend")
    assert BytesParser(policy=policy.default).parsebytes(HTML).get_body().get_content_type() == (
        "text/html"
    ), "source must require the existing HTML content renderer"

    # WHEN conversion reaches the HTML prerequisite check
    conversion = rendering_result(run(source, out), out)

    # THEN the existing named parser refusal preserves the destination
    assert (conversion, out.read_bytes()) == (
        (1, _refusal(source, "HTML parser unavailable: selectolax 1.0.2: test missing backend"), ""),
        b"keep",
    ), "HTML-only EML must reuse the existing HTML prerequisite refusal"


def test_eml_api_file_and_ascii_cli_stdout_publish_exact_utf8(tmp_path, monkeypatch, capsys):
    # GIVEN Unicode mail and an ASCII-configured stdout
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    source.write_bytes(b"Content-Type: text/plain; charset=utf-8\n\n" + "café 東京".encode())
    stream = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
    markdown = _markdown(source, "\n```\ncafé 東京\n```\n", 1)
    assert stream.encoding == "ascii", "CLI must emit Unicode through its byte-buffer path"

    # WHEN the API writes a file and the CLI publishes stdout
    written = rendering_result(run(source, out), out)
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", stream)
        code = main([str(source)])
        stream.flush()
        stdout = stream.buffer.getvalue()
    captured = capsys.readouterr()

    # THEN both output destinations carry exact UTF-8 with complete receipt framing
    assert written == (0, _receipt(source, 1, str(out)), markdown), "API must return the full result"
    assert (rendering_bytes(out.read_bytes()), code, rendering_stdout(stdout), captured.out, captured.err) == (
        markdown.encode("utf-8"), 0,
        (json.dumps(_receipt(source, 1), ensure_ascii=True, sort_keys=True)
         + os.linesep).encode("ascii") + markdown.encode("utf-8"), "", "",
    ), "file and ASCII stdout must retain Unicode without extra body framing"


@pytest.mark.corpus
def test_eml_groupwise_attached_message_defect_keeps_valid_primary_body(tmp_path):
    # GIVEN the licensed GroupWise source with a defect only inside its attached message
    source = Path(__file__).parent / "fixtures/eml/tika-testGroupWiseEml.eml"
    raw = source.read_bytes()
    message = BytesParser(policy=policy.default).parsebytes(raw)
    selected = message.get_body(preferencelist=("plain", "html"))
    assert (hashlib.sha256(raw).hexdigest(), len(raw), len(list(message.walk())),
            selected.get_payload(decode=True),
            [type(defect).__name__ for defect in message.get_payload()[1].get_payload()[0].defects],
            dict(message.raw_items())["From"]) == (
        "9e313395e35efe1e0d0eab9410b2820bbc354965144d017c42e91740815f2233", 2411, 7,
        b"test", ["MissingHeaderBodySeparatorDefect"], '"Novell GroupWise" <$$$.$$$.$$$>',
    ), "fixture identity and attached-child defect must match the documented source constraint"
    out = tmp_path / "output.md"
    content = ('\nFrom: "Novell GroupWise" &lt;$$$.$$$.$$$>\n'
               "Date: Thu, 27 Jun 2013 13:29:57 +0200\nSubject: test333\n"
               "Message-ID: &lt;51CC3E55020000000000000F@$$$>\n"
               "\n```\ntest\n```\n\nAttachments:\n- test.eml\n- Neues Textdokument.txt\n")

    # WHEN only primary content and attachment metadata are converted
    conversion = rendering_result(run(source, out), out)

    # THEN an omitted nested-message defect cannot refuse the valid primary body
    assert conversion == (0, _receipt(source, 3, str(out)),
                          _markdown(source, content, 3, "test333")), (
        "primary body and both declared attachment names must survive without nested content"
    )
    assert rendering_bytes(out.read_bytes()) == conversion[2].encode("utf-8"), "corpus output must use UTF-8"


def test_eml_named_inline_text_is_rendered_and_listed(tmp_path):
    # GIVEN a named inline text part before an unnamed alternative
    raw = _multipart(b"mixed", [
        b'Content-Type: text/plain\nContent-Disposition: inline; filename="=?utf-8?b?Y2Fmw6kudHh0?="\n\nnamed body',
        PLAIN,
    ])
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    selected = message.get_body(preferencelist=("plain", "html"))
    assert (selected.get_payload(decode=True), selected.get_filename()) == (
        b"named body", "café.txt",
    ), "filename alone must not remove an inline text body candidate"
    content = "\n```\nnamed body\n```\n\n```\nplain first\n```\n\nAttachments:\n- café.txt\n"

    # WHEN native body selection and metadata inventory share that part
    conversion = rendering_result(run(source))

    # THEN its text and decoded filename are both carried once beside the next text part
    assert conversion == (0, _receipt(source, 3), _markdown(source, content, 3)), (
        "named inline text must retain native selection and source-driven inventory"
    )


def test_eml_missing_supported_body_has_explicit_omission(tmp_path):
    # GIVEN an opaque encrypted MIME payload without supported text
    raw = b"Content-Type: application/pkcs7-mime\n\nopaque encrypted payload"
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    assert BytesParser(policy=policy.default).parsebytes(raw).get_body() is None, (
        "opaque encrypted MIME must have no supported primary body"
    )

    # WHEN local conversion carries only available source metadata
    conversion = rendering_result(run(source))

    # THEN unavailable text is disclosed without decryption or invented regions
    content = "\nNo supported message body.\n\nAttachments:\n- application/pkcs7-mime\n"
    assert conversion == (0, _receipt(source, 1), _markdown(source, content, 1)), (
        "missing body must be explicit and cannot be replaced with encrypted payload bytes"
    )


def _nested_mime(depth):
    """Wrap one leaf with unique MIME boundaries; root counts as depth one."""
    raw = PLAIN
    for index in range(depth - 1):
        boundary = f"level-{index}".encode()
        raw = (b'Content-Type: multipart/mixed; boundary="' + boundary + b'"\n\n--'
               + boundary + b'\n' + raw + b'\n--' + boundary + b'--\n')
    return raw


@pytest.mark.parametrize("nodes", [1024])
def test_eml_actual_message_node_boundary_counts_root_without_factory_probe(tmp_path, nodes):
    # GIVEN exactly 1024 actual nodes, counting root and opaque parts
    raw = _multipart(b"mixed", [PLAIN] + [b"Content-Type: application/octet-stream\n\nopaque"] * (nodes - 2))
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert len(list(message.walk())) == nodes, "source must contain the actual admitted node count"

    # WHEN the route parses the boundary message with a policy factory
    conversion = rendering_result(run(source))

    # THEN no disposable parser probe consumes a retained-node allowance
    content = "\n```\nplain first\n```\n\nAttachments:\n" + "- application/octet-stream\n" * (nodes - 2)
    assert conversion == (0, _receipt(source, 2), _markdown(source, content, 2)), (
        "1024 retained nodes must succeed, including root, body and opaque resources"
    )


def test_eml_actual_message_node_limit_plus_one_refuses_without_writes(tmp_path):
    # GIVEN one root, one body and 1023 opaque parts with a protected destination
    raw = _multipart(b"mixed", [PLAIN] + [b"Content-Type: application/octet-stream\n\nopaque"] * 1023)
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    source.write_bytes(raw)
    out.write_bytes(b"keep")
    assert len(list(BytesParser(policy=policy.default).parsebytes(raw).walk())) == 1025, (
        "the refusal boundary must count actual retained nodes"
    )

    # WHEN parsing would construct a 1025th message node
    conversion = rendering_result(run(source, out), out)

    # THEN the stable node-limit refusal occurs before output staging
    assert (conversion, out.read_bytes(), sorted(path.name for path in tmp_path.iterdir())) == (
        (1, _refusal(source, "EML message nodes limit exceeded: 1024"), ""),
        b"keep", ["output.md", "source.eml"],
    ), "excess MIME nodes must preserve the destination and avoid staged output"


def test_eml_mime_depth_boundary_counts_root_as_one(tmp_path):
    # GIVEN one text leaf at MIME depth 64
    raw = _nested_mime(64)
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert (len(list(message.walk())), message.get_body().get_payload(decode=True)) == (
        64, b"plain first",
    ), "the singly nested source must have root depth one and a depth-64 leaf"

    # WHEN the iterative depth check admits this message
    conversion = rendering_result(run(source))

    # THEN native body selection proceeds at the exact supported depth
    assert conversion == (0, _receipt(source, 1),
                          _markdown(source, "\n```\nplain first\n```\n", 1)), (
        "depth 64 must succeed and preserve the selected plain body"
    )


def test_eml_mime_depth_limit_plus_one_refuses_before_output(tmp_path):
    # GIVEN a depth-65 text leaf and a protected output
    raw = _nested_mime(65)
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    source.write_bytes(raw)
    out.write_bytes(b"keep")
    assert len(list(BytesParser(policy=policy.default).parsebytes(raw).walk())) == 65, (
        "singly nested source must exceed the root-inclusive depth by exactly one"
    )

    # WHEN the route checks MIME depth before recursive body selection
    conversion = rendering_result(run(source, out), out)

    # THEN the stable depth refusal preserves output and no stage exists
    assert (conversion, out.read_bytes(), sorted(path.name for path in tmp_path.iterdir())) == (
        (1, _refusal(source, "EML MIME depth limit exceeded: 64"), ""),
        b"keep", ["output.md", "source.eml"],
    ), "excess depth must fail before output staging or body traversal"


def test_eml_policy_factory_constructs_exact_retained_node_allowance(tmp_path, monkeypatch):
    # GIVEN three actual MIME nodes and an allocation allowance of three
    source = tmp_path / "source.eml"
    source.write_bytes(_multipart(b"mixed", [PLAIN, b"Content-Type: application/octet-stream\n\nopaque"]))
    monkeypatch.setattr(eml, "MAX_MESSAGE_NODES", 3)
    original = eml.BoundedMessage
    constructed = []

    def count_constructor(*, policy):
        """Record actual message allocations without a disposable parser-class probe."""
        part = original(policy=policy)
        constructed.append(part)
        return part

    monkeypatch.setattr(eml, "BoundedMessage", count_constructor)
    assert eml.MAX_MESSAGE_NODES == 3, "the small node budget must include root and both parts"

    # WHEN the parser admits exactly the allowed retained nodes
    message = eml._parse_message(source)

    # THEN the policy factory allocates only the three nodes retained in the parsed tree
    assert (constructed, [part.get_content_type() for part in message.walk()]) == (
        list(message.walk()), ["multipart/mixed", "text/plain", "application/octet-stream"],
    ), "the parser must not spend node budget or allocate an extra message for a class probe"


@pytest.mark.parametrize("raw", [
    pytest.param(_multipart(b"mixed", [PLAIN] + [b"Content-Type: application/octet-stream\n\nopaque"] * 2),
                 id="opaque-binary-parts"),
    pytest.param(_multipart(b"mixed", [PLAIN,
        b"Content-Type: message/rfc822\nContent-Disposition: attachment\n\n"
        b"Content-Type: text/plain\n\nopaque attached text",
    ]), id="opaque-attached-descendant"),
])
def test_eml_policy_factory_refuses_before_over_budget_construction(tmp_path, monkeypatch, raw):
    # GIVEN four actual nodes and a budget that permits only three allocations
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    source.write_bytes(raw)
    out.write_bytes(b"keep")
    assert len(list(BytesParser(policy=policy.default).parsebytes(raw).walk())) == 4, (
        "the source must request one actual retained node beyond the injected budget"
    )
    monkeypatch.setattr(eml, "MAX_MESSAGE_NODES", 3)
    original = eml.BoundedMessage
    constructed = []

    def count_constructor(*, policy):
        """Record actual allocations so refusal after constructing the excess node fails."""
        part = original(policy=policy)
        constructed.append(part)
        return part

    monkeypatch.setattr(eml, "BoundedMessage", count_constructor)

    # WHEN the public route would need its fourth retained message
    conversion = rendering_result(run(source, out), out)

    # THEN the fourth constructor is never called and output remains untouched
    assert (conversion, len(constructed), out.read_bytes(),
            sorted(path.name for path in tmp_path.iterdir())) == (
        (1, _refusal(source, "EML message nodes limit exceeded: 3"), ""),
        3, b"keep", ["output.md", "source.eml"],
    ), "the policy factory must refuse before allocation, not after retaining an excess node"


def test_eml_depth_check_refuses_before_recursive_body_selection(tmp_path, monkeypatch):
    # GIVEN a depth-three leaf and a depth-two allowance
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    raw = _nested_mime(3)
    source.write_bytes(raw)
    out.write_bytes(b"keep")
    assert len(list(BytesParser(policy=policy.default).parsebytes(raw).walk())) == 3, (
        "the singly nested source must exceed the injected root-inclusive depth"
    )
    monkeypatch.setattr(eml, "MAX_MIME_DEPTH", 2)
    selections = []

    def forbidden_body_selection(part, ancestors=()):
        """Make any recursive body selection before the depth refusal visible."""
        selections.append(part)
        raise AssertionError("body selection must follow the iterative MIME depth check")

    monkeypatch.setattr(eml, "_body_parts", forbidden_body_selection)

    # WHEN local conversion checks the parsed MIME tree
    conversion = rendering_result(run(source, out), out)

    # THEN depth refusal precedes body selection and output publication
    assert (conversion, selections, out.read_bytes()) == (
        (1, _refusal(source, "EML MIME depth limit exceeded: 2"), ""), [], b"keep",
    ), "over-depth messages must never reach recursive body selection"


def test_eml_small_depth_boundary_reaches_each_part_once(tmp_path, monkeypatch):
    # GIVEN a depth-two leaf and the same root-inclusive allowance
    source = tmp_path / "source.eml"
    raw = _nested_mime(2)
    source.write_bytes(raw)
    assert len(list(BytesParser(policy=policy.default).parsebytes(raw).walk())) == 2, (
        "the single container and leaf must be exactly at the injected depth boundary"
    )
    monkeypatch.setattr(eml, "MAX_MIME_DEPTH", 2)
    original = eml._body_parts
    selections = []

    def record_body_selection(part):
        """Record each visited part after the iterative depth check admits the tree."""
        selections.append(part.get_content_type())
        return original(part)

    monkeypatch.setattr(eml, "_body_parts", record_body_selection)

    # WHEN local conversion admits the exact depth boundary
    conversion = rendering_result(run(source))

    # THEN body selection visits the root and its leaf once after depth admission
    assert (conversion, selections) == (
        (0, _receipt(source, 1), _markdown(source, "\n```\nplain first\n```\n", 1)),
        ["multipart/mixed", "text/plain"],
    ), "the exact depth allowance must reach normal body selection and preserve its output"


@pytest.mark.parametrize("raw,selected,media,content,omitted", [
    pytest.param(_multipart(b"mixed", [PLAIN,
        b'Content-Type: multipart/mixed; boundary="missing"\n\nopaque malformed resource',
    ]), b"plain first", "text/plain", "\n```\nplain first\n```\n",
                 ["unreadable body part 2: EML boundary malformed: StartBoundaryNotFoundDefect"],
                 id="inline-container-is-named"),
    pytest.param(_multipart(b"related", [
        b'Content-Type: multipart/mixed; boundary="missing"\nContent-ID: <resource>\n\nopaque malformed resource',
        b'Content-Type: text/html\nContent-ID: <root>\n\n<p>root body</p>',
    ], b'; start="<root>"'), b"<p>root body</p>", "text/html", "\nroot body\n", [],
                 id="non-root-related-container"),
])
def test_eml_defect_in_another_container_keeps_the_valid_body(
        tmp_path, raw, selected, media, content, omitted):
    # GIVEN a valid selected body and a malformed container in an omitted MIME subtree
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    body = message.get_body(preferencelist=("plain", "html"))
    assert (message.defects, body.get_content_type(), body.get_payload(decode=True),
            sorted(type(defect).__name__ for part in message.walk() for defect in part.defects)) == (
        [], media, selected, ["StartBoundaryNotFoundDefect"],
    ), "malformation must belong only to an omitted container, not the selected body or outer message"

    # WHEN conversion consumes primary body and available metadata
    conversion = rendering_result(run(source))

    # THEN a container without readable parts is named and cannot invalidate the body
    assert conversion == (0, _receipt(source, 1, omitted=omitted),
                          _markdown(source, content, 1, omitted=omitted)), (
        "structural refusal must be limited to consumed outer structure and selected-body ancestors"
    )


@pytest.mark.parametrize("subject,shown,disclosed", [
    pytest.param("Привет".encode(), "Привет", {}, id="raw-utf-8"),
    pytest.param("Привет, мир".encode("cp1251"), "Привет, мир", {"charset_fallback": "windows-1251"},
                 id="raw-windows-1251"),
    pytest.param("Informações".encode("cp1252"), "Informações", {"charset_fallback": "windows-1252"},
                 id="raw-portuguese"),
    pytest.param("Määritä määrä".encode("cp1252"), "Määritä määrä", {"charset_fallback": "windows-1252"},
                 id="raw-finnish"),
    pytest.param("Привет =?utf-8?B?0LzQuNGA?=".encode(), "Привет мир", {}, id="raw-beside-encoded-word"),
    pytest.param(b"=?gb2312?B?1uzpRrv5?=", "朱镕基", {}, id="whatwg-label"),
    pytest.param(b"=?utf-8?B?SGVsbG8?= =?utf-8?Q?_what??=", "Hello what?", {}, id="missing-padding"),
    pytest.param(b"=?utf-8?b?/w==?=", "ÿ", {"charset_fallback": "windows-1252"}, id="wrong-charset"),
    pytest.param(b"=?unknown-brewdoc?b?aGVsbG8=?=", "=?unknown-brewdoc?b?aGVsbG8=?=", {}, id="unknown-charset"),
    pytest.param(b"=?utf-8*en?Q?caf=C3=A9?=", "café", {}, id="language-suffix"),
    pytest.param(b"=?utf-8?Q?a?= =?x-brewdoc?Q?b?= =?koi8-r?Q?=C1?= =?utf-8?Q?c?=", "a =?x-brewdoc?Q?b?= аc", {},
                 id="unknown-charset-between-readable-words"),
    pytest.param(b"=?utf-8?b?%%%?= =?utf-8?Q?ok?=", "=?utf-8?b?%%%?= ok", {}, id="malformed-base64"),
    pytest.param(b"=?utf-8?b?SGVsb?=", "=?utf-8?b?SGVsb?=", {}, id="impossible-base64-length"),
    pytest.param(b"=?utf-8?Q?bad=ZZ?=", "=?utf-8?Q?bad=ZZ?=", {}, id="malformed-quoted-printable"),
])
def test_eml_subject_decodes_or_stays_literal(tmp_path, subject, shown, disclosed):
    # GIVEN a Subject with raw bytes or encoded words and an independently valid body
    raw = b"Subject: " + subject + b"\nContent-Type: text/plain\n\nhello"
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert (dict(message.raw_items())["Subject"].encode("ascii", "surrogateescape"),
            message.get_body().get_payload(decode=True)) == (subject, b"hello"), (
        "the parser must hand over the exact Subject bytes beside a valid body"
    )
    content = f"\nSubject: {shown}\n\n```\nhello\n```\n"

    # WHEN the EML route decodes the header it carries
    conversion = rendering_result(run(source))

    # THEN readable words are decoded, broken words stay as written and guesses are disclosed
    assert conversion == (0, _receipt(source, 2, **disclosed), _markdown(source, content, 2, shown)), (
        "a broken encoded word must never refuse a readable message"
    )


def test_eml_parser_recursion_failure_returns_named_refusal_without_writes(tmp_path, monkeypatch):
    # GIVEN valid local bytes and a parser that exhausts recursion during MIME parsing
    source, out = tmp_path / "source.eml", tmp_path / "output.md"
    source.write_bytes(PLAIN)
    out.write_bytes(b"keep")
    assert source.read_bytes() == PLAIN, "recursion refusal must be caused by the parser boundary"

    def exhausted_parser(parser, source_stream, headersonly=False):
        """Simulate the stdlib capacity failure without growing an unbounded MIME input."""
        raise RecursionError("simulated MIME parser capacity")

    monkeypatch.setattr(BytesParser, "parse", exhausted_parser)

    # WHEN the existing public route invokes the failing stdlib parser
    conversion = rendering_result(run(source, out), out)

    # THEN the stable capacity refusal prevents traceback leakage and output writes
    assert (conversion, out.read_bytes()) == (
        (1, _refusal(source, "EML MIME nesting exceeds parser capacity"), ""), b"keep",
    ), "parser recursion failure must use the named EML refusal and preserve output"


@pytest.mark.parametrize("header,name,disclosed", [
    pytest.param('attachment; filename="Отчёт.pdf"'.encode(), "Отчёт.pdf", {}, id="raw-utf-8"),
    pytest.param('attachment; filename="Иван.pdf"'.encode("cp1251"), "Иван.pdf",
                 {"charset_fallback": "windows-1251"}, id="raw-message-charset"),
    pytest.param(b'attachment; filename="=?shift_jis?B?h0Du4C5wZGY=?="', "①髙.pdf", {}, id="encoded-word"),
    pytest.param(b"attachment; filename*=iso-8859-1''%80.pdf", "€.pdf", {}, id="extended-parameter"),
    pytest.param("attachment; filename*=utf-8''Отчёт%20Р".encode(), "Отчёт Р", {}, id="raw-extended-parameter"),
    pytest.param(b"attachment; filename*0*=utf-8''%D0; filename*1*=%9E.pdf", "О.pdf", {}, id="continuations"),
    pytest.param(b'attachment; filename="a (1).pdf" (scan); size=1', "a (1).pdf", {}, id="comment-after-name"),
    pytest.param(b'attachment; filename="(draft); v2.pdf"', "(draft); v2.pdf", {}, id="parentheses-open-the-name"),
    pytest.param(b'attachment; filename="a (1).pdf', "a (1).pdf", {}, id="unclosed-name"),
    pytest.param(b"attachment; filename*=utf-8''%D0%9E.pdf; filename=O.pdf", "О.pdf", {},
                 id="extended-before-plain-name"),
    pytest.param(b"attachment; filename=O.pdf; filename*=utf-8''%D0%9E.pdf", "О.pdf", {},
                 id="extended-after-plain-name"),
])
def test_eml_file_names_use_the_same_decoder_as_headers(tmp_path, header, name, disclosed):
    # GIVEN a windows-1251 body beside one attachment named with raw or encoded bytes
    raw = _multipart(b"mixed", [_plain(b"windows-1251", "Иван".encode("cp1251")),
                                b"Content-Type: application/pdf\nContent-Disposition: " + header + b"\n\nopaque"])
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    assert source.read_bytes().count(header) == 1, "the exact header bytes must reach the parser once"
    content = f"\n```\nИван\n```\n\nAttachments:\n- {name}\n"

    # WHEN the public route lists the attachment
    conversion = rendering_result(run(source))

    # THEN its name is exact, a borrowed charset is disclosed and no payload is read
    assert conversion == (0, _receipt(source, 2, **disclosed), _markdown(source, content, 2)), (
        "file names must decode like every other header"
    )


DECLARED = _plain(b"windows-1251", "Иван".encode("cp1251"))
UPPER = "ИВАН".encode("cp1251")


@pytest.mark.parametrize("raw,content,regions,label,disclosed", [
    pytest.param(b"Subject: " + UPPER + b"\n" + DECLARED, "\nSubject: ИВАН\n\n```\nИван\n```\n", 2, "ИВАН",
                 {"charset_fallback": "windows-1251"}, id="raw-header"),
    pytest.param(b"Subject: " + "Отчёт за май".encode("cp1251") + b"\n" + _plain(b"iso-8859-1", b"caf\xe9"),
                 "\nSubject: Отчёт за май\n\n```\ncafé\n```\n", 2, "Отчёт за май",
                 {"charset_fallback": "windows-1251"}, id="raw-header-beside-latin1"),
    pytest.param(b"Subject: " + "Informações".encode("cp1252") + b"\n" + _plain(b"iso-8859-1", b"caf\xe9"),
                 "\nSubject: Informações\n\n```\ncafé\n```\n", 2, "Informações",
                 {"charset_fallback": "windows-1252"}, id="raw-latin-header-beside-latin1"),
    pytest.param("Subject: Łódź\n".encode() + _plain(b"windows-1250", "Łódź".encode("cp1250")),
                 "\nSubject: Łódź\n\n```\nŁódź\n```\n", 2, "Łódź", {}, id="short-utf-8-header-beside-1250"),
    pytest.param(_multipart(b"mixed", [DECLARED, b"Content-Type: text/plain\n\n" + UPPER]),
                 "\n```\nИван\n```\n\n```\nИВАН\n```\n", 2, "Untitled", {"charset_fallback": "windows-1251"},
                 id="undeclared-part"),
])
def test_eml_undeclared_bytes_borrow_the_message_charset_unless_it_is_latin1(
        tmp_path, raw, content, regions, label, disclosed):
    # GIVEN undeclared bytes, among them capitals that statistics take for KOI8-R, beside a declared body
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    assert UPPER.decode("koi8_r") == "хбюм", "the capitals must be readable but wrong in KOI8-R"

    # WHEN the public route decodes the undeclared bytes
    conversion = rendering_result(run(source))

    # THEN a charset declared elsewhere wins, but latin1 only for Latin words, and is disclosed
    assert conversion == (0, _receipt(source, regions, **disclosed), _markdown(source, content, regions, label)), (
        "statistics must not override the charset that the message declares"
    )


def test_eml_ignored_attachment_content_type_defect_keeps_valid_primary_body(tmp_path):
    # GIVEN a valid primary body and the same malformed charset syntax on an opaque attachment
    raw = _multipart(b"mixed", [PLAIN,
        b'Content-Type: application/octet-stream; charset="utf-8\n'
        b'Content-Disposition: attachment; filename="opaque.bin"\n\nopaque\xff',
    ])
    source = tmp_path / "source.eml"
    source.write_bytes(raw)
    message = BytesParser(policy=policy.default).parsebytes(raw)
    selected = message.get_body(preferencelist=("plain", "html"))
    attached = message.get_payload()[1]
    assert (message.defects, selected.get_payload(decode=True), attached.get_content_disposition(),
            attached.get_filename(), [type(defect).__name__ for defect in attached["Content-Type"].defects]) == (
        [], b"plain first", "attachment", "opaque.bin", ["InvalidHeaderDefect"],
    ), "the malformed MIME declaration must belong only to intentionally omitted attachment data"
    content = "\n```\nplain first\n```\n\nAttachments:\n- opaque.bin\n"

    # WHEN conversion carries the primary body and declared attachment name
    conversion = rendering_result(run(source))

    # THEN attachment header recovery cannot invalidate the valid selected body
    assert conversion == (0, _receipt(source, 2), _markdown(source, content, 2)), (
        "MIME header validation must stop at consumed structure and preserve opaque attachments"
    )


def test_eml_boundary_beyond_the_header_limit_names_the_limit(tmp_path):
    # GIVEN an intact message whose boundary stands after the part of the header that is read
    source = tmp_path / "source.eml"
    raw = _multipart(b"mixed", [PLAIN]).replace(b"boundary=", b'x="' + b"a" * 5000 + b'"; boundary=', 1)
    source.write_bytes(raw)
    assert BytesParser(policy=policy.default).parsebytes(raw).get_boundary() == "outer", "the boundary must be valid"

    # WHEN the public route converts it
    code, receipt, markdown = run(source)

    # THEN the refusal names the limit instead of calling the message damaged
    assert (code, receipt["reason"], receipt["hint"], markdown) == (
        1, "EML MIME header character limit exceeded: 4096",
        "Save the message again in a mail program and convert that copy.", ""), "the message itself is not damaged"
