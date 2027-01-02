"""Collect public job listings from the chosen employers' own career sites.

Usage: python3 -I collect.py <source> <output folder>
Sources: sci firststudent vail starbucks lowes paylocity aramark
         addus compass jacksonhewitt comfortkeepers umich newsolutions
         delawarenorth davidsbridal wegmans colorado umasslowell
         governmentjobs kempersports erickson
Writes <output folder>/<source>.jsonl, one normalised job per line.
Follows each site's robots.txt (checked 23 Dec 2026), including the crawl delays asked for
by Aramark (10 seconds) and Addus (2 seconds).
"""
import collections
import csv
import datetime
import concurrent.futures as cf
import gzip
import html
import http.client
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (compatible; JobFeedBot/1.0)"
WORKERS = 4


def get(url, body=None, tries=3, accept="application/json, text/html, */*"):
    headers = {"User-Agent": UA, "Accept": accept}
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
        except (OSError, http.client.HTTPException):
            time.sleep(5 * (attempt + 1))
    return None


def locs(text):
    return [html.unescape(u) for u in re.findall(r"<loc>\s*([^<\s]+)", text or "")]


def posting(page):
    for block in re.findall(r"<script[^>]*ld(?:\+|&#x2B;)json[^>]*>(.*?)</script>", page or "", re.S):
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            return data
    return None


def from_posting(url, employer, source, page=None):
    page = page or get(url)
    d = posting(page)
    if not d:
        return None
    place = d.get("jobLocation") or {}
    if isinstance(place, list):
        place = place[0] if place else {}
    a = place.get("address") or {} if isinstance(place, dict) else str(place)
    if isinstance(a, list):
        a = a[0] if a else {}
    if isinstance(a, str):  # "Castro Valley, CA"
        near = re.search(r"([^,]+), ([A-Z]{2})\b", a)
        a = {"addressLocality": near.group(1).strip(), "addressRegion": near.group(2)} if near else {}
    country = a.get("addressCountry")
    if isinstance(country, dict):
        country = country.get("name")
    zipcode = a.get("postalCode") or ""
    if not a.get("addressRegion") and zipcode:
        near = re.search(r", ([A-Z]{2}) " + re.escape(zipcode), page)
        a["addressRegion"] = near.group(1) if near else ""
    return {
        "source": source, "id": f"{source}-{re.sub(r'[?].*', '', url).rstrip('/').split('/')[-1][:80]}",
        "title": html.unescape(d.get("title") or ""), "url": url,
        "employer": employer or html.unescape((d.get("hiringOrganization") or {}).get("name") or "").strip().removesuffix(" I"),
        "description": d.get("description") or "",
        "city": {"YNP": "Yellowstone National Park", "SAN PEDRO": "San Antonio" if employer == "Municipal Golf Association" else "San Pedro"}.get(a.get("addressLocality"), a.get("addressLocality") or ""),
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


def known(part_of_url):
    """Adverts already in our feeds: a sitemap can leave out a job whose page is still open."""
    found = []
    for f in sorted((pathlib.Path(__file__).parent / "feeds").glob("*.xml")):
        found += [html.unescape(u) for u in re.findall(r"<url>(.*?)</url>", f.read_text()) if part_of_url in u]
    return found


def lowes():
    urls = []
    for n in range(1, 9):
        urls += [u for u in locs(get(f"https://talent.lowes.com/us/en/sitemap{n}.xml")) if "/job/" in u]
    part = [u for u in urls if re.search(r"part-time", u, re.I) and not re.search(r"season|intern", u, re.I)]
    part = list({re.search(r"/job/([^/]+)", u).group(1): u for u in part + known("talent.lowes.com/")}.values())
    print("lowes urls", len(urls), "part-time", len(part), file=sys.stderr)
    jobs = many(lambda u: from_posting(u, "Lowe's", "lowes"), spread(part, lambda u: u.split("/")[-1], 2500))
    for j in jobs:
        j["id"] = "lowes-" + re.search(r"/job/([^/]+)", j["url"]).group(1)
    return jobs


def paylocity():
    """Small employers on Paylocity: (name, board, which titles to take)."""
    boards = [
        ("Ofland Escalante", "232a6eb1-559b-4a2f-8156-623e9a6a5e7d/Ofland-Escalante", ""),
        ("Core Transit", "84b94097-4c70-4a9a-ac35-40d1c86db101/Eagle-Valley-Transportation-Authority", ""),
        ("Security National", "9a4020ea-da6d-42ca-b6cc-969357f7c2f6/Security-National-Financial-Corporation", r"funeral (assistant|home transport)"),
        ("Fairmount Memorial Association", "45c1379d-572d-4f22-8ebc-d63525dd4604/Fairmount-Memorial-Association", r"funeral|usher"),
        ("Everstory Partners", "2675e266-dbb2-413d-8f11-ff8712c88fa1/Everstory-Partners", r"funeral attendant"),
        ("Snake River Sporting Club", "3dfd571c-5f15-447f-9fdf-58fc4eadc8eb/Snake-River-Sporting-Club", ""),
        ("Cogir Senior Living", "2aa7b2c9-a8ae-41e4-adb4-2a709c95429e/Cogir-Management-USA-Inc", r"concierge|receptionist|front desk|dining (room )?(server|host)|\bhost(ess)?\b"),
        ("Sunnyside Communities", "913c05c1-0014-454d-9cd8-841a5907f671/Sunnyside-Presbyterian-Home", r"concierge|receptionist|front desk|server"),
        ("Williamsburg Landing", "f54fb39b-ac4c-43e7-aff2-ca6d8a46093f/Williamsburg-Landing-Inc", r"concierge|receptionist|front desk|server"),
        ("CiminoCare", "889e102c-3a6a-4a65-b64b-c7c347f656f3/CiminoCare", r"concierge|receptionist|front desk|server"),
        ("Western Golf Properties", "19388e47-8b36-4566-8357-dd1e807ac716/Western-Golf-Properties", r"player|starter|marshal|outside serv|golf shop|cart|range"),
        ("Yellowstone Forever", "c57a804e-372b-48bd-b881-0e521bfaac56/Yellowstone-Forever", r"park store|warehouse|delivery"),
        ("Rock Creek Cattle Company", "b3c677b9-83dc-473b-8364-44dda443ee6e/Rock-Creek-Cattle-Company", ""),
        ("Desert Highlands", "0bc4bf7c-2f6d-4f2d-b1a5-69597ea6f240/THE-DESERT-HIGHLANDS-ASSOCIATION", r"golf player"),
        ("Cherry Hills Country Club", "353cf663-098d-4a71-a90a-8c485cfa5137/CHERRY-HILLS-COUNTRY-CLUB", r"golf outside"),
        ("LedgerLogix", "e29c37bf-da2e-4a0f-944a-7929b644f97e/LedgerLogix-a-TP4-Advisors-Inc-Company", r"bookkeep"),
        # One board for many parishes and Catholic schools around Orlando: each ad names its own employer.
        (None, "0e555ce1-3014-41b1-81d6-b2aa90e64eb1/Z-Do-Not-Use", r"substitute teacher|bus driver|after ?care|extended day|teacher (assistant|aide)|kitchen aid|bookkeeper"),
        # The same for parishes and Catholic schools around San Antonio.
        (None, "e516bb57-f9aa-4037-a9db-559136397a5e/Archdiocese-of-San-Antonio", r"substitute (pool|teacher|school nurse|admin)|after ?school care|instructional assistant|bus driver|bookkeeper"),
        # And Austin, Memphis, and a board shared by many parishes and schools without its own name.
        (None, "06701394-e13b-4fba-97f2-6e59451468ba", r"substitute|bus driver|\baide\b|bookkeeper"),
        (None, "5d18d74e-7e09-484d-90de-5b7781f6cd40", r"substitute|bus driver|\baide\b|bookkeeper"),
        (None, "b181f77f-0432-453f-b229-869d786bb46c/Available-Positions", r"substitute|bus driver|\baide\b|after ?care|bookkeeper"),
        (None, "b860a030-214c-4a77-9981-fa88facd11f3", r"substitute|bus driver|\baide\b|after ?care|bookkeeper"),  # Rockford
        (None, "3b2c6269-8728-4475-9b6f-a60511dcbb26", r"substitute|bus driver|\baide\b|after ?care aide|bookkeeper"),  # Jefferson City
        ("La Gorce Country Club", "404ffc07-6842-47aa-be2e-272b9bf71abd/La-Gorce-Country-Club", r"golf operations"),
        ("Country Club of Detroit", "06b6e42c-ac72-4769-8cf6-b8c29c597bdc/Country-Club-of-Detroit", r"host"),
        ("Fox Chapel Golf Club", "2d1bba13-6a3e-4835-b789-a82c31be2bd7/Fox-Chapel-Golf-Club", r"host|receptionist"),
        ("Seabreeze Management Company", "c186837b-c3f7-4e2a-b409-65b726466b00/Seabreeze-Management-Company", r"\bhost\b|front desk (assoc|conc)|golf course outside"),
        ("Hollytree Country Club", "9ffb552f-bb54-4983-8923-3532bc588202/Hollytree-Country-Club-LLC", r"golf outside"),
        ("Municipal Golf Association", "dbce50d6-ed2c-4394-8e7c-c73a11688e41/Municipal-Golf-Association", r"pro shop|outside operations"),
        ("Best Cleaners", "2046ec26-e176-4198-8af4-99fc5cc3bb67/Best-Cleaners", r"tailor|seamst"),
    ]
    wanted = []
    for employer, path, titles in boards:
        page = get("https://recruiting.paylocity.com/recruiting/jobs/All/" + path) or ""
        found = re.findall(r'"JobId":(\d+),"JobTitle":"([^"]*)".{0,200}?"PublishedDate":"(\d{4}-\d\d-\d\d)', page)
        wanted += [(employer, jid, date) for jid, title, date in sorted(set(found)) if re.search(titles, title, re.I)]
    print("paylocity urls", len(wanted), file=sys.stderr)

    def one(w):
        url = f"https://recruiting.paylocity.com/Recruiting/Jobs/Details/{w[1]}"
        page = get(url)
        job = from_posting(url, w[0], "paylocity", page)
        hours = re.search(r"Job Type\s*(?:<[^>]+>\s*)+((?:Full|Part)-time)", page or "")
        pays = re.search(r"Salary Description\s*(?:<[^>]+>\s*)+(\$[^<]{4,60})", page or "")
        if job and pays and pays.group(1).strip() not in job["description"]:
            job["description"] += f"<p>Pay: {pays.group(1).strip()}</p>"
        if job and hours:
            job["type"] = hours.group(1)
        if job and not w[0] and not job["employer"]:
            return None
        return job and {**job, "date": w[2], "board": "" if w[0] else "schools"}  # the board shows when the employer last published it
    return many(one, wanted)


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
    # Most of the 2,500 listings are over a year old, and build.py drops those, so read the newest first.
    newest = sorted(urls, key=lambda u: -int(re.search(r"/job/(\d+)/", u).group(1)))
    out = []
    for u in spread(newest, state, 260):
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


def plain(page):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def day(text, pattern):
    try:
        return time.strftime("%Y-%m-%d", time.strptime(text.strip(), pattern))
    except (AttributeError, ValueError):
        return ""


def davidsbridal():
    """Sewing jobs. The adverts carry no posting date, so it stays empty."""
    urls = [u for u in locs(get("https://jobs.davidsbridal.com/sitemap.xml"))
            if re.search(r"/details/\d+/[^/]*(seamstress|alterations-(sewing|specialist)|tailor)", u, re.I)]
    print("davidsbridal urls", len(urls), file=sys.stderr)

    def one(url):
        page = get(url) or ""
        title = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
        place = re.search(r">Location</dt>\s*<dd[^>]*>\s*([A-Z]{2}) - ([^<]+)</dd>", page)
        body = re.search(r"Back to results</a>(.*?)<a href=\"[^\"]*/apply\"", page, re.S)
        if not (title and place and body):
            return None
        return {
            "source": "davidsbridal", "id": "davidsbridal-" + url.split("/details/")[1].split("/")[0],
            "title": plain(title.group(1)), "employer": "David's Bridal", "url": url, "description": body.group(1),
            "city": html.unescape(place.group(2)).strip(), "state": place.group(1), "postcode": "", "country": "",
            "date": "", "expires": "", "type": None, "salary": None,
        }
    return many(one, urls)


def wegmans():
    urls = [u for u in locs(get("https://jobs.wegmans.com/sitemap.xml")) if "/job/" in u]
    wanted = [u for u in urls if not re.search(r"overnight|manager|supervisor|mechanic|technician|driver|intern|security|part-time-jobs", u)]
    print("wegmans urls", len(urls), "wanted", len(wanted), file=sys.stderr)

    def one(url):
        page = get(url)
        job = from_posting(url, "Wegmans", "wegmans", page)
        pay = re.search(r"<dt>(?:Starting )?Pay</dt>\s*<dd>\s*(\$[\d.]+(?: - \$[\d.]+)?) / hour", page or "")
        if job and pay:  # shown beside the advert, not in its text
            job["description"] = f"<p>Starting pay: {pay.group(1).replace(' - ', ' to ')} per hour</p>" + job["description"]
        if job:
            job["title"] = re.sub(r"\s*[-–]?\s*\$.*", "", job["title"])
        return job
    return many(one, wanted)


ACADEMIC = re.compile(CLINICAL.pattern + r"|faculty|post ?doc|scientist|lectur|coach|director|manager|dean|chair|scholar", re.I)


def colorado():
    base, urls = "https://jobs.colorado.edu/jobs/SearchJobs/?jobOffset=", []
    for offset in range(0, 500, 25):
        found = re.findall(r'href="(https://jobs\.colorado\.edu/jobs/JobDetail/[^"?]+/\d+)"', get(base + str(offset)) or "")
        if not set(found) - set(urls):
            break
        urls += found
    urls = list(dict.fromkeys(urls))
    wanted = [u for u in urls if not ACADEMIC.search(u.split("/")[-2].replace("-", " "))]
    print("colorado urls", len(urls), "wanted", len(wanted), file=sys.stderr)

    def one(url):
        page = get(url) or ""
        facts = {plain(k).rstrip(":"): plain(v) for k, v in
                 re.findall(r'fieldSetLabel">(.*?)</p>\s*<div class="fieldSetValue"[^>]*>(.*?)</div>', page, re.S)}
        title = re.search(r"<title>\s*(.*?)\s*</title>", page, re.S)
        parts = re.findall(r'accordion__header">(.*?)</h3>\s*<div itemprop="description"[^>]*>(.*?)(?=<div class="js-accordion__panel|</section|<footer)', page, re.S)
        if not (title and parts) or "Temporary" in facts.get("Employment Type", ""):
            return None
        return {
            "source": "colorado", "id": "colorado-" + url.split("/")[-1], "title": plain(title.group(1)),
            "employer": "University of Colorado Boulder", "url": url,
            "description": "".join(f"<h3>{plain(h)}</h3>{b}" for h, b in parts if "Contact" not in plain(h)),
            "city": facts.get("City", ""), "state": facts.get("State", ""), "postcode": "", "country": "US",
            "date": day(facts.get("Date Posted"), "%d-%b-%Y"), "expires": day(facts.get("Posting Close Date"), "%d-%b-%Y"),
            "type": facts.get("Schedule", ""), "salary": None,
        }
    return many(one, wanted)


# Universities whose Workday site allows robots, answers this collector without a robot check (addresses on wd1 and wd5, and Carnegie Mellon,
# ask for one, so leave them out), and whose adverts promise staff free classes themselves:
# name, address, site, state, and where the work is (text in the advert's location, then the town; "" is the rest).
WORKDAY = [
    ("Xavier University", "xavier.wd108", "XavierCareers", "OH", {"Cincinnati": "Cincinnati"}),
    ("Saint Leo University", "saintleo.wd503", "SLU", "FL", {"University Campus": "Saint Leo"}),
    ("Seattle University", "seattleu.wd108", "SeattleUJobs", "WA", {"": "Seattle"}),
    ("Dickinson College", "dickinson.wd108", "Jobs", "PA", {"": "Carlisle"}),
    ("Vermont State University", "vsc.wd108", "VTSU", "VT", {"Lyndon": "Lyndonville", "Johnson": "Johnson", "Castleton": "Castleton", "Randolph": "Randolph Center"}),
]
FREE_CLASSES = re.compile(r"tuition (remission|waiver|fee waiver|benefits?)|free tuition|100% paid tuition", re.I)
FAMILY_ONLY = re.compile(r"(free tuition|tuition (remission|waiver|benefits?)) for (eligible )?(dependents|children)", re.I)
SHORT = re.compile(r"\b(temp|temporary|casual|seasonal|on[- ]call|pool|adjunct|work[- ]study|resident assistant|contingent|accepting applications)\b", re.I)


def workday():
    jobs = []
    for name, host, site, state, towns in WORKDAY:
        urls = [u for u in locs(get(f"https://{host}.myworkdayjobs.com/{site}/siteMap.xml")) if "/job/" in u]
        words = lambda u: re.sub(r"[-_]+", " ", u.split("/")[-1])
        wanted = [u for u in urls if CAMPUS.search(words(u)) and not ACADEMIC.search(words(u)) and not SHORT.search(words(u))]

        def one(url):
            page = get(url, accept="text/html") or ""
            j = from_posting(url, name, "workday", page) if page else None
            if not j or SHORT.search(j["title"]) or not FREE_CLASSES.search(plain(j["description"])) or FAMILY_ONLY.search(plain(j["description"])):
                return None
            place = html.unescape(j["city"])
            j["place"] = place
            j["city"] = next((town for key, town in towns.items() if key in place), None)
            j["state"], j["id"], j["country"] = state, f"workday-{host.split('.')[0]}-{url.rsplit('_', 1)[-1]}", "US"
            return j
        got = many(one, wanted)
        print("workday", name, "urls", len(urls), "wanted", len(wanted), "kept", len(got), file=sys.stderr)
        jobs += got
    return jobs


def careersite(source, employer, sitemap, wanted, number, skip=r"(?!)"):
    """An employer's own career site: every advert in its sitemap whose address matches, read one by one."""
    first = locs(get(sitemap, accept="*/*"))
    parts = [u for u in first if re.search(r"\.xml|sitemap", u)]
    urls = [u for part in parts for u in locs(get(part, accept="*/*"))] if len(parts) > len(first) / 2 else first
    urls = list(dict.fromkeys(urls))
    chosen = [u for u in urls if re.search(wanted, u, re.I) and not re.search(skip, u, re.I)]
    print(source, "urls", len(urls), "wanted", len(chosen), file=sys.stderr)
    jobs = many(lambda u: from_posting(u, employer, source, get(u, accept="text/html") or " "), chosen)
    for j in jobs:
        j["id"] = f"{source}-{re.search(number, j['url']).group(1)}"
    return jobs


NOT_BOSS = r"manager|supervisor|director|lead\b|specialist-[iv]+\b"


def crackerbarrel():  # every advert says part-timers can have health insurance from day one
    return careersite("crackerbarrel", "Cracker Barrel", "https://careers.crackerbarrel.com/sitemap_index.xml",
                      r"/job/(host|retail-sales|guest-services-and-sales)/", r"/([^/]+)/?$")


def michaels():
    return careersite("michaels", "Michaels", "https://careers.michaels.com/us/en/sitemap_index.xml",
                      r"/job/.*(framer|framing|host|team-member|cashier|sales|event)", r"/job/([^/]+)/", NOT_BOSS + r"|full-time|/FT-|truck|stock|replen|midnight|overnight")


def truist():  # every advert says people working 20 hours or more a week are eligible for benefits
    return careersite("truist", "Truist", "https://careers.truist.com/us/en/sitemap_index.xml",
                      r"/job/.*(teller|universal-banker)", r"/job/([^/]+)/", NOT_BOSS + r"|branch-leader")


def pnc():  # adverts list medical cover among the options for part-time staff
    return careersite("pnc", "PNC Bank", "https://careers.pnc.com/global/en/sitemap_index.xml",
                      r"/job/.*(teller|branch-banker|universal-banker)", r"/job/([^/]+)/", NOT_BOSS + r"|full-time")


def redsox():
    """Fenway Park's own job list on Lever, which offers it openly for reading."""
    jobs = []
    for j in json.loads(get("https://api.lever.co/v0/postings/redsox?mode=json") or "[]"):
        if re.search(r"usher|greeter|ticket taker|ticket (operations|services) rep|guest|fan (services|&)|event staff|retail", j["text"], re.I):
            lists = "".join(f"<p><strong>{x['text']}</strong></p><ul>{x['content']}</ul>" for x in j.get("lists", []))
            jobs.append({"source": "redsox", "id": "redsox-" + j["id"], "title": re.sub(r"^20\d\d ", "", j["text"]), "url": j["hostedUrl"],
                         "employer": "Boston Red Sox", "description": j["description"] + lists + j.get("additional", ""), "city": "Boston", "state": "MA",
                         "postcode": "", "country": "US", "date": str(datetime.date.fromtimestamp(j["createdAt"] / 1000)), "expires": "", "type": "Part time", "salary": None})
    print("redsox", len(jobs), file=sys.stderr)
    return jobs


def brightspring():
    """All Ways Caring HomeCare and its sister companies. The page's data has one line; the full advert is in the page itself."""
    urls = [u for u in locs(get("https://careers.brightspringhealth.com/sitemap.xml", accept="*/*"))
            if re.search(r"/jobs/[^/]*(caregiver|companion|homemaker|home-care-aide|prn|per-diem|part-time)", u)
            and not re.search(r"manager|supervisor|coordinator|director|rehab-tech|behavior|youth|assistant|dsp|certified-(caregiver|nurs)|overnight|live-in", u)]
    print("brightspring urls", len(urls), file=sys.stderr)

    def one(u):
        page = get(u, accept="text/html") or " "
        job = from_posting(u, None, "brightspring", page)
        parts = re.findall(r'<h2 class="heading-style-h\d">([^<]*)</h2></div><div class="text-rich-text w-richtext">(.*?)</div></div>', page, re.S)
        if not job or not parts:
            return None
        paid = (job["salary"] or {}).get("value") or {}
        low, high = (float(paid.get(k) or 0) for k in ("minValue", "maxValue"))
        line = f"<p>Pay: ${low:.2f}" + (f" to ${high:.2f}" if high > low else "") + " per hour</p>" if paid.get("unitText") == "Hourly" and low else ""
        return {**job, "id": "brightspring-" + re.search(r"-(20\d\d-\d+)", u).group(1), "description": line + "".join(f"<h3>{h}</h3>{b}" for h, b in parts)}
    return many(one, urls)


def kelly():  # Kelly Education finds substitute teachers for school districts
    return careersite("kelly", "Kelly Education", "https://www.mykelly.com/sitemap.xml",
                      r"/job/.*(substitut|sub-teacher)", r"/job/(\d+)", r"manager|recruiter|coordinator|nurse|custod")


def elara():
    return careersite("elara", "Elara Caring", "https://careers.elara.com/us/en/sitemap_index.xml",
                      r"/job/.*(per-?diem|prn|part-?time)", r"/job/([^/]+)/", NOT_BOSS + r"|aide|attendant|CNA")


def enterprise():
    """Car delivery drivers. The site builds each advert in the browser, so tools/render.js opens it there."""
    urls = [u for u in locs(get("https://jobs.enterprise.com/sitemap.xml", accept="*/*")) if u.endswith(".xml")] or ["https://jobs.enterprise.com/sitemap.xml"]
    urls = list(dict.fromkeys(u for part in urls for u in locs(get(part, accept="*/*")) if re.search(r"driver[^/]*/[0-9A-F]{32}/job", u)
                              and not re.search(r"cdl|/dot-|sales|manager|mechanic|full-t", u)))
    print("enterprise urls", len(urls), file=sys.stderr)
    done = subprocess.run(["node", "tools/render.js"], input="\n".join(urls), capture_output=True, text=True).stdout
    jobs = []
    for line in done.splitlines():
        row = json.loads(line)
        job = from_posting(row["url"], "Enterprise Mobility", "enterprise", '<script type="application/ld+json">' + row["ld"] + "</script>")
        if job:
            jobs.append({**job, "id": "enterprise-" + row["url"].split("/")[-3]})
    return jobs


def nationalexpress():
    jobs = careersite("nationalexpress", None, "https://careers.summitllc.com/us/en/sitemap_index.xml",
                      r"school-(bus|van)-driver|bus-(assistant|monitor|aide|attendant)", r"/job/([^/]+)/", NOT_BOSS)
    for j in jobs:  # one company, two names; the advert says which
        j["employer"] = "Durham School Services" if "Durham School Services" in j["description"] else "Summit School Services"
    return jobs


CARE = r"companion|caregiver|homemaker|personal-care|home-care-aide|nurse|\brn\b|\blpn\b|\blvn\b|therap|patholog|social-work"


def brightstar():
    return careersite("brightstar", "BrightStar Care", "https://careers.brightstarcare.com/sitemap_index.xml",
                      r"job-detail-.*(" + CARE + ")", r"job-detail-(\d+)", NOT_BOSS + r"|nurs(e|ing)-assistant|new-grad")


def bayada():
    return careersite("bayada", "BAYADA Home Health Care", "https://jobs.bayada.com/sitemap.xml",
                      r"/en/jobs/.*(" + CARE + ")", r"/jobs/(\d+)/", NOT_BOSS + r"|nurs(e|ing)-assistant|new-grad|residency|volunteer|intern")


CARE_BOARDS = ["hcaoa-careers", "hce-careers", "firstlight-careers", "qualicare-careers"]


def careerplug():
    """Home care agencies' own adverts, on the Home Care Association of America's board and three franchise boards; each names its agency."""
    wanted = {}
    for board in CARE_BOARDS:
        for n in range(1, 200):
            page = get(f"https://{board}.careerplug.com/jobs?page={n}", accept="text/html") or ""
            rows = re.findall(r'href="/jobs/(\d+)"[^>]*>.*?class="name">([^<]*)<.*?Location:</span>\s*([^<]*?)\s*</div>.*?Post Date:</span>\s*(\d\d)-(\d\d)-(\d\d)', page, re.S)
            if not rows:
                break
            for number, title, place, m, d, y in rows:
                posted = f"20{y}-{m}-{d}"
                if posted >= str(datetime.date.today() - datetime.timedelta(days=150)) and re.search(r"companion|caregiver|homemaker|personal care|home ?care aide", title, re.I) \
                        and not re.search(r"\b(CNA|HHA|certified|nurse|live[- ]in|overnight|manager|coordinator|director)\b", title, re.I):
                    wanted[number] = posted
        print("careerplug", board, "wanted so far", len(wanted), file=sys.stderr)

    def one(item):
        url = f"https://app.careerplug.com/jobs/{item[0]}"
        job = from_posting(url, None, "careerplug", get(url, accept="text/html") or " ")
        return job and {**job, "id": f"careerplug-{item[0]}", "date": item[1], "description": html.unescape(job["description"])}
    return many(one, wanted.items())


def umasslowell():
    """Not in refresh.sh since Dec 31, 2026: the site began asking visitors to prove they're people, and we don't work around that."""
    base, paths = "https://explorejobs.uml.edu", []
    for n in range(1, 20):
        found = re.findall(r'href="(/en-us/job/\d+/[^"]*)"', get(f"{base}/en-us/listing/?page={n}&page-items=20") or "")
        if not set(found) - set(paths):
            break
        paths += found
    paths = list(dict.fromkeys(paths))
    wanted = [p for p in paths if not ACADEMIC.search(p.split("/")[-1].replace("-", " ")) and "temporary" not in p]
    print("umasslowell urls", len(paths), "wanted", len(wanted), file=sys.stderr)

    def one(path):
        page = get(base + path) or ""
        title = re.search(r"<h2[^>]*>(.*?)</h2>", page[max(page.find('id="job-content"'), 0):], re.S)
        body = re.search(r'<div id="job-details">(.*?)<div id="job-mail"', page, re.S)
        head = plain(page[max(page.find('id="job-content"'), 0):page.find('<div id="job-details">')])
        # Free classes go to benefited staff only.
        if not (title and body and re.search(r"Benefit Status: Benefited", head) and "UMass Lowell" in head):
            return None
        opened = re.search(r"Applications Open: (\w{3} \d{1,2} \d{4})", head)
        closes = re.search(r"Applications Close: (\w{3} \d{1,2} \d{4})", head)
        kind = re.search(r"Position type: .{0,40}?(Full|Part) Time", head)
        return {
            "source": "umasslowell", "id": "umasslowell-" + path.split("/")[3], "title": plain(title.group(1)),
            "employer": "UMass Lowell", "url": base + path, "description": body.group(1).split("Back to search results")[0], "city": "Lowell",
            "state": "MA", "postcode": "", "country": "US", "date": day(opened and opened.group(1), "%b %d %Y"),
            "expires": day(closes and closes.group(1), "%b %d %Y"), "type": kind and kind.group(1) + " time", "salary": None,
        }
    return many(one, wanted)


# Search words on GovernmentJobs, and the titles to take from each. Cities and counties post here themselves.
NURSE = r"\bnurse\b|\b(RN|LPN|LVN)\b"
TEACH = r"(nurs|weld|automotive|plumb|electric|hvac|carpent|construction|machin|culinary|business|account|bookkeep|health|medical|dental|cosmet|sewing|trade|cna|emt|computer|office).*(faculty|instructor|adjunct|lecturer)|(faculty|instructor|adjunct|lecturer).*(nurs|weld|automotive|plumb|electric|hvac|carpent|construction|machin|culinary|business|account|bookkeep|health|medical|dental|cosmet|sewing|trade|cna|emt|computer|office)"
GARDEN = r"gardener|greenhouse|horticultur|grounds ?keeper.*(garden|park)"
LIBRARY = r"librar.*(assist|aide|clerk|page|associate|attendant|technician|monitor|greeter|shelver|circulation)|(assist|aide|clerk|page|associate|attendant|technician|shelver|circulation).*librar"
DRIVER = r"(van|shuttle|transit|transport(ation)?|courier|meals|senior|trolley|paratransit|delivery|mail).*driver|driver.*(van|shuttle|transit|courier|meals|senior|trolley|paratransit|delivery)|\bcourier\b"
CITY = {
    "crossing guard": r"crossing guard|school traffic supervisor",
    "golf": r"golf.*(marshal|starter|ranger|attendant|aide|shop|cashier|associate|clerk|cart|assistant|player)|(marshal|starter|ranger|player assist|cart attend).*golf",
    "front desk": r"front desk|receptionist|greeter",
    "receptionist part time": r"front desk|receptionist|greeter",
    "museum": r"museum.*(attendant|guard|guide|docent|host|assistant|aide|cashier|clerk|greeter|visitor|front|shop)|(attendant|guide|docent|host|cashier|clerk|front desk|visitor).*museum",
    "bookkeeper": r"bookkeep",
    "account clerk part time": r"account(ing|s)? (clerk|assistant|technician)|bookkeep",
    "nurse part time": NURSE,
    "per diem nurse": NURSE,
    "school nurse": NURSE,
    "part time nursing faculty": TEACH,
    "adjunct instructor": TEACH,
    "part time instructor welding": TEACH,
    "tutor": r"\btutor\b",
    "substitute teacher": r"substitute teacher|guest teacher",
    "gardener": GARDEN,
    "greenhouse": GARDEN,
    "library part time": LIBRARY,
    "library assistant": LIBRARY,
    "library clerk": LIBRARY,
    "library page": LIBRARY,
    "visitor center": r"visitor|welcome|tourism|information (desk|clerk|aide)",
    "senior center": r"senior (center|services|program).*(aide|assistant|attendant|clerk|driver|recept|host)|(aide|assistant|attendant|clerk|driver|recept|host).*senior (center|services|program)",
    "office assistant part time": r"office (assistant|aide|clerk)|clerical (aide|assistant)|clerk",
    "van driver": DRIVER,
    "shuttle driver": DRIVER,
    "transit driver part time": DRIVER,
    "courier": DRIVER,
    "school bus driver": r"bus driver",
    "paraprofessional substitute": r"substitute.*(para|aide|secretary|clerk)|(para|aide|secretary|clerk).*substitute",
}
NOT_CITY = re.compile(r"volunteer|intern\b|practitioner|detention|jail|correction|inmate|full[- ]time (temporary )?(faculty|instructor)|tenure|manager|director|superintendent|mechanic|supervisor of|coordinator|maintenance|\bpool\b.*faculty", re.I)
PART = re.compile(r"part[- ]?time|\bpt\b|p/t|season|temporary|parttime|casual|per diem|relief|adjunct|intermittent|non-full|substitute|on[- ]call|extra help", re.I)
FULL = re.compile(r"full|\bft\b|permanent|probation", re.I)


def zip_town(zipcode):
    with open("us_zips.csv", encoding="utf-8") as f:
        for line in f:
            if zipcode and line.startswith(zipcode[:5] + ","):
                return line.split(",")[1]
    return ""


def city_of(a, zipcode):
    """These listings often give a building or a department as the place, so prefer the employer's own town."""
    name = re.sub(r"\s*\([A-Z]{2}\)", "", a["job-employer"]).strip()
    name = re.sub(r",? (Wisconsin|Vermont)$", "", name)
    if re.match(r"(State|Commonwealth) of ", name):  # its postcode is the state capital's, not the job's
        m = re.match(r"([A-Z][A-Za-z .']+?)( County)?, ([A-Z]{2}|[A-Z][a-z]+( [A-Z][a-z]+)?)\b", a.get("job-location", ""))
        if m and not m.group(2):
            return m.group(1)
        # Iowa writes "Marshalltown - 50158 - Marshall County", Nevada just "Sparks".
        m2 = re.match(r"([A-Z][A-Za-z .']+?) - \d{5}\b", a.get("job-location", "")) or (name == "State of Nevada" and re.match(r"([A-Z][a-z]+(?: [A-Z][a-z]+)?)$", a.get("job-location", "").strip()))
        if m2 and m2.group(1) != "Statewide":
            return m2.group(1)
        # A county isn't a town. South Carolina's postcodes are the college's own, so they can name it; the capital's (292) can't.
        if name != "State of South Carolina" or not m or zipcode[:3] == "292":
            return ""
        return zip_town(zipcode)
    m = re.match(r"([A-Z][A-Za-z .']+), [A-Z]{2},? \d{5}", a.get("job-location", "")) or re.match(r"(?:City|Town|Village|Borough|Township) of ([A-Z][^,(/-]+)", name) or re.match(r"([^,]+), (?:City|Town|Village) of$", name)
    if m:
        return m.group(1).strip()
    if zip_town(zipcode):
        return zip_town(zipcode)
    m = re.match(r"([A-Z][A-Za-z .']+), [A-Z]{2}$", a.get("job-location", ""))
    return m.group(1) if m else ""


def own_page(page, employer, number):
    """Where the employer itself advertises the job. Ben wants every link to go there, never to the shared search page."""
    m = re.search(r'increaseJobApplyCount[^>]*?href="?(https?://[^ ">]+)', page)
    if m:  # the employer advertises on its own system; general careers pages and trackers don't count
        link = html.unescape(m.group(1)).strip()
        return link if re.search(r"opportunityId=|/jobs?/[^/?]{12,}", link) and "apptrkr" not in link else None
    with open("agencies.csv", encoding="utf-8", newline="") as f:
        slugs = dict(csv.reader(f))
    if employer in slugs:
        return f"https://www.governmentjobs.com/careers/{slugs[employer]}/jobs/{number}"
    print("governmentjobs: left out, add the careers page name to agencies.csv:", employer, file=sys.stderr)
    return None


def governmentjobs():
    base, found = "https://www.governmentjobs.com", {}

    def page(job):
        word, n = job
        return word, get(f"{base}/jobs?keyword={word.replace(' ', '%20')}&page={n}") or ""
    jobs = [(w, n) for w in CITY for n in range(1, 31 if w == "crossing guard" else 16)]
    with cf.ThreadPoolExecutor(WORKERS) as pool:
        for word, text in pool.map(page, jobs):
            for tag in re.findall(r'<li class="job-item"[^>]*>', text):
                a = {k: html.unescape(v) for k, v in re.findall(r'data-([a-z-]+)="([^"]*)"', tag)}
                title, kind_ = a.get("job-title", ""), a.get("job-type", "")
                if not re.search(CITY[word], title, re.I) or NOT_CITY.search(title):
                    continue
                if word != "crossing guard" and not PART.search(kind_ + " " + title):
                    continue
                found[a["job-id"]] = a
    print("governmentjobs wanted", len(found), file=sys.stderr)

    def one(a):
        url = f"{base}/jobs/{a['job-id']}/x"
        page = get(url)
        job = from_posting(url, a["job-employer"], "governmentjobs", page)
        link = job and own_page(page, a["job-employer"], a["job-id"].split("-")[0])
        if not link:
            return None
        name = a["job-type"] + " " + a["job-title"]
        full = FULL.search(name) and not re.search(r"part[- ]?time", name, re.I)
        part = not full and (PART.search(name) or re.search(r"crossing guard", a["job-title"], re.I))
        city = city_of(a, job["postcode"])
        if re.match(r"(State|Commonwealth) of ", a["job-employer"]) and zip_town(job["postcode"]) != city:
            job["postcode"] = ""  # the state office's postcode would put the job in the wrong town
        return {**job, "id": "governmentjobs-" + a["job-id"].split("-")[0], "url": link, "title": a["job-title"],
                "description": html.unescape(job["description"]), "city": city, "type": "Part time" if part else "Full time" if full else None}
    return many(one, list(found.values()))


def kempersports():
    urls = [u for u in locs(get("https://www.kempersports.com/job_listing-sitemap.xml"))
            if re.search(r"/job/[^/]*(outside-service|starter|player|marshal|ranger|golf-shop|pro-shop|cart|front-desk|server|host)", u)]
    print("kempersports urls", len(urls), file=sys.stderr)
    out = []
    for u in urls:
        time.sleep(10)
        job = from_posting(u, "KemperSports", "kempersports")
        if job:
            out.append(job)
    return out


def erickson():
    urls = [u for u in locs(get("https://www.ericksonseniorlivingcareers.com/sitemap.xml"))
            if re.search(r"/job/\d+/[^/]*(front-desk|receptionist|concierge|host|server|greeter|driver|shuttle|program-assistant)", u)
            and not re.search(r"high-school|college-student|manager|supervisor", u)]
    print("erickson urls", len(urls), file=sys.stderr)
    out = []
    for u in urls:
        time.sleep(2)
        job = from_posting(u, "Erickson Senior Living", "erickson")
        if job:
            # The site stamps every advert "full time" and today's date, so leave both to the advert itself.
            job.update(id="erickson-" + u.split("/job/")[1].split("/")[0], type=None, date="")
            out.append(job)
    return out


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
            "umich": umich, "newsolutions": newsolutions, "davidsbridal": davidsbridal, "wegmans": wegmans,
            "colorado": colorado, "governmentjobs": governmentjobs,
            "kempersports": kempersports, "erickson": erickson, "umasslowell": umasslowell, "workday": workday, "crackerbarrel": crackerbarrel, "michaels": michaels,
            "truist": truist, "brightspring": brightspring, "pnc": pnc, "redsox": redsox, "kelly": kelly, "elara": elara, "enterprise": enterprise, "nationalexpress": nationalexpress, "brightstar": brightstar, "bayada": bayada, "careerplug": careerplug,
            "delawarenorth": delawarenorth}[name]()
    with open(f"{folder}/{name}.jsonl", "w") as f:
        for j in jobs:
            f.write(json.dumps(j) + "\n")
    print(name, "saved", len(jobs), file=sys.stderr)
