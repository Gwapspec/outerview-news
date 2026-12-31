"""What travellers wrote: the places to stay, eat and drink that Wikivoyage's guides list with words about them, matched
to the same business in Overture Maps (world-view docs/VOYAGE.md). Once a month.

Why both: Wikivoyage says which places travellers chose to write about, and what they wrote. Many of its listings are
years old, and some of those places are gone. Overture says which businesses stand there today, with street, site and
phone. A place is listed only when both agree on its kind, its name and its spot.

The words are the travellers' own, in English, under CC BY-SA 4.0. They are shortened and never rewritten: whole
sentences, and nothing after the first mark that cannot be said in plain words (a template, a footnote, a picture).

Reads: Wikivoyage's own file of all its pages (dumps.wikimedia.org, the road its "How to re-use Wikivoyage guides" page
names; one download a month); Overture Maps' newest place files (CDLA-Permissive-2.0, Apache-2.0, CC0), the rows near a
listing only. Writes out/voyage.jsonl (one place a line) and out/index.json; the workflow publishes the `voyage` branch.

    python3 -I places/voyage.py
"""
import bz2
import csv
import html
import importlib.util
import json
import math
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('VOYAGE_OUT', os.path.join(HERE, '..', 'out-voyage'))
DUMP = 'https://dumps.wikimedia.org/enwikivoyage/latest/enwikivoyage-latest-pages-articles.xml.bz2'
KIND = {'sleep': 'stay', 'eat': 'food', 'drink': 'food'}
NEAR_M = {'stay': 300, 'food': 150}
TOPS = ('food_and_drink', 'restaurant', 'cafe', 'casual_eatery', 'food_service', 'lodging', 'nightlife_venue')
MIN_WORDS = 40   # fewer letters than this say nothing about a place ("Good food.")
MAX_WORDS = 600  # what one place's page shows; a row shows less
MAX_PRICE = 80
START = re.compile(r'\{\{\s*(sleep|eat|drink|listing)\s*(?=\|)', re.I)
# What cannot be said in plain words: a template, a footnote, a table, a picture. The words end before it.
MARK = re.compile(r'\{\{|\}\}|<ref\b|\{\||\[\[\s*(?:File|Image)\s*:', re.I)
END = re.compile(r'[.!?]["\')\]]?(?=\s|$)')
# A traveller's own word that the place is no more: the listing is left out, whatever the map says.
GONE = re.compile(r'\b(?:closed (?:down|permanently|for good|its doors)|permanently closed|has (?:now |since )?closed|now closed|is closed (?:as of|since)|no longer (?:open|exists?|operat\w+|in business)|out of business|was demolished|burn(?:ed|t) down)\b', re.I)


def load(name):
    """A neighbour script by its path (python3 -I leaves this folder off the import path)."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def body(text, at):
    """The text of the template that opens at `at`, without its braces; None when it never closes."""
    depth, i, n = 0, at, len(text)
    while i < n - 1:
        two = text[i:i + 2]
        if two == '{{':
            depth += 1
            i += 2
        elif two == '}}':
            depth -= 1
            i += 2
            if depth == 0:
                return text[at + 2:i - 2]
        else:
            i += 1
    return None


def fields(inner):
    """{name: value} of a template's own parameters (a bar inside a link or an inner template divides nothing)."""
    parts, depth, cur, i = [], 0, [], 0
    while i < len(inner):
        two = inner[i:i + 2]
        if two in ('{{', '[['):
            depth += 1
            cur.append(two)
            i += 2
        elif two in ('}}', ']]'):
            depth -= 1
            cur.append(two)
            i += 2
        elif inner[i] == '|' and depth <= 0:
            parts.append(''.join(cur))
            cur = []
            i += 1
        else:
            cur.append(inner[i])
            i += 1
    parts.append(''.join(cur))
    out = {}
    for p in parts[1:]:
        k, eq, v = p.partition('=')
        if eq:
            out[k.strip().lower()] = v.strip()
    return out


def plain(s):
    """Wiki text as plain words. Where a mark that cannot be said stands in it, the words end at the sentence before."""
    s = re.sub(r'<!--.*?-->', ' ', s or '', flags=re.S)
    s = re.sub(r'<nowiki\s*/?>|</nowiki>', '', s, flags=re.I)
    m = MARK.search(s)
    if m:
        s = s[:m.start()]
        ends = [e.end() for e in END.finditer(s)]
        s = s[:ends[-1]] if ends else ''
    s = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', s)   # [[Page|words]]: the words
    s = re.sub(r'\[https?://[^\s\]]+\s+([^\]]*)\]', r'\1', s)  # [address words]: the words
    s = re.sub(r'\[https?://[^\s\]]+\]', ' ', s)                # [address]: nothing
    s = re.sub(r"'{2,}", '', s)
    s = re.sub(r'<br\s*/?>', ' ', s, flags=re.I)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(html.unescape(s)).replace(' ', ' ')
    s = re.sub(r'\s+', ' ', s).strip()
    return re.sub(r'\s+([,.;:!?])', r'\1', s)


def cut(s, n):
    """The first whole sentences of `s` that fit in `n` letters; one long sentence is cut at a word, and says so."""
    if len(s) <= n:
        return s
    ends = [e.end() for e in END.finditer(s) if e.end() <= n]
    if ends and ends[-1] >= MIN_WORDS:
        return s[:ends[-1]]
    part = s[:n - 1]
    return part[:part.rfind(' ')].rstrip(' ,;:') + '…' if ' ' in part else part + '…'


def words_of(content):
    """What travellers wrote about a place, or '' when it is too little to say anything, or says the place is gone."""
    w = cut(plain(content), MAX_WORDS)
    return '' if len(w) < MIN_WORDS or GONE.search(w) else w


def price_of(s):
    """A price as written, when it is short and holds a number."""
    p = plain(s)
    return p if p and len(p) <= MAX_PRICE and re.search(r'\d', p) else ''


def edited_of(s, today):
    """The day a listing was last looked at by an editor (its `lastedit`), when it is a real day and not ahead of us."""
    s = (s or '').strip()
    return s if re.fullmatch(r'20\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])', s) and s <= today else ''


def names_of(f):
    """A listing's names as compared: its name, and each of its other names (`alt` holds the name in its own script,
    or a former one, sometimes several)."""
    out = [plain(f.get('name', ''))]
    alt = plain(f.get('alt', ''))
    if alt:
        out += [alt] + [a.strip() for a in re.split(r'\s*[,;/]\s*', alt) if a.strip()]
    return [x for i, x in enumerate(out) if x and x not in out[:i]]


def listings(title, text, today):
    """An article's places to stay, eat and drink that have a name, a spot and words: one dict each."""
    for m in START.finditer(text):
        inner = body(text, m.start())
        if inner is None:
            continue
        f = fields(inner)
        kind = m.group(1).lower()
        if kind == 'listing':
            kind = (f.get('type') or '').strip().lower()
        if kind not in KIND:
            continue
        try:
            lat, lng = float(f.get('lat', '')), float(f.get('long', ''))
        except ValueError:
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            continue
        names = names_of(f)
        words = words_of(f.get('content', ''))
        if names and words:
            yield {'page': title, 'kind': KIND[kind], 'names': names, 'lat': lat, 'lng': lng, 'w': words, 'p': price_of(f.get('price', '')), 'e': edited_of(f.get('lastedit', ''), today)}


def read_dump(path, today):
    """Every such listing in Wikivoyage's file of pages (articles only: no talk, no user pages)."""
    out, pages = [], 0
    with bz2.open(path, 'rb') as fh:
        title, ns = None, None
        for _, el in ET.iterparse(fh, events=('end',)):
            tag = el.tag.rsplit('}', 1)[-1]
            if tag == 'title':
                title = el.text
            elif tag == 'ns':
                ns = el.text
            elif tag == 'text':
                if ns == '0' and el.text and title:
                    pages += 1
                    out.extend(listings(title, el.text, today))
            elif tag == 'page':
                el.clear()
    return pages, out


def fetch_dump(h, path):
    """Wikivoyage's file, once; returns the day it was made (the server's own word)."""
    req = urllib.request.Request(DUMP, headers={'user-agent': h.UA})
    with urllib.request.urlopen(req, timeout=120) as res, open(path, 'wb') as f:
        made = res.headers.get('last-modified', '')
        while True:
            part = res.read(1 << 20)
            if not part:
                break
            f.write(part)
    return made


def near_places(h, ov, spots):
    """Overture's places to eat, drink and stay beside these spots: (release, {(cell y, cell x): [(kind, row)]})."""
    con = duckdb.connect()
    con.execute('INSTALL httpfs; LOAD httpfs')
    con.execute('CREATE TABLE cells(cell BIGINT)')
    cells = {(math.floor(s['lat'] * 200) + a) * 1000000 + math.floor(s['lng'] * 200) + b for s in spots for a in (-1, 0, 1) for b in (-1, 0, 1)}
    tmp = os.path.join(OUT, 'cells.csv')
    with open(tmp, 'w', encoding='utf-8') as f:
        csv.writer(f).writerows([c] for c in cells)
    con.execute(f"INSERT INTO cells SELECT * FROM read_csv('{tmp}', header=false, columns={{'cell': 'BIGINT'}})")
    os.remove(tmp)
    ask = lambda url: urllib.request.urlopen(urllib.request.Request(url, headers={'user-agent': h.UA}), timeout=60).read().decode()  # noqa: E731
    release = sorted(re.findall(r'<Prefix>release/([^<]+)/</Prefix>', ask(f'{h.OVERTURE}/?list-type=2&prefix=release/&delimiter=/')))[-1]
    urls = [f'{h.OVERTURE}/{k}' for k in re.findall(r'<Key>([^<]+\.parquet)</Key>', ask(f'{h.OVERTURE}/?list-type=2&prefix=release/{release}/theme=places/type=place/&max-keys=1000'))]
    rows = con.execute(f"""
        SELECT id, names.primary, coalesce(taxonomy.hierarchy[1], basic_category), coalesce(taxonomy.primary, basic_category), bbox.ymin, bbox.xmin, confidence,
               addresses[1].freeform, addresses[1].locality, websites[1], phones[1], brand.names.primary, sources[1].dataset
        FROM read_parquet({urls!r})
        WHERE confidence >= {ov.MIN_CONF} AND coalesce(operating_status, 'open') <> 'permanently_closed'
          AND CAST(floor(bbox.ymin * 200) AS BIGINT) * 1000000 + CAST(floor(bbox.xmin * 200) AS BIGINT) IN (SELECT cell FROM cells)
          AND coalesce(taxonomy.hierarchy[1], basic_category) IN {TOPS!r}""").fetchall()
    near = {}
    for r in rows:
        shelf = ov.shelf_of(r[2], r[3] or '')
        if r[1] and shelf in ('eat', 'drink', 'stay'):
            near.setdefault((math.floor(r[4] * 200), math.floor(r[5] * 200)), []).append((shelf, r))
    return release, len(rows), near


def same_place(li, near, h, one_place):
    """The business a listing is: of its kind, within reach, under one of its names. Its very name first, then the nearest.
    (metres, shelf, row) or None."""
    cy, cx = math.floor(li['lat'] * 200), math.floor(li['lng'] * 200)
    words = {w for _, name, _ in li['at'] for w in h.fold(name).split()}
    whole = {h.fold(n) for n in li['names']}
    best = None
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            for shelf, r in near.get((cy + a, cx + b), []):
                if (shelf == 'stay') != (li['kind'] == 'stay'):
                    continue
                m = h.metres(li['lat'], li['lng'], r[4], r[5])
                if m > NEAR_M[li['kind']] or not any(one_place(n, r[1], h, words) for n in li['names']):
                    continue
                rank = (h.fold(r[1]) not in whole, m)
                if best is None or rank < best[0]:
                    best = (rank, (m, shelf, r))
    return best[1] if best else None


def main():
    t0 = time.time()
    h, ov, kn = load('hours'), load('overture'), load('known')
    os.makedirs(OUT, exist_ok=True)
    today = time.strftime('%Y-%m-%d', time.gmtime())
    path = os.environ.get('VOYAGE_DUMP') or os.path.join(OUT, 'pages.xml.bz2')
    made = '' if os.environ.get('VOYAGE_DUMP') else fetch_dump(h, path)
    pages, found = read_dump(path, today)
    if not os.environ.get('VOYAGE_DUMP'):
        os.remove(path)
    print(f'wikivoyage ({made or "a file of ours"}): {pages} articles, {len(found)} places to stay, eat and drink with a spot and words, {time.time() - t0:.0f} s', flush=True)
    if len(found) < 40000:
        sys.exit('Wikivoyage gave too little: the last file stays')
    grid = kn.cities()
    spots = []
    for li in found:
        at = kn.homes(grid, h, li['lat'], li['lng'])
        if at:
            spots.append({**li, 'at': at})
    print(f'{len(spots)} of them stand in one of our cities', flush=True)
    release, n_near, near = near_places(h, ov, spots)
    print(f'overture {release}: {n_near} places to eat, drink or stay near those spots, {time.time() - t0:.0f} s', flush=True)
    best = {}  # overture id -> (rank, listing, shelf, row)
    for li in spots:
        got = same_place(li, near, h, kn.one_place)
        if not got:
            continue
        m, shelf, r = got
        rank = (m > 60, -len(li['w']), m)  # on the spot first, then the one that says more
        if r[0] not in best or rank < best[r[0]][0]:
            best[r[0]] = (rank, li, shelf, r)
    print(f'{len(best)} places agree on kind, name and spot, {time.time() - t0:.0f} s', flush=True)
    if len(best) < 8000:
        sys.exit('Too few places agree: the last file stays')
    out = []
    for oid, (rank, li, shelf, r) in best.items():
        base = r[6] + (0.05 if r[9] else 0) + (0.02 if r[10] else 0)
        row = {'id': oid, 'name': r[1], 'shelf': shelf, 'sub': r[3], 'lat': round(r[4], 5), 'lng': round(r[5], 5), 'addr': r[7], 'locality': r[8], 'website': r[9], 'phone': r[10], 'brand': r[11], 'conf': round(r[6], 3), 'source': r[12],
               'in': [[cid, round(base - 0.015 * km, 4)] for cid, _, km in li['at']], 'w': li['w'], 'a': li['page'], 'ln': li['names'][0], 'm': round(rank[2])}
        if li['p']:
            row['p'] = li['p']
        if li['e']:
            row['e'] = li['e']
        out.append(row)
    out.sort(key=lambda x: (x['in'][0][0], x['shelf'], -x['in'][0][1], x['id']))
    with open(os.path.join(OUT, 'voyage.jsonl'), 'w', encoding='utf-8') as f:
        for x in out:
            f.write(json.dumps(x, ensure_ascii=False, separators=(',', ':')) + '\n')
    per = {}
    for x in out:
        for cid, _ in x['in']:
            per.setdefault(cid, {}).setdefault(x['shelf'], 0)
            per[cid][x['shelf']] += 1
    json.dump({'made': today, 'wikivoyage': made, 'overture': release, 'n': len(out), 'cities': per}, open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8'), separators=(',', ':'), sort_keys=True)
    by = {s: sum(1 for x in out if x['shelf'] == s) for s in ('stay', 'eat', 'drink')}
    print(f'done: {len(out)} places (stay {by["stay"]}, eat {by["eat"]}, drink {by["drink"]}) in {len(per)} cities; {sum(1 for x in out if "p" in x)} say a price, {sum(1 for x in out if "e" in x)} say when they were last looked at, {time.time() - t0:.0f} s', flush=True)


if __name__ == '__main__':
    main()
