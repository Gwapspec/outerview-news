"""What is on in a city, from the city's own open calendar (world-view docs/CITY-EVENTS.md).

Lisbon joined on 2026-12-24, through a reader of its own (lisbon.py), and Buenos Aires on 2026-12-30 (buenosaires.py). The first city is Paris: "Que faire à Paris ?", the City of Paris's own agenda, published as open data under the
Open Database License (read from the dataset's own metadata on 2026-12-20: licence "Open Database License (ODbL)",
publisher "Direction de la Communication - Ville de Paris", updated daily). One export call a run, no key.

For each of the next DAYS days on the city's own clock this writes one small file, `<cc>/<city>/<day>.json`: the
things on that day, the timed ones first (a concert at 21:00), then the ones that run for weeks (an exhibition
"until 30 June"). A big city lists hundreds a day, so a day's file keeps DAY_CAP of them, taken in turn from each
kind so that no one kind fills the list, and says how many there were (`n`, `by`). Every thing kept has its own
file, `<cc>/<city>/e/<id>.json`, with all of its hours in the window, its words and its price line.

The feed's clock: it writes an hour as "2026-12-27T21:00:00+02:00" in `occurrences` and "2026-12-27T21:00:00+00:00"
in `date_start`, whatever the season. The hour on the wall, 21:00, is the true one: checked against three events'
own pages on paris.fr on 2026-12-20 (each page wrote the same hour as the feed's wall clock). So only the wall
clock is read, and it is the city's local time. An end at or before its start is after midnight.

What this cannot do: know that a thing was cancelled after the read, say what a long run's hours are on a given day
(the feed gives a first and a last day, the page has the hours), or rank by how good a thing is (the feed has no
such number). A picture with no credit in the feed is not kept, and a picture is written in a thing's own file only:
the licence covers the calendar, and a picture is its maker's.

    python3 -I cityevents.py            # writes $EVENTS_OUT/<cc>/<city>/…, and index.json
"""
import datetime as dt
import html
import json
import math
import os
import re
import shutil
import sys
import unicodedata
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

OUT = os.environ.get('EVENTS_OUT', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out-events'))
UA = 'OuterView news job (https://outerview.world)'
DAYS = 15        # today and the next fourteen days, on the city's clock
DAY_CAP = 120    # things kept for one day
TIMED_SHARE = 84  # of them, at most this many with an hour (the rest run for days); either side fills the other's room
MAX_KM = 60      # further from the city's centre than this is another place
MIN_RECORDS = 50  # fewer than this from a big city's calendar is a broken read: nothing is written
SAME_M = 150      # two listings this near, at the same hour, under one name, are one thing listed twice

# The city's tags, in our few kinds. A thing's first kind, in KIND_ORDER, is the word its row says. 'show' is a ticket
# seller's row whose title says nothing plainer (areaevents.py, seller_kind); 'other' is a row whose source names no
# kind: it gets no word at all.
KIND_ORDER = ['music', 'theatre', 'dance', 'comedy', 'circus', 'film', 'expo', 'festival', 'walk', 'talk', 'workshop',
              'sport', 'food', 'fair', 'night', 'nature', 'kids', 'show', 'community', 'leisure', 'other']
PARIS_TAGS = {
    'Concert': 'music', 'Spectacle musical': 'music',
    'Théâtre': 'theatre', 'Danse': 'dance', 'Humour': 'comedy', 'Cirque': 'circus', 'Ecrans': 'film',
    'Expo': 'expo', 'Art contemporain': 'expo', 'Photo': 'expo', 'Peinture': 'expo', 'Street-art': 'expo', 'BD': 'expo',
    'Festival': 'festival', 'Balade urbaine': 'walk',
    'Conférence': 'talk', 'Littérature': 'talk', 'Histoire': 'talk', 'Sciences': 'talk', 'Innovation': 'talk', 'Numérique': 'talk',
    'Atelier': 'workshop', 'Sport': 'sport', 'Gourmand': 'food', 'Salon': 'fair', 'Brocante': 'fair', 'Nuit': 'night',
    'Nature': 'nature', 'Enfants': 'kids',
    'Solidarité': 'community', 'Santé': 'community', 'Senior': 'community', 'Handicap': 'community', 'Prévention': 'community', 'LGBT': 'community',
    'Loisirs': 'leisure',
}
PARIS_PRICE = {'gratuit': 'free', 'payant': 'paid', 'gratuit sous condition': 'cond', 'conso': 'cond'}
# Whether a place must be booked: the feed's access_type ("obligatoire", "conseillée", "non"; read 2026-12-20).
PARIS_BOOK = {'obligatoire': 'must', 'conseillée': 'should', 'conseillee': 'should'}

FEEDS = [
    {
        'city': 'fr/paris', 'name': 'Paris', 'tz': 'Europe/Paris', 'lat': 48.8566, 'lng': 2.3522, 'lang': 'fr',
        'export': 'https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/que-faire-a-paris-/exports/json',
        'select': 'id,title,lead_text,date_start,date_end,occurrences,address_name,address_street,address_zipcode,address_city,lat_lon,price_type,price_detail,qfap_tags,url,cover_url,cover_credit,updated_at,access_link,access_type',
        'tags': PARIS_TAGS, 'price': PARIS_PRICE, 'book': PARIS_BOOK,
        'source': {'name': 'City of Paris · Que faire à Paris', 'licence': 'ODbL 1.0', 'credit': '© Ville de Paris, Que faire à Paris (ODbL)',
                   'url': 'https://opendata.paris.fr/explore/dataset/que-faire-a-paris-/', 'licence_url': 'https://opendatacommons.org/licenses/odbl/'},
    },
    {
        # Its own reader (lisbon.py): exact days, hours by the day of the week, rooms by name.
        'city': 'pt/lisbon', 'name': 'Lisbon', 'tz': 'Europe/Lisbon', 'lat': 38.7223, 'lng': -9.1393, 'lang': 'pt', 'adapter': 'lisbon',
        'source': {'name': 'City of Lisbon · Agenda Cultural', 'licence': 'CC BY 4.0', 'credit': '© Câmara Municipal de Lisboa, Agenda Cultural de Lisboa (CC BY 4.0); map points © OpenStreetMap',
                   'url': 'https://www.agendalx.pt/', 'licence_url': 'https://creativecommons.org/licenses/by/4.0/'},
    },
    {
        # Its own reader (buenosaires.py): every start as an instant, read on the city's wall; an exhibition's one
        # hour a day is when its doors open, not a start.
        'city': 'ar/buenos-aires', 'name': 'Buenos Aires', 'tz': 'America/Argentina/Buenos_Aires', 'lat': -34.6037, 'lng': -58.3816, 'lang': 'es', 'adapter': 'buenosaires',
        'source': {'name': 'City of Buenos Aires · Agenda', 'licence': 'CC BY 2.5 AR', 'credit': '© Gobierno de la Ciudad de Buenos Aires, agenda (CC BY 2.5 AR); words shortened',
                   'url': 'https://buenosaires.gob.ar/agenda', 'licence_url': 'https://creativecommons.org/licenses/by/2.5/ar/'},
    },
]


def reader(feed):
    """A feed's own reader (a module with event_of and fetch), or None for the first feed's shape."""
    name = feed.get('adapter')
    if name == 'lisbon':
        import lisbon
        return lisbon
    if name == 'buenosaires':
        import buenosaires
        return buenosaires
    return None

WALL = re.compile(r'(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})')
TAGS = re.compile(r'<[^>]+>')
# A ticket seller's own marks, written raw in its words ("[b]Betclic ELITE[/b]", "[url=https://...]", "[color=#c00]"):
# 11 of 8,414 records on 2026-12-20, all one seller's. Only these mark names are taken out: "[Complet]" and "[2026]"
# are an organiser's words and stay.
MARKS = re.compile(r'\[/?(?:b|i|u|s|url|color|size|center|img|br|list|\*)(?:=[^\]]*)?\]', re.I)


def wall(s):
    """The day and the hour on the wall of one of the feed's stamps: ('2026-12-27', '21:00'), or None."""
    m = WALL.match(s or '')
    return (m.group(1), m.group(2)) if m else None


def plain(s, cap):
    """Text with no tags, one line, at most `cap` letters, cut at a word."""
    t = re.sub(r' ([.,)])', r'\1', ' '.join(html.unescape(TAGS.sub(' ', MARKS.sub(' ', s or ''))).split()))  # "<b>saison</b>." is "saison."
    if len(t) <= cap:
        return t
    cut = t[:cap].rsplit(' ', 1)[0].rstrip(' ,;:.-')
    return cut + '…'


def km(lat1, lng1, lat2, lng2):
    p = math.pi / 180
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lng2 - lng1) * p)) / 2
    return 12742 * math.asin(math.sqrt(a))


def hours_of(text):
    """The feed's hours, "start_end;start_end": [(day, start, end, all_day)], by start. An hour the feed wrote as
    00:00 to 23:59 is the whole day."""
    out = []
    for part in (text or '').split(';'):
        a, _, b = part.partition('_')
        s, e = wall(a), wall(b)
        if not s:
            continue
        end = e[1] if e else ''
        all_day = s[1] == '00:00' and end in ('23:59', '00:00', '')
        out.append((s[0], '' if all_day else s[1], '' if all_day else end, all_day))
    return sorted(set(out))


def event_of(r, feed):
    """One of the feed's records as ours, or None with the reason: (event, None) or (None, 'why')."""
    own = reader(feed)
    if own:
        return own.event_of(r, feed, plain)
    title = ' '.join(str(r.get('title') or '').split())
    if not title:
        return None, 'no title'
    ll = r.get('lat_lon') or {}
    lat, lng = ll.get('lat'), ll.get('lon')
    if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)) or (abs(lat) < 0.01 and abs(lng) < 0.01):
        return None, 'no place'
    if km(lat, lng, feed['lat'], feed['lng']) > MAX_KM:
        return None, 'far'
    first, last = wall(r.get('date_start')), wall(r.get('date_end'))
    hours = hours_of(r.get('occurrences'))
    if not hours and not (first and last):
        return None, 'no day'
    kinds = []
    for tag in str(r.get('qfap_tags') or '').split(';'):
        k = feed['tags'].get(tag.strip())
        if k and k not in kinds:
            kinds.append(k)
    kinds.sort(key=KIND_ORDER.index)
    if not kinds:
        kinds = ['leisure']
    credit = plain(r.get('cover_credit'), 80)
    street = ' '.join(str(r.get('address_street') or '').split())
    town = ' '.join(x for x in [str(r.get('address_zipcode') or '').strip(), ' '.join(str(r.get('address_city') or '').split())] if x)
    url = str(r.get('url') or '')
    book = str(r.get('access_link') or '')
    e = {
        'id': str(r.get('id')),
        't': title[:160],
        'k': kinds,
        'from': (first or (hours[0][0], ''))[0],
        'to': (last or (hours[-1][0], ''))[0],
        'hours': hours,
        'v': ' '.join(str(r.get('address_name') or '').split())[:80],
        'a': ', '.join(x for x in [street, town] if x)[:120],
        'la': round(lat, 5), 'lo': round(lng, 5),
        'p': feed['price'].get(str(r.get('price_type') or '').strip(), ''),
        'pd': plain(r.get('price_detail'), 140),
        'x': plain(r.get('lead_text'), 240),
        'u': url if url.startswith('https://') else '',
        'b': book if book.startswith('https://') else '',
        'r': feed['book'].get(str(r.get('access_type') or '').strip(), ''),
        'img': str(r.get('cover_url') or '') if credit and str(r.get('cover_url') or '').startswith('https://') else '',
        'ic': credit,
        'up': (wall(r.get('updated_at')) or ('', ''))[0],
    }
    if e['to'] < e['from']:
        e['to'] = e['from']
    return e, None


def mins(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def left_of(todays, after):
    """Of one day's hours, those not over at `after` ('HH:MM' on the place's clock; '' for a day still to come).
    An hour with no end is over three hours after it starts; an end at or before its start is after midnight."""
    if not after:
        return todays
    a, out = mins(after), []
    for h in todays:
        if h[3]:
            out.append(h)   # the whole day
            continue
        s = mins(h[1])
        e = mins(h[2]) if h[2] else s + 180
        if h[2] and e <= s:
            e += 1440
        if e > a:
            out.append(h)
    return out


def next_hour(timed):
    """The hour after the first, for the app to fall to when the first is over before the next run."""
    return {'s2': timed[1][1], 'e2': timed[1][2]} if len(timed) > 1 else {}


def on_day(e, day, after=''):
    """How the thing stands on `day`: None (not on), or {s, e, more}: its first hour that day and how many more
    hours it has that day (and s2, e2: the next one); s '' when it has no hour (it runs all day, or the feed gives
    its run only). `after` is the place's clock when the day is today: hours already over are not counted, so a
    show with an afternoon and an evening hour is the evening's row by the evening's run, and a thing whose hours
    are all over is not on any more."""
    if e['hours']:
        todays = left_of([h for h in e['hours'] if h[0] == day], after)
        if not todays:
            return None
        timed = [h for h in todays if not h[3]]
        if not timed:
            return {'s': '', 'e': '', 'more': 0}
        return {'s': timed[0][1], 'e': timed[0][2], 'more': len(timed) - 1, **next_hour(timed)}
    return {'s': '', 'e': '', 'more': 0} if e['from'] <= day <= e['to'] else None


def in_turn(rows, key, room):
    """At most `room` rows, taken in turn from each kind (in KIND_ORDER), each kind's rows by `key`."""
    by = {}
    for r in sorted(rows, key=key):
        by.setdefault(r['k'][0], []).append(r)
    order = [k for k in KIND_ORDER if k in by]
    out = []
    while len(out) < room and order:
        for k in list(order):
            if len(out) >= room:
                break
            out.append(by[k].pop(0))
            if not by[k]:
                order.remove(k)
    return out


def through_the_day(rows, room):
    """At most `room` rows with an hour, spread over the day: in turn the evening's (from 17:00), the afternoon's,
    the evening's again, the morning's; within a part of the day in turn from each of its hours, and within an hour
    in turn from each kind. (Taken by hour alone a busy day's rows were the morning's: near Paris on 2026-12-20,
    175 of 539 things began in the evening and 2 of the 60 kept did.)"""
    hours = {}
    for r in rows:
        hours.setdefault(r['s'][:2], []).append(r)
    parts = {'eve': [], 'aft': [], 'am': []}
    for hh in sorted(hours):
        parts['eve' if hh >= '17' else 'aft' if hh >= '12' else 'am'].append(in_turn(hours[hh], lambda r: (r['s'], r['id']), len(hours[hh])))
    for k, lists in parts.items():   # each part of the day as one list: an hour at a time, round and round
        one = []
        while any(lists):
            one.extend(l.pop(0) for l in lists if l)
        parts[k] = one
    out = []
    while len(out) < room and any(parts.values()):
        for k in ('eve', 'aft', 'eve', 'am'):
            if len(out) < room and parts[k]:
                out.append(parts[k].pop(0))
    return out


def name_words(title):
    """A title's words, for telling two listings of one thing: no case, no accents, no signs. A title in another
    script has none here, and is only ever the same as its own exact words."""
    flat = unicodedata.normalize('NFKD', title).encode('ascii', 'ignore').decode().lower()
    return frozenset(re.sub(r'[^a-z0-9]+', ' ', flat).split())


def one_thing(a, b):
    """Whether two rows of one day are one thing listed twice (read on 2026-12-20: a museum's visit four times in
    its own agenda, a ballet three times, one show from two ticket sellers; 38 of 324 rows in seven cities). The
    same hour, or neither has one; within SAME_M metres; and one name: the same words, or, for a thing with an
    hour, a name of two words or more whose words are all in the other's ("CHANTAL LADESOU", "Chantal Ladesou -
    Forever"). Two exhibitions of one artist in one gallery share words and are two."""
    if a.get('s', '') != b.get('s', '') or km(a['la'], a['lo'], b['la'], b['lo']) * 1000 > SAME_M:
        return False
    if ' '.join(a['t'].split()).casefold() == ' '.join(b['t'].split()).casefold():
        return True
    wa, wb = name_words(a['t']), name_words(b['t'])
    if not wa or not wb:
        return False
    if wa == wb:
        return True
    small, big = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    return bool(a.get('s')) and len(small) >= 2 and small <= big


def one_each(rows, best):
    """Of a day's rows, one of each thing, and the ids of the listings that went. `best` orders two listings of
    one thing (the smaller key is kept). A row is compared only with the rows of its own hour."""
    by_hour, gone = {}, []
    for r in sorted(rows, key=best):
        kept = by_hour.setdefault(r.get('s', ''), [])
        if any(one_thing(r, k) for k in kept):
            gone.append(r['id'])
        else:
            kept.append(r)
    return [r for hour in by_hour.values() for r in hour], gone


def best_listing(by_id):
    """Which of two listings of one thing is kept: the one with a link to book, then the one whose agenda names
    its kind, then the one not written all in capitals, then the one that says more about it, then the lower id."""
    def key(r):
        e = by_id[r['id']]
        return (not e.get('b'), r['k'] == ['other'], r['t'].isupper(), -len(e.get('x') or ''), r['id'])
    return key


def day_file(events, day, feed, read, after=''):
    """The day's file: every thing on that day counted, DAY_CAP of them kept. `after`: see on_day."""
    timed, running = [], []
    for e in events:
        st = on_day(e, day, after)
        if not st:
            continue
        row = {'id': e['id'], 't': e['t'], 'k': e['k'], **({'s': st['s'], 'e': st['e']} if st['s'] else {'to': e['to']}), **({'more': st['more']} if st['more'] else {}),
               **({'s2': st['s2'], 'e2': st['e2']} if st.get('s2') else {}),
               'v': e['v'], 'la': e['la'], 'lo': e['lo'], 'p': e['p'], 'u': e['u']}
        (timed if st['s'] else running).append(row)
    best = best_listing({e['id']: e for e in events})
    timed, twice_t = one_each(timed, best)
    running, twice_r = one_each(running, best)
    n_timed, n_running = len(timed), len(running)
    by = {}
    for r in timed + running:
        by[r['k'][0]] = by.get(r['k'][0], 0) + 1
    room_timed = max(TIMED_SHARE, DAY_CAP - n_running)
    kept_timed = through_the_day(timed, min(room_timed, DAY_CAP))
    kept_running = in_turn(running, lambda r: (r['to'], r['id']), DAY_CAP - len(kept_timed))
    kept_timed.sort(key=lambda r: (r['s'], r['id']))
    kept_running.sort(key=lambda r: (r['to'], r['id']))
    return {'city': feed['city'], 'day': day, 'tz': feed['tz'], 'read': read, 'n': n_timed + n_running, 'timed': n_timed, 'by': dict(sorted(by.items())),
            **({'twice': len(twice_t) + len(twice_r)} if twice_t or twice_r else {}),   # listings of a thing already in the day: not counted, not kept
            'source': feed['source'], 'events': kept_timed + kept_running}


def one_file(e, days, feed, read):
    """A thing's own file: its hours in the window, its words, where it is and who says so."""
    hours = [{'d': h[0], **({'s': h[1], 'e': h[2]} if not h[3] else {})} for h in e['hours'] if days[0] <= h[0] <= days[-1]][:60]
    return {'city': feed['city'], 'tz': feed['tz'], 'read': read, 'source': feed['source'], 'lang': feed['lang'],
            **{k: e[k] for k in ('id', 't', 'k', 'from', 'to', 'v', 'a', 'la', 'lo', 'p', 'pd', 'x', 'u', 'b', 'r', 'img', 'ic', 'up')}, 'hours': hours}


def build(records, feed, now):
    """Every file of one city: {path: object}, and what was left out and why."""
    read = now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    today = now.astimezone(ZoneInfo(feed['tz'])).date()
    clock = now.astimezone(ZoneInfo(feed['tz'])).strftime('%H:%M')
    days = [(today + dt.timedelta(days=i)).isoformat() for i in range(DAYS)]
    events, left = [], {}
    seen = set()
    for r in records:
        e, why = event_of(r, feed)
        if e and e['id'] in seen:
            e, why = None, 'twice'
        if not e:
            left[why] = left.get(why, 0) + 1
            continue
        seen.add(e['id'])
        events.append(e)
    files, kept = {}, set()
    counts = {}
    for day in days:
        f = day_file(events, day, feed, read, clock if day == days[0] else '')
        files[f"{feed['city']}/{day}.json"] = f
        counts[day] = {'n': f['n'], 'timed': f['timed'], **({'twice': f['twice']} if f.get('twice') else {})}
        kept.update(r['id'] for r in f['events'])
    by_id = {e['id']: e for e in events}
    for i in sorted(kept):
        files[f"{feed['city']}/e/{i}.json"] = one_file(by_id[i], days, feed, read)
    files[f"{feed['city']}/index.json"] = {'city': feed['city'], 'name': feed['name'], 'tz': feed['tz'], 'lat': feed['lat'], 'lng': feed['lng'], 'read': read,
                                           'days': counts, 'records': len(records), 'kept': len(kept), 'left': dict(sorted(left.items())), 'source': feed['source']}
    return files


def fetch(feed, now):
    """The feed's records that are on in the window, in one call (a feed with its own reader: as it says)."""
    own = reader(feed)
    if own:
        return own.fetch(UA)
    today = now.astimezone(ZoneInfo(feed['tz'])).date()
    first, last = today - dt.timedelta(days=1), today + dt.timedelta(days=DAYS)
    q = urllib.parse.urlencode({'select': feed['select'], 'where': f"date_start <= date'{last.isoformat()}' AND date_end >= date'{first.isoformat()}'"})
    req = urllib.request.Request(f"{feed['export']}?{q}", headers={'User-Agent': UA, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def last_run(city):
    """A city that could not be read keeps the files it had (EVENTS_LAST: the branch as it was published), with the time
    they were read: the app stops showing them by itself when they are too old. Its index's lines, or None."""
    last = os.environ.get('EVENTS_LAST', '')
    src = os.path.join(last, city)
    if not last or not os.path.isfile(os.path.join(src, 'index.json')):
        return None
    shutil.copytree(src, os.path.join(OUT, city), dirs_exist_ok=True)
    with open(os.path.join(src, 'index.json'), encoding='utf-8') as f:
        idx = json.load(f)
    print(f"{city}: the last run's files kept, read {idx['read']}")
    return {k: idx[k] for k in ('city', 'name', 'tz', 'lat', 'lng', 'read')}


def never_published(city):
    """True when the last published run is at hand and holds no files of this city: a city that has never gone out.
    Leaving it out of a run takes nothing away from anybody. With no last run at hand nobody can say: False."""
    last = os.environ.get('EVENTS_LAST', '')
    return bool(last) and os.path.isfile(os.path.join(last, 'index.json')) and not os.path.isfile(os.path.join(last, city, 'index.json'))


def unread(feed, cities, failed):
    """A city that gave nothing this run: its last files stand; one never published is left out and the others go
    out; one that had files and has none at hand stops the publish."""
    kept = last_run(feed['city'])
    if kept:
        cities.append(kept)
    elif never_published(feed['city']):
        print(f"{feed['city']}: never published and not read now: left out of this run, the others go out")
    else:
        failed.append(feed['city'])


def main():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    now = dt.datetime.now(dt.timezone.utc)
    cities, failed = [], []
    for feed in FEEDS:
        try:
            records = fetch(feed, now)
        except Exception as err:  # a city that does not answer is left out of this run; its files of the last run stand
            print(f"{feed['city']}: not read ({type(err).__name__})")
            unread(feed, cities, failed)
            continue
        if not isinstance(records, list) or len(records) < MIN_RECORDS:
            print(f"{feed['city']}: {len(records) if isinstance(records, list) else 'no'} records, fewer than {MIN_RECORDS}: not written")
            unread(feed, cities, failed)
            continue
        files = build(records, feed, now)
        for path, obj in files.items():
            full = os.path.join(OUT, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as f:
                json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
        idx = files[f"{feed['city']}/index.json"]
        today = sorted(idx['days'])[0]
        print(f"{feed['city']}: {idx['records']} records, {idx['kept']} kept in {DAYS} days, today {idx['days'][today]['n']} on ({idx['days'][today]['timed']} with an hour), left out {idx['left']}")
        cities.append({k: idx[k] for k in ('city', 'name', 'tz', 'lat', 'lng', 'read')})
    # A country's calendar of many agendas, placed by the point (areaevents.py). The same rule: one that fails stops
    # the publish, and the last run's files stand.
    from areaevents import run as run_areas  # noqa: E402  (it imports this module's helpers)
    areas, failed_areas = run_areas(OUT, now)
    failed += failed_areas
    if failed:
        # Publishing would rewrite the branch without the city that failed: better the last run's files, a day old.
        print(f"not publishing: {', '.join(failed)} failed")
        return 1
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8') as f:
        json.dump({'read': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'cities': cities, 'areas': areas}, f, ensure_ascii=False, separators=(',', ':'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
