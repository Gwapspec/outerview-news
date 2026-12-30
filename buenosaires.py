"""Buenos Aires's own agenda, in the shape cityevents.py reads (world-view docs/CITY-EVENTS.md, "Buenos Aires").

The City of Buenos Aires's agenda for its people and visitors ("Linda": buenosaires.gob.ar/agenda leads to
linda.buenosaires.gob.ar). The City licenses the contents of its sites under Creative Commons Attribution 2.5
Argentina. Read on 2026-12-30 from its own terms (buenosaires.gob.ar/inicio/terminos-y-condiciones): "El GCBA licencia
todos sus contenidos bajo la licencia Creative Commons Atribución 2.5 Argentina"; the agenda's own footer says the
same. Commercial use is allowed with the credit. The site has no robots file.

It is read from the list the agenda's own page loads: one ask a run, no key. This is not a documented API. When its
shape changes, the read fails or brings too few records, nothing is written, and the last run's files stand.

What it gives and how it is read:
- `fechasDelEvento`: every start of a thing, as an instant. The hour on the wall is Buenos Aires's (UTC-3 all year).
  Checked on 2026-12-30 against the feed's own table of hours by the day of the week (`horarios`): 3,187 of 3,187
  starts agree, and one thing's page says its hour in words ("a las 7:30", the instant 10:30 UTC).
- It gives no end. A start has none here either: the app takes a thing with no end to last three hours.
- An exhibition is listed with one hour a day, the hour its doors open (a museum at 11:00, for 57 days). That is
  not a start to catch. So for a thing that is not a show, a film, a walk, a game or a workshop, on seven days or
  more, with one hour a day at or before 14:00, the day is kept and the hour is not: it is on that day, and its page
  says when. Nothing is guessed about when the doors close.
- `etiquetas`: the City's tags. Those that name one of our kinds are kept; "Arte y cultura" and the season's tags
  ("Verano en Buenos Aires") name none. A title that says "taller" is a workshop and one that says "feria" a fair:
  the title's own word.
- `acceso`: paid or free. The agenda states no price.
- A thing with no point on the map is left out and counted ("no place"): a route of many shops, a parade.
- Pictures come with no credit, so none is kept.
"""
import datetime as dt
import json
import math
import re
import urllib.request
from zoneinfo import ZoneInfo

API = 'https://linda.buenosaires.gob.ar/api/frontend/events/filter'
PAGE = 'https://linda.buenosaires.gob.ar/eventos/'
TZ = ZoneInfo('America/Argentina/Buenos_Aires')
MAX_KM = 60
OPEN_DAYS = 7          # a thing on this many days or more, one hour a day ...
OPEN_BY = '14:00'      # ... at or before this hour: the hour is when its doors open
# Zero-width marks the City's editor leaves inside some tags ("Teatro​ y artes escénicas").
UNSEEN = re.compile('[​‌‍﻿]')
TAGS = {'música y shows': 'music', 'teatro y artes escénicas': 'theatre', 'cine': 'film', 'ferias y exposiciones': 'expo',
        'recorridos y visitas guiadas': 'walk', 'deporte': 'sport', 'gastronomía': 'food', 'entretenimiento': 'leisure'}
ORDER = ['music', 'theatre', 'film', 'expo', 'walk', 'workshop', 'sport', 'food', 'fair', 'leisure']   # cityevents.py KIND_ORDER
STARTS = {'music', 'theatre', 'film', 'walk', 'workshop', 'sport'}   # kinds whose hour is a start to catch
PRICE = {'con_entrada_paga': 'paid', 'sin_costo': 'free'}


def km(lat1, lng1, lat2, lng2):
    p = math.pi / 180
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lng2 - lng1) * p)) / 2
    return 12742 * math.asin(math.sqrt(a))


def kinds_of(r, title):
    out = []
    for tag in r.get('etiquetas') or []:
        k = TAGS.get(' '.join(UNSEEN.sub('', str(tag)).split()).lower())
        if k and k not in out:
            out.append(k)
    words = set(re.findall(r'[a-záéíóúñ]+', title.lower()))
    if 'taller' in words or 'talleres' in words:
        out.append('workshop')
    if 'feria' in words and 'expo' in out:
        out[out.index('expo')] = 'fair'
    return sorted(set(out), key=ORDER.index)


def starts_of(r):
    """{day: [hour, ...]} on Buenos Aires's wall, from the feed's instants. An instant not written as one is not read."""
    out = {}
    for s in r.get('fechasDelEvento') or []:
        try:
            t = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
        except ValueError:
            continue
        if t.tzinfo is None:
            continue
        w = t.astimezone(TZ)
        out.setdefault(w.date().isoformat(), set()).add(w.strftime('%H:%M'))
    return {d: sorted(h) for d, h in out.items()}


def hours_of(r, kinds):
    """[(day, start, end, whole day)] as cityevents.py keeps them. The feed gives no end."""
    days = starts_of(r)
    doors = (not STARTS.intersection(kinds) and len(days) >= OPEN_DAYS
             and all(len(h) == 1 and h[0] <= OPEN_BY for h in days.values()))
    out = []
    for d in sorted(days):
        if doors:
            out.append((d, '', '', True))
        else:
            out += [(d, h, '', False) for h in days[d]]
    return out


def event_of(r, feed, plain):
    """One of the agenda's records as cityevents.py's own, or None with the reason."""
    title = ' '.join(UNSEEN.sub('', str(r.get('title') or '')).split())
    if not title:
        return None, 'no title'
    nid = str(r.get('drupalNid') or '')
    if not re.match(r'^\d{1,12}$', nid):
        return None, 'no id'
    at = r.get('ubicacion') or {}
    lat, lng = at.get('latitud'), at.get('longitud')
    if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)) or (abs(lat) < 0.01 and abs(lng) < 0.01):
        return None, 'no place'
    if km(lat, lng, feed['lat'], feed['lng']) > MAX_KM:
        return None, 'far'
    kinds = kinds_of(r, title)
    hours = hours_of(r, kinds)
    if not hours:
        return None, 'no day'
    slug = str(r.get('slug') or '')
    book = next((str(b.get('uri') or '') for b in r.get('botonesSidebar') or [] if isinstance(b, dict) and str(b.get('uri') or '').startswith('https://')), '')
    return {
        'id': nid, 't': title[:160], 'k': kinds or ['other'],
        'from': hours[0][0], 'to': hours[-1][0], 'hours': hours,
        'v': ' '.join(str(at.get('titulo') or '').split())[:80], 'a': ' '.join(str(at.get('direccion') or r.get('direccion') or '').split())[:120],
        'la': round(lat, 5), 'lo': round(lng, 5),
        'p': PRICE.get(str(r.get('acceso') or ''), ''), 'pd': '',
        'x': plain(str(r.get('description') or ''), 240),
        'u': PAGE + slug if re.match(r'^[a-z0-9-]{1,120}$', slug) else '',
        'b': book[:400], 'r': '', 'img': '', 'ic': '', 'up': '',
    }, None


def fetch(ua):
    """Every record of the agenda, in one ask."""
    req = urllib.request.Request(API, headers={'User-Agent': ua, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=90) as r:
        body = json.load(r)
    rows = body.get('events') if isinstance(body, dict) else None
    if not isinstance(rows, list):
        raise ValueError('not a list')
    return [x for x in rows if isinstance(x, dict)]
