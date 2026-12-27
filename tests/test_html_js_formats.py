"""English formats answer as a full browser does; every other language or option stops the script instead of guessing."""

import pytest

from test_html_js_builtins import answers, capture
from test_html_js_content import IDLE, native_supported
from test_html_js_settle import cause

pytestmark = native_supported


# Expected values come from Node 24.24.0 with its full language data.
FORMATS = {
    "numbers": ("[0,-0,1234567.891,-1234.5,0.0005,1e21,NaN,-Infinity,12345678901234567890n].map(new Intl.NumberFormat().format)",
        ["0", "-0", "1,234,567.891", "-1,234.5", "0.001", "1,000,000,000,000,000,000,000", "NaN", "-\u221e",
         "12,345,678,901,234,567,890"]),
    "tiny": ("[1e-7,-1e-7,5e-324,4.9999999e-4].map(new Intl.NumberFormat().format).concat((0.1+0.2-0.3).toLocaleString(),"
        "(1.5e-7).toLocaleString('en',{maximumFractionDigits:7}))", ["0", "-0", "0", "0", "0", "0.0000002"]),
    "whole": ("[0.5,2.5,-0.4,1234.5].map(Intl.NumberFormat('en',{maximumFractionDigits:0}).format)", ["1", "3", "-0", "1,235"]),
    "one-digit": ("[1.25,999.95,3].map(new Intl.NumberFormat('en-US',{minimumFractionDigits:1,maximumFractionDigits:1}).format)",
        ["1.3", "1,000.0", "3.0"]),
    "to-locale-string": ("[new Intl.NumberFormat(['en-US','de'],{useGrouping:false,maximumFractionDigits:2}).format(12345.005),"
        "(1234567).toLocaleString(),(12.345).toLocaleString(undefined,{maximumFractionDigits:0}),(1234.5).toLocaleString('de-DE')]",
        ["12345.01", "1,234,567", "12", "1234.5"]),
    "dates": ("[{},{dateStyle:'short'},{dateStyle:'full'},{dateStyle:'medium',timeStyle:'short'},{year:'numeric',month:'long',day:'numeric',"
        "hour:'numeric',minute:'2-digit'},{month:'short',day:'numeric'},{weekday:'short',year:'numeric',month:'numeric',day:'numeric'},"
        "{hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false},{hour:'numeric',hour12:true}]"
        ".map(o=>new Intl.DateTimeFormat('en-US',{...o,timeZone:'UTC'}).format(Date.UTC(2026,11,2,0,5,9)))",
        ["12/2/2026", "12/2/26", "Wednesday, December 2, 2026", "Dec 2, 2026, 12:05 AM", "December 2, 2026 at 12:05 AM", "Dec 2",
         "Wed, 12/2/2026", "00:05:09", "12 AM"]),
    "zone-name": ("[{weekday:'long'},{month:'long',day:'numeric'},{hour:'numeric'}]"
        ".map(o=>new Intl.DateTimeFormat('en-US',{...o,timeZoneName:'short'}).format(Date.UTC(2026,11,2,0,5,9)))",
        ["Wednesday, UTC", "December 2 at UTC", "12 AM UTC"]),
    "weekday-and-time": ("[{hour:'numeric',minute:'2-digit'},{hour:'numeric'},{hour:'2-digit',minute:'2-digit',hour12:false},"
        "{hour:'numeric',hourCycle:'h23'},{hour:'numeric',minute:'numeric',timeZoneName:'short'},"
        "{month:'short',day:'numeric',hour:'numeric'}]"
        ".map(o=>new Intl.DateTimeFormat('en-US',{weekday:'short',...o}).format(Date.UTC(2026,11,2,0,5,9)))",
        ["Wed 12:05 AM", "Wed 12 AM", "Wed 00:05", "Wed, 00", "Wed, 12:05 AM UTC", "Wed, Dec 2, 12 AM"]),
    "date-parts-refused": ("[{second:'numeric'},{hour:'numeric',second:'numeric'},{dateStyle:'short',second:'2-digit'},{minute:'2-digit',second:'2-digit'},"
        "{weekday:'short',year:'numeric'},{weekday:'long',month:'long'}]"
        ".map(o=>{try{return new Intl.DateTimeFormat('en-US',o).format(0)}catch(e){return e.name}})", ["RangeError"] * 6),
    "order": ("[['v1.10','v1.9','b','A','a','\\u00e9','e',''].sort(new Intl.Collator('en',{numeric:true}).compare),"
        "['a','\\u00e1','b'].map(x=>new Intl.Collator('en',{sensitivity:'base'}).compare('a',x)),"
        "Intl.DateTimeFormat().resolvedOptions().timeZone]",
        [["", "a", "A", "b", "e", "\u00e9", "v1.9", "v1.10"], [0, 0, -1], "UTC"]),
    "refused": ("[()=>new Intl.NumberFormat('de-DE'),()=>new Intl.NumberFormat('en-IN'),()=>Intl.DateTimeFormat(['pt','en']),"
        "()=>new Intl.NumberFormat('en',{style:'currency',currency:'EUR'}),()=>new Intl.DateTimeFormat('en',{timeZone:'Europe/Lisbon'}),"
        "()=>new Intl.Collator('sv'),()=>new Intl.DateTimeFormat().format(NaN)].map(f=>{try{return f()}catch(e){return e.name}})",
        ["RangeError"] * 7),
    "compact": ("[[0,-0,7.25,999,999.5,1000,1049,1050,1234,-1550,12345,99950,999499,999999,1e6,1234567,1.5e9,2.5e12,1e15]"
        ".map(new Intl.NumberFormat(undefined,{notation:'compact',compactDisplay:'short'}).format),"
        "[1234,1250000].map(new Intl.NumberFormat('en',{notation:'compact',maximumFractionDigits:2}).format)]",
        [["0", "-0", "7.3", "999", "1K", "1K", "1K", "1.1K", "1.2K", "-1.6K", "12K", "100K", "999K", "1M", "1M", "1.2M", "1.5B", "2.5T",
          "1000T"], ["1.23K", "1.25M"]]),
    "supported-languages": ("[Intl.NumberFormat.supportedLocalesOf(['en-US']),Intl.NumberFormat.supportedLocalesOf('en')]", [["en-US"], ["en"]]),
}
STEP_7 = ("compact", "supported-languages")
step_7 = pytest.mark.xfail(strict=True, reason="step 7")


def test_english_formats_equal_a_full_implementation():
    # GIVEN a page that formats values for its reader
    # WHEN the engine runs it
    captured, found, expected = answers({name: ("out(%s)" % code, shown) for name, (code, shown) in FORMATS.items()
                                          if name not in STEP_7})
    # THEN each text is the one a browser shows, or the script stops
    assert (found, captured["capture_status"], captured["pending"]) == (expected, "settled", IDLE), \
        "a format must never change what a number or a date says"


@pytest.mark.parametrize("name", [pytest.param(name, marks=step_7) for name in STEP_7])
def test_new_english_format_equals_a_full_implementation(name):
    # GIVEN a page that asks for one more format
    code, shown = FORMATS[name]
    # WHEN the engine runs it alone
    captured, found, expected = answers({name: ("out(%s)" % code, shown)})
    # THEN the text is the one a browser shows
    assert (found, captured["capture_status"], captured["pending"]) == (expected, "settled", IDLE), \
        "a format must never change what a number says"


@pytest.mark.parametrize("code", [
    pytest.param("new Intl.NumberFormat('de-DE')", id="language", marks=step_7),
    pytest.param("new Intl.NumberFormat('pt',{notation:'compact'})", id="compact-in-another-language", marks=step_7),
    pytest.param("new Intl.DateTimeFormat('sv')", id="language-of-a-date", marks=step_7),
    pytest.param("new Intl.DateTimeFormat('en',{timeZone:'Europe/Lisbon'})", id="time-zone", marks=step_7),
])
def test_unknown_language_or_time_zone_stops_the_script_and_names_the_format_function(code):
    # GIVEN a script that asks for a format whose words or times BrewDoc does not know
    # WHEN the capture runs it
    captured, text = capture("out('before');\nout(%s.format(0))" % code)
    # THEN nothing is guessed, and the receipt names Intl with the host and line of the page
    assert (text, captured["capture_status"], captured["first_cause"]) == (
        '"before"', "partial", cause("browser_function", "Intl", "site.test", 2)), "a missing language must be named, never replaced by English"
