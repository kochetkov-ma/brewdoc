"""The short closing summary: what the source file holds beyond the readable text, taken from the inspection report."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from urllib.parse import urljoin

from brewdoc.common import _code_span, _url_target, new_tally, sanitise

SUMMARY_HEADING = "## Source summary"
SUMMARY_BYTES = 1_850                             # 2 KB for the file together with the marker line before it
_LABELS = ("Macros", "Scripts", "Actions", "Attachments", "Embedded pages and media", "Hidden sheets",
          "Sheets left out by --sheet", "Hidden rows and columns", "Hidden shapes", "Hidden text",
          "Comments in the page source", "Layers", "Links", "Form fields", "Defined names", "Formulas", "Images",
          "Text outside the body", "Files inside that BrewDoc cannot read")
_RECORDED_TWICE = ("Macros", "Hidden sheets")     # so that each name counts once per document
_SHEETS = ("Hidden sheets", "Sheets left out by --sheet")
_HIDDEN = ("hidden", "veryHidden", "very_hidden")
# These elements hold or describe a form field that has its own record.
_NO_FIELDS = ("form", "fieldset", "optgroup", "option", "ocxPr", "textInput", "checkBox", "ddList")
# Two letters or more before the colon, so that a Windows path is no address; a macro has its own line.
_ADDRESS = re.compile(r"(?i)(?!data:|vnd\.sun\.star\.script:)[a-z][a-z0-9+.-]+:|//|\\\\")
_BREAKS = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]+")
_ANCHOR = re.compile(r"[}/](a|area)\[[0-9]+\]\Z")
_JUMP = re.compile(r"(GoTo|URI|JavaScript)\Z|ppaction://(hlink(sld|show)jump|noaction)")
# Word fields that run something or load another file; page numbers and plain links do neither.
_FIELD = re.compile(r"(?i)\s*(DDE|DDEAUTO|MACROBUTTON|INCLUDE|INCLUDETEXT|INCLUDEPICTURE|IMPORT|LINK)\b")
# What an action does, in words; an action that is not listed shows its own name.
_ACTIONS = {"Launch": "start a program or open a file", "GoToR": "open another file", "GoToE": "open an attached file",
            "SubmitForm": "send the form", "ResetForm": "clear the form", "ImportData": "load form data",
            "Named": "viewer command", "Hide": "show or hide fields", "SetOCGState": "show or hide layers",
            "Rendition": "play media", "Movie": "play media", "Sound": "play media",
            "ppaction://program": "start a program or open a file", "meta_refresh": "reload or open another page",
            "external-refresh-action": "refresh external data", "ole-load-action": "load an embedded object"}
# Text that the readers leave out, by the element that holds it, then by kind, package part or PDF path.
_SIDE_ELEMENTS = tuple((re.compile(pattern), label) for pattern, label in (
    (r"\}annotation\[[0-9]+\]/", "comments"),
    (r"text:1\.0\}deletion\[[0-9]+\]/|wordprocessingml[^}]*\}del\[[0-9]+\]/", "deleted text"),
    (r"style:1\.0\}(header|footer)(-left|-first)?\[", "headers and footers"),
))
_SIDE_TEXT = tuple((re.compile(pattern), label) for pattern, label in (
    (r"(?i)comment|annotations|/Annots\[[0-9]+\]/(Contents|RC)\Z", "comments"),
    ("/Outlines/", "bookmarks"),
    (r"/(ActualText|Alt)\Z", "alternative texts"),
    (r"(?i)(header|footer)[0-9]*\.xml\Z|\A(header|footer)(-even|-first)?\Z", "headers and footers"),
    ("(?i)charts?(ex)?/", "charts"),
    ("(?i)diagrams?/", "diagrams"),
    ("(?i)drawings?/", "drawings"),
    (r"(?i)(slideLayouts|slideMasters|notesMasters|handoutMasters|glossary)/|\Astyles\.xml\Z", "templates"),
    (r"docProps/|\A(meta|settings)\.xml\Z|\Ametadata-text\Z|/(Title|Subject|Author|Keywords|Creator|Producer)\Z",
     "document properties"),
    ("(?i)customXml/", "custom data"),
))


def _attribute(details: dict, name: str) -> str | None:
    """Read one source attribute that a reader kept as a mapping or as pairs, with or without a namespace."""
    attributes = details.get("source_attributes") or details.get("attributes") or {}
    pairs = attributes.items() if isinstance(attributes, dict) else attributes
    return next((value for key, value in pairs if key.rpartition("}")[2] == name), None)


def _entry(finding: dict) -> tuple[str, str | None] | None:
    """The summary line and the name of one finding. None: structure or a repeated record, only in the report."""
    capability, kind, details = finding["capability"], finding["kind"], finding["details"]
    target, text, place = finding["target"], finding["text"], finding["location"]
    xpath = place.get("xpath", "")
    if kind.startswith("dom_"):                   # the page reader recorded the same attribute in the source
        return None
    if capability == "macros":
        # Excel gives each sheet a code name and a module that holds only `Attribute` lines.
        empty = kind == "vba_module" and text is not None and not any(
            line.strip() and not line.startswith("Attribute ") for line in text.splitlines())
        return None if empty or kind == "vba-code-name" else (
            "Macros", details.get("module_name") or _attribute(details, "name") or target or place.get("sheet")
            or (text if kind != "xlm-formula" else None))
    if capability == "scripts":
        if text is not None and not text.strip():
            return None                           # the empty body of a script that is loaded from an address
        where = ("line %d" % place["line"] if "line" in place else "page %d" % place["page"] if "page" in place else
                 "whole document" if "dictionary_path" in place else place.get("part"))
        return "Scripts", target or where
    if capability == "actions":
        # OpenDocument stores the language and the event of a macro beside its address.
        if place.get("attribute", "").rpartition("}")[2] in ("language", "event-name"):
            return None
        return _action(kind, target, text, details)
    if capability == "attachments":
        # A mail part also has a record as a nested document, and its text may be marked `inline`.
        body = (kind == "mime-attachment" and text is None and details["media_type"].startswith("text/")
                and details["content_disposition"] != "attachment")
        repeated = kind in ("opaque-package-resource", "inline_payload", "mime-embedded-document")
        return None if body or repeated else ("Attachments", target or text)
    if capability == "hidden_structures":
        return _hidden(kind, target, details, place)
    if kind == "relationship-reference" and re.search(r"\}(altChunk|subDoc)\[", xpath):
        return "Text outside the body", "imported files"
    if capability in ("links", "external_references"):
        # An `uri` attribute names an extension of the format and `absPath` the folder of the last save.
        inner = ("destination" in kind or place.get("attribute", "").endswith("uri") or "absPath" in xpath
                 or not target or target.startswith("#"))
        outside = capability == "external_references" and kind == "relationship"
        # A relative address leads out of the file, except between the pages of a book.
        relative = kind in ("hyperlink", "formula-hyperlink", "pdf-uri") or _ANCHOR.search(xpath) and (
            kind == "xml-url" or kind == "url_attribute" and "member_ordinal" not in place)
        return None if inner or not (outside or relative or _ADDRESS.match(target)) else ("Links", target)
    if capability == "forms":
        element = (details.get("tag") or details.get("qname") or "").rpartition("}")[2]
        field = re.search("control$|field$", kind) and element not in _NO_FIELDS
        return ("Form fields", details.get("name") or _attribute(details, "name")) if field else None
    if capability == "names":
        named = kind in ("defined-name", "external-defined-name", "named-range", "named-expression", "table")
        return ("Defined names", _attribute(details, "name") or text) if named else None
    if capability == "formulas":
        return "Formulas", None
    if capability == "images":
        repeated = re.search("occurrence|interpretation|reference|xobject", kind)
        return None if repeated or (target or "").startswith("Thumbnails/") else ("Images", None)
    if capability == "text" and (text or "").strip():
        holders = (kind, place.get("part") or "", place.get("dictionary_path") or "")
        elements = _SIDE_ELEMENTS if kind.startswith("xml-") else ()
        side = next((label for pattern, label in elements if pattern.search(xpath)), None) or next(
            (label for pattern, label in _SIDE_TEXT if any(map(pattern.search, holders))), None)
        return ("Text outside the body", side) if side else None
    return None


def _action(kind: str, target: str | None, text: str | None, details: dict) -> tuple[str, str | None] | None:
    """The line of something that a click, a key or opening the file starts; a jump or a plain link starts nothing."""
    if kind == "embedded_resource":
        return "Embedded pages and media", details.get("tag")
    if kind == "field-instruction":
        return ("Actions", text) if _FIELD.match(text) else None
    # A handler is also a script, an `object-macro` number has a second record with its name.
    if kind in ("event_handler", "object-macro", "inline_frame_source"):
        return None
    action = _attribute(details, "action") if kind.startswith("hlink") else (
        details.get("action") or target or _attribute(details, "href") or kind)
    if not action or _JUMP.match(action):
        return None
    words = _ACTIONS.get(action)
    return "Actions", action if words is None else words + ": " + target if target else words


def _hidden(kind: str, target: str | None, details: dict, place: dict) -> tuple[str, str | None] | None:
    """The line of something that the program of the file does not show."""
    element, xpath = details.get("element"), place.get("xpath", "")
    if kind in ("sheet", "sheet-declaration"):
        hidden = details.get("state") in _HIDDEN or details.get("hidden") in _HIDDEN
        return ("Hidden sheets", place.get("sheet") or place.get("display_sheet")) if hidden else None
    if kind in ("hidden-row", "hidden-column") or details.get("hidden") is True or (
            element in ("table-row", "table-column") and target in ("collapse", "filter")):
        return "Hidden rows and columns", None
    # Only on a slide or a Word page: Excel marks the stand-ins of its form controls as hidden.
    if (kind == "visibility-attribute" and element in ("cNvPr", "docPr") and target in ("1", "true")
            and re.match(r"/\{[^}]*\}(sld|document)\[", xpath)):
        return "Hidden shapes", None
    if kind == "visibility-attribute" and element == "section" and target in ("none", "true"):
        return "Hidden text", None
    # Word also marks style definitions, paragraph ends, text that only its web view hides and `val="0"`.
    if kind == "visibility-element" and (
            element not in ("vanish", "hidden-text", "hidden-paragraph") or "}pPr[" in xpath
            or place.get("part", "").endswith("styles.xml") or _attribute(details, "val") in ("0", "false", "off")):
        return None
    return {"visibility-element": ("Hidden text", None), "hidden_element": ("Hidden text", None),
            "html_comment": ("Comments in the page source", None),
            "pdf-optional-content": ("Layers", None)}.get(kind)


def _name(text: str, longest: int = 120, *, sheet: bool = False) -> str:
    """Show a name from the file as inert code on one line, cut to a readable length. A `sheet` name keeps its blanks
    and invisible characters, because --sheet needs the stored name."""
    text = (_BREAKS.sub(" ", text) if sheet else
            " ".join(sanitise(text, new_tally(), preserve_unicode=True, glyphs=False).split())) or "?"
    return _code_span(text if len(text) <= longest else text[:longest] + "…")


def _gaps(report: dict) -> list[str]:
    """Every reason why the source check is incomplete, after the parts of the file that it concerns."""
    gaps: dict[str, dict[str, None]] = {}
    for row in report["coverage"]:
        if row["status"] in ("partial", "unavailable"):
            places = gaps.setdefault(row["reason"], {})
            for place in row["locations"]:
                name = (place.get("part") or place.get("sheet") or place.get("header_name")
                        or ("page %d" % place["page"] if "page" in place else ""))
                places.update({_name(name, sheet=name == place.get("sheet")): None} if name else {})
    return [", ".join([*list(places)[:3], *(["%d more" % (len(places) - 3)] if len(places) > 3 else [])])
            + (" (%s)" if places else "%s") % _name(reason, 240) for reason, places in gaps.items()]


def _has_unused_html(findings: list[dict]) -> bool:
    """Whether a mail also has an HTML version; the reader prefers its plain text."""
    types = {(finding["document"], finding["location"]["mime_path"]): (finding["text"] or "").strip().lower()
             for finding in findings if finding["location"].get("header_name", "").lower() == "content-type"}
    bodies = [(finding["document"], finding["location"]["mime_path"], finding["text"].strip())
              for finding in findings if finding["kind"] == "mime-text"]
    kinds = {(document, path): types.get((document, path), "text/plain").partition(";")[0].strip()
             for document, path, text in bodies if text}
    return any(value.startswith("multipart/alternative") and {"text/plain", "text/html"} <= {
        kind for (owner, inner), kind in kinds.items() if owner == document and inner.startswith(path + ".")}
        for (document, path), value in types.items())


def _unread_parts(report: dict) -> list[str]:
    """Package parts without a reader, unless another finding shows that one of them was read."""
    read = {finding["location"].get("part") for finding in report["findings"]
            if finding["kind"] not in ("opaque-package-resource", "package-resource-types")}
    return [finding["target"] for finding in report["findings"] if finding["kind"] == "opaque-package-resource"
            and finding["target"] not in read | {"mimetype", "_rels/.rels"}]


def _address_key(text: str) -> str:
    """An address as a reader sees it: without escapes, scheme and the punctuation around it."""
    return re.sub(r"(?i)\A(https?://|mailto:)", "", text.replace("\\", "").strip("'\"*_")).strip(".,;:!?'\"*_/")


def _missing_addresses(addresses: Iterable[str], readable: str, base: str = "") -> list[str]:
    """Addresses that the readable text shows neither as a link target nor as text; `base` is the one of a web page."""
    words = re.findall(r"[^\s()<>|\[\]]+", readable)
    shown = set(map(_address_key, words))
    for index, word in enumerate(words):
        if start := re.search("[A-Za-z]+://|.@", word):
            # A PDF puts a footnote number before an address and breaks a long one into lines.
            first = word if word[start.end() - 1] == "@" else word[start.start():]
            shown.update(_address_key(first + "".join(words[index + 1:index + count])) for count in range(1, 6))
    targets = set(re.findall(r"\]\(([^\s()]+)\)", readable))
    # A word of the text can look like a relative address, so only a link target shows one.
    return [address for address in addresses if not (
        {_address_key(address), _address_key(_url_target(address))} & shown if _ADDRESS.match(address) else
        {_url_target(item) for item in (address.strip(), address.removeprefix("../"), _joined(base, address.strip()))}
        & targets)]


def _joined(base: str, address: str) -> str:
    """Resolve a relative address as the page reader does."""
    try:
        return urljoin(base, address)
    except ValueError:
        return address                            # the malformed address stays as written


def _names(report: dict, sheets) -> dict[str, Counter]:
    """Count the findings of the report by summary line, then by document and name."""
    findings, names = report["findings"], {label: Counter() for label in _LABELS}
    kinds = {(finding["document"], finding["kind"]) for finding in findings}
    # A Word table of contents is a content control too, but nobody fills it in.
    contents = {(finding["document"], finding["details"]["control_location"]["xpath"]) for finding in findings
                if finding["kind"] == "form-property" and finding["details"]["property"] == "docPartObj"}
    seen = set()
    for finding in findings:
        entry, document, kind, place = _entry(finding), finding["document"], finding["kind"], finding["location"]
        if not entry or kind == "form-control" and (document, place.get("xpath")) in contents:
            continue
        # The modules stand for their project, and an ODS row or column has a second record.
        if (kind == "macro-project" and (document, "vba_module") in kinds
                or kind == "visibility-attribute" and entry[0] == "Hidden rows and columns"
                and kinds & {(document, "hidden-row"), (document, "hidden-column")}):
            continue
        # Several paths can lead to one PDF object, and the name of a script is only its place.
        named = entry[0] if entry[0] == "Scripts" else entry
        same = (document, place.get("object_id"), kind, named, finding["target"], finding["text"])
        if same[1] is None or same not in seen:
            names[entry[0]][document, entry[1]] += 1
        seen.add(same)
    root = report["documents"][0]["id"]
    names["Files inside that BrewDoc cannot read"].update((root, part) for part in _unread_parts(report))
    if _has_unused_html(findings):
        names["Text outside the body"][root, "HTML version of the message"] += 1
    if sheets is not None:
        names["Sheets left out by --sheet"].update(
            (root, finding["location"]["sheet"]) for finding in findings
            if finding["kind"] == "sheet" and finding["document"] == root
            and finding["location"].get("sheet") not in (None, *sheets))
    return names


def source_summary(report: dict, readable: str, *, sheets=None, links: bool = True) -> str:
    """One line per kind with its count and the names that fit into SUMMARY_BYTES; the report keeps every detail."""
    findings, gaps = report["findings"], _gaps(report)
    if not findings and not gaps:
        return ""
    names = _names(report, sheets)
    lines = [("Source check incomplete:", gaps)] if gaps else []
    for address in names["Scripts"]:              # a script from an address has its own line
        names["Links"].pop(address, None)
    for label, found in names.items():
        if not found:
            continue
        shown = list(dict.fromkeys(name for _document, name in found if name))
        head = "%s: %d" % (label, len(found) if label in _RECORDED_TWICE else sum(found.values()))
        if label == "Text outside the body":
            head, shown = label + ": " + ", ".join(shown), []
        elif label == "Links":
            count, base = len(shown), next((finding["target"] for finding in findings if re.search(
                r"/base\[1\]\Z", finding["location"].get("xpath", "")) and finding["kind"] == "url_attribute"), "")
            shown = _missing_addresses(shown, readable, base) if links else []
            head = "Links: %d" % count + (
                ", left out by --no-links" if not links else ", all in the text" if not shown else
                ", not in the text" if len(shown) == count else ", %d not in the text" % len(shown))
        lines.append((head, [_name(name, sheet=label in _SHEETS) for name in shown]))
    details = "All details are in the report (%s entries)%s `--artifact inspection/report=report.json`." % (
        format(len(findings), ","), ":" if report["source"]["kind"] == "local" else
        ". Download the file and convert it with")
    body = _fitted(lines, SUMMARY_BYTES - len(details) - 25)
    return "\n".join((SUMMARY_HEADING, "", *body, *([""] if body else []), details, ""))


def _fitted(lines: list[tuple[str, list[str]]], budget: int) -> list[str]:
    """Give every line one more name in turn while the budget lasts, and count the names that did not fit."""
    budget -= sum(len(head.encode("utf-8")) + 30 for head, _names in lines)      # 30: marks and `and 1000000 more`
    shown, waiting = [0] * len(lines), list(range(len(lines)))
    while waiting:
        turn, waiting = waiting, []
        for index in turn:
            names = lines[index][1]
            size = len(names[shown[index]].encode("utf-8")) + 2 if shown[index] < len(names) else budget + 1
            if size <= budget:
                budget -= size
                shown[index] += 1
                waiting.append(index)
    written = []
    for (head, names), count in zip(lines, shown):
        more = " and %d more" % (len(names) - count) if 0 < count < len(names) else ""
        listed = ", ".join(names[:count]) + more
        written.append("- " + (head + " " + listed if head.endswith(":") else
                               head + " (%s)" % listed if count else head))
    return written
