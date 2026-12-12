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


from player_stats import grid_rows


class GridTest(unittest.TestCase):
    def test_rows_are_interpolated(self):
        first = {"portrait": [100, 600, 40, 40], "gold": [150, 610, 60, 20]}
        rows = grid_rows(first, last_anchor=[100, 800, 40, 40], anchor="portrait")
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0], first)
        self.assertEqual(rows[2]["gold"], [150, 710, 60, 20])
        self.assertEqual(rows[4]["portrait"], [100, 800, 40, 40])

    def test_scaled_player_regions(self):  # Review Focus 1
        from ingame_stats_bot import scale_player_regions
        import numpy as np
        cfg = {"frame_size": [1000, 500], "player_regions": {"blue-1-gold": {"box": [100, 50, 20, 10], "channel": "min"}}}
        out = scale_player_regions(cfg, np.zeros((1000, 2000, 3), np.uint8))
        self.assertEqual(out["blue-1-gold"]["box"], (200, 100, 40, 20))
