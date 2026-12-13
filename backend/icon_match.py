"""
Post-match screen reader: pure helpers for ingame_stats_bot.py. Recognises each player's hero
and 6 items on MLBB's post-match table by matching the crops against the wiki icons in
frontend/Assets/icons/ (fetch_icons.py), so the post-game summary can draw the clean icons.
No capture or WebSocket code here, so it can be tested on its own (tests/test_icon_match.py,
frames in postgame_samples/).

Region names: "<half>-<row>-portrait" and "<half>-<row>-item-<n>", half "left"/"right"
(the post-match table's sides; which one is blue is worked out later by assign_rows). Optional text
boxes, read with the name recogniser (player_stats.NameOCR): "<half>-<row>-name", "-kda" (the three
numbers, read as equal thirds: read whole the spaces get lost), "-gold", and the table's "duration".
"""

import os
import re
from collections import Counter

import cv2
import numpy as np

from player_stats import ITEM_SLOTS, NAME_MIN_SCORE, NAME_SCALE, ROWS, is_empty_slot, name_picture

HALVES = ("left", "right")
COMPARE = 32              # px: crops and icons are compared at this size
MATCH_MIDDLE = 0.8        # fraction of an item box compared
PORTRAIT_MIDDLE = 0.6     # portraits: only the face (it still slides within the box); badges sit on the edge
ZOOMS = (0.84, 0.92, 1.0, 1.08, 1.16, 1.24)  # item sizes tried: boxes drawn too big (< 1) or tight, icon art framed wider
PORTRAIT_ZOOMS = (0.8, 0.9, 1.0, 1.1, 1.2)  # portraits: boxes drawn up to 20% too big still match
NEAR = 1                  # px (at COMPARE scale) around the winner's spot where the runner-up is read
ANY_LEAD = 0.02           # ...and beat every other icon's best fit anywhere in the search area by this much
SEARCH = 0.15             # item box widths searched on every side: a hand-drawn box a few px off still matches
MIN_SCORE = 0.5           # tuned on postgame_samples/
MIN_LEAD = 0.05           # the best icon must beat the runner-up by this much
SCREEN_MIN_HEROES = 6     # recognised portraits that mean the post-match table is on screen (815 px sample: 6)
EMPTY_STD = 5             # grey std (0-255) of a slot's middle: an empty post-match slot is flat (< 3)
COVERED_STD = 20          # flatter than this but not empty: a chat bubble over the slot (~10); items are > 30
BUBBLE_PLAIN = 0.62       # share of a slot in one plain colour: chat bubble text 0.64-0.82, items <= 0.59
UNKNOWN = "?"
TEXT_FIELDS = ("name", "k", "d", "a", "gold")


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
    def __init__(self, icons, middle=MATCH_MIDDLE, zooms=ZOOMS):
        # each icon's middle at every zoom, as a COMPARE px template that slides over the crop
        self.middle, self.zooms = middle, zooms
        self.refs = {}
        for s, img in icons.items():
            self.refs[s] = [cv2.resize(_middle(img, middle / (1.1 * z)), (COMPARE, COMPARE), interpolation=cv2.INTER_AREA)
                            for z in zooms]
        # every icon at every zoom as one matrix (rows: _unit vectors), so one product scores them all
        self.slugs = list(self.refs)
        self.bank = _unit(np.stack([r for s in self.slugs for r in self.refs[s]])) if self.slugs else None
        self.rows = {s: np.arange(i * len(zooms), (i + 1) * len(zooms)) for i, s in enumerate(self.slugs)}

    def _image(self, img_bgr, pad):
        # img is a box crop (pad 0) or a box grown by `pad` box widths on every side (around());
        # sized so the box's middle is COMPARE px, leaving room for the icon to slide
        size = max(COMPARE + 1, round(COMPARE * (1 + 2 * pad) / self.middle))
        return cv2.resize(img_bgr, (size, size), interpolation=cv2.INTER_AREA)

    def _maps(self, t, only):
        # {slug: correlation at every position}, best over the zooms. Same numbers as cv2.matchTemplate
        # TM_CCOEFF_NORMED (per-channel means), but one matrix product instead of a call per icon and zoom
        slugs = [s for s in (only if only is not None else self.slugs) if s in self.refs]
        if not slugs:
            return {}
        win = np.lib.stride_tricks.sliding_window_view(t, (COMPARE, COMPARE, 3))[:, :, 0]
        h, w = win.shape[:2]
        bank = self.bank if only is None else self.bank[np.concatenate([self.rows[s] for s in slugs])]
        sc = (_unit(win.reshape(h * w, COMPARE, COMPARE, 3)) @ bank.T).reshape(h, w, len(slugs), len(self.zooms)).max(axis=3)
        return {s: sc[:, :, i] for i, s in enumerate(slugs)}

    def scores(self, img_bgr, only=None, pad=0.0):
        """{slug: best correlation anywhere in img}."""
        return {s: float(m.max()) for s, m in self._maps(self._image(img_bgr, pad), only).items()}

    def match(self, img_bgr, only=None, pad=0.0):
        """(slug or None, best score): None when the best is weak, too close to the runner-up at the
        same spot, or nearly tied with an icon fitting somewhere else in the search area."""
        if img_bgr is None or img_bgr.size == 0:
            return None, 0.0
        maps = self._maps(self._image(img_bgr, pad), only)
        if not maps:
            return None, 0.0
        slug = max(maps, key=lambda s: maps[s].max())
        m = maps[slug]
        y, x = np.unravel_index(int(m.argmax()), m.shape)
        near = (slice(max(0, y - NEAR), y + NEAR + 1), slice(max(0, x - NEAR), x + NEAR + 1))
        best = float(m.max())
        second = max((float(o[near].max()) for s, o in maps.items() if s != slug), default=-1.0)
        anywhere = max((float(o.max()) for s, o in maps.items() if s != slug), default=-1.0)
        if best < MIN_SCORE or best - second < MIN_LEAD or best - anywhere < ANY_LEAD:
            return None, best
        return slug, best


def _unit(imgs):
    """(n, COMPARE, COMPARE, 3) images -> (n, COMPARE*COMPARE*3) rows: each channel minus its mean, unit length."""
    v = imgs.reshape(len(imgs), -1, 3).astype(np.float32)
    v = (v - v.mean(axis=1, keepdims=True)).reshape(len(imgs), -1)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-6)


def _crop(frame, box):
    x, y, w, h = box
    return frame[max(0, y):max(0, y + h), max(0, x):max(0, x + w)]  # wholly off the frame -> empty, not wrapped


def around(frame, box, pad=SEARCH):
    """The box grown by `pad` box widths on every side (edge pixels repeated past the frame)."""
    x, y, w, h = box
    px, py = round(w * pad), round(h * pad)
    x0, y0, x1, y1 = x - px, y - py, x + w + px, y + h + py
    fh, fw = frame.shape[:2]
    img = frame[max(0, y0):max(0, min(fh, y1)), max(0, x0):max(0, min(fw, x1))]
    if img.size == 0:
        return img
    return cv2.copyMakeBorder(img, max(0, -y0), max(0, y1 - fh), max(0, -x0), max(0, x1 - fw), cv2.BORDER_REPLICATE)


def _plain_share(crop_bgr):
    """Share of the slot's middle close to its median colour: high under a chat bubble (text on a plain fill)."""
    m = cv2.resize(_middle(crop_bgr, 0.8), (32, 32), interpolation=cv2.INTER_AREA).reshape(-1, 3).astype(np.float32)
    return float((np.linalg.norm(m - np.median(m, axis=0), axis=1) < 25).mean())


def _flatness(crop_bgr):
    c = cv2.resize(_middle(crop_bgr, 0.7), (24, 24), interpolation=cv2.INTER_AREA)
    return float(cv2.cvtColor(c, cv2.COLOR_BGR2GRAY).std())


def plain_picture(img_bgr):
    """A box's bright text on transparent (BGRA) with nothing dropped: unlike name_picture, a digit
    joined to art touching the box edge (the gold next to the MVP badge) stays."""
    m = cv2.resize(img_bgr.min(axis=2), None, fx=NAME_SCALE, fy=NAME_SCALE, interpolation=cv2.INTER_CUBIC)
    t, _ = cv2.threshold(m, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    out = np.full(m.shape + (4,), 255, np.uint8)
    out[:, :, 3] = (np.clip((m.astype(np.float32) - (t - 25)) / 50, 0, 1) * 255).astype(np.uint8)
    return out


def _text(frame, box, ocr, picture=name_picture):
    """The recogniser's text in a box, or None (no box, no OCR, no letters, unsure)."""
    if box is None or ocr is None:
        return None
    c = _crop(frame, box)
    pic = picture(c) if c.size else None
    if pic is None:
        return None
    text, score = ocr.read(pic)
    text = (text or "").strip()
    return text if text and score >= NAME_MIN_SCORE else None


def _number(text):
    # art at a box's edge (the MVP badge) can read as a quote or dot beside the digits
    m = re.fullmatch(r"[^\w]*(\d+)[^\w]*", text or "")
    return int(m.group(1)) if m else None


def _name(text):
    # the gender icon next to a name reads as a lone character ("[ Olofsson", "Rafi*5534 c")
    return re.sub(r"^\S\s+(?=\S\S)|\s+\S$", "", text).strip() or None if text else None


def read_texts(frame, regions, key, ocr):
    """{"name", "k", "d", "a", "gold"} of one post-match row; None for anything unread."""
    out = {"name": _name(_text(frame, regions.get(f"{key}-name"), ocr)),
           "gold": _number(_text(frame, regions.get(f"{key}-gold"), ocr, plain_picture))}
    kda = regions.get(f"{key}-kda")
    for i, stat in enumerate("kda"):
        third = None
        if kda is not None:
            x, y, w, h = kda
            third = [x + i * w // 3, y, (i + 1) * w // 3 - i * w // 3, h]
        out[stat] = _number(_text(frame, third, ocr))
    return out


def read_duration(frame, regions, ocr):
    """'Duration 12:34' -> 754 seconds, or None."""
    m = re.search(r"(\d{1,2})[:.](\d{2})", _text(frame, regions.get("duration"), ocr) or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m and int(m.group(2)) < 60 else None


def read_frame(frame, regions, heroes, items, ocr=None):
    """One frame -> {"left-1": {"hero": slug|None, "items": [slug | None (empty) | "?"] * 6,
    "name", "k", "d", "a", "gold" (None if unread)}, ..., "duration": seconds|None}."""
    out = {}
    for half in HALVES:
        for r in range(1, ROWS + 1):
            key = f"{half}-{r}"
            hero, _ = heroes.match(_crop(frame, regions[f"{key}-portrait"]))  # searching wider lets lookalikes in
            row = []
            for n in range(1, ITEM_SLOTS + 1):
                c = _crop(frame, regions[f"{key}-item-{n}"])
                flat = _flatness(c) if c.size else 0.0
                if c.size == 0:
                    row.append(UNKNOWN)
                elif is_empty_slot(c) or flat < EMPTY_STD:
                    row.append(None)
                elif flat < COVERED_STD or _plain_share(c) >= BUBBLE_PLAIN:
                    row.append(UNKNOWN)
                else:
                    row.append(items.match(around(frame, regions[f"{key}-item-{n}"]), pad=SEARCH)[0] or UNKNOWN)
            out[key] = {"hero": hero, "items": row, **read_texts(frame, regions, key, ocr)}
    out["duration"] = read_duration(frame, regions, ocr)
    return out


def rows_of(read):
    """The read's player rows ("left-1".."right-5"), without the table-level "duration"."""
    return {k: v for k, v in read.items() if k != "duration"}


def screen_up(read):
    return sum(1 for v in rows_of(read).values() if v["hero"]) >= SCREEN_MIN_HEROES


class Voter:
    """Per-slot majority over many frames. Unrecognised reads ("?", or no hero) don't vote, so a
    chat bubble over a row for a few seconds can't win; an empty slot beats "?". Text fields
    (name, K/D/A, gold, duration) vote the same way; unread (None) doesn't vote."""

    def __init__(self):
        self.heroes, self.items, self.texts = {}, {}, {}

    def _vote(self, key, value):
        if value is not None:
            self.texts.setdefault(key, Counter())[value] += 1

    def feed(self, read):
        for key, v in rows_of(read).items():
            if v["hero"]:
                self.heroes.setdefault(key, Counter())[v["hero"]] += 1
            for n, item in enumerate(v["items"]):
                if item != UNKNOWN:
                    self.items.setdefault((key, n), Counter())[item] += 1
            for f in TEXT_FIELDS:
                self._vote((key, f), v.get(f))
        self._vote("duration", read.get("duration"))

    def result(self):
        keys = {f"{h}-{r}" for h in HALVES for r in range(1, ROWS + 1)}
        top = lambda c: c.most_common(1)[0][0] if c else None
        out = {key: {"hero": top(self.heroes.get(key)),
                     "items": [top(self.items[(key, n)]) if (key, n) in self.items else UNKNOWN
                               for n in range(ITEM_SLOTS)],
                     **{f: top(self.texts.get((key, f))) for f in TEXT_FIELDS}}
               for key in sorted(keys)}
        out["duration"] = top(self.texts.get("duration"))
        return out


# ---------- pairing the post-match table with the recorded game ----------
# The table's left/right halves and row order need not match the in-game panel rows. Each
# in-game final portrait (a HUD crop in the recorded row) is matched against the wiki icons
# of the 10 recognised post-match heroes: the halves go to the sides they match best, and
# rows within a side pair one-to-one.

PAIR_MIN_SCORE = 0.4     # a HUD portrait vs the wiki icon of its hero; lower and the row keeps its crops
PAIR_MIN_ROWS = 3        # fewer confident pairs on a side and nothing is attached for it


def crop_from_data_url(url):
    """A crop as the bot stores it (player_stats.to_data_url) -> BGR image, or None."""
    import base64
    import binascii

    if not isinstance(url, str) or not url.startswith("data:image/") or ";base64," not in url:
        return None
    try:
        data = base64.b64decode(url.split(",", 1)[1], validate=True)
    except (binascii.Error, ValueError):
        return None
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return img if img is not None and img.size else None


def _best_rows(scores, game_keys, post_keys):
    """Best one-to-one game row -> post row assignment: (total, {game key: (post key, score)})."""
    import itertools

    best = (-1.0, {})
    # permute the longer list, so any subset of it can pair (a hidden post-match hero leaves
    # fewer post rows than game rows, and they need not be the first game rows)
    if len(game_keys) >= len(post_keys):
        options = (zip(perm, post_keys) for perm in itertools.permutations(game_keys, len(post_keys)))
    else:
        options = (zip(game_keys, perm) for perm in itertools.permutations(post_keys, len(game_keys)))
    for option in options:
        pairs = {g: (p, scores[g][p]) for g, p in option}
        total = sum(v for _, v in pairs.values())
        if total > best[0]:
            best = (total, pairs)
    return best


def assign_rows(post, portraits, heroes):
    """post: Voter result keyed "left-1".."right-5"; portraits: {"blue-1": BGR or None} from the
    recorded game. -> {"blue-3": {"hero", "itemNames", "name", "k", "d", "a", "gold"}} for every
    confidently paired row."""
    cands = {half: [f"{half}-{r}" for r in range(1, ROWS + 1) if post.get(f"{half}-{r}", {}).get("hero")]
             for half in HALVES}
    slugs = [post[k]["hero"] for half in HALVES for k in cands[half]]
    game = {side: [f"{side}-{r}" for r in range(1, ROWS + 1) if portraits.get(f"{side}-{r}") is not None]
            for side in ("blue", "red")}
    if not slugs or not (game["blue"] or game["red"]):
        return {}
    scores = {}
    for keys in game.values():
        for g in keys:
            s = heroes.scores(portraits[g], only=slugs)
            scores[g] = {p: s[post[p]["hero"]] for half in HALVES for p in cands[half]}
    options = []
    for blue_half, red_half in (("left", "right"), ("right", "left")):
        tb, pb = _best_rows(scores, game["blue"], cands[blue_half])
        tr, pr = _best_rows(scores, game["red"], cands[red_half])
        options.append((tb + tr, {"blue": pb, "red": pr}))
    _, chosen = max(options, key=lambda o: o[0])
    out = {}
    for side, pairs in chosen.items():
        good = {g: p for g, (p, v) in pairs.items() if v >= PAIR_MIN_SCORE}
        if len(good) < PAIR_MIN_ROWS:
            continue
        for g, p in good.items():
            out[g] = {"hero": post[p]["hero"], "itemNames": list(post[p]["items"]),
                      **{f: post[p].get(f) for f in TEXT_FIELDS}}
    return out


# ---------- when to read ----------

READ_S = 20       # seconds of post-match reads voted over (chat bubbles fade in a few)
READ_EVERY = 1.0  # a full read takes ~1 s at 1334 px: at most one a second
CHECK_EVERY = 2.0 # while no clock: a portraits-only check for the post-match table
GONE_S = 3        # the table gone this long ends the read early (with at least MIN_READS)
MIN_READS = 3


class PostgameReader:
    """Watches frames with no game clock for the post-match table, reads it for READ_S and
    returns the Voter result once; idle again until a clock is seen (the next game).
    check(frame) -> bool (table on screen?), read(frame) -> read_frame() result."""

    def __init__(self, check, read):
        self.check, self.read = check, read
        self._idle()
        self.done = False

    def _idle(self):
        self.voter = None
        self.start = self.last_up = self.last_read = None
        self.last_check = float("-inf")
        self.reads = 0

    def feed(self, frame, clock, now):
        if clock is not None:
            self._idle()
            self.done = False
            return None
        if self.done:
            return None
        if self.voter is None:
            if now - self.last_check < CHECK_EVERY:
                return None
            self.last_check = now
            if not self.check(frame):
                return None
            self.voter, self.start, self.last_up, self.last_read = Voter(), now, now, float("-inf")
        if now - self.last_read >= READ_EVERY:
            self.last_read = now
            r = self.read(frame)
            if screen_up(r):
                self.voter.feed(r)
                self.reads += 1
                self.last_up = now
        if now - self.start >= READ_S or now - self.last_up >= GONE_S:
            if self.reads < MIN_READS:
                self._idle()
                return None
            result = self.voter.result()
            self._idle()
            self.done = True
            return result
        return None
