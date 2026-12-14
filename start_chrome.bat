@echo off
setlocal

set "CHROME_PATH=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME_PATH%" set "CHROME_PATH=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME_PATH%" set "CHROME_PATH=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"

if not exist "%CHROME_PATH%" (
    echo [ERROR] Google Chrome tidak ditemukan di lokasi standar Windows.
    echo Pasang Google Chrome terlebih dahulu atau ubah CHROME_PATH di start_chrome.bat.
    pause
    exit /b 1
)

set "PROFILE_DIR=%~dp0chrome_profile"
if not exist "%PROFILE_DIR%" mkdir "%PROFILE_DIR%"

start "" "%CHROME_PATH%" ^
  --remote-debugging-port=9223 ^
  --user-data-dir="%PROFILE_DIR%" ^
  --no-first-run ^
  --no-default-browser-check ^
  "https://vboost.io"
