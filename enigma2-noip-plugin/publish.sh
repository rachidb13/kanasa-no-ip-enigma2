#!/bin/sh
# publish.sh — copy the built .ipk + install/uninstall scripts into the
# public web directory served by the VPS, and refresh the `latest.txt`
# version pointer.
#
# Run after build.sh:
#   ./build.sh && ./publish.sh
#
# Configure via environment variables:
#   WEB_ROOT  — public directory served by nginx (default: /var/www/no-ip-enigma2-public)
#   BASE_URL  — public URL prefix baked into install.sh / uninstall.sh / index.html
#               (default: https://promotion-mtamer-elmregeb.space/noip-enigma2)
#   VERSION   — version string used for the .ipk filename (default: 1.0.0)

set -eu

VERSION="${VERSION:-1.0.3}"
PKG_NAME="enigma2-plugin-extensions-noip"
ROOT="$(cd "$(dirname "$0")" && pwd)"
SRC_IPK="${ROOT}/dist/${PKG_NAME}_${VERSION}_all.ipk"

WEB_ROOT="${WEB_ROOT:-/var/www/no-ip-enigma2-public}"
BASE_URL="${BASE_URL:-https://promotion-mtamer-elmregeb.space/noip-enigma2}"

if [ ! -f "${SRC_IPK}" ]; then
  echo "[publish.sh] ERROR: ${SRC_IPK} not found. Run ./build.sh first." >&2
  exit 1
fi

mkdir -p "${WEB_ROOT}"

echo "[publish.sh] copying .ipk → ${WEB_ROOT}/"
cp -f "${SRC_IPK}" "${WEB_ROOT}/${PKG_NAME}_${VERSION}_all.ipk"

# Stable filename for "latest" — receivers can hit this directly if they
# prefer to skip the version pointer.
cp -f "${SRC_IPK}" "${WEB_ROOT}/${PKG_NAME}_latest.ipk"

# Plain-text version pointer.
echo "${VERSION}" > "${WEB_ROOT}/latest.txt"

# Install / uninstall scripts — with the real BASE_URL baked in so receivers
# can pipe them straight to sh without any local editing.
echo "[publish.sh] baking BASE_URL=${BASE_URL} into install/uninstall scripts"
# tr -d '\r' strips Windows CRLF so the scripts run cleanly on the receiver.
sed -e "s|https://YOUR-DOMAIN/noip-enigma2|${BASE_URL}|g" \
    "${ROOT}/install.sh"   | tr -d '\r' > "${WEB_ROOT}/install.sh"
sed -e "s|https://YOUR-DOMAIN/noip-enigma2|${BASE_URL}|g" \
    "${ROOT}/uninstall.sh" | tr -d '\r' > "${WEB_ROOT}/uninstall.sh"
chmod +rx "${WEB_ROOT}/install.sh" "${WEB_ROOT}/uninstall.sh"

# Sha256 sidecar for transparency / verification.
sha256sum "${WEB_ROOT}/${PKG_NAME}_${VERSION}_all.ipk" \
  | awk '{print $1}' > "${WEB_ROOT}/${PKG_NAME}_${VERSION}_all.ipk.sha256"

# Landing page with the real install command baked in.
cat > "${WEB_ROOT}/index.html" <<HTML
<!doctype html>
<meta charset="utf-8">
<title>enigma2-noip-plugin</title>
<style>
  body { font: 15px/1.5 -apple-system, system-ui, Segoe UI, Roboto, sans-serif;
         max-width: 760px; margin: 2em auto; padding: 0 1em; color: #222; }
  pre  { background: #f4f4f4; padding: .75em 1em; border-radius: 6px;
         overflow-x: auto; font-size: 14px; }
  code { background: #f4f4f4; padding: 1px 4px; border-radius: 3px; }
  a    { color: #0a64c8; }
  .ver { color: #0a8; font-weight: 600; }
</style>
<h1>enigma2-noip-plugin</h1>
<p>Latest version: <span class="ver">${VERSION}</span></p>

<h2>Install / upgrade on your Enigma2 receiver</h2>
<pre>wget -O - ${BASE_URL}/install.sh | sh</pre>

<h2>Uninstall</h2>
<pre>wget -O - ${BASE_URL}/uninstall.sh | sh</pre>

<h2>Files</h2>
<ul>
  <li><a href="${PKG_NAME}_${VERSION}_all.ipk">${PKG_NAME}_${VERSION}_all.ipk</a>
      &middot; <a href="${PKG_NAME}_${VERSION}_all.ipk.sha256">sha256</a></li>
  <li><a href="${PKG_NAME}_latest.ipk">${PKG_NAME}_latest.ipk</a> (always newest)</li>
  <li><a href="latest.txt">latest.txt</a> — current version pointer</li>
  <li><a href="install.sh">install.sh</a></li>
  <li><a href="uninstall.sh">uninstall.sh</a></li>
</ul>
HTML

echo "[publish.sh] done. Public root: ${WEB_ROOT}"
ls -lh "${WEB_ROOT}"
echo
echo "[publish.sh] ✅ Receivers can now run:"
echo "    wget -O - ${BASE_URL}/install.sh | sh"
