@echo off
rem Adds new screens and settings from config.example.toml to your config.toml,
rem without changing anything you've set. Safe to run any time, as often as you like.
rem (The Pi does this by itself after every update.)
cd /d "%~dp0"
python -m ledmatrix.config_update %*
echo.
pause
