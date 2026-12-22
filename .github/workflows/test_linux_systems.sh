#!/usr/bin/env bash
# Verify one built linux-x64 archive on the supported Linux systems beside the build machine: BUNDLE OUTPUT.
set -euo pipefail
checkout=$(cd "$(dirname "$0")/../.." && pwd)
python=$(realpath "$(uv python find --managed-python "$(cat "$checkout/.python-version")")")
systems=(
  almalinux:8@sha256:768bedc30fe0a536adb0a65d2eddb7caad364e514fbddd0ae9e026975f590342
  registry.access.redhat.com/ubi9/ubi:9.9@sha256:35c93b76060e80aa3c44d2581b35e8d8bc1273e49af5fcb26de3ddf0c8d2c61c
  amazonlinux:2023@sha256:420626b3a88df1e5f87b9edb925aabe5ba35d1637b7ada340221f84895b61586
  debian:12@sha256:b67460dbc208490b4a9bc304fbf64bdbba683ac535343686e2fe5639eeffd9e6
  ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
)
for system in "${systems[@]}"; do
  echo "Verify on ${system%%@*}"
  # Debian and Ubuntu images hold no certificates.
  certificates=
  case $system in debian*|ubuntu*) certificates=/etc/ssl/certs/ca-certificates.crt ;; esac
  docker run --rm --init -v "$checkout:/checkout:ro" -v "$1:/bundle:ro" -v "$2:/archive:ro" \
    -v "${python%/bin/*}:/python:ro" ${certificates:+-v "$certificates:$certificates:ro"} "$system" sh -c '
      mkdir /tmp/output && cp /archive/manifest.json /archive/*.tar.gz /tmp/output
      ldd --version | head -n 1
      /python/bin/python3.12 /checkout/.github/workflows/build_standalone.py verify --checkout /checkout \
        --bundle /bundle --output /tmp/output --target linux-x64 --extra-system '"${3:-}"
done
