@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD="
where python >nul 2>nul && set "PY_CMD=python"
if "%PY_CMD%"=="" (
    where py >nul 2>nul && set "PY_CMD=py -3"
)

if "%PY_CMD%"=="" (
    echo [ERROR] Python tidak ditemukan.
    echo Pasang Python 3.10+ dari https://www.python.org/downloads/ dan centang "Add Python to PATH".
    pause
    exit /b 1
)

echo [1/3] Membuat virtual environment (.venv)...
if not exist ".venv" (
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Gagal membuat .venv.
        pause
        exit /b 1
    )
)

echo [2/3] Memperbarui pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip

echo [3/3] Memasang dependensi (requirements.txt)...
".venv\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Gagal memasang dependensi. Jika memakai Python versi terlalu baru, coba Python 3.12 atau 3.13.
    pause
    exit /b 1
)

echo.
echo Setup selesai!
echo Langkah berikutnya:
echo   1. Jalankan start_chrome.bat (port 9223) lalu login ke vboost.io, Instagram, dan OK.ru.
echo   2. Jalankan run.bat untuk memulai bot.
pause
