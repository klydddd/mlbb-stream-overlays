# Two-PC setup: spectator Mac + broadcast PC

The **spectator PC** (Mac) runs the MLBB spectator view and the stats reader.
The **broadcast PC** (Windows) runs OBS, the overlay server and the controller.
The reader sends kills / lord / tower / gold over the network to the broadcast PC's server,
and the overlays in OBS show them.

```
Spectator Mac                         Broadcast PC (Windows)
MLBB spectator view                   overlay server :8080
Start-Stats-Reader.command  ──LAN──▶  OBS (overlays + controller dock)
```

Both PCs must be on the **same network** (same Wi-Fi / router).

## 1. Broadcast PC (Windows)

1. Get the latest project: `git pull` in the project folder.
2. Double-click **`Start-Stats-Reader.bat`** and choose **4** (start the overlay server and show the OBS links).
   - If Windows Firewall asks about Python, tick **Private networks** and click **Allow**.
   - Keep this window open. Closing it stops the server.
3. Paste the controller address when asked, e.g. `http://localhost:8080/controller.html?room=abc123`.
   It prints the OBS links for that room.
4. In OBS:
   - Controller dock: **Docks > Custom Browser Docks**, URL `http://localhost:8080/controller.html?room=abc123`.
   - Overlays: **Sources > + > Browser**, paste each link, width **1920**, height **1080**.
   - Use `localhost:8080` links, not the Vercel site: the Vercel site has no relay, so live stats never reach it.
5. Find this PC's address: open Command Prompt, run `ipconfig`, note the **IPv4 Address** (e.g. `192.168.1.50`).

## 2. Spectator Mac

Spectator PC on Windows instead? Use **`Start-Stats-Reader.bat`** there: the menu numbers are the same.

1. Double-click **`Start-Stats-Reader.command`**. The first run installs what it needs (a few minutes, needs internet).
   - If the capture picture is one solid colour: **System Settings > Privacy & Security > Screen Recording**,
     turn on **Terminal**, quit Terminal and start again.
2. Choose **5 Set the broadcast PC address** and type the broadcast PC's IPv4 address (e.g. `192.168.1.50`).
   It should say **"The overlay server on the broadcast PC answered."** If not, see Troubleshooting.
   The menu now shows `Stats go to: ws://192.168.1.50:8080/ws`. It remembers this between runs.
3. Boxes: the calibration in `backend/ingame_stats_config.json` comes with the project. If the spectator
   window has a different size or layout than when it was calibrated, choose **1** to set up the boxes again.
4. Open a match in the spectator view, choose **2** (or **3** to see a preview window first), and paste the
   **same controller address** as on the broadcast PC. Only the `?room=` code matters.

To go back to a single PC, choose **5** and type `LOCAL`.

## Before going live

- [ ] Broadcast PC: server window (choice 4) is open.
- [ ] Mac: menu shows the broadcast PC address, choice 5 says it answered.
- [ ] Same `?room=` code in the controller, the OBS links and the reader.
- [ ] With the reader running on a live match, the kills on the in-game overlay in OBS change when a hero dies.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Nothing answered at …/api/health" | Server not running on the broadcast PC (choice 4), wrong IP, PCs on different networks, or Windows Firewall blocking port 8080 (allow Python on Private networks, or add an inbound rule for TCP 8080). |
| It worked yesterday, not today | The broadcast PC's IP changed (router restart). Run `ipconfig` again and re-enter it with choice 5. |
| Reader runs but OBS shows no stats | Room codes differ, or OBS loads the Vercel site instead of `http://localhost:8080/…`. |
| Numbers read wrong | Spectator window size changed since calibration: choice 1 to set the boxes again, choice 3 to check. |
