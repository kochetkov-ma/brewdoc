#!/usr/bin/env bash
# Verify one built linux-x64 archive on the supported Linux systems beside the build machine: BUNDLE OUTPUT [--smoke].
set -euo pipefail
checkout=$(cd "$(dirname "$0")/../.." && pwd)
version=$(cat "$checkout/.python-version")
uv python install -q "$version"
python=$(realpath "$(uv python find --managed-python "$version")")
systems=(
  almalinux:8@sha256:768bedc30fe0a536adb0a65d2eddb7caad364e514fbddd0ae9e026975f590342
  registry.access.redhat.com/ubi9/ubi:9.9@sha256:2d21cd0f4df65ece0483d3c4469887d09070077ebef20efb9f3da67016718096
  amazonlinux:2023@sha256:420626b3a88df1e5f87b9edb925aabe5ba35d1637b7ada340221f84895b61586
  debian:12@sha256:b67460dbc208490b4a9bc304fbf64bdbba683ac535343686e2fe5639eeffd9e6
  ubuntu:22.04@sha256:f8094bc50f643efc04935a4bc01e4050c7e117cfaefc6653c8215aa876f7762f
)
logs=$(mktemp -d)
trap 'rm -rf "$logs"' EXIT
for number in "${!systems[@]}"; do
  system=${systems[number]}
  # Debian and Ubuntu images hold no certificates.
  certificates=
  case $system in debian*|ubuntu*) certificates=/etc/ssl/certs/ca-certificates.crt ;; esac
  docker run --rm --init -v "$checkout:/checkout:ro" -v "$1:/bundle:ro" -v "$2:/archive:ro" \
    -v "${python%/bin/*}:/python:ro" ${certificates:+-v "$certificates:$certificates:ro"} "$system" sh -c '
      mkdir /tmp/output && cp /archive/manifest.json /archive/*.tar.gz /tmp/output
      ldd --version | head -n 1
      /python/bin/python3.12 /checkout/.github/workflows/build_standalone.py verify --checkout /checkout \
        --bundle /bundle --output /tmp/output --target linux-x64 --extra-system '"${3:-}" > "$logs/$number" 2>&1 &
  processes[number]=$!
done
failed=0
for number in "${!systems[@]}"; do
  code=0
  wait "${processes[number]}" || code=$?
  echo "== ${systems[number]%%@*}: exit $code"
  cat "$logs/$number"
  [ "$code" = 0 ] || failed=1
done
exit "$failed"
