@echo off
rem Tells the ticker to get the latest code from GitHub right now, instead of waiting
rem for its nightly check. Push your changes to GitHub first. Works when this PC can
rem reach the Pi: on the same Wi-Fi (ledmatrix.local), or from anywhere once Tailscale
rem is set up on both (ledmatrix; see README > Reaching the Pi from somewhere else).
set FOLDER=~/stock-sports-screen
ssh -o ConnectTimeout=6 -t pi@ledmatrix.local "sudo %FOLDER%/deploy/update.sh"
if errorlevel 255 (
  echo Not on the same Wi-Fi: trying over Tailscale...
  ssh -o ConnectTimeout=10 -t pi@ledmatrix "sudo %FOLDER%/deploy/update.sh"
)
echo.
pause
