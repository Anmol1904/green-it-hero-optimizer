#!/usr/bin/env python3
"""optimise_hero.py - re-encode the largest <img> of a SAVED web page.

Finds the heaviest local image referenced by an <img> tag in an HTML file,
resizes it to a display width, writes AVIF and WebP versions next to it,
rewrites the tag into a <picture> element (original kept as fallback) and
prints before/after byte counts. The original HTML is saved as <file>.orig.

Usage:  python3 optimise_hero.py PAGE.html [--width 1600 | --widths 480,768,1280]
                                           [--dry-run]
"""
import argparse
import os
import re
import shutil
import sys
from urllib.parse import quote, unquote

from PIL import Image, features

# Pillow >= 11.3 can encode AVIF natively; older builds need the plugin.
if not features.check("avif"):
    try:
        import pillow_avif  # noqa: F401  (registers AVIF support)
    except ImportError:
        sys.exit("No AVIF support: pip install -r requirements.txt "
                 "(Pillow with native AVIF, or pillow-avif-plugin)")

IMG_TAG = re.compile(r"<img\b[^>]*>", re.I | re.S)
SRC_ATTR = re.compile(r"""\bsrc\s*=\s*(["'])(.*?)\1""", re.I | re.S)
SKIP_EXT = {".avif", ".webp", ".svg", ".gif", ".ico"}


def resolve(base, src, stem):
    """Locate a local asset. If the saved-page folder was renamed (Chrome
    names it after the page title, the HTML file is often renamed), fall
    back to the same file name inside <stem>_files or any folder under base."""
    path = os.path.join(base, unquote(src.split("?")[0]))
    if os.path.isfile(path):
        return path
    name = os.path.basename(path)
    alt = os.path.join(base, stem + "_files", name)
    if os.path.isfile(alt):
        return alt
    for root, _dirs, files in os.walk(base):
        if name in files:
            return os.path.join(root, name)
    return None


def find_candidates(html, base, stem):
    """Return (size, tag, src, path) for every local, re-encodable <img>."""
    found, skipped = [], []
    for m in IMG_TAG.finditer(html):
        tag = m.group(0)
        s = SRC_ATTR.search(tag)
        if not s:
            continue
        src = s.group(2)
        if re.match(r"^(https?:)?//|^data:", src, re.I):
            skipped.append((src[:60], "remote or data URI"))
            continue
        ext = os.path.splitext(unquote(src.split("?")[0]))[1].lower()
        if ext in SKIP_EXT:
            skipped.append((src, "already a modern/vector format (%s)" % ext))
            continue
        path = resolve(base, src, stem)
        if path is None:
            skipped.append((src[-60:], "not saved on disk (lazy-loaded?)"))
            continue
        found.append((os.path.getsize(path), tag, src, path))
    return sorted(found, reverse=True), skipped


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("page", help="saved HTML file (its asset folder beside it)")
    ap.add_argument("--width", type=int, default=1600,
                    help="max width of the output image in px (default 1600)")
    ap.add_argument("--widths", default=None,
                    help="comma-separated widths, e.g. 480,768,1280,1440,1920: "
                         "writes one AVIF and one WebP per width and a srcset")
    ap.add_argument("--dry-run", action="store_true", help="report only")
    a = ap.parse_args()

    base = os.path.dirname(os.path.abspath(a.page))
    html = open(a.page, encoding="utf-8", errors="replace").read()
    found, skipped = find_candidates(html, base, os.path.splitext(os.path.basename(a.page))[0])

    for src, why in skipped:
        print("skipped  %-50s %s" % (src, why))
    if not found:
        print("No re-encodable <img> found. (Images set in CSS "
              "background-image are NOT handled.)")
        return 1

    size, tag, src, path = found[0]
    img0 = Image.open(path).convert("RGB")
    w0, h0 = img0.size
    widths = ([int(x) for x in a.widths.split(",")] if a.widths else [a.width])
    widths = sorted({min(w, w0) for w in widths})
    stem = os.path.splitext(path)[0]
    print("largest  %s  %dx%d  %d bytes" % (src, w0, h0, size))

    written = {"avif": [], "webp": []}  # (path, width)
    for w in widths:
        img = img0 if w == w0 else img0.resize((w, round(h0 * w / w0)), Image.LANCZOS)
        for fmt, q in (("avif", 55), ("webp", 82)):
            p = "%s-%d.%s" % (stem, w, fmt)
            if a.dry_run:
                continue
            img.save(p, fmt.upper(), quality=q)
            written[fmt].append((p, w))
            print("wrote    %s  %dx%d  q=%d  %d bytes" %
                  (os.path.basename(p), img.size[0], img.size[1], q,
                   os.path.getsize(p)))
    if a.dry_run:
        print("dry run: would write widths %s; nothing written" %
              ",".join(map(str, widths)))
        return 0

    def url(p):  # path relative to the HTML file, URL-quoted (spaces break srcset)
        return quote(os.path.relpath(p, base).replace(os.sep, "/"))

    def srcset(items):
        if len(items) == 1:
            return url(items[0][0])
        return ", ".join("%s %dw" % (url(p), w) for p, w in items)

    sizes = ' sizes="100vw"' if len(widths) > 1 else ""
    pic = ('<picture>'
           '<source type="image/avif" srcset="%s"%s>'
           '<source type="image/webp" srcset="%s"%s>%s</picture>' % (
               srcset(written["avif"]), sizes, srcset(written["webp"]), sizes, tag))
    shutil.copyfile(a.page, a.page + ".orig")
    open(a.page, "w", encoding="utf-8").write(html.replace(tag, pic, 1))

    largest = os.path.getsize(written["avif"][-1][0])
    print("rewrote  %s  (backup: %s.orig)" % (a.page, os.path.basename(a.page)))
    print("RESULT   %d -> %d bytes  (-%.1f%%) for the widest AVIF (%d px); "
          "the browser picks the file by window and pixel ratio" %
          (size, largest, 100 * (1 - largest / size), widths[-1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
