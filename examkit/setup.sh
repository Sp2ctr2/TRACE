#!/usr/bin/env bash
# One-time setup per container: python deps + fonts (fonts are not committed).
set -e
KIT="$(cd "$(dirname "$0")" && pwd)"
python3 -c "import cv2" 2>/dev/null || pip install -q opencv-python-headless
command -v pdftoppm >/dev/null || echo "WARN: pdftoppm missing (apt-get install -y poppler-utils)"
mkdir -p "$KIT/vendor"; cd "$KIT/vendor"
fetch() { # npm-package dest-dir
  [ -d "$2" ] && return
  local t; t=$(npm pack "$1" 2>/dev/null | tail -1); mkdir -p "$2.tmp"; tar xzf "$t" -C "$2.tmp"
  mv "$2.tmp/package" "$2"; rmdir "$2.tmp"; rm -f "$t"
}
fetch @noonnu/han-batang hanb          # 함초롬바탕 (본문)
fetch @fontsource/nanum-gothic fgt      # 나눔고딕 (머리글/하단)
node -e "console.log('chrome:', require('$KIT/engine/chrome.js'))"
echo "examkit ready"
