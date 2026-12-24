@echo off
rem Starts the Gmail poller. Double-click this file, or run it from a terminal.
title Qalam and Leaf poller
cd /d "%~dp0"
where uv >nul 2>nul || set "PATH=%USERPROFILE%\.local\bin;%PATH%"
uv run python -m app.poller
echo.
echo The poller stopped. Read the error above, then press any key to close.
pause >nul
