# Installation

Choose the way that fits you.

| You have | Use | Works on |
|---|---|---|
| Python 3.12 or newer | [pip](#pip), [uv](#uv) or [pipx](#pipx) | Windows, macOS, Linux |
| Node.js 24.21 to 26 | [npm](#npm-and-npx) | macOS with Apple Silicon, Linux x64 and ARM64, Alpine |
| Homebrew | [Homebrew](#homebrew) | macOS 15 or newer with Apple Silicon, Linux x64 |
| None of these | [Standalone download](#standalone) or [one line in a Dockerfile](#containers) | Windows x64, macOS with Apple Silicon, Linux x64 and ARM64, Alpine |

Every way installs the same program, including the engine for web pages with scripts. After the installation local files are converted offline, and nothing is downloaded later.

**Check any installation** with these two commands. The first prints the version, the second ends with `self-check: ok`.

```sh
brewdoc --version
brewdoc --self-check
```

In the commands below replace `X.Y.Z` with the version you want. All versions: [changes](CHANGELOG.md).

## pip

macOS and Linux, in a folder of its own:

```sh
python3.12 -m venv brewdoc-env
brewdoc-env/bin/python -m pip install "brewdoc==0.16.0"
brewdoc-env/bin/brewdoc report.pdf --out report.md
```

Windows PowerShell:

```powershell
py -3.12 -m venv brewdoc-env
.\brewdoc-env\Scripts\python.exe -m pip install "brewdoc==0.16.0"
.\brewdoc-env\Scripts\brewdoc.exe report.pdf --out report.md
```

- **Update:** the same install command with `"brewdoc==X.Y.Z"`.
- **Remove:** delete the folder `brewdoc-env`.
- **Container:** `RUN pip install brewdoc==0.16.0` in an image with Python 3.12.
- `python -m brewdoc` works like `brewdoc`. Old commands with `brewdoc[render-js]` still work, the addition changes nothing.

## uv

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/), which also brings Python.

Run it once without installing:

```sh
uvx --python 3.12 --from "brewdoc==0.16.0" brewdoc report.pdf --out report.md
```

Install it as a command:

```sh
uv tool install --python 3.12 "brewdoc==0.16.0"
uv tool update-shell
```

Open a new terminal, so that it finds the command.

- **Update:** `uv tool install --force --python 3.12 "brewdoc==X.Y.Z"`
- **Remove:** `uv tool uninstall brewdoc`
- **Run from source:** in a clone of the repository `uv sync --locked`, then `uv run --locked brewdoc report.pdf --out report.md`

## pipx

Needs [pipx](https://pipx.pypa.io/stable/how-to/install-pipx.html) and Python 3.12.

```sh
pipx install --python 3.12 "brewdoc==0.16.0"
pipx ensurepath
```

Open a new terminal, so that it finds the command.

- **Update:** `pipx install --force --python 3.12 "brewdoc==X.Y.Z"`
- **Remove:** `pipx uninstall brewdoc`

## npm and npx

Needs Node.js 24.21 to 26. The package brings its own Python. Keep optional packages switched on, because the program is in one of them.

```sh
npm install --global brewdoc@0.16.0
```

Run it once without installing:

```sh
npx --yes --package brewdoc@0.16.0 brewdoc report.pdf --out report.md
```

- **Update:** `npm install --global brewdoc@X.Y.Z`
- **Remove:** `npm uninstall --global brewdoc`

## Homebrew

```sh
brew install kochetkov-ma/brew/brewdoc
```

- **Update:** `brew update`, then `brew upgrade kochetkov-ma/brew/brewdoc`
- **Remove:** `brew uninstall brewdoc`
- Linux needs glibc 2.28 or newer in the system itself. The one from Homebrew does not count.

## Standalone

Download the archive for your system, check it and unpack it. Keep the whole folder together.

macOS with Apple Silicon:

```sh
curl -fLO "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.16.0/brewdoc-0.16.0-macos-arm64.tar.gz"
curl -fLO "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.16.0/SHA256SUMS"
shasum -a 256 --ignore-missing -c SHA256SUMS
tar -xzf brewdoc-0.16.0-macos-arm64.tar.gz
./brewdoc/brewdoc report.pdf --out report.md
```

Linux x64:

```sh
curl -fLO "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.16.0/brewdoc-0.16.0-linux-x64.tar.gz"
curl -fLO "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.16.0/SHA256SUMS"
sha256sum --ignore-missing -c SHA256SUMS
tar -xzf brewdoc-0.16.0-linux-x64.tar.gz
./brewdoc/brewdoc report.pdf --out report.md
```

Go on only if the check prints `OK` behind the archive name.

Windows PowerShell:

```powershell
$base = "https://github.com/kochetkov-ma/brewdoc/releases/download/v0.16.0"
Invoke-WebRequest "$base/brewdoc-0.16.0-windows-x64.zip" -OutFile brewdoc.zip
Invoke-WebRequest "$base/SHA256SUMS" -OutFile SHA256SUMS
(Get-FileHash brewdoc.zip).Hash.ToLower()
Select-String "windows-x64.zip" SHA256SUMS
Expand-Archive brewdoc.zip -DestinationPath .
.\brewdoc\brewdoc.exe report.pdf --out report.md
```

Go on only if the two long values are equal.

- **Use it from any folder:** add the unpacked `brewdoc` folder to your `PATH`. For this terminal, run `export PATH="$PWD/brewdoc:$PATH"` on macOS and Linux or `$env:Path = "$PWD\brewdoc;$env:Path"` in PowerShell. To keep it, add the full path to your shell profile or the user `PATH` of Windows, then open a new terminal.
- **Update:** unpack the new version into a new folder and change the `PATH`.
- **Remove:** delete the folder and its `PATH` entry.
- The Windows program is not signed, and the macOS program is not notarized by Apple. Your system may ask first.

## Containers

Every release from 0.13.0 on has the file `install.sh`. It downloads the standalone program for the system, checks its SHA-256, runs its self-check and installs it. Copy the line for your image and replace `X.Y.Z`, for example with `0.16.0`:

```dockerfile
# Debian and Ubuntu
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl && curl -fsSL https://github.com/kochetkov-ma/brewdoc/releases/download/vX.Y.Z/install.sh | sh && brewdoc --version
# Alpine
RUN wget -qO- https://github.com/kochetkov-ma/brewdoc/releases/download/vX.Y.Z/install.sh | sh && brewdoc --version
# Amazon Linux
RUN dnf install -y tar gzip && curl -fsSL https://github.com/kochetkov-ma/brewdoc/releases/download/vX.Y.Z/install.sh | sh && brewdoc --version
# AlmaLinux
RUN curl -fsSL https://github.com/kochetkov-ma/brewdoc/releases/download/vX.Y.Z/install.sh | sh && brewdoc --version
```

Keep `brewdoc --version` at the end, or a failed download will not stop the build.

- As root it installs into `/usr/local`, otherwise into `~/.local`. For another folder write `| BREWDOC_PREFIX=/opt/brewdoc sh` instead of `| sh`. Its `bin` must be in your `PATH`.
- **Update:** the same line with a newer version. If it fails, the old version stays.
- **Remove:** delete `lib/brewdoc` and `bin/brewdoc` there.
- A read-only container needs `--tmpfs /tmp`.

**Without a download step**, copy the program from its image. It holds nothing else and is only for `COPY`:

```dockerfile
# Debian, Ubuntu, Amazon Linux, AlmaLinux
COPY --from=ghcr.io/kochetkov-ma/brewdoc:X.Y.Z / /
# Alpine
COPY --from=ghcr.io/kochetkov-ma/brewdoc:X.Y.Z-alpine / /
```

It adds `/usr/local/lib/brewdoc` and `/usr/local/bin/brewdoc`. Check it with `RUN brewdoc --version`. The wrong line for a system fails there.

**An x64 image with glibc, such as Debian, built on a Mac with Apple Silicon** (`--platform linux/amd64`) needs the `COPY` line: web page scripts do not run there, so `install.sh` fails its self-check. On Alpine or a real x64 computer they run.

## Platforms

| System | Python package | Standalone, npm, Homebrew |
|---|---|---|
| Windows x64 | Yes | Standalone, for Windows 10 or later, tested on Windows Server 2025 |
| macOS, Apple Silicon | Yes | Yes, tested on macOS 15 |
| Linux x64 with glibc (Debian, Ubuntu) | Yes | Yes, with glibc 2.28 or newer: RHEL 8 and 9, Amazon Linux 2023, Debian 12, Ubuntu 22.04 and later |
| Linux ARM64 with glibc | Yes | Standalone and npm, with glibc 2.28 or newer |
| Alpine Linux, x64 and ARM64 | Yes | Standalone and npm, for Alpine 3.22 or newer |
| Intel Mac | Not tested and not supported. Web pages convert without scripts | No |
| Windows ARM64, 32-bit systems | Not supported | No |

- **Python versions.** BrewDoc needs Python 3.12 or newer. HTML files and web pages need the standard CPython, 3.12 to 3.15. On another Python, HTML is refused by name and all other formats work.
- **Tests.** Each release is installed and tested on Windows x64, macOS with Apple Silicon, and Ubuntu, Debian and Alpine for x64. The Python package on Linux ARM64 is tested in Debian and Alpine containers on a Mac.
- **Certificates.** `--url` uses the certificates of your operating system.

Up: [BrewDoc](README.md) · Next: [Command line](docs/cli.md) · [Websites](docs/web.md)
