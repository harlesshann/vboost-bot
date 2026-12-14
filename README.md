# VBoost.io Automation Bot

Script automation untuk mengerjakan tugas di [https://vboost.io](https://vboost.io) untuk **Yandex**, **VK.ru**, **Instagram**, **YouTube**, dan **OK.ru**, lengkap dengan **pengambilan & pengunggahan bukti screenshot otomatis** serta dukungan **View/Watch berdurasi** menggunakan **Python**, **Playwright (`venv`)**, dan **Chrome DevTools Protocol (CDP)**.

- **Yandex (`dzen.ru`, `kinopoisk.ru`)** — `Dzen read` (`Timed view`), `Dzen follow` (`Подписаться`), dan rating ekspektasi `Kinopoisk` (`Буду смотреть`)
- **VK.ru (`vk.ru` / `vk.com`)** — Add friend / Send request, Follow/Join komunitas, Like postingan/foto/video/clip, & View (`Watch`)
- **Instagram** — Follow akun, Like postingan/Reels, & View (`Watch`), otomatis tekan `Cancel` jika halaman tidak ada
- **YouTube (`youtube.com`)** — Subscribe channel, Like video/Shorts (otomatis melewati video dibatasi usia/privat), & View (`Watch` `Open (Ns) ↗`)
- **OK.ru (`ok.ru`)** — Follow/Join, Like (`Class!`), & View (`Watch`)
- **Filter ketat:** tugas Report, Positive/Custom/Like comment, Repost, Maps/Market text review, dan Register otomatis dilewati / di-cancel
- **2 Mode Kecepatan** — `--speed fast` (cepat & stabil) dan `--speed turbo` (kecepatan maksimal)
- **Port DevTools terpisah (`9223`)** — bisa dijalankan bersamaan/paralel dengan `pr_social_bot` (`9222`) tanpa bentrok

> **Catatan Privasi:** Tidak ada password, cookie, atau token yang disimpan di proyek ini. Sesi login tersimpan lokal di `chrome_profile/` dan file bukti sementara di `proofs/` (keduanya diabaikan `.gitignore`).

---

## Struktur File

- `bot.py` — Script utama automation + pengambilan & upload screenshot bukti otomatis.
- `setup.bat` / `setup.ps1` — Instalasi `.venv` dan Playwright di Windows.
- `start_chrome.bat` / `start_chrome.sh` — Membuka Chrome mode DevTools (`port 9223`) dengan profil terpisah `chrome_profile/`.
- `run.bat` — Launcher interaktif klik 2x untuk Windows.
- `requirements.txt` — Dependensi (`playwright>=1.50.0`).
- `proofs/` — Menyimpan maksimal 20 file screenshot bukti terbaru secara otomatis.
- `debug_logs/` — Screenshot debug otomatis bila suatu tombol/elemen tidak ditemukan.

---

## Prasyarat

1. **Google Chrome** (atau Chromium di Linux).
2. **Python 3.10+** (disarankan Python **3.12 / 3.13**, centang *"Add Python to PATH"* saat instalasi).

---

## 1. Quick Start Windows — Pakai Chrome Utama (Tanpa Login Ulang)

Jika memakai **Google Chrome 144+** (termasuk Chrome 158), bot bisa langsung terhubung ke jendela **Chrome utama** yang sedang kamu pakai:

1. **Instalasi awal (cukup sekali):** klik 2x **`setup.bat`**.
2. **Aktifkan Remote Debugging di Chrome utama:**
   - Buka tab baru di Chrome utamamu -> ketik **`chrome://inspect/#remote-debugging`** -> Enter.
   - Centang **"Allow remote debugging for this browser instance"**.
3. **Jalankan bot:** klik 2x **`run.bat`** (pilih opsi `1. Chrome Utama`) atau jalankan lewat PowerShell:
   ```powershell
   .\.venv\Scripts\python.exe bot.py --use-main-chrome
   ```
   *(Jika muncul popup konfirmasi izin remote debugging di Chrome saat pertama kali terhubung, klik **Allow**.)*

> **Alternatif (Chrome terpisah):** jika ingin profil bot terpisah, klik 2x **`start_chrome.bat`** (port `9223`), login ke `vboost.io`, `vk.ru`, `instagram.com`, dan `ok.ru`, lalu jalankan `.\.venv\Scripts\python.exe bot.py` (tanpa `--use-main-chrome`).

---

## 2. Cara Menjalankan via Terminal

### Windows (PowerShell)

```powershell
# 1. Instalasi awal (cukup sekali)
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Buka Chrome DevTools (port 9223) lalu login ke vboost.io, Instagram, OK.ru
.\start_chrome.bat

# 3. Jalankan bot
.\.venv\Scripts\python.exe bot.py
```

### macOS / Linux

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
chmod +x start_chrome.sh
./start_chrome.sh
./.venv/bin/python bot.py
```

---

## 3. Opsi Perintah (CLI)

| Perintah (Windows) | Fungsi |
| :--- | :--- |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome` | Hubungkan langsung ke **Chrome utama** yang sedang terbuka (tanpa `start_chrome.bat`, langsung pakai login Chrome utama). |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --browser brave` | Hubungkan langsung ke **Brave** (atau `--browser edge` untuk Edge) yang remote debugging-nya aktif. |
| `.\.venv\Scripts\python.exe bot.py` | Jalankan **semua jaringan** dengan prioritas bayaran tertinggi (`YouTube -> Yandex -> Instagram -> VK -> OK.ru`) memakai Chrome khusus bot (`port 9223`). |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --priority instagram,youtube,vk,yandex,ok` | Ubah urutan prioritas jaringan sesuai keinginan untuk `--network all`. |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --network yandex` | Khusus tugas **Yandex** (`Dzen read`, `Dzen follow`, `Kinopoisk`). |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --network vk` | Khusus tugas **VK.ru** (Add friend, Follow/Join, Like, View). |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --network instagram` | Khusus tugas **Instagram** (Follow, Like, View). |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --network youtube` | Khusus tugas **YouTube** (Subscribe, Like, View/Watch). |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --network ok` | Khusus tugas **OK.ru** (Follow/Join, Like, View). |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --action follow` | Khusus tugas **Follow / Subscribe / Add friend / Kinopoisk** saja. |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --action like` | Khusus tugas **Like** saja. |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --action view` | Khusus tugas **View / Watch / Dzen read** saja. |
| `.\.venv\Scripts\python.exe bot.py --use-main-chrome --skip-view` | Lewati tugas bertimer (`Watch`/`View` & `Dzen read`), fokus ke tugas cepat & bayaran besar (`Subscribe`, `Follow`, `Add friend`, `Like`, `Kinopoisk`). |
| `.\.venv\Scripts\python.exe bot.py --speed turbo` | Mode kecepatan maksimal (**`turbo`**). |
| `.\.venv\Scripts\python.exe bot.py --max-tasks 10` | Berhenti otomatis setelah menyelesaikan 10 tugas. |
| `.\.venv\Scripts\python.exe bot.py --delay-min 5 --delay-max 10` | Override jeda acak antar tugas (detik). |
| `.\.venv\Scripts\python.exe bot.py --cdp http://127.0.0.1:9223` | Ubah endpoint Chrome DevTools. |
| `.\.venv\Scripts\python.exe bot.py --inspect` | Cetak daftar tombol, link, dan `input[type=file]` di halaman aktif `vboost.io`. |

---

## 4. Cara Stop Paksa Bot

- Tekan **`Ctrl + C`** di jendela terminal tempat bot berjalan.
- Jika terminal macet (Windows): `taskkill /F /IM python.exe`.

---

## 5. Penyesuaian Cepat Selector `vboost.io`

Jika ada tombol di dashboard `vboost.io` yang teksnya berbeda, buka halaman tugas `vboost.io` di Chrome `start_chrome.bat`, lalu jalankan:

```powershell
.\.venv\Scripts\python.exe bot.py --inspect
```

Periksa daftar tombol & `input[type="file"]` yang tercetak, atau lihat screenshot terbaru di folder `debug_logs/`.
