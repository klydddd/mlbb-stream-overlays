# Post-match reader: real hero and item icons on the summary

Branch: `postgame-reader` (from `gdxaa`).

## Intent

The post-game SUMMARY (`postgame.html #summary`, also `review.html`) shows each player's hero portrait
and 6 items as crops cut from the in-game HUD (34 px portraits, 30 px items at the sample capture size),
stretched to 108 px and 50 px. They look blurry and items are hard to tell apart. The operator wants
them sharp and distinguishable.

No upscaling can add the missing detail. Instead, the bot recognises which hero and which item each
crop is, and the summary draws the clean wiki icon for it. The crops are taken from MLBB's own
post-match screen (the table after VICTORY/DEFEAT), where icons are bigger (about 80 px portraits and
40 px items at 1453x817) than on the in-game HUD, so recognition is more reliable.

## Goals

- Every player row on the SUMMARY shows the wiki hero icon and wiki item icons when recognised.
- It runs on its own after each game: no operator action at the post-match screen.
- Anything not confidently recognised falls back to today's crop (never a wrong icon if we can help it,
  never an empty slot where a crop exists).

## Non-goals

- In-game ITEM CHECK and GOLD BOARD keep their HUD crops (operator decision).
- No reading of K/D/A, gold or names off the post-match screen: those stay from the in-game reader.
- No hero/item recognition during the game.
- No automatic icon updates each patch: the download script is rerun by hand.

## Anti-goals

- A confident wrong icon (worse than a blurry right one).
- Holding up or slowing the in-game reader or the timeline upload.
- Breaking games already recorded: old rows without the new fields render exactly as today.

## Constraints

- Vanilla frontend, no build step. Backend Python, OpenCV already in use; no new dependencies.
- `game_timelines` rows can be written by anyone with the public key: the frontend must never put a
  string from a row into a URL or style. It only looks names up in a known list (same rule as `cropUrl`).
- `final` is jsonb, so new fields need no schema change.
- The bot captures the game window, not the stream output: the stream's own HUD and cam frames
  (visible in the reference screenshot) are not in the bot's frames.
- The bot's relay connection discards incoming messages, so the bot does not know the draft.
- The post-match table always shows each hero's default skin, like the in-game HUD (confirmed by the
  operator), so the wiki's default-skin icons match it.

## Approaches

- **A. Automatic (picked).** After a game, the bot notices the post-match screen by itself (most
  portrait boxes match a hero confidently), reads it for a while, and adds the result to the final row.
- **B. Manual command.** The operator runs `ingame_stats_bot.py postgame` (or presses a button) while
  the screen shows. Simpler, but an extra step at a busy moment, and forgetting it leaves blurry crops.

The operator picked A: it matches how the rest of the bot works (no operator steps).

## Design

### 1. Icon download (one-off script, rerun each patch)

`backend/fetch_icons.py` uses the fandom MediaWiki API (`api.php?action=parse&prop=text`) on
`List_of_heroes` and `Equipment`:
- Heroes: each `<a title="Miya"><img data-image-name="Hero011-icon.png">` gives name -> file. Icons are
  128 px, default skin.
- Items: every image on `Equipment` (one parse covers all six tabs: Attack, Magic, Defense, Movement,
  Jungling, Roaming; 107 images, 100 px). The file name is the item name (`Malefic_Gun.png`). Skip the
  stray hero icon on that page.
- Downloads full-size files (`action=query&prop=imageinfo&iiprop=url`) into
  `frontend/Assets/icons/heroes/<slug>.png` and `frontend/Assets/icons/items/<slug>.png`, and writes
  `frontend/js/iconManifest.js` (`export const HERO_ICONS = {name: path}`, `ITEM_ICONS`), which both the
  bot (reads the same folder) and the frontend use. Committed, so overlays work offline.
- Uses a generic User-Agent.

### 2. Calibration

`ingame_stats_bot.py calibrate-postgame`, same flow as `calibrate-players`: on a captured post-match
screen, box row 1 and row 5 of each side (portrait + 6 item slots); rows 2-4 are spaced evenly. Saved as
`postgame_regions` in `ingame_stats_config.json` in `frame_size` pixels. Without it, the reader is off.
The two launchers' menus get a calibrate-postgame entry next to calibrate-players.

### 3. Recognition (`backend/icon_match.py`, pure, tested)

- Each reference icon is resized once to the calibrated box size; comparison uses only the round middle
  (the slots are circles; the corners hold the flag/rank badge and level number on portraits).
- Score: normalised correlation on colour, like `_face_score` in `player_stats.py`.
- Accept the best match only if it clears a minimum score and beats the runner-up by a margin.
  Otherwise the slot is "unknown".
- Empty item slots use the existing `is_empty` check.
- Heroes are matched against all heroes (the bot has no draft).

### 4. When it runs

- Every frame with no readable clock and `postgame_regions` set, the bot checks the 10 portrait boxes.
  When at least 8 match a hero confidently, the post-match screen is up.
- It then reads every frame for 20 s and votes per slot: each slot's result is the name most often
  matched. Chat bubbles and the highlighted row cover a slot for a few seconds only, and covered reads
  come back "unknown" and don't vote.
- After 20 s (or when the screen goes away, if at least 3 s were read) it hands the result to the
  recorder, then stays idle until the next game starts.
- Runs on the read loop; matching 10 portraits against ~130 icons plus 60 items against ~107 at these
  sizes is a few ms.

### 5. Sides and row pairing

The post-match table's row order and left/right side need not match the in-game panel rows. The bot
pairs them by hero: each in-game final portrait crop (already in the final row, `players[key].portrait`)
is matched against the wiki icons of the 10 recognised post-match heroes. Each post-match side goes to
the in-game side whose 5 portraits match it best, and each row to its best in-game row (one-to-one, like
`match_faces`). Rows that can't be paired get no icons (they keep crops).

### 6. Storage

`GameRecorder` remembers the path of the last finished game. `attach_postgame(result)` adds to each
`final.players[key]`: `hero` (name or absent) and `itemNames` (6 entries: name, null for empty, or
absent/"?" for unknown), rewrites the local JSON atomically and pushes it to the uploader again. If the
post-match screen is read before the recorder has ended the game (the clock gone less than 10 s), the
result waits and is attached when the game ends. A result with no finished game to attach to is dropped
with a log line.

Once that re-upload succeeds, the bot sends `{type: "tournament-stats-changed"}` over the relay, so a
`postgame.html` already on air reloads the row and swaps the crops for icons (my call: icons arrive
about 30-40 s after the game ends, often after SUMMARY is shown).

### 7. Frontend

`js/postgameRender.js`: `heroArt(p)` returns `HERO_ICONS[p.hero]` (or null), and the hero block shows
it as the round portrait, same size and border as today. Item slots use `ITEM_ICONS[name]` when known,
else the crop. Lookup only, never a row string in a URL. `summaryModel` passes `hero` and `itemNames`
through. Old rows render as today. `?v=` bumped at every import site.

### 8. Tests

- `backend/tests/test_icon_match.py`: recognises icons cut from sample post-match frames
  (`backend/postgame_samples/`, frames + `config.json` boxes + `truth.json`), rejects a blank/covered slot,
  pairing picks the right sides. The first samples are 3 post-match screenshots from the internet
  (no clean 1920x1080 game-window capture exists yet): `1.png` 2400x1080, `2.png` 815x376 (small:
  ~40 px portraits, ~22 px items, the hardest case; chat bubbles over 2 rows), `3.png` 1334x750. They are
  player views in different aspect ratios, so the table layout differs and `config.json` holds boxes per
  sample. Truth: the builder runs the matcher, shows the operator a picture of what it recognised, and
  the operator confirms or corrects it into `truth.json`. Thresholds are tuned on these and checked
  again once a real capture exists.
- `game_recorder` test: `attach_postgame` writes the fields and pushes again; result before end waits.
- `frontend/tests/playerStatsCore.test.mjs`: `summaryModel` passes `hero`/`itemNames` through.

## Left to the builder

- Score threshold and margin values, tuned on the sample frame.
- Exact slug rules for file names (must be stable between the bot and the frontend: both read the
  manifest).
- Debug view (`--debug`) drawing for post-match boxes and their matches.
