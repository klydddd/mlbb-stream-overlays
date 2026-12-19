"""
MLBB in-game stats reader.

Reads each team's kills, lord, tower and gold counts off the spectator top bar
and sends them to gameDisplay.html through the WebSocket relay room.

The numbers are small, so this does not use general OCR. The game draws every digit
in the same font, so each number is cut into single characters and each one is
compared with example characters ("templates") in ingame_templates/.

Built-in templates ship with the bot: digits 0-9 drawn in four fonts that match the HUD
font (Arial, Arial Bold, Arial Rounded Bold, Helvetica Neue; *_font-*.png) plus digits
cut from real HUD footage (*_hud-*.png). No labelling is needed.

Workflow (run from backend/):
  1. python ingame_stats_bot.py calibrate   drag a box around each number
  2. python ingame_stats_bot.py run         read and send (add --debug to watch it work)
Optional: `templates` labels extra real examples if some digit keeps reading as "unsure".
Optional: `calibrate-draft` boxes the draft screen's banner name line and countdown; `run` then fills the
controller's draft boxes ({"type": "draft-read", "slot": "pick-4", "hero": "atlas"}) and moves its draft
phase ({"type": "draft-phase-read", "phase": 9}), draft_reader.py.

Every mode accepts --image <screenshot.png> to work from a saved screenshot instead
of a live window, which is handy for setting things up away from the stream PC.
`run --dry-run` prints the messages instead of sending them.

Message sent (only confirmed values, on every change and every few seconds):
  {"type": "ingame-stats", "stats": {"blue": {"kills": 5, "lord": 0, "tower": 2, "gold": 23400},
                                      "red":  {...}}}
"""

import argparse
import glob
import json
import os
import random
import re
import string
import sys
import threading
import time

import cv2
import numpy as np

from match_stage import DRAFT, IN_GAME, POST_GAME, MatchStage

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(SCRIPT_DIR, "ingame_stats_config.json")
TEMPLATE_DIR = os.path.join(SCRIPT_DIR, "ingame_templates")

SIDES = ("blue", "red")
STATS = ("kills", "lord", "tower", "gold")
REGION_NAMES = [f"{side}-{stat}" for side in SIDES for stat in STATS]
GLYPH_LABELS = list("0123456789k/:")
# a filename can't hold "/", so these glyphs are saved under a word
FILE_LABELS = {"slash": "/", "colon": ":"}
LABEL_FILES = {v: k for k, v in FILE_LABELS.items()}

# ---------- reading ----------
SCALE = 4                  # enlarge each crop before thresholding
GLYPH_H, GLYPH_W = 32, 32  # every character is normalised onto this canvas
MIN_COMPONENT_AREA = 20    # in enlarged pixels; smaller blobs are noise
CHAR_WIDTH_RATIO = 0.62    # typical character width / height for this font
MAX_SINGLE_RATIO = 0.95    # a blob wider than this (x height) is treated as touching characters
MATCH_THRESHOLD = 0.75     # a character scoring below this rejects the whole read
MIN_MARGIN = 0.05          # best digit must beat the next-best different digit by this much
DUPLICATE_SCORE = 0.93     # templates mode skips characters already matched this well

# ---------- filtering ----------
AGREE_READS = 3            # same value this many reads in a row before it is accepted
UNUSUAL_READS = 16         # ...or this many for a drop or a big jump (e.g. a new game)
# stat: (lowest, highest, largest normal increase in one step)
LIMITS = {
    "kills": (0, 200, 5),   # a teamfight can add several at once
    "lord": (0, 10, 1),
    "tower": (0, 11, 3),
    "gold": (0, 500_000, 15_000),
    # player stats (player_regions)
    "pgold": (0, 40_000, 3_000),
    "k": (0, 60, 5),
    "d": (0, 60, 2),
    "a": (0, 80, 5),
    "clock": (0, 3_600, 5),
}

DEFAULT_FPS = 4
DRAFT_FPS = 8  # while a draft countdown shows: a quick pick's banner holds ~1 s
HEARTBEAT_SECONDS = 5      # resend everything so a reloaded overlay catches up


# ============================================================
# Capture
# ============================================================

try:
    import mss
except ImportError:
    mss = None

try:
    import pygetwindow as gw
    gw.getAllTitles()  # raises on platforms pygetwindow does not support
except Exception:
    gw = None

try:
    import ctypes
    from ctypes import wintypes

    import win32gui
    import win32ui

    _PrintWindow = ctypes.windll.user32.PrintWindow
    _PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    _PrintWindow.restype = wintypes.BOOL
    DIRECT_CAPTURE = True
except Exception:
    DIRECT_CAPTURE = False


try:
    import Quartz  # pyobjc-framework-Quartz (macOS)

    MAC_CAPTURE = True
except Exception:
    MAC_CAPTURE = False


def mac_windows():
    """[(window id, 'App — Window title')] for normal on-screen windows, front to back."""
    opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    out = []
    for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:
        if w.get("kCGWindowLayer") != 0:
            continue
        owner, name = w.get("kCGWindowOwnerName") or "", w.get("kCGWindowName") or ""
        out.append((w["kCGWindowNumber"], f"{owner} — {name}" if name else owner))
    return out


def find_mac_window(title):
    """Window id for a saved title. Window titles change (browser tabs, OBS scenes), so
    fall back to the same app if the exact title is gone and that app has one window."""
    wins = mac_windows()
    for wid, t in wins:
        if t == title:
            return wid
    owner = title.split(" — ")[0]
    same_app = [wid for wid, t in wins if t.split(" — ")[0] == owner]
    return same_app[0] if len(same_app) == 1 else None


def capture_mac_window(wid):
    """One window's own pixels, even when other windows cover it (not when minimised)."""
    img = Quartz.CGWindowListCreateImage(
        Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow, wid,
        Quartz.kCGWindowImageBoundsIgnoreFraming)
    if img is None:
        return None
    w, h = Quartz.CGImageGetWidth(img), Quartz.CGImageGetHeight(img)
    if w == 0 or h == 0:
        return None
    row = Quartz.CGImageGetBytesPerRow(img)
    data = Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(img))
    # CoreGraphics hands back BGRA rows, padded to bytes-per-row
    return np.frombuffer(data, np.uint8).reshape(h, row // 4, 4)[:, :w, :3].copy()


def capture_hwnd(hwnd):
    """Window contents via PrintWindow, so windows on top of it don't get in the way."""
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return None
    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    try:
        bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
        save_dc.SelectObject(bitmap)
        if not _PrintWindow(hwnd, save_dc.GetSafeHdc(), 2):  # 2 = PW_RENDERFULLCONTENT
            _PrintWindow(hwnd, save_dc.GetSafeHdc(), 0)
        info = bitmap.GetInfo()
        img = np.frombuffer(bitmap.GetBitmapBits(True), dtype=np.uint8)
        img = img.reshape((info["bmHeight"], info["bmWidth"], 4))
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    finally:
        win32gui.DeleteObject(bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)


class Source:
    """Where frames come from: a saved screenshot, a window, or the whole primary monitor."""

    def __init__(self, image=None, window=None):
        self.image = None
        self.window = window
        self.mac_id = None
        self.sct = None
        if image:
            self.image = cv2.imread(image)
            if self.image is None:
                sys.exit(f"Could not read image: {image}")
        elif window and gw is None and not MAC_CAPTURE:
            print("Window capture isn't available here; capturing the primary monitor instead.")
            if sys.platform == "darwin":
                print("  On macOS: pip install pyobjc-framework-Quartz")
            self.window = None
        if self.image is None and mss is not None:
            self.sct = (getattr(mss, "MSS", None) or mss.mss)()

    def describe(self):
        if self.image is not None:
            return "screenshot"
        return f"window '{self.window}'" if self.window else "primary monitor"

    def grab(self):
        if self.image is not None:
            return self.image.copy()
        if self.window and gw is None and MAC_CAPTURE:
            img = capture_mac_window(self.mac_id) if self.mac_id else None
            if img is None:  # first grab, or the window was closed and reopened
                self.mac_id = find_mac_window(self.window)
                img = capture_mac_window(self.mac_id) if self.mac_id else None
            return img
        if self.window:
            wins = gw.getWindowsWithTitle(self.window)
            if not wins:
                return None
            win = wins[0]
            if DIRECT_CAPTURE:
                img = capture_hwnd(win._hWnd)
                if img is not None:
                    return img
            box = {"left": win.left, "top": win.top, "width": win.width, "height": win.height}
        else:
            box = self.sct.monitors[1]
        if self.sct is None:
            sys.exit("Screen capture needs the mss package (pip install mss).")
        return cv2.cvtColor(np.array(self.sct.grab(box)), cv2.COLOR_BGRA2BGR)


BLANK_HELP = (
    "The capture came back as one flat colour.\n"
    "First check the window really shows the game (not a black screen, or a video paused at its end).\n"
    "If it does, on macOS the app running this script has no Screen Recording permission:\n"
    "  System Settings > Privacy & Security > Screen Recording > turn on your terminal app\n"
    "  (Terminal, iTerm, or Visual Studio Code if you run it from VS Code), then quit and reopen that app.\n"
    "Or work from a saved screenshot with --image shot.png."
)


def looks_blank(frame):
    """A capture with almost no variation is a blocked capture, not a real screen."""
    small = frame[::8, ::8]
    return float(small.std()) < 3.0


def pick_window():
    if gw is not None:
        titles = [t for t in gw.getAllTitles() if t.strip()]
    elif MAC_CAPTURE:
        titles = [t for _, t in mac_windows() if t.strip()]
    else:
        print("Window listing isn't available here; using the primary monitor.")
        if sys.platform == "darwin":
            print("  For window capture on macOS: pip install pyobjc-framework-Quartz")
        return None
    print("\nWindows:")
    for i, t in enumerate(titles):
        print(f"  [{i}] {t}")
    while True:
        choice = input("Spectator window number (or part of its title): ").strip()
        if choice.isdigit() and int(choice) < len(titles):
            return titles[int(choice)]
        matches = [t for t in titles if choice.lower() in t.lower()]
        if len(matches) == 1:
            return matches[0]
        print("Pick exactly one window." if matches else "No match.")


# ============================================================
# Config
# ============================================================

def load_config():
    if not os.path.exists(CONFIG_PATH):
        return {}
    with open(CONFIG_PATH) as f:
        return json.load(f)


def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)
    print(f"Saved {CONFIG_PATH}")


def scaled_regions(cfg, frame):
    """Regions in this frame's pixels (scaled if the window size changed since calibration)."""
    fw, fh = cfg.get("frame_size", [frame.shape[1], frame.shape[0]])
    sx, sy = frame.shape[1] / fw, frame.shape[0] / fh
    out = {}
    for name, r in cfg.get("regions", {}).items():
        x, y, w, h = r["box"]
        out[name] = {**r, "box": (round(x * sx), round(y * sy), max(1, round(w * sx)), max(1, round(h * sy)))}
    return out


def scale_player_regions(cfg, frame):
    """player_regions in this frame's pixels, scaled like the top-bar regions."""
    return scaled_regions({**cfg, "regions": cfg["player_regions"]}, frame)


def crop(frame, box):
    x, y, w, h = box
    return frame[max(0, y):y + h, max(0, x):x + w]


# ============================================================
# Image processing
# ============================================================

def channel(crop_bgr, mode):
    """'min' isolates white text on a coloured background; 'max' and 'gray' suit coloured text."""
    if mode == "min":
        return crop_bgr.min(axis=2)
    if mode == "max":
        return crop_bgr.max(axis=2)
    return cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)


def separation(gray):
    """How cleanly Otsu splits this image into two tones (0..1, higher is cleaner)."""
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total == 0 or gray.std() < 1:
        return 0.0
    p = hist / total
    levels = np.arange(256)
    w0 = np.cumsum(p)
    mu = np.cumsum(p * levels)
    mu_t = mu[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mu_t * w0 - mu) ** 2 / (w0 * (1 - w0))
    return float(np.nanmax(between) / gray.var())


def best_channel(crop_bgr):
    """Prefer 'min' (white text): it ignores coloured background such as a lit turret,
    which 'max' and 'gray' pick up as bright. Use another only if 'min' clearly fails."""
    scores = {m: separation(channel(crop_bgr, m)) for m in ("min", "max", "gray")}
    best = max(scores, key=scores.get)
    return "min" if scores["min"] >= 0.8 * scores[best] else best


def binarize(crop_bgr, mode="min"):
    g = channel(crop_bgr, mode)
    g = cv2.resize(g, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC)
    _, bw = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if cv2.countNonZero(bw) > bw.size / 2:  # text is the minority of pixels
        bw = cv2.bitwise_not(bw)
    return bw


def segment(bw):
    """Split a binarised number into characters, left to right.
    Returns a list of ("glyph", image, box) or ("dot", None, box)."""
    n, _, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    height = bw.shape[0]
    # The HUD bar is see-through, so map details (turrets, walls) show up as extra shapes.
    # Digits sit inside the box with a gap above and below; background shapes run into the
    # top or bottom edge, so those are dropped. Left/right edges are kept: gold can grow
    # sideways up to the box edge.
    comps = [tuple(stats[i][:4]) for i in range(1, n)
             if stats[i][cv2.CC_STAT_AREA] >= MIN_COMPONENT_AREA
             and stats[i][cv2.CC_STAT_TOP] > 0
             and stats[i][cv2.CC_STAT_TOP] + stats[i][cv2.CC_STAT_HEIGHT] < height]
    if not comps:
        return []
    tallest = max(h for _, _, _, h in comps)
    baseline = max(y + h for _, y, _, h in comps if h >= 0.6 * tallest)
    out = []
    for x, y, w, h in sorted(comps):
        if h >= 0.6 * tallest:
            for sx, sw in split_touching(bw[y:y + h, x:x + w], tallest):
                piece = bw[y:y + h, x + sx:x + sx + sw]
                rows = np.where(piece.any(axis=1))[0]  # trim to the piece's own height
                if len(rows):
                    py, ph = y + rows[0], rows[-1] - rows[0] + 1
                    out.append(("glyph", bw[py:py + ph, x + sx:x + sx + sw], (x + sx, py, sw, ph)))
        elif h <= 0.35 * tallest and w <= 0.5 * tallest and abs(y + h - baseline) <= 0.2 * tallest:
            out.append(("dot", None, (x, y, w, h)))
        # anything else (specks, icon edges) is ignored
    return out


def split_touching(blob, char_h):
    """Characters that touch come out as one wide blob. Split it into as many pieces as
    its width suggests, cutting at the thinnest column near each expected boundary.
    Returns [(x, width)] within the blob."""
    w = blob.shape[1]
    count = int(round(w / (CHAR_WIDTH_RATIO * char_h)))
    if w <= MAX_SINGLE_RATIO * char_h or count < 2:
        return [(0, w)]
    ink = (blob > 0).sum(axis=0)
    cuts = [0]
    for i in range(1, count):
        guess = round(i * w / count)
        lo, hi = max(cuts[-1] + 1, guess - w // (count * 4)), min(w - 1, guess + w // (count * 4) + 1)
        cuts.append(lo + int(np.argmin(ink[lo:hi])) if hi > lo else guess)
    cuts.append(w)
    return [(a, b - a) for a, b in zip(cuts, cuts[1:]) if b - a > 1]


def normalize(glyph):
    """Scale to a fixed height keeping the aspect ratio, centred on a fixed canvas."""
    h, w = glyph.shape
    nw = max(1, min(GLYPH_W, round(w * GLYPH_H / h)))
    resized = cv2.resize(glyph, (nw, GLYPH_H), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((GLYPH_H, GLYPH_W), np.uint8)
    x0 = (GLYPH_W - nw) // 2
    canvas[:, x0:x0 + nw] = resized
    return canvas


def unit(glyph):
    """A normalised glyph as a zero-mean vector of length 1 (all zeros when flat), so that a dot product of
    two is their normalised correlation (cv2.TM_CCOEFF_NORMED)."""
    v = glyph.astype(np.float32).ravel()
    v -= v.mean()
    return v / (np.linalg.norm(v) or 1)


def load_templates():
    """{label: array with one unit() row per example}."""
    templates = {}
    for path in glob.glob(os.path.join(TEMPLATE_DIR, "*.png")):
        label = os.path.basename(path).split("_")[0]
        label = FILE_LABELS.get(label, label)
        img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if label in GLYPH_LABELS and img is not None and img.shape == (GLYPH_H, GLYPH_W):
            templates.setdefault(label, []).append(unit(img))
    return {label: np.stack(rows) for label, rows in templates.items()}


def classify(norm, templates):
    """(best label, its score, lead over the next-best different label) for one character.
    Each label scores as its best-matching template."""
    sample = unit(norm)
    per_label = {label: float((rows @ sample).max()) for label, rows in templates.items()}
    if not per_label:
        return None, -1.0, 0.0
    ranked = sorted(per_label.items(), key=lambda kv: -kv[1])
    lead = ranked[0][1] - ranked[1][1] if len(ranked) > 1 else 1.0
    return ranked[0][0], ranked[0][1], lead


def read_text(crop_bgr, mode, templates):
    """Returns (text, lowest character score), or (None, reason)."""
    parts = segment(binarize(crop_bgr, mode))
    if not any(kind == "glyph" for kind, _, _ in parts):
        return None, "no characters"
    text, worst = "", 1.0
    for kind, img, _ in parts:
        if kind == "dot":
            text += "."
            continue
        label, score, lead = classify(normalize(img), templates)
        if label is None or score < MATCH_THRESHOLD:
            return None, f"unsure ({score:.2f})"
        if lead < MIN_MARGIN:
            return None, f"ambiguous ({label}?)"  # e.g. a blurred 3 that also looks like an 8
        text += label
        worst = min(worst, score)
    return text, worst


def parse_value(text, stat):
    if text is None:
        return None
    if stat != "gold":
        return int(text) if text.isdigit() else None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(k?)", text)
    if not m:
        return None
    return int(round(float(m.group(1)) * (1000 if m.group(2) else 1)))


# ============================================================
# Filtering
# ============================================================

class Tracker:
    """Turns noisy per-frame reads into confirmed values.

    A value is accepted once it has been read AGREE_READS times in a row. A drop, or a
    rise bigger than the stat allows in one step, needs UNUSUAL_READS in a row, so a kill
    banner or camera flash can't push a wrong number to the stream, but a new game
    (everything back to 0) still gets through after a few seconds.
    """

    def __init__(self, stat):
        self.lo, self.hi, self.step = LIMITS[stat]
        self.value = None
        self.candidate = None
        self.streak = 0

    def reset(self):
        self.value, self.candidate, self.streak = None, None, 0

    def feed(self, v):
        if v is None or not (self.lo <= v <= self.hi):
            return False
        if v == self.candidate:
            self.streak += 1
        else:
            self.candidate, self.streak = v, 1
        if v == self.value:
            return False
        normal = self.value is None or 0 < v - self.value <= self.step
        if self.streak >= (AGREE_READS if normal else UNUSUAL_READS):
            self.value = v
            return True
        return False


class ClockTracker(Tracker):
    """The game clock. A running clock never reads the same UNUSUAL_READS times, so after a gap (a kill banner
    covers it ~7 s) or in a new game a value also counts once the clock was seen going up by one second twice."""

    def __init__(self):
        super().__init__("clock")
        self.last, self.ticks = None, 0

    def reset(self):
        super().reset()
        self.last, self.ticks = None, 0

    def feed(self, v):
        if v is not None and v != self.last:
            self.ticks = self.ticks + 1 if self.last is not None and v == self.last + 1 else 0
            self.last = v
        if super().feed(v):
            return True
        if v is None or v == self.value or self.ticks < 2:
            return False
        self.value = v
        return True


# ============================================================
# WebSocket
# ============================================================

class Relay:
    """Keeps a connection to the room open in the background and reconnects if it drops.
    Incoming messages are read and discarded: the relay server sends us everything the
    controller sends, and leaving it unread would back up the server."""

    def __init__(self, url):
        import websocket  # websocket-client

        self.url = url
        self.app = None
        self.connected = False
        self.on_connect = None
        self._websocket = websocket
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            self.app = self._websocket.WebSocketApp(
                self.url,
                on_open=self._opened,
                on_close=self._closed,
                on_error=lambda _ws, e: print(f"WebSocket error: {e}"),
                on_message=lambda _ws, _msg: None,
            )
            self.app.run_forever(ping_interval=30, ping_timeout=10)
            self.connected = False
            time.sleep(3)

    def _opened(self, _ws):
        self.connected = True
        print(f"Connected to {self.url}")
        if self.on_connect:
            self.on_connect()

    def _closed(self, *_):
        if self.connected:
            print("WebSocket closed, reconnecting...")
        self.connected = False

    def send(self, payload):
        if not self.connected:
            return False
        try:
            self.app.send(json.dumps(payload))
            return True
        except Exception as e:
            print(f"Send failed: {e}")
            return False


class DryRelay:
    on_connect = None

    def send(self, payload):
        print("SEND", json.dumps(payload))
        return True


def room_url(room):
    base = (os.environ.get("WS_URL") or "ws://localhost:8080/ws").rstrip("/")  # the launcher exports "" for this Mac
    if not room:
        room = input("Room code, or paste the whole controller URL (Enter for a random one): ").strip()
    found = re.search(r"[?&]room=([^&#\s]+)", room)  # a pasted URL: keep just the code
    if found:
        room = found.group(1)
    if not room:
        room = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
        print(f"Generated room code {room}. Add ?room={room} to the controller and overlay URLs.")
    return f"{base}/{room}"


# ============================================================
# Mode: calibrate
# ============================================================

def with_banner(img, prompt):
    """img with an instruction banner added ABOVE it (never drawn over it: the stats bar
    sits at the very top of the game). Returns (canvas, banner height)."""
    # big frames (Retina captures) are shown scaled down, so scale the text up to stay readable
    k = max(1.0, img.shape[1] / 1600)
    banner_h = int(40 * k)
    banner = np.zeros((banner_h, img.shape[1], 3), np.uint8)
    cv2.putText(banner, prompt, (int(8 * k), int(27 * k)), cv2.FONT_HERSHEY_SIMPLEX,
                0.65 * k, (0, 255, 255), max(1, int(2 * k)))
    return np.vstack([banner, img]), banner_h


def fit_window(win, w, h, max_w=1600, max_h=900):
    """Size a WINDOW_NORMAL window to fit the screen, keeping the image's proportions.
    The image itself keeps its full resolution; only the view is scaled."""
    k = min(1.0, max_w / w, max_h / h)
    cv2.resizeWindow(win, int(w * k), int(h * k))


def select_box(win, img, prompt):
    """Drag a box on img; returns (x, y, w, h) in img's pixels, or None if skipped
    (Enter/Space without a box)."""
    shown, offset = with_banner(img, prompt)
    x, y, w, h = cv2.selectROI(win, shown, showCrosshair=False, fromCenter=False)
    if w <= 0 or h <= 0:
        return None
    top, bottom = max(0, y - offset), min(img.shape[0], y + h - offset)  # drop any part dragged over the banner
    return (int(x), int(top), int(w), int(bottom - top)) if bottom > top else None


def cmd_calibrate(args):
    cfg = load_config()
    window = args.window or (None if args.image else pick_window())
    source = Source(args.image, window)
    frame = source.grab()
    if frame is None:
        sys.exit(f"Could not capture the {source.describe()}.")
    if looks_blank(frame):
        sys.exit(BLANK_HELP)
    print(f"\nCapturing the {source.describe()} ({frame.shape[1]}x{frame.shape[0]}).")
    print("Make sure a match is on screen with the top bar visible.\n")

    win = "Calibrate"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    fit_window(win, frame.shape[1], frame.shape[0] + with_banner(frame, "")[1])

    print("Step 1: drag a box around the whole top stats bar, then press Enter.")
    area = select_box(win, frame, "Drag around the whole top stats bar, then Enter")
    if not area:
        sys.exit("Cancelled.")
    ax, ay, aw, ah = area
    zoom = max(1, min(6, 1500 // aw))
    zoomed = cv2.resize(crop(frame, area), None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST)
    fit_window(win, zoomed.shape[1], zoomed.shape[0] + with_banner(zoomed, "")[1])

    print("Step 2: for each number, drag a box around the digits only (not the icon), then Enter.")
    print("        Leave room for the number to grow (e.g. gold going from 9.9k to 99.9k).")
    print("        Leave a small gap above and below the digits: shapes touching the top or bottom edge are ignored.")
    print("        If your HUD has no counter for a stat, press Enter without dragging to skip it.")
    print("        Press Enter without dragging to keep a previous box.\n")
    old = scaled_regions(cfg, frame) if cfg.get("regions") else {}
    regions = {}
    for name in REGION_NAMES:
        canvas = zoomed.copy()
        for other, r in {**old, **regions}.items():
            x, y, w, h = r["box"]
            p1 = ((x - ax) * zoom, (y - ay) * zoom)
            p2 = ((x - ax + w) * zoom, (y - ay + h) * zoom)
            color = (0, 255, 0) if other in regions else (128, 128, 128)
            cv2.rectangle(canvas, p1, p2, color, 1)
        box = select_box(win, canvas, f"{name}: drag around the digits, Enter (Enter alone keeps the old box)")
        if box:
            bx, by, bw, bh = box
            box = (ax + bx // zoom, ay + by // zoom, max(1, bw // zoom), max(1, bh // zoom))
        elif name in old:
            box = old[name]["box"]
        else:
            print(f"  {name}: skipped")
            continue
        regions[name] = {"box": list(box), "channel": best_channel(crop(frame, box))}
        print(f"  {name}: {box}  (channel: {regions[name]['channel']})")
    cv2.destroyWindow(win)

    cfg.update({
        "window": window,
        "frame_size": [frame.shape[1], frame.shape[0]],
        "regions": regions,
    })
    save_config(cfg)
    show_preview(frame, regions)
    print("\nNext: python ingame_stats_bot.py templates" + (f" --image {args.image}" if args.image else ""))


def show_preview(frame, regions):
    """What the reader sees for each box: white characters on black."""
    rows = []
    for name, r in regions.items():
        bw = binarize(crop(frame, r["box"]), r["channel"])
        bw = cv2.resize(bw, (min(bw.shape[1], 360), bw.shape[0] * min(bw.shape[1], 360) // bw.shape[1] or 1))
        row = np.zeros((max(bw.shape[0], 30), 520), np.uint8)
        cv2.putText(row, name, (4, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, 255, 1)
        row[:bw.shape[0], 150:150 + bw.shape[1]] = bw
        rows.append(row)
    if not rows:
        return
    win = "Preview: each number should be clean white characters (any key to close)"
    cv2.imshow(win, np.vstack(rows))
    cv2.waitKey(0)
    cv2.destroyWindow(win)


# ============================================================
# Mode: calibrate-players
# ============================================================

def zoom_area(win, frame, prompt):
    """Drag around a part of the frame; returns (area, zoom, zoomed image) to box things in."""
    fit_window(win, frame.shape[1], frame.shape[0] + with_banner(frame, "")[1])
    area = select_box(win, frame, prompt)
    if not area:
        sys.exit("Cancelled.")
    zoom = max(1, min(6, 1500 // area[2]))
    zoomed = cv2.resize(crop(frame, area), None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST)
    fit_window(win, zoomed.shape[1], zoomed.shape[0] + with_banner(zoomed, "")[1])
    return area, zoom, zoomed


def box_in_area(win, area, zoom, zoomed, prompt, drawn):
    """Drag one box inside a zoomed area; returns it in frame pixels. `drawn` boxes are shown."""
    ax, ay = area[:2]
    canvas = zoomed.copy()
    for x, y, w, h in drawn:
        cv2.rectangle(canvas, ((x - ax) * zoom, (y - ay) * zoom), ((x - ax + w) * zoom, (y - ay + h) * zoom), (0, 255, 0), 1)
    box = select_box(win, canvas, prompt + ", then Enter")
    if not box:
        sys.exit("Cancelled.")
    bx, by, bw, bh = box
    return [ax + bx // zoom, ay + by // zoom, max(1, bw // zoom), max(1, bh // zoom)]


def cmd_calibrate_players(args):
    from player_stats import ITEM_SLOTS, SIDES as P_SIDES, grid_rows

    cfg = load_config()
    window = args.window or cfg.get("window") or (None if args.image else pick_window())
    source = Source(args.image, window)
    frame = source.grab()
    if frame is None:
        sys.exit(f"Could not capture the {source.describe()}.")
    if looks_blank(frame):
        sys.exit(BLANK_HELP)
    print(f"\nCapturing the {source.describe()} ({frame.shape[1]}x{frame.shape[0]}).")
    print("Open the bottom panel (gold/items) and both KDA lists, mid-game, before you start.")
    print("Each step: first drag around a part of the screen to zoom in, then box each thing and press Enter.")
    print("Only row 1 and row 5 are boxed; rows 2-4 are spaced evenly between them.\n")

    win = "Calibrate players"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    boxes = {}

    area = zoom_area(win, frame, "Drag around the top bar (with the game clock), then Enter")
    boxes["clock"] = box_in_area(win, *area, "clock: drag around the clock digits", [])

    for side in P_SIDES:
        area = zoom_area(win, frame, f"Drag around the {side.upper()} half of the bottom panel, then Enter")
        first = {}
        for part in ["portrait", "gold"] + [f"item-{i}" for i in range(1, ITEM_SLOTS + 1)]:
            first[part] = box_in_area(win, *area, f"{side} row 1 {part}", list(first.values()))
        last = box_in_area(win, *area, f"{side} row 5 (last row) portrait", list(first.values()))
        for r, row in enumerate(grid_rows(first, last, "portrait"), 1):
            boxes.update({f"{side}-{r}-{part}": b for part, b in row.items()})

    for side in P_SIDES:
        area = zoom_area(win, frame, f"Drag around the {side.upper()} KDA list, then Enter")
        b1 = box_in_area(win, *area, f"{side} row 1 KDA (k/d/a)", [])
        n1 = box_in_area(win, *area, f"{side} row 1 player name (the whole line, room for long names)", [b1])
        f1 = box_in_area(win, *area, f"{side} row 1 hero portrait (the round icon)", [b1, n1])
        b5 = box_in_area(win, *area, f"{side} row 5 (last row) KDA", [b1, n1, f1])
        for r, row in enumerate(grid_rows({"kda": b1, "name": n1, "face": f1}, b5, "kda"), 1):
            boxes.update({f"{side}-{r}-{part}": b for part, b in row.items()})
    cv2.destroyWindow(win)

    # Keep one frame_size for both region sets: store these boxes in the top bar's calibration pixels.
    fw, fh = cfg.setdefault("frame_size", [frame.shape[1], frame.shape[0]])
    sx, sy = fw / frame.shape[1], fh / frame.shape[0]
    regions = {}
    for name, (x, y, w, h) in boxes.items():
        entry = {"box": [round(x * sx), round(y * sy), max(1, round(w * sx)), max(1, round(h * sy))]}
        if not ("portrait" in name or "-item-" in name or name.endswith(("-name", "-face"))):
            entry["channel"] = best_channel(crop(frame, (x, y, w, h)))
        regions[name] = entry
    cfg.setdefault("window", window)
    cfg["player_regions"] = regions
    save_config(cfg)
    print(f"Saved {len(regions)} player boxes.")

    shown = scale_player_regions(cfg, frame)
    show_preview(frame, {n: r for n, r in shown.items() if "channel" in r})
    view = frame.copy()
    for name, r in shown.items():
        x, y, w, h = r["box"]
        cv2.rectangle(view, (x, y), (x + w, y + h), (0, 255, 0) if "channel" in r else (255, 200, 0), 1)
    win = "All player boxes (any key to close)"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    fit_window(win, view.shape[1], view.shape[0])
    cv2.imshow(win, view)
    cv2.waitKey(0)
    cv2.destroyWindow(win)


def cmd_calibrate_postgame(args):
    from icon_match import HALVES
    from player_stats import ITEM_SLOTS, grid_rows

    cfg = load_config()
    window = args.window or cfg.get("window") or (None if args.image else pick_window())
    source = Source(args.image, window)
    frame = source.grab()
    if frame is None:
        sys.exit(f"Could not capture the {source.describe()}.")
    if looks_blank(frame):
        sys.exit(BLANK_HELP)
    print(f"\nCapturing the {source.describe()} ({frame.shape[1]}x{frame.shape[0]}).")
    print("Have the post-match table (after VICTORY / DEFEAT, all 10 players) on screen before you start.")
    print("Each step: first drag around one half of the table to zoom in, then box each thing and press Enter.")
    print("Box each round hero portrait and item slot tightly. Only row 1 and row 5 are boxed.")
    print("Name: the name text only (not the gender icon). KDA: all three numbers in one box, evenly")
    print("around them (it is read as three equal parts). Gold: the gold number. Last: the Duration line.\n")

    win = "Calibrate post-match"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    boxes = {}
    for half in HALVES:
        area = zoom_area(win, frame, f"Drag around the {half.upper()} half of the post-match table, then Enter")
        first = {}
        for part in ["portrait", "name", "kda", "gold"] + [f"item-{i}" for i in range(1, ITEM_SLOTS + 1)]:
            first[part] = box_in_area(win, *area, f"{half} row 1 {part}", list(first.values()))
        last = box_in_area(win, *area, f"{half} row 5 (last row) portrait", list(first.values()))
        for r, row in enumerate(grid_rows(first, last, "portrait"), 1):
            boxes.update({f"{half}-{r}-{part}": b for part, b in row.items()})
    area = zoom_area(win, frame, "Drag around the 'Duration 12:34' line (top right), then Enter")
    boxes["duration"] = box_in_area(win, *area, "duration: the whole 'Duration 12:34' text", [])
    cv2.destroyWindow(win)

    # one frame_size for every region set: store these boxes in the top bar's calibration pixels
    fw, fh = cfg.setdefault("frame_size", [frame.shape[1], frame.shape[0]])
    sx, sy = fw / frame.shape[1], fh / frame.shape[0]
    cfg.setdefault("window", window)
    cfg["postgame_regions"] = {name: {"box": [round(x * sx), round(y * sy), max(1, round(w * sx)), max(1, round(h * sy))]}
                               for name, (x, y, w, h) in boxes.items()}
    save_config(cfg)
    print(f"Saved {len(boxes)} post-match boxes.")

    view = frame.copy()
    for x, y, w, h in boxes.values():
        cv2.rectangle(view, (x, y), (x + w, y + h), (255, 200, 0), 1)
    win = "All post-match boxes (any key to close)"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    fit_window(win, view.shape[1], view.shape[0])
    cv2.imshow(win, view)
    cv2.waitKey(0)
    cv2.destroyWindow(win)


def cmd_calibrate_draft(args):
    from player_stats import grid_rows

    cfg = load_config()
    window = args.window or cfg.get("window") or (None if args.image else pick_window())
    source = Source(args.image, window)
    frame = source.grab()
    if frame is None:
        sys.exit(f"Could not capture the {source.describe()}.")
    if looks_blank(frame):
        sys.exit(BLANK_HELP)
    print(f"\nCapturing the {source.describe()} ({frame.shape[1]}x{frame.shape[0]}).")
    print("Have the draft screen on screen, best with a single ban or pick banner in the middle ('Hirara / Ceau Fortis').")
    print("Each step: first drag around a part of the screen to zoom in, then box it and press Enter.")
    print("Banner: box the hero-name line (the upper one), WIDE: from about 1/4 to 3/4 of the screen,")
    print("since the name drifts sideways. The two-pick banners' boxes are worked out from it.")
    print("Countdown: where the white 00:23 timer shows, under the '... Team Pick' title.\n")

    win = "Calibrate draft"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    boxes = {}
    area = zoom_area(win, frame, "Drag around the middle of the screen (the banner), then Enter")
    boxes["name-center"] = box_in_area(win, *area, "banner: the hero-name line, wide (1/4 to 3/4 of the screen)", [])
    area = zoom_area(win, frame, "Drag around the countdown at the top middle (00:23), then Enter")
    boxes["countdown"] = box_in_area(win, *area, "countdown: the white digits, with room on both sides", [])
    cv2.destroyWindow(win)

    # one frame_size for every region set: store these boxes in the top bar's calibration pixels
    fw, fh = cfg.setdefault("frame_size", [frame.shape[1], frame.shape[0]])
    sx, sy = fw / frame.shape[1], fh / frame.shape[0]
    cfg.setdefault("window", window)
    cfg["draft_regions"] = {name: {"box": [round(x * sx), round(y * sy), max(1, round(w * sx)), max(1, round(h * sy))]}
                            for name, (x, y, w, h) in boxes.items()}
    save_config(cfg)
    print(f"Saved {len(boxes)} draft boxes.")

    view = frame.copy()
    for x, y, w, h in boxes.values():
        cv2.rectangle(view, (x, y), (x + w, y + h), (255, 200, 0), 1)
    win = "All draft boxes (any key to close)"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    fit_window(win, view.shape[1], view.shape[0])
    cv2.imshow(win, view)
    cv2.waitKey(0)
    cv2.destroyWindow(win)


def draft_reader_for(cfg, templates, ocr=None):
    """DraftReader for cmd_run (or None without draft_regions' banner box or the hero icons, whose names it
    can send). `ocr` (player_stats.NameOCR) is shared with the player reader if there is one."""
    import draft_reader as dr
    from player_stats import NameOCR

    heroes_dir = os.path.join(SCRIPT_DIR, "..", "frontend", "Assets", "icons", "heroes")
    regions = cfg.get("draft_regions") or {}
    if "name-center" not in regions or not os.path.isdir(heroes_dir):
        return None
    regions = {**cfg, "regions": regions}
    return dr.DraftReader(lambda frame: {n: r["box"] for n, r in scaled_regions(regions, frame).items()},
                          dr.hero_slugs(heroes_dir), ocr or NameOCR(),
                          lambda c: dr.parse_countdown(read_text(c, "min", templates)[0]))


def postgame_reader(cfg, ocr=None):
    """PostgameReader for cmd_run, with matchers built once (or None without postgame_regions/icons).
    `ocr` (player_stats.NameOCR) reads the optional name/KDA/gold/duration boxes."""
    import icon_match as im

    icons = os.path.join(SCRIPT_DIR, "..", "frontend", "Assets", "icons")
    if not cfg.get("postgame_regions") or not os.path.isdir(os.path.join(icons, "heroes")):
        return None
    heroes = im.IconMatcher(im.load_icons(os.path.join(icons, "heroes")), middle=im.PORTRAIT_MIDDLE, zooms=im.PORTRAIT_ZOOMS)
    items = im.IconMatcher(im.load_icons(os.path.join(icons, "items")))

    def regions(frame):
        return {n: r["box"] for n, r in scaled_regions({**cfg, "regions": cfg["postgame_regions"]}, frame).items()}

    def check(frame):
        reg = regions(frame)
        found = sum(1 for h in im.HALVES for r in range(1, 6) if heroes.match(crop(frame, reg[f"{h}-{r}-portrait"]))[0])
        return found >= im.SCREEN_MIN_HEROES

    reader = im.PostgameReader(check, lambda frame: im.read_frame(frame, regions(frame), heroes, items, ocr))
    reader.heroes, reader.regions = heroes, regions
    return reader


def attach_postgame(recorder, reader, result):
    """Pair the post-match read with the recorded game's rows and add it to the game (game_recorder)."""
    from icon_match import assign_rows, crop_from_data_url

    if recorder.game is not None:  # not ended yet: pair with the live crops, attached at the end
        urls = {k[:-len("-portrait")]: v for k, v in recorder.last_crops.items() if k.endswith("-portrait")}
    else:
        urls = recorder.last_final_portraits()
    by_row = assign_rows(result, {k: crop_from_data_url(u) for k, u in urls.items()}, reader.heroes)
    outcome = recorder.attach_postgame(by_row, result.get("duration")) if by_row else "not paired"
    heroes = sum(1 for v in by_row.values() if v.get("hero"))
    items = sum(1 for v in by_row.values() for i in v.get("itemNames", []) if i not in (None, "?"))
    names = sum(1 for v in by_row.values() if v.get("name"))
    kdas = sum(1 for v in by_row.values() if all(v.get(s) is not None for s in "kda"))
    golds = sum(1 for v in by_row.values() if v.get("gold") is not None)
    print(f"{time.strftime('%H:%M:%S')}  Post-match screen read: {heroes} heroes, {items} items, {names} names, "
          f"{kdas} K/D/A, {golds} gold, duration {result.get('duration')} ({outcome})")


# ============================================================
# Mode: templates
# ============================================================

def cmd_templates(args):
    cfg = load_config()
    if not cfg.get("regions"):
        sys.exit("Run calibrate first.")
    os.makedirs(TEMPLATE_DIR, exist_ok=True)
    source = Source(args.image, args.window or cfg.get("window"))
    win = "Label characters"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)

    print("\nFor each highlighted character press the key it shows: 0-9, k, / or : (; also means :).")
    print("Space skips it, Q stops. Characters that already match a saved template are skipped.")
    print("Run this on a few different moments of a match until every character 0-9 and k is covered.\n")

    while True:
        frame = source.grab()
        if frame is None:
            print("Capture failed, retrying...")
            time.sleep(1)
            continue
        if looks_blank(frame):
            sys.exit(BLANK_HELP)
        templates = load_templates()
        quit_now = False
        for name, r in scaled_regions(cfg, frame).items():
            c = crop(frame, r["box"])
            bw = binarize(c, r["channel"])
            for kind, glyph, (gx, gy, gw_, gh) in segment(bw):
                if kind != "glyph":
                    continue
                norm = normalize(glyph)
                label, score, _ = classify(norm, templates)
                if label is not None and score >= DUPLICATE_SCORE and not args.all:
                    continue
                view = cv2.resize(c, (c.shape[1] * SCALE, c.shape[0] * SCALE), interpolation=cv2.INTER_NEAREST)
                cv2.rectangle(view, (gx, gy), (gx + gw_, gy + gh), (0, 255, 255), 1)
                big = cv2.cvtColor(cv2.resize(norm, (GLYPH_W * 4, GLYPH_H * 4), interpolation=cv2.INTER_NEAREST), cv2.COLOR_GRAY2BGR)
                h = max(view.shape[0], big.shape[0]) + 30
                panel = np.zeros((h, view.shape[1] + big.shape[1] + 20, 3), np.uint8)
                panel[30:30 + view.shape[0], :view.shape[1]] = view[: h - 30]
                panel[30:30 + big.shape[0], view.shape[1] + 20:] = big[: h - 30]
                guess = f"  guess {label} {score:.2f}" if label else ""
                cv2.putText(panel, f"{name}: which character?{guess}", (4, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 1)
                cv2.imshow(win, panel)
                key = cv2.waitKey(0) & 0xFF
                ch = chr(key).lower() if key < 128 else ""
                ch = ":" if ch == ";" else ch
                if ch == "q" or key == 27:
                    quit_now = True
                    break
                if ch in GLYPH_LABELS:
                    path = os.path.join(TEMPLATE_DIR, f"{LABEL_FILES.get(ch, ch)}_{int(time.time() * 1000)}.png")
                    cv2.imwrite(path, norm)
                    templates = load_templates()
                    print(f"  saved {ch}")
            if quit_now:
                break

        have = load_templates()
        missing = [l for l in GLYPH_LABELS if l not in have]
        print("Templates: " + ", ".join(f"{l}x{len(have[l])}" for l in GLYPH_LABELS if l in have))
        if missing:
            print(f"Still missing: {' '.join(missing)} (k only matters if gold shows as e.g. 12.3k; / and : only for player stats)")
        if quit_now or args.image:
            break
        if input("Enter to grab another frame, q to finish: ").strip().lower() == "q":
            break
    cv2.destroyAllWindows()


# ============================================================
# Mode: run
# ============================================================

def snapshot(trackers):
    stats = {side: {} for side in SIDES}
    for name, t in trackers.items():
        if t.value is not None:
            side, stat = name.split("-")
            stats[side][stat] = t.value
    return {"type": "ingame-stats", "stats": stats}


def draw_debug(frame, regions, reads, trackers, icons=()):
    boxes = [r["box"] for r in regions.values()] + list(icons)
    xs = [x for x, _, w, _ in boxes] + [x + w for x, _, w, _ in boxes]
    ys = [y for _, y, _, _ in boxes] + [y + h for _, y, _, h in boxes]
    pad = 40
    x0, y0 = max(0, min(xs) - pad), max(0, min(ys) - pad)
    x1, y1 = min(frame.shape[1], max(xs) + pad), min(frame.shape[0], max(ys) + pad * 2)
    zoom = max(1, min(3, 1600 // max(1, x1 - x0)))
    view = cv2.resize(frame[y0:y1, x0:x1], None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST)
    for name, r in regions.items():
        x, y, w, h = r["box"]
        p1 = ((x - x0) * zoom, (y - y0) * zoom)
        p2 = ((x - x0 + w) * zoom, (y - y0 + h) * zoom)
        text, info = reads.get(name, (None, ""))
        ok = text is not None
        cv2.rectangle(view, p1, p2, (0, 255, 0) if ok else (0, 0, 255), 1)
        value = trackers[name].value if name in trackers else None
        label = f"{text if ok else '?'} -> {value}" if ok else f"{info} -> {value}"
        cv2.putText(view, label, (p1[0], p2[1] + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
    for x, y, w, h in icons:
        cv2.rectangle(view, ((x - x0) * zoom, (y - y0) * zoom), ((x - x0 + w) * zoom, (y - y0 + h) * zoom), (255, 200, 0), 1)
    cv2.putText(view, "Q quit | R reset all values (new game)", (6, view.shape[0] - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    return view


class PlayerReader:
    """Reads player_regions (clock, every player's gold, KDA, portrait and items) for cmd_run
    and sends `ingame-players`: on change, and in full every HEARTBEAT_SECONDS."""

    def __init__(self, cfg, args):
        from player_stats import CropTracker, NameOCR, NameTracker, PairTracker, SIDES as P_SIDES, name_data_url

        self.cfg = cfg
        self.trackers, self.crops = {}, {}
        for name in cfg["player_regions"]:
            if name == "clock":
                self.trackers["clock"] = ClockTracker()
            elif name.endswith("-gold"):
                self.trackers[name] = Tracker("pgold")
            elif name.endswith("-kda"):
                for stat in "kda":
                    self.trackers[f"{name[:-4]}-{stat}"] = Tracker(stat)
            elif name.endswith("-name"):
                self.crops[name] = CropTracker(encode=name_data_url)
            elif not name.endswith("-face"):
                self.crops[name] = CropTracker()
        self.faces = sorted(n for n in cfg["player_regions"] if n.endswith("-face"))
        self.pairs = {side: PairTracker() for side in P_SIDES}
        # names as text, by side-list row ("blue-1"); read only until confirmed
        self.names = {n[:-5]: NameTracker() for n in cfg["player_regions"] if n.endswith("-name")}
        self.ocr = NameOCR()
        self._sent = {}  # message crop name -> tracker, for the last message
        # crops ~1/s; a still image never changes, so check them every frame there
        self.crop_every = 1 if args.image else max(1, round(args.fps))
        self.frame_no = 0
        self.clock_read = None  # this frame's clock read, None if unreadable (for the recorder)
        self.changed = False
        self.last_full = 0.0
        self.resend = threading.Event()
        self.regions = {}
        self.number_regions = {}

    def reset(self):
        from player_stats import CropTracker

        from player_stats import NameTracker, PairTracker, name_data_url

        self.names = {k: NameTracker() for k in self.names}
        for t in self.trackers.values():
            t.reset()
        self.crops = {n: CropTracker(encode=name_data_url) if n.endswith("-name") else CropTracker() for n in self.crops}
        self.pairs = {side: PairTracker() for side in self.pairs}

    def read_clock(self, frame, templates, reads):
        """First for every frame, in every stage: this frame's boxes and game clock (s or None)."""
        from player_stats import parse_clock

        self.regions = scale_player_regions(self.cfg, frame)
        self.number_regions = {n: r for n, r in self.regions.items() if n not in self.crops and not n.endswith("-face")}
        self.clock_read = None
        if "clock" in self.regions:
            r = self.regions["clock"]
            text, info = read_text(crop(frame, r["box"]), r["channel"], templates)
            reads["clock"] = (text, info if text is None else "")
            self.clock_read = parse_clock(text)
        return self.clock_read

    def read(self, frame, templates, top_trackers, reads):
        """Everything else, while the game is on screen (after read_clock)."""
        from player_stats import SIDES as P_SIDES, gold_consistent, parse_kda

        def text_of(name):
            r = self.regions[name]
            text, info = read_text(crop(frame, r["box"]), r["channel"], templates)
            reads[name] = (text, info if text is None else "")
            return text

        def feed(name, value):
            if self.trackers[name].feed(value):
                self.changed = True

        if "clock" in self.regions:
            feed("clock", self.clock_read)
        for side in P_SIDES:
            golds = {}
            for name in self.regions:
                if name.startswith(side + "-") and name.endswith("-gold"):
                    golds[name] = parse_value(text_of(name), "gold")  # from 10,000 on the game shows "10.6k"
            team = top_trackers.get(f"{side}-gold")
            if gold_consistent(list(golds.values()), team.value if team else None):
                for name, value in golds.items():
                    feed(name, value)
            for name in self.regions:
                if name.startswith(side + "-") and name.endswith("-kda"):
                    kda = parse_kda(text_of(name))
                    for stat, value in zip("kda", kda or (None, None, None)):
                        feed(f"{name[:-4]}-{stat}", value)
        if self.frame_no % self.crop_every == 0:
            for name, t in self.crops.items():
                was_known = t.known
                if t.feed(crop(frame, self.regions[name]["box"])):
                    self.changed = True
                    if was_known and name.endswith("-name"):  # the name changed (not first seen): read it again
                        from player_stats import NameTracker
                        self.names[name[:-5]] = NameTracker()
            self.read_names(frame)
            self.pair(frame)
        self.frame_no += 1

    def pair(self, frame):
        """Pair each side's list rows (name, KDA) with its panel rows (gold, items) by hero icon."""
        from player_stats import match_faces

        for side, tracker in self.pairs.items():
            faces = [n for n in self.faces if n.startswith(side + "-")]
            portraits = [f"{side}-{r}-portrait" for r in range(1, 6)]
            if len(faces) != 5 or not all(p in self.regions for p in portraits):
                continue
            pairing = match_faces([crop(frame, self.regions[n]["box"]) for n in faces],
                                  [crop(frame, self.regions[p]["box"]) for p in portraits])
            if tracker.feed(pairing):
                print(f"{side} pairing (list row -> panel row): {tracker.value}")
                for name, t in self.crops.items():  # names now belong to other rows: send them again
                    if name.startswith(side + "-") and name.endswith("-name"):
                        t.dirty = t.known
                self.changed = True

    def read_names(self, frame):
        """Read each side-list name as text until it is confirmed (~3 ms a read)."""
        from player_stats import name_picture

        for key, tracker in self.names.items():
            if tracker.value is not None or self.ocr.available is False:
                continue
            pic = name_picture(crop(frame, self.regions[f"{key}-name"]["box"]))
            if pic is not None and tracker.feed(*self.ocr.read(pic)):
                print(f"{key} name: {tracker.value}")
                self.changed = True

    def pairings(self):
        return {side: t.value for side, t in self.pairs.items()}

    def values(self):
        """Confirmed values by bottom-panel row (k/d/a moved there by the pairing)."""
        from player_stats import apply_pairing, player_values

        values = player_values(self.trackers)
        for key, tracker in self.names.items():
            if tracker.value is not None:
                values.setdefault(key, {})["name"] = tracker.value
        return apply_pairing(values, self.pairings())

    def debug_values(self):
        """Tracker-like values for draw_debug, keyed by region name (a KDA box shows k/d/a)."""
        out = {"clock": self.trackers["clock"]} if "clock" in self.trackers else {}
        for name in self.number_regions:
            if name.endswith("-gold"):
                out[name] = self.trackers[name]
            elif name.endswith("-kda"):
                k, d, a = (self.trackers[f"{name[:-4]}-{s}"].value for s in "kda")
                out[name] = type("Shown", (), {"value": f"{k}/{d}/{a}"})()
        return out

    def message(self, full):
        from player_stats import pair_crops, players_message

        clock = self.trackers["clock"].value if "clock" in self.trackers else None
        self._sent = pair_crops(self.crops, self.pairings())
        return players_message(clock, self.values(), self._sent, full)

    def send(self, relay, now):
        full = self.resend.is_set() or now - self.last_full >= HEARTBEAT_SECONDS
        if not (full or self.changed):
            return
        msg = self.message(full)
        if not (msg["players"] or msg["crops"] or msg["clock"] is not None):
            return
        if relay.send(msg):
            self.changed = False
            if full:
                self.last_full = now
                self.resend.clear()
        elif not full:
            # not delivered: those crops must go out again with the next message
            for name in msg["crops"]:
                self._sent[name].dirty = True


def cmd_run(args):
    cfg = load_config()
    if not cfg.get("regions") and not cfg.get("draft_regions"):
        sys.exit("Run calibrate or calibrate-draft first.")
    templates = load_templates()
    missing = [l for l in "0123456789" if l not in templates]
    if missing:
        sys.exit(f"No templates for: {' '.join(missing)}. Run the templates mode first.")

    source = Source(args.image, args.window or cfg.get("window"))
    relay = DryRelay() if args.dry_run else Relay(room_url(args.room))
    trackers = {name: Tracker(name.split("-")[1]) for name in cfg.get("regions", {})}
    last_sent = 0.0
    resend = threading.Event()
    players = PlayerReader(cfg, args) if cfg.get("player_regions") else None
    recorder = None
    if players:
        from game_recorder import GameRecorder

        uploader, tournament_fn = None, lambda: None
        if not args.dry_run:
            from supabase_client import Uploader, active_tournament_id

            os.makedirs(args.log_dir, exist_ok=True)
            # a finished game (or its post-match icons) is in Supabase: postgame.html reloads it
            uploader = Uploader(args.log_dir, on_sent=lambda row: relay.send({"type": "tournament-stats-changed"}))
            active = {"id": None}

            def poll_tournament():  # off the read loop: Supabase can take seconds, or be down
                while True:
                    active["id"] = active_tournament_id() or active["id"]
                    time.sleep(30)
            threading.Thread(target=poll_tournament, daemon=True).start()
            tournament_fn = lambda: active["id"]
            sent = uploader.flush_pending()  # games recorded while offline last time
            if sent:
                print(f"Uploaded {sent} game(s) recorded earlier.")
        recorder = GameRecorder(args.log_dir, uploader, tournament_fn)
        print(f"Recording games to {args.log_dir}" + ("" if uploader else " (not uploading: --dry-run)"))
    postgame = postgame_reader(cfg, players.ocr) if recorder else None
    if postgame:
        print("Reading the post-match screen after each game.")
    draft = draft_reader_for(cfg, templates, players.ocr if players else None)
    if draft:
        print("Reading the draft screen.")
    elif cfg.get("draft_regions"):
        print("Not reading the draft: run calibrate-draft again (the banner box is new).")

    def on_connect():  # an overlay may have reloaded while we were offline
        resend.set()
        if players:
            players.resend.set()
        if draft:
            for m in draft.messages():
                relay.send(m)
    relay.on_connect = on_connect

    # one stage's readers at a time; needs the game clock, and a saved image never changes: everything runs
    staged = bool(players) and "clock" in cfg["player_regions"] and not args.image
    stage = MatchStage()  # stays at None (not known) unless staged

    print(f"\nReading the {source.describe()} at {args.fps} fps. Ctrl+C to stop.")
    interval = 1.0 / args.fps
    warned_size = False
    frames_read = 0
    try:
        while True:
            started = time.time()
            frame = source.grab()
            if frame is None:
                print("Capture failed (window closed or minimised?), retrying...")
                time.sleep(1)
                continue
            if frames_read == 0 and looks_blank(frame):
                sys.exit(BLANK_HELP)
            if not warned_size and list(frame.shape[1::-1]) != cfg.get("frame_size"):
                print(f"Window is {frame.shape[1]}x{frame.shape[0]} but was calibrated at "
                      f"{cfg['frame_size'][0]}x{cfg['frame_size'][1]}; boxes are being scaled. Recalibrate if reads fail.")
                warned_size = True

            regions = scaled_regions(cfg, frame)
            reads, changed, numbers, was = {}, False, False, stage.now
            clock_read = players.read_clock(frame, templates, reads) if players else None
            if stage.now in (None, IN_GAME):
                for name, r in regions.items():
                    text, info = read_text(crop(frame, r["box"]), r["channel"], templates)
                    reads[name] = (text, info if text is None else "")
                    value = parse_value(text, name.split("-")[1])
                    numbers = numbers or value is not None
                    if trackers[name].feed(value):
                        changed = True
                        print(f"{time.strftime('%H:%M:%S')}  {name} = {trackers[name].value}")
            if staged:
                stage.game(clock_read, numbers, time.time())
                last = players.trackers["clock"].value
                if stage.now == IN_GAME and was != IN_GAME and last is not None and clock_read < last:
                    for t in trackers.values():  # a new game: a running clock never reads the same often enough
                        t.reset()                # for its Tracker to accept the drop
                    players.reset()

            if players:
                live = not staged or (stage.now in (None, IN_GAME) and (numbers or clock_read is not None))
                if live:
                    players.read(frame, templates, trackers, reads)
                clock = players.trackers["clock"].value if live and clock_read is not None else None
                crops = {n: t.value for n, t in players.crops.items() if t.known}
                event = recorder.update(clock, snapshot(trackers)["stats"], players.values(), crops, time.time())
                if event == "started":
                    print(f"{time.strftime('%H:%M:%S')}  Game started" + (" (mid-game: partial)" if recorder.game["partial"] else ""))
                elif event == "ended":
                    m, sec = divmod(recorder.last_clock or 0, 60)
                    print(f"{time.strftime('%H:%M:%S')}  Game ended ({m:02d}:{sec:02d})")
                if postgame and (clock is not None or stage.now in (None, POST_GAME)):
                    result = postgame.feed(frame, clock, time.time())
                    if result is not None:
                        attach_postgame(recorder, postgame, result)

            drafting = False
            if draft and clock_read is None and stage.now != IN_GAME:  # no in-game clock: maybe the draft
                for m in draft.feed(frame, time.time()):
                    relay.send(m)
                    print(f"{time.strftime('%H:%M:%S')}  draft: " + (f"{m['slot']} = {m['hero']}" if 'slot' in m else f"phase {m['phase']}"))
                drafting = draft.tracker.counting(time.time()) and not draft.tracker.done()
                if staged:
                    stage.draft(draft.tracker.ticked, draft.tracker.done())
            if stage.now != was:
                print(f"{time.strftime('%H:%M:%S')}  Stage: {stage.now}")

            now = time.time()
            if players:
                players.send(relay, now)
            if changed or resend.is_set() or now - last_sent >= HEARTBEAT_SECONDS:
                msg = snapshot(trackers)
                if (msg["stats"]["blue"] or msg["stats"]["red"]) and relay.send(msg):
                    last_sent = now
                    resend.clear()

            if args.debug:
                shown_regions, shown_trackers, icons = {}, trackers, []  # the current stage's boxes
                if players:
                    shown_trackers = {**trackers, **players.debug_values()}
                if stage.now in (None, IN_GAME):
                    shown_regions = regions
                    if players:
                        shown_regions = {**regions, **players.number_regions}
                        icons += [r["box"] for n, r in players.regions.items() if n in players.crops]
                else:
                    shown_regions = {"clock": players.number_regions["clock"]}
                if postgame and clock_read is None and stage.now in (None, POST_GAME):
                    icons += list(postgame.regions(frame).values())
                if draft and stage.now in (None, DRAFT):
                    icons += list(draft.boxes(frame).values()) + list(draft.name_boxes(frame).values())[1:]
                cv2.imshow("In-game stats reader", draw_debug(frame, shown_regions, reads, shown_trackers, icons))
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                if key == ord("r"):
                    for t in trackers.values():
                        t.reset()
                    if players:
                        players.reset()
                    print("All values reset.")
            if args.image and not args.debug:
                # a still image never changes: read it enough times to confirm, print, stop
                frames_read += 1
                if frames_read >= AGREE_READS:
                    for name, (text, info) in reads.items():
                        print(f"  {name:13} {text if text is not None else '-- ' + info}")
                    print(json.dumps(snapshot(trackers), indent=2))
                    if players:
                        print(json.dumps(players.message(full=True), indent=2))
                    if draft:
                        print(json.dumps(draft.messages(), indent=2))
                    break
            time.sleep(max(0.0, (1.0 / args.draft_fps if drafting else interval) - (time.time() - started)))
    except KeyboardInterrupt:
        pass
    if recorder:
        recorder.flush(time.time())  # the local file is current, and a restart resumes this game
        if recorder.path:
            print(f"Game log: {recorder.path}")
        if recorder.uploader:
            recorder.uploader.close()
    cv2.destroyAllWindows()


# ============================================================

def main():
    parser = argparse.ArgumentParser(description="Read MLBB spectator stats and send them to gameDisplay.html")
    sub = parser.add_subparsers(dest="mode", required=True)

    def common(p):
        p.add_argument("--image", help="use a saved screenshot instead of a live window")
        p.add_argument("--window", help="spectator window title (default: the one saved by calibrate)")

    common(sub.add_parser("calibrate", help="mark the 8 number boxes"))
    common(sub.add_parser("calibrate-players", help="mark the clock and every player's gold, KDA, portrait and items"))
    common(sub.add_parser("calibrate-postgame", help="mark every hero portrait and item slot on the post-match table"))
    common(sub.add_parser("calibrate-draft", help="mark the draft screen's banner name line and countdown"))
    p = sub.add_parser("templates", help="label example characters")
    common(p)
    p.add_argument("--all", action="store_true", help="also ask about characters that already match")
    p = sub.add_parser("run", help="read and send stats")
    common(p)
    p.add_argument("--room", help="room code from the controller URL")
    p.add_argument("--fps", type=float, default=DEFAULT_FPS, help=f"reads per second (default {DEFAULT_FPS})")
    p.add_argument("--draft-fps", type=float, default=DRAFT_FPS, help=f"reads per second while a draft countdown shows (default {DRAFT_FPS})")
    p.add_argument("--debug", action="store_true", help="show a window with every box and its reading")
    p.add_argument("--dry-run", action="store_true", help="print messages instead of sending them")
    p.add_argument("--log-dir", default=os.path.join(SCRIPT_DIR, "game_logs"),
                   help="where each game's JSON/CSV timeline is written (default backend/game_logs)")

    args = parser.parse_args()
    {"calibrate": cmd_calibrate, "calibrate-players": cmd_calibrate_players, "calibrate-postgame": cmd_calibrate_postgame,
     "calibrate-draft": cmd_calibrate_draft, "templates": cmd_templates, "run": cmd_run}[args.mode](args)


if __name__ == "__main__":
    main()
