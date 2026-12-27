"""Pack admitted native bundles and verify npm publication identities."""

from __future__ import annotations

import argparse
import base64
import hashlib
from http.client import IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import platform
import re
import shutil
import signal
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = "https://registry.npmjs.org"
# Issue #53 measured registry lag up to 16m24s; 20 minutes adds 3m36s of margin.
REGISTRY_VISIBILITY_TIMEOUT = 20 * 60
REGISTRY_POLL_INTERVAL = 15
# npm install reads the full package list and npx also the short one; the CDN keeps each up to 5 minutes.
PACKAGE_LISTS = ("application/json", "application/vnd.npm.install-v1+json; q=1.0, application/json; q=0.8, */*")
# The full list grows by about 3 KB per version.
PACKAGE_LIST_LIMIT = 5_000_000
POLICY = json.loads((ROOT / ".github/distribution.json").read_text(encoding="utf-8"))
NATIVE, TOOLS = POLICY["targets"], POLICY["npm"]
NODE_VERSION, NPM_VERSION = TOOLS["node"], TOOLS["npm"]
# Most growth measured over the native archive, 987,586 bytes for Alpine ARM64: npm packs less tightly and adds manifests.
PACKAGE_OVERHEAD = 1_100_000
PACKAGES = TOOLS["packages"]
CPUS = {"x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}
TARGETS = {key: {"os": NATIVE[key]["system"].lower(), "cpu": CPUS[NATIVE[key]["machine"]],
                 **({"libc": NATIVE[key]["libc"]} if "libc" in NATIVE[key] else {}), "executable": "binary/brewdoc"}
           for key in PACKAGES}
PUBLISH_CAUSES = {"E400": "bad-request", "E401": "authentication-rejected", "E403": "registry-forbidden",
                  "E404": "registry-not-found", "E409": "version-conflict", "E429": "rate-limit",
                  "E413": "payload-too-large", "E422": "registry-unprocessable",
                  "EOTP": "one-time-password-required", "ENEEDAUTH": "authentication-required",
                  "EPUBLISHCONFLICT": "version-conflict", "EUSAGE": "usage-error",
                  "ECONNRESET": "transport-error", "ETIMEDOUT": "transport-error",
                  "ENOTFOUND": "transport-error", "EAI_AGAIN": "transport-error",
                  "E500": "registry-unavailable", "E502": "registry-unavailable",
                  "E503": "registry-unavailable", "E504": "registry-unavailable"}
# After these failures npm may hold the package, also from an earlier run: only its public bytes decide.
UNCERTAIN_CAUSES = {"transport-error", "registry-unavailable", "version-conflict", "unclassified"}


class UploadUncertain(RuntimeError):
    """npm did not say whether it holds the package."""


def digest(payload: bytes) -> str:
    """Bind bytes to the native and npm inventories."""
    return hashlib.sha256(payload).hexdigest()


def integrity(payload: bytes) -> str:
    """Return npm's SHA-512 subresource integrity string."""
    return "sha512-" + base64.b64encode(hashlib.sha512(payload).digest()).decode("ascii")


def packed_mode(mode: int, executable: bool = False) -> int:
    """Return the POSIX mode that npm writes for a packed file."""
    return (mode | (0o111 if executable else 0) | 0o600) & ~0o022


def write_json(path: Path, value: dict) -> None:
    """Write stable evidence outside the Python distribution directory."""
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict:
    """Require an object at a fixed evidence path."""
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path.name}")
    return value


def verification_scope(record: dict) -> str:
    """Treat missing scope only as the legacy full verification contract."""
    scope = record.get("verification_scope", "full")
    if scope not in {"smoke", "full"}:
        raise ValueError("Invalid npm verification scope")
    return scope


def native_builder():
    """Reuse standalone manifest admission and sealed CLI output checks."""
    spec = importlib.util.spec_from_file_location("npm_native_builder", Path(__file__).with_name("build_standalone.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def release_version() -> str:
    """Use the existing Python metadata as the sole version source."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("npm release requires an X.Y.Z project version")
    return version


def package_metadata(version: str, target: str | None = None) -> dict:
    """Generate exact dependency and platform metadata without lifecycle scripts."""
    if target is not None and target not in PACKAGES:
        raise ValueError(f"Unsupported npm target: {target}")
    metadata = {"name": PACKAGES[target] if target else "brewdoc", "version": version,
                "description": "Fast, deterministic document-to-Markdown conversion for agent systems. Easy to install. No model weights, OCR or external services.",
                "license": "MIT", "repository": {"type": "git", "url": "git+https://github.com/kochetkov-ma/brewdoc.git"},
                "homepage": "https://github.com/kochetkov-ma/brewdoc#readme",
                "publishConfig": {"access": "public", "registry": REGISTRY}}
    if target:
        metadata.update({key: [value] for key, value in TARGETS[target].items() if key != "executable"})
        metadata["files"] = ["binary/", "native-manifest.json", "native-verification.json"]
    else:
        metadata.update({"bin": {"brewdoc": "bin/brewdoc.cjs"}, "files": ["bin/"],
                         "engines": {"node": ">=24.21.0 <27"},
                         "optionalDependencies": {name: version for name in PACKAGES.values()},
                         "brewdocTargets": {key: {**value, "package": PACKAGES[key],
                             **({"minimumLibc": NATIVE[key]["minimum_libc"]} if "libc" in value else {})} for key, value in TARGETS.items()}})
    return metadata


def safe_name(name: str) -> str:
    """Reject ambiguous archive and inventory paths on every target."""
    path = PurePosixPath(name)
    if not name or "\\" in name or path.is_absolute() or any(part in {"", ".", ".."} for part in name.split("/")):
        raise ValueError(f"Unsafe inventory path: {name}")
    if any(":" in part for part in path.parts):
        raise ValueError(f"Unsafe inventory path: {name}")
    return name


def terminal_file(name: str, inventory: dict) -> str:
    """Resolve only admitted relative file links, with a bounded cycle check."""
    visited = set()
    while name in inventory and inventory[name]["kind"] == "symlink":
        if name in visited:
            raise ValueError(f"Native link cycle: {name}")
        visited.add(name)
        target = inventory[name]["target"]
        if "\\" in target or PurePosixPath(target).is_absolute():
            raise ValueError(f"Unsafe native link: {name}")
        name = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
        safe_name(name)
        if not name.startswith("brewdoc/"):
            raise ValueError("Native link leaves bundle")
    if name not in inventory or inventory[name]["kind"] != "file":
        raise ValueError(f"Native link terminal is not an admitted file: {name}")
    return name


def stage_native(native: Path, inventory: dict, output: Path) -> dict:
    """Validate the full native tree before materializing npm-only file aliases."""
    if native.is_symlink() or not native.is_dir() or output.exists():
        raise ValueError("Native input or npm staging directory is invalid")
    actual = {"brewdoc/" + path.relative_to(native).as_posix(): path for path in native.rglob("*")}
    if "brewdoc" in inventory:
        actual["brewdoc"] = native
    if set(actual) != set(inventory):
        raise ValueError("Native inventory differs from source tree")
    if len({name.casefold() for name in inventory}) != len(inventory):
        raise ValueError("Native inventory has case-colliding paths")
    planned = {}
    mappings = {}
    for name, entry in sorted(inventory.items()):
        safe_name(name)
        if name != "brewdoc" and not name.startswith("brewdoc/"):
            raise ValueError("Native inventory path leaves bundle")
        path = actual[name]
        observed = path.lstat()
        kind = entry["kind"]
        if kind == "directory" and stat.S_ISDIR(observed.st_mode):
            continue
        if kind == "symlink" and path.is_symlink() and os.readlink(path) == entry["target"]:
            terminal = terminal_file(name, inventory)
            source = actual[terminal]
            expected = inventory[terminal]
            relative = "binary/" + name.removeprefix("brewdoc/")
            mappings[relative] = {"link": entry["target"], "terminal": terminal,
                                  "sha256": expected["sha256"], "mode": expected["mode"],
                                  "packed_mode": packed_mode(expected["mode"])}
        elif kind == "file" and stat.S_ISREG(observed.st_mode):
            source, expected = path, entry
        else:
            raise ValueError(f"Native inventory kind changed: {name}")
        if source.is_symlink() or not source.resolve().is_relative_to(native.resolve()):
            raise ValueError(f"Native file path escapes: {name}")
        mode = source.stat().st_mode & 0o777
        payload = source.read_bytes()
        if (len(payload), digest(payload), mode) != (expected["bytes"], expected["sha256"], expected["mode"]):
            raise ValueError(f"Native file inventory changed: {name}")
        planned[name.removeprefix("brewdoc/")] = (source, expected)
    output.mkdir()
    for name, (source, expected) in planned.items():
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        destination.chmod(expected["mode"])
    for name, (_, expected) in planned.items():
        path = output / name
        if (path.stat().st_size, digest(path.read_bytes()), path.stat().st_mode & 0o777) != (
                expected["bytes"], expected["sha256"], expected["mode"]):
            raise ValueError(f"npm staging identity changed: {name}")
    return mappings


def isolated_environment(folder: Path) -> dict[str, str]:
    """Keep read/install tools away from private npm configuration and tokens."""
    environment = {key: value for key, value in os.environ.items()
                   if not key.lower().startswith("npm_") and key not in {"NODE_AUTH_TOKEN", "NPM_TOKEN", "NODE_OPTIONS", "PYTHONPATH", "PYTHONHOME"}}
    folder.mkdir(parents=True, exist_ok=True)
    user_config, global_config = folder / "user.npmrc", folder / "global.npmrc"
    user_config.touch()
    global_config.touch()
    environment.update({"HOME": str(folder), "USERPROFILE": str(folder),
                        "NPM_CONFIG_USERCONFIG": str(user_config), "NPM_CONFIG_GLOBALCONFIG": str(global_config),
                        "NPM_CONFIG_CACHE": str(folder / "cache"), "NPM_CONFIG_AUDIT": "false", "NPM_CONFIG_FUND": "false",
                        "NPM_CONFIG_LOGLEVEL": "silent", "NPM_CONFIG_ENGINE_STRICT": "true"})
    return environment


def npm_command(arguments: list[str], npx: bool = False) -> list[str]:
    """Invoke npm through Node, avoiding Windows shell interpolation."""
    node = shutil.which("node")
    if not node:
        raise ValueError("Pinned Node is unavailable")
    executable = Path(node).resolve()
    candidates = [executable.parent / "node_modules/npm/bin/npm-cli.js",
                  executable.parent.parent / "lib/node_modules/npm/bin/npm-cli.js"]
    npm = next((path for path in candidates if path.is_file()), None)
    if npm is None:
        command = shutil.which("npm")
        npm = Path(command).resolve() if command and not command.endswith(".cmd") else None
    if npm is None:
        raise ValueError("Pinned npm CLI is unavailable")
    if npx:
        npm = npm.with_name("npx-cli.js")
    return [str(executable), str(npm), *arguments]


def publish_error(payload: bytes) -> dict | None:
    """Admit one bounded npm error object without exposing its contents."""
    if len(payload) > 64 * 1024:
        return None

    def unique_object(pairs):
        """Reject conflicting JSON keys before classification."""
        if len({name for name, _ in pairs}) != len(pairs):
            raise ValueError("Duplicate npm error field")
        return dict(pairs)

    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, UnicodeError, RecursionError):
        return None
    error = value.get("error") if isinstance(value, dict) else None
    if (not isinstance(error, dict) or not isinstance(error.get("code"), str)
            or any(not isinstance(error.get(field, ""), str) for field in ("summary", "detail"))):
        return None
    return error


def publish_failure(payload: bytes) -> tuple[str, str]:
    """Return finite diagnostics without exposing authenticated npm output."""
    unknown = ("UNKNOWN", "unclassified")
    error = publish_error(payload)
    if error is None:
        return unknown
    code = error["code"] if error["code"] in PUBLISH_CAUSES else "UNKNOWN"
    cause = PUBLISH_CAUSES.get(code, "unclassified")
    fields = ("summary",) if code == "E403" else ("summary", "detail")
    message = " ".join(error.get(field, "") for field in fields).lower()
    matches = {label for label, phrases in (
        ("provenance-error", ("provenance generation", "generate provenance", "invalid provenance", "provenance statement")),
        ("one-time-password-required", ("one-time password", "two-factor authentication")),
        ("version-conflict", ("cannot publish over", "previously published versions")),
    ) if any(phrase in message for phrase in phrases)}
    if code == "E403":
        matches.update(label for label, phrases in (
            ("package-name-refused", ("package name too similar", "package name is reserved")),
            ("email-verification-required", ("verify your email", "email address must be verified")),
            ("publish-permission-refused", ("do not have permission to publish", "not authorized to publish",
                                          "you may not perform that action with these credentials")),
            ("security-policy-refused", ("blocked by security policy", "blocked by a security policy")),
            ("ip-restriction-mentioned", ("not allowed from your ip address", "ip address is not allowed")),
        ) if any(phrase in message for phrase in phrases))
    if len(matches) > 1:
        return unknown
    return code, next(iter(matches)) if matches else cause


def store_publication_diagnostic(payload: bytes, record: dict | None, environment: dict) -> None:
    """Keep a bounded error summary only as context-bound public-key ciphertext."""
    output = environment.get("BREWDOC_NPM_DIAGNOSTIC_DIR")
    if not output or not isinstance(record, dict):
        return
    try:
        error = publish_error(payload)
        metadata = record["metadata"]
        package = metadata["name"]
        if (error is None or package not in {*PACKAGES.values(), "brewdoc"}
                or not error.get("summary") or len(error["summary"].encode("utf-8")) > 4096):
            return
        run_id, attempt = environment.get("GITHUB_RUN_ID", ""), environment.get("GITHUB_RUN_ATTEMPT", "")
        if (not isinstance(run_id, str) or not run_id.isdecimal() or int(run_id) <= 0
                or not isinstance(attempt, str) or not attempt.isdecimal() or int(attempt) <= 0):
            return
        code, cause = publish_failure(payload)
        context = {"schema": 1, "package": package, "version": metadata["version"],
                   "tarball_sha256": record["sha256"], "source_sha": record["source_sha"],
                   "controller_sha": environment.get("GITHUB_SHA", ""), "run_id": int(run_id),
                   "run_attempt": int(attempt), "code": code, "cause": cause, "summary": error["summary"]}
        plaintext = json.dumps(context, ensure_ascii=False).encode("utf-8")
        node = shutil.which("node")
        if not node or len(plaintext) > 8192:
            return
        clean = {key: environment[key] for key in ("PATH", "SystemRoot", "SYSTEMROOT") if key in environment}
        result = subprocess.run([node, str(ROOT / ".github/workflows/npm_diagnostic.cjs")],
                                input=plaintext, capture_output=True, timeout=10, env=clean)
        if result.returncode or len(result.stdout) > 16 * 1024:
            return
        envelope = json.loads(result.stdout)
        fields = {"schema", "algorithm", "key_sha256", "encrypted_key", "iv", "tag", "ciphertext"}
        if (not isinstance(envelope, dict) or set(envelope) != fields or type(envelope["schema"]) is not int
                or envelope["schema"] != 1 or envelope["algorithm"] != "RSA-OAEP-SHA256+A256GCM"
                or envelope["key_sha256"] != digest((ROOT / ".github/npm-diagnostic-public.pem").read_bytes())):
            return
        lengths = {"encrypted_key": 384, "iv": 12, "tag": 16, "ciphertext": len(plaintext)}
        if any(len(base64.b64decode(envelope[name], validate=True)) != size for name, size in lengths.items()):
            return
        directory = Path(output)
        if directory.is_symlink():
            return
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / f"{package}.json").open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(envelope, sort_keys=True) + "\n")
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError, subprocess.SubprocessError):
        return


def run_npm(arguments: list[str], cwd: Path, environment: dict, timeout: int = 180,
            npx: bool = False, publication: dict | None = None) -> subprocess.CompletedProcess:
    """Bound npm tool calls and keep failure output separate from receipt stdout."""
    result = subprocess.run(npm_command(arguments, npx), cwd=cwd, env=environment, capture_output=True, timeout=timeout)
    if result.returncode:
        if arguments[0] == "publish":
            code, cause = publish_failure(result.stdout)
            store_publication_diagnostic(result.stdout, publication, environment)
            failure = UploadUncertain if cause in UNCERTAIN_CAUSES else RuntimeError
            raise failure(f"npm publish failed ({result.returncode}); code={code}; cause={cause}; authenticated output was suppressed")
        raise RuntimeError(f"npm command failed ({result.returncode}): {arguments[0]}\n"
                           + (result.stdout + result.stderr).decode("utf-8", errors="replace"))
    return result


def check_tools(environment: dict, cwd: Path, node_version: str = NODE_VERSION) -> None:
    """Require the exact reviewed Node and npm tool versions."""
    node = subprocess.run([shutil.which("node"), "--version"], env=environment, capture_output=True, check=True)
    npm = run_npm(["--version"], cwd, environment)
    if (node.stdout.strip(), npm.stdout.strip()) != (f"v{node_version}".encode(), NPM_VERSION.encode()):
        raise ValueError(f"npm tooling must be Node {node_version} and npm {NPM_VERSION}")


def file_inventory(folder: Path) -> dict:
    """Record every package file before packing, including native licenses."""
    bins = set(read_json(folder / "package.json").get("bin", {}).values())
    return {path.relative_to(folder).as_posix(): {"bytes": path.stat().st_size,
            "sha256": digest(path.read_bytes()), "mode": packed_mode(path.stat().st_mode & 0o777, path.relative_to(folder).as_posix() in bins)}
            for path in sorted(folder.rglob("*")) if path.is_file()}


def verify_tarball(path: Path, record: dict, *, inspection: dict | None = None) -> None:
    """Check the actual npm archive's complete file list, bytes and modes."""
    payload = path.read_bytes()
    if (len(payload), digest(payload), integrity(payload)) != (record["bytes"], record["sha256"], record["integrity"]):
        raise ValueError(f"npm tarball identity changed: {path.name}")
    observed = {}
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        for member in members:
            safe_name(member.name)
            if not member.name.startswith("package/") or not member.isfile():
                raise ValueError("npm archive contains an unsupported member")
            name = member.name.removeprefix("package/")
            if name in observed:
                raise ValueError("npm archive contains duplicate paths")
            body = archive.extractfile(member).read()
            observed[name] = {"bytes": len(body), "sha256": digest(body), "mode": member.mode & 0o777}
        metadata = json.loads(archive.extractfile("package/package.json").read())
        if "target" in record:
            native = json.loads(archive.extractfile("package/native-manifest.json").read())
            verified = json.loads(archive.extractfile("package/native-verification.json").read())
            helper = native_builder()
            helper.verifier().admit_inspection(native, version=record["version"], source_sha=record["source_sha"],
                                               inspection=inspection)
            helper.validate_manifest(native)
            helper.validate_verification(native, verified)
            if len({verification_scope(value) for value in (native, verified, record)}) != 1:
                raise ValueError("npm native verification scope differs")
            if (native["target"], native["version"], native["source_sha"], native["archive"]) != (
                    record["target"], record["version"], record["source_sha"], record["native_archive"]):
                raise ValueError("npm package native source binding differs")
            binary_files, mappings = {}, {}
            for name, entry in native["inventory"].items():
                if entry["kind"] == "directory":
                    continue
                terminal = terminal_file(name, native["inventory"]) if entry["kind"] == "symlink" else name
                identity = native["inventory"][terminal]
                destination = "binary/" + name.removeprefix("brewdoc/")
                binary_files[destination] = {"bytes": identity["bytes"], "sha256": identity["sha256"],
                                             "mode": packed_mode(identity["mode"])}
                if entry["kind"] == "symlink":
                    mappings[destination] = {"link": entry["target"], "terminal": terminal,
                                             "sha256": identity["sha256"], "mode": identity["mode"],
                                             "packed_mode": packed_mode(identity["mode"])}
            if ({name: value for name, value in observed.items() if name.startswith("binary/")} != binary_files
                    or record["links"] != mappings):
                raise ValueError("npm native files or materialized link identities differ")
    if observed != record["files"] or metadata != record["metadata"]:
        raise ValueError("npm archive contents, modes or metadata changed")


def pack_directory(folder: Path, output: Path, extra: dict) -> dict:
    """Pack an allowlisted staging tree and independently reopen the resulting bytes."""
    with tempfile.TemporaryDirectory(prefix="brewdoc-npm-config-") as temporary:
        environment = isolated_environment(Path(temporary))
        check_tools(environment, folder)
        result = run_npm(["pack", "--ignore-scripts", "--json", "--pack-destination", str(output)], folder, environment)
    packed = json.loads(result.stdout)
    name = read_json(folder / "package.json")["name"]
    if not isinstance(packed, dict) or set(packed) != {name}:
        raise ValueError("npm pack did not return exactly one archive")
    filename = packed[name]["filename"]
    if Path(filename).name != filename:
        raise ValueError("npm pack returned an unsafe filename")
    path = output / filename
    payload = path.read_bytes()
    record = {**extra, "filename": filename, "bytes": len(payload), "sha256": digest(payload),
              "integrity": integrity(payload), "metadata": read_json(folder / "package.json"),
              "files": file_inventory(folder)}
    if packed[name]["integrity"] != record["integrity"]:
        raise ValueError("npm pack integrity differs from archive bytes")
    verify_tarball(path, record)
    return record


def write_package(folder: Path, metadata: dict) -> None:
    """Generate public package files from existing repository license and guidance."""
    folder.mkdir(parents=True)
    write_json(folder / "package.json", metadata)
    shutil.copyfile(ROOT / "LICENSE", folder / "LICENSE")
    shutil.copyfile(ROOT / "README.md", folder / "README.md")


def pack_native(native_dir: Path, output: Path) -> None:
    """Pack one already verified native target without changing its archive."""
    manifest = native_builder().admit_manifest(native_dir / "manifest.json")
    verification = read_json(native_dir / "verification.json")
    target, version = manifest["target"], manifest["version"]
    if target not in PACKAGES or version != release_version() or manifest["schema"] != 1:
        raise ValueError("Native manifest target, version or schema differs")
    archive = manifest["archive"]
    output.mkdir(parents=True, exist_ok=False)
    # Pack the files of the archive itself: the Alpine build leaves no folder on the runner.
    with tempfile.TemporaryDirectory(prefix="brewdoc-npm-stage-") as temporary:
        folder = Path(temporary) / "package"
        write_package(folder, package_metadata(version, target))
        native_builder().extract_archive(native_dir / archive["filename"], Path(temporary) / "bundle", manifest["inventory"])
        mappings = stage_native(Path(temporary) / "bundle/brewdoc", manifest["inventory"], folder / "binary")
        write_json(folder / "native-manifest.json", manifest)
        write_json(folder / "native-verification.json", verification)
        record = pack_directory(folder, output, {"target": target, "version": version, "source_sha": manifest["source_sha"],
                                "native_archive": archive, "links": mappings,
                                "verification_scope": verification_scope(manifest)})
    native_builder().verifier().check_size(record["filename"], record["bytes"], archive["bytes"] + PACKAGE_OVERHEAD)
    write_json(output / "platform-record.json", record)


def aggregate(input_dir: Path, output: Path) -> None:
    """Admit the complete platform set before creating the main CLI package."""
    paths = sorted(input_dir.rglob("platform-record.json"))
    records = {read_json(path)["target"]: (path, read_json(path)) for path in paths}
    if len(paths) != len(PACKAGES) or set(records) != set(PACKAGES):
        raise ValueError("npm aggregation requires exactly one record of each platform")
    version = release_version()
    identities = {(record["version"], record["source_sha"]) for _, record in records.values()}
    if len(identities) != 1 or next(iter(identities))[0] != version:
        raise ValueError("npm target versions or sources differ")
    scopes = {verification_scope(record) for _, record in records.values()}
    if len(scopes) != 1:
        raise ValueError("npm target verification scopes differ")
    scope = scopes.pop()
    output.mkdir(parents=True, exist_ok=False)
    packages = []
    for target in PACKAGES:
        path, record = records[target]
        if record["metadata"] != package_metadata(version, target):
            raise ValueError("Platform package metadata differs")
        source = path.parent / safe_name(record["filename"])
        verify_tarball(source, record)
        shutil.copyfile(source, output / source.name)
        packages.append(record)
    with tempfile.TemporaryDirectory(prefix="brewdoc-npm-main-") as temporary:
        folder = Path(temporary) / "package"
        write_package(folder, package_metadata(version))
        (folder / "bin").mkdir()
        shutil.copyfile(ROOT / "npm/bin/brewdoc.cjs", folder / "bin/brewdoc.cjs")
        (folder / "bin/brewdoc.cjs").chmod(0o755)
        packages.append(pack_directory(folder, output, {"version": version, "source_sha": packages[0]["source_sha"],
                                                       "verification_scope": scope}))
    write_json(output / "npm-manifest.json", {"schema": 1, "version": version, "source_sha": packages[0]["source_sha"],
               "node": NODE_VERSION, "npm": NPM_VERSION, "packages": packages, "verification_scope": scope})


def verify_release(input_dir: Path) -> dict:
    """Admit exactly one archive per platform and the main package, with one version and source identity."""
    manifest = read_json(input_dir / "npm-manifest.json")
    version = manifest["version"]
    expected_names = [*PACKAGES.values(), "brewdoc"]
    records = manifest["packages"]
    if (manifest["schema"], manifest["node"], manifest["npm"], version) != (1, NODE_VERSION, NPM_VERSION, release_version()):
        raise ValueError("npm release metadata differs from the reviewed source")
    if [record["metadata"]["name"] for record in records] != expected_names:
        raise ValueError("npm publication order or package set differs")
    for record in records:
        if verification_scope(record) != verification_scope(manifest):
            raise ValueError("npm release verification scopes differ")
        target = record.get("target")
        if record["metadata"] != package_metadata(version, target) or (record["version"], record["source_sha"]) != (version, manifest["source_sha"]):
            raise ValueError("npm package source, version or metadata differs")
        verify_tarball(input_dir / safe_name(record["filename"]), record)
    if {path.name for path in input_dir.glob("*.tgz")} != {record["filename"] for record in records}:
        raise ValueError("npm release has missing or extra tarballs")
    return manifest


def registry_read(url: str | urllib.request.Request, timeout: float, limit: int | None = None) -> bytes | None:
    """Read one registry response; None means a 404, which the CDN may cache after publish."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = response.read(limit)
            # Python reports a lost connection by itself only for a read without a limit.
            if limit is not None and len(body) < limit and response.length:
                raise IncompleteRead(body, response.length)
            return body
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def public_record(record: dict, *, deadline: float | None = None) -> bool:
    """Accept a version only with exact metadata and bytes; a wait (deadline) also needs all that npm users read."""
    metadata = record["metadata"]
    url = f"{REGISTRY}/{metadata['name']}/{metadata['version']}"
    timeout = 30 if deadline is None else min(30, deadline - time.monotonic())
    if timeout <= 0 or (body := registry_read(url, timeout)) is None:
        return False
    public = json.loads(body)
    preserved = {"name", "version", "description", "license", "repository", "homepage", "bin", "engines",
                 "optionalDependencies", "os", "cpu", "libc"}
    if any(public.get(key) != metadata[key] for key in preserved & metadata.keys()):
        raise ValueError("Existing npm version metadata differs")
    location = urllib.parse.urlparse(public["dist"]["tarball"])
    if location.scheme != "https" or location.hostname != "registry.npmjs.org" or location.username or location.password:
        raise ValueError("Existing npm tarball URL is outside the public registry")
    if public["dist"]["integrity"] != record["integrity"]:
        raise ValueError("Existing npm version integrity differs")
    for accept in () if deadline is None else PACKAGE_LISTS:
        timeout = min(30, deadline - time.monotonic())
        listing = urllib.request.Request(f"{REGISTRY}/{metadata['name']}", headers={"Accept": accept})
        if timeout <= 0 or (body := registry_read(listing, timeout, PACKAGE_LIST_LIMIT)) is None:
            return False
        if (listed := json.loads(body)["versions"].get(metadata["version"])) is None:
            return False
        if listed["dist"]["integrity"] != record["integrity"]:
            raise ValueError("Existing npm version integrity differs")
    # The CDN caches a 404 for 5 minutes per URL: read the URL of npm users last, so that this check cannot cause one.
    unique = location._replace(query="check=" + uuid.uuid4().hex)
    for address in (unique,) if deadline is None else (unique, location):
        timeout = 60 if deadline is None else min(60, deadline - time.monotonic())
        if timeout <= 0 or (payload := registry_read(address.geturl(), timeout, record["bytes"] + 1)) is None:
            return False
        if (len(payload), digest(payload), integrity(payload), public["dist"]["integrity"]) != (
                record["bytes"], record["sha256"], record["integrity"], record["integrity"]):
            raise ValueError("Existing npm version integrity differs")
    return True


def wait_public_record(record: dict) -> str | None:
    """Return None once the exact package is public, else its name and the last registry error at the deadline."""
    deadline = time.monotonic() + REGISTRY_VISIBILITY_TIMEOUT
    missing = record["metadata"]["name"]
    while time.monotonic() < deadline:
        admitted = False
        try:
            admitted = public_record(record, deadline=deadline)
        except (urllib.error.URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code != 429 and error.code < 500:
                raise
            missing = f"{record['metadata']['name']} (last registry error: {error!r})"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return missing
        if admitted:
            return None
        time.sleep(min(REGISTRY_POLL_INTERVAL, remaining))
    return missing


def unclaimed(name: str) -> bool:
    """Tell whether npm knows no package of this name; the own query keeps the 404 out of the CDN."""
    return registry_read(f"{REGISTRY}/{name}?check={uuid.uuid4().hex}", 30, PACKAGE_LIST_LIMIT) is None


def send(input_dir: Path, record: dict) -> Exception | None:
    """Upload one package; return the error if npm may hold it anyway."""
    try:
        run_npm(["publish", str((input_dir / record["filename"]).resolve()), "--ignore-scripts", "--access", "public", "--provenance", "--json"],
                input_dir, os.environ.copy(), publication=record)
    except (UploadUncertain, subprocess.TimeoutExpired) as error:
        return error
    return None


def publish(input_dir: Path, output: Path | None = None) -> dict:
    """Publish known platform packages, then new names, then the main package; return the names that npm refused to create."""
    manifest = verify_release(input_dir)
    with tempfile.TemporaryDirectory(prefix="brewdoc-npm-version-") as temporary:
        check_tools(isolated_environment(Path(temporary)), input_dir)
    # Every existing version is compared first, so a conflict stops the release before any upload.
    missing = [record for record in manifest["packages"] if not public_record(record)]
    *platforms, main = manifest["packages"]
    new = [record for record in platforms if record in missing and unclaimed(record["metadata"]["name"])]
    refused = {}
    for group in ([record for record in platforms if record not in new], new, [main]):
        sent, doubt, seen = [], None, {}
        try:
            for record in group:
                if record in missing:
                    try:
                        doubt = send(input_dir, record) or doubt
                    except RuntimeError as error:
                        if record not in new:
                            raise
                        refused[record["metadata"]["name"]] = str(error)
                        continue
                    sent.append(record)
        finally:
            # Also after a refused upload: a rerun must not publish over a version that npm still processes.
            # Packages that were public before count too: npm users may still get a cached 404 for them.
            seen = {record["metadata"]["name"]: wait_public_record(record) for record in group if record in sent or record not in missing}
        absent = {name: unseen for name, unseen in seen.items() if unseen}
        if absent and group is not new:
            raise ValueError("Published npm version is absent from the registry: " + ", ".join(absent.values())) from doubt
        refused.update({name: f"npm does not show {unseen}" for name, unseen in absent.items()})
        # A name that exists after a refusal belongs to somebody: the main package must not lead users to it.
        if taken := [name for name in refused if group is new and not unclaimed(name)]:
            raise ValueError("npm refused these packages although their names exist: " + ", ".join(
                f"{name} ({refused[name]})" for name in taken)) from doubt
    if output is not None:
        write_json(output, {"schema": 1, "version": manifest["version"], "missing": refused})
    return refused


def registry_evidence(manifest: dict, missing: list[str]) -> dict:
    """Bind the public packages of one release and name those that npm does not have."""
    platforms = {record["metadata"]["name"] for record in manifest["packages"][:-1]}
    if not isinstance(missing, list) or missing != sorted(set(missing)) or not set(missing) < platforms:
        raise ValueError("npm evidence names wrong missing packages")
    return {"schema": 1, "verdict": "PASS", "version": manifest["version"], "source_sha": manifest["source_sha"],
            "verification_scope": verification_scope(manifest), "missing": missing,
            "packages": {record["metadata"]["name"]: record["integrity"] for record in manifest["packages"]
                         if record["metadata"]["name"] not in missing}}


def check_public(input_dir: Path, output: Path | None = None, published: Path | None = None) -> None:
    """Require the public version and tarball of every package that npm did not refuse to create."""
    manifest = verify_release(input_dir)
    evidence = registry_evidence(manifest, sorted(read_json(published)["missing"]) if published else [])
    for record in manifest["packages"]:
        if record["metadata"]["name"] in evidence["packages"] and (unseen := wait_public_record(record)):
            raise ValueError(f"Public npm version is missing: {unseen}")
    if output is not None:
        write_json(output, evidence)


def local_registry(input_dir: Path, manifest: dict) -> ThreadingHTTPServer:
    """Serve only the admitted packages for real offline npm resolution."""
    records = {record["metadata"]["name"]: record for record in manifest["packages"]}

    class Handler(BaseHTTPRequestHandler):
        """Provide package metadata and exact tarball bytes without install hooks."""

        def log_message(self, _format, *arguments):
            """Keep npm test transport away from production receipt streams."""

        def do_GET(self):
            """Return only a selected metadata or tarball endpoint."""
            parts = urllib.parse.urlparse(self.path).path.strip("/").split("/")
            record = records.get(parts[0])
            if record is None:
                self.send_error(404)
                return
            if len(parts) == 3 and parts[1:] == ["-", record["filename"]]:
                payload = (input_dir / record["filename"]).read_bytes()
            elif len(parts) == 1 or parts[1:] == [manifest["version"]]:
                url = f"http://127.0.0.1:{self.server.server_port}/{parts[0]}/-/{record['filename']}"
                metadata = {**record["metadata"], "dist": {"tarball": url, "integrity": record["integrity"]}}
                value = metadata if len(parts) == 2 else {"name": parts[0],
                        "versions": {manifest["version"]: metadata}, "dist-tags": {"latest": manifest["version"]}}
                payload = json.dumps(value).encode("utf-8")
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream" if len(parts) == 3 else "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)


def installed_identity(folder: Path, record: dict, dependencies: bool = False) -> None:
    """Check the installed package's complete admitted file bytes."""
    observed = {path.relative_to(folder).as_posix() for path in folder.rglob("*")
                if path.is_file() and not (dependencies and "node_modules" in path.relative_to(folder).parts)}
    if observed != set(record["files"]):
        raise ValueError("Installed npm package file inventory differs")
    for name, expected in record["files"].items():
        path = folder / name
        if path.is_symlink() or (path.stat().st_size, digest(path.read_bytes())) != (expected["bytes"], expected["sha256"]):
            raise ValueError("Installed npm package bytes differ")


def cli_result(arguments: list[str], suffix: list[str], work: Path, environment: dict,
               timeout: int = 90) -> subprocess.CompletedProcess:
    """Run npm's installed command and keep its exact output bytes."""
    return subprocess.run([*arguments, *suffix], cwd=work, env=environment, capture_output=True, timeout=timeout)


def consumer_probe(arguments: list[str], work: Path, environment: dict, native: dict,
                   selected_package: str) -> dict:
    """Check installed CLI outputs against the same sealed native oracle."""
    helper = native_builder()
    check = cli_result(arguments, ["--self-check"], work, environment, 45)
    if (check.returncode, check.stdout, check.stderr) != (0, ("self-check: ok (39 checks)" + os.linesep).encode("ascii"), b""):
        raise ValueError(f"npm consumer self-check changed (exit {check.returncode}; "
                         f"stdout={check.stdout[:512]!r}; stderr={check.stderr[:512]!r})")
    packet = helper.verifier().admit_inspection(native, version=native["version"], source_sha=native["source_sha"])
    inspection = {"inspection": helper.probe_inspection_cli(arguments, work, environment, packet)} if packet is not None else {}
    if verification_scope(native) == "smoke":
        if native["oracle"] != [] or len(native["probes"]) != 2 or {row["probe"] for row in native["probes"]} != {"epub2", "formula"}:
            raise ValueError("npm smoke requires exactly the synthetic native probes")
        row = next(row for row in native["probes"] if row["probe"] == "epub2")
        payload = base64.b64decode(row["bytes_base64"], validate=True)
        if digest(payload) != row["source_sha256"]:
            raise ValueError("npm synthetic EPUB source identity changed")
        copied = work / "Unicode caf\u00e9" / row["path"]
        copied.parent.mkdir(exist_ok=True)
        copied.write_bytes(payload)
        helper.check_output(cli_result(arguments, [str(copied)], work, environment), row)
        return {"self_check": 39, "selected_package": selected_package, "fixtures": [],
                "probes": [{"probe": "epub2", "path": row["path"], "markdown_sha256": row["markdown_sha256"]}], **inspection}
    help_result = cli_result(arguments, ["--help"], work, environment, 45)
    if help_result.returncode != 0 or help_result.stderr or not help_result.stdout.startswith(b"usage: brewdoc"):
        raise ValueError("npm consumer help changed")
    fixtures = []
    for row in native["oracle"]:
        source = ROOT / row["path"]
        if digest(source.read_bytes()) != row["source_sha256"]:
            raise ValueError("npm consumer fixture identity changed")
        copied = work / source.name
        shutil.copyfile(source, copied)
        result = cli_result(arguments, [str(copied)], work, environment)
        helper.check_output(result, row)
        fixtures.append({"path": row["path"], "markdown_sha256": row["markdown_sha256"]})
    malformed, destination = work / "malformed.epub", work / "atomic refusal.md"
    malformed.write_bytes(b"not an EPUB ZIP")
    destination.write_bytes(b"preserve existing output\n")
    result = cli_result(arguments, [str(malformed), "--out", str(destination)], work, environment, 45)
    receipt = json.loads(result.stdout)
    if (result.returncode, receipt["file_ok"], receipt["units"], destination.read_bytes(), result.stderr) != (
            1, False, 0, b"preserve existing output\n", b""):
        raise ValueError("npm consumer changed atomic malformed refusal")
    return {"self_check": 39, "selected_package": selected_package, "fixtures": fixtures,
            "atomic_refusal": True, "help_sha256": digest(help_result.stdout), **inspection}


def process_snapshot() -> dict:
    """Read process identities without persisting unrelated process commands."""
    result = subprocess.run([shutil.which("ps"), "-axo", "pid=,ppid=,lstart=,command="],
                            capture_output=True, check=True, timeout=5)
    rows = {}
    for line in result.stdout.decode("utf-8", errors="replace").splitlines():
        fields = line.split(maxsplit=7)
        if len(fields) == 8:
            rows[int(fields[0])] = {"parent": int(fields[1]), "start": " ".join(fields[2:7]), "command": fields[7]}
    return rows


def cancellation_probe(launcher: Path, work: Path, environment: dict) -> dict:
    """Observe owned native and separate-session JS children before cancellation."""
    arguments = [npm_command([])[0], str(launcher), "--url", "https://example.org/", "--timeout", "30", "--render-js"]
    child = subprocess.Popen(arguments, cwd=work, env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    observed = {}
    try:
        deadline = time.monotonic() + 35
        ready = False
        while child.poll() is None and time.monotonic() < deadline:
            rows = process_snapshot()
            owned = {child.pid}
            previous = set()
            while owned != previous:
                previous = owned.copy()
                owned.update(pid for pid, row in rows.items() if row["parent"] in owned)
            observed.update({pid: rows[pid] for pid in owned - {child.pid} if pid in rows})
            if any("--brewdoc-internal js " in row["command"] for row in observed.values()):
                ready = True
                break
            time.sleep(0.02)
        if not ready:
            raise ValueError("npm native/JS child was not observed before cancellation")
        child.send_signal(signal.SIGTERM)
        child.communicate(timeout=10)
        deadline = time.monotonic() + 5
        surviving = observed
        while surviving and time.monotonic() < deadline:
            rows = process_snapshot()
            surviving = {pid: row for pid, row in observed.items() if pid in rows
                         and (rows[pid]["start"], rows[pid]["command"]) == (row["start"], row["command"])}
            if surviving:
                time.sleep(0.02)
        if surviving:
            raise ValueError("Owned native or separate-session JS child survived npm cancellation")
        if child.returncode != -signal.SIGTERM:
            raise ValueError("npm launcher did not preserve SIGTERM status")
        return {"native_observed": True, "native_terminated": True,
                "javascript": "observed-and-terminated",
                "dns_observed": any("--brewdoc-internal dns " in row["command"] for row in observed.values()),
                "owned_processes": len(observed)}
    finally:
        if child.poll() is None:
            child.terminate()
            child.communicate(timeout=10)
        rows = process_snapshot()
        for pid, row in observed.items():
            if pid in rows and (rows[pid]["start"], rows[pid]["command"]) == (row["start"], row["command"]):
                os.kill(pid, signal.SIGKILL)


def probe(input_dir: Path, target: str, mode: str, output: Path, smoke: bool = False,
          public_evidence: Path | None = None, node_version: str = NODE_VERSION) -> None:
    """Prove npm global/local and actual npx consumers outside the checkout."""
    if target not in PACKAGES:
        raise ValueError(f"Unsupported npm target: {target}")
    manifest = verify_release(input_dir)
    scope = "smoke" if smoke else "full"
    if verification_scope(manifest) != scope:
        raise ValueError("npm consumer verification scope differs")
    selected = next(record for record in manifest["packages"] if record.get("target") == target)
    system, machine = platform.system(), platform.machine().lower()
    if (system, machine) != (NATIVE[target]["system"], NATIVE[target]["machine"]):
        raise ValueError("npm consumer must run on its matching native target")
    if mode == "public":
        if smoke:
            evidence = {} if public_evidence is None else read_json(public_evidence)
            if evidence != registry_evidence(manifest, evidence.get("missing", [])):
                raise ValueError("npm smoke lacks matching central public byte evidence")
            if selected["metadata"]["name"] in evidence["missing"]:
                warn(f"npm has no {selected['metadata']['name']} {manifest['version']}, so there is nothing to check on {target}")
                return
            for record in (selected, manifest["packages"][-1]):
                # npm skips a platform package without an error while the CDN near this host still answers 404.
                if unseen := wait_public_record(record):
                    raise ValueError(f"Public npm target pair is missing: {unseen}")
        else:
            check_public(input_dir)
    server = local_registry(input_dir, manifest) if mode == "local" else None
    thread = threading.Thread(target=server.serve_forever, daemon=True) if server else None
    if thread:
        thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix="brewdoc npm consumer Unicode-é ") as temporary:
            work = Path(temporary).resolve()
            environment = isolated_environment(work / "config")
            check_tools(environment, work, node_version)
            environment["NPM_CONFIG_REGISTRY"] = f"http://127.0.0.1:{server.server_port}" if server else REGISTRY
            node = npm_command([])[0]
            environment["PATH"] = str(Path(node).parent)
            # Not the target of a link: BusyBox takes its command from the name sh.
            environment["NPM_CONFIG_SCRIPT_SHELL"] = shutil.which("sh")
            package = f"brewdoc@{manifest['version']}"
            global_prefix, local_prefix = work / "global", work / "local"
            run_npm(["install", "--global", "--prefix", str(global_prefix), "--ignore-scripts", package], work, environment)
            if not smoke:
                local_prefix.mkdir()
                write_json(local_prefix / "package.json", {"name": "brewdoc-consumer-proof", "version": "1.0.0", "private": True})
                run_npm(["install", "--prefix", str(local_prefix), "--ignore-scripts", "--save-exact", package], work, environment)
            npx_check = run_npm(["--yes", f"--package={package}", "brewdoc", "--self-check"], work, environment, npx=True)
            if smoke and (npx_check.stdout, npx_check.stderr) != (("self-check: ok (39 checks)" + os.linesep).encode("ascii"), b""):
                raise ValueError("npx smoke self-check changed")
            npx_packages = list((work / "config/cache/_npx").glob("*/node_modules/brewdoc"))
            if len(npx_packages) != 1:
                raise ValueError("npx did not install exactly one isolated main package")
            packages = {"global": global_prefix / "lib/node_modules/brewdoc"}
            if not smoke:
                packages["local"] = local_prefix / "node_modules/brewdoc"
            packages["npx"] = npx_packages[0]
            consumers = {}
            helper = native_builder()
            for name, folder in packages.items():
                installed_identity(folder, manifest["packages"][-1], dependencies=True)
                resolution = subprocess.run([node, "-e", "process.stdout.write(require.resolve(process.argv[1],{paths:[process.argv[2]]}))",
                         selected["metadata"]["name"] + "/package.json", str(folder)], env=environment, capture_output=True, timeout=10, check=True)
                platform_package = Path(resolution.stdout.decode("utf-8")).parent
                if not platform_package.resolve().is_relative_to(work):
                    raise ValueError("npm resolved a native package outside the isolated installation")
                installed_identity(platform_package, selected)
                native = read_json(platform_package / "native-manifest.json")
                if (native["source_sha"], native["version"], native["target"], native["archive"]) != (
                        manifest["source_sha"], manifest["version"], target, selected["native_archive"]):
                    raise ValueError("Installed npm native source identity differs")
                if verification_scope(native) != scope:
                    raise ValueError("Installed npm verification scope differs")
                packet = helper.verifier().admit_inspection(native, version=manifest["version"],
                                                           source_sha=manifest["source_sha"])
                consumer_work = work / ("consumer-" + name)
                consumer_work.mkdir()
                bin_paths = {"global": global_prefix / "bin/brewdoc",
                             "local": local_prefix / "node_modules/.bin/brewdoc"}
                arguments = [str(bin_paths[name])] if name != "npx" else []
                if name == "npx":
                    arguments = npm_command(["--yes", f"--package={package}", "brewdoc"], npx=True)
                if smoke and name == "npx":
                    consumers[name] = {"self_check": 39, "selected_package": selected["metadata"]["name"], "fixtures": [], "probes": []}
                    if packet is not None:
                        consumers[name]["inspection"] = helper.probe_inspection_cli(arguments, consumer_work, environment, packet)
                else:
                    consumers[name] = consumer_probe(arguments, consumer_work, environment, native, selected["metadata"]["name"])
            cancellation = cancellation_probe(packages["global" if smoke else "local"] / "bin/brewdoc.cjs", work, environment)
            signatures = None
            if mode == "public":
                audit_prefix = packages["npx"].parents[1] if smoke else local_prefix
                verified = run_npm(["audit", "signatures"], audit_prefix, environment)
                report = verified.stdout.decode("utf-8")
                if not re.search(r"2 packages? (?:have |has )?verified registry signatures", report) or not re.search(r"2 packages? (?:have |has )?verified attestations", report):
                    raise ValueError("npm registry signatures or provenance attestations are incomplete")
                signatures = {"verified_packages": 2, "verified_attestations": 2, "stdout_sha256": digest(verified.stdout)}
            write_json(output, {"schema": 1, "verdict": "PASS", "mode": mode, "target": target,
                       "verification_scope": scope,
                       "version": manifest["version"], "source_sha": manifest["source_sha"],
                       "node": node_version, "npm": NPM_VERSION,
                       "packages": {record["metadata"]["name"]: record["integrity"] for record in manifest["packages"]},
                       "consumers": consumers, "signatures": signatures, "cancellation": cancellation})
    finally:
        if server:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


def warn(message: str) -> None:
    """Show one line on the page of the workflow run."""
    print(f"::warning title=npm::{' '.join(message.split())}")


def main() -> None:
    """Dispatch only bounded npm distribution operations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["pack", "aggregate", "verify", "publish", "check-public", "probe"])
    parser.add_argument("--native-dir", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--target", choices=list(PACKAGES))
    parser.add_argument("--mode", choices=["local", "public"], default="local")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--public-evidence", type=Path)
    parser.add_argument("--published", type=Path, help="Report of publish with the packages that npm refused to create")
    parser.add_argument("--node", default=NODE_VERSION, help="Require this exact Node version for a consumer probe")
    args = parser.parse_args()
    required = {"pack": ("native_dir", "output"), "aggregate": ("input", "output"),
                "probe": ("input", "target", "output")}.get(args.operation, ("input",))
    for name in required:
        if getattr(args, name) is None:
            parser.error(f"{args.operation} requires --{name.replace('_', '-')}")
    if args.operation == "pack":
        pack_native(args.native_dir.resolve(), args.output.resolve())
    elif args.operation == "aggregate":
        aggregate(args.input.resolve(), args.output.resolve())
    elif args.operation == "verify":
        verify_release(args.input.resolve())
    elif args.operation == "publish":
        for name, reason in publish(args.input.resolve(), args.output.resolve() if args.output else None).items():
            warn(f"{name} is missing on npm. All other systems are not affected. RELEASING.md says how to add it. {reason}")
    elif args.operation == "check-public":
        check_public(args.input.resolve(), args.output.resolve() if args.output else None, args.published)
    else:
        probe(args.input.resolve(), args.target, args.mode, args.output.resolve(), args.smoke,
              args.public_evidence.resolve() if args.public_evidence else None, args.node)


if __name__ == "__main__":
    main()
