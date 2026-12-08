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
print('all ok')
