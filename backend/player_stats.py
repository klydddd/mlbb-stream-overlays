"""
Player stats reader: pure helpers for ingame_stats_bot.py's per-player regions
(gold, KDA, portrait and items of all 10 players, plus the game clock).
No capture or WebSocket code here, so it can be tested on its own.
"""

import base64
import re

import cv2
import numpy as np


def parse_kda(text):
    """'2/1/3' -> (2, 1, 3); anything else -> None."""
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{1,2})", text or "")
    return tuple(int(g) for g in m.groups()) if m else None


def parse_clock(text):
    """'09:02' -> 542 seconds. The reader keeps only a colon's lower dot, so '09.02' counts too."""
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", text or "")
    if not m or int(m.group(2)) >= 60:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


ROWS = 5
ITEM_SLOTS = 6
SIDES = ("blue", "red")


def grid_rows(first, last_anchor, anchor, rows=ROWS):
    """Boxes for every row from row 1's boxes and the last row's anchor box: rows are evenly
    spaced, so row r is row 1 shifted by r/(rows-1) of the first-to-last anchor offset."""
    dx = last_anchor[0] - first[anchor][0]
    dy = last_anchor[1] - first[anchor][1]
    out = []
    for r in range(rows):
        sx, sy = round(r * dx / (rows - 1)), round(r * dy / (rows - 1))
        out.append({name: [x + sx, y + sy, w, h] for name, (x, y, w, h) in first.items()})
    return out


ICON_SIZE = 48           # crops are sent as ICON_SIZE x ICON_SIZE round WebP images
EMPTY_BRIGHTNESS = 40    # an empty item slot is a black circle: mean V below this
CHANGE_DIFF = 12.0       # mean grey difference (0-255, at 24x24) still counted as the same crop
CROP_AGREE = 3           # same new crop this many reads in a row before it is accepted


def _circle_mask(size, ratio=1.0):
    mask = np.zeros((size, size), np.uint8)
    cv2.circle(mask, (size // 2, size // 2), int(size / 2 * ratio), 255, -1)
    return mask


def icon_crop(img_bgr):
    """ICON_SIZE x ICON_SIZE BGRA, transparent outside the inscribed circle."""
    img = cv2.resize(img_bgr, (ICON_SIZE, ICON_SIZE), interpolation=cv2.INTER_AREA)
    out = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    out[:, :, 3] = _circle_mask(ICON_SIZE)
    return out


def is_empty_slot(img_bgr):
    """An empty item slot is a dark circle: mean brightness inside its inner 70% is low."""
    img = cv2.resize(img_bgr, (ICON_SIZE, ICON_SIZE), interpolation=cv2.INTER_AREA)
    v = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[:, :, 2]
    return cv2.mean(v, mask=_circle_mask(ICON_SIZE, 0.7))[0] < EMPTY_BRIGHTNESS


def to_data_url(bgra):
    """WebP keeps the alpha at ~1 KB a crop (PNG is ~6 KB), so a full snapshot of 70 crops stays well under 300 KB."""
    ok, webp = cv2.imencode(".webp", bgra, [cv2.IMWRITE_WEBP_QUALITY, 85])
    return "data:image/webp;base64," + base64.b64encode(webp.tobytes()).decode("ascii")


def _signature(img_bgr, slot=True):
    """(empty?, 24x24 grey) for comparing crops; an empty item slot is its own state."""
    if slot and is_empty_slot(img_bgr):
        return True, None
    gray = cv2.cvtColor(cv2.resize(img_bgr, (24, 24), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    return False, gray.astype(np.float32)


def _same(a, b):
    if a[0] or b[0]:
        return a[0] == b[0]
    return float(np.abs(a[1] - b[1]).mean()) <= CHANGE_DIFF


class CropTracker:
    """One portrait or item slot. A crop is accepted only after it differs from the accepted
    one and then reads the same CROP_AGREE times in a row, so a cooldown sweep or a flash
    (different every read) never replaces it."""

    def __init__(self, encode=None):
        self.encode = encode     # None: an icon or item slot (round crop, empty = black circle)
        self.known = False
        self.value = None        # data URL, or None for an empty slot
        self.dirty = False       # accepted but not sent yet
        self._accepted = None
        self._candidate = None
        self._streak = 0

    def feed(self, img_bgr):
        sig = _signature(img_bgr, slot=self.encode is None)
        if self._accepted is not None and _same(sig, self._accepted):
            self._candidate, self._streak = None, 0
            return False
        if self._candidate is not None and _same(sig, self._candidate):
            self._streak += 1
        else:
            self._candidate, self._streak = sig, 1
        if self._streak < CROP_AGREE:
            return False
        if self.encode is not None:
            self.value = self.encode(img_bgr)
        else:
            self.value = None if sig[0] else to_data_url(icon_crop(img_bgr))
        self.known = self.dirty = True
        self._accepted, self._candidate, self._streak = sig, None, 0
        return True


def gold_consistent(row_golds, team_gold, tol=0.03):
    """Do a team's 5 row golds add up to its top-bar gold? The top bar rounds to 0.1k, so
    allow max(100, tol of it). Unknown values can't disagree."""
    if team_gold is None or any(g is None for g in row_golds):
        return True
    return abs(sum(row_golds) - team_gold) <= max(100, tol * team_gold)


def players_message(clock, values, crops, full):
    """The `ingame-players` message. `values`: {"blue-1": {"gold", "k", "d", "a"}} (confirmed only).
    `crops`: {region name: CropTracker}; only changed crops are sent, or every known one when `full`."""
    players = []
    for key, vals in sorted(values.items()):  # blue-1..5, red-1..5
        side, row = key.split("-")
        players.append({"side": side, "row": int(row), **vals})
    sent = {}
    for name, t in crops.items():
        if t.known and (full or t.dirty):
            sent[name] = t.value
            t.dirty = False
    return {"type": "ingame-players", "full": full, "clock": clock, "players": players, "crops": sent}


def player_values(trackers):
    """{"blue-1": {"gold": 5130, "k": 2, ...}} from trackers named <side>-<row>-<stat>, confirmed values only."""
    out = {}
    for name, t in trackers.items():
        parts = name.split("-")
        if len(parts) == 3 and t.value is not None:
            out.setdefault(f"{parts[0]}-{parts[1]}", {})[parts[2]] = t.value
    return out


# ---------- pairing side-list rows with bottom-panel rows ----------
# The two panels list the same players in different orders. Each side-list row (name, KDA,
# portrait) is paired with the bottom-panel row (gold, items, portrait) showing the same hero
# icon (always the default skin). Pairings are tuples: pairing[L - 1] = panel row of list row L.

PAIR_MIN_SCORE = 0.75   # every pair must match at least this well
PAIR_MIN_LEAD = 0.2     # and the best assignment must beat the next best by this much (summed)
PAIR_AGREE = 3          # the same pairing this many checks in a row before it is used
_FACE_ZOOMS = (24, 27, 30, 33, 36)  # panel icon sizes tried: the list icon is zoomed in more


def _middle(img, frac):
    h, w = img.shape[:2]
    m = (1 - frac) / 2
    return img[int(h * m):int(h * (1 - m)), int(w * m):int(w * (1 - m))]


def _face_score(face, portrait):
    """How well a side-list icon's middle half shows up inside a panel icon, at a few zooms
    (the spell icon, level number and online dot sit on the list icon's edges)."""
    t = cv2.resize(_middle(face, 0.5), (20, 20), interpolation=cv2.INTER_AREA)
    best = -1.0
    for size in _FACE_ZOOMS:
        p = cv2.resize(_middle(portrait, 0.9), (size, size), interpolation=cv2.INTER_AREA)
        score = float(cv2.matchTemplate(p, t, cv2.TM_CCOEFF_NORMED).max())
        best = max(best, 0.0 if np.isnan(score) else score)
    return best


def match_faces(faces, portraits):
    """Side-list icons and panel icons of one team (BGR crops, row order) -> the pairing tuple,
    or None when it isn't clear (a weak pair, or a near-tie between two assignments)."""
    import itertools

    n = len(faces)
    scores = [[_face_score(f, p) for p in portraits] for f in faces]
    ranked = sorted(((sum(scores[i][perm[i]] for i in range(n)), perm) for perm in itertools.permutations(range(n))),
                    reverse=True)
    total, best = ranked[0]
    if min(scores[i][best[i]] for i in range(n)) < PAIR_MIN_SCORE:
        return None
    if len(ranked) > 1 and total - ranked[1][0] < PAIR_MIN_LEAD:
        return None
    return tuple(p + 1 for p in best)


class PairTracker:
    """One team's pairing: a new one is used only after PAIR_AGREE agreeing checks; a failed
    check (None) keeps the current one."""

    def __init__(self):
        self.value = None
        self._candidate, self._streak = None, 0

    def feed(self, pairing):
        if pairing is None or pairing == self.value:
            self._candidate, self._streak = None, 0
            return False
        self._streak = self._streak + 1 if pairing == self._candidate else 1
        self._candidate = pairing
        if self._streak < PAIR_AGREE:
            return False
        self.value, self._candidate, self._streak = pairing, None, 0
        return True


LIST_STATS = ("k", "d", "a", "name")  # what the side list shows; gold is the panel's


def apply_pairing(values, pairings):
    """{"blue-1": {"gold", "k", "d", "a", "name"}} as read (gold by panel row, the rest by list
    row) -> everything by panel row. A side without a pairing keeps its gold and loses the rest."""
    out = {key: {s: v for s, v in vals.items() if s == "gold"} for key, vals in values.items()}
    for key, vals in values.items():
        side, row = key.split("-")
        pairing = pairings.get(side)
        if not pairing:
            continue
        moved = {s: vals[s] for s in LIST_STATS if s in vals}
        if moved:
            out.setdefault(f"{side}-{pairing[int(row) - 1]}", {}).update(moved)
    return {k: v for k, v in out.items() if v}


def pair_crops(crops, pairings):
    """Crops as sent: side-list names move to their panel row (dropped while unpaired), side-list
    faces are only for pairing and never sent, everything else is unchanged."""
    out = {}
    for name, value in crops.items():
        side, row, part = name.split("-", 2)
        if part == "face":
            continue
        if part == "name":
            pairing = pairings.get(side)
            if pairing:
                out[f"{side}-{pairing[int(row) - 1]}-name"] = value
            continue
        out[name] = value
    return out


NAME_SCALE = 3  # name pictures are cut at this many times the screen size


def name_picture(img_bgr):
    """A side-list name box -> its white letters on transparent (BGRA), sides trimmed; None if no letters.
    Shapes touching the top/bottom edge (map details behind the see-through list) and anything
    below the letters' baseline are dropped. Dots on the baseline ('Icke.') stay."""
    m = cv2.resize(img_bgr.min(axis=2), None, fx=NAME_SCALE, fy=NAME_SCALE, interpolation=cv2.INTER_CUBIC)
    t, _ = cv2.threshold(m, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    alpha = np.clip((m.astype(np.float32) - (t - 25)) / 50, 0, 1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats((alpha > 0.5).astype(np.uint8), connectivity=8)
    h = alpha.shape[0]
    parts = [i for i in range(1, n) if stats[i][cv2.CC_STAT_AREA] >= 12
             and stats[i][cv2.CC_STAT_TOP] > 0 and stats[i][cv2.CC_STAT_TOP] + stats[i][cv2.CC_STAT_HEIGHT] < h]
    if not parts:
        return None
    tall = max(stats[i][cv2.CC_STAT_HEIGHT] for i in parts)
    baseline = max(stats[i][cv2.CC_STAT_TOP] + stats[i][cv2.CC_STAT_HEIGHT] for i in parts
                   if stats[i][cv2.CC_STAT_HEIGHT] >= 0.5 * tall)
    keep = np.zeros(alpha.shape, np.uint8)
    for i in parts:
        if stats[i][cv2.CC_STAT_TOP] < baseline - 0.15 * tall:  # starts above the baseline: a letter or a dot on it
            keep[labels == i] = 1
    if not keep.any():
        return None
    keep = cv2.dilate(keep, np.ones((3, 3), np.uint8))
    alpha *= keep
    # trim the sides only: every name keeps the box's height, so all names show at one scale
    # (trimming "ceau" to its letters would blow it up next to "Tsue")
    xs = np.where((alpha > 0.1).any(axis=0))[0]
    alpha = alpha[:, max(0, xs.min() - 2):xs.max() + 3]
    out = np.full(alpha.shape + (4,), 255, np.uint8)
    out[:, :, 3] = (alpha * 255).astype(np.uint8)
    return out


def name_data_url(img_bgr):
    """A name box as sent: its name picture, or None when there are no letters."""
    pic = name_picture(img_bgr)
    return to_data_url(pic) if pic is not None else None


# ---------- names as text ----------
# Each name picture is read with RapidOCR's recogniser only (no text detection: the picture is
# already one line), ~3 ms a read. Names don't change during a game, so a name is read only until
# NAME_AGREE confident reads agree; until then the overlays fall back to the name picture.

NAME_MIN_SCORE = 0.7   # recogniser confidence
NAME_AGREE = 3


def ocr_input(pic_bgra):
    """A name picture as the recogniser reads it best: white letters on black, with a border."""
    a = pic_bgra[:, :, 3:4].astype(np.float32) / 255
    img = (pic_bgra[:, :, :3].astype(np.float32) * a).astype(np.uint8)
    return cv2.copyMakeBorder(img, 8, 8, 8, 8, cv2.BORDER_CONSTANT, value=(0, 0, 0))


def _ctc_decode(preds, characters):
    """Greedy CTC decode -> (text, mean character confidence).
    Averages only the decoded characters (RapidOCR 1.2's CTCLabelDecode appends a 1e-50
    placeholder that pulls short names down by len/(len+1))."""
    idx = preds[0].argmax(axis=1)
    prob = preds[0].max(axis=1)
    chars, confs = [], []
    for t, (i, p) in enumerate(zip(idx, prob)):
        if i == 0 or (t > 0 and idx[t - 1] == i):
            continue
        chars.append(characters[int(i)])
        confs.append(float(p))
    return "".join(chars), (sum(confs) / len(confs) if confs else 0.0)


class NameTracker:
    """One player's name: used once NAME_AGREE reads in a row give the same text with a score of
    at least NAME_MIN_SCORE. An unsure or blank read breaks the streak."""

    def __init__(self):
        self.value = None
        self._candidate, self._streak = None, 0

    def feed(self, text, score):
        text = (text or "").strip()
        if not text or score < NAME_MIN_SCORE:
            self._candidate, self._streak = None, 0
            return False
        self._streak = self._streak + 1 if text == self._candidate else 1
        self._candidate = text
        if self._streak < NAME_AGREE or text == self.value:
            return False
        self.value = text
        return True


def _one_core(session):
    """RapidOCR's session on one thread: the default spreads a ~9 ms read over every core at several times the
    CPU, which OBS needs. Its constructor has no thread setting in every version, so the model is loaded again."""
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.log_severity_level = 4
    session.session = ort.InferenceSession(session.session._model_path, opts, providers=["CPUExecutionProvider"])


class NameOCR:
    """RapidOCR's recogniser, loaded on first use. Without rapidocr-onnxruntime installed,
    every read is (None, 0) and the overlays keep showing name pictures."""

    def __init__(self):
        self._engine = None
        self.available = None

    def read(self, pic_bgra):
        if pic_bgra is None:
            return None, 0.0
        if self.available is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
                self._engine = RapidOCR()
                self.available = True
            except Exception as e:  # not installed, or the model failed to load
                print(f"Names stay pictures: text reading is unavailable ({e}).")
                self.available = False
            else:
                try:
                    _one_core(self._engine.text_recognizer.session)
                except Exception as e:  # another RapidOCR version: still reads, on every core
                    print(f"Text reading uses every core ({e}).")
        if not self.available:
            return None, 0.0
        img = ocr_input(pic_bgra)
        rec = self._engine.text_recognizer
        # Pad narrow single names to the recogniser's native width (0.0-padded in resize_norm_img)
        # so short names like "vi1l" aren't squished to a handful of CTC timesteps.
        _, rec_h, rec_w = rec.rec_image_shape
        max_wh = max(img.shape[1] / img.shape[0], rec_w / rec_h)
        norm = rec.resize_norm_img(img, max_wh)[np.newaxis, :].astype(np.float32)
        preds = rec.session(norm)[0]
        return _ctc_decode(preds, rec.postprocess_op.character)
