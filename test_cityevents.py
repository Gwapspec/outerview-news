#!/usr/bin/env python3
"""python3 -I test_cityevents.py   A city's own calendar, read by its wall clock and kept by day (cityevents.py)."""
import collections
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cityevents import DAY_CAP, FEEDS, KIND_ORDER, build, day_file, event_of, hours_of, in_turn, left_of, on_day, plain, through_the_day, wall  # noqa: E402

PARIS = FEEDS[0]
NOW = dt.datetime(2026, 12, 20, 5, 30, tzinfo=dt.timezone.utc)  # 06:30 in Paris


def rec(i, title='Concert de Noël', tags='Concert', start='2026-12-27T21:00:00+00:00', end='2026-12-27T22:15:00+00:00',
        occ='2026-12-27T21:00:00+02:00_2026-12-27T22:15:00+02:00', lat=48.851, lon=2.334, price='payant', credit='Ville de Paris', **more):
    """A record in the feed's own shape (the fields the job asks for), as the feed wrote them on 2026-12-20."""
    return {'id': str(i), 'title': title, 'lead_text': 'Un concert <b>de saison</b>.', 'date_start': start, 'date_end': end, 'occurrences': occ,
            'address_name': 'Eglise Saint Sulpice', 'address_street': '2 rue Palatine', 'address_zipcode': '75006', 'address_city': 'Paris',
            'lat_lon': {'lat': lat, 'lon': lon}, 'price_type': price, 'price_detail': '<p>De 20€ à 45€</p>', 'qfap_tags': tags,
            'url': f'https://www.paris.fr/evenements/x-{i}', 'cover_url': f'https://cdn.paris.fr/qfapv4/{i}.jpg', 'cover_credit': credit,
            'updated_at': '2026-12-18T10:00:00+00:00', 'access_link': 'https://example.org/billets', 'access_type': 'obligatoire', **more}


class Clock(unittest.TestCase):
    def test_the_wall_clock_is_read_and_the_offset_is_not(self):
        # The feed wrote the same concert as 21:00 "+02:00" and as 21:00 "+00:00"; its own page says 21 h.
        self.assertEqual(wall('2026-12-27T21:00:00+02:00'), ('2026-12-27', '21:00'))
        self.assertEqual(wall('2026-12-27T21:00:00+00:00'), ('2026-12-27', '21:00'))
        self.assertIsNone(wall(None))

    def test_hours(self):
        got = hours_of('2026-12-27T19:30:00+02:00_2026-12-27T20:30:00+02:00;2026-12-27T21:30:00+02:00_2026-12-27T22:30:00+02:00;2026-12-28T00:00:00+02:00_2026-12-28T23:59:00+02:00')
        self.assertEqual(got, [('2026-12-27', '19:30', '20:30', False), ('2026-12-27', '21:30', '22:30', False), ('2026-12-28', '', '', True)])
        self.assertEqual(hours_of(None), [])
        self.assertEqual(hours_of('nonsense;_'), [])

    def test_an_end_after_midnight_keeps_its_start_day(self):
        e, _ = event_of(rec(1, occ='2026-12-26T23:30:00+02:00_2026-12-26T06:30:00+02:00'), PARIS)
        self.assertEqual(on_day(e, '2026-12-26'), {'s': '23:30', 'e': '06:30', 'more': 0})
        self.assertIsNone(on_day(e, '2026-12-27'))


class Event(unittest.TestCase):
    def test_one_event(self):
        e, why = event_of(rec(7), PARIS)
        self.assertIsNone(why)
        self.assertEqual((e['id'], e['t'], e['k'], e['p']), ('7', 'Concert de Noël', ['music'], 'paid'))
        self.assertEqual((e['v'], e['a']), ('Eglise Saint Sulpice', '2 rue Palatine, 75006 Paris'))
        self.assertEqual((e['pd'], e['x']), ('De 20€ à 45€', 'Un concert de saison.'))
        self.assertEqual((e['from'], e['to']), ('2026-12-27', '2026-12-27'))
        self.assertEqual(e['img'], 'https://cdn.paris.fr/qfapv4/7.jpg')

    def test_what_is_left_out_says_why(self):
        self.assertEqual(event_of(rec(1, title='  '), PARIS)[1], 'no title')
        self.assertEqual(event_of(rec(1, lat=0.0, lon=0.0), PARIS)[1], 'no place')
        self.assertEqual(event_of(rec(1, lat=45.76, lon=4.84), PARIS)[1], 'far')  # Lyon
        self.assertEqual(event_of(rec(1, start=None, end=None, occ=None), PARIS)[1], 'no day')

    def test_a_picture_with_no_credit_is_not_kept(self):
        e, _ = event_of(rec(1, credit=None), PARIS)
        self.assertEqual((e['img'], e['ic']), ('', ''))

    def test_kinds(self):
        e, _ = event_of(rec(1, tags='Enfants;Atelier;Expo'), PARIS)
        self.assertEqual(e['k'], ['expo', 'workshop', 'kids'])  # the most telling first
        self.assertEqual(event_of(rec(1, tags='Inconnu'), PARIS)[0]['k'], ['leisure'])
        self.assertEqual(event_of(rec(1, tags=None), PARIS)[0]['k'], ['leisure'])
        for k in set(PARIS['tags'].values()):
            self.assertIn(k, KIND_ORDER)

    def test_prices(self):
        for theirs, ours in (('gratuit', 'free'), ('payant', 'paid'), ('gratuit sous condition', 'cond'), ('conso', 'cond'), ('autre', ''), (None, '')):
            self.assertEqual(event_of(rec(1, price=theirs), PARIS)[0]['p'], ours)

    def test_whether_it_must_be_booked(self):
        for theirs, ours in (('obligatoire', 'must'), ('conseillée', 'should'), ('non', ''), (None, '')):
            self.assertEqual(event_of(rec(1, access_type=theirs), PARIS)[0]['r'], ours)

    def test_a_link_that_is_not_https_is_not_kept(self):
        e, _ = event_of(rec(1, url='javascript:alert(1)', access_link='http://example.org'), PARIS)
        self.assertEqual((e['u'], e['b']), ('', ''))

    def test_plain(self):
        self.assertEqual(plain('<p>Un&nbsp;deux</p>  trois', 40), 'Un\xa0deux trois'.replace('\xa0', ' '))
        self.assertEqual(plain('un deux trois quatre', 12), 'un deux…')
        self.assertEqual(plain(None, 10), '')
        # A seller's marks are not words; an organiser's square brackets are.
        self.assertEqual(plain('[b]Betclic ELITE[/b] [b]Ouverture des portes[/b] : 1H30 avant le début du match', 90), 'Betclic ELITE Ouverture des portes : 1H30 avant le début du match')
        self.assertEqual(plain('[url=https://www.example.org/x]Le site[/url] [color=#c00]ce soir[/color][br]', 60), 'Le site ce soir')
        self.assertEqual(plain('[Complet] Bal de Noël [2026]', 60), '[Complet] Bal de Noël [2026]')


class Day(unittest.TestCase):
    def test_a_run_with_no_hours_is_on_every_day_of_it(self):
        e, _ = event_of(rec(2, tags='Expo', start='2026-08-01T00:00:00+00:00', end='2027-06-30T23:59:59+00:00', occ=None), PARIS)
        self.assertEqual(on_day(e, '2026-12-20'), {'s': '', 'e': '', 'more': 0})
        self.assertIsNone(on_day(e, '2027-07-01'))

    def test_a_thing_with_hours_is_on_only_on_their_days(self):
        e, _ = event_of(rec(3, start='2026-12-01T10:00:00+00:00', end='2026-12-30T18:00:00+00:00',
                            occ='2026-12-27T14:00:00+02:00_2026-12-27T18:00:00+02:00;2026-12-27T19:00:00+02:00_2026-12-27T20:00:00+02:00;2026-12-30T14:00:00+02:00_2026-12-30T18:00:00+02:00'), PARIS)
        self.assertIsNone(on_day(e, '2026-12-26'))
        self.assertEqual(on_day(e, '2026-12-27'), {'s': '14:00', 'e': '18:00', 'more': 1, 's2': '19:00', 'e2': '20:00'})
        # Today, by the clock of the run: an hour already over is not counted; the evening's is the row by the evening.
        self.assertEqual(on_day(e, '2026-12-27', '13:20'), {'s': '14:00', 'e': '18:00', 'more': 1, 's2': '19:00', 'e2': '20:00'})
        self.assertEqual(on_day(e, '2026-12-27', '17:59'), {'s': '14:00', 'e': '18:00', 'more': 1, 's2': '19:00', 'e2': '20:00'})  # still on
        self.assertEqual(on_day(e, '2026-12-27', '18:00'), {'s': '19:00', 'e': '20:00', 'more': 0})
        self.assertIsNone(on_day(e, '2026-12-27', '20:00'))  # all of its hours are over: not on any more today
        self.assertEqual(on_day(e, '2026-12-30', ''), {'s': '14:00', 'e': '18:00', 'more': 0})

    def test_what_is_left_of_a_day(self):
        hours = [('d', '09:00', '10:00', False), ('d', '11:00', '', False), ('d', '23:30', '06:30', False), ('d', '', '', True)]
        self.assertEqual(left_of(hours, ''), hours)  # a day still to come: all of it
        self.assertEqual(left_of(hours, '09:59'), hours)
        self.assertEqual(left_of(hours, '10:00'), hours[1:])
        self.assertEqual(left_of(hours, '13:59'), hours[1:])  # no end: three hours from its start
        self.assertEqual(left_of(hours, '14:00'), hours[2:])
        self.assertEqual(left_of(hours, '23:59'), hours[2:])  # an end after midnight is not over; the whole day stays

    def test_a_busy_day_is_spread_through_the_day(self):
        # 300 in the morning, 100 in the afternoon, 100 in the evening: by hour alone the forty kept were the morning's.
        rows = [{'id': f'a{i:03d}', 'k': ['show'], 's': f'{9 + i % 3:02d}:00'} for i in range(300)]
        rows += [{'id': f'b{i:03d}', 'k': ['show' if i % 2 else 'music'], 's': f'{14 + i % 3:02d}:30'} for i in range(100)]
        rows += [{'id': f'c{i:03d}', 'k': ['show' if i % 2 else 'theatre'], 's': f'{19 + i % 3:02d}:00'} for i in range(100)]
        got = through_the_day(rows, 40)
        parts = [sum(1 for r in got if lo <= r['s'] < hi) for lo, hi in (('00:00', '12:00'), ('12:00', '17:00'), ('17:00', '24:00'))]
        self.assertEqual(parts, [10, 10, 20])  # half the evening's, a quarter each the afternoon's and the morning's
        self.assertEqual({r['k'][0] for r in got if r['s'] >= '17:00'}, {'show', 'theatre'})  # and in turn by kind within
        self.assertEqual(sorted(collections.Counter(r['s'][:2] for r in got if r['s'] >= '17:00').items()), [('19', 7), ('20', 7), ('21', 6)])  # each hour of it in turn
        self.assertEqual(through_the_day(list(reversed(rows)), 40), got)  # the same whatever the feed's order
        # A part of the day with little leaves its room to the others; few rows are all kept.
        few = rows[:300] + rows[400:403]
        self.assertEqual(len([r for r in through_the_day(few, 40) if r['s'] >= '17:00']), 3)
        self.assertEqual(len(through_the_day(few, 40)), 40)
        self.assertEqual(len(through_the_day(rows[:7], 40)), 7)

    def test_in_turn_no_kind_fills_the_list(self):
        rows = [{'id': str(i), 'k': ['music'], 's': f'{10 + i % 10}:00'} for i in range(30)] + [{'id': f't{i}', 'k': ['theatre'], 's': '20:00'} for i in range(3)]
        got = in_turn(rows, lambda r: (r['s'], r['id']), 8)
        self.assertEqual([r['k'][0] for r in got], ['music', 'theatre', 'music', 'theatre', 'music', 'theatre', 'music', 'music'])

    def test_a_day_keeps_its_cap_and_counts_all(self):
        recs = [rec(i, title=f'Concert {i}', occ=f'2026-12-27T{10 + i % 12:02d}:00:00+02:00_2026-12-27T{11 + i % 12:02d}:00:00+02:00') for i in range(150)]
        recs += [rec(1000 + i, title=f'Exposition {i}', tags='Expo', start='2026-11-01T00:00:00+00:00', end=f'2027-01-{1 + i % 28:02d}T23:59:59+00:00', occ=None) for i in range(90)]
        events = [event_of(r, PARIS)[0] for r in recs]
        f = day_file(events, '2026-12-27', PARIS, '2026-12-20T05:30:00Z')
        self.assertEqual((f['n'], f['timed'], f['by']), (240, 150, {'expo': 90, 'music': 150}))
        self.assertEqual(len(f['events']), DAY_CAP)
        timed = [r for r in f['events'] if 's' in r]
        running = [r for r in f['events'] if 'to' in r]
        self.assertEqual((len(timed), len(running)), (84, 36))
        self.assertEqual(timed, sorted(timed, key=lambda r: (r['s'], r['id'])))
        self.assertEqual(running[0]['to'], '2027-01-01')  # the run that ends first leads: its last days
        again = day_file(list(reversed(events)), '2026-12-27', PARIS, '2026-12-20T05:30:00Z')
        self.assertEqual(again['events'], f['events'])  # the same whatever the feed's order

    def test_few_with_an_hour_leave_their_room(self):
        recs = [rec(i, title=f'Concert {i}') for i in range(5)] + [rec(1000 + i, title=f'Exposition {i}', tags='Expo', start='2026-11-01T00:00:00+00:00', end='2027-01-31T23:59:59+00:00', occ=None) for i in range(200)]
        f = day_file([event_of(r, PARIS)[0] for r in recs], '2026-12-27', PARIS, 'x')
        self.assertEqual(len([r for r in f['events'] if 's' in r]), 5)
        self.assertEqual(len(f['events']), DAY_CAP)


    def test_a_thing_listed_twice_is_one_row_and_is_counted_once(self):
        # As in the city's own calendar on 2026-12-20: one play written twice, with and without its quotation marks.
        recs = [rec(1, title='« La Grâce de la Tortue » ou comment je suis resté'), rec(2, title='La Grâce de la tortue ou comment je suis resté'), rec(3, title='Autre chose')]
        f = day_file([event_of(r, PARIS)[0] for r in recs], '2026-12-27', PARIS, 'x')
        self.assertEqual(([r['id'] for r in f['events']], f['n'], f['twice']), (['1', '3'], 2, 1))
        self.assertNotIn('twice', day_file([event_of(rec(1), PARIS)[0]], '2026-12-27', PARIS, 'x'))


class Build(unittest.TestCase):
    def test_files(self):
        recs = [rec(7), rec(7), rec(8, lat=0, lon=0), rec(9, tags='Expo', start='2026-08-01T00:00:00+00:00', end='2027-06-30T23:59:59+00:00', occ=None)]
        files = build(recs, PARIS, NOW)
        days = sorted(p for p in files if p.count('/') == 2 and p != 'fr/paris/index.json')
        self.assertEqual((days[0], days[-1], len(days)), ('fr/paris/2026-12-20.json', 'fr/paris/2027-01-03.json', 15))
        self.assertEqual([r['id'] for r in files['fr/paris/2026-12-27.json']['events']], ['7', '9'])
        self.assertEqual([r['id'] for r in files['fr/paris/2026-12-20.json']['events']], ['9'])
        one = files['fr/paris/e/7.json']
        self.assertEqual(one['hours'], [{'d': '2026-12-27', 's': '21:00', 'e': '22:15'}])
        self.assertEqual((one['tz'], one['source']['licence'], one['b'], one['r']), ('Europe/Paris', 'ODbL 1.0', 'https://example.org/billets', 'must'))
        idx = files['fr/paris/index.json']
        self.assertEqual((idx['records'], idx['kept'], idx['left']), (4, 2, {'no place': 1, 'twice': 1}))
        self.assertEqual(idx['days']['2026-12-27'], {'n': 2, 'timed': 1})

    def test_the_first_day_is_the_citys_today(self):
        late = dt.datetime(2026, 12, 20, 23, 30, tzinfo=dt.timezone.utc)  # already the 21st in Paris
        files = build([rec(7)], PARIS, late)
        self.assertIn('fr/paris/2026-12-21.json', files)
        self.assertNotIn('fr/paris/2026-12-20.json', files)


if __name__ == '__main__':
    unittest.main()
