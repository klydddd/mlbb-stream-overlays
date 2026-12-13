#!/bin/bash
# ------------------------------------------------------------------
#  Double-click this file in Finder to run the in-game stats reader
#  (backend/ingame_stats_bot.py) on a Mac. The first run installs
#  everything it needs into backend/.stats-venv-mac (takes a few minutes).
#  Mac version of Start-Stats-Reader.bat.
# ------------------------------------------------------------------

ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$ROOT/backend"
VENV="$BACKEND/.stats-venv-mac"
VPY="$VENV/bin/python"
# Bump this when the package list below changes, so old installs update themselves.
SETUP_VERSION=2
PACKAGES=(opencv-python numpy mss pyobjc-framework-Quartz websocket-client fastapi "uvicorn[standard]" rapidocr-onnxruntime)
export PYTHONUTF8=1
SERVER_PID=""
SERVER_LOG="$VENV/server.log"
BOXES_FILE="$BACKEND/ingame_stats_config.json"
# The broadcast PC's relay (set with menu choice 5), kept per Mac in the gitignored venv folder.
WS_FILE="$VENV/ws-url.txt"
[ -z "$WS_URL" ] && [ -f "$WS_FILE" ] && WS_URL="$(cat "$WS_FILE")"
export WS_URL

printf '\033]0;MLBB Stats Reader\007'   # window title

pause() { echo; read -r -p "  Press Enter to continue..." _; }

fail() {
    echo
    read -r -p "  Press Enter to close..." _
    exit 1
}

# Stop the overlay server this window started when the window closes.
cleanup() { [ -n "$SERVER_PID" ] && kill "$SERVER_PID" 2>/dev/null; }
trap cleanup EXIT
trap 'exit 0' HUP INT TERM

if [ ! -f "$BACKEND/ingame_stats_bot.py" ]; then
    echo
    echo "  This file must stay in the main project folder, next to the \"backend\" folder."
    echo "  Move it back there and try again."
    fail
fi

# ================= helpers =================

find_python() {
    # Prefer a real python.org / Homebrew install. Plain /usr/bin/python3 comes last: without
    # the Xcode command line tools it only pops up an installer, so it is checked carefully.
    PY=""
    for cand in python3.12 python3.13 python3.11 python3.10 \
                /opt/homebrew/bin/python3 /usr/local/bin/python3 \
                /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
        if command -v "$cand" >/dev/null 2>&1 &&
           "$cand" -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1; then
            PY="$cand"; return 0
        fi
    done
    if xcode-select -p >/dev/null 2>&1 &&
       /usr/bin/python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >/dev/null 2>&1; then
        PY=/usr/bin/python3; return 0
    fi
    return 1
}

no_python() {
    echo "  Python is not installed on this Mac, and the stats reader needs it."
    echo
    if command -v brew >/dev/null 2>&1; then
        read -r -p "  Install Python now? Type Y and press Enter: " ANSWER
        if [ "$ANSWER" = "Y" ] || [ "$ANSWER" = "y" ]; then
            brew install python@3.12
            echo
            echo "  When the install has finished, CLOSE this window and double-click"
            echo "  Start-Stats-Reader.command again to continue the setup."
            fail
        fi
    fi
    echo "  Install Python 3.12 from https://www.python.org/downloads/"
    echo "  Then double-click Start-Stats-Reader.command again."
    fail
}

setup_failed() {
    echo
    echo "  Setup failed. Check your internet connection and try again."
    echo "  If it keeps failing, send a photo of this window to whoever set up the stream."
    fail
}

# The boxes live in backend/ingame_stats_config.json (written by "calibrate", read by "run").
# A config from an earlier setup, or copied from another PC, counts as set up.
has_boxes() {
    "$VPY" - "$BOXES_FILE" <<'PY' >/dev/null 2>&1
import json, sys
cfg = json.load(open(sys.argv[1]))
sys.exit(0 if cfg.get("regions") else 1)
PY
}

# One line saying which window the saved boxes are for, e.g. "8 boxes for: QuickTime Player".
describe_boxes() {
    "$VPY" - "$BOXES_FILE" <<'PY' 2>/dev/null
import json, sys
cfg = json.load(open(sys.argv[1]))
print(f"{len(cfg.get('regions', {}))} boxes for: {cfg.get('window') or 'the window picked during setup'}")
PY
}

server_up() {
    curl -fsS -m 2 http://localhost:8080/api/health >/dev/null 2>&1
}

ensure_server() {
    # The overlays talk through the local server on port 8080. Start it if it is not running.
    # (Skipped when WS_URL points the reader at a server somewhere else.)
    if [ -n "$WS_URL" ]; then
        echo "  Sending to the overlay server on the broadcast PC: $WS_URL"
        return 0
    fi
    if server_up; then
        echo "  Overlay server is running."
        return 0
    fi
    echo "  Starting the overlay server. It stops when you close this window."
    (cd "$BACKEND/server" && exec "$VPY" -m uvicorn server:app --port 8080 --host 0.0.0.0) >"$SERVER_LOG" 2>&1 &
    SERVER_PID=$!
    for _ in $(seq 1 15); do
        sleep 1
        if server_up; then
            echo "  Overlay server is running."
            return 0
        fi
    done
    echo "  The overlay server did not start. Its messages are in:"
    echo "  $SERVER_LOG"
    return 1
}

# ================= one-time setup =================

if [ ! -x "$VPY" ] || [ ! -f "$VENV/setup-$SETUP_VERSION.txt" ]; then
    echo
    echo "  First-time setup: installing what the stats reader needs."
    echo "  This takes a few minutes and needs internet. Please wait..."
    echo
    find_python || no_python
    if [ ! -x "$VPY" ]; then
        "$PY" -m venv "$VENV" || setup_failed
    fi
    "$VPY" -m pip install --upgrade pip --disable-pip-version-check -q
    "$VPY" -m pip install --disable-pip-version-check "${PACKAGES[@]}" || setup_failed
    echo done > "$VENV/setup-$SETUP_VERSION.txt"
    echo
    echo "  Setup finished."
fi

# ================= actions =================

# Ask for the controller address until it has a room code, then print the OBS links.
# Leaves the address in $URL.
ask_url() {
    echo "  Open the controller in your browser and copy its address from the top bar."
    echo "  It looks like: http://localhost:8080/controller.html?room=abc123"
    echo "  Paste it below (Cmd+V), then press Enter."
    echo
    while true; do
        read -r -p "  Controller address: " URL || exit 0
        # prints the links to paste into OBS; fails when the address has no room code
        "$VPY" "$BACKEND/obs_links.py" "$URL" && break
    done
}

# Overlay server + OBS links only: needs no boxes, for PCs that don't read stats.
serve_only() {
    clear
    if [ -n "$WS_URL" ]; then
        echo
        echo "  WS_URL is set, so the overlays use the server at $WS_URL, not one on this Mac."
    elif ! ensure_server; then
        pause
        return
    fi
    echo
    ask_url
    if [ -n "$SERVER_PID" ]; then
        echo "  The overlay server keeps running until you close this window."
    fi
    pause
}

calibrate() {
    clear
    echo
    echo "  SET UP THE BOXES"
    echo "  ----------------"
    echo "  1. Make sure the MLBB spectator view is open with a match on screen."
    echo "  2. Pick that window from the list below by typing its number."
    echo "  3. A picture opens. Drag a box around the whole top stats bar, press Enter."
    echo "  4. Then for each number it names, drag a box around just the digits, press Enter."
    echo "     No such number on screen? Just press Enter to skip it."
    echo "  5. At the end a preview shows the numbers in white. Press any key to close it."
    echo
    echo "  If the picture is all one colour: System Settings > Privacy & Security >"
    echo "  Screen Recording > turn on Terminal, then quit Terminal and start again."
    echo
    if (cd "$BACKEND" && "$VPY" ingame_stats_bot.py calibrate) && has_boxes; then
        echo
        echo "  Boxes saved. Now choose 2 to start reading stats."
    else
        echo
        echo "  Setup did not finish. Read the message above, then try again."
    fi
    pause
}

calibrate_players() {
    if ! has_boxes; then
        echo
        echo "  The top bar boxes are not set up yet. Choose 1 first."
        pause
        return
    fi
    clear
    echo
    echo "  SET UP THE PLAYER BOXES  (gold board, item check, post-game)"
    echo "  -------------------------------------------------------------"
    echo "  1. Have a match on screen, mid-game, with the bottom panel (gold and items)"
    echo "     and both KDA lists open."
    echo "  2. The same window as "Set up the boxes" is used (or pick it from the list)."
    echo "  3. Each step: first drag around a part of the picture to zoom in, press Enter,"
    echo "     then drag a box around each thing it names and press Enter."
    echo "  4. Only row 1 and row 5 are boxed; rows 2 to 4 are filled in between them."
    echo
    if (cd "$BACKEND" && "$VPY" ingame_stats_bot.py calibrate-players); then
        echo
        echo "  Player boxes saved. Choose 2 to start reading stats."
    else
        echo
        echo "  Setup did not finish. Read the message above, then try again."
    fi
    pause
}

calibrate_draft() {
    clear
    echo
    echo "  SET UP THE DRAFT BOXES  (picks and bans fill in on the controller by themselves)"
    echo "  ------------------------------------------------------------------------------"
    echo "  1. Have the draft screen on screen with a ban or pick banner in the middle"
    echo "     (\"Hirara\") and the countdown at the top (00:23)."
    echo "  2. Each step: first drag around a part of the screen to zoom in, press Enter,"
    echo "     then drag a box around the thing it names, press Enter."
    echo "  3. Box the banner's hero-name line wide, 1/4 to 3/4 of the screen: the name"
    echo "     drifts sideways. Start the reader before the draft: it counts the phases."
    echo "  4. Only the controller with THIS CONTROLLER RUNS OBS ticked fills its boxes."
    echo
    if (cd "$BACKEND" && "$VPY" ingame_stats_bot.py calibrate-draft); then
        echo
        echo "  Draft boxes saved. Start reading stats to fill the draft during the next game."
    else
        echo
        echo "  Setup did not finish. Read the message above, then try again."
    fi
    pause
}

calibrate_postgame() {
    clear
    echo
    echo "  SET UP THE POST-MATCH BOXES  (sharp icons on the post-game summary)"
    echo "  ---------------------------------------------------------------------"
    echo "  1. Have the post-match table on screen: the list of all 10 players with"
    echo "     their items, after VICTORY / DEFEAT."
    echo "  2. The same window as \"Set up the boxes\" is used (or pick it from the list)."
    echo "  3. Each step: first drag around one half of the table to zoom in, press Enter,"
    echo "     then drag a tight box around each round portrait or item it names, press Enter."
    echo "  4. Only row 1 and row 5 are boxed; rows 2 to 4 are filled in between them."
    echo
    if (cd "$BACKEND" && "$VPY" ingame_stats_bot.py calibrate-postgame); then
        echo
        echo "  Post-match boxes saved. The reader now reads that screen after each game."
    else
        echo
        echo "  Setup did not finish. Read the message above, then try again."
    fi
    pause
}

# The post-match check page: draw the post-match boxes on a screenshot and see what the reader
# makes of them. Uses the server on this Mac even when a broadcast PC is set; saves nothing.
test_postgame_boxes() {
    clear
    echo
    echo "  TEST THE POST-MATCH BOXES  (nothing is saved)"
    echo "  ---------------------------------------------"
    local WS_URL=""
    if ! ensure_server; then
        pause
        return
    fi
    if ! curl -fsS -m 10 http://localhost:8080/api/postgame/samples >/dev/null 2>&1; then
        echo
        echo "  The overlay server running on this Mac is an older version without the check page."
        echo "  Close the window that started it (or restart the Mac's server), then choose this again."
        pause
        return
    fi
    echo
    echo "  Same room as your controller, so \"Send to summary\" reaches its summary page."
    echo "  Open the controller in your browser and copy its address from the top bar,"
    echo "  paste it below (Cmd+V), then press Enter."
    echo
    local CHECK
    while true; do
        read -r -p "  Controller address: " URL || return
        CHECK="$("$VPY" "$BACKEND/obs_links.py" --check "$URL")" && break
        echo "$CHECK"
    done
    open "$CHECK"
    echo
    echo "  The check page is open in your browser:  $CHECK"
    echo "  1. Open a post-match screenshot (or pick a sample from the list)."
    echo "  2. Draw the boxes it asks for: per half, row 1 portrait, row 1 items 1-6, row 5 portrait."
    echo "  3. Each slot shows your crop above the icon the reader matched; red ? = not sure."
    echo "     Drag a box to move it, its corner to resize it: every change reads again."
    echo "  4. Send to summary shows the read on the post-game summary in that room (nothing saved);"
    echo "     Clear preview puts it back."
    if [ -n "$SERVER_PID" ]; then
        echo
        echo "  The overlay server keeps running until you close this window."
    fi
    pause
}

run_reader() {
    if ! has_boxes; then
        echo
        echo "  The boxes are not set up yet. Choose 1 first."
        pause
        return
    fi
    clear
    ensure_server
    echo
    ask_url
    echo "  Reading stats now. To STOP: press Ctrl+C, or close this window."
    echo
    # Ctrl+C stops only the reader here, not this menu. (A trapped signal resets to the
    # default in the child, so Python still gets Ctrl+C; an ignored one would not.)
    trap ':' INT
    (cd "$BACKEND" && "$VPY" ingame_stats_bot.py run --room "$URL" "$@")
    trap 'exit 0' INT
    echo
    echo "  The stats reader stopped."
    pause
}

# Ask for the broadcast PC's address and save it as WS_URL. Empty WS_URL = the server on this Mac.
set_relay() {
    clear
    echo
    echo "  BROADCAST PC ADDRESS"
    echo "  --------------------"
    echo "  Use this when OBS runs on another PC. On that PC, double-click"
    echo "  Start-Stats-Reader.bat and choose 4 (starts the overlay server)."
    echo "  Then type that PC's IP address here, e.g. 192.168.1.50"
    echo "  (on Windows: open Command Prompt, run ipconfig, look for IPv4 Address)."
    echo "  A full address like ws://192.168.1.50:8080/ws works too."
    echo
    echo "  Now: ${WS_URL:-this Mac (no broadcast PC set)}"
    echo "  Press Enter to keep it, or type LOCAL to send to this Mac again."
    echo
    read -r -p "  Broadcast PC address: " ADDR || exit 0
    ADDR="$(printf '%s' "$ADDR" | tr -d '[:space:]')"
    case "$ADDR" in
        "") return ;;
        [Ll][Oo][Cc][Aa][Ll])
            WS_URL=""; rm -f "$WS_FILE"
            echo "  Stats go to the overlay server on this Mac again."
            pause; return ;;
        ws://*|wss://*) WS_URL="${ADDR%/}" ;;
        *)  # an IP, host:port or a pasted http:// address: keep host[:port], default port 8080
            HOSTPORT="$(printf '%s' "$ADDR" | sed -E 's#^[a-zA-Z]+://##; s#[/?\#].*$##')"
            if [ -z "$HOSTPORT" ]; then echo "  That is not an address."; pause; return; fi
            case "$HOSTPORT" in *:*) ;; *) HOSTPORT="$HOSTPORT:8080" ;; esac
            WS_URL="ws://$HOSTPORT/ws" ;;
    esac
    export WS_URL
    echo "$WS_URL" > "$WS_FILE"
    HEALTH="$(printf '%s' "$WS_URL" | sed -E 's#^ws#http#; s#/ws/?$##')/api/health"
    echo
    if curl -fsS -m 3 "$HEALTH" >/dev/null 2>&1; then
        echo "  Saved. The overlay server on the broadcast PC answered."
    else
        echo "  Saved, but nothing answered at $HEALTH"
        echo "  Check that the overlay server runs on the broadcast PC (choice 4 there),"
        echo "  that both PCs are on the same network, and that its firewall allows port 8080."
    fi
    pause
}

# ================= menu =================

while true; do
    clear
    echo
    echo "  ========================================="
    echo "     MLBB STATS READER"
    echo "  ========================================="
    echo
    if has_boxes; then
        echo "   Boxes are set up ($(describe_boxes))."
        echo "   Have that window open with a match on screen, then choose 2."
    else
        echo "   FIRST TIME? Choose 1 first to mark where the numbers are."
    fi
    echo "   Stats go to: ${WS_URL:-the overlay server on this Mac}"
    echo
    echo "   1  Set up the boxes  - first time, or if the stream layout changed"
    echo "   2  Start reading stats"
    echo "   3  Start reading stats with a preview window - to check it works"
    echo "   4  Start the overlay server and show the OBS links  (no stats reader)"
    echo "   5  Set the broadcast PC address  - when OBS runs on another PC"
    echo "   6  Set up the player boxes  - for the gold board, item check and post-game"
    echo "   7  Set up the post-match boxes  - sharp hero and item icons on the post-game summary"
    echo "   8  Test the post-match boxes on a screenshot  - check page, nothing is saved"
    echo "   9  Set up the draft boxes  - auto-fill picks and bans from the draft screen"
    echo "  10  Quit"
    echo
    read -r -p "  Type a number and press Enter: " CHOICE || exit 0   # input closed
    case "$CHOICE" in
        1) calibrate ;;
        2) run_reader ;;
        3) run_reader --debug ;;
        4) serve_only ;;
        5) set_relay ;;
        6) calibrate_players ;;
        7) calibrate_postgame ;;
        8) test_postgame_boxes ;;
        9) calibrate_draft ;;
        10) exit 0 ;;
    esac
done
