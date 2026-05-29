#!/bin/sh
# uninstall.sh — symmetric remover for enigma2-noip-plugin.
#
# Run on your Enigma2 receiver:
#
#   wget -O - https://YOUR-DOMAIN/noip-enigma2/uninstall.sh | sh

set -eu

PKG_NAME="enigma2-plugin-extensions-noip"

echo "[noip-uninstall] removing ${PKG_NAME}..."

# opkg runs prerm which cancels timers and removes /tmp/noip.log.
if opkg list-installed | grep -q "^${PKG_NAME} "; then
  opkg remove "${PKG_NAME}"
else
  echo "[noip-uninstall] ${PKG_NAME} is not installed; nothing to do."
fi

# Belt and braces: clean stray files even if opkg metadata was lost.
rm -rf /usr/lib/enigma2/python/Plugins/Extensions/NoIP 2>/dev/null || true
rm -f  /tmp/noip.log /tmp/noip.log.1 2>/dev/null || true

echo
echo "[noip-uninstall] done. Restart Enigma2 GUI to fully unload the plugin:"
echo "                  init 4 && init 3"

if [ -t 0 ]; then
  printf "Restart Enigma2 GUI now? [y/N]: "
  read -r answer
  case "${answer}" in
    [yY]|[yY][eE][sS])
      init 4
      sleep 2
      init 3
      ;;
  esac
fi

