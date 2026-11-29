#!/usr/bin/env bash
# Robust Blender fetch/unpack.  Usage: install_blender.sh [download-only]
set -euo pipefail
V="${BLENDER_V:-5.2.5}"
MAJ="${V%.*}"
MODE="${1:-extract}"
URLS=(
  "https://download.blender.org/release/Blender${MAJ}/blender-${V}-linux-x64.tar.xz"
  "https://mirror.clarkson.edu/blender/release/Blender${MAJ}/blender-${V}-linux-x64.tar.xz"
  "https://ftp.nluug.nl/pub/graphics/blender/release/Blender${MAJ}/blender-${V}-linux-x64.tar.xz"
  "https://mirrors.dotsrc.org/blender/blender/release/Blender${MAJ}/blender-${V}-linux-x64.tar.xz"
)

valid() { [ -f "$1" ] || return 1
  sz=$(stat -c%s "$1" 2>/dev/null || echo 0)
  magic=$(head -c 6 "$1" | od -An -tx1 | tr -d ' \n')
  echo "    size=$sz magic=$magic" >&2
  [ "$sz" -gt 100000000 ] && [ "${magic:0:12}" = "fd377a585a00" ]; }

fetch() {
  for url in "${URLS[@]}"; do
    echo "--- trying $url"
    if curl -fL --retry 3 --retry-delay 3 --connect-timeout 25 --max-time 1200 \
          -A "Mozilla/5.0 (X11; Linux x86_64)" -o blender.tar.xz "$url" && valid blender.tar.xz; then
      echo "    ok: $url"; return 0
    fi
    echo "    rejected"
    rm -f blender.tar.xz
  done
  echo "ALL MIRRORS FAILED"; return 1; }

if [ "$MODE" = "download-only" ]; then
  valid blender.tar.xz && { echo "already have a valid tarball"; exit 0; }
  fetch
  exit 0
fi

if [ -x blender/blender ]; then echo "Blender already unpacked"; ./blender/blender --version | head -1; exit 0; fi
valid blender.tar.xz || fetch
tar xf blender.tar.xz
mv "blender-${V}-linux-x64" blender
rm -f blender.tar.xz
./blender/blender --version | head -1
