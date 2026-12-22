"""Page time is counted, never measured: the same page gives the same text on a fast and on a busy computer."""

import json
import re
import time

import pytest

from brewdoc.htmljs import render
from test_html_js_content import IDLE, native_supported
from test_html_js_settle import SIMULATED_CLOCK
from test_html_timeout import _replace_worker

pytestmark = native_supported
EMPTY = '<main><h1>Catalog</h1><p id="rows"></p></main>'
PRICE = '<main><h1>Fares</h1><p id="rows">price 25 EUR</p></main>'
ROWS = 'const rows=document.querySelector("#rows");'
FILL = ROWS + 'setTimeout(()=>{const target=rows;target.textContent="Coal 3 kg"},%d)'
EXPIRE = ROWS + 'setTimeout(()=>{rows.textContent="Session expired"},%d)'
# The computer needs 0.2 s for each look at its clock and may not sleep.
BUSY_HOST = SIMULATED_CLOCK.replace("monotonic=lambda:clock[0]", "monotonic=lambda:clock.append(clock.pop()+0.2) or clock[0]")
NO_SLEEP = SIMULATED_CLOCK.replace("clock[0]+=seconds", "raise AssertionError('the capture slept')")


def shown(body, script, answers=None, soft_window=12.0):
    """Return the visible text, the capture state, the callback count and the pending timers of one page."""
    source = "<html><body>%s<script>%s</script></body></html>" % (body, script)

    def answer(request):
        """Serve one recorded text."""
        return {"status": 200, "headers": (("Content-Type", "text/plain"),), "final_url": request["url"],
                "body": answers[request["url"]]}

    captured = render(source, "https://site.test/", answer, time.monotonic() + 40, soft_window=soft_window)
    text = re.sub(r"<script.*?</script>|<[^>]+>", " ", captured["html"], flags=re.S)
    assert captured["errors"] == [], "the page itself must run without an error"
    return " ".join(text.split()), captured["capture_status"], captured["counts"]["timer_callbacks"], captured["pending"]["timers"]


@pytest.mark.parametrize("body,script,expected", [
    (EMPTY, 'let n=0;const t=setInterval(()=>{if(++n===3){clearInterval(t);' + ROWS + 'rows.textContent="Coal "+n+" kg"}},15)',
     ("Catalog Coal 3 kg", "settled", 3, 0)),
    (EMPTY, ROWS + 'const t=setInterval(()=>{clearInterval(t);rows.textContent="Coal 3 kg"},10)',
     ("Catalog Coal 3 kg", "settled", 1, 0)),
    (EMPTY, FILL % 2900, ("Catalog Coal 3 kg", "settled", 1, 0)),
    (EMPTY, FILL % 3500, ("Catalog", "partial", 0, 1)),
    ('<div id="root"></div>', 'setTimeout(()=>{document.querySelector("#root").append("Coal 3 kg")},1500)',
     ("Coal 3 kg", "settled", 1, 0)),
    ('<nav>Home</nav><p hidden>Sold out</p><p style="display:none">Closed</p><div id="root"></div>',
     'setTimeout(()=>{document.querySelector("#root").append("Coal 3 kg")},1500)',
     ("Home Sold out Closed Coal 3 kg", "settled", 1, 0)),
    ('<main><h1>Catalog</h1><p>Loading rows...</p><button>Menu</button></main>',
     'setTimeout(()=>{document.querySelector("p").replaceWith("Coal 3 kg")},1500)', ("Catalog Coal 3 kg Menu", "settled", 1, 0)),
    (EMPTY, ROWS + 'let first;(function frame(t){if(t!==undefined)first??=t;if(t===undefined||t-first<600)'
     'requestAnimationFrame(frame);else rows.textContent="Coal 3 kg"})()', ("Catalog Coal 3 kg", "settled", 0, 0)),
    (EMPTY, 'document.querySelector("h1").textContent="Shop";setInterval(()=>{},5)', ("Shop", "partial", 100, 1)),
    ('<nav>Home</nav>' + EMPTY, 'let n=0;(function frame(){document.querySelector("nav").textContent=n++;requestAnimationFrame(frame)})()',
     ("189 Catalog", "partial", 0, 1)),
], ids=["third-interval-run", "short-interval", "delay-inside-the-limit", "delay-beyond-the-limit", "empty-root",
        "text-outside-and-hidden", "loading-label", "animation", "interval-without-content", "endless-animation"])
def test_page_without_its_main_content_gets_more_page_time(monkeypatch, body, script, expected):
    # GIVEN a page whose main area has no text yet, on a computer that must not wait for it
    _replace_worker(monkeypatch, NO_SLEEP)
    # WHEN a later timer supplies the content, or never does
    result = shown(body, script)
    # THEN page time moves on until the content is there or the limit is reached
    assert result == expected, "delayed content must not depend on real waiting"


@pytest.mark.parametrize("body,script,expected", [
    (PRICE, EXPIRE % 2500, ("Fares price 25 EUR", "partial", 0, 1)),
    (PRICE.replace("</main>", '<div id="toast"></div></main>'), EXPIRE % 2500, ("Fares price 25 EUR", "partial", 0, 1)),
    (PRICE.replace("<main>", "").replace("</main>", ""), EXPIRE % 2500, ("Fares price 25 EUR", "partial", 0, 1)),
    ('<main><h1>Dock</h1><p id="rows">Loading dock opens at 9</p><p id="note"></p></main>', EXPIRE % 2500,
     ("Dock Loading dock opens at 9", "partial", 0, 1)),
    ('<main><h1>Sign in</h1><label for="user">Name</label><input id="user"><div id="rows"></div></main>', EXPIRE % 2500,
     ("Sign in Name", "partial", 0, 1)),
    ('<main><header><h1>Fares</h1><p id="rows">price 25 EUR</p></header><div id="more"></div></main>', EXPIRE % 2500,
     ("Fares price 25 EUR", "partial", 0, 1)),
    ('<main hidden><h1>Menu</h1><div id="menu"></div></main><p id="rows">price 25 EUR</p>', EXPIRE % 2500,
     ("Menu price 25 EUR", "partial", 0, 1)),
    ('<main><h1 id="rows">price 25 EUR</h1><p></p></main>', EXPIRE % 2500, ("price 25 EUR", "partial", 0, 1)),
], ids=["price", "beside-an-empty-box", "without-a-main-area", "sentence-about-loading", "form", "header-of-the-main-area",
        "hidden-main-area", "heading-and-a-nameless-block"])
def test_page_with_its_main_content_never_reaches_a_later_state(monkeypatch, body, script, expected):
    # GIVEN a page that already shows its content and replaces it later
    _replace_worker(monkeypatch, NO_SLEEP)
    # WHEN the capture could move page time to that moment
    result = shown(body, script)
    # THEN the content stays and the timer is reported as pending
    assert result == expected, "a price must never turn into an expired session"


@pytest.mark.parametrize("work,tasks", [
    ("{for(let i=0;i<4e6;i++);}", 6), ('/x[^y]*z/.test("xa".repeat(1500));', 6),
    ("{const now=performance.now;for(let i=0;i<9999;i++)now();}", 25), ("for(let i=0;i<9999;i++)Date.now();", 25),
    ("setTimeout(()=>{for(let i=0;i<9999;i++)Date.now()},1);setTimeout(()=>{},400);", 25),
    ("{const look=()=>{for(let i=0;i<9999;i++)Date.now()};setTimeout(()=>{look();Promise.resolve().then(look)},1);setTimeout(()=>{},400)}", 25),
    ("addEventListener('load',()=>{for(let i=0;i<9999;i++)Date.now()});", 1),
], ids=["counts", "searches", "looks-at-the-clock", "looks-at-the-date", "looks-in-timers",
        "looks-in-timers-and-promises", "looks-in-an-event"])
def test_busy_scripts_do_not_reach_a_later_state(monkeypatch, work, tasks):
    # GIVEN a page with content whose scripts work for a few milliseconds each, below the looks of a waiting loop
    _replace_worker(monkeypatch, NO_SLEEP)
    # WHEN a timer waits 2.5 seconds to replace the content
    result = shown(PRICE, ROWS + "setTimeout(()=>{rows.textContent='Session expired'},2500)" + ("</script><script>" + work) * tasks)
    # THEN counted time has not run ahead of the computer
    assert (result[0], result[1], result[3]) == ("Fares price 25 EUR", "partial", 1), "work of milliseconds must not count as seconds"


@pytest.mark.parametrize("script,expected", [
    (ROWS + 'setTimeout(()=>{rows.append(" one way")},%d)' % 595, ("Fares price 25 EUR one way", "settled", 1, 0)),
    (ROWS + 'const end=Date.now()+250;while(Date.now()<end);rows.append(" one way")', ("Fares price 25 EUR one way", "settled", 0, 0)),
    (ROWS + 'const end=performance.now()+250;while(performance.now()<end);rows.append(" one way")',
     ("Fares price 25 EUR one way", "settled", 0, 0)),
    (ROWS + 'requestIdleCallback(idle=>{while(idle.timeRemaining()>0);rows.append(" one way")})',
     ("Fares price 25 EUR one way", "settled", 1, 0)),
    (ROWS + 'setTimeout(()=>{rows.append(" one way")},850);let sum=0;for(let i=0;i<2e6;i++)sum+=i;',
     ("Fares price 25 EUR", "partial", 0, 1)),
    (ROWS + 'let n=0;(function step(){rows.append(" "+(++n));if(n<20)setTimeout(step,300)})()',
     ("Fares price 25 EUR " + " ".join(map(str, range(1, 21))), "settled", 19, 0)),
    (ROWS + 'let n=0;const t=setInterval(()=>{if(++n===40){clearInterval(t);rows.append(" one way")}},1);setTimeout(()=>{},400)',
     ("Fares price 25 EUR one way", "settled", 41, 0)),
    (ROWS + 'let n=0;(function frame(){if(++n<50)requestAnimationFrame(frame);else rows.append(" one way")})();setTimeout(()=>{},400)',
     ("Fares price 25 EUR one way", "settled", 1, 0)),
    ('(function poll(){setTimeout(poll,100)})()', ("Fares price 25 EUR", "partial", 120, 1)),
], ids=["just-after-the-old-limit", "waits-in-a-loop", "waits-for-the-timer", "uses-its-idle-time", "computes", "steps-of-300-ms", "fast-interval", "frames", "endless-poll"])
def test_page_with_content_loses_nothing_that_the_released_version_rendered(monkeypatch, script, expected):
    # GIVEN a page with content and further work, which 0.11.0 rendered with the same or with less text
    _replace_worker(monkeypatch, NO_SLEEP)
    # WHEN page time is counted instead of measured
    result = shown(PRICE, script)
    # THEN nothing of it is lost
    assert result == expected, "a counted clock must not end a page earlier than the released one"


def test_script_that_waits_for_the_clock_ends_at_the_limit_of_one_step():
    # GIVEN a page whose script waits a minute in a loop
    page = PRICE + "<script>const end=Date.now()+60000;while(Date.now()<end);</script>"
    started = time.monotonic()
    # WHEN it is captured
    captured = render("<html><body>%s</body></html>" % page, "https://site.test/", None, time.monotonic() + 40, soft_window=12.0)
    # THEN the content stays and the page is not held for that minute
    assert (captured["html"].partition("<script")[0], captured["capture_status"], captured["errors"],
            time.monotonic() - started < 30) == (
        "<html><body>" + PRICE, "partial", [{"category": "capture_timeout", "resource_url": None}], True), \
        "a waiting loop must end, and only as partial"


def test_page_reads_the_same_moment_from_every_clock():
    # GIVEN a page that measures a timer with each clock a browser offers
    script = ROWS + ('const born=[Date.now(),+new Date(),performance.now()];setTimeout(()=>{'
                     'const now=[Date.now(),+new Date(),performance.now()];rows.textContent=JSON.stringify('
                     '[now.map((t,i)=>Math.round((t-born[i])/100)),typeof Date(),new Date(0).getTime(),new Date(2026,0).getMonth(),'
                     'Date.UTC(1970,0,2),new Date() instanceof Date,new (class extends Date{})().constructor.name===""])},1500)')
    before = time.time()
    # WHEN page time jumps to that timer
    text, *state = shown(EMPTY, script)
    # THEN every clock shows the delay, and dates work as before
    assert (json.loads(text.removeprefix("Catalog ")), state, time.time() - before < 15) == (
        [[15, 15, 15], "string", 0, 0, 86400000, True, True], ["settled", 1, 0], True), "clocks must not contradict each other"


@pytest.mark.parametrize("body,script,answers,expected", [
    (EMPTY, 'fetch("climate").then(r=>r.text()).then(t=>setTimeout(()=>{' + ROWS + 'rows.textContent=t},850))',
     {"https://site.test/climate": b"Oslo -5"}, ("Catalog Oslo -5", "settled", 1, 0)),
    (EMPTY, ROWS + 'Promise.race([fetch("climate").then(r=>r.text()),new Promise((_,late)=>setTimeout(late,2000))])'
     '.then(t=>rows.textContent=t,()=>rows.textContent="too late")',
     {"https://site.test/climate": b"Oslo -5"}, ("Catalog Oslo -5", "partial", 0, 1)),
    (PRICE, ROWS + 'setTimeout(()=>{rows.append(" one way")},850);(async()=>{for(const n of [1,2,3])await fetch("climate")})()',
     {"https://site.test/climate": b"Oslo -5"}, ("Fares price 25 EUR one way", "settled", 1, 0)),
    (PRICE, EXPIRE % 2500, {}, ("Fares price 25 EUR", "partial", 0, 1)),
    (PRICE, ROWS + 'setTimeout(()=>{rows.append(" one way")},590)', {}, ("Fares price 25 EUR one way", "settled", 1, 0)),
    (PRICE, ROWS + 'setTimeout(()=>{rows.append(" one way")},650)', {}, ("Fares price 25 EUR", "partial", 0, 1)),
], ids=["answer-then-timer", "deadline-on-an-answer", "requests-take-time", "later-state", "inside-the-limit",
        "beyond-the-limit"])
@pytest.mark.parametrize("worker", [NO_SLEEP, BUSY_HOST], ids=["fast", "busy"])
def test_speed_of_the_computer_changes_nothing(monkeypatch, worker, body, script, answers, expected):
    # GIVEN the same page on a fast computer and on one that is always late
    _replace_worker(monkeypatch, worker)
    # WHEN both capture it
    result = shown(body, script, answers)
    # THEN both give the same text and the same report
    assert result == expected, "load must never decide which text a reader gets"
