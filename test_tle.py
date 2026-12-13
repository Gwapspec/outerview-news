#!/usr/bin/env python3
"""python3 -I test_tle.py   The station's orbit is written only from a whole, checked set (tle.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tle import checks, parse  # noqa: E402

# CelesTrak's own answer on 2026-12-13 (the station, epoch day 346 of 2026).
GOOD = 'ISS (ZARYA)             \r\n1 25544U 98067A   26346.54933051  .00006918  00000+0  12971-3 0  9997\r\n2 25544  51.6309 137.3474 0007188 122.0842 238.0845 15.49851344599409\r\n'


class Tle(unittest.TestCase):
    def test_a_whole_set(self):
        got = parse(GOOD)
        self.assertEqual(got['name'], 'ISS (ZARYA)')
        self.assertTrue(got['line1'].startswith('1 25544U'))
        self.assertTrue(got['line2'].startswith('2 25544 '))
        self.assertEqual(len(got['line1']), 69)
        self.assertEqual(len(got['line2']), 69)

    def test_each_line_checks_itself(self):
        one, two = GOOD.splitlines()[1], GOOD.splitlines()[2]
        self.assertTrue(checks(one))
        self.assertTrue(checks(two))
        self.assertFalse(checks(one[:20] + '9' + one[21:]))  # one digit changed
        self.assertFalse(checks(one[:-1]))  # cut short

    def test_not_a_set(self):
        self.assertIsNone(parse(''))
        self.assertIsNone(parse('No GP data found'))
        self.assertIsNone(parse('<html><body>403 Forbidden</body></html>'))
        self.assertIsNone(parse(GOOD.replace('51.6309', '51.6308')))  # a changed digit fails the line's check
        self.assertIsNone(parse('\r\n'.join(GOOD.splitlines()[:2])))  # the second line is missing

    def test_another_satellite_is_not_the_station(self):
        self.assertIsNone(parse(GOOD, '20580'))


if __name__ == '__main__':
    unittest.main()
