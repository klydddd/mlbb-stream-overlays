import unittest

from player_stats import parse_kda, parse_clock


class ParseTest(unittest.TestCase):
    def test_kda(self):
        self.assertEqual(parse_kda("2/1/3"), (2, 1, 3))
        self.assertEqual(parse_kda("12/0/15"), (12, 0, 15))
        for bad in (None, "", "2/1", "2/1/3/4", "a/1/3", "123/1/1"):
            self.assertIsNone(parse_kda(bad))

    def test_clock(self):
        self.assertEqual(parse_clock("09:02"), 542)
        self.assertEqual(parse_clock("0:05"), 5)
        for bad in (None, "", "9:2", "09:60", "0902"):
            self.assertIsNone(parse_clock(bad))

    def test_clock_colon_read_as_dot(self):
        # segment() keeps only a colon's lower dot, so the reader sees "09.02"
        self.assertEqual(parse_clock("09.02"), 542)
