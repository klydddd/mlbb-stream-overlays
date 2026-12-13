"""
Draft screen reader: pure helpers for ingame_stats_bot.py. Reads the 10 bans and 10 picks off MLBB's
draft screen and decides when each one is locked in, so the controller can fill its draft boxes
({type: "draft-read", slot, hero}). No capture or WebSocket code here, so it can be tested on its own
(tests/test_draft_reader.py, frames in draft_samples/).

Bans match the wiki hero icons (icon_match.IconMatcher, like post-match portraits); an empty ban
("?" or a padlock) never shows a hover, so a ban is final once its read is steady.
Picks are read as text off the banner in the middle ("Hirara / Ceau Fortis"), which names a hero only
once it is locked in, so skins don't matter. The reader follows the controller's draft order (PHASES):
one pick shows one banner in the centre, two picks show two, left for the first slot, right for the second.
A countdown jump (a value seen ticking down by one, so a misread digit never fakes one) with nothing read
since the previous jump skips the phase, so a missed read never stalls the order.
"""

import os
from difflib import SequenceMatcher

import cv2

from icon_match import SEARCH, around

# region name -> controller id. Red bans count from the RIGHT (red-ban-1 is the rightmost icon).
BAN_SLOTS = {**{f"blue-ban-{i}": f"ban-{n}" for i, n in enumerate((1, 3, 5, 8, 10), 1)},
             **{f"red-ban-{i}": f"ban-{n}" for i, n in enumerate((2, 4, 6, 7, 9), 1)}}
STEADY_READS = 3      # same ban / pick name read this many frames in a row -> final
RESET_JUMP = 2        # s: the countdown going up by more than this is a new phase
COUNTDOWN_MAX = 90    # s: longer than any draft timer; the in-game clock under the same box reads more
EMPTY_SECONDS = 3.0   # every ban empty this long -> a new draft: forget what was sent
GONE_SECONDS = 60.0   # no draft on screen this long (the game started) -> forget it too

BAN_MIN_SCORE = 0.8   # real bans 0.89+; an empty "?" ban scores ~0.60 as Gloo
NAME_MIN_SCORE = 0.8  # recogniser confidence for a banner name
NAME_MIN_RATIO = 0.85 # letters-only similarity to a hero's slug ("BelerickX" 0.94; cut-off "Hira" 0.8)
BANNER_SHIFT = 0.151  # of the frame width: the two-pick banners sit this far left / right of the centre one
BANNER_WIDEN = 1.12   # ...and are this much wider
RED_BANNER = -30      # mean blue-minus-red of a box's coloured pixels: red banners -69..-107, blue ones and the screen +6..+93
RED_PICKS = {"pick-2", "pick-3", "pick-6", "pick-7", "pick-10"}


def parse_countdown(text):
    """'00.23' (the colon reads as '.') -> 23, '01.00' -> 60; None when no or too many digits, or
    more than COUNTDOWN_MAX (e.g. the in-game clock)."""
    d = "".join(c for c in text or "" if c.isdigit())
    if not d or len(d) > 4:
        return None
    v = int(d[:-2] or 0) * 60 + int(d[-2:]) if len(d) > 2 else int(d)
    return v if v <= COUNTDOWN_MAX else None


def hero_slugs(folder):
    """The wiki icon slugs (frontend/Assets/icons/heroes, from fetch_icons.py): every name the reader can send."""
    return sorted(f[:-4] for f in os.listdir(folder) if f.endswith(".png"))


def _letters(text):
    return "".join(c for c in (text or "").lower() if "a" <= c <= "z")


def hero_from_text(text, score, slugs):
    """A banner's hero-name read -> the closest slug, or None when unsure, too short or not close enough."""
    got = _letters(text)
    if score < NAME_MIN_SCORE or len(got) < 3:
        return None
    best = max(slugs, key=lambda s: SequenceMatcher(None, got, _letters(s)).ratio(), default=None)
    return best if best and SequenceMatcher(None, got, _letters(best)).ratio() >= NAME_MIN_RATIO else None


def banner_is_red(crop):
    """A red team's banner fills the box (else a blue one, or none): the other team's banner is never read."""
    px = crop.reshape(-1, 3).astype(int)
    coloured = px[px.max(1) - px.min(1) > 60]
    return len(coloured) > 0 and (coloured[:, 0] - coloured[:, 2]).mean() < RED_BANNER


def banner_boxes(center, frame_w):
    """The two-pick banners' name boxes, from the centre one (same height, moved and widened)."""
    x, y, w, h = center
    cx, shift, w2 = x + w / 2, round(BANNER_SHIFT * frame_w), round(w * BANNER_WIDEN)
    return {"name-left": (round(cx - shift - w2 / 2), y, w2, h), "name-right": (round(cx + shift - w2 / 2), y, w2, h)}


def _crop(frame, box):
    x, y, w, h = box
    return frame[max(0, y):max(0, y + h), max(0, x):max(0, x + w)]


def read_bans(frame, boxes, heroes):
    """{ban id: icon slug or None}. boxes: {region name: (x, y, w, h)}."""
    out = {}
    for region, slot in BAN_SLOTS.items():
        slug, score = heroes.match(around(frame, boxes[region]), pad=SEARCH)
        out[slot] = slug if score >= BAN_MIN_SCORE else None
    return out


def draft_message(slot, slug):
    return {"type": "draft-read", "slot": slot, "hero": slug}


# the controller's draft order (frontend/js/draftPhaseCore.js FIVE_BAN_PHASES, phases 1-17)
PHASES = [[f"ban-{i}"] for i in range(1, 7)] + [["pick-1"], ["pick-2", "pick-3"], ["pick-4", "pick-5"], ["pick-6"]] \
    + [[f"ban-{i}"] for i in range(7, 11)] + [["pick-7"], ["pick-8", "pick-9"], ["pick-10"]]


class DraftTracker:
    """Turns per-frame reads into finals, following PHASES. Bans: any ban slot, steady icon reads.
    Picks: only the current phase's slots, steady banner name reads (the banner names a hero only once
    it is locked in). A phase ends when its slots are final; a confirmed countdown jump with no progress
    since the previous jump skips it (a missed read: the operator types that slot)."""

    def __init__(self):
        self.finals = {}
        self.streaks = {}        # slot -> (slug, reads in a row)
        self.phase = 0           # index into PHASES
        self.jump_phase = 0      # self.phase at the last countdown jump
        self.empty_since = None
        self.unread_since = None
        self.last = None         # last confirmed countdown (seen ticking down by one)
        self.run = None          # value being read now
        self.wait = None         # countdown at the last phase change, until the new phase's timer shows (higher)

    def _forget(self):
        self.finals, self.streaks, self.phase, self.jump_phase, self.wait = {}, {}, 0, 0, None

    def pick_regions(self):
        """{pick id: name box} for the current phase: centre for one pick, left/right for two."""
        slots = PHASES[self.phase] if self.phase < len(PHASES) else []
        if not slots or not slots[0].startswith("pick"):
            return {}
        return {slots[0]: "name-center"} if len(slots) == 1 else dict(zip(slots, ("name-left", "name-right")))

    def _final(self, slot, slug, out):
        if slug and slot not in self.finals and slug not in self.finals.values():
            self.finals[slot] = slug
            out.append((slot, slug))

    def _steady(self, reads, out):
        for slot, slug in reads.items():
            if slot in self.finals:
                continue
            prev, n = self.streaks.get(slot, (None, 0))
            n = n + 1 if slug and slug == prev else 1
            self.streaks[slot] = (slug, n)
            if slug and n >= STEADY_READS:
                self._final(slot, slug, out)

    def feed(self, bans, names, countdown, now):
        """bans: {ban id: slug or None}, or None when they weren't read (no draft on screen).
        names: {pick id: slug or None} read from pick_regions()'s boxes."""
        out = []
        if bans is None:
            if self.unread_since is None:
                self.unread_since = now
            elif now - self.unread_since >= GONE_SECONDS:
                self._forget()
        else:
            self.unread_since = None
            if any(bans.values()):
                self.empty_since = None
            elif self.empty_since is None:
                self.empty_since = now
            elif now - self.empty_since >= EMPTY_SECONDS and (self.finals or self.phase):
                self._forget()
            self._steady(bans, out)
        # the last phase's banner can stay up (a centred one is split by the left/right boxes: "Mathilda" -> "ilda"
        # -> Hilda), so the new phase is read once its own timer shows, higher than the old one
        if self.wait is not None and countdown is not None and (self.wait is True or countdown > self.wait):
            self.wait = None
        if self.wait is None:
            self._steady({s: v for s, v in names.items() if s in self.pick_regions()}, out)
        phase = self.phase
        self._advance()
        if self.phase != phase:
            self.wait = countdown if countdown is not None else (self.run if self.run is not None else True)
        self._countdown(countdown)
        return out

    def _advance(self):
        while self.phase < len(PHASES) and all(s in self.finals for s in PHASES[self.phase]):
            self.phase += 1

    def _countdown(self, w):
        if w is None:
            return
        if self.run is not None and w == self.run - 1:  # ticked down: the run's value was real
            if self.last is not None and self.run > self.last + RESET_JUMP:  # a new phase started
                if self.phase == self.jump_phase and self.phase < len(PHASES):
                    self.phase += 1  # nothing was read in the phase that just ended
                    self._advance()
                self.jump_phase, self.wait = self.phase, None
            self.last = self.run
        self.run = w

    def messages(self):
        return [draft_message(slot, slug) for slot, slug in self.finals.items()]


class DraftReader:
    """Frames in, new draft-read messages out. boxes(frame) -> {region name: (x, y, w, h)} with the
    BAN_SLOTS names, "countdown" and "name-center"; ocr: player_stats.NameOCR; read_countdown(crop) -> s or None."""

    def __init__(self, boxes, heroes, slugs, ocr, read_countdown):
        self.boxes, self.heroes, self.slugs, self.ocr, self.read_countdown = boxes, heroes, slugs, ocr, read_countdown
        self.tracker = DraftTracker()

    def name_boxes(self, frame):
        b = self.boxes(frame)["name-center"]
        return {"name-center": b, **banner_boxes(b, frame.shape[1])}

    def read_names(self, frame, slots):
        """{pick id: name box} -> {pick id: slug or None}; a banner of the other team's colour reads as None."""
        boxes, out = self.name_boxes(frame), {}
        for slot, region in slots.items():
            crop = _crop(frame, boxes[region])
            if not crop.size or banner_is_red(crop) != (slot in RED_PICKS):
                out[slot] = None
                continue
            out[slot] = hero_from_text(*self.ocr.read(cv2.cvtColor(crop, cv2.COLOR_BGR2BGRA)), self.slugs)
        return out

    def feed(self, frame, now):
        b = self.boxes(frame)
        count = self.read_countdown(_crop(frame, b["countdown"]))
        # bans cost ~0.2 s a frame: only read them while the draft countdown is on screen
        bans = read_bans(frame, b, self.heroes) if count is not None else None
        regions = self.tracker.pick_regions()  # this phase's banners only: ~7 ms each
        names = self.read_names(frame, regions) if regions and self.tracker.wait is None else {}
        return [draft_message(slot, slug) for slot, slug in self.tracker.feed(bans, names, count, now)]

    def messages(self):
        return self.tracker.messages()
