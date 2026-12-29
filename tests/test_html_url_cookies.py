"""Cookies of one call: what the jar keeps, what it sends where and what page scripts read."""

from brewdoc import _urlcookie
from table_contract import outcomes

NOW = 1_800_000_000.0  # A float, as `time.time` returns.
HOME = "https://site.test/"
WWW = "https://www.site.test/"
DEEP = "https://site.test/a/b/c"


def answer(url, *cookies, mode="include"):
    """An answer from `url` that sets these cookies."""
    return "receive", url, tuple(("Set-Cookie", cookie) for cookie in cookies), mode


def write(text):
    """A page script runs `document.cookie = text`."""
    return "write", text


def after(seconds):
    """The clock stands this many seconds past the start of the call."""
    return "clock", NOW + seconds


# Start page (None: the chain of pages), steps, then address and mode -> `Cookie` value and what the page shows.
JAR = {
    # Which cookies are kept
    "plain": (HOME, [answer(HOME, " a = 1 ; Path=/")], (HOME, "include"), ("a=1", "a=1")),
    "header name in any case": (HOME, [("receive", HOME, (("SET-COOKIE", "a=1"), ("X-Cookie", "b=2")), "include")],
                                (HOME, "include"), ("a=1", "a=1")),
    "value with equals signs": (HOME, [answer(HOME, 'a="b=c=="')], (HOME, "include"), ('a="b=c=="', 'a="b=c=="')),
    "empty value": (HOME, [answer(HOME, "a=")], (HOME, "include"), ("a=", "a=")),
    "without equals sign or name": (HOME, [answer(HOME, "a", "=1", " =2", ""), write("b"), write("")],
                                    (HOME, "include"), ("", "")),
    "4,096 bytes": (HOME, [answer(HOME, "a=" + "x" * 4095)], (HOME, "include"), ("a=" + "x" * 4095,) * 2),
    "4,097 bytes": (HOME, [answer(HOME, "a=" + "x" * 4096), write("b=" + "é" * 2048)], (HOME, "include"), ("", "")),
    "control bytes anywhere": (HOME, [
        answer(HOME, "a=\r\nX: 1", "b=\0", "c=1\x7f", "d=1; Path=/\n", "e\t=1", "f=1"), write("g=\r\nX: 1"), write("h=1;\0")],
        (HOME, "include"), ("f=1", "f=1")),
    "unknown attributes": (HOME, [answer(HOME, "__Host-a=1; SameSite=Strict; Partitioned; Priority=High")],
                           (HOME, "include"), ("__Host-a=1", "__Host-a=1")),
    "proof of a bot check": (HOME, [
        answer(HOME, "cf_clearance=1", "aws-waf-token=1", "datadome=1", "_fs_ch_st_x=1", "a=1"), write("cf_clearance=2")],
        (HOME, "include"), ("a=1", "a=1")),
    "names like a proof": (HOME, [answer(HOME, "datadome2=1", "my_datadome=1")],
                           (HOME, "include"), ("datadome2=1; my_datadome=1",) * 2),
    "101 cookies": (HOME, [answer(HOME, *("n%d=1" % number for number in range(101))), answer(HOME, "n1=2")],
                    (HOME, "include"), ("; ".join(["n1=2", *("n%d=1" % number for number in range(2, 101))]),) * 2),
    "deletion in a full jar": (HOME, [answer(HOME, *("n%d=1" % number for number in range(100)), "x=; Max-Age=0")],
                               (HOME, "include"), ("; ".join("n%d=1" % number for number in range(100)),) * 2),
    "ended cookies make room": (HOME, [answer(HOME, "a=1", "b=1; Max-Age=1", *("n%d=1; Path=/x" % number for number in range(98))),
                                       after(1), write("c=1")], (HOME, "include"), ("a=1; c=1", "a=1; c=1")),
    "letters beyond ASCII": (HOME, [write("a=à"), answer(HOME, "b=\xc3\xa9", "c=\xe9"), write("d=\ud800")],
                             (HOME, "include"), ("a=\xc3\xa0; b=\xc3\xa9; c=\xe9; d=?", "a=à; b=é; c=\ufffd; d=?")),
    # How long they live
    "max-age before expires": (HOME, [answer(
        HOME, "a=1; Max-Age=10; Expires=Thu, 01 Jan 1970 00:00:00 GMT", "b=1; Expires=Fri, 31 Dec 9999 23:59:59 GMT; max-age=5"),
        after(9)], (HOME, "include"), ("a=1", "a=1")),
    "ends at its second": (HOME, [answer(HOME, "a=1; Max-Age=10", "b=1; Max-Age=11"), after(10)],
                           (HOME, "include"), ("b=1", "b=1")),
    "expires": (HOME, [answer(HOME, "a=1; Expires=Fri, 15 Jan 2027 08:00:10 GMT", "b=1; expires=Fri, 15-Jan-27 08:00:11 GMT"),
                       after(10)], (HOME, "include"), ("b=1", "b=1")),
    "deleted": (HOME, [answer(HOME, *("%s=1" % name for name in "abcde")), answer(HOME, "a=; Max-Age=0", "b=; max-age=-5"),
                       write("c=; expires=Thu, 01-Jan-1970 00:00:00 GMT"),
                       write("d=; expires=Thu Jan 01 1970 00:00:00 GMT+0000 (Coordinated Universal Time)")],
                (HOME, "include"), ("e=1", "e=1")),
    "deleted without being held": (HOME, [answer(HOME, "a=; Max-Age=0", "b=1")], (HOME, "include"), ("b=1", "b=1")),
    "unreadable end lasts for the call": (HOME, [answer(
        HOME, "a=1; Expires=Wed, 21 Oct %s 07:28:00 GMT" % ("9" * 20), "b=1; Expires=Wed, 21 Oct %s 07:28:00 GMT" % ("9" * 900),
        "c=1; Expires=0", "d=1; Expires=soon", "e=1; Max-Age=soon", "f=1; Max-Age=", "g=1; Max-Age=\xb2", "h=1; Expires",
        "i=1; Max-Age=" + "9" * 900, "j=1; Expires=Wed, 21 Oct 99999 07:28:00 GMT"),
        after(10 ** 9)], (HOME, "include"), ("; ".join("%s=1" % name for name in "abcdefghij"),) * 2),
    # Which hosts they reach
    "no domain stays on its host": (HOME, [answer(HOME, "a=1"), answer("https://api.site.test/", "b=1")],
                                    ("https://api.site.test/", "include"), ("b=1", "a=1")),
    "domain reaches hosts below": (HOME, [answer(HOME, "a=1; Domain=.Site.Test", "b=1; Domain=site.test", "c=1; Domain=")],
                                   ("https://api.site.test/", "include"), ("a=1; b=1", "a=1; b=1; c=1")),
    "spaces in attributes": (HOME, [answer(HOME, "a=1; Path = /x ; Domain = site.test ")],
                             ("https://api.site.test/x", "include"), ("a=1", "")),
    "www page and its site": (WWW, [answer(WWW, "a=1; Domain=site.test", "b=1"), answer(HOME, "b=2")],
                              (HOME, "include"), ("a=1; b=2", "a=1; b=1")),
    "www page and a neighbour": (WWW, [answer(WWW, "a=1; Domain=site.test", "b=1; Domain=www.site.test")],
                                 ("https://cdn.site.test/", "include"), ("a=1", "a=1; b=1")),
    "domain elsewhere": (HOME, [answer(HOME, *("a=1; Domain=" + host for host in (
        "other.test", "api.site.test", "te.test", "evil-site.test", "site.test.", "..site.test", "s\xefte.test")))],
        (HOME, "include"), ("", "")),
    "other sites plant nothing": (HOME, [answer(url, "a=1", "b=1; Domain=site.test") for url in (
        "https://other.test/", "https://evil-site.test/", "https://site.test.evil.test/", "https://test/")],
        (HOME, "include"), ("", "")),
    "other sites get nothing": (None, [answer("https://other.test/", "a=1")], ("https://other.test/", "include"), ("a=1", "a=1")),
    "look-alike host": (HOME, [answer(HOME, "a=1; Domain=site.test")], ("https://evil-site.test/", "include"), ("", "a=1")),
    "host above the page": ("https://shop.site.test/", [answer("https://shop.site.test/", "a=1; Domain=site.test"),
                                                        answer(HOME, "b=1; Domain=site.test")],
                            (HOME, "include"), ("", "a=1")),
    "domain above the site stays below the page": (
        None, [answer("https://a.github.io/", "a=1; Domain=github.io"), answer("https://a.co.uk/", "b=1; Domain=co.uk")],
        ("https://x.a.github.io/", "include"), ("a=1", "a=1")),
    "domain above the site from a host below": (
        "https://shop.site.test/", [answer("https://api.shop.site.test/", "a=1; Domain=site.test")],
        ("https://shop.site.test/", "include"), ("a=1", "a=1")),
    "neighbour under github.io": (None, [answer("https://a.github.io/", "a=1; Domain=github.io")],
                                  ("https://b.github.io/", "include"), ("", "")),
    "neighbour under co.uk": (None, [answer("https://a.co.uk/", "a=1; Domain=co.uk")],
                              ("https://b.co.uk/", "include"), ("", "")),
    "www before a bare suffix": ("https://www.com/", [answer("https://www.com/", "a=1; Domain=com"),
                                                      answer("https://shop.com/", "b=1")],
                                 ("https://shop.com/", "include"), ("", "a=1")),
    "part of an IP address": ("https://1.2.3.4/", [answer("https://1.2.3.4/", "a=1; Domain=3.4", "b=1; Domain=1.2.3.4", "c=1")],
                              ("https://1.2.3.4/", "include"), ("b=1; c=1", "b=1; c=1")),
    "IPv6 address": ("https://[::1]/", [answer("https://[::1]/", "a=1", "b=1; Domain=1")],
                     ("https://[::1]/", "include"), ("a=1", "a=1")),
    # Which paths they reach
    "folder of the request": (HOME, [answer("https://site.test/a/b?x=/y/z", "a=1", "b=1; Path=a", "c=1; Path=/"),
                                     answer("https://site.test/a", "d=1")],
                              ("https://site.test/a/x", "include"), ("a=1; b=1; c=1; d=1", "c=1; d=1")),
    "whole segments": (HOME, [answer(HOME, "a=1; Path=/docs", "b=1; Path=/docs/", "c=1; Path=/doc")],
                       ("https://site.test/docs", "include"), ("a=1", "")),
    "path below another": (HOME, [answer(HOME, "a=1; Path=/docs")], ("https://site.test/docsearch", "include"), ("", "")),
    "path as sent on the wire": (HOME, [answer("https://site.test/caf\xe9/", "a=1; Path=/caf%C3%A9", "b=1")],
                                 ("https://site.test/caf\xe9/x", "include"), ("a=1; b=1", "")),
    "path encoded by the page": (HOME, [answer(HOME, "a=1; Path=/caf%C3%A9")],
                                 ("https://site.test/caf%C3%A9/x", "include"), ("a=1", "")),
    "path over 1,024 bytes": (DEEP, [answer(DEEP, "a=1; Path=/" + "x" * 1024)], (DEEP, "include"), ("a=1", "a=1")),
    "longest path first, then age": (DEEP, [
        answer(DEEP, "a=1; Path=/", "b=1; Path=/a/b", "c=1; Path=/a", "d=1; Path=/a/b"), answer(DEEP, "a=2; Path=/", "e=1; Path=/")],
        (DEEP, "include"), ("b=1; d=1; c=1; a=2; e=1",) * 2),
    "same name, other host, reach or path": (DEEP, [answer(DEEP, "a=1; Path=/", "a=2", "a=3; Domain=site.test; Path=/")],
                                             (DEEP, "include"), ("a=2; a=1; a=3",) * 2),
    # Which requests carry them
    "secure to http": (HOME, [answer(HOME, "a=1; Secure", "b=1")], ("http://site.test/", "include"), ("b=1", "a=1; b=1")),
    "secure from http": (None, [answer("http://site.test/", "a=1; secure", "b=1")], (HOME, "include"), ("b=1", "b=1")),
    "omit": (HOME, [answer(HOME, "a=1"), answer(HOME, "b=1", mode="omit")], (HOME, "omit"), ("", "a=1")),
    "same-origin on its host": (HOME, [answer(HOME, "a=1", mode="same-origin")], (HOME, "same-origin"), ("a=1", "a=1")),
    "same-origin on another host": (HOME, [answer(HOME, "a=1; Domain=site.test"),
                                           answer("https://api.site.test/", "b=1; Domain=site.test", mode="same-origin")],
                                    ("https://api.site.test/", "same-origin"), ("", "a=1")),
    "same-origin by http": (HOME, [answer(HOME, "a=1"), answer("http://site.test/", "b=1", mode="same-origin")],
                            ("http://site.test/", "same-origin"), ("", "a=1")),
    "earlier page of the chain": (None, [answer("https://other.test/", "a=1"), answer(HOME, "b=1")],
                                  (HOME, "include"), ("b=1", "b=1")),
    # What page scripts may do
    "hidden cookie": (HOME, [answer(HOME, "a=1; HttpOnly", "b=1"), write("a=2"), write("a=; max-age=0"), write("c=1; httponly")],
                      (HOME, "include"), ("a=1; b=1", "b=1")),
    "hidden cookie that ended": (HOME, [answer(HOME, "a=1; HttpOnly; Max-Age=1"), after(1), write("a=2")],
                                 (HOME, "include"), ("a=2", "a=2")),
    "script write": (DEEP, [write("a=1"), write("b=1; path=/; domain=site.test; secure"), write("c=1; path=/x"),
                            write("d=1; domain=other.test")],
                     ("https://site.test/a/b/", "include"), ("a=1; b=1", "a=1; b=1")),
}


def test_jar_sends_and_shows_only_what_the_rules_allow(monkeypatch):
    def call(start, steps, request):
        clock = [NOW]
        monkeypatch.setattr(_urlcookie, "_now", lambda: clock[-1])
        jar = _urlcookie.CookieJar(start)
        actions = {"receive": jar.receive, "write": jar.write, "clock": clock.append}
        for action, *given in steps:
            actions[action](*given)
        return jar.header(*request), jar.copy(start or request[0]).shown()

    # GIVEN a page and what its answers and scripts set, WHEN an address is requested and the page reads its cookies
    actual, expected = outcomes(JAR, call)
    # THEN only the matching cookies are sent and shown, in a fixed order
    assert actual == expected, "the jar sends or shows other cookies"


def test_document_of_a_chain_takes_none_of_the_cookies_of_earlier_sites():
    # GIVEN a chain of pages that ended on another site
    chain = _urlcookie.CookieJar()
    chain.receive("https://other.test/", (("Set-Cookie", "a=1"),), "include")
    # WHEN the document of the last page asks both sites
    document = chain.copy(HOME)
    sent = [jar.header("https://other.test/", "include") for jar in (chain, document)]
    # THEN the earlier site gets its cookie only as a page, not as a file of the document
    assert sent == ["a=1", ""], "a document sent a cookie to another site"


def test_copies_share_nothing_until_changes_are_applied(monkeypatch):
    # GIVEN a jar with two cookies, one for ten seconds, and a copy
    monkeypatch.setattr(_urlcookie, "_now", lambda: NOW)
    jar = _urlcookie.CookieJar(HOME)
    jar.receive(HOME, (("Set-Cookie", "a=1"), ("Set-Cookie", "b=1; Max-Age=10")), "include")
    copy = jar.copy()
    # WHEN the copy takes an answer of another site and one of its page that deletes one cookie and adds another
    foreign = copy.receive("https://other.test/", (("Set-Cookie", "d=1"),), "include")
    changes = copy.receive(HOME, (("Set-Cookie", "a=; Max-Age=0"), ("Set-Cookie", "c=1; Secure; HttpOnly")), "include")
    before = jar.header(HOME, "include"), copy.header(HOME, "include")
    jar.apply(changes)
    applied = jar.header(HOME, "include"), jar.count()
    monkeypatch.setattr(_urlcookie, "_now", lambda: NOW + 10)
    # THEN the copy keeps its page, the first jar changes only with `apply`, by the same records, and counts no ended cookie
    assert (foreign, before, applied, jar.count(), changes) == ((), ("a=1; b=1", "b=1; c=1"), ("b=1; c=1", 2), 1, (
        _urlcookie.Cookie("a", "", "site.test", False, "/", False, False, 0.0),
        _urlcookie.Cookie("c", "1", "site.test", False, "/", True, True, None))), "a copy and its jar are not separate"
