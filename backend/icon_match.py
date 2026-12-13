"""
Post-match screen reader: pure helpers for ingame_stats_bot.py. Recognises each player's hero
and 6 items on MLBB's post-match table by matching the crops against the wiki icons in
frontend/Assets/icons/ (fetch_icons.py), so the post-game summary can draw the clean icons.
No capture or WebSocket code here, so it can be tested on its own (tests/test_icon_match.py,
frames in postgame_samples/).

Region names: "<half>-<row>-portrait" and "<half>-<row>-item-<n>", half "left"/"right"
(the post-match table's sides; which one is blue is worked out later by assign_rows).
"""

import os
from collections import Counter

import cv2
import numpy as np

from player_stats import ITEM_SLOTS, ROWS, is_empty_slot

HALVES = ("left", "right")
COMPARE = 32              # px: crops and icons are compared at this size
MATCH_MIDDLE = 0.8        # fraction of the box compared: flag/level marks sit on the portrait's edge
ZOOMS = (1.0, 1.08, 1.16, 1.24)  # icon zooms tried (hand-drawn boxes, icon art framed a bit wider)
MIN_SCORE = 0.5           # tuned on postgame_samples/
MIN_LEAD = 0.05           # the best icon must beat the runner-up by this much
SCREEN_MIN_HEROES = 6     # recognised portraits that mean the post-match table is on screen (815 px sample: 6)
EMPTY_STD = 5             # grey std (0-255) of a slot's middle: an empty post-match slot is flat (< 3)
COVERED_STD = 20          # flatter than this but not empty: a chat bubble over the slot (~10); items are > 30
UNKNOWN = "?"


def load_icons(folder):
    """{slug: BGR icon} from <folder>/<slug>.png; transparency becomes black (like an empty slot)."""
    out = {}
    for f in sorted(os.listdir(folder)):
        if not f.endswith(".png"):
            continue
        img = cv2.imread(os.path.join(folder, f), cv2.IMREAD_UNCHANGED)
        if img is None:
            continue
        if img.ndim == 2:
            img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        elif img.shape[2] == 4:
            a = img[:, :, 3:4].astype(np.float32) / 255
            img = (img[:, :, :3].astype(np.float32) * a).astype(np.uint8)
        out[f[:-4]] = img
    return out


def _middle(img, frac):
    h, w = img.shape[:2]
    m = (1 - frac) / 2
    return img[int(h * m):max(int(h * m) + 1, int(h * (1 - m))), int(w * m):max(int(w * m) + 1, int(w * (1 - m)))]


class IconMatcher:
    def __init__(self, icons):
        # each icon at every zoom, a little larger than the crop so the crop can slide over it
        self.refs = {}
        for s, img in icons.items():
            self.refs[s] = [cv2.resize(_middle(img, MATCH_MIDDLE / z), (round(COMPARE * 1.1),) * 2,
                                       interpolation=cv2.INTER_AREA) for z in ZOOMS]

    def scores(self, crop_bgr, only=None):
        """{slug: best correlation} for this crop (round middle, colour)."""
        t = cv2.resize(_middle(crop_bgr, MATCH_MIDDLE), (COMPARE, COMPARE), interpolation=cv2.INTER_AREA)
        out = {}
        for s in (only if only is not None else self.refs):
            best = -1.0
            for ref in self.refs.get(s, ()):
                v = float(cv2.matchTemplate(ref, t, cv2.TM_CCOEFF_NORMED).max())
                best = max(best, 0.0 if np.isnan(v) else v)
            out[s] = best
        return out

    def match(self, crop_bgr, only=None):
        """(slug or None, best score): None when the best is weak or too close to the runner-up."""
        if crop_bgr is None or crop_bgr.size == 0:
            return None, 0.0
        ranked = sorted(self.scores(crop_bgr, only).items(), key=lambda kv: kv[1], reverse=True)
        if not ranked:
            return None, 0.0
        slug, best = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else -1.0
        if best < MIN_SCORE or best - second < MIN_LEAD:
            return None, best
        return slug, best


def _crop(frame, box):
    x, y, w, h = box
    return frame[max(0, y):y + h, max(0, x):x + w]


def _flatness(crop_bgr):
    c = cv2.resize(_middle(crop_bgr, 0.7), (24, 24), interpolation=cv2.INTER_AREA)
    return float(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY).std())


def read_frame(frame, regions, heroes, items):
    """One frame -> {"left-1": {"hero": slug|None, "items": [slug | None (empty) | "?"] * 6}, ...}."""
    out = {}
    for half in HALVES:
        for r in range(1, ROWS + 1):
            key = f"{half}-{r}"
            hero, _ = heroes.match(_crop(frame, regions[f"{key}-portrait"]))
            row = []
            for n in range(1, ITEM_SLOTS + 1):
                c = _crop(frame, regions[f"{key}-item-{n}"])
                flat = _flatness(c) if c.size else 0.0
                if c.size == 0:
                    row.append(UNKNOWN)
                elif is_empty_slot(c) or flat < EMPTY_STD:
                    row.append(None)
                elif flat < COVERED_STD:
                    row.append(UNKNOWN)
                else:
                    row.append(items.match(c)[0] or UNKNOWN)
            out[key] = {"hero": hero, "items": row}
    return out


def screen_up(read):
    return sum(1 for v in read.values() if v["hero"]) >= SCREEN_MIN_HEROES


class Voter:
    """Per-slot majority over many frames. Unrecognised reads ("?", or no hero) don't vote, so a
    chat bubble over a row for a few seconds can't win; an empty slot beats "?"."""

    def __init__(self):
        self.heroes, self.items = {}, {}

    def feed(self, read):
        for key, v in read.items():
            if v["hero"]:
                self.heroes.setdefault(key, Counter())[v["hero"]] += 1
            for n, item in enumerate(v["items"]):
                if item != UNKNOWN:
                    self.items.setdefault((key, n), Counter())[item] += 1

    def result(self):
        keys = {f"{h}-{r}" for h in HALVES for r in range(1, ROWS + 1)}
        top = lambda c: c.most_common(1)[0][0] if c else None
        return {key: {"hero": top(self.heroes.get(key)),
                      "items": [top(self.items[(key, n)]) if (key, n) in self.items else UNKNOWN
                                for n in range(ITEM_SLOTS)]}
                for key in sorted(keys)}
