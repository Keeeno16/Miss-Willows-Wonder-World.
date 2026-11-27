@echo off
cd /d "%~dp0"
echo Open http://localhost:8765/Voice_Studio.html in Chrome or Edge.
echo This server is local to this PC. No recordings are uploaded.
echo Press Ctrl+C in this window when finished.
where py >nul 2>nul
if %errorlevel%==0 (
  py -m http.server 8765 --bind 127.0.0.1
) else (
  python -m http.server 8765 --bind 127.0.0.1
)
pause
