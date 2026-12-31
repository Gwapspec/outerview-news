"""What voyage.py reads out of a guide, what it leaves, and which business a listing is.
    python3 -I places/test_voyage.py"""
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
for missing in ('duckdb', 'opening_hours'):  # the rules need neither
    try:
        __import__(missing)
    except ImportError:
        sys.modules[missing] = types.ModuleType(missing)
spec = importlib.util.spec_from_file_location('voyage', os.path.join(HERE, 'voyage.py'))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
h, kn = v.load('hours'), v.load('known')
bad = []
ran = [0]


def check(name, got, want):
    ran[0] += 1
    if got != want:
        bad.append(f'{name}: {got!r}, wanted {want!r}')


TODAY = '2026-12-31'
ARTICLE = """
==Sleep==
* {{sleep
| name=Andon Ryokan | alt=行燈旅館 | url=https://www.andon.co.jp | email=
| address=2-34-10 Nihonzutsumi | lat=35.7287 | long=139.7957 | directions=
| phone=+81 3-3873-8611 | tollfree=
| checkin= | checkout= | price=&yen;8190 for double/twin
| lastedit=2023-06-07
| content=Run by the same family as [[Tokyo/Taito|New Koyo]], this is a well-kept ryokan north of Ueno. Rooms are small but '''spotless'''.
}}
* {{sleep|name=Hotel Nowhere|lat=|long=|content=A fine hotel with a long description that nobody can place on a map at all.}}
* {{sleep|name=Short Inn|lat=35.7|long=139.7|content=Good value.}}
* {{sleep|name=Gone Hotel|lat=35.71|long=139.71|content=A grand old house by the river. It has closed down and the building stands empty.}}
==Eat==
* {{eat|name=Junkadelic|lat=35.6442|long=139.6989|price=Main dishes ¥800-1,600|lastedit=2031-01-01|content=This Mexican restaurant has some great Tex-Mex cuisine. Mains run about {{JPY|1200}} a head. The menu is not very large.}}
* {{listing|type=drink|name=The Pub|alt=Old Pub; Ye Pub|lat=35.65|long=139.70|content=A snug room with a fire and six ales on tap, loud on Friday nights and quiet the rest of the week.}}
* {{listing|type=see|name=The Tower|lat=35.65|long=139.70|content=A tower you can climb for a view over the whole of the city and the bay beyond it.}}
* {{see|name=Old Bridge|lat=35.6|long=139.7|content=A bridge of stone from the seventeenth century, rebuilt after the war and lit at night.}}
"""
got = list(v.listings('Tokyo/Taito', ARTICLE, TODAY))
check('listings kept', [(x['kind'], x['names'][0]) for x in got], [('stay', 'Andon Ryokan'), ('food', 'Junkadelic'), ('food', 'The Pub')])
check('names', got[0]['names'], ['Andon Ryokan', '行燈旅館'])
check('words: a link is its words, bold is plain', got[0]['w'], 'Run by the same family as New Koyo, this is a well-kept ryokan north of Ueno. Rooms are small but spotless.')
check('price: the yen sign', got[0]['p'], '¥8190 for double/twin')
check('edited', got[0]['e'], '2023-06-07')
check('words end at the sentence before a template', got[1]['w'], 'This Mexican restaurant has some great Tex-Mex cuisine.')
check('a day ahead of us is no day', got[1]['e'], '')
check('other names, each', got[2]['names'], ['The Pub', 'Old Pub; Ye Pub', 'Old Pub', 'Ye Pub'])
check('page', got[0]['page'], 'Tokyo/Taito')

check('fields: a bar in a link or a template divides nothing', v.fields('sleep|name=A [[B|C]] D|content=Has {{convert|5|km}} of beach|lat=1'), {'name': 'A [[B|C]] D', 'content': 'Has {{convert|5|km}} of beach', 'lat': '1'})
check('body: never closed', v.body('{{sleep|name=A', 0), None)
check('plain: an address with words', v.plain('See [https://example.org their site] for more.'), 'See their site for more.')
check('plain: a bare address', v.plain('Book ahead [https://example.org].'), 'Book ahead.')
check('plain: a footnote ends the words', v.plain('Old and good. Loved by many<ref>a book</ref> for years.'), 'Old and good.')
check('plain: nothing before the mark', v.plain('About {{km|2}} from the station.'), '')
check('plain: breaks and entities', v.plain('Cheap &amp; cheerful.<br />Open late&nbsp;daily.'), 'Cheap & cheerful. Open late daily.')
check('plain: a comment', v.plain('Fine rooms.<!-- checked 2019 --> Good breakfast.'), 'Fine rooms. Good breakfast.')
long = 'A first sentence about the place that says enough to stand alone. ' + 'A second one that goes on and on. ' * 30
check('cut: whole sentences', v.cut(long, 120), 'A first sentence about the place that says enough to stand alone. A second one that goes on and on.')
one = 'word ' * 60
check('cut: one long sentence says it was cut', v.cut(one.strip(), 50), ('word ' * 9).strip() + '…')
check('cut: short stays', v.cut('Short and whole.', 50), 'Short and whole.')
for said, want in (('The hotel has closed and is now flats, sadly, after ninety years.', ''), ('Now permanently closed; the owners retired in the spring of last year.', ''), ('Closed on Mondays, and well worth the walk up the hill on any other day.', 'Closed on Mondays, and well worth the walk up the hill on any other day.'), ('Tiny.', '')):
    check(f'words_of: {said[:30]}', v.words_of(said), want)
for s, want in (('From $120', 'From $120'), ('cheap', ''), ('x' * 90 + ' 5', ''), ('{{EUR|20}}', ''), ('Doubles from [[EUR]] 90', 'Doubles from EUR 90')):
    check(f'price_of: {s[:20]}', v.price_of(s), want)
for s, want in (('2024-02-29', '2024-02-29'), ('2024-13-01', ''), ('May 2020', ''), ('', ''), ('2027-01-01', '')):
    check(f'edited_of: {s}', v.edited_of(s, TODAY), want)


# Which business a listing is: of its kind, in reach, under one of its names; its very name first.
def row(oid, name, lat, lng):
    return (oid, name, 'x', 'x', lat, lng, 0.9, None, None, None, None, None, 'meta')


def grid(*rows):
    out = {}
    for shelf, r in rows:
        out.setdefault((int(r[4] * 200 // 1), int(r[5] * 200 // 1)), []).append((shelf, r))
    return out


li = {'kind': 'stay', 'names': ['Andon Ryokan', '行燈旅館'], 'lat': 35.72870, 'lng': 139.79570, 'at': [('jp/tokyo', 'Tokyo', 5.0)]}
near = grid(('stay', row('a', '行燈旅館', 35.72872, 139.79571)), ('eat', row('b', 'Andon Ryokan', 35.72870, 139.79570)), ('stay', row('c', 'Andon Ryokan Annex', 35.7289, 139.7958)), ('stay', row('d', 'Hotel Sunny', 35.72871, 139.79571)))
got = v.same_place(li, near, h, kn.one_place)
check('same place: under its other name, never the restaurant of that name', got and got[2][0], 'a')
check('same place: a hotel beside it under another name is not it', v.same_place({**li, 'names': ['Ryokan Kangetsu']}, near, h, kn.one_place), None)
far = grid(('stay', row('e', 'Andon Ryokan', 35.7330, 139.7957)))
check('same place: out of reach', v.same_place(li, far, h, kn.one_place), None)
food = {'kind': 'food', 'names': ['Junkadelic'], 'lat': 35.6442, 'lng': 139.6989, 'at': [('jp/tokyo', 'Tokyo', 5.0)]}
near = grid(('drink', row('f', 'Junkadelic', 35.6443, 139.6990)), ('eat', row('g', 'Junkadelic Tacos & Bar', 35.64421, 139.69891)))
got = v.same_place(food, near, h, kn.one_place)
check('same place: its very name before a nearer like one; a bar may be a table', got and got[2][0], 'f')

print('\n'.join(bad) or f'{ran[0]} ok')
sys.exit(1 if bad else 0)
