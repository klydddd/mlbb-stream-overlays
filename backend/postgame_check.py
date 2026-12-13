"""Post-match check page logic (frontend/postgame-check.html, routes in server/server.py).

The operator draws the boxes calibrate-postgame asks for (row 1 portrait + 6 items, row 5 portrait, per half; optional
row 1 name / KDA / gold and the table's Duration line) on a screenshot and sees the real reader's answers.
Check only: nothing here writes a file.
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
OPTIONAL = ["name", "kda", "gold"]  # read as text; a missing box reads as None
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
    """The post-match boxes -> the ones an operator draws: row 1's parts and row 5's portrait, per half
    (+ "duration")."""
    out = {h: {**{p: regions[f"{h}-1-{p}"] for p in PARTS + OPTIONAL if f"{h}-1-{p}" in regions},
               "last": regions[f"{h}-5-portrait"]} for h in HALVES}
    if "duration" in regions:
        out["duration"] = regions["duration"]
    return out


def _box(value, where):
    if (not isinstance(value, list) or len(value) != 4
            or not all(isinstance(v, int) and not isinstance(v, bool) for v in value)):
        raise ValueError(f"{where}: a box is [x, y, w, h] in whole pixels")
    if value[2] < MIN_BOX or value[3] < MIN_BOX:
        raise ValueError(f"{where}: box smaller than {MIN_BOX} px")
    return value


def expand(drawn):
    """Drawn boxes -> every row's, rows 2-4 spaced evenly between row 1 and row 5 like the bot (grid_rows).
    The OPTIONAL parts and "duration" may be left out."""
    from player_stats import grid_rows

    if not isinstance(drawn, dict):
        raise ValueError("boxes must be an object")
    out = {}
    for half in HALVES:
        given = drawn.get(half)
        if not isinstance(given, dict):
            raise ValueError(f"{half}: missing")
        first = {p: _box(given.get(p), f"{half} {p}") for p in PARTS}
        first.update({p: _box(given[p], f"{half} {p}") for p in OPTIONAL if given.get(p) is not None})
        last = _box(given.get("last"), f"{half} row 5 portrait")
        for r, row in enumerate(grid_rows(first, last, "portrait"), 1):
            out.update({f"{half}-{r}-{p}": b for p, b in row.items()})
    if drawn.get("duration") is not None:
        out["duration"] = _box(drawn["duration"], "duration")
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
    # built once, with the bot's settings (ingame_stats_bot.postgame_reader): (heroes, items, text OCR)
    global _matchers
    with _lock:
        if _matchers is None:
            import icon_match as im
            from player_stats import NameOCR
            _matchers = (im.IconMatcher(im.load_icons(os.path.join(ICONS, "heroes")), middle=im.PORTRAIT_MIDDLE,
                                        zooms=im.PORTRAIT_ZOOMS),
                         im.IconMatcher(im.load_icons(os.path.join(ICONS, "items"))),
                         NameOCR())
        return _matchers


def read(image_id, drawn):
    """The real read_frame on a stored image -> {regions, read, score}. KeyError: unknown image id."""
    import icon_match as im

    with _lock:
        frame = _images[image_id]
    regions = expand(drawn)
    heroes, items, ocr = _get_matchers()
    result = im.read_frame(frame, regions, heroes, items, ocr)
    rows = im.rows_of(result)
    # text fields count only where their box was drawn
    texts = [f for f in im.TEXT_FIELDS if f"left-1-{'kda' if f in 'kda' else f}" in regions]
    answered = sum((v["hero"] is not None) + sum(i != im.UNKNOWN for i in v["items"])
                   + sum(v[f] is not None for f in texts) for v in rows.values())
    answered += "duration" in regions and result["duration"] is not None
    slots = (7 + len(texts)) * len(rows) + ("duration" in regions)
    return {"regions": regions, "read": result, "score": {"answered": answered, "slots": slots}}


def _read_shape(read):
    # the check page's read: {"left-1": {"hero": slug|None, "items": [slug | None | "?"] * 6,
    # "name": str|None, "k"/"d"/"a"/"gold": int|None}, ...}; text fields that are missing or malformed become None
    ok_slot = lambda v: v is None or isinstance(v, str)
    ok_num = lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0
    keys = [f"{h}-{r}" for h in HALVES for r in range(1, 6)]
    if not isinstance(read, dict) or not all(
            isinstance(read.get(k), dict) and ok_slot(read[k].get("hero")) and isinstance(read[k].get("items"), list)
            and len(read[k]["items"]) == 6 and all(ok_slot(i) for i in read[k]["items"]) for k in keys):
        raise ValueError("read must be the 10 rows the check page got back")
    out = {}
    for k in keys:
        v = read[k]
        out[k] = {"hero": v["hero"], "items": list(v["items"]),
                  "name": v.get("name") if isinstance(v.get("name"), str) else None,
                  **{f: v.get(f) if ok_num(v.get(f)) else None for f in ("k", "d", "a", "gold")}}
    return out


def pair(read, portraits):
    """Pair a check-page read with a recorded game's rows like the bot (icon_match.assign_rows):
    portraits {"blue-1": data URL} -> {"blue-3": {"hero", "itemNames", "name", "k", "d", "a", "gold"}}.
    Bad portraits are skipped."""
    import icon_match as im

    post = _read_shape(read)
    crops = {}
    for key, url in (portraits or {}).items() if isinstance(portraits, dict) else ():
        if key in {f"{s}-{r}" for s in ("blue", "red") for r in range(1, 6)}:
            crops[key] = im.crop_from_data_url(url)
    heroes = _get_matchers()[0]
    return im.assign_rows(post, crops, heroes)
