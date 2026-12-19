import unittest

from match_stage import DRAFT, IN_GAME, POST_GAME, WAITING, MatchStage


class StageTest(unittest.TestCase):
    def setUp(self):
        self.s, self.t = MatchStage(), 0.0

    def game(self, clock=None, numbers=False, seconds=0.25):
        for _ in range(round(seconds / 0.25)):
            self.t += 0.25
            self.s.game(clock, numbers, self.t)
        return self.s.now

    def play(self, start=100):
        self.game(start, True)
        return self.game(start + 1, True)

    def test_whole_match(self):
        self.assertIsNone(self.s.now)
        self.s.draft(ticking=True, done=False)
        self.assertEqual(self.s.now, DRAFT)
        self.s.draft(ticking=False, done=False)  # the timer turns red, or hides while a hero locks in
        self.assertEqual(self.game(seconds=30), DRAFT)
        self.s.draft(ticking=False, done=True)
        self.assertEqual(self.s.now, WAITING)
        self.s.draft(ticking=True, done=True)  # a timer still counting after the last pick
        self.assertEqual(self.game(seconds=60), WAITING)
        self.assertEqual(self.play(1), IN_GAME)
        self.assertEqual(self.game(seconds=2), POST_GAME)
        self.s.draft(ticking=True, done=False)
        self.assertEqual(self.s.now, DRAFT)

    def test_clock_ends_a_draft_with_a_missed_pick(self):
        self.s.draft(ticking=True, done=False)
        self.assertEqual(self.play(1), IN_GAME)

    def test_one_clock_read_or_a_countdown_is_not_the_game(self):
        for clock in (23, 22, 21, 21, 30):
            self.assertIsNone(self.game(clock))

    def test_clock_covered_but_numbers_read_stays_in_game(self):
        self.play()
        self.assertEqual(self.game(None, numbers=True, seconds=9), IN_GAME)
        self.assertEqual(self.game(110), IN_GAME)
        self.assertEqual(self.game(None, numbers=True, seconds=9), IN_GAME)  # counted from the last clock

    def test_junk_number_on_the_results_screen(self):
        self.play()
        self.assertEqual(self.game(None, numbers=True, seconds=10), POST_GAME)

    def test_a_blank_moment_stays_in_game(self):
        self.play()
        self.assertEqual(self.game(seconds=0.75), IN_GAME)
        self.assertEqual(self.game(102, True), IN_GAME)
        self.assertEqual(self.game(seconds=0.75), IN_GAME)

    def test_clock_back_returns_to_the_game(self):
        self.play()
        self.assertEqual(self.game(seconds=3), POST_GAME)
        self.assertEqual(self.play(105), IN_GAME)


class ClockTest(unittest.TestCase):
    def test_gap_and_new_game(self):
        from ingame_stats_bot import ClockTracker

        t = ClockTracker()
        run = lambda lo, hi: [t.feed(s) for s in range(lo, hi) for _ in range(4)]
        run(365, 375)
        self.assertEqual(t.value, 374)
        for _ in range(28):  # covered 7 s
            t.feed(None)
        run(382, 385)
        self.assertEqual(t.value, 384)
        run(584, 585)  # one misread second
        self.assertEqual(t.value, 384)
        run(0, 4)  # the next game
        self.assertEqual(t.value, 3)


class ClassifyTest(unittest.TestCase):
    def test_same_scores_as_match_template(self):
        import cv2
        import numpy as np
        from ingame_stats_bot import GLYPH_H, GLYPH_W, classify, load_templates, unit

        templates = load_templates()
        rng = np.random.default_rng(0)
        a, b = (rng.integers(0, 256, (GLYPH_H, GLYPH_W), np.uint8) for _ in range(2))
        want = cv2.matchTemplate(a.astype(np.float32), b.astype(np.float32), cv2.TM_CCOEFF_NORMED)[0][0]
        self.assertAlmostEqual(float(unit(a) @ unit(b)), float(want), places=5)
        self.assertEqual(classify(np.full((GLYPH_H, GLYPH_W), 255, np.uint8), templates)[1], 0.0)  # a solid block


if __name__ == "__main__":
    unittest.main()
