#!/usr/bin/env sh
# Download third-party web assets into olive/web/static/vendor/ (git-ignored).
# Pinned version + SHA-256, so every checkout and Docker build gets identical files.
set -eu

LEAFLET_VERSION="1.9.4"
LEAFLET_SHA256="84c65a256e50657896f54c33bd857b6849ebe94c817803be818bf32a3dde0b77"

root="$(cd "$(dirname "$0")/.." && pwd)"
dest="$root/olive/web/static/vendor/leaflet"
if [ -f "$dest/leaflet.js" ] && [ "${1:-}" != "--force" ]; then
  echo "Leaflet already present in $dest (use --force to re-download)"
  exit 0
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
curl -fsSL "https://registry.npmjs.org/leaflet/-/leaflet-${LEAFLET_VERSION}.tgz" -o "$tmp/leaflet.tgz"
echo "${LEAFLET_SHA256}  $tmp/leaflet.tgz" | sha256sum -c - >/dev/null
tar -xzf "$tmp/leaflet.tgz" -C "$tmp"

rm -rf "$dest"
mkdir -p "$dest"
cp "$tmp/package/dist/leaflet.js" "$tmp/package/dist/leaflet.css" "$tmp/package/LICENSE" "$dest/"
cp -r "$tmp/package/dist/images" "$dest/"
echo "Leaflet ${LEAFLET_VERSION} installed in $dest"
