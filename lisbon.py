"""Lisbon's own calendar, in the shape cityevents.py reads (world-view docs/CITY-EVENTS.md, "Lisbon").

"Agenda Cultural de Lisboa", by the Câmara Municipal de Lisboa, published for apps: https://www.agendalx.pt/api/ (read
2026-12-24: no key, at most 20 asks in 10 seconds, a user agent that names the app), licence CC BY on dados.gov.pt.

What it gives and how it is read:
- `occurences`: the exact days a thing is on. Only those days are believed; a museum shut on Mondays has no Mondays.
- `string_times`: hours by the day of the week, "qui: 21h; sex: 21h; dom: 17h". A line with no day name counts for every
  day. "vários horários" (several hours) and an hour it writes in a way not known here is no hour: the thing is on that
  day, and its page says when. Nothing is guessed: "sex: 20" is not read as eight in the evening.
- `venue`: a name with no map point. The points are in lisbon-venues.json, each matched to OpenStreetMap and read by eye;
  a thing in a room not there is left out and counted ("no place").
- Pictures come with no credit, so none is kept.
"""
import datetime as dt
import html
import json
import os
import re
import time
import urllib.request

API = 'https://www.agendalx.pt/wp-json/agendalx/v1/events'
PAGE = 50
MAX_PAGES = 30
PAUSE = 1.0   # seconds between two asks: well under the limit the calendar states

KINDS = {'música': 'music', 'teatro': 'theatre', 'dança': 'dance', 'stand up comedy': 'comedy', 'cinema': 'film', 'artes': 'expo',
         'visitas guiadas': 'walk', 'literatura': 'talk', 'feiras': 'fair', 'crianças': 'kids'}   # 'ciências' names no kind of ours
PRICE = {'free': 'free', 'value': 'paid'}
WEEK = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom']
HOUR = r'(\d{1,2})h(\d{2})?'
SPAN = re.compile(rf'^{HOUR}(?:\s*(?:-|–|às|a)\s*{HOUR})?$')
_venues = None


def venues():
    global _venues
    if _venues is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lisbon-venues.json'), encoding='utf-8') as f:
            _venues = json.load(f)['venues']
    return _venues


def clock(h, m):
    h, m = int(h), int(m or 0)
    return f'{h:02d}:{m:02d}' if h < 24 and m < 60 else None


def times_of(text):
    """'qui: 21h; sáb: 16h, 21h' as {'qui': [('21:00', '')], 'sáb': [('16:00', ''), ('21:00', '')]}; '' for every day."""
    out = {}
    for part in (text or '').replace('*', '').split(';'):
        part = re.sub(r'\([^)]*\)', ' ', part).strip().lower()
        m = re.match(r'^(seg|ter|qua|qui|sex|sáb|sab|dom)\s*:\s*(.*)$', part)
        day, rest = (m.group(1).replace('sab', 'sáb'), m.group(2)) if m else ('', part)
        rest = re.sub(r'^\d+\.º do mês\s*[:,]?', '', rest).strip()
        for one in rest.split(','):
            one = re.sub(r'^(?:a partir )?(?:das|às)\s+', '', one.strip()).strip()
            t = SPAN.match(one)
            start = clock(t.group(1), t.group(2)) if t else None
            if not start:
                continue
            end = (clock(t.group(3), t.group(4)) or '') if t.group(3) else ''
            out.setdefault(day, []).append((start, end))
    return out


def hours_of(r):
    """[(day, start, end, whole day)] for the days the calendar names, as cityevents.py keeps them."""
    times, out = times_of(r.get('string_times')), set()
    for d in r.get('occurences') or []:
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', str(d)):
            continue

        name = WEEK[dt.date.fromisoformat(d).weekday()]
        on = times.get(name) or times.get('')
        if on:
            out.update((d, s, e, False) for s, e in on)
        else:
            out.add((d, '', '', True))
    return sorted(out)


def names(r, key):
    v = r.get(key)
    return [str(x.get('name') or '') for x in v.values()] if isinstance(v, dict) else []


def price_line(r):
    """The calendar's own price words, taken out of the way it packs them: '12 €', or its sentence."""
    text = ' '.join(r['price_val']) if isinstance(r.get('price_val'), list) else str(r.get('price_val') or '')
    value = re.search(r's:5:"value";s:\d+:"([^"]*)"', text)
    say = re.search(r's:11:"description";s:\d+:"([^"]*)"', text)
    v = value.group(1).strip() if value else ''
    if re.match(r'^\d+(?:[.,]\d+)?$', v):
        v += ' €'
    return ' · '.join(x for x in [v, say.group(1).strip() if say else ''] if x)


def event_of(r, feed, plain):
    """One of the calendar's records as cityevents.py's own, or None with the reason."""
    title = ' '.join(html.unescape(str((r.get('title') or {}).get('rendered') or '')).split())
    if not title:
        return None, 'no title'
    hours = hours_of(r)
    if not hours:
        return None, 'no day'
    room = next((n for n in names(r, 'venue') if n in venues()), None)
    if not room:
        return None, 'no place'
    kinds = []
    for c in names(r, 'categories_name_list'):
        k = KINDS.get(c.lower())
        if k and k not in kinds:
            kinds.append(k)
    if 'comedy' in kinds:   # a stand-up night is filed under theatre too
        kinds.sort(key=lambda k: k != 'comedy')
    words = r.get('description')
    link = str(r.get('link') or '')
    lat, lng = venues()[room]
    return {
        'id': str(r.get('id')), 't': title[:160], 'k': kinds or ['other'],
        'from': hours[0][0], 'to': hours[-1][0], 'hours': hours,
        'v': room[:80], 'a': '', 'la': lat, 'lo': lng,
        'p': PRICE.get(str(r.get('price_cat') or ''), ''), 'pd': plain(price_line(r), 140),
        'x': plain(' '.join(words) if isinstance(words, list) else str(words or ''), 240),
        'u': link if link.startswith('https://') else '', 'b': '', 'r': '', 'img': '', 'ic': '', 'up': '',
    }, None


def fetch(ua):
    """Every record ahead, a page at a time until a page is not full."""
    out, seen = [], set()
    for page in range(1, MAX_PAGES + 1):
        req = urllib.request.Request(f'{API}?per_page={PAGE}&page={page}', headers={'User-Agent': ua, 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=60) as r:
            rows = json.load(r)
        if not isinstance(rows, list):
            raise ValueError('not a list')
        fresh = [x for x in rows if isinstance(x, dict) and x.get('id') not in seen]
        seen.update(x['id'] for x in fresh)
        out += fresh
        if len(rows) < PAGE or not fresh:
            break
        time.sleep(PAUSE)
    return out
