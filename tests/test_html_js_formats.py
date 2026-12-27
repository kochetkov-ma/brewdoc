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
        "()=>new Intl.NumberFormat('en',{style:'unit',unit:'meter'}),()=>new Intl.DateTimeFormat('en',{timeZone:'Europe/Lisbon'}),"
        "()=>new Intl.Collator('sv'),()=>new Intl.DateTimeFormat().format(NaN)].map(f=>{try{return f()}catch(e){return e.name}})",
        ["RangeError"] * 7),
    "compact": ("[[0,-0,7.25,999,999.5,1000,1049,1050,1234,-1550,12345,99950,999499,999999,1e6,1234567,1.5e9,2.5e12,1e15]"
        ".map(new Intl.NumberFormat(undefined,{notation:'compact',compactDisplay:'short'}).format),"
        "[1234,1250000].map(new Intl.NumberFormat('en',{notation:'compact',maximumFractionDigits:2}).format),"
        "[0.0123,0.95,0.996,99.5,-999999999999999,12345e12].map(new Intl.NumberFormat('en',{notation:'compact'}).format),"
        "[1234,5e6].map(new Intl.NumberFormat('en',{notation:'compact',minimumFractionDigits:2}).format)]",
        [["0", "-0", "7.3", "999", "1K", "1K", "1K", "1.1K", "1.2K", "-1.6K", "12K", "100K", "999K", "1M", "1M", "1.2M", "1.5B", "2.5T",
          "1000T"], ["1.23K", "1.25M"],
         ["0.012", "0.95", "1", "100", "-1000T", "12,345T"], ["1.234K", "5.00M"]]),
    "money-and-share": ("[new Intl.NumberFormat('en',{style:'currency',currency:'USD'}).format(-1234.5),new "
        "Intl.NumberFormat('en',{style:'currency',currency:'JPY'}).format(1234.5),new "
        "Intl.NumberFormat('en',{style:'currency',currency:'EUR',maximumFractionDigits:0}).format(99.5),new "
        "Intl.NumberFormat('en',{style:'currency',currency:'CHF'}).format(5),new "
        "Intl.NumberFormat('en',{style:'percent'}).format(0.256),new "
        "Intl.NumberFormat('en',{style:'percent',maximumFractionDigits:1}).format(-0.1256),new "
        "Intl.NumberFormat('en',{maximumSignificantDigits:3}).format(123456),new "
        "Intl.NumberFormat('en',{maximumSignificantDigits:3}).format(0.0123456),new "
        "Intl.NumberFormat('en',{signDisplay:'always'}).format(5),new "
        "Intl.NumberFormat('en',{minimumIntegerDigits:2}).format(5),new "
        "Intl.NumberFormat('en',{notation:'compact',compactDisplay:'long'}).format(1234567),new "
        "Intl.NumberFormat('en',{style:'currency',currency:'USD'}).formatToParts(-1234.5).map(x=>x.type+x.value).join('|'),new "
        "Intl.DateTimeFormat('en-US',{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'}).formatToParts(0).map(x=>x.type+x.va"
        "lue).join('|').replace(/\\u202f/g,' ')]",
        ["-$1,234.50", "\u00a51,235", "\u20ac100", "CHF\u00a05.00", "26%", "-12.6%", "123,000", "0.0123", "+5", "05",
         "1.2 million", "minusSign-|currency$|integer1|group,|integer234|decimal.|fraction50",
         "monthJan|literal |day1|literal, |year1970|literal, |hour12|literal:|minute00|literal |dayPeriodAM"]),
    "words": ("[...[0,1,2,1.5].map(x=>new Intl.PluralRules('en').select(x)),...[1,2,3,4,11,12,13,21,22,103].map(x=>new Intl.PluralRul"
        "es('en',{type:'ordinal'}).select(x)),...[[-1,'day'],[2,'weeks'],[-1,'month'],[0,'hour'],[-"
        "3,'quarter']].flatMap(x=>[{},{numeric:'auto'},{style:'short'}].map(o=>new Intl.RelativeTimeFormat('en',o).format(...x)"
        ")),...[['a'],['a','b'],['a','b','c']].flatMap(x=>[{},{type:'disjunction'},{style:'short'}].map(o=>new "
        "Intl.ListFormat('en',o).format(x))),...[['region','DE'],['language','pt-BR'],['language','fr'],['language','fr-"
        "BE'],['currency','EUR']].map(([type,x])=>new Intl.DisplayNames('en',{type}).of(x)),Intl.getCanonicalLocales('EN-"
        "us')[0],new Intl.Locale('ar').maximize().script]",
        ["other", "one", "other", "other", "one", "two", "few", "other", "other", "other", "other", "one", "two", "few",
         "1 day ago", "yesterday", "1 day ago", "in 2 weeks", "in 2 weeks", "in 2 wk.", "1 month ago", "last month",
         "1 mo. ago", "in 0 hours", "this hour", "in 0 hr.", "3 quarters ago", "3 quarters ago", "3 qtrs. ago", "a", "a", "a",
         "a and b", "a or b", "a & b", "a, b, and c", "a, b, or c", "a, b, & c", "Germany", "Brazilian Portuguese", "French",
         "French (Belgium)", "Euro", "en-US", "Arab"]),
    "supported-languages": ("[Intl.NumberFormat.supportedLocalesOf(['en-US']),Intl.NumberFormat.supportedLocalesOf('en')]", [["en-US"], ["en"]]),
}


def test_english_formats_equal_a_full_implementation():
    # GIVEN a page that formats values for its reader
    # WHEN the engine runs it
    captured, found, expected = answers({name: ("out(%s)" % code, shown) for name, (code, shown) in FORMATS.items()})
    # THEN each text is the one a browser shows, or the script stops
    assert (found, captured["capture_status"], captured["pending"]) == (expected, "settled", IDLE), \
        "a format must never change what a number or a date says"


@pytest.mark.parametrize("code, name", [
    pytest.param("new Intl.NumberFormat('de-DE')", "Intl.NumberFormat", id="language"),
    pytest.param("new Intl.NumberFormat('pt',{notation:'compact'})", "Intl.NumberFormat", id="compact-in-another-language"),
    pytest.param("new Intl.DateTimeFormat('sv')", "Intl.DateTimeFormat", id="language-of-a-date"),
    pytest.param("new Intl.DateTimeFormat('en',{timeZone:'Europe/Lisbon'})", "Intl.DateTimeFormat", id="time-zone"),
])
def test_unknown_language_or_time_zone_stops_the_script_and_names_the_format_function(code, name):
    # GIVEN a script that asks for a format whose words or times BrewDoc does not know
    # WHEN the capture runs it
    captured, text = capture("out('before');\nout(%s.format(0))" % code)
    # THEN nothing is guessed, and the receipt names the format with the host and line of the page
    assert (text, captured["capture_status"], captured["first_cause"]) == (
        '"before"', "partial", cause("browser_function", name, "site.test", 2)), "a missing language must be named, never replaced by English"
