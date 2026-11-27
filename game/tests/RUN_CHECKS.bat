@echo off
setlocal
cd /d "%~dp0.."
set "GODOT_EXE=%~1"
if not defined GODOT_EXE set /p "GODOT_EXE=Full path to the pinned Godot console EXE: "
set "GODOT_EXE=%GODOT_EXE:"=%"
if not exist "%GODOT_EXE%" exit /b 1
"%GODOT_EXE%" --headless --editor --path "%CD%" --import > tests\import.log 2>&1
if errorlevel 1 goto failed
findstr /C:"SCRIPT ERROR:" /C:"ERROR:" tests\import.log >nul
if not errorlevel 1 goto failed
call :suite regression
if errorlevel 1 goto failed
call :suite mobile_regression --mobile-preview
if errorlevel 1 goto failed
call :suite foundation_regression --mobile-preview
if errorlevel 1 goto failed
call :suite content_regression --mobile-preview
if errorlevel 1 goto failed
echo Native checks passed. Physical iPhone/iPad Safari testing remains required.
exit /b 0
:suite
"%GODOT_EXE%" --headless --audio-driver Dummy --path "%CD%" --script res://tests/%1.gd -- %2 > tests\%1.log 2>&1
if errorlevel 1 exit /b 1
findstr /C:"SCRIPT ERROR:" /C:"ERROR:" tests\%1.log >nul
if not errorlevel 1 exit /b 1
findstr /R /C:"RESULT: [0-9][0-9]* passed; 0 failed$" tests\%1.log >nul
exit /b %errorlevel%
:failed
echo Check the logs in game\tests. No files were published.
exit /b 1
