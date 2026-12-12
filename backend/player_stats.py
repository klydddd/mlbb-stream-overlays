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


def _signature(img_bgr):
    """(empty?, 24x24 grey) for comparing crops; an empty slot is its own state."""
    if is_empty_slot(img_bgr):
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

    def __init__(self):
        self.known = False
        self.value = None        # data URL, or None for an empty slot
        self.dirty = False       # accepted but not sent yet
        self._accepted = None
        self._candidate = None
        self._streak = 0

    def feed(self, img_bgr):
        sig = _signature(img_bgr)
        if self._accepted is not None and _same(sig, self._accepted):
            self._candidate, self._streak = None, 0
            return False
        if self._candidate is not None and _same(sig, self._candidate):
            self._streak += 1
        else:
            self._candidate, self._streak = sig, 1
        if self._streak < CROP_AGREE:
            return False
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
