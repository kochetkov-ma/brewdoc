"""URL acquisition rules shared with the JavaScript worker: standard library and common only."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import time
from urllib.parse import parse_qsl, quote, urlsplit, urlunsplit

from brewdoc import __version__
from brewdoc.common import BrewdocError

# Every request names this client, and page scripts read it from `navigator.userAgent`.
_USER_AGENT = "Mozilla/5.0 (compatible; BrewDoc/%s)" % __version__.rpartition(".")[0]
_BODY_LIMIT = 8 * 1048576
_HEADER_LIMIT = 16 * 1024
_SEARCH_KEY_SHA256 = "3f95312b20bf7c1216841a364f20f791c979bf845e00ccb7ba516d45d616ad47"
_SEARCH_CONTENT_TYPE = "application/x-www-form-urlencoded"
# The only script stops that keep the acquired HTML, with the snapshot kind and error category of each.
QUOTA_LABELS = {"storage": "initial_html_storage_fallback", "timers": "initial_html_timer_fallback",
                "jobs": "initial_html_job_fallback", "script_size": "initial_html_script_size_fallback"}
# Headers whose identical copies mean one value; repeated framing or encoding headers stay ambiguous.
_REPEATABLE = frozenset({"content-type", "content-length", "content-disposition", "location"})
# Headers that name a user, the sender, the connection or another method. A page never sets them.
_NEVER = re.compile(
    r"(?:set-)?cookie2?|authorization|proxy-.*|sec-.*|access-control-.*|host|origin|referer|user-agent|forwarded|"
    r"x-forwarded-.*|x-real-ip|via|connection|keep-alive|content-length|transfer-encoding|upgrade|te|trailer|expect|"
    r"date|dnt|accept-(?:charset|encoding)|x-http-method(?:-override)?|x-method-override")
_NO_CREDENTIAL = re.compile(r"\s*(?:(?:basic|bearer|jwt|token)\s*)?(?:null|undefined)?\s*", re.I)
# Values that a browser sends to another site without asking it; every other header needs its permission.
_LANGUAGE = re.compile(r"[0-9A-Za-z *,.;=-]{0,128}")
_UNASKED = {"accept": re.compile(r"""[^"():<>?@\[\\\]{}]{0,128}"""), "accept-language": _LANGUAGE,
            "content-language": _LANGUAGE,
            # Forms and plain text with any parameters, but no unsafe byte.
            "content-type": re.compile(r"""(?=.{0,128}\Z)[ \t]*(?:application/x-www-form-urlencoded|multipart/form-data|text/plain)"""
                                       r"""[ \t]*(?:;[^\x00-\x08\n-\x1f\x7f"():<>?@\[\\\]{}]*)?""", re.ASCII | re.I)}
# WHATWG MIME Sniffing JavaScript MIME type essences.
_SCRIPT_TYPES = frozenset({"application/ecmascript", "application/javascript", "application/x-ecmascript",
                           "application/x-javascript", "text/ecmascript", "text/javascript", "text/javascript1.0",
                           "text/javascript1.1", "text/javascript1.2", "text/javascript1.3", "text/javascript1.4",
                           "text/javascript1.5", "text/jscript", "text/livescript", "text/x-ecmascript",
                           "text/x-javascript"})
# Consume comments and quoted literals before matching statements, both here and in QuickJS.
_WRITES = re.compile(
    r"""//[^\r\n\u2028\u2029]*|/\*[\s\S]*?(?:\*/|$)|"""
    + ''.join(rf"""{q}[^{q}\\]*(?:\\[\s\S][^{q}\\]*)*(?:{q}|$)|""" for q in "'\"`")
    + r"""(?:^|[;{]|=>)\s*document\.(?=(?:(getElementById|querySelector)\s*\(\s*(['"`])"""
      r"""([#.]?[A-Za-z_][A-Za-z0-9_-]{0,255})\2\s*\)\s*\.(innerHTML|textContent|innerText)\s*\+?=(?!=)|write(?:ln)?\s*\()"""
      r"""(?!\s*(?:null|"\s*"|'\s*'|`\s*`)\s*(?:$|[;)}\r\n\u2028\u2029]))"""
      r"""(?:\s*['"`]\s*<([A-Za-z][A-Za-z0-9]*)(?=[\s>]))?)""")
_CONTENT_TAGS = frozenset('article section main div p span h1 h2 h3 h4 h5 h6 ul ol li table tr blockquote'.split())
_BINDING = re.compile(
    r"""const\s+([A-Za-z_$][\w$]{0,63})\s*=\s*document\.(getElementById|querySelector)\s*\(\s*"""
    r"""(['"\x60])([#.]?[A-Za-z_][A-Za-z0-9_-]{0,255})\3\s*\)\s*;\s*""", re.ASCII)
_ASSIGNMENT = (
    r"""(?P<name>[A-Za-z_$][\w$]{0,63})\s*\.(?P<prop>innerHTML|innerText|textContent)\s*\+?=\s*"""
    r"""(?P<literal>"[^"\\\r\n]+"|'[^'\\\r\n]+'|\x60[^\x60\\$]+\x60)""")
_IMMEDIATE = re.compile(_ASSIGNMENT + r"\s*(?:;\s*|$)", re.ASCII)
_SCHEDULED = re.compile(
    r"(?P<call>setTimeout|queueMicrotask)\s*\(\s*(?P<callback>(?:function\s*\(\s*\)\s*(?=\{)|\(\s*\)\s*=>\s*)"
    r"(?P<block>\{\s*)?" + _ASSIGNMENT + r"(?(block)\s*(?:;\s*)?\}))\s*"
    r"(?P<delay>,\s*\d{1,10}\s*)?\)\s*(?:;\s*|$)", re.ASCII)


class URLPolicyError(BrewdocError):
    """Refuse a destination or connection that violates acquisition containment."""


class URLSyntaxError(URLPolicyError):
    """Refuse a URL that cannot be parsed or fails syntax validation."""


class URLResourceError(BrewdocError):
    """Refuse exhausted acquisition budgets without returning partial data."""


class URLQuotaError(URLResourceError):
    """Stop scripts at one page quota; the acquired HTML stays usable, unlike after any other refusal."""

    def __init__(self, message: str, quota: str):
        """Accept only a quota that has its own partial label."""
        super().__init__(message)
        self.quota = quota
        self.label = QUOTA_LABELS[quota]


class URLPermissionError(BrewdocError):
    """Fail one page request that its server does not permit to other sites."""


class URLTimeoutError(BrewdocError):
    """Stop acquisition on a trusted loading deadline without accepting half bodies."""


def _error(message: str, stage: str, kind: type[BrewdocError] = BrewdocError, *values: object) -> BrewdocError:
    """Attach a trusted refusal stage and its listed cause; `values` never come from the page."""
    error = kind(message % values if values else message)
    error.acquisition_stage = stage
    error.cause = message
    return error


def _failure(error: BrewdocError) -> tuple[type[BrewdocError], str, dict]:
    """Keep what a refusal says, without the frames and bodies that the exception itself holds."""
    return type(error), str(error), vars(error).copy()


def _failed_again(kind: type[BrewdocError], text: str, details: dict) -> BrewdocError:
    """Return a new exception for a kept refusal; `__init__` stays out, because its arguments differ by class."""
    error = kind.__new__(kind, text)
    vars(error).update(details)
    return error


def _remaining(deadline: float) -> float:
    """Return the next blocking-operation budget, refusing an expired watchdog."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise _error("URL deadline exceeded", "timeout", URLTimeoutError)
    return remaining


def _plain_path(path: str) -> str:
    """Remove dot segments, also percent-encoded ones, as the WHATWG URL Standard does for `http`."""
    if "/." not in path and "/%2" not in path:
        return path or "/"
    kept = []
    for segment in path.split("/")[1:]:
        name = re.sub("%2e", ".", segment, flags=re.I) if len(segment) <= 6 else segment
        if name == ".." and kept:
            kept.pop()
        if name not in (".", ".."):
            kept.append(segment)
    # A dot segment at the end names a folder, so its slash stays.
    return "/" + "/".join(kept + [""] * (name in (".", "..")))


def _validate_url(url: str) -> str:
    """Canonicalize one unambiguous HTTP(S) URL without changing its query values."""
    if (not isinstance(url, str) or not url or len(url.encode("utf-8", "surrogatepass")) > 8192
            or any(ord(char) <= 32 or ord(char) == 127 or char.isspace()
                   or 0xD800 <= ord(char) <= 0xDFFF for char in url)
            or "\\" in url or re.search(r"%(?![0-9A-Fa-f]{2})", url)):
        raise URLSyntaxError("URL syntax refused")
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise URLPolicyError("URL scheme refused")
        if "@" in parts.netloc:
            raise URLPolicyError("URL credentials refused")
        host = parts.hostname
        port = parts.port
        expected = 443 if parts.scheme == "https" else 80
        if not host or "%" in host or host.endswith(".."):
            raise URLPolicyError("URL host refused")
        if parts.netloc.endswith(":") or port not in (None, expected):
            raise URLPolicyError("URL port refused")
        if ":" in host:
            host = "[%s]" % ipaddress.IPv6Address(host).compressed
        else:
            host = host.rstrip(".").encode("idna").decode("ascii").lower()
            if not host or len(host) > 253 or any(not re.fullmatch(
                    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in host.split(".")):
                raise URLPolicyError("URL host refused")
            if re.fullmatch(r"[0-9.]+", host) or host.startswith("0x"):
                host = str(ipaddress.IPv4Address(host))
        explicit_port = parts.netloc.rsplit(":", 1)[-1]
        if port is not None and explicit_port != str(expected):
            raise URLPolicyError("URL port refused")
        return urlunsplit((parts.scheme, host, _plain_path(parts.path), parts.query, parts.fragment))
    except (ValueError, UnicodeError) as exc:
        raise URLSyntaxError("URL host refused") from exc


def _browser_target(value: str) -> str:
    """Percent-encode whitespace in a redirect target like a browser before validation."""
    value = value.translate(dict.fromkeys(map(ord, "\t\n\r"))).strip("".join(map(chr, range(33))))
    return "".join(quote(char, safe="") if ord(char) <= 32 or ord(char) == 127 or char.isspace() else char
                   for char in value)


def _header(headers: tuple[tuple[str, str], ...], name: str) -> str | None:
    """Reject ambiguous policy headers instead of selecting an arbitrary value."""
    values = [value.strip() for key, value in headers if key.lower() == name]
    if name in _REPEATABLE:
        values = list(dict.fromkeys(values))
    if len(values) > 1:
        stage = ("media" if name in ("content-type", "content-disposition")
                 else "redirect" if name == "location" else "bytes")
        raise _error("URL duplicate %s header refused", stage, URLPolicyError, name)
    return values[0] if values else None


def _names_nobody(name: str, value: object) -> bool:
    """Tell whether a page without a signed-in user sends this: an `Authorization` that is empty or says only `Bearer null`."""
    return name.lower() == "authorization" and type(value) is str and _NO_CREDENTIAL.fullmatch(value) is not None


def _refused_header(headers: dict[str, object]) -> str | None:
    """Return the first header that a page may not set, by its lower-case name or by the form of its value.
    Too many headers together give an empty name."""
    for name, value in headers.items():
        # Many servers read `_`, and some read any other sign in a name, as `-`.
        if (not re.fullmatch(r"[!#$%&'*+.^_`|~0-9a-z-]{1,64}", name) or _NEVER.fullmatch(re.sub("[^0-9a-z]", "-", name))
                or type(value) is not str or not re.fullmatch(r"[\t\x20-\x7e]{0,1024}", value)):
            return name
    return "" if sum(len(name) + len(value) for name, value in headers.items()) > _HEADER_LIMIT else None


def _needs_permission(headers: dict[str, str]) -> list[str]:
    """Return the sorted headers that another site must permit before they are sent to it."""
    return sorted(name for name, value in headers.items()
                  if name not in _UNASKED or not _UNASKED[name].fullmatch(value))


def _permits(status: int, headers: tuple[tuple[str, str], ...], origin: str, names: list[str],
             credentials: bool = False) -> bool:
    """Read the answer to a CORS preflight. For a request with credentials it must name all, and `*` permits nothing."""
    try:
        allowed = _header(headers, "access-control-allow-origin")
        if credentials and (allowed == "*" or _header(headers, "access-control-allow-credentials") != "true"):
            return False
    except URLPolicyError:
        return False
    listed = {item.strip().lower() for key, value in headers if key.lower() == "access-control-allow-headers"
              for item in value.split(",")}
    return 200 <= status < 300 and allowed in ("*", origin) and ("*" in listed and not credentials or listed.issuperset(names))


def _search_body(url: str, origin: str | None, body: str, content_type: str) -> bytes | None:
    """Validate the public search profile without rewriting its original body."""
    parts = urlsplit(url)
    if (origin != "https://hn.algolia.com" or parts.scheme != "https"
            or parts.hostname != "uj5wyc0l7x-dsn.algolia.net" or parts.port not in (None, 443)
            or parts.path != "/1/indexes/Item_dev/query" or parts.fragment
            or parts.username is not None or parts.password is not None
            or content_type != _SEARCH_CONTENT_TYPE):
        return None
    try:
        pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True, errors="strict")
    except (ValueError, UnicodeError):
        return None
    parameters = dict(pairs)
    if (len(pairs) != 3 or set(parameters) != {
            "x-algolia-agent", "x-algolia-application-id", "x-algolia-api-key"}
            or parameters["x-algolia-application-id"] != "UJ5WYC0L7X"
            or hashlib.sha256(parameters["x-algolia-api-key"].encode("utf-8")).hexdigest() != _SEARCH_KEY_SHA256):
        return None
    agent = parameters["x-algolia-agent"]
    if not agent or len(agent) > 512 or any(not 32 <= ord(character) <= 126 for character in agent):
        return None
    try:
        encoded = body.encode("utf-8", "strict")
    except UnicodeError:
        return None
    if len(encoded) > 16384:
        raise _error("URL search body byte limit exceeded", "resource", URLResourceError)

    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        """Reject duplicate JSON keys before schema validation."""
        value = dict(pairs)
        if len(value) != len(pairs):
            raise ValueError("duplicate search field")
        return value

    try:
        fields = json.loads(body, object_pairs_hook=unique_object)
    except RecursionError as exc:
        raise _error("URL search body depth limit exceeded", "resource", URLResourceError) from exc
    except ValueError:
        return None
    entries = 0
    pending = [(fields, 0)]
    while pending:
        value, depth = pending.pop()
        if depth > 4:
            raise _error("URL search body depth limit exceeded", "resource", URLResourceError)
        if isinstance(value, list):
            entries += len(value)
            if entries > 256:
                raise _error("URL search array entry limit exceeded", "resource", URLResourceError)
            pending.extend((child, depth + 1) for child in value)
        elif isinstance(value, dict):
            pending.extend((child, depth + 1) for child in value.values())
    integers = ("page", "hitsPerPage", "minWordSizefor1Typo", "minWordSizefor2Typos", "minProximity")
    booleans = ("advancedSyntax", "ignorePlurals", "clickAnalytics", "getRankingInfo")
    arrays = ("analyticsTags", "numericFilters", "tagFilters", "restrictSearchableAttributes")
    if (type(fields) is not dict
            or set(fields) != {*integers, *booleans, *arrays, "query", "queryType", "typoTolerance"}
            or type(fields["query"]) is not str
            or any(type(fields[name]) is not int or fields[name] < 0 for name in integers)
            or fields["hitsPerPage"] == 0
            or any(type(fields[name]) is not bool for name in booleans)
            or fields["queryType"] not in ("prefixLast", "prefixNone")
            or not (type(fields["typoTolerance"]) is bool or fields["typoTolerance"] in ("min", "strict"))):
        return None
    for name in arrays:
        if type(fields[name]) is not list:
            return None
        pending = list(fields[name])
        while pending:
            value = pending.pop()
            if type(value) is str:
                continue
            if type(value) is list and name in ("numericFilters", "tagFilters"):
                pending.extend(value)
            else:
                return None
    return encoded


def _request_target(parts) -> str:
    """Join by hand, because `urlunsplit` puts two more slashes before a path that starts with two."""
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    return path + "?" * bool(parts.query) + quote(parts.query, safe="/%?:@!$&'()*+,;=-._~")


def _request_key(url: str) -> tuple[str, str]:
    """Use the exact origin and wire target of an already validated URL."""
    parts = urlsplit(url)
    return "%s://%s" % parts[:2], _request_target(parts)


def _script_kind(media, nomodule):
    """Keep initial detection and worker execution on the same module-capable policy."""
    kind = (media or '').strip('\t\n\f\r ').lower()
    if kind == 'module':
        return 'module'
    return 'script' if not nomodule and (not kind or kind in _SCRIPT_TYPES) else None


def _stored_writes(source: str) -> list[tuple[str, str]]:
    """Accept only complete inline scripts of literal bindings and straight-line updates."""
    if len(source) > 16384 or 'const' not in source:
        return []
    source = source.strip()
    bindings = {}
    updates = []
    pos = 0
    while match := _BINDING.match(source, pos):
        name, method, _, selector = match.groups()
        if (len(bindings) == 16 or name in bindings or name in ('document', 'setTimeout', 'queueMicrotask')
                or (method == 'getElementById') == selector.startswith(('#', '.'))):
            return []
        bindings[name] = '#' + selector if method == 'getElementById' else selector
        pos = match.end()
    while bindings and pos < len(source):
        match = _IMMEDIATE.match(source, pos) or _SCHEDULED.match(source, pos)
        if not match or match['name'] not in bindings or len(updates) == 16:
            return []
        value = match['literal'][1:-1].strip()
        if not value:
            return []
        if match['prop'] == 'innerHTML':
            tag = re.match(r'<([A-Za-z][A-Za-z0-9]*)(?=[\s>])', value)
            if not tag or tag[1].lower() not in _CONTENT_TAGS:
                return []
        callback = ''
        if match.re is _SCHEDULED:
            if match['call'] == 'setTimeout':
                callback = match['callback']
            elif match['delay']:
                return []
        updates.append((bindings[match['name']], callback))
        pos = match.end()
    return updates
