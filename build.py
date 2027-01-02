"""Turn the collected jobs into one XML feed per launch idea, ready for the site's Job Importer.

Usage: python3 -I build.py <folder of .jsonl files> <output folder> <today as YYYY-MM-DD>
A job is kept only if the advert itself supports the idea. Nothing is guessed: missing facts stay empty.
"""
import collections
import datetime as dt
import glob
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from xml.sax.saxutils import escape

STATES = dict(zip(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC "
    "SD TN TX UT VT VA WA WV WI WY DC".split(),
    "Alabama,Alaska,Arizona,Arkansas,California,Colorado,Connecticut,Delaware,Florida,Georgia,Hawaii,Idaho,Illinois,Indiana,"
    "Iowa,Kansas,Kentucky,Louisiana,Maine,Maryland,Massachusetts,Michigan,Minnesota,Mississippi,Missouri,Montana,Nebraska,"
    "Nevada,New Hampshire,New Jersey,New Mexico,New York,North Carolina,North Dakota,Ohio,Oklahoma,Oregon,Pennsylvania,"
    "Rhode Island,South Carolina,South Dakota,Tennessee,Texas,Utah,Vermont,Virginia,Washington,West Virginia,Wisconsin,"
    "Wyoming,District of Columbia".split(",")))

# slug: (label, ceiling, occupational field used by the site)
LIMIT = 9900
IDEAS = {
    "live-somewhere-new": ("Live somewhere new", 700, "Tourism / Hospitality / Leisure"),
    "part-time-jobs-with-health-insurance": ("Get health cover until 65", 4000, "Sales / Distribution"),
    "companion-care-jobs": ("Be the reason someone stays home", 3000, "Social Services / Nursing"),
    "school-day-jobs": ("Get your summers back", 2500, "Education / Training"),
    "campus-jobs-with-free-classes": ("Go back to campus", 500, "Administration / Customer Service"),
    "funeral-service-jobs": ("Help a family say goodbye", 300, "Public Services"),
    "part-time-expert-jobs": ("Keep the craft, lose the commute", 2500, "Consulting"),
    "ballpark-and-arena-jobs": ("Never miss a home game", 300, "Tourism / Hospitality / Leisure"),
    "driving-jobs": ("Get paid to drive", 700, "Administration / Customer Service"),
    "front-desk-and-host-jobs": ("Be the friendly face", 1000, "Administration / Customer Service"),
}

TABLES, OFFICE = "Tourism / Hospitality / Leisure", "Administration / Customer Service"
BY_TITLE = [  # the site's field for work that isn't its section's usual one; first match wins
    (r"faculty|instructor|adjunct|lecturer|tutor|teacher", "Education / Training"),
    (r"\bnurse\b|\b(RN|LPN|LVN)\b", "Social Services / Nursing"),
]
SEWING = "Sales / Distribution"  # David's Bridal files its sewing jobs under retail; the site has no trade field in use

BOSS = re.compile(r"\b(manager|director|chief|vice president|head of|general manager|executive|sr\.? analyst|analyst|engineer(ing)?|"
                  r"architect|intern(ship)?|apprentice)\b", re.I)


class Clean(HTMLParser):
    """Keep simple formatting only, so adverts look the same on every page."""
    KEEP = {"p", "ul", "ol", "li", "strong", "b", "em", "i", "br", "h3"}
    SWAP = {"h1": "h3", "h2": "h3", "h4": "h3", "h5": "h3", "h6": "h3", "div": "p", "tr": "p"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def tag(self, t):
        t = self.SWAP.get(t, t)
        return t if t in self.KEEP else None

    def handle_starttag(self, t, attrs):
        if t in ("script", "style"):
            self.skip += 1
        elif self.tag(t):
            self.out.append(f"<{self.tag(t)}>")

    def handle_endtag(self, t):
        if t in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif self.tag(t) and t != "br":
            self.out.append(f"</{self.tag(t)}>")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", d)))


def zip5(code):
    """Five-digit ZIP or nothing. The site can't place a ZIP+4, and then leaves the town out of the data Google reads."""
    code = str(code or "").strip()
    m = re.fullmatch(r"(\d{4,5})(?:-\d{4})?", code)
    return m.group(1).zfill(5) if m else ""  # New England ZIPs can arrive without their leading zero


def town(city, state):
    """The town as the site's map can find it."""
    city = str(city or "").split("/")[0].strip()  # 'Delta/Montrose' can't be found on a map
    return "Cahokia Heights" if (city, state) == ("Cahokia", "Illinois") else city


def clean(text):
    for _ in range(2):
        if re.search(r"&lt;/?(p|div|ul|li|span|br|strong|b)\b", text):
            text = html.unescape(text)
    if not re.search(r"<(p|div|ul|br|li)\b", text):
        text = "".join(f"<p>{html.escape(b, quote=False)}</p>" for b in re.split(r"\n\s*\n", text) if b.strip())
    c = Clean()
    c.feed(text)
    c.close()
    out = re.sub(r"\s+", " ", "".join(c.out).replace("\xa0", " "))
    for _ in range(4):
        out = re.sub(r"<(p|li|ul|ol|strong|b|em|i|h3)>\s*(?:<br>\s*)*</\1>", " ", out)
    out = re.sub(r"<p>\s*(?=<(p|ul|ol|h3)>)", "", out)
    out = re.sub(r"</(p|ul|ol|h3)>\s*(?:</p>\s*)+", r"</\1> ", out)
    out = re.sub(r"\s+", " ", out).strip()
    # Adverts that type their bullets by hand get a real list, which Google can read.
    out = re.sub(r"(?:<p>\s*[•·▪]\s*(?:(?!</?p>).)+</p>\s*)+",
                 lambda m: "<ul>" + re.sub(r"<p>\s*[•·▪]\s*(.+?)</p>\s*", r"<li>\1</li>", m.group(0)) + "</ul>", out)
    # The site drops the tags when it writes the data Google for Jobs reads, so line breaks must hold the words apart.
    out = re.sub(r"\s*(</(?:p|li|ul|ol|h3)>|<br>)\s*", r"\1\n", out)
    # It also escapes "&amp;" a second time. A lone "&" followed by a space is valid and comes out right.
    return out.replace("&amp; ", "& ").strip()


def plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


# The pay an advert states. Only the employer's own figures: no estimates, no guesses.
NUM = r"\$\s?(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
HOUR = r"(?:\s*(?:/|per|an|a)\s*(?:hr|hour)\b\.?|/h\b|\s*hourly\b)"
YEAR = r"(?:\s*(?:/|per|an|a)\s*(?:yr|year)\b\.?|\s*(?:annually|annual)\b)"
TO = r"\s*(?:-|–|—|up to|to)\s*"
# Words that mean the figure next to them is not the normal rate of pay.
NOT_PAY = re.compile(r"training|bonus|up to|referral|holiday|weekend|overtime|shift diff|live.?in|tips|differential|scholarship|travel|allowance|mileage", re.I)
LABEL = re.compile(r"(?:pay (?:range|rate)s?|fixed pay rate|hourly rates?(?: of pay)?|(?:starting )?wages?(?:/hr)?|salary(?: range)?|rate of pay|starting at|pay)\b[^$.;]{0,30}$", re.I)


def lines(text):
    """Like plain(), but keeps a bullet where a line or list item ends, so one line's words don't colour the next one's pay."""
    return plain(re.sub(r"<br\s*/?>|</(?:p|li|h\d|div|ul|tr|td)>", " • ", text, flags=re.I))


def number(s):
    return float(s.replace(",", ""))


def pay(text):
    """Return (low, high, "HOUR" or "YEAR"), or None when the advert is silent or unclear."""
    if "Kelly" in text and re.search(r"\$ ?[\d.,]+[^$\n]{0,40}?(per day|/ ?day|/? ?daily\b)|guest teachers?: from \$", text, re.I):
        return None  # substitute teachers are paid by the day; the site only has hourly and yearly pay
    found, tipped = [], []  # tipped: a guaranteed minimum with tips, used only when no other pay is given
    for m in re.finditer(NUM + r"(?P<u1>" + HOUR + "|" + YEAR + r")?(?:" + TO + r"\$?\s?(\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?!\d))?(?P<u2>" + HOUR + "|" + YEAR + ")?", text, re.I):
        before = text[max(0, m.start() - 45):m.start()]
        parts = re.split(r"[*•\n]|\.\s", before)
        near = parts[-1] if parts[-1].strip() or before.rstrip(" •").endswith(".") else ([""] + [x for x in parts if x.strip()])[-1]
        if NOT_PAY.search(near[-32:]):
            continue
        low = number(m.group(1))
        high = number(m.group(3)) if m.group(3) else low
        unit = m.group("u1") or m.group("u2") or ""
        year = bool(re.search("y(?:ea)?r|annual", unit, re.I))
        hour = bool(re.search("h(?:ou)?r|/h", unit, re.I))
        label = LABEL.search(before)
        if not (unit or label) or high < low:
            continue
        if (hour or label and not year) and 7.25 <= low <= 100 and high <= 120 and high <= low * 2.5:
            (tipped if "make a minimum" in before[-32:].lower() else found).append((low, high, "HOUR"))
        elif (year or label and not hour) and 15000 <= low <= 250000 and high <= 300000:
            found.append((low, high, "YEAR"))
    found = found or tipped
    if not found or len({f[2] for f in found}) > 1:
        return None
    # Several different rates usually mean several shifts or grades: too unclear to state one.
    if len(set(found)) > 1:
        return None
    return found[0]


# Pay options that exist in the site's "Salary range" list. Add a name here after creating it there.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "salary_terms.txt"), encoding="utf-8") as _f:
    TERMS = {line.strip() for line in _f if line.strip()}
STARTS = re.compile(r"(\bstart|\bfrom\b|\bat least\b|\bminimum\b)[^$]{0,30}$", re.I)


def term_money(n):
    """16.0 -> $16, 16.5 -> $16.50, 45000.0 -> $45,000"""
    return f"${n:,.0f}" if n == int(n) else f"${n:,.2f}"


def is_floor(text, low):
    """True when every mention of the figure is a starting rate ("starting wage $18", "$21+"), so it isn't the exact pay."""
    seen = [m for m in re.finditer(r"\$\s?([\d,]+(?:\.\d+)?)(\s?\+)?(?P<after>.{0,30})", text) if number(m.group(1).rstrip(",")) == low]
    return any(m.group(2) or STARTS.search(text[max(0, m.start() - 40):m.start()])
               or re.match(r"[^.$]{0,14}\bstart", m.group("after"), re.I) for m in seen)


def pay_fields(text):
    """The salary tags for one job. They stay empty when pay() finds nothing clear.
    salary_range must match a "Salary range" term on the site exactly; the terms hold the amounts Google reads."""
    low, high, unit = pay(text) or ("", "", "")
    label = ""
    if low:
        per = " per hour" if unit == "HOUR" else " per year"
        if high > low:
            label = f"{term_money(low)} to {term_money(high)}{per}"
        elif is_floor(text.replace("• ", ""), low):
            label, high = f"From {term_money(low)}{per}", ""
        else:
            label = term_money(low) + per
    return {"salary_min": f"{low:.2f}" if low else "", "salary_max": f"{high:.2f}" if high else "",
            "salary_unit": unit, "salary_currency": "USD" if low else "", "salary_range": label,
            # Turns to 1 once the site has the option, so the importer sees a change and picks up the pay.
            "salary_ready": "1" if label in TERMS else ""}


def tidy_title(t):
    t = re.sub(r"\s+", " ", html.unescape(t)).strip(" -–|")
    if t.isupper():
        small = {"and", "or", "of", "the", "in", "at", "for", "to", "a"}
        t = " ".join(w.lower() if w.lower() in small and i else w if w in ("CDL", "CPA", "II", "III") else w.capitalize()
                     for i, w in enumerate(t.split()))
        t = re.sub(r"([(/&-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    return t


ROLE = re.compile(r"\b((?:experienced|companion|in-home|home|senior|weekend|overnight|live-in|CHHA|HHA|PCA|CNA)[ /-]+)*"
                  r"(caregiver|companion|homemaker|home health aide)", re.I)
PROMO = re.compile(r"!|\$|\||\b(hiring|needed|wanted|urgent(ly)?|looking for|apply|paid|pay|benefits|reliable|loving|flexible|schedules?|interview)\b", re.I)


def job_only(t):
    """Google wants the job in the title, not the sales pitch, pay or place. Used for home care adverts, where these are common."""
    m = ROLE.search(t)
    if not m or not PROMO.search(t):
        return t
    role = re.sub(r"\s*/\s*", "/", m.group(0))
    role = " ".join(w if w.isupper() or "/" in w else "-".join(x[:1].upper() + x[1:].lower() for x in w.split("-")) for w in role.split())
    if re.search(r"weekend|saturday", t, re.I) and not re.search(r"weekend|day,|weekday", role + t, re.I):
        role = "Weekend " + role
    return role


def money(x, unit):
    return f"${x:,.0f}" if unit == "YEAR" or x == int(x) else f"${x:,.2f}"


def summary(j, text):
    """One plain opening line of facts from the advert. The site also uses it as the page's description in Google."""
    line = f"{j['kind'].replace(' ', '-')} work with {j['employer']} in {j['city']}, {j['state']}"
    found = pay(text)
    if found:
        low, high, unit = found
        line += f", paying {money(low, unit)}" + (f" to {money(high, unit)}" if high > low else "") + (" an hour" if unit == "HOUR" else " a year")
    return f"<p>{html.escape(line, quote=False).replace('&amp; ', '& ')}.</p>\n"


def field_for(j, usual):
    if j["source"] == "governmentjobs":
        for words, name in BY_TITLE:
            if re.search(words, j["title"], re.I):
                return name
    return usual


def kind(j, text):
    """The site only knows full time and part time. Read the advert first, then the employer's own label."""
    hours = re.search(r"Hours/Week:?\s*(\d+)", text)
    if hours:
        return "Part time" if int(hours.group(1)) < 35 else "Full time"
    if re.search(r"\b(less than|up to) (30|[12]?\d) (hours|hrs) (per|a) week|this position is an on-call position", text, re.I):
        return "Part time"
    if re.search(r"crossing guard", j["title"], re.I) and re.search(r"part[- ]time", text, re.I):
        return "Part time"
    shift = re.search(r"Shift Type: (Full|Part) Time", text)
    if shift:
        return shift.group(1) + " time"
    if j["source"] == "careerplug" and re.search(r"part[- ]?time", text, re.I):  # the board's own label is often left at full time
        return "Part time"
    label = f"{j.get('type') or ''}".upper().replace("_", " ").replace("-", " ")
    if re.search(r"part[- ]?time|per[- ]diem|\bPRN\b|as needed", j["title"], re.I) or "PART TIME" in label or "CASUAL" in label or "PER DIEM" in label:
        return "Part time"
    if "FULL TIME" in label:
        return "Full time"
    if re.search(r"\bpart[- ]time\b", text, re.I) and not re.search(r"\bfull[- ]time\b", text, re.I):
        return "Part time"
    if re.search(r"\bfull[- ]time\b", text, re.I) and not re.search(r"\bpart[- ]time\b", text, re.I):
        return "Full time"
    return ""


def idea(j, text):
    s, t = j["source"], j["title"]
    if s == "vail":
        if re.search(r"Housing Availability: Yes", text) and re.search(r"Employment Type: [A-Za-z]+ Seasonal", text) and not BOSS.search(t):
            return "live-somewhere-new"
    if s == "paylocity" and j["employer"] == "Yellowstone Forever":  # seasonal shops and deliveries in and by the park
        return "live-somewhere-new" if re.search(r"summer season|summer 2\d{3}", text, re.I) and not BOSS.search(t) else None
    if s == "paylocity" and j["employer"] == "Rock Creek Cattle Company":
        return "live-somewhere-new" if re.search(r"availability housing|housing available", text, re.I) and not BOSS.search(t) else None
    if s == "paylocity" and j["employer"] == "Snake River Sporting Club":  # Jackson, Wyoming
        return "live-somewhere-new" if re.search(r"employee housing based on availability", text, re.I) and not BOSS.search(t) else None
    if s == "paylocity" and j["employer"] in ("Desert Highlands", "Cherry Hills Country Club", "La Gorce Country Club", "Hollytree Country Club",
                                               "Municipal Golf Association"):
        return "ballpark-and-arena-jobs"
    if s == "paylocity" and re.search(r"golf course outside", t, re.I):
        return "ballpark-and-arena-jobs"
    if s == "workday":  # the collector has already checked that the advert promises staff free classes
        return None if BOSS.search(t) or re.search(r"\bIT\b|systems admin|licensure", t, re.I) else "campus-jobs-with-free-classes"
    if s == "paylocity" and re.search(r"bookkeep", t, re.I):
        return "part-time-expert-jobs" if kind(j, text) == "Part time" else None
    if s == "paylocity" and j.get("board") == "schools" and "2025-2026" in text and not re.search(r"2026-(20)?27|26/27", t + text):
        return None  # last school year's advert, still up
    if s == "paylocity" and j.get("board") == "schools":
        return "school-day-jobs"
    if s == "paylocity" and re.search(r"\bfuneral\b", t, re.I):
        return "funeral-service-jobs"
    if s in ("davidsbridal", "paylocity") and re.search(r"seamstress|tailor|alterations.*specialist|sewing", t, re.I):
        return "part-time-expert-jobs"
    if s in ("erickson", "paylocity") and re.search(r"server|host|concierge|receptionist|front desk", t, re.I) and re.search(r"full[- ]time", t, re.I) and not re.search(r"part[- ]?time", t, re.I):
        return None
    if s == "governmentjobs" and re.search(r"student (work|employ)|peer tutor|nurse aide", t, re.I) and not re.search(r"faculty|instructor", t, re.I):
        return None
    if s == "governmentjobs" and kind(j, text) != "Part time" and not re.search(r"crossing guard", t, re.I):
        return None
    if s == "governmentjobs":
        if re.search(r"crossing guard|traffic supervisor", t, re.I):
            return "school-day-jobs"
        if re.search(r"golf", t, re.I):
            return "ballpark-and-arena-jobs"
        if re.search(r"school.*\b(nurse|RN|LPN)\b|\b(nurse|RN|LPN)\b.*school|(substitute|guest) teacher", t, re.I) and not re.search(r"faculty|instructor|school of", t, re.I):
            return "school-day-jobs"
        if re.search(r"bookkeep|account|\bnurse\b|\b(RN|LPN|LVN)\b|faculty|instructor|adjunct|lecturer|tutor|garden|greenhouse|horticult", t, re.I):
            return "part-time-expert-jobs"
        if re.search(r"bus driver", t, re.I):
            return "school-day-jobs" if re.search(r"school", t + " " + j["employer"], re.I) else "driving-jobs"
        if re.search(r"driver|courier", t, re.I):
            return None if re.search(r"truck|cdl|plow|refuse|sanitation|waste|ambulance|equipment", t, re.I) else "driving-jobs"
        if re.search(r"substitute", t, re.I) and not re.search(r"librar", t, re.I):
            return "school-day-jobs"
        if not re.search(r"front|recept|greet|museum|guide|docent|host|librar|visitor|welcome|touris|information|senior|office (assist|aide|clerk)|clerical", t, re.I) or re.search(r"home health|senior (accountant|engineer|planner|analyst|plan)", t, re.I):
            return None
        return "front-desk-and-host-jobs"
    if s == "kempersports" or s == "paylocity" and j["employer"] == "Western Golf Properties":
        return None if re.search(r"server|host|front desk", t, re.I) else "ballpark-and-arena-jobs"
    if re.search(r"student|high school|job fair", t, re.I) and s in ("erickson", "paylocity"):
        return None
    if s == "erickson" and re.search(r"after-school|school schedule", text, re.I):
        return None
    if s == "erickson" or s == "paylocity" and re.search(r"concierge|receptionist|front desk|server|\bhost", t, re.I) and not BOSS.search(t):
        return "front-desk-and-host-jobs" if re.search(r"concierge|receptionist|front desk|server|host|greeter", t, re.I) and not BOSS.search(t) else None
    if s == "wegmans" and "PART" in (j["type"] or "").upper() and re.search(r"health care benefits", text, re.I) and not BOSS.search(t):
        return "part-time-jobs-with-health-insurance"
    if s in ("colorado", "umasslowell") and not BOSS.search(t) \
            and not re.search(r"chancellor|tenure|trainee|artist|curator|teacher|psycholog|radiation", t, re.I):
        return "campus-jobs-with-free-classes"
    if s == "paylocity" and re.search(r"housing", text, re.I) and not BOSS.search(t):
        return "live-somewhere-new"
    if s == "delawarenorth":
        place = re.search(r"(employee|on-site|dorm[- ]style|furnished|shared|staff|seasonal|company|affordable|low-cost) (employee )?housing"
                          r"|housing (is )?(available|included|provided)|\bRV (site|spot|space)", text, re.I)
        none = re.search(r"no (team member |employee |staff )?housing|housing is not available", text, re.I)
        if j["unit"] == "Parks & Resorts" and place and not none and not BOSS.search(t):
            return "live-somewhere-new"
        venue = re.search(r"arena|stadium|hockey|football|baseball|ballpark|garden", j["venue"], re.I) or j["unit"] == "Boston Holdings"
        if venue and re.search(r"usher|guest|ticket|tour|attendant|cashier|concession|greeter|host|retail|server|runner|suite", t, re.I) \
                and not re.search(r"security|cook|culinary|chef", t, re.I) and not BOSS.search(t):
            return "ballpark-and-arena-jobs"
    if s == "compass":
        brand = text[:40]
        if brand.startswith("Chartwells K12") and re.search(r"food|cashier|cafeteria|kitchen|transport", t, re.I) and not BOSS.search(t):
            return "school-day-jobs"
        where = t + " " + text[:200]
        if brand.startswith("Levy") and re.search(r"arena|stadium|ballpark|\bfield\b|\bpark\b|center|forum", where, re.I) \
                and re.search(r"usher|guest|ticket|attendant|cashier|concession|host|runner|suite|stand|retail|server", t, re.I) \
                and not re.search(r"cook|culinary|chef|warehouse|sanitation|supervis|supv", t, re.I) and not BOSS.search(t):
            return "ballpark-and-arena-jobs"
    if s in ("crackerbarrel", "michaels"):
        cover = re.search(r"health insurance eligibility on day 1 - full and part-time|benefits for both full-time and part-time", text, re.I)
        return "part-time-jobs-with-health-insurance" if cover and kind(j, text) == "Part time" and not BOSS.search(t) else None
    if s == "kelly":
        return "school-day-jobs" if re.search(r"\bsub(stitute)?s?\b", t, re.I) and not BOSS.search(t) and kind(j, text) == "Part time" else None
    if s == "elara":
        return "part-time-expert-jobs" if re.search(r"\b(RN|LPN|LVN|PT|OT|SLP|MSW)\b|nurse|therapist|patholog|social worker|chaplain", t, re.I) and kind(j, text) == "Part time" and not BOSS.search(t) else None
    if s == "enterprise":
        return "driving-jobs" if kind(j, text) == "Part time" and re.search(r"driver", t, re.I) and not BOSS.search(t) else None
    if s == "pnc":
        cover = re.search(r"options for part-time employees include:? medical", text, re.I)
        return "part-time-jobs-with-health-insurance" if cover and kind(j, text) == "Part time" and not BOSS.search(t) else None
    if s == "redsox":
        return "ballpark-and-arena-jobs" if not BOSS.search(t) else None
    if s == "truist":
        cover = re.search(r"working 20 hours or more per week are eligible for benefits", text, re.I) and re.search(r"\bmedical\b", text, re.I)
        return "part-time-jobs-with-health-insurance" if cover and kind(j, text) == "Part time" and not BOSS.search(t) and not re.search(r"\b1\d (hrs|hours)", t, re.I) else None
    if s == "careerplug":
        if BOSS.search(t) or re.search(r"\b(CNA|HHA|PCT|nurse|RN|LPN|student|intern|pediatric|child|nights?|nightshift|NOC|overnight|24|live[- ]in|full[- ]time)\b", t, re.I):
            return None
        # some adverts ask for a man, a woman or a nationality; we don't carry those
        if re.search(r"\b(fe)?male\b", t, re.I) or re.search(r"\b((fe)?male|indian|asian|hispanic|christian|american|filipin[oa]) (caregiver|companion|aide)s? (is |are )?(preferred|needed|wanted|only|required)|(fe)?male (only|preferred|required)", text, re.I):
            return None
        return "companion-care-jobs" if kind(j, text) == "Part time" else None
    if s == "nationalexpress":
        return "school-day-jobs" if kind(j, text) == "Part time" and re.search(r"school|student", text, re.I) and not BOSS.search(t) else None
    if s in ("brightstar", "bayada", "brightspring"):
        if kind(j, text) != "Part time" or BOSS.search(t) or re.search(r"live[- ]in|new grad|overnight|student|assistant professor", t, re.I):
            return None
        if re.search(r"\b(RN|LPN|LVN)\b|nurse|therapist|patholog|social worker", t, re.I) and not re.search(r"\baide\b|assistant|CNA|certified nurs", t, re.I):
            return "part-time-expert-jobs"
        if re.search(r"companion|homemaker|caregiver|personal care aide|home ?care aide", t, re.I) and not re.search(r"\b(CNA|HHA|certified)\b", t, re.I):
            return "companion-care-jobs"
        return None
    if s == "lowes" and re.search(r"part[- ]time", t, re.I) and re.search(r"health insurance", text, re.I):
        return "part-time-jobs-with-health-insurance"
    if s in ("addus", "comfortkeepers") and re.search(r"companion|homemaker|caregiver|home ?care aide", t, re.I) \
            and not re.search(r"\b(RN|LPN|CNA|nurse|nursing|coordinator|specialist|live[- ]in|overnight)\b", t, re.I) and not BOSS.search(t):
        return "companion-care-jobs"
    if s == "firststudent" and re.search(r"driver|monitor|aide|attendant|crossing", t, re.I) \
            and not re.search(r"paratransit|access a ride|compliance|coordinator|supervisor|safety", t, re.I) and not BOSS.search(t):
        return "school-day-jobs"
    if s == "umich" and not re.search(r"healthcare|\bhealth\b|chief|supervisor|laborator|contract officer|machine shop", t, re.I):
        return "campus-jobs-with-free-classes"
    if s == "sci" and re.search(r"attendant|assistant|greeter|ambassador|driver|recept", t, re.I) \
            and not re.search(r"sales|embalm|maintenance|administrative|field operations", t, re.I) and not BOSS.search(t):
        return "funeral-service-jobs"
    if s == "newsolutions":
        return "part-time-expert-jobs"
    if s == "jacksonhewitt" and re.search(r"experienced|enrolled agent|cpa|senior|consultant", t, re.I) \
            and not re.search(r"no experience|entry level|manager", t, re.I):
        return "part-time-expert-jobs"
    return None


def listed(folder):
    """The ids already in the feeds, so a job that is still open keeps its page on the site."""
    ids = set()
    for path in glob.glob(f"{folder}/*.xml"):
        ids |= {i.text for i in ET.parse(path).getroot().iterfind("jobs/job/id")}
    return ids


def main(src, dest, today):
    now, why = dt.date.fromisoformat(today), collections.Counter()
    picked, seen, old, offices = collections.defaultdict(list), set(), listed(dest), collections.Counter()
    for path in sorted(glob.glob(f"{src}/*.jsonl")):
        with open(path) as f:
            found = [json.loads(line) for line in f]
        found.sort(key=lambda j: j["date"] or "", reverse=True)
        for j in sorted(found, key=lambda j: str(j["id"]) not in old):
            # Emoji can fail to save in some databases, and one bad job could hold up a whole import.
            j["title"] = re.sub(r"[\U00010000-\U0010FFFF]", "", j["title"])
            j["description"] = re.sub(r"[\U00010000-\U0010FFFF]", "", clean(j["description"]))
            text = plain(j["description"])
            j["description"] = j["description"].replace("[[title]]", html.escape(tidy_title(j["title"]), quote=False))
            if "[[" in j["description"]:
                why["unfinished advert"] += 1
                continue
            slug = idea(j, text)
            if not slug:
                why["not a match"] += 1
                continue
            state = (j["state"] or "").strip()
            j["state"] = STATES.get(state.upper(), state)
            if j["country"] not in ("US", "USA", "United States", "United States of America", "") or j["state"] not in STATES.values():
                why["not in the US"] += 1
                continue
            if not j["city"].strip() or re.search(r"\d", j["city"]):
                why["no city"] += 1
                continue
            if len(text) < 500:
                why["advert too short"] += 1
                continue
            if j["date"] and (now - dt.date.fromisoformat(j["date"])).days > 365:
                why["over a year old"] += 1
                continue
            if j["expires"] and j["expires"][:10] <= today:
                why["expired"] += 1
                continue
            if re.search(r"commission[- ]only|100% commission", text, re.I):
                why["commission only"] += 1
                continue
            if j["source"] == "compass":
                j["employer"] = "Chartwells K12 (Compass Group)" if slug == "school-day-jobs" else "Levy (Compass Group)"
            if j["source"] == "delawarenorth":
                # Each idea page picks its jobs by employer, so an employer must not span two ideas.
                j["employer"] = "Delaware North Parks and Resorts" if slug == "live-somewhere-new" else "Delaware North Sportservice"
            j["title"], j["kind"] = tidy_title(j["title"]), kind(j, text)
            if len(j["title"]) > 110:
                why["title too long"] += 1
                continue
            if not j["kind"]:
                why["hours not stated"] += 1
                continue
            j["city"] = j["city"].title() if j["city"].isupper() or j["city"].islower() else j["city"].strip()
            key = (j["employer"], j["title"].lower(), j["city"].lower(), j["state"])
            if key in seen:
                why["repeat of same job in same city"] += 1
                continue
            seen.add(key)
            if j["source"] == "careerplug":  # some agencies post the same opening over and over; two a town is plenty
                offices[j["employer"], j["city"].lower()] += 1
                offices[j["employer"]] += 1
                # One office can also post the same advert for every town around it: no more than 20 new ones each.
                if offices[j["employer"], j["city"].lower()] > 2 or offices[j["employer"]] > 20 and str(j["id"]) not in old:
                    why["same agency, same town"] += 1
                    continue
            if j["source"] == "comfortkeepers":
                j["title"] = job_only(j["title"])
            picked[slug].append(j)
    report = {"rejected": dict(why), "feeds": {}}
    lists = {}
    for slug, (label, ceiling, field) in IDEAS.items():
        # Share the page fairly: take employers in turn, jobs already listed first, then newest, until the ceiling.
        by = collections.defaultdict(list)
        for j in sorted(picked[slug], key=lambda j: (str(j["id"]) in old, j["date"]), reverse=True):
            by[j["employer"]].append(j)
        jobs = []
        while len(jobs) < ceiling and any(by.values()):
            for e in sorted(by):
                if by[e] and len(jobs) < ceiling:
                    jobs.append(by[e].pop(0))
        lists[slug] = jobs
    while sum(map(len, lists.values())) > LIMIT:  # the site holds 10,000 live jobs: shorten the longest section, unlisted jobs first
        longest = max(lists.values(), key=len)
        longest.pop(next((i for i in range(len(longest) - 1, -1, -1) if str(longest[i]["id"]) not in old), -1))
    for slug, (label, ceiling, field) in IDEAS.items():
        jobs = lists[slug]
        with open(f"{dest}/{slug}.xml", "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<source>\n<jobs>\n')
            for j in jobs:
                row = {"id": j["id"], "title": j["title"], "company": j["employer"], "url": j["url"],
                       "city": town(j["city"], j["state"]), "state": j["state"], "postcode": zip5(j["postcode"]), "country": "US",
                       "address": f"{town(j['city'], j['state'])}, {j['state']}, United States", "date": j["date"], "expires": j["expires"],
                       "employment_type": j["kind"], "occupational_field": SEWING if re.search(r"seamstress|tailor|alterations|sewing", j["title"], re.I) else TABLES if re.search(r"server|host|dining", j["title"], re.I) and slug == "front-desk-and-host-jobs" else OFFICE if re.search(r"bookkeep|account(ing|s)? (clerk|tech|assist)", j["title"], re.I) else field_for(j, field), "workflow": "external", "idea": label,
                       **pay_fields(lines(j["description"]))}
                f.write("<job>" + "".join(f"<{k}>{escape(str(v or ''))}</{k}>" for k, v in row.items()))
                f.write("<description><![CDATA[" + (summary(j, lines(j["description"])) + j["description"]).replace("]]>", "]]&gt;") + "]]></description></job>\n")
            f.write("</jobs>\n</source>\n")
        report["feeds"][slug] = {"jobs": len(jobs), "matched": len(picked[slug]),
                                 "employers": dict(collections.Counter(j["employer"] for j in jobs)),
                                 "states": len({j["state"] for j in jobs})}
    with open(f"{dest}/report.json", "w") as f:
        json.dump(report, f, indent=1)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
