import json
import os
import unittest

import cv2
import numpy as np

from icon_match import HALVES, IconMatcher, Voter, load_icons, read_frame, screen_up

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "..", "postgame_samples")
ICONS = os.path.join(HERE, "..", "..", "frontend", "Assets", "icons")
HAVE_ICONS = os.path.isdir(os.path.join(ICONS, "heroes"))


def blank_read(hero=None, items=None):
    return {f"{h}-{r}": {"hero": hero, "items": list(items or [None] * 6)} for h in HALVES for r in range(1, 6)}


class VoterTest(unittest.TestCase):
    def test_majority_and_unknowns(self):
        v = Voter()
        for hero, item in (("a", "?"), ("a", "?"), (None, "x")):
            v.feed(blank_read(hero, [item, "?", None, None, None, None]))
        res = v.result()["left-1"]
        self.assertEqual(res["hero"], "a")
        self.assertEqual(res["items"][0], "x")
        self.assertEqual(res["items"][1], "?")
        self.assertIsNone(res["items"][2])

    def test_empty_beats_unknown(self):
        v = Voter()
        for item in ("?", None, "?"):
            v.feed(blank_read("a", [item] * 6))
        self.assertIsNone(v.result()["left-1"]["items"][0])


@unittest.skipUnless(HAVE_ICONS, "no frontend/Assets/icons (run fetch_icons.py)")
class FrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.heroes = IconMatcher(load_icons(os.path.join(ICONS, "heroes")))
        cls.items = IconMatcher(load_icons(os.path.join(ICONS, "items")))
        with open(os.path.join(SAMPLES, "config.json")) as f:
            cls.config = json.load(f)

    def test_screen_not_up_on_blank(self):
        frame = np.zeros((376, 815, 3), np.uint8)
        self.assertFalse(screen_up(read_frame(frame, self.config["2.png"], self.heroes, self.items)))

    def test_flat_slots_are_empty_and_covered_slots_unknown(self):
        f1 = cv2.imread(os.path.join(SAMPLES, "1.png"))
        f2 = cv2.imread(os.path.join(SAMPLES, "2.png"))
        self.assertIsNone(read_frame(f1, self.config["1.png"], self.heroes, self.items)["left-3"]["items"][5])
        read2 = read_frame(f2, self.config["2.png"], self.heroes, self.items)
        self.assertIsNone(read2["left-1"]["items"][5])
        self.assertEqual(read2["left-5"]["items"][3], "?")  # under the "Great game!" bubble

    def test_samples_match_truth(self):
        # truth.json: the operator-confirmed reads ({"items": {"slot n": slug or null for empty}}).
        # Never a different slug; at most 2 slots per sample may fall back to "?" / no hero.
        with open(os.path.join(SAMPLES, "truth.json")) as f:
            truth = json.load(f)
        for name, rows in truth.items():
            read = read_frame(cv2.imread(os.path.join(SAMPLES, name)), self.config[name], self.heroes, self.items)
            unsure = 0
            for key, t in rows.items():
                if "hero" in t:
                    got = read[key]["hero"]
                    unsure += got is None
                    self.assertIn(got, (t["hero"], None), f"{name} {key} hero")
                for n, want in t.get("items", {}).items():
                    got = read[key]["items"][int(n) - 1]
                    unsure += got == "?"
                    self.assertIn(got, (want, "?"), f"{name} {key} item {n}")
            self.assertLessEqual(unsure, 2, name)

    def test_screen_up_on_every_sample(self):
        for name, regions in self.config.items():
            frame = cv2.imread(os.path.join(SAMPLES, name))
            self.assertTrue(screen_up(read_frame(frame, regions, self.heroes, self.items)), name)


if __name__ == "__main__":
    unittest.main()
