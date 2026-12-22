#!/usr/bin/env bash
# Run the full suite of the committed state on Debian with Git and stop it after 15 minutes.
# Arguments go to pytest; the default is four workers.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ $# -gt 0 ] || set -- -n 4
image=python:3.12.16-bookworm@sha256:1881c05f01b230414fa4b1fc23f0ac4890a34d1ebdfddbf8e06324dc0bf02ff3
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git clone -q --depth 1 "file://$PWD" "$work/suite"
# The tests run as a normal user, because root ignores file permissions.
COPYFILE_DISABLE=1 tar --no-xattrs -C "$work" -cf - suite | docker run --rm --init -i "$image" bash -ec '
  useradd -m suite; cd /home/suite; tar -xf -; chown -R suite suite; cd suite
  python -m pip install -q --disable-pip-version-check --root-user-action=ignore uv==0.14.0
  runuser -u suite -- uv sync -q --locked --no-python-downloads --group dev --extra render-js
  code=0
  runuser -u suite -- timeout -s INT -k 60 15m .venv/bin/python -m pytest -q "$@" || code=$?
  if [ "$code" = 124 ] || [ "$code" = 137 ]; then
    echo "Stopped after 15 minutes. The list above holds only the failures found until then."
  fi
  exit "$code"' suite "$@"
