#!/bin/sh
# build.sh — assemble the .ipk package for enigma2-noip-plugin.
# Produces: dist/enigma2-plugin-extensions-noip_<VERSION>_all.ipk
#
# Constitution: §I OpenATV/OpenPLI, §II Python 3.12, §VII modular architecture.

set -eu

VERSION="${VERSION:-1.0.3}"
PKG_NAME="enigma2-plugin-extensions-noip"
ROOT="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="${ROOT}/build"
DIST_DIR="${ROOT}/dist"
PLUGIN_DEST="${BUILD_DIR}/data/usr/lib/enigma2/python/Plugins/Extensions/NoIP"
CONTROL_DEST="${BUILD_DIR}/control"

echo "[build.sh] cleaning ${BUILD_DIR}"
rm -rf "${BUILD_DIR}"
mkdir -p "${PLUGIN_DEST}" "${CONTROL_DEST}" "${DIST_DIR}"

echo "[build.sh] copying plugin sources"
cp -R "${ROOT}/src/." "${PLUGIN_DEST}/"
find "${PLUGIN_DEST}" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

# Strip Windows CRLF and leading UTF-8 BOM from every text file in the tree.
echo "[build.sh] stripping CRLF + BOM from source files"
find "${PLUGIN_DEST}" \( -name "*.py" -o -name "*.xml" -o -name "*.pot" -o -name "*.po" \) \
  -exec sed -i '1s/^\xef\xbb\xbf//; s/\r//' {} \; 2>/dev/null || true

ICON_BYTES="$(wc -c < "${PLUGIN_DEST}/icon.png" 2>/dev/null || echo 0)"
if [ "${ICON_BYTES}" -gt 65536 ]; then
  echo "[build.sh] WARNING: icon.png is ${ICON_BYTES} bytes — consider resizing."
fi

echo "[build.sh] compiling .po → .mo (best effort)"
if command -v msgfmt >/dev/null 2>&1; then
  find "${PLUGIN_DEST}/locale" -name "*.po" | while read -r po; do
    msgfmt -o "${po%.po}.mo" "${po}" || true
  done
else
  echo "[build.sh] msgfmt not available — skipping locale compilation"
fi

echo "[build.sh] copying CONTROL files"
cp -R "${ROOT}/packaging/CONTROL/." "${CONTROL_DEST}/"
sed -i.bak "s/__VERSION__/${VERSION}/g" "${CONTROL_DEST}/control" 2>/dev/null || \
  sed -i "s/__VERSION__/${VERSION}/g" "${CONTROL_DEST}/control"
rm -f "${CONTROL_DEST}/control.bak"

# Strip CRLF + leading UTF-8 BOM from control files (Windows uploads).
# A BOM on ./control makes opkg fail to parse the "Package:" field and
# report "Malformed package file", so this is mandatory, not cosmetic.
for _f in "${CONTROL_DEST}/postinst" "${CONTROL_DEST}/prerm" "${CONTROL_DEST}/control"; do
  [ -f "${_f}" ] && sed -i '1s/^\xef\xbb\xbf//; s/\r//' "${_f}" || true
done

chmod 0755 "${CONTROL_DEST}/postinst" "${CONTROL_DEST}/prerm" 2>/dev/null || true
chmod 0644 "${CONTROL_DEST}/control" 2>/dev/null || true

echo "[build.sh] building data.tar.gz / control.tar.gz / debian-binary"
# --format=ustar forces POSIX tar format — no GNU or PAX extended headers.
# OpenATV/VU+ ipkg-format opkg cannot parse PAX headers and returns
# "Malformed package file".  --owner=0 --group=0 sets numeric root ownership.
(cd "${BUILD_DIR}/data" \
  && tar --format=ustar --owner=0 --group=0 -czf "${BUILD_DIR}/data.tar.gz" .)
(cd "${CONTROL_DEST}" \
  && tar --format=ustar --owner=0 --group=0 -czf "${BUILD_DIR}/control.tar.gz" .)
echo "2.0" > "${BUILD_DIR}/debian-binary"

OUT="${DIST_DIR}/${PKG_NAME}_${VERSION}_all.ipk"
echo "[build.sh] producing ${OUT}"
# Outer package MUST be an `ar` archive (deb format) — the opkg used in
# OpenATV/VU+ images (opkg-lede) cannot read the old gzipped-tar ipkg format
# and reports "Malformed package file".  Member order matters: debian-binary
# first, then control.tar.gz, then data.tar.gz.  Names must be bare (no ./).
rm -f "${OUT}"
if command -v ar >/dev/null 2>&1; then
  # -D: deterministic (zero mtime/uid/gid, no symbol table) for reproducible builds.
  (cd "${BUILD_DIR}" \
    && ar rcD "${OUT}" debian-binary control.tar.gz data.tar.gz)
else
  echo "[build.sh] 'ar' not found — assembling ar archive manually"
  ar_append() {
    # $1 = archive path, $2 = member file (in CWD)
    _name="$2"
    _size="$(wc -c < "${_name}")"
    printf '%-16s%-12d%-6d%-6d%-8s%-10d\140\012' \
      "${_name}/" 0 0 0 "100644" "${_size}" >> "$1"
    cat "${_name}" >> "$1"
    # ar members are padded to an even byte boundary with a newline.
    [ $(( _size % 2 )) -eq 0 ] || printf '\012' >> "$1"
  }
  (cd "${BUILD_DIR}" \
    && printf '!<arch>\012' > "${OUT}" \
    && ar_append "${OUT}" debian-binary \
    && ar_append "${OUT}" control.tar.gz \
    && ar_append "${OUT}" data.tar.gz)
fi

echo "[build.sh] done: ${OUT}"

# ---- Self-verify: show what opkg will actually see -------------------------
echo "[build.sh] --- package verification ---"
echo "[build.sh] outer ar members:"
if command -v ar >/dev/null 2>&1; then
  ar t "${OUT}"
  echo "[build.sh] debian-binary content: $(ar p "${OUT}" debian-binary 2>/dev/null | cat)"
  echo "[build.sh] control.tar.gz members:"
  ar p "${OUT}" control.tar.gz 2>/dev/null | tar tz 2>/dev/null || echo "  (could not list)"
else
  echo "  ('ar' not available to verify — first 8 bytes should be '!<arch>')"
fi
echo "[build.sh] --- end verification ---"
