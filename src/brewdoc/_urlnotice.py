"""Pages whose scripts showed no content: only an error, a cookie notice, share links or navigation. No requests."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from brewdoc import htmltext
from brewdoc._urlpage import _APP_ROOTS, _WAITING, _lacks_text, _page_body, _page_nodes

_ERROR, _CONSENT, _SHARE, _NAVIGATION = "an error message", "a cookie notice", "share links", "navigation"
_KINDS = (_ERROR, _CONSENT, _SHARE, _NAVIGATION)
_OBJECT = r"(?: (?:the|this|your|our|any|some))?(?: [^\W\d]+){0,3}"
# One whole sentence each. A sentence that says more, such as what went wrong in a reactor, is content.
_FAILURE = re.compile(r"""(?:
    (?:oops|ooops|whoops|uh[ -]?oh|sorry|error)
    |(?:(?:oops|sorry|error),?\ )?(?:something(?:\ has|'s)?\ (?:went|gone)\ wrong(?:\ and\ this\ page\ crashed)?|something\ is\ broken
        |an?\ (?:(?:unexpected|unknown|internal|application|client-side|server)\ )*(?:error|exception)\ (?:has\ )?occurred
        |application\ error|unexpected\ (?:application\ )?error)
        (?:\ (?:on\ our\ (?:end|side)|here|(?:while|when)\ (?:loading|fetching|rendering|showing)OBJECT))?
    |(?:(?:sorry|oops),?\ )?(?:(?:we|it)\ )?(?:(?:could|can|were|are)(?:n't|\ not)|cannot|unable\ to|failed\ to
        |(?:we're\ |are\ )?having\ (?:trouble|problems))(?:\ (?:able|to))*\ (?:load|fetch|display|retriev|render)(?:e|ing)?OBJECT
    |(?:please\ )?(?:try|refresh|reload|retry)(?:\ (?:and|or|again|later|refresh(?:ing)?|reload(?:ing)?|try|the|this|your
        |page|browser|in|a|few|minutes?|moments?))*
    |etwas\ ist\ schief\ ?gelaufen|(?:es\ ist\ )?ein\ (?:unerwarteter\ )?fehler\ (?:ist\ )?aufgetreten
    |bitte\ (?:versuchen\ sie|versuche)\ es\ (?:später\ )?(?:noch\ einmal|erneut|nochmals?)
    |une\ erreur\ (?:inattendue\ )?(?:est\ survenue|s'est\ produite)|(?:veuillez\ )?(?:réessayer|réessayez)(?:\ plus\ tard)?
    |algo\ (?:ha\ )?(?:salió|salido|ido)\ mal|(?:se\ )?ha\ (?:ocurrido|producido)\ un\ error(?:\ inesperado)?
    |(?:por\ favor,?\ )?(?:inténtalo|inténtelo|intente|intenta)\ (?:de\ nuevo|otra\ vez)(?:\ más\ tarde)?
    |algo\ (?:correu\ mal|deu\ errado)|ocorreu\ um\ erro(?:\ inesperado)?|(?:por\ favor,?\ )?tente\ (?:novamente|de\ novo)(?:\ mais\ tarde)?
    |что-то\ пошло\ не\ так|произошла\ (?:непредвиденная\ )?ошибка
    |(?:пожалуйста,?\ )?(?:попробуйте|повторите)\ (?:ещ[её]\ раз|снова|попытку|позже)(?:\ позже)?
    )""".replace("OBJECT", _OBJECT.replace(" ", r"\ ")), re.I | re.X)
_COOKIES = re.compile(r"\bcookies?\b|\bкуки\b|\bgdpr\b", re.I)
_AGREE = re.compile(r"\b(?:accept|agree|consent|declin|reject|akzept|zustimm|einwillig|ablehn|refus|acept|rechaz|aceit"
                    r"|rejeit|соглас|прин[яи])", re.I)
# A notice says that the site uses cookies. A recipe or a study does not.
_USES = re.compile(r"\b(?:us(?:e[sd]?|ing|age|o|a|amos)\b|requir|stor(?:e|ing)|nutz|verwend|setz|einsatz|utili[sz]|использ)", re.I)
_SHARING = re.compile(r"(?:share|follow|find) ?(?:this|us|on|via|with|page|article|:| )*|teilen|partager|compartir|"
                      r"compartilhar|partilhar|поделиться", re.I)
# Only a footer without a tag of its own needs this: it holds a link to such a page.
_LEGAL = re.compile(r"\b(?:privacy|terms (?:of|and)|legal notice|imprint|impressum|datenschutz|mentions légales"
                    r"|confidentialité|aviso legal|privacidad\w*|конфиденциальност\w*)", re.I)
# A price, a weight or a time of day. No notice names one.
_AMOUNT = re.compile(r"[$\xa3-\xa5\u20a0-\u20cf]|\d\s*(?:eur|usd|gbp|chf|brl|rub|k?g|ml)\b|\b\d{1,2}:\d\d\b", re.I)
# Chinese and Japanese write without spaces, so each of their signs counts as a word.
_WORD = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]|[^\W\d_\u3040-\u30ff\u3400-\u9fff]+")
# A button or a link home says this much at most, and so many of them may stand beside a notice.
_LABEL_WORDS, _LABELS = 6, 3
_CONSENT_WORDS = 60
# A longer text about cookies is a policy, which is content.
_NOTICE_WORDS = 200
_CONSENT_NAMES = ("cookie", "consent", "gdpr", "onetrust")
_SHARE_NAMES = frozenset({"addtoany", "share", "sharedaddy", "sharing", "social"})
_PATH_NAMES = frozenset({"breadcrumb", "breadcrumbs", "pagination"})
_DIALOGS = frozenset({"dialog", "alertdialog"})
_SENTENCE_END = re.compile(r"[\n.!?\u2026:]+")
# A page with more text than this is more than a notice, which also bounds the work.
_TEXT_LIMIT = 20_000


def _says_failure(text: str) -> bool:
    """Tell whether every sentence of a text says only that something failed or should be tried again."""
    sentences = [" ".join(part.split()) for part in _SENTENCE_END.split(text.replace("\u2019", "'"))]
    return any(sentences) and all(map(_FAILURE.fullmatch, filter(None, sentences)))


def _is_wrapper(node) -> bool:
    """Tell a frame of the page, whose class may only note that a banner is open, from the banner itself."""
    return node.tag in ("html", "body", "main", "article") or node.css_first(
        "main, article, table, h1, " + _APP_ROOTS) is not None


def _is_label(text: str) -> bool:
    """Tell the words on a button, such as "Back to the start page", from an entry of a list or a sentence."""
    return len(_WORD.findall(text)) <= _LABEL_WORDS and re.search(r"[\d.@\u3002]", text) is None


def _is_card(link) -> bool:
    """Tell a card with a heading and more text from a logo or a button, wherever it leads."""
    heading = link.css_first("h1, h2, h3, h4, h5, h6")
    return heading is not None and len(_WORD.findall(link.text(separator=" "))) > len(_WORD.findall(heading.text(separator=" ")))


def _is_path(node) -> bool:
    """Tell a path or a row of page numbers from a list of entries: few short names, at most one without a link."""
    named = [part for part in _page_nodes(node) if part.tag == "-text" and re.search(r"[^\W\d_]{2}", part.text())]
    links = [any(parent.tag == "a" for parent in htmltext._ancestors(part)) for part in named]
    if len(node.css("img[alt]")) > _LABELS or any(map(_is_card, node.css("a[href]"))):
        return False
    if "pagination" in htmltext._names(node) and len(named) > 2 and not any(
            line.strip().isdecimal() for line in node.text(separator="\n").split("\n")):
        return False  # Page numbers are missing, so this wraps a list.
    return len(named) <= _LABEL_WORDS and links.count(False) <= 1 and all(_is_label(part.text()) for part in named)


def _asks_consent(node) -> bool:
    """Recognize a cookie notice by its name or role and by the question whether the site may use cookies.
    Each title needs a button or field to answer. Without any of these, no sentence may say anything else."""
    if not (any(name.startswith(_CONSENT_NAMES) for name in htmltext._names(node)) or htmltext._role(node) in _DIALOGS):
        return False
    text = node.text(separator=" ")
    if len(_WORD.findall(text)) > _NOTICE_WORDS:
        return False
    sentences = [part for part in _SENTENCE_END.split(text) if part.strip()]
    controls = len(node.css("button, [role=button], input"))
    return (any(_COOKIES.search(part) and _USES.search(part) for part in sentences) and bool(_AGREE.search(text))
            and not _AMOUNT.search(text) and len(node.css("h1, h2, h3, h4, h5, h6")) <= controls
            and (controls > 0 or all(_COOKIES.search(part) or _AGREE.search(part) for part in sentences)))


def _holds_banner(node) -> bool:
    """Tell whether a whole cookie notice with a button stands inside, so that the rest may be the page."""
    return any(inner.mem_id != node.mem_id and inner.css_first("button, [role=button], input") is not None
               and _asks_consent(inner)
               for inner in node.css("[class], [id], [role]"))


def _named_kind(node) -> str | None:
    """Name the furniture that one element is by its role, its names and, for a cookie notice, its text."""
    names = htmltext._names(node)
    menu = node.tag == "nav" or htmltext._role(node) == "navigation"
    if menu or names & _PATH_NAMES and node.css_first("a[href]") is not None and _is_path(node):
        return None if _is_wrapper(node) or menu and not _is_path(node) else _NAVIGATION
    if _asks_consent(node) and not _is_wrapper(node) and not _holds_banner(node):
        return _CONSENT
    return _SHARE if names & _SHARE_NAMES and not _is_wrapper(node) else None


def _leads(link, url, places=frozenset()) -> str:
    """Tell where a link goes: "home" also stands for one of the `places` on this page, else "site" or "away".
    Any other fragment is the address of a view, such as `#/item/7`."""
    try:
        target = urlsplit(link.attributes["href"])
        host = target.hostname
    except ValueError:
        return "site"
    if target.scheme in ("javascript", "mailto"):
        return "home"
    if host not in (None, url.hostname):
        return "away"
    return "home" if (target.path in ("", "/", url.path) and not target.query
                      and (not target.fragment.strip("!/") or target.fragment in places)) else "site"


def _shares(link, text: str, url) -> bool:
    """Recognize a link that shares the page: the short name of a service, and no page of this site."""
    text = _SHARING.sub("", text)
    return (_is_label(text) and len(_WORD.findall(text)) <= 2
            and (_leads(link, url) != "site" or "share" in link.attributes["href"].lower()))


def _is_footer(branch, url) -> bool:
    """Recognize a footer without a tag: mostly links, one to legal terms and none to another page of the site."""
    links = [(link, _LEGAL.search(link.text(separator=" "))) for link in branch.css("a[href]")]
    return (not _AMOUNT.search(branch.text(separator=" ")) and any(legal for _link, legal in links)
            and branch.css_first("main, article, table, h1, h2, h3") is None
            and all(legal or _leads(link, url) != "site" for link, legal in links)
            and 2 * sum(len(link.text(strip=True)) for link, _legal in links) >= len(branch.text(strip=True)))


def _beside_error(nodes: list, errors: set, url) -> list:
    """Return the texts beside an error that stand in no menu of a header and in no footer.
    A footer is the largest part without the error."""
    footers, kept = {}, []
    for node in nodes:
        branch, tags = None, set()
        for parent in htmltext._ancestors(node):
            tags.add(parent.tag)
            if parent.mem_id not in errors:
                branch = parent
        if branch is not None and branch.mem_id not in footers:
            footers[branch.mem_id] = _is_footer(branch, url)
        if not (branch is not None and footers[branch.mem_id] or "nav" in tags and tags & {"header", "footer", "aside"}):
            kept.append(node)
    return kept


def _text_of(node) -> str:
    """Return the text of a text node or button, or the name of a picture."""
    return (node.attributes.get("alt") or "" if node.tag == "img" else
            node.text(separator=" ") if node.tag in ("-text", "button") else "").strip()


def _near_cookies(node, errors: set) -> bool:
    """Tell whether a text stands in a short part about cookies, whatever its names. That part holds no error."""
    for parent in htmltext._ancestors(node):
        text = parent.text(separator=" ")
        if parent.mem_id in errors or len(_WORD.findall(text)) > _CONSENT_WORDS:
            break
        if _COOKIES.search(text):
            return _AMOUNT.search(text) is None
    return False


def _read_notice(snapshot: bytes, url: str) -> tuple[str | None, list | None, set]:
    """Name what stands in place of the content of a page. Return also the texts that may be content, None on a page
    too long or too deep for a mere notice, and the `mem_id` of each element around an error message."""
    parser = htmltext.LexborHTMLParser(snapshot)
    parser.strip_tags(["script", "style", "template", "noscript"])
    if parser.body is None or len(parser.body.text()) > _TEXT_LIMIT:
        return None, None, set()
    contexts = {}
    buttons = [node for node in parser.body.css("button") if htmltext._contextual_button(node, contexts)
               and not any(map(htmltext._hidden, htmltext._ancestors(node)))]
    places = {node.attributes.get("id") for node in parser.body.css("[id]")} | {"top"}
    address, kinds, found, errors, forms, rest, labels = urlsplit(url), {}, set(), set(), False, [], {}
    for node in (*_page_nodes(parser.body), *buttons):
        text = _text_of(node)
        if not any(map(str.isalnum, text)) or _WAITING.fullmatch(text):
            continue
        around = list(htmltext._ancestors(node))
        if len(around) > htmltext._DEPTH_LIMIT:
            return None, None, errors
        for parent in around:
            if parent.mem_id not in kinds:
                kinds[parent.mem_id] = _named_kind(parent), htmltext._role(parent) in _DIALOGS and any(
                    map(htmltext._is_field, parent.css("input, select, textarea")))
        kind = next((kinds[parent.mem_id][0] for parent in around if kinds[parent.mem_id][0]), None)
        link = next((parent for parent in around if parent.tag == "a" and parent.attributes.get("href")), None)
        button = next((parent for parent in (node, *around) if parent.tag == "button" or htmltext._role(parent) == "button"), None)
        owner = button or link
        label = text if node.tag == "img" or owner is None else owner.text(separator=" ")
        card = link is not None and _is_card(link)
        if kind == _SHARE and (card or not (_shares(link, label, address) if link is not None else _SHARING.fullmatch(text))):
            kind = None  # Such as the price of a share, or a list of posts.
        if kind is None and _says_failure(text):
            kind = _ERROR
            errors.update(parent.mem_id for parent in around)
        if kind:
            found.add(kind)
        elif any(kinds[parent.mem_id][1] for parent in around):
            forms = True  # A question to the reader, such as how satisfied he is.
        elif not card and _is_label(label) and (button is not None or link is not None and (
                _leads(link, address, places) == "home" or node.tag == "img" and urlsplit(
                    node.attributes.get("src") or "").path.lower().endswith(".svg"))):
            labels[owner.mem_id] = node
        else:
            rest.append(node)
    if len(labels) > _LABELS:
        rest.extend(labels.values())  # So many are a list, not the way out of a notice.
    if errors:
        rest = _beside_error(rest, errors, address)
    if not found or rest or forms and not errors:
        return None, rest, errors
    return next(kind for kind in _KINDS if kind in found), rest, errors


def only_notice(snapshot: bytes, url: str) -> str | None:
    """Name what stands in place of the content of a page, or return None if one text may be content."""
    return _read_notice(snapshot, url)[0]


def holds_content(snapshot: bytes, url: str) -> bool:
    """Tell whether a page shows something to read that is neither a loading label nor a notice."""
    if _lacks_text(snapshot):
        return False
    notice, rest, _errors = _read_notice(snapshot, url)
    if notice or rest or rest is None:
        return not notice
    texts = [text for node in _page_nodes(_page_body(snapshot)) if node.tag == "-text" and (text := node.text().strip())]
    return not texts or not all(map(_WAITING.fullmatch, texts))
