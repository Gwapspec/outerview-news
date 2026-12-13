#!/usr/bin/env python3
"""The Space Station's orbit (two-line elements) from CelesTrak, written to <out>/tle.json.

CelesTrak asks every client not to fetch the same data more often than it changes (about every two hours), and it
stops answering an address that does. Cloudflare's addresses are shared with everyone else's code, so from there
the question often gets no answer at all (seen 2026-12-13: ten seconds of silence at the edge while the same
question from a desk was answered in half a second). So the job asks from here instead, at most once every three
hours (the file's own timestamp decides), and the site reads the file (world-view docs/LAST-GOOD.md).
Only a whole, checked set for the station is written; anything else keeps the old file.
Data: CelesTrak, https://celestrak.org. Usage: python3 -I tle.py out/tiles
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

SAT = '25544'  # the International Space Station
URL = f'https://celestrak.org/NORAD/elements/gp.php?CATNR={SAT}&FORMAT=TLE'
MIN_AGE_MIN = 175


def checks(line: str) -> bool:
    """A line of the set is 69 characters and its last digit is the sum of its digits, a minus counting one, mod 10."""
    if len(line) != 69 or not line[68].isdigit():
        return False
    total = sum(int(c) if c.isdigit() else 1 if c == '-' else 0 for c in line[:68])
    return total % 10 == int(line[68])


def parse(text: str, sat: str = SAT):
    """The name and the two lines, or None when the text is not a whole, checked set for `sat`."""
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    if len(lines) < 3:
        return None
    name, one, two = lines[0].strip(), lines[1], lines[2]
    if not (one.startswith('1 ') and two.startswith('2 ') and one[2:7] == sat and two[2:7] == sat and checks(one) and checks(two)):
        return None
    return {'name': name, 'line1': one, 'line2': two}


def main(out_dir: str) -> int:
    path = os.path.join(out_dir, 'tle.json')
    now = datetime.now(timezone.utc)
    try:
        with open(path, encoding='utf-8') as f:
            old = json.load(f)
        age = (now - datetime.strptime(old['updated'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)).total_seconds() / 60
        if age < MIN_AGE_MIN and old.get('line1'):
            print(f'tle: kept ({age:.0f} min old)')
            return 0
    except Exception:
        pass
    req = urllib.request.Request(URL, headers={'User-Agent': 'OuterView news job (https://outerview.world)'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode('utf-8', 'replace')
    except Exception as e:  # keep the old file; the site keeps its last good set
        print(f'tle: fetch failed ({e}); kept the old file')
        return 0
    got = parse(text)
    if not got:
        print(f'tle: the answer was not a whole set for {SAT} ({len(text)} characters); kept the old file')
        return 0
    os.makedirs(out_dir, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'updated': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'source': 'CelesTrak', 'id': SAT, **got}, f, ensure_ascii=False, separators=(',', ':'))
    print(f'tle: written ({got["name"]}, epoch {got["line1"][18:32].strip()})')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'out/tiles'))
