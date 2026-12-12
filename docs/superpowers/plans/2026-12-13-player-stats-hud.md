# Player Stats HUD, Timeline and Post-game Screens Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Read every player's gold, KDA, portrait and items from a separate device's MLBB spectator client, stream them to the overlays, record each game's gold/KDA timeline to disk and Supabase, and show it as an item check, a gold board, a post-game summary, a gold timeline and a review page.

**Architecture:** `backend/ingame_stats_bot.py` keeps its reader and gains a second set of regions (`player_regions`) read by new pure modules: `player_stats.py` (parsing, grid, crops, message), `game_recorder.py` (game lifecycle, samples, events, local files) and `supabase_client.py` (stdlib HTTP + upload retry). The frontend gets one pure module (`js/playerStatsCore.js`) shared by the gameDisplay widgets, `postgame.html` and `review.html`; Supabase reads go through the existing `js/heroStatsApi.js`.

**Tech Stack:** Python 3.10, OpenCV, numpy, stdlib `urllib`/`unittest`; vanilla ES modules, `node --test`; Supabase PostgREST.

**Spec:** `docs/superpowers/specs/2026-12-13-player-stats-hud-design.md`

## Global Constraints

- No new Python dependencies (OpenCV, numpy, websocket-client, stdlib only). No TensorFlow. CPU only.
- `python ingame_stats_bot.py run` with a config that has no `player_regions` must behave exactly as today.
- `ingame-players` is WebSocket only: no localStorage, no `mirrorWrites` case, never stored in the browser.
- Overlay animations: transforms, slides and clip-path wipes only, never opacity over the transparent page.
- Supabase failures on overlays: hide or keep last values, no error text, no toast on overlay pages.
- Bump `?v=` at every import site of a changed module; module URLs identical everywhere.
- Look: the approved mockups (see Design Reference). In-game pieces follow `css/gameDisplay.css` (white plates, purple bars, team edge strips, spawn card); post-game pieces follow `css/heroes-display.css` (aliceblue cards, team plates, ribbon). No gold grain on these screens.
- Every screen keeps a sponsor space that rotates like the controller's slideshow (`mountSponsorSlideshow`: groups in order, label + up to 2 logos, crossfade at `sponsor-interval`), never a static logo.
- Python tests: `cd backend && python -m unittest discover -s tests -t . -v` (inside `backend/.stats-venv` or `.venv`). JS tests: `node --test frontend/tests/*.mjs` from the repo root.
- Rows are `blue-1..5` / `red-1..5` (panel order). No player names, photos or hero art this round.

## Review Focus

1. **The window size differs from calibration** (device resolution changed): player regions must scale like the top-bar regions. Test in Task 2 (`test_scaled_player_regions`).
2. **The bot starts mid-game** (clock already 9:00, never saw 0:00): it must still record, from that point, marked `partial`. Test in Task 5 (`test_starts_mid_game_as_partial`).
3. **The bot restarts during a game** (crash, laptop sleep): it must continue the same game's file, not start a second one. Test in Task 5 (`test_resume_same_game_after_restart`).
4. **No internet for the whole game:** the local file is complete and is uploaded later. Test in Task 6 (`test_failed_upload_is_retried_on_next_success`).
5. **Partly unread data** (one row covered, a timeline without `final`, Supabase offline): the leaderboard skips unknown players, the post-game page renders nothing rather than wrong values. Tests in Task 8 (`leaderboard skips players without gold`, `summaryModel returns null without final`).

## Design Reference (approved mockups)

Canvas: https://claude.ai/artifact/AvDzQS6D9VNkURz5ATN8HW (four 1920×1080 artboards: **Item check**, **Gold board**, **Gold growth** = `postgame.html#timeline`, **Post-game analysis** = `postgame.html#summary`). Build to them; the values below are read off the artboards. Open an artboard next to the page while building and compare.

Shared tokens:
- In game (copy from `css/gameDisplay.css`): blue `#84b9fc`, orange `#f5ab27`, purple `#792faf`, ink `#111`; white plates `#fff` with `box-shadow: inset 0 6px 6px -4px rgba(0,0,0,0.3)`; a 6 px team edge strip on the outer side (like `.cam-tag`); 14-16 px slanted ends with `clip-path`; Anton, titles squeezed with `scaleX(var(--condense))`; small labels Roboto 900 (add `Roboto:wght@700;900` to `gameDisplay.html`'s Google Fonts link).
- Post-game (copy from `css/heroes-display.css`): aliceblue cards with `box-shadow: 0 8px 18px rgba(0,0,0,0.3)`; team gradients `linear-gradient(135deg, #87b9f5, #6fa8f0)` / `linear-gradient(225deg, #f5a92b, #e8961a)`; team plates 540×108 (logo 140, slanted gradient name, 100 px pips of 11×48, off `rgba(24,24,24,0.23)`); ribbon = dark `rgb(33,33,33)` + aliceblue halves with 14 px slants, Roboto 900 20 px; ink `rgb(0,2,32)`; labels Roboto 900 13 px `#4b5563`.
- Purple accents on both: gold values, lord markers, the VICTORY chip. DEFEAT chip: dark `rgb(33,33,33)` with `#c7ccd4` text.
- Crops: portraits round in a 2-3 px team ring (`object-fit: cover`); items round; an empty slot is a `#eef1f5` circle with `box-shadow: inset 0 3px 5px rgba(0,0,0,0.25)`.
- Graph on aliceblue: CAS line `#4d86c9`, CCS line `#e0900f`, 5 px; blue area fill `#87b9f5` at 0.22; grid `#d3dce6`; team value text `#2f5f94` / `#9a5d00`.
- Animations: slides, clip-path wipes and transforms only over the transparent page; crossfades only inside opaque panels (sponsors).

---

### Task 0: Data gathering on the device (manual, no code)

**Files:**
- Create: `backend/ingame_samples/*.png` (~10 frames), `backend/ingame_samples/truth.json`
- Modify: `.gitignore` (add `backend/game_logs/`)

- [ ] **Step 1:** On the separate device, open the spectator client at the resolution it will use on event day. Open the bottom panel (gold/items) and the side lists (KDA). Confirm both are on screen together and nothing covers them. If they can't be open together, stop and report back: the design depends on it.
- [ ] **Step 2:** Record 3+ full games (keep the videos outside the repo).
- [ ] **Step 3:** Save PNG frames of: 0:00 start, a mid-game moment, empty item slots, an active item on cooldown, a dead player, a tactical pause, the victory-screen transition, panels closed. Name them `NN_<what>.png`.
- [ ] **Step 4:** Write `truth.json`: for each frame, `{"clock": 542, "blue-1": {"gold": 5130, "k": 2, "d": 1, "a": 3, "empty_items": [5, 6]}, ...}` (only the frames where values are visible). Note in it whether dead players' portraits go grey.
- [ ] **Step 5:** Add `backend/game_logs/` to `.gitignore`. Commit the samples.

```bash
git add backend/ingame_samples .gitignore
git commit -m "Add spectator sample frames for the player stats reader"
```

---

### Task 1: Parsing KDA and clock, `/` and `:` glyphs

**Files:**
- Create: `backend/player_stats.py`, `backend/tests/__init__.py` (empty), `backend/tests/test_player_stats.py`
- Modify: `backend/ingame_stats_bot.py` (`GLYPH_LABELS`, `load_templates`, `cmd_templates` key handling, `LIMITS`)

**Interfaces:**
- Produces: `parse_kda(text: str | None) -> tuple[int, int, int] | None`, `parse_clock(text: str | None) -> int | None` (seconds), in `player_stats.py`.
- Produces: bot `GLYPH_LABELS = list("0123456789k/:")`; template files for `/` and `:` are saved as `slash_<ms>.png` / `colon_<ms>.png` (a filename can't hold `/`), mapped back in `load_templates` via `FILE_LABELS = {"slash": "/", "colon": ":"}`.
- Produces: `LIMITS` gains `"pgold": (0, 40_000, 3_000)`, `"k": (0, 60, 5)`, `"d": (0, 60, 2)`, `"a": (0, 80, 5)`, `"clock": (0, 3_600, 5)`.

- [ ] **Step 1: Write the failing tests**

```python
import unittest
from player_stats import parse_kda, parse_clock

class ParseTest(unittest.TestCase):
    def test_kda(self):
        self.assertEqual(parse_kda("2/1/3"), (2, 1, 3))
        self.assertEqual(parse_kda("12/0/15"), (12, 0, 15))
        for bad in (None, "", "2/1", "2/1/3/4", "a/1/3", "123/1/1"):
            self.assertIsNone(parse_kda(bad))

    def test_clock(self):
        self.assertEqual(parse_clock("09:02"), 542)
        self.assertEqual(parse_clock("0:05"), 5)
        for bad in (None, "", "9:2", "09:60", "0902"):
            self.assertIsNone(parse_clock(bad))
```

- [ ] **Step 2: Run** `cd backend && python -m unittest discover -s tests -t . -v`. Expected: FAIL (`No module named 'player_stats'`).
- [ ] **Step 3: Implement** `parse_kda` (fullmatch `(\d{1,2})/(\d{1,2})/(\d{1,2})`) and `parse_clock` (fullmatch `(\d{1,2}):(\d{2})`, seconds < 60) in `player_stats.py`.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Bot glyphs.** Extend `GLYPH_LABELS`, `FILE_LABELS` in `load_templates`, and `cmd_templates` so the keys `/` → `/` and `:` or `;` → `:` save `slash_*`/`colon_*` files. Add the `LIMITS` entries. Check `python ingame_stats_bot.py run --image backend/ingame_samples/<a frame>.png --dry-run` still prints the same top-bar values as before the change.
- [ ] **Step 6: Cut templates.** After Task 2 exists, run `templates --image` on two sample frames and press `/` and `:` for those characters (this step can wait for Task 2; tick it then).
- [ ] **Step 7: Commit**

```bash
git add backend/player_stats.py backend/tests backend/ingame_stats_bot.py
git commit -m "Player stats reader: KDA and clock parsing, slash and colon glyphs"
```

---

### Task 2: Grid calibration for player regions

**Files:**
- Modify: `backend/player_stats.py`, `backend/ingame_stats_bot.py` (new `calibrate-players` subcommand), `backend/tests/test_player_stats.py`

**Interfaces:**
- Produces: `ROWS = 5`, `ITEM_SLOTS = 6`, `SIDES = ("blue", "red")`.
- Produces: `grid_rows(first: dict[str, list[int]], last_anchor: list[int], anchor: str, rows: int = ROWS) -> list[dict[str, list[int]]]`: row 1 is `first`; every box in row r (0-based) is shifted by `round(r * (last_anchor - first[anchor]) / (rows - 1))` in x and y.
- Produces: config key `player_regions` in `ingame_stats_config.json`, same entry shape as `regions` (`{"box": [x, y, w, h], "channel": "min"}`; icon entries have no `channel`). Names: `clock`, `<side>-<row>-gold`, `<side>-<row>-kda`, `<side>-<row>-portrait`, `<side>-<row>-item-<1..6>`.
- Produces: `scale_player_regions(cfg: dict, frame) -> dict` = `scaled_regions({**cfg, "regions": cfg["player_regions"]}, frame)` (in the bot, reusing `scaled_regions`).

- [ ] **Step 1: Write the failing tests**

```python
from player_stats import grid_rows

class GridTest(unittest.TestCase):
    def test_rows_are_interpolated(self):
        first = {"portrait": [100, 600, 40, 40], "gold": [150, 610, 60, 20]}
        rows = grid_rows(first, last_anchor=[100, 800, 40, 40], anchor="portrait")
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0], first)
        self.assertEqual(rows[2]["gold"], [150, 710, 60, 20])
        self.assertEqual(rows[4]["portrait"], [100, 800, 40, 40])

    def test_scaled_player_regions(self):  # Review Focus 1
        from ingame_stats_bot import scale_player_regions
        import numpy as np
        cfg = {"frame_size": [1000, 500], "player_regions": {"blue-1-gold": {"box": [100, 50, 20, 10], "channel": "min"}}}
        out = scale_player_regions(cfg, np.zeros((1000, 2000, 3), np.uint8))
        self.assertEqual(out["blue-1-gold"]["box"], (200, 100, 40, 20))
```

- [ ] **Step 2: Run** the tests. Expected: FAIL (`cannot import name 'grid_rows'`).
- [ ] **Step 3: Implement** `grid_rows` and `scale_player_regions`.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: `cmd_calibrate_players(args)`** in the bot, registered as `calibrate-players` with `common(p)`. Reuse `select_box`, `with_banner`, `fit_window`, `best_channel` and the zoom-into-an-area pattern from `cmd_calibrate`. Order of prompts:
  1. `clock`: zoom area = top bar, then the clock digits.
  2. For each side: zoom area = that half of the bottom panel; then row 1 `portrait`, `gold`, `item-1`..`item-6`; then row 5 `portrait` → `grid_rows(..., anchor="portrait")`.
  3. For each side: zoom area = that side's KDA list; then row 1 `kda`, row 5 `kda` → `grid_rows({"kda": b1}, b5, "kda")`.
  Save `cfg["player_regions"]` (keep `regions` untouched), then show `show_preview` for the number boxes and an image of all icon boxes drawn on the frame.
- [ ] **Step 6: Verify** on a sample frame: `python ingame_stats_bot.py calibrate-players --image ingame_samples/02_midgame.png`, then the drawn preview shows all 110 boxes on their slots.
- [ ] **Step 7: Commit** (`git add backend/player_stats.py backend/ingame_stats_bot.py backend/tests`, message "Player stats reader: grid calibration").

---

### Task 3: Icon crops, empty slots, crop change tracking, gold check

**Files:**
- Modify: `backend/player_stats.py`, `backend/tests/test_player_stats.py`

**Interfaces:**
- Produces: `ICON_SIZE = 48`, `EMPTY_BRIGHTNESS = 40`, `CHANGE_DIFF = 12.0`, `CROP_AGREE = 3`.
- Produces: `icon_crop(img_bgr) -> np.ndarray` (BGRA, `ICON_SIZE`², alpha 0 outside the inscribed circle).
- Produces: `is_empty_slot(img_bgr) -> bool` (mean of the HSV V channel inside the inner 70% circle < `EMPTY_BRIGHTNESS`).
- Produces: `to_data_url(bgra) -> str` (`cv2.imencode(".png")` → `data:image/png;base64,...`).
- Produces: `class CropTracker` with `feed(img_bgr) -> bool` (True when a new stable crop is accepted), `known: bool`, `value: str | None` (data URL, or None for an empty slot), `dirty: bool`. A crop is compared as a 24×24 grayscale; "same" = mean absolute difference ≤ `CHANGE_DIFF`; it is accepted after `CROP_AGREE` consecutive same reads that differ from the accepted one (an empty slot counts as its own state).
- Produces: `gold_consistent(row_golds: list[int | None], team_gold: int | None, tol: float = 0.03) -> bool`: True if `team_gold` is None or any row is None; else `abs(sum - team_gold) <= max(100, tol * team_gold)` (the top bar rounds to 0.1k).

- [ ] **Step 1: Write the failing tests**

```python
import numpy as np
from player_stats import icon_crop, is_empty_slot, CropTracker, gold_consistent, ICON_SIZE

def solid(bgr, size=40):
    return np.full((size, size, 3), bgr, np.uint8)

class CropTest(unittest.TestCase):
    def test_icon_crop_is_round(self):
        out = icon_crop(solid((0, 0, 255)))
        self.assertEqual(out.shape, (ICON_SIZE, ICON_SIZE, 4))
        self.assertEqual(out[0, 0, 3], 0)
        self.assertEqual(out[ICON_SIZE // 2, ICON_SIZE // 2, 3], 255)

    def test_empty_slot(self):
        self.assertTrue(is_empty_slot(solid((10, 10, 10))))
        self.assertFalse(is_empty_slot(solid((40, 120, 200))))

    def test_crop_accepted_after_three_same_reads(self):
        t = CropTracker()
        a = solid((40, 120, 200))
        self.assertEqual([t.feed(a) for _ in range(3)], [False, False, True])
        self.assertTrue(t.known and t.dirty and t.value.startswith("data:image/png"))
        self.assertFalse(t.feed(a))

    def test_flicker_never_accepted(self):  # cooldown sweep
        t = CropTracker()
        a, b = solid((40, 120, 200)), solid((200, 40, 40))
        self.assertFalse(any(t.feed(x) for x in [a, b] * 4))

    def test_empty_slot_value_is_none(self):
        t = CropTracker()
        for _ in range(3):
            t.feed(solid((5, 5, 5)))
        self.assertTrue(t.known)
        self.assertIsNone(t.value)

class GoldTest(unittest.TestCase):
    def test_gold_consistent(self):
        self.assertTrue(gold_consistent([5130, 6161, 4344, 6476, 5351], 27_500))
        self.assertFalse(gold_consistent([5130, 6161, 4344, 6476, 9351], 27_500))
        self.assertTrue(gold_consistent([5130, None, 4344, 6476, 5351], 27_500))
        self.assertTrue(gold_consistent([5130, 6161, 4344, 6476, 5351], None))
```

- [ ] **Step 2: Run** the tests. Expected: FAIL on the missing names.
- [ ] **Step 3: Implement** the five names above in `player_stats.py`.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Real frames.** Add `test_sample_frames` that skips if `ingame_samples/truth.json` is missing, loads each frame, scales `player_regions` from the config, and asserts `is_empty_slot` matches `empty_items` for every row in the truth file. Run it. Expected: PASS. Tune `EMPTY_BRIGHTNESS` if not.
- [ ] **Step 6: Commit** ("Player stats reader: icon crops, empty slots, gold check").

---

### Task 4: Reading players in `run` and the `ingame-players` message

**Files:**
- Modify: `backend/player_stats.py`, `backend/ingame_stats_bot.py` (`cmd_run`, `draw_debug`), `backend/tests/test_player_stats.py`

**Interfaces:**
- Consumes: Task 1-3 names; bot `Tracker`, `read_text`, `crop`, `snapshot`, `HEARTBEAT_SECONDS`.
- Produces: `players_message(clock: int | None, values: dict[str, dict], crops: dict[str, CropTracker], full: bool) -> dict`. `values` is keyed `"blue-1"` → `{"gold": int?, "k": int?, "d": int?, "a": int?}` (only confirmed values). Output: `{"type": "ingame-players", "full": full, "clock": clock, "players": [{"side", "row", ...values}], "crops": {name: data_url | None}}`; `crops` holds every known crop when `full`, else only those with `dirty`; every included tracker gets `dirty = False`.
- Produces: in `cmd_run`, when `cfg.get("player_regions")`: one `Tracker` per number (`clock` → `"clock"`, `*-gold` → `"pgold"`, `*-kda` → three trackers `"k"`, `"d"`, `"a"` named `<side>-<row>-k` etc.), one `CropTracker` per icon region, crops fed every `max(1, round(args.fps))` frames. Row golds are fed only if `gold_consistent(row golds of that side, top-bar gold of that side)`. Send `players_message(full=False)` when any value or crop changes, `full=True` on the existing heartbeat/resend. A helper `player_values(trackers) -> dict[str, dict]` builds `values`.

- [ ] **Step 1: Write the failing test**

```python
from player_stats import players_message, CropTracker

class MessageTest(unittest.TestCase):
    def test_partial_then_full(self):
        t = CropTracker()
        for _ in range(3):
            t.feed(solid((40, 120, 200)))
        crops = {"blue-1-item-1": t, "blue-1-item-2": CropTracker()}
        values = {"blue-1": {"gold": 5130, "k": 2, "d": 1, "a": 3}}
        msg = players_message(542, values, crops, full=False)
        self.assertEqual(msg["type"], "ingame-players")
        self.assertEqual(msg["players"], [{"side": "blue", "row": 1, "gold": 5130, "k": 2, "d": 1, "a": 3}])
        self.assertEqual(list(msg["crops"]), ["blue-1-item-1"])
        self.assertEqual(players_message(542, values, crops, full=False)["crops"], {})
        self.assertEqual(list(players_message(542, values, crops, full=True)["crops"]), ["blue-1-item-1"])
```

- [ ] **Step 2: Run** it. Expected: FAIL.
- [ ] **Step 3: Implement** `players_message`, then wire `cmd_run` as described. Draw player number boxes in `draw_debug` like the top-bar boxes (icons as thin outlines).
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Verify on samples.** `python ingame_stats_bot.py run --image ingame_samples/02_midgame.png --dry-run` prints one `ingame-players` message whose players match `truth.json` for that frame. Then a config without `player_regions` prints only `ingame-stats`, as before.
- [ ] **Step 6: Commit** ("Player stats reader: read players and send ingame-players").

---

### Task 5: Game recorder

**Files:**
- Create: `backend/game_recorder.py`, `backend/tests/test_game_recorder.py`
- Modify: `backend/ingame_stats_bot.py` (`cmd_run` feeds the recorder; new `--log-dir`, default `backend/game_logs`)

**Interfaces:**
- Consumes: `values` (Task 4 shape), the top-bar `snapshot(trackers)["stats"]` shape `{"blue": {"kills", "lord", "tower", "gold"}, "red": {...}}`, crops as `{name: data_url | None}`.
- Produces: `SAMPLE_EVERY = 5` (game seconds), `END_AFTER = 10` (wall seconds unreadable), `MIN_GAME = 60` (game seconds), `UPLOAD_EVERY = 60` (wall seconds), `RESUME_WINDOW = 120` (wall seconds).
- Produces: `class GameRecorder(log_dir: str, uploader=None, tournament_fn=lambda: None)` with
  - `update(clock: int | None, team: dict, values: dict, crops: dict, now: float) -> str | None`: returns `"started"`, `"ended"` or None.
  - `game: dict | None`: the current row: `{"id", "tournament_id", "status", "partial", "started_at", "ended_at", "duration_s", "samples", "events", "final"}` (ISO-8601 UTC strings for times).
  - `path: str | None`: local JSON file of the current game.
- Rules:
  - Start: no game and a clock is read → new game (`uuid4`), `partial = clock > 30`, `tournament_id = tournament_fn()` (retried at each upload while None). Before starting, try resume: the newest `*.json` in `log_dir` with `status == "live"`, written less than `RESUME_WINDOW` ago, whose last sample clock ≤ this clock → continue it.
  - New game while one runs: clock ≤ 30 and clock < last clock − 30 → end the old one, start a new one.
  - Sample when `clock >= last sample clock + SAMPLE_EVERY`: `[clock, blueGold, redGold, blueKills, redKills, blueTowers, redTowers, blueLords, redLords]` + for `blue-1..5, red-1..5`: `gold, k, d, a` (None where unknown). 49 entries.
  - Event when a side's `tower` or `lord` rises: one `{"clock", "side", "kind": "tower" | "lord", "teamGold"}` per unit of increase.
  - End: `clock is None` for `END_AFTER` wall seconds → `status = "final"`, `ended_at`, `duration_s = last clock`, `final = {"clock", "teams": last team, "players": {"blue-1": {gold, k, d, a, "portrait", "items": [6]}}}` from the last values and crops. A game whose last clock < `MIN_GAME` is dropped (local file deleted, nothing uploaded).
  - Files: `<log_dir>/<YYYY-MM-DD_HHMM>_<id[:8]>.json` (the row plus `"uploaded": false`) and `.csv` (header `clock,blue_gold,...,red-5_a`), rewritten every `UPLOAD_EVERY` and at the end; `uploader.push(row, path)` is called at the same moments.

- [ ] **Step 1: Write the failing tests** (a fake clock; one helper feeds a run of reads)

```python
import tempfile, unittest
from game_recorder import GameRecorder

TEAM = {"blue": {"gold": 1000, "kills": 0, "tower": 0, "lord": 0},
        "red": {"gold": 1000, "kills": 0, "tower": 0, "lord": 0}}

class FakeUploader:
    def __init__(self): self.rows = []
    def push(self, row, path): self.rows.append(dict(row))

def play(rec, clocks, t0=0.0, team=TEAM):
    out = []
    for i, c in enumerate(clocks):
        out.append(rec.update(c, team, {}, {}, now=t0 + i))
    return out

class RecorderTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.up = FakeUploader()
        self.rec = GameRecorder(self.dir, self.up)

    def test_samples_every_five_game_seconds(self):
        play(self.rec, list(range(0, 21)))
        self.assertEqual([s[0] for s in self.rec.game["samples"]], [0, 5, 10, 15, 20])
        self.assertEqual(len(self.rec.game["samples"][0]), 49)

    def test_pause_adds_nothing_and_does_not_end(self):
        play(self.rec, list(range(0, 70)) + [69] * 40)
        self.assertEqual(self.rec.game["status"], "live")
        self.assertEqual(self.rec.game["samples"][-1][0], 65)

    def test_tower_event(self):
        play(self.rec, range(0, 10))
        later = {**TEAM, "blue": {**TEAM["blue"], "tower": 2, "gold": 4000}}
        self.rec.update(10, later, {}, {}, now=10)
        self.assertEqual(self.rec.game["events"],
                         [{"clock": 10, "side": "blue", "kind": "tower", "teamGold": 4000}] * 2)

    def test_end_after_ten_unreadable_seconds(self):
        results = play(self.rec, list(range(0, 90)) + [None] * 11)
        self.assertEqual(results[-1], "ended")
        self.assertEqual(self.up.rows[-1]["status"], "final")
        self.assertEqual(self.up.rows[-1]["duration_s"], 89)

    def test_short_game_is_dropped(self):
        play(self.rec, list(range(0, 30)) + [None] * 11)
        self.assertIsNone(self.rec.game)
        self.assertEqual([r for r in self.up.rows if r["status"] == "final"], [])

    def test_clock_reset_starts_new_game(self):
        play(self.rec, range(0, 600, 5))
        first = self.rec.game["id"]
        self.assertEqual(play(self.rec, [2, 3, 4], t0=200)[0], "started")
        self.assertNotEqual(self.rec.game["id"], first)

    def test_starts_mid_game_as_partial(self):  # Review Focus 2
        play(self.rec, [540, 541])
        self.assertTrue(self.rec.game["partial"])

    def test_resume_same_game_after_restart(self):  # Review Focus 3
        play(self.rec, range(0, 120))
        first = self.rec.game["id"]
        again = GameRecorder(self.dir, FakeUploader())
        play(again, [125, 126], t0=130)
        self.assertEqual(again.game["id"], first)
```

- [ ] **Step 2: Run** them. Expected: FAIL (`No module named 'game_recorder'`).
- [ ] **Step 3: Implement** `GameRecorder` per the rules. Resume compares `os.path.getmtime` with wall time `time.time()`, so the resume test must write the file and run within `RESUME_WINDOW`; take the clocks from the samples.
- [ ] **Step 4: Run** them. Expected: PASS.
- [ ] **Step 5: Wire into `cmd_run`:** when `player_regions` exists, call `recorder.update(clock_tracker.value if this frame's clock read succeeded else None, snapshot(trackers)["stats"], player_values(...), {n: t.value for n, t in crop_trackers.items() if t.known}, time.time())` every frame. Print `Game started` / `Game ended (mm:ss)` on the returned events. Uploader: none yet (Task 6).
- [ ] **Step 6: Verify:** `run --image ingame_samples/02_midgame.png --dry-run` creates one JSON and one CSV in `backend/game_logs/` with a `partial` game.
- [ ] **Step 7: Commit** ("Record each game's gold and KDA timeline locally").

---

### Task 6: Supabase table, client and upload retry

**Files:**
- Create: `backend/sql/game_timelines.sql`, `backend/supabase_client.py`, `backend/tests/test_supabase_client.py`
- Modify: `backend/ingame_stats_bot.py` (`cmd_run` builds the uploader; `--dry-run` uses none)

**Interfaces:**
- Produces: `SUPABASE_URL`, `SUPABASE_KEY` (copied from `frontend/js/heroStatsApi.js`, with a comment that the key lives in both places).
- Produces: `request(method: str, path: str, body=None, prefer: str | None = None, timeout: float = 8) -> object | None` (urllib, raises `RuntimeError` on non-2xx or network error).
- Produces: `active_tournament_id() -> str | None` (`settings?select=active_tournament_id&id=eq.1`; None on any failure).
- Produces: `upsert_timeline(row: dict) -> None`: `POST game_timelines?on_conflict=id`, `Prefer: resolution=merge-duplicates,return=minimal`, body = the row without `uploaded`.
- Produces: `class Uploader(log_dir: str, send=upsert_timeline, background: bool = True)` with `push(row: dict, path: str) -> None` and `flush_pending() -> int`. On a successful send the JSON file at `path` gets `"uploaded": true`; after any success, `flush_pending` resends every file in `log_dir` still `"uploaded": false` whose status is `final`. With `background=True` sends run on one worker thread, keeping only the newest row per id in its queue, so the read loop never waits on the network.

- [ ] **Step 1: SQL.** Check the type of `games.id` in the Supabase table editor and use it for `game_id`. Write `backend/sql/game_timelines.sql`:

```sql
create table public.game_timelines (
  id uuid primary key,
  tournament_id <type of tournaments.id> references public.tournaments(id) on delete cascade,
  game_id <type of games.id> references public.games(id) on delete set null,
  status text not null check (status in ('live', 'final')),
  partial boolean not null default false,
  started_at timestamptz not null,
  ended_at timestamptz,
  duration_s int,
  samples jsonb not null default '[]',
  events jsonb not null default '[]',
  final jsonb
);
alter table public.game_timelines enable row level security;
create policy "read timelines" on public.game_timelines for select using (true);
create policy "add timelines" on public.game_timelines for insert with check (true);
create policy "update timelines" on public.game_timelines for update using (true) with check (true);
```
Run it in the Supabase SQL editor.

- [ ] **Step 2: Write the failing tests** (no network: a fake `send`)

```python
import json, os, tempfile, unittest
from supabase_client import Uploader

def write(dir, name, row):
    path = os.path.join(dir, name)
    with open(path, "w") as f:
        json.dump({**row, "uploaded": False}, f)
    return path

class UploaderTest(unittest.TestCase):
    def test_success_marks_file_uploaded(self):
        d = tempfile.mkdtemp(); sent = []
        p = write(d, "a.json", {"id": "a", "status": "live"})
        Uploader(d, send=sent.append, background=False).push({"id": "a", "status": "live"}, p)
        self.assertEqual(sent[0]["id"], "a")
        self.assertNotIn("uploaded", sent[0])
        self.assertTrue(json.load(open(p))["uploaded"])

    def test_failed_upload_is_retried_on_next_success(self):  # Review Focus 4
        d = tempfile.mkdtemp(); sent = []; online = [False]
        def send(row):
            if not online[0]: raise RuntimeError("offline")
            sent.append(row["id"])
        up = Uploader(d, send=send, background=False)
        pa = write(d, "a.json", {"id": "a", "status": "final"})
        up.push({"id": "a", "status": "final"}, pa)
        self.assertFalse(json.load(open(pa))["uploaded"])
        online[0] = True
        pb = write(d, "b.json", {"id": "b", "status": "live"})
        up.push({"id": "b", "status": "live"}, pb)
        self.assertEqual(sorted(sent), ["a", "b"])
        self.assertTrue(json.load(open(pa))["uploaded"])
```

- [ ] **Step 3: Run** them. Expected: FAIL.
- [ ] **Step 4: Implement** `supabase_client.py`.
- [ ] **Step 5: Run** them. Expected: PASS.
- [ ] **Step 6: Wire:** `cmd_run` creates `Uploader(log_dir)` (none with `--dry-run`), calls `flush_pending()` at start, and passes it with `tournament_fn=active_tournament_id` to `GameRecorder`.
- [ ] **Step 7: Verify live:** with the SQL applied and an active tournament set in the controller, `run --image ingame_samples/02_midgame.png` (no `--dry-run`) for ~70 s makes a `live` row appear in `game_timelines`. With Wi-Fi off it still writes the local file, and turning Wi-Fi back on uploads it at the next push.
- [ ] **Step 8: Commit** (`backend/sql`, `backend/supabase_client.py`, tests, bot; "Upload game timelines to Supabase with retry").

---

### Task 7: Link timelines to logged games (controller)

**Files:**
- Modify: `frontend/js/heroStatsApi.js` (`logGame` returns the row; new `linkLatestTimeline`), `frontend/js/heroStatsController.js` (`onWin`), import sites of `heroStatsApi.js` (`?v=` bump)

**Interfaces:**
- Produces: `logGame(tournamentId, record) -> Promise<{id}>` (`prefer: "return=representation"`, returns `rows[0]`).
- Produces: `linkLatestTimeline(tournamentId: string, gameId) -> Promise<boolean>`: GET `game_timelines?select=id&tournament_id=eq.<t>&status=eq.final&game_id=is.null&ended_at=gte.<now − 15 min ISO>&order=ended_at.desc&limit=1`, then PATCH `game_timelines?id=eq.<id>` with `{game_id}`. False when none matched.
- −1 needs no change: deleting the game nulls `game_id` (FK `on delete set null`, Task 6).

- [ ] **Step 1:** Implement both functions. In `onWin`, after a successful `logGame`, call `linkLatestTimeline(activeId, row.id)` in its own try/catch: a failure there only logs to the console (the game is already saved), and the success toast stays as is.
- [ ] **Step 2: Verify:** after Task 6's live check (a `final` row from a sample run), fill 10 picks in the controller and press +1. The newest timeline row gets the new `game_id`. Press −1: `game_id` goes back to null.
- [ ] **Step 3: Run** `node --test frontend/tests/*.mjs`. Expected: PASS (nothing tested changed).
- [ ] **Step 4: Commit** ("Link game timelines to logged games").

---

### Task 8: Shared frontend core

**Files:**
- Create: `frontend/js/playerStatsCore.js`, `frontend/tests/playerStatsCore.test.mjs`

**Interfaces:**
- Produces:
  - `ROW_KEYS = ["blue-1", ..., "blue-5", "red-1", ..., "red-5"]`
  - `mergePlayers(state: object, msg: object) -> object`: new state keyed by row key → `{side, row, gold, k, d, a, portrait, items: [6]}`. Numbers from `msg.players` replace old ones; crops from `msg.crops` (`<row>-portrait`, `<row>-item-N`, value `null` = empty) replace only the named crops; everything else is kept.
  - `leaderboard(state) -> [{key, side, gold, portrait, pct}]`: players with a numeric gold, sorted high to low (ties by key), `pct = gold / top * 100`.
  - `formatGold(n) -> string`: `950` → `"950"`, `5130` → `"5.1K"`, `59830` → `"59.8K"`.
  - `formatClock(s) -> string`: `542` → `"09:02"`, `3725` → `"62:05"`.
  - `goldLines(samples) -> {blue: [[clock, gold]], red: [[clock, gold]]}` (indexes 0, 1, 2; skips nulls).
  - `linePath(points, {width, height, maxClock, maxGold}) -> string`: `"M x y L x y ..."`, y = height at 0 gold, 0 at maxGold; `""` for no points.
  - `objectiveRows(events, side) -> [{kind, clock, teamGold}]` for that side, newest first.
  - `summaryModel(row) -> null | {duration, teams: {blue, red}, players: {blue: [5], red: [5]}, goldShare: {blue, red}}`: null when `row` or `row.final` is missing; each player `{gold, k, d, a, portrait, items, share}` from `row.final.players[key]` or all null, `share` = whole-number % of its team's gold (null without gold); `goldShare` = each team's whole-number % of both teams' gold, summing to 100.
  - `finalLead(teams) -> {side, diff} | null`: the side with more gold and by how much (null on a tie or missing gold), for FINAL GOLD LEAD.

- [ ] **Step 1: Write the failing tests**

```js
import { test } from "node:test";
import assert from "node:assert/strict";
import { mergePlayers, leaderboard, formatGold, formatClock, goldLines, linePath,
  objectiveRows, summaryModel, finalLead } from "../js/playerStatsCore.js";

test("mergePlayers keeps crops the message doesn't name", () => {
  let s = mergePlayers({}, { players: [{ side: "blue", row: 1, gold: 100, k: 1, d: 0, a: 2 }],
    crops: { "blue-1-portrait": "P", "blue-1-item-2": "I" } });
  s = mergePlayers(s, { players: [{ side: "blue", row: 1, gold: 300 }], crops: { "blue-1-item-2": null } });
  assert.equal(s["blue-1"].gold, 300);
  assert.equal(s["blue-1"].k, 1);
  assert.equal(s["blue-1"].portrait, "P");
  assert.equal(s["blue-1"].items[1], null);
});

test("leaderboard skips players without gold", () => {  // Review Focus 5
  const s = mergePlayers({}, { players: [
    { side: "blue", row: 1, gold: 5000 }, { side: "red", row: 2, gold: 2500 }, { side: "red", row: 3 }] });
  assert.deepEqual(leaderboard(s).map((p) => [p.key, p.pct]), [["blue-1", 100], ["red-2", 50]]);
});

test("formatting", () => {
  assert.deepEqual([950, 5130, 59830].map(formatGold), ["950", "5.1K", "59.8K"]);
  assert.deepEqual([542, 3725].map(formatClock), ["09:02", "62:05"]);
});

test("gold lines and path", () => {
  const lines = goldLines([[0, 0, 0], [60, 1000, null], [120, 2000, 1500]]);
  assert.deepEqual(lines.red, [[0, 0], [120, 1500]]);
  assert.equal(linePath([[0, 0], [120, 2000]], { width: 120, height: 100, maxClock: 120, maxGold: 2000 }), "M0 100 L120 0");
  assert.equal(linePath([], { width: 1, height: 1, maxClock: 1, maxGold: 1 }), "");
});

test("objective rows newest first, one side", () => {
  const ev = [{ clock: 300, side: "blue", kind: "tower", teamGold: 9000 },
    { clock: 400, side: "red", kind: "lord", teamGold: 12000 }, { clock: 500, side: "blue", kind: "lord", teamGold: 15000 }];
  assert.deepEqual(objectiveRows(ev, "blue").map((r) => r.clock), [500, 300]);
});

test("summaryModel returns null without final", () => {  // Review Focus 5
  assert.equal(summaryModel(null), null);
  assert.equal(summaryModel({ status: "live", final: null }), null);
  const m = summaryModel({ duration_s: 1241, final: { teams: { blue: { gold: 1 }, red: { gold: 2 } }, players: { "blue-1": { gold: 9720, k: 1, d: 2, a: 9 } } } });
  assert.equal(m.players.blue.length, 5);
  assert.equal(m.players.blue[0].gold, 9720);
  assert.equal(m.players.red[4].gold, null);
});

test("gold shares and final lead", () => {
  const m = summaryModel({ duration_s: 1266, final: { teams: { blue: { gold: 59800 }, red: { gold: 56900 } },
    players: { "blue-1": { gold: 13200 } } } });
  assert.equal(m.players.blue[0].share, 22);
  assert.equal(m.players.blue[1].share, null);
  assert.deepEqual(m.goldShare, { blue: 51, red: 49 });
  assert.deepEqual(finalLead({ blue: { gold: 59800 }, red: { gold: 56900 } }), { side: "blue", diff: 2900 });
  assert.equal(finalLead({ blue: { gold: 100 }, red: { gold: 100 } }), null);
});
```

- [ ] **Step 2: Run** `node --test frontend/tests/playerStatsCore.test.mjs`. Expected: FAIL (module not found).
- [ ] **Step 3: Implement** `playerStatsCore.js`.
- [ ] **Step 4: Run** `node --test frontend/tests/*.mjs`. Expected: all PASS.
- [ ] **Step 5:** Add `playerStatsCore.test.mjs` to the test list in `CLAUDE.md`. Commit ("Player stats: shared frontend core").

---

### Task 9: Gold board on gameDisplay.html (artboard "Gold board")

**Files:**
- Create: `frontend/js/goldBoard.js`, `frontend/css/goldBoard.css`
- Modify: `frontend/gameDisplay.html` (card markup, CSS link, module, Roboto in the font link), `frontend/js/gameDisplay.js` (route `ingame-players`, `ingame-stats` totals and `ingame-event` `gold-board`; spawn card and gold board hide each other), `frontend/controller.html` (GOLD BOARD button in the `ingame-events` panel), `frontend/js/ingame.js` (comment listing events)

**Interfaces:**
- Consumes: `mergePlayers`, `leaderboard`, `formatGold`, `formatClock` (Task 8).
- Produces: `mountGoldBoard(el: HTMLElement) -> {update(msg), setTotals(stats), show(), hide()}`. `update` merges an `ingame-players` message (and keeps its `clock`) and re-renders if shown; `setTotals` takes `ingame-stats` `stats` for the footer. `show()` slides the card in, keeps it 10 s while it re-sorts live, then slides it out; a second `show()` while it's up restarts the 10 s.
- Trigger: the existing one-shot `{type: "ingame-event", event: "gold-board", at}` (button `data-ingame-event="gold-board"` labelled GOLD BOARD next to TURTLE / LORD; the `at` dedupe in `gameDisplay.js` already applies).

- [ ] **Step 1: Markup and CSS to the artboard.** The card takes the spawn card's spot: `right: 0; top: 260px; width: 378px; height: 522px; background: #f5f8fa`, flex column.
  - Header 56 px purple: GOLD EARNED (Anton 34, white, squeezed, left) and a white chip with the clock (`formatClock`, purple Anton 20).
  - 10 rows, 36 px tall, gap 4, padding 10 px 12 px: rank (purple Anton 19, 20 px wide), 34 px round portrait with a 3 px team ring, then a 32 px bar track (white plate, inset shadow, 10 px slant on the right) holding the team-colour fill (`width: pct%`) and the value (Anton 22, `#111`, right 16 px).
  - Footer 50 px purple: `CAS 27.5K` with a 6×26 blue tick on the left, `CCS 24.1K` with an orange tick on the right (team names from storage, gold from `ingame-stats`).
- [ ] **Step 2: Motion.** Re-sort with FLIP (record each row's top, re-order, animate `translateY(old - new)` to `none`, 300 ms); bar fills animate `scaleX` from the left. In/out: slide from the right edge like the spawn card (`translate`), never opacity.
- [ ] **Step 3: Shared spot.** Showing the gold board hides the spawn card and the other way round (`showSpawn` calls `goldBoard.hide()`, the gold board's `show` calls the spawn card's hide).
- [ ] **Step 4:** Rows with no gold yet stay hidden; with no data at all, `show()` does nothing.
- [ ] **Step 5: Verify** against the artboard with the bot's `--image` run sending to a local relay (or a console `send({...})` from the controller): press GOLD BOARD, the card slides in sorted and matches the artboard; changed gold re-sorts it with rows sliding; it slides out after 10 s; TURTLE while it's up replaces it.
- [ ] **Step 6:** Bump `?v=` on changed modules, commit ("Gold board on the in-game overlay").

---

### Task 10: Item check on gameDisplay.html (artboard "Item check")

Replaces the earlier "live player HUD" toggle: the approved design is ITEM CHECK, shown on the controller's existing ITEM CHECK button. No stored key, no `mirrorWrites` case.

**Files:**
- Create: `frontend/js/itemCheck.js`, `frontend/css/itemCheck.css`
- Modify: `frontend/gameDisplay.html` (panel markup, CSS link, module), `frontend/js/gameDisplay.js` (route `ingame-players`, `ingame-stats` totals, `cam-frame-size`, and `ingame-event` `item-check`), `frontend/js/ingame.js` (comment: item-check is now rendered)

**Interfaces:**
- Consumes: `mergePlayers`, `formatGold`, `formatClock` (Task 8).
- Produces: `mountItemCheck(el) -> {update(msg), setTotals(stats), setCamWidth(px), show()}`. `show()` brings it up for 10 s; a second press restarts the 10 s.
- Trigger: the existing `{type: "ingame-event", event: "item-check", at}` (already sent by the ITEM CHECK button, already deduped by `at`).

- [ ] **Step 1: Markup and CSS to the artboard.** Flush to the bottom edge between the cam frames: `left: 488px; bottom: 0; width: 944px` (the gap at the default 480 px cam width).
  - Centred above: a 44 px purple bar with 18 px slants at both ends, ITEM CHECK (Anton 30, white, squeezed) and a white clock chip (purple Anton 19); 6 px gap below it.
  - Two columns, gap 12. Each: a 34 px team header (team gradient, 14 px slant on the inner end, team name Anton 24 + `27.5K GOLD` Roboto 900 14, both white), then 5 rows of 44 px, gap 4: white plate, inset shadow, 6 px team edge on the outer side, 14 px slant on the inner end; 38 px round portrait in a 2 px team ring, KDA (Anton 22, `#111`, 60 px), gold (Anton 20, purple, 52 px, `formatGold`), and the 6 items (30 px, gap 4) pushed to the inner end. The CCS column is the mirror (`row-reverse`).
  - Empty slots as the empty circle, missing numbers blank (never 0).
- [ ] **Step 2: Fit to the cams.** `setCamWidth(px)` (from `cam-frame-size`, default 480) scales the panel to the gap: `transform: scale(min(1, (1920 - 2 * px - 16) / 944))`, origin bottom centre, so wider cams never cover it.
- [ ] **Step 3: Motion.** In: the purple bar slides up from below the edge, then the rows wipe up (clip-path) top to bottom, 40 ms apart. Out: the reverse. Never opacity.
- [ ] **Step 4: Verify** against the artboard: ITEM CHECK shows it for 10 s with live values and crops; it matches the artboard at the default cam width; with CAM FRAMES at 640 px it shrinks to fit between them.
- [ ] **Step 5:** Bump `?v=`, commit ("Item check on the in-game overlay").

---

### Task 11: Post-game page (`postgame.html#summary` / `#timeline`)

**Files:**
- Create: `frontend/postgame.html`, `frontend/js/postgameDisplay.js`, `frontend/css/postgame.css`
- Modify: `frontend/js/heroStatsApi.js` (`latestTimeline`), `frontend/js/overlayChain.js` (`PAGE_FOR`), `frontend/js/control.js` (`SWITCH_TYPES`), `frontend/js/display.js` and `frontend/js/heroesDisplay.js` (the switch `case` lists that call `goTo(PAGE_FOR[...])`), `frontend/js/obsWebsocket/camSources.js` (`CHAIN_PAGE` regex and `PAGE_OF_TARGET`: no cams), `frontend/controller.html` (SHOW SUMMARY / SHOW GOLD TIMELINE in DRAFT CONTROL), `CLAUDE.md` (page chain section)

**Interfaces:**
- Consumes: `summaryModel`, `finalLead`, `goldLines`, `linePath`, `objectiveRows`, `formatGold`, `formatClock` (Task 8); `getActiveTournamentId` (existing); `mountSponsorSlideshow` (existing).
- Produces: `latestTimeline(tournamentId) -> Promise<row | null>`: `game_timelines?select=*,games(winner)&tournament_id=eq.<t>&status=eq.final&order=ended_at.desc&limit=1`.
- Produces: switch types `show-postgame-summary` → `postgame.html#summary`, `show-postgame-timeline` → `postgame.html#timeline`; `SWITCH_TYPES` keys `summary`, `timeline`.
- Behaviour: like `pause.html`: fixed 1920×1080 stage (`fitStage`), a switch between its two hashes swaps the view in place (`history.replaceState`), any other switch plays its outro through `followSwitch`. On load and on `tournament-stats-changed`, fetch `latestTimeline` for the active tournament. Team names, logos and score come from localStorage (`blue-team-name`, `logo-blue`, `blue-score`, ...). VICTORY / DEFEAT only when `row.games?.winner` is set. Any fetch failure or `summaryModel(row) === null`: the panels stay hidden, nothing else.

- [ ] **Step 1:** Wire the chain (all files listed above) and add the two controller buttons. Verify: from SHOW INGAME, SHOW SUMMARY plays the in-game outro and loads `postgame.html#summary`; SHOW GOLD TIMELINE swaps in place; SHOW CAMS leaves with the postgame outro; OBS cam sources stay hidden on postgame.
- [ ] **Step 1b: Shared look (both artboards).**
  - Background: `Assets/gameProper/events/background-10min.mp4` as a `<video muted loop playsinline autoplay>` filling the stage at `opacity: 0.5` over a solid `#f5f8fa` stage background (the result stays opaque, so OBS shows no greyed edges).
  - Header: team plates 540×108 at `top: 40px`, `left: 150px` / `right: 150px` (logo 140, gradient slanted name Anton 64, pips from `blue-score`/`red-score` and `series-race`); a 38 px chip under each plate at `top: 148px` (VICTORY purple, DEFEAT dark), only when the game's winner is known; league logo 240×140 centred at `top: 24px` (`Assets/gameProper/league-logo.png`, hidden if missing); ribbon 44 px centred at `top: 178px`: dark `POST-GAME` (`POST-GAME · GOLD GROWTH` on `#timeline`) + aliceblue round and game (`round-name` · `GAME <game-number>`).
  - Sponsors: one card per view (positions below) with a dark header bar that shows the current group label and the logos under it, mounted with `mountSponsorSlideshow`.
- [ ] **Step 2: `#summary`** (artboard "Post-game analysis").
  - Player rows: `left: 50px` (CAS) and `right: 50px` (CCS, mirrored), `top: 246px`, 710 px wide, 5 rows of 148 px, gap 12, aliceblue cards. Each row: a 170×148 hero block on the outer side (team colour, 18 px slant), KDA (label + Anton 50, 128 px), GOLD EARNED (label + Anton 42 purple + `NN% OF TEAM GOLD` Roboto 900 12, 156 px), and the items as a 3×2 grid of 50 px circles, gap 8, on the inner side.
  - Hero block: the artboard shows hero art (`object-position: center 14%`, team fade from 50% to the solid team colour at the bottom, hero name Anton 22). That needs the row → hero mapping, which is deferred. Until then the block shows the round portrait crop (108 px, 5 px white ring) centred on the team gradient. Leave a single `heroArt(row)` hook that returns null today.
  - Centre column `left: 780px; top: 246px; width: 360px`, gap 12: GAME TIME card (dark 16 px header bar, `formatClock(duration)` Anton 84); four 88 px stat cards GOLD / KILLS / TOWERS / LORDS (blue value `#2f5f94`, a dark slanted label chip 100 px wide, red value `#9a5d00`, Anton 40); SHARE OF ALL GOLD split bar (team gradients, slanted joint, `goldShare` values); the sponsor card at `top: 900px`, 360×134.
- [ ] **Step 3: `#timeline`** (artboard "Gold growth").
  - Graph card `left: 150px; top: 262px`, 1060×770, aliceblue, padding 22 px 20 px 10 px: header TEAM GOLD OVER GAME TIME (Anton 30) with the CAS/CCS legend, the blue/orange split underline (4 px), then an inline SVG (no chart library): gold axis in 10K steps up to the next 10K above the top gold, time axis every 3 minutes, `linePath` lines, blue area fill, purple 8 px dots on a team's line at each of its lord events, end dots with the final values in Anton 22. The intro draws the lines with a `stroke-dashoffset` wipe.
  - Objective cards `left: 1240px; top: 262px`, two cards of 256 px, gap 18: a 52 px team gradient header with a slanted end and the team name (Anton 32), column heads OBJ / TIME / TEAM GOLD, then 44 px rows from `objectiveRows` (tower icon ink, lord icon purple, inline stroke SVGs; time Anton 22; team gold Anton 22 purple).
  - Sponsor card `left: 1240px; top: 790px`, 530×160.
  - FINAL GOLD LEAD ribbon `left: 1240px; top: 968px`, 530×64: dark label half, then the leading team's gradient with `<TEAM> +<formatGold(diff)>` from `finalLead` (hidden on a tie).
- [ ] **Step 4: Verify** with the final row from Task 6/7: both views show the sample game's values and line up with their artboards side by side; the sponsor cards rotate with the controller's groups and interval; with the network off the page shows nothing and logs no uncaught errors.
- [ ] **Step 5:** Bump `?v=`, update the page chain notes in `CLAUDE.md`, commit ("Post-game summary and gold timeline screens").

---

### Task 12: Review page

**Files:**
- Create: `frontend/review.html`, `frontend/js/review.js`
- Modify: `frontend/js/heroStatsApi.js` (`listTimelines`, `getTimeline`), `frontend/js/postgameDisplay.js` (export the two render functions so `review.js` reuses them), `frontend/index.html` (link)

**Interfaces:**
- Produces: `listTimelines(tournamentId) -> Promise<[{id, started_at, duration_s, partial, games: {winner, blue_team, red_team} | null}]>` (newest first, no `samples`/`final` columns); `getTimeline(id) -> Promise<row>`.
- Produces: `renderSummary(root, row, teams)` and `renderTimeline(root, row, teams)` exported from `postgameDisplay.js`, where `teams = {blue: {name, logo}, red: {name, logo}}` (from localStorage on the overlay, from `row.games` on review).

- [ ] **Step 1:** `review.html` (normal page, not an overlay): tournament picker (`listTournaments`), game list (date, teams when linked, duration, PARTIAL tag), and the selected game rendered with `renderSummary` + `renderTimeline` stacked, plus DOWNLOAD JSON / DOWNLOAD CSV (CSV built from `samples` with the same header as the bot's CSV).
- [ ] **Step 2: Verify:** the sample game from Task 6 shows up, renders the same as `postgame.html`, and both downloads open correctly.
- [ ] **Step 3:** Commit ("Review page for recorded games").

---

### Task 13: Pair side-list rows with panel rows; name pictures (added 2026-12-13)

Spec: "Pairing and names". Files: `backend/player_stats.py`, `backend/ingame_stats_bot.py`,
`backend/tests/test_player_stats.py`, `backend/ingame_samples/config.json` + `truth.json`.

- [ ] Tests first: `match_faces` (synthetic shuffled icons -> the right permutation; two identical
  icons -> None), `PairTracker` (adopts after 3 agreeing reads, keeps the last pairing on None),
  `apply_pairing` (moves k/d/a from list row to panel row, drops k/d/a of an unpaired side),
  `name_picture` (white text on a coloured background with an edge-touching shape -> letters only,
  transparent background), and the sample frame: pairing blue 1,3,5,2,4 / red 5,2,3,1,4.
- [ ] `calibrate-players`: name + face boxes for row 1 of each list (rows 2-5 follow the KDA rows).
- [ ] `PlayerReader`: face/name crops, pairing per side, KDA and name crops sent under the panel row;
  name crops re-sent when a pairing changes.
- [ ] Commit ("Pair side-list players with panel rows; name pictures").

### Task 14: Names on the gold board (added 2026-12-13)

- [ ] Bot: `NameTracker` + `NameOCR` (RapidOCR recogniser), names moved by the pairing, kept in
  the final snapshot; `rapidocr-onnxruntime` in requirements and both launchers (setup version 2).
- [ ] `mergePlayers` keeps the `name` text and the name picture (`namePic`) (test first);
  `leaderboard` passes both on.
- [ ] Gold board row: the name in the bar (text, else the picture); bump `?v=`.
- [ ] Verify live with the fake game stream. Commit ("Player names on the gold board").

## After all tasks

- [ ] Update `CLAUDE.md` (in-game stats bot section: `calibrate-players`, `player_regions`, `ingame-players`, `game_logs/`, `game_timelines`; overlays: item check, gold board, postgame, review) and the launchers' menu text if a calibrate-players option is added.
- [ ] Full test run: `cd backend && python -m unittest discover -s tests -t . -v` and `node --test frontend/tests/*.mjs`, both PASS.
