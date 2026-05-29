#!/bin/sh
# deploy.sh — one-shot helper: strip CRLF + build + publish.
#
# Use after uploading code changes to the VPS via SSH/SFTP:
#   ./deploy.sh
#
# Equivalent to:
#   find . -name "*.sh" -exec sed -i 's/\r//' {} \;
#   ./build.sh && ./publish.sh

set -eu

ROOT="$(cd "$(dirname "$0")" && pwd)"

# ---- 0. Strip Windows CRLF + UTF-8 BOM from all shell scripts -------------
# Files uploaded from Windows via SFTP/SCP have \r\n line endings AND a
# leading UTF-8 BOM (EF BB BF), both of which break the #!/bin/sh shebang
# on Linux. Strip them here so build.sh and publish.sh always run cleanly,
# regardless of how they were transferred.
echo "[deploy.sh] stripping CRLF + BOM from shell scripts..."
find "${ROOT}" -maxdepth 1 -name "*.sh" -exec sed -i '1s/^\xef\xbb\xbf//; s/\r//' {} \;

echo "[deploy.sh] === building ==="
sh "${ROOT}/build.sh"

echo
echo "[deploy.sh] === publishing ==="
sh "${ROOT}/publish.sh"

echo
echo "[deploy.sh] done. Your receiver one-liner:"
echo "    wget -O - https://promotion-mtamer-elmregeb.space/noip-enigma2/install.sh | sh"
