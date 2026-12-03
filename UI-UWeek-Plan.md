# UI plan for UWeek: Chrome Trident overlays

Design source: **[Chrome Trident overlays (artifact canvas)](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU)**.
Each page below links to its artboard. The artboards are the visual spec. If the code and an artboard disagree, check with the canvas before changing either.

The look comes from `frontend/Assets/logos/image.png`: posterized liquid chrome (pale gold, ice blue, graphite, white), holographic smears (pink, butter, aqua, lilac), and four-point sparkles. It comes in two themes, **Pearl** (light) and **Obsidian** (dark), switched from the controller.

## Starting point

- The Stormy Sea restyle is stashed: `stash@{0}` "stormy-sea: overlay restyle WIP" (on `ui/stormy-sea`). The working tree is back at `f417408`.
  The stash also holds work that isn't colour: fixed 1920×1080 stages for `heroes-display.html`/`waiting.html`, outro transitions, `grain.js` removal and `CLAUDE.md` updates. Take a file back with `git checkout stash@{0} -- <path>` when a day below needs it. Don't `pop` the whole stash on top of chrome work.
- `stash@{1}` is an older WIP on `ui/uweek`. Its contents haven't been reviewed, so leave it alone.
- These were kept out of the stash on purpose: `frontend/Assets/logos/image.png` (19 MB original) and `frontend/Assets/storm/trident.png` (1024 px mark used by every artboard).
- Branch: do the work on `ui/uweek` (same base commit `f417408`).

## Artboards

| Page | Pearl (light) | Obsidian (dark) |
|---|---|---|
| Draft, classic (`display.html`) | [Main](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Main) | [Dark](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Dark) |
| Draft, camera background (`display.html`, camera layout) | [DraftCam](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-DraftCam) | [DraftCamDark](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-DraftCamDark) |
| Heroes lineup (`heroes-display.html`) | [Heroes](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Heroes) | [HeroesDark](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-HeroesDark) |
| In-game HUD (`gameDisplay.html`) | [Game](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Game) | [GameDark](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-GameDark) |
| Waiting screen (`waiting.html`) | [Waiting](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Waiting) | [WaitingDark](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-WaitingDark) |
| Caster cams (`cams.html`) | [Cams](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Cams) | [CamsDark](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-CamsDark) |

## Design tokens (copied from the artboards)

| Token | Pearl | Obsidian |
|---|---|---|
| ground | radial `#ffffff → #f5f5f9 → #e8e7ee` | radial `#1b2131 → #0e121a → #07090e` |
| panel / slot | `#ffffff` / `#efeef3` | `#121722` / `#161b26` |
| ink / muted | `#3b3934` / `#625f58` | `#f4f2ea` / `#a3a8b4` |
| blue side / red side | `#2f6e94` / `#a8445f` | `#9fd3ee` / `#f2a9c0` |
| holo streak opacity, blend | 0.8, normal | 0.2, screen |

- **Chrome (borders, pips, chips):** a 135° gradient with hard-edged bands. Pearl: `#fffef7 0, #e6dca6 16%, #7b786f 17%, #8c897f 27%, #f6f3e8 28%, #bddbea 50%, #fff 58%, #7b786f 59%, #96938a 68%, #d2e7f2 69%, #fff 100%`. Obsidian uses the same bands with darker graphite (`#4b4943`, `#5d5a52`, `#6b6860`).
- **Chrome text:** a 180° gradient clipped to the text. Pearl: graphite into ink blue (`#2f2e2a … #a39a6a 46% … #2f5a73 51% … #23384a`). Obsidian: white, then pale gold, then a graphite band, then ice (`#fff … #d6ca90 47%, #8d8a80 48%, #c4dfee 62% … #fff`).
- **Chrome frame:** `border: 2px solid transparent; background: linear-gradient(panel, panel) padding-box, var(--chrome) border-box`.
- **Holo smears:** blurred bands rotated about 21°, `#f6cfe6 → #f7efbf → #c8eef5 → #d9d2f2`.
- **Fonts:** Cinzel 700/900 for display text and numbers, Archivo 600/700 for labels with wide tracking. Self-host Cinzel (OFL) next to Anton so the overlays work offline.

## Theme toggle (both themes, picked in the controller)

Copy the series-race pattern (`js/seriesRace.js`, `js/seriesRaceController.js`) exactly:

- localStorage key `overlay-theme` = `light` | `dark`. Missing means the default, which is an open question below.
- Message `{type: "overlay-theme", value}` over BroadcastChannel and WebSocket.
- Each page sends `{type: "overlay-theme-request"}` from `onOpen`, and the controller answers it.
- Add a `case "overlay-theme"` to `mirrorWrites` in `js/stateMirrorCore.js`, with a test in `frontend/tests/stateMirrorCore.test.mjs`.
- The controller writes the key back after RESET DRAFT, as series-race does. It is not in `RESET_KEYS`.
- Pages set `document.documentElement.dataset.theme`, and `css/chrome.css` defines the tokens under `:root[data-theme="light"]` and `:root[data-theme="dark"]`.
- Controller UI: PEARL / OBSIDIAN toggle buttons next to RACE TO (`controller.html` around line 407).

## Day by day

**Day 1: foundation**
- New `css/chrome.css` with tokens, `.chrome-text`, `.chrome-frame`, `.holo` and the sparkle, loaded by every overlay page. Self-hosted Cinzel goes in `css/fonts.css`.
- New `js/overlayTheme.js` (display side) and `js/overlayThemeController.js`, plus the mirror case and its test.
- Check: `node --test frontend/tests/*.mjs` passes. Flipping the toggle on the tablet flips an OBS source on another machine over WebSocket.

**Day 2: draft, classic layout** ([Main](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Main))
- Restyle `css/display.css` / `css/default.css`, `css/casterCams.css` and `css/heroStats.css`. Keep every id that `display.js`, `hero.js`, `activePick.js` and `displayTimer.js` use.
- Bans get the grey filter and the team-coloured slash. The active pick gets the team glow and a sparkle.

**Day 3: draft, camera layout** ([DraftCam](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-DraftCam))
- Make this a layout of `display.html`, not a new page, so the overlay chain and every script keep working. Add key `draft-layout` = `classic` | `camera` and message `{type: "draft-layout", value}`, with a mirror case, a request on connect, and keep-on-reset. The controller toggle goes next to DRAFT DISPLAY.
- The camera layout hides the caster cams and the top area. Bans and picks sit in a bottom band from y 696 to 1056 over a scrim, and the rest stays transparent for the camera.
- Picks become about 149×256. The hero art fades out at the bottom, and the player photo stands in front of it on the name bar (player name large, hero small).
  `js/draftPlayerPhotos.js` already places `player-photo-N` in the pick slots, but only while a slot is active and behind the hero. In the camera layout, keep it visible and put it in front. Reuse the head alignment, zoom and offset (`photo-zoom-N` etc.) from `js/heroesDisplay.js`.
- In OBS, check that the camera-feed source behind the browser source lines up with the band.
- Decided against the artboard (keep these): the player photo shows only on the slot that's picking (rises in, drops back), pick cards run flush to the screen edges (≈162 px, not 149), and the hero name stays on the classic vertical ribbon. The series pips sit under the round name, not in the plates.

**Day 4: heroes lineup** ([Heroes](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Heroes))
- Take the fixed 1920×1080 stage (`fitStage`) back from the stash first, then restyle: chrome team plates, a two-tone ribbon, and cards with a role chip and hero plus player name. Keep the player photo layer (`.card-photo`).
- Done. `fitStage` was already in `f417408`, so nothing came from the stash. Role chips are on (`SHOW_ROLES = true`). The page now paints its own ground and holo (`.hd-ground`), which wipes in on the intro and out last on the outro, together with the trident.

**Day 5: in-game HUD** ([Game](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Game))
- Restyle `css/gameDisplay.css` only. All positions stay as they are (scoreboard 337→1920 × 87, casters 1507/87, map type 1507/136). Over a live game the HUD must stay readable in Pearl too, so test it on real footage.
- Done. Two small changes outside the CSS were needed. `fitName` in `js/gameDisplay.js` now measures Cinzel instead of Anton (24 px, 156 px of room, squeeze down to 88%, then smaller type). The center `<img>` falls back to the trident when `league-logo.png` is missing. The caster and map positions stay at 87/136, not the artboard's 91/140. The map panel's corner sparkle is left out, because the intro's clip would cut it off. Still to do: check the Pearl HUD over real footage.

**Day 6: waiting and cams** ([Waiting](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Waiting), [Cams](https://claude.ai/artifact/TuyogkQ2AXPkaqjpG3cqpU#artboard-Cams))
- Restyle `css/waiting.css` (the countdown, schedule and ticker positions don't change) and `css/cams.css` (match card as two thirds plus one third). Losing teams stay shaded through `js/matchResult.js`.
- Done. Both pages keep their own geometry and take the artboards' look. On waiting the ground has a hole cut for the video box, which stays transparent with a chrome edge. The ticker gets a LATEST chip, and its "fits or scrolls" check in `js/waiting.js` now measures the real space. Losers fade (opacity on an opaque panel). The film grain is gone (`js/grain.js` deleted), and so are the petals. Chips with dark text use the new `--ct-chrome-soft` (no graphite bands), which also fixes the heroes ribbon. Cams paints its own ground, which wipes out last in its outro. Cam frames have no shadow, because the intro clip cut it off.

**Day 7: OBS run-through and docs**
- Run a full show in OBS for both themes: SHOW DRAFT, then HEROES, then INGAME, then CAMS, plus the waiting scene, RESET DRAFT, a relay restart, and an OBS refresh in the middle of a draft.
- Every out transition must still be slides and wipes only, never opacity.
- Bump `?v=` on every changed CSS and JS import.
- Update `CLAUDE.md` (chrome.css, the theme and layout keys) and `FUNCTIONS.md` (the new controls).
- Done except the OBS run-through. Versions were audited against `f417408`: `stateMirrorCore.js` / `stateMirror.js` had no `?v=`, so OBS could keep the old mirror without the theme and layout cases. They're `?v=2` everywhere now. `chrome.css` is at v4. All outros checked: slides and wipes only. Still to do in OBS: the full show in both themes (SHOW DRAFT → HEROES → INGAME → CAMS, the waiting scene, RESET DRAFT, a relay restart, an OBS refresh mid-draft), the gradient text in CEF, the holo and scrim transparency, and the camera layout against the real camera source.

## Risks

- **OBS and semi-transparent pixels:** the Stormy Sea notes say OBS greys them, which is why the panels there were solid. The holo smears, the camera-layout scrim and the faded ban images all use transparency. Test them in OBS on Day 1, and bake them into solid colours or images if they grey out.
- **Gradient text:** `background-clip: text` must work in the OBS browser (CEF). Check it on Day 1 and fall back to solid ink if it doesn't.
- **Reduced motion:** overlays always animate. Don't add `prefers-reduced-motion` guards.
- **Light theme readability:** Pearl over bright game footage (the HUD) may need a darker scrim or a thin graphite edge.

## Open questions

1. Which theme is the default when `overlay-theme` is missing: Pearl (like the logo) or Obsidian (closer to the current broadcast)?
2. Should the camera layout drop the center sponsor slideshow, or move it into the band?
3. Team colours: are ice blue for blue side and holographic rose for red side fine, or does red side need a true red?
