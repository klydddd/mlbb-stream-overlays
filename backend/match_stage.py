"""
Which part of a match is on screen, for ingame_stats_bot.py: each stage runs only its own readers, so the
bot leaves the CPU to OBS. No capture code here (tests/test_match_stage.py).

draft -> (18/18) waiting -> (game clock) in-game -> (HUD gone) post-game -> (draft timer) draft
A clock counts only once seen going up by one second, a draft timer going down by one (DraftTracker.ticked),
so one misread number never switches the stage.
"""

DRAFT, WAITING, IN_GAME, POST_GAME = "draft", "waiting for the game", "in-game", "post-game"
BLANK_SECONDS = 1.0      # nothing readable in-game this long: the HUD is hidden, a team won
NO_CLOCK_SECONDS = 10.0  # ...or no clock this long (junk on the results table can read as a team number)


class MatchStage:
    def __init__(self):
        self.now = None  # None: not known yet (just started), everything is watched
        self.last_clock = None
        self.clock_at = self.seen_at = 0.0

    def game(self, clock, numbers, now):
        """One frame: the game clock (s or None) and whether any team number was read."""
        ticked = clock is not None and self.last_clock is not None and clock == self.last_clock + 1
        if clock is not None:
            self.last_clock, self.clock_at, self.seen_at = clock, now, now
        elif numbers:
            self.seen_at = now
        if ticked:
            self.now = IN_GAME
        elif self.now == IN_GAME and (now - self.seen_at >= BLANK_SECONDS or now - self.clock_at >= NO_CLOCK_SECONDS):
            self.now = POST_GAME

    def draft(self, ticking, done):
        """After the draft reader's frame (not read in-game): its timer ticked down; all 18 phases are done."""
        if done:
            if self.now == DRAFT:
                self.now = WAITING
        elif ticking:
            self.now = DRAFT
