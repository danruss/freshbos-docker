#!/bin/sh
# Opt-in fallback for Apple Silicon Macs with a working Docker CLI but no running engine.
set -eu
cd "$(dirname "$0")/.."
if [ "$(uname -sm)" != 'Darwin arm64' ]; then
  echo "This optional engine is for Apple Silicon macOS. Use Docker Compose on other hosts." >&2
  exit 1
fi
docker compose version >/dev/null
docker buildx version >/dev/null
tools="$PWD/.freshbos/tools"
export PATH="$tools/bin:$PATH"
umask 077
mkdir -p "$tools/bin"

download() {
  curl --fail --silent --show-error --location --retry 3 "$1" -o "$2"
  printf '%s  %s\n' "$3" "$2" | shasum -a 256 -c -
}

if [ ! -x "$tools/bin/colima" ] || [ ! -x "$tools/bin/limactl" ]; then
  tmp=$(mktemp -d)
  trap 'rm -f "$tmp/colima" "$tmp/lima.tar.gz"; rmdir "$tmp"' EXIT
  download https://github.com/abiosoft/colima/releases/download/v0.10.3/colima-Darwin-arm64 \
    "$tmp/colima" 980ad8bf61a4ca370243f4cb41401a61276dcd2c2502bee7b9b86f9250169f34
  download https://github.com/lima-vm/lima/releases/download/v2.3.1/lima-2.3.1-Darwin-arm64.tar.gz \
    "$tmp/lima.tar.gz" 79d2b6c357cfd1c4a93ead440d7f545c5b5e159d1c2090c4a2b418cfa4198bc1
  tar -xzf "$tmp/lima.tar.gz" -C "$tools"
  install -m 700 "$tmp/colima" "$tools/bin/colima"
fi

# Keep the user's active Docker context, SSH config and home directory out of the VM.
colima start --profile freshbos --activate=false --ssh-config=false --mount none \
  --vm-type vz --cpus 4 --memory 6 --disk 24
docker --context colima-freshbos info --format 'Freshbos Docker engine {{.ServerVersion}}'
touch .freshbos/use-colima
