"""Check npm staging identities and rejected native link layouts."""

import hashlib
import base64
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from types import SimpleNamespace

import pytest


@pytest.fixture
def npm_builder():
    """Load the release helper without importing product modules."""
    path = Path(__file__).parents[1] / ".github/workflows/build_npm.py"
    spec = importlib.util.spec_from_file_location("build_npm", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def npm_visibility(monkeypatch, npm_builder):
    """Inject registry responses and a clock advanced only by the fake sleeper."""
    elapsed, sleeps, requests, publications = [0.0], [], [], []
    payload = b"admitted tarball"
    record = {"filename": "brewdoc.tgz", "metadata": {"name": "brewdoc", "version": "0.3.3"},
              "bytes": len(payload), "sha256": npm_builder.digest(payload), "integrity": npm_builder.integrity(payload)}
    public = {**record["metadata"], "dist": {"tarball": "https://registry.npmjs.org/brewdoc/-/brewdoc-0.3.3.tgz",
                                             "integrity": record["integrity"]}}

    def sleep(seconds):
        """Advance synthetic time without waiting."""
        sleeps.append(seconds)
        elapsed[0] += seconds

    monkeypatch.setattr(npm_builder, "time", SimpleNamespace(monotonic=lambda: elapsed[0], sleep=sleep))
    monkeypatch.setattr(npm_builder, "verify_release", lambda unused: {"packages": [record]})
    monkeypatch.setattr(npm_builder, "check_tools", lambda *unused: None)
    monkeypatch.setattr(npm_builder, "run_npm", lambda *args, **kwargs: publications.append(args[0]))
    return SimpleNamespace(record=record, public=public, payload=payload, elapsed=elapsed,
                           sleeps=sleeps, requests=requests, publications=publications)


@pytest.mark.parametrize("operation,absent_reads", [("publish", 3), ("check_public", 2)])
def test_registry_visibility_wait_accepts_delayed_exact_version_without_republishing(
        tmp_path, monkeypatch, npm_builder, npm_visibility, operation, absent_reads):
    # GIVEN an exact registry version absent twice after publication or before public admission.
    fixture = npm_visibility
    answers = iter([False] * absent_reads + [True])

    def request(url, **options):
        """Return controlled registry absence followed by matching metadata and bytes."""
        fixture.requests.append((url, options["timeout"]))
        if url.endswith(".tgz"):
            return io.BytesIO(fixture.payload)
        if not next(answers):
            raise npm_builder.urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return io.BytesIO(json.dumps(fixture.public).encode())

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.sleeps == [], "the fake clock starts before the first registry read"
    # WHEN the real publish or central public gate waits for exact public bytes.
    getattr(npm_builder, operation)(tmp_path)
    # THEN only missing registry reads wait, and publication itself occurs at most once.
    assert fixture.sleeps == [15, 15], "two transient missing reads must poll without real sleeps"
    assert len(fixture.requests) == absent_reads + 2, "metadata retries must end with one exact tarball admission"
    assert [command[0] for command in fixture.publications] == {"publish": ["publish"], "check_public": []}[operation], "polling must never repeat npm publish"


@pytest.mark.parametrize("operation,message,initial_reads", [
    ("publish", "Published npm version is absent from the registry", 1),
    ("check_public", "Public npm version is missing: brewdoc", 0),
])
def test_registry_visibility_wait_expires_with_original_missing_version_message(
        tmp_path, monkeypatch, npm_builder, npm_visibility, operation, message, initial_reads):
    # GIVEN the registry keeps answering 404 for the full visibility budget.
    fixture = npm_visibility

    def request(url, **options):
        """Keep every metadata response absent without using the network."""
        fixture.requests.append((url, options["timeout"]))
        raise npm_builder.urllib.error.HTTPError(url, 404, "Not Found", None, None)

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.elapsed == [0.0], "expiry starts at the zero fake-clock instant"
    # WHEN absence survives the complete twenty-minute polling deadline.
    arguments = {"publish": (tmp_path,), "check_public": (tmp_path, tmp_path / "public.json")}[operation]
    with pytest.raises(ValueError) as failure:
        getattr(npm_builder, operation)(*arguments)
    # THEN the current error survives, with no request starting at or after the deadline.
    assert str(failure.value) == message, "expiry must preserve each caller's exact refusal"
    assert (fixture.elapsed, fixture.sleeps, len(fixture.requests)) == ([1200.0], [15] * 80, 80 + initial_reads), "visibility polling must stop after twenty synthetic minutes"
    assert [command[0] for command in fixture.publications] == {"publish": ["publish"], "check_public": []}[operation], "expiry cannot retry publication"
    assert (tmp_path / "public.json").exists() is False, "expiry cannot write public PASS evidence"


@pytest.mark.parametrize("operation", ["publish", "check_public"])
@pytest.mark.parametrize("mismatch,message", [("metadata", "Existing npm version metadata differs"),
                                             ("integrity", "Existing npm version integrity differs"),
                                             ("tarball-url", "Existing npm tarball URL is outside the public registry")])
def test_registry_visibility_wait_refuses_actual_metadata_or_integrity_difference_immediately(
        tmp_path, monkeypatch, npm_builder, npm_visibility, operation, mismatch, message):
    # GIVEN one missing read followed by a public record with an actual identity or byte difference.
    fixture = npm_visibility
    public = {**fixture.public, "version": {"metadata": "0.3.4", "integrity": "0.3.3", "tarball-url": "0.3.3"}[mismatch],
              "dist": {**fixture.public["dist"], "tarball": {"metadata": fixture.public["dist"]["tarball"],
                       "integrity": fixture.public["dist"]["tarball"], "tarball-url": "https://foreign.invalid/package.tgz"}[mismatch]}}
    payload = {"metadata": fixture.payload, "integrity": b"substituted bytes", "tarball-url": fixture.payload}[mismatch]
    answers = iter([False] * {"publish": 2, "check_public": 1}[operation] + [True])

    def request(url, **options):
        """Expose the mismatch through the original public_record implementation."""
        fixture.requests.append((url, options["timeout"]))
        if url.endswith(".tgz"):
            return io.BytesIO(payload)
        if not next(answers):
            raise npm_builder.urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return io.BytesIO(json.dumps(public).encode())

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.sleeps == [], "the mismatch has not yet been observed"
    # WHEN the poll encounters conflicting metadata or actual downloaded bytes.
    with pytest.raises(ValueError) as failure:
        getattr(npm_builder, operation)(tmp_path)
    # THEN it fails at the first conflict with the existing message and no second sleep.
    assert (str(failure.value), fixture.sleeps) == (message, [15]), "mismatches cannot consume the visibility wait budget"


def test_registry_visibility_wait_retries_cached_tarball_404_after_publish(tmp_path, monkeypatch, npm_builder, npm_visibility):
    # GIVEN fresh metadata whose tarball the npm CDN still serves as a cached 404 once.
    fixture = npm_visibility
    metadata, tarballs = iter([False, True, True]), iter([False, True])

    def request(url, **options):
        """Return absence before publish, then matching metadata with one stale tarball 404."""
        fixture.requests.append((url, options["timeout"]))
        if not next(tarballs if url.endswith(".tgz") else metadata):
            raise npm_builder.urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return io.BytesIO(fixture.payload if url.endswith(".tgz") else json.dumps(fixture.public).encode())

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.sleeps == [], "the fake clock starts before the first registry read"
    # WHEN publish waits for the new version to become publicly readable.
    npm_builder.publish(tmp_path)
    # THEN the tarball 404 polls once inside the visibility deadline and publication is not repeated.
    assert (fixture.sleeps, [url.rsplit("/", 1)[1] for url, timeout in fixture.requests], fixture.publications[0][0]) == (
        [15], ["0.3.3", "0.3.3", "brewdoc-0.3.3.tgz", "0.3.3", "brewdoc-0.3.3.tgz"], "publish"), "a cached tarball 404 must wait like missing metadata"
    assert len(fixture.publications) == 1, "polling must never repeat npm publish"


def test_registry_tarball_error_other_than_404_fails_immediately(monkeypatch, npm_builder, npm_visibility):
    # GIVEN matching metadata whose tarball download fails with a server error.
    fixture = npm_visibility

    def request(url, **options):
        """Return exact metadata and a non-retryable tarball HTTP status."""
        fixture.requests.append((url, options["timeout"]))
        if url.endswith(".tgz"):
            raise npm_builder.urllib.error.HTTPError(url, 500, "Server Error", None, None)
        return io.BytesIO(json.dumps(fixture.public).encode())

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.sleeps == [], "the server error has not been observed"
    # WHEN the visibility wait downloads the tarball.
    with pytest.raises(npm_builder.urllib.error.HTTPError) as failure:
        npm_builder.wait_public_record(fixture.record)
    # THEN only 404 is retryable, so the error surfaces without polling.
    assert (failure.value.code, fixture.sleeps, len(fixture.requests)) == (500, [], 2), "non-404 tarball errors cannot consume the visibility wait budget"


def test_registry_visibility_deadline_caps_requests_and_rejects_late_success(monkeypatch, npm_builder, npm_visibility):
    # GIVEN a first absent read leaves five seconds for matching metadata and tarball transport.
    fixture = npm_visibility
    answers = iter([False, True])

    def request(url, **options):
        """Model transport consuming the final request budget before returning exact bytes."""
        fixture.requests.append((url, options["timeout"]))
        if url.endswith(".tgz"):
            fixture.elapsed[0] += 4
            return io.BytesIO(fixture.payload)
        if not next(answers):
            fixture.elapsed[0] = 1180
            raise npm_builder.urllib.error.HTTPError(url, 404, "Not Found", None, None)
        fixture.elapsed[0] += 1
        return io.BytesIO(json.dumps(fixture.public).encode())

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.elapsed == [0.0], "the visibility deadline starts before either transport"
    # WHEN matching public bytes finish exactly at the deadline.
    admitted = npm_builder.wait_public_record(fixture.record)
    # THEN both request timeouts shrink to the remaining budget and late success is refused.
    assert (admitted, fixture.elapsed, fixture.sleeps) == (False, [1200], [15]), "deadline expiry cannot admit matching bytes late"
    assert [timeout for url, timeout in fixture.requests] == [30, 5, 4], "metadata and tarball requests must share the remaining deadline"


def test_registry_visibility_wait_refuses_registry_integrity_difference_after_deadline(monkeypatch, npm_builder, npm_visibility):
    # GIVEN metadata with changed registry integrity arrives at the visibility deadline.
    fixture = npm_visibility
    public = {**fixture.public, "dist": {**fixture.public["dist"], "integrity": "sha512-substituted"}}

    def request(url, **options):
        """Return conflicting metadata after consuming the complete read budget."""
        fixture.requests.append((url, options["timeout"]))
        fixture.elapsed[0] = 1200
        return io.BytesIO(json.dumps(public).encode())

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.elapsed == [0.0], "the conflicting metadata has not been read"
    # WHEN the actual admission sees the mismatch with no tarball budget remaining.
    with pytest.raises(ValueError) as failure:
        npm_builder.wait_public_record(fixture.record)
    # THEN the current integrity refusal wins over missing-version expiry without another read.
    assert (str(failure.value), fixture.sleeps, len(fixture.requests)) == ("Existing npm version integrity differs", [], 1), "expiry cannot hide integrity evidence already present in metadata"


@pytest.mark.parametrize("read_seconds,sleeps", [(1195, [5]), (1200, [])])
def test_registry_visibility_wait_accounts_for_missing_read_time(monkeypatch, npm_builder, npm_visibility, read_seconds, sleeps):
    # GIVEN one absent metadata read consumes nearly all or all of the visibility deadline.
    fixture = npm_visibility

    def request(url, **options):
        """Consume synthetic read time and return the only retryable HTTP status."""
        fixture.requests.append((url, options["timeout"]))
        fixture.elapsed[0] += read_seconds
        raise npm_builder.urllib.error.HTTPError(url, 404, "Not Found", None, None)

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.elapsed == [0.0], "read accounting starts before the request"
    # WHEN the missing read finishes at the edge of the remaining budget.
    admitted = npm_builder.wait_public_record(fixture.record)
    # THEN the last sleep is capped and no further read begins after expiry.
    assert (admitted, fixture.elapsed, fixture.sleeps, len(fixture.requests)) == (False, [1200], sleeps, 1), "transport time must count toward the polling deadline"


def test_registry_visibility_wait_never_retries_non_missing_http_error(monkeypatch, npm_builder, npm_visibility):
    # GIVEN the metadata request refuses for a reason other than missing version.
    fixture = npm_visibility
    refusal = npm_builder.urllib.error.HTTPError("https://registry.npmjs.org/brewdoc/0.3.3", 503, "Unavailable", None, None)

    def request(*args, **kwargs):
        """Propagate the authored HTTP refusal without a network request."""
        raise refusal

    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", request)
    assert fixture.sleeps == [], "the registry error starts before any poll delay"
    # WHEN polling encounters this existing HTTP refusal.
    with pytest.raises(npm_builder.urllib.error.HTTPError) as failure:
        npm_builder.wait_public_record(fixture.record)
    # THEN the same error propagates immediately without waiting.
    assert (failure.value is refusal, fixture.sleeps) == (True, []), "only HTTP 404 authorizes registry polling"


@pytest.mark.parametrize("suffix,expected", [(["--self-check"],
    'C:\\Windows\\System32\\cmd.exe /d /s /c ""C:\\brewdoc npm consumer Unicode-é\\global\\brewdoc.cmd" --self-check"'),
    (["C:\\Unicode café\\sample.epub"],
     'C:\\Windows\\System32\\cmd.exe /d /s /c ""C:\\brewdoc npm consumer Unicode-é\\global\\brewdoc.cmd" "C:\\Unicode café\\sample.epub""')])
def test_windows_installed_cmd_uses_one_raw_command_line_without_second_crt_quote_serialization(tmp_path, monkeypatch, npm_builder, suffix, expected):
    # GIVEN an installed npm shim under a real smoke path shape with Unicode and spaces
    calls = []
    monkeypatch.setattr(npm_builder, "os", SimpleNamespace(name="nt", environ={"COMSPEC": "C:\\Windows\\System32\\cmd.exe"}))

    def launch(command, **options):
        """Retain the actual CreateProcess argument form at the subprocess I/O edge."""
        calls.append((command, options))
        return subprocess.CompletedProcess(command, 0, b"exact stdout", b"")

    monkeypatch.setattr(npm_builder.subprocess, "run", launch)
    assert len(calls) == 0, "no command interpreter is started before the shim request"
    # WHEN the normal installed shim receives self-check or one Unicode document path
    result = npm_builder.cli_result(["C:\\brewdoc npm consumer Unicode-é\\global\\brewdoc.cmd"], suffix, tmp_path, {}, 45)
    # THEN cmd receives literal outer quotes once and exact streams without shell fallback
    assert calls == [(expected, {"cwd": tmp_path, "env": {}, "capture_output": True, "timeout": 45})], (
        "a prequoted CMD payload must never be serialized again as a CRT argv element")
    assert (result.returncode, result.stdout, result.stderr) == (0, b"exact stdout", b""), "shim result streams remain untouched"


@pytest.mark.parametrize("platform_name,arguments", [("posix", ["/tmp/brewdoc/bin/brewdoc"]),
                                                     ("nt", ["C:\\node\\node.exe", "C:\\npm\\npx-cli.js"])])
def test_direct_node_and_posix_cli_preserve_argument_lists_without_command_shell(tmp_path, monkeypatch, npm_builder, platform_name, arguments):
    # GIVEN a direct executable invocation with no command shim
    calls = []
    monkeypatch.setattr(npm_builder, "os", SimpleNamespace(name=platform_name, environ={}))
    monkeypatch.setattr(npm_builder.subprocess, "run", lambda command, **options:
                        calls.append((command, options)) or subprocess.CompletedProcess(command, 0, b"direct bytes", b""))
    assert calls == [], "direct invocation starts without a command shell"
    # WHEN the CLI is exercised through its original executable argument list
    npm_builder.cli_result(arguments, ["--self-check"], tmp_path, {}, 30)
    # THEN original argv and subprocess boundaries remain exact
    assert calls == [([*arguments, "--self-check"], {"cwd": tmp_path, "env": {}, "capture_output": True, "timeout": 30})], (
        "only Windows .cmd requires command-interpreter parsing")


def test_public_self_check_failure_reports_exit_and_only_bounded_actual_streams(tmp_path, monkeypatch, npm_builder):
    # GIVEN isolated public self-check output with a failing exit and oversized streams
    monkeypatch.setattr(npm_builder, "cli_result", lambda *args: subprocess.CompletedProcess([], 2, b"o" * 600, b"e" * 600))
    assert len(b"o" * 600) == 600, "the probe fixture exceeds the diagnostic byte limit"
    # WHEN strict self-check admission refuses the actual response
    with pytest.raises(ValueError) as failure:
        npm_builder.consumer_probe(["brewdoc.cmd"], tmp_path, {}, {}, "brewdoc-win32-x64")
    # THEN the refusal exposes useful bounded streams without argv or environment values
    assert str(failure.value) == ("npm consumer self-check changed (exit 2; stdout=" + repr(b"o" * 512)
                                  + "; stderr=" + repr(b"e" * 512) + ")"), "diagnostics contain exactly the first 512 bytes per stream"


def npm_publish_response(tmp_path, monkeypatch, npm_builder, stdout, *, returncode=1, stderr=b"CANARY_STDERR_SECRET"):
    """Replace the npm process boundary with bounded synthetic publication output."""
    environment = {"NODE_AUTH_TOKEN": "CANARY_ENV_SECRET"}
    calls = []

    def process(arguments, **options):
        """Retain subprocess arguments while returning the authored failure streams."""
        calls.append((arguments, options))
        return subprocess.CompletedProcess(arguments, returncode, stdout, stderr)

    monkeypatch.setattr(npm_builder, "npm_command", lambda arguments, npx=False: ["node", "npm", *arguments])
    monkeypatch.setattr(npm_builder.subprocess, "run", process)
    return environment, calls


@pytest.mark.parametrize("code,cause", [("E403", "registry-forbidden"), ("EOTP", "one-time-password-required"),
                                      ("EPUBLISHCONFLICT", "version-conflict")], ids=["forbidden", "otp", "version-conflict"])
def test_publish_failure_exposes_only_allowlisted_code_and_static_cause(tmp_path, monkeypatch, capsys, npm_builder, code, cause):
    # GIVEN a complete npm error object with a known code and secret-bearing nested fields
    payload = json.dumps({"error": {"code": code, "summary": "CANARY_SUMMARY_SECRET", "detail": "CANARY_DETAIL_SECRET",
        "authUrl": "https://npm.invalid/auth?token=CANARY_AUTH_SECRET", "doneUrl": "CANARY_DONE_SECRET",
        "extras": {"token": "CANARY_NESTED_SECRET"}}}).encode()
    environment, calls = npm_publish_response(tmp_path, monkeypatch, npm_builder, payload)
    assert json.loads(payload)["error"]["code"] == code, "the diagnostic premise is a complete known-code error"
    # WHEN the existing publisher receives the failed authenticated npm process
    with pytest.raises(RuntimeError) as failure:
        npm_builder.run_npm(["publish", "fixture.tgz", "--json"], tmp_path, environment)
    # THEN only the fixed code/category and actual exit status are observable
    assert str(failure.value) == f"npm publish failed (1); code={code}; cause={cause}; authenticated output was suppressed", "authenticated fields must never enter diagnostic text"
    assert len(calls) == 1, "a publication failure cannot trigger an automatic retry"
    assert capsys.readouterr() == ("", ""), "publication diagnostics never print authenticated process streams"


@pytest.mark.parametrize("stdout,stderr", [
    (b'{"error":{"code":"CANARY_CODE_SECRET","summary":"CANARY_SUMMARY_SECRET"}}', b"CANARY_STDERR_SECRET"),
    (b'{"error":{"code":"E403","detail":"CANARY_TRUNCATED_SECRET"}', b"CANARY_STDERR_SECRET"),
    (json.dumps({"error": {"code": "E403", "detail": "CANARY_OVERSIZE_SECRET" + "x" * 65536}}).encode(), b"CANARY_STDERR_SECRET"),
    (b'{"error":{"code":"E403","code":"EOTP","detail":"CANARY_DUPLICATE_SECRET"}}', b"CANARY_STDERR_SECRET"),
    (b'[{"error":{"code":"E403","detail":"CANARY_ARRAY_SECRET"}}]', b"CANARY_STDERR_SECRET"),
    (b"", b'{"error":{"code":"E403","detail":"CANARY_STDERR_SECRET"}}'),
    (b'{"error":{"code":"E403","summary":"provenance generation failed; one-time password required CANARY_SUMMARY_SECRET","detail":"CANARY_DETAIL_SECRET"}}', b"CANARY_STDERR_SECRET"),
    (b'{"error":{"code":["CANARY_CODE_SECRET"],"summary":"CANARY_SUMMARY_SECRET"}}', b"CANARY_STDERR_SECRET"),
], ids=["unknown-code", "malformed", "oversized", "conflicting-keys", "wrong-shape", "stderr-only", "conflicting-causes", "wrong-code-type"])
def test_publish_failure_uses_generic_diagnostics_for_untrusted_error_output(tmp_path, monkeypatch, capsys, npm_builder, stdout, stderr):
    # GIVEN untrusted or unavailable JSON error evidence and a concrete failing exit
    environment, calls = npm_publish_response(tmp_path, monkeypatch, npm_builder, stdout, returncode=7, stderr=stderr)
    assert calls == [], "no npm process has run before the failure observation"
    # WHEN the publisher observes unknown, malformed, oversized or ambiguous evidence
    with pytest.raises(RuntimeError) as failure:
        npm_builder.run_npm(["publish", "fixture.tgz", "--json"], tmp_path, environment)
    # THEN static fallback preserves the actual exit without exposing untrusted fields
    assert str(failure.value) == "npm publish failed (7); code=UNKNOWN; cause=unclassified; authenticated output was suppressed", "invalid diagnostic evidence must fail closed"
    assert len(calls) == 1, "invalid diagnostic evidence never retries publication"
    assert capsys.readouterr() == ("", ""), "untrusted publication output must remain unprinted"


@pytest.mark.parametrize("code,expected_code", [("E403", "E403"), ("CANARY_CODE_SECRET", "UNKNOWN")], ids=["known-code", "unknown-code"])
def test_publish_failure_classifies_fixed_provenance_phrase_without_exposing_authenticated_detail(tmp_path, monkeypatch, capsys, npm_builder, code, expected_code):
    # GIVEN a complete error with one approved provenance phrase and unrelated secrets
    payload = json.dumps({"error": {"code": code, "summary": "generate provenance CANARY_SUMMARY_SECRET",
                                  "detail": "CANARY_DETAIL_SECRET", "authUrl": "CANARY_AUTH_SECRET"}}).encode()
    environment, calls = npm_publish_response(tmp_path, monkeypatch, npm_builder, payload)
    assert calls == [], "classification starts before any publication response"
    # WHEN failed npm publication returns this single finite phrase category
    with pytest.raises(RuntimeError) as failure:
        npm_builder.run_npm(["publish", "fixture.tgz", "--json"], tmp_path, environment)
    # THEN classification emits only a finite code and category without quoting diagnostic prose
    assert str(failure.value) == f"npm publish failed (1); code={expected_code}; cause=provenance-error; authenticated output was suppressed", "known phrases never authorize echoing unknown codes or raw detail"
    assert capsys.readouterr() == ("", ""), "classified provenance errors remain unprinted"


@pytest.mark.parametrize("detail", ["provenance generation failed CANARY_DETAIL_SECRET",
                                  "Package name too similar to existing package CANARY_DETAIL_SECRET"], ids=["provenance", "name-similarity"])
def test_e403_generic_summary_never_classifies_specific_reason_from_detail(tmp_path, monkeypatch, capsys, npm_builder, detail):
    # GIVEN an E403 generic summary whose detail contains a specific reason and secret
    payload = json.dumps({"error": {"code": "E403", "summary": "Forbidden", "detail": detail,
                                  "extras": {"authUrl": "CANARY_AUTH_SECRET"}}}).encode()
    environment, calls = npm_publish_response(tmp_path, monkeypatch, npm_builder, payload)
    assert json.loads(payload)["error"]["summary"] == "Forbidden", "the server summary states no specific refusal reason"
    # WHEN failed publication classifies the explicit server summary only
    with pytest.raises(RuntimeError) as failure:
        npm_builder.run_npm(["publish", "fixture.tgz", "--json"], tmp_path, environment)
    # THEN detail cannot replace the generic refusal or enter its observable message
    assert str(failure.value) == "npm publish failed (1); code=E403; cause=registry-forbidden; authenticated output was suppressed", "generic summary must not inherit diagnostic boilerplate or detail claims"
    assert len(calls) == 1, "summary-only refusal classification does not retry publication"
    assert capsys.readouterr() == ("", ""), "authenticated detail remains unprinted"


@pytest.mark.parametrize("code,summary,expected_code,cause", [
    ("E403", "Package name too similar to existing package", "E403", "package-name-refused"),
    ("E403", "Please verify your email before publishing", "E403", "email-verification-required"),
    ("E403", "You do not have permission to publish this package", "E403", "publish-permission-refused"),
    ("E403", "Publication blocked by a security policy", "E403", "security-policy-refused"),
    ("E403", "Publication not allowed from your IP address", "E403", "ip-restriction-mentioned"),
    ("E401", "Package name too similar to existing package", "E401", "authentication-rejected"),
    ("E403", "Package name too similar; verify your email", "UNKNOWN", "unclassified"),
], ids=["name-similarity", "email", "publish-permission", "explicit-security-policy", "explicit-ip", "non-e403", "conflicting-summary"])
def test_explicit_registry_summary_emits_only_fixed_e403_refusal_categories(tmp_path, monkeypatch, capsys, npm_builder, code, summary, expected_code, cause):
    # GIVEN one explicit server summary and secret-bearing detail and extras
    payload = json.dumps({"error": {"code": code, "summary": summary,
        "detail": "Forbidden by security policy CANARY_DETAIL_SECRET",
        "extras": {"token": "CANARY_TOKEN_SECRET", "authUrl": "CANARY_AUTH_SECRET"},
        "doneUrl": "CANARY_DONE_SECRET"}}).encode()
    environment, calls = npm_publish_response(tmp_path, monkeypatch, npm_builder, payload)
    assert json.loads(payload)["error"]["summary"] == summary, "only the explicit summary supplies the refusal premise"
    # WHEN publication classifies the bounded complete JSON error
    with pytest.raises(RuntimeError) as failure:
        npm_builder.run_npm(["publish", "fixture.tgz", "--json"], tmp_path, environment)
    # THEN finite E403 refinement cannot disclose prose, change other codes or resolve ambiguity
    assert str(failure.value) == f"npm publish failed (1); code={expected_code}; cause={cause}; authenticated output was suppressed", "only unambiguous explicit E403 summary categories may refine the failure"
    assert len(calls) == 1, "registry refusal diagnostics do not retry publication"
    assert capsys.readouterr() == ("", ""), "authenticated registry strings remain unprinted"


def test_publish_failure_preserves_generic_refusal_when_json_decoder_exceeds_recursion(tmp_path, monkeypatch, capsys, npm_builder):
    # GIVEN an isolated parser-depth failure whose diagnostic contains a synthetic secret
    payload = b'{"error":{"code":"E403"}}'
    environment, calls = npm_publish_response(tmp_path, monkeypatch, npm_builder, payload)

    def parser_failure(*arguments, **options):
        """Model the standard JSON decoder's nesting failure without shared recursion state."""
        raise RecursionError("CANARY_PARSER_SECRET")

    monkeypatch.setattr(npm_builder.json, "loads", parser_failure)
    assert calls == [], "the decoder fault is installed before npm executes"
    # WHEN failed publication reaches the JSON decoding boundary
    with pytest.raises(RuntimeError) as failure:
        npm_builder.run_npm(["publish", "fixture.tgz", "--json"], tmp_path, environment)
    # THEN decoder failure retains the publication exit and exposes no parser text
    assert str(failure.value) == "npm publish failed (1); code=UNKNOWN; cause=unclassified; authenticated output was suppressed", "JSON nesting failure must not leak or replace the publication error"
    assert capsys.readouterr() == ("", ""), "parser diagnostics remain unprinted"


def test_publish_requests_json_only_for_missing_packages_and_preserves_platform_first_order(tmp_path, monkeypatch, npm_builder):
    # GIVEN exact package admission and an already public first platform package
    names = ["linux.tgz", "macos.tgz", "main.tgz"]
    records = [{"filename": name} for name in names]
    manifest = {"packages": records}
    answers = iter([True, False, False, True, True, True])
    reads, calls = [], []
    monkeypatch.setattr(npm_builder, "verify_release", lambda unused: manifest)
    monkeypatch.setattr(npm_builder, "check_tools", lambda *unused: None)
    monkeypatch.setattr(npm_builder, "os", SimpleNamespace(environ={"NODE_AUTH_TOKEN": "CANARY_ENV_SECRET"}))
    monkeypatch.setattr(npm_builder, "public_record", lambda record, **unused: reads.append(record["filename"]) or next(answers))
    monkeypatch.setattr(npm_builder, "run_npm", lambda arguments, cwd, environment, **options: calls.append((arguments, cwd, environment, options)))
    assert calls == [], "existing public byte admission precedes every publication attempt"
    # WHEN publication skips exact existing bytes and continues the missing packages
    actual = npm_builder.publish(tmp_path)
    # THEN the JSON flag preserves scripts, access, provenance and platform-first ordering
    expected = [(["publish", str((tmp_path / name).resolve()), "--ignore-scripts", "--access", "public", "--provenance", "--json"],
                 tmp_path, {"NODE_AUTH_TOKEN": "CANARY_ENV_SECRET"}, {"publication": record}) for name, record in zip(names[1:], records[1:], strict=True)]
    assert (actual, calls) == (None, expected), "only missing packages publish, with the main package last and no changed permissions"
    assert reads == names + names, "every package is checked before writes and again after its publication slot"


def test_failed_publication_keeps_finite_output_and_writes_only_context_bound_encrypted_diagnostic(tmp_path, monkeypatch, capsys, npm_builder):
    # GIVEN an admitted three-package release and valid optional private diagnostic context
    diagnostic = tmp_path / "diagnostics"
    diagnostic.mkdir()
    controller = tmp_path / "controller"
    (controller / ".github/workflows").mkdir(parents=True)
    public_key = b"synthetic public key fixture\n"
    (controller / ".github/npm-diagnostic-public.pem").write_bytes(public_key)
    (controller / ".github/workflows/npm_diagnostic.cjs").write_text("// Synthetic process boundary.\n")
    records = [{"filename": name + ".tgz", "metadata": {"name": name, "version": "0.3.2"},
                "sha256": "a" * 64, "source_sha": "b" * 40} for name in
               ("brewdoc-linux-x64-glibc", "brewdoc-darwin-arm64", "brewdoc")]
    environment = {"NODE_AUTH_TOKEN": "CANARY_AUTH_SECRET", "BREWDOC_NPM_DIAGNOSTIC_DIR": str(diagnostic),
                   "GITHUB_SHA": "c" * 40, "GITHUB_RUN_ID": "73", "GITHUB_RUN_ATTEMPT": "2",
                   "PATH": "/synthetic/bin", "SystemRoot": "C:/Windows"}
    payload = json.dumps({"error": {"code": "E403", "summary": "CANARY_SUMMARY_SECRET", "detail": "CANARY_DETAIL_SECRET"}}).encode()
    crypto_calls, envelopes = [], []

    def process(arguments, **options):
        """Keep npm output synthetic and emulate only the encryption process edge."""
        if arguments[1] == "npm":
            return subprocess.CompletedProcess(arguments, 1, payload, b"CANARY_STDERR_SECRET")
        crypto_calls.append((arguments, options))
        envelope = {"schema": 1, "algorithm": "RSA-OAEP-SHA256+A256GCM",
                    "key_sha256": hashlib.sha256(public_key).hexdigest(),
                    "encrypted_key": base64.b64encode(b"k" * 384).decode(), "iv": base64.b64encode(b"i" * 12).decode(),
                    "tag": base64.b64encode(b"t" * 16).decode(), "ciphertext": base64.b64encode(b"x" * len(options["input"])).decode()}
        envelopes.append(envelope)
        return subprocess.CompletedProcess(arguments, 0, json.dumps(envelope).encode(), b"")

    monkeypatch.setattr(npm_builder, "ROOT", controller)
    monkeypatch.setattr(npm_builder, "verify_release", lambda unused: {"packages": records})
    monkeypatch.setattr(npm_builder, "check_tools", lambda *unused: None)
    monkeypatch.setattr(npm_builder, "public_record", lambda unused: False)
    monkeypatch.setattr(npm_builder, "npm_command", lambda arguments, npx=False: ["node", "npm", *arguments])
    monkeypatch.setattr(npm_builder.os, "environ", environment)
    monkeypatch.setattr(npm_builder.shutil, "which", lambda unused: "node")
    monkeypatch.setattr(npm_builder.subprocess, "run", process)
    assert list(diagnostic.iterdir()) == [], "private diagnostics start without files"
    # WHEN current publication fails before any public version becomes available
    with pytest.raises(RuntimeError) as failure:
        npm_builder.publish(tmp_path)
    # THEN public failure remains finite while only bound ciphertext is persisted
    assert str(failure.value) == "npm publish failed (1); code=E403; cause=registry-forbidden; authenticated output was suppressed", "private capture cannot change or expose the public npm failure"
    assert [path.name for path in diagnostic.iterdir()] == ["brewdoc-linux-x64-glibc.json"], "optional failed publication must create exactly one encrypted package diagnostic"
    assert json.loads((diagnostic / "brewdoc-linux-x64-glibc.json").read_bytes()) == envelopes[0], "the persisted file contains only the encrypted envelope"
    assert json.loads(crypto_calls[0][1]["input"]) == {"schema": 1, "package": "brewdoc-linux-x64-glibc", "version": "0.3.2",
        "tarball_sha256": "a" * 64, "source_sha": "b" * 40, "controller_sha": "c" * 40,
        "run_id": 73, "run_attempt": 2, "code": "E403", "cause": "registry-forbidden", "summary": "CANARY_SUMMARY_SECRET"}, "ciphertext input must bind the exact package, source, controller and failed run"
    assert crypto_calls[0][1]["env"] == {"PATH": "/synthetic/bin", "SystemRoot": "C:/Windows"}, "encryption must not inherit npm authentication"
    assert capsys.readouterr() == ("", ""), "authenticated error and encryption streams remain unprinted"


@pytest.mark.parametrize("record_present,run_id,process_count", [
    pytest.param(False, "73", 1, id="missing-package-context"),
    pytest.param(True, "0", 1, id="invalid-run-context"),
    pytest.param(True, "73", 2, id="encryption-process-failure"),
])
def test_optional_diagnostic_failure_preserves_public_refusal_without_plaintext_files(
        tmp_path, monkeypatch, capsys, npm_builder, record_present, run_id, process_count):
    # GIVEN missing or invalid context, or a failed encryption process with secret-shaped output.
    records = {False: None, True: {"metadata": {"name": "brewdoc", "version": "0.3.2"},
                                  "sha256": "a" * 64, "source_sha": "b" * 40}}
    environment = {"BREWDOC_NPM_DIAGNOSTIC_DIR": str(tmp_path), "NODE_AUTH_TOKEN": "CANARY_AUTH_SECRET",
                   "GITHUB_SHA": "c" * 40, "GITHUB_RUN_ID": run_id, "GITHUB_RUN_ATTEMPT": "2"}
    payload = json.dumps({"error": {"code": "E403", "summary": "CANARY_SUMMARY_SECRET"}}).encode()
    responses = iter([subprocess.CompletedProcess([], 1, payload, b"CANARY_NPM_STDERR_SECRET"),
                      subprocess.CompletedProcess([], 1, b"CANARY_CRYPTO_STDOUT_SECRET", b"CANARY_CRYPTO_STDERR_SECRET")])
    calls = []

    def process(arguments, **options):
        """Record bounded process requests and return synthetic failures."""
        calls.append(arguments)
        return next(responses)

    monkeypatch.setattr(npm_builder, "npm_command", lambda *unused: ["node", "npm", "publish"])
    monkeypatch.setattr(npm_builder.shutil, "which", lambda unused: "node")
    monkeypatch.setattr(npm_builder.subprocess, "run", process)
    assert list(tmp_path.iterdir()) == [], "The failure fallback starts without diagnostic files"
    # WHEN the existing publication failure attempts optional private capture.
    with pytest.raises(RuntimeError) as failure:
        npm_builder.run_npm(["publish"], tmp_path, environment, publication=records[record_present])
    # THEN missing capture never changes the finite public failure or writes plaintext.
    assert str(failure.value) == "npm publish failed (1); code=E403; cause=registry-forbidden; authenticated output was suppressed", "Private diagnostic failure cannot replace the npm refusal"
    assert (len(calls), list(tmp_path.iterdir()), capsys.readouterr()) == (process_count, [], ("", "")), "Invalid context or encryption failure must produce no artifact or public secret output"


@pytest.mark.parametrize("native_mode,tar_mode", [
    pytest.param(0o755, 0o755, marks=pytest.mark.skipif(os.name == "nt", reason="POSIX executable modes"), id="posix"),
    pytest.param(0o666, 0o644, marks=pytest.mark.skipif(os.name != "nt", reason="Windows file modes"), id="windows"),
])
def test_internal_link_materializes_exact_terminal_bytes_and_mode(tmp_path, npm_builder, native_mode, tar_mode):
    # GIVEN an admitted native library and two relative aliases.
    native = tmp_path / "native"
    native.mkdir()
    library = native / "lib.so.1"
    library.write_bytes(b"native bytes")
    library.chmod(native_mode)
    (native / "lib.so").symlink_to("lib.so.1")
    (native / "alias.so").symlink_to("lib.so")
    sha256 = hashlib.sha256(b"native bytes").hexdigest()
    inventory = {
        "brewdoc/lib.so.1": {"kind": "file", "bytes": 12, "sha256": sha256, "mode": native_mode},
        "brewdoc/lib.so": {"kind": "symlink", "target": "lib.so.1", "mode": 0o777},
        "brewdoc/alias.so": {"kind": "symlink", "target": "lib.so", "mode": 0o777},
    }
    assert library.read_bytes() == b"native bytes", "Native precondition changed"
    assert library.stat().st_mode & 0o777 == native_mode, "Host file-mode precondition changed"

    # WHEN npm staging materializes the admitted aliases.
    output = tmp_path / "binary"
    mappings = npm_builder.stage_native(native, inventory, output)

    # THEN aliases contain the exact terminal bytes and executable mode.
    assert mappings == {
        "binary/alias.so": {"link": "lib.so", "terminal": "brewdoc/lib.so.1", "sha256": sha256, "mode": native_mode, "packed_mode": tar_mode},
        "binary/lib.so": {"link": "lib.so.1", "terminal": "brewdoc/lib.so.1", "sha256": sha256, "mode": native_mode, "packed_mode": tar_mode},
    }, "Link provenance must bind terminal identities"
    assert (output / "alias.so").read_bytes() == b"native bytes", "Alias bytes changed"
    assert (output / "alias.so").stat().st_mode & 0o777 == native_mode, "Alias mode changed"
    assert (output / "alias.so").is_symlink() is False, "npm staging retained a dropped symlink"


@pytest.mark.parametrize("target", ["../outside", "/tmp/outside", "loop"], ids=["escape", "absolute", "cycle"])
def test_link_escape_or_cycle_refuses_before_staging(tmp_path, npm_builder, target):
    # GIVEN a native link with an unsafe target.
    native = tmp_path / "native"
    native.mkdir()
    (native / "loop").symlink_to(target)
    inventory = {"brewdoc/loop": {"kind": "symlink", "target": target, "mode": 0o777}}
    assert (native / "loop").is_symlink() is True, "Unsafe-link precondition changed"

    # WHEN the native layout is admitted for npm staging.
    output = tmp_path / "binary"
    with pytest.raises(ValueError, match="link|path|cycle"):
        npm_builder.stage_native(native, inventory, output)

    # THEN no staging directory exists.
    assert output.exists() is False, "Unsafe layout wrote staging files"


def test_unexpected_native_file_refuses_before_staging(tmp_path, npm_builder):
    # GIVEN a file absent from the admitted native inventory.
    native = tmp_path / "native"
    native.mkdir()
    (native / "extra").write_bytes(b"unlisted")
    assert sorted(path.name for path in native.iterdir()) == ["extra"], "Unexpected file precondition changed"

    # WHEN staging validates the full source inventory.
    output = tmp_path / "binary"
    with pytest.raises(ValueError, match="inventory"):
        npm_builder.stage_native(native, {}, output)

    # THEN the unexplained file is never copied.
    assert output.exists() is False, "Unlisted native file reached npm staging"


def test_package_versions_and_platform_filters_are_exact(npm_builder):
    # GIVEN one release version shared by all generated packages.
    version = "0.3.1"
    assert npm_builder.PACKAGES["linux-x64"] == "brewdoc-linux-x64-glibc", "Selected Linux package name changed"

    # WHEN main and Linux metadata are generated.
    main = npm_builder.package_metadata(version)
    linux = npm_builder.package_metadata(version, "linux-x64")

    # THEN optional dependencies, the Node range and platform admission remain exact.
    assert main["engines"] == {"node": ">=24.21.0 <27"}, "Node 24 to 26 may install the launcher"
    assert main["optionalDependencies"] == {
        "brewdoc-linux-x64-glibc": version,
        "brewdoc-darwin-arm64": version,
    }, "Platform dependencies must share one exact version"
    assert main["brewdocTargets"] == {
        "linux-x64": {"os": "linux", "cpu": "x64", "libc": "glibc", "executable": "binary/brewdoc",
                      "package": "brewdoc-linux-x64-glibc", "minimumLibc": "2.28"},
        "macos-arm64": {"os": "darwin", "cpu": "arm64", "executable": "binary/brewdoc", "package": "brewdoc-darwin-arm64"},
    }, "The main package must advertise exactly the two admitted npm platforms"
    assert {key: linux[key] for key in ("name", "version", "os", "cpu", "libc")} == {
        "name": "brewdoc-linux-x64-glibc", "version": version,
        "os": ["linux"], "cpu": ["x64"], "libc": ["glibc"],
    }, "Linux platform filters changed"


def test_windows_npm_metadata_refuses_before_a_package_can_be_generated(npm_builder):
    # GIVEN the explicitly excluded Windows npm target
    target = "windows-x64"
    assert target == "windows-x64", "the refused request is the Windows npm platform"
    # WHEN package metadata is requested for Windows
    with pytest.raises(ValueError) as failure:
        npm_builder.package_metadata("0.3.2", target)
    # THEN the policy refusal is explicit rather than a missing mapping key
    assert failure.value.args == ("Unsupported npm target: windows-x64",), "Windows users need an intentional unsupported-target refusal"


def test_windows_native_archive_cannot_enter_npm_packing(tmp_path, monkeypatch, npm_builder):
    # GIVEN independently admitted Windows native evidence for GitHub distribution
    native = tmp_path / "native"
    native.mkdir()
    npm_builder.write_json(native / "verification.json", {"verdict": "PASS"})
    manifest = {"target": "windows-x64", "version": "0.3.2", "schema": 1}
    monkeypatch.setattr(npm_builder, "native_builder", lambda: SimpleNamespace(admit_manifest=lambda unused: manifest))
    monkeypatch.setattr(npm_builder, "release_version", lambda: "0.3.2")
    assert manifest["target"] == "windows-x64", "GitHub native admission must not imply Windows npm admission"
    # WHEN the npm producer receives the independently supported native archive
    with pytest.raises(ValueError, match="Native manifest target, version or schema differs"):
        npm_builder.pack_native(native, tmp_path / "npm")
    # THEN no Windows npm package or staging directory is created
    assert (tmp_path / "npm").exists() is False, "Windows native availability cannot start npm packing"


def test_legacy_windows_npm_release_refuses_before_any_publisher_process(tmp_path, monkeypatch, npm_builder):
    # GIVEN a historical four-package inventory that still includes Windows npm
    names = ["brewdoc-linux-x64-glibc", "brewdoc-win32-x64", "brewdoc-darwin-arm64", "brewdoc"]
    npm_builder.write_json(tmp_path / "npm-manifest.json", {"schema": 1, "version": "0.3.2", "source_sha": "a" * 40,
        "node": npm_builder.NODE_VERSION, "npm": npm_builder.NPM_VERSION,
        "packages": [{"metadata": {"name": name}} for name in names]})
    monkeypatch.setattr(npm_builder, "release_version", lambda: "0.3.2")
    calls = []
    monkeypatch.setattr(npm_builder.subprocess, "run", lambda *arguments, **options: calls.append(arguments))
    assert names[1] == "brewdoc-win32-x64", "the inventory contains the retired Windows npm publication slot"
    # WHEN normal publication validates its package set
    with pytest.raises(ValueError, match="publication order or package set differs"):
        npm_builder.publish(tmp_path)
    # THEN no npm process or registry publication is attempted
    assert calls == [], "legacy Windows npm assets refuse before authentication or publisher execution"


def test_npm_aggregate_exports_exactly_linux_macos_and_main_packages(tmp_path, monkeypatch, npm_builder):
    # GIVEN the two admitted platform archives with one exact version and source
    records = []
    for target in ("linux-x64", "macos-arm64"):
        folder = tmp_path / target
        folder.mkdir()
        filename = npm_builder.PACKAGES[target] + "-0.3.2.tgz"
        (folder / filename).write_bytes(b"synthetic admitted archive")
        record = {"target": target, "filename": filename, "version": "0.3.2", "source_sha": "a" * 40,
                  "metadata": npm_builder.package_metadata("0.3.2", target)}
        npm_builder.write_json(folder / "platform-record.json", record)
        records.append(record)
    checked = []
    monkeypatch.setattr(npm_builder, "release_version", lambda: "0.3.2")
    monkeypatch.setattr(npm_builder, "verify_tarball", lambda path, record: checked.append(record["target"]))
    main = {"filename": "brewdoc-0.3.2.tgz", "version": "0.3.2", "source_sha": "a" * 40,
            "metadata": npm_builder.package_metadata("0.3.2")}
    monkeypatch.setattr(npm_builder, "pack_directory", lambda folder, output, extra: main)
    assert [record["target"] for record in records] == ["linux-x64", "macos-arm64"], "the exact two-platform input is complete"
    # WHEN aggregation assembles the main npm package after platform admission
    npm_builder.aggregate(tmp_path, tmp_path / "release")
    # THEN the receipt contains the exact three-package publication order
    manifest = npm_builder.read_json(tmp_path / "release/npm-manifest.json")
    assert manifest == {"schema": 1, "version": "0.3.2", "source_sha": "a" * 40,
        "node": npm_builder.NODE_VERSION, "npm": npm_builder.NPM_VERSION, "packages": [*records, main],
        "verification_scope": "full"}, "the main package must follow Linux and macOS without a Windows publication slot"
    assert checked == ["linux-x64", "macos-arm64"], "only the two admitted platform archives are read back"


def test_pinned_npm_pack_object_result_is_admitted(tmp_path, monkeypatch, npm_builder):
    # GIVEN npm 12's package-name-keyed JSON and its exact archive bytes.
    folder, output = tmp_path / "package", tmp_path / "output"
    folder.mkdir()
    output.mkdir()
    (folder / "package.json").write_text('{"name":"brewdoc","version":"0.3.1"}\n')
    archive = output / "brewdoc-0.3.1.tgz"
    body = (folder / "package.json").read_bytes()
    with tarfile.open(archive, "w:gz") as stream:
        member = tarfile.TarInfo("package/package.json")
        member.size, member.mode = len(body), 0o644
        stream.addfile(member, io.BytesIO(body))
    packed = {"brewdoc": {"filename": archive.name, "integrity": npm_builder.integrity(archive.read_bytes())}}
    monkeypatch.setattr(npm_builder, "check_tools", lambda *arguments: None)
    monkeypatch.setattr(npm_builder, "run_npm", lambda *arguments: subprocess.CompletedProcess([], 0, json.dumps(packed).encode(), b""))
    assert list(packed) == ["brewdoc"], "Pinned npm JSON precondition changed"

    # WHEN packing admits the returned archive rather than assuming a legacy list.
    record = npm_builder.pack_directory(folder, output, {})

    # THEN the exact package-named result binds the actual tarball.
    assert {key: record[key] for key in ("filename", "sha256", "integrity")} == {
        "filename": "brewdoc-0.3.1.tgz", "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "integrity": packed["brewdoc"]["integrity"],
    }, "npm 12 pack result was not bound to its archive"


@pytest.mark.parametrize("mode,executable,target,expected", [(0o666, False, None, 0o644), (0o666, True, None, 0o755),
    (0o755, False, None, 0o755), (0o777, False, "windows-x64", 0o644), (0o777, True, "windows-x64", 0o755),
    (0o755, False, "linux-x64", 0o755), (0o755, False, "macos-arm64", 0o755)])
def test_portable_tar_modes_preserve_executable_bits(npm_builder, mode, executable, target, expected):
    # GIVEN Windows writable-file or native executable source modes.
    assert mode & 0o600 == 0o600, "Source owner permissions precondition changed"

    # WHEN pinned npm creates its portable tar headers.
    observed = npm_builder.packed_mode(mode, executable, target=target)

    # THEN group writes are removed and bin executables remain executable.
    assert observed == expected, "npm portable mode mapping changed"


def windows_platform_tarball(tmp_path, builder, *, payload=b"Windows native executable", tar_mode=0o644):
    """Build a real package carrying Windows' observed 0777 native and 0644 tar modes."""
    original = b"Windows native executable"
    native = {"schema": 1, "target": "windows-x64", "version": "0.3.1", "source_sha": "a" * 40,
              "python": "3.12.16", "wheel_sha256": "b" * 64, "lock_sha256": "c" * 64,
              "executable": "brewdoc/brewdoc.exe", "archive": {
                  "filename": "brewdoc-0.3.1-windows-x64.zip", "bytes": 1, "sha256": "d" * 64},
              "inventory": {"brewdoc": {"kind": "directory", "mode": 0o777}, "brewdoc/brewdoc.exe": {
                  "kind": "file", "mode": 0o777, "bytes": len(original), "sha256": hashlib.sha256(original).hexdigest()}},
              "oracle": [{"path": f"tests/fixtures/input-{index}.pdf", "source_sha256": "e" * 64,
                  "code": 0, "receipt": {"out": None}, "markdown_bytes": 1, "markdown_sha256": "f" * 64} for index in range(11)],
              "probes": [{"probe": name, "path": "tests/fixtures/input.xlsx"} for name in ("sheet-order", "vba", "epub2", "formula")]}
    verification = {"verdict": "PASS", "target": "windows-x64", "version": "0.3.1", "source_sha": "a" * 40,
                    "archive_sha256": "d" * 64}
    metadata = {"name": "brewdoc-win32-x64", "version": "0.3.1", "os": ["win32"], "cpu": ["x64"]}
    payloads = {"package.json": json.dumps(metadata).encode(), "native-manifest.json": json.dumps(native).encode(),
                "native-verification.json": json.dumps(verification).encode(), "binary/brewdoc.exe": payload}
    path, files = tmp_path / "brewdoc-win32-x64-0.3.1.tgz", {}
    with tarfile.open(path, "w:gz") as archive:
        for name, body in payloads.items():
            member = tarfile.TarInfo("package/" + name)
            member.size, member.mode = len(body), tar_mode if name == "binary/brewdoc.exe" else 0o644
            archive.addfile(member, io.BytesIO(body))
            files[name] = {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "mode": member.mode}
    body = path.read_bytes()
    record = {"target": "windows-x64", "version": "0.3.1", "source_sha": "a" * 40,
              "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "integrity": builder.integrity(body),
              "metadata": metadata, "files": files, "native_archive": native["archive"], "links": {}}
    return path, record


def test_windows_native_executable_admits_exact_non_bin_tar_mode_without_changing_its_bytes(tmp_path, npm_builder):
    # GIVEN Windows Python reports 0777 for the exact native executable while pinned npm emits 0644
    path, record = windows_platform_tarball(tmp_path, npm_builder)
    assert record["files"]["binary/brewdoc.exe"]["mode"] == 0o644, "the real tar carries the observed Windows non-bin mode"
    # WHEN complete native/archive admission reopens and verifies actual tar members
    verdict = npm_builder.verify_tarball(path, record)
    # THEN the unchanged native executable is admitted under exact target-specific packing semantics
    assert verdict is None, "Windows portable mode conversion must preserve strict native file identity"


def test_windows_npm_producer_seals_the_same_target_specific_modes_as_cross_host_admission(tmp_path, monkeypatch, npm_builder):
    # GIVEN a real Windows-shaped tarball and staged executable with Python's 0777 source mode
    output = tmp_path / "output"
    output.mkdir()
    path, original = windows_platform_tarball(output, npm_builder)
    stage = tmp_path / "stage"
    with tarfile.open(path) as archive:
        for member in archive.getmembers():
            destination = stage / member.name.removeprefix("package/")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(archive.extractfile(member).read())
    (stage / "binary/brewdoc.exe").chmod(0o777)
    packed = {"brewdoc-win32-x64": {"filename": path.name, "integrity": original["integrity"]}}
    monkeypatch.setattr(npm_builder, "check_tools", lambda *arguments: None)
    monkeypatch.setattr(npm_builder, "run_npm", lambda *arguments: subprocess.CompletedProcess([], 0, json.dumps(packed).encode(), b""))
    assert (stage / "binary/brewdoc.exe").stat().st_mode & 0o777 == 0o777, "the source stage retains the raw native executable mode"
    # WHEN packing creates the platform record and immediately reopens the actual tarball
    record = npm_builder.pack_directory(stage, output, {key: original[key] for key in ("target", "version", "source_sha", "native_archive", "links")})
    # THEN producer and remote admission share exact modes while source staging remains unchanged
    assert record["files"] == original["files"], "the producer seals every actual file byte/hash/mode under the admitted target"
    assert (stage / "binary/brewdoc.exe").stat().st_mode & 0o777 == 0o777, "portable tar expectations never alter raw staged mode checks"


@pytest.mark.parametrize("payload,mode", [(b"substituted executable", 0o644), (b"Windows native executable", 0o755)])
def test_windows_npm_native_admission_still_refuses_changed_executable_bytes_or_wrong_tar_mode(tmp_path, npm_builder, payload, mode):
    # GIVEN self-consistent package transport and outer inventory hide an altered native file or mode
    path, record = windows_platform_tarball(tmp_path, npm_builder, payload=payload, tar_mode=mode)
    assert record["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest(), "the transport itself starts internally consistent"
    # WHEN admission binds the actual tar members to the original admitted native inventory
    with pytest.raises(ValueError, match="native files"):
        npm_builder.verify_tarball(path, record)
    # THEN refusing the substitution cannot rewrite original native source evidence
    assert record["source_sha"] == "a" * 40, "the refused source identity remains unchanged"


def test_registry_omitted_files_field_accepts_exact_tarball(npm_builder, monkeypatch):
    # GIVEN registry metadata omitting files while retaining the exact tarball.
    body = b"admitted tarball"
    metadata = {"name": "brewdoc", "version": "0.3.1", "files": ["bin/"],
                "optionalDependencies": {"brewdoc-darwin-arm64": "0.3.1"}}
    record = {"metadata": metadata, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
              "integrity": npm_builder.integrity(body)}
    public = {"name": "brewdoc", "version": "0.3.1",
              "optionalDependencies": {"brewdoc-darwin-arm64": "0.3.1"}}
    public["dist"] = {"tarball": "https://registry.npmjs.org/brewdoc/-/brewdoc-0.3.1.tgz", "integrity": record["integrity"]}
    responses = iter([io.BytesIO(json.dumps(public).encode()), io.BytesIO(body)])
    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", lambda *arguments, **keywords: next(responses))
    assert "files" not in public, "Registry normalization precondition changed"

    # WHEN exact-version retry admission checks metadata and downloaded bytes.
    admitted = npm_builder.public_record(record)

    # THEN npm's omitted metadata field does not invalidate matching package bytes.
    assert admitted is True, "Exact tarball retry was rejected by registry normalization"


@pytest.mark.parametrize("dependency_version,tar_bytes,error", [
    ("0.3.2", b"admitted tarball", "metadata"), ("0.3.1", b"altered tarball", "integrity"),
], ids=["dependency-mismatch", "changed-public-bytes"])
def test_existing_registry_version_refuses_semantic_or_byte_mismatch(npm_builder, monkeypatch, dependency_version, tar_bytes, error):
    # GIVEN one admitted version and a conflicting public dependency or tarball.
    admitted_bytes = b"admitted tarball"
    metadata = {"name": "brewdoc", "version": "0.3.1",
                "optionalDependencies": {"brewdoc-darwin-arm64": "0.3.1"}}
    record = {"metadata": metadata, "bytes": len(admitted_bytes), "sha256": hashlib.sha256(admitted_bytes).hexdigest(),
              "integrity": npm_builder.integrity(admitted_bytes)}
    public = {"name": "brewdoc", "version": "0.3.1",
              "optionalDependencies": {"brewdoc-darwin-arm64": dependency_version},
              "dist": {"tarball": "https://registry.npmjs.org/brewdoc/-/brewdoc-0.3.1.tgz", "integrity": record["integrity"]}}
    responses = iter([io.BytesIO(json.dumps(public).encode()), io.BytesIO(tar_bytes)])
    monkeypatch.setattr(npm_builder.urllib.request, "urlopen", lambda *arguments, **keywords: next(responses))
    assert record["bytes"] == 16, "Admitted package precondition changed"

    # WHEN retry admission checks the existing public version.
    with pytest.raises(ValueError, match=error):
        npm_builder.public_record(record)

    # THEN the admitted identity stays intact for a reviewed publication attempt.
    assert record["metadata"]["optionalDependencies"] == {"brewdoc-darwin-arm64": "0.3.1"}, "Public conflict changed the admitted dependency"


def test_smoke_consumer_uses_sealed_synthetic_epub_without_corpus_or_full_replay(tmp_path, monkeypatch, npm_builder):
    # GIVEN the real native synthetic EPUB with source-sensitive receipt and Markdown.
    import brewdoc
    from inspection_contract import readable_markdown, rendering_receipt
    sealed = tmp_path / "seal"
    sealed.mkdir()
    case = npm_builder.native_builder().synthetic_cases(npm_builder.ROOT, sealed)[0]
    source = Path(case["source"])
    code, receipt, text = brewdoc.run(source)
    payload, markdown = source.read_bytes(), text.encode("utf-8")
    row = {"probe": "epub2", "path": "sample.epub", "bytes_base64": npm_builder.base64.b64encode(payload).decode(),
           "source_sha256": npm_builder.digest(payload), "code": 0, "receipt": receipt,
           "markdown_bytes": len(markdown), "markdown_sha256": npm_builder.digest(markdown)}
    native = {"version": "0.7.1", "source_sha": "a" * 40,
              "verification_scope": "smoke", "oracle": [], "probes": [row, {"probe": "formula"}]}
    calls = []
    arguments = [sys.executable, "-I", "-c", "from brewdoc.cli import main; raise SystemExit(main())"]
    original_cli = npm_builder.cli_result
    def run(arguments, suffix, *parameters):
        """Run the real CLI and retain its source-sensitive stdout for admission."""
        calls.append(suffix)
        return original_cli(arguments, suffix, *parameters)
    monkeypatch.setattr(npm_builder, "cli_result", run)
    assert native["oracle"] == [], "Smoke must have no licensed inputs before execution"
    assert (code, {"receipt": rendering_receipt(receipt),
                   "markdown_sha256": npm_builder.digest(readable_markdown(text).encode("utf-8"))}) == (
        0, case["expected"]), "Native EPUB readable literals must match before sealing full inspected output"
    assert receipt["source"] == "sample.epub", "The source basename belongs to the sealed receipt"

    # WHEN the installed global consumer verifies its smoke contract.
    result = npm_builder.consumer_probe(arguments, tmp_path, {}, native, "brewdoc-darwin-arm64")

    # THEN only self-check and one Unicode synthetic conversion are executed.
    assert calls == [["--self-check"], [str(tmp_path / "Unicode caf\u00e9" / "sample.epub")]], "Smoke changed the sealed basename or replayed full checks"
    assert result == {"self_check": 38, "selected_package": "brewdoc-darwin-arm64", "fixtures": [],
                      "probes": [{"probe": "epub2", "path": "sample.epub", "markdown_sha256": row["markdown_sha256"]}]}, "Smoke evidence must bind the synthetic seal"


@pytest.mark.parametrize("fields,expected", [({}, "full"), ({"verification_scope": "full"}, "full"),
                                          ({"verification_scope": "smoke"}, "smoke")])
def test_explicit_smoke_and_legacy_full_scopes_remain_distinct(npm_builder, fields, expected):
    # GIVEN an explicit profile or an older full record.
    assert set(fields) <= {"verification_scope"}, "Scope fixture contains unrelated fields"
    # WHEN profile admission reads the record.
    scope = npm_builder.verification_scope(fields)
    # THEN a missing profile never claims smoke coverage.
    assert scope == expected, "Legacy full coverage was relabeled"


def test_mixed_native_scopes_refuse_before_aggregate_writes(tmp_path, monkeypatch, npm_builder):
    # GIVEN two platform records with one full record among smoke records.
    for target, scope in zip(npm_builder.PACKAGES, ("smoke", "full"), strict=True):
        folder = tmp_path / target
        folder.mkdir()
        npm_builder.write_json(folder / "platform-record.json", {
            "target": target, "version": "0.3.1", "source_sha": "a" * 40, "verification_scope": scope})
    monkeypatch.setattr(npm_builder, "release_version", lambda: "0.3.1")
    output = tmp_path / "aggregate"
    assert output.exists() is False, "Aggregation must start outside an existing output"
    # WHEN aggregation checks the complete target set.
    with pytest.raises(ValueError, match="verification scopes differ"):
        npm_builder.aggregate(tmp_path, output)
    # THEN mixed coverage cannot create a release directory.
    assert output.exists() is False, "Mixed profiles wrote an aggregate"


def test_manifest_scope_mismatch_refuses_before_npm_or_network(tmp_path, monkeypatch, npm_builder):
    # GIVEN smoke-only release evidence requested as a full consumer run.
    manifest = {"verification_scope": "smoke"}
    monkeypatch.setattr(npm_builder, "verify_release", lambda unused: manifest)
    calls = []
    monkeypatch.setattr(npm_builder, "run_npm", lambda *args, **kwargs: calls.append(args))
    assert calls == [], "No install should precede scope admission"
    # WHEN a caller omits the explicit smoke option.
    with pytest.raises(ValueError, match="verification scope differs"):
        npm_builder.probe(tmp_path, "macos-arm64", "public", tmp_path / "report.json")
    # THEN no npm process or report is created.
    assert (calls, (tmp_path / "report.json").exists()) == ([], False), "Mismatched mode reached installation"


def test_central_public_check_binds_all_three_tarball_integrities(tmp_path, monkeypatch, npm_builder):
    # GIVEN a complete smoke package set with fixed integrity identities.
    records = [{"metadata": {"name": name}, "integrity": "sha512-" + name} for name in [*npm_builder.PACKAGES.values(), "brewdoc"]]
    manifest = {"verification_scope": "smoke", "version": "0.3.1", "source_sha": "a" * 40, "packages": records}
    monkeypatch.setattr(npm_builder, "verify_release", lambda unused: manifest)
    checked = []
    def public(record, **unused):
        """Record central registry admissions without network access."""
        checked.append(record["metadata"]["name"])
        return True
    monkeypatch.setattr(npm_builder, "public_record", public)
    assert len(records) == 3, "Central admission needs both native packages and the main launcher"
    # WHEN one central public byte gate writes reusable evidence.
    output = tmp_path / "public.json"
    npm_builder.check_public(tmp_path, output)
    # THEN all four identities are checked exactly once and bound to source/profile.
    assert checked == [*npm_builder.PACKAGES.values(), "brewdoc"], "Central gate omitted or duplicated a package"
    assert npm_builder.read_json(output) == {"schema": 1, "verdict": "PASS", "version": "0.3.1", "source_sha": "a" * 40,
                                            "verification_scope": "smoke", "packages": {row["metadata"]["name"]: row["integrity"] for row in records}}, "Central public evidence lost its binding"


def test_smoke_public_probe_installs_global_and_npx_without_local_replay(tmp_path, monkeypatch, npm_builder):
    # GIVEN centrally admitted smoke bytes and isolated target identity resolution.
    target, version, source_sha = "macos-arm64", "0.3.1", "a" * 40
    records = [{"target": platform_target, "metadata": {"name": name}, "integrity": "sha512-" + name,
                "native_archive": {"sha256": "b" * 64}} for platform_target, name in npm_builder.PACKAGES.items()]
    records.append({"metadata": {"name": "brewdoc"}, "integrity": "sha512-main"})
    manifest = {"version": version, "source_sha": source_sha, "verification_scope": "smoke", "packages": records}
    evidence = tmp_path / "public.json"
    npm_builder.write_json(evidence, {"schema": 1, "verdict": "PASS", "version": version, "source_sha": source_sha,
                                     "verification_scope": "smoke", "packages": {row["metadata"]["name"]: row["integrity"] for row in records}})
    native = {"source_sha": source_sha, "version": version, "target": target,
              "archive": {"sha256": "b" * 64}, "verification_scope": "smoke"}
    monkeypatch.setattr(npm_builder, "verify_release", lambda unused: manifest)
    monkeypatch.setattr(npm_builder.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(npm_builder.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(npm_builder, "check_tools", lambda *unused: None)
    monkeypatch.setattr(npm_builder, "installed_identity", lambda *args, **kwargs: None)
    monkeypatch.setattr(npm_builder, "npm_command", lambda *args, **kwargs: ["/bin/node", "npm"])
    public_calls, npm_calls, consumer_calls, cancellation_calls = [], [], [], []
    npm_responses = iter([("self-check: ok (38 checks)" + os.linesep).encode(),
                          ("self-check: ok (38 checks)" + os.linesep).encode(),
                          b"2 packages have verified registry signatures\n2 packages have verified attestations\n"])
    def public(record):
        """Record target registry admissions without network access."""
        public_calls.append(record["metadata"]["name"])
        return True
    def npm(arguments, work, environment, **keywords):
        """Materialize only the npx discovery path and return fixed tool results."""
        npm_calls.append(arguments)
        folder = work / "config/cache/_npx/identity/node_modules/brewdoc"
        folder.mkdir(parents=True, exist_ok=True)
        return subprocess.CompletedProcess([], 0, next(npm_responses), b"")
    def resolve(arguments, **keywords):
        """Resolve an admitted native package inside the consumer workspace."""
        folder = Path(keywords["env"]["HOME"]).parent / "native"
        folder.mkdir(exist_ok=True)
        npm_builder.write_json(folder / "native-manifest.json", native)
        return subprocess.CompletedProcess([], 0, str(folder / "package.json").encode(), b"")
    def consumer(arguments, *unused):
        """Record the one global conversion entry point."""
        consumer_calls.append(arguments)
        return {"self_check": 38, "selected_package": npm_builder.PACKAGES[target], "fixtures": [], "probes": [{"probe": "epub2"}]}
    def cancellation(launcher, *unused, **unused_keywords):
        """Record the installed launcher used for cancellation."""
        cancellation_calls.append(launcher.parts[-3:])
        return {"native_terminated": True}
    monkeypatch.setattr(npm_builder, "public_record", public)
    monkeypatch.setattr(npm_builder, "run_npm", npm)
    monkeypatch.setattr(npm_builder.subprocess, "run", resolve)
    monkeypatch.setattr(npm_builder, "consumer_probe", consumer)
    monkeypatch.setattr(npm_builder, "cancellation_probe", cancellation)
    assert npm_builder.read_json(evidence)["verification_scope"] == "smoke", "Public evidence must match smoke"
    # WHEN public target smoke consumes central evidence and advertised commands.
    output = tmp_path / "report.json"
    npm_builder.probe(tmp_path, target, "public", output, smoke=True, public_evidence=evidence)
    # THEN only the native pair is fetched and only global+npx consumers are recorded.
    report = npm_builder.read_json(output)
    assert public_calls == [npm_builder.PACKAGES[target], "brewdoc"], "Target duplicated central all-platform downloads"
    assert [call[0] for call in npm_calls] == ["install", "--yes", "audit"], "Smoke repeated a local installation"
    assert len(consumer_calls) == 1, "Synthetic conversion must use one installed global bin"
    assert cancellation_calls == [("brewdoc", "bin", "brewdoc.cjs")], "Cancellation missed the installed launcher"
    assert (report["verification_scope"], list(report["consumers"]), report["consumers"]["npx"]) == (
        "smoke", ["global", "npx"], {"self_check": 38, "selected_package": npm_builder.PACKAGES[target], "fixtures": [], "probes": []}), "Smoke report claimed full consumers"


@pytest.mark.parametrize("scope", ["full", None, "partial"])
def test_smoke_release_refuses_mismatched_package_scope_before_tar_admission(tmp_path, monkeypatch, npm_builder, scope):
    # GIVEN a smoke release with one mismatched or unspecified package record.
    version = "0.3.1"
    records = [{"metadata": npm_builder.package_metadata(version, target), "version": version,
                "source_sha": "a" * 40, "verification_scope": "smoke"} for target in npm_builder.PACKAGES]
    records.append({"metadata": npm_builder.package_metadata(version), "version": version,
                    "source_sha": "a" * 40, "verification_scope": "smoke"})
    records[0]["verification_scope"] = scope
    npm_builder.write_json(tmp_path / "npm-manifest.json", {"schema": 1, "version": version, "source_sha": "a" * 40,
        "node": npm_builder.NODE_VERSION, "npm": npm_builder.NPM_VERSION, "verification_scope": "smoke", "packages": records})
    monkeypatch.setattr(npm_builder, "release_version", lambda: version)
    calls = []
    monkeypatch.setattr(npm_builder, "verify_tarball", lambda *args: calls.append(args))
    assert calls == [], "Tar admission must follow profile admission"
    # WHEN the npm aggregate binds every package to its verification profile.
    with pytest.raises(ValueError, match="verification scope"):
        npm_builder.verify_release(tmp_path)
    # THEN no differently verified tarball is admitted.
    assert calls == [], "Mismatched package scope reached tar admission"


@pytest.mark.parametrize("change", [{"source_sha": "b" * 40}, {"verification_scope": "full"}, {"packages": {}}],
                         ids=["different-source", "full-instead-of-smoke", "missing-tar-identities"])
def test_public_smoke_refuses_unbound_central_evidence_before_registry_calls(tmp_path, monkeypatch, npm_builder, change):
    # GIVEN smoke target bytes and central evidence from a conflicting identity.
    records = [{"target": "macos-arm64", "metadata": {"name": "brewdoc-darwin-arm64"}, "integrity": "sha512-native"},
               {"metadata": {"name": "brewdoc"}, "integrity": "sha512-main"}]
    manifest = {"verification_scope": "smoke", "version": "0.3.1", "source_sha": "a" * 40, "packages": records}
    evidence = {"schema": 1, "verdict": "PASS", "version": "0.3.1", "source_sha": "a" * 40,
                "verification_scope": "smoke", "packages": {row["metadata"]["name"]: row["integrity"] for row in records}}
    evidence.update(change)
    npm_builder.write_json(tmp_path / "public.json", evidence)
    monkeypatch.setattr(npm_builder, "verify_release", lambda unused: manifest)
    monkeypatch.setattr(npm_builder.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(npm_builder.platform, "machine", lambda: "arm64")
    calls = []
    monkeypatch.setattr(npm_builder, "public_record", lambda record: calls.append(record))
    assert calls == [], "Registry proof must follow central evidence admission"
    # WHEN target smoke checks source, scope and all admitted package identities.
    with pytest.raises(ValueError, match="central public byte evidence"):
        npm_builder.probe(tmp_path, "macos-arm64", "public", tmp_path / "report.json", True, tmp_path / "public.json")
    # THEN conflicting evidence starts no registry request or installation.
    assert (calls, (tmp_path / "report.json").exists()) == ([], False), "Unbound central evidence was consumed"


def test_smoke_epub_payload_drift_refuses_before_conversion_write(tmp_path, monkeypatch, npm_builder):
    # GIVEN synthetic bytes differing from their sealed native source hash.
    native = {"version": "0.7.1", "source_sha": "a" * 40, "verification_scope": "smoke", "oracle": [], "probes": [
        {"probe": "epub2", "bytes_base64": npm_builder.base64.b64encode(b"altered").decode(), "source_sha256": "a" * 64},
        {"probe": "formula"}]}
    calls = []
    def self_check(arguments, suffix, *unused):
        """Return a successful self-check while recording every CLI request."""
        calls.append(suffix)
        return subprocess.CompletedProcess([], 0, ("self-check: ok (38 checks)" + os.linesep).encode(), b"")
    monkeypatch.setattr(npm_builder, "cli_result", self_check)
    assert list(tmp_path.iterdir()) == [], "Synthetic conversion must begin with no files"
    # WHEN the npm consumer checks the source seal before passing a document.
    with pytest.raises(ValueError, match="synthetic EPUB source identity"):
        npm_builder.consumer_probe(["brewdoc"], tmp_path, {}, native, "brewdoc-darwin-arm64")
    # THEN only self-check ran and no unsealed document was written.
    assert (calls, list(tmp_path.iterdir())) == ([["--self-check"]], []), "Unsealed synthetic source reached conversion"


def test_legacy_full_consumer_retains_help_fixture_and_atomic_refusal(tmp_path, monkeypatch, npm_builder):
    # GIVEN a legacy full seal and exact stdout for one isolated synthetic fixture.
    source = tmp_path / "source"
    source.mkdir()
    (source / "fixture.epub").write_bytes(b"full fixture")
    markdown = b"# Full fixture\n"
    receipt = {"file_ok": True, "units": 1, "out": None, "route": "epub"}
    row = {"path": "fixture.epub", "source_sha256": npm_builder.digest(b"full fixture"), "receipt": receipt,
           "code": 0, "markdown_bytes": len(markdown), "markdown_sha256": npm_builder.digest(markdown)}
    responses = iter([("self-check: ok (38 checks)" + os.linesep).encode(), b"usage: brewdoc fixture\n",
                      (json.dumps(receipt, sort_keys=True) + os.linesep).encode() + markdown,
                      b'{"file_ok":false,"units":0}\n'])
    codes, calls = iter([0, 0, 0, 1]), []
    def cli(arguments, suffix, *unused):
        """Return full-mode CLI results without running a native binary."""
        calls.append(suffix)
        return subprocess.CompletedProcess([], next(codes), next(responses), b"")
    monkeypatch.setattr(npm_builder, "ROOT", source)
    monkeypatch.setattr(npm_builder, "cli_result", cli)
    native = {"version": "0.7.1", "source_sha": "a" * 40, "oracle": [row]}
    assert npm_builder.verification_scope(native) == "full", "Legacy seal must remain full coverage"
    # WHEN the original full consumer route runs outside its source folder.
    result = npm_builder.consumer_probe(["brewdoc"], tmp_path, {}, native, "brewdoc-darwin-arm64")
    # THEN all previous checks and the sealed fixture identity are retained.
    assert calls == [["--self-check"], ["--help"], [str(tmp_path / "fixture.epub")],
                     [str(tmp_path / "malformed.epub"), "--out", str(tmp_path / "atomic refusal.md")]], "Full checks were reduced by smoke support"
    assert result == {"self_check": 38, "selected_package": "brewdoc-darwin-arm64",
                      "fixtures": [{"path": "fixture.epub", "markdown_sha256": row["markdown_sha256"]}],
                      "atomic_refusal": True, "help_sha256": npm_builder.digest(b"usage: brewdoc fixture\n")}, "Full evidence shape changed"


def test_windows_cancellation_refuses_natural_zero_exit(tmp_path, monkeypatch, npm_builder):
    # GIVEN an observed native child followed by an ordinary successful launcher exit.
    receipt = {"file_ok": True, "route": "html", "source": "cancellation.html", "out": None}
    child = SimpleNamespace(pid=100, returncode=None, stdout=io.BytesIO(json.dumps(receipt).encode() + b"\n"))
    events = []
    child.poll = lambda: child.returncode
    child.send_signal = lambda unused: events.append("signal")
    def communicate(**unused):
        """Simulate normal launcher completion rather than cancellation."""
        child.returncode = 0
        events.append("communicate")
        return b"", b""
    def wait(**unused):
        """Return the ordinary zero exit even after a signal request."""
        child.returncode = 0
        events.append("wait")
        return 0
    child.communicate, child.wait = communicate, wait
    child.terminate = lambda: setattr(child, "returncode", 0)
    snapshots = iter([{101: {"parent": 100, "start": "owned", "command": "native", "executable": str(tmp_path / "brewdoc.exe")}}, {}, {}])
    monkeypatch.setattr(npm_builder, "os", SimpleNamespace(name="nt", kill=lambda *unused: None))
    monkeypatch.setattr(npm_builder.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    monkeypatch.setattr(npm_builder.signal, "CTRL_BREAK_EVENT", 1, raising=False)
    monkeypatch.setattr(npm_builder.subprocess, "Popen", lambda *args, **kwargs: child)
    monkeypatch.setattr(npm_builder, "npm_command", lambda unused: ["node"])
    monkeypatch.setattr(npm_builder, "process_snapshot", lambda: next(snapshots, {}))
    assert child.returncode is None, "Cancellation needs a live launcher precondition"
    # WHEN a Windows cancellation claim observes a zero exit.
    with pytest.raises(ValueError, match="nonzero|natural"):
        npm_builder.cancellation_probe(tmp_path / "launcher.cjs", tmp_path, {}, False,
                                       native_binary=tmp_path / "brewdoc.exe")
    # THEN zero completion cannot become a PASS cancellation receipt.
    assert child.returncode == 0, "The natural exit fixture must remain distinguishable"


@pytest.fixture
def windows_cancel_process(tmp_path, monkeypatch, npm_builder):
    """Provide isolated process identities and observable bounded cleanup calls."""
    events, launched = [], []
    binary = tmp_path / "brewdoc.exe"
    receipt = {"file_ok": True, "route": "html", "source": "cancellation.html", "out": None}
    child = SimpleNamespace(pid=100, returncode=None, stdout=io.BytesIO(json.dumps(receipt).encode() + b"\n"))
    child.poll = lambda: child.returncode
    child.send_signal = lambda unused: events.append(("signal", None))
    def wait(timeout):
        """Record the exit wait before any output drain."""
        events.append(("wait", timeout))
        child.returncode = 1
        return 1
    def communicate(timeout):
        """Record bounded draining without changing the exit status."""
        events.append(("communicate", timeout))
        return b"", b""
    def kill():
        """Terminate the owned launcher on a readiness failure."""
        events.append(("kill-launcher", None))
        child.returncode = 1
    def launch(arguments, **keywords):
        """Retain the exact offline input and pipe settings."""
        launched.append((arguments, keywords["bufsize"], keywords["creationflags"]))
        return child
    def taskkill(arguments, **keywords):
        """Record the bounded owned-tree fallback without running Windows tools."""
        events.append(("kill-tree", keywords["timeout"]))
        return subprocess.CompletedProcess(arguments, 0, b"", b"")
    child.wait, child.communicate, child.kill = wait, communicate, kill
    snapshots = iter([{101: {"parent": 100, "start": "owned", "command": "native", "executable": str(binary)}}, {}, {}, {}])
    monkeypatch.setattr(npm_builder, "os", SimpleNamespace(name="nt", kill=lambda pid, unused: events.append(("kill-native", pid))))
    monkeypatch.setattr(npm_builder.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    monkeypatch.setattr(npm_builder.signal, "CTRL_BREAK_EVENT", 1, raising=False)
    monkeypatch.setattr(npm_builder.subprocess, "Popen", launch)
    monkeypatch.setattr(npm_builder.subprocess, "run", taskkill)
    monkeypatch.setattr(npm_builder, "npm_command", lambda unused: ["node"])
    monkeypatch.setattr(npm_builder, "process_snapshot", lambda: next(snapshots, {}))
    return child, binary, events, launched


def test_windows_offline_cancellation_waits_before_drain_and_reports_only_observed_scope(tmp_path, npm_builder, windows_cancel_process):
    # GIVEN an undrained successful receipt and a live admitted native descendant.
    child, binary, events, launched = windows_cancel_process
    assert (child.returncode, events) == (None, []), "The cancellation fixture must start live and idle"
    # WHEN Windows signals the output-blocked native launcher.
    report = npm_builder.cancellation_probe(tmp_path / "launcher.cjs", tmp_path, {}, False, binary)
    # THEN waits precede one drain and the evidence makes no JS or DNS claim.
    assert events == [("signal", None), ("wait", 10), ("wait", 5), ("communicate", 5)], "Draining before exit can permit natural completion"
    assert launched == [(["node", str(tmp_path / "launcher.cjs"), str(tmp_path / "cancellation.html")], 0, 512)], "Windows cancellation must be offline with unbuffered output"
    assert (tmp_path / "cancellation.html").read_bytes() == b"<html><body><p>" + b"x" * (1024 * 1024) + b"</p></body></html>", "Offline cancellation payload changed"
    assert report == {"native_observed": True, "native_terminated": True, "javascript": "unsupported", "dns_observed": False,
                      "owned_processes": 1, "trigger": "offline-html-output", "launcher_exit": "nonzero"}, "Cancellation scope exceeds observed native output"


def test_windows_receipt_failure_discovers_and_reaps_native_before_launcher_drain(tmp_path, npm_builder, windows_cancel_process):
    # GIVEN an unsuccessful receipt before native readiness has been recorded.
    child, binary, events, unused = windows_cancel_process
    child.stdout = io.BytesIO(b"{}\n")
    assert events == [], "No native identity should be recorded before receipt admission"
    # WHEN the bounded receipt fails its HTML success contract.
    with pytest.raises(ValueError, match="HTML capture did not succeed"):
        npm_builder.cancellation_probe(tmp_path / "launcher.cjs", tmp_path, {}, False, binary)
    # THEN cleanup discovers descendants before killing and draining the launcher.
    assert events == [("kill-native", 101), ("kill-launcher", None), ("wait", 5), ("communicate", 5)], "Receipt failure leaked an undiscovered native writer"


def test_windows_receipt_deadline_is_bounded_and_preserves_descendant_cleanup(tmp_path, monkeypatch, npm_builder, windows_cancel_process):
    # GIVEN a receipt queue that reaches its deadline before any usable line.
    child, binary, events, unused = windows_cancel_process
    deadlines = []
    def expire(timeout):
        """Record the readiness bound and simulate expiration."""
        deadlines.append(timeout)
        raise npm_builder.queue.Empty
    monkeypatch.setattr(npm_builder.queue, "Queue", lambda: SimpleNamespace(put=lambda unused: None, get=expire))
    assert child.returncode is None, "A blocked receipt still has an owned live launcher"
    # WHEN readiness expires instead of returning a successful receipt.
    with pytest.raises(ValueError, match="receipt was not ready"):
        npm_builder.cancellation_probe(tmp_path / "launcher.cjs", tmp_path, {}, False, binary)
    # THEN the ten-second bound and native-first cleanup remain unconditional.
    assert (deadlines, events) == ([10], [("kill-native", 101), ("kill-launcher", None), ("wait", 5), ("communicate", 5)]), "Readiness expiration left an owned process or unbounded wait"


def test_windows_snapshot_failure_still_kills_and_reaps_owned_launcher(tmp_path, monkeypatch, npm_builder, windows_cancel_process):
    # GIVEN failed receipt readiness and a bounded CIM query failure.
    child, binary, events, unused = windows_cancel_process
    child.stdout = io.BytesIO(b"{}\n")
    def unavailable():
        """Simulate failure before any native identity can be recorded."""
        raise subprocess.TimeoutExpired("CIM", 10)
    monkeypatch.setattr(npm_builder, "process_snapshot", unavailable)
    assert child.returncode is None, "A snapshot failure must retain an owned live launcher"
    # WHEN cleanup cannot enumerate descendants through CIM.
    with pytest.raises(subprocess.TimeoutExpired):
        npm_builder.cancellation_probe(tmp_path / "launcher.cjs", tmp_path, {}, False, binary)
    # THEN the owned tree fallback and known launcher reap still complete.
    assert (events, child.stdout.closed) == ([("kill-tree", 5), ("kill-launcher", None), ("wait", 5), ("communicate", 5)], True), "Snapshot failure aborted launcher and pipe cleanup"


def test_windows_vanished_native_pid_does_not_abort_launcher_cleanup(tmp_path, monkeypatch, npm_builder, windows_cancel_process):
    # GIVEN a failed receipt and a native PID disappearing just before termination.
    child, binary, events, unused = windows_cancel_process
    child.stdout = io.BytesIO(b"{}\n")
    def vanished(*unused):
        """Simulate the benign native exit between observation and kill."""
        raise ProcessLookupError
    monkeypatch.setattr(npm_builder.os, "kill", vanished)
    assert child.returncode is None, "The launcher must remain owned when the child vanishes"
    # WHEN failure cleanup encounters the vanished process race.
    with pytest.raises(ValueError, match="HTML capture did not succeed"):
        npm_builder.cancellation_probe(tmp_path / "launcher.cjs", tmp_path, {}, False, binary)
    # THEN cleanup still reaps the live launcher and closes its pipe.
    assert (events, child.stdout.closed) == ([("kill-launcher", None), ("wait", 5), ("communicate", 5)], True), "Vanished native PID aborted known launcher cleanup"


def test_windows_tree_fallback_timeout_still_reaps_known_launcher(tmp_path, monkeypatch, npm_builder, windows_cancel_process):
    # GIVEN failed receipt readiness and a timeout in the owned-tree fallback.
    child, binary, events, unused = windows_cancel_process
    child.stdout = io.BytesIO(b"{}\n")
    def timeout(arguments, **keywords):
        """Keep fallback failure visible while testing guaranteed Popen cleanup."""
        raise subprocess.TimeoutExpired(arguments, keywords["timeout"])
    def unavailable():
        """Require tree fallback because native discovery failed."""
        raise subprocess.TimeoutExpired("CIM", 10)
    monkeypatch.setattr(npm_builder.subprocess, "run", timeout)
    monkeypatch.setattr(npm_builder, "process_snapshot", unavailable)
    assert child.returncode is None, "Fallback timeout starts with an owned live launcher"
    # WHEN the native-first cleanup cannot complete its tree command.
    with pytest.raises(subprocess.TimeoutExpired):
        npm_builder.cancellation_probe(tmp_path / "launcher.cjs", tmp_path, {}, False, binary)
    # THEN known launcher kill, reap and pipe cleanup run despite the error.
    assert (events, child.stdout.closed) == ([("kill-launcher", None), ("wait", 5), ("communicate", 5)], True), "Tree timeout prevented guaranteed Popen cleanup"


@pytest.fixture
def npm_inspection_packet():
    """Reuse the source-sealed complete packet without regenerating consumer inputs."""
    from test_install_verification import complete_inspection_packet

    return complete_inspection_packet()


def inspection_platform_tarball(tmp_path, builder, packet, *, version=None, inspection=True,
                                native_payload=b"native executable", observed=None):
    """Carry complete smoke and inspection evidence through actual npm tar members."""
    version = version or packet["version"]
    helper = builder.native_builder().verifier()
    probes = [{"probe": name, "path": path, "source_sha256": builder.digest(b"old probe"),
               "bytes_base64": base64.b64encode(b"old probe").decode(), "code": 0,
               "receipt": {"out": None, "route": route}, "markdown_bytes": 1,
               "markdown_sha256": "e" * 64} for name, path, route in (
                   ("epub2", "sample.epub", "epub"), ("formula", "formulas.xlsx", "sheet"))]
    probes[1]["artifact"] = {"key": "formula/sheet/000002", "bytes": 1, "sha256": "f" * 64}
    archive = {"filename": f"brewdoc-{version}-macos-arm64.tar.gz", "bytes": 1, "sha256": "a" * 64}
    native = {"schema": 1, "target": "macos-arm64", "version": version, "source_sha": packet["source_sha"],
              "python": "3.12.16", "wheel_sha256": "b" * 64, "lock_sha256": "c" * 64,
              "executable": "brewdoc/brewdoc", "archive": archive, "verification_scope": "smoke",
              "inventory": {"brewdoc": {"kind": "directory", "mode": 0o755}, "brewdoc/brewdoc": {
                  "kind": "file", "mode": 0o755, "bytes": len(b"native executable"),
                  "sha256": builder.digest(b"native executable")}}, "oracle": [], "probes": probes}
    verified = {"schema": 1, "verdict": "PASS", "target": native["target"], "version": version,
                "source_sha": packet["source_sha"], "archive_sha256": archive["sha256"],
                "verification_scope": "smoke", "self_check": 38, "fixtures": [], "probes": ["epub2", "formula"]}
    if inspection:
        native["inspection"] = packet
        verified["inspection"] = helper.expected_inspection_result(packet) if observed is None else observed
    metadata = builder.package_metadata(version, native["target"])
    payloads = {"package.json": json.dumps(metadata).encode(), "native-manifest.json": json.dumps(native).encode(),
                "native-verification.json": json.dumps(verified).encode(), "binary/brewdoc": native_payload}
    path, files = tmp_path / "platform.tgz", {}
    with tarfile.open(path, "w:gz") as archive_file:
        for name, body in payloads.items():
            member = tarfile.TarInfo("package/" + name)
            member.size, member.mode = len(body), 0o755 if name == "binary/brewdoc" else 0o644
            archive_file.addfile(member, io.BytesIO(body))
            files[name] = {"bytes": len(body), "sha256": builder.digest(body), "mode": member.mode}
    body = path.read_bytes()
    record = {"target": native["target"], "version": version, "source_sha": packet["source_sha"],
              "bytes": len(body), "sha256": builder.digest(body), "integrity": builder.integrity(body),
              "metadata": metadata, "files": files, "native_archive": native["archive"], "links": {},
              "verification_scope": "smoke"}
    return path, record


def test_npm_tarball_binds_complete_packet_to_independent_package_descriptor(tmp_path, npm_builder, npm_inspection_packet):
    # GIVEN a complete genuine packet carried by actual native npm tar members.
    packet = npm_inspection_packet
    helper = npm_builder.native_builder().verifier()
    descriptor = helper.inspection_descriptor(packet, version=packet["version"], source_sha=packet["source_sha"],
                                              module_sources_sha256=packet["module_sources_sha256"])
    path, record = inspection_platform_tarball(tmp_path, npm_builder, packet)
    assert len(packet["cases"]) == 15, "the positive control must contain every supported format"
    # WHEN the real tarball admission receives independent package expectations.
    result = npm_builder.verify_tarball(path, record, inspection=descriptor)
    # THEN the existing inventory and the entire inspection packet are admitted together.
    assert result is None, "a complete package-bound native npm packet must be admitted"


@pytest.mark.parametrize("field", ["module_sources_sha256", "source_sha"])
def test_npm_tarball_refuses_mutually_consistent_foreign_packet(tmp_path, npm_builder, npm_inspection_packet, field):
    # GIVEN native and verification agree with each other but belong to a foreign package.
    packet = npm_inspection_packet
    helper = npm_builder.native_builder().verifier()
    descriptor = helper.inspection_descriptor(packet, version=packet["version"], source_sha=packet["source_sha"],
                                              module_sources_sha256=packet["module_sources_sha256"])
    foreign = copy.deepcopy(packet)
    foreign[field] = "0" * len(foreign[field])
    path, record = inspection_platform_tarball(tmp_path, npm_builder, foreign)
    assert record["sha256"] == npm_builder.digest(path.read_bytes()), "the foreign transport is internally sealed"
    # WHEN the real tarball entry compares the independently supplied package descriptor.
    with pytest.raises(ValueError, match="independent package descriptor"):
        npm_builder.verify_tarball(path, record, inspection=descriptor)
    # THEN rejection preserves the authoritative producer identity.
    assert descriptor["suite_sha256"] == helper.expected_inspection_result(packet)["suite_sha256"], "native data cannot redefine package authority"


@pytest.mark.parametrize("version", ["0.8.0", "0.10.0", "1.0.0"])
def test_npm_tarball_requires_profile_at_numeric_current_versions(tmp_path, npm_builder, npm_inspection_packet, version):
    # GIVEN a real self-consistent npm archive with the inspection profile removed.
    path, record = inspection_platform_tarball(tmp_path, npm_builder, npm_inspection_packet, version=version, inspection=False)
    assert record["version"] == version, "the transport must carry the tested external numeric version"
    # WHEN the actual npm entry admits current release bytes.
    with pytest.raises(ValueError, match="Required inspection packet is missing"):
        npm_builder.verify_tarball(path, record)
    # THEN no profile omission can be hidden behind a valid tarball identity.
    assert record["sha256"] == npm_builder.digest(path.read_bytes()), "refusal must preserve the inspected archive bytes"


def test_npm_tarball_keeps_immutable_historical_profile_absence(tmp_path, npm_builder, npm_inspection_packet):
    # GIVEN a historical smoke archive with exactly its old fields and no inspection block.
    path, record = inspection_platform_tarball(tmp_path, npm_builder, npm_inspection_packet, version="0.7.1", inspection=False)
    assert record["version"] == "0.7.1", "the historical control must precede the new profile requirement"
    # WHEN old immutable bytes traverse actual npm tarball admission.
    result = npm_builder.verify_tarball(path, record)
    # THEN unchanged historical evidence remains valid without profile retrofitting.
    assert result is None, "historical profile absence must remain compatible"


@pytest.mark.parametrize("damage", ["missing-format", "duplicate-format", "payload", "unknown-schema", "second-report"])
def test_npm_tarball_refuses_profile_damage_after_complete_positive(tmp_path, npm_builder, npm_inspection_packet, damage):
    # GIVEN a full admitted packet and verification before one field is damaged.
    packet = npm_inspection_packet
    helper = npm_builder.native_builder().verifier()
    observed = helper.expected_inspection_result(packet)
    assert len(packet["cases"]) == 15, "every adversarial row must start with complete coverage"
    mutations = {"missing-format": lambda: packet["cases"].pop(),
                 "duplicate-format": lambda: packet["cases"].__setitem__(-1, copy.deepcopy(packet["cases"][0])),
                 "payload": lambda: packet["cases"][0]["payload"].update(
                     helper.inspection_file(b"x" * packet["cases"][0]["payload"]["size"])),
                 "unknown-schema": lambda: packet.update(schema="brewdoc.delivery-inspection/999"),
                 "second-report": lambda: observed["cases"][0].update(repeat_report_sha256="0" * 64)}
    mutations[damage]()
    path, record = inspection_platform_tarball(tmp_path, npm_builder, packet, observed=observed)
    # WHEN real native-manifest and verification checks reopen the entire actual npm archive.
    with pytest.raises(ValueError, match="inspection|Inspection"):
        npm_builder.verify_tarball(path, record)
    # THEN self-consistent outer seals cannot replace semantic inspection admission.
    assert record["sha256"] == npm_builder.digest(path.read_bytes()), "the outer transport was not the cause of refusal"


@pytest.mark.parametrize("version", ["0.7.1", "0.8.0"])
def test_npm_tarball_refuses_present_unknown_profile_even_for_history(tmp_path, npm_builder, npm_inspection_packet, version):
    # GIVEN an otherwise complete packet with an unknown schema at either version.
    packet = npm_inspection_packet
    observed = npm_builder.native_builder().verifier().expected_inspection_result(packet)
    packet.update(version=version, schema="brewdoc.delivery-inspection/999")
    path, record = inspection_platform_tarball(tmp_path, npm_builder, packet, observed=observed)
    assert record["version"] == version, "the archive must reach the requested historical or current gate"
    # WHEN the real npm admission sees a present malformed profile.
    with pytest.raises(ValueError, match="inspection packet identity"):
        npm_builder.verify_tarball(path, record)
    # THEN no historical compatibility rule permits unknown present evidence.
    assert record["files"]["binary/brewdoc"]["bytes"] == 17, "the separate native file inventory remains exact"


def test_npm_profile_admission_retains_complete_native_file_parity(tmp_path, npm_builder, npm_inspection_packet):
    # GIVEN a complete valid profile beside a same-size substituted native executable.
    path, record = inspection_platform_tarball(tmp_path, npm_builder, npm_inspection_packet, native_payload=b"Native executable")
    assert record["files"]["binary/brewdoc"]["bytes"] == 17, "same-size native substitution must reach byte comparison"
    # WHEN npm checks every native file after inspection admission.
    with pytest.raises(ValueError, match="native files"):
        npm_builder.verify_tarball(path, record)
    # THEN inspection success never relaxes the existing full native inventory contract.
    assert record["files"]["binary/brewdoc"]["sha256"] == npm_builder.digest(b"Native executable"), "the adversarial outer inventory stays internally consistent"


def inspection_smoke_native(tmp_path, builder, packet):
    """Add the original synthetic EPUB seal to a complete inspection consumer input."""
    import brewdoc

    seal = tmp_path / "seal"
    seal.mkdir()
    case = builder.native_builder().synthetic_cases(builder.ROOT, seal)[0]
    source = Path(case["source"])
    code, receipt, text = brewdoc.run(source)
    payload, markdown = source.read_bytes(), text.encode("utf-8")
    row = {"probe": "epub2", "path": "sample.epub", "bytes_base64": base64.b64encode(payload).decode(),
           "source_sha256": builder.digest(payload), "code": code, "receipt": receipt,
           "markdown_bytes": len(markdown), "markdown_sha256": builder.digest(markdown)}
    return {"version": packet["version"], "source_sha": packet["source_sha"], "inspection": packet,
            "verification_scope": "smoke", "oracle": [], "probes": [row, {"probe": "formula"}]}


def test_npm_consumer_runs_complete_packet_without_changing_old_smoke_conversion(tmp_path, npm_builder, npm_inspection_packet):
    # GIVEN all fifteen sealed sources plus the unchanged original smoke EPUB probe.
    native = inspection_smoke_native(tmp_path, npm_builder, npm_inspection_packet)
    arguments = [sys.executable, "-I", "-c", "from brewdoc.cli import main; raise SystemExit(main())"]
    assert len(native["inspection"]["cases"]) == 15, "the real consumer must receive every supported format"
    # WHEN the existing npm consumer entry invokes the actual development CLI prefix.
    result = npm_builder.consumer_probe(arguments, tmp_path, os.environ.copy(), native, "brewdoc-darwin-arm64")
    # THEN the additive result is exact and the original smoke conversion set stays unchanged.
    assert result == {"self_check": 38, "selected_package": "brewdoc-darwin-arm64", "fixtures": [],
                      "probes": [{"probe": "epub2", "path": "sample.epub", "markdown_sha256": native["probes"][0]["markdown_sha256"]}],
                      "inspection": npm_builder.native_builder().verifier().expected_inspection_result(native["inspection"])}, "npm consumer evidence must contain exact observations beside the original fields"


def test_npm_smoke_probe_runs_complete_profile_for_global_and_npx(tmp_path, monkeypatch, npm_builder, npm_inspection_packet):
    # GIVEN admitted current smoke records and transport-only installation simulation.
    packet = npm_inspection_packet
    native = inspection_smoke_native(tmp_path, npm_builder, packet)
    target, version = "macos-arm64", packet["version"]
    native.update(target=target, archive={"sha256": "b" * 64})
    records = [{"target": platform_target, "metadata": {"name": name}, "integrity": "sha512-" + name,
                "native_archive": native["archive"]} for platform_target, name in npm_builder.PACKAGES.items()]
    records.append({"metadata": {"name": "brewdoc"}, "integrity": "sha512-main"})
    manifest = {"version": version, "source_sha": packet["source_sha"], "verification_scope": "smoke", "packages": records}
    evidence = tmp_path / "public.json"
    npm_builder.write_json(evidence, {"schema": 1, "verdict": "PASS", "version": version, "source_sha": packet["source_sha"],
        "verification_scope": "smoke", "packages": {row["metadata"]["name"]: row["integrity"] for row in records}})
    arguments = [sys.executable, "-I", "-c", "from brewdoc.cli import main; raise SystemExit(main())"]
    original = subprocess.run
    invocations = []

    def npm(command, work, environment, **keywords):
        """Materialize launcher paths while retaining real CLI execution below."""
        (work / "config/cache/_npx/identity/node_modules/brewdoc").mkdir(parents=True, exist_ok=True)
        launcher = work / "global/bin/brewdoc"
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text("#!" + sys.executable + "\nfrom brewdoc.cli import main\nraise SystemExit(main())\n", encoding="utf-8")
        launcher.chmod(0o755)
        outputs = {"install": b"", "--yes": ("self-check: ok (38 checks)" + os.linesep).encode(),
                   "audit": b"2 packages have verified registry signatures\n2 packages have verified attestations\n"}
        return subprocess.CompletedProcess(command, 0, outputs[command[0]], b"")

    def run(command, **options):
        """Resolve the simulated native package and forward actual consumer CLI calls."""
        if command[1:2] == ["-e"]:
            folder = Path(options["env"]["HOME"]).parent / "native"
            folder.mkdir(exist_ok=True)
            npm_builder.write_json(folder / "native-manifest.json", native)
            return subprocess.CompletedProcess(command, 0, str(folder / "package.json").encode(), b"")
        if "--artifact" in command:
            invocations.append((Path(options["cwd"]), command[command.index("--out") - 1]))
        return original(command, **options)

    monkeypatch.setattr(npm_builder, "verify_release", lambda unused: manifest)
    monkeypatch.setattr(npm_builder.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(npm_builder.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(npm_builder, "check_tools", lambda *unused: None)
    monkeypatch.setattr(npm_builder, "installed_identity", lambda *args, **kwargs: None)
    monkeypatch.setattr(npm_builder, "public_record", lambda unused: True)
    monkeypatch.setattr(npm_builder, "npm_command", lambda *args, **kwargs: arguments)
    monkeypatch.setattr(npm_builder, "run_npm", npm)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(npm_builder, "cancellation_probe", lambda *args, **kwargs: {"native_terminated": True})
    assert invocations == [], "global and npx must begin without artifact output history"
    # WHEN the real npm orchestration runs each installed-prefix CLI through every sealed row.
    output = tmp_path / "report.json"
    npm_builder.probe(tmp_path, target, "public", output, smoke=True, public_evidence=evidence)
    # THEN both consumers have exact observed profiles and disjoint case/run directories.
    report = npm_builder.read_json(output)
    expected = npm_builder.native_builder().verifier().expected_inspection_result(packet)
    assert {name: row["inspection"] for name, row in report["consumers"].items()} == {
        "global": expected, "npx": expected}, "smoke npx must carry the entire profile beside global evidence"
    assert report["consumers"]["npx"]["probes"] == [], "the old npx conversion probe list must remain empty"
    assert (len(invocations), len({path for path, _source in invocations}),
            sorted({path.parents[2].name for path, _source in invocations})) == (
                60, 60, ["consumer-global", "consumer-npx"]), "each consumer, case and repeated run must receive fresh paths"


@pytest.mark.parametrize("damage,message", [("payload", "payload bytes"),
    ("second-report", "report or selected payload"), ("stale-output", "artifacts are missing or linked")])
def test_npm_consumer_refuses_changed_or_stale_cli_artifacts(tmp_path, monkeypatch, npm_builder, npm_inspection_packet,
                                                           damage, message):
    # GIVEN the genuine complete consumer packet and real CLI, with only artifact I/O disturbed.
    native = inspection_smoke_native(tmp_path, npm_builder, npm_inspection_packet)
    arguments = [sys.executable, "-I", "-c", "from brewdoc.cli import main; raise SystemExit(main())"]
    original = subprocess.run
    calls = []

    def run(command, **options):
        """Alter an observed output or skip only the second fresh invocation."""
        directory = Path(options.get("cwd", tmp_path))
        inspection_call = "--artifact" in command
        if inspection_call:
            calls.append(SimpleNamespace(path=directory, result=None))
        if inspection_call and damage == "stale-output" and len(calls) == 2:
            return subprocess.CompletedProcess(command, calls[0].result.returncode, calls[0].result.stdout, b"")
        result = original(command, **options)
        if inspection_call:
            mutations = {"payload": lambda: (directory / "payload.bin").write_bytes(b"corrupt payload"),
                         "second-report": lambda: (directory / "report.json").write_bytes(b"{}\n"),
                         "stale-output": lambda: None}
            if damage == "payload" or len(calls) == 2:
                mutations[damage]()
            calls[-1].result = result
        return result

    monkeypatch.setattr(subprocess, "run", run)
    assert calls == [], "the no-op child must not inherit any earlier invocation"
    # WHEN the actual npm consumer reaches the shared native CLI probe.
    with pytest.raises(ValueError, match=message):
        npm_builder.consumer_probe(arguments, tmp_path, os.environ.copy(), native, "brewdoc-darwin-arm64")
    # THEN fresh per-run artifact destinations prevent stale output from manufacturing evidence.
    assert len(calls) == {"payload": 1, "second-report": 2, "stale-output": 2}[damage], "consumer must stop at the first changed observation"
