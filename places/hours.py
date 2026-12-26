"""Opening hours and photos for OuterView's places (world-view docs/HOURS.md, Game Plan row 25, modules 1 and 2).

Once a week: OpenStreetMap's places with `opening_hours` (OpenStreetMap US's Layercake `pois.parquet`, read with DuckDB,
only the columns needed) are matched to each city's places on OuterView's Boards (Overture ids), by name within 80 m,
and each match's hours are worked out for the next 14 days in the place's own time zone, with its country's public
holidays (the `opening-hours` crate's Python build, MIT or Apache-2.0). The output is plain minutes, so the app needs no
parser, and hours older than two weeks are never shown.

Photos (module 2): a matched OpenStreetMap object's `wikidata` id gives its Wikidata image (P18, the Wikidata Query
Service, 300 ids a query); Wikimedia Commons gives each file's author and licence (extmetadata, 50 files a call, one
call at a time). A file with no author is kept only when it is public domain or CC0. Every Commons file allows reuse.

Closed places (row 25's last piece): Overture's own `operating_status` for our places, read from its newest release (id
and status only, from each of its place files): a place closed for good leaves the shelves, one closed for now says so.

Writes out/<cc>_<name>.json per city and out/index.json; the workflow publishes them on the `hours` branch, rewritten
each run. This script is the method of matching that ODbL 4.6 asks us to offer; the files are the OSM-derived table.
Data: (c) OpenStreetMap contributors, ODbL 1.0. Places: Overture Maps (see places/README.md).

    python3 -I places/hours.py                  # every city (the full extract, about 10 minutes of reading)
    python3 -I places/hours.py fr/paris de/berlin  # a few cities, read box by box from the file
"""
import datetime as dt
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.request

import urllib.parse
import html as htmllib

import duckdb
from zoneinfo import ZoneInfo
import opening_hours as oh

LAYERCAKE = 'https://data.openstreetmap.us/layercake/pois.parquet'
SITE = 'https://outerview.world'
UA = 'OuterView hours job (https://outerview.world; https://github.com/Gwapspec/outerview-news)'
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('HOURS_OUT', os.path.join(HERE, '..', 'out-hours'))
DAYS = 14
NEAR_M = 80
MARGIN = 0.002  # degrees around a city's places when reading OpenStreetMap
LANGS = ('en', 'es', 'pt', 'fr', 'de', 'it', 'ja', 'ko', 'zh', 'ru', 'ar', 'hi')  # the app's twelve
# Names (world-view docs/CUT.md, E3): a place's name in another of the app's languages, from OpenStreetMap's name:xx.
NAMED = "list_has_any(map_keys(names), ['" + "', '".join(LANGS) + "'])"
WANTED = f'name IS NOT NULL AND (opening_hours IS NOT NULL OR wikidata IS NOT NULL OR {NAMED})'
WDQS = 'https://query.wikidata.org/sparql'
OVERTURE = 'https://overturemaps-us-west-2.s3.amazonaws.com'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
PICTURE = {'image/jpeg', 'image/png', 'image/webp', 'image/svg+xml', 'image/tiff'}


def fold(s):
    """A name as compared: no accents, lower case, letters and digits only."""
    s = unicodedata.normalize('NFKD', str(s or '')).lower()
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^\w]+', ' ', s, flags=re.UNICODE).replace('_', ' ').strip()


def same_name(a, b):
    """Two folded names are the same place's: equal, or one is the other with a word or two more ("Zara" is not
    "Zara Home": the shorter must be at least two thirds of the longer, and 4 letters or more)."""
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 4 and len(short) >= 0.66 * len(long_) and (long_.startswith(short + ' ') or long_.endswith(' ' + short) or f' {short} ' in f' {long_} ')


CJK = re.compile('[\u1100-\u11ff\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af]')  # kana, Han, Hangul (folded: its letters): no spaces
BRANCH_END = tuple(fold(x) for x in ('店', '점'))  # "新宿西口店" (Japanese, Chinese), "강남점" (Korean): a branch
BRANCH_WORDS = set('駅前東西南北口本館号')  # what a place word in a branch adds: 駅前 (by the station), 西口 (west exit), 本 (main)


def branch_of(ours, theirs, where):
    """Our name (written without spaces, `ours`) is theirs with a branch after it: "ロイヤルホスト新宿店" is the Shinjuku
    branch of "ロイヤルホスト" (Royal Host), "東急ステイ西新宿" the Nishi-Shinjuku one of "東急ステイ" (Tokyu Stay). The rest
    must be a branch: ending in 店 or 점, or made of the place's own address (`where`) and the few words a branch adds.
    A restaurant inside a hotel is not the hotel ("京王プラザホテル樹林" is not "京王プラザホテル": 樹林 is no branch)."""
    if len(theirs) < 3 or not ours.startswith(theirs) or not CJK.search(theirs):
        return False
    rest = ours[len(theirs):]
    if len(rest) < 2 or len(rest) > 12 or not CJK.search(rest):
        return False
    return rest.endswith(BRANCH_END) or all(c in where or c in BRANCH_WORDS for c in rest)


def metres(la1, lo1, la2, lo2):
    r = math.radians
    h = math.sin(r(la2 - la1) / 2) ** 2 + math.cos(r(la1)) * math.cos(r(la2)) * math.sin(r(lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def get_json(url):
    # Our own site builds a city's list for a visit with a hand on it, and gives a robot only what is kept (world-view docs/PEOPLE-FIRST.md): this job is
    # ours and says so. Without it 156 of 268 cities came back empty on 2026-12-26, and were left out without a word.
    req = urllib.request.Request(url, headers={'user-agent': UA, **({'cookie': 'ov_hand=1'} if url.startswith(SITE + '/') else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _again_ids():
    """The thin first cities read again (again.json): the site holds their old rows AND the new ones, so their places
    are read from the site, never from the new file alone (that would drop the old rows' hours, photos and names)."""
    try:
        with open(os.path.join(HERE, 'again.json'), encoding='utf-8') as f:
            return {c['id'] for c in json.load(f)['cities']}
    except (OSError, ValueError, KeyError):
        return set()


AGAIN_IDS = _again_ids()
SILENT = []  # cities asked of the site that gave no places
SILENT_MAX = 10  # more than this many and nothing is published: the branch is written whole, so a city left out loses its hours


def site_places(answer):
    """The places in the site's answer; none when it held the list back or has none."""
    return [] if not isinstance(answer, dict) or answer.get('held') else (answer.get('items') or [])


def from_file(city_id):
    """Whether a city's places are read from its seed file (else from the site)."""
    return city_id not in AGAIN_IDS and os.path.exists(os.path.join(HERE, 'data', city_id.replace('/', '_') + '.jsonl'))


def our_places(city_id):
    """A city's places on the Boards: the seed file when the job made it, else the site's answer (the first cities were
    seeded by hand and live only in the site's database; the thin ones read again hold both). Every shelf holds 60 at most."""
    path = os.path.join(HERE, 'data', city_id.replace('/', '_') + '.jsonl')
    if from_file(city_id):
        with open(path, encoding='utf-8') as f:
            return [json.loads(line) for line in f if line.strip()]
    for wait in (0, 5, 20):
        time.sleep(wait)
        try:
            got = site_places(get_json(f'{SITE}/api/pois?place={city_id}&n=60'))
        except Exception as e:  # noqa: BLE001 - one city's miss is not the run's
            print(f'  {city_id}: the site did not answer ({e})', flush=True)
            continue
        if got:
            return got
    SILENT.append(city_id)
    return []


def osm_rows(con, table, box):
    xmin, ymin, xmax, ymax = box
    return con.execute(
        f"""SELECT type, id, name, names, opening_hours, wikidata, (bbox.xmin + bbox.xmax) / 2 AS lng, (bbox.ymin + bbox.ymax) / 2 AS lat, amenity
            FROM {table} WHERE bbox.xmin BETWEEN ? AND ? AND bbox.ymin BETWEEN ? AND ?""",
        [xmin, xmax, ymin, ymax],
    ).fetchall()


def names_of(row):
    _, _, name, names, *_ = row
    out = {fold(n) for n in (name or [])}
    for vals in (names or {}).values():
        out.update(fold(n) for n in (vals or []))
    out.discard('')
    return out


def keep_names(nm, own):
    """The names worth showing (docs/CUT.md E3 in world-view): one with a letter in it (Can Do's French name in
    OpenStreetMap is "100¥"), and not a piece of another name of the same place (its Chinese name "歌舞伎町" is the
    district in "東横INN新宿歌舞伎町", not the hotel; "Doutor" is a piece of "Doutor Coffee Shop")."""
    folded = {k: fold(v) for k, v in nm.items()}
    every = set(folded.values()) | {own}
    out = {}
    for k, v in nm.items():
        f = folded[k]
        if not any(c.isalpha() for c in v) or not f:
            continue
        if any(f != o and f in o for o in every if o):
            continue
        out[k] = v
    return out


KNOWN = 'https://raw.githubusercontent.com/Gwapspec/outerview-news/known/known.jsonl'


def known_places():
    """The places people know (known.py, once a month) by the city nearest to each: the site lists them, and most are in no
    seed file, so their hours, names and "closed for good" were never looked up. None when the file cannot be read."""
    try:
        text = urllib.request.urlopen(urllib.request.Request(KNOWN, headers={'user-agent': UA}), timeout=60).read().decode('utf-8')
        out = {}
        for line in text.split('\n'):
            if line.strip():
                r = json.loads(line)
                out.setdefault(r['in'][0][0], []).append({k: r.get(k) for k in ('id', 'name', 'lat', 'lng', 'addr', 'locality')})
        return out
    except Exception as e:  # noqa: BLE001 - without it the run is as before
        print(f'known: not read ({e})', flush=True)
        return {}


def with_known(places, known):
    """A city's places and the known ones it does not hold yet, each once."""
    have = {p.get('id') for p in places}
    return places + [k for k in known if k['id'] not in have]


def match(places, candidates, exact=False):
    """Each of our places to at most one OpenStreetMap object (the nearest with the same name within 80 m), and each
    object to at most one of our places (the nearest). `exact` (for names): the very name, spaces aside ("パークハイアット
    東京" is "パーク ハイアット 東京"), or ours is theirs with a branch after it (`branch_of`); not one with any word more (a
    restaurant inside the Keio Plaza Hotel is not "Keio Plaza Hotel")."""
    if exact:
        def same(a, b, where):
            a, b = a.replace(' ', ''), b.replace(' ', '')
            return a == b or branch_of(a, b, where)
    else:
        def same(a, b, where):
            return same_name(a, b)
    cells = {}
    for c in candidates:
        cells.setdefault((round(c[7], 3), round(c[6], 3)), []).append(c)
    best = {}  # osm key -> (metres, place, row)
    for p in places:
        n = fold(p.get('name'))
        if not n:
            continue
        la, lo = p['lat'], p['lng']
        where = fold(f"{p.get('addr') or ''} {p.get('locality') or ''}").replace(' ', '')
        found = None
        for dla in (-0.001, 0, 0.001):
            for dlo in (-0.001, 0, 0.001):
                for c in cells.get((round(la + dla, 3), round(lo + dlo, 3)), []):
                    m = metres(la, lo, c[7], c[6])
                    if m <= NEAR_M and any(same(n, x, where) for x in names_of(c)) and (found is None or m < found[0]):
                        found = (m, c)
        if found:
            key = f'{found[1][0][0]}{found[1][1]}'
            if key not in best or found[0] < best[key][0]:
                best[key] = (found[0], p, found[1])
    return [(p, c) for _, p, c in best.values()]


# A market's name says so (2026-12-17: amenity=marketplace also tags a croquette shop in Tokyo, "Rock Show" and "Centro
# Pokémon" in Mexico City): a market word in one of its names, in any language, or a Wikidata link. Latin words are
# read on the folded name (no accents, lower case); the others on the name as written (folding splits Hangul).
MARKET_LATIN = re.compile(
    r'(market|markt|marche|mercad|mercat|bazaar|bazar|rastro|tianguis|palengke|markkina|kauppatori|trznica|tržnica|rynek|rynok'
    r'|piac|souk|pazar|pasar|vasar|basar|mercatino|cars[iı])'
    r'|\b(suq|soko|sokoni|feira|feria|torg|torget|trh|cho|haat|mandi|tori|marked|marknad|halles)\b|\btorv'
)
MARKET_OTHER = re.compile(r'市場|市场|市集|集市|夜市|朝市|マーケット|マルシェ|마켓|시장|장터|ตลาด|рынок|ярмарк|базар|сук|سوق|بازار|שוק|बाज़ार|बाजार|मंडी|हाट|বাজার|হাট|சந்தை')
NOT_MARKET = re.compile(r'supermarket|supermercado|supermarche|supermarkt|hypermarket|minimarket|minimarkt|minimercado')


def market_named(names, wikidata):
    """True when one of a marketplace's names has a market word, or it has a Wikidata link."""
    if wikidata and re.fullmatch(r'Q\d+', wikidata):
        return True
    for n in names:
        f = fold(n)
        if NOT_MARKET.search(f):
            return False
        if MARKET_LATIN.search(f) or MARKET_OTHER.search(n.lower()):
            return True
    return False


def market_days(cands, now):
    """Market days (world-view docs/MARKET-DAYS.md): OpenStreetMap's marketplaces in a city's box (amenity=marketplace)
    that have a name and hours, each with its next 14 days on its own clock, the way the shops' hours are worked out. One
    without hours is left out: we cannot say when it is on. A market drawn twice (a point and its outline, one name within
    200 m) is one. Names in the app's languages where OpenStreetMap has them, as the places' names are kept."""
    out = []
    for c in cands:
        if len(c) < 9 or c[8] != 'marketplace' or not c[4]:
            continue
        name = next((x.strip() for x in (c[2] or []) if x and x.strip()), '')
        every = [x for x in (c[2] or []) if x] + [x for vals in (c[3] or {}).values() for x in (vals or []) if x]
        if not name or not market_named(every, c[5]):
            continue
        if any(fold(m['name']) == fold(name) and metres(m['lat'], m['lng'], c[7], c[6]) < 200 for m in out):
            continue
        w = window(c[4], c[7], c[6], now)
        if w is None or not w[1]:
            continue
        d0, flat, note = w
        m = {'osm': f'{c[0][0]}{c[1]}', 'name': name[:100], 'lat': round(c[7], 5), 'lng': round(c[6], 5), 'd': d0, 'o': flat}
        own = fold(name)
        nm = {}
        for lang in LANGS:
            v = next((x.strip() for x in ((c[3] or {}).get(lang) or []) if x and x.strip()), '')
            if v and fold(v) != own:
                nm[lang] = v[:100]
        nm = keep_names(nm, own)
        if nm:
            m['nm'] = nm
        if note:
            m['n'] = note
        if c[5] and re.fullmatch(r'Q\d+', c[5]):
            m['wd'] = c[5]
        out.append(m)
    return out


def window(value, lat, lng, now):
    """The next 14 days of a place's hours: (its local date today, [open start, end, ...] in minutes from that date's
    midnight on the place's own clock, a comment or ''), or None when OpenStreetMap's value cannot be read. The parser
    finds the time zone and the country's holidays from the coordinates."""
    try:
        h = oh.OpeningHours(value, coords=(lat, lng))
        first = next(h.intervals(now), None)
        if first is None:
            return None
        tz = first[0].tzinfo
        d0 = first[0].date()
        start = dt.datetime.combine(d0, dt.time(0, 0), tzinfo=tz)
        end = start + dt.timedelta(days=DAYS)
        flat, note = [], ''
        for a, b, state, comment in h.intervals(start, end):
            b = end if b is None or b > end else b
            s = (a.date() - d0).days * 1440 + a.hour * 60 + a.minute
            e = (b.date() - d0).days * 1440 + b.hour * 60 + b.minute
            if state == oh.State.OPEN and e > s:
                if flat and flat[-1] == s:
                    flat[-1] = e  # one stretch, not two touching ones
                else:
                    flat += [s, e]
            elif state == oh.State.CLOSED and comment and not note:
                note = comment.strip()[:100]
        return d0.isoformat(), flat, note
    except Exception:  # noqa: BLE001 - a value the parser cannot read is left out
        return None


def main(args):
    os.makedirs(OUT, exist_ok=True)
    # Every city on the site (the first ones were seeded by hand and are not in the seed queue): id, name, cc, lat, lng.
    every = json.load(open(os.path.join(HERE, '..', 'cities.json'), encoding='utf-8'))['cities']
    cities = [{'id': c[0]} for c in every if not args or c[0] in args]
    con = duckdb.connect()
    con.execute('INSTALL httpfs; LOAD httpfs;')
    t0 = time.time()
    if len(cities) > 20:
        # The full extract: every named place with hours, once (only five columns are read).
        con.execute(
            f"""CREATE TABLE osm AS SELECT type, id, name, names, opening_hours, wikidata, bbox, amenity FROM read_parquet('{LAYERCAKE}')
                WHERE {WANTED}"""
        )
        table = 'osm'
        print(f'extract: {con.execute("SELECT count(*) FROM osm").fetchone()[0]} named places with hours, a Wikidata link or names, {time.time() - t0:.0f} s', flush=True)
    else:
        table = f"(SELECT * FROM read_parquet('{LAYERCAKE}') WHERE {WANTED})"
    today = dt.datetime.now(ZoneInfo('UTC'))
    made = today.strftime('%Y-%m-%dT%H:%MZ')  # to the minute: two runs in a day are told apart
    done, total, unread, n_markets = {}, 0, 0, 0  # city -> (rows, {place id: wikidata id}, places, names, markets)
    ids = {}  # city -> our place ids (for Overture's closed ones)
    known = known_places()
    print(f'known: {sum(len(v) for v in known.values())} places in {len(known)} cities', flush=True)
    for i, city in enumerate(cities):
        places = our_places(city['id'])
        if not places:
            continue
        places = with_known(places, known.get(city['id'], []))
        lats = [p['lat'] for p in places]
        lngs = [p['lng'] for p in places]
        box = (min(lngs) - MARGIN, min(lats) - MARGIN, max(lngs) + MARGIN, max(lats) + MARGIN)
        rows, wds = [], {}
        cands = osm_rows(con, table, box)
        # Two matchings, each the nearest same-named object of its kind: one with hours, one with a Wikidata link. (One
        # matching over both let a nearer building with a Wikidata link and no hours take a place's hours away.)
        for p, c in match(places, [c for c in cands if c[5] and re.fullmatch(r'Q\d+', c[5])]):
            wds[p['id']] = c[5]
        for p, c in match(places, [c for c in cands if c[4]]):
            if c[5] and re.fullmatch(r'Q\d+', c[5]):
                wds.setdefault(p['id'], c[5])
            w = window(c[4], c[7], c[6], today)
            if w is None:
                unread += 1
                continue
            d0, flat, note = w
            row = {'id': p['id'], 'osm': f'{c[0][0]}{c[1]}', 'd': d0, 'o': flat}
            if note:
                row['n'] = note
            if c[5]:
                row['wd'] = c[5]
            rows.append(row)
        # Names: the nearest object of the very same name holding a name in one of the app's languages; each name kept when it is
        # not our own name again, and OpenStreetMap's own `name` (`_`) when it differs from ours ("Century Southern Tower
        # Hotel" where ours is 小田急ホテルセンチュリーサザンタワー). Names are names: nothing here is translated.
        named = []
        for p, c in match(places, [c for c in cands if c[3] and any(k in LANGS for k in c[3])], exact=True):
            own = fold(p.get('name'))
            again = lambda v: fold(v).replace(' ', '') == own.replace(' ', '')  # our own name, spaces aside  # noqa: E731
            nm = {}
            for lang in LANGS:
                v = next((x.strip() for x in (c[3].get(lang) or []) if x and x.strip()), '')
                if v and not again(v):
                    nm[lang] = v[:100]
            v = next((x.strip() for x in (c[2] or []) if x and x.strip()), '')
            if v and not again(v):
                nm['_'] = v[:100]
            nm = keep_names(nm, own)
            if nm:
                named.append({'id': p['id'], 'osm': f'{c[0][0]}{c[1]}', 'nm': nm})
        markets = market_days(cands, today)
        ids[city['id']] = [p['id'] for p in places if p.get('id')]
        if rows or wds or named or markets:
            done[city['id']] = (rows, wds, len(places), named, markets)
            n_markets += len(markets)
            total += len(rows)
        if (i + 1) % 200 == 0 or len(cities) <= 20:
            print(f'{i + 1}/{len(cities)} {city["id"]}: {len(rows)} of {len(places)} with hours, {len(wds)} with a Wikidata link, {len(named)} with names ({time.time() - t0:.0f} s)', flush=True)
        if not from_file(city['id']):
            time.sleep(0.3)  # the site's answer: gently
    print(f'hours: {total} places in {sum(1 for r, *_ in done.values() if r)} cities; {unread} values the parser could not read; {time.time() - t0:.0f} s', flush=True)
    print(f'markets: {n_markets} with hours in {sum(1 for v in done.values() if v[4])} cities', flush=True)
    print(f'silent: {len(SILENT)} cities gave no places {SILENT[:12]}', flush=True)
    if len(SILENT) > SILENT_MAX:
        sys.exit(f'{len(SILENT)} cities gave no places: nothing published, the last good files stay')

    # Photos: Wikidata's image for each linked place, then each file's author and licence from Commons.
    every_wd = sorted({q for _, wds, *_ in done.values() for q in wds.values()})
    images = wikidata_images(every_wd)
    credits = commons_credits(sorted(set(images.values())))
    print(f'photos: {len(every_wd)} Wikidata links, {len(images)} with an image, {len(credits)} with a usable credit ({time.time() - t0:.0f} s)', flush=True)

    # Closed: Overture's word for our places.
    shut = overture_closed(con)
    closed = {c: [{'id': i, 's': shut[i]} for i in lst if i in shut] for c, lst in ids.items()}
    closed = {c: v for c, v in closed.items() if v}
    print(f'closed: {sum(len(v) for v in closed.values())} of our places in {len(closed)} cities ({sum(1 for v in closed.values() for x in v if x["s"] == "perm")} for good) ({time.time() - t0:.0f} s)', flush=True)
    for c in closed:
        if c not in done:
            done[c] = ([], {}, len(ids.get(c, [])), [], [])

    index = {}
    for city_id, (rows, wds, n_places, named, markets) in done.items():
        photos = []
        for pid, q in wds.items():
            f = images.get(q)
            cr = credits.get(f) if f else None
            if cr:
                photos.append({'id': pid, 'wd': q, 'f': f, **cr})
        shut_here = closed.get(city_id, [])
        if not rows and not photos and not shut_here and not named and not markets:
            continue
        with open(os.path.join(OUT, f"{city_id.replace('/', '_')}.json"), 'w', encoding='utf-8') as fh:
            json.dump({'place': city_id, 'made': made, 'rows': rows, 'photos': photos, 'closed': shut_here, 'names': named, 'markets': markets}, fh, ensure_ascii=False, separators=(',', ':'))
        index[city_id] = {'n': len(rows), 'ph': len(photos), 'shut': len(shut_here), 'nm': len(named), 'mk': len(markets), 'of': n_places, 'made': made}
    with open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8') as fh:
        json.dump(index, fh, separators=(',', ':'))
    print(f'done: {sum(v["n"] for v in index.values())} places with hours, {sum(v["ph"] for v in index.values())} with a photo, {sum(v["nm"] for v in index.values())} with names, {len(index)} cities; {time.time() - t0:.0f} s', flush=True)


def overture_closed(con):
    """Overture's newest release: every place it marks closed, by id ('perm' closed for good, 'temp' closed for now).
    Only two columns of each place file are read."""
    try:
        listing = urllib.request.urlopen(urllib.request.Request(f'{OVERTURE}/?list-type=2&prefix=release/&delimiter=/', headers={'user-agent': UA}), timeout=60).read().decode()
        release = sorted(re.findall(r'<Prefix>release/([^<]+)/</Prefix>', listing))[-1]
        files = urllib.request.urlopen(urllib.request.Request(f'{OVERTURE}/?list-type=2&prefix=release/{release}/theme=places/type=place/&max-keys=1000', headers={'user-agent': UA}), timeout=60).read().decode()
        urls = [f'{OVERTURE}/{k}' for k in re.findall(r'<Key>([^<]+\.parquet)</Key>', files)]
        rows = con.execute(f"SELECT id, operating_status FROM read_parquet({urls!r}) WHERE operating_status IN ('permanently_closed', 'temporarily_closed')").fetchall()
        print(f'overture {release}: {len(urls)} place files, {len(rows)} closed', flush=True)
        return {i: ('perm' if s == 'permanently_closed' else 'temp') for i, s in rows}
    except Exception as e:  # noqa: BLE001 - without it the shelves are as before
        print(f'overture: not read ({e})', flush=True)
        return {}


def post_json(url, data, accept='application/json'):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), headers={'user-agent': UA, 'accept': accept, 'content-type': 'application/x-www-form-urlencoded'})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def wikidata_images(qids):
    """Wikidata id -> its image's file name (P18, the first one), 300 ids a query, one query at a time."""
    out = {}
    for i in range(0, len(qids), 300):
        part = qids[i:i + 300]
        q = 'SELECT ?item ?img WHERE { VALUES ?item { ' + ' '.join(f'wd:{x}' for x in part) + ' } ?item wdt:P18 ?img }'
        for attempt in range(3):
            try:
                res = post_json(WDQS, {'query': q, 'format': 'json'}, 'application/sparql-results+json')
                for b in res['results']['bindings']:
                    item = b['item']['value'].rsplit('/', 1)[-1]
                    name = urllib.parse.unquote(b['img']['value'].rsplit('/', 1)[-1]).replace('_', ' ')
                    out.setdefault(item, name)
                break
            except Exception as e:  # noqa: BLE001 - try again, then go on without these
                print(f'  wikidata {i}: {e}', flush=True)
                time.sleep(10 * (attempt + 1))
        time.sleep(1)
    return out


def plain(s, cap=80):
    """Commons' HTML credit as plain words."""
    s = htmllib.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))
    return re.sub(r'\s+', ' ', s).strip()[:cap]


def commons_credits(files):
    """File name -> {a: author, l: licence, lu: its link, t: a 960-pixel picture}, 50 files a call, under 5 calls a second.
    Only pictures; a file with no author only when public domain or CC0."""
    out = {}
    for i in range(0, len(files), 50):
        part = files[i:i + 50]
        try:
            res = post_json(COMMONS, {'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'imageinfo', 'iiprop': 'url|mime|extmetadata', 'iiurlwidth': '960', 'iiextmetadatafilter': 'Artist|LicenseShortName|LicenseUrl', 'titles': '|'.join('File:' + f for f in part)})
        except Exception as e:  # noqa: BLE001
            print(f'  commons {i}: {e}', flush=True)
            time.sleep(5)
            continue
        for pg in res.get('query', {}).get('pages', []):
            info = (pg.get('imageinfo') or [None])[0]
            if not info or info.get('mime') not in PICTURE or not info.get('thumburl'):
                continue
            meta = info.get('extmetadata') or {}
            author = plain((meta.get('Artist') or {}).get('value'))
            lic = plain((meta.get('LicenseShortName') or {}).get('value'), 40)
            free = re.search(r'public domain|cc0|pd', lic, re.I)
            if not lic or (not author and not free):
                continue
            name = pg['title'].split(':', 1)[1]
            out[name] = {'a': author or 'Unknown author', 'l': lic, 'lu': (meta.get('LicenseUrl') or {}).get('value') or '', 't': info['thumburl'].split('?', 1)[0]}
        time.sleep(0.3)
    return out


if __name__ == '__main__':
    main(sys.argv[1:])
