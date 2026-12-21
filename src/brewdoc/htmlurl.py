"""Explicit URL acquisition, bounded host requests and frozen HTML snapshots."""

from __future__ import annotations

import codecs
import email.message
import hashlib
import http.client
import ipaddress
import itertools
import json
import math
import os
import re
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import zlib
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit

import truststore

from brewdoc.common import BrewdocError
from brewdoc._standalone import child_command
from brewdoc._html_encoding import _codec, _decode_bytes
from brewdoc._urlcss import MAX_CSS, stylesheet_hrefs
from brewdoc._urlpage import (_RECEIPT_ERROR_LIMIT, PageCheck, _acquisition, _embedded_snapshot, _failed_startup,
                              _page_base, _page_check, _page_refusal, _primary_collapsed, _record_partial, _sheet_url,
                              _snapshot)
from brewdoc._urlpolicy import (_BODY_LIMIT, _SCRIPT_TYPES, _SEARCH_CONTENT_TYPE, URLPolicyError, URLResourceError,
                                URLTimeoutError, _error, _header, _remaining, _request_key, _request_target,
                                _search_body, _validate_url)
from brewdoc import htmltext
from brewdoc.service import (EXIT_FAIL, HTML_ONLY, LINKS_HTML_ONLY, ROUTES, WORKBOOK_ONLY, _html_receipt_route,
                             _line, run)

_AGGREGATE_LIMIT = 32 * 1048576
_REQUEST_LIMIT = 100
_DEFAULT_TIMEOUT = 30.0
_MAX_TIMEOUT = min(threading.TIMEOUT_MAX, (2**31 - 1) / 1000)
_TIMEOUT_RANGE_REASON = "URL timeout exceeds supported clock range (maximum %s seconds)" % _MAX_TIMEOUT
_SOFT_WINDOW = 12.0
_USER_AGENT = "brewdoc URL acquisition"
_ACCEPT = {"html": "text/html,application/xhtml+xml,*/*;q=0.8", "css": "text/css",
           "script": "text/javascript, application/javascript",
           "module": "text/javascript, application/javascript", "api": "*/*"}
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
_CONNECT_ATTEMPTS = 3
_CONNECT_SLICE = 3.0
_V4_DENY = tuple(ipaddress.ip_network(value) for value in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
    "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24",
    "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/3"))
_V6_ALLOW = ipaddress.ip_network("2000::/3")
_V6_DENY = tuple(ipaddress.ip_network(value) for value in (
    "2001::/23", "2001:db8::/32", "2002::/16", "3fff::/20"))
_OFFICE = "application/vnd.openxmlformats-officedocument."
_OPEN = "application/vnd.oasis.opendocument."
_MEDIA = {"text/html": ".html", "application/pdf": ".pdf", _OFFICE + "wordprocessingml.document": ".docx",
          _OFFICE + "presentationml.presentation": ".pptx", _OFFICE + "spreadsheetml.sheet": ".xlsx",
          "application/vnd.ms-excel.sheet.macroenabled.12": ".xlsm",
          "application/vnd.ms-excel.sheet.binary.macroenabled.12": ".xlsb",
          "application/vnd.ms-excel": ".xls", _OPEN + "spreadsheet": ".ods", _OPEN + "text": ".odt",
          _OPEN + "presentation": ".odp", "application/epub+zip": ".epub", "message/rfc822": ".eml",
          "text/plain": ".txt", "text/markdown": ".md", "application/octet-stream": None}
_ZIP = b"PK\x03\x04"
_MAGIC = {".pdf": lambda body: body.startswith(b"%PDF-"),
          ".xls": lambda body: body.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
          **dict.fromkeys((".docx", ".pptx", ".xlsx", ".xlsm", ".xlsb"),
                          lambda body: body.startswith(_ZIP) and b"[Content_Types].xml" in body),
          **dict.fromkeys((".ods", ".odt", ".odp", ".epub"),
                          lambda body: body.startswith(_ZIP) and body[30:38] == b"mimetype")}


def _timeout_seconds(value: int | float) -> float:
    """Validate a finite positive duration within the supported clock range."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BrewdocError("URL timeout must be a finite positive number")
    try:
        seconds = float(value)
    except OverflowError as exc:
        reason = _TIMEOUT_RANGE_REASON if value > 0 else "URL timeout must be a finite positive number"
        raise BrewdocError(reason) from exc
    if not math.isfinite(seconds) or seconds <= 0:
        raise BrewdocError("URL timeout must be a finite positive number")
    if seconds > _MAX_TIMEOUT:
        raise BrewdocError(_TIMEOUT_RANGE_REASON)
    return seconds


def _location(value: str) -> str:
    """Percent-encode Location whitespace and raw header bytes like a browser before validation."""
    try:
        value = value.encode("latin-1").decode("utf-8")
    except UnicodeEncodeError:
        pass
    except UnicodeDecodeError:
        value = "".join(chr(byte) if byte < 0x80 else "%%%02X" % byte for byte in value.encode("latin-1"))
    value = value.translate(dict.fromkeys(map(ord, "\t\n\r"))).strip("".join(map(chr, range(33))))
    return "".join(quote(char, safe="") if ord(char) <= 32 or ord(char) == 127 or char.isspace() else char
                   for char in value)


def _display_url(url: str) -> str:
    """Omit credentials and redact query values and entire fragments for receipts."""
    if (not isinstance(url, str) or len(url.encode("utf-8", "surrogatepass")) > 8192
            or any(ord(char) <= 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF
                   for char in url)):
        return "[invalid URL]"
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc or not parts.hostname:
            return "[invalid URL]"
        host = parts.netloc.rsplit("@", 1)[-1]
        query = "&".join(item.partition("=")[0] + "=[redacted]"
                         if "=" in item else "[redacted]" for item in parts.query.split("&"))
        return urlunsplit((parts.scheme, host, parts.path, query if parts.query else "",
                          "[redacted]" if parts.fragment else ""))
    except ValueError:
        return "[invalid URL]"


def _public_address(address: str) -> bool:
    """Use fixed special-use exclusions, independent of Python's patch classifications."""
    try:
        if "%" in address:
            return False
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    if parsed.version == 4:
        return not any(parsed in network for network in _V4_DENY)
    return parsed in _V6_ALLOW and not any(parsed in network for network in _V6_DENY)


def _dns_lookup(host: str, port: int, deadline: float) -> tuple[str, ...]:
    """Resolve in a terminable child so libc DNS cannot outlive the deadline."""
    try:
        result = subprocess.run(child_command("dns", host, str(port), str(os.getpid())),
                                capture_output=True, timeout=_remaining(deadline), check=False)
    except subprocess.TimeoutExpired as exc:
        raise _error("URL DNS deadline exceeded", "dns", URLTimeoutError) from exc
    except OSError as exc:
        raise _error("URL DNS worker failed", "dns") from exc
    if result.returncode != 0 or len(result.stdout) > 16384:
        raise _error("URL DNS resolution failed", "dns")
    try:
        addresses = json.loads(result.stdout)
    except (ValueError, UnicodeError) as exc:
        raise _error("URL DNS response invalid", "dns") from exc
    if not isinstance(addresses, list) or len(addresses) > 128:
        raise _error("URL DNS address limit exceeded", "dns", URLResourceError)
    return tuple(addresses)


def _resolve(host: str, port: int, deadline: float) -> tuple[str, ...]:
    """Require every DNS candidate to satisfy the same fixed destination policy."""
    try:
        addresses = (str(ipaddress.ip_address(host)),)
    except ValueError:
        addresses = _dns_lookup(host, port, deadline)
    if not addresses or any(not isinstance(value, str) or not _public_address(value)
                            for value in addresses):
        raise _error("URL private or special-use destination refused", "dns", URLPolicyError)
    return tuple(dict.fromkeys(str(ipaddress.ip_address(value)) for value in addresses))


def _interrupt_socket(stream: socket.socket) -> None:
    """Unblock a deadline-expired connect, handshake or response read."""
    try:
        stream.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _connect_failed(deadline: float) -> BrewdocError:
    """Return the retryable TCP-phase error unless the overall deadline already expired."""
    _remaining(deadline)
    return _error("URL connect failed", "connect")


def _connect(url: str, address: str, deadline: float,
             connect_deadline: float | None = None) -> http.client.HTTPConnection:
    """Connect numerically, verify the peer, and retain original TLS hostname checks.
    `connect_deadline` bounds only TCP connect; TLS keeps the overall deadline."""
    parts = urlsplit(url)
    port = 443 if parts.scheme == "https" else 80
    connection = http.client.HTTPConnection(parts.hostname, port, timeout=_remaining(deadline))
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    try:
        stream = socket.socket(family, socket.SOCK_STREAM)
    except OSError as exc:
        raise _connect_failed(deadline) from exc

    watchdog = threading.Timer(max(0, deadline - time.monotonic()), lambda: _interrupt_socket(stream))
    watchdog.daemon = True
    watchdog.start()
    try:
        budget = (connect_deadline or deadline) - time.monotonic()
        if budget <= 0:
            raise _connect_failed(deadline)
        stream.settimeout(budget)
        try:
            stream.connect((address, port))
        except OSError as exc:
            raise _connect_failed(deadline) from exc
        peer = str(ipaddress.ip_address(stream.getpeername()[0]))
        if peer != str(ipaddress.ip_address(address)) or not _public_address(peer):
            raise _error("URL connection peer refused", "connect", URLPolicyError)
        if parts.scheme == "https":
            stream.settimeout(_remaining(deadline))
            context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # OS trust store; never inject_into_ssl()
            context.set_alpn_protocols(["http/1.1"])  # WordPress.com edge answers 403 to a ClientHello without ALPN
            stream = context.wrap_socket(
                stream, server_hostname=parts.hostname, do_handshake_on_connect=False)
            stream.settimeout(_remaining(deadline))
            stream.do_handshake()
        _remaining(deadline)
        connection.sock = stream
        return connection
    except (OSError, ValueError, BrewdocError):
        stream.close()
        connection.close()
        raise
    finally:
        watchdog.cancel()
        watchdog.join()


def _read_response(response, deadline: float, limit: int | None = None) -> tuple[bytes, bytes]:
    """Bound transferred and inflated entity bytes while enforcing response framing."""
    limit = _BODY_LIMIT if limit is None else limit
    headers = tuple(response.getheaders())
    encoding = (_header(headers, "content-encoding") or "identity").lower()
    length = _header(headers, "content-length")
    transfer = _header(headers, "transfer-encoding")
    if transfer and (transfer.lower() != "chunked" or length is not None):
        raise _error("URL response framing refused", "bytes", URLPolicyError)
    if encoding not in ("identity", "gzip"):
        raise _error("URL content encoding refused", "encoding")
    if length is not None and (not re.fullmatch(r"[0-9]+", length) or int(length) > limit):
        raise _error("URL entity byte limit or length invalid", "bytes", URLResourceError)
    entity = bytearray()
    body = bytearray()
    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS) if encoding == "gzip" else None
    while True:
        _remaining(deadline)
        chunk = response.read(min(65536, limit + 1 - len(entity)))
        if not chunk:
            break
        entity.extend(chunk)
        if len(entity) > limit:
            raise _error("URL entity byte limit exceeded", "bytes", URLResourceError)
        try:
            decoded = inflater.decompress(chunk, limit + 1 - len(body)) if inflater else chunk
        except zlib.error as exc:
            raise _error("URL gzip framing invalid", "encoding") from exc
        body.extend(decoded)
        if len(body) > limit or (inflater and inflater.unconsumed_tail):
            raise _error("URL decompressed byte limit exceeded", "bytes", URLResourceError)
    if length is not None and int(length) != len(entity):
        raise _error("URL response length mismatch", "bytes")
    if inflater and (not inflater.eof or inflater.unused_data):
        raise _error("URL gzip framing invalid", "encoding")
    return bytes(entity), bytes(body)


def _candidates(addresses: tuple[str, ...]) -> list[str]:
    """Alternate address families, starting with the first answer's, up to the attempt cap."""
    ipv6 = ":" in addresses[0]
    same = [value for value in addresses if (":" in value) == ipv6]
    other = [value for value in addresses if (":" in value) != ipv6]
    return [value for pair in itertools.zip_longest(same, other) for value in pair if value][:_CONNECT_ATTEMPTS]


def _request(url: str, deadline: float, accept: str, origin: str | None = None,
             requested_with: bool = False, *, search_body: bytes | None = None, limit: int | None = None) -> dict:
    """Perform one pinned request with bounded response buffers and owned cleanup."""
    parts = urlsplit(url)
    candidates = _candidates(_resolve(parts.hostname, 443 if parts.scheme == "https" else 80, deadline))
    connection = None
    watchdog = None
    stage = "connect"
    try:
        for index, address in enumerate(candidates):
            last = index == len(candidates) - 1
            now = time.monotonic()
            # Only a TCP-phase failure moves on, so request bytes are never sent twice.
            try:
                connection = _connect(url, address, deadline, deadline if last else
                                      now + min((deadline - now) / (len(candidates) - index), _CONNECT_SLICE))
                break
            except BrewdocError as exc:
                if last or type(exc) is not BrewdocError or getattr(exc, "acquisition_stage", None) != "connect":
                    raise
        stream = connection.sock

        watchdog = threading.Timer(max(0, deadline - time.monotonic()), lambda: _interrupt_socket(stream))
        watchdog.daemon = True
        watchdog.start()
        target = _request_target(parts)
        headers = {"Host": parts.netloc, "User-Agent": _USER_AGENT, "Accept": accept,
                   "Accept-Encoding": "gzip", "Connection": "close"}
        if origin is not None and origin != "%s://%s" % (parts.scheme, parts.netloc):
            headers["Origin"] = origin
        if requested_with and origin == "%s://%s" % (parts.scheme, parts.netloc):
            headers["X-Requested-With"] = "XMLHttpRequest"
        if search_body is None:
            connection.request("GET", target, headers=headers)
        else:
            headers["Content-Type"] = _SEARCH_CONTENT_TYPE
            connection.request("POST", target, body=search_body, headers=headers)
        response = connection.getresponse()
        stage = "bytes"
        if search_body is not None and 300 <= response.status < 400:
            raise _error("URL search redirect refused", "redirect", URLPolicyError)
        headers = tuple(response.getheaders())
        types = [value.partition(";")[0].strip().lower() for key, value in headers if key.lower() == "content-type"]
        document = accept == _ACCEPT["html"] and len(types) == 1 and _MEDIA.get(types[0], ".html") != ".html"
        entity, body = _read_response(response, deadline, _AGGREGATE_LIMIT if document else limit)
        _remaining(deadline)
        return {"status": response.status, "headers": headers, "entity": entity, "body": body}
    except (OSError, http.client.HTTPException, zlib.error) as exc:
        if isinstance(exc, ssl.SSLError):
            raise _error("URL TLS failed", "tls") from exc
        _remaining(deadline)
        raise _error("URL transport failed", stage) from exc
    finally:
        if watchdog is not None:
            watchdog.cancel()
            watchdog.join()
        if connection is not None:
            connection.close()


def _media_suffix(body: bytes, headers: tuple[tuple[str, str], ...], url: str) -> tuple[str, str | None]:
    """Return the snapshot suffix confirmed by magic bytes and the text charset label."""
    content_type = _header(headers, "content-type")
    if content_type is None:
        raise _error("URL content type missing", "media")
    media = content_type.partition(";")[0].strip().lower()
    if media not in _MEDIA:
        raise _error("URL content type refused", "media")
    suffix = _MEDIA[media]
    if suffix is None:
        message = email.message.Message()
        message["content-disposition"] = _header(headers, "content-disposition") or ""
        try:
            name = message.get_filename() or unquote(urlsplit(url).path.rpartition("/")[2])
        except (TypeError, ValueError) as exc:
            raise _error("URL content disposition refused", "media") from exc
        suffix = PurePosixPath(name).suffix.lower()
        if suffix not in _MAGIC:
            raise _error("URL octet-stream document suffix refused", "media")
    if suffix in _MAGIC and not _MAGIC[suffix](body):
        error = _error("URL %s content does not match its media type" % suffix, "media")
        error.document_suffix = suffix
        raise error
    return suffix, _charset(headers) if suffix in (".html", ".txt", ".md") else None


def _validate_media(body: bytes, headers: tuple[tuple[str, str], ...], kind: str, url: str) -> None:
    """Validate document and script media without applying HTML policy to API data."""
    if kind == "api":
        return
    if kind == "html":
        suffix, label = _media_suffix(body, headers, url)
    else:
        content_type = _header(headers, "content-type")
        if content_type is None:
            raise _error("URL content type missing", "media")
        types = ("text/css",) if kind == "css" else _SCRIPT_TYPES
        if content_type.partition(";")[0].strip().lower() not in types:
            raise _error("URL %s content type refused" % kind, "media")
        suffix, label = None, _charset(headers)
    try:
        if suffix == ".html":
            htmltext._decode_html(body, label)
        elif suffix in (".txt", ".md"):
            _decode_bytes(body, label)
        elif suffix is None and label is not None and _codec(label)[0] != "UTF-8":
            raise BrewdocError("URL resource charset must resolve to UTF-8")
        elif suffix is None:
            body.decode("utf-8")
    except (BrewdocError, UnicodeDecodeError) as exc:
        raise _error("URL %s encoding refused" % kind, "encoding") from exc


def _charset(headers: tuple[tuple[str, str], ...]) -> str | None:
    """Return the one raw Content-Type charset label, or None; a repeated label refuses."""
    parameters = (_header(headers, "content-type") or "").split(";")[1:]
    labels = [value.partition("=")[2] for value in parameters
              if value.partition("=")[0].strip().lower() == "charset"]
    if len(labels) > 1:
        raise _error("URL charset declared more than once", "encoding")
    return labels[0] if labels else None


def _text_snapshot(body: bytes, label: str | None) -> bytes:
    """Freeze a text body as UTF-8; UTF-8 bodies stay byte-identical, others are transcoded."""
    snapshot = _decode_bytes(body, label).encode("utf-8")
    if len(snapshot) > _AGGREGATE_LIMIT:
        raise _error("URL text snapshot byte limit exceeded", "resource", URLResourceError)
    return body if body.removeprefix(codecs.BOM_UTF8) == snapshot else snapshot


def _fetch(url: str, *, deadline: float | None = None, kind: str = "html",
           budget: dict | None = None, origin: str | None = None,
           requested_with: bool = False, search_body: str | None = None) -> dict:
    """Acquire one bounded resource, revalidating every redirect and shared budget."""
    requested = current = _validate_url(url)
    if kind not in _ACCEPT:
        raise _error("URL request kind refused", "url", URLPolicyError)
    if origin is not None:
        normalized_origin = _validate_url(origin)
        origin_parts = urlsplit(normalized_origin)
        if origin_parts.path != "/" or origin_parts.query or origin_parts.fragment:
            raise _error("URL request Origin refused", "url", URLPolicyError)
        origin = "%s://%s" % (origin_parts.scheme, origin_parts.netloc)
    if type(requested_with) is not bool or (requested_with and (kind != "api" or origin is None)):
        raise _error("URL controlled XHR marker refused", "url", URLPolicyError)
    outgoing = None
    if search_body is not None:
        if type(search_body) is not str or kind != "api" or requested_with:
            raise _error("URL search request policy refused", "url", URLPolicyError)
        outgoing = _search_body(current, origin, search_body, _SEARCH_CONTENT_TYPE)
        if outgoing is None:
            raise _error("URL search request policy refused", "url", URLPolicyError)
    deadline = deadline if deadline is not None else time.monotonic() + _DEFAULT_TIMEOUT
    budget = budget if budget is not None else {"accepted_requests": 0, "decoded_bytes": 0}
    redirects = []
    response = None
    try:
        for hop in range(6):
            if kind == "css":
                current = current.partition("#")[0]
                key = _request_key(current)
                if origin != key[0]:
                    raise _error("URL stylesheet origin refused", "url", URLPolicyError)
                cache = budget.setdefault("css_cache", {})
                if key in cache:
                    if cache[key] is None:
                        raise _error("URL stylesheet request repeated", "redirect", URLPolicyError)
                    for alias in redirects:
                        cache[_request_key(alias)] = cache[key]
                    return cache[key]
                cache[key] = None
            if outgoing is None:
                _remaining(deadline)
            if budget["accepted_requests"] >= _REQUEST_LIMIT:
                raise _error("URL request count limit exceeded", "resource", URLResourceError)
            if outgoing is not None:
                if budget["decoded_bytes"] + len(outgoing) > _AGGREGATE_LIMIT:
                    raise _error("URL aggregate byte limit exceeded", "resource", URLResourceError)
                _remaining(deadline)
                budget["decoded_bytes"] += len(outgoing)
            budget["accepted_requests"] += 1
            cap = _AGGREGATE_LIMIT if kind == "html" else _BODY_LIMIT
            if kind == "css":
                cap = MAX_CSS - budget.get("css_bytes", 0)
                response = _request(current, deadline, _ACCEPT[kind], origin, limit=cap)
                budget["css_bytes"] = MAX_CSS - cap + len(response["body"])
            elif outgoing is not None:
                response = _request(current, deadline, _ACCEPT[kind], origin, search_body=outgoing)
            else:
                response = _request(current, deadline, _ACCEPT[kind], origin,
                                    requested_with and origin == "%s://%s" % urlsplit(current)[:2])
            if len(response["entity"]) > cap or len(response["body"]) > cap:
                raise _error("URL response byte limit exceeded", "bytes", URLResourceError)
            budget["decoded_bytes"] += len(response["body"])
            if budget["decoded_bytes"] > _AGGREGATE_LIMIT:
                raise _error("URL aggregate byte limit exceeded", "resource", URLResourceError)
            if outgoing is not None and 300 <= response["status"] < 400:
                raise _error("URL search redirect refused", "redirect", URLPolicyError)
            if response["status"] in _REDIRECTS:
                location = _header(response["headers"], "location")
                if not location:
                    raise _error("URL redirect target refused", "redirect", URLPolicyError)
                if hop == 5:
                    raise _error("URL redirect limit exceeded after 5 hops (last status %d)" % response["status"],
                                 "redirect", URLPolicyError)
                try:
                    target = _validate_url(urljoin(current, _location(location)))
                except (BrewdocError, ValueError) as exc:
                    raise _error("URL redirect target refused", "redirect", URLPolicyError) from exc
                if urlsplit(current).scheme == "https" and urlsplit(target).scheme != "https":
                    raise _error("URL HTTPS downgrade refused", "redirect", URLPolicyError)
                redirects.append(current)
                current = target
                continue
            if kind == "html" and not 200 <= response["status"] < 300:
                check = None
                if htmltext._SUPPORTED_RUNTIME and htmltext.LexborHTMLParser is not None:
                    try:
                        source = htmltext._decode_html(response["body"], _charset(response["headers"]))[0]
                        check = _page_check(source, current, response["headers"],
                                            blocked=response["status"]).kind
                    except BrewdocError:
                        pass  # An undecodable error page keeps the plain status refusal.
                if check in (None, "shell"):
                    raise _error("URL HTTP status refused: %d" % response["status"], "status")
                raise _page_refusal(check, response["status"])
            if 200 <= response["status"] < 300:
                _validate_media(response["body"], response["headers"], kind, current)
            excluded = {"connection", "transfer-encoding", "content-encoding", "content-length",
                        "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "upgrade"}
            response["headers"] = (tuple((key, value) for key, value in response["headers"]
                                         if key.lower() not in excluded)
                                   + (("Content-Length", str(len(response["body"]))),))
            response.update({"requested_url": requested, "final_url": current,
                             "entity_sha256": hashlib.sha256(response["entity"]).hexdigest(),
                             "body_sha256": hashlib.sha256(response["body"]).hexdigest(),
                             "redirects": tuple(redirects)})
            if kind == "css":
                for resource in (*redirects, current):
                    cache[_request_key(resource)] = response
            return response
    except BrewdocError as exc:
        exc.resource_url = current
        exc.http_status = None if response is None else response["status"]
        exc.redirect_count = len(redirects)
        raise


def _stylesheets(parser, final_url: str, budget: dict, deadline: float, scripting: bool) -> dict | None:
    """Return absent, incomplete (empty) or complete first-party styles for this page."""
    hrefs = stylesheet_hrefs(parser, scripting=scripting)
    if hrefs is None:
        return {}
    if not hrefs:
        return None
    base = _page_base(parser, final_url)
    origin = "%s://%s" % urlsplit(final_url)[:2]
    sheets = {}
    for href in hrefs:
        key = _sheet_url(base, href)
        if not key or key[0] != origin:
            return {}
        sheets.setdefault(key, urljoin(base, href))
        if len(sheets) > 4:
            return {}
    now = time.monotonic()
    stop = now + min(1.0, (deadline - now) / 4)
    try:
        for key, url in sheets.items():
            reply = _fetch(url, kind="css", deadline=stop, budget=budget, origin=origin)
            if not 200 <= reply["status"] < 300:
                return {}
            sheets[key] = reply["body"].decode("utf-8-sig")
    except BrewdocError:
        return {}
    return sheets


def _run_url(url: str, out=None, *, render_js: bool | str | None = False, sheets=None, fetch_css: bool = False,
             artifact_outputs=None, timeout: int | float = _DEFAULT_TIMEOUT,
             article: bool = False, body_only: bool = False, links: bool = True) -> tuple[int, dict, str]:
    """Acquire a frozen URL snapshot, then reuse local conversion and output transactions.
    Implicit Auto restricts requests to GET and delays engine checks until a shell needs scripts."""
    implicit = render_js == "implicit"
    if implicit:
        render_js = "auto"
    known = type(render_js) is bool or render_js in (None, "auto", "always")
    render_js = {True: "always", False: None}.get(render_js, render_js) if known else None
    acquisition = _acquisition(render_js == "always") | {"render_js": render_js}
    requested = url
    suffix = ".html"
    stage = "timeout"
    final_url = None
    budget = {"accepted_requests": 0, "decoded_bytes": 0}
    try:
        acquisition["timeout_seconds"] = _timeout_seconds(timeout)
        javascript = {key: value for key, value in _acquisition(True).items()
                      if key in ("mode", "engine", "unsupported_resources")} | {
            "soft_window_seconds": min(_SOFT_WINDOW, acquisition["timeout_seconds"] / 2),
            "soft_window_origin": "request"}
        if render_js == "always":
            acquisition.update(javascript)
        started = time.monotonic()
        deadline = started + acquisition["timeout_seconds"]
        stage = "options"
        if not known:
            raise BrewdocError('render_js must be None, False, True, "auto" or "always"')
        if type(fetch_css) is not bool:
            raise BrewdocError("fetch_css must be True or False")
        if sheets is not None or artifact_outputs:
            raise BrewdocError(WORKBOOK_ONLY)
        stage = "url"
        requested = _validate_url(url)
        if not render_js:
            requested = urlunsplit(urlsplit(requested)._replace(fragment=""))
        url_hash = hashlib.sha256(requested.encode("utf-8")).hexdigest()
        acquisition.update({"requested_url": _display_url(requested), "url_sha256": url_hash})
        stage = "prerequisites"
        if render_js and not implicit:
            from brewdoc import htmljs
            htmljs._check_runtime(deadline=deadline)
        stage = "connect"
        response = _fetch(requested, deadline=deadline, budget=budget)
        final_url = response["final_url"]
        acquisition.update({"final_url": _display_url(final_url), "http_status": response["status"],
                            "redirect_count": len(response["redirects"])})
        acquisition["response"] = {"entity_bytes": len(response["entity"]),
                                   "entity_sha256": response["entity_sha256"],
                                   "body_bytes": len(response["body"]),
                                   "body_sha256": response["body_sha256"]}
        suffix, label = _media_suffix(response["body"], response["headers"], final_url)
        if suffix != ".html":
            if article or not links:
                stage = "options"
                raise BrewdocError(HTML_ONLY if article else LINKS_HTML_ONLY)
            stage = "encoding"
            snapshot = _text_snapshot(response["body"], label) if suffix in (".txt", ".md") else response["body"]
            del response
            acquisition["capture_status"] = "not_applied" if render_js == "always" else "static"
            snapshot_kind = "document"
        else:
            stage = "prerequisites"
            if not htmltext._SUPPORTED_RUNTIME or htmltext.LexborHTMLParser is None:
                raise BrewdocError("URL HTML parser unavailable")
            stage = "encoding"
            source, acquisition["charset"], acquisition["charset_source"] = htmltext._decode_html(
                response["body"], label)
            stage = "challenge"
            styles = None
            check = _page_check(source, final_url, response["headers"], render_js=render_js,
                                scripting=render_js == "always")
            if fetch_css and check.kind in (None, "shell") and re.search("<link", source, re.I):
                parser = htmltext.LexborHTMLParser(source)
                scripting = render_js == "always" or (render_js == "auto" and check.kind == "shell")
                budget["css_cache"] = dict.fromkeys(map(_request_key, (*response["redirects"], final_url)))
                styles = _stylesheets(parser, final_url, budget, deadline, scripting)
                if styles:
                    check = _page_check(source, final_url, response["headers"], render_js=render_js, sheets=styles,
                                        parser=parser, scripting=scripting)
                del parser
            csp = any(key.lower() == "content-security-policy" for key, _ in response["headers"])
            del response
            if check.kind not in (None, "shell"):
                raise _page_refusal(check.kind, acquisition["http_status"])
            static = source
            route_url = final_url
            run_scripts = render_js == "always" or (render_js == "auto" and check.kind == "shell")
            snapshot_kind = "static_html"
            acquisition["capture_status"] = "static"
            capture = None
            if run_scripts and implicit:
                from brewdoc import htmljs
                stage = "prerequisites"
                try:
                    htmljs._check_runtime(deadline=deadline)
                except URLTimeoutError:
                    capture = htmljs._initial_capture(source, 0.0)
                except htmljs.JSUnavailableError:
                    run_scripts = False
                    check = _page_check(source, final_url, (), sheets=styles, require_content=True)
                    if check.kind not in (None, "shell"):
                        raise _page_refusal(check.kind, acquisition["http_status"])
                    _record_partial(acquisition, "javascript_unavailable", acquisition["final_url"])
            if run_scripts:
                stage = "javascript"
                acquisition.update(javascript)

                def fetch(request: dict) -> dict:
                    """Revalidate the finite parent request before guarded acquisition."""
                    if isinstance(request, dict) and request.get("method") == "POST":
                        if (implicit or request.get("kind") != "api" or type(request.get("body")) is not str
                                or request.get("origin") != "https://hn.algolia.com"
                                or htmljs._origin(final_url) != "https://hn.algolia.com"
                                or request.get("requested_with") is not False
                                or request.get("headers") or request.get("body_present")
                                or request.get("content_type") != _SEARCH_CONTENT_TYPE):
                            raise URLPolicyError("URL search request policy refused")
                        return _fetch(request["url"], deadline=deadline, kind="api", budget=budget,
                                      origin=request["origin"], search_body=request["body"])
                    if (not isinstance(request, dict) or request.get("kind") not in ("script", "module", "api")
                            or request.get("method", "GET") != "GET" or request.get("body_present")
                            or request.get("headers")):
                        raise URLPolicyError("URL child request policy refused")
                    return _fetch(request["url"], deadline=deadline, kind=request["kind"], budget=budget,
                                  origin=request.get("origin"), requested_with=request.get("requested_with", False))

                soft_window = max(0.0, started + acquisition["soft_window_seconds"] - time.monotonic())
                if capture is None:
                    try:
                        capture = htmljs.render(source, final_url, fetch, deadline, soft_window=soft_window,
                                                **({"content_targets": check.targets} if check.targets else {}))
                    except URLTimeoutError:
                        capture = htmljs._initial_capture(source, soft_window)
                snapshot_kind = capture.get("snapshot_kind", "javascript_dom")
                route_url = capture.get("route_url", final_url)
                source = capture["html"]
                acquisition["capture_status"] = ("settled" if capture.get("capture_status") == "settled"
                                                  else "partial")
                version = htmljs.QUICKJS_ENGINE if os.name == "nt" else htmljs.QUICKJS_PACKAGE
                acquisition["engine"].update({"version": version, "dom_version": htmljs.LINKEDOM_VERSION})
                errors = capture.get("errors", [])
                acquisition["error_count"] = capture.get("error_count", len(errors))
                acquisition["errors"] = [{"category": error.get("category", "script"),
                                           "resource_url": _display_url(error["resource_url"])
                                           if error.get("resource_url") else None}
                                          for error in htmljs._capture_errors(errors, _RECEIPT_ERROR_LIMIT)]
                acquisition["pending"] = capture["pending"]
                acquisition["counts"].update(capture["counts"])
                if csp:
                    _record_partial(acquisition, "csp_policy_unsupported")
                del capture
                rendered_styles = styles.copy() if styles else styles
                before, check = check, _page_check(
                    source, final_url, (), before=check, sheets=rendered_styles, scripting=True, route_url=route_url,
                    require_content=implicit and snapshot_kind == "initial_html_timeout_fallback")
                if check.kind not in (None, "shell"):
                    raise _page_refusal(check.kind, acquisition["http_status"], rendered=True)
                if (snapshot_kind == "javascript_dom" and route_url == final_url and rendered_styles == styles
                        and (_primary_collapsed(before, check, static, source)
                             or check.kind is None and _failed_startup(acquisition, before, check))):
                    source, check = static, PageCheck()
                    snapshot_kind = "initial_html_content_fallback"
                    _record_partial(acquisition, snapshot_kind)
                else:
                    styles = rendered_styles
            if check.kind:  # The last capture is still a shell: convert static embedded data or refuse.
                if not (source := _embedded_snapshot(static)):
                    if implicit and acquisition["engine"] is None:
                        raise BrewdocError("JavaScript runtime unavailable")
                    raise _page_refusal(check.kind, acquisition["http_status"],
                                        rendered=acquisition["engine"] is not None)
                _record_partial(acquisition, "javascript_required", acquisition["final_url"])
                snapshot_kind = "embedded_data"
            del static
            stage = "snapshot"
            scripted = snapshot_kind == "javascript_dom"
            snapshot, base = _snapshot(source, final_url, sheets=styles, scripting=scripted,
                                       route_url=route_url if scripted else None)
            del source
            if styles:
                acquisition["unsupported_resources"].remove("stylesheets")
            elif styles is not None:
                _record_partial(acquisition, "stylesheet_unavailable")
            acquisition["effective_base_url"] = _display_url(base)
        acquisition["snapshot"] = {"kind": snapshot_kind,
                                    "bytes": len(snapshot), "sha256": hashlib.sha256(snapshot).hexdigest()}
        acquisition["counts"]["requests"] = budget["accepted_requests"]
        stage = "conversion"
        with tempfile.TemporaryDirectory(prefix="brewdoc-url-") as folder:
            path = Path(folder) / ("url-%s%s" % (url_hash[:16], suffix))
            path.write_bytes(snapshot)
            del snapshot
            code, receipt, markdown = run(
                path, out, article=article, body_only=body_only, links=links,
                _inspection_source={"snapshot": acquisition["snapshot"],
                                    "requested_url": acquisition["requested_url"],
                                    "final_url": acquisition["final_url"]})
        if code != 0:
            stage = "output" if receipt["reason"].startswith("output write failed:") else "conversion"
            receipt["reason"] = "URL snapshot conversion or output refused"
            acquisition["capture_status"] = "refused"
            acquisition["refusal_stage"] = stage
        elif acquisition["capture_status"] == "partial":
            receipt["reason"] += ". Partial page capture. Some content may be missing."
    except (BrewdocError, OSError, ValueError, ImportError) as exc:
        stage = getattr(exc, "acquisition_stage", stage)
        acquisition["capture_status"] = "refused"
        acquisition["refusal_stage"] = stage
        acquisition["counts"]["requests"] = budget["accepted_requests"]
        if final_url is None:
            acquisition.update({"http_status": getattr(exc, "http_status", None),
                                "redirect_count": getattr(exc, "redirect_count", 0)})
        resource_url = getattr(exc, "resource_url", None) or (final_url if stage != "options" else None)
        acquisition["errors"] = [{"category": stage, "resource_url": resource_url and _display_url(resource_url)}]
        acquisition["error_count"] = 1
        acquisition["challenge"] = getattr(exc, "challenge", None)
        shown = stage in ("options", "status", "redirect", "challenge", "javascript_required") or (
            stage == "timeout" and acquisition["timeout_seconds"] is None)
        reason = str(exc) if shown else "URL acquisition refused during %s" % stage
        suffix = getattr(exc, "document_suffix", suffix)
        route = _html_receipt_route(article, links) if suffix == ".html" else ROUTES[suffix]
        code, receipt, markdown = EXIT_FAIL, _line(route, False, reason, "url" + suffix), ""
    receipt.update({"source": _display_url(requested), "receipt_schema": "brewdoc.receipt/2",
                    "acquisition": acquisition})
    return code, receipt, markdown
