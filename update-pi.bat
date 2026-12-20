@echo off
rem Tells the ticker to get the latest code from GitHub right now, instead of waiting
rem for its nightly check. Push your changes to GitHub first. Works while this PC can
rem reach the Pi (same Wi-Fi). Change these two lines if yours differ:
set PI=pi@ledmatrix.local
set FOLDER=~/stock-sports-screen
ssh -t %PI% "sudo %FOLDER%/deploy/update.sh"
echo.
pause
