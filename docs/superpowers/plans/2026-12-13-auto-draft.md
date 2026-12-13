# Auto Draft Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `ingame_stats_bot.py run` reads bans and picks off the MLBB draft screen and fills the controller's 20 draft boxes, only once each hero is locked in.

**Architecture:** A new pure module `backend/draft_reader.py` (matchers, slot mapping, countdown parsing, lock-in tracker, a `DraftReader` that turns frames into messages) is wired into `ingame_stats_bot.py` (new `calibrate-draft` mode, `run` loop). The bot sends `{type: "draft-read", slot, hero}` over WebSocket; a new `frontend/js/draftRead.js` on `controller.html` fills the empty box and fires the same Enter path the operator uses.

**Tech Stack:** Python 3.10, OpenCV, numpy, unittest; vanilla ES modules, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-13-auto-draft-design.md`

## Global Constraints

- Branch `auto-draft` (already created from `postgame-reader`). No new dependencies.
- Slot mapping, on-screen order -> controller ids: blue picks top to bottom `pick-1, 4, 5, 8, 9`; red picks top to bottom `pick-2, 3, 6, 7, 10`; blue bans left to right `ban-1, 3, 5, 8, 10`; red bans **right to left** `ban-2, 4, 6, 7, 9`.
- Bans: `IconMatcher` with wiki hero icons (`PORTRAIT_MIDDLE`, `PORTRAIT_ZOOMS`, `around(..., SEARCH)`), minimum score **0.8** (an empty "?" ban scores ~0.60 as Gloo).
- Picks: card face crop matched against `frontend/Assets/HeroPick/*.png` with `cv2.matchTemplate` `TM_CCOEFF_NORMED`; template 26x24 px, art widths `range(28, 66, 4)`; final only with score >= **0.7** and lead over the runner-up >= **0.1** (measured: 158 ms per card; default-art cards 0.76-0.90 with lead >= 0.14, skins <= 0.66 with lead <= 0.04).
- Countdown: read with the bot's `read_text(crop, "min", templates)`; "00:23" reads as `"00.23"`.
- Message: `{"type": "draft-read", "slot": "<pick-N|ban-N>", "hero": "<icon slug>"}`, WebSocket only, not stored (no `mirrorWrites` case).
- Controller applies it only where `drivesObs()` is true, only into an empty box.
- Frontend: bump `?v=` at every import site of a module you change (CLAUDE.md); `toast.js`, never `alert()`.

## Review Focus

1. One misread countdown digit (e.g. 23 read as 28 for one frame) must not finalize a hovered pick: a jump needs a second higher read to confirm. Test in Task 1.
2. An empty "?" ban icon must never become Gloo (or any hero). Test in Task 2 (`2.png` `ban-8`, `ban-10`, `ban-7`, `ban-9`).
3. Skinned and empty cards must read as nothing, never a wrong hero. Test in Task 2 (truth `null` slots).
4. Bot restarted or relay reconnected mid-draft: finals are resent; a controller box that is already filled is left alone. Test in Task 1 (`messages()`), manual check in Task 4.
5. The same hero read in two slots (a misread): only the first is sent. Test in Task 1.

---

### Task 1: Lock-in logic (pure)

**Files:**
- Create: `backend/draft_reader.py`
- Test: `backend/tests/test_draft_reader.py`

**Interfaces:**
- Produces (in `draft_reader.py`):
  - `BAN_SLOTS: dict[str, str]`: region name -> controller id, `"blue-ban-1".."blue-ban-5"` -> `ban-1, 3, 5, 8, 10`; `"red-ban-1".."red-ban-5"` (red-ban-1 = rightmost) -> `ban-2, 4, 6, 7, 9`.
  - `PICK_SLOTS: dict[str, str]`: `"blue-pick-1".."blue-pick-5"` (top to bottom) -> `pick-1, 4, 5, 8, 9`; `"red-pick-1".."red-pick-5"` -> `pick-2, 3, 6, 7, 10`.
  - Constants `STEADY_READS = 3`, `RESET_JUMP = 2`, `EMPTY_SECONDS = 3.0`.
  - `parse_countdown(text: str | None) -> int | None`: digits only; `"00.23"` -> 23, `"01.00"` -> 60, `"7"` -> 7; `None`, `""`, `"."` or more than 4 digits -> None.
  - `draft_message(slot: str, slug: str) -> dict` -> `{"type": "draft-read", "slot": slot, "hero": slug}`.
  - `class DraftTracker(read_picks: Callable[[object, list[str]], dict[str, str | None]])`
    - `feed(bans: dict[str, str | None], countdown: int | None, now: float, before: object) -> list[tuple[str, str]]`: new finals, `(controller slot, slug)`. `bans` is keyed by controller ban id; `before` is opaque (the bot passes the previous frame).
    - `finals: dict[str, str]`, `messages() -> list[dict]` (one `draft_message` per final, for resend).

Rules `feed` applies, in this order:
1. **New draft:** if every ban (bans are read every frame; picks are not) reads None continuously for `EMPTY_SECONDS`, clear finals, ban streaks, countdown state and any pending jump.
2. **Bans:** a ban slot not yet final whose read is the same slug `STEADY_READS` feeds in a row becomes final.
3. **Countdown:** None -> ignored. With no `last` yet, set `last`. A value `> last + RESET_JUMP` with no pending jump starts one: keep `held = before`, `pending = value`. While pending, the next readable value also `> last + RESET_JUMP` confirms it: call `read_picks(held, [unfinal pick ids])`, every non-None slug is final, `last = value`; a value `<= last + RESET_JUMP` cancels the jump (misread) and sets `last = value`. Without a pending jump, a readable value sets `last`.
4. A slug already final in another slot is never made final again (skipped, not an error).

- [ ] **Step 1: Write the failing tests** in `backend/tests/test_draft_reader.py`, class `TrackerTest` and `ParseTest`:
  - `test_parse_countdown`: the five cases above.
  - `test_ban_final_after_steady_reads`: feed `{"ban-1": "masha"}` (others None) twice -> `[]`; third -> `[("ban-1", "masha")]`; fourth -> `[]`.
  - `test_ban_flicker_restarts_streak`: masha, masha, None, masha, masha -> `[]` after each; one more masha -> final.
  - `test_pick_final_on_confirmed_jump`: fake `read_picks = lambda f, slots: {"pick-1": "hirara"} if f == "B" else {"pick-1": "atlas"}`; feed countdowns 12 (`before="X"`), 11 (`"A"`), 30 (`"B"`) -> `[]`; 29 (`"C"`) -> `[("pick-1", "hirara")]`: picks are read from the `before` passed with the read that started the jump.
  - `test_single_misread_jump_ignored`: 23, 28, 22, 21 -> no call to `read_picks` (assert via a list the fake appends to), no finals.
  - `test_unreadable_frames_skipped`: countdowns 5 (`"a"`), None (`"b"`), None (`"c"`), 30 (`"d"`), 29 (`"e"`) -> the pick is final after the 29, and the fake was called once, with `"d"`.
  - `test_duplicate_hero_skipped`: ban-1 final masha; later steady masha on ban-2 -> never final.
  - `test_new_draft_forgets`: ban-1 final; feed all-None bans at `now` = 10.0 then 13.1 -> `finals == {}`, and masha on ban-1 three times again -> final again.
  - `test_messages_resend`: after a ban and a pick final, `messages()` equals the two `draft_message` dicts.

- [ ] **Step 2: Run, expect FAIL** (`ModuleNotFoundError: draft_reader`)
  Run: `cd backend && .stats-venv-mac/bin/python -m unittest tests.test_draft_reader -v`

- [ ] **Step 3: Implement** the constants, `parse_countdown`, `draft_message`, `DraftTracker` in `backend/draft_reader.py`. Module docstring in the style of `icon_match.py` (what it reads, that it is pure, the samples folder).

- [ ] **Step 4: Run, expect PASS** (same command).

- [ ] **Step 5: Commit**
```bash
git add backend/draft_reader.py backend/tests/test_draft_reader.py
git commit -m "Draft reader: lock-in tracker (steady bans, picks on a confirmed countdown jump)"
```

### Task 2: Matchers on real frames

**Files:**
- Modify: `backend/draft_reader.py`
- Already there: `backend/draft_samples/1.png` (end of draft), `2.png`, `3.png` (mid-ban), all 1920x1200
- Create: `backend/draft_samples/config.json`, `backend/draft_samples/truth.json`
- Test: `backend/tests/test_draft_reader.py`

**Interfaces:**
- Consumes: Task 1's `BAN_SLOTS`, `PICK_SLOTS`, `DraftTracker`, `draft_message`, `parse_countdown`; `icon_match.IconMatcher`, `around`, `SEARCH`, `load_icons`, `PORTRAIT_MIDDLE`, `PORTRAIT_ZOOMS`.
- Produces:
  - Constants `BAN_MIN_SCORE = 0.8`, `PICK_MIN_SCORE = 0.7`, `PICK_MIN_LEAD = 0.1`, `ART_TEMPLATE = (26, 24)`, `ART_WIDTHS = range(28, 66, 4)`.
  - `art_slug(stem: str) -> str`: `{"change": "chang-e", "x.borg": "x-borg", "yuzhong": "yu-zhong"}`, else `"_"` -> `"-"` (matches `frontend/Assets/icons/heroes` names).
  - `load_art(folder: str) -> dict[str, np.ndarray]`: `{art_slug(stem): BGR}`.
  - `class ArtMatcher(arts: dict)`: pre-resizes every art to each width in `ART_WIDTHS` once; `match(crop_bgr) -> tuple[str | None, float]` resizes the crop to `ART_TEMPLATE`, takes each hero's best score over its widths, returns the slug only when score >= `PICK_MIN_SCORE` and lead >= `PICK_MIN_LEAD`.
  - `read_bans(frame, boxes: dict[str, tuple], heroes: IconMatcher) -> dict[str, str | None]` keyed by controller ban id.
  - `read_picks(frame, boxes, art: ArtMatcher, slots: list[str]) -> dict[str, str | None]` for the given controller pick ids only.
  - `class DraftReader(boxes: Callable[[np.ndarray], dict[str, tuple]], heroes: IconMatcher, art: ArtMatcher, read_countdown: Callable[[np.ndarray], int | None])`: `feed(frame, now) -> list[dict]` (new `draft-read` messages; keeps the previous frame and passes it as `before`), `messages() -> list[dict]`, `tracker: DraftTracker`. Region names in `boxes`: the keys of `BAN_SLOTS`, `PICK_SLOTS`, plus `"countdown"`.

Sample boxes for `config.json` (`{"<file>": {"<region>": [x, y, w, h]}}`, same for all three files; measured on these frames):
- blue bans, centres x `68, 178, 288, 398, 508`; red-ban-1..5 centres x `1850, 1740, 1630, 1520, 1410`; each box `[cx - 36, 8, 72, 72]`.
- card tops y `185, 357, 530, 702, 875` (row 1..5); blue-pick-r `[60, y + 15, 130, 120]`; red-pick-r `[1730, y + 15, 130, 120]`.
- countdown `[880, 58, 160, 58]`.

`truth.json` (`{"<file>": {"bans": {id: slug|null}, "picks": {id: slug|null}, "countdown": int|null}}`; omit `countdown` for `1.png`, it has no timer):
- `1.png` bans: ban-1 esmeralda, ban-3 carmilla, ban-5 marcel, ban-8 nolan, ban-10 zhuxin, ban-2 masha, ban-4 kalea, ban-6 freya, ban-7 lesley, ban-9 paquito. Picks: pick-1 hirara, pick-4 atlas, pick-5 selena, pick-3 lunox; the other six null (skins).
- `2.png` bans: ban-1 esmeralda, ban-3 carmilla, ban-5 marcel, ban-2 masha, ban-4 kalea, ban-6 freya; ban-8, ban-10, ban-7, ban-9 null. Picks: pick-1 hirara, pick-4 atlas, pick-5 selena, pick-3 lunox; others null. Countdown 23.
- `3.png` bans: as `1.png`'s but ban-10 null. Picks as `2.png`. Countdown null (big red "3").

- [ ] **Step 1: Add `config.json` and `truth.json`.**

- [ ] **Step 2: Write the failing tests**, class `SamplesTest`, skipped when `frontend/Assets/icons/heroes` is missing (like `test_icon_match.py`); matchers built once in `setUpClass`:
  - `test_bans_match_truth`: `read_bans` on each sample == truth `bans`.
  - `test_picks_match_truth`: `read_picks` with all 10 ids == truth `picks`.
  - `test_countdown`: `parse_countdown(read_text(crop, "min", load_templates())[0])` from `ingame_stats_bot` == truth `countdown` for `2.png` and `3.png`.
  - `test_reader_sends_steady_bans`: `DraftReader` fed `2.png` three times -> the six `draft_message`s for the truth bans (any order), and nothing on a fourth feed.
  - `test_art_slug`: `change`, `x.borg`, `yuzhong`, `luo_yi` -> `chang-e`, `x-borg`, `yu-zhong`, `luo-yi`; and every `load_art` slug is a file in `frontend/Assets/icons/heroes`.

- [ ] **Step 3: Run, expect FAIL** (`ImportError: cannot import name 'read_bans'`).
  Run: `cd backend && .stats-venv-mac/bin/python -m unittest tests.test_draft_reader -v`

- [ ] **Step 4: Implement** the Produces list above. `read_bans` uses `heroes.match(around(frame, box), pad=SEARCH)` and keeps the slug only when score >= `BAN_MIN_SCORE`.

- [ ] **Step 5: Run, expect PASS.** If a truth slot fails, print the scores and report back rather than editing truth or thresholds to fit.

- [ ] **Step 6: Measure.** Print the time of `read_bans` (10 boxes) and `read_picks` (10 ids) on `1.png`. Expected about 1.6 s for picks; picks are only read once per countdown reset, so this is fine. Write both numbers in the commit message.

- [ ] **Step 7: Commit**
```bash
git add backend/draft_reader.py backend/draft_samples backend/tests/test_draft_reader.py
git commit -m "Draft reader: bans by wiki icon, picks by draft art, on three sample frames"
```

### Task 3: Bot wiring and launchers

**Files:**
- Modify: `backend/ingame_stats_bot.py` (new `cmd_calibrate_draft`, `draft_reader_for(cfg, templates)`, `cmd_run`, `main`)
- Modify: `Start-Stats-Reader.bat`, `Start-Stats-Reader.command`

**Interfaces:**
- Consumes: Task 2's `DraftReader`, `ArtMatcher`, `load_art`, `BAN_SLOTS`, `PICK_SLOTS`, `parse_countdown`; the bot's `zoom_area`, `box_in_area`, `scaled_regions`, `read_text`, `crop`, `save_config`, `Source`, `pick_window`, `looks_blank`; `player_stats.grid_rows(first, last_anchor, anchor, rows)`.
- Produces: config key `draft_regions` (`{region: {"box": [x, y, w, h]}}` in `frame_size` pixels, like `postgame_regions`); CLI `python ingame_stats_bot.py calibrate-draft [--image] [--window]`; `draft_reader_for(cfg, templates) -> DraftReader | None` (None without `draft_regions` or without the hero icons/art folders).

- [ ] **Step 1: `cmd_calibrate_draft(args)`**, structured like `cmd_calibrate_postgame` (same capture, prints, final preview window). Steps, each `zoom_area` then `box_in_area`:
  - blue ban row: "blue ban 1 (leftmost)", "blue ban 5 (rightmost)"; red ban row: "red ban 1 (RIGHTMOST)", "red ban 5 (leftmost)". Box the round icon tightly.
  - blue picks column: "blue pick 1 card: the face only (not flag, spell or name)", "blue pick 5 card: same part"; red the same.
  - countdown: "the white 00:23 timer, with room on both sides".
  - Rows 2-4 from `grid_rows({"x": first}, last, "x", rows=5)`. Save as `draft_regions` with the same `frame_size` scaling as `cmd_calibrate_postgame`.

- [ ] **Step 2: `draft_reader_for(cfg, templates)`**: builds the hero `IconMatcher` (as `postgame_reader` does), `ArtMatcher(load_art(<frontend>/Assets/HeroPick))`, boxes via `scaled_regions({**cfg, "regions": cfg["draft_regions"]}, frame)`, and `read_countdown = lambda c: parse_countdown(read_text(c, "min", templates)[0])`.

- [ ] **Step 3: `cmd_run`**:
  - Start when `regions` **or** `draft_regions` is calibrated (message: "Run calibrate or calibrate-draft first.").
  - Build `draft = draft_reader_for(cfg, templates)`; print "Reading the draft screen." when set.
  - Each frame, when `draft` and (`not players` or `players.clock_read is None`): send every message from `draft.feed(frame, time.time())` and print `HH:MM:SS  draft: <slot> = <hero>`.
  - `on_connect`: also resend `draft.messages()`.
  - `--debug`: add the draft boxes to the `icons` list.
  - `--image` without `--debug` (the 3-read sample mode): also print `json.dumps(draft.messages())`.

- [ ] **Step 4: `main`**: register `calibrate-draft` with `common(...)`, help "mark the draft screen's ban icons, pick cards and countdown".

- [ ] **Step 5: Launchers.** `.bat`: add `8  Set up the draft boxes  - auto-fill picks and bans from the draft screen` (Quit becomes 9), a `:calibrate_draft` block like `:calibrate_postgame` with 4 short instruction lines (have a draft on screen with bans and some picks showing; drag to zoom, box, Enter; red bans count from the right; box only the face on pick cards). `.command`: same as option 9, Quit becomes 10.

- [ ] **Step 6: Verify on a sample.** Write the sample boxes into a scratch config via a 5-line script (the real config is the operator's: don't overwrite `backend/ingame_stats_config.json`; set `CONFIG_PATH` on the module in the script), then call `cmd_run` with `--image draft_samples/2.png --dry-run`. Expected: the six ban `draft-read` messages printed. Also `python ingame_stats_bot.py calibrate-draft --help` exits 0.

- [ ] **Step 7: Run all bot tests.** `cd backend && .stats-venv-mac/bin/python -m unittest discover -s tests -t . -v`, expect all PASS.

- [ ] **Step 8: Commit**
```bash
git add backend/ingame_stats_bot.py Start-Stats-Reader.bat Start-Stats-Reader.command
git commit -m "Stats reader: calibrate-draft and draft-read messages from the draft screen"
```

### Task 4: Controller fills the boxes

**Files:**
- Create: `frontend/js/draftRead.js`
- Modify: `frontend/controller.html` (one `<script type="module" src="js/draftRead.js?v=1">` next to `js/control.js`)
- Test: `frontend/tests/heroPickArt.test.mjs`
- Modify: `CLAUDE.md` (Commands: `calibrate-draft` and the new menu options; Architecture: a short "Auto draft" paragraph; the test list), `backend/ingame_stats_bot.py` docstring if it lists modes

**Interfaces:**
- Consumes: `onMessage` from `./websocketClient.js?v=2`, `drivesObs` from `./obsWebsocket/obsClient.js?v=2`, `heroPick(slug) -> {name, img} | null` from `./heroPickArt.js?v=1`, the `draft-read` message from Task 3.

- [ ] **Step 1: Write the failing test** `frontend/tests/heroPickArt.test.mjs`: `test("every icon slug names a hero in hero.js")`. For each slug in `HERO_ICONS` (`iconManifest.js`), `heroPick(slug).name.toLowerCase()` is one of the `name: "..."` values parsed (regex) from `frontend/js/hero.js` source, lowercased (hero.js can't be imported in node: it touches the DOM).

- [ ] **Step 2: Run.** `node --test frontend/tests/heroPickArt.test.mjs`. If it passes already, keep it as a guard. If some names fail, fix `NAME` in `heroPickArt.js`, and bump its `?v=` at every import site (`mvpCore.js`, `mvpController.js`, `postgameRender.js`, and the new `draftRead.js`), which in turn means bumping those modules' own import sites.

- [ ] **Step 3: Implement `draftRead.js`**: on a WebSocket message with `type === "draft-read"`, do nothing unless `drivesObs()`, `slot` matches `/^(pick|ban)-([1-9]|10)$/`, `heroPick(hero)` is not null and `#<slot>` is empty after trim. Then set the input's value to the hero name and dispatch `new KeyboardEvent("keydown", { key: "Enter", bubbles: true })` on it: `control.js` saves and sends it, `draftGuard` refuses a hero already used, and `autocomplete.js` does nothing with no suggestion highlighted. Header comment: what sends it, why only the OBS controller, why only empty boxes.

- [ ] **Step 4: Manual check.** `cd backend/server && uvicorn server:app --port 8080`; open `controller.html?room=t1` and `display.html?room=t1`; from a Python shell, send `{"type":"draft-read","slot":"pick-4","hero":"atlas"}` to `ws://localhost:8080/ws/t1` (`websocket-client` is installed). Expect: controller PLAYER TWO (blue) reads Atlas, display shows Atlas with its lock-in. Send it again with the box filled: nothing changes. Send `hero: "atlas"` to `pick-6`: refused (red flash). Untick THIS CONTROLLER RUNS OBS: a new read is ignored.

- [ ] **Step 5: Run all frontend tests.** `node --test frontend/tests/*.mjs`, expect all PASS.

- [ ] **Step 6: Commit**
```bash
git add frontend/js/draftRead.js frontend/controller.html frontend/tests/heroPickArt.test.mjs CLAUDE.md
git commit -m "Controller: fill empty draft boxes from the bot's draft-read messages"
```
