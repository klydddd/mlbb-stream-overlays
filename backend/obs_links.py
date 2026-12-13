"""Print the overlay links to paste into OBS browser sources, for one controller URL.

Used by Start-Stats-Reader.bat / Start-Stats-Reader.command:
    python obs_links.py "http://localhost:8080/controller.html?room=abc123"
    python obs_links.py --check "<controller URL>"   # only the post-match check page's address, for that room
Exits 1 (with a message) when the URL has no ?room= code.
"""

import os
import re
import sys
from urllib.parse import quote

# (page, what it is) - every OBS browser source is 1920 x 1080
OVERLAYS = [
    ("display.html", "Draft overlay (moves on to the heroes lineup and the in-game HUD by itself)"),
    ("gameDisplay.html", "In-game HUD on its own (only if it has its own OBS scene)"),
    ("waiting.html", "Waiting / break screen"),
    ("cams.html", "Caster cams screen (cams, sponsors, next match)"),
    ("mvp.html", "MVP screen (set from the MVP controller below)"),
]


def main():
    args = sys.argv[1:]
    check = bool(args) and args[0] == "--check"
    url = (args[1 if check else 0] if len(args) > (1 if check else 0) else "").strip().strip('"')
    found = re.search(r"[?&]room=([^&#\s]+)", url)
    if not found:
        print("  That address has no ?room= code in it. Copy the whole address from the controller.")
        return 1
    room = found.group(1)
    if check:  # encoded: the launchers hand it to the shell / start
        print(f"http://localhost:8080/postgame-check.html?room={quote(room, safe='-_.~')}")
        return 0
    # The readers send to the relay on this PC, and the hosted site (Vercel) has no relay,
    # so overlays loaded from it never get WebSocket-only messages like ingame-stats.
    base = "http://localhost:8080/"

    print()
    if os.environ.get("WS_URL"):
        # The reader sends to the broadcast PC's relay; OBS there loads its own localhost.
        print("  The stats go to the broadcast PC. Paste these links into OBS ON THAT PC.")
        print()
    elif not re.match(r"https?://(localhost|127\.0\.0\.1)[:/]", url):
        print("  NOTE: that controller isn't on localhost. Live stats only reach pages on")
        print(f"  {base}, so open the controller (and the OBS dock) at:")
        print(f"    {base}controller.html?room={room}")
        print()
    print(f"  OBS LINKS  (room {room})")
    print("  ---------")
    print("  In OBS: Sources > + > Browser, paste one link as the URL, set width 1920 and height 1080.")
    print()
    for page, label in OVERLAYS:
        print(f"  {label}:")
        print(f"    {base}{page}?room={room}")
        print()
    print("  MVP controller (a normal browser tab, any device on this network; not an OBS source):")
    print(f"    {base}mvp-controller.html?room={room}")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
