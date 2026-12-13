# Auto draft: read picks and bans off the MLBB draft screen

## Why
The operator types all 20 heroes by hand during the draft. The old TensorFlow bot (`ai_bot_multi_auto.py`)
is Windows-only, needs a retrained model for every new hero, and feeds the displays directly, so the
controller never knows. The post-match hero matcher (`icon_match.py`) already recognises heroes from
the wiki icons with no training; reuse it for the draft.

## Goals
- `ingame_stats_bot.py run` also reads the draft screen and fills the controller's 10 ban and 10 pick boxes.
- A hovered hero never reaches the stream: a slot is sent only once it is locked in.
- Everything downstream (one-hero rule, voicelines, hero stats pop-up, sync to `display.html`,
  `heroes-display.html`, OBS) works exactly as when the operator presses Enter.

## Non-goals
- Skins: a card is read once at lock-in, while it still shows the default art. Skins appear later.
- Replacing or removing the TensorFlow bot or its `ai_prediction` message (left as is).
- Reading player names or the centre banner.

## Anti-goals
- A wrong hero locked on stream with a voiceline because of a hover or a weak read.
- The bot overwriting a slot the operator already filled.

## Approaches considered
1. **Draft mode in `ingame_stats_bot.py` (picked).** Reuses its window capture (Windows + macOS), room,
   launchers, `IconMatcher` and digit reader; one bot covers draft, in-game and post-match.
2. Swap the model in `ai_bot_multi_auto.py` for the matcher: stays Windows-only, separate launcher, own countdown code.
3. New `draft_bot.py`: duplicates the capture/launcher/room plumbing.

## How it works
**What matches what (tested on the reference screenshot, 1920x1200):**
- Bans (round icons on top): `IconMatcher` with the wiki hero icons, same settings as post-match
  portraits. 10/10 correct, scores 0.89-0.97. The empty "?" placeholder matches Gloo at ~0.60, so bans
  need a higher minimum score (~0.8).
- Picks (big cards on the sides): the card's face area matched against the draft art
  `Assets/HeroPick/*.png` at several sizes (`cv2.matchTemplate`). Default-art cards scored 0.75-0.89
  with a clear lead (Hirara, Atlas, Selena, Lunox); skinned cards ~0.6 with no lead, so they are refused.
  The wiki icons do not match the cards.

**Lock-in:**
- Bans never show a hover (an empty ban is a "?" icon), so a ban is final once its read is steady for a few frames.
- Picks show the hovered hero. The countdown at the top ("00:23", white) reads with the existing digit
  reader (`min` channel, 0.95; the colon reads as "."). The last seconds are a big red digit that reads
  as unsure, which is fine: a reset is the number going *up* (e.g. 10 -> 30), unreadable frames are skipped.
  On a reset, every pick whose read was confident and steady in the frames *before* the jump is final.
  A hover never survives a reset.
- Each final is sent once. When every ban reads empty for a few seconds (a new draft), the bot forgets what it sent.

**Calibration:** `python ingame_stats_bot.py calibrate-draft` (and a launcher menu option), the
`calibrate-postgame` style: per side, box ban 1 and ban 5, pick card 1 and pick card 5 (face area) and
the rest are spaced evenly (`grid_rows`); then the countdown. Saved as `draft_regions` in
`ingame_stats_config.json`. `run` works with only `draft_regions` calibrated.

**Slot mapping** (on-screen order -> controller ids, matching `controller.html`):
- blue picks top to bottom: `pick-1, 4, 5, 8, 9`; red picks top to bottom: `pick-2, 3, 6, 7, 10`
- blue bans left to right: `ban-1, 3, 5, 8, 10`; red bans right to left: `ban-2, 4, 6, 7, 9`

**Message:** `{type: "draft-read", slot: "pick-4", hero: "<icon slug>"}` over WebSocket, resent on
reconnect for the current draft. Only `controller.html` handles it (displays ignore it); not stored,
no `mirrorWrites` case.

**Controller:** only where `drivesObs()` is true (THIS CONTROLLER RUNS OBS), so the tablet doesn't apply
it twice. Slug -> hero name via `js/heroPickArt.js`. If the box is empty, fill it and run the same path as
Enter (one-hero rule included); if the box already holds anything, leave it (the operator wins).

## Left to the builder
- Speed of the pick matching (only slots not yet final are matched; scale can be found once and kept).
- Exact thresholds, tuned on samples kept in `backend/draft_samples/` (`truth.json`, like `postgame_samples/`), with tests.
- Debug window drawing, launcher menu numbering, CLAUDE.md update.
- Samples: the three reference screenshots (end of draft, two mid-ban frames) go in `backend/draft_samples/`.

## Revision 2026-12-13: picks by banner name (approved)

Why: card art matching found 4/10 picks (skins), took ~0.16 s a card. The draft screen's banner shows
"<Hero> / <player>" only once a pick is locked in (user confirmed), so its hero-name line is read as text.

- Picks: RapidOCR recogniser (`player_stats.NameOCR`, ~7 ms) on the hero-name line. The reader follows
  the controller's order (`FIVE_BAN_PHASES`): single pick phases (pick-1, 6, 7, 10) read only the centre
  box; double phases (2+3, 4+5, 8+9) read the left box for the first slot, the right box for the second.
  The name text drifts sideways, so boxes are wide.
- Text -> hero: letters only, lowercase, closest wiki slug by `difflib` ratio >= 0.85, recogniser score
  >= 0.8, the same hero 3 reads in a row. A hero already final is never sent again (stale banners).
- Phase: advances when every slot of the phase is final; a confirmed countdown jump with no progress since
  the previous jump skips the phase (missed read / timed-out ban; the operator types that slot).
- Card art matching (`ArtMatcher`, pick card boxes) is removed.
- Calibration: bans, countdown, and the centre hero-name box; left/right are the centre box moved by
  0.151 of the frame width each way and 12% wider (measured on 1920x1200 frames).
- Non-goals: the player-name line, pick-order swaps between players.

## Revision 2026-12-14: bans by banner name, the bot drives the phase (user answers)

- Bans are read like single picks: the centre banner names the banned hero once locked, in the team's colour.
  Icon matching is removed (user: "names only"); a bot started mid-draft can't place itself and should be
  started before the draft.
- Order (user): B ban, R ban, B ban, R ban, B ban, R ban, B pick, 2 R picks, 2 B picks, R pick, R ban, B ban,
  R ban, B ban, R pick, 2 B picks, R pick; phase 18 is the end. Same as `FIVE_BAN_PHASES`.
- Follow the banner animation: a name is final once the same hero is read for 0.5 s and 3 reads (a sliding
  banner shows growing partial names); a new phase is read only once its own timer shows (the old banner
  slides out); nothing is read before the first countdown.
- The bot drives the phase: each phase change sends `{type: "draft-phase-read", phase}` (1-18); the
  controller that runs OBS starts that phase like NEXT PHASE, only forward (RESET DRAFT goes back to 0).
- Name boxes are wider: centre 1/4-3/4 of the frame; left/right reach 0.415 W out from the centre line
  (inside the flags) and meet at it.
