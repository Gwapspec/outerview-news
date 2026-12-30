"""Buenos Aires's agenda as ours (buenosaires.py): the records are the agenda's own, read 2026-12-30, shortened."""
import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buenosaires  # noqa: E402
import cityevents  # noqa: E402

FEED = next(f for f in cityevents.FEEDS if f['city'] == 'ar/buenos-aires')
NOW = dt.datetime(2026, 12, 31, 12, 0, tzinfo=dt.timezone.utc)   # a Thursday, nine in the morning in Buenos Aires
MODERNO = {'titulo': 'Museo Moderno', 'direccion': 'Av. San Juan 350', 'latitud': -34.62191438, 'longitud': -58.37052119}


def rec(nid, title, starts, tags=('Música y Shows', 'Entretenimiento'), at=MODERNO, **more):
    return {'id': 'x', 'drupalNid': nid, 'title': title, 'fechasDelEvento': starts, 'etiquetas': list(tags), 'ubicacion': at, 'acceso': 'con_entrada_paga',
            'description': '<p>Un <strong>show</strong> de tango.</p>\n', 'slug': 'un-show', 'imageUrl': 'https://buenosaires.gob.ar/x.png',
            'botonesSidebar': [{'uri': 'https://example.com/reserva', 'title': 'Reserva'}], **more}


def daily(first, n, hour='14:00:00'):
    """`n` days running from `first`, one instant a day (14:00 UTC is 11:00 in Buenos Aires)."""
    d0 = dt.date.fromisoformat(first)
    return [f'{(d0 + dt.timedelta(days=i)).isoformat()}T{hour}.000Z' for i in range(n)]


def one(r):
    return buenosaires.event_of(r, FEED, cityevents.plain)


class BuenosAires(unittest.TestCase):
    def test_an_instant_is_read_on_the_citys_wall(self):
        # The San Silvestre race: the feed says 10:30 UTC, its own table and its page say 7:30.
        self.assertEqual(buenosaires.starts_of({'fechasDelEvento': ['2026-12-31T10:30:00.000Z']}), {'2026-12-31': ['07:30']})
        # Three in the morning in London is still the evening before in Buenos Aires.
        self.assertEqual(buenosaires.starts_of({'fechasDelEvento': ['2027-01-01T02:59:00.000Z']}), {'2026-12-31': ['23:59']})

    def test_what_is_not_an_instant_is_not_read(self):
        self.assertEqual(buenosaires.starts_of({'fechasDelEvento': ['mañana', '2026-12-31T10:30:00', None, 7]}), {})
        self.assertEqual(one(rec(1, 'X', ['mañana'])), (None, 'no day'))
        self.assertEqual(one(rec(1, 'X', [])), (None, 'no day'))

    def test_a_show_keeps_every_start(self):
        e, why = one(rec(28162, 'Secreto Tango Society', ['2026-12-31T19:30:00.000Z', '2027-01-02T19:30:00.000Z', '2027-01-02T21:30:00.000Z', '2027-01-02T23:30:00.000Z']))
        self.assertIsNone(why)
        self.assertEqual(e['hours'], [('2026-12-31', '16:30', '', False), ('2027-01-02', '16:30', '', False), ('2027-01-02', '18:30', '', False), ('2027-01-02', '20:30', '', False)])
        self.assertEqual((e['id'], e['k'], e['p'], e['from'], e['to']), ('28162', ['music', 'leisure'], 'paid', '2026-12-31', '2027-01-02'))

    def test_an_exhibitions_one_hour_a_day_is_when_its_doors_open(self):
        days = [d for d in daily('2026-12-30', 12) if not d.startswith('2027-01-01')]   # shut on New Year's Day
        e, _ = one(rec(18967, 'Moderno y MetaModerno', days, tags=('Arte y cultura', 'Ferias y exposiciones')))
        self.assertEqual(e['k'], ['expo'])
        self.assertEqual(e['hours'][0], ('2026-12-30', '', '', True))
        self.assertTrue(all(h[3] for h in e['hours']))
        self.assertIsNone(cityevents.on_day(e, '2027-01-01'))     # a day the agenda does not name is not on
        self.assertEqual(cityevents.on_day(e, '2027-01-02')['s'], '')

    def test_an_hour_that_is_a_start_stays(self):
        # A short run, a workshop by its title, a daily hour in the afternoon, a daily concert in the morning.
        self.assertEqual(one(rec(2, 'Exploratorio', daily('2027-01-04', 3), tags=('Arte y cultura',)))[0]['hours'][0], ('2027-01-04', '11:00', '', False))
        self.assertEqual(one(rec(3, 'Carcajadas | Taller de esgrafiado', daily('2027-01-04', 9), tags=('Arte y cultura',)))[0]['hours'][0], ('2027-01-04', '11:00', '', False))
        self.assertEqual(one(rec(4, 'Vestir sueños', daily('2027-01-04', 9, '18:00:00'), tags=('Arte y cultura',)))[0]['hours'][0], ('2027-01-04', '15:00', '', False))
        self.assertEqual(one(rec(5, 'Conciertos del mediodía', daily('2027-01-04', 9)))[0]['hours'][0], ('2027-01-04', '11:00', '', False))

    def test_the_kinds_are_the_citys_tags_and_the_titles_own_words(self):
        self.assertEqual(one(rec(6, 'X', daily('2027-01-04', 1), tags=('Teatro​ y artes escénicas', 'Arte y cultura')))[0]['k'], ['theatre'])
        self.assertEqual(one(rec(7, 'X', daily('2027-01-04', 1), tags=('​Recorridos y visitas guiadas',)))[0]['k'], ['walk'])
        self.assertEqual(one(rec(8, 'La Alasita, la feria de los deseos', daily('2027-01-04', 1), tags=('Arte y cultura', 'Ferias y exposiciones')))[0]['k'], ['fair'])
        self.assertEqual(one(rec(9, 'Pinturas | Taller de pintura', daily('2027-01-04', 1), tags=('Verano en Buenos Aires', 'Arte y cultura')))[0]['k'], ['workshop'])
        self.assertEqual(one(rec(10, 'X', daily('2027-01-04', 1), tags=('Arte y cultura', 'Tecnología e innovación')))[0]['k'], ['other'])   # no kind is guessed
        self.assertEqual(one(rec(11, 'X', daily('2027-01-04', 1), tags=('Cine', 'Deporte', 'Gastronomía')))[0]['k'], ['film', 'sport', 'food'])

    def test_a_thing_with_no_point_or_far_away_is_left_out(self):
        self.assertEqual(one(rec(12, 'La Ruta de las Jugueterías', daily('2027-01-04', 1), at={'titulo': None, 'direccion': None, 'latitud': None, 'longitud': None})), (None, 'no place'))
        self.assertEqual(one(rec(13, 'X', daily('2027-01-04', 1), at=None)), (None, 'no place'))
        self.assertEqual(one(rec(14, 'X', daily('2027-01-04', 1), at={**MODERNO, 'latitud': -31.42, 'longitud': -64.18})), (None, 'far'))   # Córdoba
        self.assertEqual(one(rec(None, 'X', daily('2027-01-04', 1))), (None, 'no id'))
        self.assertEqual(one(rec(15, ' ', daily('2027-01-04', 1))), (None, 'no title'))

    def test_the_words_the_doors_and_no_picture(self):
        e, _ = one(rec(16, 'San  Silvestre', ['2026-12-31T10:30:00.000Z'], tags=('Deporte',), acceso='sin_costo', slug='san-silvestre'))
        self.assertEqual((e['t'], e['p'], e['pd'], e['x']), ('San Silvestre', 'free', '', 'Un show de tango.'))
        self.assertEqual((e['u'], e['b'], e['img']), ('https://linda.buenosaires.gob.ar/eventos/san-silvestre', 'https://example.com/reserva', ''))
        self.assertEqual((e['v'], e['a']), ('Museo Moderno', 'Av. San Juan 350'))
        odd, _ = one(rec(17, 'X', daily('2027-01-04', 1), slug='../x', acceso='?', botonesSidebar=[{'uri': 'javascript:alert(1)'}]))
        self.assertEqual((odd['u'], odd['b'], odd['p']), ('', '', ''))

    def test_the_files_a_day_and_a_thing(self):
        files = cityevents.build([rec(1, 'Hoy', ['2026-12-31T23:30:00.000Z']), rec(2, 'Mañana', ['2027-01-02T00:00:00.000Z'])], FEED, NOW)
        day = files['ar/buenos-aires/2026-12-31.json']
        self.assertEqual([(r['t'], r['s']) for r in day['events']], [('Hoy', '20:30')])
        self.assertEqual([(r['t'], r['s']) for r in files['ar/buenos-aires/2027-01-01.json']['events']], [('Mañana', '21:00')])
        self.assertEqual(day['source']['licence'], 'CC BY 2.5 AR')
        self.assertEqual(files['ar/buenos-aires/e/1.json']['hours'], [{'d': '2026-12-31', 's': '20:30', 'e': ''}])
        self.assertEqual(files['ar/buenos-aires/e/1.json']['lang'], 'es')

    def test_a_city_never_published_that_cannot_be_read_does_not_stop_the_others(self):
        with tempfile.TemporaryDirectory() as last, tempfile.TemporaryDirectory() as out:
            os.makedirs(os.path.join(last, 'pt/lisbon'))
            for path, body in (('index.json', '{"cities":[]}'), ('pt/lisbon/index.json', '{"city":"pt/lisbon","name":"Lisbon","tz":"Europe/Lisbon","lat":1,"lng":2,"read":"2026-12-29T00:00:00Z","days":{}}')):
                with open(os.path.join(last, path), 'w') as f:
                    f.write(body)
            was, cityevents.OUT = cityevents.OUT, out
            try:
                os.environ['EVENTS_LAST'] = last
                self.assertTrue(cityevents.never_published('ar/buenos-aires'))
                self.assertFalse(cityevents.never_published('pt/lisbon'))
                cities, failed = [], []
                cityevents.unread(FEED, cities, failed)                                                    # new, unread: left out
                cityevents.unread(next(f for f in cityevents.FEEDS if f['city'] == 'pt/lisbon'), cities, failed)   # its last files stand
                self.assertEqual(([c['city'] for c in cities], failed), (['pt/lisbon'], []))
                os.remove(os.path.join(last, 'index.json'))                                               # no last run at hand: nobody can say
                self.assertFalse(cityevents.never_published('ar/buenos-aires'))
                cityevents.unread(FEED, cities, failed)
                self.assertEqual(failed, ['ar/buenos-aires'])
            finally:
                cityevents.OUT = was
                del os.environ['EVENTS_LAST']


if __name__ == '__main__':
    unittest.main()
