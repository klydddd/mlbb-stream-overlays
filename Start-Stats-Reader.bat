@echo off
setlocal EnableExtensions
title MLBB Stats Reader
rem ------------------------------------------------------------------
rem  Double-click this file to run the in-game stats reader
rem  (backend\ingame_stats_bot.py) on Windows. The first run installs
rem  everything it needs into backend\.stats-venv (takes a few minutes).
rem ------------------------------------------------------------------

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "VENV=%BACKEND%\.stats-venv"
set "VPY=%VENV%\Scripts\python.exe"
rem Bump this when the package list below changes, so old installs update themselves.
set "SETUP_VERSION=2"
set "PACKAGES=opencv-python numpy mss pygetwindow pywin32 websocket-client fastapi uvicorn[standard] rapidocr-onnxruntime"
set "PYTHONUTF8=1"
set "BOXES_FILE=%BACKEND%\ingame_stats_config.json"
rem The broadcast PC's relay (set with menu choice 5), kept per PC in the gitignored venv folder.
set "WS_FILE=%VENV%\ws-url.txt"
if not defined WS_URL if exist "%WS_FILE%" set /p WS_URL=<"%WS_FILE%"

if not exist "%BACKEND%\ingame_stats_bot.py" (
    echo.
    echo  This file must stay in the main project folder, next to the "backend" folder.
    echo  Move it back there and try again.
    goto :fail
)

rem ================= one-time setup =================
set "NEED_SETUP="
if not exist "%VPY%" set "NEED_SETUP=1"
if not exist "%VENV%\setup-%SETUP_VERSION%.txt" set "NEED_SETUP=1"
if not defined NEED_SETUP goto :menu

echo.
echo  First-time setup: installing what the stats reader needs.
echo  This takes a few minutes and needs internet. Please wait...
echo.

call :find_python
if not defined PY goto :no_python

if not exist "%VPY%" (
    %PY% -m venv "%VENV%"
    if errorlevel 1 goto :setup_failed
)
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check -q
"%VPY%" -m pip install --disable-pip-version-check %PACKAGES%
if errorlevel 1 goto :setup_failed
echo done> "%VENV%\setup-%SETUP_VERSION%.txt"
echo.
echo  Setup finished.

rem ================= menu =================
:menu
cls
echo.
echo  =========================================
echo     MLBB STATS READER
echo  =========================================
echo.
call :has_boxes
if errorlevel 1 (
    echo   FIRST TIME? Choose 1 first to mark where the numbers are.
) else (
    echo   Have that window open with a match on screen, then choose 2.
)
if defined WS_URL echo   Stats go to: %WS_URL%
if not defined WS_URL echo   Stats go to: the overlay server on this PC
echo.
echo   1  Set up the boxes  - first time, or if the stream layout changed
echo   2  Start reading stats
echo   3  Start reading stats with a preview window - to check it works
echo   4  Start the overlay server and show the OBS links  (no stats reader)
echo   5  Set the broadcast PC address  - when OBS runs on another PC
echo   6  Set up the player boxes  - for the gold board, item check and post-game
echo   7  Set up the post-match boxes  - sharp hero and item icons on the post-game summary
echo   8  Test the post-match boxes on a screenshot  - check page, nothing is saved
echo   9  Set up the draft boxes  - auto-fill picks and bans from the draft screen
echo  10  Quit
echo.
set "CHOICE="
set /p "CHOICE=  Type a number and press Enter: "
if "%CHOICE%"=="1" goto :calibrate
if "%CHOICE%"=="2" goto :run
if "%CHOICE%"=="3" goto :run_debug
if "%CHOICE%"=="4" goto :serve_only
if "%CHOICE%"=="5" goto :set_relay
if "%CHOICE%"=="6" goto :calibrate_players
if "%CHOICE%"=="7" goto :calibrate_postgame
if "%CHOICE%"=="8" goto :test_postgame_boxes
if "%CHOICE%"=="9" goto :calibrate_draft
if "%CHOICE%"=="10" exit /b 0
goto :menu

rem Ask for the broadcast PC's address and save it as WS_URL. No WS_URL = the server on this PC.
:set_relay
cls
echo.
echo  BROADCAST PC ADDRESS
echo  --------------------
echo  Use this when OBS runs on another PC. On that PC, double-click
echo  Start-Stats-Reader.bat and choose 4 (starts the overlay server).
echo  Then type that PC's IP address here, e.g. 192.168.1.50
echo  (on that PC: open Command Prompt, run ipconfig, look for IPv4 Address).
echo  A full address like ws://192.168.1.50:8080/ws works too.
echo.
if defined WS_URL echo  Now: %WS_URL%
if not defined WS_URL echo  Now: this PC (no broadcast PC set)
echo  Press Enter to keep it, or type LOCAL to send to this PC again.
echo.
set "ADDR="
set /p "ADDR=  Broadcast PC address: "
if not defined ADDR goto :menu
set "ADDR=%ADDR:"=%"
set "ADDR=%ADDR: =%"
if /i "%ADDR%"=="LOCAL" goto :set_relay_local
"%VPY%" "%BACKEND%\obs_links.py" --relay "%ADDR%" > "%VENV%\ws-new.txt"
if errorlevel 1 (
    type "%VENV%\ws-new.txt"
    goto :set_relay_end
)
move /y "%VENV%\ws-new.txt" "%WS_FILE%" >nul
set /p WS_URL=<"%WS_FILE%"
echo.
"%VPY%" -c "import sys, urllib.request; urllib.request.urlopen(sys.argv[1].removesuffix('/ws').replace('ws', 'http', 1) + '/api/health', timeout=3)" "%WS_URL%" >nul 2>&1
if errorlevel 1 (
    echo  Saved, but nothing answered at %WS_URL%
    echo  Check that the overlay server runs on the broadcast PC ^(choice 4 there^),
    echo  that both PCs are on the same network, and that its firewall allows port 8080.
) else (
    echo  Saved. The overlay server on the broadcast PC answered.
)
goto :set_relay_end
:set_relay_local
set "WS_URL="
if exist "%WS_FILE%" del "%WS_FILE%"
echo  Stats go to the overlay server on this PC again.
:set_relay_end
echo.
pause
goto :menu

rem The post-match check page: draw the post-match boxes on a screenshot and see what the reader
rem makes of them. Uses the server on this PC even when a broadcast PC is set; saves nothing.
:test_postgame_boxes
cls
echo.
echo  TEST THE POST-MATCH BOXES  (nothing is saved)
echo  ---------------------------------------------
call :ensure_local_server
if errorlevel 1 goto :test_postgame_boxes_end
"%VPY%" -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/api/postgame/samples', timeout=10)" >nul 2>&1
if errorlevel 1 (
    echo.
    echo  The overlay server running on this PC is an older version without the check page.
    echo  Close its window ^(MLBB overlay server^), then choose this again.
    goto :test_postgame_boxes_end
)
echo.
echo  Same room as your controller, so "Send to summary" reaches its summary page.
echo  Open the controller in your browser and copy its address from the top bar,
echo  paste it below - right-click pastes in this window - then press Enter.
echo.
:test_postgame_boxes_url
set "URL="
set /p "URL=  Controller address: "
"%VPY%" "%BACKEND%\obs_links.py" --check "%URL%" > "%VENV%\check-url.txt"
if errorlevel 1 (
    type "%VENV%\check-url.txt"
    goto :test_postgame_boxes_url
)
set /p CHECK=<"%VENV%\check-url.txt"
start "" "%CHECK%"
echo.
echo  The check page is open in your browser:  %CHECK%
echo  1. Open a post-match screenshot ^(or pick a sample from the list^).
echo  2. Draw the boxes it asks for: per half, row 1 portrait, row 1 items 1-6, row 5 portrait.
echo  3. Each slot shows your crop above the icon the reader matched; red ? = not sure.
echo     Drag a box to move it, its corner to resize it: every change reads again.
echo  4. Send to summary shows the read on the post-game summary in that room ^(nothing saved^);
echo     Clear preview puts it back.
echo  Leave the overlay server window open while you test.
:test_postgame_boxes_end
echo.
pause
goto :menu

:calibrate_draft
cls
echo.
echo  SET UP THE DRAFT BOXES  (picks and bans fill in on the controller by themselves)
echo  ------------------------------------------------------------------------------
echo  1. Have the draft screen on screen with a ban or pick banner in the middle
echo     ^("Hirara"^) and the countdown at the top ^(00:23^).
echo  2. Each step: first drag around a part of the screen to zoom in, press Enter,
echo     then drag a box around the thing it names, press Enter.
echo  3. Box the banner's hero-name line wide, 1/4 to 3/4 of the screen: the name
echo     drifts sideways. Start the reader before the draft: it counts the phases.
echo  4. Only the controller with THIS CONTROLLER RUNS OBS ticked fills its boxes.
echo.
pushd "%BACKEND%"
"%VPY%" ingame_stats_bot.py calibrate-draft
set "RESULT=%ERRORLEVEL%"
popd
echo.
if "%RESULT%"=="0" (
    echo  Draft boxes saved. Start reading stats to fill the draft during the next game.
) else (
    echo  Setup did not finish. Read the message above, then try again.
)
echo.
pause
goto :menu

:calibrate_postgame
cls
echo.
echo  SET UP THE POST-MATCH BOXES  (sharp icons on the post-game summary)
echo  ---------------------------------------------------------------------
echo  1. Have the post-match table on screen: the list of all 10 players with
echo     their items, after VICTORY / DEFEAT.
echo  2. The same window as "Set up the boxes" is used ^(or pick it from the list^).
echo  3. Each step: first drag around one half of the table to zoom in, press Enter,
echo     then drag a tight box around each round portrait or item it names, press Enter.
echo  4. Only row 1 and row 5 are boxed; rows 2 to 4 are filled in between them.
echo.
pushd "%BACKEND%"
"%VPY%" ingame_stats_bot.py calibrate-postgame
set "RESULT=%ERRORLEVEL%"
popd
echo.
if "%RESULT%"=="0" (
    echo  Post-match boxes saved. The reader now reads that screen after each game.
) else (
    echo  Setup did not finish. Read the message above, then try again.
)
echo.
pause
goto :menu

:calibrate_players
call :has_boxes >nul
if errorlevel 1 (
    echo.
    echo  The top bar boxes are not set up yet. Choose 1 first.
    echo.
    pause
    goto :menu
)
cls
echo.
echo  SET UP THE PLAYER BOXES  (gold board, item check, post-game)
echo  -------------------------------------------------------------
echo  1. Have a match on screen, mid-game, with the bottom panel ^(gold and items^)
echo     and both KDA lists open.
echo  2. The same window as "Set up the boxes" is used ^(or pick it from the list^).
echo  3. Each step: first drag around a part of the picture to zoom in, press Enter,
echo     then drag a box around each thing it names and press Enter.
echo  4. Only row 1 and row 5 are boxed; rows 2 to 4 are filled in between them.
echo.
pushd "%BACKEND%"
"%VPY%" ingame_stats_bot.py calibrate-players
set "RESULT=%ERRORLEVEL%"
popd
echo.
if "%RESULT%"=="0" (
    echo  Player boxes saved. Choose 2 to start reading stats.
) else (
    echo  Setup did not finish. Read the message above, then try again.
)
echo.
pause
goto :menu

:calibrate
cls
echo.
echo  SET UP THE BOXES
echo  ----------------
echo  1. Make sure the MLBB spectator view is open with a match on screen.
echo  2. Pick that window from the list below by typing its number.
echo  3. A picture opens. Drag a box around the whole top stats bar, press Enter.
echo  4. Then for each number it names, drag a box around just the digits, press Enter.
echo     No such number on screen? Just press Enter to skip it.
echo  5. At the end a preview shows the numbers in white. Press any key to close it.
echo.
pushd "%BACKEND%"
"%VPY%" ingame_stats_bot.py calibrate
set "RESULT=%ERRORLEVEL%"
popd
call :has_boxes >nul
if errorlevel 1 set "RESULT=1"
if "%RESULT%"=="0" (
    echo.
    echo  Boxes saved. Now choose 2 to start reading stats.
) else (
    echo.
    echo  Setup did not finish. Read the message above, then try again.
)
echo.
pause
goto :menu

:run_debug
set "EXTRA=--debug"
goto :run_common

:run
set "EXTRA="

:run_common
call :has_boxes >nul
if errorlevel 1 (
    echo.
    echo  The boxes are not set up yet. Choose 1 first.
    echo.
    pause
    goto :menu
)
cls
call :ensure_server
echo.
call :ask_url
echo  Reading stats now. To STOP: close this window, or press Ctrl+C
echo  and answer N to "Terminate batch job" to get back to the menu.
echo.
pushd "%BACKEND%"
"%VPY%" ingame_stats_bot.py run --room "%URL%" %EXTRA%
popd
echo.
echo  The stats reader stopped.
pause
goto :menu

rem Overlay server + OBS links only: needs no boxes, for PCs that don't read stats.
:serve_only
cls
if defined WS_URL (
    echo.
    echo  WS_URL is set, so the overlays use the server at %WS_URL%, not one on this PC.
) else (
    call :ensure_server
    if errorlevel 1 goto :serve_only_end
)
echo.
call :ask_url
if not defined WS_URL echo  Leave the overlay server window open while you stream.
:serve_only_end
echo.
pause
goto :menu

rem ================= helpers =================

rem The boxes live in backend\ingame_stats_config.json (written by "calibrate", read by "run").
rem A config from an earlier setup, or copied from another PC, counts as set up.
rem Prints which window they are for; fails when there are none.
:has_boxes
"%VPY%" -c "import json, sys; c = json.load(open(sys.argv[1], encoding='utf-8')); n = len(c.get('regions') or ()) or sys.exit(1); print('  Boxes are set up (' + str(n) + ' boxes for: ' + (c.get('window') or 'the window picked during setup') + ').')" "%BOXES_FILE%" 2>nul
exit /b %ERRORLEVEL%

rem Ask for the controller address until it has a room code, then print the OBS links.
rem Leaves the address in URL.
:ask_url
echo  Open the controller in your browser and copy its address from the top bar.
echo  It looks like: http://localhost:8080/controller.html?room=abc123
echo  Paste it below - right-click pastes in this window - then press Enter.
echo.
:ask_url_again
set "URL="
set /p "URL=  Controller address: "
rem Prints the links to paste into OBS; fails when the address has no room code.
"%VPY%" "%BACKEND%\obs_links.py" "%URL%"
if errorlevel 1 goto :ask_url_again
exit /b 0

:ensure_server
rem The overlays talk through the local server on port 8080. Start it if it is not running.
rem (Skipped when WS_URL points the reader at a server somewhere else.)
if defined WS_URL (
    echo  Sending to the overlay server on the broadcast PC: %WS_URL%
    exit /b 0
)
:ensure_local_server
call :server_up
if not errorlevel 1 (
    echo  Overlay server is running.
    exit /b 0
)
echo  Starting the overlay server in a new window. Leave that window open.
start "MLBB overlay server - keep this window open" /D "%BACKEND%\server" "%VPY%" -m uvicorn server:app --port 8080 --host 0.0.0.0
for /l %%i in (1,1,15) do (
    timeout /t 1 /nobreak >nul
    call :server_up
    if not errorlevel 1 (
        echo  Overlay server is running.
        exit /b 0
    )
)
echo  The overlay server did not start. Check its window for an error message.
exit /b 1

:server_up
"%VPY%" -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/api/health', timeout=2)" >nul 2>&1
exit /b %ERRORLEVEL%

:find_python
rem Prefer the "py" launcher (comes with python.org and winget installs), then "python".
rem The "python" that only opens the Microsoft Store fails the test below, so it is skipped.
set "PY="
py -3.12 -c "import sys" >nul 2>&1 && set "PY=py -3.12" && exit /b 0
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1 && set "PY=py -3" && exit /b 0
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1 && set "PY=python" && exit /b 0
exit /b 1

:no_python
echo  Python is not installed on this computer, and the stats reader needs it.
echo.
where winget >nul 2>&1
if errorlevel 1 goto :no_python_manual
set "ANSWER="
set /p "ANSWER=  Install Python now? Type Y and press Enter: "
if /i not "%ANSWER%"=="Y" goto :no_python_manual
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
echo.
echo  When the install has finished, CLOSE this window and double-click
echo  Start-Stats-Reader.bat again to continue the setup.
goto :fail

:no_python_manual
echo  Install Python 3.12 from https://www.python.org/downloads/
echo  During install, TICK the box "Add python.exe to PATH".
echo  Then double-click Start-Stats-Reader.bat again.
goto :fail

:setup_failed
echo.
echo  Setup failed. Check your internet connection and try again.
echo  If it keeps failing, send a photo of this window to whoever set up the stream.
goto :fail

:fail
echo.
pause
exit /b 1
