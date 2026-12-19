import json
import os
import unittest

import cv2

from draft_reader import (PHASES, DraftReader, DraftTracker, banner_boxes, banner_is_red, draft_message, hero_from_text,
                          hero_slugs, parse_countdown, phase_message)

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "..", "draft_samples")
ASSETS = os.path.join(HERE, "..", "..", "frontend", "Assets")
HAVE_ICONS = os.path.isdir(os.path.join(ASSETS, "icons", "heroes"))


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

    def feed(self, countdown=None, names=None):
        self.now += 0.125
        return self.t.feed(names or {}, countdown, self.now)

    def counts(self, seq):
        for n in seq:
            self.feed(n)

    def lock(self, names):
        """The names held 0.5 s (the banner settled), then the next phase's timer."""
        out = []
        for _ in range(5):
            out += self.feed(names=names)
        self.counts([30, 29])
        return out

    def start(self):
        self.counts([30, 29])  # the draft's first timer

    def lock_bans(self):
        self.start()
        for i in range(1, 7):
            self.lock({f"ban-{i}": f"hero{i}"})

    def test_nothing_read_before_a_countdown(self):
        for _ in range(8):
            self.assertEqual(self.feed(names={"ban-1": "masha"}), [])
        self.assertEqual(self.t.regions(), {"ban-1": "name-center"})
        self.assertEqual(self.t.game_phase(), 0)

    def test_stray_number_is_not_a_draft(self):
        for c in (7, None, 7, None):
            self.feed(c)
        self.assertEqual(self.t.game_phase(), 0)

    def test_lock_at_one_second(self):
        self.counts([2, 1])
        self.lock({"ban-1": "masha"})  # the next timer (30) is read though the last was 1
        self.assertEqual(self.lock({"ban-2": "lunox"}), [("ban-2", "lunox")])

    def test_second_draft_starts_over(self):
        self.start()
        self.lock({"ban-1": "masha"})
        self.counts([5, 4])
        self.feed()  # the game: no draft countdown for a minute
        self.now += 60
        self.feed()
        self.start()
        self.assertEqual(self.t.game_phase(), 1)

    def test_ticked(self):
        for countdown, ticked in ((30, False), (29, True), (29, False), (None, False), (28, True), (12, False)):
            self.feed(countdown)
            self.assertEqual(self.t.ticked, ticked, countdown)

    def test_whole_order(self):
        self.start()
        sides = {"name-center", "name-left", "name-right"}
        for n, slots in enumerate(PHASES, 1):
            self.assertEqual(self.t.game_phase(), n)
            regions = self.t.regions()
            self.assertEqual(list(regions), slots)
            self.assertEqual(set(regions.values()), {"name-center"} if len(slots) == 1 else {"name-left", "name-right"})
            self.assertTrue(set(regions.values()) <= sides)
            self.assertEqual(self.lock({s: f"hero-{s}" for s in slots}), [(s, f"hero-{s}") for s in slots])
        self.assertEqual((self.t.game_phase(), self.t.regions()), (18, {}))

    def test_name_final_once_settled(self):
        self.start()
        for _ in range(4):
            self.assertEqual(self.feed(names={"ban-1": "masha"}), [])  # 0.375 s
        self.assertEqual(self.feed(names={"ban-1": "masha"}), [("ban-1", "masha")])

    def test_counting(self):
        self.start()
        self.assertTrue(self.t.counting(self.now))
        self.t.feed({}, None, self.now)  # countdown gone (the game loads)
        self.assertTrue(self.t.counting(self.now + 2.9))
        self.assertFalse(self.t.counting(self.now + 3.0))

    def test_short_banner_at_a_slow_frame_rate(self):
        # a quick double pick's banner reads ~1.1 s (Selena in the test video); a busy PC reads 2 frames a second
        self.start()
        self.now += 0.375
        self.assertEqual(self.t.feed({"ban-1": "selena"}, None, self.now), [])
        self.now += 0.5
        self.assertEqual(self.t.feed({"ban-1": "selena"}, None, self.now), [("ban-1", "selena")])

    def test_sliding_name_not_final(self):
        # a banner sliding in reads "Val", "Valen" (-> vale), then "Valentina"
        self.start()
        out = []
        for slug in ("vale", "vale", "vale", "valentina", "valentina", "valentina", "valentina", "valentina"):
            out += self.feed(names={"ban-1": slug})
        self.assertEqual(out, [("ban-1", "valentina")])

    def test_unsure_read_keeps_the_streak(self):
        # "Kagura", "Kagura", "Kagurak" (unsure), "Kagura"... in the test video at 4 fps
        self.start()
        for r in ("masha", None, None, "masha"):  # 0.375 s from the first read
            self.assertEqual(self.feed(names={"ban-1": r}), [])
        self.assertEqual(self.feed(names={"ban-1": "masha"}), [("ban-1", "masha")])

    def test_another_hero_restarts(self):
        self.start()
        for r in ("masha", "masha", "lunox", "masha", "masha", "masha", "masha"):
            self.assertEqual(self.feed(names={"ban-1": r}), [])
        self.assertEqual(self.feed(names={"ban-1": "masha"}), [("ban-1", "masha")])

    def test_names_outside_the_phase_ignored(self):
        self.start()
        for _ in range(8):
            self.assertEqual(self.feed(names={"ban-2": "masha"}), [])

    def test_stale_name_never_final(self):
        self.start()
        self.lock({"ban-1": "masha"})
        for _ in range(8):
            self.assertEqual(self.feed(names={"ban-2": "masha"}), [])
        self.assertNotIn("ban-2", self.t.finals)

    def test_old_banner_not_read_until_next_countdown(self):
        # pick-1's centred banner stays up after it is final; the left/right boxes split it ("Mathilda" -> "ilda" -> hilda)
        self.lock_bans()
        for _ in range(5):
            self.feed(12, names={"pick-1": "mathilda"})
        for w in (12, None, None, 12, 11, 11, 10):  # same countdown, then hidden by the lock, then the old timer again
            self.assertEqual(self.feed(w, names={"pick-2": None, "pick-3": "hilda"}), [])
        self.feed(30)  # pick-2/3's timer
        out = [self.feed(names={"pick-2": None, "pick-3": "lunox"}) for _ in range(5)]
        self.assertEqual(out[-1], [("pick-3", "lunox")])

    def test_instant_lock_not_read(self):
        # locked in the timer's first second: the next timer isn't higher, so pick-2/3 is left to the operator
        self.lock_bans()
        for _ in range(5):
            self.feed(30, names={"pick-1": "hirara"})
        for w in (None, 30, 29, 28, 27, 26):
            self.assertEqual(self.feed(w, names={"pick-2": "belerick"}), [])

    def test_jump_without_progress_skips_phase(self):
        self.counts([6, 5, 30, 30, 29])
        self.assertEqual(self.t.phase, 1)
        self.assertEqual(self.t.finals, {})

    def test_no_skip_after_early_finish(self):
        self.counts([6, 5])
        self.lock({"ban-1": "masha"})  # ...then the next timer, 30, 29: the jump
        self.assertEqual(self.t.phase, 1)

    def test_misread_jumps_never_skip(self):
        for seq in ([23, 28, 22, 21], [24, 23, 13, 22, 22, 21], [25, 24, 28, 28, 28, 22]):
            self.t = DraftTracker()
            self.counts(seq)
            self.assertEqual(self.t.phase, 0, seq)

    def test_unreadable_then_jump_skips(self):
        self.counts([6, 5, None, None, 30, 30, 29])
        self.assertEqual(self.t.phase, 1)

    def test_draft_gone_forgets(self):
        self.start()
        self.lock({"ban-1": "masha"})
        self.t.feed({}, None, 10.0)
        self.t.feed({}, None, 70.1)
        self.assertEqual((self.t.finals, self.t.phase, self.t.game_phase()), ({}, 0, 0))
        self.now = 71.0
        for _ in range(8):
            self.assertEqual(self.feed(names={"ban-1": "masha"}), [])  # waits for the next draft's timer

    def test_messages_resend(self):
        self.start()
        self.lock({"ban-1": "masha"})
        self.assertEqual(self.t.messages(), [draft_message("ban-1", "masha"), phase_message(2)])
        self.assertEqual(phase_message(2), {"type": "draft-phase-read", "phase": 2})
        self.assertEqual(draft_message("ban-1", "masha"), {"type": "draft-read", "slot": "ban-1", "hero": "masha"})


class NameTest(unittest.TestCase):
    SLUGS = ["belerick", "hirara", "lunox", "vale", "valentina", "yi-sun-shin", "chang-e", "x-borg"]

    def test_hero_from_text(self):
        for text, slug in (("BelerickX", "belerick"), (" Lunox", "lunox"), ("Yi Sun-shin", "yi-sun-shin"),
                           ("Nalentina", "valentina"), ("Chang'e", "chang-e"), ("X.Borg", "x-borg")):
            self.assertEqual(hero_from_text(text, 0.9, self.SLUGS), slug, text)

    def test_partial_or_unsure_reads_are_nothing(self):
        for text in ("Hira", "Lu", "ra", "", None, "ckx"):
            self.assertIsNone(hero_from_text(text, 0.95, self.SLUGS), text)
        self.assertIsNone(hero_from_text("Lunox", 0.65, self.SLUGS))
        self.assertIsNone(hero_from_text("Valer", 0.73, self.SLUGS))  # a centred "Valentina" cut by the left box

    def test_exact_name_at_lower_confidence(self):
        self.assertEqual(hero_from_text("Kagura", 0.76, ["kagura", "lunox"]), "kagura")  # hero art behind the name
        self.assertEqual(hero_from_text("Yi Sun-shin", 0.72, self.SLUGS), "yi-sun-shin")

    def test_banner_boxes(self):
        self.assertEqual(banner_boxes((480, 525, 960, 70), 1920),
                         {"name-left": (163, 525, 803, 70), "name-right": (954, 525, 803, 70)})


@unittest.skipUnless(HAVE_ICONS, "no hero icons (run fetch_icons.py)")
class SamplesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ingame_stats_bot import crop, load_templates, read_text
        from player_stats import NameOCR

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
        return DraftReader(lambda frame: self.boxes[k], self.slugs, self.ocr, self.read_countdown)

    def test_names_match_truth(self):
        for k, t in self.truth.items():
            # every banner in the samples is red but Hirara's (5.png)
            red = {"name-center": "pick-1" if k == "5.png" else "pick-10", "name-left": "pick-2", "name-right": "pick-3"}
            slots = {red[region]: region for region in t["names"]}
            got = self.reader(k).read_names(self.frames[k], slots)
            self.assertEqual({slots[s]: v for s, v in got.items()}, t["names"], k)

    def test_countdown(self):
        for k, t in self.truth.items():
            if "countdown" in t:
                c = self.crop(self.frames[k], self.boxes[k]["countdown"])
                self.assertEqual(self.read_countdown(c), t["countdown"], k)

    def test_reader_sends_names_and_phases(self):
        r = self.reader("5.png")
        r.tracker.finals.update({f"ban-{i}": f"hero{i}" for i in range(1, 7)})
        r.tracker.phase, r.tracker.wait, r.tracker.run = 6, None, 5  # bans done: pick-1, centre banner, its timer seen
        out = [r.feed(self.frames["5.png"], t / 10) for t in range(6)]
        self.assertEqual(out[0], [phase_message(7)])
        self.assertEqual(out[1:5], [[]] * 4)
        self.assertEqual(out[5], [draft_message("pick-1", "hirara"), phase_message(8)])
        self.assertEqual(r.tracker.regions(), {"pick-2": "name-left", "pick-3": "name-right"})
        r.boxes = lambda frame: self.boxes["7.png"]
        r.feed(self.frames["6.png"], 0.65)  # pick-2/3's countdown (28) shows: the new phase is read
        out = [r.feed(self.frames["7.png"], 0.7 + t / 10) for t in range(6)]
        self.assertEqual(out[5], [draft_message("pick-2", "belerick")])

    def test_bans_read_like_single_picks(self):
        # a ban's banner sits where a single pick's does, in the banning team's colour
        r = self.reader("5.png")
        self.assertEqual(r.read_names(self.frames["5.png"], {"ban-1": "name-center"}), {"ban-1": "hirara"})
        self.assertEqual(r.read_names(self.frames["5.png"], {"ban-2": "name-center"}), {"ban-2": None})
        r = self.reader("1.png")
        self.assertEqual(r.read_names(self.frames["1.png"], {"ban-7": "name-center"}), {"ban-7": "valentina"})

    def test_banner_colour(self):
        crop = lambda k, r: self.crop(self.frames[k], self.reader(k).name_boxes(self.frames[k])[r])
        self.assertTrue(banner_is_red(crop("6.png", "name-right")))   # Lunox, red
        self.assertTrue(banner_is_red(crop("7.png", "name-left")))    # Belerick, red
        self.assertTrue(banner_is_red(crop("1.png", "name-center")))  # Valentina, red
        self.assertTrue(banner_is_red(crop("7.png", "name-center")))  # the wide centre box: Belerick's banner
        for r in ("name-center", "name-left", "name-right"):
            self.assertFalse(banner_is_red(crop("5.png", r)), r)      # Hirara, blue

    def test_other_teams_banner_refused(self):
        # a reader one phase behind: game shows blue's pick-1 banner, reader expects red's pick-2/3; or the reverse
        r = self.reader("5.png")
        self.assertEqual(r.read_names(self.frames["5.png"], {"pick-6": "name-center"}), {"pick-6": None})
        self.assertEqual(r.read_names(self.frames["5.png"], {"pick-1": "name-center"}), {"pick-1": "hirara"})
        r = self.reader("6.png")
        self.assertEqual(r.read_names(self.frames["6.png"], {"pick-5": "name-right"}), {"pick-5": None})

    def test_hero_slugs(self):
        slugs = hero_slugs(os.path.join(ASSETS, "icons", "heroes"))
        self.assertIn("yi-sun-shin", slugs)
        self.assertEqual(len(slugs), len(set(slugs)))


if __name__ == "__main__":
    unittest.main()
