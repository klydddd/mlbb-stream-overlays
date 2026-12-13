import unittest

from draft_reader import BAN_SLOTS, DraftTracker, draft_message, parse_countdown

NO_BANS = {slot: None for slot in BAN_SLOTS.values()}


def bans(**reads):
    """{controller ban id: slug} with every other ban empty; keys use _ for -."""
    return {**NO_BANS, **{k.replace("_", "-"): v for k, v in reads.items()}}


class ParseTest(unittest.TestCase):
    def test_parse_countdown(self):
        self.assertEqual(parse_countdown("00.23"), 23)
        self.assertEqual(parse_countdown("01.00"), 60)
        self.assertEqual(parse_countdown("7"), 7)
        for bad in (None, "", ".", "12345"):
            self.assertIsNone(parse_countdown(bad), bad)


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def read_picks(before, slots):
            self.calls.append(before)
            return {"pick-1": "hirara"} if before in ("B", "d") else {"pick-1": "atlas"}

        self.t = DraftTracker(read_picks)
        self.now = 0.0

    def feed(self, countdown=None, before=None, **reads):
        self.now += 0.125
        return self.t.feed(bans(**reads), countdown, self.now, before)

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
        self.assertEqual(self.feed(12, "X"), [])
        self.assertEqual(self.feed(11, "A"), [])
        self.assertEqual(self.feed(30, "B"), [])
        self.assertEqual(self.feed(29, "C"), [("pick-1", "hirara")])

    def test_single_misread_jump_ignored(self):
        for n, f in ((23, "a"), (28, "b"), (22, "c"), (21, "d")):
            self.assertEqual(self.feed(n, f), [])
        self.assertEqual(self.calls, [])
        self.assertEqual(self.t.finals, {})

    def test_unreadable_frames_skipped(self):
        for n, f in ((5, "a"), (None, "b"), (None, "c"), (30, "d")):
            self.assertEqual(self.feed(n, f), [])
        self.assertEqual(self.feed(29, "e"), [("pick-1", "hirara")])
        self.assertEqual(self.calls, ["d"])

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

    def test_messages_resend(self):
        for _ in range(3):
            self.feed(ban_1="masha")
        self.feed(12, "A")
        self.feed(30, "B")
        self.feed(29, "C")
        self.assertCountEqual(self.t.messages(), [draft_message("ban-1", "masha"), draft_message("pick-1", "hirara")])
        self.assertEqual(draft_message("pick-1", "hirara"), {"type": "draft-read", "slot": "pick-1", "hero": "hirara"})


if __name__ == "__main__":
    unittest.main()
