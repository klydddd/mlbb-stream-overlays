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


import json
import os

import numpy as np

from player_stats import icon_crop, is_empty_slot, CropTracker, gold_consistent, ICON_SIZE


def solid(bgr, size=40):
    return np.full((size, size, 3), bgr, np.uint8)


class CropTest(unittest.TestCase):
    def test_icon_crop_is_round(self):
        out = icon_crop(solid((0, 0, 255)))
        self.assertEqual(out.shape, (ICON_SIZE, ICON_SIZE, 4))
        self.assertEqual(out[0, 0, 3], 0)
        self.assertEqual(out[ICON_SIZE // 2, ICON_SIZE // 2, 3], 255)

    def test_empty_slot(self):
        self.assertTrue(is_empty_slot(solid((10, 10, 10))))
        self.assertFalse(is_empty_slot(solid((40, 120, 200))))

    def test_crop_accepted_after_three_same_reads(self):
        t = CropTracker()
        a = solid((40, 120, 200))
        self.assertEqual([t.feed(a) for _ in range(3)], [False, False, True])
        self.assertTrue(t.known and t.dirty and t.value.startswith("data:image/webp"))
        self.assertFalse(t.feed(a))

    def test_flicker_never_accepted(self):  # cooldown sweep
        t = CropTracker()
        a, b = solid((40, 120, 200)), solid((200, 40, 40))
        self.assertFalse(any(t.feed(x) for x in [a, b] * 4))

    def test_empty_slot_value_is_none(self):
        t = CropTracker()
        for _ in range(3):
            t.feed(solid((5, 5, 5)))
        self.assertTrue(t.known)
        self.assertIsNone(t.value)


class GoldTest(unittest.TestCase):
    def test_gold_consistent(self):
        self.assertTrue(gold_consistent([5130, 6161, 4344, 6476, 5351], 27_500))
        self.assertFalse(gold_consistent([5130, 6161, 4344, 6476, 9351], 27_500))
        self.assertTrue(gold_consistent([5130, None, 4344, 6476, 5351], 27_500))
        self.assertTrue(gold_consistent([5130, 6161, 4344, 6476, 5351], None))


SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ingame_samples")


class SampleFrameTest(unittest.TestCase):
    """Real frames in ingame_samples/ with their own boxes (config.json, not the operator's live
    calibration) and the values read off them by hand (truth.json)."""

    @unittest.skipUnless(os.path.exists(os.path.join(SAMPLES, "truth.json")), "no ingame_samples/truth.json yet (Task 0)")
    def test_sample_frames(self):
        import cv2
        from ingame_stats_bot import scale_player_regions, scaled_regions, crop, read_text, load_templates, parse_value
        with open(os.path.join(SAMPLES, "config.json")) as f:
            cfg = json.load(f)
        with open(os.path.join(SAMPLES, "truth.json")) as f:
            truth = json.load(f)
        templates = load_templates()
        for name, want in truth.items():
            frame = cv2.imread(os.path.join(SAMPLES, name))
            regions = {**scaled_regions(cfg, frame), **scale_player_regions(cfg, frame)}

            def read(key):
                r = regions[key]
                return read_text(crop(frame, r["box"]), r["channel"], templates)[0]

            if "clock" in want:
                with self.subTest(frame=name, box="clock"):
                    self.assertEqual(parse_clock(read("clock")), want["clock"])
            for side, stats in want.get("top", {}).items():
                for stat, value in stats.items():
                    with self.subTest(frame=name, box=f"{side}-{stat}"):
                        self.assertEqual(parse_value(read(f"{side}-{stat}"), stat), value)
            for row, vals in want.items():
                if not isinstance(vals, dict) or "empty_items" not in vals:
                    continue
                with self.subTest(frame=name, box=f"{row}-gold"):
                    self.assertEqual(parse_value(read(f"{row}-gold"), "gold"), vals["gold"])
                with self.subTest(frame=name, box=f"{row}-kda"):
                    # a KDA half covered (e.g. by an item icon) must read as nothing, never as wrong numbers
                    want_kda = None if vals.get("kda_hidden") else (vals["k"], vals["d"], vals["a"])
                    self.assertEqual(parse_kda(read(f"{row}-kda")), want_kda)
                for slot in range(1, 7):
                    with self.subTest(frame=name, row=row, slot=slot):
                        box = regions[f"{row}-item-{slot}"]["box"]
                        self.assertEqual(is_empty_slot(crop(frame, box)), slot in vals["empty_items"])


from player_stats import players_message


class MessageTest(unittest.TestCase):
    def test_partial_then_full(self):
        t = CropTracker()
        for _ in range(3):
            t.feed(solid((40, 120, 200)))
        crops = {"blue-1-item-1": t, "blue-1-item-2": CropTracker()}
        values = {"blue-1": {"gold": 5130, "k": 2, "d": 1, "a": 3}}
        msg = players_message(542, values, crops, full=False)
        self.assertEqual(msg["type"], "ingame-players")
        self.assertEqual(msg["players"], [{"side": "blue", "row": 1, "gold": 5130, "k": 2, "d": 1, "a": 3}])
        self.assertEqual(list(msg["crops"]), ["blue-1-item-1"])
        self.assertEqual(players_message(542, values, crops, full=False)["crops"], {})
        self.assertEqual(list(players_message(542, values, crops, full=True)["crops"]), ["blue-1-item-1"])


from types import SimpleNamespace

from player_stats import player_values


class PlayerValuesTest(unittest.TestCase):
    def test_only_confirmed_values_by_row(self):
        tr = {"clock": SimpleNamespace(value=542), "blue-1-gold": SimpleNamespace(value=5130),
              "blue-1-k": SimpleNamespace(value=2), "blue-1-d": SimpleNamespace(value=None),
              "red-5-a": SimpleNamespace(value=0)}
        self.assertEqual(player_values(tr), {"blue-1": {"gold": 5130, "k": 2}, "red-5": {"a": 0}})
