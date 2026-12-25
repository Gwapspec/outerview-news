"""Where is the middle of a city? (world-view docs/CENTRES.md, 2026-12-25). GeoNames puts Dubai 15 km out in the desert, Ho Chi
Minh City at its airport, Chicago four kilometres from the Loop; Wikipedia puts Bogota 11 km north of its old town. For each city where
the two differ by a kilometre or more (centres.json) this counts what stands within a walk of each, out of Overture Maps' places: hotels, tables, bars
and sights within 1.5 km. The middle is where the city is. Also counted: the densest such spot within 12 km, to see what both miss.

One pass over Overture's own files; nothing is asked per city. Writes OUT/centres.json: {id: {g: n, w: n, top: [n, lat, lng]}}.
"""
import json
import math
import os
import re
import urllib.request

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('CENTRES_OUT', 'out')
STEP = 0.004  # a cell of about 440 m
WALK = 1.5
FAR = 12.0
KINDS = ('food_and_drink', 'lodging', 'arts_and_entertainment', 'cultural_and_historic', 'nightlife_venue', 'restaurant', 'cafe', 'casual_eatery')


def km(a, b, c, d):
    x = math.sin(math.radians(c - a) / 2) ** 2 + math.cos(math.radians(a)) * math.cos(math.radians(c)) * math.sin(math.radians(d - b) / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def cells_near(lat, lng, r):
    dla = r / 111.2
    dlo = dla / max(0.05, math.cos(math.radians(lat)))
    for i in range(math.floor((lat - dla) / STEP), math.floor((lat + dla) / STEP) + 1):
        for j in range(math.floor((lng - dlo) / STEP), math.floor((lng + dlo) / STEP) + 1):
            yield i, j


def within(cells, lat, lng, r):
    n = 0
    for i, j in cells_near(lat, lng, r):
        c = cells.get((i, j))
        if c and km(lat, lng, (i + 0.5) * STEP, (j + 0.5) * STEP) <= r:
            n += c
    return n


def newest(con):
    req = urllib.request.Request('https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/', headers={'User-Agent': 'OuterView places job'})
    with urllib.request.urlopen(req, timeout=60) as r:
        rel = sorted(re.findall(r'<Prefix>release/([0-9][^/<]+)/</Prefix>', r.read().decode()))
    return rel[-1]


def main():
    want = json.load(open(os.path.join(HERE, 'centres.json'), encoding='utf-8'))['cities']
    con = duckdb.connect()
    con.execute('INSTALL httpfs; LOAD httpfs;')
    con.execute("SET s3_region='us-west-2'")
    rel = newest(con)
    src = f's3://overturemaps-us-west-2/release/{rel}/theme=places/type=place/*'
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{src}', hive_partitioning=1)").fetchall()]
    kind = 'taxonomy.hierarchy[1]' if 'taxonomy' in cols else 'categories.primary'
    # Degree squares that hold a city of the list, so a far row is let go before it is looked at.
    deg = set()
    for c in want.values():
        for la, lo in (c['g'], c['w']):
            for a in (-0.15, 0.15):
                for b in (-0.4, 0.4):
                    deg.add((math.floor(la + a), math.floor(lo + b)))
    con.execute('CREATE TABLE deg(a INTEGER, b INTEGER)')
    con.executemany('INSERT INTO deg VALUES (?, ?)', sorted(deg))
    rows = con.execute(f"""SELECT CAST(floor(p.la / {STEP}) AS INTEGER) i, CAST(floor(p.lo / {STEP}) AS INTEGER) j, count(*) n FROM (
        SELECT (bbox.ymin + bbox.ymax) / 2 la, (bbox.xmin + bbox.xmax) / 2 lo FROM read_parquet('{src}', hive_partitioning=1) WHERE confidence >= 0.6 AND {kind} IN {KINDS}) p
        JOIN deg ON deg.a = CAST(floor(p.la) AS INTEGER) AND deg.b = CAST(floor(p.lo) AS INTEGER) GROUP BY 1, 2""").fetchall()
    cells = {(i, j): n for i, j, n in rows}
    print(rel, len(cells), 'cells,', sum(cells.values()), 'places', flush=True)
    out = {}
    for cid, c in want.items():
        g, w = c['g'], c['w']
        top = max(((within(cells, (i + 0.5) * STEP, (j + 0.5) * STEP, WALK), round((i + 0.5) * STEP, 4), round((j + 0.5) * STEP, 4)) for i, j in cells_near(g[0], g[1], FAR) if cells.get((i, j), 0) >= 3), default=(0, g[0], g[1]))
        out[cid] = {'g': within(cells, g[0], g[1], WALK), 'w': within(cells, w[0], w[1], WALK), 'top': list(top)}
    os.makedirs(OUT, exist_ok=True)
    json.dump({'release': rel, 'cities': out}, open(os.path.join(OUT, 'centres.json'), 'w'), separators=(',', ':'))
    print(len(out), 'cities; Wikipedia\'s spot has more round it in', sum(1 for v in out.values() if v['w'] > v['g'] * 1.3))


if __name__ == '__main__':
    main()
