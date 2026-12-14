import argparse
import os
import random
import re
import sys
import time
import traceback
from pathlib import Path
from typing import Optional

from playwright.sync_api import (
    Browser,
    BrowserContext,
    CDPSession,
    Locator,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

# ==========================================
# KONFIGURASI UTAMA (VBOOST.IO)
# ==========================================
CDP_URL = "http://127.0.0.1:9223"
VBOOST_URL = "https://vboost.io"
SPEED_PROFILES = {
    "fast": {
        "scale": 0.28,
        "click_min": 0.12,
        "click_max": 0.28,
        "page_min": 0.25,
        "page_max": 0.55,
        "skip_min": 0.18,
        "skip_max": 0.40,
        "task_min": 1.2,
        "task_max": 2.4,
        "poll": 0.14,
    },
    "turbo": {
        "scale": 0.10,
        "click_min": 0.04,
        "click_max": 0.10,
        "page_min": 0.10,
        "page_max": 0.22,
        "skip_min": 0.08,
        "skip_max": 0.18,
        "task_min": 0.30,
        "task_max": 0.70,
        "poll": 0.07,
    },
}
ACTIVE_SPEED_NAME = "fast"
ACTIVE_SPEED = dict(SPEED_PROFILES["fast"])
ACTION_TIMEOUT = 12000
COOLDOWN_POLL_SECONDS = 45
MAX_CONSECUTIVE_ERRORS = 5
MAX_STORED_PROOFS = 20

BASE_DIR = Path(__file__).parent
PROOFS_DIR = BASE_DIR / "proofs"
DEBUG_DIR = BASE_DIR / "debug_logs"

TARGET_DOMAINS = (
    "instagram.com",
    "instagr.am",
    "ok.ru",
    "odnoklassniki.ru",
    "vk.com",
    "vk.ru",
    "youtube.com",
    "youtu.be",
    "dzen.ru",
    "zen.yandex.ru",
    "yandex.ru",
    "yandex.com",
    "kinopoisk.ru",
    "music.yandex.ru",
)

NETWORK_URLS = {
    "yandex": "https://vboost.io/cabinet/tasks/yandex",
    "vk": "https://vboost.io/cabinet/social/vk",
    "instagram": "https://vboost.io/cabinet/social/ig",
    "youtube": "https://vboost.io/cabinet/social/yt",
    "ok": "https://vboost.io/cabinet/social/ok",
}

SELECTORS = {
    # Menu sidebar kiri VBoost (misal: "Yandex 324", "VK 559", "Instagram 472", "YouTube 127", "OK.ru 124")
    "sidebar_yandex": [
        re.compile(r"^\s*yandex(\s*[\d,]+)?\s*$", re.IGNORECASE),
    ],
    "sidebar_vk": [
        re.compile(r"^\s*vk(\.(com|ru))?(\s*[\d,]+)?\s*$", re.IGNORECASE),
    ],
    "sidebar_instagram": [
        re.compile(r"^\s*instagram(\s*[\d,]+)?\s*$", re.IGNORECASE),
    ],
    "sidebar_youtube": [
        re.compile(r"^\s*youtube(\s*[\d,]+)?\s*$", re.IGNORECASE),
    ],
    "sidebar_ok": [
        re.compile(r"^\s*(ok(\.ru)?|odnoklassniki)(\s*[\d,]+)?\s*$", re.IGNORECASE),
    ],
    # Tombol kembali ke daftar task ("← Tasks")
    "back_to_tasks": [
        re.compile(r"^\s*[←<-]?\s*tasks\s*$", re.IGNORECASE),
        re.compile(r"←\s*tasks|back\s+to\s+tasks", re.IGNORECASE),
    ],
    # Tombol mulai task di daftar ("Start")
    "start_btn": [
        re.compile(r"^\s*start(\s+task)?\s*$", re.IGNORECASE),
        re.compile(r"^\s*(start|perform|take|begin|mulai)\b", re.IGNORECASE),
    ],
    # Tombol buka target di kotak Instructions ("↗ Open target link"), kartu In progress ("Open target ↗"), Timed view ("↗ Open target page"), atau View ("Open (20s) ↗" / "Open again ↗")
    "open_target_link": [
        re.compile(r"open\s+target(\s+(link|page))?", re.IGNORECASE),
        re.compile(r"open\s*\(\d+\s*s\)", re.IGNORECASE),
        re.compile(r"open\s+again", re.IGNORECASE),
        re.compile(r"open\s+(the\s+)?(profile|post|reel|link|page|group)", re.IGNORECASE),
    ],
    # Tombol submit bukti screenshot di bawah form "1. Proof screenshot" / "Choose screenshot"
    "submit_proof": [
        re.compile(r"^\s*submit(\s+screenshot|\s+proof|\s+task|\s+for\s+review)?\s*$", re.IGNORECASE),
        re.compile(r"submit(\s+screenshot|\s+proof|\s+task)?|send(\s+proof|\s+for\s+review)?|complete\s+task|confirm|kirim", re.IGNORECASE),
    ],
    "upload_trigger": [
        re.compile(r"choose\s+(file|screenshot)|upload(\s+screenshot)?|select\s+file|attach|add\s+a?\s*screenshot", re.IGNORECASE),
    ],
    "next_task": [
        re.compile(r"^\s*(next\s+task|new\s+task)(\s*[→➔>])?\s*$", re.IGNORECASE),
    ],
    "skip_or_cancel": [
        re.compile(r"^\s*(cancel|cancel\s+task|cancel\s+this\s+task|decline|abandon|skip|skip\s+task)\??\s*$", re.IGNORECASE),
        re.compile(r"\bcancel\b|\bdecline\b|\babandon\b|\bskip\s+task\b|batal", re.IGNORECASE),
    ],
    "confirm_modal": [
        re.compile(r"^\s*(yes|yes,\s*cancel(\s*it)?|confirm|ok|cancel\s+task|report\s+the\s+link)\s*$", re.IGNORECASE),
    ],
    # Deteksi jenis tugas yang WAJIB DI-SKIP / CANCEL (Report, Comment, Positive/Custom/Like comment, Repost, dll.)
    "skip_task_types": re.compile(
        r"\breport\s+(an?\s+)?(account|profile|user|page|post|reel|channel|video|group|spam)\b|"
        r"\breport\s*[·•\-]\s*(left|\d)|"
        r"^\s*report\b|\b(complain|complaint|flag\s+account|block\s+account|unfollow)\b|"
        r"\b(positive|negative|custom|write|leave|add|post|like)\s+(a\s+)?comments?\b|\bcomments?\s+(task|[·•\-])|^\s*comments?\b|\bcomment\b|"
        r"\b(repost|share\s+(post|video|to\s+wall|on\s+wall)|poll|vote|voting|save\s+post|bookmark)\b|"
        r"\b(maps\s+review|market\s+review|write\s+(a\s+)?review)\b|"
        r"\b(register|registration|download\s+app|install\s+app)\b|"
        r"жалоб|пожаловат|заблокир|оставить\s+коммент|написать\s+коммент|писать\s+под\s+видео|лайк\s+комментари|комментари|"
        r"репост|поделит|опрос|написать\s+отзыв|оставить\s+отзыв|сохранит|регистрац",
        re.IGNORECASE,
    ),
    # Deteksi tugas Yandex khusus (Dzen read & Kinopoisk anticipation rating)
    "action_dzen_read_hint": re.compile(
        r"\bdzen\s+read\b|дочитыван|дочитать\s+до\s+конца",
        re.IGNORECASE,
    ),
    "action_kinopoisk_hint": re.compile(
        r"\bkinopoisk(\s+review)?\b|кинопоиск|рейтинга\s+ожидания|буду\s+смотреть",
        re.IGNORECASE,
    ),
    # Deteksi tugas View / Watch berdurasi (misal: "👁 View · 10 s", "0/10 sec", "Stay on the opened ... tab", bukan kata 'watch' dari URL youtube /watch!)
    "action_view_hint": re.compile(
        r"\bviews?\s*[·•\-]\s*(\d+\s*s|left|\d)|"
        r"\d+\s*/\s*\d+\s*sec\b|"
        r"stay\s+on\s+the\s+opened|payout\s+will\s+be\s+credited|paused\s*[—\-]\s*stay\s+on|open\s*\(\d+\s*s\)|просмотр",
        re.IGNORECASE,
    ),
    # Deteksi tugas Follow / Join / Add friend / Subscribe
    "action_follow_hint": re.compile(
        r"\b(follow|subscribe|join(\s+(group|community|channel|page))?|add\s+(to\s+)?friends?|friend\s+request|follower)\b|"
        r"подпис|вступит|присоединит|добавить\s+в\s+друз|в\s+друз|друз",
        re.IGNORECASE,
    ),
    # Deteksi tugas Like (postingan / reels / foto / video)
    "action_like_hint": re.compile(
        r"\b(like|likes|heart|class!?)\b|лайк|класс!?|нравит",
        re.IGNORECASE,
    ),
    # YouTube
    "yt_subscribe": re.compile(
        r"^\s*(subscribe|подписаться|langganan|ikuti)\s*$",
        re.IGNORECASE,
    ),
    "yt_subscribed": re.compile(
        r"^\s*(subscribed|вы\s+подписаны|disubscribe|berlangganan|unsubscribe)\b",
        re.IGNORECASE,
    ),
    "yt_unavailable": re.compile(
        r"this\s+video\s+isn['’]t\s+available|video\s+unavailable|this\s+channel\s+does\s+not\s+exist|"
        r"this\s+page\s+isn['’]t\s+available|private\s+video|видео\s+недоступно|канал\s+не\s+существует|"
        r"verifikasi\s+usia|verify\s+your\s+age|age-restricted|confirm\s+your\s+age|подтвердите\s+возраст",
        re.IGNORECASE,
    ),
    # Yandex / Dzen / Kinopoisk
    "yandex_captcha": re.compile(
        r"are\s+you\s+not\s+a\s+robot|i['’]m\s+not\s+a\s+robot|smartcaptcha|вы\s+не\s+робот|"
        r"подтвердите,\s+что\s+запросы\s+отправляли\s+вы|проверяем,\s+что\s+вы\s+не\s+робот",
        re.IGNORECASE,
    ),
    "yandex_unavailable": re.compile(
        r"page\s+not\s+found|404\s+not\s+found|страница\s+не\s+найдена|статья\s+не\s+найдена|"
        r"публикация\s+удалена|материал\s+удален|ничего\s+не\s+найдено",
        re.IGNORECASE,
    ),
    "kinopoisk_wait_btn": re.compile(
        r"^\s*(буду\s+смотреть|will\s+watch|want\s+to\s+watch)\s*$",
        re.IGNORECASE,
    ),
    "kinopoisk_wait_active": re.compile(
        r"в\s+папке|в\s+списке|убрать\s+из|remove\s+from|in\s+watchlist",
        re.IGNORECASE,
    ),
    "watch_claim_btn": [
        re.compile(r"^\s*(verify\s*&\s*pay|claim(\s+reward)?|get\s+reward|confirm|complete|получить|подтвердить)\s*$", re.IGNORECASE),
    ],
    "no_tasks": re.compile(
        r"no\s+(available|more)?\s*tasks(\s+(in\s+this\s+category|available|right\s+now|found))?|all\s+tasks\s+(are\s+)?(done|completed)|tidak\s+ada\s+tugas",
        re.IGNORECASE,
    ),
    "cooldown_hint": re.compile(
        r"hourly\s+limit|too\s+many\s+tasks|please\s+wait\s+a\s+few\s+minutes|cooldown",
        re.IGNORECASE,
    ),
    # Instagram
    "ig_follow": re.compile(r"^\s*(follow|ikuti|follow\s+back|ikuti\s+balik|подписаться)\s*$", re.IGNORECASE),
    "ig_following": re.compile(
        r"^\s*(following|mengikuti|requested|diminta|подписки|вы\s+подписаны|запрос\s+отправлен)(\s*(down\s+chevron.*|chevron.*|[∨▾▼]))?\s*$",
        re.IGNORECASE,
    ),
    "ig_action_blocked": re.compile(
        r"try\s+again\s+later|we\s+limit\s+how\s+often\s+you\s+can\s+do\s+certain\s+things|coba\s+lagi\s+nanti",
        re.IGNORECASE,
    ),
    "ig_unavailable": re.compile(
        r"sorry,\s+this\s+page\s+isn['’]t\s+available|"
        r"the\s+link\s+you\s+followed\s+may\s+be\s+broken|"
        r"(profile|post|page)\s+isn['’]t\s+available|"
        r"maaf,\s+halaman\s+ini\s+tidak\s+tersedia|"
        r"tautan\s+yang\s+anda\s+ikuti\s+mungkin\s+rusak",
        re.IGNORECASE,
    ),
    # OK.ru
    "ok_follow": re.compile(
        r"^\s*(join|follow|subscribe|add\s+(to\s+)?friends?|присоединиться|вступить|подписаться|добавить\s+в\s+друзья|gabung|ikuti)\s*$",
        re.IGNORECASE,
    ),
    "ok_following": re.compile(
        r"^\s*(in\s+group|joined|subscribed|following|friends?|request\s+sent|вы\s+в\s+группе|в\s+группе|вы\s+подписаны|подписка\s+оформлена|в\s+друзьях|запрос\s+отправлен|отписаться)\s*$",
        re.IGNORECASE,
    ),
    "ok_like": re.compile(
        r"^\s*(class!?|класс!?|like|suka)(\s+\d[\d\s.,kKmM]*)?\s*$",
        re.IGNORECASE,
    ),
    "ok_unavailable": re.compile(
        r"this\s+page\s+does\s+not\s+exist|but\s+you\s+will\s+find\s+many\s+others|"
        r"такой\s+страницы\s+нет|страница\s+не\s+найдена|page\s+not\s+found|"
        r"group\s+is\s+blocked|группа\s+заблокирована|профиль\s+удален|profile\s+is\s+deleted|"
        r"access\s+is\s+restricted|доступ\s+ограничен|user\s+not\s+found|пользователь\s+не\s+найден",
        re.IGNORECASE,
    ),
    # VK (vk.com / vk.ru)
    "vk_follow": re.compile(
        r"^\s*(add\s+(to\s+)?friends?|send\s+(friend\s+)?request|follow|subscribe|join(\s+(community|group))?|"
        r"добавить\s+в\s+друзья|подписаться|вступить(\s+в\s+(группу|сообщество))?|"
        r"подать\s+заявку|отправить\s+заявку|присоединиться)\s*$",
        re.IGNORECASE,
    ),
    "vk_following": re.compile(
        r"^\s*(following|you['’]re\s+following|subscribed|you\s+are\s+(subscribed|a\s+member)|member|friends?|in\s+friends|"
        r"request\s+sent|requested|cancel\s+request|remove\s+from\s+friends|unfollow|unsubscribe|leave\s+(community|group)|"
        r"вы\s+подписаны|подписка|вы\s+участник|в\s+друзьях|у\s+вас\s+в\s+друзьях|"
        r"заявка\s+отправлена|отменить\s+заявку|удалить\s+из\s+друзей|отписаться|выйти\s+из\s+группы)\s*$",
        re.IGNORECASE,
    ),
    "vk_captcha": re.compile(
        r"проверяем,\s+что\s+вы\s+не\s+робот|подтвердите,\s+что\s+вы\s+не\s+робот|"
        r"checking\s+that\s+you\s+are\s+not\s+a\s+robot|confirm\s+that\s+you\s+are\s+not\s+a\s+robot|"
        r"i['’]m\s+not\s+a\s+robot|verify\s+you\s+are\s+human",
        re.IGNORECASE,
    ),
    "vk_unavailable": re.compile(
        r"page\s+not\s+found|user\s+(has\s+been\s+)?deleted|community\s+is\s+blocked|access\s+denied|"
        r"страница\s+удалена|страница\s+заблокирована|страница\s+не\s+найдена|"
        r"сообщество\s+заблокировано|сообщество\s+не\s+найдено|ошибка\s+доступа|запись\s+не\s+найдена|"
        r"post\s+not\s+found|this\s+page\s+has\s+been\s+deleted",
        re.IGNORECASE,
    ),
    "network_error_page": re.compile(
        r"this\s+site\s+can['’]t\s+be\s+reached|err_name_not_resolved|err_connection|no\s+internet|situs\s+ini\s+tidak\s+dapat\s+dijangkau",
        re.IGNORECASE,
    ),
}


def log(msg: str) -> None:
    timestamp = time.strftime("%H:%M:%S")
    print(f"[{timestamp}] {msg}", flush=True)


def configure_speed(mode: str) -> None:
    global ACTIVE_SPEED_NAME, ACTIVE_SPEED
    chosen = mode if mode in SPEED_PROFILES else "fast"
    ACTIVE_SPEED_NAME = chosen
    ACTIVE_SPEED = dict(SPEED_PROFILES[chosen])


def interruptible_sleep(seconds: float) -> None:
    if seconds <= 0:
        return
    end_time = time.time() + seconds
    while time.time() < end_time:
        remaining = end_time - time.time()
        time.sleep(min(0.25, max(0.0, remaining)))


def poll_sleep() -> None:
    interruptible_sleep(ACTIVE_SPEED["poll"])


def click_delay() -> None:
    interruptible_sleep(random.uniform(ACTIVE_SPEED["click_min"], ACTIVE_SPEED["click_max"]))


def page_delay() -> None:
    interruptible_sleep(random.uniform(ACTIVE_SPEED["page_min"], ACTIVE_SPEED["page_max"]))


def skip_delay() -> None:
    interruptible_sleep(random.uniform(ACTIVE_SPEED["skip_min"], ACTIVE_SPEED["skip_max"]))


def human_delay(min_s: float = 1.0, max_s: float = 2.0, raw: bool = False) -> None:
    if raw:
        interruptible_sleep(random.uniform(min_s, max_s))
        return
    scale = ACTIVE_SPEED["scale"]
    lo = max(0.04, min_s * scale)
    hi = max(lo + 0.02, max_s * scale)
    interruptible_sleep(random.uniform(lo, hi))


def is_target_url(url: str) -> bool:
    u = url.lower()
    return any(domain in u for domain in TARGET_DOMAINS)


def detect_platform_from_url(url: str, fallback: str = "unknown") -> str:
    u = url.lower()
    if "instagram.com" in u or "instagr.am" in u:
        return "instagram"
    if "ok.ru" in u or "odnoklassniki.ru" in u:
        return "ok"
    if "vk.com" in u or "vk.ru" in u:
        return "vk"
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    if any(dom in u for dom in ("dzen.ru", "yandex.ru", "yandex.com", "kinopoisk.ru")):
        return "yandex"
    return fallback


def infer_action_from_url(platform: str, url: str, fallback: str = "follow") -> str:
    u = url.lower()
    if platform == "instagram":
        if any(seg in u for seg in ("/p/", "/reel/", "/reels/", "/tv/")):
            return "like"
        return fallback
    if platform == "ok":
        if any(seg in u for seg in ("/topic/", "/photo/", "/video/", "/statuses/", "/media/")):
            return "like"
        return fallback
    if platform == "vk":
        if any(seg in u for seg in ("/wall", "w=wall", "/photo", "z=photo", "/video", "z=video", "/clip")):
            return "like"
        return fallback
    if platform == "youtube":
        if any(seg in u for seg in ("/watch", "/shorts/", "youtu.be/")):
            return "like"
        if any(seg in u for seg in ("/@", "/channel/", "/c/", "/user/")):
            return "follow"
        return fallback
    if platform == "yandex":
        if "dzen.ru/a/" in u or "zen.yandex.ru/media/" in u:
            return "read"
        if "kinopoisk.ru" in u:
            return "kinopoisk"
        if "dzen.ru" in u:
            return "read"
        return fallback
    return fallback


def classify_task_text(text: str, url: str = "", platform: str = "instagram") -> str:
    """
    Klasifikasi teks tugas / instruksi VBoost:
    Return: 'skip' | 'like' | 'follow' | 'view' | 'read' | 'kinopoisk' | 'unknown'
    """
    # Tugas Yandex spesifik diperiksa dulu sebelum filter generik
    if platform == "yandex" or any(dom in (url or "").lower() for dom in ("dzen.ru", "kinopoisk.ru", "yandex.ru")):
        if SELECTORS["action_dzen_read_hint"].search(text):
            return "read"
        if SELECTORS["action_kinopoisk_hint"].search(text):
            return "kinopoisk"

    if SELECTORS["skip_task_types"].search(text):
        return "skip"

    if SELECTORS["action_view_hint"].search(text):
        return "view"

    has_like = bool(SELECTORS["action_like_hint"].search(text))
    has_follow = bool(SELECTORS["action_follow_hint"].search(text))

    if has_like and not has_follow:
        return "like"
    if has_follow and not has_like:
        return "follow"
    if has_like and has_follow:
        return infer_action_from_url(platform, url, fallback="follow")

    if url:
        return infer_action_from_url(platform, url, fallback="unknown")
    return "unknown"


def bring_to_front(page: Page) -> None:
    try:
        page.bring_to_front()
    except Exception:
        try:
            cdp: CDPSession = page.context.new_cdp_session(page)
            cdp.send("Page.bringToFront")
            cdp.detach()
        except Exception:
            pass


def force_close_page(page: Optional[Page], browser: Optional[Browser] = None) -> None:
    """
    Tutup tab target secara paksa agar tab Instagram/VK/YouTube/Yandex tidak pernah menumpuk:
    1. page.close(run_before_unload=False) -> CDP Target.closeTarget & tunggu tab benar-benar tertutup.
    2. Browser-level CDP Target.closeTarget(targetId) -> hancurkan tab langsung di Chrome TabStripModel.
    3. Fallback terakhir: bersihkan onbeforeunload + window.close() + Page.close.
    """
    if page is None:
        return
    try:
        if page.is_closed():
            return
    except Exception:
        return

    # 1. Wajib run_before_unload=False: run_before_unload=True mengirim Page.close tanpa menunggu
    #    dan gagal diam-diam pada tab Instagram/YouTube yang sudah di-background atau punya beforeunload.
    try:
        page.close(run_before_unload=False)
        for _ in range(8):
            if page.is_closed():
                return
            time.sleep(0.06)
    except Exception:
        pass

    # 2. Browser-level CDP Target.closeTarget (paling kuat untuk connect_over_cdp Chrome utama)
    try:
        cdp: CDPSession = page.context.new_cdp_session(page)
        info = cdp.send("Target.getTargetInfo")
        target_id = (info or {}).get("targetInfo", {}).get("targetId")
        try:
            cdp.detach()
        except Exception:
            pass
        if target_id:
            br = browser or page.context.browser
            if br is not None:
                bcdp = br.new_browser_cdp_session()
                try:
                    bcdp.send("Target.closeTarget", {"targetId": target_id})
                finally:
                    try:
                        bcdp.detach()
                    except Exception:
                        pass
                for _ in range(8):
                    if page.is_closed():
                        return
                    time.sleep(0.06)
    except Exception:
        pass

    # 3. Fallback terakhir bila masih terbuka
    try:
        page.evaluate("() => { window.onbeforeunload = null; window.close(); }")
    except Exception:
        pass
    try:
        cdp2: CDPSession = page.context.new_cdp_session(page)
        cdp2.send("Page.close")
        cdp2.detach()
    except Exception:
        pass


def is_browser_network_error(page: Page) -> bool:
    if page.url.lower().startswith("chrome-error://"):
        return True
    try:
        body = page.locator("body").inner_text(timeout=600)
        return bool(SELECTORS["network_error_page"].search(body))
    except Exception:
        return False


def check_and_retry_network_error(page: Page, platform: str) -> bool:
    if not is_browser_network_error(page):
        return False
    log(f"Halaman {platform} gagal dimuat (DNS/koneksi error). Mencoba reload...")
    interruptible_sleep(1.5)
    try:
        page.reload(wait_until="domcontentloaded", timeout=20000)
        page_delay()
    except Exception:
        pass
    if is_browser_network_error(page):
        log(f"Reload {platform} tetap gagal (ERR_NAME_NOT_RESOLVED / koneksi terputus).")
        return True
    return False


def save_debug_snapshot(page: Page, label: str) -> None:
    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    safe_label = re.sub(r"[^a-zA-Z0-9_-]", "_", label)
    img_path = DEBUG_DIR / f"{ts}_{safe_label}.png"
    try:
        page.screenshot(path=str(img_path), full_page=False)
        log(f"Screenshot debug disimpan: {img_path}")
    except Exception as exc:
        log(f"Gagal simpan screenshot debug: {exc}")


def prune_old_proofs(max_keep: int = MAX_STORED_PROOFS) -> None:
    if not PROOFS_DIR.exists():
        return
    files = sorted(PROOFS_DIR.glob("proof_*.png"), key=lambda f: f.stat().st_mtime, reverse=True)
    for old_file in files[max_keep:]:
        try:
            old_file.unlink()
        except Exception:
            pass


def capture_proof_screenshot(page: Page, platform: str, action: str) -> Optional[Path]:
    """Ambil screenshot penuh viewport (tidak di-crop) sebagai bukti wajib vboost.io."""
    PROOFS_DIR.mkdir(parents=True, exist_ok=True)
    interruptible_sleep(0.40 if ACTIVE_SPEED_NAME == "fast" else 0.22)
    ts = time.strftime("%Y%m%d_%H%M%S")
    proof_path = PROOFS_DIR / f"proof_{ts}_{platform}_{action}.png"
    try:
        page.screenshot(path=str(proof_path), full_page=False)
        log(f"Bukti screenshot diambil: {proof_path.name}")
        prune_old_proofs()
        return proof_path
    except Exception as exc:
        log(f"Gagal mengambil bukti screenshot: {exc}")
        return None


def click_and_capture_new_tab(
    vb_page: Page,
    context: BrowserContext,
    btn: Locator,
    timeout_ms: int = 7500,
    wait_dom: bool = True,
) -> Optional[Page]:
    """
    Klik tombol yang membuka tab baru sambil memompa event loop Playwright sync API
    (via context.expect_page + wait_for_timeout) agar tab baru SELALU tertangkap di Chrome CDP.
    """
    pages_before: list[Page] = []
    try:
        br = context.browser
        if br is not None:
            for ctx in br.contexts:
                pages_before.extend(ctx.pages)
        else:
            pages_before = list(context.pages)
    except Exception:
        pages_before = list(context.pages)

    # Geser kursor menjauh sebentar agar tooltip ekstensi (Google Translate) tidak menutupi tombol
    try:
        vb_page.mouse.move(10, 10)
    except Exception:
        pass

    opened: Optional[Page] = None
    try:
        with context.expect_page(timeout=timeout_ms) as pinfo:
            if not safe_click(btn, timeout_ms=6000):
                return None
        opened = pinfo.value
    except PlaywrightTimeoutError:
        # Pompa event loop Playwright (JANGAN hanya time.sleep!) lalu cek semua browser context
        try:
            vb_page.wait_for_timeout(300)
        except Exception:
            pass
        all_now: list[Page] = []
        try:
            br = context.browser
            if br is not None:
                for ctx in br.contexts:
                    all_now.extend(ctx.pages)
            else:
                all_now = list(context.pages)
        except Exception:
            all_now = list(context.pages)
        new_pages = [p for p in all_now if p not in pages_before]
        if new_pages:
            opened = new_pages[0]
            for dup in new_pages[1:]:
                force_close_page(dup)
    except Exception:
        pass

    if opened is not None:
        url_deadline = time.time() + (8.0 if wait_dom else 1.8)
        while time.time() < url_deadline:
            try:
                u = (opened.url or "").lower()
                if u and u != "about:blank" and not u.startswith("chrome://"):
                    break
                opened.wait_for_timeout(150)
            except Exception:
                break
        if wait_dom:
            try:
                opened.wait_for_load_state("domcontentloaded", timeout=18000)
            except PlaywrightTimeoutError:
                pass
    return opened


def safe_click(locator: Locator, timeout_ms: int = 8000, allow_force: bool = True) -> bool:
    """Klik elemen dengan timeout aman agar tidak pernah menggantung 30 detik lalu crash."""
    try:
        locator.scroll_into_view_if_needed(timeout=3000)
    except Exception:
        pass
    click_delay()
    try:
        locator.click(timeout=timeout_ms)
        return True
    except Exception:
        if allow_force:
            try:
                locator.click(force=True, timeout=4000)
                return True
            except Exception:
                return False
        return False


def find_clickable_by_patterns(
    page: Page,
    patterns: list[re.Pattern],
    timeout_ms: int = 2500,
    extra_css: Optional[list[str]] = None,
    scope: Optional[Locator] = None,
    min_x: float = 0.0,
    max_x: float = 99999.0,
) -> Optional[Locator]:
    root = scope if scope is not None else page
    deadline = time.time() + (timeout_ms / 1000.0)

    def _is_actionable(item: Locator) -> bool:
        try:
            if not item.is_visible():
                return False
            if not item.is_enabled():
                return False
            aria_dis = (item.get_attribute("aria-disabled") or "").lower()
            if aria_dis == "true":
                return False
            return True
        except Exception:
            return False

    while True:
        for pat in patterns:
            for role in ("button", "link"):
                loc = root.get_by_role(role, name=pat)
                try:
                    for i in range(loc.count()):
                        item = loc.nth(i)
                        if _is_actionable(item):
                            box = item.bounding_box()
                            if box and min_x <= box["x"] <= max_x:
                                return item
                except Exception:
                    pass

        for pat in patterns:
            loc = root.locator("button, a, [role='button'], li, .btn, span, div").filter(has_text=pat)
            try:
                count = loc.count()
                for i in range(min(count, 40) - 1, -1, -1):
                    item = loc.nth(i)
                    if _is_actionable(item):
                        box = item.bounding_box()
                        if box and min_x <= box["x"] <= max_x and box["width"] < 600 and box["height"] < 140:
                            return item
            except Exception:
                pass

        if extra_css:
            for css in extra_css:
                loc = root.locator(css)
                try:
                    for i in range(loc.count()):
                        item = loc.nth(i)
                        if _is_actionable(item):
                            box = item.bounding_box()
                            if box and min_x <= box["x"] <= max_x:
                                return item
                except Exception:
                    pass

        if time.time() >= deadline:
            return None
        poll_sleep()


def get_or_open_vboost_page(context: BrowserContext) -> Page:
    for page in context.pages:
        if "vboost.io" in page.url.lower():
            bring_to_front(page)
            return page

    page = context.new_page()
    page.goto(VBOOST_URL, wait_until="domcontentloaded", timeout=30000)
    bring_to_front(page)
    return page


def ensure_logged_in(page: Page) -> None:
    url_lower = page.url.lower()
    if any(k in url_lower for k in ("login", "signin", "sign-in", "auth", "register")):
        log("Terdeteksi halaman login vboost.io. Silakan login manual di Chrome lalu tekan Enter di terminal...")
        input()
        page.wait_for_load_state("domcontentloaded")


def is_on_task_detail_page(page: Page) -> bool:
    """Cek apakah ada tugas aktif (halaman detail '1. Proof screenshot', 'Timed view', 'Open (20s)', 'Open again', atau kartu inline 'In progress')."""
    try:
        if page.locator("input[type='file']").count() > 0:
            return True
        if page.get_by_text(
            re.compile(
                r"1\.\s*proof\s+screenshot|timed\s+view\s*\(\d+s?\)|open\s+target\s+page|"
                r"open\s*\(\d+\s*s\)|open\s+again|paused\s*[—\-]\s*stay\s+on|stay\s+on\s+the\s+opened",
                re.IGNORECASE,
            )
        ).first.is_visible(timeout=150):
            return True
    except Exception:
        pass
    return False


def get_timed_view_seconds(page: Page) -> int:
    """Jika halaman detail VBoost menampilkan 'Timed view (30s)', kembalikan jumlah detiknya (0 jika tidak ada)."""
    try:
        loc = page.get_by_text(re.compile(r"timed\s+view\s*\(\d+\s*s?\)", re.IGNORECASE)).first
        if loc.is_visible(timeout=150):
            txt = loc.inner_text(timeout=200) or ""
            m = re.search(r"(\d+)", txt)
            if m:
                return int(m.group(1))
    except Exception:
        pass
    return 0


def get_active_task_container(page: Page) -> Optional[Locator]:
    """
    Kembalikan container kartu tugas inline 'In progress (1)' (misal di halaman VK/IG/YT),
    agar pembacaan tidak tercampur dengan tab filter / kartu tugas lain di halaman yang sama.
    Jika sedang di halaman detail penuh terpisah (ada tombol '← Tasks', '1. Proof screenshot', atau 'Timed view'),
    kembalikan None agar seluruh area kanan halaman detail ikut dipindai.
    """
    try:
        if page.get_by_text(
            re.compile(r"←\s*tasks|1\.\s*proof\s+screenshot|timed\s+view\s*\(\d+s?\)", re.IGNORECASE)
        ).first.is_visible(timeout=120):
            return None

        fi = page.locator("input[type='file']").first
        if fi.count() == 0:
            return None
        best: Optional[Locator] = None
        for up in range(1, 7):
            xp = "/".join([".."] * up)
            cand = fi.locator(f"xpath={xp}")
            box = cand.bounding_box()
            if not box:
                continue
            if box["width"] >= 350 and box["height"] >= 70 and box["height"] <= 460:
                txt = (cand.inner_text(timeout=200) or "")
                if re.search(r"open\s+target", txt, re.IGNORECASE) and re.search(r"cancel", txt, re.IGNORECASE):
                    return cand
                if re.search(r"open\s+target|verify\s*&\s*pay", txt, re.IGNORECASE):
                    best = cand
        return best
    except Exception:
        return None


def click_sidebar_network(page: Page, network: str) -> bool:
    """
    Klik kategori jaringan (Yandex / VK / Instagram / YouTube / OK.ru) di SIDEBAR KIRI (x < 265),
    dengan fallback langsung ke URL kabinet VBoost bila tombol tidak terlihat.
    """
    bring_to_front(page)
    key_map = {
        "yandex": ("sidebar_yandex", "Yandex"),
        "vk": ("sidebar_vk", "VK"),
        "instagram": ("sidebar_instagram", "Instagram"),
        "youtube": ("sidebar_youtube", "YouTube"),
        "ok": ("sidebar_ok", "OK.ru"),
    }
    key, label = key_map.get(network, ("sidebar_instagram", "Instagram"))
    patterns = SELECTORS[key]

    def _find_sidebar_btn() -> Optional[Locator]:
        btns = page.locator("aside button, aside a, nav button, nav a, button")
        try:
            count = min(btns.count(), 80)
        except Exception:
            count = 0
        for i in range(count):
            el = btns.nth(i)
            try:
                box = el.bounding_box()
                if not box or box["x"] >= 265 or box["width"] >= 265 or box["height"] > 75:
                    continue
                txt = " ".join((el.inner_text(timeout=180) or "").split())
                if any(pat.match(txt) for pat in patterns):
                    return el
            except Exception:
                continue
        return None

    btn = _find_sidebar_btn()
    if not btn:
        try:
            page.mouse.move(110, 420)
            for delta in (-600, 450, 450, 450):
                page.mouse.wheel(0, delta)
                interruptible_sleep(0.22)
                btn = _find_sidebar_btn()
                if btn:
                    break
        except Exception:
            pass

    if btn:
        log(f"Klik menu '{label}' di sidebar kiri VBoost...")
        if safe_click(btn, timeout_ms=8000):
            try:
                page.wait_for_load_state("domcontentloaded", timeout=12000)
            except Exception:
                pass
            page_delay()
            return True

    fallback_url = NETWORK_URLS.get(network)
    if fallback_url:
        log(f"Membuka langsung halaman {label} ({fallback_url})...")
        try:
            page.goto(fallback_url, wait_until="domcontentloaded", timeout=20000)
            page_delay()
            return True
        except Exception as exc:
            log(f"Gagal membuka halaman {label}: {exc}")

    log(f"Menu '{label}' di sidebar kiri VBoost tidak ditemukan.")
    save_debug_snapshot(page, f"vboost_sidebar_{network}_not_found")
    return False


def go_back_to_network_list(page: Page, network: str) -> None:
    """Kembali ke daftar tugas jaringan aktif (klik '← Tasks' atau langsung klik menu sidebar)."""
    bring_to_front(page)
    back_btn = find_clickable_by_patterns(page, SELECTORS["back_to_tasks"], timeout_ms=1000, min_x=260.0)
    if back_btn:
        log("Klik '← Tasks' untuk kembali ke daftar tugas...")
        safe_click(back_btn, timeout_ms=6000)
        page_delay()
        if not is_on_task_detail_page(page):
            return
    click_sidebar_network(page, network)


def has_no_tasks(page: Page) -> bool:
    try:
        body = page.locator("body").inner_text(timeout=900)
        return bool(SELECTORS["no_tasks"].search(body))
    except Exception:
        return False


def is_cooldown_active(page: Page) -> bool:
    try:
        return page.get_by_text(SELECTORS["cooldown_hint"]).first.is_visible(timeout=150)
    except Exception:
        return False


def _strip_vboost_action_chrome(text: str) -> str:
    """Hapus label tombol/form tetap VBoost agar tombol 'Report' di kanan kartu tidak menipu klasifikasi."""
    t = re.sub(
        r"1\.\s*proof\s+screenshot.*|2\.\s*comment\s*/\s*link.*|optional\s+note(\s+or\s+link)?",
        " ",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    t = re.sub(
        r"\b(open\s+target(\s+link)?|verify\s*&\s*pay|choose\s+screenshot|submit\s+screenshot|"
        r"start\s+hide\s+report|cancel\s+report|hide\s+report|cancel|hide|start)\b",
        " ",
        t,
        flags=re.IGNORECASE,
    )
    return " ".join(t.split())


def _normalize_task_sig(text: str) -> str:
    """Normalisasi identitas tugas (buang angka dinamis seperti 'left 123' & harga) agar tugas gagal tidak diulang."""
    s = (text or "").strip().lower()
    if not s:
        return ""
    if s.startswith("http://") or s.startswith("https://"):
        # Buang query string (?igsh=..., ?utm_...) agar URL postingan/profil sama selalu cocok
        return s.split("?", 1)[0].rstrip("/")
    s = re.sub(r"\bleft\s*\d[\d,]*\b|\bосталось\s*\d[\d,]*\b", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\b\d+[.,]\d+\s*[₽$€]|\$\s*\d+[.,]\d+", " ", s)
    s = re.sub(r"[·•|]+", " ", s)
    return " ".join(s.split())[:100]


def _pack_sigs(*sigs: str) -> str:
    parts: list[str] = []
    for raw in sigs:
        for piece in (raw or "").split(" || "):
            norm = _normalize_task_sig(piece)
            if norm and norm not in parts:
                parts.append(norm)
    return " || ".join(parts)


def _is_generic_card_sig(norm: str) -> bool:
    """
    Cek apakah signature kartu daftar bersifat generik (dipakai bersama oleh banyak tugas berbeda
    seperti 'Яндекс.Дзен - Дочитывания', 'Kinopoisk review', 'watch ❤️ like', 'playlist view 20 s').
    Signature generik TIDAK boleh memblokir kartu lain di daftar!
    """
    if not norm or norm.startswith("http://") or norm.startswith("https://"):
        return False
    # Tugas Yandex dengan judul sama (banyak artikel berbeda memakai judul daftar yang sama)
    if re.search(r"dzen\s+(read|follow)|kinopoisk\s+review|яндекс\.дзен|накрутка\s+рейтинга", norm, re.IGNORECASE):
        return True
    # Kartu YouTube/IG tanpa ID unik (hanya kata 'watch' atau 'playlist' + aksi)
    stripped = re.sub(r"\b(view|like|follow|subscribe|watch|playlist|dzen|read|details|❤️|👁|👥|🚩|\d+\s*s)\b", " ", norm, flags=re.IGNORECASE)
    stripped = re.sub(r"[^a-z0-9а-яё_/@.-]+", "", stripped, flags=re.IGNORECASE)
    return len(stripped) < 3


def _add_sigs(skipped_signatures: set[str], *sigs: str, urls_only: bool = False) -> None:
    for raw in sigs:
        for piece in (raw or "").split(" || "):
            norm = _normalize_task_sig(piece)
            if not norm:
                continue
            if urls_only and not (norm.startswith("http://") or norm.startswith("https://")):
                continue
            if _is_generic_card_sig(norm):
                continue
            skipped_signatures.add(norm)


def _is_sig_skipped(skipped_signatures: set[str], *sigs: str) -> bool:
    for raw in sigs:
        for piece in (raw or "").split(" || "):
            norm = _normalize_task_sig(piece)
            if not norm or _is_generic_card_sig(norm):
                continue
            if norm in skipped_signatures:
                return True
    return False


def _action_matches_mode(action: str, action_mode: str) -> bool:
    if action_mode == "all":
        return True
    base = action.split(":", 1)[0]
    if action_mode == "follow":
        return base in ("follow", "kinopoisk")
    if action_mode == "like":
        return base == "like"
    if action_mode == "view":
        return base in ("view", "read")
    return base == action_mode


def _extract_watch_seconds(text: str, default: int = 15) -> int:
    m = re.search(r"(\d{1,3})\s*(?:s|sec|сек)\b", text or "", re.IGNORECASE)
    if m:
        sec = int(m.group(1))
        if 3 <= sec <= 180:
            return sec
    return default


def get_detail_page_info(page: Page, active_network: str) -> tuple[str, str, str, str]:
    """
    Baca detail tugas di halaman detail VBoost atau kartu inline 'In progress (1)':
    Return: (signature, target_url, platform, classified_action)
      classified_action: 'follow' | 'like' | 'view' | 'read' | 'kinopoisk' | 'skip' | 'unknown'
    """
    container = get_active_task_container(page)
    scope = container if container is not None else page

    target_url = ""
    # Cari link eksternal VK / Instagram / OK.ru / YouTube / Yandex di dalam kartu tugas aktif terlebih dahulu
    for css in (
        "a[href*='vk.com' i]",
        "a[href*='vk.ru' i]",
        "a[href*='instagram.com' i]",
        "a[href*='instagr.am' i]",
        "a[href*='ok.ru' i]",
        "a[href*='odnoklassniki.ru' i]",
        "a[href*='youtube.com' i]",
        "a[href*='youtu.be' i]",
        "a[href*='dzen.ru' i]",
        "a[href*='kinopoisk.ru' i]",
        "a[href*='yandex.ru' i]",
        "a[href*='yandex.com' i]",
    ):
        try:
            loc = scope.locator(css).first
            if loc.is_visible(timeout=150):
                target_url = loc.get_attribute("href") or ""
                if target_url:
                    break
        except Exception:
            pass

    content_text = ""
    if container is not None:
        try:
            content_text = " ".join((container.inner_text(timeout=400) or "").split())
        except Exception:
            content_text = ""

    if not content_text:
        try:
            content_text = page.evaluate(
                """() => {
                    const parts = [];
                    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                    let node;
                    while ((node = walker.nextNode())) {
                        const txt = (node.nodeValue || '').trim();
                        if (!txt) continue;
                        const el = node.parentElement;
                        if (!el) continue;
                        const rect = el.getBoundingClientRect();
                        if (rect.width === 0 || rect.height === 0) continue;
                        if (rect.left >= 250 && rect.top >= 60 && rect.top <= 620) {
                            parts.push(txt);
                        }
                    }
                    return parts.join(' ');
                }"""
            ) or ""
        except Exception:
            try:
                content_text = page.locator("body").inner_text(timeout=800)
            except Exception:
                content_text = ""

    # Fallback ekstrak URL plain-text dari instruksi Yandex (misal "Ссылка: https://dzen.ru/a/...")
    if not target_url and content_text:
        for m in re.finditer(r"https?://[^\s<>\"')]+", content_text):
            cand_url = m.group(0).rstrip(".,;)")
            if is_target_url(cand_url):
                target_url = cand_url
                break

    cleaned_text = _strip_vboost_action_chrome(content_text)

    platform = detect_platform_from_url(target_url, fallback=active_network)
    classified = classify_task_text(cleaned_text, url=target_url, platform=platform)

    sig = _pack_sigs(target_url, cleaned_text[:100])
    return (sig, target_url, platform, classified)


def pick_and_start_task_from_list(
    vb_page: Page,
    context: BrowserContext,
    active_network: str,
    action_mode: str,
    skipped_signatures: set[str],
    max_scrolls: int = 8,
    skip_view: bool = False,
) -> tuple[str, Optional[Page], str, str, str]:
    """
    Di halaman daftar tugas VBoost (Yandex / VK / Instagram / YouTube / OK.ru):
    - Pindai tombol 'Start' / 'Watch' / 'Claim task' di area konten kanan (x >= 240).
    - Lewati tugas yang tidak didukung (Report, Positive comment, Like comment, Repost, Maps review, dll.).
    - Jika tombol 'Watch' (View berdurasi), kembalikan aksi 'view:<detik>'.
    """
    if is_on_task_detail_page(vb_page):
        return _open_target_from_detail_page(
            vb_page, context, active_network, action_mode, skipped_signatures, skip_view=skip_view
        )

    # Jika di halaman Yandex Hub ada tombol 'Continue →' (tugas sedang aktif), buka dulu agar selesai atau di-cancel
    cont_btn = find_clickable_by_patterns(
        vb_page,
        [re.compile(r"^\s*continue(\s*[→➔>])?\s*$", re.IGNORECASE)],
        timeout_ms=350,
        min_x=250.0,
    )
    if cont_btn:
        log("Menemukan tugas aktif ('Continue →') -> membuka halaman detail tugas...")
        safe_click(cont_btn, timeout_ms=6000)
        page_delay()
        if is_on_task_detail_page(vb_page):
            return _open_target_from_detail_page(
                vb_page, context, active_network, action_mode, skipped_signatures, skip_view=skip_view
            )

    start_pattern = re.compile(r"\b(start|watch|claim\s+task|perform|take|execute|begin|mulai|do\s+task)\b", re.IGNORECASE)
    found_any_candidate = False

    for scroll_step in range(max_scrolls + 1):
        start_buttons = vb_page.locator("button, a, [role='button']").filter(has_text=start_pattern)
        try:
            count = min(start_buttons.count(), 60)
        except Exception:
            count = 0

        for i in range(count):
            btn = start_buttons.nth(i)
            try:
                if not btn.is_visible() or not btn.is_enabled():
                    continue
                box = btn.bounding_box()
                # Abaikan sidebar kiri (x < 240), header atas (y < 70), atau elemen raksasa bukan tombol
                if not box or box["x"] < 240 or box["y"] < 70 or box["width"] > 280 or box["height"] > 80:
                    continue

                btn_label = " ".join((btn.inner_text(timeout=200) or "").split())
                # Abaikan tombol navigasi header, banner VK Music, filter tab, dan tombol non-start
                if re.search(
                    r"log\s*out|help|tasks|dark|light|home|deposit|withdraw|open\s+target|open\s*[→➔>]|"
                    r"account\s+settings|history|refresh|all\s+hubs|place\s+ad|view\s+details|hide\s+details|collapse",
                    btn_label,
                    re.IGNORECASE,
                ):
                    continue

                is_watch_btn = bool(re.match(r"^\s*watch\s*$", btn_label, re.IGNORECASE))
                found_any_candidate = True

                # Ambil teks kartu tugas tunggal pembungkus tombol Start/Watch
                card_text = btn_label
                for up in (1, 2, 3):
                    xp = "/".join([".."] * up)
                    try:
                        c = btn.locator(f"xpath={xp}")
                        cbox = c.bounding_box()
                        if cbox and cbox["height"] <= 220 and cbox["width"] >= 260:
                            card_text = " ".join((c.inner_text(timeout=200) or "").split())
                    except Exception:
                        break

                # Abaikan banner promosi VK Music
                if re.search(r"\bvk\s*music\b|playlist\s+follows", card_text, re.IGNORECASE):
                    continue

                cleaned_card = _strip_vboost_action_chrome(card_text)
                sig_card = _normalize_task_sig(cleaned_card or card_text)
                if _is_sig_skipped(skipped_signatures, sig_card):
                    continue

                card_class = "view" if is_watch_btn else classify_task_text(cleaned_card, platform=active_network)
                if card_class == "skip":
                    log(f"Melewati tugas non-didukung (Report/Comment/dll.): {cleaned_card[:80]}")
                    _add_sigs(skipped_signatures, sig_card)
                    continue

                if skip_view and card_class in ("view", "read"):
                    continue

                if card_class in ("follow", "like", "view", "read", "kinopoisk") and not _action_matches_mode(card_class, action_mode):
                    _add_sigs(skipped_signatures, sig_card)
                    continue

                watch_secs = _extract_watch_seconds(card_text, default=15) if card_class == "view" else 0
                log(f"Klik '{btn_label}' pada tugas ({card_class}{f':{watch_secs}s' if watch_secs else ''}): {cleaned_card[:80]}")
                pages_before = list(context.pages)
                if not safe_click(btn, timeout_ms=8000):
                    continue

                # Tunggu tab baru yang langsung dibuka oleh tombol Start/Watch (pompa event loop Playwright!)
                opened_tab: Optional[Page] = None
                detail_seen_at: Optional[float] = None
                deadline = time.time() + 5.5
                while time.time() < deadline:
                    try:
                        vb_page.wait_for_timeout(150)
                    except Exception:
                        poll_sleep()
                    new_pages = [p for p in context.pages if p not in pages_before]
                    if new_pages:
                        opened_tab = new_pages[0]
                        for dup_pg in new_pages[1:]:
                            force_close_page(dup_pg)
                        break
                    if is_on_task_detail_page(vb_page):
                        if detail_seen_at is None:
                            detail_seen_at = time.time()
                        elif time.time() - detail_seen_at >= 1.2:
                            break

                # Jika tombol 'Watch' / 'Start' sudah membuka tab baru -> langsung pakai tab tersebut!
                if opened_tab is not None:
                    url_deadline = time.time() + 8.0
                    while time.time() < url_deadline:
                        cur_url = (opened_tab.url or "").lower()
                        if cur_url and cur_url != "about:blank" and not cur_url.startswith("chrome://"):
                            break
                        poll_sleep()
                    try:
                        opened_tab.wait_for_load_state("domcontentloaded", timeout=20000)
                    except PlaywrightTimeoutError:
                        pass

                    detail_sig = sig_card
                    detail_class = card_class
                    if not is_watch_btn and is_on_task_detail_page(vb_page):
                        d_sig, _, _, d_class = get_detail_page_info(vb_page, active_network)
                        detail_sig = _pack_sigs(sig_card, d_sig, opened_tab.url)
                        if d_class in ("skip", "follow", "like", "view", "read", "kinopoisk"):
                            detail_class = d_class
                    else:
                        detail_sig = _pack_sigs(sig_card, opened_tab.url)

                    if detail_class == "skip" or (not is_watch_btn and not is_target_url(opened_tab.url)):
                        log(f"Tab dari Start bukan tugas yang didukung ({opened_tab.url}) -> tutup & cancel...")
                        force_close_page(opened_tab)
                        _add_sigs(skipped_signatures, sig_card, detail_sig)
                        cancel_vboost_task_and_return(vb_page, active_network)
                        return ("skipped", None, active_network, "skip", detail_sig)

                    plat = detect_platform_from_url(opened_tab.url, fallback=active_network)
                    if is_watch_btn or detail_class == "view":
                        act = f"view:{watch_secs or 15}"
                    else:
                        act = (
                            detail_class
                            if detail_class in ("follow", "like", "read", "kinopoisk")
                            else infer_action_from_url(plat, opened_tab.url, fallback="follow")
                        )

                    if not _action_matches_mode(act, action_mode):
                        log(f"Aksi '{act}' tidak sesuai --action {action_mode} -> tutup tab & cancel...")
                        force_close_page(opened_tab)
                        _add_sigs(skipped_signatures, sig_card, detail_sig)
                        cancel_vboost_task_and_return(vb_page, active_network)
                        return ("skipped", None, plat, act, detail_sig)

                    return ("ok", opened_tab, plat, act, detail_sig)

                # Jika tombol 'Watch' memunculkan kartu In progress dengan tombol 'Open (10s) ↗' / 'Open again ↗',
                # scroll ke atas agar kartu terlihat lalu klik dengan expect_page (pompa event loop Playwright)!
                if is_watch_btn:
                    try:
                        vb_page.evaluate("() => window.scrollTo(0, 0)")
                        vb_page.mouse.move(10, 10)
                        vb_page.wait_for_timeout(200)
                    except Exception:
                        pass
                    open_timed_btn = find_clickable_by_patterns(
                        vb_page,
                        [
                            re.compile(r"open\s*\(\d+\s*s\)", re.IGNORECASE),
                            re.compile(r"open\s+again", re.IGNORECASE),
                            re.compile(r"open\s+target", re.IGNORECASE),
                        ],
                        timeout_ms=4500,
                        min_x=250.0,
                    )
                    if open_timed_btn:
                        parsed_s = watch_secs or 15
                        for open_try in range(2):
                            try:
                                t_txt = " ".join((open_timed_btn.inner_text(timeout=250) or "").split())
                            except Exception:
                                t_txt = "Open"
                            parsed_s = _extract_watch_seconds(t_txt, default=watch_secs or 15)
                            log(f"Klik '{t_txt}' di kartu In progress untuk memulai timer View ({parsed_s}s)...")
                            opened_tab = click_and_capture_new_tab(
                                vb_page, context, open_timed_btn, timeout_ms=7500, wait_dom=False
                            )
                            if opened_tab is not None:
                                break
                            # Jika sudah masuk 'Crediting payout...' berarti tab sebenarnya sudah jalan
                            if _is_crediting_payout(vb_page):
                                break
                            try:
                                vb_page.wait_for_timeout(400)
                            except Exception:
                                interruptible_sleep(0.4)
                        if opened_tab is not None:
                            plat = detect_platform_from_url(opened_tab.url, fallback=active_network)
                            return ("ok", opened_tab, plat, f"view:{parsed_s}", _pack_sigs(sig_card, opened_tab.url))
                    log("Tombol 'Open (Ns) ↗' pada tugas Watch gagal membuka tab target -> Cancel tugas...")
                    save_debug_snapshot(vb_page, f"{active_network}_watch_open_failed")
                    cancel_vboost_task_and_return(vb_page, active_network)
                    return ("skipped", None, active_network, "view", sig_card)

                # Hanya klik 'Open target link' jika tombol 'Start' memang TIDAK membuka tab baru
                if is_on_task_detail_page(vb_page):
                    res = _open_target_from_detail_page(
                        vb_page,
                        context,
                        active_network,
                        action_mode,
                        skipped_signatures,
                        fallback_sig=sig_card,
                        skip_view=skip_view,
                    )
                    combined_sig = _pack_sigs(sig_card, res[4])
                    if res[0] == "skipped":
                        _add_sigs(skipped_signatures, combined_sig)
                    return (res[0], res[1], res[2], res[3], combined_sig)

            except Exception:
                continue

        if scroll_step < max_scrolls:
            try:
                vb_page.mouse.move(650, 450)
                vb_page.mouse.wheel(0, 600)
                interruptible_sleep(0.35)
            except Exception:
                break

    # Simpan snapshot + dump tombol agar jika tidak ketemu langsung bisa dilihat penyebab pastinya
    log(f"Tidak menemukan tombol Start yang cocok (kandidat tombol terlihat: {found_any_candidate}). Menyimpan debug...")
    save_debug_snapshot(vb_page, "vboost_list_none_left")
    try:
        DEBUG_DIR.mkdir(parents=True, exist_ok=True)
        dump_lines = [f"URL: {vb_page.url}"]
        els = vb_page.locator("button, a, [role='button']")
        for j in range(min(els.count(), 80)):
            el = els.nth(j)
            try:
                if not el.is_visible():
                    continue
                b = el.bounding_box()
                t = " ".join((el.inner_text(timeout=150) or "").split())
                h = el.get_attribute("href") or ""
                if t or h:
                    dump_lines.append(f"[{j}] x={int(b['x']) if b else -1} y={int(b['y']) if b else -1} w={int(b['width']) if b else -1} text={t!r} href={h!r}")
            except Exception:
                continue
        (DEBUG_DIR / "last_list_buttons.txt").write_text("\n".join(dump_lines), encoding="utf-8")
        log(f"Dump daftar tombol disimpan: {DEBUG_DIR / 'last_list_buttons.txt'}")
    except Exception:
        pass

    return ("none_left", None, active_network, "unknown", "")


def _open_target_from_detail_page(
    vb_page: Page,
    context: BrowserContext,
    active_network: str,
    action_mode: str,
    skipped_signatures: set[str],
    fallback_sig: str = "",
    skip_view: bool = False,
) -> tuple[str, Optional[Page], str, str, str]:
    """Di halaman detail tugas VBoost: cek ulang bukan Report, lalu klik '↗ Open target link' / link Instagram/OK."""
    # Jika kartu teratas sedang 'Crediting payout...', tunggu hingga kredit selesai sebelum mencari tombol Open
    if _is_crediting_payout(vb_page):
        log("Kartu tugas sedang 'Crediting payout...' -> menunggu kredit selesai...")
        credit_wait = time.time() + 7.0
        while time.time() < credit_wait and _is_crediting_payout(vb_page):
            try:
                vb_page.wait_for_timeout(400)
            except Exception:
                interruptible_sleep(0.4)
        if not is_on_task_detail_page(vb_page):
            return ("skipped", None, active_network, "unknown", fallback_sig)

    try:
        vb_page.evaluate("() => window.scrollTo(0, 0)")
        vb_page.mouse.move(10, 10)
    except Exception:
        pass

    sig, target_url, platform, classified = get_detail_page_info(vb_page, active_network)
    use_sig = _pack_sigs(fallback_sig, sig, target_url)

    # Jika tugas ini sudah pernah dicoba & gagal/dilewati sebelumnya -> langsung Cancel!
    if _is_sig_skipped(skipped_signatures, sig, target_url):
        log("Tugas ini sudah pernah dicoba/dilewati sebelumnya -> tekan Cancel & pilih tugas lain...")
        _add_sigs(skipped_signatures, use_sig)
        cancel_vboost_task_and_return(vb_page, active_network)
        return ("skipped", None, platform, "skip", use_sig)

    # Jika ternyata tugas Report / Repost / Comment / Poll / non-Follow-Like -> CANCEL & SKIP!
    if classified == "skip":
        log("Detail instruksi bukan Add friend/Follow/Like (misal Report/Repost/Comment) -> tekan Cancel & skip...")
        _add_sigs(skipped_signatures, use_sig)
        cancel_vboost_task_and_return(vb_page, active_network)
        return ("skipped", None, platform, "skip", use_sig)

    if skip_view and classified in ("view", "read"):
        log(f"Tugas bertipe '{classified}' dilewati (mode skip-view aktif) -> tekan Cancel & lanjut tugas lain...")
        _add_sigs(skipped_signatures, use_sig)
        cancel_vboost_task_and_return(vb_page, active_network)
        return ("skipped", None, platform, classified, use_sig)

    if target_url and not is_target_url(target_url):
        log(f"Tautan tugas bukan VK/Instagram/OK.ru ({target_url}) -> tekan Cancel & skip...")
        _add_sigs(skipped_signatures, use_sig)
        cancel_vboost_task_and_return(vb_page, active_network)
        return ("skipped", None, platform, "skip", use_sig)

    if action_mode != "all" and classified in ("follow", "like", "view", "read", "kinopoisk") and not _action_matches_mode(classified, action_mode):
        log(f"Tugas bertipe '{classified}' tidak cocok dengan --action {action_mode} -> tekan Cancel & skip...")
        _add_sigs(skipped_signatures, use_sig)
        cancel_vboost_task_and_return(vb_page, active_network)
        return ("skipped", None, platform, classified, use_sig)

    # Cari tombol "Open target ↗" / "↗ Open target link" atau link langsung ke target di kartu tugas aktif
    in_progress_before = _get_in_progress_count(vb_page)
    active_container = get_active_task_container(vb_page)
    open_el = find_clickable_by_patterns(
        vb_page,
        SELECTORS["open_target_link"],
        timeout_ms=2500,
        scope=active_container,
        min_x=250.0,
    )
    if not open_el and active_container is not None:
        open_el = find_clickable_by_patterns(
            vb_page,
            SELECTORS["open_target_link"],
            timeout_ms=1200,
            min_x=250.0,
        )
    if not open_el:
        search_root = active_container if active_container is not None else vb_page
        for css in (
            "a[href*='vk.com' i]",
            "a[href*='vk.ru' i]",
            "a[href*='instagram.com' i]",
            "a[href*='instagr.am' i]",
            "a[href*='ok.ru' i]",
            "a[href*='odnoklassniki.ru' i]",
            "a[href*='youtube.com' i]",
            "a[href*='youtu.be' i]",
            "a[href*='dzen.ru' i]",
            "a[href*='kinopoisk.ru' i]",
            "a[href*='yandex.ru' i]",
            "a[href*='yandex.com' i]",
        ):
            loc = search_root.locator(css).first
            try:
                if loc.is_visible(timeout=200):
                    open_el = loc
                    break
            except Exception:
                pass

    # Khusus tugas Yandex/Hub yang hanya menaruh URL teks "Ссылка: https://..." tanpa tombol Open target
    if not open_el and target_url and is_target_url(target_url):
        log(f"Membuka URL target langsung dari instruksi ({platform}/{classified}): {target_url}")
        target_page = context.new_page()
        try:
            target_page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
        except PlaywrightTimeoutError:
            pass
        except Exception:
            force_close_page(target_page)
            return ("failed", None, platform, classified, use_sig)
        final_platform = detect_platform_from_url(target_page.url, fallback=platform)
        final_action = (
            classified
            if classified in ("follow", "like", "view", "read", "kinopoisk")
            else infer_action_from_url(final_platform, target_page.url, fallback="follow")
        )
        return ("ok", target_page, final_platform, final_action, use_sig)

    if not open_el:
        log("Tombol 'Open target' / tautan target tidak ditemukan di halaman detail VBoost.")
        save_debug_snapshot(vb_page, "vboost_open_target_not_found")
        if use_sig:
            skipped_signatures.add(use_sig)
        cancel_vboost_task_and_return(vb_page, active_network)
        return ("failed", None, platform, classified, use_sig)

    log(f"Membuka link target ({platform}/{classified})...")
    url_before = vb_page.url
    target_page = click_and_capture_new_tab(
        vb_page, context, open_el, timeout_ms=8000, wait_dom=(classified != "view")
    )
    if not target_page and is_target_url(vb_page.url) and vb_page.url != url_before:
        target_page = vb_page

    if not target_page and target_url and is_target_url(target_url):
        target_page = context.new_page()
        try:
            target_page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
        except PlaywrightTimeoutError:
            pass
        except Exception:
            force_close_page(target_page)
            target_page = None

    if not target_page:
        save_debug_snapshot(vb_page, "vboost_tab_capture_failed")
        return ("failed", None, platform, classified, use_sig)

    final_platform = detect_platform_from_url(target_page.url, fallback=platform)
    if classified == "view":
        try:
            vb_snippet = vb_page.evaluate("() => (document.body.innerText || '').slice(0, 1800)") or ""
        except Exception:
            vb_snippet = ""
        dur_s = _extract_watch_seconds(vb_snippet, default=15)
        final_action = f"view:{dur_s}"
    elif classified in ("follow", "like", "read", "kinopoisk"):
        final_action = classified
    else:
        final_action = infer_action_from_url(final_platform, target_page.url, fallback="follow")

    if not is_target_url(target_page.url) and not final_action.startswith("view"):
        log(f"Tab terbuka bukan target yang didukung ({target_page.url}) -> tutup & skip...")
        if target_page != vb_page:
            force_close_page(target_page)
        _add_sigs(skipped_signatures, use_sig)
        go_back_to_network_list(vb_page, active_network)
        return ("skipped", None, final_platform, "skip", use_sig)

    return ("ok", target_page, final_platform, final_action, use_sig)


# ==========================================
# AKSI INSTAGRAM (FOLLOW & LIKE POST/REELS)
# ==========================================
def is_instagram_action_blocked(ig_page: Page) -> bool:
    try:
        body = ig_page.locator("body").inner_text(timeout=450)
        return bool(SELECTORS["ig_action_blocked"].search(body))
    except Exception:
        return False


def is_instagram_unavailable(ig_page: Page) -> bool:
    """Deteksi cepat halaman Instagram tidak ada ('Sorry, this page isn't available.')."""
    try:
        body = ig_page.locator("body").inner_text(timeout=500)
        return bool(SELECTORS["ig_unavailable"].search(body))
    except Exception:
        return False


def _is_ig_following_button(btn: Locator, txt: str) -> bool:
    """
    Deteksi tombol 'Following' / 'Requested' Instagram, termasuk kasus:
    - Tombol abu-abu dengan ikon panah bawah ('Following ∨' atau terjemahan Chrome 'Follow ∨').
    """
    clean = " ".join((txt or "").split())
    if SELECTORS["ig_following"].match(clean):
        return True
    try:
        has_chevron = (
            btn.locator("svg[aria-label*='chevron' i], svg[aria-label*='down' i], svg[aria-label*='arrow' i]").count() > 0
            or any(ch in clean for ch in ("∨", "▾", "▼"))
        )
        if has_chevron and re.match(r"^(follow(ing)?|ikuti|mengikuti|подпис)", clean, re.IGNORECASE):
            return True
    except Exception:
        pass
    return False


def follow_instagram_account(ig_page: Page) -> tuple[str, Optional[Path]]:
    bring_to_front(ig_page)
    try:
        ig_page.wait_for_load_state("domcontentloaded", timeout=20000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(ig_page, "instagram"):
        return ("network_error", None)
    if "/accounts/login" in ig_page.url.lower():
        return ("login_required", None)
    if is_instagram_action_blocked(ig_page):
        return ("action_blocked", None)
    if is_instagram_unavailable(ig_page):
        log("Halaman Instagram tidak ada ('Sorry, this page isn't available.'). Skip & cancel...")
        return ("unavailable", None)

    follow_btn: Optional[Locator] = None
    deadline = time.time() + 12.0
    while time.time() < deadline:
        if is_instagram_action_blocked(ig_page):
            return ("action_blocked", None)
        if is_instagram_unavailable(ig_page):
            log("Halaman Instagram tidak ada ('Sorry, this page isn't available.'). Skip & cancel...")
            return ("unavailable", None)

        header_buttons = ig_page.locator("header button")
        try:
            for i in range(header_buttons.count()):
                btn = header_buttons.nth(i)
                if not btn.is_visible():
                    continue
                txt = (btn.inner_text(timeout=250) or "").strip()
                if _is_ig_following_button(btn, txt):
                    log(f"Akun Instagram sudah di-follow ({txt}). Mengambil bukti screenshot...")
                    try:
                        ig_page.mouse.move(10, 10)
                    except Exception:
                        pass
                    return ("already_following", capture_proof_screenshot(ig_page, "instagram", "follow"))
                if SELECTORS["ig_follow"].match(txt):
                    follow_btn = btn
                    break
        except Exception:
            pass

        if follow_btn:
            break

        try:
            fb_following = ig_page.get_by_role("button", name=SELECTORS["ig_following"]).first
            if fb_following.is_visible(timeout=120):
                log("Akun Instagram sudah di-follow. Mengambil bukti screenshot...")
                try:
                    ig_page.mouse.move(10, 10)
                except Exception:
                    pass
                return ("already_following", capture_proof_screenshot(ig_page, "instagram", "follow"))
        except Exception:
            pass

        try:
            fb_follow = ig_page.get_by_role("button", name=SELECTORS["ig_follow"]).first
            if fb_follow.is_visible(timeout=120):
                ftxt = (fb_follow.inner_text(timeout=200) or "").strip()
                if not _is_ig_following_button(fb_follow, ftxt):
                    follow_btn = fb_follow
                    break
        except Exception:
            pass

        poll_sleep()

    if not follow_btn:
        log("Tombol Follow Instagram tidak ditemukan.")
        save_debug_snapshot(ig_page, "ig_follow_not_found")
        return ("failed", None)

    log("Klik tombol 'Follow' di Instagram...")
    if not safe_click(follow_btn, timeout_ms=8000):
        log("Gagal klik tombol Follow Instagram (terhalang/timeout).")
        save_debug_snapshot(ig_page, "ig_follow_click_failed")
        return ("unavailable", None)

    # Geser kursor menjauh agar tooltip ekstensi terjemahan tidak menutupi tombol/screenshot
    try:
        ig_page.mouse.move(10, 10)
    except Exception:
        pass

    deadline = time.time() + 8.0
    while time.time() < deadline:
        if is_instagram_action_blocked(ig_page):
            log("PERINGATAN: Instagram memunculkan 'Try Again Later'.")
            save_debug_snapshot(ig_page, "ig_try_again_later")
            try:
                ok_btn = ig_page.get_by_role("button", name=re.compile(r"^\s*ok\s*$", re.IGNORECASE)).first
                if ok_btn.is_visible(timeout=300):
                    safe_click(ok_btn, timeout_ms=4000)
            except Exception:
                pass
            return ("action_blocked", None)

        try:
            hbtns = ig_page.locator("header button")
            for i in range(hbtns.count()):
                btn = hbtns.nth(i)
                if not btn.is_visible():
                    continue
                txt = (btn.inner_text(timeout=250) or "").strip()
                if _is_ig_following_button(btn, txt):
                    log(f"Follow Instagram terkonfirmasi ({txt}).")
                    return ("followed", capture_proof_screenshot(ig_page, "instagram", "follow"))
        except Exception:
            pass

        try:
            if ig_page.get_by_role("button", name=SELECTORS["ig_following"]).first.is_visible(timeout=120):
                log("Follow Instagram terkonfirmasi (Following).")
                return ("followed", capture_proof_screenshot(ig_page, "instagram", "follow"))
        except Exception:
            pass

        poll_sleep()

    log("Follow Instagram belum terkonfirmasi ke status Following.")
    save_debug_snapshot(ig_page, "ig_follow_unconfirmed")
    return ("failed", None)


def like_instagram_post(ig_page: Page) -> tuple[str, Optional[Path]]:
    """
    Like postingan (/p/) maupun Reels (/reel/, /reels/) Instagram.
    - Tunggu React Instagram selesai render di posisi atas sebelum melakukan scroll.
    - Hanya memilih ikon hati utama berukuran >= 20x20px (mengabaikan hati komentar 12x12px & sidebar kiri).
    - Jika tombol Like berada di bawah viewport, otomatis scroll hingga 2x percobaan;
      bila tetap tidak ada atau halaman not found -> return 'unavailable' (auto Cancel & lanjut tugas lain).
    """
    bring_to_front(ig_page)
    try:
        ig_page.wait_for_load_state("domcontentloaded", timeout=20000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(ig_page, "instagram"):
        return ("network_error", None)
    if "/accounts/login" in ig_page.url.lower():
        return ("login_required", None)
    if is_instagram_action_blocked(ig_page):
        return ("action_blocked", None)
    if is_instagram_unavailable(ig_page):
        log("Postingan/Reels Instagram tidak ada ('Sorry, this page isn't available.'). Skip & cancel...")
        return ("unavailable", None)

    unlike_svg_css = (
        "svg[aria-label='Unlike' i], svg[aria-label='Batal Suka' i], svg[aria-label='Не нравится' i]"
    )
    like_svg_css = (
        "svg[aria-label='Like' i], svg[aria-label='Suka' i], svg[aria-label='Нравится' i]"
    )

    def _is_red_heart_svg(el: Locator) -> bool:
        try:
            return bool(
                el.evaluate(
                    """(svg) => {
                        const cs = getComputedStyle(svg);
                        const fill = (svg.getAttribute('fill') || cs.fill || '').toLowerCase();
                        const color = (cs.color || '').toLowerCase();
                        const s = fill + ' ' + color;
                        return s.includes('255, 48, 64') || s.includes('ff3040') || s.includes('237, 73, 86') || s.includes('ed4956');
                    }"""
                )
            )
        except Exception:
            return False

    def _scan_ig_like() -> tuple[Optional[str], Optional[Locator]]:
        # 1. Cek ikon SVG Unlike utama (>= 20x20px, bukan hati komentar 12x12px dan bukan sidebar kiri x < 120)
        for prefix in ("section ", "article ", ""):
            try:
                unlikes = ig_page.locator(f"{prefix}{unlike_svg_css}")
                for i in range(min(unlikes.count(), 12)):
                    el = unlikes.nth(i)
                    if not el.is_visible():
                        continue
                    box = el.bounding_box()
                    if box and box["width"] >= 20 and box["height"] >= 20 and box["x"] >= 120:
                        return ("already_liked", el)
            except Exception:
                pass

        # 2. Cek ikon SVG Like utama (>= 20x20px, prioritaskan di dalam <section>/<article>)
        for prefix in ("section ", "article ", ""):
            try:
                likes = ig_page.locator(f"{prefix}{like_svg_css}")
                for i in range(min(likes.count(), 16)):
                    el = likes.nth(i)
                    if not el.is_visible():
                        continue
                    box = el.bounding_box()
                    if box and box["width"] >= 20 and box["height"] >= 20 and box["x"] >= 120:
                        if _is_red_heart_svg(el):
                            return ("already_liked", el)
                        return ("like", el)
            except Exception:
                pass

        # 3. Fallback bila Chrome Translate mengubah aria-label: cek hati merah >= 20x20px di action bar
        try:
            svgs = ig_page.locator("section svg, article svg")
            for i in range(min(svgs.count(), 20)):
                el = svgs.nth(i)
                if not el.is_visible():
                    continue
                box = el.bounding_box()
                if box and 20 <= box["width"] <= 34 and 20 <= box["height"] <= 34 and box["x"] >= 120:
                    if _is_red_heart_svg(el):
                        return ("already_liked", el)
        except Exception:
            pass

        return (None, None)

    like_target: Optional[Locator] = None

    # Fase 0: Tunggu React SPA Instagram selesai merender postingan di posisi atas (tanpa langsung scroll ke bawah!)
    hydrate_deadline = time.time() + 6.0
    while time.time() < hydrate_deadline:
        if is_instagram_action_blocked(ig_page):
            return ("action_blocked", None)
        if is_instagram_unavailable(ig_page):
            log("Postingan/Reels Instagram tidak ada ('Sorry, this page isn't available.'). Skip & cancel...")
            return ("unavailable", None)
        kind, el = _scan_ig_like()
        if kind == "already_liked" and el is not None:
            try:
                el.scroll_into_view_if_needed(timeout=2000)
            except Exception:
                pass
            log("Postingan/Reels Instagram sudah di-like sebelumnya. Mengambil bukti screenshot...")
            return ("already_liked", capture_proof_screenshot(ig_page, "instagram", "like"))
        if kind == "like" and el is not None:
            like_target = el
            break
        poll_sleep()

    # Fase 1-2: Jika caption/post panjang sehingga tombol Like di bawah viewport -> scroll bertahap hingga 2x percobaan
    if not like_target:
        for attempt in range(1, 3):
            if attempt > 1:
                log("Percobaan ke-2 mencari tombol Like Instagram (scroll ulang)...")
                try:
                    ig_page.evaluate("window.scrollTo(0, 0)")
                except Exception:
                    pass
                interruptible_sleep(0.9)

            for scroll_step in range(4):
                if is_instagram_action_blocked(ig_page):
                    return ("action_blocked", None)
                if is_instagram_unavailable(ig_page):
                    log("Postingan/Reels Instagram tidak ada ('Sorry, this page isn't available.'). Skip & cancel...")
                    return ("unavailable", None)

                kind, el = _scan_ig_like()
                if kind == "already_liked" and el is not None:
                    try:
                        el.scroll_into_view_if_needed(timeout=2000)
                    except Exception:
                        pass
                    log("Postingan/Reels Instagram sudah di-like sebelumnya. Mengambil bukti screenshot...")
                    return ("already_liked", capture_proof_screenshot(ig_page, "instagram", "like"))
                if kind == "like" and el is not None:
                    like_target = el
                    break

                if scroll_step < 3:
                    try:
                        reached_limit = ig_page.evaluate(
                            "() => { const before = window.scrollY; window.scrollBy(0, 420); return (window.scrollY === before && before > 0) || window.scrollY > 1400; }"
                        )
                        interruptible_sleep(0.35)
                        if reached_limit:
                            break
                    except Exception:
                        break

            if like_target:
                break

    if not like_target:
        log("Tombol Like Instagram tidak ditemukan setelah 2x percobaan (scroll). Cancel & ganti tugas lain...")
        save_debug_snapshot(ig_page, "ig_like_not_found")
        return ("unavailable", None)

    def _click_ig_heart(target_svg: Locator) -> bool:
        # Klik tombol pembungkus sempit (<= 56px) agar tidak salah klik angka jumlah like di sebelahnya
        try:
            parent_btn = target_svg.locator("xpath=ancestor::div[@role='button'][1] | ancestor::button[1]").first
            if parent_btn.is_visible(timeout=200):
                pbox = parent_btn.bounding_box()
                if pbox and pbox["width"] <= 56 and pbox["height"] <= 56:
                    if safe_click(parent_btn, timeout_ms=6000):
                        return True
        except Exception:
            pass
        return safe_click(target_svg, timeout_ms=6000)

    log("Klik tombol 'Like' pada postingan/Reels Instagram...")
    if not _click_ig_heart(like_target):
        log("Gagal klik tombol Like Instagram (terhalang/timeout). Cancel & ganti tugas lain...")
        save_debug_snapshot(ig_page, "ig_like_click_failed")
        return ("unavailable", None)

    # Tunggu konfirmasi; jika belum berubah dalam 3 detik, coba klik ulang langsung ke pusat ikon SVG 1x
    for retry_round in range(2):
        deadline = time.time() + (3.2 if retry_round == 0 else 4.2)
        while time.time() < deadline:
            if is_instagram_action_blocked(ig_page):
                return ("action_blocked", None)
            kind, el = _scan_ig_like()
            if kind == "already_liked":
                if el is not None:
                    try:
                        el.scroll_into_view_if_needed(timeout=2000)
                    except Exception:
                        pass
                try:
                    ig_page.mouse.move(10, 10)
                except Exception:
                    pass
                log("Like Instagram terkonfirmasi (ikon berubah ke Unlike).")
                return ("liked", capture_proof_screenshot(ig_page, "instagram", "like"))
            poll_sleep()

        if retry_round == 0:
            kind2, el2 = _scan_ig_like()
            if kind2 == "like" and el2 is not None:
                log("Like belum terkonfirmasi, mencoba klik ulang langsung ke ikon hati...")
                safe_click(el2, timeout_ms=5000, allow_force=True)

    log("Like Instagram belum terkonfirmasi. Cancel & ganti tugas lain...")
    save_debug_snapshot(ig_page, "ig_like_unconfirmed")
    return ("unavailable", None)


# ==========================================
# AKSI OK.RU (FOLLOW/JOIN & LIKE)
# ==========================================
def is_ok_login_required(ok_page: Page) -> bool:
    u = ok_page.url.lower()
    if "anonymmain" in u or "/login" in u:
        return True
    try:
        if ok_page.locator("input[name='st.email'], input[name='st.password']").first.is_visible(timeout=150):
            return True
    except Exception:
        pass
    return False


def follow_ok_account(ok_page: Page) -> tuple[str, Optional[Path]]:
    bring_to_front(ok_page)
    try:
        ok_page.wait_for_load_state("domcontentloaded", timeout=20000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(ok_page, "ok"):
        return ("network_error", None)

    try:
        body_now = ok_page.locator("body").inner_text(timeout=1200)
        if SELECTORS["ok_unavailable"].search(body_now):
            log("Halaman OK.ru tidak ada ('This page does not exist on OK').")
            return ("unavailable", None)
    except Exception:
        pass

    if is_ok_login_required(ok_page):
        return ("login_required", None)

    follow_btn: Optional[Locator] = None
    deadline = time.time() + 9.0
    while time.time() < deadline:
        try:
            btxt = ok_page.locator("body").inner_text(timeout=300)
            if SELECTORS["ok_unavailable"].search(btxt):
                return ("unavailable", None)
        except Exception:
            pass

        for role in ("button", "link"):
            loc = ok_page.get_by_role(role, name=SELECTORS["ok_following"])
            try:
                for i in range(min(loc.count(), 6)):
                    el = loc.nth(i)
                    if el.is_visible():
                        txt = " ".join((el.inner_text(timeout=250) or "").split())
                        log(f"Akun/grup OK.ru sudah di-follow/join ({txt}). Mengambil bukti screenshot...")
                        return ("already_following", capture_proof_screenshot(ok_page, "ok", "follow"))
            except Exception:
                pass

        for css in (
            "[data-l*='join' i], [data-l*='subscribe' i], [data-l*='addFriend' i], "
            "a.button-pro, button.button-pro, .group-join_btn, button, a"
        ):
            loc = ok_page.locator(css).filter(has_text=SELECTORS["ok_follow"])
            try:
                for i in range(min(loc.count(), 12)):
                    el = loc.nth(i)
                    if el.is_visible():
                        box = el.bounding_box()
                        if box and box["width"] < 420 and box["height"] < 90:
                            follow_btn = el
                            break
            except Exception:
                pass
            if follow_btn:
                break

        if follow_btn:
            break

        for role in ("button", "link"):
            cand = ok_page.get_by_role(role, name=SELECTORS["ok_follow"]).first
            try:
                if cand.is_visible(timeout=120):
                    follow_btn = cand
                    break
            except Exception:
                pass

        if follow_btn:
            break
        poll_sleep()

    if not follow_btn:
        log("Akun / tombol Follow OK.ru tidak muncul.")
        save_debug_snapshot(ok_page, "ok_follow_not_found")
        return ("unavailable", None)

    log("Klik tombol Follow/Join di OK.ru...")
    if not safe_click(follow_btn, timeout_ms=8000):
        log("Gagal klik tombol Follow/Join OK.ru (terhalang/timeout). Cancel & ganti tugas lain...")
        save_debug_snapshot(ok_page, "ok_follow_click_failed")
        return ("unavailable", None)

    deadline = time.time() + 7.0
    while time.time() < deadline:
        if is_ok_login_required(ok_page):
            return ("login_required", None)
        for role in ("button", "link"):
            loc = ok_page.get_by_role(role, name=SELECTORS["ok_following"])
            try:
                if loc.count() > 0 and loc.first.is_visible(timeout=120):
                    log("Follow/Join OK.ru terkonfirmasi.")
                    return ("followed", capture_proof_screenshot(ok_page, "ok", "follow"))
            except Exception:
                pass
        poll_sleep()

    return ("followed", capture_proof_screenshot(ok_page, "ok", "follow"))


def like_ok_post(ok_page: Page) -> tuple[str, Optional[Path]]:
    bring_to_front(ok_page)
    try:
        ok_page.wait_for_load_state("domcontentloaded", timeout=20000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(ok_page, "ok"):
        return ("network_error", None)

    try:
        body_now = ok_page.locator("body").inner_text(timeout=1200)
        if SELECTORS["ok_unavailable"].search(body_now):
            return ("unavailable", None)
    except Exception:
        pass

    if is_ok_login_required(ok_page):
        return ("login_required", None)

    def _is_like_active(el: Locator) -> bool:
        try:
            cls = (el.get_attribute("class") or "").lower()
            if (el.get_attribute("data-active") or "").lower() == "true" or (el.get_attribute("aria-pressed") or "").lower() == "true":
                return True
            if any(tok in cls for tok in ("__active", "_active", "is-active", "active_")):
                return True
            p_cls = (el.locator("xpath=..").get_attribute("class") or "").lower()
            if any(tok in p_cls for tok in ("__active", "_active", "is-active")):
                return True
        except Exception:
            pass
        return False

    like_selectors = (
        ".widget_cnt.controls-list_lk[data-type='CLASS']",
        "[data-l*='klass' i]",
        "[data-l*='like' i]",
        ".js-klass-action",
        ".klass_btn",
        "button[aria-label*='Class' i]",
        "button[aria-label*='Класс' i]",
        "button[aria-label*='Like' i]",
    )

    like_btn: Optional[Locator] = None
    for attempt in range(1, 3):
        if attempt > 1:
            log("Percobaan ke-2 mencari tombol Like OK.ru (scroll ulang)...")
            try:
                ok_page.evaluate("window.scrollTo(0, 0)")
            except Exception:
                pass
            interruptible_sleep(0.8)

        for scroll_step in range(7):
            try:
                body_now = ok_page.locator("body").inner_text(timeout=400)
                if SELECTORS["ok_unavailable"].search(body_now):
                    return ("unavailable", None)
            except Exception:
                pass

            for css in like_selectors:
                loc = ok_page.locator(css)
                try:
                    for i in range(min(loc.count(), 10)):
                        el = loc.nth(i)
                        if not el.is_visible():
                            continue
                        box = el.bounding_box()
                        if not box or box["width"] == 0 or box["height"] == 0:
                            continue
                        if _is_like_active(el):
                            el.scroll_into_view_if_needed()
                            return ("already_liked", capture_proof_screenshot(ok_page, "ok", "like"))
                        like_btn = el
                        break
                except Exception:
                    pass
                if like_btn:
                    break
            if like_btn:
                break

            if scroll_step < 6:
                try:
                    ok_page.evaluate("window.scrollBy(0, 500)")
                except Exception:
                    pass
                interruptible_sleep(0.30)

        if like_btn:
            break

    if not like_btn:
        log("Tombol Like OK.ru tidak ditemukan setelah 2x percobaan (scroll). Cancel & ganti tugas lain...")
        save_debug_snapshot(ok_page, "ok_like_not_found")
        return ("unavailable", None)

    log("Klik tombol Like / 'Class!' di OK.ru...")
    if not safe_click(like_btn, timeout_ms=8000):
        log("Gagal klik tombol Like OK.ru (terhalang/timeout). Cancel & ganti tugas lain...")
        save_debug_snapshot(ok_page, "ok_like_click_failed")
        return ("unavailable", None)

    deadline = time.time() + 5.0
    while time.time() < deadline:
        if is_ok_login_required(ok_page):
            return ("login_required", None)
        if _is_like_active(like_btn):
            return ("liked", capture_proof_screenshot(ok_page, "ok", "like"))
        poll_sleep()

    return ("liked", capture_proof_screenshot(ok_page, "ok", "like"))


# ==========================================
# AKSI VK.RU / VK.COM (ADD FRIEND, FOLLOW/JOIN & LIKE)
# ==========================================
def is_vk_login_required(vk_page: Page) -> bool:
    u = vk_page.url.lower()
    if "id.vk.com" in u or "id.vk.ru" in u or "/login" in u or "/join" in u:
        return True
    try:
        if vk_page.locator("input[name='login'], input[name='email'], form[action*='login']").first.is_visible(timeout=150):
            return True
    except Exception:
        pass
    return False


def is_vk_unavailable(vk_page: Page) -> bool:
    try:
        body = vk_page.locator("body").inner_text(timeout=500)
        return bool(SELECTORS["vk_unavailable"].search(body))
    except Exception:
        return False


def is_vk_captcha(vk_page: Page) -> bool:
    """Deteksi modal verifikasi manusia VK ('Проверяем, что вы не робот') agar user menyelesaikan manual."""
    try:
        body = vk_page.locator("body").inner_text(timeout=500)
        return bool(SELECTORS["vk_captcha"].search(body))
    except Exception:
        return False


def wait_vk_content_ready(vk_page: Page, max_wait: float = 5.0) -> None:
    """Tunggu sebentar hingga skeleton loading VK selesai dirender sebelum mencari tombol aksi."""
    deadline = time.time() + max_wait
    while time.time() < deadline:
        try:
            ready = vk_page.evaluate(
                """() => {
                    const main = document.querySelector('#page_body, #content, main, [role="main"]') || document.body;
                    if (!main) return false;
                    const text = (main.innerText || '').trim();
                    const hasAction = !!document.querySelector(
                        "[data-testid='post_footer_like_button'], [data-testid*='like_button'], " +
                        "[data-testid='profile_add_friend_button'], [data-testid='group_subscribe_button'], " +
                        "[data-testid='public_subscribe_button'], .PostButtonReactions, .like_btn, #join_button"
                    );
                    if (hasAction) return true;
                    return text.length > 40;
                }"""
            )
            if ready:
                return
        except Exception:
            return
        poll_sleep()


def follow_vk_account(vk_page: Page) -> tuple[str, Optional[Path]]:
    """
    Add friend / Send request / Follow / Join community di VK (vk.ru / vk.com), mendukung antarmuka Inggris & Rusia.
    """
    bring_to_front(vk_page)
    try:
        vk_page.wait_for_load_state("domcontentloaded", timeout=20000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(vk_page, "vk"):
        return ("network_error", None)
    if is_vk_login_required(vk_page):
        return ("login_required", None)
    if is_vk_captcha(vk_page):
        return ("captcha_required", None)
    if is_vk_unavailable(vk_page):
        log("Halaman / komunitas VK tidak tersedia atau dihapus.")
        return ("unavailable", None)

    wait_vk_content_ready(vk_page, max_wait=4.5)

    priority_css = (
        "[data-testid='profile_add_friend_button']",
        "[data-testid='group_subscribe_button']",
        "[data-testid='public_subscribe_button']",
        "#join_button",
        "#friend_status button",
        ".ProfileHeaderActions button",
        ".page_actions_btn",
        "button.FlatButton",
        "button, a",
    )

    follow_btn: Optional[Locator] = None
    deadline = time.time() + 11.0
    while time.time() < deadline:
        if is_vk_login_required(vk_page):
            return ("login_required", None)
        if is_vk_captcha(vk_page):
            return ("captcha_required", None)
        if is_vk_unavailable(vk_page):
            log("Halaman / komunitas VK tidak tersedia.")
            return ("unavailable", None)

        # 1. Cek apakah sudah Add friend / Following / Member / Request sent
        for role in ("button", "link"):
            loc = vk_page.get_by_role(role, name=SELECTORS["vk_following"])
            try:
                for i in range(min(loc.count(), 6)):
                    el = loc.nth(i)
                    if el.is_visible():
                        box = el.bounding_box()
                        # Abaikan menu sidebar kiri VK (x < 180)
                        if box and box["x"] >= 180:
                            txt = " ".join((el.inner_text(timeout=250) or "").split())
                            log(f"Akun/komunitas VK sudah di-follow/add friend ({txt}). Mengambil bukti screenshot...")
                            return ("already_following", capture_proof_screenshot(vk_page, "vk", "follow"))
            except Exception:
                pass

        # 2. Cari tombol Add friend / Send request / Follow / Subscribe / Join / Добавить в друзья / Подписаться / Вступить
        for css in priority_css:
            loc = vk_page.locator(css).filter(has_text=SELECTORS["vk_follow"])
            try:
                for i in range(min(loc.count(), 12)):
                    el = loc.nth(i)
                    if not el.is_visible() or not el.is_enabled():
                        continue
                    box = el.bounding_box()
                    if box and box["x"] >= 180 and box["width"] < 420 and box["height"] < 85:
                        follow_btn = el
                        break
            except Exception:
                pass
            if follow_btn:
                break

        if follow_btn:
            break

        for role in ("button", "link"):
            cand = vk_page.get_by_role(role, name=SELECTORS["vk_follow"]).first
            try:
                if cand.is_visible(timeout=120) and cand.is_enabled():
                    box = cand.bounding_box()
                    if box and box["x"] >= 180:
                        follow_btn = cand
                        break
            except Exception:
                pass

        if follow_btn:
            break
        poll_sleep()

    if not follow_btn:
        log("Tombol Add friend / Send request / Follow / Join tidak ditemukan di halaman VK.")
        save_debug_snapshot(vk_page, "vk_follow_not_found")
        return ("unavailable", None)

    btn_txt = ""
    try:
        btn_txt = " ".join((follow_btn.inner_text(timeout=250) or "").split())
    except Exception:
        pass
    log(f"Klik tombol '{btn_txt or 'Follow/Add friend'}' di VK...")
    if not safe_click(follow_btn, timeout_ms=8000):
        log("Gagal klik tombol Follow/Add friend di VK (terhalang/timeout). Skip & cancel...")
        save_debug_snapshot(vk_page, "vk_follow_click_failed")
        return ("unavailable", None)

    deadline = time.time() + 7.0
    while time.time() < deadline:
        if is_vk_login_required(vk_page):
            return ("login_required", None)
        if is_vk_captcha(vk_page):
            return ("captcha_required", None)
        for role in ("button", "link"):
            loc = vk_page.get_by_role(role, name=SELECTORS["vk_following"])
            try:
                for i in range(min(loc.count(), 5)):
                    el = loc.nth(i)
                    if el.is_visible():
                        box = el.bounding_box()
                        if box and box["x"] >= 180:
                            txt = " ".join((el.inner_text(timeout=200) or "").split())
                            log(f"Aksi VK (Add friend/Follow/Join) terkonfirmasi ({txt}).")
                            return ("followed", capture_proof_screenshot(vk_page, "vk", "follow"))
            except Exception:
                pass
        poll_sleep()

    log("Tombol Add friend/Follow/Join VK sudah diklik, mengambil bukti screenshot...")
    return ("followed", capture_proof_screenshot(vk_page, "vk", "follow"))


def like_vk_post(vk_page: Page) -> tuple[str, Optional[Path]]:
    """
    Memberi Like pada postingan (/wall), foto (/photo), video (/video), atau clip (/clip) di VK.
    Otomatis tunggu skeleton selesai & scroll ke bawah jika gambar/caption panjang hingga 2x percobaan;
    jika tetap tidak ditemukan atau halaman hilang/not found -> return 'unavailable' (auto Cancel & ganti tugas lain).
    """
    bring_to_front(vk_page)
    try:
        vk_page.wait_for_load_state("domcontentloaded", timeout=20000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(vk_page, "vk"):
        return ("network_error", None)
    if is_vk_login_required(vk_page):
        return ("login_required", None)
    if is_vk_captcha(vk_page):
        return ("captcha_required", None)
    if is_vk_unavailable(vk_page):
        log("Postingan/media VK tidak tersedia atau dihapus.")
        return ("unavailable", None)

    wait_vk_content_ready(vk_page, max_wait=5.5)

    def _is_vk_like_active(el: Locator) -> bool:
        try:
            cls = (el.get_attribute("class") or "").lower()
            pressed = (el.get_attribute("aria-pressed") or "").lower()
            rset = (el.get_attribute("data-reaction-set") or "").lower()
            liked = (el.get_attribute("data-liked") or "").lower()
            if pressed == "true" or rset in ("true", "1") or liked in ("true", "1"):
                return True
            if any(tok in cls for tok in ("--active", "_active", "my_like", "active", "reacted", "like_fill")):
                return True
            if el.locator("[class*='like_fill' i]").count() > 0:
                return True
            p_cls = (el.locator("xpath=..").get_attribute("class") or "").lower()
            if any(tok in p_cls for tok in ("--active", "_active", "my_like", "reacted")):
                return True
        except Exception:
            pass
        return False

    like_selectors = (
        "[data-testid='post_footer_like_button']",
        "[data-testid*='like_button' i]",
        "[data-testid*='reaction' i]",
        ".PostButtonReactions",
        ".PostBottomAction[data-reaction-target-object]",
        "[data-reaction-target-object]",
        ".like_btn.like",
        ".like_btn",
        ".pv_like_wrap",
        ".videoplayer_like",
        "button[aria-label*='Like' i]",
        "button[aria-label*='Нравится' i]",
        "[role='button'][aria-label*='Like' i]",
        "[role='button'][aria-label*='Нравится' i]",
        "a[aria-label*='Like' i]",
        "a[aria-label*='Нравится' i]",
        "svg[class*='like_outline' i]",
        "svg[class*='like_fill' i]",
    )

    def _scan_vk_like() -> tuple[Optional[str], Optional[Locator]]:
        for css in like_selectors:
            loc = vk_page.locator(css)
            try:
                count = min(loc.count(), 12)
                for i in range(count):
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    box = el.bounding_box()
                    if not box or box["width"] == 0 or box["height"] == 0 or box["x"] < 150:
                        continue
                    # Jika berupa ikon SVG, naik ke tombol pembungkus terdekat bila ada
                    target = el
                    if css.startswith("svg"):
                        try:
                            parent_btn = el.locator("xpath=ancestor::button[1] | ancestor::div[@role='button'][1] | ancestor::a[1]").first
                            if parent_btn.is_visible(timeout=150):
                                target = parent_btn
                        except Exception:
                            pass
                    if _is_vk_like_active(target):
                        return ("already_liked", target)
                    return ("like", target)
            except Exception:
                pass
        return (None, None)

    like_btn: Optional[Locator] = None
    for attempt in range(1, 3):
        if attempt > 1:
            log("Percobaan ke-2 mencari tombol Like VK (scroll ulang)...")
            try:
                vk_page.evaluate("window.scrollTo(0, 0)")
            except Exception:
                pass
            interruptible_sleep(0.8)

        # Scroll bertahap ke bawah (hingga 7 langkah x 550px) untuk melewati gambar/caption panjang
        for scroll_step in range(8):
            if is_vk_login_required(vk_page):
                return ("login_required", None)
            if is_vk_captcha(vk_page):
                return ("captcha_required", None)
            if is_vk_unavailable(vk_page):
                log("Postingan/media VK tidak tersedia atau dihapus.")
                return ("unavailable", None)

            kind, el = _scan_vk_like()
            if kind == "already_liked" and el is not None:
                try:
                    el.scroll_into_view_if_needed(timeout=3000)
                except Exception:
                    pass
                log("Postingan VK sudah di-like sebelumnya. Mengambil bukti screenshot...")
                return ("already_liked", capture_proof_screenshot(vk_page, "vk", "like"))
            if kind == "like" and el is not None:
                like_btn = el
                break

            if scroll_step < 7:
                try:
                    reached_bottom = vk_page.evaluate(
                        "() => { const before = window.scrollY; window.scrollBy(0, 550); return window.scrollY === before && before > 0; }"
                    )
                    interruptible_sleep(0.30)
                    if reached_bottom:
                        break
                except Exception:
                    break

        if like_btn:
            break

    if not like_btn:
        log("Tombol Like VK tidak ditemukan setelah 2x percobaan (scroll). Cancel & ganti tugas lain...")
        save_debug_snapshot(vk_page, "vk_like_not_found")
        return ("unavailable", None)

    log("Klik tombol 'Like' di VK...")
    if not safe_click(like_btn, timeout_ms=8000):
        log("Gagal klik tombol Like di VK (terhalang/timeout). Cancel & ganti tugas lain...")
        save_debug_snapshot(vk_page, "vk_like_click_failed")
        return ("unavailable", None)

    deadline = time.time() + 6.0
    while time.time() < deadline:
        if is_vk_login_required(vk_page):
            return ("login_required", None)
        if is_vk_captcha(vk_page):
            return ("captcha_required", None)
        if _is_vk_like_active(like_btn):
            try:
                like_btn.scroll_into_view_if_needed(timeout=2000)
            except Exception:
                pass
            log("Like VK terkonfirmasi.")
            return ("liked", capture_proof_screenshot(vk_page, "vk", "like"))
        poll_sleep()

    log("Tombol Like VK sudah diklik, mengambil bukti screenshot...")
    return ("liked", capture_proof_screenshot(vk_page, "vk", "like"))


# ==========================================
# AKSI YOUTUBE (SUBSCRIBE & LIKE VIDEO/SHORTS)
# ==========================================
def is_youtube_login_required(yt_page: Page) -> bool:
    u = yt_page.url.lower()
    if "accounts.google.com" in u or "/signin" in u:
        return True
    try:
        modal = yt_page.locator("ytd-modal-with-title-and-button-renderer, tp-yt-paper-dialog").first
        if modal.is_visible(timeout=120):
            txt = (modal.inner_text(timeout=200) or "").lower()
            if "sign in" in txt or "войти" in txt or "login" in txt:
                return True
    except Exception:
        pass
    return False


def is_youtube_unavailable(yt_page: Page) -> bool:
    try:
        body = yt_page.locator("body").inner_text(timeout=500)
        return bool(SELECTORS["yt_unavailable"].search(body))
    except Exception:
        return False


def subscribe_youtube_channel(yt_page: Page) -> tuple[str, Optional[Path]]:
    """Subscribe ke channel YouTube (/@handle atau /channel/UC...) lalu ambil screenshot bukti."""
    bring_to_front(yt_page)
    try:
        yt_page.wait_for_load_state("domcontentloaded", timeout=20000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(yt_page, "youtube"):
        return ("network_error", None)
    if is_youtube_login_required(yt_page):
        return ("login_required", None)
    if is_youtube_unavailable(yt_page):
        log("Channel YouTube tidak tersedia atau tidak ditemukan.")
        return ("unavailable", None)

    sub_css = (
        "yt-subscribe-button-view-model button",
        "#subscribe-button button",
        "ytd-subscribe-button-renderer button",
        "button[aria-label*='Subscribe' i]",
        "button[aria-label*='Подписаться' i]",
        "button[aria-label*='Unsubscribe' i]",
    )

    def _scan_yt_sub() -> tuple[Optional[str], Optional[Locator]]:
        for css in sub_css:
            loc = yt_page.locator(css)
            try:
                for i in range(min(loc.count(), 8)):
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    box = el.bounding_box()
                    if not box or box["width"] < 40 or box["height"] > 80:
                        continue
                    txt = " ".join((el.inner_text(timeout=200) or "").split())
                    aria = (el.get_attribute("aria-label") or "").strip()
                    if SELECTORS["yt_subscribed"].match(txt) or re.search(r"unsubscribe|отменить\s+подписку|current\s+subscription", aria, re.IGNORECASE):
                        return ("already_following", el)
                    if SELECTORS["yt_subscribe"].match(txt) or (re.search(r"\bsubscribe\b|подписаться", aria, re.IGNORECASE) and "unsubscribe" not in aria.lower()):
                        return ("subscribe", el)
            except Exception:
                pass
        return (None, None)

    sub_btn: Optional[Locator] = None
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if is_youtube_login_required(yt_page):
            return ("login_required", None)
        if is_youtube_unavailable(yt_page):
            return ("unavailable", None)
        kind, el = _scan_yt_sub()
        if kind == "already_following" and el is not None:
            log("Channel YouTube sudah di-subscribe sebelumnya. Mengambil bukti screenshot...")
            return ("already_following", capture_proof_screenshot(yt_page, "youtube", "subscribe"))
        if kind == "subscribe" and el is not None:
            sub_btn = el
            break
        poll_sleep()

    if not sub_btn:
        log("Tombol Subscribe YouTube tidak ditemukan.")
        save_debug_snapshot(yt_page, "yt_subscribe_not_found")
        return ("unavailable", None)

    log("Klik tombol 'Subscribe' di YouTube...")
    if not safe_click(sub_btn, timeout_ms=8000):
        save_debug_snapshot(yt_page, "yt_subscribe_click_failed")
        return ("unavailable", None)

    deadline = time.time() + 7.0
    while time.time() < deadline:
        if is_youtube_login_required(yt_page):
            return ("login_required", None)
        kind, _ = _scan_yt_sub()
        if kind == "already_following":
            log("Subscribe YouTube terkonfirmasi (Subscribed).")
            return ("followed", capture_proof_screenshot(yt_page, "youtube", "subscribe"))
        poll_sleep()

    log("Subscribe YouTube sudah diklik, mengambil bukti screenshot...")
    return ("followed", capture_proof_screenshot(yt_page, "youtube", "subscribe"))


def like_youtube_video(yt_page: Page) -> tuple[str, Optional[Path]]:
    """Like video YouTube (/watch) maupun Shorts (/shorts/) lalu ambil screenshot bukti."""
    bring_to_front(yt_page)
    try:
        yt_page.wait_for_load_state("domcontentloaded", timeout=20000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(yt_page, "youtube"):
        return ("network_error", None)
    if is_youtube_login_required(yt_page):
        return ("login_required", None)
    if is_youtube_unavailable(yt_page):
        log("Video YouTube tidak tersedia / privat.")
        return ("unavailable", None)

    is_shorts = "/shorts/" in yt_page.url.lower()
    like_css = (
        (
            "ytd-reel-video-renderer[is-active] like-button-view-model button",
            "ytd-reel-video-renderer[is-active] #like-button button",
            "like-button-view-model button",
            "button[aria-label*='like this video' i]",
            "button[aria-label*='Нравится' i]",
        )
        if is_shorts
        else (
            "#top-level-buttons-computed like-button-view-model button",
            "#segmented-like-button button",
            "like-button-view-model button",
            "button[aria-label*='like this video' i]",
            "button[aria-label*='Нравится' i]",
            "button[aria-label*='suka video ini' i]",
        )
    )

    def _scan_yt_like() -> tuple[Optional[str], Optional[Locator]]:
        for css in like_css:
            loc = yt_page.locator(css)
            try:
                for i in range(min(loc.count(), 8)):
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    aria = (el.get_attribute("aria-label") or "").lower()
                    if "dislike" in aria or "не нравится" in aria or "tidak suka" in aria:
                        continue
                    box = el.bounding_box()
                    if not box or box["width"] < 18 or box["height"] < 18:
                        continue
                    pressed = (el.get_attribute("aria-pressed") or "").lower()
                    if pressed == "true":
                        return ("already_liked", el)
                    return ("like", el)
            except Exception:
                pass
        return (None, None)

    like_btn: Optional[Locator] = None
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if is_youtube_login_required(yt_page):
            return ("login_required", None)
        if is_youtube_unavailable(yt_page):
            return ("unavailable", None)
        kind, el = _scan_yt_like()
        if kind == "already_liked" and el is not None:
            log("Video YouTube sudah di-like sebelumnya. Mengambil bukti screenshot...")
            return ("already_liked", capture_proof_screenshot(yt_page, "youtube", "like"))
        if kind == "like" and el is not None:
            like_btn = el
            break
        poll_sleep()

    if not like_btn:
        log("Tombol Like YouTube tidak ditemukan.")
        save_debug_snapshot(yt_page, "yt_like_not_found")
        return ("unavailable", None)

    log("Klik tombol 'Like' di YouTube...")
    if not safe_click(like_btn, timeout_ms=8000):
        save_debug_snapshot(yt_page, "yt_like_click_failed")
        return ("unavailable", None)

    deadline = time.time() + 6.0
    while time.time() < deadline:
        if is_youtube_login_required(yt_page):
            return ("login_required", None)
        kind, _ = _scan_yt_like()
        if kind == "already_liked":
            log("Like YouTube terkonfirmasi.")
            return ("liked", capture_proof_screenshot(yt_page, "youtube", "like"))
        poll_sleep()

    log("Tombol Like YouTube sudah diklik, mengambil bukti screenshot...")
    return ("liked", capture_proof_screenshot(yt_page, "youtube", "like"))


# ==========================================
# AKSI YANDEX (DZEN READ, KINOPOISK, DZEN LIKE/FOLLOW)
# ==========================================
def is_yandex_captcha(page: Page) -> bool:
    u = page.url.lower()
    if "showcaptcha" in u or "smartcaptcha" in u:
        return True
    try:
        body = page.locator("body").inner_text(timeout=450)
        return bool(SELECTORS["yandex_captcha"].search(body))
    except Exception:
        return False


def is_yandex_unavailable(page: Page) -> bool:
    try:
        body = page.locator("body").inner_text(timeout=450)
        return bool(SELECTORS["yandex_unavailable"].search(body))
    except Exception:
        return False


def _sync_vboost_hidden(vb_page: Optional[Page], is_hidden: bool) -> None:
    """
    Sinkronisasi state document.hidden / visibilityState pada tab VBoost saat Playwright CDP terhubung:
    Playwright CDP mempertahankan document.hidden=false pada tab background Chrome sehingga timer
    heartbeat VBoost (yang hanya mengirim heartbeat saat document.hidden===true) macet di 0/Ns.
    - Saat pindah ke tab target asli (Instagram/YouTube/VK/OK/Dzen): set hidden=true + event visibilitychange.
    - Saat menutup tab target & kembali ke VBoost: hapus override (kembalikan getter native) + event visibilitychange/focus.
    """
    if vb_page is None:
        return
    try:
        if vb_page.is_closed():
            return
        if is_hidden:
            vb_page.evaluate(
                """() => {
                    Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
                    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
                    document.dispatchEvent(new Event('visibilitychange'));
                }"""
            )
        else:
            vb_page.evaluate(
                """() => {
                    try { delete document.hidden; } catch {}
                    try { delete document.visibilityState; } catch {}
                    document.dispatchEvent(new Event('visibilitychange'));
                    window.dispatchEvent(new Event('focus'));
                }"""
            )
    except Exception:
        pass


def _is_crediting_payout(vb_page: Page) -> bool:
    """Cek apakah VBoost sedang menampilkan 'Crediting payout...' pada kartu tugas Watch."""
    try:
        txt = (vb_page.evaluate("() => (document.body.innerText || '').slice(0, 3500)") or "").lower()
        return "crediting payout" in txt or "payout credited" in txt or "начисление" in txt
    except Exception:
        return False


def _read_vboost_timer_progress(vb_page: Page) -> tuple[int, int, bool]:
    """
    Baca progres timer pada vb_page TANPA mengambil fokus tab target:
    Memindai SEMUA kecocokan 'X/Y sec' di daftar 'In progress (N)' lalu memilih progres tertinggi
    agar kartu aktif yang sedang berjalan (misal 7/10 sec) tidak tertutup kartu lain yang 0/10 sec.
    Return: (elapsed_sec, total_sec, has_file_input)
    """
    try:
        has_file = vb_page.locator("input[type='file']").count() > 0
        txt = vb_page.evaluate("() => (document.body.innerText || '').slice(0, 6500)") or ""
        matches = list(re.finditer(r"(\d+)\s*/\s*(\d+)\s*s(?:ec)?\b", txt, re.IGNORECASE))
        if matches:
            best_cur, best_tot = -1, -1
            best_ratio = -1.0
            for m in matches:
                c = int(m.group(1))
                t = int(m.group(2))
                if t <= 0 or t > 300:
                    continue
                ratio = c / float(t)
                if ratio > best_ratio or (ratio == best_ratio and c > best_cur):
                    best_ratio = ratio
                    best_cur, best_tot = c, t
            if best_tot > 0:
                return (best_cur, best_tot, has_file)
        return (-1, -1, has_file)
    except Exception:
        return (-1, -1, False)


def complete_yandex_dzen_read(dzen_page: Page, vb_page: Optional[Page] = None) -> tuple[str, Optional[Path]]:
    """
    Mengerjakan tugas 'Dzen read' (Яндекс.Дзен - Дочитывания):
    - Membaca artikel Dzen secara perlahan sampai bawah sambil memantau timer 'Timed view (30s)' di VBoost.
    - Otomatis beradaptasi jika timer VBoost butuh tab aktif atau berjalan di latar belakang.
    - Setelah timer selesai, otomatis Claim atau mengembalikan screenshot untuk diunggah bila form file terbuka.
    """
    timed_secs = get_timed_view_seconds(vb_page) if vb_page is not None else 0
    target_secs = max(timed_secs, 18 if ACTIVE_SPEED_NAME == "fast" else 12)

    bring_to_front(dzen_page)
    try:
        dzen_page.wait_for_load_state("domcontentloaded", timeout=25000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(dzen_page, "yandex"):
        return ("network_error", None)
    if is_yandex_captcha(dzen_page):
        return ("captcha_required", None)
    if is_yandex_unavailable(dzen_page):
        log("Artikel Dzen tidak ditemukan / dihapus.")
        return ("unavailable", None)

    interruptible_sleep(1.5)
    if is_yandex_captcha(dzen_page):
        return ("captcha_required", None)

    log(f"Membaca artikel Dzen secara perlahan sampai bawah (target {target_secs} dtk)...")
    read_start = time.time()
    max_wait = float(target_secs + 25)
    last_prog = -1
    checked_vb_focus = False

    if vb_page is not None and timed_secs > 0:
        _sync_vboost_hidden(vb_page, True)

    try:
        while (time.time() - read_start) < max_wait:
            if is_yandex_captcha(dzen_page):
                return ("captcha_required", None)
            try:
                dzen_page.evaluate("window.scrollBy({ top: 360, behavior: 'smooth' })")
            except Exception:
                pass
            interruptible_sleep(2.0)

            if vb_page is not None and timed_secs > 0:
                cur_s, tot_s, has_file = _read_vboost_timer_progress(vb_page)
                if has_file:
                    log("Form upload screenshot VBoost sudah terbuka setelah Timed view selesai.")
                    break
                if tot_s > 0 and cur_s >= tot_s:
                    log(f"Timer Timed view selesai ({cur_s}/{tot_s}s).")
                    break
                if cur_s > last_prog:
                    last_prog = cur_s
                if not checked_vb_focus and (time.time() - read_start) >= 12.0 and cur_s < 4:
                    checked_vb_focus = True
                    _sync_vboost_hidden(vb_page, False)
                    bring_to_front(vb_page)
                    interruptible_sleep(3.0)
                    cur2, tot2, has_file2 = _read_vboost_timer_progress(vb_page)
                    if has_file2 or (tot2 > 0 and cur2 >= tot2):
                        break
                    if cur2 > cur_s + 1:
                        log(f"Timer VBoost berjalan saat tab fokus ({cur2}/{tot2}s) — menunggu hingga selesai...")
                        while (time.time() - read_start) < max_wait:
                            interruptible_sleep(2.0)
                            c3, t3, hf3 = _read_vboost_timer_progress(vb_page)
                            if hf3 or (t3 > 0 and c3 >= t3) or c3 == -1:
                                break
                        break
                    bring_to_front(dzen_page)
                    _sync_vboost_hidden(vb_page, True)
            else:
                if (time.time() - read_start) >= target_secs:
                    break
    finally:
        if vb_page is not None and timed_secs > 0:
            _sync_vboost_hidden(vb_page, False)

    bring_to_front(dzen_page)
    proof = capture_proof_screenshot(dzen_page, "yandex", "dzen_read")

    if vb_page is not None:
        bring_to_front(vb_page)
        interruptible_sleep(1.0)
        if vb_page.locator("input[type='file']").count() > 0:
            return ("liked", proof)
        claim_btn = find_clickable_by_patterns(vb_page, SELECTORS["watch_claim_btn"], timeout_ms=2500, min_x=250.0)
        if claim_btn:
            log("Timer Timed view selesai -> klik tombol konfirmasi/claim di VBoost...")
            safe_click(claim_btn, timeout_ms=6000)
            page_delay()
            back_btn = find_clickable_by_patterns(vb_page, SELECTORS["back_to_tasks"], timeout_ms=1000, min_x=260.0)
            if back_btn:
                safe_click(back_btn, timeout_ms=6000)
                page_delay()
            return ("watch_completed", None)
        # Jika form masih terkunci pada 'Open target page' (timer gagal mencapai 100%) -> simpan debug & batalkan rapi
        if vb_page.get_by_text(re.compile(r"open\s+target\s+page", re.IGNORECASE)).first.is_visible(timeout=200):
            cur_end, tot_end, _ = _read_vboost_timer_progress(vb_page)
            log(f"Timed view VBoost belum selesai mencapai 100% ({cur_end}/{tot_end}s) -> batalkan tugas agar lanjut...")
            save_debug_snapshot(vb_page, "yandex_dzen_timed_view_stuck")
            return ("unavailable", None)
        back_btn = find_clickable_by_patterns(vb_page, SELECTORS["back_to_tasks"], timeout_ms=800, min_x=260.0)
        if back_btn:
            safe_click(back_btn, timeout_ms=6000)
            page_delay()
        return ("watch_completed", None)

    return ("liked", proof)


def follow_yandex_dzen(dzen_page: Page) -> tuple[str, Optional[Path]]:
    """Mengerjakan tugas 'Dzen follow' (Яндекс.Дзен - Подписчики): klik Подписаться / Subscribe lalu screenshot."""
    bring_to_front(dzen_page)
    try:
        dzen_page.wait_for_load_state("domcontentloaded", timeout=25000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(dzen_page, "yandex"):
        return ("network_error", None)
    if "passport.yandex" in dzen_page.url.lower():
        return ("login_required", None)
    if is_yandex_captcha(dzen_page):
        return ("captcha_required", None)
    if is_yandex_unavailable(dzen_page):
        return ("unavailable", None)

    sub_pat = re.compile(r"^\s*(подписаться|subscribe|follow)\s*$", re.IGNORECASE)
    subbed_pat = re.compile(r"^\s*(вы\s+подписаны|подписка\s+оформлена|subscribed|following|отписаться)\s*$", re.IGNORECASE)

    follow_btn: Optional[Locator] = None
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if is_yandex_captcha(dzen_page):
            return ("captcha_required", None)
        if "passport.yandex" in dzen_page.url.lower():
            return ("login_required", None)

        btns = dzen_page.locator("button, a[role='button']")
        try:
            for i in range(min(btns.count(), 40)):
                el = btns.nth(i)
                if not el.is_visible():
                    continue
                txt = " ".join((el.inner_text(timeout=180) or "").split())
                if subbed_pat.match(txt):
                    log(f"Channel Dzen sudah diikuti ({txt}). Mengambil bukti screenshot...")
                    return ("already_following", capture_proof_screenshot(dzen_page, "yandex", "dzen_follow"))
                if sub_pat.match(txt) and el.is_enabled():
                    follow_btn = el
                    break
        except Exception:
            pass
        if follow_btn:
            break
        poll_sleep()

    if not follow_btn:
        log("Tombol Подписаться/Subscribe di Dzen tidak ditemukan.")
        save_debug_snapshot(dzen_page, "yandex_dzen_follow_not_found")
        return ("unavailable", None)

    log("Klik tombol 'Подписаться' di Dzen...")
    if not safe_click(follow_btn, timeout_ms=8000):
        return ("unavailable", None)

    deadline = time.time() + 6.0
    while time.time() < deadline:
        if "passport.yandex" in dzen_page.url.lower():
            return ("login_required", None)
        try:
            if dzen_page.get_by_role("button", name=subbed_pat).first.is_visible(timeout=150):
                log("Follow channel Dzen terkonfirmasi.")
                return ("followed", capture_proof_screenshot(dzen_page, "yandex", "dzen_follow"))
        except Exception:
            pass
        poll_sleep()

    return ("followed", capture_proof_screenshot(dzen_page, "yandex", "dzen_follow"))


def complete_yandex_kinopoisk(kp_page: Page) -> tuple[str, Optional[Path]]:
    """
    Mengerjakan tugas rating ekspektasi Kinopoisk ('Накрутка рейтинга ожидания КиноПоиска'):
    Klik tombol 'Буду смотреть' / 'Will watch' pada halaman film lalu ambil screenshot bukti.
    """
    bring_to_front(kp_page)
    try:
        kp_page.wait_for_load_state("domcontentloaded", timeout=25000)
    except PlaywrightTimeoutError:
        pass

    if check_and_retry_network_error(kp_page, "yandex"):
        return ("network_error", None)
    if "passport.yandex" in kp_page.url.lower() or "/auth" in kp_page.url.lower():
        return ("login_required", None)
    if is_yandex_captcha(kp_page):
        return ("captcha_required", None)
    if is_yandex_unavailable(kp_page):
        log("Halaman film Kinopoisk tidak ditemukan.")
        return ("unavailable", None)

    def _scan_kp_btn() -> tuple[Optional[str], Optional[Locator]]:
        btns = kp_page.locator("button, a[role='button']")
        try:
            for i in range(min(btns.count(), 40)):
                el = btns.nth(i)
                if not el.is_visible():
                    continue
                txt = " ".join((el.inner_text(timeout=180) or "").split())
                if not txt or len(txt) > 50:
                    continue
                if SELECTORS["kinopoisk_wait_active"].search(txt):
                    return ("already_following", el)
                if SELECTORS["kinopoisk_wait_btn"].match(txt):
                    cls = (el.get_attribute("class") or "").lower()
                    pressed = (el.get_attribute("aria-pressed") or "").lower()
                    if pressed == "true" or "active" in cls or "checked" in cls:
                        return ("already_following", el)
                    return ("click", el)
        except Exception:
            pass
        return (None, None)

    target_btn: Optional[Locator] = None
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if "passport.yandex" in kp_page.url.lower():
            return ("login_required", None)
        if is_yandex_captcha(kp_page):
            return ("captcha_required", None)
        kind, el = _scan_kp_btn()
        if kind == "already_following" and el is not None:
            log("Film Kinopoisk sudah ada di 'Буду смотреть'. Mengambil bukti screenshot...")
            return ("already_following", capture_proof_screenshot(kp_page, "yandex", "kinopoisk"))
        if kind == "click" and el is not None:
            target_btn = el
            break
        poll_sleep()

    if not target_btn:
        log("Tombol 'Буду смотреть' di Kinopoisk tidak ditemukan.")
        save_debug_snapshot(kp_page, "yandex_kinopoisk_not_found")
        return ("unavailable", None)

    log("Klik tombol 'Буду смотреть' di Kinopoisk...")
    if not safe_click(target_btn, timeout_ms=8000):
        save_debug_snapshot(kp_page, "yandex_kinopoisk_click_failed")
        return ("unavailable", None)

    deadline = time.time() + 6.0
    while time.time() < deadline:
        if "passport.yandex" in kp_page.url.lower():
            return ("login_required", None)
        if is_yandex_captcha(kp_page):
            return ("captcha_required", None)
        kind, _ = _scan_kp_btn()
        if kind == "already_following":
            log("Status 'Буду смотреть' Kinopoisk terkonfirmasi.")
            return ("followed", capture_proof_screenshot(kp_page, "yandex", "kinopoisk"))
        poll_sleep()

    log("Tombol 'Буду смотреть' Kinopoisk sudah diklik, mengambil bukti screenshot...")
    return ("followed", capture_proof_screenshot(kp_page, "yandex", "kinopoisk"))


def complete_yandex_generic(y_page: Page, action: str, vb_page: Optional[Page] = None) -> tuple[str, Optional[Path]]:
    """Router aksi Yandex (Kinopoisk / Dzen follow / Dzen read)."""
    u = y_page.url.lower()
    if "kinopoisk.ru" in u or action == "kinopoisk":
        return complete_yandex_kinopoisk(y_page)
    if action == "follow":
        return follow_yandex_dzen(y_page)
    return complete_yandex_dzen_read(y_page, vb_page=vb_page)


# ==========================================
# AKSI VIEW / WATCH BERDURASI (YOUTUBE / INSTAGRAM / VK / OK)
# ==========================================
def _read_vboost_timer_sum(vb_page: Page) -> int:
    """Jumlah total seluruh detik progres 'X/Y sec' di halaman VBoost (mendeteksi kartu mana pun yang sedang berjalan)."""
    try:
        txt = vb_page.evaluate("() => (document.body.innerText || '').slice(0, 8000)") or ""
        return sum(int(m.group(1)) for m in re.finditer(r"(\d+)\s*/\s*(\d+)\s*s(?:ec)?\b", txt, re.IGNORECASE) if int(m.group(2)) <= 300)
    except Exception:
        return -1


def _get_in_progress_count(vb_page: Page) -> int:
    """Baca jumlah kartu 'In progress (N)' di halaman VBoost (0 jika tidak ada)."""
    try:
        txt = vb_page.evaluate("() => (document.body.innerText || '').slice(0, 1400)") or ""
        m = re.search(r"in\s+progress\s*\((\d+)\)", txt, re.IGNORECASE)
        if m:
            return int(m.group(1))
        if re.search(r"\bin\s+progress\b", txt, re.IGNORECASE):
            return 1
    except Exception:
        pass
    return 0


def _has_view_verified_toast(vb_txt_lower: str) -> bool:
    """Deteksi notifikasi sukses VBoost seperti 'Task verified and credited to your balance!'."""
    return any(
        kw in vb_txt_lower
        for kw in (
            "verified and credited",
            "credited to your balance",
            "task verified",
            "payout credited",
            "задание проверено",
            "начислено на баланс",
        )
    )


def watch_view_task(
    vb_page: Page,
    target_page: Page,
    duration_seconds: int,
    active_network: str,
    browser: Optional[Browser] = None,
    context: Optional[BrowserContext] = None,
    keep_tabs: bool = False,
) -> tuple[str, Optional[Path]]:
    """
    Alur sederhana & akurat untuk tugas 'View · Ns' (klik Watch -> Open -> tunggu N detik -> tutup tab -> cek notif):
    1. Fokus penuh ke tab target tanpa menyentuh/polling tab VBoost selama N detik (+2 dtk buffer).
    2. Begitu durasi selesai, LANGSUNG tutup tab target (sama seperti manual) agar fokus kembali otomatis ke VBoost.
    3. Cek notifikasi 'Task verified and credited to your balance!' / 'Crediting payout...' / kartu In progress berkurang.
    4. Jika timer baru terisi sebagian (misal 7/10s), otomatis klik 'Open again ↗' sekali lagi untuk sisa detiknya lalu tutup tab.
    """
    in_progress_before = _get_in_progress_count(vb_page)
    same_tab = target_page == vb_page

    def _watch_and_close(tab: Page, wait_s: int, is_same: bool) -> bool:
        """Tetap di tab target selama wait_s detik sambil menyinkronkan visibilityState VBoost, lalu tutup tabnya."""
        if not is_same:
            bring_to_front(tab)
            if "youtube.com" in (tab.url or "").lower() or "youtu.be" in (tab.url or "").lower():
                try:
                    tab.evaluate(
                        """() => {
                            const v = document.querySelector('video');
                            if (v && v.paused) { v.muted = true; v.play().catch(() => {}); }
                        }"""
                    )
                except Exception:
                    pass
        # Beri jeda 0.4 dtk agar request { opened: true } di VBoost selesai, lalu sinkronkan hidden=true
        interruptible_sleep(0.4)
        _sync_vboost_hidden(vb_page, True)
        try:
            log(f"Menonton tab {active_network} selama {wait_s} detik (target tugas {duration_seconds}s)...")
            interruptible_sleep(wait_s)
        finally:
            if not is_same and not keep_tabs:
                log(f"Durasi {wait_s} detik selesai -> menutup tab {active_network} dan kembali ke VBoost...")
                force_close_page(tab, browser=browser)
            bring_to_front(vb_page)
            _sync_vboost_hidden(vb_page, False)
        return True

    def _check_vboost_verified(timeout_s: float = 6.5) -> str:
        """
        Cek hasil di VBoost setelah tab target ditutup:
        Return: 'completed' | 'need_proof' | 'partial' | 'stuck'
        """
        settle_deadline = time.time() + timeout_s
        saw_crediting = False
        while time.time() < settle_deadline:
            try:
                if vb_page.locator("input[type='file']").count() > 0:
                    return "need_proof"
                vb_txt_now = (vb_page.evaluate("() => (document.body.innerText || '').slice(0, 2600)") or "").lower()
                cur_in_prog = _get_in_progress_count(vb_page)
                if _has_view_verified_toast(vb_txt_now):
                    log("Notifikasi VBoost terdeteksi: 'Task verified and credited to your balance!' -> lanjut tugas berikutnya.")
                    return "completed"
                if "crediting payout" in vb_txt_now or "начисление" in vb_txt_now:
                    if not saw_crediting:
                        saw_crediting = True
                        log("VBoost sedang 'Crediting payout...' -> menunggu saldo masuk...")
                    settle_deadline = max(settle_deadline, time.time() + 3.0)
                    vb_page.wait_for_timeout(450)
                    continue
                if "in progress" not in vb_txt_now or (in_progress_before > 0 and cur_in_prog < in_progress_before):
                    log("Tugas View selesai dan dikreditkan otomatis oleh VBoost.")
                    return "completed"
            except Exception:
                pass
            claim_btn = find_clickable_by_patterns(vb_page, SELECTORS["watch_claim_btn"], timeout_ms=350, min_x=250.0)
            if claim_btn:
                txt = " ".join((claim_btn.inner_text(timeout=200) or "").split())
                log(f"Klik '{txt or 'Claim'}' setelah selesai menonton...")
                safe_click(claim_btn, timeout_ms=6000)
                page_delay()
                return "completed"
            try:
                vb_page.wait_for_timeout(450)
            except Exception:
                interruptible_sleep(0.45)

        if saw_crediting:
            log("Tugas View masuk tahap 'Crediting payout...' -> dianggap selesai.")
            return "completed"

        cur_end, tot_end, has_file = _read_vboost_timer_progress(vb_page)
        if has_file:
            return "need_proof"
        if tot_end > 0 and 0 < cur_end < tot_end:
            return "partial"
        if vb_page.get_by_text(re.compile(r"open\s*\(\d+\s*s\)|open\s+again|paused\s*[—\-]\s*stay", re.IGNORECASE)).first.is_visible(timeout=200):
            return "stuck"
        return "completed"

    # Langkah 1: Tunggu penuh sesuai durasi tugas (+2 detik buffer), lalu tutup tab target
    wait_first = max(5, duration_seconds) + 2
    _watch_and_close(target_page, wait_first, same_tab)
    outcome = _check_vboost_verified(timeout_s=6.5)

    # Langkah 2 (opsional): Jika timer terhenti sebagian (misal 7/10s), klik 'Open again ↗' sekali lagi untuk sisa detiknya
    if outcome == "partial" and context is not None:
        cur_p, tot_p, _ = _read_vboost_timer_progress(vb_page)
        rem_s = max(3, tot_p - cur_p) + 2
        log(f"Timer baru mencapai {cur_p}/{tot_p}s -> klik 'Open again ↗' untuk sisa {rem_s} detik...")
        reopen_btn = find_clickable_by_patterns(
            vb_page,
            [re.compile(r"open\s+again", re.IGNORECASE), re.compile(r"open\s*\(\d+\s*s\)", re.IGNORECASE)],
            timeout_ms=2500,
            min_x=250.0,
        )
        if reopen_btn:
            tab2 = click_and_capture_new_tab(vb_page, context, reopen_btn, timeout_ms=7000, wait_dom=False)
            if tab2 is not None:
                _watch_and_close(tab2, rem_s, False)
                outcome = _check_vboost_verified(timeout_s=6.5)

    if outcome == "completed":
        return ("watch_completed", None)

    if outcome == "need_proof":
        proof: Optional[Path] = None
        if not same_tab and not target_page.is_closed():
            bring_to_front(target_page)
            proof = capture_proof_screenshot(target_page, active_network, "view")
        return ("liked", proof)

    cur_end, tot_end, _ = _read_vboost_timer_progress(vb_page)
    log(f"Timer View VBoost terhenti di {cur_end}/{tot_end}s -> simpan debug & batalkan tugas...")
    save_debug_snapshot(vb_page, f"{active_network}_watch_timer_stuck")
    return ("unavailable", None)


# ==========================================
# UPLOAD SCREENSHOT & SUBMIT DI VBOOST.IO
# ==========================================
def upload_proof_and_submit(vb_page: Page, proof_path: Optional[Path], active_network: str) -> bool:
    """
    Di halaman detail VBoost atau kartu inline 'In progress (1)' VK:
    1. Upload file PNG ke form '1. Proof screenshot' / 'Choose screenshot' (<input type="file">).
    2. Tunggu tombol 'Submit screenshot' aktif (enabled), lalu klik dengan aman.
    3. Tunggu kartu tugas aktif selesai hilang atau kembali ke daftar tugas jaringan aktif.
    """
    bring_to_front(vb_page)
    click_delay()

    if not proof_path or not proof_path.exists():
        log("File bukti screenshot tidak tersedia untuk diunggah.")
        return False

    in_progress_before = _get_in_progress_count(vb_page)
    active_container = get_active_task_container(vb_page)
    scope = active_container if active_container is not None else vb_page
    uploaded = False

    # Strategi 1: Langsung set <input type="file">
    try:
        file_inputs = scope.locator("input[type='file']")
        if file_inputs.count() == 0 and active_container is not None:
            file_inputs = vb_page.locator("input[type='file']")
        if file_inputs.count() > 0:
            log(f"Mengunggah screenshot bukti ke form VBoost: {proof_path.name}")
            file_inputs.first.set_input_files(str(proof_path))
            uploaded = True
    except Exception as exc:
        log(f"Upload via input[type=file] langsung gagal: {exc}")

    # Strategi 2: Fallback via file chooser ('Choose screenshot' / 'Choose file')
    if not uploaded:
        upload_btn = find_clickable_by_patterns(
            vb_page, SELECTORS["upload_trigger"], timeout_ms=3000, scope=active_container, min_x=250.0
        )
        if not upload_btn and active_container is not None:
            upload_btn = find_clickable_by_patterns(vb_page, SELECTORS["upload_trigger"], timeout_ms=2000, min_x=250.0)
        if upload_btn:
            try:
                with vb_page.expect_file_chooser(timeout=5000) as fc_info:
                    safe_click(upload_btn, timeout_ms=5000)
                fc_info.value.set_files(str(proof_path))
                uploaded = True
            except Exception as exc:
                log(f"Upload via file chooser gagal: {exc}")

    if not uploaded:
        log("Form unggah bukti screenshot tidak ditemukan di halaman vboost.io.")
        save_debug_snapshot(vb_page, "vboost_upload_not_found")
        return False

    # Tunggu sebentar agar file selesai ter-attach dan tombol 'Submit screenshot' menjadi enabled
    human_delay(0.8, 1.4)

    # Jika tombol Submit belum muncul di layar (halaman detail panjang), scroll pelan
    submit_btn = find_clickable_by_patterns(
        vb_page,
        SELECTORS["submit_proof"],
        timeout_ms=6000,
        extra_css=["button[type='submit']"],
        scope=active_container,
        min_x=250.0,
    )
    if not submit_btn:
        try:
            vb_page.mouse.move(650, 500)
            vb_page.mouse.wheel(0, 450)
            interruptible_sleep(0.25)
        except Exception:
            pass
        submit_btn = find_clickable_by_patterns(
            vb_page,
            SELECTORS["submit_proof"],
            timeout_ms=5000,
            extra_css=["button[type='submit']"],
            min_x=250.0,
        )

    if not submit_btn:
        log("Tombol Submit screenshot tidak ditemukan atau tetap disabled di vboost.io.")
        save_debug_snapshot(vb_page, "vboost_submit_not_found")
        return False

    btn_txt = ""
    try:
        btn_txt = " ".join((submit_btn.inner_text(timeout=300) or "").split())
    except Exception:
        pass
    log(f"Klik tombol '{btn_txt or 'Submit'}' untuk mengirim bukti screenshot...")
    if not safe_click(submit_btn, timeout_ms=8000, allow_force=False):
        log("Gagal mengklik tombol Submit screenshot (timeout/disabled).")
        save_debug_snapshot(vb_page, "vboost_submit_click_failed")
        return False

    # Tunggu proses submit selesai (kartu In progress menghilang atau berpindah ke 3. Review)
    clear_deadline = time.time() + 6.0
    while time.time() < clear_deadline:
        if not is_on_task_detail_page(vb_page):
            # Jika berada di halaman detail terpisah tahap '3. Review' (tombol '← Tasks' tampil), kembali ke daftar
            back_btn = find_clickable_by_patterns(vb_page, SELECTORS["back_to_tasks"], timeout_ms=500, min_x=260.0)
            if back_btn:
                log("Klik '← Tasks' setelah submit berhasil untuk kembali ke daftar tugas...")
                safe_click(back_btn, timeout_ms=6000)
                page_delay()
            return True
        poll_sleep()

    next_btn = find_clickable_by_patterns(vb_page, SELECTORS["next_task"], timeout_ms=1200, min_x=250.0)
    if next_btn:
        safe_click(next_btn, timeout_ms=6000)
        page_delay()
    elif is_on_task_detail_page(vb_page):
        # Hanya klik '← Tasks' / sidebar jika masih di halaman detail terpisah
        back_btn = find_clickable_by_patterns(vb_page, SELECTORS["back_to_tasks"], timeout_ms=800, min_x=260.0)
        if back_btn:
            safe_click(back_btn, timeout_ms=6000)
            page_delay()
        else:
            go_back_to_network_list(vb_page, active_network)

    return True


def cancel_vboost_task_and_return(vb_page: Page, active_network: str) -> None:
    """
    Membatalkan tugas aktif di VBoost (baik kartu inline 'In progress (1)' VK maupun halaman detail):
    1. Kembali ke tab vboost.io & cari tombol 'Cancel' di dalam kartu aktif.
    2. Klik tombol 'Cancel' secara aman (otomatis terima JS dialog/modal konfirmasi bila muncul).
    3. Tunggu kartu aktif selesai hilang; jika tetap di halaman detail terpisah baru klik '← Tasks' / sidebar.
    """
    bring_to_front(vb_page)
    click_delay()

    def _accept_dialog(dialog) -> None:
        try:
            dialog.accept()
        except Exception:
            pass

    in_progress_before = _get_in_progress_count(vb_page)
    active_container = get_active_task_container(vb_page)
    cancel_btn = find_clickable_by_patterns(
        vb_page, SELECTORS["skip_or_cancel"], timeout_ms=1800, scope=active_container, min_x=250.0
    )
    if not cancel_btn:
        cancel_btn = find_clickable_by_patterns(vb_page, SELECTORS["skip_or_cancel"], timeout_ms=1500, min_x=250.0)
    if not cancel_btn:
        try:
            vb_page.mouse.move(650, 500)
            vb_page.mouse.wheel(0, 600)
            interruptible_sleep(0.25)
        except Exception:
            pass
        cancel_btn = find_clickable_by_patterns(vb_page, SELECTORS["skip_or_cancel"], timeout_ms=1800, min_x=250.0)

    if cancel_btn:
        txt = ""
        try:
            txt = " ".join((cancel_btn.inner_text(timeout=250) or "").split())
        except Exception:
            pass
        log(f"Klik tombol '{txt or 'Cancel'}' pada tugas yang tidak bisa dikerjakan...")
        vb_page.once("dialog", _accept_dialog)
        safe_click(cancel_btn, timeout_ms=8000)
        page_delay()

        # Jika muncul popup konfirmasi modal di dalam halaman (bukan JS alert), klik konfirmasinya
        confirm = find_clickable_by_patterns(vb_page, SELECTORS["confirm_modal"], timeout_ms=1800, min_x=250.0)
        if confirm:
            try:
                ctxt = " ".join((confirm.inner_text(timeout=250) or "").split())
                if not re.search(r"keep|no\b", ctxt, re.IGNORECASE):
                    log(f"Klik konfirmasi '{ctxt}'...")
                    safe_click(confirm, timeout_ms=6000)
                    page_delay()
            except Exception:
                pass

        # Tunggu kartu 'In progress' selesai hilang atau jumlahnya berkurang dari DOM
        clear_deadline = time.time() + 4.5
        while time.time() < clear_deadline:
            if not is_on_task_detail_page(vb_page):
                return
            if in_progress_before > 0 and _get_in_progress_count(vb_page) < in_progress_before:
                return
            poll_sleep()

    if is_on_task_detail_page(vb_page) and (in_progress_before <= 1 or _get_in_progress_count(vb_page) >= in_progress_before):
        go_back_to_network_list(vb_page, active_network)


def inspect_page(page: Page) -> None:
    log(f"URL aktif: {page.url}")

    file_inputs = page.locator("input[type='file']")
    log(f"Jumlah input[type='file'] di DOM: {file_inputs.count()}")
    for i in range(min(file_inputs.count(), 10)):
        fi = file_inputs.nth(i)
        try:
            print(
                f"  [file {i}] id={fi.get_attribute('id')!r} "
                f"name={fi.get_attribute('name')!r} accept={fi.get_attribute('accept')!r}"
            )
        except Exception:
            pass

    items = page.locator("button, a, [role='button']")
    count = items.count()
    log(f"Menemukan {count} elemen tombol/link:")
    for i in range(min(count, 80)):
        el = items.nth(i)
        try:
            if not el.is_visible():
                continue
            txt = " ".join((el.inner_text(timeout=250) or "").split())
            href = el.get_attribute("href") or ""
            box = el.bounding_box()
            x_pos = int(box["x"]) if box else -1
            if txt or href:
                print(f"  [{i}] x={x_pos} text={txt!r} | href={href!r}")
        except Exception:
            continue


def get_main_browser_port_file(browser_channel: str = "chrome") -> Path:
    """Lokasi file DevToolsActivePort untuk profil browser utama."""
    channel = browser_channel.lower()
    if sys.platform == "win32":
        local_app = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
        mapping = {
            "chrome": local_app / "Google" / "Chrome" / "User Data" / "DevToolsActivePort",
            "brave": local_app / "BraveSoftware" / "Brave-Browser" / "User Data" / "DevToolsActivePort",
            "edge": local_app / "Microsoft" / "Edge" / "User Data" / "DevToolsActivePort",
        }
        return mapping.get(channel, mapping["chrome"])

    if sys.platform == "darwin":
        support = Path.home() / "Library" / "Application Support"
        mapping = {
            "chrome": support / "Google" / "Chrome" / "DevToolsActivePort",
            "brave": support / "BraveSoftware" / "Brave-Browser" / "DevToolsActivePort",
            "edge": support / "Microsoft Edge" / "DevToolsActivePort",
        }
        return mapping.get(channel, mapping["chrome"])

    cfg = Path.home() / ".config"
    mapping = {
        "chrome": cfg / "google-chrome" / "DevToolsActivePort",
        "brave": cfg / "BraveSoftware" / "Brave-Browser" / "DevToolsActivePort",
        "edge": cfg / "microsoft-edge" / "DevToolsActivePort",
    }
    return mapping.get(channel, mapping["chrome"])


def parse_devtools_active_port(content: str) -> list[str]:
    """
    Parse isi file DevToolsActivePort (baris 1: port, baris 2: /devtools/browser/<id>).
    Mengembalikan daftar kandidat endpoint CDP yang dicoba berurutan (ws:// dulu lalu http://).
    """
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    if not lines or not lines[0].isdigit():
        return []
    port = lines[0]
    candidates: list[str] = []
    if len(lines) >= 2 and lines[1].startswith("/"):
        candidates.append(f"ws://127.0.0.1:{port}{lines[1]}")
    candidates.append(f"http://127.0.0.1:{port}")
    return candidates


def resolve_cdp_candidates(cdp_url: str, use_main_chrome: bool, browser_channel: str) -> tuple[list[str], Optional[Path]]:
    """Tentukan daftar endpoint CDP target (baik dari Chrome utama maupun dari --cdp)."""
    if not use_main_chrome and cdp_url.lower() != "auto":
        return ([cdp_url], None)

    port_file = get_main_browser_port_file(browser_channel)
    if not port_file.exists():
        return ([], port_file)

    try:
        raw = port_file.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ([], port_file)

    return (parse_devtools_active_port(raw), port_file)


DEFAULT_NETWORK_PRIORITY = ("youtube", "yandex", "instagram", "vk", "ok")


def build_network_queue(network_mode: str, priority_arg: str = "") -> list[str]:
    """
    Susun urutan antrean jaringan:
    - Jika network_mode != 'all', jalankan jaringan tersebut saja.
    - Jika network_mode == 'all', urutkan sesuai --priority (default: bayaran tertinggi -> terendah:
      youtube -> yandex -> instagram -> vk -> ok), dan tambahkan sisa jaringan secara otomatis.
    """
    if network_mode != "all":
        return [network_mode]

    valid = set(DEFAULT_NETWORK_PRIORITY)
    queue: list[str] = []
    if priority_arg:
        for raw in priority_arg.split(","):
            net = raw.strip().lower()
            if net in valid and net not in queue:
                queue.append(net)
    for net in DEFAULT_NETWORK_PRIORITY:
        if net not in queue:
            queue.append(net)
    return queue


def run_bot(
    cdp_url: str,
    use_main_chrome: bool,
    browser_channel: str,
    network_mode: str,
    action_mode: str,
    speed_mode: str,
    max_tasks: int,
    keep_tabs: bool,
    inspect_mode: bool,
    cooldown_seconds: int,
    delay_min: Optional[float],
    delay_max: Optional[float],
    priority: str = "",
    skip_view: bool = False,
) -> None:
    configure_speed(speed_mode)
    eff_delay_min = delay_min if delay_min is not None else ACTIVE_SPEED["task_min"]
    eff_delay_max = delay_max if delay_max is not None else ACTIVE_SPEED["task_max"]
    if eff_delay_max < eff_delay_min:
        eff_delay_max = eff_delay_min

    cdp_candidates, port_file = resolve_cdp_candidates(cdp_url, use_main_chrome, browser_channel)
    if not cdp_candidates:
        log(f"File DevToolsActivePort untuk {browser_channel.upper()} utama belum ditemukan di: {port_file}")
        log("Aktifkan remote debugging di browser utamamu terlebih dahulu:")
        log("  1. Buka tab baru -> ketik: chrome://inspect/#remote-debugging")
        log("  2. Centang 'Allow remote debugging for this browser instance'")
        log("  3. Jalankan ulang bot ini (jika muncul popup izin di browser, klik Allow).")
        sys.exit(1)

    completed = 0
    skipped = 0
    consecutive_errors = 0
    consecutive_unavailable = 0
    skipped_signatures: set[str] = set()
    watch_disabled_networks: set[str] = set()
    consecutive_watch_fails: dict[str, int] = {}
    network_queue = build_network_queue(network_mode, priority)
    queue_idx = 0
    active_network = network_queue[queue_idx]

    with sync_playwright() as p:
        mode_desc = f"{browser_channel} utama (DevToolsActivePort)" if (use_main_chrome or cdp_url.lower() == "auto") else cdp_candidates[0]
        log(
            f"Menghubungkan ke {mode_desc} "
            f"(mode: {network_mode}, urutan: {' -> '.join(network_queue)}, aksi: {action_mode}, "
            f"skip-view: {skip_view}, speed: {ACTIVE_SPEED_NAME}, "
            f"jeda: {eff_delay_min:.2f}-{eff_delay_max:.2f} dtk) ..."
        )
        browser: Optional[Browser] = None
        last_exc: Optional[Exception] = None
        for endpoint in cdp_candidates:
            try:
                log(f"Mencoba koneksi CDP: {endpoint}")
                browser = p.chromium.connect_over_cdp(endpoint, timeout=45000)
                break
            except Exception as exc:
                last_exc = exc
                continue

        if browser is None:
            log(f"Gagal terhubung ke browser DevTools: {last_exc}")
            if use_main_chrome or cdp_url.lower() == "auto":
                log("Pastikan jendela browser utamamu sedang terbuka, toggle chrome://inspect/#remote-debugging aktif, dan klik 'Allow' jika muncul konfirmasi di browser.")
            else:
                log("Pastikan Chrome sudah dijalankan lewat start_chrome.bat dengan --remote-debugging-port=9223.")
            sys.exit(1)

        if not browser.contexts:
            log("Tidak ada context browser aktif di Chrome.")
            sys.exit(1)

        context = browser.contexts[0]
        vb_page = get_or_open_vboost_page(context)
        ensure_logged_in(vb_page)

        if inspect_mode:
            inspect_page(vb_page)
            return

        # Pilih jaringan pertama yang tersedia di sidebar kiri VBoost
        while queue_idx < len(network_queue):
            active_network = network_queue[queue_idx]
            if click_sidebar_network(vb_page, active_network):
                break
            queue_idx += 1
        if queue_idx >= len(network_queue):
            log("Tidak ada menu jaringan yang bisa dibuka di sidebar VBoost.")
            return

        def _advance_to_next_network() -> bool:
            nonlocal queue_idx, active_network
            while queue_idx + 1 < len(network_queue):
                queue_idx += 1
                active_network = network_queue[queue_idx]
                log(f"Beralih ke jaringan berikutnya di sidebar: {active_network} ...")
                if click_sidebar_network(vb_page, active_network) and not has_no_tasks(vb_page):
                    return True
            return False

        def _all_browser_pages() -> list[Page]:
            out: list[Page] = []
            try:
                for ctx in browser.contexts:
                    for pg in ctx.pages:
                        if pg not in out:
                            out.append(pg)
            except Exception:
                out = list(context.pages)
            return out

        bot_opened_pages: set[Page] = set()

        while True:
            if max_tasks > 0 and completed >= max_tasks:
                log(f"Target selesai tercapai: {completed} tugas.")
                break

            if has_no_tasks(vb_page):
                if _advance_to_next_network():
                    continue
                log("Tidak ada tugas tersisa di vboost.io. Automation selesai.")
                break

            if is_cooldown_active(vb_page):
                if _advance_to_next_network():
                    continue
                log(f"Cooldown terdeteksi. Menunggu {cooldown_seconds} detik...")
                interruptible_sleep(cooldown_seconds)
                click_sidebar_network(vb_page, active_network)
                continue

            log(
                f"--- Tugas #{completed + skipped + 1} "
                f"(Selesai: {completed}, Lewati: {skipped}, Jaringan: {active_network}, Speed: {ACTIVE_SPEED_NAME}) ---"
            )

            target_page: Optional[Page] = None
            task_sig = ""
            pages_before_task = set(_all_browser_pages())
            eff_skip_view = skip_view or (active_network in watch_disabled_networks)
            try:
                result, target_page, platform, action, task_sig = pick_and_start_task_from_list(
                    vb_page,
                    context,
                    active_network,
                    action_mode,
                    skipped_signatures,
                    skip_view=eff_skip_view,
                )

                if result == "skipped":
                    skipped += 1
                    consecutive_errors = 0
                    if (action.startswith("view") or action == "read") and action_mode != "view":
                        consecutive_watch_fails[active_network] = consecutive_watch_fails.get(active_network, 0) + 1
                        if consecutive_watch_fails[active_network] >= 3:
                            watch_disabled_networks.add(active_network)
                            log(
                                f"Timer View/Watch di {active_network} gagal 3x beruntun -> lewati sisa tugas View di {active_network} "
                                "agar langsung lanjut ke tugas Follow/Like / jaringan berikutnya."
                            )
                    skip_delay()
                    continue

                if result == "none_left":
                    if _advance_to_next_network():
                        continue
                    log("Tidak ada lagi tugas Add friend/Follow/Like yang cocok di daftar. Selesai.")
                    break

                if result != "ok" or not target_page:
                    consecutive_errors += 1
                    log(f"Gagal membuka target tugas (error beruntun: {consecutive_errors}).")
                    if is_on_task_detail_page(vb_page):
                        cancel_vboost_task_and_return(vb_page, active_network)
                    if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                        log("Batas error beruntun tercapai. Berhenti.")
                        break
                    click_sidebar_network(vb_page, active_network)
                    page_delay()
                    continue

                same_tab = target_page == vb_page
                log(f"Target terbuka ({platform}/{action}): {target_page.url}")

                if action.startswith("view"):
                    watch_dur = int(action.split(":", 1)[1]) if ":" in action and action.split(":", 1)[1].isdigit() else 15
                    status, proof_path = watch_view_task(
                        vb_page,
                        target_page,
                        watch_dur,
                        active_network,
                        browser=browser,
                        context=context,
                        keep_tabs=keep_tabs,
                    )
                elif platform == "yandex":
                    status, proof_path = complete_yandex_generic(target_page, action, vb_page=vb_page)
                    if status == "login_required":
                        log("Silakan login ke Yandex / Kinopoisk / Dzen di Chrome, lalu tekan Enter di terminal...")
                        input()
                        status, proof_path = complete_yandex_generic(target_page, action, vb_page=vb_page)
                    elif status == "captcha_required":
                        log("Yandex menampilkan SmartCaptcha ('not a robot'). Selesaikan manual di Chrome, lalu tekan Enter...")
                        input()
                        status, proof_path = complete_yandex_generic(target_page, action, vb_page=vb_page)
                elif platform == "youtube":
                    if action == "like":
                        status, proof_path = like_youtube_video(target_page)
                        if status == "login_required":
                            log("Silakan login ke YouTube di Chrome, lalu tekan Enter di terminal...")
                            input()
                            status, proof_path = like_youtube_video(target_page)
                    else:
                        status, proof_path = subscribe_youtube_channel(target_page)
                        if status == "login_required":
                            log("Silakan login ke YouTube di Chrome, lalu tekan Enter di terminal...")
                            input()
                            status, proof_path = subscribe_youtube_channel(target_page)
                elif platform == "vk":
                    if action == "like":
                        status, proof_path = like_vk_post(target_page)
                        if status == "login_required":
                            log("Silakan login ke VK (vk.ru / vk.com) di Chrome, lalu tekan Enter di terminal...")
                            input()
                            status, proof_path = like_vk_post(target_page)
                        elif status == "captcha_required":
                            log("VK menampilkan verifikasi manusia ('not a robot'). Selesaikan manual di Chrome, lalu tekan Enter...")
                            input()
                            status, proof_path = like_vk_post(target_page)
                    else:
                        status, proof_path = follow_vk_account(target_page)
                        if status == "login_required":
                            log("Silakan login ke VK (vk.ru / vk.com) di Chrome, lalu tekan Enter di terminal...")
                            input()
                            status, proof_path = follow_vk_account(target_page)
                        elif status == "captcha_required":
                            log("VK menampilkan verifikasi manusia ('not a robot'). Selesaikan manual di Chrome, lalu tekan Enter...")
                            input()
                            status, proof_path = follow_vk_account(target_page)
                elif platform == "ok":
                    if action == "like":
                        status, proof_path = like_ok_post(target_page)
                        if status == "login_required":
                            log("Silakan login ke OK.ru di Chrome, lalu tekan Enter di terminal...")
                            input()
                            status, proof_path = like_ok_post(target_page)
                    else:
                        status, proof_path = follow_ok_account(target_page)
                        if status == "login_required":
                            log("Silakan login ke OK.ru di Chrome, lalu tekan Enter di terminal...")
                            input()
                            status, proof_path = follow_ok_account(target_page)
                else:
                    if action == "like":
                        status, proof_path = like_instagram_post(target_page)
                        if status == "login_required":
                            log("Silakan login ke Instagram di Chrome, lalu tekan Enter di terminal...")
                            input()
                            status, proof_path = like_instagram_post(target_page)
                    else:
                        status, proof_path = follow_instagram_account(target_page)
                        if status == "login_required":
                            log("Silakan login ke Instagram di Chrome, lalu tekan Enter di terminal...")
                            input()
                            status, proof_path = follow_instagram_account(target_page)

                if not same_tab and not keep_tabs:
                    force_close_page(target_page, browser=browser)
                elif same_tab and not action.startswith("view"):
                    vb_page.go_back(wait_until="domcontentloaded")

                if status == "watch_completed":
                    completed += 1
                    consecutive_errors = 0
                    consecutive_unavailable = 0
                    consecutive_watch_fails[active_network] = 0
                    _add_sigs(skipped_signatures, task_sig, urls_only=True)
                    log(f"Tugas View {platform} ({action}) selesai! Total selesai: {completed}")
                    human_delay(eff_delay_min, eff_delay_max, raw=True)
                    continue

                if status == "action_blocked":
                    cancel_vboost_task_and_return(vb_page, active_network)
                    if network_mode == "all" and _advance_to_next_network():
                        consecutive_errors = 0
                        continue
                    log(f"Akun {platform} terkena limit ('Try Again Later'). Hentikan bot agar akun aman.")
                    break

                if status == "network_error":
                    consecutive_errors += 1
                    skipped += 1
                    _add_sigs(skipped_signatures, task_sig)
                    cancel_vboost_task_and_return(vb_page, active_network)
                    if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                        log("Koneksi ke target terus gagal. Berhenti.")
                        break
                    interruptible_sleep(3.0)
                    continue

                if status in ("followed", "already_following", "liked", "already_liked"):
                    ok = upload_proof_and_submit(vb_page, proof_path, active_network)
                    if ok:
                        completed += 1
                        consecutive_errors = 0
                        consecutive_unavailable = 0
                        if action == "read":
                            consecutive_watch_fails[active_network] = 0
                        _add_sigs(skipped_signatures, task_sig, urls_only=True)
                        log(f"Tugas {platform} ({action}) + screenshot terkirim! Total selesai: {completed}")
                    else:
                        consecutive_errors += 1
                        skipped += 1
                        _add_sigs(skipped_signatures, task_sig)
                        cancel_vboost_task_and_return(vb_page, active_network)
                elif status == "unavailable":
                    skipped += 1
                    consecutive_errors = 0
                    consecutive_unavailable += 1
                    _add_sigs(skipped_signatures, task_sig)
                    if (action.startswith("view") or action == "read") and action_mode != "view":
                        consecutive_watch_fails[active_network] = consecutive_watch_fails.get(active_network, 0) + 1
                        if consecutive_watch_fails[active_network] >= 3:
                            watch_disabled_networks.add(active_network)
                            log(
                                f"Timer View/Watch di {active_network} gagal 3x beruntun -> lewati sisa tugas View di {active_network} "
                                "agar langsung lanjut ke tugas Follow/Like / jaringan berikutnya."
                            )
                    log(f"Halaman/akun {platform} tidak ada / tombol tidak ditemukan -> tekan Cancel dan kerjakan tugas lain...")
                    cancel_vboost_task_and_return(vb_page, active_network)
                    if consecutive_unavailable >= 12:
                        log("Terlalu banyak tugas tidak tersedia beruntun (12x) -> beralih jaringan / berhenti agar tidak loop.")
                        if network_mode == "all" and _advance_to_next_network():
                            consecutive_unavailable = 0
                            continue
                        break
                    skip_delay()
                    continue
                else:
                    consecutive_errors += 1
                    skipped += 1
                    _add_sigs(skipped_signatures, task_sig)
                    cancel_vboost_task_and_return(vb_page, active_network)

                if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    log("Batas error beruntun tercapai. Berhenti.")
                    break

                human_delay(eff_delay_min, eff_delay_max, raw=True)

            except KeyboardInterrupt:
                log("Dihentikan paksa oleh user (Ctrl+C).")
                break
            except Exception as exc:
                consecutive_errors += 1
                log(f"Error tak terduga: {exc}")
                try:
                    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
                    (DEBUG_DIR / "last_error.txt").write_text(
                        f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {exc}\n\n{traceback.format_exc()}",
                        encoding="utf-8",
                    )
                except Exception:
                    pass
                if target_page is not None and target_page != vb_page:
                    try:
                        if not target_page.is_closed():
                            save_debug_snapshot(target_page, "unexpected_error_target")
                    except Exception:
                        pass
                save_debug_snapshot(vb_page, "unexpected_error")
                _add_sigs(skipped_signatures, task_sig)
                # Pastikan tugas yang tersangkut di 'In progress' dibatalkan agar tidak berulang terus!
                try:
                    if is_on_task_detail_page(vb_page):
                        cancel_vboost_task_and_return(vb_page, active_network)
                except Exception:
                    pass
                if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    log("Terlalu banyak error beruntun. Berhenti.")
                    break
                try:
                    click_sidebar_network(vb_page, active_network)
                except Exception:
                    pass
                page_delay()
            finally:
                # Tutup SEMUA tab baru yang dibuka bot selama iterasi ini (termasuk Watch Instagram/YouTube)
                # dan sapu ulang bot_opened_pages jika ada tab yang baru muncul terlambat, tanpa menyentuh tab pribadi user.
                if not keep_tabs:
                    if target_page is not None and target_page != vb_page:
                        bot_opened_pages.add(target_page)
                    for extra_pg in _all_browser_pages():
                        if extra_pg not in pages_before_task and extra_pg != vb_page:
                            bot_opened_pages.add(extra_pg)
                    for pg in list(bot_opened_pages):
                        force_close_page(pg, browser=browser)
                        try:
                            if pg.is_closed():
                                bot_opened_pages.discard(pg)
                        except Exception:
                            bot_opened_pages.discard(pg)

        log(f"Ringkasan akhir -> Selesai: {completed} | Dilewati/Gagal: {skipped}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automation tugas Yandex, VK, Instagram, YouTube, dan OK.ru di vboost.io"
    )
    parser.add_argument("--cdp", default=CDP_URL, help="Endpoint Chrome DevTools (default: http://127.0.0.1:9223, atau 'auto')")
    parser.add_argument(
        "--use-main-chrome",
        action="store_true",
        help="Hubungkan langsung ke browser utama yang sedang terbuka (lewat chrome://inspect/#remote-debugging)",
    )
    parser.add_argument(
        "--browser",
        choices=("chrome", "brave", "edge"),
        default="chrome",
        help="Browser utama target saat memakai --use-main-chrome (default: chrome)",
    )
    parser.add_argument(
        "--network",
        choices=("all", "youtube", "yandex", "instagram", "vk", "ok"),
        default="all",
        help="Pilih jaringan: all (default prioritas bayaran tertinggi: YouTube -> Yandex -> Instagram -> VK -> OK.ru) atau salah satu",
    )
    parser.add_argument(
        "--priority",
        default=",".join(DEFAULT_NETWORK_PRIORITY),
        help="Urutan prioritas untuk --network all, dipisah koma (default: youtube,yandex,instagram,vk,ok)",
    )
    parser.add_argument(
        "--action",
        choices=("all", "follow", "like", "view"),
        default="all",
        help="Filter aksi: all (semua aksi didukung), follow (Follow/Subscribe/Add friend/Kinopoisk), like, atau view (Watch/Dzen read)",
    )
    parser.add_argument(
        "--skip-view",
        action="store_true",
        help="Lewati tugas bertimer (Watch/View & Dzen read), fokus ke tugas cepat & bayaran besar (Subscribe/Follow/Add friend/Like/Kinopoisk)",
    )
    parser.add_argument(
        "--speed",
        choices=("fast", "turbo"),
        default="fast",
        help="Mode kecepatan: fast (cepat & stabil, default) atau turbo (kecepatan maksimal)",
    )
    parser.add_argument("--max-tasks", type=int, default=0, help="Batas jumlah tugas (0 = sampai habis)")
    parser.add_argument("--keep-tabs", action="store_true", help="Jangan tutup tab target setelah selesai")
    parser.add_argument(
        "--cooldown-wait",
        type=int,
        default=COOLDOWN_POLL_SECONDS,
        help="Detik jeda cek ulang saat cooldown (default: 45)",
    )
    parser.add_argument("--delay-min", type=float, default=None, help="Override jeda minimum antar tugas (detik)")
    parser.add_argument("--delay-max", type=float, default=None, help="Override jeda maksimum antar tugas (detik)")
    parser.add_argument("--inspect", action="store_true", help="Cetak tombol, link, dan input[type=file] di halaman vboost.io")
    args = parser.parse_args()

    run_bot(
        cdp_url=args.cdp,
        use_main_chrome=args.use_main_chrome,
        browser_channel=args.browser,
        network_mode=args.network,
        action_mode=args.action,
        speed_mode=args.speed,
        max_tasks=args.max_tasks,
        keep_tabs=args.keep_tabs,
        inspect_mode=args.inspect,
        cooldown_seconds=args.cooldown_wait,
        delay_min=args.delay_min,
        delay_max=args.delay_max,
        priority=args.priority,
        skip_view=args.skip_view,
    )


if __name__ == "__main__":
    main()
