"""The places people know: hotels, restaurants, cafes, pubs and bars that have a Wikidata item with a free picture,
matched to the same place in Overture Maps (world-view docs/KNOWN.md). Once a month.

Why both: Wikidata says which hotels the world has written about and holds their photograph, but many of its "hotels" are
old buildings that take no guests any more; Overture says which businesses stand there today, with street, site and phone.
A place is listed only when both agree on its name and its spot.

"Known" is a count, not a taste: `n` is how many languages of Wikipedia have an article about it.

Reads: Wikidata (CC0) through its query service, one query a kind, and its API, 50 items a call; Overture Maps' newest place
files (CDLA-Permissive-2.0, Apache-2.0, CC0), the rows near a Wikidata spot only; Wikimedia Commons for each picture's
author and licence. Writes out/known.jsonl (one place a line) and out/index.json; the workflow publishes the `known` branch.

    python3 -I places/known.py
"""
import csv
import importlib.util
import json
import math
import os
import re
import sys
import time
import urllib.parse

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('KNOWN_OUT', os.path.join(HERE, '..', 'out-known'))


def load(name):
    """A neighbour script by its path (python3 -I leaves this folder off the import path)."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


KINDS = {'stay': 'Q27686', 'eat': 'Q11707', 'cafe': 'Q30022', 'pub': 'Q212198', 'bar': 'Q187456'}
NEAR_M = {'stay': 300, 'food': 150}
API = 'https://www.wikidata.org/w/api.php'
TOPS = ('food_and_drink', 'restaurant', 'cafe', 'casual_eatery', 'food_service', 'lodging', 'nightlife_venue')
NOT_WIKIPEDIA = {'commonswiki', 'specieswiki', 'wikidatawiki', 'metawiki', 'mediawikiwiki', 'sourceswiki', 'incubatorwiki', 'foundationwiki'}
ENDED = ('P576', 'P3999', 'P582', 'P730')  # dissolved, closed, ended, retired: written about, and gone
NOT_A_PHOTO = re.compile(r'\.(svg|tiff?|gif|pdf)$|(^|[^a-z])(map|maps|locator|location|flag|coat of arms|seal|logo|emblem|collage|montage|postcard|ansichtskarte|postkarte|carte postale|lithograph|engraving|painting|drawing|zeichnung|plan|menu|advert\w*|circa|ca\.? ?1[89]\d\d)([^a-z]|$)', re.I)
# A year before 1990 in a file's name: an old photograph, not the place today.
OLD = re.compile(r'(?<!\d)(1[0-8]\d\d|19[0-8]\d)(?!\d)')
GENERIC = set('hotel hotels the a an and of le la les el los las il lo der die das de du des di da del restaurant restaurante ristorante trattoria pub bar cafe caffe coffee inn tavern taverna resort casino spa suites suite guest house guesthouse hostel motel lodge by at in'.split())


def core(name, fold, city_words):
    """The words that make a name its own: without "hotel", "the" and the city's own name ("Hotel Ritz Paris" is "ritz")."""
    words = fold(name).split()
    own = [w for w in words if w not in GENERIC and w not in city_words]
    return frozenset(own) if any(len(w) >= 3 or not w.isascii() for w in own) else frozenset()


def one_place(ours, theirs, h, city_words):
    """Whether a name of the Wikidata item and Overture's name are the same place's."""
    a, b = h.fold(ours), h.fold(theirs)
    if not a or not b:
        return False
    if a == b or h.same_name(a, b):
        return True
    x = core(ours, h.fold, city_words)
    if x and x == core(theirs, h.fold, city_words):
        return True
    # "The Beekman, A Thompson Hotel": the name, then what it belongs to.
    head = re.split(r'\s*[,|(]\s*|\s+[-\u2013\u2014]\s+', theirs)[0]
    return head != theirs and bool(x) and x == core(head, h.fold, city_words)


# What a page's first sentence says of a place that takes no guests: it was one, it never opened, or it is the state's.
# Found on the first run (2026-12-23): Ryugyong Hotel (never opened), the Mirage (closed 2024), Le Gavroche (closed 2024),
# Lloyd's Coffee House (the 1700s), Akasaka Palace and Blair House (a state's own guest houses).
WIKIS = ('en', 'fr', 'de', 'es', 'it', 'ja')
IS_WAS = {
    'en': (r'\b(?:is|are|remains)\b', r'\b(?:was|were)\b', r'\b(?:is|are) (?:an?|the)?\s*(?:(?!in\b|on\b|at\b|of\b|located\b|housed\b|built\b)[\w-]+,?\s+){0,4}(?:former|defunct|abandoned|unfinished|demolished|closed|disused|proposed|derelict)\b|official residence|state guest ?house|under construction|never opened|permanently closed|has been closed|(?:stood|operated) (?:in|at|from|until)'),
    'fr': (r'\b(?:est|sont)\b', r'\b(?:\u00e9tait|\u00e9taient|fut)\b', r"\b(?:est|sont) (?:une? |l')?(?:\w+\s+){0,2}ancien(?:ne)?s?\b|abandonn\u00e9|d\u00e9moli|r\u00e9sidence officielle"),
    'de': (r'\b(?:ist|sind)\b', r'\b(?:war|waren)\b', r'\behemalige[rsn]?\b|\babgerissen|G\u00e4stehaus der Regierung'),
    'es': (r'\b(?:es|son)\b', r'\b(?:fue|era|fueron)\b', r'\b(?:es|son) (?:una? |el |la )?(?:\w+\s+){0,2}antigu[oa]\b|abandonado|demolido|residencia oficial'),
    'it': (r'(?:^|\s)(?:\u00e8|sono)\b', r'\b(?:era|fu|furono)\b', r'\bex[ -](?:hotel|albergo|ristorante)|abbandonat|demolit'),
    'ja': (r'(?!)', r'\u3060\u3063\u305f|\u3067\u3042\u3063\u305f|\u304b\u3064\u3066', r'\u8fce\u8cd3|\u9589\u5e97|\u9589\u9928|\u5ec3\u696d'),
}
GONE_DESC = re.compile(r'^(?:an? |the )?(?:\w+ )?(?:former|defunct|demolished|abandoned|closed|unfinished|proposed|destroyed)\b|\b(?:former|defunct|demolished) (?:hotel|restaurant|pub|bar|caf[e\u00e9]|coffee ?house|building)|state guest ?house|official residence|^(?:ancien|ehemalig|antiguo)', re.I)


def says_gone(lang, text):
    """Whether a page's first words say the place is no more, or takes no guests. The first verb decides: "is a hotel ...
    built when it was" is open, "was a restaurant" is not."""
    if not text:
        return False
    first = re.sub(r'\([^()]*\)', ' ', text)[:420]
    now, then, words = IS_WAS[lang]
    if re.search(words, first, re.I):
        return True
    a, b = re.search(now, first), re.search(then, first)
    return bool(b) and (a is None or b.start() < a.start())


def first_words(h, titles):
    """{(lang, title): the first sentence} of Wikipedia pages, 20 a call."""
    out = {}
    for lang in WIKIS:
        mine = sorted({t for la, t in titles if la == lang})
        for i in range(0, len(mine), 20):
            part = mine[i:i + 20]
            for attempt in range(3):
                try:
                    res = h.post_json(f'https://{lang}.wikipedia.org/w/api.php', {'action': 'query', 'format': 'json', 'formatversion': '2', 'prop': 'extracts', 'exintro': '1', 'explaintext': '1', 'exsentences': '2', 'exlimit': '20', 'titles': '|'.join(part), 'maxlag': '5'})
                    if 'error' in res:
                        raise RuntimeError(res['error'].get('code'))
                    back = {n['to']: n['from'] for n in res.get('query', {}).get('normalized', [])}
                    for pg in res.get('query', {}).get('pages', []):
                        out[(lang, back.get(pg['title'], pg['title']))] = pg.get('extract') or ''
                    break
                except Exception as e:  # noqa: BLE001
                    print(f'  {lang} pages {i}: {e}', flush=True)
                    time.sleep(8 * (attempt + 1))
            time.sleep(0.4)
    return out


def sparql(h, qid):
    q = f'SELECT ?h ?c ?i ?n WHERE {{ ?h wdt:P31/wdt:P279* wd:{qid} ; wdt:P18 ?i ; wdt:P625 ?c ; wikibase:sitelinks ?n }}'
    for attempt in range(4):
        try:
            return h.post_json(h.WDQS, {'query': q, 'format': 'json'}, 'application/sparql-results+json')['results']['bindings']
        except Exception as e:  # noqa: BLE001
            print(f'  wikidata {qid}: {e}', flush=True)
            time.sleep(30 * (attempt + 1))
    return []


def cities():
    """Our cities, in cells of half a degree."""
    grid = {}
    for cid, name, _cc, lat, lng, pop in json.load(open(os.path.join(HERE, '..', 'cities.json'), encoding='utf-8'))['cities']:
        # the seed job's own reach (seed.py: 0.10, 0.16 or 0.24 degrees), 12 km at most: a stay "in" the city
        reach = min(12.0, (0.10 if pop < 1_000_000 else 0.16) * 111)
        grid.setdefault((math.floor(lat * 2), math.floor(lng * 2)), []).append((cid, name, lat, lng, reach))
    return grid


def homes(grid, h, lat, lng):
    """The cities a spot is in, the nearest first: [(id, name, km)]."""
    out = []
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            for cid, name, la, lo, reach in grid.get((math.floor(lat * 2) + a, math.floor(lng * 2) + b), []):
                km = h.metres(lat, lng, la, lo) / 1000
                if km <= reach:
                    out.append((cid, name, round(km, 2)))
    return sorted(out, key=lambda x: x[2])[:8]


def entities(h, ids):
    """Wikidata items by id, 50 a call: every label and alias, and the few claims that say a place is gone."""
    out = {}
    for i in range(0, len(ids), 50):
        part = ids[i:i + 50]
        for attempt in range(4):
            try:
                res = h.post_json(API, {'action': 'wbgetentities', 'format': 'json', 'props': 'labels|aliases|claims|descriptions|sitelinks', 'ids': '|'.join(part), 'maxlag': '5'})
                if 'error' in res:
                    raise RuntimeError(res['error'].get('code'))
                for q, e in (res.get('entities') or {}).items():
                    labels = {x['value'] for x in (e.get('labels') or {}).values()}
                    names = labels | {x['value'] for xs in (e.get('aliases') or {}).values() for x in xs}
                    desc = [x['value'] for la, x in (e.get('descriptions') or {}).items() if la in ('en', 'en-gb', 'fr', 'de', 'es')]
                    links = e.get('sitelinks') or {}
                    page = next(((w, links[f'{w}wiki']['title']) for w in WIKIS if f'{w}wiki' in links), None)
                    kinds = [c['mainsnak']['datavalue']['value']['id'] for c in (e.get('claims') or {}).get('P31', []) if (c.get('mainsnak') or {}).get('datavalue')]
                    out[q] = {'labels': labels, 'names': names, 'page': page, 'kinds': kinds, 'n': sum(1 for k in links if k.endswith('wiki') and k not in NOT_WIKIPEDIA), 'gone': any(p in (e.get('claims') or {}) for p in ENDED) or any(GONE_DESC.search(d) for d in desc)}
                break
            except Exception as e:  # noqa: BLE001
                print(f'  items {i}: {e}', flush=True)
                time.sleep(8 * (attempt + 1))
        time.sleep(0.5)
    return out


def main():
    t0 = time.time()
    h, ov = load('hours'), load('overture')
    os.makedirs(OUT, exist_ok=True)
    grid = cities()
    spots = {}
    for kind, qid in KINDS.items():
        rows = sparql(h, qid)
        for r in rows:
            m = re.match(r'Point\((-?[\d.]+) (-?[\d.]+)\)', r['c']['value'])
            if not m:
                continue
            q = r['h']['value'].rsplit('/', 1)[-1]
            lng, lat = float(m[1]), float(m[2])
            if q in spots:
                continue
            at = homes(grid, h, lat, lng)
            file = urllib.parse.unquote(r['i']['value'].rsplit('/', 1)[-1]).replace('_', ' ')
            if at and not NOT_A_PHOTO.search(file) and not OLD.search(file):
                spots[q] = {'kind': 'stay' if kind == 'stay' else 'food', 'lat': lat, 'lng': lng, 'n': int(r['n']['value']), 'file': file, 'at': at}
        print(f'{kind}: {len(rows)} rows; {len(spots)} in our cities so far, {time.time() - t0:.0f} s', flush=True)
        time.sleep(6)
    if len(spots) < 5000:
        sys.exit('Wikidata answered too little: the last file stays')

    con = duckdb.connect()
    con.execute('INSTALL httpfs; LOAD httpfs')
    con.execute('CREATE TABLE cells(cell BIGINT)')
    cells = {(math.floor(s['lat'] * 200) + a) * 1000000 + math.floor(s['lng'] * 200) + b for s in spots.values() for a in (-1, 0, 1) for b in (-1, 0, 1)}
    tmp = os.path.join(OUT, 'cells.csv')
    with open(tmp, 'w', encoding='utf-8') as f:
        csv.writer(f).writerows([c] for c in cells)
    con.execute(f"INSERT INTO cells SELECT * FROM read_csv('{tmp}', header=false, columns={{'cell': 'BIGINT'}})")
    os.remove(tmp)
    listing = h.urllib.request.urlopen(h.urllib.request.Request(f'{h.OVERTURE}/?list-type=2&prefix=release/&delimiter=/', headers={'user-agent': h.UA}), timeout=60).read().decode()
    release = sorted(re.findall(r'<Prefix>release/([^<]+)/</Prefix>', listing))[-1]
    files = h.urllib.request.urlopen(h.urllib.request.Request(f'{h.OVERTURE}/?list-type=2&prefix=release/{release}/theme=places/type=place/&max-keys=1000', headers={'user-agent': h.UA}), timeout=60).read().decode()
    urls = [f'{h.OVERTURE}/{k}' for k in re.findall(r'<Key>([^<]+\.parquet)</Key>', files)]
    rows = con.execute(f"""
        SELECT id, names.primary, coalesce(taxonomy.hierarchy[1], basic_category), coalesce(taxonomy.primary, basic_category), bbox.ymin, bbox.xmin, confidence,
               addresses[1].freeform, addresses[1].locality, websites[1], phones[1], brand.names.primary, sources[1].dataset
        FROM read_parquet({urls!r})
        WHERE confidence >= {ov.MIN_CONF} AND coalesce(operating_status, 'open') <> 'permanently_closed'
          AND CAST(floor(bbox.ymin * 200) AS BIGINT) * 1000000 + CAST(floor(bbox.xmin * 200) AS BIGINT) IN (SELECT cell FROM cells)
          AND coalesce(taxonomy.hierarchy[1], basic_category) IN {TOPS!r}""").fetchall()
    print(f'overture {release}: {len(rows)} places to eat, drink or stay near those spots, {time.time() - t0:.0f} s', flush=True)
    near = {}
    for r in rows:
        shelf = ov.shelf_of(r[2], r[3] or '')
        if r[1] and shelf in ('eat', 'drink', 'stay'):
            near.setdefault((math.floor(r[4] * 200), math.floor(r[5] * 200)), []).append((shelf, r))

    # The spots with a place of the right kind beside them; then their names, asked once.
    beside = {}
    for q, s in spots.items():
        cy, cx = math.floor(s['lat'] * 200), math.floor(s['lng'] * 200)
        got = []
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for shelf, r in near.get((cy + a, cx + b), []):
                    if (shelf == 'stay') == (s['kind'] == 'stay'):
                        m = h.metres(s['lat'], s['lng'], r[4], r[5])
                        if m <= NEAR_M[s['kind']]:
                            got.append((m, shelf, r))
        if got:
            beside[q] = got
    print(f'{len(beside)} of {len(spots)} spots have a place of their kind beside them', flush=True)
    items = entities(h, sorted(beside))
    print(f'{len(items)} items read, {sum(1 for x in items.values() if x["gone"])} marked gone, {time.time() - t0:.0f} s', flush=True)
    best = {}  # overture id -> (n, metres, qid, shelf, row)
    for q, got in beside.items():
        it = items.get(q)
        if not it or it['gone']:
            continue
        words = {w for _, name, _ in spots[q]['at'] for w in h.fold(name).split()}
        same = [(m, shelf, r) for m, shelf, r in got if any(one_place(x, r[1], h, words) for x in it['names'])]
        if not same:
            continue
        # Its very name first ("Bellagio", not "Bellagio - Showroom Bar"), then on the spot, then the surest, then the nearest.
        own = {frozenset(core(x, h.fold, words)) for x in it['labels']} - {frozenset()}
        whole = {h.fold(x) for x in it['labels']}


        def off(r):
            """0: its very name; 1: a name like its own; 2: only a name it once had ("Aladdin" for Planet Hollywood)."""
            if h.fold(r[1]) in whole or core(r[1], h.fold, words) in own:
                return 0
            return 1 if any(one_place(x, r[1], h, words) for x in it['labels']) else 2
        m, shelf, r = min(same, key=lambda x: (off(x[2]), x[0] > 60, -x[2][6], x[0]))
        mine = (it['n'], -m, q, shelf, r)
        if r[0] not in best or mine[:2] > best[r[0]][:2]:
            best[r[0]] = mine
    print(f'{len(best)} places agree on name and spot, {time.time() - t0:.0f} s', flush=True)
    pages = {b[2]: items[b[2]]['page'] for b in best.values() if items[b[2]]['page']}
    said = first_words(h, set(pages.values()))
    gone = {o: b for o, b in best.items() if b[2] in pages and says_gone(pages[b[2]][0], said.get(pages[b[2]], ''))}
    for o in gone:
        del best[o]
    print(f'{len(pages)} have a page we read ({len(said)} answered), {len(gone)} say the place is gone or takes no guests, {time.time() - t0:.0f} s', flush=True)
    with open(os.path.join(OUT, 'gone.jsonl'), 'w', encoding='utf-8') as f:
        for b in sorted(gone.values(), key=lambda b: -b[0]):
            f.write(json.dumps({'name': b[4][1], 'wd': b[2], 'n': b[0], 'page': pages[b[2]], 'said': said.get(pages[b[2]], '')[:240]}, ensure_ascii=False) + '\n')
    credits = h.commons_credits(sorted({spots[b[2]]['file'] for b in best.values()}))
    out = []
    for oid, (n, _m, q, shelf, r) in best.items():
        c = credits.get(spots[q]['file'])
        if not c:
            continue
        at = spots[q]['at']
        base = r[6] + (0.05 if r[9] else 0) + (0.02 if r[10] else 0)
        out.append({'id': oid, 'name': r[1], 'shelf': shelf, 'sub': r[3], 'lat': round(r[4], 5), 'lng': round(r[5], 5), 'addr': r[7], 'locality': r[8], 'website': r[9], 'phone': r[10], 'brand': r[11], 'conf': round(r[6], 3), 'source': r[12],
                    'in': [[cid, round(base - 0.015 * km, 4)] for cid, _, km in at], 'wd': q, 'n': n, 'is': items[q]['kinds'], 'f': spots[q]['file'], 't': c['t'], 'a': c['a'], 'l': c['l'], 'lu': c['lu']})
    out.sort(key=lambda x: (x['in'][0][0], x['shelf'], -x['n'], x['id']))
    with open(os.path.join(OUT, 'known.jsonl'), 'w', encoding='utf-8') as f:
        for x in out:
            f.write(json.dumps(x, ensure_ascii=False, separators=(',', ':')) + '\n')
    per = {}
    for x in out:
        for cid, _ in x['in']:
            per.setdefault(cid, {}).setdefault(x['shelf'], 0)
            per[cid][x['shelf']] += 1
    json.dump({'made': time.strftime('%Y-%m-%d'), 'overture': release, 'n': len(out), 'cities': per}, open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8'), separators=(',', ':'), sort_keys=True)
    print(f'done: {len(out)} places ({", ".join(f"{s} {sum(1 for x in out if x["shelf"] == s)}" for s in ("stay", "eat", "drink"))}) in {len(per)} cities, {time.time() - t0:.0f} s', flush=True)


if __name__ == '__main__':
    main()
