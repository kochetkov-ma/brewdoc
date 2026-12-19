# Installation

The Python commands install 0.10.1 from PyPI. For standalone downloads, npm and
Homebrew, use channels listed as available in the [0.10.0 release](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.10.0).
X.Y.Z marks an exact published update version to replace.
After installation, local conversion and self-check need no network or runtime downloads.

Article mode is introduced in 0.4.0. Use local `brewdoc page.html --article`, or combine
`--article` with `--url` and optional `--render-js`. See the [article contract](FORMATS.md#article-selection).
Version 0.6.0 adds `--body-only` and document URLs, for example
`brewdoc --url https://arxiv.org/pdf/1706.03762 --body-only --out attention.md`.
Version 0.7.0 added `--render-js auto` and HTML `--no-links`; see the [URL policy](FORMATS.md#url-acquisition).
Version 0.7.1 checks `--url` TLS against the operating system trust store and converts embedded
text from some JavaScript shell pages as a partial result.
Version 0.8.0 added independent static inspection and exact artifact retrieval for all
15 supported extensions. No additional runtime components are needed.
For example, `brewdoc file.pdf --artifact inspection/report=inspection.json --out file.md`
saves the report beside readable output. See [inspection limits](FORMATS.md#static-inspection).
Version 0.9.0 preserves decoded PDF Unicode and improves table reconstruction.
Use `brewdoc --url https://books.toscrape.com/ --fetch-css --out catalog.md` to include
supported same-origin stylesheets. This option needs no extra packages or browser.
Version 0.9.1 preserves DOCX Unicode in the CLI and `run()` without additional dependencies.

## Python prerequisites

Python packages require Python 3.12+. Local and URL HTML require CPython 3.12-3.14;
other `--url` documents do not.
All Python installs include pdfplumber, python-calamine and `truststore==0.10.5`, which
checks `--url` TLS certificates with the operating system trust store. Python and platform
markers select the [JavaScript engine](#optional-javascript-capture) and HTML parser.

```text
selectolax==1.0.2; python_version < '3.15' and platform_python_implementation == 'CPython'
```

Other runtimes retain the HTML API/route and refuse explicitly. On supported CPython,
a missing/broken parser makes HTML conversion and self-check fail. On unsupported
HTML runtimes, self-check verifies that refusal and the other formats.

### pip

Use a dedicated virtual environment; these paths need no activation or PATH change.
Linux/macOS:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install "brewdoc==0.10.1"
.venv/bin/python -c "from importlib.metadata import version; print(version('brewdoc'))"
.venv/bin/brewdoc --self-check
.venv/bin/brewdoc file.pdf --out file.md
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install "brewdoc==0.10.1"
.\.venv\Scripts\python.exe -c "from importlib.metadata import version; print(version('brewdoc'))"
.\.venv\Scripts\brewdoc.exe --self-check
.\.venv\Scripts\brewdoc.exe file.pdf --out file.md
```

Update with the same environment's Python and an exact published version:
`-m pip install --upgrade "brewdoc==X.Y.Z"`, then self-check. Replace X.Y.Z first.
Remove with `.venv/bin/python -m pip uninstall brewdoc` on Unix or
`.\.venv\Scripts\python.exe -m pip uninstall brewdoc` in PowerShell. Dependencies
remain; remove the dedicated environment when no longer needed. Keep inputs/output outside it.
For a container recipe using installed Python: `RUN pip install brewdoc==0.10.1`.

### uv

Requires installed [uv](https://docs.astral.sh/uv/getting-started/installation/);
uv can obtain Python when needed. Temporary invocations:

```sh
uvx --python 3.12 --from "brewdoc==0.10.1" brewdoc --self-check
uvx --python 3.12 --from "brewdoc==0.10.1" brewdoc file.pdf --out file.md
```

uvx uses a cached environment, creates no persistent PATH command and needs no
uninstall. Choose another exact version on the next invocation to update.
`uv cache clean brewdoc` removes cached package data, not a managed tool.

For a persistent tool:

```sh
uv tool install --python 3.12 "brewdoc==0.10.1"
uv tool update-shell
```

Open a new terminal, then run `uv tool list`, `brewdoc --self-check` and
`brewdoc file.pdf --out file.md`. Update with
`uv tool install --force --python 3.12 "brewdoc==X.Y.Z"`, then self-check.
Replace X.Y.Z first. Remove with `uv tool uninstall brewdoc`.

### pipx

Requires installed [pipx](https://pipx.pypa.io/stable/how-to/install-pipx.html) and Python 3.12.

```sh
pipx install --python 3.12 "brewdoc==0.10.1"
pipx ensurepath
```

Open a new terminal, then run `pipx list`, `brewdoc --self-check` and
`brewdoc file.pdf --out file.md`. Update with
`pipx install --force --python 3.12 "brewdoc==X.Y.Z"`, then self-check.
Replace X.Y.Z first. Remove with `pipx uninstall brewdoc`.

For managed tools, check the selected executable with `command -v brewdoc` on Unix
or `Get-Command brewdoc` in PowerShell. `uv tool list` and `pipx list` show versions.
For pip, use installed metadata as above; brewdoc has no version flag.

## Standalone

Download the archive matching your target; Python/dependencies are bundled.
The native verification matrix is Linux x64/glibc on Ubuntu 22.04/glibc 2.35, Windows x64
on Windows Server 2025 and macOS ARM64 on macOS 15/Apple Silicon. This does not
establish older OS support. Linux musl/ARM64 and macOS Intel are outside this set.

Linux x64/glibc:

```sh
curl -fLO "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.10.0/brewdoc-0.10.0-linux-x64.tar.gz"
curl -fLO "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.10.0/SHA256SUMS"
sha256sum brewdoc-0.10.0-linux-x64.tar.gz
awk '$2 == "brewdoc-0.10.0-linux-x64.tar.gz" { print }' SHA256SUMS
```

Continue only when the two SHA-256 values match:

```sh
mkdir brewdoc-0.10.0-linux-x64
tar -xzf brewdoc-0.10.0-linux-x64.tar.gz -C brewdoc-0.10.0-linux-x64
cd brewdoc-0.10.0-linux-x64
cat brewdoc/version.json
./brewdoc/brewdoc --self-check
./brewdoc/brewdoc /absolute/path/file.pdf --out file.md
export PATH="$PWD/brewdoc:$PATH"
```

macOS ARM64:

```sh
curl -fLO "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.10.0/brewdoc-0.10.0-macos-arm64.tar.gz"
curl -fLO "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.10.0/SHA256SUMS"
shasum -a 256 brewdoc-0.10.0-macos-arm64.tar.gz
awk '$2 == "brewdoc-0.10.0-macos-arm64.tar.gz" { print }' SHA256SUMS
```

Continue only when the two SHA-256 values match:

```sh
mkdir brewdoc-0.10.0-macos-arm64
tar -xzf brewdoc-0.10.0-macos-arm64.tar.gz -C brewdoc-0.10.0-macos-arm64
cd brewdoc-0.10.0-macos-arm64
cat brewdoc/version.json
./brewdoc/brewdoc --self-check
./brewdoc/brewdoc /absolute/path/file.pdf --out file.md
export PATH="$PWD/brewdoc:$PATH"
```

Windows PowerShell:

```powershell
Invoke-WebRequest "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.10.0/brewdoc-0.10.0-windows-x64.zip" -OutFile "brewdoc-0.10.0-windows-x64.zip"
Invoke-WebRequest "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.10.0/SHA256SUMS" -OutFile SHA256SUMS
(Get-FileHash "brewdoc-0.10.0-windows-x64.zip" -Algorithm SHA256).Hash.ToLower()
Select-String -Path SHA256SUMS -SimpleMatch "  brewdoc-0.10.0-windows-x64.zip"
```

Continue only when the SHA-256 values match:

```powershell
Expand-Archive "brewdoc-0.10.0-windows-x64.zip" -DestinationPath "brewdoc-0.10.0-windows-x64"
Set-Location "brewdoc-0.10.0-windows-x64"
Get-Content .\brewdoc\version.json
.\brewdoc\brewdoc.exe --self-check
.\brewdoc\brewdoc.exe "C:\path\file.pdf" --out file.md
$env:Path = "$PWD\brewdoc;$env:Path"
```

The PATH changes above last for this terminal. For persistence, add the absolute
brewdoc directory to your shell profile or Windows user PATH and open a new terminal.
Check command selection as above. Keep the complete directory, _internal and licenses.
The manifest reports version/source/Python/target. Do not merge bundle versions.

Update by verifying a new exact release, extracting to a fresh directory, checking
its manifest and self-check, then repointing PATH. Remove the old directory after
verification. Uninstall by removing the dedicated directory and its PATH entry.
Windows is unsigned; macOS has an ad hoc signature without Developer ID/notarization.
Linux archives have checksums without a detached publisher signature. OS policy may prevent launch.

## Homebrew

Use these commands only when the exact release notes list Homebrew as available.
The formula installs the complete native bundle without Python dependencies.
It requires macOS 15+ ARM64 or Linux
x64 with system glibc 2.35+; Homebrew's separate glibc does not satisfy that floor.

```sh
brew tap kochetkov-ma/brew
brew install kochetkov-ma/brew/brewdoc
brew list --versions brewdoc
command -v brewdoc
cat "$(brew --prefix brewdoc)/libexec/version.json"
brewdoc --self-check
brewdoc file.pdf --out file.md
```

The tap supplies its published formula version; check the installed manifest before use.
Update with `brew update` then `brew upgrade kochetkov-ma/brew/brewdoc`, and repeat
the manifest/self-check checks. `brew unlink brewdoc` removes the command link;
`brew link brewdoc` restores it. Remove with `brew uninstall brewdoc`; optionally remove
the dedicated tap with `brew untap kochetkov-ma/brew`. Keep inputs and outputs outside
the managed keg. Other installations on PATH can still provide a `brewdoc` command.

## Optional JavaScript capture

Use the [plain pip install](#pip) for 0.10.1 with standard 64-bit CPython 3.12-3.14.
Existing commands using `brewdoc[render-js]` still work. The extra adds no dependencies.

- **Windows x64** uses the bundled QuickJS-NG 0.18.0 DLL. Use the Python package
  for JavaScript. The 0.10.0 Windows standalone executable supports only static HTML.
- **Linux x86_64 or aarch64** uses `quickjs-ng==0.18.0.2` on glibc (Debian,
  Ubuntu) and musl (Alpine).
- **macOS on Apple Silicon** uses `quickjs-ng==0.18.0.2`.

All three use bundled LinkeDOM 0.18.14. JavaScript capture excludes Intel Macs,
32-bit and free-threaded Python. The 0.10.0 standalone and npm packages include
the engine on Linux x64 with glibc and macOS ARM64.

The releases listed above default to static capture. Add `--render-js auto`
to run JavaScript when the initial HTML shows signs of missing content.

```sh
brewdoc --url https://quotes.toscrape.com/js-delayed/ --render-js auto --out quotes.md
brewdoc --url https://example.com --out page.md
```

Bare `--render-js` means `always` and can hit an engine quota on a page that
converts statically. A partial capture
adds a warning to `reason` in the first JSON line on stdout, even with `--out`.
Increasing `--timeout` can help a slow download. The JS waiting window remains
capped at 12 seconds, and extra time cannot add missing browser features.

No Node/browser/driver/engine downloads occur during conversion. Explicit --url
fetches the requested page or document and page resources under the [URL policy](FORMATS.md#url-acquisition).
In this checkout, run `uv sync --locked` and `uv run --locked brewdoc --url URL`.
The default Auto mode uses GET only and checks the engine when needed.
Explicit `--render-js auto` and `--render-js always` check it before HTTP and
allow the HN Algolia search POST exception. Use `--no-render-js` or
`--render-js never` for static capture.

## npm and npx

The npm channel targets Linux x64/glibc and macOS ARM64 only. Windows uses the
GitHub native archive or Python installation above; there is no Windows npm package.

Use npm/npx only when listed as available in [the release](https://github.com/kochetkov-ma/brewdoc/releases/tag/v0.10.0).
The launcher tests use Node 24.24.0 and npm 12.2.3.
Keep optional platform packages enabled. Missing packages/unsupported targets refuse.

```sh
npm install --global brewdoc@0.10.0
npm list --global brewdoc --depth=0
brewdoc --self-check
brewdoc file.pdf --out file.md
```

Check PATH selection as above. Update with `npm install --global brewdoc@X.Y.Z`
for another exact published version; uninstall with `npm uninstall --global brewdoc`.
Temporary cached invocation:

```sh
npx --yes --package brewdoc@0.10.0 brewdoc --self-check
npx --yes --package brewdoc@0.10.0 brewdoc file.pdf --out file.md
```

npx creates no persistent global tool and needs no tool uninstall. Choose another
exact version on the next invocation to update. Neither launcher nor conversion
downloads runtime components during invocation. Avoid clearing unrelated npm cache.
