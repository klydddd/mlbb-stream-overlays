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
