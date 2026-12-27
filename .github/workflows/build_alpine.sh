#!/usr/bin/env bash
# Build and verify one Alpine archive in its pinned image: TARGET BUNDLE OUTPUT [--smoke]. Actions do not run there on ARM64.
# If OUTPUT already holds manifest.json and its archive, only verify them.
set -euo pipefail
checkout=$(cd "$(dirname "$0")/../.." && pwd)
# shellcheck disable=SC2016  # The $ signs belong to Python's format strings, not to the shell.
read -r image uv < <(uv run --no-project --python 3.12.16 python -c '
import json, sys
policy = json.load(open(sys.argv[1], encoding="utf-8"))
print(policy["targets"][sys.argv[2]]["image"], policy["uv"])' "$checkout/.github/distribution.json" "$1")
mkdir -p "$3"
docker run --rm --init --name "brewdoc-build-$1-$$" -v "$checkout:/checkout:ro" -v "$2:/bundle:ro" -v "$3:/output" "$image" sh -ec '
  apk add -q --no-cache binutils git
  python -m pip install -q --disable-pip-version-check --root-user-action=ignore "uv==$2"
  git config --global --add safe.directory /checkout
  # Work inside the container: a folder of the host may not keep links and file modes.
  steps="build verify"
  if [ -f /output/manifest.json ]; then mkdir /tmp/native; cp /output/manifest.json /output/*.tar.gz /tmp/native/; steps=verify; fi
  for step in $steps; do
    uv run --no-project --python 3.12.16 python /checkout/.github/workflows/build_standalone.py "$step" --checkout /checkout \
      --bundle /bundle --output /tmp/native --target "$1" $3
  done
  cp /tmp/native/*.tar.gz /tmp/native/manifest.json /tmp/native/verification.json /output/' sh "$1" "$uv" "${4:-}"
