"""The world's top stories: the events newsrooms of the most countries tell in their own words.

world-view docs/WHO-CARRIED.md, "The world's top story" (2026-12-22). The old order counted the separate links of one
headline, so it crowned the most copied article: on 2026-12-22 the top story on Earth was a housing charity's
fundraising, one British group's article on 97 of its own local papers; most of the rest was one agency's copy.

Every row of the tiles is one headline and the outlets that ran it, so copies are already one row: a row is one
*telling*. Here the tellings of one event are put together by the words they share (each weighed by how rare it is in
the day's headlines, as world-view's shared/events.ts does for a place's list), and an event is ranked by

    1. how many countries its tellings come from (a telling's country is where most of its outlets are based; one owner's
       tellings count once), then
    2. how many tellings it has, then the newest.

Read in English only for now: the English-language press of the whole world (India, Nigeria, the Gulf, Pakistan, Kenya,
Australia ...), not only of the United States. A big story told only in other languages is missed; the doc says so.
Words only: no model, nobody picks. About a second for 50,000 rows.
"""
import collections
import math
import re

MIN_COUNTRIES = 3
MIN_TELLINGS = 4
MAX_COMMON = 0.012   # a word in more than this share of the headlines finds nobody
RARE = 0.0035        # two tellings must share a word at least this rare ("Pollard", "Starship", not "drone strike kills")
OWN = 0.4            # an event has a word of its own: this share of the day's headlines with that word are its tellings
ALIKE = 0.42         # two events are one when their words are this alike (`join`)
WORD = re.compile(r"[^\W\d_][^\W\d_’'-]*(?:-[^\W\d_]+)*")
STOP = set('about after again against all also amid among and are been before being between both but can could day days during each ever first for from get gets had has have her here his how into its just last latest least like live made make many may more most much new news not now off one only other our out over per said say says see set she should since some such than that the their them then there these they this those three time today two under until update updated video wants was watch week were what when where which while who why will with would year years you your'.split())
# Lists, prices, fixtures, horoscopes and pages made from a template: never a story of the world.
NOT_EVENT = re.compile(r"\b(?:top \d+|most[- ]read|best of|roundup|round-up|horoscope|lottery|powerball|wordle|crossword|how to watch|live stream|prediction|preview|odds|betting|deals?|coupon|weather forecast|things to do|quiz|obituar(?:y|ies)|stocks?|peso|eurobonds?|oil prices?|gold (?:price|hits|rises|falls)|dollar (?:keeps|rises|falls|index|gains)|rate hike|shares? (?:price|rise|fall)|market (?:size|report|wrap)|forex|nifty|sensex|newsletter|podcast|photos? of|in pictures|on this day|what happened on)\b", re.I)
HEAD = re.compile(r'^(?:\s*(?:update|updated|breaking|watch|video|world|live|just in|exclusive|\d+(?:st|nd|rd|th) ld|[a-z .]{3,24}(?=\s*\|))\s*[:|]\s*)+', re.I)


# A column, an explainer or a question stands beside the news; it is not the headline of the event.
ASIDE = re.compile(r"^(?:explainer|opinion|analysis|editorial|comment|column|factbox|q&a|why|how|what|who)\b|\?\s*$", re.I)


def words(title):
    t = re.sub(r"[’']s\b", '', HEAD.sub('', title or ''))
    return {w for w in (x.lower().strip("-'’") for x in WORD.findall(t)) if len(w) >= 3 and w not in STOP}


def country_of(row):
    """Where a telling comes from: the country most of its outlets are based in, '' when none is known."""
    known = collections.Counter(c for c in (row.get('dc') or []) if c)
    return known.most_common(1)[0][0] if known else ''


def told_in(row, land):
    """(site, link) of the telling's first outlet based in that country. The row's own site stands for the headline's first
    outlet, and may be from another country than most of them: on 2026-12-25 a site of Lebanon was listed as Ghana's."""
    ds, us, dc = row.get('ds') or [], row.get('us') or [], row.get('dc') or []
    if len(ds) == len(us) == len(dc) and land in dc:
        return ds[dc.index(land)], us[dc.index(land)]
    return row['d'], row['u']


def common(event):
    """How many of an event's tellings hold each word."""
    return collections.Counter(w for r in event for w in words(r['t']))


def events(rows):
    """Lists of rows, each one event."""
    rows = [r for r in rows if r.get('lg') == 'eng' and len(r.get('t') or '') > 20 and not NOT_EVENT.search(r['t'])]
    has = [words(r['t']) for r in rows]
    df = collections.Counter(w for s in has for w in s)
    n = max(1, len(rows))
    weight = {w: math.log(n / c) for w, c in df.items()}
    # A place's name says where, not what: words that are mostly some row's own pin weigh a third.
    pins = collections.Counter()
    for r, s in zip(rows, has):
        pins.update(s & words((r.get('pl') or '').replace(',', ' ')))
    for w, c in pins.items():
        if c >= 3 and c >= 0.3 * df[w]:
            weight[w] /= 3
    by_word = collections.defaultdict(list)
    for i, s in enumerate(has):
        for w in s:
            if df[w] <= max(3, n * MAX_COMMON):
                by_word[w].append(i)
    total = [sum(weight[w] for w in s) for s in has]
    taken = [False] * len(rows)
    out = []
    for i in sorted(range(len(rows)), key=lambda k: (-rows[k].get('n', 1), rows[k]['ts'], rows[k]['u'])):
        if taken[i]:
            continue
        taken[i] = True
        got = [i]
        shared = collections.Counter()
        count = collections.Counter()
        for w in has[i]:
            for j in by_word.get(w, ()):
                if not taken[j]:
                    shared[j] += weight[w]
                    count[j] += 1
        for j, s in shared.items():
            # Three words, or two that weigh as much; one of them rare; a third of the lighter headline and a quarter
            # of the heavier.
            need = 2 if s >= 14 else 3
            if count[j] >= need and s >= 10 and s >= 0.35 * min(total[i], total[j]) and s >= 0.25 * max(total[i], total[j]) and any(df[w] <= max(3, n * RARE) for w in has[i] & has[j]):
                got.append(j)
                taken[j] = True
        out.append([rows[k] for k in got])
    # Two groups of one event ("IRGC claims missile strike", "Iran attacks US Patriot system"): the smaller joins the
    # larger when the words half its tellings hold are mostly the larger one's too, a rare one among them.
    out.sort(key=len, reverse=True)
    kept = []  # [rows, the words a quarter of them hold]
    for e in (e for e in out if len(e) >= 3):
        held = common(e)
        mine = {w for w, c in held.items() if c * 2 >= len(e)}
        heavy = sum(weight[w] for w in mine)
        home = None
        for k in kept:
            both = mine & k[1]
            if len(both) >= 3 and sum(weight[w] for w in both) >= 0.55 * heavy and any(df[w] <= n * RARE * 2 for w in both):
                home = k
                break
        if home is None:
            kept.append([list(e), {w for w, c in held.items() if c * 4 >= len(e)}])
        else:
            home[0].extend(e)
            home[1] = {w for w, c in common(home[0]).items() if c * 4 >= len(home[0])}
    done = []
    for e, _ in kept:
        # A subject is not an event: the event has words of its own, a telling holds one of them, and the tellings are
        # pinned on one country more than on any scatter ("tourist arrivals" in Ghana, Vietnam and South Africa).
        own = {w for w, c in common(e).items() if c >= 3 and c >= OWN * df[w] and c * 3 >= len(e)}
        e = [r for r in e if own & words(r['t'])]
        pins = collections.Counter(r.get('cc') or '' for r in e)
        if e and pins.most_common(1)[0][1] >= 0.4 * len(e):
            done.append(e)
    return done


def parts(title):
    """A headline's words, and the parts of a joined one: "Ebola-free" is told about Ebola."""
    own = words(title)
    return own | {p for w in own if '-' in w for p in w.split('-') if len(p) >= 3 and p not in STOP}


def join(evs, rows):
    """Events told in two sets of words are one: on 2026-12-24 one funeral's bombing stood second, eighth and eighteenth, and
    Kenya's end of Ebola fourth and twentieth. An event is the words its tellings hold, each by the share of them that hold
    it and by how rare it is that day; two events whose words are alike (their cosine, ALIKE) are one, the smaller under
    the larger. Read on nine days of tiles: every pair at 0.42 or more was one event; the first pair that was not stood at
    0.41 (two sides of one country's day), and unrelated ones under 0.35. What it does not see: two events that share
    only a person's name (0.32). A rule for that ("two rare words most tellings hold") was tried on the same nine days
    and joined two strangers' birthdays and two courts' bails, so there is none."""
    df = collections.Counter(w for r in rows if r.get('lg') == 'eng' for w in parts(r.get('t')))
    n = max(2, sum(1 for r in rows if r.get('lg') == 'eng'))

    def vector(e):
        c = collections.Counter(w for r in e for w in parts(r['t']))
        v = {w: k / len(e) * math.log(n / max(1, df[w])) for w, k in c.items() if k >= 2}
        size = math.sqrt(sum(x * x for x in v.values())) or 1
        return {w: x / size for w, x in v.items()}

    out = []  # [rows, their words]
    for e in sorted(evs, key=len, reverse=True):
        v = vector(e)
        best = max(out, key=lambda o: sum(x * o[1].get(w, 0) for w, x in v.items()), default=None)
        if best and sum(x * best[1].get(w, 0) for w, x in v.items()) >= ALIKE:
            best[0].extend(e)  # its words stay the larger one's own, so a chain of joins cannot wander off
        else:
            out.append([list(e), v])
    return [e for e, _ in out]


def measure(event):
    """(countries, tellings): the same words under two pins are one telling, one owner's tellings count once, and a
    telling with no known country adds no country."""
    seen = set()
    lands = set()
    tellings = 0
    for r in event:
        owner = collections.Counter(o for o in (r.get('do') or []) if o).most_common(1)
        key = owner[0][0] if owner and owner[0][1] * 2 > len(r.get('ds') or [1]) else r['u']
        text = frozenset(words(r['t']))
        if key in seen or text in seen:
            continue
        seen.update((key, text))
        tellings += 1
        c = country_of(r)
        if c:
            lands.add(c)
    return len(lands), tellings


def face(event):
    """The telling shown for the event: a plain headline (no "Update:" or "Explainer:" in front) with a picture, the one
    whose words the others share most, a short one before a long one."""
    held = common(event)

    def fit(r):
        own = words(r['t'])
        return sum(held[w] - 1 for w in own) / (len(own) + 4)

    return max(event, key=lambda r: (not HEAD.match(r['t']) and not ASIDE.search(r['t']), bool(r.get('im')), fit(r), r['ts']))


def world_top(rows, limit=60):
    """The day's events by countries, then tellings, then the newest. Each is a copy of its shown row with wc (countries),
    wt (tellings) and wo (up to eight other tellings: site, headline, link, country)."""
    ranked = []
    for ev in join([e for e in events(rows) if len(e) >= MIN_TELLINGS], rows):
        lands, tellings = measure(ev)
        if lands >= MIN_COUNTRIES and tellings >= MIN_TELLINGS:
            ranked.append((lands, tellings, max(r['ts'] for r in ev), ev))
    ranked.sort(key=lambda x: x[:3], reverse=True)
    out = []
    for lands, tellings, _, ev in ranked[:limit]:
        top = dict(face(ev))
        others, used, sites = [], {country_of(top)}, {top['d']}
        for r in sorted(ev, key=lambda r: -r.get('n', 1)):  # one a country first, so the list is as wide as the event
            c = country_of(r)
            if r['u'] != top['u'] and c and c not in used:
                site, link = told_in(r, c)
                if site in sites:
                    continue
                used.add(c)
                sites.add(site)
                others.append([site, r['t'], link, c])
        top['wc'], top['wt'], top['wo'] = lands, tellings, others[:8]
        out.append(top)
    return out
