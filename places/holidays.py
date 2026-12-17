"""Public holidays for OuterView's places (world-view docs/EVENT-SOURCES.md, "Checked by me"; OPERATOR section 0 F).

Once a week: every country the `holidays` library knows (github.com/vacanza/holidays, MIT; the holidays are rules in
its code), its public holidays this year and next, one small file per country. Each day carries its names in the
country's own language and in each of the app's twelve languages the library has. Facts of the calendar only: a
day the law names, not an event anyone holds. The app reads `holidays/<CC>.json` and says "a public holiday" on the
day, with the name and this source.

    python3 -I places/holidays.py        # writes $HOLIDAYS_OUT/holidays/<CC>.json and index.json
"""
import datetime as dt
import json
import os

import holidays

OUT = os.environ.get('HOLIDAYS_OUT', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out-holidays'))
# The app's twelve languages (world-view web/shared/i18n.ts).
APP = ['en', 'es', 'pt', 'fr', 'de', 'it', 'ru', 'ar', 'hi', 'ja', 'ko', 'zh']


def lang_for(code, have):
    """The library's language code for one of ours, or None: 'en' may be 'en_US' or 'en_GB', 'pt' may be 'pt_BR'."""
    if code in have:
        return code
    for h in sorted(have):
        if h.split('_')[0] == code:
            return h
    return None


def country(cc, years, localized):
    """The country's public holidays in `years`: [{d, n: {lang: name}}], by date."""
    have = localized.get(cc, [])
    default = holidays.country_holidays(cc, years=years)
    own = getattr(default, 'default_language', None)
    days = {d: {'_': name} for d, name in default.items()}
    for code in APP:
        lib = lang_for(code, have)
        if not lib:
            continue
        for d, name in holidays.country_holidays(cc, years=years, language=lib).items():
            if d in days:
                days[d][code] = name
    rows = []
    for d in sorted(days):
        names = days[d]
        own_name = names.pop('_')
        # The country's own name first; a language whose name is the same as the own one is not repeated.
        n = {(own.split('_')[0] if own else 'xx'): own_name}
        for code, name in names.items():
            if n.get(code) != name:
                n[code] = name
        rows.append({'d': d.isoformat(), 'n': n})
    return rows


def main():
    today = dt.date.today()
    years = [today.year, today.year + 1]
    localized = holidays.list_localized_countries(include_aliases=False)
    os.makedirs(os.path.join(OUT, 'holidays'), exist_ok=True)
    index = {}
    for cc in sorted(holidays.list_supported_countries(include_aliases=False)):
        try:
            rows = country(cc, years, localized)
        except Exception as e:  # one country's rules failing must not stop the rest
            print(f'{cc}: {e}')
            continue
        if not rows:
            continue
        with open(os.path.join(OUT, 'holidays', f'{cc}.json'), 'w', encoding='utf-8') as f:
            json.dump({'cc': cc, 'years': years, 'days': rows}, f, ensure_ascii=False, separators=(',', ':'))
        index[cc] = len(rows)
    meta = {
        'made': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'source': 'holidays (github.com/vacanza/holidays), MIT',
        'version': holidays.__version__,
        'years': years,
        'countries': index,
    }
    with open(os.path.join(OUT, 'holidays', 'index.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(index)} countries, {sum(index.values())} days, holidays {holidays.__version__}')


if __name__ == '__main__':
    main()
