"""
Draft screen reader: pure helpers for ingame_stats_bot.py. Reads each ban and pick off MLBB's draft screen
as it is locked in, so the controller can fill its draft boxes ({type: "draft-read", slot, hero}) and
follow the game's phase ({type: "draft-phase-read", phase}). No capture or WebSocket code here, so it can
be tested on its own (tests/test_draft_reader.py, frames in draft_samples/).

Every ban and pick is read as text off the banner in the middle ("Hirara / Ceau Fortis"), which names a
hero only once it is locked in, in the team's colour, so skins don't matter. The reader follows the
controller's draft order (PHASES): a ban or a single pick shows one banner in the centre, two picks show
two, left for the first slot, right for the second. A name counts once it has held still for a moment
(a banner sliding in shows part of the name), and a new phase is read once its own timer shows (the old
banner slides out). A countdown jump (a value seen ticking down by one, so a misread digit never fakes
one) with nothing read since the previous jump skips the phase, so a missed read never stalls the order.
"""

import os
from difflib import SequenceMatcher

import cv2

STEADY_READS = 2      # same name read this many frames in a row (a quick pick's banner holds ~1 s: 2 reads at 2 fps)...
STEADY_SECONDS = 0.5  # ...over at least this long -> final (a sliding banner's partial name doesn't last)
RESET_JUMP = 2        # s: the countdown going up by more than this is a new phase
COUNTDOWN_MAX = 90    # s: longer than any draft timer; the in-game clock under the same box reads more
GONE_SECONDS = 60.0   # no draft countdown this long (the game started) -> forget the draft
COUNTING_SECONDS = 3.0  # a draft countdown read this recently: the draft is on screen (the bot reads faster)

NAME_MIN_SCORE = 0.8  # recogniser confidence for a banner name that is close to a hero's...
NAME_EXACT_SCORE = 0.7  # ...and for one that is exactly a hero's (the art behind it: "Kagura" reads 0.76-0.98; a cut "Valer" 0.73 isn't)
NAME_MIN_RATIO = 0.85 # letters-only similarity to a hero's slug ("BelerickX" 0.94; cut-off "Hira" 0.8)
BANNER_REACH = 0.415  # of the frame width: the two-pick boxes reach this far out from the centre line (inside the flags)
BANNER_OVERLAP = 0.003  # ...and this far past it
RED_BANNER = 0        # mean blue-minus-red of a box's bright coloured pixels (the name): red names -95..-125, blue +107
RED_SLOTS = {"pick-2", "pick-3", "pick-6", "pick-7", "pick-10", "ban-2", "ban-4", "ban-6", "ban-7", "ban-9"}

# the controller's draft order (frontend/js/draftPhaseCore.js FIVE_BAN_PHASES, phases 1-17; 18 = done)
PHASES = [[f"ban-{i}"] for i in range(1, 7)] + [["pick-1"], ["pick-2", "pick-3"], ["pick-4", "pick-5"], ["pick-6"]] \
    + [[f"ban-{i}"] for i in range(7, 11)] + [["pick-7"], ["pick-8", "pick-9"], ["pick-10"]]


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
    if score < NAME_EXACT_SCORE or len(got) < 3:
        return None
    exact = next((s for s in slugs if _letters(s) == got), None)
    if exact or score < NAME_MIN_SCORE:
        return exact
    best = max(slugs, key=lambda s: SequenceMatcher(None, got, _letters(s)).ratio(), default=None)
    return best if best and SequenceMatcher(None, got, _letters(best)).ratio() >= NAME_MIN_RATIO else None


def banner_is_red(crop):
    """The box's name is a red team's (else a blue one's, or none): the other team's banner is never read.
    shortcut: a bright scene of the other colour behind the name can outweigh it (that read is then refused);
    measure the glyphs only if that happens."""
    px = crop.reshape(-1, 3).astype(int)
    coloured = px[(px.max(1) > 150) & (px.max(1) - px.min(1) > 60)]
    return len(coloured) > 0 and (coloured[:, 0] - coloured[:, 2]).mean() < RED_BANNER


def banner_boxes(center, frame_w):
    """The two-pick banners' name boxes: the centre box's line, each side of its middle."""
    x, y, w, h = center
    cx, reach, over = x + w / 2, BANNER_REACH * frame_w, BANNER_OVERLAP * frame_w
    left, right = round(cx - reach), round(cx + over)
    return {"name-left": (left, y, right - left, h), "name-right": (round(cx - over), y, right - left, h)}


def _crop(frame, box):
    x, y, w, h = box
    return frame[max(0, y):max(0, y + h), max(0, x):max(0, x + w)]


def draft_message(slot, slug):
    return {"type": "draft-read", "slot": slot, "hero": slug}


def phase_message(phase):
    return {"type": "draft-phase-read", "phase": phase}


class DraftTracker:
    """Turns per-frame name reads into finals, following PHASES: only the current phase's slots are read,
    a name is final once steady, a phase ends when its slots are final, and a confirmed countdown jump with
    no progress since the previous jump skips it (a missed read: the operator types that slot)."""

    def __init__(self):
        self.unread_since = None
        self.ticked = False      # this frame's countdown is one below the last: a real draft timer
        self._forget()

    def _forget(self):
        self.finals, self.streaks, self.phase, self.jump_phase = {}, {}, 0, 0
        self.last = None         # last confirmed countdown (seen ticking down by one)
        self.run = None          # value being read now
        self.wait = True         # countdown at the last phase change (True: none yet), until the new phase's timer shows

    def counting(self, now):
        """A draft countdown was read in the last COUNTING_SECONDS."""
        return self.unread_since is None or now - self.unread_since < COUNTING_SECONDS

    def game_phase(self):
        """The controller's phase number: 1-17 while drafting, 18 once done, 0 before the draft's first timer."""
        return 0 if self.wait is True and not self.phase else self.phase + 1

    def done(self):
        return self.phase >= len(PHASES)

    def regions(self):
        """{slot: name box} for the current phase: centre for one ban or pick, left/right for two picks."""
        slots = PHASES[self.phase] if self.phase < len(PHASES) else []
        return {slots[0]: "name-center"} if len(slots) == 1 else dict(zip(slots, ("name-left", "name-right")))

    def _steady(self, reads, now, out):
        for slot, slug in reads.items():
            if slot in self.finals or not slug:  # an unsure read says nothing: only another hero restarts the streak
                continue
            prev, n, since = self.streaks.get(slot, (None, 0, now))
            prev, n, since = (slug, n + 1, since) if slug == prev else (slug, 1, now)
            self.streaks[slot] = (prev, n, since)
            if slug and n >= STEADY_READS and now - since >= STEADY_SECONDS and slug not in self.finals.values():
                self.finals[slot] = slug
                out.append((slot, slug))

    def feed(self, names, countdown, now):
        """names: {slot: slug or None} read from regions()'s boxes; countdown: s or None."""
        out = []
        if countdown is None:
            if self.unread_since is None:
                self.unread_since = now
            elif now - self.unread_since >= GONE_SECONDS:
                self._forget()
        else:
            self.unread_since = None
        # the last phase's banner can stay up (a centred one is split by the left/right boxes: "Mathilda" -> "ilda"
        # -> Hilda), so the new phase is read once its own timer shows, higher than the old one
        # (the first one must tick: a stray number on the results screen isn't a draft)
        if self.wait is not None and self.wait is not True and countdown is not None and countdown > self.wait:
            self.wait = None
        if self.wait is None:
            self._steady({s: v for s, v in names.items() if s in self.regions()}, now, out)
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
        self.ticked = w is not None and self.run is not None and w == self.run - 1
        if w is None:
            return
        if self.ticked:  # the run's value was real
            if self.wait is True:
                self.wait = None
            if self.last is not None and self.run > self.last + RESET_JUMP:  # a new phase started
                if self.phase == self.jump_phase and self.phase < len(PHASES):
                    self.phase += 1  # nothing was read in the phase that just ended
                    self._advance()
                self.jump_phase, self.wait = self.phase, None
            self.last = self.run
        self.run = w

    def messages(self):
        """Everything known, to resend on reconnect: the finals, then the phase."""
        out = [draft_message(slot, slug) for slot, slug in self.finals.items()]
        return out + ([phase_message(self.game_phase())] if self.game_phase() else [])


class DraftReader:
    """Frames in, new messages out. boxes(frame) -> {region name: (x, y, w, h)} with "countdown" and
    "name-center"; ocr: player_stats.NameOCR; read_countdown(crop) -> s or None."""

    def __init__(self, boxes, slugs, ocr, read_countdown):
        self.boxes, self.slugs, self.ocr, self.read_countdown = boxes, slugs, ocr, read_countdown
        self.tracker = DraftTracker()
        self.sent_phase = 0

    def name_boxes(self, frame):
        b = self.boxes(frame)["name-center"]
        return {"name-center": b, **banner_boxes(b, frame.shape[1])}

    def read_names(self, frame, slots):
        """{slot: name box} -> {slot: slug or None}; a banner of the other team's colour reads as None."""
        boxes, out = self.name_boxes(frame), {}
        for slot, region in slots.items():
            crop = _crop(frame, boxes[region])
            if not crop.size or banner_is_red(crop) != (slot in RED_SLOTS):
                out[slot] = None
                continue
            out[slot] = hero_from_text(*self.ocr.read(cv2.cvtColor(crop, cv2.COLOR_BGR2BGRA)), self.slugs)
        return out

    def feed(self, frame, now):
        count = self.read_countdown(_crop(frame, self.boxes(frame)["countdown"]))
        t = self.tracker
        names = self.read_names(frame, t.regions()) if t.wait is None else {}  # no phase's timer yet: not used
        out = [draft_message(slot, slug) for slot, slug in t.feed(names, count, now)]
        if t.game_phase() != self.sent_phase:
            self.sent_phase = t.game_phase()
            if self.sent_phase:
                out.append(phase_message(self.sent_phase))
        return out

    def messages(self):
        return self.tracker.messages()
