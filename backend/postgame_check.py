"""Post-match check page logic (frontend/postgame-check.html, routes in server/server.py).

The operator draws the boxes calibrate-postgame asks for (row 1 portrait + 6 items, row 5 portrait, per half) on a
screenshot and sees the real reader's answers. Check only: nothing here writes a file.
"""
import json
import os
import secrets
import threading
from collections import OrderedDict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(SCRIPT_DIR, "postgame_samples")
ICONS = os.path.join(SCRIPT_DIR, "..", "frontend", "Assets", "icons")
HALVES = ("left", "right")
PARTS = ["portrait"] + [f"item-{i}" for i in range(1, 7)]
MIN_BOX = 4                  # px: smaller is a click, not a box
MAX_IMAGE = 25 * 1024 * 1024  # bytes
KEEP_IMAGES = 4              # uploaded screenshots kept in memory (newest)

_images = OrderedDict()
_lock = threading.Lock()
_matchers = None


def _config():
    with open(os.path.join(SAMPLES, "config.json")) as f:
        return json.load(f)


def samples():
    """Sample names with boxes in postgame_samples/config.json whose file exists, in number order."""
    def number(name):
        stem = name.split(".")[0]
        return (int(stem) if stem.isdigit() else 10 ** 9, name)
    return sorted((n for n in _config() if os.path.isfile(os.path.join(SAMPLES, n))), key=number)


def sample_path(name):
    """The sample's file, only for a name samples() lists: nothing the client sends becomes a path."""
    return os.path.join(SAMPLES, name) if name in samples() else None


def sample_boxes(name):
    return drawn_boxes(_config()[name]) if name in samples() else None


def drawn_boxes(regions):
    """The 70 post-match boxes -> the 16 an operator draws: row 1's parts and row 5's portrait, per half."""
    return {h: {**{p: regions[f"{h}-1-{p}"] for p in PARTS}, "last": regions[f"{h}-5-portrait"]} for h in HALVES}


def _box(value, where):
    if (not isinstance(value, list) or len(value) != 4
            or not all(isinstance(v, int) and not isinstance(v, bool) for v in value)):
        raise ValueError(f"{where}: a box is [x, y, w, h] in whole pixels")
    if value[2] < MIN_BOX or value[3] < MIN_BOX:
        raise ValueError(f"{where}: box smaller than {MIN_BOX} px")
    return value


def expand(drawn):
    """16 drawn boxes -> all 70, rows 2-4 spaced evenly between row 1 and row 5 like the bot (grid_rows)."""
    from player_stats import grid_rows

    if not isinstance(drawn, dict):
        raise ValueError("boxes must be an object")
    out = {}
    for half in HALVES:
        given = drawn.get(half)
        if not isinstance(given, dict):
            raise ValueError(f"{half}: missing")
        first = {p: _box(given.get(p), f"{half} {p}") for p in PARTS}
        last = _box(given.get("last"), f"{half} row 5 portrait")
        for r, row in enumerate(grid_rows(first, last, "portrait"), 1):
            out.update({f"{half}-{r}-{p}": b for p, b in row.items()})
    return out


def store(data):
    """Decode an uploaded PNG/JPEG and keep it (newest KEEP_IMAGES) -> (id, width, height)."""
    import cv2
    import numpy as np

    if not data or len(data) > MAX_IMAGE:
        raise ValueError("image missing or over 25 MB")
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
        raise ValueError("only PNG or JPEG")
    frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("could not decode the image")
    image_id = secrets.token_hex(8)
    with _lock:
        _images[image_id] = frame
        while len(_images) > KEEP_IMAGES:
            _images.popitem(last=False)
    return image_id, frame.shape[1], frame.shape[0]


def _get_matchers():
    # built once, with the bot's settings (ingame_stats_bot.postgame_reader)
    global _matchers
    with _lock:
        if _matchers is None:
            import icon_match as im
            _matchers = (im.IconMatcher(im.load_icons(os.path.join(ICONS, "heroes")), middle=im.PORTRAIT_MIDDLE,
                                        zooms=im.PORTRAIT_ZOOMS),
                         im.IconMatcher(im.load_icons(os.path.join(ICONS, "items"))))
        return _matchers


def read(image_id, drawn):
    """The real read_frame on a stored image -> {regions, read, score}. KeyError: unknown image id."""
    import icon_match as im

    with _lock:
        frame = _images[image_id]
    regions = expand(drawn)
    heroes, items = _get_matchers()
    result = im.read_frame(frame, regions, heroes, items)
    answered = sum((v["hero"] is not None) + sum(i != im.UNKNOWN for i in v["items"]) for v in result.values())
    return {"regions": regions, "read": result, "score": {"answered": answered, "slots": 7 * len(result)}}
