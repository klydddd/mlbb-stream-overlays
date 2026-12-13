import json
import os
import unittest

import cv2

from draft_reader import (BAN_SLOTS, PICK_SLOTS, ArtMatcher, DraftReader, DraftTracker, art_slug, draft_message, load_art,
                          parse_countdown, read_bans, read_picks)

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
        self.calls = []
        self.reads = {}  # frame label -> {pick id: slug} the fake read_picks returns for it

        def read_picks(frame, slots):
            self.calls.append(frame)
            return {k: v for k, v in self.reads.get(frame, {}).items() if k in slots}

        self.t = DraftTracker(read_picks)
        self.now = 0.0

    def feed(self, countdown=None, frame=None, **reads):
        self.now += 0.125
        return self.t.feed(bans(**reads), countdown, self.now, frame)

    def run_counts(self, seq):
        """Feed (countdown, frame) pairs; returns every final made."""
        out = []
        for n, f in seq:
            out += self.feed(n, f)
        return out

    def test_ban_final_after_steady_reads(self):
        self.assertEqual(self.feed(ban_1="masha"), [])
        self.assertEqual(self.feed(ban_1="masha"), [])
        self.assertEqual(self.feed(ban_1="masha"), [("ban-1", "masha")])
        self.assertEqual(self.feed(ban_1="masha"), [])

    def test_ban_flicker_restarts_streak(self):
        for r in ("masha", "masha", None, "masha", "masha"):
            self.assertEqual(self.feed(ban_1=r), [])
        self.assertEqual(self.feed(ban_1="masha"), [("ban-1", "masha")])

    def test_pick_final_on_confirmed_jump(self):
        self.reads = {"A": {"pick-1": "hirara"}}
        self.assertEqual(self.run_counts([(12, "X"), (11, "A"), (30, "B"), (30, "C")]), [])
        self.assertEqual(self.feed(29, "D"), [("pick-1", "hirara")])
        self.assertEqual(set(self.calls), {"A"})

    def test_jump_needs_tick_down(self):
        self.reads = {f: {"pick-1": "hirara"} for f in "XABCD"}
        self.assertEqual(self.run_counts([(12, "X"), (11, "A"), (30, "B"), (30, "C"), (30, "D")]), [])
        self.assertEqual(self.calls, [])

    def test_single_misread_jump_ignored(self):
        self.reads = {f: {"pick-1": "hirara"} for f in "abcd"}
        self.assertEqual(self.run_counts([(23, "a"), (28, "b"), (22, "c"), (21, "d")]), [])
        self.assertEqual(self.calls, [])

    def test_downward_misread_ignored(self):
        # one low misread must not become the baseline that makes the real value look like a jump
        self.reads = {f: {"pick-6": "kalea"} for f in "abcdef"}
        self.assertEqual(self.run_counts([(24, "a"), (23, "b"), (13, "c"), (22, "d"), (22, "e"), (21, "f")]), [])
        self.assertEqual(self.calls, [])

    def test_consistent_misread_ignored(self):
        # a digit misread for a whole second (23 as 28) never ticks down to 27
        self.reads = {f: {"pick-6": "kalea"} for f in "abcdef"}
        self.assertEqual(self.run_counts([(25, "a"), (24, "b"), (28, "c"), (28, "d"), (28, "e"), (22, "f")]), [])
        self.assertEqual(self.calls, [])

    def test_unreadable_frames_skipped(self):
        # red last seconds unreadable: picks must agree on the last old-phase frame (b) and the one before the jump (d)
        self.reads = {"b": {"pick-1": "hirara"}, "d": {"pick-1": "hirara"}}
        out = self.run_counts([(6, "a"), (5, "b"), (None, "c"), (None, "d"), (30, "e"), (30, "f"), (29, "g")])
        self.assertEqual(out, [("pick-1", "hirara")])
        self.assertEqual(set(self.calls), {"b", "d"})

    def test_hover_after_jump_refused(self):
        # the frame before the first readable new value may already show the next player's hover (pick-6)
        self.reads = {"b": {"pick-1": "hirara"}, "d": {"pick-1": "hirara", "pick-6": "kalea"}}
        out = self.run_counts([(6, "a"), (5, "b"), (None, "c"), (None, "d"), (30, "e"), (29, "f")])
        self.assertEqual(out, [("pick-1", "hirara")])

    def test_changed_lock_waits_for_next_jump(self):
        # hovered atlas while readable, locked hirara in the unreadable seconds: frames disagree -> not final
        self.reads = {"b": {"pick-1": "atlas"}, "d": {"pick-1": "hirara"}}
        self.assertEqual(self.run_counts([(6, "a"), (5, "b"), (None, "c"), (None, "d"), (30, "e"), (29, "f")]), [])
        self.reads = {"j": {"pick-1": "hirara"}}
        out = self.run_counts([(4, "h"), (3, "j"), (None, "k"), (30, "m"), (29, "n")])
        self.assertEqual(out, [])  # j (old phase) says hirara, k (before the jump) has no read
        self.reads = {"j2": {"pick-1": "hirara"}, "k2": {"pick-1": "hirara"}}
        out = self.run_counts([(4, "h2"), (3, "j2"), (None, "k2"), (30, "m2"), (29, "n2")])
        self.assertEqual(out, [("pick-1", "hirara")])

    def test_duplicate_hero_skipped(self):
        for _ in range(3):
            self.feed(ban_1="masha")
        for _ in range(5):
            self.assertEqual(self.feed(ban_1="masha", ban_2="masha"), [])
        self.assertEqual(self.t.finals, {"ban-1": "masha"})

    def test_new_draft_forgets(self):
        for _ in range(3):
            self.feed(ban_1="masha")
        self.assertEqual(self.t.finals, {"ban-1": "masha"})
        self.t.feed(NO_BANS, None, 10.0, None)
        self.t.feed(NO_BANS, None, 13.1, None)
        self.assertEqual(self.t.finals, {})
        self.now = 14.0
        out = [self.feed(ban_1="masha") for _ in range(3)]
        self.assertEqual(out[-1], [("ban-1", "masha")])

    def test_unread_bans_skipped(self):
        # bans=None: the draft countdown isn't on screen, so bans weren't read; no streak, no empty timer
        for _ in range(2):
            self.feed(ban_1="masha")
        self.t.feed(None, None, 1.0, None)
        self.assertEqual(self.feed(ban_1="masha"), [("ban-1", "masha")])
        self.t.feed(None, None, 20.0, None)
        self.assertEqual(self.t.finals, {"ban-1": "masha"})

    def test_draft_gone_forgets(self):
        for _ in range(3):
            self.feed(ban_1="masha")
        self.t.feed(None, None, 10.0, None)
        self.t.feed(None, None, 70.1, None)
        self.assertEqual(self.t.finals, {})

    def test_messages_resend(self):
        for _ in range(3):
            self.feed(ban_1="masha")
        self.reads = {"A": {"pick-1": "hirara"}}
        self.run_counts([(12, "X"), (11, "A"), (30, "B"), (29, "C")])
        self.assertCountEqual(self.t.messages(), [draft_message("ban-1", "masha"), draft_message("pick-1", "hirara")])
        self.assertEqual(draft_message("pick-1", "hirara"), {"type": "draft-read", "slot": "pick-1", "hero": "hirara"})


@unittest.skipUnless(HAVE_ICONS, "no hero icons (run fetch_icons.py)")
class SamplesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import icon_match as im
        from ingame_stats_bot import crop, load_templates, read_text

        cls.heroes = im.IconMatcher(im.load_icons(os.path.join(ASSETS, "icons", "heroes")),
                                    middle=im.PORTRAIT_MIDDLE, zooms=im.PORTRAIT_ZOOMS)
        cls.art = ArtMatcher(load_art(os.path.join(ASSETS, "HeroPick")))
        templates = load_templates()
        cls.read_countdown = staticmethod(lambda c: parse_countdown(read_text(c, "min", templates)[0]))
        cls.crop = staticmethod(crop)
        with open(os.path.join(SAMPLES, "config.json")) as f:
            cls.boxes = {k: {n: tuple(b) for n, b in v.items()} for k, v in json.load(f).items()}
        with open(os.path.join(SAMPLES, "truth.json")) as f:
            cls.truth = json.load(f)
        cls.frames = {k: cv2.imread(os.path.join(SAMPLES, k)) for k in cls.truth}

    def test_bans_match_truth(self):
        for k, t in self.truth.items():
            self.assertEqual(read_bans(self.frames[k], self.boxes[k], self.heroes), t["bans"], k)

    def test_picks_match_truth(self):
        for k, t in self.truth.items():
            got = read_picks(self.frames[k], self.boxes[k], self.art, list(PICK_SLOTS.values()))
            self.assertEqual(got, t["picks"], k)

    def test_countdown(self):
        for k in ("2.png", "3.png"):
            c = self.crop(self.frames[k], self.boxes[k]["countdown"])
            self.assertEqual(self.read_countdown(c), self.truth[k]["countdown"], k)

    def test_reader_sends_steady_bans(self):
        r = DraftReader(lambda frame: self.boxes["2.png"], self.heroes, self.art, self.read_countdown)
        out = [r.feed(self.frames["2.png"], t) for t in (0.0, 0.1, 0.2, 0.3)]
        want = [draft_message(s, h) for s, h in self.truth["2.png"]["bans"].items() if h]
        self.assertCountEqual(out[2], want)
        self.assertEqual(out[0] + out[1] + out[3], [])

    def test_art_slug(self):
        for stem, slug in (("change", "chang-e"), ("x.borg", "x-borg"), ("yuzhong", "yu-zhong"), ("luo_yi", "luo-yi")):
            self.assertEqual(art_slug(stem), slug)
        icons = {f[:-4] for f in os.listdir(os.path.join(ASSETS, "icons", "heroes"))}
        self.assertLessEqual(set(load_art(os.path.join(ASSETS, "HeroPick"))), icons)


if __name__ == "__main__":
    unittest.main()
