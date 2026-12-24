"""Lisbon's calendar as ours (lisbon.py): the records are the calendar's own, read 2026-12-24, shortened."""
import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cityevents  # noqa: E402
import lisbon  # noqa: E402

FEED = next(f for f in cityevents.FEEDS if f['city'] == 'pt/lisbon')
NOW = dt.datetime(2026, 12, 24, 10, 0, tzinfo=dt.timezone.utc)   # a Thursday, ten in the morning in Lisbon


def rec(i, title, days, times, room='Capitólio', kinds=('música',), **more):
    return {'id': i, 'title': {'rendered': title}, 'occurences': days, 'string_times': times, 'venue': {'x': {'name': room}} if room else [],
            'categories_name_list': {k: {'name': k} for k in kinds}, 'price_cat': 'value', 'price_val': '', 'description': ['Um concerto.'], 'link': 'https://www.agendalx.pt/events/event/x/',
            'featured_media_large': 'https://www.agendalx.pt/x.jpg', **more}


def one(r):
    return lisbon.event_of(r, FEED, cityevents.plain)


class Lisbon(unittest.TestCase):
    def test_hours_by_the_day_of_the_week(self):
        self.assertEqual(lisbon.times_of('qua: 21h; sáb: 17h, 21h; dom: 16h30'), {'qua': [('21:00', '')], 'sáb': [('17:00', ''), ('21:00', '')], 'dom': [('16:30', '')]})
        self.assertEqual(lisbon.times_of('seg: 12h-17h; ter: 9h-17h30'), {'seg': [('12:00', '17:00')], 'ter': [('09:00', '17:30')]})
        self.assertEqual(lisbon.times_of('qui: A partir das 21h30'), {'qui': [('21:30', '')]})
        self.assertEqual(lisbon.times_of('sáb: 21h*; dom: (último do mês) 10h30'), {'sáb': [('21:00', '')], 'dom': [('10:30', '')]})
        self.assertEqual(lisbon.times_of('sáb: 1.º do mês: 10h-11h, 11h30-12h30'), {'sáb': [('10:00', '11:00'), ('11:30', '12:30')]})
        self.assertEqual(lisbon.times_of('dom: 1.º do mês, às 16h'), {'dom': [('16:00', '')]})
        self.assertEqual(lisbon.times_of('23h45'), {'': [('23:45', '')]})

    def test_an_hour_not_written_as_one_is_none(self):
        for t in ('vários horários', '', None, 'sex: 20', '25h', 'manhã'):
            self.assertEqual(lisbon.times_of(t), {})

    def test_only_the_days_named(self):
        e, why = one(rec(1, 'The Legendary Tigerman', ['2026-12-25', '2026-12-26'], 'sex: 23h; sáb: 23h', 'Galeria Zé dos Bois'))
        self.assertIsNone(why)
        self.assertEqual(e['hours'], [('2026-12-25', '23:00', '', False), ('2026-12-26', '23:00', '', False)])
        self.assertEqual((e['k'], e['p'], e['from'], e['to']), (['music'], 'paid', '2026-12-25', '2026-12-26'))
        self.assertTrue(38.70 < e['la'] < 38.72 and -9.15 < e['lo'] < -9.14)

    def test_a_day_with_no_hour_of_its_own_is_on_all_day(self):
        e, _ = one(rec(2, 'Exposição', ['2026-12-24', '2026-12-26'], 'vários horários', kinds=('artes',)))
        self.assertEqual(e['hours'], [('2026-12-24', '', '', True), ('2026-12-26', '', '', True)])
        self.assertIsNone(cityevents.on_day(e, '2026-12-25'))   # shut on Christmas Day: not on
        self.assertEqual(cityevents.on_day(e, '2026-12-26')['s'], '')

    def test_a_room_with_no_point_is_left_out_not_guessed(self):
        self.assertEqual(one(rec(3, 'X', ['2026-12-25'], '21h', 'Uma sala desconhecida')), (None, 'no place'))
        self.assertEqual(one(rec(4, 'X', ['2026-12-25'], '21h', None)), (None, 'no place'))
        self.assertEqual(one(rec(5, 'X', [], '21h')), (None, 'no day'))

    def test_a_picture_with_no_credit_is_not_kept_and_a_stand_up_night_is_comedy(self):
        e, _ = one(rec(6, 'Noite &#8211; Stand Up', ['2026-12-25'], '21h30', kinds=('teatro', 'stand up comedy')))
        self.assertEqual((e['img'], e['k'], e['t']), ('', ['comedy', 'theatre'], 'Noite – Stand Up'))
        self.assertEqual(one(rec(7, 'X', ['2026-12-25'], '21h', kinds=('ciências',)))[0]['k'], ['other'])

    def test_the_price_as_the_calendar_packs_it(self):
        self.assertEqual(lisbon.price_line({'price_val': 'a:1:{i:0;a:2:{s:5:"value";s:4:"3,20";s:11:"description";s:39:"por sessão (ver descontos aplicáveis)";}}'}), '3,20 € · por sessão (ver descontos aplicáveis)')
        self.assertEqual(lisbon.price_line({'price_val': ''}), '')

    def test_every_room_is_in_lisbon(self):
        for name, (la, lo) in lisbon.venues().items():
            self.assertLess(cityevents.km(la, lo, FEED['lat'], FEED['lng']), 15, name)

    def test_the_files_a_day_and_a_thing(self):
        files = cityevents.build([rec(1, 'Hoje', ['2026-12-24'], 'qui: 21h'), rec(2, 'Amanhã', ['2026-12-25'], '20h')], FEED, NOW)
        day = files['pt/lisbon/2026-12-24.json']
        self.assertEqual([(r['t'], r['s']) for r in day['events']], [('Hoje', '21:00')])
        self.assertEqual(day['source']['licence'], 'CC BY 4.0')
        self.assertEqual(files['pt/lisbon/e/1.json']['hours'], [{'d': '2026-12-24', 's': '21:00', 'e': ''}])

    def test_a_city_that_does_not_answer_keeps_its_last_files(self):
        with tempfile.TemporaryDirectory() as last, tempfile.TemporaryDirectory() as out:
            os.makedirs(os.path.join(last, 'pt/lisbon'))
            with open(os.path.join(last, 'pt/lisbon/index.json'), 'w') as f:
                f.write('{"city":"pt/lisbon","name":"Lisbon","tz":"Europe/Lisbon","lat":1,"lng":2,"read":"2026-12-23T00:00:00Z","days":{}}')
            was, cityevents.OUT = cityevents.OUT, out
            try:
                os.environ['EVENTS_LAST'] = last
                self.assertEqual(cityevents.last_run('pt/lisbon')['read'], '2026-12-23T00:00:00Z')
                self.assertTrue(os.path.isfile(os.path.join(out, 'pt/lisbon/index.json')))
                self.assertIsNone(cityevents.last_run('fr/paris'))   # nothing kept: the run says it failed
            finally:
                cityevents.OUT = was
                del os.environ['EVENTS_LAST']


if __name__ == '__main__':
    unittest.main()
