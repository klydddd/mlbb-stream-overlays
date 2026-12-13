import json
import os
import unittest

import cv2
import numpy as np

from icon_match import PORTRAIT_MIDDLE, PORTRAIT_ZOOMS, UNKNOWN, HALVES, IconMatcher, PostgameReader, Voter, _name, assign_rows, crop_from_data_url, load_icons, read_frame, screen_up
from player_stats import NameOCR, icon_crop, to_data_url

try:
    import rapidocr_onnxruntime  # noqa: F401
    HAVE_OCR = True
except ImportError:
    HAVE_OCR = False
NO_TEXT = {"name": None, "k": None, "d": None, "a": None, "gold": None}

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

    def test_text_fields_and_duration_vote(self):
        v = Voter()
        for name, k, duration in (("Louie", 24, 754), ("Louie", 21, None), (None, 24, 754)):
            read = blank_read("a")
            read["left-1"].update({"name": name, "k": k})
            read["duration"] = duration
            v.feed(read)
        res = v.result()
        self.assertEqual((res["left-1"]["name"], res["left-1"]["k"], res["duration"]), ("Louie", 24, 754))
        self.assertIsNone(res["left-2"]["gold"])

    def test_empty_beats_unknown(self):
        v = Voter()
        for item in ("?", None, "?"):
            v.feed(blank_read("a", [item] * 6))
        self.assertIsNone(v.result()["left-1"]["items"][0])


@unittest.skipUnless(HAVE_ICONS, "no frontend/Assets/icons (run fetch_icons.py)")
class FrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.heroes = IconMatcher(load_icons(os.path.join(ICONS, "heroes")), middle=PORTRAIT_MIDDLE, zooms=PORTRAIT_ZOOMS)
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

    def test_boxes_a_few_pixels_off_still_match(self):
        # a hand-drawn box 10% off-centre (4 px on a 40 px item) must still give the confirmed answers
        with open(os.path.join(SAMPLES, "truth.json")) as f:
            truth = json.load(f)["1.png"]
        frame = cv2.imread(os.path.join(SAMPLES, "1.png"))
        for dx, dy in ((0.1, 0), (-0.1, 0), (0, 0.1), (0.07, -0.07)):
            regions = {k: [x + round(dx * w), y + round(dy * h), w, h] for k, (x, y, w, h) in self.config["1.png"].items()}
            read = read_frame(frame, regions, self.heroes, self.items)
            unsure = 0
            for key, t in truth.items():
                self.assertIn(read[key]["hero"], (t["hero"], None), f"{key} hero, shift {dx},{dy}")
                unsure += read[key]["hero"] is None
                for n, want in t.get("items", {}).items():
                    got = read[key]["items"][int(n) - 1]
                    self.assertIn(got, (want, "?"), f"{key} item {n}, shift {dx},{dy}")
                    unsure += got == "?"
            self.assertLessEqual(unsure, 2, f"shift {dx},{dy}")

    def test_chat_bubble_text_is_never_an_item(self):
        # rows under a chat bubble's text: unsure (the summary keeps the crop), never a named item
        for name, key in (("5.png", "left-2"), ("7.png", "right-4"), ("16.jpeg", "left-4"), ("17.jpeg", "left-2"),
                          ("17.jpeg", "right-3"), ("11.png", "right-1"), ("11.png", "right-2"), ("11.png", "right-4")):
            read = read_frame(cv2.imread(os.path.join(SAMPLES, name)), self.config[name], self.heroes, self.items)
            for n, got in enumerate(read[key]["items"], 1):
                self.assertIn(got, (UNKNOWN, None), f"{name} {key} item {n}")

    def test_near_tie_between_heroes_is_unsure(self):
        # 3.png right-3: the right hero isn't the best fit and the top three nearly tie; name nobody
        read = read_frame(cv2.imread(os.path.join(SAMPLES, "3.png")), self.config["3.png"], self.heroes, self.items)
        self.assertNotIn(read["right-3"]["hero"], ("selena", "claude", "yi-sun-shin", "floryn"))

    def test_operator_named_slots_in_sample_6(self):
        read = read_frame(cv2.imread(os.path.join(SAMPLES, "6.png")), self.config["6.png"], self.heroes, self.items)
        self.assertEqual(read["right-1"]["items"][4], "valkyrie-s-shield")
        self.assertEqual(read["right-2"]["items"][4], "sky-piercer")
        self.assertEqual(read["left-4"]["hero"], "lunox")

    def test_screen_up_on_every_sample(self):
        for name, regions in self.config.items():
            frame = cv2.imread(os.path.join(SAMPLES, name))
            self.assertTrue(screen_up(read_frame(frame, regions, self.heroes, self.items)), name)


class NumberTest(unittest.TestCase):
    def test_edge_punctuation_is_ignored_letters_are_not(self):
        from icon_match import _number
        for raw, want in (("17117", 17117), ("'17117", 17117), ("11572'", 11572), ("1o", None), ("", None), (None, None), ("1 2", None)):
            self.assertEqual(_number(raw), want, raw)


class NameCleanTest(unittest.TestCase):
    def test_gender_icon_characters_are_dropped(self):
        for raw, want in (("[ Olofsson.Wojcik@35", "Olofsson.Wojcik@35"), ("Rafi*5534 c", "Rafi*5534"),
                          ("lady Jai.", "lady Jai."), ("*KARLA", "*KARLA"), ("CCAS yearn", "CCAS yearn"),
                          ("", None), (None, None), ("I", "I")):
            self.assertEqual(_name(raw), want, raw)


@unittest.skipUnless(HAVE_ICONS and HAVE_OCR, "no icons or no rapidocr-onnxruntime")
class TextTest(unittest.TestCase):
    """Name / K/D/A / gold / duration boxes on 1.png and 16.jpeg against truth.json (read off the screenshots)."""
    DURATION = {"1.png": 754, "16.jpeg": 699}

    @classmethod
    def setUpClass(cls):
        cls.heroes = IconMatcher(load_icons(os.path.join(ICONS, "heroes")), middle=PORTRAIT_MIDDLE, zooms=PORTRAIT_ZOOMS)
        cls.items = IconMatcher(load_icons(os.path.join(ICONS, "items")))
        cls.ocr = NameOCR()
        with open(os.path.join(SAMPLES, "config.json")) as f:
            cls.config = json.load(f)
        with open(os.path.join(SAMPLES, "truth.json")) as f:
            cls.truth = json.load(f)

    def read(self, name):
        return read_frame(cv2.imread(os.path.join(SAMPLES, name)), self.config[name], self.heroes, self.items, self.ocr)

    def test_numbers_never_wrong_and_names_mostly_right(self):
        norm = lambda s: (s or "").replace(" ", "").lower()
        for name, duration in self.DURATION.items():
            read = self.read(name)
            self.assertEqual(read["duration"], duration, name)
            unread = names = 0
            for key, t in self.truth[name].items():
                for stat in ("k", "d", "a", "gold"):
                    self.assertIn(read[key][stat], (t[stat], None), f"{name} {key} {stat}")
                    unread += read[key][stat] is None
                names += norm(read[key]["name"]) == norm(t["name"])
            self.assertLessEqual(unread, 1, name)  # 16.jpeg left-3: the name runs into the K column
            self.assertGreaterEqual(names, 7, name)

    def test_without_text_boxes_everything_is_none(self):
        read = self.read("6.png")
        self.assertIsNone(read["duration"])
        self.assertEqual({k: read["left-1"][k] for k in NO_TEXT}, NO_TEXT)


class DataUrlTest(unittest.TestCase):
    def test_bad_input_is_none(self):
        for bad in (None, "", "data:image/webp;base64,!!!", "https://x/y.png", 5):
            self.assertIsNone(crop_from_data_url(bad))

    def test_round_trip(self):
        img = crop_from_data_url(to_data_url(icon_crop(np.full((30, 30, 3), 200, np.uint8))))
        self.assertEqual(img.shape[2], 3)


@unittest.skipUnless(HAVE_ICONS, "no frontend/Assets/icons (run fetch_icons.py)")
class AssignRowsTest(unittest.TestCase):
    LEFT = ["martis", "zilong", "miya", "odette", "estes"]
    RIGHT = ["silvanna", "selena", "carmilla", "aamon", "lunox"]

    @classmethod
    def setUpClass(cls):
        cls.icons = load_icons(os.path.join(ICONS, "heroes"))
        cls.heroes = IconMatcher(cls.icons, middle=PORTRAIT_MIDDLE, zooms=PORTRAIT_ZOOMS)

    def post(self):
        out = {}
        for half, names in (("left", self.LEFT), ("right", self.RIGHT)):
            for r, hero in enumerate(names, 1):
                out[f"{half}-{r}"] = {"hero": hero, "items": [f"{hero}-item", None, "?", None, None, None]}
        return out

    def portrait(self, hero):  # like an in-game HUD crop: 48 px round WebP, decoded
        return crop_from_data_url(to_data_url(icon_crop(cv2.resize(self.icons[hero], (34, 34)))))

    def test_swapped_sides_and_rows(self):
        # in-game blue is the post-match RIGHT half, in another row order
        blue_order, red_order = [2, 0, 4, 1, 3], [4, 3, 2, 1, 0]
        portraits = {f"blue-{i + 1}": self.portrait(self.RIGHT[j]) for i, j in enumerate(blue_order)}
        portraits.update({f"red-{i + 1}": self.portrait(self.LEFT[j]) for i, j in enumerate(red_order)})
        got = assign_rows(self.post(), portraits, self.heroes)
        self.assertEqual(got["blue-1"], {"hero": "carmilla", "itemNames": ["carmilla-item", None, "?", None, None, None], **NO_TEXT})
        for i, j in enumerate(blue_order):
            self.assertEqual(got[f"blue-{i + 1}"]["hero"], self.RIGHT[j])
        for i, j in enumerate(red_order):
            self.assertEqual(got[f"red-{i + 1}"]["hero"], self.LEFT[j])

    def test_text_fields_follow_the_row(self):
        post = self.post()
        post["right-3"].update({"name": "Mayday", "k": 1, "d": 5, "a": 9, "gold": 5709})
        portraits = {f"blue-{r}": self.portrait(self.RIGHT[r - 1]) for r in range(1, 6)}
        got = assign_rows(post, portraits, self.heroes)
        self.assertEqual({k: got["blue-3"][k] for k in NO_TEXT}, {"name": "Mayday", "k": 1, "d": 5, "a": 9, "gold": 5709})

    def test_fewer_recognised_heroes_than_portraits(self):
        # a chat bubble hid two left heroes: only 3 recognised, and they belong to red-4, red-5, red-2
        post = self.post()
        red = {f"red-{r}": self.LEFT[r - 1] for r in range(1, 6)}
        for row, hero in zip((1, 2, 3, 4, 5), (red["red-4"], red["red-5"], red["red-2"], None, None)):
            post[f"left-{row}"]["hero"] = hero
        portraits = {k: self.portrait(h) for k, h in red.items()}
        portraits.update({f"blue-{r}": self.portrait(self.RIGHT[r - 1]) for r in range(1, 6)})
        got = assign_rows(post, portraits, self.heroes)
        self.assertEqual({k: v["hero"] for k, v in got.items() if k.startswith("red")},
                         {"red-4": red["red-4"], "red-5": red["red-5"], "red-2": red["red-2"]})

    def test_without_portraits(self):
        self.assertEqual(assign_rows(self.post(), {}, self.heroes), {})
        self.assertEqual(assign_rows(self.post(), {"blue-1": None}, self.heroes), {})


class PostgameReaderTest(unittest.TestCase):
    def setUp(self):
        self.up = True
        self.reads = 0

        def read(_frame):
            self.reads += 1
            return blank_read("a" if self.up else None, ["x"] + [None] * 5)
        self.pg = PostgameReader(check=lambda _f: self.up, read=read)

    def run_for(self, start, seconds, clock=None, step=0.25):
        out, t = [], start
        while t < start + seconds:
            r = self.pg.feed(None, clock, t)
            if r is not None:
                out.append((t, r))
            t += step
        return out

    def test_reads_twenty_seconds_then_returns_once(self):
        got = self.run_for(0, 40)
        self.assertEqual(len(got), 1)
        t, res = got[0]
        self.assertGreaterEqual(t, 20)
        self.assertLess(t, 22)
        self.assertEqual(res["left-1"], {"hero": "a", "items": ["x"] + [None] * 5, **NO_TEXT})
        self.assertLessEqual(self.reads, 22)  # at most one full read a second

    def test_idle_while_a_clock_is_read(self):
        self.assertEqual(self.run_for(0, 30, clock=300), [])
        self.assertEqual(self.reads, 0)

    def test_screen_gone_early_returns_what_it_read(self):
        self.run_for(0, 4)
        self.up = False
        got = self.run_for(4, 10)
        self.assertEqual(len(got), 1)
        self.assertLess(got[0][0], 8)

    def test_new_game_rearms(self):
        self.assertEqual(len(self.run_for(0, 25)), 1)
        self.run_for(25, 2, clock=10)
        self.assertEqual(len(self.run_for(27, 25)), 1)


if __name__ == "__main__":
    unittest.main()
