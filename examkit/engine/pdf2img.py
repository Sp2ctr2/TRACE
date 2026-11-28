"""PDF pages -> images.   usage: python3 pdf2img.py <pdf> <out_prefix> <dpi> [png|jpg]
Writes <out_prefix>-<n>.png|jpg (n from 1).  Uses poppler's pdftoppm when available, otherwise
PyMuPDF (pip install pymupdf) — so Windows / macOS machines without poppler still work."""
import sys, shutil, subprocess


def convert(pdf, prefix, dpi, fmt='png', quality=75):
    if shutil.which('pdftoppm'):
        args = ['pdftoppm', '-r', str(dpi)] + (['-png'] if fmt == 'png' else ['-jpeg', '-jpegopt', f'quality={quality}'])
        subprocess.run(args + [pdf, prefix], check=True); return
    try:
        import pymupdf as fitz
    except ImportError:
      try:
        import fitz
      except ImportError:
        raise SystemExit('PDF 변환 도구 없음: poppler(pdftoppm) 설치 또는 `pip install pymupdf`')
    doc = fitz.open(pdf); w = len(str(len(doc)))
    for i, page in enumerate(doc, 1):
        pix = page.get_pixmap(dpi=int(dpi))
        name = f'{prefix}-{str(i).zfill(w)}.{"png" if fmt == "png" else "jpg"}'
        if fmt == 'png': pix.save(name)
        else: pix.save(name, jpg_quality=quality)


if __name__ == '__main__':
    convert(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else 'png')
