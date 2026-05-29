#!/bin/sh
# install.sh — one-liner installer for enigma2-noip-plugin.
#
# Run on your Enigma2 receiver:
#
#   wget -O - https://promotion-mtamer-elmregeb.space/noip-enigma2/install.sh | sh
#
# The script:
#   0. Removes any existing installation of the plugin
#   1. Detects the latest version from latest.txt
#   2. Downloads the .ipk
#   3. Verifies SHA-256 if available
#   4. Runs `opkg install --force-overwrite`
#   5. Reboots the receiver to apply changes
#
# Override the source URL via the NOIP_BASE_URL env var if needed:
#   NOIP_BASE_URL=https://other.host/path sh install.sh

set -eu

# ============================================================================
# EDIT THIS: point to YOUR public web folder served by the VPS.
# Example: https://kanasavpn.com/noip-enigma2
# ============================================================================
BASE_URL="${NOIP_BASE_URL:-https://promotion-mtamer-elmregeb.space/noip-enigma2}"

PKG_NAME="enigma2-plugin-extensions-noip"
TMP_DIR="/tmp/noip-install"

echo "[noip-install] base URL: ${BASE_URL}"

# ---- 0. Remove existing installation if present ---------------------------
if opkg list-installed 2>/dev/null | grep -q "^${PKG_NAME}"; then
  echo "[noip-install] existing installation detected — removing it first..."
  opkg remove --force-depends "${PKG_NAME}" || true
  echo "[noip-install] previous version removed."
else
  echo "[noip-install] no existing installation found."
fi

# ---- 1. Discover the latest version ---------------------------------------
echo "[noip-install] fetching latest version..."
VERSION="$(wget -q -O - "${BASE_URL}/latest.txt" | tr -d '\r\n ' || true)"
if [ -z "${VERSION}" ]; then
  echo "[noip-install] could not read latest.txt; falling back to *_latest.ipk"
  IPK_URL="${BASE_URL}/${PKG_NAME}_latest.ipk"
  VERSION="latest"
else
  echo "[noip-install] latest version: ${VERSION}"
  IPK_URL="${BASE_URL}/${PKG_NAME}_${VERSION}_all.ipk"
fi

# ---- 2. Download into /tmp ------------------------------------------------
rm -rf "${TMP_DIR}"
mkdir -p "${TMP_DIR}"
IPK_FILE="${TMP_DIR}/${PKG_NAME}.ipk"

echo "[noip-install] downloading ${IPK_URL}"
if ! wget -q -O "${IPK_FILE}" "${IPK_URL}"; then
  echo "[noip-install] ERROR: download failed from ${IPK_URL}" >&2
  exit 1
fi

if [ ! -s "${IPK_FILE}" ]; then
  echo "[noip-install] ERROR: downloaded file is empty" >&2
  exit 1
fi

# ---- 3. Optional SHA-256 check --------------------------------------------
SHA_URL="${BASE_URL}/${PKG_NAME}_${VERSION}_all.ipk.sha256"
EXPECTED_SHA="$(wget -q -O - "${SHA_URL}" 2>/dev/null | tr -d '\r\n ' || true)"
if [ -n "${EXPECTED_SHA}" ] && command -v sha256sum >/dev/null 2>&1; then
  ACTUAL_SHA="$(sha256sum "${IPK_FILE}" | awk '{print $1}')"
  if [ "${ACTUAL_SHA}" != "${EXPECTED_SHA}" ]; then
    echo "[noip-install] ERROR: SHA-256 mismatch!" >&2
    echo "  expected: ${EXPECTED_SHA}" >&2
    echo "  actual:   ${ACTUAL_SHA}" >&2
    exit 1
  fi
  echo "[noip-install] SHA-256 verified."
fi

# ---- 4. Install ------------------------------------------------------------
echo "[noip-install] installing via opkg..."
opkg install --force-overwrite "${IPK_FILE}"

# Clean up downloaded package.
rm -f "${IPK_FILE}"

# ---- 5. Restart the box ------------------------------------------------------
echo
echo "[noip-install] plugin installed successfully."
echo "[noip-install] Rebooting the receiver in 3 seconds to apply changes..."
echo
sleep 3
reboot

