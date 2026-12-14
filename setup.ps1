$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt

Write-Host "Setup selesai. Jalankan start_chrome.bat, login ke vboost.io, Instagram, dan OK.ru, lalu jalankan:"
Write-Host ".\.venv\Scripts\python.exe bot.py"
