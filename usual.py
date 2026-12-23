"""How common each word is in headlines on an ordinary day, per language: usual.json (branch `usual`), once a week.

world-view docs/ONE-EVENT.md, "The biggest story of the day" (2026-12-23). The site folds the reports of one event into
one row by the words their headlines share, each weighed by how rare it is *that day*. On the day of the biggest story
that measure turns against itself: Clint Eastwood died, "Clint" and "Eastwood" stood in 1.8% of the day's English
headlines, a word in more than 1% weighs nothing, and 14 of the 23 rows of every place near Los Angeles were the same
death. A name is evidence because it is rare on an ordinary day. This file says what an ordinary day is.

It reads twelve 15-minute files a day of GDELT's GKG for the last three weeks (yesterday back, the hour moving from day to
day), the same rows the tiles are made of (gkg.py's parse: a headline with a place). For each word stem: its share of
the headlines, the four days it was most common left out. So a story that fills two or three days does not become
"ordinary". A word that comes back on one weekday ("mardi", "martes", a weekly draw) is ordinary on that day: its share
is never under the middle one of that weekday's three days (one day of a big story does not move the middle). words.py
then lowers the count of a word that surges today, and of no other, to its ordinary one.

Run: python3 -I usual.py out   (writes out/usual.json; about 500 files, four minutes; standard library only)
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gkg  # noqa: E402
import words  # noqa: E402

DAYS = 21
DROP = 4              # each stem's most common days, left out
MIN_DAYS = 12         # fewer days read than this: nothing is written, the last file stands
MIN_HEADLINES = 3000  # a language with fewer in the days read has no ordinary day here: its words are weighed as before
FLOOR = 200           # per million: a stem under this is not listed (the reader takes it as this rare)
BASE = 'https://data.gdeltproject.org/gdeltv2/'


def slots(today, days=DAYS):
    """The files to read: twelve a day, two hours apart, the first hour and the quarter moving with the day."""
    out = []
    for k in range(1, days + 1):
        d = today - timedelta(days=k)
        out.append((d.strftime('%Y-%m-%d'), [d.strftime('%Y%m%d') + '%02d%02d00' % ((h + k) % 24, 15 * (k % 4)) for h in range(0, 24, 2)]))
    return out


def usual(days):
    """days: {day: {lang: (headlines, {stem: headlines that carry it})}}. Per language and stem, the share per million
    of the days that are left when the stem's DROP most common days are taken out."""
    langs = {}
    for lang in sorted({lg for d in days.values() for lg in d}):
        mine = [d[lang] for d in days.values() if lang in d]
        week = {}  # the days by weekday: three of each in three weeks
        for day, d in days.items():
            if lang in d:
                week.setdefault(datetime.strptime(day, '%Y-%m-%d').weekday(), []).append(d[lang])
        week = [v for v in week.values() if len(v) >= 2]
        total = sum(n for n, _ in mine)
        if total < MIN_HEADLINES or lang == 'und':
            continue
        w = {}
        for st in {s for _, c in mine for s in c}:
            by = sorted(((c.get(st, 0) / n, c.get(st, 0), n) for n, c in mine), key=lambda x: -x[0])
            rest = by[DROP:] if len(by) > DROP + 3 else by[1:]
            share = 1e6 * sum(c for _, c, _ in rest) / max(1, sum(n for _, _, n in rest))
            share = max([share] + [1e6 * sorted(c.get(st, 0) / n for n, c in v)[(len(v) - 1) // 2] for v in week])
            if share >= FLOOR:
                w[st] = round(share)
        langs[lang] = {'n': total, 'w': w}
    return langs


def day_counts(rows):
    """rows: gkg rows of one day. Each headline once, as in words.py."""
    seen = set()
    out = {}
    for r in rows:
        t = r['t']
        if t in seen:
            continue
        seen.add(t)
        n, c = out.setdefault(r.get('lg') or 'und', [0, {}])
        out[r.get('lg') or 'und'][0] = n + 1
        for st in words.stems(t):
            c[st] = c.get(st, 0) + 1
    return {lg: (n, c) for lg, (n, c) in out.items()}


def read(stamp):
    rows = []
    for tail, lang in (('.gkg.csv.zip', 'eng'), ('.translation.gkg.csv.zip', None)):
        try:
            rows += gkg.parse(gkg.fetch(BASE + stamp + tail), lang)
        except Exception as e:  # noqa: BLE001  (a file GDELT never wrote: the day has the others)
            print('not read', stamp + tail, type(e).__name__)
    return rows


def main(out_dir):
    t0 = time.time()
    days = {}
    with ThreadPoolExecutor(6) as pool:
        for day, stamps in slots(datetime.now(timezone.utc)):
            rows = [r for part in pool.map(read, stamps) for r in part]
            if rows:
                days[day] = day_counts(rows)
            print(day, len(rows), 'rows', round(time.time() - t0), 's', flush=True)
    if len(days) < MIN_DAYS:
        print('ordinary words: only', len(days), 'days could be read; nothing written')
        return 1
    langs = usual(days)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'usual.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'rule': words.RULE, 'days': len(days), 'from': min(days), 'to': max(days), 'floor': FLOOR, 'source': 'GDELT', 'langs': langs}, f, ensure_ascii=False, separators=(',', ':'))
    print('ordinary words: days', len(days), '| languages', len(langs), '| stems', sum(len(v['w']) for v in langs.values()), '| bytes', os.path.getsize(path))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'out'))
