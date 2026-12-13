"""
Draft screen reader: pure helpers for ingame_stats_bot.py. Reads the 10 bans and 10 picks off MLBB's
draft screen and decides when each one is locked in, so the controller can fill its draft boxes
({type: "draft-read", slot, hero}). No capture or WebSocket code here, so it can be tested on its own
(tests/test_draft_reader.py, frames in draft_samples/).

Bans never show a hover (an empty ban is a "?" icon): a ban is final once its read is steady.
Picks show the hovered hero, so a pick is final only when the countdown at the top jumps back up
(a new phase started), and only where the last old-phase frame and the frame before the jump agree.
A countdown value counts only once it is seen ticking down by one, so a misread digit never fakes a jump.

Bans match the wiki hero icons (icon_match.IconMatcher, like post-match portraits). Pick cards are a
wider cut of the hero art, so they match the draft art Assets/HeroPick/*.png at several sizes instead;
a skin doesn't match and reads as nothing (cards show the default art until after the draft).
"""

import os

import cv2

from icon_match import SEARCH, around

# region name -> controller id. Red bans count from the RIGHT (red-ban-1 is the rightmost icon).
BAN_SLOTS = {**{f"blue-ban-{i}": f"ban-{n}" for i, n in enumerate((1, 3, 5, 8, 10), 1)},
             **{f"red-ban-{i}": f"ban-{n}" for i, n in enumerate((2, 4, 6, 7, 9), 1)}}
# picks top to bottom
PICK_SLOTS = {**{f"blue-pick-{i}": f"pick-{n}" for i, n in enumerate((1, 4, 5, 8, 9), 1)},
              **{f"red-pick-{i}": f"pick-{n}" for i, n in enumerate((2, 3, 6, 7, 10), 1)}}

STEADY_READS = 3      # same ban read this many frames in a row -> final
RESET_JUMP = 2        # s: the countdown going up by more than this is a new phase
COUNTDOWN_MAX = 90    # s: longer than any draft timer; the in-game clock under the same box reads more
EMPTY_SECONDS = 3.0   # every ban empty this long -> a new draft: forget what was sent
GONE_SECONDS = 60.0   # no draft on screen this long (the game started) -> forget it too

BAN_MIN_SCORE = 0.8   # real bans 0.89+; an empty "?" ban scores ~0.60 as Gloo
PICK_MIN_SCORE = 0.7  # default-art cards 0.76-0.90; skins <= 0.66
PICK_MIN_LEAD = 0.1   # ...over the runner-up: default art >= 0.14, skins <= 0.04
ART_TEMPLATE = (26, 24)           # px (w, h): the card's face box is compared at this size
ART_WIDTHS = range(28, 66, 4)     # px: each art is tried at these widths (box = 40-93% of the art's width)
ART_SLUGS = {"change": "chang-e", "x.borg": "x-borg", "yuzhong": "yu-zhong"}  # HeroPick file -> icon slug


def parse_countdown(text):
    """'00.23' (the colon reads as '.') -> 23, '01.00' -> 60; None when no or too many digits, or
    more than COUNTDOWN_MAX (e.g. the in-game clock)."""
    d = "".join(c for c in text or "" if c.isdigit())
    if not d or len(d) > 4:
        return None
    v = int(d[:-2] or 0) * 60 + int(d[-2:]) if len(d) > 2 else int(d)
    return v if v <= COUNTDOWN_MAX else None


def art_slug(stem):
    """HeroPick file name (no .png) -> the wiki icon slug that js/heroPickArt.js takes."""
    return ART_SLUGS.get(stem, stem.replace("_", "-"))


def load_art(folder):
    """{icon slug: BGR draft art} from Assets/HeroPick."""
    out = {}
    for f in sorted(os.listdir(folder)):
        img = cv2.imread(os.path.join(folder, f)) if f.endswith(".png") else None
        if img is not None:
            out[art_slug(f[:-4])] = img
    return out


class ArtMatcher:
    def __init__(self, arts):
        self.sized = {s: [cv2.resize(img, (w, round(img.shape[0] * w / img.shape[1])), interpolation=cv2.INTER_AREA)
                          for w in ART_WIDTHS] for s, img in arts.items()}

    def match(self, crop_bgr):
        """(slug or None, best score): None unless it is strong and clearly ahead of the runner-up."""
        if crop_bgr is None or crop_bgr.size == 0:
            return None, 0.0
        t = cv2.resize(crop_bgr, ART_TEMPLATE, interpolation=cv2.INTER_AREA)
        scores = sorted(((max(float(cv2.matchTemplate(a, t, cv2.TM_CCOEFF_NORMED).max()) for a in sized), s)
                         for s, sized in self.sized.items()), reverse=True)
        if not scores:
            return None, 0.0
        best, slug = scores[0]
        second = scores[1][0] if len(scores) > 1 else -1.0
        return (slug if best >= PICK_MIN_SCORE and best - second >= PICK_MIN_LEAD else None), best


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


def read_picks(frame, boxes, art, slots):
    """{pick id: icon slug or None} for the given pick ids only (each card costs ~0.16 s)."""
    region = {v: k for k, v in PICK_SLOTS.items()}
    return {slot: art.match(_crop(frame, boxes[region[slot]]))[0] for slot in slots}


def draft_message(slot, slug):
    return {"type": "draft-read", "slot": slot, "hero": slug}


class DraftTracker:
    """Turns per-frame reads into finals. read_picks(frame, [pick ids]) -> {pick id: slug or None}
    reads one of the frames passed to feed() (kept only while needed)."""

    def __init__(self, read_picks):
        self.read_picks = read_picks
        self.finals = {}
        self.streaks = {}        # ban id -> (slug, reads in a row)
        self.empty_since = None
        self.unread_since = None
        self.last = None         # last confirmed countdown (seen ticking down by one)
        self.run = None          # (value, frame before its first read): the value being read now
        self.base = None         # the last frame whose countdown fit the current phase (not a jump)
        self.prev = None

    def _final(self, slot, slug, out):
        if slug and slot not in self.finals and slug not in self.finals.values():
            self.finals[slot] = slug
            out.append((slot, slug))

    def feed(self, bans, countdown, now, frame):
        """bans: {ban id: slug or None}, or None when they weren't read (no draft on screen)."""
        out = []
        if bans is None:
            if self.unread_since is None:
                self.unread_since = now
            elif now - self.unread_since >= GONE_SECONDS:
                self.finals, self.streaks = {}, {}
        else:
            self.unread_since = None
            self._bans(bans, now, out)
        self._countdown(countdown, frame, out)
        self.prev = frame
        return out

    def _bans(self, bans, now, out):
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

    def _countdown(self, w, frame, out):
        if w is None:
            return
        if self.run and w == self.run[0] - 1:  # ticked down: the run's value was real
            self._confirmed(*self.run, out)
        if not self.run or w != self.run[0]:
            self.run = (w, self.prev)
        if self.last is None or w <= self.last + RESET_JUMP:
            self.base = frame

    def _confirmed(self, value, before, out):
        if self.last is not None and value > self.last + RESET_JUMP:
            self._lock_picks(before, out)
        self.last = value

    def _lock_picks(self, before, out):
        # before: may already show the next phase's hover; base: may show an old hover. Final only where both agree.
        if before is None or self.base is None:
            return
        seen = self.read_picks(before, [p for p in PICK_SLOTS.values() if p not in self.finals])
        seen = {slot: slug for slot, slug in seen.items() if slug}
        if not seen:
            return
        old = seen if self.base is before else self.read_picks(self.base, list(seen))
        for slot, slug in seen.items():
            if old.get(slot) == slug:
                self._final(slot, slug, out)

    def messages(self):
        return [draft_message(slot, slug) for slot, slug in self.finals.items()]


class DraftReader:
    """Frames in, new draft-read messages out. boxes(frame) -> {region name: (x, y, w, h)} with the
    BAN_SLOTS and PICK_SLOTS names and "countdown"; read_countdown(crop) -> seconds or None."""

    def __init__(self, boxes, heroes, art, read_countdown):
        self.boxes, self.heroes, self.art, self.read_countdown = boxes, heroes, art, read_countdown
        self.tracker = DraftTracker(lambda frame, slots: read_picks(frame, self.boxes(frame), self.art, slots))

    def feed(self, frame, now):
        b = self.boxes(frame)
        count = self.read_countdown(_crop(frame, b["countdown"]))
        # bans cost ~0.2 s a frame: only read them while the draft countdown is on screen
        bans = read_bans(frame, b, self.heroes) if count is not None else None
        new = self.tracker.feed(bans, count, now, frame)
        return [draft_message(slot, slug) for slot, slug in new]

    def messages(self):
        return self.tracker.messages()
