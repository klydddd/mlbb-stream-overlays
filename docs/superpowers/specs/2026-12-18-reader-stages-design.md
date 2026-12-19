# Stats reader: one stage at a time, less CPU

## Why
The reader runs on the same machine as OBS and its browser sources, so it must leave them the CPU. Today every
reader runs in the draft and on the results screen too, and the digit and name matching cost far more than needed.

## Approaches
- A. Stage split only. In-game, the longest stage, stays as heavy as before. Rejected.
- **B. Stage split, faster digit matching, one-core name reader (chosen).** Same values at the same rate.
- C. Fewer reads a second. Kills and gold show up late. Rejected.

## Stages (agreed with the user)
| Stage | Runs | Leaves when |
|---|---|---|
| draft | draft timer, banner names | 18/18 -> waiting; the game clock -> in-game |
| waiting | draft timer (loading screen) | the game clock -> in-game |
| in-game | team numbers, players | nothing readable (clock and all 8 team numbers) for 1 s, or no clock for 10 s -> post-game |
| post-game | draft timer, results table (read once) | the game clock -> in-game; the draft timer -> draft |

- The game clock box is read in every stage. "The game clock" means it was seen going up by one second, "the draft
  timer" that it was seen going down by one, so one misread number never switches the stage.
- The results table is never looked for in the draft: 2 of the 7 draft samples match 6 portraits, the number that
  counts as a table.
- Not known yet (the bot was just started): everything is watched, as before.
- Entering in-game with a clock lower than the last one is a new game: all values start over. (Before, the clock of a
  second game was never accepted without a restart.)
- No player boxes calibrated (no clock), or `--image`: no stages, everything runs, as before.
- The last values keep being sent in every stage. `--debug` shows the current stage's boxes; each change is printed.

## Speed
- `classify`: one matrix product per digit instead of 82 `matchTemplate` calls. Same score (normalised correlation).
- `NameOCR`: one thread. ONNX's default spreads a ~9 ms read over all cores at several times the CPU.

## Found while replaying the test recording (a full match)
- A kill banner covers the clock for ~7 s; the clock's Tracker then refused every later value, so the gold timeline
  stopped there (6:13 of 21:47). `ClockTracker` accepts a value once the clock ticked up twice.
- The draft tracker kept the last draft's timer, and one stray number on the results screen started phase 1, so a
  second draft ran one phase off. It now starts clean, at the first timer seen ticking.

## Not changed
Calibration, messages, the controller, the overlays.
