"""Bounded display rules for URL snapshots at the capture viewport."""

import re


_SELECTOR = re.compile(r"([a-zA-Z][\w-]*)?([.#][a-zA-Z_][\w-]*)?", re.ASCII)
_WIDTH = re.compile(r"(?:(?:screen|all)\s+and\s*)?\(\s*(min|max)-width\s*:\s*([0-9]{1,6})px\s*\)")
_DISPLAY = re.compile(r"(none|block|inline|inline-block|flex|grid|table|table-row|table-cell|list-item)\s*(!\s*important)?")
_MAX_CSS = 64 * 1024
_MAX_SELECTORS = 64
_MAX_MATCHES = 4096


def _active(media):
    media = media.strip().lower()
    if media in ("", "all", "screen"):
        return True
    if media == "print":
        return False
    if match := _WIDTH.fullmatch(media):
        bound = int(match[2])
        return 1024 >= bound if match[1] == "min" else 1024 <= bound
    raise ValueError


def _plain_css(css):
    if "/*" in css:
        css = re.sub(r"/\*.*?(?:\*/|\Z)", " ", css, flags=re.S)
    if any(token in css for token in ("*/", "\\", '"', "'")):
        raise ValueError
    return css


def _display(declarations):
    # Semicolons in functions and nested values are not declaration boundaries.
    declarations = declarations.lower()
    if "display" not in declarations and "all" not in declarations:
        return None
    if re.search(r"[(){}\[\]]", declarations):
        raise ValueError
    winner = None
    for declaration in declarations.split(";"):
        name, _, value = declaration.partition(":")
        if name.strip() == "all":
            raise ValueError
        if name.strip() == "display":
            match = _DISPLAY.fullmatch(value.strip())
            if not match:
                raise ValueError
            if not winner or match[2] or not winner[0]:
                winner = bool(match[2]), match[1]
    return winner


def _rules(css):
    """Reject ambiguous sheets before applying any partial cascade."""
    media = selector = None
    tokens = re.split(r"([{}])", css)
    for head, brace in zip(tokens[::2], tokens[1::2]):
        head = head.strip()
        if brace == "{":
            if selector is not None:
                raise ValueError
            if re.match(r"@media(?=\s|\()", head, re.I):
                if media is not None:
                    raise ValueError
                media = _active(head[6:])
            else:
                selector = head
        elif selector is None:
            if media is None or head:
                raise ValueError
            media = None
        else:
            if media is not False and (display := _display(head)):
                for item in selector.split(","):
                    yield item.strip(), display
            selector = None
    if media is not None or selector is not None or tokens[-1].strip():
        raise ValueError


def apply_display(parser):
    """Represent supported stylesheet winners before higher-priority inline declarations."""
    winners = {}
    size = selectors = matches = 0
    try:
        for style in parser.css("style"):
            attrs = style.attributes
            if (attrs.get("type") or "text/css").strip().lower() != "text/css":
                continue
            css = style.text()
            size += len(css)
            if size > _MAX_CSS:
                return
            lowered = css.lower()
            if "display" not in lowered and "all" not in lowered and "\\" not in css:
                continue
            if not _active(attrs.get("media") or ""):
                continue
            for selector, (important, value) in _rules(_plain_css(css)):
                selectors += 1
                match = _SELECTOR.fullmatch(selector)
                if selectors > _MAX_SELECTORS or not selector or not match:
                    return
                rank = (important, "#" in selector, "." in selector, bool(match[1]))
                for node in parser.css(selector):
                    matches += 1
                    if matches > _MAX_MATCHES:
                        return
                    if node.mem_id not in winners or rank >= winners[node.mem_id][0]:
                        winners[node.mem_id] = (rank, node, value)
    except ValueError:
        return
    for rank, node, value in winners.values():
        inline = node.attributes.get("style") or ""
        try:
            current = _display(_plain_css(inline))
        except ValueError:
            continue
        if current and current[0] >= rank[0]:
            continue
        if value == "none":
            node.attrs["hidden"] = ""
        elif current and current[1] == "none":
            node.attrs["style"] = f"display:{value}!important;{inline}"
