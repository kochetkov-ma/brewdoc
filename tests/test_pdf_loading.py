"""PDF libraries load only for a PDF conversion, never at import or on another route."""

import json
import subprocess
import sys

import pytest

from brewdoc import selfcheck
from test_contract import HEADING, docx, zones_book
from test_fixtures import HTML_SUPPORTED

PROBE = """import json, sys
import brewdoc
def loaded():
    return sorted({"pdfminer", "brewdoc._vendor.pdfplumber"}.intersection(sys.modules))
imported = loaded()
code = brewdoc.run(sys.argv[1])[0]
print(json.dumps([imported, code, loaded()]))
"""


@pytest.mark.parametrize("name,build,expected", [
    pytest.param("note.txt", lambda path: path.write_text("Harvest plan\n", encoding="utf-8"), [], id="txt"),
    pytest.param("plan.docx", lambda path: docx(path, HEADING % "Plan"), [], id="docx"),
    pytest.param("zones.xlsx", zones_book, [], id="xlsx"),
    pytest.param("plan.html", lambda path: path.write_text("<p>Harvest plan</p>", encoding="utf-8"), [], id="html",
                 marks=pytest.mark.skipif(not HTML_SUPPORTED, reason="HTML requires CPython 3.12-3.15")),
    pytest.param("plan.pdf", lambda path: path.write_bytes(
        selfcheck.synthetic_pdf(["BT /F1 10 Tf 72 700 Td (Harvest plan) Tj ET\n"])),
                 ["brewdoc._vendor.pdfplumber", "pdfminer"], id="pdf"),
])
def test_pdf_libraries_load_only_when_a_pdf_is_converted(tmp_path, name, build, expected):
    # GIVEN one document and a fresh interpreter
    path = tmp_path / name
    build(path)
    # WHEN that interpreter imports the package and converts the document
    probe = subprocess.run([sys.executable, "-c", PROBE, str(path)], capture_output=True, text=True, check=True)
    # THEN import loads neither library and only the PDF route loads both
    assert json.loads(probe.stdout) == [[], 0, expected], "PDF libraries must load only for a PDF conversion"
