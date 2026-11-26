"""Assemble exam.html from $EXAM/p{n}.py page modules (all of them, or argv list)."""
import sys, os, glob, importlib, json
E_ = os.environ['EXAM']; sys.path[:0] = [E_, os.path.dirname(os.path.abspath(__file__))]
from build import *
avail = sorted(int(os.path.basename(p)[1:-3]) for p in glob.glob(E_ + '/p[0-9]*.py'))
nums = [int(a) for a in sys.argv[1].split(',')] if len(sys.argv) > 1 else avail
pages = [importlib.import_module(f"p{n}").page() for n in nums]
open(E_ + "/exam.html", "w").write(page_html(pages))
json.dump(META, open(E_ + "/meta.json", "w"))
