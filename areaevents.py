"""What is on across a country, from one open calendar made of many agendas (world-view docs/CITY-EVENTS.md, "France").

The first is OpenAgenda's "Public events" on public.opendatasoft.com, read from the dataset's own records on
2026-12-20: licence "Open License v1.0" (Etalab's Licence Ouverte), publisher "OpenAgenda", rows updated daily. One
export call a run, no key.

It is many agendas in one, and not every agenda is a list of things to go to. In a fifteen-day window on 2026-12-20:
a ticket seller's shows (2,338, each hour marked available or sold out), cities, museums, libraries and theatres; and
also a dating service's meetups (1,853), blood drives (1,073), a test list (196) and job-centre sessions (158). Those
four are left out by agenda, in LEFT_OUT below, each with its reason, and counted in the index. Nothing else is
judged: an agenda not named there is shown.

Where a thing is: by its point, never by its town's name (the same town is written "PARIS" and "Paris"). The map is
cut in squares of CELL_LAT by CELL_LNG degrees. A square's file, `<key>/c/<iy>_<ix>.json`, holds the things within
REACH_KM of the square's centre for each of the next DAYS days, so a reader anywhere in the square asks for one file.
A thing is therefore written in several squares. A busy square keeps DAY_CAP things a day, taken in turn from each
kind, and says how many there were. Every thing kept has its own file, `<key>/e/<id>.json`.

The clock: the feed writes true moments ("2026-12-12T17:00:00+01:00", or the same moment with Z). Each is turned
into the hour on the wall in Paris, which is also the wall in Geneva, Brussels, Luxembourg and Monaco. A thing
anywhere else (Martinique, London) is left out and counted: its wall is another.

What this cannot do: know a thing was cancelled after the read, say whether what an agenda wrote is true, or rank by
how good a thing is. The rows carry no kind: one of the agenda's own keywords names it where the word is plain, a
ticket seller's row is what its seller and its title's own words say (seller_kind, each word read before it was
kept), and nothing finer is guessed (a thing with no kind is 'other' and gets no word). A picture is not kept at all.

    python3 -I cityevents.py            # runs this after the cities, into the same $EVENTS_OUT
"""
import datetime as dt
import gzip
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cityevents import DAYS, KIND_ORDER, UA, best_listing, in_turn, km, left_of, next_hour, one_each, plain, through_the_day  # noqa: E402

CELL_LAT, CELL_LNG = 0.2, 0.3   # a square: about 22 km north to south, 21 to 25 km east to west in France
REACH_KM = 30      # a square's file holds what is this near its centre
DAY_CAP = 60       # things kept for one day in one square
TIMED_SHARE = 45   # of them, at most this many with an hour; either side fills the other's room
HOURS_CAP = 200    # hours read of one thing in the window (a museum open every day has hundreds in a year)
MIN_RECORDS = 1000  # fewer than this from a country's calendar is a broken read: nothing is written

# Agendas that are not lists of things to go to, by the feed's own id of the agenda, each with its reason. Read from
# the feed on 2026-12-20 (fifteen days): 1,853, 1,073, 196 and 158 rows.
LEFT_OUT = {
    '8276243': "a dating service's meetups",   # RandoDate — apéros et randonnées entre célibataires
    '100309': 'blood drives',                  # Collectes de don du sang
    '734718': 'a test list',                   # TEST Loiret - Tourinsoft
    '38495884': 'job-centre sessions',         # Mes événements France Travail
}
# Agendas of ticket sellers: a place is bought, so the thing is booked. What it is: seller_kind, below.
TICKETS = {'1681273', '9969608', '9364747'}   # Fnac Spectacles, Shotgun, Seeticket

# An agenda's own keyword, in our kinds: only words that say one thing.
KEYWORDS = {
    'concert': 'music', 'musique': 'music', 'musique classique': 'music', 'jazz': 'music', 'chanson': 'music', 'opéra': 'music', 'rock': 'music',
    'théâtre': 'theatre', 'theatre': 'theatre', 'danse': 'dance', 'cirque': 'circus',
    'humour': 'comedy', 'stand-up': 'comedy', 'stand up': 'comedy', 'one man show': 'comedy',
    'cinéma': 'film', 'cinema': 'film', 'projection': 'film', 'film': 'film',
    'exposition': 'expo', 'expo': 'expo', 'photographie': 'expo', 'peinture': 'expo', 'art contemporain': 'expo',
    'festival': 'festival', 'randonnée': 'walk', 'balade': 'walk', 'promenade': 'walk',
    'conférence': 'talk', 'lecture': 'talk', 'débat': 'talk', 'table ronde': 'talk',
    'atelier': 'workshop', 'stage': 'workshop', 'sport': 'sport',
    'gastronomie': 'food', 'dégustation': 'food',
    'marché': 'fair', 'marché de noël': 'fair', 'brocante': 'fair', 'vide-grenier': 'fair', 'salon': 'fair',
    'nature': 'nature', 'jardin': 'nature',
    'jeune public': 'kids', 'enfants': 'kids', 'famille': 'kids', 'marionnettes': 'kids', 'spectacle enfants': 'kids', 'conte': 'kids',
    'spectacle': 'show',
}

AREAS = [
    {
        'key': 'fr/openagenda', 'name': 'OpenAgenda', 'tz': 'Europe/Paris', 'lang': 'fr',
        # France's mainland and Corsica, and the neighbours on the same clock.
        'countries': {'FR', 'CH', 'BE', 'LU', 'MC'}, 'box': (41.0, 51.6, -5.6, 10.6),
        'export': 'https://public.opendatasoft.com/api/explore/v2.1/catalog/datasets/evenements-publics-openagenda/exports/json',
        'select': 'uid,canonicalurl,title_fr,description_fr,conditions_fr,keywords_fr,updatedat,firstdate_begin,lastdate_end,timings,location_coordinates,location_name,location_address,location_countrycode,attendancemode,status,originagenda_title,originagenda_uid,registration',
        'source': {'name': 'OpenAgenda · Public events', 'licence': 'Licence Ouverte 1.0', 'credit': 'OpenAgenda (Licence Ouverte)',
                   'url': 'https://public.opendatasoft.com/explore/dataset/evenements-publics-openagenda/', 'licence_url': 'https://www.etalab.gouv.fr/licence-ouverte-open-licence/'},
    },
]

FREE = re.compile(r'\b(gratuit|gratuite|gratuits|entrée libre|accès libre|free)\b')
PAID = re.compile(r'€|\beuros?\b|\bpayant|\btarifs?\b|\bchf\b')
MUST = re.compile(r'(réservation|inscription)s? (obligatoire|requise|nécessaire|indispensable)|sur (réservation|inscription)')
SHOULD = re.compile(r'(réservation|inscription)s? (conseillée|recommandée|souhaitée)')


def cell_of(lat, lng):
    """The square a point is in: (iy, ix). The app works the same sum (web/shared/cityEvents.ts)."""
    return math.floor((lat + 90) * 5 + 1e-9), math.floor((lng + 180) * 10 / 3 + 1e-9)


def centre_of(iy, ix):
    return (iy + 0.5) / 5 - 90, (ix + 0.5) * 3 / 10 - 180


def cells_of(lat, lng):
    """Every square whose centre is within REACH_KM of the point: the squares whose file this thing is written in."""
    iy, ix = cell_of(lat, lng)
    out = []
    for y in range(iy - 2, iy + 3):
        for x in range(ix - 2, ix + 3):
            c = centre_of(y, x)
            if km(lat, lng, c[0], c[1]) <= REACH_KM:
                out.append((y, x))
    return out


def local(iso, tz):
    """A moment the feed wrote, as the day and hour on the wall of `tz`: ('2026-12-12', '17:00'), or None."""
    try:
        t = dt.datetime.fromisoformat(str(iso).replace('Z', '+00:00'))
    except ValueError:
        return None
    if t.tzinfo is None:
        return None
    t = t.astimezone(tz)
    return t.strftime('%Y-%m-%d'), t.strftime('%H:%M')


def loads(v):
    """A field the export writes as JSON inside a string (timings, status, registration), read; None when it is not."""
    if isinstance(v, (list, dict)):
        return v
    try:
        return json.loads(v) if isinstance(v, str) and v else None
    except ValueError:
        return None


def price_of(cond):
    """The price word from the agenda's own line on conditions: free, paid, cond (free for some), or ''."""
    c = cond.lower()
    free, paid = FREE.search(c), PAID.search(c)
    return 'cond' if free and paid else 'free' if free else 'paid' if paid else ''


def reserve_of(cond, ticketed):
    """Whether a place must be booked: must, should or ''."""
    c = cond.lower()
    if MUST.search(c) or ticketed:
        return 'must'
    return 'should' if SHOULD.search(c) else ''


# A ticket seller's row names no kind of ours (8 of the 2,649 in the feed of 2026-12-20 had a keyword we read). Until
# that day every such row was called a show. Forty read at random: 30 were; 10 were not (dated tickets to parks,
# exhibitions, club nights), and a basketball game showed on Home as "Show". What a seller's row is, from the seller
# and the title's own plain words; each word was read on that day's feed before it was kept:
#   night    every row of Shotgun, which sells nights out (20 of 20 read: club nights, parties, DJ sets)
#   sport    the title names a sport or a club's season, or the words under it speak of the match (all 46 read)
#   expo     the title says exhibition or permanent collection, or the place's own name begins "Musée" (27 of all
#            30: two operas played in a museum and a family workshop are the misses)
#   leisure  the title says ticket, pass, "daté" or entry (parks, an aquarium, a light trail, a wax museum: all 137;
#            an exhibition sold as a "billet simple" lands here too)
#   show     the rest (38 of 40 read: plays, comedy, concerts; a fight night and a workshop were the misses)
# The place's name is not read for the last three: a show at "Arena Futuroscope" or "Parc des Expositions" is a
# show, and a title's "Date" is not "daté".
NIGHT_SELLERS = {'9969608'}   # Shotgun
SPORT_TITLE = re.compile(r'\b(basket|basketball|rugby|handball|hockey|volley|volleyball|football)\b|saison 20\d\d ?/ ?20\d\d', re.I)
SPORT_ABOUT = re.compile(r'd[ée]but du match|coup d.envoi', re.I)
EXPO_TITLE = re.compile(r'\bexpositions?\b|\bcollections? permanentes?\b', re.I)
EXPO_PLACE = re.compile(r'^\s*mus[ée]e\b', re.I)
ENTRY_TITLE = re.compile(r'\bbillets?\b|\bpass\b|\bdatée?s?\b|^entr[ée]e\b|\bentr[ée]e (simple|libre)\b', re.I)


def seller_kind(agenda, title, place, about):
    """The one kind of a ticket seller's row whose keywords name none."""
    if agenda in NIGHT_SELLERS:
        return 'night'
    if SPORT_TITLE.search(title) or SPORT_ABOUT.search(about[:300]):
        return 'sport'
    if EXPO_TITLE.search(title) or EXPO_PLACE.search(place):
        return 'expo'
    if ENTRY_TITLE.search(title):
        return 'leisure'
    return 'show'


def event_of(r, area, first_day, last_day):
    """One of the feed's records as ours, or None with the reason: (event, None) or (None, 'why')."""
    agenda = str(r.get('originagenda_uid') or '')
    if agenda in LEFT_OUT:
        return None, f'agenda: {LEFT_OUT[agenda]}'
    title = ' '.join(str(r.get('title_fr') or '').split())
    if not title:
        return None, 'no title'
    status = (loads(r.get('status')) or {}).get('id')
    if status == 6:
        return None, 'cancelled'
    if (loads(r.get('attendancemode')) or {}).get('id') == 2:
        return None, 'online only'
    ll = r.get('location_coordinates') or {}
    lat, lng = ll.get('lat'), ll.get('lon')
    if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)) or (abs(lat) < 0.01 and abs(lng) < 0.01):
        return None, 'no place'
    box = area['box']
    if r.get('location_countrycode') not in area['countries'] or not (box[0] <= lat <= box[1] and box[2] <= lng <= box[3]):
        return None, 'elsewhere'
    tz = ZoneInfo(area['tz'])
    hours = []
    for t in (loads(r.get('timings')) or []):
        if not isinstance(t, dict):
            continue
        s, e = local(t.get('begin'), tz), local(t.get('end'), tz)
        if not s or not (first_day <= s[0] <= last_day):
            continue
        end = e[1] if e else ''
        all_day = s[1] == '00:00' and end in ('23:59', '00:00', '')
        sold = status == 5 or any(isinstance(a, dict) and a.get('status') == 'soldOut' for a in (t.get('availability') or []))
        hours.append((s[0], '' if all_day else s[1], '' if all_day else end, all_day, sold))
        if len(hours) >= HOURS_CAP:
            break
    hours = sorted(set(hours))
    if not hours:
        return None, 'not in the window'
    first, last = local(r.get('firstdate_begin'), tz), local(r.get('lastdate_end'), tz)
    ticketed = agenda in TICKETS
    kinds = []
    for word in (r.get('keywords_fr') or []):
        k = KEYWORDS.get(str(word).strip().lower())
        if k and k not in kinds:
            kinds.append(k)
    if ticketed and not kinds:
        kinds = [seller_kind(agenda, title, str(r.get('location_name') or ''), str(r.get('description_fr') or ''))]
    kinds.sort(key=KIND_ORDER.index)
    if not kinds:
        kinds = ['other']   # the agenda names no kind: the row gets no word, never a guessed one
    cond = ' '.join(str(r.get('conditions_fr') or '').split())
    book = ''
    for x in (loads(r.get('registration')) or []):
        if isinstance(x, dict) and x.get('type') == 'link' and str(x.get('value') or '').startswith('https://'):
            book = str(x['value'])
            break
    url = str(r.get('canonicalurl') or '')
    e = {
        'id': str(r.get('uid')),
        't': title[:160],
        'k': kinds,
        'from': first[0] if first else hours[0][0],
        'to': last[0] if last else hours[-1][0],
        'hours': hours,
        'v': ' '.join(str(r.get('location_name') or '').split())[:80],
        'a': ' '.join(str(r.get('location_address') or '').split())[:120],
        'la': round(lat, 5), 'lo': round(lng, 5),
        'p': price_of(cond),
        'pd': plain(cond, 140),
        'x': plain(r.get('description_fr'), 240),
        'u': url if url.startswith('https://') else '',
        'b': book[:400],
        'r': reserve_of(cond, ticketed),
        'ag': ' '.join(str(r.get('originagenda_title') or '').split())[:60],
        'up': (local(r.get('updatedat'), tz) or ('', ''))[0],
    }
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,24}', e['id']):
        return None, 'no id'
    if e['to'] < e['from']:
        e['to'] = e['from']
    return e, None


def on_day(e, day, after=''):
    """How the thing stands on `day`: None (not on), or {s, e, more, so}: its first hour that day, how many more
    it has (and s2, e2: the next one), and whether every hour of that day is sold out; s '' when it has no hour
    (the whole day). `after` is the place's clock when the day is today: hours already over are not counted."""
    todays = left_of([h for h in e['hours'] if h[0] == day], after)
    if not todays:
        return None
    timed = [h for h in todays if not h[3]]
    sold = all(h[4] for h in todays)
    if not timed:
        return {'s': '', 'e': '', 'more': 0, 'so': sold}
    return {'s': timed[0][1], 'e': timed[0][2], 'more': len(timed) - 1, 'so': sold, **next_hour(timed)}


def row_of(e, st):
    return {'id': e['id'], 't': e['t'], 'k': e['k'], **({'s': st['s'], 'e': st['e']} if st['s'] else {'to': e['to']}), **({'more': st['more']} if st['more'] else {}),
            **({'s2': st['s2'], 'e2': st['e2']} if st.get('s2') else {}),
            'v': e['v'], 'la': e['la'], 'lo': e['lo'], 'p': e['p'], **({'so': 1} if st['so'] else {})}   # its page's address is in its own file


def day_of(events, day, after='', gone=None):
    """One day of one square: every thing on that day counted once, DAY_CAP of them kept. None when nothing is on.
    `after`: see on_day. `gone`: a set that is given the (day, id) of each listing of a thing already in the day."""
    timed, running = [], []
    for e in events:
        st = on_day(e, day, after)
        if st:
            (timed if st['s'] else running).append(row_of(e, st))
    if not timed and not running:
        return None
    # One row a thing: a show listed twice (by two ticket sellers, or twice in its own agenda) is one.
    best = best_listing({e['id']: e for e in events})
    timed, twice_t = one_each(timed, best)
    running, twice_r = one_each(running, best)
    if gone is not None:
        gone.update((day, i) for i in twice_t + twice_r)
    by = {}
    for r in timed + running:
        by[r['k'][0]] = by.get(r['k'][0], 0) + 1
    room_timed = max(TIMED_SHARE, DAY_CAP - len(running))
    kept_timed = through_the_day(timed, min(room_timed, DAY_CAP))
    kept_running = in_turn(running, lambda r: (r['to'], r['id']), DAY_CAP - len(kept_timed))
    kept_timed.sort(key=lambda r: (r['s'], r['id']))
    kept_running.sort(key=lambda r: (r['to'], r['id']))
    return {'n': len(timed) + len(running), 'timed': len(timed), 'by': dict(sorted(by.items())), **({'twice': len(twice_t) + len(twice_r)} if twice_t or twice_r else {}),
            'events': kept_timed + kept_running}


def one_file(e, days, area, read):
    """A thing's own file: its hours in the window, its words, where it is, whose agenda it is from."""
    hours = [{'d': h[0], **({'s': h[1], 'e': h[2]} if not h[3] else {}), **({'so': 1} if h[4] else {})} for h in e['hours'] if days[0] <= h[0] <= days[-1]][:60]
    return {'city': area['key'], 'tz': area['tz'], 'read': read, 'source': area['source'], 'lang': area['lang'],
            **{k: e[k] for k in ('id', 't', 'k', 'from', 'to', 'v', 'a', 'la', 'lo', 'p', 'pd', 'x', 'u', 'b', 'r', 'ag', 'up')}, 'hours': hours}


def build(records, area, now):
    """Every file of one area: {path: object}, with what was left out and why in its index."""
    read = now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    today = now.astimezone(ZoneInfo(area['tz'])).date()
    clock = now.astimezone(ZoneInfo(area['tz'])).strftime('%H:%M')
    days = [(today + dt.timedelta(days=i)).isoformat() for i in range(DAYS)]
    events, left, seen, agendas = [], {}, set(), set()
    for r in records:
        e, why = event_of(r, area, days[0], days[-1])
        if e and e['id'] in seen:
            e, why = None, 'twice'
        if not e:
            left[why] = left.get(why, 0) + 1
            continue
        seen.add(e['id'])
        agendas.add(str(r.get('originagenda_uid') or ''))
        events.append(e)
    squares = {}
    for e in events:
        for c in cells_of(e['la'], e['lo']):
            squares.setdefault(c, []).append(e)
    files, kept, twice = {}, set(), set()
    busiest = 0
    for (iy, ix), there in sorted(squares.items()):
        out = {}
        for day in days:
            d = day_of(there, day, clock if day == days[0] else '', twice)
            if d:
                out[day] = d
                kept.update(r['id'] for r in d['events'])
                busiest = max(busiest, d['n'])
        if out:
            files[f"{area['key']}/c/{iy}_{ix}.json"] = {'city': area['key'], 'cell': f'{iy}_{ix}', 'tz': area['tz'], 'read': read, 'source': area['source'], 'days': out}
    by_id = {e['id']: e for e in events}
    for i in sorted(kept):
        files[f"{area['key']}/e/{i}.json"] = one_file(by_id[i], days, area, read)
    cells = sorted(p.rsplit('/', 1)[1][:-5] for p in files if '/c/' in p)
    files[f"{area['key']}/index.json"] = {
        'city': area['key'], 'name': area['name'], 'tz': area['tz'], 'read': read, 'records': len(records), 'things': len(events), 'kept': len(kept),
        'agendas': len(agendas), 'busiest': busiest, 'listed_twice': len(twice), 'cell': [CELL_LAT, CELL_LNG], 'reach_km': REACH_KM, 'cells': cells,
        'left': dict(sorted(left.items())), 'left_out_agendas': dict(sorted(LEFT_OUT.items())), 'source': area['source']}
    return files


def fetch(area, now):
    """The feed's records that are on in the window, in one call."""
    today = now.astimezone(ZoneInfo(area['tz'])).date()
    first, last = today - dt.timedelta(days=1), today + dt.timedelta(days=DAYS)
    q = urllib.parse.urlencode({'select': area['select'], 'where': f"firstdate_begin <= date'{last.isoformat()}' AND lastdate_end >= date'{first.isoformat()}'"})
    req = urllib.request.Request(f"{area['export']}?{q}", headers={'User-Agent': UA, 'Accept': 'application/json', 'Accept-Encoding': 'gzip'})
    with urllib.request.urlopen(req, timeout=300) as r:
        raw = r.read()
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    return json.loads(raw)


def run(out, now):
    """Every area written under `out`. Returns (areas for the top index, names of the ones that failed)."""
    done, failed = [], []
    for area in AREAS:
        try:
            records = fetch(area, now)
        except Exception as err:  # an area that does not answer is left out of this run; nothing is published then
            print(f"{area['key']}: not read ({type(err).__name__})")
            failed.append(area['key'])
            continue
        if not isinstance(records, list) or len(records) < MIN_RECORDS:
            print(f"{area['key']}: {len(records) if isinstance(records, list) else 'no'} records, fewer than {MIN_RECORDS}: not written")
            failed.append(area['key'])
            continue
        files = build(records, area, now)
        for path, obj in files.items():
            full = os.path.join(out, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as f:
                json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
        idx = files[f"{area['key']}/index.json"]
        print(f"{area['key']}: {idx['records']} records, {idx['things']} things from {idx['agendas']} agendas, {idx['kept']} kept in {len(idx['cells'])} squares, busiest day of a square {idx['busiest']}, left out {idx['left']}")
        done.append({**{k: idx[k] for k in ('city', 'name', 'tz', 'read')}, 'cells': len(idx['cells'])})
    return done, failed
