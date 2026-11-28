"""Assemble exam.html from $EXAM/p{n}.py page modules (all of them, or argv list)."""
import sys, os, glob, importlib, json
E_ = os.environ['EXAM']; sys.path[:0] = [E_, os.path.dirname(os.path.abspath(__file__))]
from build import *
MASKS.clear()
import re as _re
avail = sorted(int(m.group(1)) for p in glob.glob(E_ + '/p*.py') for m in [_re.fullmatch(r'p(\d+)\.py', os.path.basename(p))] if m)
nums = [int(a) for a in sys.argv[1].split(',')] if len(sys.argv) > 1 else avail
pages = [importlib.import_module(f"p{n}").page() for n in nums]
open(E_ + "/exam.html", "w").write(page_html(pages))
json.dump(META, open(E_ + "/meta.json", "w"))
json.dump({str(k): v for k, v in MASKS.items()}, open(E_ + "/masks.json", "w"))
json.dump({str(k): v for k, v in PAGECOLS.items()}, open(E_ + "/layout.json", "w"))
import geom as _G
json.dump(_G.info(), open(E_ + "/geom.json", "w"))
