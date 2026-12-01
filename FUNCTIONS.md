# Draft Overlay Functionality Audit & Specifications

This document lists all interactive elements (buttons, inputs, uploads) in [controller.html](file:///Users/klydu/PersonalProjects/mlbb-stream-overlays/controller.html), details their status, identifies bugs, and outlines missing functions that require development.

---

## 1. System Architecture & Partner Relationships

The project is structured around two main panels, with two additional placeholders designed to handle live gameplay overlays:

```mermaid
graph TD
    subgraph Draft Phase
        A[controller.html] <-->|Sync: LocalStorage, BroadcastChannel, WebSocket| B[display.html]
    end
    subgraph Live Gameplay Phase
        A2[controller.html INGAME mode] <-->|Sync: LocalStorage, BroadcastChannel, WebSocket| D[gameDisplay.html]
    end
    
    E[ai_bot.py / ai_bot_multi_auto.py] -.->|WebSocket: Hero Predictions| B
    F[FastAPI Server: server.py] <-->|Websocket Relay| A
    F <-->|Websocket Relay| B
```

### File Partnerships:
*   **[controller.html](file:///Users/klydu/PersonalProjects/mlbb-stream-overlays/controller.html) & [display.html](file:///Users/klydu/PersonalProjects/mlbb-stream-overlays/display.html):** 
    *   **Purpose:** Partnered to manage the Hero Draft phase.
    *   **Interaction:** The administrator interacts with the control panel (`controller.html`) to input team names, draft picks, bans, scores, and camera URLs. The stream overlay (`display.html`) displays this data in real-time with visual effects, animations, and character voicelines.
*   **controller.html (INGAME mode) & gameDisplay.html:** the in-game HUD (scoreboard, series pips, kills and objective stats from `backend/ingame_stats_bot.py`, casters, map type, sponsors). `gameController.html` was an empty placeholder and has been removed.

---

## 2. Interactive Elements Audit Table

Below is an audit of every button and input element defined in [controller.html](file:///Users/klydu/PersonalProjects/mlbb-stream-overlays/controller.html):

| Section             | Element in HTML             | ID / Selector           | JS File Bound                          | Current Status | Issues / Bugs Identified                                                                                                                                                |
| :--------------------| :----------------------------| :------------------------| :---------------------------------------| :---------------------| :------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Blue Side desc**  | `ADD SCORE` Button          | `[data-score-delta="1"]`  | `js/ingame.js`                       | 🟢 **Working**| Stores `blue-score`, sends `score-update` over BroadcastChannel and WebSocket. A +1 also logs the draft (`js/heroStatsController.js`).                                   |
| **Blue Side desc**  | `DEDUCT SCORE` Button       | `[data-score-delta="-1"]` | `js/ingame.js`                       | 🟢 **Working**| Same as ADD SCORE, minus one (never below 0).                                                                                                                            |
| **Blue Side desc**  | `Upload Logo` Input         | `.team-logo-upload`     | `js/showLogo.js`                       | 🟢 **Working**| Handles file upload, saves Base64 data to localStorage, and syncs via BroadcastChannel and WebSocket.                                                                   |
| **Blue Side desc**  | `CAMERA LINK` Input         | `#team-cam-link-1`      | `js/control.js`                        | 🟡 **Not shown**| Saved to `localStorage` and swapped by SWITCH TEAMS, but no overlay reads it yet (kept for the planned in-game player cams, `ingame-cam`). |
| **Blue Side cams**  | `CAMERA LINK` Inputs (1-5)  | `#cam-1` to `#cam-5`    | `js/control.js`                        | 🟡 **Not shown**| Saved to `localStorage` and swapped by SWITCH TEAMS, but no overlay reads it yet (kept for the planned in-game player cams, `ingame-cam`). |
| **Blue Side names** | Player Names (1-5)          | `#input-name-1` to `5`  | `js/control.js`                        | 🟢 **Working**| Updates display in real-time via `BroadcastChannel` and WebSocket.                                                                                                      |
| **Blue Side picks** | Hero Pick Inputs (1-5)      | `#pick-1` to `#pick-5`  | `js/control.js` / `js/autocomplete.js` | 🟢 **Working**| Integrates with autocomplete, updates local storage and websocket on selection.                                                                                         |
| **Blue Side swap**  | `swap` Buttons (1-5)        | `#swap-1` to `#swap-5`  | `js/swap.js`                           | 🟢 **Working**| Trades heroes between two players of the same team. Syncs over localStorage, BroadcastChannel and WebSocket, and the display renders it silently.                       |
| **Blue Side bans**  | Ban Inputs (1-5)            | `#ban-1` to `#ban-5`    | `js/control.js` / `js/autocomplete.js` | 🟢 **Working**| Integrates with autocomplete, updates display via WebSocket.                                                                                                            |
| **Red Side desc**   | `ADD SCORE` Button          | `[data-score-delta="1"]`  | `js/ingame.js`                       | 🟢 **Working**| Stores `red-score`, sends `score-update` over BroadcastChannel and WebSocket.                                                                                            |
| **Red Side desc**   | `DEDUCT SCORE` Button       | `[data-score-delta="-1"]` | `js/ingame.js`                       | 🟢 **Working**| Same as ADD SCORE, minus one (never below 0).                                                                                                                            |
| **Red Side desc**   | `Upload Logo` Input         | `.team-logo-upload`     | `js/showLogo.js`                       | 🟢 **Working**| Handles file upload, saves Base64 data to localStorage, and syncs via BroadcastChannel and WebSocket.                                                                   |
| **Red Side desc**   | `CAMERA LINK` Input         | `#team-cam-link-2`      | `js/control.js`                        | 🟡 **Not shown**| Saved to `localStorage` and swapped by SWITCH TEAMS, but no overlay reads it yet (kept for the planned in-game player cams, `ingame-cam`). |
| **Red Side cams**   | `CAMERA LINK` Inputs (6-10) | `#cam-6` to `#cam-10`   | `js/control.js`                        | 🟡 **Not shown**| Saved to `localStorage` and swapped by SWITCH TEAMS, but no overlay reads it yet (kept for the planned in-game player cams, `ingame-cam`). |
| **Red Side names**  | Player Names (6-10)         | `#input-name-6` to `10` | `js/control.js`                        | 🟢 **Working**| Updates display in real-time via `BroadcastChannel` and WebSocket.                                                                                                      |
| **Red Side picks**  | Hero Pick Inputs (6-10)     | `#pick-6` to `#pick-10` | `js/control.js` / `js/autocomplete.js` | 🟢 **Working**| Integrates with autocomplete, updates display via WebSocket.                                                                                                            |
| **Red Side swap**   | `swap` Buttons (6-10)       | `#swap-6` to `#swap-10` | `js/swap.js`                           | 🟢 **Working**| Trades heroes between two players of the same team. Syncs over localStorage, BroadcastChannel and WebSocket, and the display renders it silently.                       |
| **Red Side bans**   | Ban Inputs (6-10)           | `#ban-6` to `#ban-10`   | `js/control.js` / `js/autocomplete.js` | 🟢 **Working**| Integrates with autocomplete, updates display via WebSocket.                                                                                                            |
| **Draft Control**   | `RESET DRAFT` Button        | `#reset`                | `js/control.js`                        | 🟢 **Working**| Clears inputs, local storage, and sends reset command via BroadcastChannel & WebSocket.                                                                                 |
| **Draft Control**   | `SWITCH TEAMS` Button       | `#switch`               | `js/control.js`                        | 🟢 **Working**| Swaps all inputs, team names, logos, camera links, picks, and bans, writes them to localStorage, and syncs across BroadcastChannel and WebSocket.                       |
| **Draft Control**   | `SHOW DISPLAY` Button       | `#show-display-button`  | `js/obsWebsocket/showDisplay.js`       | 🟢 **Working**| Creates (or repoints) the "Draft Overlay" browser source in OBS's current scene, using the OBS SETTINGS address and password (`js/obsWebsocket/obsClient.js`). |
| **Team Control**    | `CLEAR NAMES` Button        | `#clear-names`          | `js/clear.js`                          | 🟢 **Working**| Clears names locally, via `BroadcastChannel`, and via WebSocket for remote displays.                                                                                    |
| **Team Control**    | `CLEAR PICKS` Button        | `#clear-picks`          | `js/clear.js`                          | 🟢 **Working**| Clears picks locally, via `BroadcastChannel`, and via WebSocket for remote displays.                                                                                    |
| **Team Control**    | `CLEAR BANS` Button         | `#clear-bans`           | `js/clear.js`                          | 🟢 **Working**| Clears bans locally, via `BroadcastChannel`, and via WebSocket for remote displays.                                                                                     |
| **Team Control**    | `CLEAR SCORES` Button       | `#clear-scores`         | `js/clear.js`                          | 🟢 **Working**| Clears scores from localStorage and syncs via `BroadcastChannel` and WebSocket.                                                                                         |
| **Team Control**    | `CLEAR LOGO` Button         | `#clear-logos`          | `js/showLogo.js`                       | 🟢 **Working**| Clears logos from localStorage and syncs via `BroadcastChannel` and WebSocket.                                                                                          |
| **Team Control**    | `CLEAR CAM LINK` Button     | `#clear-cam-links`      | `js/clear.js`                          | 🟢 **Working**| Clears individual cam links (`#cam-1` to `10`) and team cam links, syncs via `BroadcastChannel` and WebSocket.                                                          |
| **Match Info**      | `GAME NUMBER` Input         | `#gameNumberInput`      | `js/control.js` / `js/display.js` | 🟢 **Working**| Listens for input, saves to `localStorage`, and syncs via `BroadcastChannel` and WebSocket.                                                             |
| **Match Info**      | `MATCH NUMBER` Input        | `#matchNumberInput`     | `js/control.js` / `js/display.js` | 🟢 **Working**| Listens for input, saves to `localStorage`, and syncs via `BroadcastChannel` and WebSocket.                                                             |
| **Match Info**      | `Select Match` Dropdown     | `#customMenu`           | `js/control.js` / `js/display.js` | 🟢 **Working**| Saves round name to `localStorage`, broadcasts via `BroadcastChannel` and WebSocket, and initializes correctly on display load.                         |
| **Match Info**      | `THEME` PEARL / OBSIDIAN    | `[data-setting="overlay-theme"]` | `js/overlaySettingsController.js` / `js/overlayTheme.js` | 🟢 **Working**| Stores `overlay-theme` (`light` = Pearl, `dark` = Obsidian, the default) and sends `{type: "overlay-theme", value}` over BroadcastChannel and WebSocket. Every overlay page sets `<html data-theme>` (tokens in `css/chrome.css`), asks for it on connect (`overlay-theme-request`) and keeps it through `js/stateMirror.js`. Kept across RESET DRAFT. |
| **Sponsor Slideshow** | `DRAFT LAYOUT` CLASSIC / CAMERA | `[data-setting="draft-layout"]` | `js/overlaySettingsController.js` / `js/draftLayout.js` | 🟢 **Working**| Stores `draft-layout` (`classic`, the default, or `camera`) and sends `{type: "draft-layout", value}`. `display.html` sets `<html data-layout>`. CAMERA puts the draft in a band at the bottom over a camera feed: no caster cams or center slideshow, and the player photo rises in front of the picking slot. Same request on connect, mirror case and keep-on-reset as THEME. |
| **Timer Control**   | `START` Button              | `#startBtn`             | `js/timer.js`                          | 🟢 **Working**| Starts the phase countdown. Saves `draftState` (with `endsAt`) and sends `draft-phase` over BroadcastChannel and WebSocket, so a tablet controller drives the overlay too. |
| **Timer Control**   | `RESET` Button              | `#resetPhase`           | `js/timer.js`                          | 🟢 **Working**| Resets phase to 0, stops timer.                                                                                                                                         |
| **Timer Control**   | `NEXT PHASE` Button         | `#nextPhaseBtn`         | `js/timer.js`                          | 🟢 **Working**| Advances phase and auto-starts the timer. Shows a toast (not an alert) when the draft is complete.                                                                       |

---

## 3. Detailed Bugs & Sync Inconsistencies

### A. The Remote Display Sync Gap
*   Fixed 2026-11-07: hero swaps send `{type: "hero-swap"}` over BroadcastChannel and WebSocket.
*   Fixed 2026-11-14 (`AUDITS/2026-11-14-frontend-audit.md`): the draft timer and phase now go over the WebSocket (`draft-phase`), and every page saves what it receives into its own localStorage (`js/stateMirror.js`). Changes made on a tablet controller therefore survive OBS reloads and page switches, and the OBS dock controller's inputs follow the tablet.
*   Fixed 2026-11-30: `js/stateMirror.js` imported `js/stateMirrorCore.js` without a `?v=`, so OBS could keep a cached mirror without the `overlay-theme` / `draft-layout` cases, and a theme or layout change made on the tablet wasn't saved into OBS's storage. Both imports are versioned now (`?v=2` at every import site).

---

## 4. Missing Functions That Need Work

### A. In-game cams and one-shot events
*   `ingame-cam` and `ingame-event` (turtle / lord / replay / item check) are sent by `js/ingame.js` but `gameDisplay.html` doesn't render them yet. The player CAMERA LINK inputs are meant to feed the cam view.
