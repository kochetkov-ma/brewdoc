"""Capture the finite installed JavaScript subset in an isolated child."""

import contextlib
import importlib.metadata
import ctypes
import json
import math
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from multiprocessing.connection import Connection
from urllib.parse import urljoin, urlsplit

from .common import BrewdocError
from ._standalone import child_command
from ._urljs import LINKEDOM_VERSION, QUICKJS_ENGINE, QUICKJS_PACKAGE

_ENGINE = f'QuickJS-ng {QUICKJS_ENGINE}'
_DOM_BUNDLE = f'LinkeDOM {LINKEDOM_VERSION}'
BYTE_LIMIT = 8 * 1048576
IPC_LIMIT = 18 * 1048576
PROCESS_LIMIT = 256 * 1048576
SETTLE_MS = 500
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
STACK_LIMIT = 1048576
_SIGNAL_PREREQUISITE = False
_CHILD_ONLY = False
# Typed child stop causes -> parent-labelled original HTML; any other error refuses.
_FALLBACKS = {'timing': 'initial_html_timeout_fallback', 'heap': 'initial_html_heap_fallback',
              'dom': 'initial_html_dom_fallback', 'timers': 'initial_html_timer_fallback'}


def _script_kind(media, nomodule):
    """Keep initial detection and worker execution on the same module-capable policy."""
    from .htmlurl import _SCRIPT_TYPES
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


def _content_writes(parser, scripts):
    """Find direct and stored writes to visible containers awaiting content."""
    from .htmlurl import _loading_text, htmltext
    writes = deferred = False
    targets = set()
    for script in scripts:
        attrs = script.attributes
        kind = _script_kind(attrs.get('type'), 'nomodule' in attrs)
        if not kind:
            continue
        if 'src' in attrs:
            if (attrs.get('src') or '').strip() and 'async' not in attrs:
                deferred |= kind == 'module' or 'defer' in attrs
            continue
        source = script.text()
        if 'document.' not in source:
            continue
        if kind == 'script' and len(targets) <= 16:
            targets.update(selector for selector, _ in _stored_writes(source))
        for match in _WRITES.finditer(source):
            method, _, name, prop, tag = match.groups()
            if prop not in ('textContent', 'innerText') and (not tag or tag.lower() not in _CONTENT_TAGS):
                continue
            if not method:
                writes |= kind != 'module'
                continue
            by_id = method == 'getElementById'
            if by_id == name.startswith(('#', '.')):
                continue
            if len(targets) <= 16:
                targets.add('#' + name if by_id else name)

    def empty(node, *, loading=False):
        return (all(child.tag in ('-text', '-comment') for child in htmltext._children(node))
                and (not node.text(strip=True) or loading and _loading_text(node))
                and not htmltext._hidden(node) and htmltext._role(node) != 'button'
                and not any(htmltext._dropped(parent) or parent.tag == 'button' or htmltext._role(parent) == 'button'
                            for parent in htmltext._ancestors(node)))

    if deferred:
        mains = parser.css('main')
        deferred = len(mains) == 1 and empty(mains[0])
    if len(targets) > 16:
        targets.clear()
    containers = ('main', 'section', 'div', 'article', 'ul', 'ol', 'table', 'tbody', 'p', 'span')
    eligible = [selector for selector in sorted(targets) if (node := parser.css_first(selector)) is not None
                and node.tag in containers and empty(node, loading=True)]
    return writes, eligible, deferred


def _capture_errors(errors: list[dict], limit: int) -> list[dict]:
    """Reserve one bounded diagnostic slot for the actual recovery cause."""
    causes = {'capture_timeout', *_FALLBACKS.values()}
    cause = next((error for error in errors if error['category'] in causes), None)
    if cause is None:
        return errors[:limit]
    ordinary = [error for error in errors if error['category'] not in causes]
    return ordinary[:limit - 1] + [cause]


OMISSIONS = (
    'whole_document_parsed_before_scripts', 'no_layout_or_intersection_observer',
    'no_cookies_or_credentials', 'no_browser_csp_enforcement',
    'no_shadow_root_or_subframe_export', 'no_canvas_media_or_service_workers',
    'coarse_async_defer_and_module_event_order', 'document_write_buffered',
    'protected_host_intrinsic_prototypes',
    'imported_module_completion_unobservable',
)


class JSUnavailableError(BrewdocError):
    """Allow Auto to retain static content when the host lacks a JavaScript engine."""


def _check_runtime(*, deadline=None):
    """Check installed native prerequisites before script execution."""
    from .htmlurl import URLTimeoutError, _remaining
    if deadline is not None:
        _remaining(deadline)
    try:
        if sys.platform != 'win32' and importlib.metadata.version('quickjs-ng') != QUICKJS_PACKAGE:
            raise BrewdocError('JS installed engine version refused')
        from ._urljs.native import NativeError, NativeUnavailableError, preflight
    except importlib.metadata.PackageNotFoundError as exc:
        raise JSUnavailableError('JS runtime unavailable; install brewdoc[render-js]') from exc
    except (ImportError, OSError) as exc:
        raise BrewdocError('JS runtime unavailable; install brewdoc[render-js]') from exc
    try:
        preflight()
    except NativeUnavailableError as exc:
        raise JSUnavailableError('JS installed native prerequisites unsupported') from exc
    except NativeError as exc:
        raise BrewdocError('JS installed native prerequisites unsupported') from exc
    global _SIGNAL_PREREQUISITE
    if sys.platform == 'win32':
        if not _SIGNAL_PREREQUISITE:
            _check_windows_worker(deadline)
            _SIGNAL_PREREQUISITE = True
    else:
        try:
            _guarded_call(lambda: None)
        except (AttributeError, OSError, RuntimeError, ValueError) as exc:
            raise BrewdocError('JS guarded stack prerequisite unavailable') from exc
    if not _SIGNAL_PREREQUISITE:
        try:
            probe = subprocess.run(child_command('signal'),
                timeout=min(5, _remaining(deadline)) if deadline is not None else 5,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as exc:
            if isinstance(exc, subprocess.TimeoutExpired) and deadline is not None and time.monotonic() >= deadline:
                raise URLTimeoutError('JS prerequisite loading deadline exceeded') from exc
            raise BrewdocError('JS native fault handler prerequisite unavailable') from exc
        if probe.returncode != int(signal.SIGUSR1):
            raise BrewdocError('JS native fault handler prerequisite unavailable')
        _SIGNAL_PREREQUISITE = True
    for name in ('_vendor/linkedom-worker.js', '_urljs/glue.js'):
        if not Path(__file__).with_name(name.split('/')[0]).joinpath(name.split('/')[1]).is_file():
            raise BrewdocError('JS installed bundle unavailable')


def _check_windows_worker(deadline):
    """Prove job assignment, private IPC and stack protection before script execution."""
    import _winapi
    from .htmlurl import URLTimeoutError, _remaining
    limit = min(deadline, time.monotonic() + 5) if deadline is not None else time.monotonic() + 5
    try:
        process, parent, job = _start_worker()
        try:
            _send(parent, {'probe': True})
            if not _poll(parent, _remaining(limit)):
                raise URLTimeoutError('JS worker probe timed out')
            if _receive(parent) != {'kind': 'ready'} or process.wait(_remaining(limit)) != 0:
                raise BrewdocError('JS Windows worker prerequisite unavailable')
        finally:
            _winapi.CloseHandle(job)
            parent.close()
            process.wait(1)
    except (OSError, subprocess.TimeoutExpired, URLTimeoutError) as exc:
        if deadline is not None and time.monotonic() >= deadline:
            raise URLTimeoutError('JS prerequisite loading deadline exceeded') from exc
        raise BrewdocError('JS Windows worker prerequisite unavailable') from exc


def _poll(channel, timeout):
    """Normalize a closed Windows pipe to readable EOF for the terminal-record check."""
    try:
        return channel.poll(timeout)
    except BrokenPipeError:
        return True


def _send(channel, record):
    """Bound wire bytes before writing a private JSON message."""
    data = json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(data) > IPC_LIMIT:
        raise BrewdocError('JS resource IPC byte limit exceeded')
    channel.send_bytes(data)


def _receive(channel):
    """Bound private IPC before decoding child-controlled bytes."""
    try:
        data = channel.recv_bytes(IPC_LIMIT)
        record = json.loads(data)
    except (OSError, EOFError, ValueError, UnicodeError, RecursionError) as exc:
        raise BrewdocError('JS resource IPC invalid or child failed') from exc
    if not isinstance(record, dict):
        raise BrewdocError('JS resource IPC record invalid')
    return record


def _origin(url):
    parsed = urlsplit(url)
    port = parsed.port or (443 if parsed.scheme == 'https' else 80)
    suffix = '' if port == (443 if parsed.scheme == 'https' else 80) else ':' + str(port)
    host = str(parsed.hostname)
    return parsed.scheme + '://' + ('[' + host + ']' if ':' in host else host) + suffix


_MUSL = sys.platform == 'linux' and getattr(sys.implementation, '_multiarch', '') in (
    'aarch64-linux-musl', 'x86_64-linux-musl')


def _verify_stack():
    """Require the dedicated thread's actual stack and inaccessible guard page."""
    library = ctypes.CDLL(None)
    library.pthread_self.restype = ctypes.c_void_p
    thread = library.pthread_self()
    if sys.platform == 'darwin':
        library.pthread_get_stacksize_np.argtypes = [ctypes.c_void_p]
        library.pthread_get_stacksize_np.restype = ctypes.c_size_t
        library.pthread_get_stackaddr_np.argtypes = [ctypes.c_void_p]
        library.pthread_get_stackaddr_np.restype = ctypes.c_void_p
        size = library.pthread_get_stacksize_np(thread)
        address = ctypes.c_uint64(library.pthread_get_stackaddr_np(thread) - size - 1)
        probe_address = address.value
        region_size = ctypes.c_uint64()
        information = (ctypes.c_int * 32)()
        count = ctypes.c_uint(32)
        object_name = ctypes.c_uint()
        task = ctypes.c_uint.in_dll(library, 'mach_task_self_').value
        library.mach_vm_region.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_uint64),
            ctypes.POINTER(ctypes.c_uint64), ctypes.c_int, ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]
        status = library.mach_vm_region(task, ctypes.byref(address), ctypes.byref(region_size),
                                        9, information, ctypes.byref(count), ctypes.byref(object_name))
        guard = status == 0 and address.value <= probe_address < address.value + region_size.value and information[0] == 0
    elif sys.platform == 'linux':
        attribute = (ctypes.c_long * 16)()
        library.pthread_getattr_np.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        library.pthread_attr_getstack.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_size_t)]
        library.pthread_attr_getguardsize.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)]
        library.pthread_attr_destroy.argtypes = [ctypes.c_void_p]
        address, stack_size, guard_size = ctypes.c_void_p(), ctypes.c_size_t(), ctypes.c_size_t()
        status = library.pthread_getattr_np(thread, attribute)
        try:
            status |= library.pthread_attr_getstack(attribute, ctypes.byref(address), ctypes.byref(stack_size))
            status |= library.pthread_attr_getguardsize(attribute, ctypes.byref(guard_size))
        finally:
            library.pthread_attr_destroy(attribute)
        size, guard = stack_size.value, status == 0 and guard_size.value > 0
    else:
        raise BrewdocError('JS guarded thread platform unsupported')
    if not STACK_LIMIT - 16384 <= size <= STACK_LIMIT or not guard:
        raise BrewdocError('JS effective guarded stack prerequisite unavailable')


def _fault_setup(probe=False):
    """Install child-only native exit handlers on the dedicated alternate stack."""
    if not _CHILD_ONLY:
        raise BrewdocError('JS fault handlers require the isolated child')
    library = ctypes.CDLL(None)
    if sys.platform == 'darwin':
        action_fields = [('handler', ctypes.c_void_p), ('mask', ctypes.c_uint32), ('flags', ctypes.c_int)]
        stack_fields = [('pointer', ctypes.c_void_p), ('size', ctypes.c_size_t), ('flags', ctypes.c_int)]
        on_stack, disabled, action_size = 1, 4, 16
    elif sys.platform == 'linux' and (_MUSL or hasattr(library, 'gnu_get_libc_version')):
        action_fields = [('handler', ctypes.c_void_p), ('mask', ctypes.c_ulong * 16),
                         ('flags', ctypes.c_int), ('restorer', ctypes.c_void_p)]
        stack_fields = [('pointer', ctypes.c_void_p), ('flags', ctypes.c_int), ('size', ctypes.c_size_t)]
        on_stack, disabled, action_size = 0x08000000, 2, 152
    else:
        raise BrewdocError('JS fault handler libc ABI unsupported')
    class Action(ctypes.Structure):
        """Public 64-bit libc signal disposition layout."""
        _fields_ = action_fields
    class Stack(ctypes.Structure):
        """Public per-thread alternate signal stack layout."""
        _fields_ = stack_fields
    if ctypes.sizeof(Action) != action_size or ctypes.sizeof(Stack) != 24:
        raise BrewdocError('JS fault handler public ABI layout refused')
    library.sigaction.argtypes = [ctypes.c_int, ctypes.POINTER(Action), ctypes.POINTER(Action)]
    library.sigaction.restype = ctypes.c_int
    library.sigaltstack.argtypes = [ctypes.POINTER(Stack), ctypes.POINTER(Stack)]
    library.sigaltstack.restype = ctypes.c_int
    library.sigfillset.argtypes = [ctypes.c_void_p]
    library.sigfillset.restype = ctypes.c_int
    memory = ctypes.create_string_buffer(131072)
    stack, previous_stack = Stack(), Stack()
    stack.pointer, stack.size, stack.flags = ctypes.addressof(memory), len(memory), 0
    if library.sigaltstack(ctypes.byref(stack), ctypes.byref(previous_stack)) != 0:
        raise BrewdocError('JS alternate signal stack unavailable')
    saved = []
    state = (library, memory, previous_stack, saved)
    try:
        observed = Stack()
        if library.sigaltstack(None, ctypes.byref(observed)) != 0 or observed.pointer != stack.pointer or observed.size != len(memory) or observed.flags & disabled:
            raise BrewdocError('JS alternate signal stack readback refused')
        exit_pointer = ctypes.cast(library._exit, ctypes.c_void_p).value
        signals = [signal.SIGSEGV, signal.SIGBUS, signal.SIGABRT, signal.SIGILL, signal.SIGFPE]
        if probe:
            signals.append(signal.SIGUSR1)
        for number in signals:
            action, previous, readback = Action(), Action(), Action()
            action.handler, action.flags = exit_pointer, on_stack
            if library.sigfillset(ctypes.byref(action, Action.mask.offset)) != 0:
                raise BrewdocError('JS native signal mask unavailable')
            if library.sigaction(number, ctypes.byref(action), ctypes.byref(previous)) != 0:
                raise BrewdocError('JS native fault handler unavailable')
            saved.append((number, previous))
            if library.sigaction(number, None, ctypes.byref(readback)) != 0 or readback.handler != exit_pointer or not readback.flags & on_stack:
                raise BrewdocError('JS native fault handler readback refused')
        return state
    except Exception:
        _fault_cleanup(state)
        raise


def _fault_cleanup(state):
    """Restore child dispositions before releasing the alternate stack memory."""
    library, memory, previous_stack, saved = state
    status = 0
    for number, previous in reversed(saved):
        status |= library.sigaction(number, ctypes.byref(previous), None)
    if sys.platform == 'darwin' and previous_stack.flags & 4:
        previous_stack.pointer, previous_stack.size = ctypes.addressof(memory), len(memory)
    status |= library.sigaltstack(ctypes.byref(previous_stack), None)
    if status:
        raise BrewdocError('JS native fault handler cleanup refused')


def _signal_preflight():
    """Prove native handler setup with a harmless signal in a fresh child only."""
    global _CHILD_ONLY
    _CHILD_ONLY = True
    def harmless_signal():
        """Deliver only SIGUSR1 to the verified native execution thread."""
        library = ctypes.CDLL(None)
        library.pthread_self.restype = ctypes.c_void_p
        library.pthread_kill.argtypes = [ctypes.c_void_p, ctypes.c_int]
        library.pthread_kill.restype = ctypes.c_int
        if library.pthread_kill(library.pthread_self(), signal.SIGUSR1) != 0:
            raise BrewdocError('JS harmless signal prerequisite unavailable')
        raise BrewdocError('JS native signal exit did not run')
    try:
        _guarded_call(harmless_signal, protect=True, probe=True)
    except Exception:
        os._exit(1)


def _guarded_call(function, *, protect=False, probe=False):
    """Run native work entirely on one verified bounded operating-system stack."""
    if sys.platform == 'win32':
        from ._urljs.windows import guarded_call
        return guarded_call(function, STACK_LIMIT)
    result, failure = [], []
    def invoke():
        """Check the effective thread stack before creating native state."""
        try:
            _verify_stack()
            state = _fault_setup(probe) if protect else None
            try:
                result.append(function())
            finally:
                if state:
                    _fault_cleanup(state)
        except Exception as exc:
            failure.append(exc)
    # musl can report page padding as usable stack. Keep the effective bound unchanged.
    previous = threading.stack_size(STACK_LIMIT - 16384 if sys.platform == 'darwin' or _MUSL else STACK_LIMIT)
    try:
        thread = threading.Thread(target=invoke)
        thread.start()
    finally:
        threading.stack_size(previous)
    thread.join()
    if failure:
        raise failure[0]
    return result[0]


def _page_url(base_url, value):
    """Resolve one page-controlled URL; None when unparseable or non-HTTP(S), like a browser network error."""
    from .htmlurl import URLSyntaxError, _validate_url
    try:
        url = urljoin(base_url, value)
        return _validate_url(url) if urlsplit(url).scheme in ('http', 'https') else None
    except (ValueError, URLSyntaxError):
        return None


def _validated_route(value: str, document_url: str) -> str:
    """Keep the original response origin authoritative for every virtual route."""
    from .htmlurl import URLPolicyError, _validate_url
    route = _validate_url(value)
    if not document_url or _origin(route) != _origin(document_url):
        raise URLPolicyError('JS resource history origin invalid')
    return route


def _request_base(request: dict, document_url: str) -> str:
    """Revalidate the raw base in force when the page initiated this request."""
    from .htmlurl import URLPolicyError
    if 'base_href' in request:
        raw = request['base_href']
        if ('route_url' in request or not isinstance(raw, str) or not raw
                or len(raw.encode('utf-8', 'surrogatepass')) > 8192):
            raise URLPolicyError('JS resource base IPC invalid')
        base = _page_url(document_url, raw)
        if not base:
            raise URLPolicyError('JS resource base URL refused')
        return base
    return _validated_route(request['route_url'], document_url) if 'route_url' in request else document_url


def _host_response(request, fetch, document_url, base_url):
    """Validate finite request permissions and enforce document-origin CORS."""
    from .htmlurl import URLPolicyError, URLResourceError, _header, _search_body
    post = request.get('method') == 'POST'
    if post and (type(request.get('body')) is not str
                 or any(type(request.get(name)) is not bool for name in
                        ('body_present', 'xhr', 'with_credentials', 'headers_conflict'))
                 or request['body_present'] is not True or type(request.get('url')) is not str):
        raise URLPolicyError('JS search request IPC invalid')
    url = _page_url(base_url, str(request.get('url', '')))
    kind = request.get('kind', 'api')
    if kind not in ('script', 'module', 'api'):
        raise URLPolicyError('JS unknown host request kind refused')
    if url is None:
        return {'error': 'ancillary_transport_failed'}
    if not post and (request.get('method', 'GET') != 'GET' or request.get('body_present')):
        return {'error': 'request_options_unsupported'}
    if request.get('credentials', 'omit') not in ('same-origin', 'omit'):
        return {'error': 'request_options_unsupported'}
    if request.get('mode', 'cors') not in ('cors', 'same-origin') or request.get('redirect', 'follow') != 'follow':
        return {'error': 'request_options_unsupported'}
    headers = request.get('headers', {})
    if not isinstance(headers, dict) or any(not isinstance(key, str) for key in headers):
        if post:
            raise URLPolicyError('JS search header IPC invalid')
        return {'error': 'request_headers_unsupported'}
    cross = _origin(url) != _origin(document_url)
    normalized = {key.lower(): value for key, value in headers.items()}
    if post:
        if not request['xhr'] or request['with_credentials'] or kind != 'api':
            return {'error': 'request_options_unsupported'}
        if any(type(value) is not str for value in headers.values()):
            raise URLPolicyError('JS search header IPC invalid')
        if (request['headers_conflict'] or len(normalized) != len(headers)
                or set(normalized) - {'accept', 'content-type'}
                or normalized.get('content-type') != 'application/x-www-form-urlencoded'
                or ('accept' in normalized and normalized['accept'] not in ('*/*', 'application/json, text/plain, */*'))):
            return {'error': 'request_headers_unsupported'}
        if _search_body(url, _origin(document_url), request['body'], normalized['content-type']) is None:
            return {'error': 'request_options_unsupported'}
    elif (len(normalized) != len(headers) or set(normalized) - {'accept', 'x-requested-with'}
            or ('accept' in normalized and normalized['accept'] not in ('*/*', 'application/json, text/plain, */*'))
            or ('x-requested-with' in normalized and (normalized['x-requested-with'] != 'XMLHttpRequest' or cross or kind != 'api'))
            or (headers and kind != 'api')):
        return {'error': 'request_headers_unsupported'}
    if cross and request.get('mode') == 'same-origin':
        return {'error': 'cors_denied'}
    admitted = {'url': url, 'kind': kind,
                'origin': _origin(document_url) if kind != 'script' else None,
                'requested_with': 'x-requested-with' in normalized}
    if post:
        admitted.update(method='POST', body=request['body'], content_type=normalized['content-type'])
    response = fetch(admitted)
    final_url = response.get('final_url', url)
    cross = _origin(final_url) != _origin(document_url)
    if cross and request.get('mode') == 'same-origin':
        return {'error': 'cors_denied'}
    original_headers = response.get('headers', ())
    response_headers = dict(original_headers)
    response_headers = {key.lower(): value for key, value in response_headers.items()}
    if cross and kind != 'script':
        try:
            allow_origin = _header(original_headers, 'access-control-allow-origin')
        except URLPolicyError:
            return {'error': 'cors_denied'}
        if allow_origin not in ('*', _origin(document_url)):
            return {'error': 'cors_denied'}
    body = response.get('body', b'')
    if isinstance(body, bytes):
        try:
            body = body.decode('utf-8', 'strict')
        except UnicodeError:
            return {'error': 'resource_encoding_unsupported'}
    if not isinstance(body, str) or len(body.encode('utf-8')) > BYTE_LIMIT:
        raise URLResourceError('JS resource response byte limit exceeded')
    exposed = {'cache-control', 'content-language', 'content-length', 'content-type',
               'expires', 'last-modified', 'pragma'}
    exposed.update(item.strip().lower() for item in response_headers.get('access-control-expose-headers', '').split(','))
    response_headers = {key: value for key, value in response_headers.items()
                        if key not in ('set-cookie', 'set-cookie2') and (not cross or key in exposed)}
    return {'body': body, 'status': response.get('status', 200), 'headers': response_headers,
            'url': final_url, 'redirected': final_url != url}


def _start_worker():
    """Give exactly one capture child a private two-way channel."""
    if sys.platform == 'win32':
        from ._urljs.windows import start_worker
        return start_worker(lambda handle: child_command('js', str(handle), str(os.getpid())), PROCESS_LIMIT)
    parent_socket, child_socket = socket.socketpair()
    parent = Connection(parent_socket.detach())
    descriptor = child_socket.fileno()
    try:
        process = subprocess.Popen(child_command('js', str(descriptor), str(os.getpid())), pass_fds=(descriptor,),
            start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        parent.close()
        raise BrewdocError('JS child start failed') from exc
    finally:
        child_socket.close()
    return process, parent, None


def render(source, final_url, fetch, deadline, *, soft_window, content_targets=()):
    """Acquire child-requested resources and return a bounded frozen DOM."""
    from .htmlurl import URLPolicyError, URLResourceError, URLTimeoutError
    _check_runtime(deadline=deadline)
    if len(source.encode('utf-8')) > BYTE_LIMIT:
        raise BrewdocError('JS resource main source byte limit exceeded')
    try:
        process, parent, job = _start_worker()
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BrewdocError('JS child start failed') from exc
    if job is not None:
        import _winapi
        from ._urljs import windows
        cancel_code = windows.CANCELLED
    else:
        cancel_code = -signal.SIGKILL
    cancelled = False
    cancellation_lock = threading.Lock()
    fallback = False
    reported = False
    timing_stop = False
    notified = False
    parent_errors = []
    parent_error_count = 0
    recovery_deadline = deadline + 1
    def terminate():
        """Cancel the still-owned child group; macOS EPERM means an exited, unreaped leader."""
        nonlocal cancelled
        with cancellation_lock:
            if cancelled or process.poll() is not None:
                return
            try:
                if job is not None:
                    windows.terminate(job)
                else:
                    os.killpg(process.pid, signal.SIGKILL)
                cancelled = True
            except (ProcessLookupError, PermissionError):
                pass
    watchdog = threading.Timer(max(0, recovery_deadline - time.monotonic()), terminate)
    watchdog.start()
    try:
        _send(parent, {'source': source, 'url': final_url, 'soft_window': soft_window,
                       'deadline': deadline, 'content_targets': content_targets})
        while True:
            now = time.monotonic()
            timing_stop = timing_stop or now >= deadline
            if not _poll(parent, max(0, min(recovery_deadline - now, 0.05))):
                if process.poll() is not None:
                    if cancelled:
                        fallback = True
                        return _initial_capture(source, soft_window, parent_errors, parent_error_count)
                    raise BrewdocError('JS child crash refused')
                if now >= recovery_deadline:
                    terminate()
                    if not cancelled and process.poll() is None:
                        raise BrewdocError('JS child cancellation unproved')
                continue
            try:
                message = _receive(parent)
            except BrewdocError as exc:
                if cancelled and isinstance(exc.__cause__, (EOFError, ConnectionResetError)):
                    fallback = True
                    return _initial_capture(source, soft_window, parent_errors, parent_error_count)
                raise
            if message.get('kind') == 'request':
                request = message.get('request')
                if not isinstance(request, dict):
                    raise BrewdocError('JS resource request invalid')
                request_base = _request_base(request, final_url)
                try:
                    def acquire(record):
                        """Preserve option validation while refusing acquisition after timing stop."""
                        if timing_stop or time.monotonic() >= deadline:
                            raise URLTimeoutError('JS loading deadline exceeded')
                        return fetch(record)
                    response = _host_response(request, acquire, final_url, request_base)
                except BrewdocError as exc:
                    if isinstance(exc, (URLPolicyError, URLResourceError)):
                        raise
                    if isinstance(exc, URLTimeoutError):
                        timing_stop = True
                        response = {'timing': True}
                    else:
                        response = {'error': 'ancillary_transport_failed'}
                if response.get('error'):
                    parent_error_count += 1
                    if len(parent_errors) < 20:
                        parent_errors.append({'category': response['error'], 'resource_url':
                                              _page_url(request_base, str(request.get('url', '')))})
                if timing_stop:
                    response = {'timing': True}
                _send(parent, response)
            elif message.get('kind') == 'base':
                value = message.get('value')
                if not isinstance(value, str):
                    raise BrewdocError('JS resource base IPC invalid')
                base = _page_url(final_url, value)
                _send(parent, {'timing': True} if timing_stop else {'base': base or ''})
            elif message.get('kind') == 'timing':
                offered = message.get('recovery_deadline')
                if (set(message) != {'kind', 'recovery_deadline'} or type(offered) not in (int, float)
                        or offered <= 0 or offered > deadline + 1 or not math.isfinite(offered)):
                    raise BrewdocError('JS resource timing IPC invalid')
                if not notified:
                    notified = True
                    timing_stop = True
                    received_at = time.monotonic()
                    watchdog.cancel()
                    watchdog.join()
                    recovery_deadline = min(recovery_deadline, offered, received_at + 1)
                    if not cancelled:
                        watchdog = threading.Timer(max(0, recovery_deadline - time.monotonic()), terminate)
                        watchdog.start()
            elif message.get('kind') == 'result':
                result = message.get('result')
                if not isinstance(result, dict) or not isinstance(result.get('html'), str):
                    raise BrewdocError('JS resource capture invalid')
                if not result['html'].strip() or len(result['html'].encode('utf-8')) > BYTE_LIMIT:
                    raise BrewdocError('JS resource snapshot invalid or byte limit exceeded')
                _validate_capture(result, soft_window, final_url)
                if parent_error_count:
                    result.update(errors=_capture_errors(parent_errors + result['errors'], 20), capture_status='partial',
                                  error_count=parent_error_count + result['error_count'])
                return result
            elif message.get('kind') == 'error':
                cause = next((name for wire, name in _FALLBACKS.items() if message == {'kind': 'error', 'cause': wire}), None)
                if cause is None:
                    raise BrewdocError('JS resource execution refused')
                reported = fallback = True
                return _initial_capture(source, soft_window, parent_errors, parent_error_count, cause)
            else:
                raise BrewdocError('JS resource IPC kind invalid')
    finally:
        watchdog.cancel()
        watchdog.join()
        try:
            process.wait(0.1)
        except subprocess.TimeoutExpired:
            terminate()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(1)
        try:
            if process.returncode is None:
                raise BrewdocError('JS child cancellation unproved')
            if fallback:
                for _ in range(100):
                    if not _poll(parent, 0):
                        break
                    try:
                        terminal = _receive(parent)
                    except BrewdocError as exc:
                        if isinstance(exc.__cause__, EOFError) or cancelled and isinstance(exc.__cause__, ConnectionResetError):
                            break
                        raise
                    if terminal.get('kind') != 'timing' and terminal != {'kind': 'error', 'cause': 'timing'}:
                        raise BrewdocError('JS resource terminal refusal prohibits fallback')
            if process.returncode != 0 and not (cancelled and process.returncode == cancel_code):
                raise BrewdocError('JS child crash refused')
            if fallback and not reported and not (cancelled and process.returncode == cancel_code):
                raise BrewdocError('JS child cancellation unproved')
        finally:
            if job is not None:
                _winapi.CloseHandle(job)
            parent.close()


def _initial_capture(source, soft_window, errors=(), error_count=0, cause='initial_html_timeout_fallback'):
    """Label original acquired HTML without claiming observed JavaScript completion."""
    recorded = _capture_errors([*errors, {'category': cause, 'resource_url': None}], 20)
    return {'html': source, 'snapshot_kind': cause,
            'capture_status': 'partial',
            'errors': recorded,
            'error_count': error_count + 1, 'pending': dict.fromkeys(('requests', 'timers', 'modules', 'promises', 'jobs')),
            'counts': {'promise_jobs': None, 'timer_callbacks': None},
            'engine': _ENGINE, 'dom_bundle': _DOM_BUNDLE,
            'soft_window_seconds': soft_window, 'unsupported': list(OMISSIONS)}


def _validate_capture(result, soft_window, document_url=None):
    """Refuse malformed child metadata before the receipt consumes it."""
    required = {'html', 'capture_status', 'errors', 'error_count', 'pending', 'counts',
                'engine', 'dom_bundle', 'soft_window_seconds', 'unsupported'}
    if 'route_url' in result:
        from ._html_runtime import LexborHTMLParser
        required.add('route_url')
        result['route_url'] = _validated_route(result['route_url'], document_url)
        bound = result.pop('bound_base', None)
        if not isinstance(bound, str) or len(bound.encode('utf-8', 'surrogatepass')) > 8192:
            raise BrewdocError('JS resource base IPC invalid')
        # A final mutation may have no following request. Check serialized HTML without invoking page code.
        if re.search(r'<base\b', result['html'], re.I):
            node = LexborHTMLParser(result['html']).css_first('base[href]')
            href = node.attributes['href'] if node is not None else ''
            if href and href != bound and not re.match(r'/|https?://', href, re.I):
                raise BrewdocError('JS resource ambiguous relative document base')
    if set(result) != required:
        raise BrewdocError('JS resource capture metadata invalid')
    valid = type(result['capture_status']) is str and result['capture_status'] in ('settled', 'partial')
    valid = valid and result['engine'] == _ENGINE and result['dom_bundle'] == _DOM_BUNDLE
    valid = valid and result['soft_window_seconds'] == soft_window and result['unsupported'] == list(OMISSIONS)
    categories = {'request_options_unsupported', 'request_headers_unsupported', 'cors_denied',
                  'resource_encoding_unsupported', 'ancillary_transport_failed', 'script_resource_failed',
                  'script_execution_failed', 'javascript_callback_failed', 'unhandled_promise_rejection',
                  'csp_policy_unsupported', 'inline_style_only', 'ephemeral_storage_only',
                  'promise_completion_unobservable', 'capture_timeout'}
    errors = result['errors']
    valid = valid and isinstance(errors, list) and len(errors) <= 20
    valid = valid and all(isinstance(error, dict) and set(error) == {'category', 'resource_url'}
                          and type(error['category']) is str and error['category'] in categories
                          and error['resource_url'] is None for error in errors)
    valid = valid and type(result['error_count']) is int and len(errors) <= result['error_count'] <= 2000000
    pending = result['pending']
    valid = valid and isinstance(pending, dict) and set(pending) == {'requests', 'timers', 'modules', 'promises', 'jobs'}
    valid = valid and all(type(pending[name]) is int and 0 <= pending[name] <= 2000000
                          for name in ('requests', 'timers')) and type(pending['jobs']) is bool
    valid = valid and (pending['modules'] is None or type(pending['modules']) is int and 0 <= pending['modules'] <= 2000000)
    valid = valid and type(pending['promises']) is int and 0 <= pending['promises'] <= 2000000
    counts = result['counts']
    valid = valid and isinstance(counts, dict) and set(counts) == {'promise_jobs', 'timer_callbacks'}
    valid = valid and type(counts['promise_jobs']) is int and 0 <= counts['promise_jobs'] <= 2000
    valid = valid and type(counts['timer_callbacks']) is int and 0 <= counts['timer_callbacks'] <= 200
    valid = valid and (result['capture_status'] != 'settled' or result['error_count'] == 0
                      and not errors and all(value == 0 for value in pending.values()))
    if not valid:
        raise BrewdocError('JS resource capture metadata invalid')


def _worker_fd(descriptor, parent_pid):
    """Open the inherited private descriptor without starting helper processes."""
    global _CHILD_ONLY
    _CHILD_ONLY = True
    if sys.platform == 'win32':
        from multiprocessing.connection import PipeConnection
        os.set_handle_inheritable(descriptor, False)
        _worker(PipeConnection(descriptor), parent_pid)
    else:
        _worker(Connection(descriptor), parent_pid)


def _worker(channel, parent_pid):
    """Own one native runtime and exit promptly when its parent disappears."""
    def parent_watchdog():
        """Exit even when native module IPC is blocked after parent death."""
        while os.getppid() == parent_pid:
            time.sleep(0.05)
        os._exit(1)
    if sys.platform != 'win32':
        threading.Thread(target=parent_watchdog, daemon=True).start()
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (45, 45))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        if sys.platform == 'linux':
            resource.setrlimit(resource.RLIMIT_AS, (PROCESS_LIMIT, PROCESS_LIMIT))
    try:
        record = _receive(channel)
        if sys.platform == 'win32':
            from ._urljs.windows import check_job
            check_job(PROCESS_LIMIT)
            if record == {'probe': True}:
                _guarded_call(lambda: None)
                _send(channel, {'kind': 'ready'})
                return
        result = _guarded_call(lambda: _capture(record['source'], record['url'], channel,
                               float(record['soft_window']), float(record['deadline']), record.get('content_targets', ())),
                               protect=True)
        _send(channel, {'kind': 'result', 'result': result})
    except Exception as exc:
        from .htmlurl import URLTimeoutError
        from ._urljs.native import NativeError
        try:
            timing = isinstance(exc, URLTimeoutError) or isinstance(exc, NativeError) and exc.timing
            fallback = isinstance(exc, NativeError) and exc.fallback
            _send(channel, {'kind': 'error', 'cause': fallback or ('timing' if timing else 'hard')})
        except (OSError, BrewdocError):
            pass
    finally:
        channel.close()


def _capture(source, url, channel, soft_window, deadline=None, targets=()):
    """Pump proved scripts, native modules, host requests, jobs and finite timers."""
    from ._urljs.native import Context, NativeError, process_memory
    from .htmlurl import URLTimeoutError
    started = time.monotonic()
    soft_end = started + soft_window
    errors = []
    unknown_modules = False
    unfetched = 0
    waited = 0.0
    counts = {'promise_jobs': 0, 'timer_callbacks': 0}
    def request(record):
        """Ask the authoritative parent for one bounded resource."""
        nonlocal waited
        asked = time.monotonic()
        _send(channel, {'kind': 'request', 'request': record})
        response = _receive(channel)
        waited += time.monotonic() - asked
        if response.get('timing') is True:
            raise URLTimeoutError('JS loading deadline exceeded')
        return response
    def module_source(name):
        """Retain redirected module identity and unknown graph completion; no fetch after the soft window."""
        nonlocal unknown_modules, unfetched
        unknown_modules = True
        if time.monotonic() >= soft_end:
            # Plain error fails only the import, like an unloadable module; the import stays a pending request.
            unfetched += 1
            raise BrewdocError('JS module fetch after soft window refused')
        response = request({'url': name, 'kind': 'module'})
        if response.get('error') or not 200 <= response['status'] < 300:
            raise BrewdocError('JS module resource failed')
        return response['body'], response['url']
    native = Context(module_source, guarded_stack=True, loading_deadline=deadline)
    booted = False
    try:
        worker = Path(__file__).with_name('_vendor').joinpath('linkedom-worker.js').read_text(encoding='utf-8')
        bundle, marker, suffix = worker.rpartition('\nexport {')
        if not marker or not suffix.endswith('};\n'):
            raise BrewdocError('JS installed DOM bundle shape refused')
        glue = Path(__file__).with_name('_urljs').joinpath('glue.js').read_text(encoding='utf-8')
        native.eval('(()=>{' + bundle + '\n' + glue + '\n})();', 'installed-bootstrap')
        names = ('ParseStart', 'ParseResume', 'ParseEnd', 'Boot', 'Requests', 'Complete', 'Timers',
                 'RunTimer', 'Clock', 'Errors', 'Ready',
                 'Loaded', 'Snapshot', 'StartScript', 'EndScript', 'AbortScript', 'TrackModule', 'Modules',
                 'Scripts', 'ScriptDone', 'Base', 'BoundBase', 'SetBase', 'Route', 'Pending', 'Policy', 'Violation')
        names += ('RawRoot', 'RawCurrent', 'RawAdvance', 'RawKey', 'RawDependency')
        native.save(['__small' + name for name in names])
        def call(name, *args):
            """Use trusted native handles and enforce sticky host limits."""
            if (native.recovery_deadline is not None and name not in
                    ('AbortScript', 'Errors', 'Pending', 'Timers', 'Violation', 'Snapshot', 'Route', 'BoundBase',
                     'RawRoot', 'RawCurrent', 'RawAdvance', 'RawKey', 'RawDependency')):
                raise BrewdocError('JS resource recovery callback refused')
            value = native.snapshot() if name == 'Snapshot' else native.call('__small' + name, *args)
            if name != 'Violation' and int(native.call('__smallViolation')):
                raise BrewdocError('JS resource scheduler or write limit exceeded')
            if process_memory() > PROCESS_LIMIT:
                raise BrewdocError('JS resource process memory limit exceeded')
            return value
        def inspect_pending(timers=None):
            """Observe actual pending work without running completion callbacks."""
            if timers is None:
                timers = json.loads(call('Timers'))
            modules = native.pending_modules
            return {'requests': int(call('Pending')) + unfetched, 'timers': len(timers),
                    'modules': modules if modules else None if unknown_modules else 0,
                    'promises': native.pending_promises, 'jobs': bool(native.lib.JS_IsJobPending(native.runtime))}
        def finish(pending, *, timed=False):
            """Serialize once through protected controls and retain sanitized observations."""
            observed = json.loads(call('Errors'))
            recorded = errors + [
                {'category': item['category'] if item in ({'category': 'inline_style_only'},
                                                        {'category': 'ephemeral_storage_only'},
                                                        {'category': 'request_options_unsupported'},
                                                        {'category': 'request_headers_unsupported'},
                                                        {'category': 'promise_completion_unobservable'})
                 else 'javascript_callback_failed', 'resource_url': None} for item in observed]
            recorded.extend({'category': 'unhandled_promise_rejection', 'resource_url': None} for _ in range(native.rejections))
            if timed:
                recorded.append({'category': 'capture_timeout', 'resource_url': None})
            snapshot = call('Snapshot')
            route = call('Route')
            routing = {'route_url': route, 'bound_base': call('BoundBase')} if route != url else {}
            return {'html': snapshot, **routing,
                    'capture_status': 'partial' if timed or recorded or any(pending.values()) or unknown_modules else 'settled',
                    'errors': _capture_errors(recorded, 20), 'error_count': len(recorded), 'pending': pending, 'counts': counts,
                    'engine': _ENGINE, 'dom_bundle': _DOM_BUNDLE,
                    'soft_window_seconds': soft_window, 'unsupported': list(OMISSIONS)}
        parsed = urlsplit(url)
        location = {'href': url, 'protocol': parsed.scheme + ':', 'hostname': parsed.hostname,
                    'host': parsed.netloc, 'port': str(parsed.port or ''), 'pathname': parsed.path or '/',
                    'search': '?' + parsed.query if parsed.query else '',
                    'hash': '#' + parsed.fragment if parsed.fragment else '', 'origin': _origin(url)}
        pending_parse = int(call('ParseStart', source))
        while pending_parse:
            pending_parse = int(call('ParseResume'))
        call('ParseEnd')
        call('Boot', url, json.dumps(location), json.dumps(targets), _WRITES.pattern)
        booted = True
        if int(call('Policy')):
            errors.append({'category': 'csp_policy_unsupported', 'resource_url': None})
        original_base = call('Base')
        base = ''
        if original_base:
            _send(channel, {'kind': 'base', 'value': original_base})
            response = _receive(channel)
            if response.get('timing') is True:
                raise URLTimeoutError('JS loading deadline exceeded')
            base = response['base']
            call('SetBase', base)
        def drain():
            """Drain native jobs under the cumulative per-capture cap."""
            try:
                native.jobs()
            finally:
                counts['promise_jobs'] = native.job_count
        def scripts(*, initial=False):
            """Execute each discovered accepted script once; no source fetch starts after the soft window."""
            nonlocal unfetched
            found = json.loads(call('Scripts'))
            if not found:
                return 0
            # Resolve this entire discovery batch against the same base, even after an inline push.
            current = original_base if initial else call('Base')
            explicit = base if current == original_base else current
            binding = {'base_href': current} if explicit else {'route_url': call('Route')}
            script_base = _request_base(binding, url)
            for script in found:
                script['kind'] = _script_kind(script['type'], script['nomodule'])
            accepted = sorted((script for script in found if script['kind']),
                              key=lambda item: item['defer'] or item['kind'] == 'module')
            for position, script in enumerate(accepted):
                text = script['text']
                name = script_base.partition('#')[0] + '#inline-' + str(script['index'])
                success = False
                module = script['kind'] == 'module'
                if script['src']:
                    if time.monotonic() >= soft_end:
                        # Unfetched sources stay pending requests; later scripts never run out of order.
                        unfetched += sum(bool(item['src']) for item in accepted[position:])
                        break
                    response = request({'url': script['src'], 'kind': script['kind'], **binding})
                    if response.get('error') or not 200 <= response['status'] < 300:
                        errors.append({'category': 'script_resource_failed', 'resource_url': None})
                        call('ScriptDone', script['index'], 0)
                        continue
                    text, name = response['body'], response['url']
                unfetched_before = unfetched
                active = not module
                if active:
                    aliases = {}
                    if initial and targets and script['src'] is None:
                        aliases = {callback: selector for selector, callback in _stored_writes(text)
                                   if callback and selector in targets}
                    call('StartScript', script['index'], json.dumps(aliases) if aliases else '')
                try:
                    native.eval(text, name, module=module, meta_url=name if script['src'] else script_base)
                    if active:
                        active = False
                        call('EndScript')
                    drain()
                    success = True
                except NativeError as exc:
                    if exc.timing or exc.resource:
                        raise
                    if active:
                        call('EndScript')
                    if unfetched == unfetched_before:
                        errors.append({'category': 'script_execution_failed', 'resource_url': None})
                call('ScriptDone', script['index'], int(success))
            return len(found)
        scripts(initial=True)
        call('Ready')
        drain()
        call('Loaded')
        drain()
        # Loading ages page timers only by its fetches, so a busy host cannot change which timers run.
        page_started = time.monotonic() - waited
        while True:
            if deadline is not None and time.monotonic() >= deadline:
                raise URLTimeoutError('JS loading deadline exceeded')
            now = (time.monotonic() - page_started) * 1000
            call('Clock', int(now))
            queue = json.loads(call('Requests'))
            for queued in queue:
                # Unserved requests and their promises stay pending in the receipt.
                if time.monotonic() >= soft_end:
                    return finish(inspect_pending())
                response = request({**queued, 'kind': 'api'})
                call('Complete', json.dumps({**response, 'id': queued['id']}))
            drain()
            added = scripts()
            for timer in sorted(json.loads(call('Timers')), key=lambda item: (item['due'], item['id'])):
                if timer['due'] > now:
                    continue
                # Animation frames stay bounded by the soft window, not the callback cap.
                counts['timer_callbacks'] += not timer['frame']
                if counts['timer_callbacks'] > 200:
                    raise NativeError('timer callback limit exceeded', resource=True, fallback='timers')
                call('RunTimer', timer['id'], int(now))
                drain()
            timers = json.loads(call('Timers', int(bool(targets) and not queue and not added)))
            pending = inspect_pending(timers)
            if time.monotonic() >= soft_end:
                return finish(pending)
            if not (pending['requests'] or queue or added or pending['jobs']):
                one_shots = [t for t in timers if not t['repeat'] and not t['frame']]
                due = min((t['due'] for t in one_shots), default=math.inf)
                if due > now + SETTLE_MS:
                    if not any(t['content'] and page_started + t['due'] / 1000 < soft_end for t in one_shots):
                        return finish(pending)
                    # Wake for the next one-shot without spinning through idle frames and intervals.
                    time.sleep(max(0, page_started + due / 1000 - time.monotonic()))
                    if time.monotonic() >= soft_end:
                        return finish(pending)
                    continue
            if not queue and not added:
                time.sleep(0.005)
    except (NativeError, URLTimeoutError) as exc:
        if isinstance(exc, NativeError) and not exc.timing:
            raise
        # Refuse an exceeded quota here: once told about timing, the parent may cancel this worker within one second.
        native.recovery_deadline = deadline + 1 if deadline is not None else time.monotonic() + 1
        if booted:
            call('AbortScript')
        native.recovery_deadline = min(time.monotonic() + 1, native.recovery_deadline)
        _send(channel, {'kind': 'timing', 'recovery_deadline': native.recovery_deadline})
        if not booted:
            raise URLTimeoutError('JS initialization timing stop') from exc
        return finish(inspect_pending(), timed=True)
    finally:
        native.close()
