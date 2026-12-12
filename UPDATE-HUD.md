# UPDATE-HUD

Progress log for `docs/superpowers/plans/2026-12-13-player-stats-hud.md` (player stats HUD, timeline, post-game screens).
Branch `gdxaa`, one commit per task.

Python tests: `cd backend && .stats-venv-mac/bin/python -m unittest discover -s tests -t . -v`
JS tests: `node --test frontend/tests/*.mjs`

## Task 0: Data gathering (manual)

- Skipped for now (user: no players available for a live game). Every check below that needs real frames
  (`backend/ingame_samples/*.png` + `truth.json`) is listed under "Not tested yet" in its task.
- `backend/game_logs/` is added to `.gitignore` in Task 5.

## Task 1: KDA and clock parsing, `/` and `:` glyphs

- Step 1 - Done (tests written)
- Step 2 - Done (failed as expected: `No module named 'player_stats'`)
- Step 3 - Done
- Step 4 - Done (3 tests pass)
- Step 5 - Done. Checked with a synthetic frame (digits drawn into the calibrated boxes) instead of a sample frame:
  `run --image <synthetic> --dry-run` prints exactly the same output before and after the change.
  `slash_*.png` / `colon_*.png` load as `/` and `:`.
- Step 6 - Not tested yet (unsuccessful: no sample frames). Cut `/` and `:` templates with `templates --image` once Task 0 frames exist.
- Step 7 - Done (commit)

Concerns:
- The reader splits a number into blobs; a colon is two separate dots, and `segment()` keeps only the lower one as a
  `.`. So the clock is read as `09.02`, never `09:02`, and a `:` template will never be matched. I made
  `parse_clock` accept `.` or `:`. A `:` template is harmless but unused.
- A slanted `/` in the KDA font may touch its neighbours; `split_touching` cuts by expected width and could cut it
  badly. Only real frames will tell.

Questions:
- None yet.

## Task 2: Grid calibration for player regions

- Step 1 - Done
- Step 2 - Done (failed as expected: `cannot import name 'grid_rows'`)
- Step 3 - Done
- Step 4 - Done (5 tests pass, including `test_scaled_player_regions`, Review Focus 1)
- Step 5 - Done (`calibrate-players`: 28 drags/prompts)
- Step 6 - Partly tested. Not run by hand on a real frame (no samples, and it's an interactive OpenCV window).
  Smoke-run headless instead: scripted box drags on a synthetic 1920x1080 frame against a config calibrated at
  960x540. It saved 91 player boxes, kept the top-bar `regions` and `frame_size`, and the boxes scale back to the
  dragged pixels exactly.
- Step 7 - Done (commit)

Concerns:
- The plan says "all 110 boxes"; the real count is 91 (clock + 10 rows x [portrait, gold, kda, 6 items]).
- Both region sets share one `frame_size`. If `calibrate-players` runs at a different window size than the top-bar
  `calibrate`, the player boxes are converted into the top bar's calibration pixels so both still scale right.
  The other way round (re-running `calibrate` at a new size) rewrites `frame_size` and would shift the player
  boxes: re-run `calibrate-players` after any `calibrate` at a new window size.

Questions:
- Should the launchers' menus (`Start-Stats-Reader.bat` / `.command`) get a "calibrate players" option? I plan to
  add it in the "After all tasks" step unless you say no.

## Task 3: Icon crops, empty slots, crop change tracking, gold check

- Step 1 - Done
- Step 2 - Done (failed as expected: `cannot import name 'icon_crop'`)
- Step 3 - Done
- Step 4 - Done (11 pass)
- Step 5 - Not tested yet (unsuccessful: no sample frames). `test_sample_frames` is written and skips itself until
  `backend/ingame_samples/truth.json` exists; it then checks `is_empty_slot` against `empty_items` for every row.
  `EMPTY_BRIGHTNESS` (40) is untuned until then. It expects `truth.json` keyed by frame filename:
  `{"02_midgame.png": {"clock": 542, "blue-1": {"gold": 5130, "k": 2, "d": 1, "a": 3, "empty_items": [5, 6]}}}`.
- Step 6 - Done (commit)

Changes from the plan:
- Crops are WebP (`data:image/webp`), not PNG. Measured 48 px crops: PNG ~6-10 KB each, so 70 crops (10 portraits + 60
  items) came to 420-720 KB per full snapshot, over the spec's ~300 KB. WebP (quality 85, alpha kept) is ~0.6-0.9 KB
  each, ~70 KB per snapshot. OBS's browser (Chromium) shows WebP with alpha.

Concerns:
- `CHANGE_DIFF` (12) and `CROP_AGREE` (3) are untuned too: a slow cooldown sweep that looks the same for 3 reads (~3 s at
  the 1/s crop rate) would be accepted as a new crop, then replaced again when the cooldown ends.

## Task 4: Reading players in `run`, the `ingame-players` message

- Step 1 - Done (plus a small `player_values` test)
- Step 2 - Done (failed as expected: `cannot import name 'players_message'`)
- Step 3 - Done. The reading lives in a `PlayerReader` class in the bot so `cmd_run` only gains a few lines.
  `--debug` draws player number boxes like the top-bar ones and icons as thin outlines.
- Step 4 - Done (13 pass, 1 skipped)
- Step 5 - Partly tested (no sample frames). Synthetic end-to-end instead: templates rendered from an OpenCV font and a
  1920x1080 frame with known values drawn into a full player grid, then `run --image --dry-run`:
  clock `09.02` -> 542, all 10 KDAs, 8/10 golds, 70 crops (empty slots `null`) in one full `ingame-players` message.
  The 2 unread golds are the synthetic font's touching digits ("4344", "6476"), and they stay unknown, not 0.
  A config without `player_regions` prints only `ingame-stats`, as before.
- Step 6 - Done (commit)

Concerns:
- Row golds and the top-bar gold are read in the same frame but confirmed on different schedules; the 3% / 100 gold
  tolerance should absorb that, but a team fight with fast gold changes could drop a few frames of row golds.
- The bot now reads ~22 more number boxes per frame. At 4 fps that should be fine on CPU, but it isn't measured on the
  real device.

## Task 5: Game recorder

- Step 1 - Done (8 tests, including `test_starts_mid_game_as_partial` and `test_resume_same_game_after_restart`, Review Focus 2 and 3)
- Step 2 - Done (failed as expected: `No module named 'game_recorder'`)
- Step 3 - Done. Files are written to a temp file and swapped in, so a crash mid-write never leaves a broken JSON.
- Step 4 - Done (all pass)
- Step 5 - Done (`--log-dir`, prints `Game started` / `Game ended (mm:ss)`)
- Step 6 - Done on a synthetic frame: `run --image <synthetic> --dry-run` made one JSON (`live`, `partial: true`) and one CSV
  in `backend/game_logs/`. To make this possible I added `GameRecorder.flush()`, called when `run` stops (end of a still image
  or Ctrl+C): without it the first write only happens after 60 s, so a 3-frame `--image` run writes nothing.
- `backend/game_logs/` added to `.gitignore` (Task 0, Step 5).
- Step 7 - Done (commit)

Concerns:
- If a tactical/technical pause screen covers the clock for more than 10 s, the recorder ends the game; when the clock comes back
  it starts a second, `partial` game. The spec assumes the clock stays visible (frozen) during a pause. Task 0's pause frame will tell.
- Resume only looks at the newest file in `game_logs/`, and only if it was written within 2 minutes. A restart more than ~2 min after
  the last write (the file is rewritten every 60 s) starts a new partial game instead.
- Towers/lords that fall while the bot is down are not logged as events (the first frame after a restart is the new baseline).

## Task 6: Supabase table, client and upload retry

- Step 1 - Done (written, NOT run): `backend/sql/game_timelines.sql`. Checked the live project: `tournaments.id` is uuid,
  `games.id` is an integer, so `game_id` is `bigint`. Added an index on `(tournament_id, ended_at desc)` for the post-game
  and review queries. **You need to run it in the Supabase SQL editor.**
- Step 2 - Done (plus a background-thread test: only the newest row per game is sent; it fails if that dedupe is removed)
- Step 3 - Done (failed as expected: `No module named 'supabase_client'`)
- Step 4 - Done
- Step 5 - Done (3 pass, including `test_failed_upload_is_retried_on_next_success`, Review Focus 4)
- Step 6 - Done. `run` uploads unless `--dry-run`, retries pending final games at start, and waits up to 10 s for queued
  uploads on exit.
- Step 7 - Not tested yet (unsuccessful: the table doesn't exist until you run the SQL). What I could check:
  `active_tournament_id()` returns the active tournament, and a full non-dry run on a synthetic frame wrote the local
  JSON/CSV, tried the upload, got `404 PGRST205` (table missing), kept the file `uploaded: false` and logged one line
  without stopping. To test after the SQL: run `run --image <frame>` for ~70 s, a `live` row appears; Wi-Fi off still writes
  the file; Wi-Fi back on uploads it at the next push.
- Step 8 - Done (commit)

Changes from the plan:
- The active tournament is polled every 30 s on a background thread, and the recorder reads that cached value.
  Calling Supabase from the read loop (as the plan wires it) would freeze reading for up to 8 s each minute while offline.
- The recorder writes game files while holding the uploader's lock, and the uploader marks a file `uploaded: true` only if
  it still holds the exact row that was sent, so the upload thread can never overwrite newer data with an older copy.

Concerns:
- Only `final` games are retried from disk. A `live` game whose bot crashed and never resumed stays local only
  (the plan's rule). Its JSON is still in `game_logs/`.

## Task 7: Link timelines to logged games (controller)

- Step 1 - Done. `logGame` returns the new row; `linkLatestTimeline` patches the newest unlinked final timeline (ended in the
  last 15 min). A link failure only logs to the console; the GAME LOGGED toast is unchanged.
  `?v=` bumped: `heroStatsApi.js` v3 (both import sites), `heroStatsController.js` v3, `heroStatsDisplay.js` v6.
- Step 2 - Not tested yet (unsuccessful: needs the `game_timelines` table from Task 6 and a final row). To test: after a
  sample game, fill 10 picks, press +1: the newest timeline gets the new `game_id`; press -1: it goes back to null.
- Step 3 - Done (`node --test frontend/tests/*.mjs`: 36/36 pass)
- Step 4 - Done (commit)

Concerns:
- If +1 is pressed more than 15 minutes after the game ended (long post-game break), the timeline is not linked and the
  post-game screen shows no VICTORY/DEFEAT chip. If that's common, widen the window.
- `logGame` now uses `return=representation`, which needs the `games` select policy (it exists: games are readable).

## Task 8: Shared frontend core

- Step 1 - Done (plus a `ROW_KEYS` test)
- Step 2 - Done (failed as expected: module not found)
- Step 3 - Done (`frontend/js/playerStatsCore.js`)
- Step 4 - Done (`node --test frontend/tests/*.mjs`: 44/44 pass, including the two Review Focus 5 tests)
- Step 5 - Done (CLAUDE.md test list, commit)

## Task 9: Gold board on gameDisplay.html

- Step 1 - Done (`js/goldBoard.js`, `css/goldBoard.css`, markup in `gameDisplay.html`, Roboto 700/900 link added; the page had
  no Google Fonts link before)
- Step 2 - Done (FLIP re-sort with `translate`, bar fills `scaleX` with a CSS transition, slide in/out from the right edge)
- Step 3 - Done (GOLD BOARD hides the spawn card and TURTLE/LORD hides the gold board)
- Step 4 - Done (rows without gold stay hidden; with no data the button does nothing)
- Step 5 - Done in Chrome (local server, messages sent over BroadcastChannel with the artboard's values and fake portrait
  crops): it slides in sorted and matches the artboard's layout (header + clock chip, 10 ranked rows with team bars and ring
  portraits, CAS/CCS footer totals); a gold change re-sorts it with every row sliding; it hides after 10 s; TURTLE replaces it
  and GOLD BOARD replaces the spawn card; GOLD BOARD with no data shows nothing; nothing lands in localStorage. No console
  errors except the missing relay. Not tested with the real bot (no sample frames).
- Step 6 - Done (`gameDisplay.js` v33, `goldBoard.js` v1, `goldBoard.css` v1, `ingame.js` v4; commit)

Concerns:
- Both cards sit in the same spot; when one replaces the other, the gold board slides in over the spawn card while it slides out
  (gold board on top). If you'd rather have one finish leaving first, say so.
- Team names in the footer are read from localStorage when the board renders (kept current by the state mirror).

## Task 10: Item check on gameDisplay.html

- Step 1 - Done (`js/itemCheck.js`, `css/itemCheck.css`; classes use an `itc-` prefix because `.ic` is already the icon class).
  The artboard's ITEM CHECK bar is an empty placeholder, so the bar follows the plan's text (44 px purple, 18 px slants,
  ITEM CHECK + white clock chip).
- Step 2 - Done (`setCamWidth` from `cam-frame-size`, on load and on change)
- Step 3 - Done (bar slides up from below the edge, rows wipe up with clip-path 40 ms apart; out is the reverse)
- Step 4 - Done in Chrome with the artboard's values and fake crops. First run was unsuccessful: only row 1 rendered
  (an operator-precedence bug in the row markup). Fixed and re-tested: all 10 rows match the artboard's layout, empty
  slots show the empty circle, an unread KDA stays blank, it hides after 10 s, and at 640 px cams it scales to 0.66 and
  sits between the frames (8 px gap each side). Not tested with the real bot.
- Step 5 - Done (`gameDisplay.js` v34, `itemCheck.js` v1, `itemCheck.css` v1, `ingame.js` v5; commit)

Concerns:
- The panel shrinks for wide cams even when CAM FRAMES is off (the plan ties it to the width setting only).
- With the gold board and item check both up, they don't overlap (right edge vs bottom centre).

## Task 11: Post-game page (`postgame.html#summary` / `#timeline`)

- Step 1 - Done (chain: `PAGE_FOR`, `SWITCH_TYPES`, the `display.js` / `heroesDisplay.js` case lists, `camSources.js`
  `CHAIN_PAGE` + `PAGE_OF_TARGET`, SHOW SUMMARY / SHOW GOLD TIMELINE buttons). Tested in Chrome as the draft source:
  SHOW INGAME page -> SHOW SUMMARY plays the in-game outro and loads `postgame.html#summary`; SHOW GOLD TIMELINE swaps in
  place (same document, hash updated); SHOW CAMS leaves with the post-game outro; also cams -> timeline, timeline -> draft
  and draft -> summary. The controller buttons send `show-postgame-summary` / `show-postgame-timeline`. OBS cam sources:
  postgame maps to its own page name and never reports cams, so they stay hidden (not tested against a live OBS).
- Step 1b - Done (background video, plates with pips, VICTORY/DEFEAT chips, league logo, ribbon, sponsor cards)
- Step 2 - Done (`#summary`; the hero block shows the round portrait crop; `heroArt(row)` returns null for now)
- Step 3 - Done (`#timeline`; SVG graph with a `stroke-dashoffset` intro, objective lists capped at 10 rows, FINAL GOLD LEAD)
- Step 4 - Done with a simulated game: the real `GameRecorder` run over a fake 21-minute game (real WebP crops, 12 tower/lord
  events), served to the page by stubbing `fetch`. Both views line up with their artboards; the sponsor cards rotate with the
  controller's groups. With the real Supabase (table missing) the page shows only the header, no data panels, and logs one
  console warning, no uncaught errors. Not tested with a real recorded game (needs Task 0 + the SQL).
- Step 5 - Done (`overlayChain.js` v4 and every importer bumped: `display.js` v29, `heroesDisplay.js` v50, `camsDisplay.js` v21,
  `gameDisplay.js` v35, `pauseDisplay.js` v2; `heroStatsApi.js` v4, `heroStatsController.js` v4, `heroStatsDisplay.js` v7,
  `control.js` v19, `camSources.js` v4; CLAUDE.md page chain notes; commit)

Changes from the plan:
- The render functions live in `js/postgameRender.js` (not exported from `postgameDisplay.js`), so `review.html` can use them
  without running the overlay page's code (state mirror, stage fitting, Supabase fetches, switch handling).

Concerns:
- `Assets/gameProper/events/background-10min.mp4` is in `.gitignore`, so it isn't deployed to Vercel. There the page shows
  the plain `#f5f8fa` background. Commit the video (or host it) if the deployed overlay should have it.
- `postgame.html` is opaque full-screen, unlike every other overlay (CLAUDE.md: "No overlay page paints a full-screen
  background"). The plan and spec ask for it, so I followed them and noted the exception in CLAUDE.md.
- The page shows the newest final game of the active tournament. If SHOW SUMMARY is pressed before the bot's final upload
  arrives (~10 s after the victory screen, plus the upload), it shows the previous game until `tournament-stats-changed`
  (sent when +1 is pressed) or a reload.

Questions:
- Should postgame refetch every ~15 s while it's on screen, so it picks up the game that just ended without +1 or a reload?

## Task 12: Review page (`review.html`)

- Step 1 - Done (tournament picker with the active one selected, game list with date, teams when linked, duration and
  PARTIAL / LIVE tags, the summary and timeline panels stacked and scaled to the column, DOWNLOAD JSON / DOWNLOAD CSV,
  link on `index.html`)
- Step 2 - Done with the simulated game from Task 11, not tested with a real recorded game. The `game_timelines` table
  doesn't exist yet, so "the sample game from Task 6" can't be listed. Checked in Chrome:
  - The real tournaments load (active one selected). With the table missing, the list shows the error text, nothing else.
  - With stubbed rows: a game renders like `postgame.html`; a live/partial game shows "No final snapshot" and hides the panels.
  - Both downloads fire (`game_<id>.json`, `game_<id>.csv`). The CSV header is identical to the bot's `CSV_HEADER`
    (compared in code) and covered by a new JS test (45/45 pass).
  - Fixed a race I found while testing: switching tournaments quickly could add an older answer to the newer list.
- Step 3 - Done (commit)

Changes from the plan:
- The render functions come from `js/postgameRender.js` (see Task 11), not `postgameDisplay.js`.
- `timelineCsv` + `CSV_HEADER` live in `js/playerStatsCore.js` (tested), not in `review.js`.

Questions:
- None new. Please run `backend/sql/game_timelines.sql` in Supabase; then a real game can be checked end to end.

## After all tasks

- Launchers - Done: "Set up the player boxes" runs `calibrate-players` (menu 6 in `Start-Stats-Reader.command`, 5 in
  `Start-Stats-Reader.bat`; Quit moved to the last number). It refuses until the top bar boxes exist (choice 1), since
  it reuses that window and frame size. Not tested: `bash -n` passes for the .command, but I couldn't run the .bat (no Windows).
- CLAUDE.md - Done (bot commands, player boxes, `ingame-players`, gold board, item check, game_logs, `game_timelines`,
  postgame, review).
- Full test run - Done: Python 26 tests OK (1 skipped: needs `backend/ingame_samples/truth.json` from Task 0),
  JS 45/45 pass.

What you need to do before a real game:
1. Run `backend/sql/game_timelines.sql` in the Supabase SQL editor (project `mlbb-stream-overlays`).
2. Task 0 (skipped): record real frames, check the reader against them, cut `slash_` / `colon_` templates and
   real-digit templates from your HUD, and fill `backend/ingame_samples/truth.json`.
3. Calibrate the player boxes once on the stream PC (launcher choice 5 on Windows / 6 on Mac).

## Final review (self-review)

- Fixed: image URLs (portraits, items) from a Supabase row or an `ingame-players` message went into inline styles
  unchecked. The table can be written with the public key, so a vandal could have put any web image on stream. Now only
  the bot's own `data:image/...;base64` crops are shown (`cropUrl` in `js/playerStatsCore.js`, tested; checked in Chrome
  with a tampered row). JS 46/46 pass.
- Left as is (small, noted): the uploader re-reads every local game file after each upload (gets slower over a long
  season, clear old `game_logs/` now and then); a "game" under 60 s whose live row was already uploaded stays LIVE in
  Supabase; `game_timelines` can be written by anyone with the public key, like `games`.

## Sample frame 1 (`backend/ingame_samples/02_midgame.png`)

A 1454x821 frame of a stream (CCS vs CAS, 04:09, cams composited in). I renamed it from the macOS screenshot name to
the plan's `NN_<what>.png`.

- Task 0 Step 1 - Done: the bottom panel (gold + items) and both side KDA lists are on screen together.
- Task 0 Steps 3-4 - Partly done: one mid-game frame and its `truth.json` (values read by hand, cross-checked: each
  team's row golds sum to its top-bar gold, and kills match the other team's deaths). Still missing: 0:00, a dead
  player, an item on cooldown, a tactical pause, the victory transition, panels closed.
- Task 1 Step 6 - Done: 26 templates cut from this frame (`*_real-NN.png`: `/`, `1`, the uppercase `K`, the serif
  kills digits, the clock digits). Same steps as `templates --image` (same normalising, skips glyphs already matched
  at 0.93), but labelled from the hand-read values instead of keypresses. Before: 5 of 10 golds read, and no K/D/A,
  clock, team gold or kills. After: everything reads.
- Task 2 Step 6 - Partly: the boxes were measured on this frame and drawn back onto it (all on target), but
  `calibrate-players` itself still hasn't been run by hand on the stream PC.
- Task 3 Step 5 - Done for this frame: `test_sample_frames` runs (no longer skipped) and checks the clock, the top bar,
  all 10 golds and K/D/As, and all 60 item slots. 26/26 Python tests pass; a deliberately wrong clock makes it fail.
- Task 4 - Done for this frame: `run --image --dry-run` sends `ingame-stats` and `ingame-players` with every value right,
  passes the gold check, and starts a `partial` game in the recorder.
- Tasks 9 and 10 - Done with real output: the item check and gold board in Chrome show the real crops, K/D/A and gold.

Changes from the plan:
- The sample test now reads `ingame_samples/config.json` (boxes for the sample frames) instead of the live
  `ingame_stats_config.json`. The live config is calibrated for the QuickTime window (3472x2410, a different shape),
  so it can never line up with a sample frame.
- `truth.json` rows can say `"kda_hidden": true`: that KDA must read as nothing (red-3's first digit is covered by an
  item icon here; it reads as `../1/3` and is rejected, never misread).

Concerns:
- **The bottom panel and the side KDA lists list players in different orders.** Matched by portrait in this frame:
  blue panel = Tsue, Andru1, Dutch, vi1l, AO Aerol vs list Tsue, Dutch, AO Aerol, Andru1, vi1l; red panel = UNCLE SHI,
  medisina, Icke., ceau, UNCLE EOS vs list UNCLE EOS, medisina, Icke., UNCLE SHI, ceau. The reader pairs row N with
  row N, so the item check and the post-game summary put one player's K/D/A next to another player's gold and items.
  The gold board is unaffected (it shows only panel data). The spec expected the order to change between games, not
  to differ between the two panels.
- The new templates were tested on the frame they were cut from, so this proves the cut, not that it generalises.
  A second frame (another game, other numbers) is the real test.
- This is a compressed stream frame. If the bot reads the clean capture-card feed, the digits will look slightly
  different; templates from that feed would be better.

Questions:
- How should K/D/A rows be matched to panel rows? My suggestion: match the side-list portrait to the panel portrait
  (same hero art at two sizes) once the game starts, and keep that pairing for the game. Needs one more box per list
  row in `calibrate-players`.
- May I commit `02_midgame.png`? It shows the players' faces in the cams, so I've left `ingame_samples/` uncommitted.
  I could commit it with the cams blacked out instead (the reader doesn't use those areas).

## Task 13 - Pair side-list players with panel rows - Done (d89ed8f)

- Each side-list row's hero icon (new `-face` box) is matched to the 5 panel portraits (`match_faces`, all 120
  orders tried). A pairing is used after 3 agreeing reads; an unsure read keeps the current pairing.
- On the sample frame: blue (1,3,5,2,4), red (5,2,3,1,4), as checked by eye. Correct pairs score 0.82-0.99, the best
  wrong one 0.69; the winning order leads the next by 0.66 (blue) and 0.81 (red).
- K/D/A moves to the panel row; a side without a pairing sends no K/D/A (never the wrong player's).
- `calibrate-players` asks for two more boxes per side: the row-1 name and the row-1 hero icon.

## Task 14 - Player names on the gold board - Done (e4ab98a, 7ec39fa)

- Names are read as text with RapidOCR (recogniser only, on the cleaned name picture). Measured on this Mac:
  9/10 exact, ~3 ms a read, ~94 ms for a whole game start, +80 MB memory, ~100 MB disk. The one miss ("vi1l" read as
  "vill") scored 0.54, under the 0.7 cut-off, so it is left unread and its picture is shown instead.
- A name is kept once 3 reads agree, then not read again that game (re-read only if its picture changes).
- `rapidocr-onnxruntime` is in `requirements.txt` and both launchers; their setup version is now 2, so an existing
  install re-runs setup once. Without it, names stay pictures.
- Names are saved in the recorder's final snapshot (`final.players[row].name`), ready for the post-game pages.
- Checked live (fake stream, room `demo`): all names on the right players; vi1l shows its picture.

Concerns:
- 10 names from one compressed frame is a small sample. Speed is from an Apple Silicon Mac; a Windows stream PC may
  be 2-5x slower (still well under a second per game).
- `I`/`l` and `1`/`l` stay the hard cases; a confident misread is possible but not seen yet.
- The board shows names in its uppercase style, so case is lost on screen (it is kept in the data).

Questions:
- Should the post-game summary and review pages show the names too (they are saved now)?
- May I commit `ingame_samples/` (the frame shows faces in the cams; I can black them out)? The tests that use it
  skip without it.
