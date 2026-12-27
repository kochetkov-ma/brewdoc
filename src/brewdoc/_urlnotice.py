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
    |(?:(?:oops|sorry|error),?\ )?(?:something(?:\ has|'s)?\ (?:went|gone)\ wrong|something\ is\ broken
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
_SHARING = re.compile(r"(?:share|follow|find) ?(?:this|us|on|via|with|page|article|:| )*|teilen|partager|compartir|"
                      r"compartilhar|partilhar|поделиться", re.I)
# Only a footer without a tag of its own needs this: it holds a link to such a page.
_LEGAL = re.compile(r"\b(?:privacy|terms (?:of|and)|legal notice|imprint|impressum|datenschutz|mentions légales"
                    r"|confidentialité|aviso legal|privacidad\w*|конфиденциальност\w*)", re.I)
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


def _named_kind(node) -> str | None:
    """Name the furniture that one element is by its role, its names and, for a cookie notice, its text."""
    names = htmltext._names(node)
    if node.tag == "nav" or htmltext._role(node) == "navigation" or names & _PATH_NAMES:
        return None if _is_wrapper(node) else _NAVIGATION
    if (any(name.startswith(_CONSENT_NAMES) for name in names) or htmltext._role(node) in _DIALOGS) and not _is_wrapper(node):
        text = node.text(separator=" ")
        if _COOKIES.search(text) and _AGREE.search(text):
            return _CONSENT
    return _SHARE if names & _SHARE_NAMES and not _is_wrapper(node) else None


def _leads(link, url) -> str:
    """Tell where a link goes: "home" also stands for this page itself, else "site" or "away"."""
    try:
        target = urlsplit(link.attributes["href"])
        host = target.hostname
    except ValueError:
        return "site"
    if host not in (None, url.hostname):
        return "away"
    return "home" if target.path in ("", "/", url.path) and not target.query else "site"


def _is_footer(branch, url) -> bool:
    """Recognize a footer without a tag: mostly links, one to legal terms and none to another page of the site."""
    links = [(link, _LEGAL.search(link.text(separator=" "))) for link in branch.css("a[href]")]
    return (any(legal for _link, legal in links)
            and branch.css_first("main, article, table, h1, h2, h3") is None
            and all(legal or _leads(link, url) != "site" for link, legal in links)
            and 2 * sum(len(link.text(strip=True)) for link, _legal in links) >= len(branch.text(strip=True)))


def _only_footers(nodes: list, errors: set, url) -> bool:
    """Tell whether texts beside an error stand in footers. A footer is the largest part without the error."""
    branches = {}
    for node in nodes:
        branch = None
        for parent in htmltext._ancestors(node):
            if parent.mem_id in errors:
                break
            branch = parent
        if branch is None:
            return False
        branches[branch.mem_id] = branch
    return all(_is_footer(branch, url) for branch in branches.values())


def only_notice(snapshot: bytes, url: str) -> str | None:
    """Name what stands in place of the content of a page, or return None as soon as one text may be content."""
    parser = htmltext.LexborHTMLParser(snapshot)
    parser.strip_tags(["script", "style", "template", "noscript"])
    if parser.body is None or len(parser.body.text()) > _TEXT_LIMIT:
        return None
    address, kinds, found, errors, forms, rest = urlsplit(url), {}, set(), set(), False, []
    for node in _page_nodes(parser.body):
        text = node.text().strip() if node.tag == "-text" else ""
        icon = node.tag == "img" and node.attributes.get("alt")
        if not (icon or any(map(str.isalnum, text))) or _WAITING.fullmatch(text):
            continue
        around = list(htmltext._ancestors(node))
        if len(around) > htmltext._DEPTH_LIMIT:
            return None
        for parent in around:
            if parent.mem_id not in kinds:
                kinds[parent.mem_id] = _named_kind(parent), htmltext._role(parent) in _DIALOGS and any(
                    map(htmltext._is_field, parent.css("input, select, textarea")))
        kind = next((kinds[parent.mem_id][0] for parent in around if kinds[parent.mem_id][0]), None)
        link = next((parent for parent in around if parent.tag == "a" and parent.attributes.get("href")), None)
        if kind == _SHARE and link is None and not _SHARING.fullmatch(text):
            kind = None  # Such as the price of a share.
        if kind is None and _says_failure(text):
            kind = _ERROR
            errors.update(parent.mem_id for parent in around)
        if kind:
            found.add(kind)
        elif any(kinds[parent.mem_id][1] for parent in around):
            forms = True  # A question to the reader, such as how satisfied he is.
        elif not (any(parent.tag == "button" or htmltext._role(parent) == "button" for parent in around)
                  or link is not None and (_leads(link, address) == "home" or icon and urlsplit(
                      node.attributes.get("src") or "").path.lower().endswith(".svg"))):
            rest.append(node)
    if not found or (forms or rest) and not (errors and _only_footers(rest, errors, address)):
        return None
    return next(kind for kind in _KINDS if kind in found)


def holds_content(snapshot: bytes, url: str) -> bool:
    """Tell whether a page shows something to read that is neither a loading label nor a notice."""
    if _lacks_text(snapshot) or only_notice(snapshot, url):
        return False
    texts = [text for node in _page_nodes(_page_body(snapshot)) if node.tag == "-text" and (text := node.text().strip())]
    return not texts or not all(map(_WAITING.fullmatch, texts))
