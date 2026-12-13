"""
Draft screen reader: pure helpers for ingame_stats_bot.py. Reads the 10 bans and 10 picks off MLBB's
draft screen and decides when each one is locked in, so the controller can fill its draft boxes
({type: "draft-read", slot, hero}). No capture or WebSocket code here, so it can be tested on its own
(tests/test_draft_reader.py, frames in draft_samples/).

Bans never show a hover (an empty ban is a "?" icon): a ban is final once its read is steady.
Picks show the hovered hero, so a pick is final only when the countdown at the top jumps back up
(a new phase started), read from the frame before the jump.
"""

# region name -> controller id. Red bans count from the RIGHT (red-ban-1 is the rightmost icon).
BAN_SLOTS = {**{f"blue-ban-{i}": f"ban-{n}" for i, n in enumerate((1, 3, 5, 8, 10), 1)},
             **{f"red-ban-{i}": f"ban-{n}" for i, n in enumerate((2, 4, 6, 7, 9), 1)}}
# picks top to bottom
PICK_SLOTS = {**{f"blue-pick-{i}": f"pick-{n}" for i, n in enumerate((1, 4, 5, 8, 9), 1)},
              **{f"red-pick-{i}": f"pick-{n}" for i, n in enumerate((2, 3, 6, 7, 10), 1)}}

STEADY_READS = 3      # same ban read this many frames in a row -> final
RESET_JUMP = 2        # s: the countdown going up by more than this is a new phase
EMPTY_SECONDS = 3.0   # every ban empty this long -> a new draft: forget what was sent


def parse_countdown(text):
    """'00.23' (the colon reads as '.') -> 23, '01.00' -> 60; None when no or too many digits."""
    d = "".join(c for c in text or "" if c.isdigit())
    if not d or len(d) > 4:
        return None
    return int(d[:-2] or 0) * 60 + int(d[-2:]) if len(d) > 2 else int(d)


def draft_message(slot, slug):
    return {"type": "draft-read", "slot": slot, "hero": slug}


class DraftTracker:
    """Turns per-frame reads into finals. read_picks(before, [pick ids]) -> {pick id: slug or None}
    reads the frame the caller passed as `before` with the frame that started a countdown jump."""

    def __init__(self, read_picks):
        self.read_picks = read_picks
        self.finals = {}
        self.streaks = {}        # ban id -> (slug, reads in a row)
        self.empty_since = None
        self.last = None         # last accepted countdown
        self.pending = None      # (value, before) of a jump waiting for a second higher read

    def _final(self, slot, slug, out):
        if slug and slot not in self.finals and slug not in self.finals.values():
            self.finals[slot] = slug
            out.append((slot, slug))

    def feed(self, bans, countdown, now, before):
        out = []
        if any(bans.values()):
            self.empty_since = None
        elif self.empty_since is None:
            self.empty_since = now
        elif now - self.empty_since >= EMPTY_SECONDS and (self.finals or self.streaks):
            self.finals, self.streaks = {}, {}

        for slot, slug in bans.items():
            if slot in self.finals:
                continue
            prev, n = self.streaks.get(slot, (None, 0))
            n = n + 1 if slug and slug == prev else 1
            self.streaks[slot] = (slug, n)
            if slug and n >= STEADY_READS:
                self._final(slot, slug, out)

        if countdown is not None:
            if self.last is not None and countdown > self.last + RESET_JUMP:
                if self.pending is None:
                    self.pending = (countdown, before)
                else:
                    held = self.pending[1]
                    self.pending, self.last = None, countdown
                    open_picks = [p for p in PICK_SLOTS.values() if p not in self.finals]
                    for slot, slug in self.read_picks(held, open_picks).items():
                        self._final(slot, slug, out)
            else:
                self.pending, self.last = None, countdown
        return out

    def messages(self):
        return [draft_message(slot, slug) for slot, slug in self.finals.items()]
