"""Console entry for local documents, explicit URL acquisition and self-check."""

from __future__ import annotations

import argparse
import errno
import json
import os
import stat
import sys
from pathlib import Path

from brewdoc.common import BrewdocError
from brewdoc.selfcheck import self_check
from brewdoc.service import (EXIT_FAIL, EXIT_OK, EXIT_USAGE, SUFFIXES, _html_receipt_route,
                             _line, _route, run)

RENDERED_BY = "brewdoc"


def _timeout_seconds(value: str) -> float:
    """Validate an explicit URL wait budget as an argparse value."""
    from brewdoc.htmlurl import _timeout_seconds as validate_timeout

    try:
        return validate_timeout(float(value))
    except (ValueError, BrewdocError) as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _artifact_assignments(assignments) -> dict[str, str] | None:
    """Turn repeated CLI KEY=PATH values into the `run` mapping; refuse bad or repeated keys."""
    if assignments is None:
        return None
    mapping = {}
    for assignment in assignments:
        key, separator, path = assignment.partition("=")
        if not (separator and key and path):
            raise BrewdocError("malformed artifact assignment: %s" % assignment)
        if key in mapping:
            raise BrewdocError("duplicate artifact key: %s" % key)
        mapping[key] = path
    return mapping


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for document, sheet, artifact, and self-check requests."""
    parser = argparse.ArgumentParser(
        prog=RENDERED_BY,
        description="Fast, deterministic document-to-Markdown conversion for agent systems. Easy to install. "
                    "No model weights, OCR or external services.",
        epilog="Both paths may be absolute or relative; a relative one is resolved against the "
               "current working directory, never against this script's location, and --out "
               "creates its parent directories. "
               "Reads %s. A document with no text layer is REFUSED by name - there is no OCR here. "
               "One JSON route line always goes to stdout: it names the route, what was rendered, "
               "every sanitised item dropped, and what this route structurally cannot carry. "
               "Without --out the Markdown follows that line on stdout."
               % SUFFIXES)
    parser.add_argument("document", nargs="?",
                        help="the PDF, DOCX, PPTX, EPUB, HTML, ODT, ODP, EML or spreadsheet to render; "
                             "UTF-8 .md/.txt pass through unchanged")
    parser.add_argument("--url", help="acquire one public HTTP(S) HTML page or supported document "
                                     "instead of a local document")
    parser.add_argument("--fetch-css", action="store_true",
                        help="check same-origin stylesheets for hidden content on --url HTML pages")
    parser.add_argument("--timeout", type=_timeout_seconds, metavar="SECONDS",
                        help="maximum waiting for one --url call and JS; positive finite seconds "
                             "within supported clock range, default 30")
    scripts = parser.add_mutually_exclusive_group()
    scripts.add_argument("--render-js", nargs="?", const="always", choices=("auto", "always", "never"),
                         help="run bounded JavaScript for --url. Auto (default) uses GET only and runs "
                              "scripts on signs of missing content. Explicit auto and always require "
                              "the engine before fetching. The bare flag means always. Use never for "
                              "static capture. JS requires CPython 3.12-3.14 on Windows x64, "
                              "Linux x64/ARM64 or macOS ARM64.")
    scripts.add_argument("--no-render-js", action="store_true",
                         help="capture --url without running JavaScript")
    parser.add_argument("--article", action="store_true",
                        help="keep main or article content; with none, render the whole clean page "
                             "and set receipt article_fallback: true")
    parser.add_argument("--no-links", dest="links", action="store_false",
                        help="HTML only: omit readable-link destinations; inspection retains original targets")
    parser.add_argument("--body-only", action="store_true",
                        help="omit the title, metadata, omissions, contents and unit anchors; "
                             "keep unit headings only for several units")
    parser.add_argument("--out", help="write inspected Markdown here as UTF-8; default stdout")
    parser.add_argument("--sheet", action="append",
                        help="render only this exact workbook sheet; repeat for caller order")
    parser.add_argument("--artifact", action="append",
                        help="write a listed artifact as KEY=PATH, including inspection/report; repeat as needed")
    parser.add_argument("--self-check", action="store_true", dest="self_check",
                        help="render synthetic fixtures twice and compare; exits 0 when green")
    return parser


def main(argv=None) -> int:
    """Command-line entry: a reader that closes stdout early ends the run quietly with exit 1."""
    try:
        try:
            return _run_command(argv)
        finally:
            print(end="", flush=True)
    except OSError as exc:
        try:
            descriptor = sys.stdout.fileno()
            piped = stat.S_ISFIFO(os.fstat(descriptor).st_mode)
        except (AttributeError, OSError, ValueError):  # a replaced stdout may have no descriptor
            descriptor, piped = None, False
        # Windows reports a closed pipe as EINVAL; from a file or a path operation EINVAL is a real failure.
        if not (isinstance(exc, BrokenPipeError) or piped and exc.errno == errno.EINVAL and exc.filename is None):
            raise
    if descriptor is not None:
        with open(os.devnull, "wb") as devnull:  # the interpreter flushes stdout again at exit
            os.dup2(devnull.fileno(), descriptor)
    return EXIT_FAIL


def _run_command(argv) -> int:
    """Print the JSON receipt, then the Markdown unless `--out` was given."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.url is not None and (args.document is not None or args.self_check):
        parser.error("--url cannot be combined with a local document or --self-check")
    if args.render_js and args.url is None:
        parser.error("--render-js requires --url")
    if args.no_render_js and args.url is None:
        parser.error("--no-render-js requires --url")
    if args.fetch_css and args.url is None:
        parser.error("--fetch-css requires --url")
    if args.timeout is not None and args.url is None:
        parser.error("--timeout requires --url")
    if args.article and args.self_check:
        parser.error("--article cannot be combined with --self-check")
    if not args.links and args.self_check:
        parser.error("--no-links cannot be combined with --self-check")
    if args.body_only and args.self_check:
        parser.error("--body-only cannot be combined with --self-check")
    if args.self_check:
        return self_check()
    if args.url is not None:
        from brewdoc.htmlurl import _DEFAULT_TIMEOUT, _run_url

        render_js = args.render_js or "implicit"
        rc, line, markdown = _run_url(
            args.url, args.out, render_js=None if args.no_render_js or render_js == "never" else render_js,
            timeout=_DEFAULT_TIMEOUT if args.timeout is None else args.timeout,
            sheets=args.sheet, artifact_outputs=args.artifact, article=args.article,
            body_only=args.body_only, links=args.links, **({"fetch_css": True} if args.fetch_css else {}))
    elif not args.document:
        parser.print_usage()
        return EXIT_USAGE
    else:
        try:
            artifact_outputs = _artifact_assignments(args.artifact)
        except BrewdocError as exc:
            route = _route(Path(args.document))
            if route.name == "html":
                route = _html_receipt_route(args.article, args.links)
            rc, line, markdown = EXIT_FAIL, _line(route, False, str(exc), args.document), ""
        else:
            rc, line, markdown = run(
                args.document, args.out, sheets=args.sheet, artifact_outputs=artifact_outputs,
                article=args.article, body_only=args.body_only, links=args.links)
    print(json.dumps(line, ensure_ascii=True, sort_keys=True))
    if rc == EXIT_OK and not args.out:
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.flush()
            sys.stdout.buffer.write(markdown.encode("utf-8"))
        else:
            sys.stdout.write(markdown)
    return rc


if __name__ == "__main__":
    sys.exit(main())
