#!/usr/bin/env python3
"""Rebuild the unoptimised "before" page from the page optimise_hero.py (or the
agent) produced: put the original <img> (kept verbatim as the <picture>
fallback) back in place of the <picture> element and drop the one CSS rule the
change added. Writes PAGE-before.html next to PAGE.html; the original is not
touched.

Usage:  python3 make_before.py PAGE.html
"""
import re, sys

page = sys.argv[1]
html = open(page, encoding="utf-8").read()
i, j = html.find("<picture"), html.find("</picture>")
if i < 0 or j < 0:
    sys.exit("no <picture> element: nothing to undo")
j += len("</picture>")
img = re.search(r"<img[^>]*>", html[i:j])
if not img:
    sys.exit("<picture> has no fallback <img>: cannot rebuild")
before = html[:i] + img.group(0) + html[j:]
before = re.sub(r"\n\s*\.media-placeholder~picture img \{[^}]*\}", "", before)
out = page[:-5] + "-before.html" if page.endswith(".html") else page + "-before"
open(out, "w", encoding="utf-8").write(before)
print("wrote %s  (%d characters removed)" % (out, len(html) - len(before)))
