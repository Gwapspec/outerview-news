"""The word weights' rules: python3 -I test_words.py (exit 1 on the first failure).

The examples under SAME are the ones in world-view web/shared/events.test.ts: the site must make the same stems, or
it looks a weight up under a stem this job never wrote."""
import importlib.util, json, os, sys, tempfile
spec = importlib.util.spec_from_file_location('words', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'words.py'))
w = importlib.util.module_from_spec(spec); spec.loader.exec_module(w)
ok = lambda c, m: print(('ok   ' if c else 'FAIL ') + m) or (c or sys.exit(1))

SAME = [
    ("Trump's 'south' plan: 1,450 deported — Zelenskyy’s visit", ['450', 'depor', 'plan', 'south', 'trump', 'visit', 'zelen']),
    ('東京発の新たなジャズフェス MET JAZZ TOKYO', ['jazz', 'met', 'tokyo', 'たな', 'なジ', 'の新', 'ェス', 'ジャ', 'ズフ', 'フェ', 'ャズ', '京発', '新た', '東京', '発の']),
    ('Contingencia ambiental por ozono en el Valle de México', ['ambie', 'conti', 'mexic', 'ozono', 'por', 'valle']),
    ('Bank Jakarta dukung peresmian lima bus Samsat Keliling 5', ['bank', 'bus', 'dukun', 'jakar', 'kelil', 'lima', 'peres', 'samsa']),
    ('กรุงเทพฯ ฝนตกหนัก 12 เขต', ['12', 'กร', 'กห', 'ขต', 'งเ', 'ตก', 'ทพ', 'นต', 'นั', 'ฝน', 'พฯ', 'รุ', 'หน', 'ัก', 'ุง', 'เข', 'เท']),
    ('Ελλάδα: Νέα μέτρα για την ακρίβεια', ['ακριβ', 'για', 'ελλαδ', 'μετρα', 'νεα', 'την']),
    ('НАТО и Россия: переговоры 2026', ['2026', 'нато', 'перег', 'росси']),
]
for title, want in SAME:
    ok(sorted(w.stems(title)) == sorted(want), 'stems: ' + title[:40])

# the table: a language needs 50 headlines; a stem needs 3; 'und' has no table
rows = [('Police open inquiry after the storm number %d' % i, 'eng') for i in range(60)] + [('Tormenta en la costa %d' % i, 'spa') for i in range(10)] + [('Mystery text %d' % i, 'und') for i in range(80)]
t = w.table(rows)
ok(set(t) == {'eng'}, 'only a language with 50 headlines or more has a table, and never "und"')
ok(t['eng']['n'] == 60 and t['eng']['w'].get('polic') == 60 and t['eng']['w'].get('storm') == 60, 'a stem counts the headlines that carry it')
ok('59' not in t['eng']['w'], 'a stem in fewer than 3 headlines is not listed (it is rare)')
big = w.table([('word%05d again again' % (i % 5000), 'eng') for i in range(20000)])
ok(len(big['eng']['w']) <= w.MAX_STEMS, 'at most MAX_STEMS stems a language')

# main: reads tiles only, writes tiles/words/day.json, and a broken tile does not stop it
with tempfile.TemporaryDirectory() as d:
    with open(os.path.join(d, '30_-100.json'), 'w', encoding='utf-8') as f:
        json.dump({'s': [{'t': 'Police open inquiry after the storm number %d' % i, 'lg': 'eng'} for i in range(60)]}, f)
    with open(os.path.join(d, '40_0.json'), 'w', encoding='utf-8') as f:
        f.write('{not json')
    with open(os.path.join(d, 'top.json'), 'w', encoding='utf-8') as f:
        json.dump({'s': [{'t': 'A list that is not a tile %d' % i, 'lg': 'eng'} for i in range(500)]}, f)
    w.main(d)
    out = json.load(open(os.path.join(d, 'words', 'day.json'), encoding='utf-8'))
    ok(out['rule'] == w.RULE and out['rows'] == 60 and out['langs']['eng']['n'] == 60, 'the file holds the rule, the headlines read and each language (tiles only)')
    ok(sorted(os.listdir(d)) == ['30_-100.json', '40_0.json', 'top.json', 'words'], 'nothing else is written or removed')
with tempfile.TemporaryDirectory() as d:
    w.main(d)
    ok(not os.path.exists(os.path.join(d, 'words')), 'no headlines: nothing is written')

# an ordinary day (usual.py): the name of the day's biggest story keeps the weight it has on other days
import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usual as us  # noqa: E402
days = {}
for k in range(21):
    big_day = k < 3  # the story fills three days of the twenty-one
    rows = [{'t': 'Council votes on road plan %d' % i, 'lg': 'eng'} for i in range(300)] + [{'t': 'Actor Eastwood dies at home %d' % i, 'lg': 'eng'} for i in range(60 if big_day else 0)]
    days[(w.datetime(2026, 12, 2) + us.timedelta(days=k)).strftime('%Y-%m-%d')] = us.day_counts(rows + ([{'t': 'Fuel prices on Tuesday number %d' % i, 'lg': 'eng'} for i in range(40)] if k % 7 == 6 else []))
u = {'updated': w.datetime.now(w.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'rule': w.RULE, 'floor': us.FLOOR, 'langs': us.usual(days)}
ok('eastw' not in u['langs']['eng']['w'], 'a story of three days is not an ordinary word')
ok(u['langs']['eng']['w']['counc'] > 850000, 'a word of every day is')
ok(u['langs']['eng']['w']['tuesd'] > 90000, 'a weekday is ordinary on its own day, though it is three days of the twenty-one')
today = w.table([('Council votes on road plan %d' % i, 'eng') for i in range(3000)] + [('Actor Eastwood dies at home %d' % i, 'eng') for i in range(100)])
ok(today['eng']['w']['eastw'] == 100, 'today it is in 3% of the headlines')
w.ordinary(today, u)
ok('eastw' not in today['eng']['w'] and today['eng']['w']['counc'] == 3000, 'with the ordinary days it is rare again, and the common word keeps its own count')
big = w.table([('Fuel prices on Tuesday number %d' % i, 'eng') for i in range(2000)] + [('Actor Eastwood dies at 96, home %d' % i, 'eng') for i in range(100)] + [('Local fair opens near the river %d' % i, 'eng') for i in range(9)] + [('Quiet street %d' % i, 'eng') for i in range(1500)])
w.ordinary(big, u)
ok(big['eng']['w'].get('96', 0) >= 100 and 'eastw' not in big['eng']['w'], 'a number is never lowered: it is a date, an age, a score')
ok(big['eng']['w'].get('fair') == 9, 'nor is a word that does not surge: nine headlines are not the story of the day')
other = w.table([('Tormenta en la costa %d' % i, 'spa') for i in range(60)])
w.ordinary(other, u)
ok(other['spa']['w']['torme'] == 60, 'a language the ordinary days do not hold keeps its own counts')
few = us.usual({(w.datetime(2026, 12, 2) + us.timedelta(days=k)).strftime('%Y-%m-%d'): us.day_counts([{'t': 'Kort nyhet om vaeret %d' % i, 'lg': 'nor'} for i in range(100)]) for k in range(21)})
ok(few == {}, 'a language with fewer than 3,000 headlines has no ordinary day')
sl = us.slots(w.datetime(2026, 12, 23, 9, tzinfo=w.timezone.utc))
ok(len(sl) == 21 and sl[0][0] == '2026-12-22' and all(len(x) == 12 and len(set(x)) == 12 for _, x in sl) and all(len(s) == 14 and s[-4:-2] in ('00', '15', '30', '45') for _, x in sl for s in x), 'twelve files a day, from yesterday back, on the quarter hours GDELT writes')
with tempfile.TemporaryDirectory() as d:
    ok(w.read_usual(os.path.join(d, 'none.json')) is None, 'no file: today\'s own counts')
print('all ok')
