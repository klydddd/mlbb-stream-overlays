import json
import os
import unittest

import cv2

from draft_reader import (BAN_SLOTS, DraftReader, DraftTracker, banner_boxes, draft_message, hero_from_text, hero_slugs,
                          parse_countdown, read_bans)

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "..", "draft_samples")
ASSETS = os.path.join(HERE, "..", "..", "frontend", "Assets")
HAVE_ICONS = os.path.isdir(os.path.join(ASSETS, "icons", "heroes"))

NO_BANS = {slot: None for slot in BAN_SLOTS.values()}


def bans(**reads):
    """{controller ban id: slug} with every other ban empty; keys use _ for -."""
    return {**NO_BANS, **{k.replace("_", "-"): v for k, v in reads.items()}}


class ParseTest(unittest.TestCase):
    def test_parse_countdown(self):
        self.assertIsNone(parse_countdown("04.09"))  # the in-game clock under the same box: longer than any draft timer
        self.assertEqual(parse_countdown("00.23"), 23)
        self.assertEqual(parse_countdown("01.00"), 60)
        self.assertEqual(parse_countdown("7"), 7)
        for bad in (None, "", ".", "12345"):
            self.assertIsNone(parse_countdown(bad), bad)


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.t = DraftTracker()
        self.now = 0.0
        self.ban_reads = {}

    def feed(self, countdown=None, names=None, **reads):
        self.now += 0.125
        return self.t.feed(bans(**{**self.ban_reads, **reads}), names or {}, countdown, self.now)

    def lock_bans(self, *ids):
        for i in ids:
            self.ban_reads[f"ban_{i}"] = f"hero{i}"
            for _ in range(3):
                self.feed()

    def counts(self, seq):
        for n in seq:
            self.feed(n)

    def test_ban_final_after_steady_reads(self):
        self.assertEqual(self.feed(ban_1="masha"), [])
        self.assertEqual(self.feed(ban_1="masha"), [])
        self.assertEqual(self.feed(ban_1="masha"), [("ban-1", "masha")])
        self.assertEqual(self.feed(ban_1="masha"), [])

    def test_ban_flicker_restarts_streak(self):
        for r in ("masha", "masha", None, "masha", "masha"):
            self.assertEqual(self.feed(ban_1=r), [])
        self.assertEqual(self.feed(ban_1="masha"), [("ban-1", "masha")])

    def test_phase_order_and_regions(self):
        self.assertEqual(self.t.pick_regions(), {})
        self.lock_bans(1, 2, 3, 4, 5, 6)
        self.assertEqual(self.t.pick_regions(), {"pick-1": "name-center"})
        for _ in range(3):
            self.feed(names={"pick-1": "hirara"})
        self.assertEqual(self.t.pick_regions(), {"pick-2": "name-left", "pick-3": "name-right"})
        for _ in range(3):
            self.feed(names={"pick-2": "belerick", "pick-3": "lunox"})
        self.assertEqual(self.t.pick_regions(), {"pick-4": "name-left", "pick-5": "name-right"})

    def test_name_final_after_steady_reads(self):
        self.lock_bans(1, 2, 3, 4, 5, 6)
        self.assertEqual(self.feed(names={"pick-1": "hirara"}), [])
        self.assertEqual(self.feed(names={"pick-1": "hirara"}), [])
        self.assertEqual(self.feed(names={"pick-1": "hirara"}), [("pick-1", "hirara")])

    def test_names_outside_the_phase_ignored(self):
        self.lock_bans(1, 2, 3, 4, 5, 6)
        for _ in range(5):
            self.assertEqual(self.feed(names={"pick-4": "hirara"}), [])

    def test_stale_name_never_final(self):
        self.lock_bans(1, 2, 3, 4, 5, 6)
        for _ in range(3):
            self.feed(names={"pick-1": "hirara"})
        for _ in range(5):
            self.assertEqual(self.feed(names={"pick-2": "hirara", "pick-3": None}), [])
        self.assertEqual(self.t.finals.get("pick-2"), None)

    def test_jump_without_progress_skips_phase(self):
        self.counts([6, 5, 30, 30, 29])
        self.assertEqual(self.t.phase, 1)
        self.assertEqual(self.t.finals, {})

    def test_no_skip_after_early_finish(self):
        self.counts([6, 5])
        self.lock_bans(1)
        self.assertEqual(self.t.phase, 1)
        self.counts([30, 30, 29])
        self.assertEqual(self.t.phase, 1)

    def test_misread_jumps_never_skip(self):
        for seq in ([23, 28, 22, 21], [24, 23, 13, 22, 22, 21], [25, 24, 28, 28, 28, 22]):
            self.t = DraftTracker()
            self.counts(seq)
            self.assertEqual(self.t.phase, 0, seq)

    def test_unreadable_then_jump_skips(self):
        self.counts([6, 5, None, None, 30, 30, 29])
        self.assertEqual(self.t.phase, 1)

    def test_duplicate_hero_skipped(self):
        for _ in range(3):
            self.feed(ban_1="masha")
        for _ in range(5):
            self.assertEqual(self.feed(ban_1="masha", ban_2="masha"), [])
        self.assertEqual(self.t.finals, {"ban-1": "masha"})

    def test_new_draft_forgets(self):
        self.lock_bans(1)
        self.assertEqual(self.t.phase, 1)
        self.t.feed(NO_BANS, {}, None, 10.0)
        self.t.feed(NO_BANS, {}, None, 13.1)
        self.assertEqual((self.t.finals, self.t.phase), ({}, 0))
        self.now = 14.0
        out = [self.feed(ban_1="masha") for _ in range(3)]
        self.assertEqual(out[-1], [("ban-1", "masha")])

    def test_unread_bans_skipped(self):
        # bans=None: the draft countdown isn't on screen, so bans weren't read; no streak, no empty timer
        for _ in range(2):
            self.feed(ban_1="masha")
        self.t.feed(None, {}, None, 1.0)
        self.assertEqual(self.feed(ban_1="masha"), [("ban-1", "masha")])
        self.t.feed(None, {}, None, 20.0)
        self.assertEqual(self.t.finals, {"ban-1": "masha"})

    def test_draft_gone_forgets(self):
        self.lock_bans(1)
        self.t.feed(None, {}, None, 10.0)
        self.t.feed(None, {}, None, 70.1)
        self.assertEqual((self.t.finals, self.t.phase), ({}, 0))

    def test_messages_resend(self):
        self.lock_bans(1, 2, 3, 4, 5, 6)
        for _ in range(3):
            self.feed(names={"pick-1": "hirara"})
        self.assertIn(draft_message("pick-1", "hirara"), self.t.messages())
        self.assertIn(draft_message("ban-1", "hero1"), self.t.messages())
        self.assertEqual(draft_message("pick-1", "hirara"), {"type": "draft-read", "slot": "pick-1", "hero": "hirara"})


class NameTest(unittest.TestCase):
    SLUGS = ["belerick", "hirara", "lunox", "vale", "valentina", "yi-sun-shin", "chang-e", "x-borg"]

    def test_hero_from_text(self):
        for text, slug in (("BelerickX", "belerick"), (" Lunox", "lunox"), ("Yi Sun-shin", "yi-sun-shin"),
                           ("Nalentina", "valentina"), ("Chang'e", "chang-e"), ("X.Borg", "x-borg")):
            self.assertEqual(hero_from_text(text, 0.9, self.SLUGS), slug, text)

    def test_partial_or_unsure_reads_are_nothing(self):
        for text in ("Hira", "Lu", "ra", "", None, "ckx"):
            self.assertIsNone(hero_from_text(text, 0.95, self.SLUGS), text)
        self.assertIsNone(hero_from_text("Lunox", 0.7, self.SLUGS))

    def test_banner_boxes(self):
        self.assertEqual(banner_boxes((700, 525, 520, 70), 1920),
                         {"name-left": (379, 525, 582, 70), "name-right": (959, 525, 582, 70)})


@unittest.skipUnless(HAVE_ICONS, "no hero icons (run fetch_icons.py)")
class SamplesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import icon_match as im
        from ingame_stats_bot import crop, load_templates, read_text
        from player_stats import NameOCR

        cls.heroes = im.IconMatcher(im.load_icons(os.path.join(ASSETS, "icons", "heroes")),
                                    middle=im.PORTRAIT_MIDDLE, zooms=im.PORTRAIT_ZOOMS)
        cls.slugs = hero_slugs(os.path.join(ASSETS, "icons", "heroes"))
        cls.ocr = NameOCR()
        templates = load_templates()
        cls.read_countdown = staticmethod(lambda c: parse_countdown(read_text(c, "min", templates)[0]))
        cls.crop = staticmethod(crop)
        with open(os.path.join(SAMPLES, "config.json")) as f:
            cls.boxes = {k: {n: tuple(b) for n, b in v.items()} for k, v in json.load(f).items()}
        with open(os.path.join(SAMPLES, "truth.json")) as f:
            cls.truth = json.load(f)
        cls.frames = {k: cv2.imread(os.path.join(SAMPLES, k)) for k in cls.truth}

    def reader(self, k):
        return DraftReader(lambda frame: self.boxes[k], self.heroes, self.slugs, self.ocr, self.read_countdown)

    def test_bans_match_truth(self):
        for k, t in self.truth.items():
            self.assertEqual(read_bans(self.frames[k], self.boxes[k], self.heroes), t["bans"], k)

    def test_names_match_truth(self):
        for k, t in self.truth.items():
            self.assertEqual(self.reader(k).read_names(self.frames[k], list(t["names"])), t["names"], k)

    def test_countdown(self):
        for k, t in self.truth.items():
            if "countdown" in t:
                c = self.crop(self.frames[k], self.boxes[k]["countdown"])
                self.assertEqual(self.read_countdown(c), t["countdown"], k)

    def test_reader_sends_steady_bans(self):
        r = self.reader("2.png")
        out = [r.feed(self.frames["2.png"], t) for t in (0.0, 0.1, 0.2, 0.3)]
        want = [draft_message(s, h) for s, h in self.truth["2.png"]["bans"].items() if h]
        self.assertCountEqual(out[2], want)
        self.assertEqual(out[0] + out[1] + out[3], [])

    def test_reader_sends_pick_names_in_order(self):
        r = self.reader("5.png")
        r.tracker.finals.update({f"ban-{i}": f"hero{i}" for i in range(1, 7)})
        r.tracker.phase = 6  # bans done: pick-1, centre banner
        out = [r.feed(self.frames["5.png"], t) for t in (0.0, 0.1, 0.2)]
        self.assertEqual(out[2], [draft_message("pick-1", "hirara")])
        self.assertEqual(r.tracker.pick_regions(), {"pick-2": "name-left", "pick-3": "name-right"})
        r.boxes = lambda frame: self.boxes["7.png"]
        out = [r.feed(self.frames["7.png"], t) for t in (0.3, 0.4, 0.5)]
        self.assertEqual(out[2], [draft_message("pick-2", "belerick")])

    def test_hero_slugs(self):
        slugs = hero_slugs(os.path.join(ASSETS, "icons", "heroes"))
        self.assertIn("yi-sun-shin", slugs)
        self.assertEqual(len(slugs), len(set(slugs)))


if __name__ == "__main__":
    unittest.main()
