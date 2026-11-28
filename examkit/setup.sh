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
fetch @noonnu/han-batang hanb          # 함초롬바탕 (본문 기본)
fetch @fontsource/nanum-gothic fgt      # 나눔고딕 (머리글/하단)
fetch @noonnu/hcr-dotum hdot            # 함초롬돋움
fetch @fontsource/nanum-myeongjo fmj    # 나눔명조  (≈ 신명조/바탕/휴먼명조)
fetch @fontsource/noto-serif-kr fnserif # Noto Serif KR (≈ 바탕)
fetch @fontsource/noto-sans-kr fnsans   # Noto Sans KR  (≈ 맑은 고딕/윤고딕)
fetch @fontsource/tinos ftinos          # Tinos  (= Times New Roman 메트릭)
fetch @fontsource/arimo farimo          # Arimo  (= Arial 메트릭)
fetch katex katex                       # 수식 ($...$)
command -v tesseract >/dev/null || { apt-get install -y -qq tesseract-ocr tesseract-ocr-kor >/dev/null 2>&1 || echo "WARN: tesseract (OCR 초안) 설치 실패 — ek ocr 사용 불가"; }
node -e "console.log('chrome:', require('$KIT/engine/chrome.js'))"
echo "examkit ready"
