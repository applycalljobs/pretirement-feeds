// The questions, the work areas and the matching. No page code here, so it can be tested on its own.
const SITE = "https://www.pretirement.jobs";

// What people say they always wanted to do. `areas` is how strongly each points to work we list.
// `gap` is the subject we have no jobs or articles for yet. `title` picks out the closest job titles.
const WISHES = [
  { id: "mountains", label: "Live near mountains or a national park", areas: { live: 6, rv: 2 }, words: "mountain mountains ski skiing snow yosemite yellowstone park parks lodge resort hike hiking lake" },
  { id: "rv", label: "Travel in an RV", areas: { rv: 6, live: 2 }, words: "rv camper campervan motorhome camping campground caravan road" },
  { id: "games", label: "Be at every home game", areas: { ballpark: 6 }, words: "game games ballpark baseball football basketball hockey soccer stadium sport sports arena team concert concerts" },
  { id: "study", label: "Go back and study something", areas: { campus: 6 }, words: "study degree college university class classes course courses student" },
  { id: "company", label: "Be good company for someone", areas: { care: 6, funeral: 2 }, words: "care caring caregiver companion elderly seniors lonely visit visiting" },
  { id: "hard", label: "Help people through a hard time", areas: { funeral: 6, care: 4 }, words: "help helping grief hospice support counsel counseling volunteer volunteering charity give community people" },
  { id: "kids", label: "Be around children", areas: { school: 6 }, words: "children child kids school schools grandchildren youth" },
  { id: "knowhow", label: "Use what I know, without the old job", areas: { expert: 6 }, words: "consult consulting consultant expert accounting tax taxes engineer engineering project advise advising mentor mentoring" },
  { id: "food", label: "Cook or bake", areas: { live: 3, school: 3, ballpark: 1 }, title: "cook|chef|bak|kitchen|food service", words: "cook cooking chef bake baking bread cakes kitchen food restaurant" },
  { id: "fix", label: "Fix and build things", areas: { health: 3, live: 1 }, title: "tool rental|maintenance|technician", gap: "hands-on repair and building work", words: "fix fixing repair build building carpentry woodwork woodworking wood diy restore restoring cars car mechanic engine" },
  { id: "garden", label: "Work outdoors with plants", areas: { live: 1 }, title: "grounds maintenance", gap: "gardening and outdoor work", words: "garden gardens gardening plants plant flowers farm farming landscaping outdoors outdoor outside nature trees" },
  { id: "animals", label: "Work with animals", areas: {}, gap: "work with animals", words: "animal animals dog dogs cat cats horse horses pet pets zoo wildlife vet birds" },
  { id: "books", label: "Be around books", areas: { campus: 2 }, title: "librar", gap: "library and bookshop work", words: "book books library libraries bookshop bookstore reading read" },
  { id: "arts", label: "Music, theater or art", areas: { ballpark: 1, campus: 1 }, gap: "music, theater and art", words: "music musician sing singing guitar piano band theater theatre acting art arts paint painting draw drawing craft crafts pottery photography photographer photos museum museums gallery dance dancing" },
  { id: "teach", label: "Teach or coach", areas: { live: 2, campus: 1, school: 1 }, title: "instructor|coach", gap: "teaching, tutoring and coaching", words: "teach teaching teacher tutor tutoring coach coaching instructor" },
  { id: "guide", label: "Show visitors around", areas: { ballpark: 2, live: 2, funeral: 1 }, title: "guest services|concierge|host|visitor|usher", gap: "tour guide and visitor work", words: "tour tours guide guiding visitors tourist tourists history historic" },
  { id: "write", label: "Write", areas: { campus: 1 }, gap: "writing work", words: "write writing writer novel author blog journalist journalism poetry" },
  { id: "own", label: "Start something of my own", areas: { expert: 1 }, gap: "starting a small business", words: "business startup shop cafe entrepreneur own self-employed freelance" },
];

const NEVER = [
  { id: "desk", label: "Sit at a desk all day", words: "desk desks computer computers screen screens spreadsheet spreadsheets office", areas: { campus: -3, expert: -4, school: 1, ballpark: 1, care: 1 } },
  { id: "manage", label: "Manage people", words: "manage managing manager supervise supervising staff", areas: {}, skip: "supervis|manager|\\blead\\b|director|foreman|head " },
  { id: "sell", label: "Sell things", words: "sell selling sales targets", areas: { health: -4 }, skip: "sales|cashier|bartender" },
  { id: "public", label: "Deal with the public", words: "public customers customer", areas: { ballpark: -5, health: -3, funeral: -2, live: -1, school: -1 }, skip: "cashier|guest|sales|bartender|front desk|host" },
  { id: "feet", label: "Stand all day or lift heavy things", words: "stand standing lift lifting heavy feet", areas: { health: -4, ballpark: -4, live: -2, funeral: -1, expert: 1, campus: 1 }, skip: "warehouse|stocker|receiver|merchandis|crew|dishwash" },
  { id: "early", label: "Start early", words: "early mornings dawn", areas: { school: -5 }, skip: "breakfast|bak" },
  { id: "nights", label: "Work nights and weekends", words: "night nights evening evenings weekend weekends", areas: { ballpark: -6, live: -2, rv: -1, health: -1, funeral: -1, school: 2 }, skip: "overnight|night|weekend|bartender" },
  { id: "commute", label: "Commute a long way", words: "commute commuting traffic", areas: { live: 1, rv: 1 } },
];

const HOURS = [
  { id: "few", label: "A day or two a week", areas: { care: 2, funeral: 2, ballpark: 2, live: -4, campus: -4, rv: -1 }, part: true },
  { id: "half", label: "Around 20 hours a week", areas: { school: 2, care: 2, health: 2, funeral: 1, ballpark: 1, expert: 1, rv: 1, campus: -3, live: -3 }, part: true },
  { id: "most", label: "30 hours or more", areas: { campus: 2, live: 1, expert: 1 } },
  { id: "season", label: "All in for a season, then stop", areas: { live: 3, rv: 3, expert: 2, ballpark: 1, school: 1 } },
];

const COVER = [
  { id: "yes", label: "Yes, I’ll need it", areas: { health: 5, school: 2, campus: 2 } },
  { id: "have", label: "No, I’m covered already", areas: { health: -3 } },
  { id: "medicare", label: "No, I’m 65 or over", areas: { health: -3 } },
  { id: "unsure", label: "I’m not sure", areas: { health: 1 } },
];

const AWAY = [
  { id: "season", label: "Yes, for a season", areas: { live: 5, rv: 1 } },
  { id: "rv", label: "Yes, if my RV can come too", areas: { rv: 6, live: 1 } },
  { id: "maybe", label: "Maybe, for the right place", areas: { live: 2, rv: 1 } },
  { id: "no", label: "No, I want to stay near home", areas: { live: -9, rv: -9 } },
];

const AREAS = {
  live: { slug: "live-somewhere-new", name: "Live somewhere new", what: "A season at a ski resort, a lodge or a national park. The ads say staff housing is available.", catch: "Staff housing is often a shared dorm, so ask what it costs and whether couples can share.", read: ["What a season away is like in your sixties", "/blog/encore-careers/seasonal-jobs-with-housing-for-retirees"] },
  rv: { slug: "work-camping-jobs", feed: "live-somewhere-new", name: "Take your RV to work", what: "You bring your home with you, work part of the week, and move on when the season ends.", catch: "Some places pay wages as well as a site and some offer only the site, so ask before you drive there.", read: ["What a season away is like in your sixties", "/blog/encore-careers/seasonal-jobs-with-housing-for-retirees"] },
  ballpark: { slug: "ballpark-and-arena-jobs", name: "Never miss a home game", what: "Ushers, hosts and stand staff at ballparks and arenas.", catch: "You’ll be on your feet, with evenings and weekends, and sometimes your back to the game.", read: ["What it’s like to work at the ballpark", "/blog/part-time-flexible/stadium-jobs-for-retirees"] },
  care: { slug: "companion-care-jobs", name: "Be the reason someone stays home", what: "A ride to the store, lunch, a card game. Companion caregivers help older people stay in their own homes.", catch: "Some jobs include personal care such as bathing and lifting, so read which kind each one is.", read: ["Ten jobs for retirees, and the catch with each", "/blog/encore-careers/jobs-for-retirees"] },
  school: { slug: "school-day-jobs", name: "Get your summers back", what: "Drive the bus, ride along as a monitor or help in a school kitchen, on the school calendar.", catch: "Bus work is often a split day, early and then mid-afternoon, and summers are usually unpaid.", read: ["What it’s really like to drive a school bus", "/blog/part-time-flexible/school-bus-driver-jobs-for-retirees"] },
  funeral: { slug: "funeral-service-jobs", name: "Help a family say goodbye", what: "Greeting families, guiding guests and helping a service run smoothly.", catch: "Hours depend on when services are held, and some jobs help to move the person who has died.", read: ["What funeral attendants do", "/guide-funeral-attendant-jobs"] },
  health: { slug: "part-time-jobs-with-health-insurance", name: "Get health cover until 65", what: "Part-time store and warehouse jobs whose ads mention health insurance.", catch: "Cover rarely starts on day one, and each employer sets its own minimum hours. Check before you leave a job.", read: ["Which employers to ask, and what to ask them", "/blog/part-time-flexible/part-time-jobs-with-health-insurance-before-medicare"] },
  campus: { slug: "campus-jobs-with-free-classes", name: "Go back to campus", what: "University jobs in offices, events and dining. Some universities let staff take classes for free or for less.", catch: "Our campus jobs are all at the University of Michigan for now, and most are full-time.", read: ["How the class rules differ at three universities", "/guide-campus-jobs-tuition-benefits"] },
  expert: { slug: "part-time-expert-jobs", name: "Keep the craft, lose the commute", what: "Work that uses career skills: mostly seasonal tax preparation, plus a few specialist jobs for people 55 and over.", catch: "Contract work may not come with benefits. The tax ads rarely say what they pay, so ask.", read: ["How much you can earn on Social Security in 2027", "/blog/part-time-flexible/social-security-earnings-limit-2027"] },
};

const pick = (list, id) => list.find(x => x.id === id);

// Which subjects someone's own words touch on.
const mentions = (list, text) => {
  const said = new Set(((text || "").toLowerCase().match(/[a-z][a-z-]*/g) || []));
  return list.filter(w => w.words.split(" ").some(x => said.has(x)));
};
// Everything to steer away from: the boxes ticked, plus any their own words name.
const avoid = a => [...new Set([...a.never.map(id => pick(NEVER, id)), ...mentions(NEVER, a.neverWords)])];

function readWords(text) {
  const strong = mentions(WISHES, text);
  // "help people" turns up in all sorts of sentences, so it counts only when nothing more exact does.
  return strong.length > 1 ? strong.filter(w => w.id !== "hard") : strong;
}

function jobsFor(key, a, jobs) {
  const area = AREAS[key], away = (key === "live" || key === "rv") && a.away !== "no";
  const skip = avoid(a).map(n => n.skip).filter(Boolean).join("|");
  const no = skip && new RegExp(skip, "i");
  const here = jobs.filter(j => j.area === (area.feed || area.slug) && (key !== "rv" || j.rv) && (away || !a.state || j.state === a.state));
  const part = pick(HOURS, a.hours)?.part;
  // Leave out titles that are plainly something they never want to do again.
  const good = here.filter(j => !(no && no.test(j.title)));
  return { all: here, good: part && good.some(j => j.part) ? good.filter(j => j.part) : good };
}

function match(a, jobs) {
  const said = readWords(a.words || "");
  const wishes = [...new Set([...a.wishes.map(id => pick(WISHES, id)), ...said])];
  const score = Object.fromEntries(Object.keys(AREAS).map(k => [k, 0]));
  const add = areas => { for (const k in areas) score[k] += areas[k]; };
  wishes.forEach(w => add(w.areas));
  avoid(a).forEach(n => add(n.areas));
  for (const [list, id] of [[HOURS, a.hours], [COVER, a.cover], [AWAY, a.away]]) if (id) add(pick(list, id).areas);

  // An RV site is no use without an RV.
  if (a.away !== "rv" && !wishes.some(w => w.id === "rv")) score.rv -= 20;

  const found = Object.keys(AREAS).map(key => {
    const j = jobsFor(key, a, jobs);
    if (!j.good.length) score[key] -= 12;
    return { key, score: score[key], jobs: j.good, all: j.all, titles: wishes.map(w => w.title).filter(Boolean).join("|") };
  }).sort((x, y) => y.score - x.score);
  const areas = found.filter((f, i) => i === 0 || (i < 3 && f.score > 1 && f.jobs.length));

  const gaps = wishes.filter(w => w.gap).map(w => w.gap);
  // Work we do list, but not where they live, is missing too.
  for (const w of wishes) for (const f of found)
    if (w.areas[f.key] >= 6 && !f.all.length && a.state && jobs.length) gaps.push(`${{ campus: "campus", funeral: "funeral home", ballpark: "ballpark and arena", care: "companion care", school: "school", expert: "expert" }[f.key] || "seasonal"} jobs in ${a.state}`);
  // Own words that match nothing we know are the most useful thing the quiz collects.
  const unknown = !!(a.words || "").trim() && !said.length;
  return { areas, gaps, unknown, wishes };
}

// Up to n jobs, different kinds of work first, with titles close to the person's wish at the top.
function sample(m, n) {
  const re = m.titles && new RegExp(m.titles, "i"), seen = new Set(), first = [], rest = [];
  for (const j of [...m.jobs].sort((x, y) => (re ? re.test(y.title) - re.test(x.title) : 0) || !!y.pay - !!x.pay)) {
    const kind = j.title.toLowerCase().replace(/[^a-z ]/g, "").slice(0, 16);
    (seen.has(kind) ? rest : first).push(j);
    seen.add(kind);
  }
  return [...first, ...rest].slice(0, n);
}

const inState = s => s ? `&geo_location=${encodeURIComponent(s + ", USA")}&administrative_area_level_1=${encodeURIComponent(s)}&country=United%20States&locationType=administrative_area_level_1` : "";
const jobLink = j => `${SITE}/jobs?search=${encodeURIComponent(`${j.title} ${j.city}`.replace(/[^A-Za-z0-9' ]+/g, " ").replace(/\s+/g, " ").trim())}&job_organization_name=${encodeURIComponent(j.employer)}${inState(j.state)}`;
// The site can list one employer at a time, so link to the one with the most jobs.
function listLink(jobs, state) {
  const n = {};
  for (const j of jobs) n[j.employer] = (n[j.employer] || 0) + 1;
  const [employer, count] = Object.entries(n).sort((x, y) => y[1] - x[1])[0] || [];
  return employer && { employer, count, url: `${SITE}/jobs?job_organization_name=${encodeURIComponent(employer)}${inState(state)}` };
}

// What gets saved: choices only, no name, email or address.
const record = (a, r) => ({
  wishes: a.wishes.map(id => pick(WISHES, id).label).join("; "), words: (a.words || "").trim().slice(0, 300),
  never: a.never.map(id => pick(NEVER, id).label).join("; "), neverWords: (a.neverWords || "").trim().slice(0, 300),
  hours: pick(HOURS, a.hours)?.label || "", cover: pick(COVER, a.cover)?.label || "", away: pick(AWAY, a.away)?.label || "",
  state: a.state, suggested: r.areas.map(m => AREAS[m.key].name).join("; "),
  missing: [...r.gaps, ...(r.unknown ? ["not recognised, read their words"] : [])].join("; "),
});

if (typeof module !== "undefined") module.exports = { SITE, WISHES, NEVER, HOURS, COVER, AWAY, AREAS, pick, readWords, match, sample, jobLink, listLink, record };
