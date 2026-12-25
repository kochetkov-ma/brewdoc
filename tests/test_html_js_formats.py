"""English formats answer as a full browser does; every other language or option stops the script instead of guessing."""

from test_html_js_builtins import answers
from test_html_js_content import IDLE, native_supported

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
}


def test_english_formats_equal_a_full_implementation():
    # GIVEN a page that formats values for its reader
    # WHEN the engine runs it
    captured, found, expected = answers({name: ("out(%s)" % code, shown) for name, (code, shown) in FORMATS.items()})
    # THEN each text is the one a browser shows, or the script stops
    assert (found, captured["capture_status"], captured["pending"]) == (expected, "settled", IDLE), \
        "a format must never change what a number or a date says"
