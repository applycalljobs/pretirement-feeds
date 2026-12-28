"""Turn the feeds into quiz/jobs.json, the job list the quiz page searches.
Usage: python3 -I quiz/build_jobs.py feeds quiz/jobs.json YYYY-MM-DD"""
import json, re, sys
import xml.etree.ElementTree as ET
from pathlib import Path

feeds, out, today = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
RV = re.compile(r"RV sites? available|hook-up RV|employee RV park|\bRV (site|spot|space)s?\b", re.I)


def pay(j):
    lo, hi, unit = (j.findtext(k) or "" for k in ("salary_min", "salary_max", "salary_unit"))
    if not lo:
        return ""
    money = lambda n: "$" + (f"{float(n):,.0f}" if unit == "YEAR" or float(n) == int(float(n)) else f"{float(n):.2f}")
    text = money(lo) + (" to " + money(hi) if hi and float(hi) > float(lo) else "")
    return text + (" an hour" if unit == "HOUR" else " a year")


jobs = []
for f in sorted(feeds.glob("*.xml")):
    for j in ET.parse(f).iter("job"):
        get = lambda k: (j.findtext(k) or "").strip()
        jobs.append({
            "area": f.stem, "title": get("title"), "employer": get("company"), "city": get("city"), "state": get("state"),
            "part": get("employment_type") == "Part time", "pay": pay(j), "closes": get("expires")[:10],
            "rv": f.stem == "live-somewhere-new" and bool(RV.search(get("description"))),
        })
if not jobs:
    sys.exit("no jobs found")
rows = ",\n".join(json.dumps(list(j.values()), ensure_ascii=False, separators=(",", ":")) for j in jobs)
out.write_text(f'{{"built":"{today}","fields":{json.dumps(list(jobs[0]))},"rows":[\n{rows}\n]}}\n', encoding="utf-8")
print(len(jobs), "jobs,", sum(j["rv"] for j in jobs), "with RV sites")
