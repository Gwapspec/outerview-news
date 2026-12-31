#!/usr/bin/env python3
"""OuterView news job: turn GDELT's newest 15-minute GKG files into small per-region story files.

Reads the English and the translated (every other language) GKG exports, keeps each document's title, outlet,
link, language, image and its first city-level location, and writes one JSON file per 10-degree tile with the
last 24 hours of stories. Headline and link only, never the article text. Data: GDELT Project (cite GDELT).

Usage: python3 gkg.py <out_dir>   (merges into the files already in out_dir)
"""
import html
import io
import json
import math
import os
import sys as _sys

_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # `python3 -I` leaves the script's folder off the path
import companies  # noqa: E402  (world-view docs/COMPANY-NEWS.md, row 80: the companies a headline names)
import world  # noqa: E402  (world-view docs/WHO-CARRIED.md: the world's top stories by countries, not copies)
import re
import sys
import time
import unicodedata
import urllib.request
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

LISTS = [
    ('https://data.gdeltproject.org/gdeltv2/lastupdate.txt', 'eng'),
    ('https://data.gdeltproject.org/gdeltv2/lastupdate-translation.txt', None),
]
KEEP_HOURS = 24
MAX_PER_TILE = 500
TITLE_RE = re.compile(r'<PAGE_TITLE>(.*?)</PAGE_TITLE>', re.S)
LANG_RE = re.compile(r'srclc:([a-z]{3})')
BAD_TITLE = re.compile(r'^(home|news|untitled|404|403|page not found|access denied)\b', re.I)
# A paid feature is not news (world-view docs/TRUE-USE.md, the morning read of 2026-12-11). Small US papers print a
# feed of sponsored features and press releases under /online_features/. Each paper gives the piece its own link, so
# the feed counted as many separate links: "How to prevent falls this holiday season and beyond" (50 outlets) and a
# maker's piece on its insulin patch led the world's most carried list. A row whose link sits there is not kept, and
# rows already in the files leave on the next run. Measured on that day's tiles: 7 of 51,251 rows, each read by
# hand (features and press releases, no news among them), three of them in the world's first 13.
PAID_PATH = re.compile(r'/online_features/', re.I)
# Lottery tips are not news (seen 2026-12-20: "Prediksi Syair Tokyo Hari Ini Minggu 20 Desember 2026" stood in Tokyo's
# first five). Indonesian tip pages are named for the lottery's "market", which is a city's name (Tokyo, Berlin,
# Bangkok, Washington, Liverpool: ten such rows in one day's files), so each was pinned to that city as its news.
# "Prediksi Skor" (a match's score) and "Prediksi Cuaca" (the weather) are news and are kept.
LOTTERY_TIPS = re.compile(r'\btogel\b|\bprediksi\s+syair\b|\bsyair\s+togel\b', re.I)
# Nor is a horoscope: it is about no place, and a pin on it is an accident (seen 2026-12-25: "Soralla de los Ángeles", who
# writes one, opened Los Angeles; five of a paper in Uruguay stood in "Suède"). 33 of that day's 42,321 rows, each read by
# hand. The day's news about an astrologer has none of these words and is kept.
HOROSCOPE = re.compile(r"\bhor[oó]scop|\bhoroskop|\boroscop|гороскоп|\bzodiac signs?\b|знак\w*\s+зодиака|星座.{0,3}(?:運勢|运势)|今日の運勢|오늘의 운세|별자리 운세|राशिफल|\bburç yorum|توقعات الأبراج|حظك اليوم", re.I)
# Nor an escort's advertisement written as an article (2026-12-25: a city guide's opened Dubai). Only an advertisement's own
# words: "police close an escort service" is news and is kept.
ADULT_AD = re.compile(r"\bprivate companions?\b|\bcompanion(?:ship)? etiquette\b|\b(?:elite|luxury|high[- ]class|independent) (?:female |male )?(?:escorts?|companions?) (?:in|for|service|agency)\b|\bcall girls? (?:service|number|whatsapp) in\b", re.I)

# Nor a listed company's filing posted as a headline (2026-12-29: four of Shanghai's first twelve rows were "Shanghai Jahwa
# (600315): plan for 2027"). By its shape alone: a tag in brackets or none, the share's short name in Chinese, its number in
# brackets, a colon. 437 of that day's 46,772 rows, all from one site (152 of them on Shanghai, 97 on Shenzhen); read by
# hand, none is a story, and the site's own articles, which have no such shape, are kept.
FILING = re.compile(r'^(?:[\[【][^\]】]{1,8}[\]】])?\s*(?=[^:：]*[\u4e00-\u9fff])[^\s:：]{2,16}\s?[（(]\s?\d{5,6}(?:\.[A-Z]{2})?\s?[)）]\s?[:：]')


def not_news(title):
    """By its title alone: lottery tips, a horoscope, an escort's advertisement, a company's filing."""
    return bool(LOTTERY_TIPS.search(title) or HOROSCOPE.search(title) or ADULT_AD.search(title) or FILING.search(title))


def paid(s):
    """A sponsored feature or press release, by where its link sits: the row's own link, or most of its outlets'.
    Or a page that is no news by its title (`not_news`)."""
    if PAID_PATH.search(s.get('u') or '') or not_news(s.get('t') or ''):
        return True
    urls = [u for u in (s.get('us') or []) if u]
    return bool(urls) and sum(1 for u in urls if PAID_PATH.search(u)) * 2 > len(urls)


# A link or title shaped like a service's login token. GitHub's push protection refuses a push that holds one, and on
# 2026-11-13 one headline link ("Lichess OAuth Access Token", tiles/40_-10.json) stopped the news for over two hours.
# Such a story is left out: one story lost, never the whole run. The shapes are the providers' published prefixes.
TOKENISH = re.compile(r'li[op]_[A-Za-z0-9]{16}|gh[pousr]_[A-Za-z0-9]{30}|github_pat_[A-Za-z0-9_]{30}|xox[abprs]-[A-Za-z0-9-]{10}'
                      r'|[sr]k_(?:live|test)_[A-Za-z0-9]{16}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|glpat-[A-Za-z0-9_-]{20}'
                      r'|npm_[A-Za-z0-9]{36}|sk-ant-[A-Za-z0-9_-]{20}|hf_[A-Za-z0-9]{30}|shpat_[a-fA-F0-9]{32}'
                      r'|dop_v1_[a-f0-9]{64}|pypi-[A-Za-z0-9_-]{50}|SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}')
# Money news (money.json): GDELT marks each document with themes. One theme alone is noise (a crime story that
# names a bank), so a story counts as money news when its themes fall in two or more of these groups and at least
# one of them is a market group. Tested on live files 2026-11-11: about 1 story in 44.
MONEY = {
    'ECON_STOCKMARKET': 'mkt', 'ECON_IPO': 'mkt', 'ECON_EARNINGSREPORT': 'mkt',
    'ECON_INTEREST_RATES': 'rate', 'ECON_CENTRALBANK': 'rate', 'EPU_POLICY_CENTRAL_BANK': 'rate', 'WB_1235_CENTRAL_BANKS': 'rate',
    'ECON_INFLATION': 'infl', 'ECON_COST_OF_LIVING': 'infl',
    'ECON_HOUSING_PRICES': 'home',
    'ECON_DEBT': 'debt', 'ECON_BANKRUPTCY': 'debt',
    'ECON_BITCOIN': 'coin', 'ECON_GOLDPRICE': 'gold', 'ECON_CURRENCY_EXCHANGE_RATE': 'fx', 'ECON_OILPRICE': 'oil',
}
MONEY_CORE = {'mkt', 'rate', 'infl', 'fx', 'coin', 'gold'}
MONEY_PER_COUNTRY = 40
MONEY_MAX = 1500
# Politics news (politics.json): the same idea, with a tighter test, because GDELT marks the whole article and
# most long articles name a president or a government somewhere. A story counts as politics when
#   1. its themes fall in two or more of the core groups (a vote, a party, a law or a lawmaker),
#   2. and in three or more groups in all,
#   3. and a core mark sits in the first POL_EARLY characters of the article (it opens on politics),
#   4. and core marks are at least POL_SHARE of all the marks in it (it stays on politics).
# Tested on live files 2026-11-11 (the week of the US midterms): about 1 story in 21; rules 3 and 4 dropped the
# stories that only pass through politics (a business deal, a flood, a column about something else).
# Nobody picks stories and no outlet is ranked or rated: the test reads GDELT's marks and nothing else.
POLITICS = {
    'ELECTION': 'vote',
    'EPU_POLICY_POLITICAL': 'party',
    'LEGISLATION': 'law', 'EPU_POLICY_LEGISLATION': 'law', 'EPU_POLICY_CONGRESS': 'law', 'EPU_POLICY_CONGRESSIONAL': 'law',
    'EPU_POLICY_LAWMAKERS': 'law', 'CONSTITUTIONAL': 'law', 'TAX_FNCACT_LAWMAKER': 'law', 'TAX_FNCACT_LAWMAKERS': 'law',
    'TAX_FNCACT_SENATOR': 'law', 'TAX_FNCACT_SENATORS': 'law', 'TAX_FNCACT_CONGRESSMAN': 'law', 'TAX_FNCACT_LEGISLATORS': 'law',
    'TAX_FNCACT_PRIME_MINISTER': 'gov', 'TAX_FNCACT_MINISTER': 'gov', 'TAX_FNCACT_MINISTERS': 'gov', 'TAX_FNCACT_PRESIDENT': 'gov',
    'GENERAL_GOVERNMENT': 'gov', 'EPU_POLICY_GOVERNMENT': 'gov', 'TAX_FNCACT_GOVERNOR': 'gov', 'TAX_FNCACT_VICE_PRESIDENT': 'gov',
    'PROTEST': 'unrest', 'POLITICAL_TURMOIL': 'unrest', 'IMPEACHMENT': 'unrest', 'SCANDAL': 'unrest', 'CORRUPTION': 'unrest',
    'WB_2473_DIPLOMACY_AND_NEGOTIATIONS': 'world', 'SANCTIONS': 'world', 'TAX_FNCACT_FOREIGN_MINISTER': 'world',
    'TAX_FNCACT_DIPLOMAT': 'world', 'TAX_FNCACT_DIPLOMATS': 'world',
}
POL_PARTY = 'TAX_POLITICAL_PARTY'  # every party mark starts with this (TAX_POLITICAL_PARTY_DEMOCRATS, ...)
POL_CORE = {'vote', 'party', 'law'}
POL_EARLY = 700
POL_SHARE = 0.05
POL_PER_COUNTRY = 40  # half of them the stories most outlets carry, half the newest
POL_MAX = 1500
# One story, every outlet: a row carried by several outlets names up to OUTLETS of them (ds), each with its own
# link (us, in the same order) and the country it is based in (dc, in the same order, '' when not known).
OUTLETS = 40
# A country's own file (country/<cc>.json): its most carried stories of the day, and its politics and money rows.
COUNTRY_DIR = 'country'
COUNTRY_TOP = 12
CC_RE = re.compile(r'^[A-Z]{2}$')
# Where an outlet is based comes from GDELT's own list of news sites by country (May 2018), trimmed to site and
# country code in outlet-countries.tsv. It is GDELT's estimate, from the places each site wrote about most; it is
# from 2018 and it can be wrong. A site that is not on the list has no country, and neither has a site on a shared
# host: the list knows where the host is, not who writes there.
OUTLET_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'outlet-countries.tsv')
SHARED_HOSTS = {
    'wordpress.com', 'blogspot.com', 'medium.com', 'substack.com', 'tumblr.com', 'typepad.com', 'weebly.com', 'wixsite.com',
    'github.io', 'google.com', 'facebook.com', 'youtube.com', 'yahoo.com', 'msn.com',
}
_outlets = None
# Kind and owner of each outlet (world-view docs/WHO-CARRIED.md, row 79): kinds.py keeps Wikidata's answers in
# outlets/kinds.tsv beside the tiles folder. A row several outlets carried lists each one's kind (dk: agency, tv,
# radio, paper, mag, web) and owner (do), in step with ds, '' where Wikidata does not say; each list is left off
# when none is known. Nothing here rates an outlet.
KINDS_FILE = None  # main sets it from the tiles folder
_kinds = None
# Separate links (world-view docs/WHO-CARRIED.md, row 79, module 2): one article that many sites run under the same
# link path is one link, not many. A row several outlets carried says how many separate links it has (nl), counted
# over every outlet the job saw: the listed ones by their links, those beyond the list by a short key each (px, at
# most PX_MAX). Every "most carried" order (top.json, the topic files' covered half, a country's top, the search
# file) ranks by separate links first, then outlets, then time; top.json takes stories with 3 or more.
PX_MAX = 300
WORLD_MIN = 20  # events told in 3 or more countries (world.py): fewer than this and the old order stands in
# Search the news (world-view docs/NEWS-SEARCH.md, row 75): one file of the day's most carried stories, short, for
# the site's search. In its own folder, so nothing that reads the tiles folder takes it for a tile.
FIND_DIR = 'find'
FIND_OUTLETS = 5  # each row names at most this many outlets, without their links (n still counts them all)
# One row is a list, in this order (the keys of a tile row would make the file a fifth bigger):
FIND_ROW = ('t', 'd', 'u', 'ts', 'lg', 'cc', 'pl', 'la', 'lo', 'n', 'nl', 'ds')
FIND_MAX = 16000
# Files in the tiles folder that are not tiles. The Outer Index's two files belong here: without them the tile
# ageing below removed them on every run (they have no stories), so the index never kept a second day.
NOT_TILES = ('state.json', 'index.json', 'top.json', 'launches.json', 'money.json', 'politics.json', 'outer-index.json', 'outer-index-history.json')


def money_groups(themes):
    """V1Themes (THEME;THEME;...) to the sorted money groups, or [] when the story is not money news."""
    g = {MONEY[t] for t in themes.split(';') if t in MONEY}
    return sorted(g) if len(g) >= 2 and g & MONEY_CORE else []


def pol_group(theme):
    return POLITICS.get(theme) or ('party' if theme.startswith(POL_PARTY) else None)


def politics_groups(themes, marks):
    """V1Themes (THEME;THEME;...) and V2Themes (THEME,offset;THEME,offset;...) to the sorted politics groups, or []
    when the story is not politics news. The four rules are written out above POLITICS."""
    g = {pol_group(t) for t in themes.split(';')} - {None}
    if len(g & POL_CORE) < 2 or len(g) < 3:
        return []
    total = core = 0
    early = False
    for item in marks.split(';'):
        theme, _, offset = item.rpartition(',')
        if not theme or not offset.isdigit():
            continue
        total += 1
        if pol_group(theme) in POL_CORE:
            core += 1
            early = early or int(offset) < POL_EARLY
    return sorted(g) if early and core >= POL_SHARE * total else []


def title_key(t):
    """One headline, one key: lower case, the letters and digits of every script, the first 70 characters."""
    return re.sub(r'[\W_]+', ' ', t.lower()).strip()[:70] or t[:70]


def unmerge_once(out_dir, state):
    """Until 2026-11-11 the headline key kept Latin letters and digits only, so headlines in other scripts were
    merged with each other (every Arabic headline in a tile could become one "story" with a hundred outlets).
    Rows merged that way go back to their own outlet, once; state.json remembers it was done."""
    if state.get('unmerged'):
        return
    fixed = 0
    for name in os.listdir(out_dir):
        if not name.endswith('.json') or name in ('state.json', 'index.json', 'top.json', 'launches.json', 'outer-index.json', 'outer-index-history.json'):
            continue
        path = os.path.join(out_dir, name)
        try:
            with open(path, encoding='utf-8') as f:
                d = json.load(f)
            changed = 0
            for s in d.get('s', []):
                latin = re.sub(r'[^a-z0-9]+', ' ', s['t'].lower()).strip()
                if 'ds' in s and len(latin) * 2 < len(title_key(s['t'])):
                    for k in ('n', 'ds', 'us', 'dc', 'dk', 'do', 'nl', 'px'):
                        s.pop(k, None)
                    changed += 1
            if changed:
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
                fixed += changed
        except Exception as e:  # noqa: BLE001
            print('unmerge skipped', name, e)
    state['unmerged'] = True
    print('rows unmerged (old headline key):', fixed)


def regions_once(out_dir, state):
    """Rows kept before 2026-12-21 were placed before the region rule (region_namesake): a story about the Peruvian
    region La Libertad stood on a town of that name beside Lima. Once, a kept row on such a town is dropped (it holds
    no other place to move to; the newest of them would have aged out within a day); state.json remembers it."""
    if state.get('regions_judged'):
        return
    dropped = 0
    for name in os.listdir(out_dir):
        if not name.endswith('.json') or name in NOT_TILES:
            continue
        path = os.path.join(out_dir, name)
        try:
            with open(path, encoding='utf-8') as f:
                d = json.load(f)
            kept = []
            for s in d.get('s', []):
                if s.get('ct') in ('3', '4'):
                    iso = FIPS_ISO.get(s.get('cc'), s.get('cc'))
                    town = _fold((s.get('pl') or '').split(',')[0])
                    ours = any(_km(s['la'], s['lo'], la, lo) <= NAMESAKE_KM for _, la, lo in KNOWN_CITIES.get((town, iso), ()))
                    if not ours and region_namesake(s.get('pl'), iso, s['la'], s['lo']):
                        continue
                kept.append(s)
            if len(kept) != len(d.get('s', [])):
                dropped += len(d.get('s', [])) - len(kept)
                d['s'] = kept
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
        except Exception as e:  # noqa: BLE001
            print('regions skipped', name, e)
    state['regions_judged'] = True
    print('kept rows on a region read as a town, dropped once:', dropped)


def outlet_country(domain):
    """GDELT's country code for a news site, '' when it is not on the list. A subdomain takes its parent's."""
    global _outlets
    if _outlets is None:
        _outlets = {}
        try:
            with open(OUTLET_FILE, encoding='utf-8') as f:
                for line in f:
                    p = line.rstrip('\n').split('\t')
                    if len(p) == 2 and not line.startswith('#'):
                        _outlets[p[0]] = p[1]
        except OSError as e:
            print('no outlet list, so no outlet countries:', e)
    d = (domain or '').strip().lower()
    if d.startswith('www.'):
        d = d[4:]
    parts = d.split('.')
    for i in range(0, max(1, len(parts) - 1)):
        name = '.'.join(parts[i:])
        if name in SHARED_HOSTS:
            return ''
        if name in _outlets:
            return _outlets[name]
    return ''


def outlet_kind(domain):
    """(kind, owner) for a news site from Wikidata, by kinds.py; ('', '') when not known. The site itself only."""
    global _kinds
    if _kinds is None:
        _kinds = {}
        if KINDS_FILE:
            try:
                with open(KINDS_FILE, encoding='utf-8') as f:
                    for line in f:
                        p = line.rstrip('\n').split('\t')
                        if len(p) == 5 and not line.startswith('#'):
                            _kinds[p[0]] = (p[1], p[2])
            except OSError as e:
                print('no outlet kinds yet:', e)
    d = (domain or '').strip().lower()
    return _kinds.get(d[4:] if d.startswith('www.') else d, ('', ''))


def link_path(u):
    """The part of a link that sites running one article share (the app's linkPath): the path without trailing
    slashes plus the query, in lower case; '' when it is too short to tell an article from a section page."""
    try:
        p = urlsplit(u or '')
    except ValueError:
        return ''
    x = (p.path.rstrip('/') + ('?' + p.query if p.query else '')).lower()
    return x if len(x) > 8 else ''


def link_key(url, domain):
    """A short key for one separate link: its path, or the site itself when the path cannot tell."""
    return format(zlib.crc32((link_path(url) or 'site:' + (domain or '').lower()).encode('utf-8')), 'x')


def separate(s):
    """How many separate links ran a story: the listed outlets' keys and those beyond the list (px). 1 for a story
    one outlet carried."""
    names = s.get('ds') or [s.get('d', '')]
    urls = s.get('us') or [s.get('u', '')]
    keys = {link_key(urls[i] if i < len(urls) else '', d) for i, d in enumerate(names)}
    return len(keys | set(s.get('px') or []))


def most_carried(s):
    """The order of every "most carried" list: separate links, then outlets, then the newest."""
    return (separate(s), s.get('n', 1), s['ts'])


def carry(first, s):
    """The same headline from another outlet: the first row lists it. n counts outlets, not copies. Past the list,
    only whether the outlet's link is a new one is kept (px), so separate links see every outlet."""
    names = first.setdefault('ds', [first['d']])
    urls = first.setdefault('us', [first['u']])
    urls += [''] * (len(names) - len(urls))  # a row from before links were kept: those outlets have no link
    if s.get('co') and set(s['co']) - set(first.get('co') or []):
        first['co'] = sorted(set(first.get('co') or []) | set(s['co']))[:3]  # a copy read after the list was: the companies stay
    if s['d'] in names:
        return
    first['n'] = first.get('n', 1) + 1
    if len(names) < OUTLETS:
        names.append(s['d'])
        urls.append(s['u'])
        return
    key = link_key(s['u'], s['d'])
    px = first.get('px') or []
    if key not in px and len(px) < PX_MAX and key not in {link_key(u, d) for u, d in zip(urls, names)}:
        first['px'] = px + [key]


def finish(rows):
    """Before a file is written: each outlet's country (dc, left off when none is known), links in step with names,
    and on a row several outlets carried each one's kind and owner (dk, do, each left off when none is known)."""
    for s in rows:
        if s.get('t'):
            s['t'] = unmojibake(s['t'])
        if s.get('pl'):
            s['pl'] = unmojibake(s['pl'])
        names = s.get('ds') or [s['d']]
        if 'ds' in s:
            urls = s.get('us') or [s['u']]
            s['us'] = (urls + [''] * len(names))[:len(names)]
            known = [outlet_kind(d) for d in names]
            for key, i in (('dk', 0), ('do', 1)):
                vals = [k[i] for k in known]
                if any(vals):
                    s[key] = vals
                else:
                    s.pop(key, None)
            s['nl'] = separate(s)
            if not s.get('px'):
                s.pop('px', None)
        else:
            for key in ('dk', 'do', 'nl', 'px'):
                s.pop(key, None)
        codes = [outlet_country(d) for d in names]
        if any(codes):
            s['dc'] = codes
        else:
            s.pop('dc', None)
    return rows


def fetch(url, tries=3):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'OuterView news job (https://outerview.pages.dev)'})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if n == tries - 1:
                raise
            time.sleep(5)


def gkg_url(list_url):
    text = fetch(list_url).decode('utf-8', 'replace')
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2].endswith('.gkg.csv.zip'):
            return parts[2].replace('http://', 'https://')
    return None


def slots(url, back=8):
    """Files are announced before they are uploaded, and the translated ones lag an hour or more. So every run
    looks at the last `back` 15-minute slots and takes the ones it has not processed yet."""
    m = re.search(r'/(\d{14})\.', url)
    if not m:
        return [(url, url)]
    stamp = datetime.strptime(m.group(1), '%Y%m%d%H%M%S')
    out = []
    for n in range(back):
        t = (stamp - timedelta(minutes=15 * n)).strftime('%Y%m%d%H%M%S')
        out.append((t, url.replace(m.group(1), t)))
    return out


def load_state(out_dir):
    path = os.path.join(out_dir, 'state.json')
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {'done': []}


def save_state(out_dir, state):
    state['done'] = state['done'][-400:]
    with open(os.path.join(out_dir, 'state.json'), 'w', encoding='utf-8') as f:
        json.dump(state, f)


# UTF-8 read as Windows-1252 somewhere before us ("PensiÃ³n", "Nigeriaâ€™s", "Los Ãngeles"): the bytes each mark
# stands for, so the line can be read again as UTF-8. Bytes 0x80-0x9F are the Windows letters; the rest are themselves.
_WIN = {}
for _b in range(0x80, 0xA0):
    try:
        _WIN[bytes([_b]).decode('cp1252')] = _b
    except UnicodeDecodeError:
        pass
_MOJI = re.compile('[\u00c2-\u00f4][\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013\u2014\u2018-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122]')
# A misread picture sign (four bytes, F0 9F ..) whose third byte, a curly quote mark in Windows-1252, the source then
# flattened to a plain one: "\u00f0\u0178\"\u00b8" was \ud83d\udcf8 or \ud83d\udd38, and the plain mark cannot say which.
_SIGN = re.compile('\u00f0\u0178["\'](?:[\u00a0-\u00bf]|[' + ''.join(re.escape(c) for c in _WIN) + '])')


def unmojibake(s):
    """A line whose UTF-8 was read as Windows-1252, read again: only where every character is one byte of that misreading,
    the bytes are clean UTF-8, and the result has fewer such marks. Anything else (Portuguese "OPERAÇÃO", a line in two
    scripts) stays exactly as it was: no letter is guessed (docs/CUT.md, E4)."""
    if not s:
        return s
    # A misread dash whose curly quote mark the source then flattened to a plain one ("â€\"" was "—" or "–"; read as
    # "—"), and a misread no-break space flattened to a space ("Â "): put the mark back, then read the whole line as
    # before. "â€" is never a word, so the dash is restored only after it; the space only in a line with such a dash.
    w = s.replace('\u00e2\u20ac"', '\u00e2\u20ac\u201d')
    if w != s:
        w = w.replace('\u00c2 ', '\u00c2\u00a0')
    # Such a sign is dropped, never guessed, and the line around it read as before (seen 2026-12-17: "Entreg\u00c3\u00b3 UACH
    # plazas de internado m\u00c3\u00a9dico para 2027 \u00f0\u0178\"\u00b8" stayed broken whole).
    d = _SIGN.sub('', w)
    if d != w:
        w = d
        if not _MOJI.search(w):
            return w.strip()
    if not _MOJI.search(w):
        return s
    out = bytearray()
    for ch in w:
        o = ord(ch)
        if o < 256:
            out.append(o)
        elif ch in _WIN:
            out.append(_WIN[ch])
        else:
            return s
    try:
        fixed = out.decode('utf-8')
    except UnicodeDecodeError as e:
        # A line the source cut inside a letter ("… a la oposiciÃ"): the whole line but that half letter.
        if e.reason != 'unexpected end of data':
            return s
        try:
            fixed = out[:e.start].decode('utf-8')
        except UnicodeDecodeError:
            return s
    return fixed if len(_MOJI.findall(fixed)) < len(_MOJI.findall(w)) else s


def tidy(s):
    s = unmojibake(html.unescape(s))
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'\s+([,.;:!?)\]])', r'\1', s)
    return s


def _fold(s):
    """Lower case without accents, for matching place names."""
    return ''.join(ch for ch in unicodedata.normalize('NFD', (s or '').lower()) if unicodedata.category(ch) != 'Mn')


POPULATION = {}  # (English name, lat, lng) -> people
LOCAL_NAMES = {}  # (English name, lat, lng) of one of our cities -> its name by language, where it is another one


def _known_cities():
    """The names of our 3,872 cities by ISO country (cities.json); GDELT's FIPS codes map to ISO through fips.json
    (made from the app's countryCodes.ts, itself from GeoNames countryInfo.txt, CC BY 4.0)."""
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(here, 'cities.json'), encoding='utf-8') as f:
            cities = json.load(f)['cities']
        with open(os.path.join(here, 'fips.json'), encoding='utf-8') as f:
            fips = json.load(f)
    except Exception:  # noqa: BLE001
        return {}, {}, {}
    try:
        with open(os.path.join(here, 'city-names.json'), encoding='utf-8') as f:
            local = json.load(f)['names']
    except Exception:  # noqa: BLE001
        local = {}
    by_name, by_iso = {}, {}
    for c in cities:
        by_name.setdefault((_fold(c[1]), c[2]), []).append((c[1], c[3], c[4]))
        POPULATION[(c[1], c[3], c[4])] = c[5] or 0
        if c[0] in local:
            LOCAL_NAMES[(c[1], c[3], c[4])] = local[c[0]]
        by_iso.setdefault(c[2], []).append((_fold(c[1]), c[1], c[3], c[4]))
    return by_name, by_iso, fips


KNOWN_CITIES, CITIES_BY_ISO, FIPS_ISO = _known_cities()
ISO_FIPS = {v: k for k, v in FIPS_ISO.items()}

_REGION_HEAD = re.compile(r'^(estado d[eoa]|departamento d[e]l?|region d[e]l?|regiao autonoma d[ao]|provincia d[e]l?|province of|state of|muhafazat|perifereia|county|opstina|obcina)\s+')
_REGION_TAIL = re.compile(r'\s+(department|region|province|state|governorate|oblast|prefecture|county|district|f\.d\.|territory|division|municipality|voivodeship|kray|krai|republic)$')


def _bare(s):
    """A region's name without its kind ("Huanuco Department", "Estado De Pernambuco"): folded, for matching."""
    n = _fold(s).strip()
    n = _REGION_HEAD.sub('', n)
    return _REGION_TAIL.sub('', n).strip()


def _alike(a, b):
    """The same name, or the same first six letters: GDELT drops bytes after a letter it misreads ("MaranhãBr")."""
    return a == b or (len(a) >= 6 and len(b) >= 6 and a[:6] == b[:6])


def _regions():
    """Every country's first-level regions by ISO code: {code: ({folded names}, [[lat, lng] of its towns])}
    (regions.json, from GeoNames: its towns of 15,000 people or more, one a quarter of a degree apart at most)."""
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(here, 'regions.json'), encoding='utf-8') as f:
            raw = json.load(f)['regions']
    except Exception:  # noqa: BLE001
        return {}
    return {iso: {code: ({_bare(n) for n in r['n']}, r['p']) for code, r in codes.items()} for iso, codes in raw.items()}


REGIONS = _regions()
REGION_CODES = {iso: {} for iso in REGIONS}  # iso -> folded name -> its codes, so a town is looked up, not scanned for
for _iso, _codes in REGIONS.items():
    for _code, (_names, _) in _codes.items():
        for _n in _names:
            REGION_CODES[_iso].setdefault(_n, []).append(_code)
REGION_NEAR_KM = 50  # a town this near one of a region's towns of 15,000 may be in it: not judged


def _us_towns():
    """us-towns.json (regions.py towns, GeoNames): {folded name: {state: (lat, lng, people)}}, the names two US states
    or more share among their towns of 15,000 people ("pasadena": CA, MD, TX)."""
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(here, 'us-towns.json'), encoding='utf-8') as f:
            raw = json.load(f)['towns']
    except Exception:  # noqa: BLE001
        return {}
    return {_fold(n): {st: tuple(v) for st, v in states.items()} for n, states in raw.items()}


US_TOWNS = _us_towns()
US_STATES = {n: code for code, (names, _) in REGIONS.get('US', {}).items() for n in names}  # folded name -> its code
STATE_PEOPLE = 4  # a namesake counts with a quarter of the town's people at least: "Cleveland" is Ohio's, whoever plays there
STATE_TEXT = 2  # with no word from the headline: the other state is named this many times, this many times as often, and the town as many
TOWN_KM = 30  # GDELT's point this near the town we know by that name in that state is that town
# "Washington" is the capital and the government more often than the state: a headline does not say the state by it.
_STATE_RE = re.compile(r'(?<!\w)(' + '|'.join(re.escape(n) for n in sorted(US_STATES, key=len, reverse=True) if n != 'washington') + r')(?!\w)') if US_STATES else None
# A paper or a team with a state in its name says nothing of where: the New York Times, the Tennessee Titans.
_NOT_THE_STATE = re.compile(r'^ (?:times|post|magazine|daily news|stock exchange|fed|giants|jets|knicks|yankees|mets|rangers|islanders|liberty|red bulls|titans|vikings|twins|timberwolves|wild|lynx|cardinals|diamondbacks|rockies|avalanche|rapids|pacers|fever|jazz|mammoth|panthers|devils)(?!\w)')


# "Utah man missing", "Massachusetts driver hurt": where someone is from, not where it happened.
_FROM_THERE = re.compile(r"^ (?:man|woman|men|women|couple|family|teen|teens|teenager|boy|girl|mom|mother|father|dad|native|natives|resident|residents|driver|trucker|pilot|hiker|skier|climber|tourist|tourists|visitor|student|students|troopers?|volunteers?|group|company|firm|team|fans?)(?!\w)")


def headline_state(title, town=''):
    """The one US state a headline says the story is in (its code: 'CA'), or None when it names none, or two. `town` is
    left out first: "Kansas City" does not say Kansas. What follows a bar or a dash is most often the paper's own name.
    A paper, a team ("Tennessee Titans") and a person from a state ("Utah man") say nothing of where."""
    if not _STATE_RE:
        return None
    head = _fold(re.split(r'\s[|｜–—-]\s|｜|:: ', title)[0])
    if town:
        head = re.sub(r'(?<!\w)' + re.escape(town) + r'(?!\w)', ' ', head)
    said = {US_STATES[m.group(1)] for m in _STATE_RE.finditer(head) if not _NOT_THE_STATE.match(head[m.end():]) and not _FROM_THERE.match(head[m.end():])}
    return said.pop() if len(said) == 1 else None


def _state_name(code):
    names = sorted(n for n, c in US_STATES.items() if c == code)
    return ' '.join(w if w == 'of' else w.capitalize() for w in names[0].split()) if names else code


def _town_of_its_name(g):
    """Is GDELT's US town a town of 15,000 that shares its name with one in another state (us-towns.json)? Then GDELT
    read a real town, not a hamlet for a city of ours: Pasadena in California is not our Pasadena, in Texas, misread."""
    rec = g['rec']
    if g.get('moved'):
        return True
    if rec['cc'] != 'US' or rec['type'] != '3' or len(g.get('adm', '')) != 4:
        return False
    at = US_TOWNS.get(_fold(rec['name'].split(',')[0]), {}).get(g['adm'][2:])
    return bool(at) and _km(rec['lat'], rec['lng'], at[0], at[1]) <= TOWN_KM


def restate(order, title):
    """A US town goes to the state the story says (since 2026-12-31; world-view docs/TRUE-PLACE.md, "A town is in the
    state the story says"). GDELT reads a name two states share as one of them by its own rules: the Rose Parade, "in
    Pasadena", stood on Pasadena in Texas in 60 papers, the day's most carried story, because the text named Texas
    once. A town moves to its namesake of 15,000 people in another state, at that town's own place, when
    (1) the headline names that state and no other, and the text names it and its places more often than the rest of
    the state GDELT chose (the town's own mentions left out); or (2) with no word from the headline, the text names the
    town twice at least, the other state twice at least and twice as often, and the headline does not name GDELT's.
    (Three times was the first cut: a third of the Rose Parade's copies, with California twice and Texas once, stayed
    in Texas the hour it went live. Twice, read on the same forty files: 13 more headlines, all right; a fourteenth,
    a Gainesville named once, went to Georgia's on the text alone, hence "the town twice".)
    Never: the capital (a Washington is in Utah too), a namesake with less than a quarter of the town's people (the
    Titans play Cleveland in Ohio, not in Tennessee), a town with no namesake of 15,000, a hamlet whose state the text
    names besides (a Utah man's car "near Centerville", Idaho, in an Idaho paper). `order` is changed in place."""
    if not US_TOWNS:
        return
    w = {}  # state -> mentions of it and of the places in it
    for g in order:
        if g['rec']['cc'] == 'US' and g['rec']['type'] in ('2', '3') and len(g['adm']) == 4:
            w[g['adm'][2:]] = w.get(g['adm'][2:], 0) + g['n']
    for g in order:
        rec = g['rec']
        if rec['cc'] != 'US' or rec['type'] != '3' or len(g['adm']) != 4:
            continue
        a = g['adm'][2:]
        town = _fold(rec['name'].split(',')[0])
        same = US_TOWNS.get(town)
        if not same or town == 'washington':
            continue
        at = same.get(a)
        people = at[2] if at and _km(rec['lat'], rec['lng'], at[0], at[1]) <= TOWN_KM else 0
        fair = {st: v for st, v in same.items() if st != a and v[2] * STATE_PEOPLE >= people}
        if not fair:
            continue
        # What else the text names in GDELT's state. The town under another name ("City Of Pasadena, Texas") is the same
        # reading, not a second witness: a third of one story's copies stayed in Texas on it (2026-12-31, 16:30 UTC).
        named = re.compile(r'(?<!\w)' + re.escape(town) + r'(?!\w)')
        own = sum(o['n'] for o in order if o is not g and o['rec']['cc'] == 'US' and o['rec']['type'] in ('2', '3') and o['adm'] == g['adm']
                  and not (o['rec']['type'] == '3' and named.search(_fold(o['rec']['name'].split(',')[0]))))
        if not people and own:
            continue  # GDELT chose a hamlet over a town of that name and the text names its state besides: it had a reason
        b = headline_state(title, town)
        if b == a:
            continue
        if not (b in fair and w.get(b, 0) > own):
            b = max(fair, key=lambda st: w.get(st, 0))
            if not STATE_TEXT or g['n'] < STATE_TEXT or w.get(b, 0) < STATE_TEXT or w.get(b, 0) < STATE_TEXT * max(own, 1):
                continue  # a town named once in passing is not placed again by the text alone
        g['rec'] = dict(rec, name=rec['name'].split(',')[0] + ', ' + _state_name(b) + ', United States', lat=fair[b][0], lng=fair[b][1])
        g['adm'], g['moved'] = 'US' + b, True


def region_namesake(name, iso, lat, lng):
    """Is GDELT's town ("La Libertad, Lima, Peru") a region's name read as a town in another region? GDELT knows
    small places named after regions and reads the region's name as one of them: 15 stories about the Peruvian region
    La Libertad stood on a town of that name beside Lima, 61 about Guangdong on a town in Jilin (2026-12-21, world-view
    docs/TRUE-PLACE.md). True when the town's name is a region of its country, GDELT puts the town in another region
    of that country, and the town is farther than REGION_NEAR_KM from every town of the region it is named after.
    Not judged: a town in its own region's name ("Pernambuco, Estado De Pernambuco"), a region spelled two ways
    ("Aqaba, Al Aqabah"), a town whose region we cannot read ("Homa Bay, Nyanza"), a region with no town of 15,000,
    and a region drawn after GDELT's map was made ("Ladakh, Jammu And Kashmir": the town is in Ladakh)."""
    parts = [p.strip() for p in (name or '').split(',')]
    regions = REGIONS.get(iso)
    if len(parts) < 3 or not regions:
        return False
    called, own = _bare(parts[0]), _bare(parts[1])
    if not called or not own:
        return False
    named = REGION_CODES.get(iso, {}).get(called, [])
    if not named or any(_alike(own, n) for c in named for n in regions[c][0]):
        return False
    if not any(_alike(own, n) for c, (names, _) in regions.items() if c not in named for n in names):
        return False
    towns = [pt for c in named for pt in regions[c][1]]
    return bool(towns) and all(_km(lat, lng, la, lo) > REGION_NEAR_KM for la, lo in towns)
PIN_KEEP = 5  # a city is the pin from this score
SAID_KM = 60  # a pin this near the city the headline names is that story's place, a suburb maybe
NAMESAKE_KM = 100  # a place with one of our cities' names farther than this from it is a namesake, not that city


def _km(lat1, lng1, lat2, lng2):
    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


_CITY_TAIL = {'zho': '市縣县區区', 'jpn': '市区町村', 'kor': '시군구'}
_VOWEL_TAIL = 'аеиоуыэюяйь'
_NAME_RE = {}


def _name_re(lang, name):
    """A city's name as a headline in this language writes it. Chinese, Japanese and Korean run words together: the name
    without its "city" ending, two signs at least. Elsewhere it is a word of its own, so "clima" does not name Lima, nor
    "seguridad" Segú; Russian may bend its end (Москва, "в Москве", "под Омском"); Arabic may carry "in", "to", "and"."""
    key = (lang, name)
    if key not in _NAME_RE:
        if lang in _CITY_TAIL:
            n = name[:-1] if len(name) > 2 and name[-1] in _CITY_TAIL[lang] else name
            _NAME_RE[key] = re.compile(re.escape(n)) if len(n) >= 2 else None
        elif len(name) < 3:
            _NAME_RE[key] = None
        elif lang == 'rus':
            n = name[:-1] if len(name) >= 5 and name[-1] in _VOWEL_TAIL else name
            _NAME_RE[key] = re.compile(r'(?<!\w)' + re.escape(n) + r'\w{0,3}(?!\w)')
        elif lang == 'ara':
            _NAME_RE[key] = re.compile(r'(?<!\w)[وبلف]?' + re.escape(name) + r'(?!\w)')
        elif lang == 'hin':
            _NAME_RE[key] = re.compile(r'(?<![\u0900-\u097f])' + re.escape(name) + r'(?![\u0900-\u097f])')
        else:
            _NAME_RE[key] = re.compile(r'(?<!\w)' + re.escape(name) + r'(?!\w)')
    return _NAME_RE[key]


def names_it(title, lang, name):
    """Does the headline use this name of a city, in the headline's own language?"""
    r = _name_re(lang, name) if name else None
    return bool(r and r.search(title))


# The headline says where (since 2026-12-25): "in" before the city, in the headline's language, or the city opening it.
_IN = {
    'eng': r'\b[Ii]n $',
    'spa': r'\b[Ee]n $', 'por': r'\b[Ee]m $', 'ita': r'(?:^|[ :,«"])(?:[Aa]d?|[Ii]n) $', 'fra': r'(?:^|[ :,«"])[ÀàA] $',
    'deu': r'\b(?:[Ii]n|[Bb]ei|[Aa]us) $', 'rus': r'(?:^|[ :,«"])(?:[Вв]о?|[Пп]од|[Ии]з) $', 'ara': r'(?:^| )في $',
    'zho': r'(?:^|[：:｜|】\]在])$', 'jpn': r'(?:^|[：:｜|】\]」])$', 'kor': r'(?:^|[：:｜|】\] ])$', 'hin': r'(?:^|[ :,|])$',
}
_AFTER = {'hin': r'^ (?:में|के|की|का|से|जिले|पुलिस)\b', 'jpn': r'^(?:市|で|の|駅)', 'kor': r'^(?:시|에서|서)', 'zho': r'^(?![省部队隊])'}
_OPENS = re.compile(r'^\s*(?:[,:.–—]|- )')
# A word of the language, or a club or a surname, more often than the city.
_MANY = re.compile(r'^(?:San|Santa|Santo|São|Santo) \w+$')  # a saint's name is a hundred towns'; the great ones stay
_COMMON = {'Buenavista', 'Buena Vista', 'Victoria', 'Soledad', 'La Unión', 'Independencia', 'Libertad', 'La Libertad', 'Esperanza', 'Colón', 'Palmira', 'Centro', 'La Florida', 'Florida', 'Las Flores', 'Guadalupe', 'Trinidad', 'Concepción', 'Mercedes', 'Independence', 'Reading', 'Mobile', 'Orange', 'Concord', 'Hollywood', 'Nice', 'Tours', 'Union City', 'Surprise', 'Progreso', 'Reforma', 'Benito Juárez', 'Santiago', 'Colombo'}
_NOT_A_CITY = {('por', 'Natal'), ('por', 'Belém'), ('por', 'Santos'), ('por', 'Vitória'), ('hin', 'गया'), ('hin', 'गुना'), ('hin', 'बारी'), ('jpn', '福島市'), ('jpn', '松本市'), ('zho', '中央區'), ('zho', '丰田市')}
_BY_LANG = {}
_WHICH = {}  # language -> {(name, English name)} of our US cities whose name another state's town shares
_LATIN = ('spa', 'por', 'ita', 'fra', 'deu', 'eng')


def _cities_in(lang, iso):
    """Our cities of a country with their name in a language: [(name, (English name, lat, lng))], the longest first."""
    key = (lang, iso)
    if key not in _BY_LANG:
        out = []
        twice = {}
        for _, en, _, _ in CITIES_BY_ISO.get(iso, ()):  # noqa: E501
            twice[en] = twice.get(en, 0) + 1
        for _, en, la, lo in CITIES_BY_ISO.get(iso, ()):
            n = LOCAL_NAMES.get((en, la, lo), {}).get(lang) or (en if lang in _LATIN else '')
            common = n in _COMMON or _MANY.match(n)
            # Two Springfields: the name alone does not say which. Nor does "Pasadena": California's has nine tenths of
            # the people of ours, in Texas (us-towns.json). The text's states may say (_WHICH, headline_city).
            shared = iso == 'US' and any(v[2] * STATE_PEOPLE >= POPULATION.get((en, la, lo), 0) and _km(la, lo, v[0], v[1]) > NAMESAKE_KM for v in US_TOWNS.get(_fold(en), {}).values())
            if twice[en] > 1 or shared:
                if iso == 'US' and n and not common and _fold(en) in US_TOWNS and (lang, n) not in _NOT_A_CITY:
                    _WHICH.setdefault(lang, set()).add((n, en))
                continue
            if common and POPULATION.get((en, la, lo), 0) < 1_500_000:
                continue
            if n and (lang, n) not in _NOT_A_CITY:
                out.append((n, (en, la, lo)))
        _BY_LANG[key] = sorted(out, key=lambda x: -len(x[0]))
    return _BY_LANG[key]


def headline_city(title, lang, home, states=None):
    """The one city of the paper's own country that its headline says the story is in, or None. Strict on purpose: a town
    with no story is honest, a story in the wrong town is not. A name two US states share among their towns of 15,000
    ("in Rochester": New York's, ours, or Minnesota's) is a city only when the text names one of those states and no
    other (`states`: mentions by state code); then it is that state's town (since 2026-12-31)."""
    if lang not in _IN or not home:
        return None
    iso = FIPS_ISO.get(home, home)
    text = re.split(r'\s[|｜–—-]\s|｜|:: ', title)[0]  # what follows is most often the paper's own name
    names = _cities_in(lang, iso)
    if iso == 'US' and states and _WHICH.get(lang):
        names = sorted(names + list(_WHICH[lang]), key=lambda x: -len(x[0]))
    for name, city in names:
        r = _name_re(lang, name)
        m = r.search(text) if r else None
        if not m:
            continue
        before, after = text[:m.start()], text[m.end():]
        if lang in _AFTER and not re.search(_AFTER[lang], after):
            continue
        said = re.search(_IN[lang], before) or (lang == 'ara' and m.group(0)[0] == 'ب' and not name.startswith('ب'))
        opens = not before.strip() and (_OPENS.match(after) or lang in ('zho', 'jpn', 'kor', 'hin'))
        if not said and not opens:
            continue
        # "en San Luis Potosí" is not San Luis: a word that goes on with a capital is a longer name.
        if lang in _LATIN and re.match(r'^[ -][A-ZÀ-Þ]', after):
            continue
        # "в Красноярском крае" is the region, "на Московском шоссе" a street: an adjective, not the city.
        if lang == 'rus' and re.match(r'^\s+(?:кра|обл|район|округ|республик|шоссе|улиц|проспект|море|водохранилищ|направлени)', after):
            continue
        if isinstance(city, str):  # a name two states share: the text says which, or nobody does
            at = [(st, v) for st, v in US_TOWNS.get(_fold(city), {}).items() if states.get(st)]
            if len(at) != 1:
                continue
            return (city + ', ' + _state_name(at[0][0]) + ', United States', at[0][1][0], at[0][1][1], iso)
        return city + (iso,)
    return None


def best_location(field, title='', home='', lang=''):
    """V2Locations: Type#Name#CC#ADM1#ADM2#Lat#Lng#FeatureID#Offset;... (every mention). A city (type 3 or 4) is the
    pin when the evidence for it scores PIN_KEEP: the headline names it (4), it is one of our 3,872 cities (3), each
    mention (2, up to three), mentioned early (2 in the first 300 characters, 1 in the first 1,000). GDELT resolves an
    ambiguous name by its own rules ("Três Lagoas" to a hamlet in Pará, "Kanagawa" to a village in Fukushima), and
    until 2026-11-23 the first city named was the pin, so Castanhal's Board carried São Bernardo do Campo (world-view
    docs/CORE-PASS.md). A weak city falls back to the country named most (type 1), else a state (2, 5), else the first
    location of any kind. A city pin carries pm (its mentions) and ph (1 when the headline names it).
    Since 2026-11-24 "one of our cities" means within NAMESAKE_KM of it: GDELT's namesake of one of ours (a "Santarém"
    on the coast, "Sao Bernardo" in Pará for São Bernardo do Campo) earns nothing and is not "named" when the headline
    names a longer place it is part of; when ours is the only city of that name in its country and no city the text
    lists is near it, ours is the pin, at its own coordinates.
    Since 2026-12-09 a city abroad needs a second witness (world-view docs/TRUE-USE.md): `home` is the country the
    outlet is based in (FIPS, '' when not known). GDELT reads a name it knows as the most famous place of that name,
    so a town's own paper put "Lisbon Church to Offer Blue Christmas Service" (Lisbon, New York) on Lisbon in
    Portugal, Melbourne in Florida on Melbourne in Australia, Athens in Georgia on Athens in Greece, and 20 stories
    about Alexandria Ocasio-Cortez on Alexandria in Egypt. A city in another country than the outlet's is the pin
    only when the text also names that country, or another place in it. Without that the city is left out, and the
    story sits on what else the text names; when it names nothing else it has no place and is not kept.
    Since 2026-12-25 the headline is read in its own language (`lang`; city-names.json, `names_it`), and when it says "in
    Naples" of a city of the paper's own country (`headline_city`) that is the place, whatever GDELT read: "Parma, donna
    ferita..." stood in Pakistan, "cortes en Cali" in Jordan, "Napoli, neonata muore" nowhere. Two hours of files, 13,700
    headlines: 180 moved to the right city, 62 of them had no place; 70 of 70 read by hand were right or fair.
    Since 2026-12-31 a US town is in the state the story says (`restate`, us-towns.json): the Rose Parade stood on
    Pasadena, Texas, one of ours, in 60 papers. And our city of a name no longer takes a story from a real town of that
    name in another state, by the headline naming it or by "in Rochester" (`_town_of_its_name`, `headline_city`). Forty
    quarter-hour files, 42,243 headlines: 123 stories under 56 headlines changed place; read by hand, 52 went to the
    right town, one from a wrong town to none, none to a wrong one, and two lost a right place that only the paper's own
    town could have told ("in Jackson" on the country, "in Rochester's 19th Ward" on nothing)."""
    groups = {}
    order = []
    for loc in field.split(';'):
        p = loc.split('#')
        if len(p) < 7:
            continue
        try:
            lat, lng = float(p[5]), float(p[6])
        except ValueError:
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            continue
        try:
            off = int(p[8]) if len(p) > 8 and p[8] else 10**6
        except ValueError:
            off = 10**6
        key = (p[7] if len(p) > 7 and p[7] else p[1], p[2])
        g = groups.get(key)
        if g is None:
            g = groups[key] = {'rec': {'name': p[1], 'cc': p[2], 'lat': round(lat, 3), 'lng': round(lng, 3), 'type': p[0]}, 'n': 0, 'off': off, 'adm': p[3]}
            order.append(g)
        g['n'] += 1
        g['off'] = min(g['off'], off)
    restate(order, title)
    states = {}  # US state -> mentions of it and of the places in it, after the towns are in their states
    for g in order:
        if g['rec']['cc'] == 'US' and g['rec']['type'] in ('2', '3') and len(g['adm']) == 4:
            states[g['adm'][2:]] = states.get(g['adm'][2:], 0) + g['n']
    said = headline_city(title, lang, home, states)
    here = {'name': said[0], 'cc': ISO_FIPS.get(said[3], said[3]), 'lat': said[1], 'lng': said[2], 'type': '4', 'pm': 1, 'ph': 1} if said else None
    if not order:
        return here

    def witnessed(cc, own):
        """Does the text name the country `cc` itself, or a place in it other than the names in `own`?"""
        if not home or not cc or cc == home:
            return True
        for o in order:
            if o['rec']['cc'] != cc:
                continue
            if o['rec']['type'] == '1':
                return True
            n = _fold(o['rec']['name'].split(',')[0])
            if n and not any(n in w or w in n for w in own):
                return True
        return False

    alone = []  # cities abroad with no second witness, and regions read as towns: never the pin, never what a weak story falls back on
    t = _fold(title)
    # Our cities the headline names, in the countries the text names.
    isos = {FIPS_ISO.get(g['rec']['cc'], g['rec']['cc']) for g in order if g['rec']['cc']}
    ours_named = {}  # folded name -> [(name as written, lat, lng, iso)]
    for iso in isos:
        for n, name, la, lo in CITIES_BY_ISO.get(iso, ()):
            if len(n) >= 4 and n in t:
                ours_named.setdefault(n, []).append((name, la, lo, iso))
        for local, (en, la, lo) in _cities_in(lang, iso) if lang in _IN else ():
            if (en, la, lo, iso) not in ours_named.get(_fold(en), ()) and names_it(title, lang, local):
                ours_named.setdefault(_fold(en), []).append((en, la, lo, iso))
    cities = [g for g in order if g['rec']['type'] in ('3', '4')]
    best, best_score = None, -1
    by_sound = []  # small towns read out of a Chinese or Japanese sound: they give no pin, and say the story is not elsewhere

    def consider(g, named, ours):
        nonlocal best, best_score
        score = (4 if named else 0) + (3 if ours else 0) + min(g['n'], 3) * 2 + (2 if g['off'] < 300 else 1 if g['off'] < 1000 else 0)
        if score > best_score:
            best, best_score = (g, named), score

    for g in cities:
        rec = g['rec']
        name = _fold(rec['name'].split(',')[0])
        iso = FIPS_ISO.get(rec['cc'], rec['cc'])
        if not witnessed(rec['cc'], [name]):
            alone.append(g)
            continue
        mine = [c for c in KNOWN_CITIES.get((name, iso), ()) if _km(rec['lat'], rec['lng'], c[1], c[2]) <= NAMESAKE_KM]
        ours = bool(mine)
        # A small town in a Chinese or Japanese story (since 2026-12-25): GDELT reads their words by sound, and JD.com, a novel's
        # hero and Beijing's Zhongguancun were villages in Guangdong. Of 42 read by hand 11 were right, of 11 Japanese hardly one.
        if not ours and lang in ('zho', 'jpn') and iso in ('CN', 'TW', 'JP') and (name, iso) not in KNOWN_CITIES:
            alone.append(g)
            by_sound.append(g)
            continue
        # A region's name read as a town in another region (since 2026-12-21): never the pin, never the fallback.
        if not ours and region_namesake(rec['name'], iso, rec['lat'], rec['lng']):
            alone.append(g)
            continue
        # The headline names a longer place this name is part of ("Sao Bernardo" in "São Bernardo do Campo"): not this one.
        longer = any(o != name and name in o for o in ours_named)
        named = len(name) >= 3 and name in t and not longer
        # The city by its name in the headline's own language and letters (since 2026-12-25): 哈尔滨, Londres, "в Москве".
        if not named and lang:
            named = any(names_it(title, lang, LOCAL_NAMES.get(c, {}).get(lang)) for c in mine)
        # A town the story's own state has just placed (restate) weighs as one of ours does: it has its second witness.
        consider(g, named, ours or bool(g.get('moved')))
    # GDELT put one of our cities' names somewhere else (a namesake, or a shorter name): our city is the pin when it is
    # the only one of that name in its country and no city the text lists is near it.
    for n, places in ours_named.items():
        if len(places) != 1:
            continue
        name, la, lo, iso = places[0]
        if any(_km(g['rec']['lat'], g['rec']['lng'], la, lo) <= NAMESAKE_KM for g in cities):
            continue
        like = [g for g in cities if FIPS_ISO.get(g['rec']['cc'], g['rec']['cc']) == iso and _fold(g['rec']['name'].split(',')[0]) in n]
        if not like:
            continue
        if any(g in alone for g in like):
            continue
        if any(_town_of_its_name(g) for g in like):
            continue  # GDELT read a real town of that name in another state: it is not ours misread
        src = max(like, key=lambda g: g['n'])
        consider({'rec': {'name': name, 'cc': ISO_FIPS.get(iso, iso), 'lat': la, 'lng': lo, 'type': '4'}, 'n': src['n'], 'off': src['off']}, True, True)
    # A town by its sound fills the text and the city that is left is named in passing: the story is not that city's either.
    if best and by_sound and not best[1] and max(g['n'] for g in by_sound) >= 3 * best[0]['n']:
        best = None
    # The headline's city is ours, GDELT's a real town of the same name in another state (us-towns.json): GDELT's stands.
    if here and best and best_score >= PIN_KEEP and _town_of_its_name(best[0]) and _fold(best[0]['rec']['name'].split(',')[0]) == _fold(said[0].split(',')[0]):
        here = None
    if best and best_score >= PIN_KEEP and not (here and _km(best[0]['rec']['lat'], best[0]['rec']['lng'], said[1], said[2]) > SAID_KM):
        g, named = best
        return dict(g['rec'], pm=min(g['n'], 9), ph=1 if named or here else 0)
    # The headline says "in Naples", in its own language, and GDELT put the story elsewhere or nowhere.
    if here:
        return here
    if alone:
        order = [g for g in order if g not in alone]
        if not order:
            return None
    count = {}
    for g in order + by_sound:
        if g['rec']['cc']:
            count[g['rec']['cc']] = count.get(g['rec']['cc'], 0) + g['n']
    main = max(count, key=count.get) if count else ''
    # With such a town only its own country and the paper's are left to say: phone adverts stood on Vietnam and Nigeria.
    if by_sound and main not in {g['rec']['cc'] for g in by_sound} | {home}:
        return None
    for want in (('1',), ('2', '5')):
        for g in order:
            if g['rec']['type'] in want and g['rec']['cc'] == main:
                return dict(g['rec'])
    if by_sound:
        return None  # its country is not named as such, and the rest of the list is not where it is
    return dict(order[0]['rec'])


def main_country(field):
    """The country a document names most often (V2Locations lists every mention). A tie goes to the one named
    first. Money news uses this, not the first city: a story about the Fed that opens in Seoul is American news."""
    count = {}
    for loc in field.split(';'):
        p = loc.split('#')
        if len(p) >= 7 and p[2]:
            count[p[2]] = count.get(p[2], 0) + 1  # dicts keep the order of first mention
    return max(count, key=count.get) if count else ''


def tile_of(lat, lng):
    return f'{int(lat // 10) * 10}_{int(lng // 10) * 10}'


def parse(zip_bytes, default_lang):
    out = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        name = z.namelist()[0]
        with z.open(name) as f:
            for raw in io.TextIOWrapper(f, encoding='utf-8', errors='replace'):
                cols = raw.rstrip('\n').split('\t')
                if len(cols) < 27:
                    continue
                m = TITLE_RE.search(cols[26])
                if not m:
                    continue
                title = tidy(m.group(1))
                if len(title) < 12 or BAD_TITLE.match(title) or PAID_PATH.search(cols[4]) or not_news(title):
                    continue
                oc = outlet_country(cols[3])
                lang = default_lang
                if not lang:
                    lm = LANG_RE.search(cols[25])
                    lang = lm.group(1) if lm else 'und'
                loc = best_location(cols[10], title, oc, lang)
                if not loc:
                    continue
                tone = cols[15].split(',')[0] if cols[15] else ''
                try:
                    tone = round(float(tone), 1)
                except ValueError:
                    tone = None
                row = {
                    'u': cols[4],
                    'd': cols[3],
                    't': title[:160],
                    'la': loc['lat'],
                    'lo': loc['lng'],
                    'pl': loc['name'][:80],
                    'cc': loc['cc'],
                    'ct': loc['type'],
                    'ts': cols[1],  # YYYYMMDDHHMMSS UTC
                    'lg': lang,
                    'im': cols[18][:300] if cols[18] else '',
                    'tn': tone,
                }
                if loc.get('pm'):
                    row['pm'] = loc['pm']  # the pin's mentions in the text
                if loc.get('ph'):
                    row['ph'] = 1  # the headline names the pin
                if oc:
                    row['oc'] = oc  # the outlet's own country (FIPS): a place shows its home press, or what names it
                if TOKENISH.search(row['u']) or TOKENISH.search(row['t']) or TOKENISH.search(row['im']):
                    continue
                groups = money_groups(cols[7])
                if groups:
                    row['mg'] = groups
                politics = politics_groups(cols[7], cols[8])
                if politics:
                    row['pg'] = politics
                # Every row carries the country it names most, so "news from a country" can leave out a story that
                # only opens there (country/<cc>.json). Money and politics news have needed it from the start.
                row['mc'] = main_country(cols[10]) or loc['cc']
                # The listed companies the headline names (companies.py; world-view docs/COMPANY-NEWS.md, row 80).
                co = companies.match(title, cols[13], cols[11], cols[10])
                if co:
                    row['co'] = co
                out.append(row)
    return out


def write_topic(out_dir, stories, cutoff, name, mark, per_country, total, covered=False):
    """A topic file (money.json, politics.json): the last 24 hours of one topic for the whole world, newest first,
    one row per headline with the outlets that carried it, at most per_country per country. `mark` is the row key
    that says a story belongs (mg, pg). With `covered`, half of a country's rows are the stories most outlets
    carry and half are its newest; without it they are all its newest. A row carried by several outlets lists them
    with each one's own link and country (ds, us, dc). Merges this run into the file there."""
    path = os.path.join(out_dir, name)
    old = []
    try:
        with open(path, encoding='utf-8') as f:
            old = json.load(f).get('s', [])
    except Exception:  # noqa: BLE001
        old = []
    fresh = [dict(s) for s in stories if s.get(mark)]  # copies: the tile rows keep their own outlet counts
    for s in fresh:
        for k in ('n', 'ds', 'us', 'dc', 'dk', 'do', 'nl', 'px'):
            s.pop(k, None)
    seen_url = set()
    by_title = {}
    merged = []
    for s in old + fresh:  # old first, so a headline keeps the count it already has
        if s['ts'] < cutoff or s['u'] in seen_url or 'mc' not in s or paid(s):  # a row from before 'mc' existed is not kept
            continue
        seen_url.add(s['u'])
        key = title_key(s['t'])
        if key in by_title:
            carry(by_title[key], s)
            continue
        by_title[key] = s
        merged.append(s)
    newest = lambda s: s['ts']  # noqa: E731
    most = most_carried
    by_country = {}
    for s in merged:
        by_country.setdefault(s.get('mc') or s['cc'], []).append(s)
    kept = []
    for rows in by_country.values():
        take = []
        if covered:
            take = sorted(rows, key=most, reverse=True)[:per_country // 2]
        have = {id(s) for s in take}
        for s in sorted(rows, key=newest, reverse=True):
            if len(take) >= per_country:
                break
            if id(s) not in have:
                take.append(s)
        kept += take
    if len(kept) > total:  # over the cap, the rows that go are the oldest (the least carried first, with covered)
        kept = sorted(kept, key=most if covered else newest, reverse=True)[:total]
    kept.sort(key=newest, reverse=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'source': 'GDELT', 's': finish(kept)}, f, ensure_ascii=False, separators=(',', ':'))
    return len(kept), len(by_country)


def write_money(out_dir, stories, cutoff):
    """money.json: newest first, at most MONEY_PER_COUNTRY per country."""
    return write_topic(out_dir, stories, cutoff, 'money.json', 'mg', MONEY_PER_COUNTRY, MONEY_MAX)


def write_politics(out_dir, stories, cutoff):
    """politics.json: for each country its most carried stories and its newest, at most POL_PER_COUNTRY."""
    return write_topic(out_dir, stories, cutoff, 'politics.json', 'pg', POL_PER_COUNTRY, POL_MAX, covered=True)


def at_home(s):
    """A story is a country's own when its first city is there and it names that country most (the app's test).
    A row from before every row carried 'mc' counts by its first city alone."""
    cc = s.get('cc') or ''
    return bool(CC_RE.match(cc)) and (s.get('mc') or cc) == cc


def home_carried(s, cc):
    """Does an outlet based in the country carry the story? GDELT files a story under every place it names, so a
    British story that says "French" once lands in France. A country's top stories put its own outlets' first.
    An outlet the 2018 list does not know has no country and does not count."""
    return any(outlet_country(d) == cc for d in (s.get('ds') or [s['d']]))


def write_countries(out_dir, cutoff):
    """country/<cc>.json for every country with news at home in the last day (cc is GDELT's FIPS code):
    'top' = COUNTRY_TOP stories from every tile: those an outlet based in the country carries first, then the most
    carried (the newest first among equals), so a story only outlets abroad carry never pushes one of the country's
    own out. With no home outlet on the list the order is the most carried, as before. 'politics' and
    'money' = its rows of politics.json and money.json. One small file per country, so a country page reads a few
    kilobytes and not three whole-world files. country/index.json counts each country's stories by language, so
    the site map can list only the pages that have something to read. Files of countries that went quiet go."""
    def rows_of(name):
        try:
            with open(os.path.join(out_dir, name), encoding='utf-8') as f:
                return [s for s in json.load(f).get('s', []) if s.get('ts', '') >= cutoff and s.get('u') and s.get('t') and at_home(s)]
        except Exception:  # noqa: BLE001
            return []

    most = most_carried
    best = {}
    for name in os.listdir(out_dir):
        if not name.endswith('.json') or name in NOT_TILES:
            continue
        for s in rows_of(name):
            mine = best.setdefault(s['cc'], {})
            key = title_key(s['t'])[:60]
            if key not in mine or most(s) > most(mine[key]):
                mine[key] = s
    topics = {}
    for part, name in (('politics', 'politics.json'), ('money', 'money.json')):
        for s in rows_of(name):
            topics.setdefault(s['cc'], {}).setdefault(part, []).append(s)

    folder = os.path.join(out_dir, COUNTRY_DIR)
    os.makedirs(folder, exist_ok=True)
    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    counts = {}
    for cc in sorted(set(best) | set(topics)):
        top = sorted(best.get(cc, {}).values(), key=lambda s: (home_carried(s, cc),) + most(s), reverse=True)[:COUNTRY_TOP]
        politics = topics.get(cc, {}).get('politics', [])
        money = topics.get(cc, {}).get('money', [])
        by_lang = {}
        seen = set()
        for s in top + politics + money:
            if s['u'] not in seen:
                seen.add(s['u'])
                by_lang[s.get('lg') or 'und'] = by_lang.get(s.get('lg') or 'und', 0) + 1
        counts[cc] = by_lang
        with open(os.path.join(folder, f'{cc}.json'), 'w', encoding='utf-8') as f:
            json.dump({'updated': now, 'source': 'GDELT', 'cc': cc, 'top': finish(top), 'politics': politics, 'money': money}, f, ensure_ascii=False, separators=(',', ':'))
    for name in os.listdir(folder):
        if name.endswith('.json') and name != 'index.json' and name[:-5] not in counts:
            os.remove(os.path.join(folder, name))
    with open(os.path.join(folder, 'index.json'), 'w', encoding='utf-8') as f:
        json.dump({'updated': now, 'source': 'GDELT', 'c': counts}, f, separators=(',', ':'))
    return len(counts), sum(sum(c.values()) for c in counts.values())



def write_find(out_dir, cutoff):
    """find/news.json: the stories the site's search reads (world-view docs/NEWS-SEARCH.md). Every story two outlets
    or more carry in the tiles, and every row of the world, politics, money and country lists (those hold a country's
    own single-outlet stories too), one row per headline, the most carried copy kept. Short: a list per row (FIND_ROW),
    no image, no topic marks, no outlets' own links, at most FIND_OUTLETS outlets named (2026-11-21: 11,253 rows,
    3.6 MB, 1.45 MB zipped). All of the day's stories would be four times bigger, too big to read on each search at
    no cost; a story one outlet carries stays on its place's own page."""
    best = {}

    def add(s):
        if not isinstance(s, dict) or not s.get('u') or not s.get('t') or s.get('ts', '') < cutoff:
            return
        key = title_key(s['t'])
        old = best.get(key)
        if old is None or most_carried(s) > most_carried(old):
            best[key] = s

    def rows(path, parts):
        try:
            with open(path, encoding='utf-8') as f:
                d = json.load(f)
            return [s for part in parts for s in (d.get(part) or [])]
        except Exception:  # noqa: BLE001
            return []

    for name in os.listdir(out_dir):
        if name.endswith('.json') and name not in NOT_TILES:
            for s in rows(os.path.join(out_dir, name), ('s',)):
                if s.get('n', 1) >= 2:
                    add(s)
    for name in ('top.json', 'politics.json', 'money.json'):
        for s in rows(os.path.join(out_dir, name), ('s',)):
            add(s)
    folder = os.path.join(out_dir, COUNTRY_DIR)
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.endswith('.json') and name != 'index.json':
                for s in rows(os.path.join(folder, name), ('top', 'politics', 'money')):
                    add(s)

    out = []
    for s in sorted(best.values(), key=most_carried, reverse=True)[:FIND_MAX]:
        n = s.get('n', 1)
        r = [s['t'], s.get('d', ''), s['u'], s['ts'], s.get('lg', ''), s.get('cc', ''), s.get('pl', ''),
             round(float(s.get('la') or 0), 3), round(float(s.get('lo') or 0), 3), n, separate(s) if n > 1 else 1]
        if n > 1 and s.get('ds'):
            r.append(s['ds'][:FIND_OUTLETS])
        out.append(r)
    os.makedirs(os.path.join(out_dir, FIND_DIR), exist_ok=True)
    with open(os.path.join(out_dir, FIND_DIR, 'news.json'), 'w', encoding='utf-8') as f:
        json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'source': 'GDELT', 'row': FIND_ROW, 's': out}, f, ensure_ascii=False, separators=(',', ':'))
    return len(out)


def main(out_dir):
    global KINDS_FILE
    os.makedirs(out_dir, exist_ok=True)
    KINDS_FILE = os.path.join(os.path.dirname(os.path.abspath(out_dir)), 'outlets', 'kinds.tsv')
    print('listed companies known:', companies.load_list(os.path.join(os.path.dirname(os.path.abspath(out_dir)), 'companies', 'list.json')))
    state = load_state(out_dir)
    unmerge_once(out_dir, state)
    regions_once(out_dir, state)
    done = set(state['done'])
    stories = []
    files = 0
    for list_url, lang in LISTS:
        url = gkg_url(list_url)
        if not url:
            print('no gkg url in', list_url)
            continue
        for stamp, u in slots(url):
            key = u.rsplit('/', 1)[-1]
            if key in done:
                continue
            try:
                data = fetch(u, tries=1)
            except Exception as e:  # noqa: BLE001
                print('not there yet', key, getattr(e, 'code', e))
                continue
            print('reading', key)
            stories += parse(data, lang)
            state['done'].append(key)
            files += 1
    print('files read:', files, '| stories with a title and a place:', len(stories))
    save_state(out_dir, state)

    cutoff = (datetime.now(timezone.utc) - timedelta(hours=KEEP_HOURS)).strftime('%Y%m%d%H%M%S')
    by_tile = {}
    for s in stories:
        by_tile.setdefault(tile_of(s['la'], s['lo']), []).append(s)

    # Merge with what is already on disk for the touched tiles, drop the old, dedupe by URL, cap by recency.
    written = 0
    for tile, fresh in by_tile.items():
        path = os.path.join(out_dir, f'{tile}.json')
        old = []
        if os.path.exists(path):
            try:
                with open(path, encoding='utf-8') as f:
                    old = json.load(f).get('s', [])
            except Exception:  # noqa: BLE001
                old = []
        # One row per story: the same headline from several outlets becomes one row that lists its outlets.
        seen_url = set()
        by_title = {}
        merged = []
        for s in old + fresh:  # old first, so a headline keeps the outlets it already has
            if s['ts'] < cutoff or s['u'] in seen_url or paid(s):
                continue
            seen_url.add(s['u'])
            key = title_key(s['t'])
            if key in by_title:
                carry(by_title[key], s)
                continue
            by_title[key] = s
            merged.append(s)
        merged.sort(key=lambda s: (s.get('n', 1) > 1, s['ts']), reverse=True)
        merged = merged[:MAX_PER_TILE]
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'tile': tile, 'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'source': 'GDELT', 's': finish(merged)}, f, ensure_ascii=False, separators=(',', ':'))
        written += 1

    # Tiles not touched this run still age: drop stories older than the window.
    for name in os.listdir(out_dir):
        if not name.endswith('.json') or name[:-5] in by_tile or name in NOT_TILES:
            continue
        path = os.path.join(out_dir, name)
        try:
            with open(path, encoding='utf-8') as f:
                d = json.load(f)
            kept = [s for s in d.get('s', []) if s['ts'] >= cutoff and not paid(s)]
            if not kept:
                os.remove(path)
            elif len(kept) != len(d.get('s', [])):
                d['s'] = kept
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
        except Exception:  # noqa: BLE001
            pass

    # The world right now (world.py): the events newsrooms of the most countries tell in their own words. When fewer than
    # WORLD_MIN are found (a thin day, or a fault), the old order stands in: the stories with the most separate links.
    top = []
    every = []
    for name in os.listdir(out_dir):
        if not name.endswith('.json') or name in NOT_TILES:
            continue
        try:
            with open(os.path.join(out_dir, name), encoding='utf-8') as f:
                for s in json.load(f).get('s', []):
                    if s['ts'] >= cutoff:
                        every.append(s)
                    if s.get('n', 1) >= 3 and separate(s) >= 3:
                        top.append(s)
        except Exception:  # noqa: BLE001
            pass
    seen_titles = set()
    ranked = []
    for s in sorted(top, key=most_carried, reverse=True):
        key = title_key(s['t'])[:60]
        if key in seen_titles:
            continue
        seen_titles.add(key)
        ranked.append(s)
        if len(ranked) >= 60:
            break
    by = 'links'
    try:
        told = world.world_top(every)
        if len(told) >= WORLD_MIN:
            ranked, by = told, 'countries'
        print('world events:', len(told), '| shown by', by, '|', told[0]['t'][:80] if told else '')
    except Exception as e:  # noqa: BLE001  (the old order stands in)
        print('world order not read:', e)
    with open(os.path.join(out_dir, 'top.json'), 'w', encoding='utf-8') as f:
        json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'source': 'GDELT', 'by': by, 's': finish(ranked)}, f, ensure_ascii=False, separators=(',', ':'))

    with open(os.path.join(out_dir, 'index.json'), 'w', encoding='utf-8') as f:
        tiles = sorted(n[:-5] for n in os.listdir(out_dir) if n.endswith('.json') and n not in NOT_TILES)
        json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'tiles': tiles, 'source': 'GDELT Project', 'license': 'cite GDELT; headline and link only'}, f)
    print('tiles written:', written, '| top stories:', len(ranked))
    try:
        rows, countries = write_money(out_dir, stories, cutoff)
        print('money stories:', rows, '| countries:', countries)
    except Exception as e:  # noqa: BLE001  (money news is extra: the tiles above are already written)
        print('money.json not written:', e)
    try:
        rows, countries = write_politics(out_dir, stories, cutoff)
        print('politics stories:', rows, '| countries:', countries)
    except Exception as e:  # noqa: BLE001  (politics news is extra too)
        print('politics.json not written:', e)
    try:
        countries, rows = write_countries(out_dir, cutoff)
        print('country files:', countries, '| their stories:', rows)
    except Exception as e:  # noqa: BLE001  (country files are extra too)
        print('country files not written:', e)
    try:
        print('search file stories:', write_find(out_dir, cutoff))
    except Exception as e:  # noqa: BLE001  (the search file is extra too)
        print('search file not written:', e)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'tiles')
