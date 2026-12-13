import json
import tempfile
import unittest

from game_recorder import GameRecorder

TEAM = {"blue": {"gold": 1000, "kills": 0, "tower": 0, "lord": 0},
        "red": {"gold": 1000, "kills": 0, "tower": 0, "lord": 0}}


class FakeUploader:
    def __init__(self):
        self.rows = []

    def push(self, row, path):
        self.rows.append(dict(row))


def play(rec, clocks, t0=0.0, team=TEAM):
    out = []
    for i, c in enumerate(clocks):
        out.append(rec.update(c, team, {}, {}, now=t0 + i))
    return out


class RecorderTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.up = FakeUploader()
        self.rec = GameRecorder(self.dir, self.up)

    def test_samples_every_five_game_seconds(self):
        play(self.rec, list(range(0, 21)))
        self.assertEqual([s[0] for s in self.rec.game["samples"]], [0, 5, 10, 15, 20])
        self.assertEqual(len(self.rec.game["samples"][0]), 49)

    def test_pause_adds_nothing_and_does_not_end(self):
        play(self.rec, list(range(0, 70)) + [69] * 40)
        self.assertEqual(self.rec.game["status"], "live")
        self.assertEqual(self.rec.game["samples"][-1][0], 65)

    def test_tower_event(self):
        play(self.rec, range(0, 10))
        later = {**TEAM, "blue": {**TEAM["blue"], "tower": 2, "gold": 4000}}
        self.rec.update(10, later, {}, {}, now=10)
        self.assertEqual(self.rec.game["events"],
                         [{"clock": 10, "side": "blue", "kind": "tower", "teamGold": 4000}] * 2)

    def test_end_after_ten_unreadable_seconds(self):
        results = play(self.rec, list(range(0, 90)) + [None] * 11)
        self.assertEqual(results[-1], "ended")
        self.assertEqual(self.up.rows[-1]["status"], "final")
        self.assertEqual(self.up.rows[-1]["duration_s"], 89)

    def test_short_game_is_dropped(self):
        play(self.rec, list(range(0, 30)) + [None] * 11)
        self.assertIsNone(self.rec.game)
        self.assertEqual([r for r in self.up.rows if r["status"] == "final"], [])

    def test_clock_reset_starts_new_game(self):
        play(self.rec, range(0, 600, 5))
        first = self.rec.game["id"]
        self.assertEqual(play(self.rec, [2, 3, 4], t0=200)[0], "started")
        self.assertNotEqual(self.rec.game["id"], first)

    def test_starts_mid_game_as_partial(self):  # Review Focus 2
        play(self.rec, [540, 541])
        self.assertTrue(self.rec.game["partial"])

    def test_resume_same_game_after_restart(self):  # Review Focus 3
        play(self.rec, range(0, 120))
        first = self.rec.game["id"]
        again = GameRecorder(self.dir, FakeUploader())
        play(again, [125, 126], t0=130)
        self.assertEqual(again.game["id"], first)

    def test_flush_writes_live_game_on_exit(self):
        import csv, json, os
        play(self.rec, [540, 541])
        self.rec.flush(now=2)
        with open(self.rec.path) as f:
            row = json.load(f)
        self.assertEqual((row["status"], row["partial"], row["uploaded"]), ("live", True, False))
        with open(self.rec.path[:-5] + ".csv") as f:
            self.assertEqual(len(list(csv.reader(f))), 2)  # header + one sample


class FinalNamesTest(unittest.TestCase):
    def test_final_snapshot_keeps_names(self):
        up = FakeUploader()
        rec = GameRecorder(tempfile.mkdtemp(), up)
        values = {"blue-1": {"gold": 900, "k": 1, "d": 0, "a": 2, "name": "Tsue"}}
        for c in range(0, 70):
            rec.update(c, TEAM, values, {}, now=float(c))
        for i in range(11):
            rec.update(None, TEAM, {}, {}, now=70.0 + i)
        final = [r for r in up.rows if r["status"] == "final"][-1]["final"]["players"]
        self.assertEqual(final["blue-1"]["name"], "Tsue")
        self.assertIsNone(final["blue-2"]["name"])


POST = {"blue-1": {"hero": "miya", "itemNames": ["boots", None, "?", None, None, None]}}


def finished(rec, crops=None):
    for c in range(0, 70):
        rec.update(c, TEAM, {}, crops or {}, now=float(c))
    for i in range(11):
        rec.update(None, TEAM, {}, {}, now=70.0 + i)


class AttachPostgameTest(unittest.TestCase):
    def setUp(self):
        self.up = FakeUploader()
        self.rec = GameRecorder(tempfile.mkdtemp(), self.up)

    def test_attach_after_end_rewrites_and_pushes(self):
        finished(self.rec)
        pushes = len(self.up.rows)
        self.assertEqual(self.rec.attach_postgame(POST), "attached")
        self.assertEqual(len(self.up.rows), pushes + 1)
        row = self.up.rows[-1]
        self.assertEqual(row["status"], "final")
        self.assertEqual(row["final"]["players"]["blue-1"]["hero"], "miya")
        self.assertEqual(row["final"]["players"]["blue-1"]["itemNames"][0], "boots")
        self.assertNotIn("hero", row["final"]["players"]["blue-2"])
        with open(self.rec.last_final_path) as f:
            on_disk = json.load(f)
        self.assertEqual(on_disk["final"]["players"]["blue-1"]["hero"], "miya")
        self.assertFalse(on_disk["uploaded"])

    def test_attach_before_end_waits_for_end(self):  # Review Focus 5
        for c in range(0, 70):
            self.rec.update(c, TEAM, {}, {}, now=float(c))
        self.rec.update(None, TEAM, {}, {}, now=70.0)  # clock just went away
        self.assertEqual(self.rec.attach_postgame(POST), "waiting")
        for i in range(1, 11):
            self.rec.update(None, TEAM, {}, {}, now=70.0 + i)
        final = [r for r in self.up.rows if r["status"] == "final"][-1]
        self.assertEqual(final["final"]["players"]["blue-1"]["hero"], "miya")

    def test_post_match_numbers_replace_the_hud_and_sum_per_side(self):
        finished(self.rec)
        post = {f"blue-{r}": {"hero": "miya", "itemNames": [None] * 6, "name": f"P{r}", "k": r, "d": 1, "a": 2,
                              "gold": 1000 * r} for r in range(1, 6)}
        post["red-1"] = {"hero": "zilong", "itemNames": [None] * 6, "name": None, "k": None, "d": None, "a": None,
                         "gold": 4321}
        self.rec.attach_postgame(post, 754)
        row = self.up.rows[-1]
        blue1 = row["final"]["players"]["blue-1"]
        self.assertEqual((blue1["name"], blue1["k"], blue1["gold"]), ("P1", 1, 1000))
        self.assertEqual(row["final"]["teams"]["blue"]["gold"], 15000)
        self.assertEqual(row["final"]["teams"]["blue"]["kills"], 15)
        self.assertEqual(row["final"]["teams"]["red"]["gold"], 1000)  # only 1 red row read: the HUD's stays
        self.assertEqual(row["final"]["players"]["red-1"]["gold"], 4321)
        self.assertNotIn("name", {k for k, v in row["final"]["players"]["red-1"].items() if v is not None})
        self.assertEqual(row["duration_s"], 754)

    def test_no_duration_keeps_the_clock(self):
        finished(self.rec)
        self.rec.attach_postgame(POST)
        self.assertEqual(self.up.rows[-1]["duration_s"], 69)

    def test_attach_with_no_finished_game_is_dropped(self):  # Review Focus 5
        self.assertEqual(self.rec.attach_postgame(POST), "dropped")
        self.assertEqual(self.up.rows, [])

    def test_last_final_portraits(self):
        self.assertEqual(self.rec.last_final_portraits(), {})
        finished(self.rec, {"red-2-portrait": "data:image/webp;base64,AAAA"})
        self.assertEqual(self.rec.last_final_portraits(), {"red-2": "data:image/webp;base64,AAAA"})
