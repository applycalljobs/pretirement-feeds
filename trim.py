"""Publish only the first N jobs of each feed, so the site's importer can load them in small batches.

usage: python3 -I trim.py FULL_DIR DEST_DIR N [slug ...]
Raise N in steps (50, 100, 150 ...). Batches are cumulative: a job that leaves a feed may be unpublished by the site.
"""
import glob
import os
import re
import sys

full, dest, n, slugs = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
for path in sorted(glob.glob(f"{full}/*.xml")):
    slug = os.path.basename(path)[:-4]
    if slugs and slug not in slugs:
        continue
    text = open(path, encoding="utf-8").read()
    jobs = re.findall(r"<job>.*?</job>\n", text, re.S)
    head, tail = text[:text.index("<job>")], text[text.rindex("</job>\n") + 7:]
    with open(f"{dest}/{slug}.xml", "w", encoding="utf-8") as f:
        f.write(head + "".join(jobs[:n]) + tail)
    print(slug, len(jobs[:n]), "of", len(jobs))
