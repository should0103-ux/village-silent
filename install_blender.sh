#!/usr/bin/env bash
# Robust Blender install: several mirrors, size + xz magic check, clear failure.
set -euo pipefail
V="${BLENDER_V:-5.2.5}"
MAJ="${V%.*}"
if [ -x blender/blender ]; then echo "Blender already unpacked"; ./blender/blender --version | head -1; exit 0; fi
if [ -f blender.tar.xz ]; then
  sz=$(stat -c%s blender.tar.xz 2>/dev/null || echo 0)
  magic=$(head -c 6 blender.tar.xz | od -An -tx1 | tr -d ' \n')
  if [ "$sz" -gt 100000000 ] && [ "${magic:0:12}" = "fd377a585a00" ]; then
    echo "using pre-supplied tarball ($sz bytes)"
    tar xf blender.tar.xz && mv "blender-${V}-linux-x64" blender
    ./blender/blender --version | head -1; exit 0
  fi
  rm -f blender.tar.xz
fi
URLS=(
  "https://download.blender.org/release/Blender${MAJ}/blender-${V}-linux-x64.tar.xz"
  "https://mirror.clarkson.edu/blender/release/Blender${MAJ}/blender-${V}-linux-x64.tar.xz"
  "https://ftp.nluug.nl/pub/graphics/blender/release/Blender${MAJ}/blender-${V}-linux-x64.tar.xz"
  "https://mirrors.dotsrc.org/blender/blender/release/Blender${MAJ}/blender-${V}-linux-x64.tar.xz"
)
for url in "${URLS[@]}"; do
  echo "--- trying $url"
  if curl -fL --retry 3 --retry-delay 3 --connect-timeout 25 --max-time 900 \
        -A "Mozilla/5.0 (X11; Linux x86_64)" -o b.tar.xz "$url"; then
    sz=$(stat -c%s b.tar.xz 2>/dev/null || echo 0)
    magic=$(head -c 6 b.tar.xz | od -An -tx1 | tr -d ' \n')
    echo "    size=$sz magic=$magic"
    if [ "$sz" -gt 100000000 ] && [ "${magic:0:12}" = "fd377a585a00" ]; then
      tar xf b.tar.xz && mv "blender-${V}-linux-x64" blender && rm -f b.tar.xz
      ./blender/blender --version | head -1; exit 0
    fi
    echo "    rejected this download"
  else
    echo "    curl failed"
  fi
done
echo "ALL MIRRORS FAILED"; exit 1
