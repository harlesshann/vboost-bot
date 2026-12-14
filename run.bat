@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Folder .venv belum ditemukan.
    echo Jalankan setup.bat terlebih dahulu untuk instalasi awal.
    pause
    exit /b 1
)

echo ==========================================
echo   VBoost.io Automation Bot Launcher
echo ==========================================
echo Pilih sumber browser:
echo   1. Chrome Utama (pakai profil ^& login Chrome utama, tanpa start_chrome.bat) [default]
echo   2. Chrome Khusus Bot (harus buka start_chrome.bat port 9223)
set /p "BRW_CHOICE=Masukkan pilihan [1-2, Enter=1]: "

set "BRW_FLAG=--use-main-chrome"
if "%BRW_CHOICE%"=="2" set "BRW_FLAG="

echo.
echo Pilih jaringan tugas:
echo   1. Semua - Prioritas bayaran tertinggi (YouTube -^> Yandex -^> Instagram -^> VK -^> OK.ru) [default]
echo   2. YouTube saja (Subscribe, Like, View/Watch)
echo   3. Yandex saja (Kinopoisk, Dzen follow, Dzen read)
echo   4. Instagram saja (Follow, Like, View)
echo   5. VK.ru saja (Add friend, Follow/Join, Like, View)
echo   6. OK.ru saja (Follow/Join, Like, View)
set /p "NET_CHOICE=Masukkan pilihan [1-6, Enter=1]: "

set "NETWORK=all"
if "%NET_CHOICE%"=="2" set "NETWORK=youtube"
if "%NET_CHOICE%"=="3" set "NETWORK=yandex"
if "%NET_CHOICE%"=="4" set "NETWORK=instagram"
if "%NET_CHOICE%"=="5" set "NETWORK=vk"
if "%NET_CHOICE%"=="6" set "NETWORK=ok"

echo.
echo Pilih jenis tugas:
echo   1. Semua (Follow/Subscribe, Like, View/Watch, Dzen/Kinopoisk) [default]
echo   2. Follow / Subscribe / Add friend / Kinopoisk saja
echo   3. Like saja
echo   4. View / Watch / Dzen read saja
set /p "ACT_CHOICE=Masukkan pilihan [1-4, Enter=1]: "

set "ACTION=all"
if "%ACT_CHOICE%"=="2" set "ACTION=follow"
if "%ACT_CHOICE%"=="3" set "ACTION=like"
if "%ACT_CHOICE%"=="4" set "ACTION=view"

echo.
echo Pilih mode kecepatan:
echo   1. fast  (cepat ^& stabil) [default]
echo   2. turbo (kecepatan maksimal)
set /p "SPD_CHOICE=Masukkan pilihan [1-2, Enter=1]: "

set "SPEED=fast"
if "%SPD_CHOICE%"=="2" set "SPEED=turbo"

echo.
echo Menjalankan bot: %BRW_FLAG% --network %NETWORK% --action %ACTION% --speed %SPEED%
echo Tekan Ctrl+C kapan saja untuk berhenti.
echo.
".venv\Scripts\python.exe" bot.py %BRW_FLAG% --network %NETWORK% --action %ACTION% --speed %SPEED%
echo.
pause
