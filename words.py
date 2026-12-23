"""How common each word of the day's headlines is, per language: tiles/words/day.json.

world-view docs/ONE-EVENT.md (Game Plan row 91, module 1): the site folds the reports of one event into one row by
the words their headlines share, each word weighed by how rare it is that day. This file is the weights: for every
language with 50 headlines or more in the tiles, how many headlines carry each word stem (the 3,000 most common,
those in 3 headlines or more; a stem not listed is rare).

The stems here must be the ones web/shared/events.ts makes (`stems`, rule 1): lower case, Latin accents off, runs of
letters, digits and marks; a script written without spaces (Chinese, Japanese, Thai, Lao, Khmer, Burmese) as pairs of
characters; a number of two digits or more whole; any other word of three letters or more as its first five.
test_words.py holds the same examples as web/shared/events.test.ts.

A word is weighed by how rare it is on an ordinary day (2026-12-23, world-view docs/ONE-EVENT.md, "The biggest story of
the day"): with `usual.json` beside it (usual.py, once a week) a word that surges today is given its ordinary share of
today's headlines. Without that file, or for a language it does not hold, every count is today's own.

Run: python3 -I words.py out/tiles [usual.json]   (after gkg.py; writes one file, never fails the job)
"""
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone

RULE = 1
MIN_HEADLINES = 50   # a language with fewer has no table: the site then folds only near-identical headlines
MIN_COUNT = 3
MAX_STEMS = 3000
SURGE = 8            # a word of the day: this many times its ordinary share ...
SURGE_SHARE = 0.01   # ... and in this share of the day's headlines, where it would weigh nothing (COMMON in events.ts)
TILE = re.compile(r'^-?\d+_-?\d+\.json$')
POSSESSIVE = re.compile("['\u2019]s(?![^\\W_])")  # the 's of "Trump's", not the start of a quoted word
NOSPACE = re.compile('[぀-ヿ㐀-䶿一-鿿฀-໿က-႟ក-៿]')


def fold(s):
    """Lower case, the Latin, Greek and Cyrillic accents off (U+0300 to U+036F), composed again."""
    s = unicodedata.normalize('NFD', (s or '').lower())
    s = ''.join(c for c in s if not '̀' <= c <= 'ͯ')
    return POSSESSIVE.sub('', unicodedata.normalize('NFC', s))


def runs(t):
    """Runs of letters, digits and marks."""
    cur = []
    for c in t:
        if unicodedata.category(c)[0] in 'LNM':
            cur.append(c)
        elif cur:
            yield ''.join(cur)
            cur = []
    if cur:
        yield ''.join(cur)


def stems(title):
    out = set()
    for run in runs(fold(title)):
        parts = []
        seg, kind = '', None
        for c in run:
            k = bool(NOSPACE.match(c))
            if kind is None or k == kind:
                seg += c
            else:
                parts.append((seg, kind))
                seg = c
            kind = k
        if seg:
            parts.append((seg, kind))
        for seg, nospace in parts:
            if nospace:
                for i in range(len(seg) - 1):
                    out.add(seg[i:i + 2])
            elif seg.isdecimal():
                if len(seg) >= 2:
                    out.add(seg[:8])
            elif len(seg) >= 3:
                out.add(seg[:5])
    return out


def table(rows):
    """rows: (headline, language). The count of headlines per language and per stem."""
    n = {}
    df = {}
    for title, lang in rows:
        lang = lang or 'und'
        n[lang] = n.get(lang, 0) + 1
        counts = df.setdefault(lang, {})
        for w in stems(title):
            counts[w] = counts.get(w, 0) + 1
    langs = {}
    for lang, total in n.items():
        if total < MIN_HEADLINES or lang == 'und':
            continue
        top = sorted(((c, w) for w, c in df[lang].items() if c >= MIN_COUNT), key=lambda x: (-x[0], x[1]))[:MAX_STEMS]
        langs[lang] = {'n': total, 'w': {w: c for c, w in top}}
    return langs


def ordinary(langs, usual):
    """The words that surge today, and only they, are given their ordinary count: a word in SURGE times as many
    headlines as on an ordinary day, and in SURGE_SHARE of today's or more. A stem the ordinary days do not list is as
    rare as their floor. A number is never one (a date, an age, a score). What falls under MIN_COUNT leaves the table:
    a stem not listed is rare. Lowering every word was tried and made five wrong folds on the lists read by hand."""
    lowered = {}
    for lang, tb in langs.items():
        u = (usual.get('langs') or {}).get(lang)
        if not u:
            continue
        for st, c in list(tb['w'].items()):
            o = round(tb['n'] * (u['w'].get(st) or usual.get('floor') or 0) / 1e6)
            if st.isdecimal() or c < SURGE_SHARE * tb['n'] or c < SURGE * max(1, o):
                continue
            lowered.setdefault(lang, []).append(st)
            if o >= MIN_COUNT:
                tb['w'][st] = o
            else:
                del tb['w'][st]
    return lowered


def read_usual(path):
    """The ordinary days, when the file is there, of this rule, and two months old at most; else None."""
    try:
        with open(path, encoding='utf-8') as f:
            u = json.load(f)
        age = datetime.now(timezone.utc) - datetime.strptime(u['updated'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        return u if u.get('rule') == RULE and age.days <= 60 else None
    except Exception:  # noqa: BLE001
        return None


def main(out_dir, usual_path=None):
    rows = []
    seen = set()
    for name in sorted(os.listdir(out_dir)):
        if not TILE.match(name):
            continue
        try:
            with open(os.path.join(out_dir, name), encoding='utf-8') as f:
                for s in json.load(f).get('s', []):
                    t = s.get('t')
                    if not t or t in seen:
                        continue
                    seen.add(t)
                    rows.append((t, s.get('lg') or 'und'))
        except Exception:  # noqa: BLE001  (one unreadable tile does not stop the count)
            pass
    langs = table(rows)
    if not langs:
        print('word weights: no language with enough headlines; nothing written')
        return
    usual = read_usual(usual_path) if usual_path else None
    lowered = ordinary(langs, usual) if usual else {}
    os.makedirs(os.path.join(out_dir, 'words'), exist_ok=True)
    path = os.path.join(out_dir, 'words', 'day.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'updated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'rule': RULE, 'rows': len(rows), 'source': 'GDELT', **({'usual': usual['updated']} if usual else {}), 'langs': langs}, f, ensure_ascii=False, separators=(',', ':'))
    print('word weights: headlines', len(rows), '| languages', len(langs), '| stems', sum(len(v['w']) for v in langs.values()), '| bytes', os.path.getsize(path), '| ordinary days', (usual or {}).get('updated', 'none'), '| words of the day', '; '.join(k + ': ' + ' '.join(v[:12]) for k, v in lowered.items()) or 'none')


if __name__ == '__main__':
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else 'tiles', sys.argv[2] if len(sys.argv) > 2 else None)
    except Exception as e:  # noqa: BLE001  (the weights are extra: the tiles are already written)
        print('word weights not written:', e)
