"""Collect public job listings from the chosen employers' own career sites.

Usage: python3 -I collect.py <source> <output folder>
Sources: sci firststudent vail starbucks lowes paylocity aramark
         addus compass jacksonhewitt comfortkeepers umich newsolutions
         delawarenorth
Writes <output folder>/<source>.jsonl, one normalised job per line.
Follows each site's robots.txt (checked 23 Dec 2026), including the crawl delays asked for
by Aramark (10 seconds) and Addus (2 seconds).
"""
import collections
import concurrent.futures as cf
import gzip
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (compatible; JobFeedBot/1.0)"
WORKERS = 4


def get(url, body=None, tries=3):
    headers = {"User-Agent": UA, "Accept": "application/json, text/html, */*"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=40) as r:
                time.sleep(0.2)
                data_in = r.read()
                if data_in[:2] == b"\x1f\x8b":
                    data_in = gzip.decompress(data_in)
                return data_in.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                return None
            time.sleep(5 * (attempt + 1))
        except OSError:
            time.sleep(5 * (attempt + 1))
    return None


def locs(text):
    return [html.unescape(u) for u in re.findall(r"<loc>\s*([^<\s]+)", text or "")]


def posting(page):
    for block in re.findall(r"<script[^>]*ld\+json[^>]*>(.*?)</script>", page or "", re.S):
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            return data
    return None


def from_posting(url, employer, source):
    page = get(url)
    d = posting(page)
    if not d:
        return None
    place = d.get("jobLocation") or {}
    if isinstance(place, list):
        place = place[0] if place else {}
    a = place.get("address") or {}
    country = a.get("addressCountry")
    if isinstance(country, dict):
        country = country.get("name")
    zipcode = a.get("postalCode") or ""
    if not a.get("addressRegion") and zipcode:
        near = re.search(r", ([A-Z]{2}) " + re.escape(zipcode), page)
        a["addressRegion"] = near.group(1) if near else ""
    return {
        "source": source, "id": f"{source}-{re.sub(r'[?].*', '', url).rstrip('/').split('/')[-1][:80]}",
        "title": html.unescape(d.get("title") or ""), "employer": employer, "url": url,
        "description": d.get("description") or "", "city": a.get("addressLocality") or "",
        "state": (a.get("addressRegion") or "").split(",")[0], "postcode": a.get("postalCode") or "",
        "country": country or "", "date": (d.get("datePosted") or "")[:10],
        "expires": (d.get("validThrough") or "")[:10], "type": d.get("employmentType"),
        "salary": d.get("baseSalary"),
    }


def many(fn, items):
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        return [r for r in pool.map(fn, items) if r]


def firststudent():
    urls = [u for u in locs(get("https://jobs.firststudentinc.com/sitemap.xml")) if "-US/" in u and "/jobs/view/" in u]
    print("firststudent US urls", len(urls), file=sys.stderr)
    return many(lambda u: from_posting(u, "First Student", "firststudent"), urls)


def vail():
    out = []
    root = ET.fromstring(get("https://jobs.vailresortscareers.com/sitemap.xml"))
    g = "{http://base.google.com/ns/1.0}"
    for it in root.iter("item"):
        parts = [p.strip() for p in (it.findtext(g + "location") or "").split(",")]
        out.append({
            "source": "vail", "id": "vail-" + (it.findtext(g + "id") or ""),
            "title": re.sub(r"\s*\([^()]*\)\s*$", "", it.findtext("title") or ""), "employer": it.findtext(g + "employer"),
            "url": it.findtext("link"), "description": html.unescape(it.findtext("description") or ""),
            "city": parts[0], "state": parts[1] if len(parts) > 2 else "", "postcode": "", "country": parts[-1],
            "date": "", "expires": it.findtext(g + "expiration_date") or "", "type": None, "salary": None,
        })
    return out


def spread(urls, key, limit):
    """Take jobs evenly across groups so no single place fills the page."""
    groups = collections.defaultdict(list)
    for u in urls:
        groups[key(u)].append(u)
    out = []
    while len(out) < limit and any(groups.values()):
        for k in sorted(groups):
            if groups[k] and len(out) < limit:
                out.append(groups[k].pop(0))
    return out


STATES = ("alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois "
          "indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri montana "
          "nebraska nevada new-hampshire new-jersey new-mexico new-york north-carolina north-dakota ohio oklahoma oregon "
          "pennsylvania rhode-island south-carolina south-dakota tennessee texas utah vermont virginia washington "
          "west-virginia wisconsin wyoming").split()


def starbucks():
    urls = locs(get("https://apply.starbucks.com/careers/sitemap.xml?domain=starbucks.com"))
    pat = re.compile(r"/job/\d+-barista-.*?-(%s)-united-states" % "|".join(sorted(STATES, key=len, reverse=True)))
    seen, us = set(), []
    for u in urls:
        m = pat.search(u)
        store = re.search(r"store-(\d+)", u)
        if m and store and store.group(1) not in seen:
            seen.add(store.group(1))
            us.append(u)
    print("starbucks US barista stores", len(us), file=sys.stderr)
    return many(lambda u: from_posting(u, "Starbucks", "starbucks"), spread(us, lambda u: pat.search(u).group(1), 800))


def lowes():
    urls = []
    for n in range(1, 9):
        urls += [u for u in locs(get(f"https://talent.lowes.com/us/en/sitemap{n}.xml")) if "/job/" in u]
    part = [u for u in urls if re.search(r"part-time", u, re.I) and not re.search(r"season|intern", u, re.I)]
    print("lowes urls", len(urls), "part-time", len(part), file=sys.stderr)
    jobs = many(lambda u: from_posting(u, "Lowe's", "lowes"), spread(part, lambda u: u.split("/")[-1], 2500))
    for j in jobs:
        j["id"] = "lowes-" + re.search(r"/job/([^/]+)", j["url"]).group(1)
    return jobs


def paylocity():
    out = []
    boards = [("Ofland Escalante", "232a6eb1-559b-4a2f-8156-623e9a6a5e7d/Ofland-Escalante"),
              ("Core Transit", "84b94097-4c70-4a9a-ac35-40d1c86db101/Eagle-Valley-Transportation-Authority")]
    for employer, path in boards:
        page = get("https://recruiting.paylocity.com/recruiting/jobs/All/" + path) or ""
        for jid in sorted(set(re.findall(r'"JobId":(\d+)', page))):
            job = from_posting(f"https://recruiting.paylocity.com/Recruiting/Jobs/Details/{jid}", employer, "paylocity")
            if job:
                out.append(job)
    return out


def aramark():
    base, seen = "https://careers.aramark.com", []
    page = get(base + "/jobs/lob/Parks-and-Destinations/") or ""
    for path in re.findall(r'href="(?:https://careers\.aramark\.com)?(/job/[^"]+)"', page):
        if path not in seen:
            seen.append(path)
    print("aramark parks urls", len(seen), file=sys.stderr)
    out = []
    for path in seen:
        time.sleep(10)
        job = from_posting(base + path, "Aramark Destinations", "aramark")
        if job:
            out.append(job)
    return out


def addus():
    urls = [u for u in locs(get("https://www.addusjobs.com/sitemap.xml"))
            if re.search(r"/job/\d+/(companion|homemaker|caregiver|home-care-aide|in-home-caregiver|home-companion)", u)]
    print("addus urls", len(urls), file=sys.stderr)

    def state(u):
        m = re.search(r"-us-([a-z]{2})-", u) or re.search(r"-([a-z]{2})-[0-9][^/]*/$", u)
        return m.group(1) if m else "zz"
    companion_first = sorted(urls, key=lambda u: not re.search("companion|homemaker", u))
    out = []
    for u in spread(companion_first, state, 260):
        time.sleep(2)
        job = from_posting(u, "Addus HomeCare", "addus")
        if job:
            out.append(job)
    return out


def compass():
    urls = []
    for index in locs(get("https://careers.compass-usa.com/sitemap.xml")):
        urls += [u for u in locs(get(index)) if "/job/" in u]
    urls = list(dict.fromkeys(urls))
    venue = [u for u in urls if re.search(r"arena|stadium|ballpark|usher|guest-services|concession|school", u, re.I)]
    part = [u for u in urls if u not in set(venue) and re.search(r"part-time", u, re.I)
            and re.search(r"food-service|cashier|utility|attendant|server|driver|host|barista|cater", u, re.I)]
    print("compass urls", len(urls), "venue or school", len(venue), "part-time", len(part), file=sys.stderr)
    return many(lambda u: from_posting(u, "Compass Group", "compass"), venue + part)


def jacksonhewitt():
    base, seen = "https://jackson-hewitt-careers.careerplug.com", {}
    for n in range(1, 80):
        page = get(f"{base}/jobs?page={n}") or ""
        found = re.findall(r'href="(?:https://jackson-hewitt-careers\.careerplug\.com)?(/jobs/\d+)[^"]*"[^>]*>(.*?)</a>', page, re.S)
        if not found:
            break
        for path, text in found:
            seen[path] = seen.get(path, "") + re.sub(r"<[^>]+>|\s+", " ", text)
    wanted = [p for p, t in seen.items() if re.search(r"experienc|senior|enrolled|cpa|remote", t, re.I)]
    print("jacksonhewitt urls", len(seen), "experienced", len(wanted), file=sys.stderr)
    return many(lambda p: from_posting(base + p, "Jackson Hewitt", "jacksonhewitt"), wanted)


CAMPUS = re.compile(r"librar|office|admin|event|ground|garden|museum|galler|mail|dining|food|housing|attendant|usher|ticket|guest|"
                    r"clerk|driver|coordinator|recept|theat|store|shop|custod|housekeep|visitor|conference|alumni|advis|support", re.I)


def comfortkeepers():
    base, seen = "https://www.comfortkeepers.jobs", {}
    pages = many(lambda n: get(f"{base}/jobs/?page={n}"), range(1, 107))
    for page in pages:
        parts = re.split(r'href="(/jobs/[0-9a-f-]{32,36}/)', page)
        for path, card in zip(parts[1::2], parts[2::2]):
            seen.setdefault(path, re.sub(r"<[^>]+>|\s+", " ", card[:2500]))
    wanted = [p for p, t in seen.items() if re.search(r"caregiver|companion|homemaker", t, re.I)
              and not re.search(r"overnight|live-in|\bRN\b|\bLPN\b", t, re.I)]
    # The list moves while we page through it, so some open jobs are missed. Ask for the ones we already carry
    # by name: a closed job answers 404 and drops out.
    try:
        with open("feeds/companion-care-jobs.xml", encoding="utf-8") as f:
            wanted += sorted(set(re.findall(r"comfortkeepers\.jobs(/jobs/[0-9a-f-]{32,36}/)", f.read())) - set(wanted))
    except FileNotFoundError:
        pass
    print("comfortkeepers urls", len(seen), "wanted", len(wanted), file=sys.stderr)
    return many(lambda p: from_posting(base + p, "Comfort Keepers", "comfortkeepers"), wanted)


CLINICAL = re.compile(r"nurse|patient|clinic|physician|profess|surg|medic|pharm|anesth|therap|postdoc|fellow|intern\b|student|"
                      r"research|instructor|lecturer|engineer|developer|radiol|dent|tech(nician|nologist)?\b|phleb|stu\b", re.I)


def umich():
    base, urls = "https://careers.umich.edu", []
    for kind in ("P", "F"):
        for n in range(0, 40):
            found = re.findall(r'href="(/job_detail/\d+/[^"]+)"', get(f"{base}/browse-jobs/positions/{kind}?page={n}") or "")
            if not found:
                break
            urls += found
    urls = list(dict.fromkeys(urls))
    wanted = [u for u in urls if CAMPUS.search(u) and not CLINICAL.search(u.replace("-", " "))]
    print("umich urls", len(urls), "wanted", len(wanted), file=sys.stderr)

    def one(path):
        page = get(base + path) or ""
        body = re.search(r'field_job_description">(.*?)<h2[^>]*>\s*(?:<[^>]+>)*\s*Job Detail', page, re.S)
        flat = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
        begin = re.search(r"Posting Begin/End Date (\d+)/(\d+)/(\d{4}) - (\d+)/(\d+)/(\d{4})", flat)
        place = re.search(r"Work Location .{0,60}?(Ann Arbor|Dearborn|Flint|Detroit|Pellston|Lansing|Grand Rapids|Ypsilanti|Livonia|Northville|Brighton|Chelsea|Canton), ([A-Z]{2}) Modes", flat)
        title = re.search(r"<h1>\s*(?:<[^>]+>)*([^<]+)", page)
        hours = re.search(r"Full/Part Time (Full|Part)-Time", flat)
        if not (body and begin and place and title):
            return None
        m, d, y, m2, d2, y2 = begin.groups()
        return {
            "source": "umich", "id": "umich-" + path.split("/")[2], "title": html.unescape(title.group(1)).strip(),
            "employer": "University of Michigan", "url": base + path, "description": body.group(1), "city": place.group(1),
            "state": place.group(2), "postcode": "", "country": "US", "date": f"{y}-{int(m):02}-{int(d):02}",
            "expires": f"{y2}-{int(m2):02}-{int(d2):02}", "type": hours and hours.group(1) + " time", "salary": None,
        }
    return many(one, wanted)


def newsolutions():
    page = get("https://newsolutions.acquiretm.com/home.aspx") or ""
    ids = sorted(set(re.findall(r"job_details_clean\.aspx\?ID=(\d+)", page)))
    print("newsolutions urls", len(ids), file=sys.stderr)
    out = []
    for i in ids:
        job = from_posting(f"https://newsolutions.acquiretm.com/job_details_clean.aspx?ID={i}", "NEW Solutions", "newsolutions")
        if job:
            job["id"] = f"newsolutions-{i}"
            out.append(job)
    return out


def delawarenorth():
    base = ("https://jobsapi-google.m-cloud.io/api/job/search?pageSize=100&companyName="
            "companies%2Fe4ff9e54-3b15-487d-b2e6-ff44ed5f54d1&offset=")
    out, offset, total = {}, 0, None
    while total is None or offset < total:
        page = json.loads(get(base + str(offset)) or "{}")
        total = total or page.get("totalHits", 0)
        for r in page.get("searchResults", []):
            j = r["job"]
            out[j["id"]] = {
                "source": "delawarenorth", "id": f"delawarenorth-{j['ref']}", "title": j["title"], "employer": "Delaware North",
                "url": j["url"], "description": j["description"] or "", "city": j["primary_city"] or "",
                "state": j["primary_state"] or "", "postcode": j["primary_zip"] or "", "country": j["primary_country"] or "",
                "date": (j["open_date"] or "")[:10], "expires": "", "type": j["job_type"], "salary": j["salary"],
                "unit": j.get("business_unit") or "", "venue": j.get("store_id") or "",
            }
        offset += 100
    print("delawarenorth listed", total, file=sys.stderr)
    return list(out.values())


def from_markdown(text):
    out, items = [], []
    for block in re.split(r"\n\s*\n", text):
        line = html.escape(re.sub(r"\s+", " ", block).strip(), quote=False)
        line = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", line)
        if line.startswith(("+ ", "* ", "- ")):
            items += [i for i in re.split(r"(?:^|\s)[+*-] ", line) if i.strip()]
            continue
        if items:
            out.append("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
            items = []
        if line:
            out.append(f"<p>{line}</p>")
    if items:
        out.append("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
    return "".join(out)


def sci():
    urls = [u for u in locs(get("https://jobs.sci-corp.com/sitemaps/jobs_1.xml"))
            if re.search(r"/(funeral-(service|attendant|services-assistant)|greeter|receptionist|driver|family-service-assistant)[^/]*/", u)
            and not re.search(r"director|arranger|sales", u)]
    print("sci urls", len(urls), file=sys.stderr)

    def one(url):
        text = get("https://microsites.dejobs.org/jobs-sci-corp-com/data/" + url.rstrip("/").split("/")[-2] + ".json")
        if not text or not text.lstrip().startswith("{"):
            return None
        d = json.loads(text)
        return {
            "source": "sci", "id": "sci-" + url.rstrip("/").split("/")[-2], "title": d.get("title_exact") or d.get("title") or "",
            "employer": "Dignity Memorial (SCI)", "url": url, "description": from_markdown(d.get("description") or ""),
            "city": d.get("city") or "", "state": d.get("state") or "", "postcode": "", "country": d.get("country") or "",
            "date": (d.get("date_new") or "")[:10], "expires": "", "type": None, "salary": None,
        }
    return many(one, urls)


if __name__ == "__main__":
    name, folder = sys.argv[1], sys.argv[2]
    jobs = {"sci": sci, "firststudent": firststudent, "vail": vail, "starbucks": starbucks,
            "lowes": lowes, "paylocity": paylocity, "aramark": aramark, "addus": addus,
            "compass": compass, "jacksonhewitt": jacksonhewitt, "comfortkeepers": comfortkeepers,
            "umich": umich, "newsolutions": newsolutions,
            "delawarenorth": delawarenorth}[name]()
    with open(f"{folder}/{name}.jsonl", "w") as f:
        for j in jobs:
            f.write(json.dumps(j) + "\n")
    print(name, "saved", len(jobs), file=sys.stderr)
