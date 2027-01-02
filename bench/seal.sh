#!/bin/bash
# Pack a folder so that only the holder of the private key can read it: seal.sh PUBLIC.pem FOLDER TARGET
set -euo pipefail
public=$1 folder=$2 target=$3
mkdir "$target"
key=$(mktemp)
/usr/bin/openssl rand -hex 32 > "$key"
tar -czf - -C "$(dirname "$folder")" "$(basename "$folder")" |
  /usr/bin/openssl enc -aes-256-cbc -pbkdf2 -salt -pass "file:$key" -out "$target/result.tgz.enc"
/usr/bin/openssl pkeyutl -encrypt -pubin -inkey "$public" -pkeyopt rsa_padding_mode:oaep -in "$key" -out "$target/key.enc"
: > "$key"
cd "$target"
shasum -a 256 key.enc result.tgz.enc | tee SHA256SUMS
