"""hours.py's name matching on made-up places, no network: python3 -I places/test_hours.py (exit 1 on the first failure).
Needs the job's own packages (duckdb, opening-hours-py): the workflow runs it after installing them.
The cases are from central Shinjuku, 2026-12-21 (world-view docs/NAMES.md)."""
import importlib.util, os, sys
spec = importlib.util.spec_from_file_location('hours', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hours.py'))
h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
ok = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or (c or sys.exit(1))  # noqa: E731

LAT, LNG = 35.6900, 139.6950


def place(name, addr='西新宿2丁目6-1', locality='新宿区', dlat=0.0):
    return {'id': name, 'name': name, 'lat': LAT + dlat, 'lng': LNG, 'addr': addr, 'locality': locality}


def osm(name, en=None, dlat=0.0001, oid=1):
    names = {'en': [en]} if en else {'ja': [name]}
    return ('node', oid, [name], names, None, None, LNG, LAT + dlat, 'restaurant')


def named(p, c):
    return [(a['name'], b[2][0]) for a, b in h.match([p], [c], exact=True)]


# The very name, spaces aside
ok(named(place('パークハイアット東京'), osm('パーク ハイアット 東京', 'Park Hyatt Tokyo')), 'a name with spaces is the same name')
ok(named(place('Bistro Roven'), osm('Bistro Roven', 'Bistro Roven')), 'a Latin name is still matched')
# A branch: ours is theirs with the branch after it
ok(named(place('ロイヤルホスト新宿店'), osm('ロイヤルホスト', 'Royal Host')), 'a branch ending in 店 is the chain')
ok(named(place('天下一品 新宿西口店'), osm('天下一品', 'Tenkaippin')), 'a branch with a space before it')
ok(named(place('三国一西口店'), osm('三国一', 'Sangoku Ichi')), 'a short chain name (three letters) with its branch')
ok(named(place('東急ステイ 西新宿'), osm('東急ステイ', 'Tokyu Stay')), 'a branch named by its own address (西新宿)')
ok(named(place('스타벅스 강남점', addr='강남대로 390', locality='강남구'), osm('스타벅스', 'Starbucks')), 'a Korean branch (점)')
# Not a branch
ok(not named(place('京王プラザホテル 樹林'), osm('京王プラザホテル', 'Keio Plaza Hotel')), 'a restaurant inside a hotel is not the hotel')
ok(not named(place('とんかつ店'), osm('とんかつ', 'Tonkatsu')), 'one letter more is no branch')
ok(not named(place('すき家'), osm('す', 'S')), 'a name of fewer than three letters is no chain')
ok(not named(place('Starbucks Reserve'), osm('Starbucks', 'Starbucks')), 'a Latin name with a word more is not the same (as before)')
ok(not named(place('ロイヤルホスト新宿店'), osm('ロイヤルホスト', 'Royal Host', dlat=0.001)), 'more than 80 m away is another place')
# What the job writes for a branch: the chain's own names, not ours again
p, c = place('ロイヤルホスト新宿店'), ('node', 2, ['ロイヤルホスト'], {'en': ['Royal Host'], 'ja': ['ロイヤルホスト']}, None, None, LNG, LAT, 'restaurant')
own = h.fold(p['name'])
nm = h.keep_names({'en': 'Royal Host', 'ja': 'ロイヤルホスト', '_': 'ロイヤルホスト'}, own)
ok(nm == {'en': 'Royal Host'}, f'a branch keeps the chain\'s English name and drops the piece of its own ({nm})')
# The site's answer: a list held back is no list (2026-12-26: 156 cities left out without a word)
ok(h.site_places({'items': [{'id': 'a'}]}) == [{'id': 'a'}], 'a list is a list')
ok(h.site_places({'items': [], 'held': 'open'}) == [] and h.site_places({'items': [{'id': 'a'}], 'held': 'open'}) == [] and h.site_places(None) == [], 'a list held back, or none, is none')
print('all good')
# The places people know join their city's own, each once
ok([p['id'] for p in h.with_known([{'id': 'a'}, {'id': 'b'}], [{'id': 'b'}, {'id': 'c'}])] == ['a', 'b', 'c'], 'a known place already held is not listed twice')
