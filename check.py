"""Check the built feeds. Usage: python3 -I check.py <feeds folder> [--links]"""
import collections
import glob
import random
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

REQUIRED = ["id", "title", "company", "url", "city", "state", "country", "employment_type", "occupational_field", "description"]
ids, bad, links = collections.Counter(), [], collections.defaultdict(list)
for path in sorted(glob.glob(sys.argv[1] + "/*.xml")):
    jobs = ET.parse(path).getroot().findall("jobs/job")
    name = path.split("/")[-1]
    for j in jobs:
        ids[j.findtext("id")] += 1
        for f in REQUIRED:
            if not (j.findtext(f) or "").strip():
                bad.append((name, j.findtext("id"), "missing " + f))
        d = j.findtext("description")
        if j.findtext("employment_type") not in ("Full time", "Part time"):
            bad.append((name, j.findtext("id"), "employment type"))
        if re.search(r"<(script|style|img|a|iframe)\b|&lt;/?(p|div|li)\b|\[\[", d):
            bad.append((name, j.findtext("id"), "leftover code in advert"))
        if len(j.findtext("title")) > 110:
            bad.append((name, j.findtext("id"), "long title"))
        links[j.findtext("company")].append(j.findtext("url"))
    n = max(1, len(jobs))
    print(f"{name:44}{len(jobs):5} jobs  {sum(j.findtext('employment_type') == 'Part time' for j in jobs) * 100 // n:3}% part time  "
          f"{sum(bool(j.findtext('date')) for j in jobs) * 100 // n:3}% dated  {len({j.findtext('state') for j in jobs}):2} states")
print("total", sum(ids.values()), "repeated ids", sum(v > 1 for v in ids.values()))
print("problems", len(bad), collections.Counter(b[2] for b in bad), bad[:6])
if "--links" in sys.argv:
    for company, urls in sorted(links.items()):
        out = []
        for u in random.Random(5).sample(urls, min(5, len(urls))):
            try:
                r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (compatible; JobFeedBot/1.0)"}), timeout=20)
                out.append(r.status)
            except urllib.error.HTTPError as e:
                out.append(e.code)
            except OSError as e:
                out.append(type(e).__name__)
        print(f"{company:32}{out}")
