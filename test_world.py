"""python3 test_world.py: the world's top stories (world.py)."""
import world

OK = 0


def check(name, got, want=True):
    global OK
    assert got == want, f'{name}: got {got!r}, want {want!r}'
    OK += 1


def row(t, c, n=1, cc='SU', d=None, ts='20261222060000', do=None, im='x', lg='eng'):
    d = d or f'{c.lower()}{abs(hash(t)) % 9999}.com'
    r = {'t': t, 'd': d, 'u': f'https://{d}/{abs(hash(t))}', 'lg': lg, 'ts': ts, 'cc': cc, 'pl': 'Khartoum, Sudan', 'n': n, 'im': im, 'dc': [c]}
    if n > 1:
        r['ds'], r['dc'] = [f'{d}{i}' for i in range(n)], [c] * n
    if do:
        r['do'] = [do] * n
    return r


FILL = [row(f'Town {a} council talks {b} about {c}', 'US', cc='US') for a, b, c in ((f'alpha{i}', f'beta{i}', f'gamma{i}') for i in range(600))]
MINE = [row('More than 30 gold miners killed by collapse in eastern Sudan', 'SF'), row('35 miners killed in Kassala gold mine collapse', 'NI'),
        row('Sudan: 35 miners killed in Kassala shaft collapse', 'KE'), row('Gold miners killed as Kassala mine shaft collapses', 'CH')]
COPY = [row('Centrepoint nears three million housing fundraising milestone', 'UK', n=97, cc='UK', do='Newsquest')]

top = world.world_top(FILL + MINE + COPY)
check('an event told in four countries leads, not the article copied on 97 sites', [len(top), top[0]['wc'], top[0]['wt']], [1, 4, 4])
check('the copied article is one telling and no world story', any('Centrepoint' in r['t'] for r in top), False)
check('the other tellings are listed, one a country, without the shown one', sorted(o[3] for o in top[0]['wo']), sorted({'SF', 'NI', 'KE', 'CH'} - {world.country_of(top[0])}))
same = [dict(r, t='India, the indecisive lion of the Kassala gold mine', u=r['u'] + str(i)) for i, r in enumerate(MINE)]
check('one column under four pins is one telling', world.world_top(FILL + same), [])
one = [dict(r, do=['One Group'], ds=['a']) for r in MINE]
check("one owner's four papers are one telling", world.measure(one)[1], 1)
far = [dict(r, cc=c) for r, c in zip([row('Ghana records growth in tourist arrivals', 'GH'), row('Tourist arrivals in Vietnam surge', 'VM'), row('South African tourist arrivals rise again', 'SF'), row('Dominican tourist arrivals hit record', 'DR')], ('GH', 'VM', 'SF', 'DR'))]
check('a subject in four countries is not an event', world.world_top(FILL + far), [])
check('a list, a market line and a fixture are never the world\'s', [bool(world.NOT_EVENT.search(t)) for t in ('Top 5 most-read stories last week', 'Gold hits near three-week low', 'How to watch the match')], [True] * 3)
check('"Update:" and an outlet in front are not the headline\'s words', world.words('Update: Kassala mine') == world.words('Arab News | Kassala mine'))
lead = world.face(MINE + [row('Update: Kassala gold mine shaft collapse kills 35 miners in Sudan', 'US')])
check('the shown telling is a plain headline', lead['t'].startswith('Update'), False)
check('a question is not the shown telling', world.face(MINE + [row('Why did the Kassala gold mine collapse?', 'US')])['t'].endswith('?'), False)
check('a row in another language is not read yet', world.world_top(FILL + [dict(r, lg='spa') for r in MINE]), [])
check('no rows, no stories', world.world_top([]), [])
BLAST = [row(t, c, cc='PK') for t, c in (("At least 15 killed in suicide blast at funeral in Pakistan's Khyber Pakhtunkhwa", 'IN'), ('Suicide bomber kills 14 mourners at Pakistan funeral', 'US'), ('Suicide blast at funeral in northwest Pakistan kills 15', 'UK'), ('Pakistan: suicide bombing at funeral kills at least 14', 'IT'), ('Suicide attack on funeral in Khyber Pakhtunkhwa, 15 killed', 'AE'))]
BOMB = [row(t, c, cc='PK') for t, c in (('Bomb kills 10 people at a funeral gathering in northwestern Pakistan', 'US'), ('Bombing at funeral in northwestern Pakistan kills 10', 'CA'), ('10 killed as bomb hits funeral gathering in Pakistan', 'AS'), ('Pakistan funeral bombing kills at least 10, police say', 'GH'))]
check('one event told in two sets of words is one', len(world.join([BLAST, BOMB], FILL + BLAST + BOMB)), 1)
check('and holds all the tellings', len(world.join([BLAST, BOMB], FILL + BLAST + BOMB)[0]), 9)
check('two events are two', len(world.join([BLAST, MINE], FILL + BLAST + MINE)), 2)
FREE = [row(t, c, cc='KE') for t, c in (('Kenya officially Ebola-free: health ministry', 'KE'), ('Kenya declared Ebola-free after 42 days', 'UG'), ('Kenya is Ebola-free', 'TZ'), ('WHO says Kenya now Ebola-free', 'CH'))]
ENDS = [row(t, c, cc='KE') for t, c in (('Kenya declares end of Ebola outbreak', 'KE'), ('Kenya declares Ebola outbreak over', 'IN'), ('Ebola outbreak in Kenya declared over', 'US'), ('Kenya: end of Ebola outbreak declared', 'UK'), ('Kenya free of Ebola as outbreak declared over', 'CH'))]
check('"Ebola-free" is told about Ebola', len(world.join([FREE, ENDS], FILL + FREE + ENDS)), 1)
check('nothing in, nothing out', world.join([], []), [])
# 2026-12-25: cedarnews.net (Lebanon) stood on one story twice, once as Ghana's: its headline also ran on two sites of Ghana.
def shared(t, sites, d=None):
    r = row(t, sites[0][1], d=sites[0][0])
    r['n'], r['ds'], r['us'], r['dc'] = len(sites), [d for d, _ in sites], [f'https://{d}/x{abs(hash(t))}' for d, _ in sites], [c for _, c in sites]
    return r
TWICE = MINE[:2] + [shared('Kassala gold mine collapse kills 35 in Sudan', [('cedar.net', 'LE'), ('gold.com.gh', 'GH'), ('joy.com.gh', 'GH')]), shared('Gold mine collapse in Kassala, Sudan, leaves 35 miners dead', [('cedar.net', 'LE'), ('wide.net.au', 'AS')])]
told = world.world_top(FILL + TWICE)[0]
home = {'cedar.net': 'LE', 'gold.com.gh': 'GH', 'joy.com.gh': 'GH', 'wide.net.au': 'AS'}
check('a site is listed under its own country, with its own link', [(o[0], o[3]) for o in told['wo'] if home.get(o[0], o[3]) != o[3] or o[0] not in o[2]], [])
check('Ghana is listed by a site of Ghana', [o[0] for o in told['wo'] if o[3] == 'GH'], ['gold.com.gh'])
check('no site is listed twice', len({o[0] for o in told['wo']} | {told['d']}), len(told['wo']) + 1)
print(OK, 'ok')
