# Player stats: custom HUD, gold/KDA timeline, post-game screens

## Intent

The MLBB spectator view shows every player's gold, KDA and items, but only while the observer clicks
its panels open, and only in the game's own look. We want that data on our own overlays,
automatically: an in-game item check, a gold board, and between-game screens (a post-game
summary and a gold timeline). Every game's gold and KDA over time is also kept, both to show on
stream between games and to review matches after the event.

The reader runs on a **separate device** with its own MLBB spectator client, so its panels can stay
open for the whole game without touching the broadcast view.

## Goals

- Read, for all 10 players: gold, kills, deaths, assists (as numbers), the hero portrait and the 6
  item slots (as cropped images). Also read the game clock alongside the existing top-bar stats.
- Stream it live to the overlays over the existing WebSocket relay.
- Record a timeline per game (samples stamped with the **in-game clock**) plus objective events
  (tower, lord) and a final snapshot, locally and in Supabase.
- Show on stream: an item check and a gold board during the game; a post-game summary
  and a gold timeline screen between games.
- Let games be reviewed afterwards from any machine.

## Non-goals (this round)

- **No item or hero recognition.** Items and portraits are cropped images, never identified.
- **No hero recognition.** Rows stay `blue 1-5` / `red 1-5` (bottom-panel rows). Player names are
  read off the side lists (see "Pairing and names", added 2026-12-13); the controller's player
  names are not used (unreliable).
- No turtle in objectives (the HUD doesn't show who took it), no damage dealt/taken, levels,
  emblems, spells or kill map: none of them are in the panels we read.
- No change to the existing `ingame-stats` message or what `gameDisplay.html` does with it today.

## Anti-goals (failure even if it technically works)

- A wrong number on stream. Prefer a stale value over a wrong one (same rule as today's `Tracker`).
- An overlay that breaks or shows error text when the bot, the relay or Supabase is down: the
  panels just stay hidden or keep their last values.
- A lost game timeline because the venue's internet dropped.
- Opacity animations over the transparent page (OBS greys them). Slides and wipes only.
- Images in localStorage (the OBS dock's quota).
- Breaking the existing reader: `run` with today's config must keep working unchanged.

## Constraints

- Python 3.10, OpenCV + numpy only, no TensorFlow, CPU only. Same launchers
  (`Start-Stats-Reader.bat` / `.command`) on Windows and macOS.
- The relay runs on the stream PC; the device connects to `ws://<stream-pc-LAN-ip>:8080/ws/<room>`
  (`WS_URL` env + `--room`, already supported by `room_url()`).
- Supabase project `mlbb-stream-overlays`, publishable key, RLS. New tables are created by SQL in
  the Supabase dashboard (no migrations folder in the repo).
- Frontend rules from CLAUDE.md: no build step, `?v=` bumps on changed modules, toasts not alerts.

## Approaches considered

- **A. The bot records and uploads (chosen by the user).** The bot already has every value at full
  rate on a dedicated device; it writes a local backup and upserts the game row to Supabase.
  Recording survives controller reloads and the two-controller setup. Cost: a small Python Supabase
  client.
- **B. The bot only streams; the controller records** with the existing `heroStatsApi.js`. Rejected:
  an OBS dock reload loses part of a game, two controllers record twice, and every image would pass
  through the dock.
- **C. Files on the device only, overlays fetch from it.** Rejected: no review from elsewhere, and
  the device must be reachable from every overlay machine.

## Design

### Reading (bot)

Measured from a stream screenshot: the bottom panel holds 10 rows (portrait, gold, 6 round item
slots, an empty slot is a black circle) and the side lists hold KDA as `k/d/a`. Each team's row
gold sums to its top-bar gold (27,462 vs 27.5K, 24,156 vs 24.1K), so the panel number is
accumulated gold.

- **New regions** in `ingame_stats_config.json`: `clock`; per row `gold`, `kda`, `portrait`,
  `item-1..6`. Existing regions untouched.
- **Grid calibration:** for each side, box row 1 (portrait, gold, kda, 6 items) and then row 5's
  portrait; rows 2-4 are interpolated (rows are evenly spaced). KDA lives in the side lists, which
  may have their own spacing, so it gets its own first/last pair. ~30 clicks instead of 110.
- **Numbers:** the existing reader (`read_text`/`classify`) plus two new templates, `/` and `:`,
  cut from footage with the existing `templates` mode. `kda` parses to three ints, `clock` to
  seconds. Each number gets a `Tracker` with new `LIMITS` (k/d/a 0-60, player gold 0-40000,
  clock 0-3600).
- **Sanity check:** if a team's 5 row golds differ from its top-bar gold by more than ~3%, that
  frame's row golds are dropped.
- **Crops:** portrait and items are cut, masked to a circle and encoded as small PNGs with alpha
  (~48 px). An item slot is `null` when it's the black empty circle (mean brightness test). A crop
  is "new" only after it differs from the last sent one and then stays the same for 3 reads, which
  also ignores cooldown sweeps.
- Rates: numbers at the existing `--fps` (default 4); crops checked ~1/s.

### Pairing and names (added 2026-12-13, after the first real frame)

The first real frame showed that the bottom panel and the side KDA lists list players in
**different orders** (blue panel 1,3,5,2,4 of the list order; red 5,2,3,1,4). Each side-list row
carries a player's name, KDA and portrait; each bottom-panel row their gold, items and portrait.
Hero icons always use the default skin (confirmed by the user), and both places show the same icon.

- **New boxes** (calibrate-players, per side, row 1 only; rows 2-5 follow the KDA rows): `name`
  and `face` (the side-list portrait). Stored as `<side>-<r>-name` / `<side>-<r>-face`.
- **Pairing:** the middle half of each side-list portrait is template-matched against each panel
  portrait at a few zooms (the list icon is zoomed in more, and the spell icon, level number and
  online dot sit on its edges); the best one-to-one assignment of the 5x5 scores wins. It counts
  only when every pair scores >= 0.75 and it beats the second-best assignment by >= 0.2, and it is
  adopted after the same result 3 times in a row (checked with the crops, ~1/s). Until a side has a
  pairing, that side's KDA and names are not sent (blank, never wrong); after that, a dead
  (greyed) portrait can't break it, since a failed check keeps the last pairing.
- **Keying stays by bottom-panel row.** KDA and the name of side-list row L are sent as those of
  the panel row paired with L, so every existing consumer (item check, recorder, postgame) gets the
  right player without changing.
- **Name pictures:** the name box is reduced to its white letters (min channel, Otsu, shapes
  touching the top/bottom edge or sitting below the letters dropped), trimmed, and sent as a
  white-on-transparent WebP crop `<side>-<r>-name` (panel row), sent like the other crops.
- **Names as text:** each name picture is read with RapidOCR's recogniser only (no detection; the
  picture is one line), ~3 ms a read, measured 9/10 exact on the first frame with the miss ("vi1l"
  -> "vill") scoring 0.54. A name is used once 3 reads in a row agree with a score >= 0.7, then
  never read again that game (re-read only if its picture changes). Sent as `name` on the player,
  moved to the panel row like the KDA, and kept in the recorder's final snapshot. Without
  `rapidocr-onnxruntime` (or for a name it can't read) the overlays fall back to the name picture.
- **Gold board** shows each player's name (text, or the picture as a fallback) in the bar.
  Other overlays unchanged.

### Live message

```json
{ "type": "ingame-players", "full": true,
  "clock": 542,
  "players": [ { "side": "blue", "row": 1, "gold": 5130, "k": 2, "d": 1, "a": 3 } ],
  "crops": { "blue-1-portrait": "data:image/png;base64,...", "blue-1-item-5": null } }
```
- `crops` holds only the crops that changed (`null` = empty item slot); with `full: true` it holds
  every crop read so far. Numbers missing from a player = not read yet.
- Sent on change (numbers + only the changed crops) and as a **full snapshot every 5 s** with all
  crops (~150-300 KB, fine on LAN), so a page that loads late fills in within 5 s.
- WebSocket only, like `ingame-stats`. No `mirrorWrites` case, no localStorage.

### Recording (bot)

- **Game start:** the clock goes back near 0:00 (or all kills reset) after being higher. A new
  game id (uuid) is made and the active tournament is read from Supabase `settings`.
- **Samples:** every 5 s of game clock while the clock moves:
  `[clock, blueGold, redGold, blueKills, redKills, blueTowers, redTowers, blueLords, redLords,
  then per row gold,k,d,a]`. Pauses freeze the clock, so they add no samples.
- **Events:** when a tower or lord count rises, log `{clock, side, kind, teamGold}` at once.
- **Game end:** the panel and top bar have been unreadable for ~10 s (victory screen) after the
  clock passed 1:00. A frozen clock alone is a pause, not an end. The final snapshot is the last
  confirmed values and last crops before the panel went away.
- **Storage:**
  1. Local, always: `backend/game_logs/<date>_<game-id>.json` (and a `.csv` of the samples),
     rewritten every minute and at the end.
  2. Supabase: upsert the row every 60 s (`status: "live"`) and at the end (`status: "final"`).
     Failed uploads are retried from the local files on the next success or bot start.
  Supabase is called with stdlib `urllib` (no new dependency), same URL and publishable key as
  `frontend/js/heroStatsApi.js` (the key is public by design; it now lives in two places).

### Supabase

New table `game_timelines`:

| column | type | note |
|---|---|---|
| id | uuid pk | made by the bot |
| tournament_id | fk tournaments | active tournament at game start |
| game_id | fk games, null | set by the controller (below) |
| status | text | `live` / `final` |
| started_at, ended_at | timestamptz | wall clock, for listing |
| duration_s | int | final game clock |
| samples | jsonb | array of arrays (above), ~60 KB per 20-min game |
| events | jsonb | objective events |
| final | jsonb | last values per row + team totals + crops (~300 KB) |

RLS: select for all; insert and update for the publishable key (same trust level as `games`, so
anyone with the key could write rows; accepted).

**Linking to the draft:** when the controller logs a game on +1 (`heroStatsController.js`), it
also PATCHes the newest `final` timeline of that tournament with `game_id` null and `ended_at`
within the last 15 minutes. That ties winner, team names, picks and bans to the timeline without
the bot knowing any of them. −1 deleting a game clears the link (FK `on delete set null`).

### Overlays

Look: the approved mockups (https://claude.ai/artifact/AvDzQS6D9VNkURz5ATN8HW). In-game pieces follow
the in-game HUD and spawn card; post-game pieces follow the heroes screen. Layouts taken from the
references the user shared. Animations are slides/wipes and translateY only.
Every screen keeps a sponsor space, fed by the existing `sponsors` data: the in-game pieces leave
gameDisplay's top-right slideshow (1548, 0, 360x87) clear; `postgame.html` has an OFFICIAL SPONSORS
card (`#summary`: bottom of the centre column; `#timeline`: under the objective lists), using
`js/sponsorSlideshow.js`. Every sponsor space is animated like the controller's slideshow: it cycles the
SPONSOR SLIDESHOW groups (IN PARTNERSHIP WITH / PRESENTED BY / SPONSORED BY / OFFICIAL MONITOR, up to 2
logos per slide) at `sponsor-interval`, never a static logo.

1. **Item check** on `gameDisplay.html` (artboard "Item check"): all 10 players (portrait, KDA, gold,
   6 items) in two team columns flush to the bottom edge between the cam frames, under a purple
   ITEM CHECK bar. Shown for 10 s by the controller's existing ITEM CHECK button
   (`ingame-event` `item-check`); scales down to fit if the cam frames are widened.
2. **Gold board** on `gameDisplay.html` (artboard "Gold board"): in the spawn card's spot on the
   right edge, purple header and footer, 10 rows sorted by gold with portrait and a team-colour bar;
   rows slide (FLIP translateY) when the order changes. Shown for 10 s by a GOLD BOARD button next to
   TURTLE / LORD; it and the spawn card replace each other.
3. **`postgame.html`** in the draft-source page chain, hash-switched like `pause.html`:
   both views are post-game analysis and share one look: `Assets/gameProper/events/background-10min.mp4`
   playing full-screen behind them (muted, looped), the heroes-screen team plates with VICTORY/DEFEAT
   chips, and the dark/light ribbon (`POST-GAME` / `POST-GAME · GOLD GROWTH`). Mockups:
   https://claude.ai/artifact/AvDzQS6D9VNkURz5ATN8HW
   - `#summary`: team logos/names/score and VICTORY/DEFEAT, 5 rows per side (portrait, KDA, gold
     earned, 6 items), centre column with game time, team gold, towers, lords, kills.
   - `#timeline`: two team gold lines over game time (inline SVG, no chart library) and each
     team's objective list (icon, clock, team gold then).
   Data: the newest `final` timeline of the active tournament. Names/logos/score from localStorage;
   VICTORY/DEFEAT only when the timeline is linked to a game (else hidden). If Supabase fails, the
   page stays empty and silent. New controller buttons SHOW SUMMARY / SHOW GOLD TIMELINE.
4. **Review:** `review.html` lists a tournament's timelines (newest first, with team names when
   linked) and renders the same summary and timeline for the chosen game, plus a JSON/CSV download.

## Phases

0. **Data gathering (no code).** On the separate device, at its real resolution:
   - Record 3+ full games of the spectator view with the bottom panel and side KDA lists open.
   - Screenshots of: 0:00 start, empty item slots, an active item on cooldown, dead players
     (do portraits grey out?), a tactical pause, the victory screen transition, panels closed.
   - Confirm both panels (bottom gold/items, side KDA) can be open at the same time, uncovered.
   - Keep the videos outside the repo; commit ~10 PNG frames to `backend/ingame_samples/` with the
     true values written next to them, for tests.
   - Cut `/` and `:` (and any missing digits) with the existing `templates` mode.
1. **Reader.** Grid calibration, new regions, KDA/clock parsing, new `LIMITS`, the gold sanity
   check, crops with the empty-slot test. Test: read every sample frame with `--image` and assert
   it matches the written values.
2. **Live message.** `ingame-players` with change detection and the 5 s snapshot. Check with
   `--dry-run` and a page logging messages.
3. **Recorder + Supabase.** Game start/end, samples, events, final snapshot, local files, the
   `game_timelines` table and RLS, upserts with retry, the controller link on +1 / −1. Test by
   playing a recorded game through the bot (`--image` on extracted frames or a video window).
4. **Gold board** on `gameDisplay.html` with its controller button.
5. **Item check** on `gameDisplay.html` (approved mockup).
6. **`postgame.html`** (`#summary`, `#timeline`) in the page chain with its SHOW buttons.
7. **`review.html`.**

Each phase ships on its own; 1-3 are useful before any overlay exists (the recordings start
building up).

## Deferred

- Row → player mapping (needed for names, player photos, large hero art, per-player history across
  games). The row order changes every game, so it needs either a per-game assignment in the
  controller or portrait matching against the draft picks (skins make that hard).
- TURTLE TAKEN blue/red buttons for turtle objectives.
- Item recognition (item names, build analysis).

## Left to the builder

- Exact thresholds (empty-slot brightness, crop-change difference, sanity-check tolerance).
- Crop size and PNG vs WebP, as long as one full snapshot stays under ~300 KB.
- Fine visual details not fixed by the mockups (easing, exact timings), within the in-game HUD / heroes-screen look.
