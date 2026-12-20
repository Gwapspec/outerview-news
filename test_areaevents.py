#!/usr/bin/env python3
"""python3 -I test_areaevents.py   A country's calendar of many agendas, placed by the point (areaevents.py)."""
import datetime as dt
import json
import os
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from areaevents import AREAS, DAY_CAP, LEFT_OUT, REACH_KM, build, cell_of, cells_of, centre_of, day_of, event_of, local, on_day, price_of, reserve_of, seller_kind  # noqa: E402
from cityevents import KIND_ORDER, km, name_words, one_each, one_thing  # noqa: E402

OA = AREAS[0]
NOW = dt.datetime(2026, 12, 20, 8, 50, tzinfo=dt.timezone.utc)  # 09:50 in Paris
FIRST, LAST = '2026-12-20', '2027-01-03'
LYON = (45.764, 4.8357)


def rec(i, title='Guignol et les lutins', agenda='1681273', lat=LYON[0], lon=LYON[1], country='FR', status=1, mode=1, keywords=None, cond='',
        timings=None, link='https://www.example.org/billets', **more):
    """A record in the feed's own shape (the fields the job asks for), as the feed wrote them on 2026-12-20."""
    timings = timings if timings is not None else [{'begin': '2026-12-20T11:00:00+01:00', 'end': '2026-12-20T13:00:00+01:00', 'availability': [{'status': 'available'}]}]
    return {'uid': str(i), 'canonicalurl': f'https://openagenda.com/x/events/e-{i}', 'title_fr': title, 'description_fr': 'Un spectacle <b>de saison</b>.',
            'conditions_fr': cond, 'keywords_fr': keywords, 'updatedat': '2026-12-11T01:51:45+00:00',
            'firstdate_begin': '2026-12-12T14:00:00+00:00', 'lastdate_end': '2027-01-03T16:00:00+00:00', 'timings': json.dumps(timings),
            'location_coordinates': {'lat': lat, 'lon': lon}, 'location_name': 'Théâtre  La Maison de Guignol', 'location_address': '2 montée du Gourguillon, 69005, LYON',
            'location_countrycode': country, 'attendancemode': json.dumps({'id': mode}), 'status': json.dumps({'id': status}),
            'originagenda_title': 'Fnac Spectacles', 'originagenda_uid': agenda, 'registration': json.dumps([{'type': 'phone', 'value': '0102030405'}, {'type': 'link', 'value': link}]), **more}


def ev(r):
    return event_of(r, OA, FIRST, LAST)


class Squares(unittest.TestCase):
    def test_a_point_is_in_one_square_and_the_square_has_a_centre(self):
        iy, ix = cell_of(*LYON)
        self.assertEqual((iy, ix), (678, 616))
        c = centre_of(iy, ix)
        self.assertLess(abs(c[0] - LYON[0]), 0.1001)
        self.assertLess(abs(c[1] - LYON[1]), 0.1501)

    def test_a_thing_is_written_in_every_square_whose_centre_is_near(self):
        got = cells_of(*LYON)
        self.assertIn(cell_of(*LYON), got)
        self.assertGreaterEqual(len(got), 4)
        for iy, ix in got:
            self.assertLessEqual(km(LYON[0], LYON[1], *centre_of(iy, ix)), REACH_KM)
        # A reader anywhere in a square is within reach of everything a few kilometres from them: its own centre
        # is never further than the reach.
        for lat, lng in ((41.0001, -5.5999), (51.5999, 10.5999), (45.8, 4.8), (46.2044, 6.1432)):
            self.assertIn(cell_of(lat, lng), cells_of(lat, lng))


class Clock(unittest.TestCase):
    def test_a_true_moment_becomes_the_hour_on_the_wall_in_paris(self):
        tz = ZoneInfo('Europe/Paris')
        self.assertEqual(local('2026-12-12T17:00:00+01:00', tz), ('2026-12-12', '17:00'))
        self.assertEqual(local('2026-12-12T16:00:00Z', tz), ('2026-12-12', '17:00'))
        self.assertEqual(local('2026-12-12T16:00:00+00:00', tz), ('2026-12-12', '17:00'))
        self.assertEqual(local('2027-07-01T20:30:00+02:00', tz), ('2027-07-01', '20:30'))
        self.assertEqual(local('2026-12-12T23:30:00-04:00', tz), ('2026-12-13', '04:30'))  # written on another wall
        self.assertIsNone(local('2026-12-12T17:00:00', tz))  # no offset: not a moment
        self.assertIsNone(local('nonsense', tz))
        self.assertIsNone(local(None, tz))


class Words(unittest.TestCase):
    def test_the_price_word(self):
        self.assertEqual(price_of('Gratuit'), 'free')
        self.assertEqual(price_of('Entrée libre et gratuite'), 'free')
        self.assertEqual(price_of('Place Standard 7 € · Place PMR 7 €'), 'paid')
        self.assertEqual(price_of('Stage payant, tarif et inscription sur le site'), 'paid')
        self.assertEqual(price_of('14€ tarif plein. Gratuit : -18 ans'), 'cond')
        self.assertEqual(price_of('Sur inscription'), '')
        self.assertEqual(price_of(''), '')

    def test_whether_it_is_booked(self):
        self.assertEqual(reserve_of('Sur réservation', False), 'must')
        self.assertEqual(reserve_of('Gratuit, sur inscription', False), 'must')
        self.assertEqual(reserve_of('Inscription obligatoire', False), 'must')
        self.assertEqual(reserve_of('Réservation conseillée', False), 'should')
        self.assertEqual(reserve_of('Entrée libre', False), '')
        self.assertEqual(reserve_of('', True), 'must')  # a ticket seller's row


class Event(unittest.TestCase):
    def test_what_a_ticket_sellers_row_is(self):
        """Each case is a row of the feed of 2026-12-20, as its seller wrote it."""
        fnac, shotgun, seetickets = '1681273', '9969608', '9364747'
        for want, agenda, title, place, about in (
            ('night', shotgun, 'X-MAS PARTY - SAMEDI 19/12/2026', 'Les Tanzmatten', ''),
            ('sport', seetickets, 'LDLC ASVEL - NANTERRE', 'Astroballe', '[b]Betclic ELITE[/b] [b]Ouverture des portes[/b] : 1H30 avant le début du match'),
            ('sport', fnac, 'Lou Rugby - Saison 2026/2027', 'Matmut Stadium', ''),
            ('sport', fnac, 'CHAMPAGNE BASKET/ NANTES', 'Palais des sports Pierre de Coubertin', ''),
            ('expo', fnac, 'Exposition Belmondo, le Magnifique - Visite Guidée', 'La Cinémathèque française', ''),
            ('expo', fnac, 'Éternel Tintoret', 'Musée Jacquemart-André', ''),
            ('expo', fnac, 'Collection Permanente - Musée de la Musique', 'Cité de la Musique', ''),
            ('leisure', fnac, 'Disneyland Paris 1 Jour - 2 Parcs Daté', 'Disneyland Paris', ''),
            ('leisure', fnac, 'Parc Astérix - Billet Futé', 'Parc Astérix', ''),
            ('leisure', fnac, "Jardin d'Acclimatation - Pass Daté", "Jardin d'Acclimatation", ''),
            ('leisure', fnac, "Entrée - Cité de l'Economie", 'Citéco', ''),
            ('show', fnac, 'Guignol et les lutins', 'Théâtre La Maison de Guignol', 'Un spectacle de saison.'),
            # A place's name is not a title's word, and "Date" is not "daté".
            ('show', fnac, 'Ovo - Cirque du Soleil - Tournée', 'Arena Futuroscope', ''),
            ('show', fnac, 'Terre des Tolawa', 'PARC DES EXPOSITIONS', ''),
            ('show', seetickets, 'Chants de Noël', 'Auditorium du Musée', ''),
            ('show', fnac, 'Blind Date - Théâtre Saint-Georges, Paris', 'Théâtre Saint-Georges', ''),
            ('show', fnac, "Simon Noëns - Dernières Dates Avant l'Olympia", 'Le Spotlight', ''),
            ('show', fnac, 'Cabaret Cirque Acte IX Repas Spectacle', 'CHAPITEAU BAROQUE', 'Un match de football imaginaire, plus loin dans la soirée.' * 10),
        ):
            self.assertEqual(seller_kind(agenda, title, place, about), want, title)
        # In a row: the seller's word; a keyword of ours comes first; another agenda's row with no keyword has no word.
        self.assertEqual(ev(rec(1, title='LDLC ASVEL - Saison 2026/2027'))[0]['k'], ['sport'])
        self.assertEqual(ev(rec(2, title='Phantom : ORGANÏK', agenda='9969608'))[0]['k'], ['night'])
        self.assertEqual(ev(rec(3, title='OpenMic', agenda='9969608', keywords=['jazz']))[0]['k'], ['music'])
        self.assertEqual(ev(rec(4, title='Disneyland Paris - Billet Daté 2 Jours / 2 Parcs', agenda='55'))[0]['k'], ['other'])

    def test_a_ticket_sellers_show(self):
        e, why = ev(rec(7))
        self.assertIsNone(why)
        self.assertEqual((e['id'], e['t'], e['k'], e['r']), ('7', 'Guignol et les lutins', ['show'], 'must'))
        self.assertEqual((e['v'], e['a']), ('Théâtre La Maison de Guignol', '2 montée du Gourguillon, 69005, LYON'))
        self.assertEqual((e['x'], e['u'], e['b']), ('Un spectacle de saison.', 'https://openagenda.com/x/events/e-7', 'https://www.example.org/billets'))
        self.assertEqual((e['from'], e['to'], e['ag']), ('2026-12-12', '2027-01-03', 'Fnac Spectacles'))
        self.assertEqual(e['hours'], [('2026-12-20', '11:00', '13:00', False, False)])
        self.assertNotIn('img', e)  # no picture is kept at all

    def test_what_is_left_out_says_why(self):
        for agenda, why in LEFT_OUT.items():
            self.assertEqual(ev(rec(1, agenda=agenda))[1], f'agenda: {why}')
        self.assertEqual(ev(rec(1, title='  '))[1], 'no title')
        self.assertEqual(ev(rec(1, status=6))[1], 'cancelled')
        self.assertEqual(ev(rec(1, mode=2))[1], 'online only')
        self.assertEqual(ev(rec(1, lat=0.0, lon=0.0))[1], 'no place')
        self.assertEqual(ev(rec(1, lat=14.6, lon=-61.0, country='MQ'))[1], 'elsewhere')   # Martinique: another wall
        self.assertEqual(ev(rec(1, lat=51.5, lon=-0.12, country='GB'))[1], 'elsewhere')   # London
        self.assertEqual(ev(rec(1, lat=-21.1, lon=55.5, country='FR'))[1], 'elsewhere')   # written FR, far from the mainland
        self.assertEqual(ev(rec(1, timings=[{'begin': '2027-02-01T11:00:00+01:00', 'end': '2027-02-01T13:00:00+01:00'}]))[1], 'not in the window')
        self.assertEqual(ev(rec(1, timings=[]))[1], 'not in the window')
        self.assertEqual(ev(rec('a b'))[1], 'no id')

    def test_the_neighbours_on_the_same_clock_are_kept(self):
        self.assertIsNone(ev(rec(1, lat=46.2044, lon=6.1432, country='CH'))[1])   # Geneva
        self.assertIsNone(ev(rec(1, lat=50.85, lon=4.35, country='BE'))[1])       # Brussels

    def test_a_kind_is_the_agendas_own_plain_word_or_none(self):
        self.assertEqual(ev(rec(1, agenda='55', keywords=['Exposition', 'LIC. 2-1005158']))[0]['k'], ['expo'])
        self.assertEqual(ev(rec(1, agenda='55', keywords=['jeune public', 'Théâtre']))[0]['k'], ['theatre', 'kids'])
        self.assertEqual(ev(rec(1, agenda='55', keywords=['célébration']))[0]['k'], ['other'])
        self.assertEqual(ev(rec(1, agenda='55', keywords=None))[0]['k'], ['other'])
        self.assertEqual(ev(rec(1, keywords=['humour']))[0]['k'], ['comedy'])   # a ticket seller's row with a plainer word
        for k in ('show', 'other'):
            self.assertIn(k, KIND_ORDER)

    def test_only_a_ticket_seller_or_the_agendas_words_make_it_booked(self):
        self.assertEqual(ev(rec(1, agenda='55'))[0]['r'], '')
        self.assertEqual(ev(rec(1, agenda='55', cond='Gratuit, sur inscription'))[0]['r'], 'must')
        self.assertEqual(ev(rec(1, agenda='55', cond='Gratuit, sur inscription'))[0]['p'], 'free')

    def test_a_link_that_is_not_https_is_not_kept(self):
        e, _ = ev(rec(1, link='http://example.org/x', canonicalurl='javascript:alert(1)'))
        self.assertEqual((e['b'], e['u']), ('', ''))

    def test_sold_out(self):
        t = [{'begin': '2026-12-20T11:00:00+01:00', 'end': '2026-12-20T13:00:00+01:00', 'availability': [{'status': 'soldOut'}]},
             {'begin': '2026-12-20T15:00:00+01:00', 'end': '2026-12-20T17:00:00+01:00', 'availability': [{'status': 'available'}]},
             {'begin': '2026-12-21T15:00:00+01:00', 'end': '2026-12-21T17:00:00+01:00', 'availability': [{'status': 'soldOut'}]}]
        e, _ = ev(rec(1, timings=t))
        self.assertEqual(on_day(e, '2026-12-20'), {'s': '11:00', 'e': '13:00', 'more': 1, 'so': False, 's2': '15:00', 'e2': '17:00'})  # one hour of the day is still open
        # By the clock of an afternoon's run the sold-out morning is over: the day's row is the afternoon's, with seats.
        self.assertEqual(on_day(e, '2026-12-20', '13:20'), {'s': '15:00', 'e': '17:00', 'more': 0, 'so': False})
        self.assertIsNone(on_day(e, '2026-12-20', '19:20'))
        self.assertEqual(on_day(e, '2026-12-21'), {'s': '15:00', 'e': '17:00', 'more': 0, 'so': True})
        self.assertIsNone(on_day(e, '2026-12-22'))
        full, _ = ev(rec(2, status=5))  # the agenda says the whole thing is full
        self.assertTrue(on_day(full, '2026-12-20')['so'])

    def test_a_whole_day(self):
        e, _ = ev(rec(1, timings=[{'begin': '2026-12-21T00:00:00+01:00', 'end': '2026-12-21T23:59:00+01:00'}]))
        self.assertEqual(on_day(e, '2026-12-21'), {'s': '', 'e': '', 'more': 0, 'so': False})


class Files(unittest.TestCase):
    def test_a_busy_day_keeps_the_cap_and_says_how_many_there_were(self):
        events = [ev(rec(i, title=f'Spectacle {i}', agenda='55' if i % 3 else '1681273', keywords=['concert'] if i % 5 == 0 else None))[0] for i in range(1, 151)]
        d = day_of(events, '2026-12-20')
        self.assertEqual((d['n'], len(d['events'])), (150, DAY_CAP))
        self.assertEqual(sum(d['by'].values()), 150)
        self.assertEqual({r['k'][0] for r in d['events']}, {'music', 'show', 'other'})  # taken in turn: no kind fills the list
        self.assertIsNone(day_of(events, '2026-12-25'))

    def test_a_busy_day_keeps_its_evening(self):
        def at(i, hh):
            return [{'begin': f'2026-12-20T{hh:02d}:00:00+01:00', 'end': f'2026-12-20T{hh + 2:02d}:00:00+01:00'}]
        events = [ev(rec(i, title=f'Spectacle {i}', agenda='1681273', timings=at(i, 9 + i % 3)))[0] for i in range(1, 301)] + [ev(rec(i, title=f'Spectacle {i}', agenda='1681273', timings=at(i, 19 + i % 2)))[0] for i in range(301, 401)]
        d = day_of(events, '2026-12-20')
        self.assertEqual((d['n'], len(d['events'])), (400, DAY_CAP))
        self.assertGreaterEqual(len([r for r in d['events'] if r['s'] >= '17:00']), DAY_CAP // 2 - 1)  # by hour alone: none
        # By the evening's run the morning is over: the day counts and keeps what is still ahead.
        late = day_of(events, '2026-12-20', '19:20')
        self.assertEqual((late['n'], len(late['events'])), (100, DAY_CAP))
        self.assertTrue(all(r['s'] >= '19:00' for r in late['events']))

    def test_a_thing_listed_twice_is_one_row(self):
        # As read on 2026-12-20: a museum's visit four times in its own agenda; one show from two ticket sellers,
        # a few metres apart, one in capitals; two exhibitions of one artist in one gallery, which are two.
        at17 = [{'begin': '2026-12-20T17:00:00+01:00', 'end': '2026-12-20T19:00:00+01:00'}]
        whole = [{'begin': '2026-12-20T00:00:00+01:00', 'end': '2026-12-20T23:59:00+01:00'}]
        visit = [ev(rec(i, title='Main dans la main', agenda='55', link='http://no'))[0] for i in (11, 12, 13, 14)]
        sellers = [ev(rec(21, title='CHANTAL LADESOU', agenda='9364747', timings=at17))[0], ev(rec(22, title='Chantal Ladesou - Forever', agenda='1681273', timings=at17, lat=LYON[0] + 0.0003, lon=LYON[1] + 0.0009))[0]]
        other_hour = ev(rec(23, title='Chantal Ladesou - Forever', timings=[{'begin': '2026-12-20T20:30:00+01:00', 'end': '2026-12-20T22:00:00+01:00'}]))[0]
        far = ev(rec(24, title='Chantal Ladesou - Forever', timings=at17, lat=LYON[0] + 0.01))[0]
        expos = [ev(rec(31, title='Exposition « Endless Landscapes » – Nicolas Clauss', agenda='55', timings=whole))[0], ev(rec(32, title='Exposition « Traverser » – Nicolas Clauss', agenda='55', timings=whole))[0],
                 ev(rec(33, title='Exposition « Traverser » – Nicolas Clauss', agenda='55', timings=whole))[0]]
        gone = set()
        d = day_of(visit + sellers + [other_hour, far] + expos, '2026-12-20', '', gone)
        self.assertEqual(sorted(r['id'] for r in d['events']), ['11', '22', '23', '24', '31', '32'])
        self.assertEqual((d['n'], d['twice']), (6, 5))  # counted once, and the five listings that went are said
        self.assertEqual(gone, {('2026-12-20', i) for i in ('12', '13', '14', '21', '33')})
        # Of two sellers' listings the one not all in capitals is kept; with a link to book before one without.
        self.assertEqual([r['t'] for r in d['events'] if r['id'] == '22'], ['Chantal Ladesou - Forever'])
        booked = day_of([ev(rec(41, title='Le Lac des Cygnes', link='http://no'))[0], ev(rec(42, title='LE LAC DES CYGNES'))[0]], '2026-12-20')
        self.assertEqual([r['id'] for r in booked['events']], ['42'])
        self.assertNotIn('twice', day_of([ev(rec(51))[0]], '2026-12-20'))

    def test_what_makes_two_listings_one_thing(self):
        a = {'id': '1', 't': 'Thomas Wiesel : Société écrans', 's': '20:00', 'la': 47.2184, 'lo': -1.5536}
        self.assertEqual(name_words('Thomas Wiesel : Société écrans'), frozenset({'thomas', 'wiesel', 'societe', 'ecrans'}))
        self.assertTrue(one_thing(a, {**a, 'id': '2', 't': 'Thomas Wiesel - Société Ecrans - Tournée'}))  # the shorter name's words are all in the longer's
        self.assertTrue(one_thing(a, {**a, 'id': '2', 't': 'THOMAS WIESEL'}))
        self.assertFalse(one_thing(a, {**a, 'id': '2', 't': 'Thomas'}))  # one word is not a name to merge on
        self.assertFalse(one_thing(a, {**a, 'id': '2', 't': 'Thomas Wiesel', 's': '21:00'}))  # another hour is another show
        self.assertFalse(one_thing(a, {**a, 'id': '2', 't': 'Thomas Wiesel', 'la': 47.2204}))  # 220 m away is another place
        self.assertFalse(one_thing({**a, 't': 'Atelier 1'}, {**a, 't': 'Atelier 2'}))  # a number tells two apart
        self.assertTrue(one_thing({**a, 't': '冬の音楽会'}, {**a, 't': '冬の音楽会'}))  # another script: its exact words only
        self.assertFalse(one_thing({**a, 't': '冬の音楽会'}, {**a, 't': '春の音楽会'}))
        # With no hour (an exhibition running for days) only the same words are one thing.
        self.assertFalse(one_thing({'t': 'Expo Picasso', 'la': 1, 'lo': 1}, {'t': 'Expo Picasso - visite guidée', 'la': 1, 'lo': 1}))
        self.assertTrue(one_thing({'t': 'Expo  Picasso', 'la': 1, 'lo': 1}, {'t': 'expo picasso', 'la': 1, 'lo': 1}))
        rows = [{'id': 'b', 't': 'X Y', 's': '10:00', 'la': 1, 'lo': 1, 'k': ['other']}, {'id': 'a', 't': 'X Y', 's': '10:00', 'la': 1, 'lo': 1, 'k': ['other']}]
        self.assertEqual(one_each(rows, lambda r: r['id']), ([rows[1]], ['b']))

    def test_the_files_of_a_run(self):
        records = [rec(1), rec(2, agenda='8276243'), rec(3, lat=47.2184, lon=-1.5536, agenda='55', keywords=['exposition'], cond='Entrée libre'), rec(1)]
        files = build(records, OA, NOW)
        idx = files['fr/openagenda/index.json']
        self.assertEqual((idx['records'], idx['things'], idx['kept'], idx['agendas'], idx['listed_twice']), (4, 2, 2, 2, 0))
        self.assertEqual(idx['left'], {"agenda: a dating service's meetups": 1, 'twice': 1})
        self.assertEqual(idx['source']['licence'], 'Licence Ouverte 1.0')
        lyon = '%d_%d' % cell_of(*LYON)
        self.assertIn(lyon, idx['cells'])
        self.assertEqual(sorted(idx['cells']), idx['cells'])
        square = files[f'fr/openagenda/c/{lyon}.json']
        self.assertEqual((square['city'], square['cell'], square['tz'], square['read']), ('fr/openagenda', lyon, 'Europe/Paris', '2026-12-20T08:50:00Z'))
        self.assertEqual(list(square['days']), ['2026-12-20'])  # only the days with something on
        row = square['days']['2026-12-20']['events'][0]
        self.assertEqual(row, {'id': '1', 't': 'Guignol et les lutins', 'k': ['show'], 's': '11:00', 'e': '13:00', 'v': 'Théâtre La Maison de Guignol', 'la': 45.764, 'lo': 4.8357, 'p': ''})
        one = files['fr/openagenda/e/3.json']
        self.assertEqual((one['city'], one['id'], one['k'], one['p'], one['ag'], one['lang']), ('fr/openagenda', '3', ['expo'], 'free', 'Fnac Spectacles', 'fr'))
        self.assertEqual(one['hours'], [{'d': '2026-12-20', 's': '11:00', 'e': '13:00'}])
        self.assertNotIn('fr/openagenda/e/2.json', files)
        # Every square a thing is written in is one whose reader could be near it.
        for path in files:
            if '/c/' in path:
                iy, ix = (int(x) for x in path.rsplit('/', 1)[1][:-5].split('_'))
                for d in files[path]['days'].values():
                    for r in d['events']:
                        self.assertLessEqual(km(r['la'], r['lo'], *centre_of(iy, ix)), REACH_KM)


if __name__ == '__main__':
    unittest.main()
