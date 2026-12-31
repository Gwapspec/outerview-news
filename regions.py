"""Builds regions.json: every country's first-level regions by GeoNames admin1 code, with their names and the towns of
15,000 people or more in each (a point a quarter of a degree apart at most), from GeoNames (CC BY 4.0):
admin1CodesASCII.txt and cities15000.txt (https://download.geonames.org/export/dump/).

    python3 -I regions.py <dir>/admin1CodesASCII.txt <dir>/cities15000.txt

The news job (gkg.py) uses it to tell a town GDELT named after a region from the region itself: GDELT read the Peruvian
region "La Libertad" as a town of that name beside Lima, so 15 stories about Trujillo's region stood on Lima's page
(world-view docs/TRUE-PLACE.md, "A region is not a town of its name"). The towns say where the region is: a GDELT town
far from every town of the region it is named after is not in it.

    python3 -I regions.py towns <dir>/cities15000.txt

writes us-towns.json alone: the names that towns of 15,000 people or more in two US states or more share ("Pasadena" in
California, Texas and Maryland), each with its state, its place and its people. The news job uses it to tell which
Pasadena a story is in: GDELT put the Rose Parade on Pasadena, Texas (2026-12-31, world-view docs/TRUE-PLACE.md,
"A town is in the state the story says")."""
import json, os, sys
from datetime import datetime, timezone

GRID = 0.25  # one point per square of this many degrees is enough to say "near a town of this region"


def build(admin1, cities):
    regions = {}
    with open(admin1, encoding='utf-8') as f:
        for line in f:
            p = line.rstrip('\n').split('\t')
            if len(p) < 3 or '.' not in p[0]:
                continue
            iso, code = p[0].split('.', 1)
            names = [p[1]] + ([p[2]] if p[2] and p[2] != p[1] else [])
            regions.setdefault(iso, {})[code] = {'n': names, 'p': []}
    seen = set()
    with open(cities, encoding='utf-8') as f:
        for line in f:
            p = line.rstrip('\n').split('\t')
            if len(p) < 11:
                continue
            iso, code = p[8], p[10]
            r = regions.get(iso, {}).get(code)
            if r is None:
                continue
            lat, lng = float(p[4]), float(p[5])
            cell = (iso, code, int(lat // GRID), int(lng // GRID))
            if cell in seen:
                continue
            seen.add(cell)
            r['p'].append([round(lat, 2), round(lng, 2)])
    return regions


def us_towns(cities):
    """{name: {state: [lat, lng, people]}} for every name two US states or more share among their towns of 15,000.
    A part of a town (GeoNames PPLX: a borough, a neighbourhood) is no town; where a state has two of a name, the bigger."""
    by = {}
    with open(cities, encoding='utf-8') as f:
        for line in f:
            p = line.rstrip('\n').split('\t')
            if len(p) < 15 or p[8] != 'US' or p[7] == 'PPLX' or not p[10]:
                continue
            pop = int(p[14] or 0)
            states = by.setdefault(p[1], {})
            if p[10] not in states or pop > states[p[10]][2]:
                states[p[10]] = [round(float(p[4]), 3), round(float(p[5]), 3), pop]
    return {n: s for n, s in sorted(by.items()) if len(s) > 1}


if __name__ == '__main__':
    here = os.path.dirname(os.path.abspath(__file__))
    if sys.argv[1] == 'towns':
        towns = us_towns(sys.argv[2])
        with open(os.path.join(here, 'us-towns.json'), 'w', encoding='utf-8') as f:
            json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%d'), 'source': 'GeoNames cities15000.txt',
                       'license': 'CC BY 4.0, GeoNames', 'towns': towns}, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        print('names two states or more share:', len(towns), '| towns:', sum(len(s) for s in towns.values()))
        sys.exit(0)
    regions = build(sys.argv[1], sys.argv[2])
    out = {
        'updated': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
        'source': 'GeoNames admin1CodesASCII.txt and cities15000.txt',
        'license': 'CC BY 4.0, GeoNames',
        'regions': regions,
    }
    with open(os.path.join(here, 'regions.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    print('countries:', len(regions), '| regions:', sum(len(v) for v in regions.values()),
          '| with a town:', sum(1 for v in regions.values() for r in v.values() if r['p']),
          '| points:', sum(len(r['p']) for v in regions.values() for r in v.values()))
