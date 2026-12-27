"""Closed lists for the first cause of an incomplete page. Everything else that a page names becomes `other`."""

import re
from urllib.parse import urlsplit

KINDS = ("browser_function", "script_error", "request_header", "request_method", "limit", "scripts_not_started",
         "loading_text")
# Global names of browsers, supported by the engine or not.
FUNCTIONS = frozenset("""
    AbortController AbortSignal AbstractRange AnalyserNode Animation AnimationEvent Atomics Attr Audio
    AudioBuffer AudioContext AudioNode BeforeUnloadEvent Blob BroadcastChannel ByteLengthQueuingStrategy
    CDATASection CSS CSSMediaRule CSSRule CSSStyleDeclaration CSSStyleRule CSSStyleSheet CSSUnitValue
    CanvasGradient CanvasPattern CanvasRenderingContext2D CharacterData Clipboard ClipboardEvent ClipboardItem
    CloseEvent Comment CompositionEvent CompressionStream CookieStore CountQueuingStrategy Credential
    CredentialsContainer Crypto CryptoKey CustomElementRegistry CustomEvent CustomStateSet DOMException
    DOMImplementation DOMMatrix DOMMatrixReadOnly DOMParser DOMPoint DOMPointReadOnly DOMQuad DOMRect
    DOMRectList DOMRectReadOnly DOMStringMap DOMTokenList DataTransfer DecompressionStream
    DedicatedWorkerGlobalScope DeviceMotionEvent DeviceOrientationEvent Document DocumentFragment
    DocumentTimeline DocumentType DragEvent Element ElementInternals ErrorEvent Event EventSource EventTarget
    File FileList FileReader FinalizationRegistry Float16Array FocusEvent FontFace FormData FormDataEvent GPU
    GamepadEvent Geolocation HTMLAllCollection HTMLAnchorElement HTMLAreaElement HTMLAudioElement HTMLBRElement
    HTMLBaseElement HTMLBodyElement HTMLButtonElement HTMLCanvasElement HTMLCollection HTMLDataListElement
    HTMLDetailsElement HTMLDialogElement HTMLDivElement HTMLDocument HTMLElement HTMLEmbedElement
    HTMLFieldSetElement HTMLFormControlsCollection HTMLFormElement HTMLHRElement HTMLHeadElement
    HTMLHeadingElement HTMLHtmlElement HTMLIFrameElement HTMLImageElement HTMLInputElement HTMLLIElement
    HTMLLabelElement HTMLLegendElement HTMLLinkElement HTMLMapElement HTMLMediaElement HTMLMetaElement
    HTMLMeterElement HTMLOListElement HTMLObjectElement HTMLOptGroupElement HTMLOptionElement
    HTMLOptionsCollection HTMLOutputElement HTMLParagraphElement HTMLPictureElement HTMLPreElement
    HTMLProgressElement HTMLScriptElement HTMLSelectElement HTMLSlotElement HTMLSourceElement HTMLSpanElement
    HTMLStyleElement HTMLTableCellElement HTMLTableElement HTMLTableRowElement HTMLTableSectionElement
    HTMLTemplateElement HTMLTextAreaElement HTMLTitleElement HTMLTrackElement HTMLUListElement
    HTMLUnknownElement HTMLVideoElement HashChangeEvent Headers Highlight History IDBCursor IDBDatabase IDBIndex
    IDBKeyRange IDBObjectStore IDBRequest IDBTransaction Image ImageBitmap ImageBitmapRenderingContext ImageData
    InputEvent IntersectionObserver IntersectionObserverEntry Intl Iterator KeyboardEvent KeyframeEffect
    Location Lock LockManager MediaError MediaQueryList MediaQueryListEvent MediaRecorder MediaSource
    MediaStream MediaStreamTrack MessageChannel MessageEvent MessagePort MimeType MouseEvent MutationObserver
    MutationRecord NamedNodeMap Navigation Navigator NavigatorUAData Node NodeFilter NodeList Notification
    OfflineAudioContext OffscreenCanvas Option PageTransitionEvent Path2D PaymentRequest Performance
    PerformanceEntry PerformanceMark PerformanceMeasure PerformanceNavigation PerformanceNavigationTiming
    PerformanceObserver PerformanceResourceTiming PerformanceTiming PermissionStatus Permissions Plugin
    PluginArray PointerEvent PopStateEvent ProcessingInstruction ProgressEvent PromiseRejectionEvent
    PublicKeyCredential PushManager RTCIceCandidate RTCPeerConnection RTCSessionDescription RadioNodeList Range
    ReadableStream ReadableStreamDefaultReader Report ReportingObserver Request ResizeObserver
    ResizeObserverEntry Response SVGAElement SVGCircleElement SVGElement SVGGraphicsElement SVGPathElement
    SVGRectElement SVGSVGElement SVGTextElement SVGUseElement SecurityPolicyViolationEvent Selection
    ServiceWorker ServiceWorkerContainer ServiceWorkerRegistration ShadowRoot SharedArrayBuffer SharedWorker
    Slottable SpeechRecognition SpeechSynthesisUtterance StaticRange Storage StorageEvent StorageManager
    StyleSheet StyleSheetList SubmitEvent SubtleCrypto TaskController Temporal Text TextDecoder
    TextDecoderStream TextEncoder TextEncoderStream TextTrack TimeRanges ToggleEvent TouchEvent TransformStream
    TransitionEvent TreeWalker UIEvent URL URLPattern URLSearchParams VTTCue ValidityState ViewTransition
    WeakRef WebAssembly WebGL2RenderingContext WebGLRenderingContext WebKitCSSMatrix WebSocket WheelEvent Window
    Worker WorkerGlobalScope WritableStream WritableStreamDefaultWriter XMLDocument XMLHttpRequest
    XMLHttpRequestEventTarget XMLHttpRequestUpload XMLSerializer XPathEvaluator XPathExpression XPathResult
    XSLTProcessor alert atob blur btoa caches cancelAnimationFrame cancelIdleCallback clearInterval clearTimeout
    clientInformation close confirm cookieStore createImageBitmap crossOriginIsolated crypto customElements
    devicePixelRatio document documentPictureInPicture escape external fetch focus frameElement frames
    getComputedStyle getSelection history importScripts indexedDB innerHeight innerWidth isSecureContext
    launchQueue length localStorage location locationbar matchMedia menubar moveBy moveTo navigation navigator
    onmessage open opener origin outerHeight outerWidth pageXOffset pageYOffset parent performance personalbar
    postMessage print prompt queueMicrotask reportError requestAnimationFrame requestIdleCallback resizeBy
    resizeTo scheduler screen screenLeft screenTop screenX screenY scroll scrollBy scrollTo scrollX scrollY
    scrollbars self sessionStorage setImmediate setInterval setTimeout showDirectoryPicker showOpenFilePicker
    showSaveFilePicker speechSynthesis status statusbar stop structuredClone styleMedia toolbar top trustedTypes
    unescape visualViewport webkitAudioContext webkitRequestAnimationFrame webkitSpeechRecognition webkitURL
    window
""".split())
HEADERS = frozenset("""
    accept accept-charset accept-encoding accept-language authorization cache-control content-encoding content-language
    content-length content-type cookie cookie2 connection date dnt etag expect forwarded from host if-match
    if-modified-since if-none-match if-range if-unmodified-since keep-alive last-event-id link origin pragma prefer
    priority proxy-authorization range referer save-data sec-fetch-dest sec-fetch-mode sec-fetch-site sec-fetch-user te
    traceparent tracestate trailer transfer-encoding upgrade user-agent via x-amz-date x-amz-security-token x-amz-target
    x-api-key x-auth-token x-client-version x-correlation-id x-csrf-token x-csrftoken x-forwarded-for x-forwarded-host
    x-http-method-override x-request-id x-requested-with x-xsrf-token
""".split())
METHODS = frozenset(("CONNECT", "DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT", "TRACE"))
LIMITS = frozenset(("bytes", "cpu_step", "dom", "heap", "jobs", "requests", "script_size", "storage", "time", "timers"))
NAMES = {"browser_function": FUNCTIONS, "request_header": HEADERS, "request_method": METHODS, "limit": LIMITS}
_BUDGETS = {"URL request count limit exceeded: %d": "requests", "URL aggregate byte limit exceeded: %d": "bytes",
            "URL response byte limit exceeded: %d": "bytes"}
_LINES = 100_000_000


def cause(kind: str, name: str = "", host: str | None = None, line: int | None = None) -> dict:
    """Return one first cause; a name outside our own lists becomes `other`."""
    return {"kind": kind, "name": name if name in NAMES.get(kind, ()) else "other",
            "script_host": host, "script_line": line}


def script_cause(kind: str, name: str, address: str, line: int, known: set[str]) -> dict:
    """Place a cause in a script, but only at an address that the worker itself has run."""
    if kind == "browser_function" and name not in FUNCTIONS:
        kind = "script_error"  # The page misses a name of its own.
    host = urlsplit(address).hostname if address in known else None
    return cause(kind, name, host, line if host and 0 < line <= _LINES else None)


def valid_cause(value: object) -> bool:
    """Accept only what `cause` can build, because the worker shares its process with page code."""
    if value is None:
        return True
    if not isinstance(value, dict) or set(value) != {"kind", "name", "script_host", "script_line"}:
        return False
    kind, name, host, line = value["kind"], value["name"], value["script_host"], value["script_line"]
    return (type(kind) is str and kind in KINDS and type(name) is str
            and (name == "other" or name in NAMES.get(kind, ()))
            and (host is None or type(host) is str and len(host) <= 253
                 and re.fullmatch(r"[a-z0-9_.-]+|[0-9a-f:.]+", host) is not None)
            and (line is None or type(line) is int and host is not None and 0 < line <= _LINES))


def refused_header(headers: dict[str, object]) -> str:
    """Name the first header that the host does not send for a page."""
    names = [name.lower() for name in headers]
    return next((name for name in names if name not in ("accept", "x-requested-with")), names[0] if names else "")


def spent_budget(error: BaseException) -> dict | None:
    """Name the request or byte budget that ended a page, or None after any other refusal."""
    name = _BUDGETS.get(getattr(error, "cause", None))
    return cause("limit", name) if name else None
