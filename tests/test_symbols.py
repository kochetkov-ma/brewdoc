"""Unicode text of Symbol and Wingdings characters."""

import pytest

from brewdoc._symbols import symbol_text


@pytest.mark.parametrize(("text", "font", "explicit", "expected"), [
    pytest.param("p \uf0a3 0.05", "Symbol", False, "p ≤ 0.05", id="comparison-in-a-run"),
    pytest.param("\uf06dg \uf0b1", "Symbol", False, "μg ±", id="unit-and-tolerance"),
    pytest.param("\uf028", "Symbol", False, "(", id="ascii-bracket"),
    pytest.param("".join(chr(0xF000 + byte) for byte in (0x20, 0x5F, 0x61, 0x7E, 0xA0, 0xEF, 0xF1, 0xFE)),
                 "Symbol", False, " _α∼€⎪⟩⎭", id="symbol-range-ends"),
    pytest.param("".join(chr(0xF000 + byte) for byte in (
        0x20, 0x3F, 0x40, 0x5F, 0x60, 0x7E, 0x80, 0x9F, 0xA0, 0xBF, 0xC0, 0xDF, 0xE0, 0xFE)),
        "Wingdings", False, " ✍🖎♉♊🙷⓪•▪🕘🕙←→☑", id="wingdings-range-ends"),
    pytest.param("\uf0a8\uf0fb\uf0fc\uf0fd\uf0fe", "Wingdings", False, "☐✗✓☒☑", id="boxes-and-checks"),
    pytest.param("\uf0f5\uf0f6\uf0f7\uf0f8", "Wingdings", False, "⬁⬀⬃⬂", id="diagonal-white-arrows"),
    pytest.param("Next step", "Wingdings", False, "Next step", id="ordinary-words-in-wingdings"),
    pytest.param("\uf0a3", " 'SYMBOL' ", False, "≤", id="quoted-font-name"),
    pytest.param("\uf0a3", "Arial", False, "\uf0a3", id="private-use-in-another-font"),
    pytest.param("\uf0a3", None, False, "\uf0a3", id="no-font"),
    pytest.param("\uf060\uf0f0", "Symbol", False, "\uf060\uf0f0", id="unknown-in-a-run"),
    pytest.param("\uf0fe", "Wingdings", True, "☑", id="explicit-prefixed"),
    pytest.param("\u00da", "Symbol", True, "∨", id="explicit-low-byte"),
    pytest.param("\u0094", "Symbol", True, "\uf094", id="explicit-unknown-stays-countable"),
    pytest.param("\u2264", "Symbol", True, "\u2264", id="explicit-unicode-character"),
    pytest.param("P\uf0a3", "Wingdings 2", True, "\uf050\uf0a3", id="explicit-in-a-font-without-a-table"),
    pytest.param("A", "Webdings", True, "\uf041", id="explicit-in-webdings"),
    pytest.param("Next step", "Wingdings 3", False, "Next step", id="ordinary-words-in-wingdings-3"),
    pytest.param("\u2713", "Segoe UI Symbol", True, "\u2713", id="explicit-in-another-font"),
])
def test_symbol_fonts_become_unicode_and_other_text_stays(text, font, explicit, expected):
    # GIVEN characters and the font their Office run or symbol element declares
    source = {"text": text, "font": font, "explicit": explicit}
    # WHEN the symbol encodings are applied
    actual = symbol_text(**source)
    # THEN known glyphs are readable, and unknown ones stay private-use for the cleanup counter
    assert actual == expected, "symbol-font text must match the published encodings"
