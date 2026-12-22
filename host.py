"""
Rᴅx Hᴏsᴛɪɴɢ Bᴏᴛ v4 + Premium Web Admin Panel — single file, zero extra deps.

What's inside
-------------
• v4 AI AUTO-FIX: har file ke saath "AutoFix" button (Run / Stop / Delete wali row me).
  Tap karo -> error log + code AI ko bheja jata hai -> fixed code wapas -> syntax verify
  -> backup (.autofix.bak) -> deps install -> auto run. AI key optional (env me do to
  OpenAI/Groq/OpenRouter use hoga, warna built-in free AI engine).
• v4 MY FILES RULE: upload ke baad file My Files me tabhi dikhti hai jab admin APPROVE
  kar de. Pending / rejected files My Files me nahi aate — approve hone ke baad turant
  list me + Run / Stop / Restart / Logs / AutoFix / Delete buttons.
• v4 PREMIUM LOOK: stylish bot screens (premium emoji + clean typography) aur naya
  fully redesigned web panel (Sora / JetBrains Mono fonts, glass cards, search,
  filters, toasts, log viewer with AutoFix).
• Upload ANY file type (py, js, ts, php, sh, perl, ruby, go, java, c/c++, html, shebang scripts)
• Upload a ZIP / TAR project — auto extract, entry file detect, requirements.txt / package.json
  / composer.json auto install, then run
• Per-file controls: Run / Stop / Restart / Logs / Install Pkg / Delete (bot + web panel)
• Crash monitor: process exit hone par status + exit code update, log tail bhi
• v3 AUTO-DEPENDENCY ENGINE: file ke `import` statements khud scan hote hain, missing
  packages khud install (bulk, ek hi pip call, binary wheels = fast). Crash pe traceback
  se missing/galat package detect karke khud fix + retry hota hai.
  Alias fix built-in: telegram → python-telegram-bot, telebot → pyTelegramBotAPI,
  PIL → Pillow, cv2 → opencv-python-headless, yaml → PyYAML, bs4 → beautifulsoup4 …
• v3 DAILY ACTIVE USERS: aaj ke active users, 7-din active, aaj ke naye users
  (/status aur web panel dono me)
• Free tier: 1 file, 2 hour auto-stop. Premium: unlimited, never expires
• Premium system: plans, QR payment + screenshot approval, redeem keys, manual grant
• Admin controller: admins, premium, keys, ban/unban, maintenance, broadcast,
  auto-approve (bypass review), status, QR / how-to-use content
• Web admin panel (built-in, stdlib only): login, live stats, run/stop/restart, logs,
  package install, maintenance toggle  ->  open http://SERVER_IP:PORT, password via /panel

Env vars (all optional)
-----------------------
BOT_TOKEN            bot token (file me default bhi hai)
BOT_DB_PATH          sqlite path           (default: ./bot_data.db)
HOSTED_FILES_DIR     uploads/venv/logs dir  (default: ./hosted_files)
PORT / PANEL_PORT    web panel port        (default: 8080)
PANEL_URL            public panel URL for /panel message (e.g. https://panel.domain.com)
PANEL_HOST           server IP/host shown in /panel   (e.g. 1.2.3.4)
MAX_UPLOAD_BYTES     default 20 MB (Telegram cloud bot download limit)
AUTOFIX_BUDGET       AutoFix total time budget in seconds (default 50)
AUTOFIX_API_KEY      optional — apni AI key (OpenAI-compatible). Env me na do to
                     bot me /aikey <key> [base_url] [model] se bhi set kar sakte ho.
OPENAI_API_KEY / GROQ_API_KEY / OPENROUTER_API_KEY   optional AI providers

Run
---
pip install -U "python-telegram-bot[job-queue]"
python HOSTING-RDX.py
"""

import os
import sys
import time
import json
import hmac
import html as html_lib
import secrets
import signal
import zipfile
import tarfile
import urllib.parse
import urllib.request
import urllib.error
import random
import string
import shutil
import logging
import sqlite3
import subprocess
import threading
import http.server
import socketserver
import asyncio
import atexit
import types
import re
import ast
import difflib
from contextlib import contextmanager

from telegram import (
    Update,
    MessageEntity,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
)
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

# ==========================================================================
# CONFIG
# ==========================================================================

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8506734003:AAGLTmNX9kUUjNIbRkM_7XMd_bWZNcCrslo")
OWNER_ID = 8485798078
BACKUP_CHANNEL_ID = -1004392151338
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("BOT_DB_PATH", os.path.join(_BASE_DIR, "bot_data.db"))

HOSTED_FILES_DIR = os.environ.get("HOSTED_FILES_DIR", os.path.join(_BASE_DIR, "hosted_files"))
os.makedirs(HOSTED_FILES_DIR, exist_ok=True)

# ✅ FIX: koi extension whitelist nahi — har type upload + run hota hai.
ARCHIVE_EXTENSIONS = {".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz"}
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))  # Bot API download limit
MAX_ARCHIVE_MEMBERS = 4000
LOG_MAX_BYTES = 5 * 1024 * 1024
START_TIMEOUT = float(os.environ.get("START_TIMEOUT", "25"))     # process ko zinda hone ka time
DEP_INSTALL_TIMEOUT = int(os.environ.get("DEP_INSTALL_TIMEOUT", "600"))

START_TIME = int(time.time())
BOT_STARTED_STATS = {"started_at": START_TIME}

PLANS = [
    {"days": 7, "price": 70},
    {"days": 15, "price": 140},
    {"days": 30, "price": 200},
]

FREE_FILE_LIFETIME_HOURS = 2
BACKUP_INTERVAL_SECONDS = 60 * 60

PREMIUM_EMOJI = {
    "💬": "4956475826762679249", "🛒": "6213033298789146084", "💯": "6239953299101981710",
    "👑": "6240081804523479887", "📞": "5859518547859869809", "🪙": "6091231303334633875",
    "👇": "6091629506932514492", "💎": "4956719506027185156", "🧾": "5404739128199766189",
    "📢": "6068631133883471225", "📅": "5967412305338568701", "⚠️": "6240044262214343045",
    "📤": "6055426832457535531", "✅": "6053056504431387487", "👤": "4904848288345228262",
    "💰": "4958926882994127612", "🪪": "5863838791038407008", "🔒": "6237691212841622356",
    "⚡": "5429405838345265327", "📩": "5253742260054409879", "💳": "5927169041595634481",
    "⏳": "6222198028854367391", "📦": "5924720918826848520", "🔄": "5373310679241466020",
    "⚙️": "5341715473882955310", "⭐": "6242413641052722528", "🔥": "6307636391639519250",
    "❤️": "5406926593698312391", "❌": "4958526153955476488", "📊": "4958506272551863292",
    "👥": "5301276827782755360", "🆔": "5888781182249738113", "🎉": "6242389503336518600",
    "🛡️": "6170491132326188067", "🔍": "5258274739041883702", "📌": "5287533898803211359",
    "🎫": "5418010521309815154", "👋": "6276133811545706331", "🔔": "6264510702329797113",
    "📱": "6066436332580774122", "🟢": "6120953301656670791", "🔴": "6122945749870187150",
    "🔗": "6113813004426416777", "🔙": "5471937446368975982", "💸": "5253804796589402657",
    "🔐": "5472308992514464048", "📧": "6046310987710078440", "🏠": "5465226866321268133",
    "📋": "6034969813032374911", "🔓": "5890882606668452641", "➕": "6257944590687410044",
    "🗑️": "6129486856212979482", "🔑": "6089037760457354764", "🚫": "6062226517306382572",
    "🔧": "5341715473882955310", "✨": "4958489311726011319", "📁": "5800835941543186089",
    "📄": "5404739128199766189", "📖": "5222444124698853913", "📲": "6066436332580774122",
}

# ==========================================================================
# DB
# ==========================================================================

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
    joined_at INTEGER, is_banned INTEGER DEFAULT 0,
    premium_until INTEGER DEFAULT 0, free_file_used INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS admins (
    user_id INTEGER PRIMARY KEY, added_by INTEGER, added_at INTEGER
);
CREATE TABLE IF NOT EXISTS premium_keys (
    key_code TEXT PRIMARY KEY, days INTEGER, devices INTEGER,
    created_by INTEGER, created_at INTEGER, used_by INTEGER,
    used_at INTEGER, blocked INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
    plan_days INTEGER, amount INTEGER, screenshot_file_id TEXT,
    status TEXT DEFAULT 'pending', created_at INTEGER
);
CREATE TABLE IF NOT EXISTS files (
    file_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
    file_name TEXT, telegram_file_id TEXT, status TEXT DEFAULT 'pending_review',
    uploaded_at INTEGER, expires_at INTEGER, container_name TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS auto_approve (
    user_id INTEGER PRIMARY KEY, added_by INTEGER, added_at INTEGER
);
"""

DEFAULT_SETTINGS = {
    "maintenance_mode": "0", "qr_file_id": "",
    "how_to_use_text": "How-to-use content has not been set yet.",
    "how_to_use_file_id": "",
}

@contextmanager
def get_conn():
    # ✅ FIX: WAL + busy timeout — multi-thread me "database is locked" nahi aayega
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def _migrate(conn):
    """✅ FIX: purani DB bhi chal jaye — naye columns add karo agar missing hain."""
    have = {r["name"] for r in conn.execute("PRAGMA table_info(files)")}
    for col, ddl in (
        ("work_dir", "TEXT"),
        ("entry_file", "TEXT"),
        ("exit_code", "INTEGER"),
        ("last_error", "TEXT"),
        ("size_bytes", "INTEGER DEFAULT 0"),
    ):
        if col not in have:
            conn.execute(f"ALTER TABLE files ADD COLUMN {col} {ddl}")

def _migrate_v3(conn):
    """v3: daily-active tracking + users.last_seen."""
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS active_days (
        day TEXT NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY (day, user_id)
    );
    CREATE INDEX IF NOT EXISTS idx_active_day ON active_days(day);
    """)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    if "last_seen" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN last_seen INTEGER DEFAULT 0")

def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
        _migrate_v3(conn)
        conn.execute("INSERT OR IGNORE INTO admins (user_id, added_by, added_at) VALUES (?, ?, ?)",
                     (OWNER_ID, OWNER_ID, int(time.time())))
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

# ---- users ----
def upsert_user(user_id, username, first_name):
    now = int(time.time())
    day = time.strftime("%Y-%m-%d")
    with get_conn() as conn:
        row = conn.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,)).fetchone()
        # ✅ DAILY ACTIVE: har message pe aaj ka din record (distinct user/day)
        conn.execute("INSERT OR IGNORE INTO active_days (day, user_id) VALUES (?, ?)", (day, user_id))
        if row is None:
            conn.execute("INSERT INTO users (user_id, username, first_name, joined_at, last_seen) VALUES (?, ?, ?, ?, ?)",
                         (user_id, username, first_name, now, now))
            return True
        conn.execute("UPDATE users SET username = ?, first_name = ?, last_seen = ? WHERE user_id = ?",
                     (username, first_name, now, user_id))
        return False

def get_user(user_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()

def is_premium(user_id):
    u = get_user(user_id)
    return bool(u and u["premium_until"] > int(time.time()))

def grant_premium_days(user_id, days):
    """Grant premium AND remove expiry from all this user's existing files,
    so their files never get auto-stopped by the free-tier expiry job."""
    now = int(time.time())
    with get_conn() as conn:
        row = conn.execute("SELECT premium_until FROM users WHERE user_id = ?", (user_id,)).fetchone()
        base = max(now, row["premium_until"] if row else 0)
        new_until = base + days * 86400
        conn.execute("UPDATE users SET premium_until = ? WHERE user_id = ?", (new_until, user_id))
        # ✅ FIX: premium milte hi saari files ka expiry hata do
        conn.execute("UPDATE files SET expires_at = 0 WHERE user_id = ?", (user_id,))
        return new_until

def set_banned(user_id, banned):
    with get_conn() as conn:
        conn.execute("UPDATE users SET is_banned = ? WHERE user_id = ?", (1 if banned else 0, user_id))

def is_banned(user_id):
    u = get_user(user_id)
    return bool(u and u["is_banned"])

def all_user_ids():
    with get_conn() as conn:
        return [r["user_id"] for r in conn.execute("SELECT user_id FROM users")]

def count_users():
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]

def count_premium_users():
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM users WHERE premium_until > ?",
                            (int(time.time()),)).fetchone()["c"]

# ---- daily active users (DAU) ----
def count_dau(day=None):
    day = day or time.strftime("%Y-%m-%d")
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM active_days WHERE day = ?", (day,)).fetchone()["c"]

def count_active_since(days=7):
    since = time.strftime("%Y-%m-%d", time.localtime(time.time() - max(1, days) * 86400))
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(DISTINCT user_id) c FROM active_days WHERE day > ?",
                            (since,)).fetchone()["c"]

def dau_series(days=7):
    out = []
    for i in range(days - 1, -1, -1):
        day = time.strftime("%Y-%m-%d", time.localtime(time.time() - i * 86400))
        out.append({"day": day, "users": count_dau(day)})
    return out

def count_new_today():
    since = int(time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d")))
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM users WHERE joined_at >= ?", (since,)).fetchone()["c"]

# ---- admins ----
def is_admin(user_id):
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)).fetchone() is not None

def add_admin(user_id, added_by):
    with get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO admins (user_id, added_by, added_at) VALUES (?, ?, ?)",
                     (user_id, added_by, int(time.time())))

def remove_admin(user_id):
    if user_id == OWNER_ID:
        return False
    with get_conn() as conn:
        conn.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
    return True

def list_admins():
    with get_conn() as conn:
        return conn.execute("SELECT * FROM admins").fetchall()

# ---- keys ----
def _gen_key_code():
    return "".join(random.choices(string.digits, k=12))

def generate_key(days, devices, created_by):
    code = _gen_key_code()
    with get_conn() as conn:
        while conn.execute("SELECT 1 FROM premium_keys WHERE key_code = ?", (code,)).fetchone():
            code = _gen_key_code()
        conn.execute("INSERT INTO premium_keys (key_code, days, devices, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                     (code, days, devices, created_by, int(time.time())))
    return code

def get_key(code):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM premium_keys WHERE key_code = ?", (code,)).fetchone()

def redeem_key(code, user_id):
    key = get_key(code)
    if key is None:
        return False, "invalid"
    if key["blocked"]:
        return False, "blocked"
    if key["used_by"] is not None:
        return False, "used"
    with get_conn() as conn:
        conn.execute("UPDATE premium_keys SET used_by = ?, used_at = ? WHERE key_code = ?",
                     (user_id, int(time.time()), code))
    grant_premium_days(user_id, key["days"])
    return True, "ok"

def block_key(code):
    key = get_key(code)
    if key is None:
        return None
    with get_conn() as conn:
        conn.execute("UPDATE premium_keys SET blocked = 1 WHERE key_code = ?", (code,))
    return key

# ---- payments ----
def create_payment(user_id, plan_days, amount, screenshot_file_id):
    with get_conn() as conn:
        cur = conn.execute("INSERT INTO payments (user_id, plan_days, amount, screenshot_file_id, created_at) VALUES (?, ?, ?, ?, ?)",
                           (user_id, plan_days, amount, screenshot_file_id, int(time.time())))
        return cur.lastrowid

def get_payment(payment_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM payments WHERE payment_id = ?", (payment_id,)).fetchone()

def set_payment_status(payment_id, status):
    with get_conn() as conn:
        conn.execute("UPDATE payments SET status = ? WHERE payment_id = ?", (status, payment_id))

# ---- files ----
def add_file(user_id, file_name, telegram_file_id, expires_at=0):
    with get_conn() as conn:
        cur = conn.execute("INSERT INTO files (user_id, file_name, telegram_file_id, uploaded_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                           (user_id, file_name, telegram_file_id, int(time.time()), expires_at))
        return cur.lastrowid

def get_file(file_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM files WHERE file_id = ?", (file_id,)).fetchone()

def list_user_files(user_id):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM files WHERE user_id = ? ORDER BY uploaded_at DESC", (user_id,)).fetchall()

# ✅ v4: MY FILES RULE — user ko sirf APPROVED files dikhti hain.
# pending_review / rejected files admin approve karne tak My Files me nahi aati.
VISIBLE_FILE_STATUSES = ("approved", "running", "stopped", "error")

def list_visible_user_files(user_id):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM files WHERE user_id = ? AND status IN ('approved','running','stopped','error') "
            "ORDER BY uploaded_at DESC", (user_id,)).fetchall()

def set_file_status(file_id, status):
    with get_conn() as conn:
        conn.execute("UPDATE files SET status = ? WHERE file_id = ?", (status, file_id))

def set_file_entry(file_id, entry_path):
    with get_conn() as conn:
        conn.execute("UPDATE files SET entry_file = ?, work_dir = ? WHERE file_id = ?",
                     (entry_path, os.path.dirname(entry_path), file_id))

def mark_file_exit(file_id, exit_code):
    with get_conn() as conn:
        conn.execute("UPDATE files SET exit_code = ? WHERE file_id = ?", (exit_code, file_id))

def list_all_files(limit=200):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM files ORDER BY uploaded_at DESC LIMIT ?", (limit,)).fetchall()

def recent_payments(limit=50):
    with get_conn() as conn:
        return conn.execute("SELECT * FROM payments ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()

def stats_snapshot():
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) total, SUM(CASE WHEN status='running' THEN 1 ELSE 0 END) running FROM files").fetchone()
        pay = conn.execute("SELECT COUNT(*) c FROM payments WHERE status='pending'").fetchone()
        keys = conn.execute("SELECT COUNT(*) c FROM premium_keys WHERE used_by IS NULL AND blocked=0").fetchone()
    return {
        "users": count_users(),
        "premium": count_premium_users(),
        "dau": count_dau(),
        "dau7": count_active_since(7),
        "new_today": count_new_today(),
        "dau_series": dau_series(7),
        "files_total": row["total"] or 0,
        "files_running": max(row["running"] or 0,
                             sum(1 for fid in list(RUNNING_PROCESSES.keys()) if is_running(fid))),
        "pending_payments": pay["c"],
        "unused_keys": keys["c"],
        "maintenance": is_maintenance(),
        "uptime": int(time.time() - START_TIME),
    }

def delete_file(file_id):
    with get_conn() as conn:
        conn.execute("DELETE FROM files WHERE file_id = ?", (file_id,))

def count_user_hosted_files(user_id):
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM files WHERE user_id = ? AND status != 'rejected'",
                            (user_id,)).fetchone()["c"]

def count_all_files():
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM files").fetchone()["c"]

def get_expired_running_files():
    with get_conn() as conn:
        return conn.execute("SELECT * FROM files WHERE status = 'running' AND expires_at != 0 AND expires_at <= ?",
                            (int(time.time()),)).fetchall()

def mark_free_file_used(user_id):
    with get_conn() as conn:
        conn.execute("UPDATE users SET free_file_used = 1 WHERE user_id = ?", (user_id,))

def reset_free_file_used(user_id):
    with get_conn() as conn:
        conn.execute("UPDATE users SET free_file_used = 0 WHERE user_id = ?", (user_id,))

# ---- settings ----
def get_setting(key):
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else ""

def set_setting(key, value):
    with get_conn() as conn:
        conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                     (key, value))

def is_maintenance():
    return get_setting("maintenance_mode") == "1"

# ---- auto approve (bypass review) ----
def set_auto_approve(user_id, added_by, enabled=True):
    with get_conn() as conn:
        if enabled:
            conn.execute("INSERT OR IGNORE INTO auto_approve (user_id, added_by, added_at) VALUES (?, ?, ?)",
                         (user_id, added_by, int(time.time())))
        else:
            conn.execute("DELETE FROM auto_approve WHERE user_id = ?", (user_id,))

def is_auto_approve(user_id):
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM auto_approve WHERE user_id = ?", (user_id,)).fetchone() is not None

def list_auto_approve():
    with get_conn() as conn:
        return [r["user_id"] for r in conn.execute("SELECT user_id FROM auto_approve ORDER BY added_at DESC")]

# ==========================================================================
# UTILS
# ==========================================================================

def render_premium(text):
    entities = []
    i = 0
    while i < len(text):
        matched = False
        for emoji, doc_id in PREMIUM_EMOJI.items():
            if text.startswith(emoji, i):
                utf16_offset = len(text[:i].encode("utf-16-le")) // 2
                utf16_len = len(emoji.encode("utf-16-le")) // 2
                entities.append(MessageEntity(type=MessageEntity.CUSTOM_EMOJI,
                                              offset=utf16_offset, length=utf16_len,
                                              custom_emoji_id=doc_id))
                i += len(emoji)
                matched = True
                break
        if not matched:
            i += 1
    return text, entities

def human_time_left(unix_ts):
    remaining = unix_ts - int(time.time())
    if remaining <= 0:
        return "expired"
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    if days:
        return f"{days}d {hours}h"
    minutes = rem // 60
    return f"{hours}h {minutes}m"

def _sticker_fallback(err) -> bool:
    """Custom emoji / parse_mode errors — plain text se dobara bhej do."""
    msg = str(err).lower()
    return any(k in msg for k in ("custom emoji", "custom_emoji", "can't parse entities",
                                  "can't find end", "entity", "unsupported start tag",
                                  "parse entities", "wrong entity"))


async def safe_edit_text(query, text, **kwargs):
    try:
        await query.edit_message_text(text, **kwargs)
    except BadRequest as e:
        if "Message is not modified" in str(e):
            return
        if _sticker_fallback(e):
            kwargs.pop("entities", None)
            kwargs.pop("parse_mode", None)
            try:
                await query.edit_message_text(text, **kwargs)
                return
            except BadRequest as e2:
                if "Message is not modified" in str(e2):
                    return
                raise
        raise


async def safe_edit_caption(query, caption, **kwargs):
    try:
        await query.edit_message_caption(caption=caption, **kwargs)
    except BadRequest as e:
        if "Message is not modified" in str(e):
            return
        if _sticker_fallback(e):
            kwargs.pop("caption_entities", None)
            kwargs.pop("parse_mode", None)
            try:
                await query.edit_message_caption(caption=caption, **kwargs)
                return
            except BadRequest as e2:
                if "Message is not modified" in str(e2):
                    return
                raise
        raise


async def reply_premium(message_obj, text, **kwargs):
    rendered_text, entities = render_premium(text)
    if kwargs.get("parse_mode") and entities:
        kwargs.pop("parse_mode", None)
    try:
        return await message_obj.reply_text(rendered_text, entities=entities, **kwargs)
    except BadRequest as e:
        if not _sticker_fallback(e):
            raise
        kwargs.pop("entities", None)
        kwargs.pop("parse_mode", None)
        return await message_obj.reply_text(rendered_text, **kwargs)


async def send_premium(bot, chat_id, text, **kwargs):
    rendered_text, entities = render_premium(text)
    if kwargs.get("parse_mode") and entities:
        kwargs.pop("parse_mode", None)
    try:
        return await bot.send_message(chat_id, rendered_text, entities=entities, **kwargs)
    except BadRequest as e:
        if not _sticker_fallback(e):
            raise
        kwargs.pop("entities", None)
        kwargs.pop("parse_mode", None)
        return await bot.send_message(chat_id, rendered_text, **kwargs)

# ==========================================================================
# KEYBOARDS
# ==========================================================================

def main_reply_menu(is_admin):
    rows = [
        [KeyboardButton("Upload a File", style="primary", icon_custom_emoji_id="6055426832457535531"),
         KeyboardButton("My Files", style="primary", icon_custom_emoji_id="5800835941543186089")],
        [KeyboardButton("Profile", style="primary", icon_custom_emoji_id="4904848288345228262"),
         KeyboardButton("Plans & Packages", style="success", icon_custom_emoji_id="5863838791038407008")],
        [KeyboardButton("Redeem Key", style="success", icon_custom_emoji_id="6089037760457354764"),
         KeyboardButton("Contact", style="primary", icon_custom_emoji_id="5859518547859869809")],
        [KeyboardButton("How to Use", style="primary", icon_custom_emoji_id="5222444124698853913")],
        [KeyboardButton("Disclaimer", style="danger", icon_custom_emoji_id="6240044262214343045")],
    ]
    if is_admin:
        rows.append([KeyboardButton("Admin Panel", style="danger", icon_custom_emoji_id="6170491132326188067")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)

def admin_reply_menu():
    rows = [
        [KeyboardButton("Manage Admin", style="primary", icon_custom_emoji_id="6240081804523479887"),
         KeyboardButton("Manage Premium", style="success", icon_custom_emoji_id="4956719506027185156")],
        [KeyboardButton("Gen Key", style="success", icon_custom_emoji_id="6089037760457354764"),
         KeyboardButton("Block Key", style="danger", icon_custom_emoji_id="6062226517306382572")],
        [KeyboardButton("Change QR", style="primary", icon_custom_emoji_id="5800835941543186089"),
         KeyboardButton("Change How-To-Use", style="primary", icon_custom_emoji_id="5222444124698853913")],
        [KeyboardButton("Ban / Unban", style="danger", icon_custom_emoji_id="6062226517306382572"),
         KeyboardButton("Status", style="primary", icon_custom_emoji_id="4958506272551863292")],
        [KeyboardButton("Maintenance", style="danger", icon_custom_emoji_id="5341715473882955310"),
         KeyboardButton("Bypass Approve", style="success", icon_custom_emoji_id="6053056504431387487")],
        [KeyboardButton("Broadcast", style="primary", icon_custom_emoji_id="6068631133883471225"),
         KeyboardButton("Back to Main Menu", style="danger", icon_custom_emoji_id="5471937446368975982")],
    ]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)

def profile_inline():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Plans & Packages", callback_data="show_plans", style="success", icon_custom_emoji_id="5863838791038407008")],
        [InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")],
    ])

def plans_inline():
    rows = []
    for plan in PLANS:
        rows.append([InlineKeyboardButton(f"{plan['days']} Day — ₹{plan['price']}",
                                          callback_data=f"buy_plan:{plan['days']}:{plan['price']}", style="primary")])
    rows.append([InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)

def payment_admin_inline(payment_id):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("Approve", callback_data=f"pay_approve:{payment_id}", style="success", icon_custom_emoji_id="6053056504431387487"),
        InlineKeyboardButton("Reject", callback_data=f"pay_reject:{payment_id}", style="danger", icon_custom_emoji_id="4958526153955476488"),
    ]])

def disclaimer_inline():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Translate to English", callback_data="disclaimer_en", style="primary", icon_custom_emoji_id="5258274739041883702")],
        [InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")],
    ])

def disclaimer_back_only():
    return InlineKeyboardMarkup([[InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")]])

def file_review_admin_inline(file_id):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("Approve", callback_data=f"file_approve:{file_id}", style="success", icon_custom_emoji_id="6053056504431387487"),
        InlineKeyboardButton("Reject", callback_data=f"file_reject:{file_id}", style="danger", icon_custom_emoji_id="4958526153955476488"),
    ]])

FILE_STATUS_META = {
    "approved": ("▶️", "Ready"),
    "running": ("🟢", "Running"),
    "stopped": ("⏹️", "Stopped"),
    "error": ("⚠️", "Error"),
    "pending_review": ("⏳", "Pending"),
    "rejected": ("❌", "Rejected"),
}

def _status_label(status):
    icon, word = FILE_STATUS_META.get(status, ("📄", (status or "file").replace("_", " ").title()))
    return f"{icon} {word}"

def my_files_inline(files):
    kind_map = {"pending_review": "danger", "rejected": "danger", "approved": "primary",
                "stopped": "primary", "running": "success", "error": "danger"}
    rows = []
    for f in files[:25]:
        kind = kind_map.get(f["status"], "primary")
        icon, word = FILE_STATUS_META.get(f["status"], ("📄", ""))
        label = f"{icon} {f['file_name']}" + (f" · {word}" if word else "")
        rows.append([InlineKeyboardButton(label[:64], callback_data=f"file_manage:{f['file_id']}", style=kind)])
    if len(files) > 25:
        rows.append([InlineKeyboardButton(f"… +{len(files) - 25} more files", callback_data="noop", style="primary")])
    rows.append([InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)

def file_manage_inline(file_id, status, admin=False, running=False):
    rows = []
    if status == "pending_review" and admin:
        rows.append([
            InlineKeyboardButton("✅ Approve & Run", callback_data=f"file_approve:{file_id}", style="success", icon_custom_emoji_id="6053056504431387487"),
            InlineKeyboardButton("❌ Reject", callback_data=f"file_reject:{file_id}", style="danger", icon_custom_emoji_id="4958526153955476488"),
        ])
    if running or status == "running":
        rows.append([InlineKeyboardButton("⏹ Stop", callback_data=f"file_stop:{file_id}", style="danger", icon_custom_emoji_id="4958526153955476488")])
    else:
        rows.append([InlineKeyboardButton("▶️ Run the File", callback_data=f"file_run:{file_id}", style="success", icon_custom_emoji_id="5429405838345265327")])
    rows.append([
        InlineKeyboardButton("🔄 Restart", callback_data=f"file_restart:{file_id}", style="primary", icon_custom_emoji_id="5373310679241466020"),
        InlineKeyboardButton("📋 Logs", callback_data=f"file_logs:{file_id}", style="primary", icon_custom_emoji_id="6034969813032374911"),
    ])
    rows.append([InlineKeyboardButton("🤖 AutoFix & Run", callback_data=f"file_autofix:{file_id}", style="success", icon_custom_emoji_id="4958489311726011319")])
    rows.append([
        InlineKeyboardButton("⚙️ Install Pkg", callback_data=f"file_pkg:{file_id}", style="primary", icon_custom_emoji_id="5341715473882955310"),
        InlineKeyboardButton("⬇️ Download File", callback_data=f"file_download:{file_id}", style="primary", icon_custom_emoji_id="6055426832457535531"),
    ])
    rows.append([InlineKeyboardButton("🗑 Delete File", callback_data=f"file_delete:{file_id}", style="danger", icon_custom_emoji_id="6129486856212979482")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="my_files", style="primary", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)

def contact_reply_inline(user_id):
    return InlineKeyboardMarkup([[InlineKeyboardButton("Reply to User", callback_data=f"contact_reply:{user_id}", style="primary", icon_custom_emoji_id="6091533694802075295")]])

def manage_admin_inline(admins, owner_id):
    rows = []
    for a in admins:
        if a["user_id"] == owner_id:
            continue
        rows.append([InlineKeyboardButton(f"Remove {a['user_id']}", callback_data=f"admin_remove:{a['user_id']}", style="danger", icon_custom_emoji_id="4958526153955476488")])
    rows.append([InlineKeyboardButton("Add New Admin", callback_data="admin_add", style="success", icon_custom_emoji_id="6257944590687410044")])
    rows.append([InlineKeyboardButton("Back", callback_data="admin_panel", style="primary", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)

def maintenance_inline(current_on):
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("ON", callback_data="maint_on", style="danger" if not current_on else "primary"),
        InlineKeyboardButton("OFF", callback_data="maint_off", style="success" if current_on else "primary"),
    ]])

# ==========================================================================
# HOSTING ENGINE
# ==========================================================================

RUNNING_PROCESSES = {}          # file_id -> subprocess.Popen
PROC_LOCK = threading.RLock()

INTERP_BY_EXT = {
    ".js": "node", ".mjs": "node", ".cjs": "node",
    ".ts": "node", ".mts": "node",
    ".php": "php",
    ".sh": "bash", ".bash": "bash", ".zsh": "zsh",
    ".pl": "perl", ".pm": "perl",
    ".rb": "ruby",
    ".lua": "lua",
    ".go": "go",
    ".java": "java",
    ".c": "gcc", ".cpp": "g++", ".cc": "g++", ".cxx": "g++",
    ".rs": "rustc",
    ".html": "html", ".htm": "html",
}
ENTRY_CANDIDATES = [
    "main.py", "app.py", "bot.py", "run.py", "start.py", "server.py", "index.py",
    "index.js", "main.js", "bot.js", "app.js", "server.js", "index.mjs",
    "index.ts", "main.ts", "bot.ts",
    "index.php", "main.php", "bot.php",
    "main.sh", "start.sh", "run.sh",
    "main.go", "Main.java", "main.c", "main.cpp",
    "index.html",
]
CODE_EXT_ORDER = [".py", ".js", ".mjs", ".ts", ".php", ".sh", ".go", ".rb", ".pl", ".java", ".c", ".cpp", ".lua"]

def _file_dir(file_id):
    path = os.path.join(HOSTED_FILES_DIR, str(file_id))
    os.makedirs(path, exist_ok=True)
    return path

def _log_path(file_id):
    return os.path.join(_file_dir(file_id), "output.log")

def _venv_python(file_id):
    base = os.path.join(_file_dir(file_id), "venv")
    exe = os.path.join(base, "Scripts" if os.name == "nt" else "bin", "python")
    return exe if os.path.exists(exe) else None

def _is_archive(name):
    low = name.lower()
    return any(low.endswith(ext) for ext in ARCHIVE_EXTENSIONS) or low.endswith(".rar") or low.endswith(".7z")

async def download_hosted_file(context, file_row):
    local_path = os.path.join(_file_dir(file_row["file_id"]), os.path.basename(file_row["file_name"]))
    if not os.path.exists(local_path) or os.path.getsize(local_path) == 0:
        try:
            tg_file = await context.bot.get_file(file_row["telegram_file_id"])
            await tg_file.download_to_drive(local_path)
        except Exception as e:
            msg = str(e)
            if "too big" in msg.lower() or "file is too big" in msg.lower():
                raise ValueError(
                    "Telegram cloud bots 20 MB se badi file download nahi kar sakte. "
                    "Project zip chhota karo (node_modules/venv hata do) ya local Bot API server use karo."
                )
            raise
    return local_path

# ---- archive extraction (safe) -------------------------------------------
def _safe_dest(root, member_name):
    target = os.path.abspath(os.path.join(root, member_name))
    if not target.startswith(os.path.abspath(root) + os.sep):
        raise ValueError(f"blocked path in archive: {member_name}")
    return target

def extract_archive(archive_path, dest_dir):
    os.makedirs(dest_dir, exist_ok=True)
    low = archive_path.lower()
    count = 0
    total = 0
    skipped = []
    if low.endswith(".zip"):
        with zipfile.ZipFile(archive_path) as zf:
            for info in zf.infolist():
                count += 1
                total += info.file_size
                if count > MAX_ARCHIVE_MEMBERS:
                    raise ValueError("archive has too many files")
                if total > MAX_UPLOAD_BYTES * 4:
                    raise ValueError("archive uncompressed size too big")
                try:
                    target = _safe_dest(dest_dir, info.filename)
                except ValueError:
                    skipped.append(info.filename)
                    continue
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 256)
                mode = (info.external_attr >> 16) & 0o777
                if mode:
                    try:
                        os.chmod(target, mode | 0o600)
                    except OSError:
                        pass
        return "zip" + (f" ({len(skipped)} unsafe entries skipped)" if skipped else "")
    if ".tar" in low or low.endswith((".tgz", ".tbz2", ".txz")):
        with tarfile.open(archive_path) as tf:
            for member in tf.getmembers():
                count += 1
                total += member.size
                if count > MAX_ARCHIVE_MEMBERS:
                    raise ValueError("archive has too many files")
                if total > MAX_UPLOAD_BYTES * 4:
                    raise ValueError("archive uncompressed size too big")
                try:
                    target = _safe_dest(dest_dir, member.name)
                except ValueError:
                    skipped.append(member.name)
                    continue
                if member.isdir():
                    os.makedirs(target, exist_ok=True)
                    continue
                if not member.isfile():
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                src = tf.extractfile(member)
                if src is None:
                    continue
                with src, open(target, "wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 256)
        return "tar" + (f" ({len(skipped)} unsafe entries skipped)" if skipped else "")
    extractor = shutil.which("unrar") or shutil.which("7z") or shutil.which("7za")
    if not extractor:
        raise ValueError("rar/7z extractor is not installed on server")
    if "unrar" in extractor:
        args = [extractor, "x", "-y", archive_path, dest_dir + os.sep]
    else:
        args = [extractor, "x", "-y", f"-o{dest_dir}", archive_path]
    res = subprocess.run(args, capture_output=True, text=True, timeout=300)
    if res.returncode != 0:
        raise ValueError(((res.stderr or "") + (res.stdout or ""))[-400:] or "extract failed")
    return "archive"

def _strip_single_root(root):
    try:
        items = [i for i in os.listdir(root) if i != "__MACOSX"]
    except OSError:
        return root
    if len(items) == 1:
        only = os.path.join(root, items[0])
        if os.path.isdir(only):
            return only
    return root

def _has_shebang(path):
    try:
        with open(path, "rb") as f:
            return f.read(2) == b"#!"
    except OSError:
        return False

def _shebang_argv(entry_path):
    try:
        with open(entry_path, "r", errors="replace") as f:
            line = f.readline()
    except OSError:
        return None
    if not line.startswith("#!"):
        return None
    parts = line[2:].strip().split()
    if not parts:
        return None
    raw = parts[0]
    extra = parts[1:]
    if os.path.basename(raw) == "env" and extra:
        raw = extra[0]
        extra = extra[1:]
    exe = shutil.which(os.path.basename(raw))
    if exe:
        return [exe] + extra + [entry_path]
    return None

def detect_entry(work_dir):
    for name in ENTRY_CANDIDATES:
        path = os.path.join(work_dir, name)
        if os.path.isfile(path):
            return path
    code_files = []
    for root, dirs, files in os.walk(work_dir):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "venv", "__pycache__", ".venv")]
        for name in files:
            ext = os.path.splitext(name)[1].lower()
            if ext in CODE_EXT_ORDER:
                code_files.append(os.path.join(root, name))
    if code_files:
        code_files.sort(key=lambda p: (CODE_EXT_ORDER.index(os.path.splitext(p)[1].lower()), len(p), p))
        return code_files[0]
    for root, dirs, files in os.walk(work_dir):
        dirs[:] = [d for d in dirs if d not in ("node_modules", ".git", "__pycache__", "venv", ".venv")]
        for name in files:
            path = os.path.join(root, name)
            if _has_shebang(path):
                return path
            if name.lower() in ("index.html", "index.htm"):
                return path
    return None

# ---- dependency install --------------------------------------------------
def _pip_cmd(python_exe):
    return [python_exe, "-m", "pip", "install", "--no-input", "--disable-pip-version-check",
            "--no-cache-dir", "--timeout", "60", "--retries", "3"]

def pip_install(pkgs, python_exe=None):
    """venv / PEP668 externally-managed / permission — sab handle karta hai."""
    py = python_exe or sys.executable
    attempts = [
        _pip_cmd(py) + list(pkgs),
        _pip_cmd(py) + ["--break-system-packages"] + list(pkgs),
        _pip_cmd(py) + ["--user"] + list(pkgs),
    ]
    last = ""
    for cmd in attempts:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=DEP_INSTALL_TIMEOUT)
        except subprocess.TimeoutExpired:
            return False, "pip install timed out"
        except Exception as e:
            return False, f"pip failed: {e}"
        out = ((res.stdout or "") + (res.stderr or "")).strip()
        last = out
        if res.returncode == 0:
            return True, out
        low = out.lower()
        if "externally-managed" in low or "permission" in low or "read-only" in low or "no module named pip" in low:
            continue
        break
    return False, last

# ---- SMART DEPENDENCY RESOLVER (auto · bulk · fast) ----------------------
# PyPI pe "telegram" naam ka dummy 0.0.1 package hai — usse install karne par
# "No module named telegram" / "cannot import name 'Update'" aata hai.
# Neeche ka map module naam ko ASLI package se jodta hai.
PKG_ALIASES = {
    "telegram": "python-telegram-bot",
    "telegram_ext": "python-telegram-bot",
    "telegram.ext": "python-telegram-bot",
    "telebot": "pyTelegramBotAPI",
    "telethon": "telethon",
    "pyrogram": "pyrogram",
    "aiogram": "aiogram",
    "PIL": "Pillow",
    "cv2": "opencv-python-headless",
    "yaml": "PyYAML",
    "bs4": "beautifulsoup4",
    "dotenv": "python-dotenv",
    "jwt": "PyJWT",
    "Crypto": "pycryptodome",
    "Cryptodome": "pycryptodomex",
    "nacl": "PyNaCl",
    "OpenSSL": "pyOpenSSL",
    "magic": "python-magic",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "fitz": "PyMuPDF",
    "serial": "pyserial",
    "sklearn": "scikit-learn",
    "dateutil": "python-dateutil",
    "MySQLdb": "mysqlclient",
    "psycopg2": "psycopg2-binary",
    "bson": "pymongo",
    "firebase_admin": "firebase-admin",
    "discord": "discord.py",
    "googleapiclient": "google-api-python-client",
    "sqlalchemy": "SQLAlchemy",
    "flask": "Flask",
    "django": "Django",
    "flask_sqlalchemy": "Flask-SQLAlchemy",
    "werkzeug": "Werkzeug",
    "qrcode": "qrcode",
    "reportlab": "reportlab",
    "pydantic": "pydantic",
    "uvicorn": "uvicorn",
    "fastapi": "fastapi",
}

# inke wheel bade hote hain — sirf ready binary se install (source build = slow)
HEAVY_PKGS = {
    "pandas", "numpy", "scipy", "scikit-learn", "matplotlib", "opencv-python-headless",
    "torch", "torchvision", "tensorflow", "pymupdf", "psycopg2-binary", "mysqlclient",
    "lxml", "cryptography", "pycryptodome", "grpcio", "firebase-admin",
    "google-api-python-client", "pillow",
}

_MISS_RE = re.compile(r"ModuleNotFoundError: No module named '([A-Za-z0-9_.]+)'")
_IMP_RE = re.compile(r"ImportError: cannot import name '[^']+' from '([A-Za-z0-9_.]+)'")
_STDLIB = set(getattr(sys, "stdlib_module_names", ())) or set()

# dummy/placeholder packages pakadne ke liye — in modules me ye attribute hona chahiye
PROBE_ATTRS = {
    "telegram": "Update",
    "telebot": "TeleBot",
    "PIL": "Image",
    "cv2": "imread",
    "yaml": "safe_load",
    "bs4": "BeautifulSoup",
    "fitz": "open",
    "docx": "Document",
}


def _module_ok(py, mod):
    """venv python me module sach me usable hai? (dummy package false-positive nahi)."""
    attr = PROBE_ATTRS.get(mod)
    code = f"from {mod} import {attr}" if attr else f"import {mod}"
    try:
        res = subprocess.run([py, "-c", code], capture_output=True, timeout=40)
        return res.returncode == 0
    except Exception:
        return False


def _module_checked(py, mod):
    """true = module+attribute import ho raha hai. Check na ho paye to None."""
    attr = PROBE_ATTRS.get(mod)
    if not attr:
        return None
    return _module_ok(py, mod)


def _norm_dist(name):
    return re.sub(r"[-_.]+", "-", (name or "").strip().lower())


def _pkg_name(spec):
    m = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._\-]*)", spec or "")
    return m.group(1) if m else ""


def normalize_spec(spec):
    """`telegram` -> `python-telegram-bot`, `PIL` -> `Pillow`. Version pins bache rehte hain."""
    s = (spec or "").strip()
    if not s:
        return ""
    name = _pkg_name(s)
    real = PKG_ALIASES.get(name)
    if real is None:
        lowered = {k.lower(): v for k, v in PKG_ALIASES.items()}
        real = lowered.get(name.lower())
    if real and real != name:
        return real + s[len(name):]
    return s


_FREEZE_CACHE = {}


def _pip_freeze(py, max_age=90):
    now = time.time()
    cached = _FREEZE_CACHE.get(py)
    if cached and now - cached[0] < max_age:
        return cached[1]
    dists = set()
    try:
        res = subprocess.run([py, "-m", "pip", "list", "--format=freeze", "--disable-pip-version-check"],
                             capture_output=True, text=True, timeout=90)
        for line in (res.stdout or "").splitlines():
            name = _pkg_name(line.split("==")[0])
            if name and not line.startswith("#"):
                dists.add(_norm_dist(name))
    except Exception:
        pass
    _FREEZE_CACHE[py] = (now, dists)
    return dists


def _missing_packages(py, modules):
    """module names -> pip specs (jo pehle se installed AUR usable hain wo skip)."""
    freeze = {_norm_dist(d) for d in _pip_freeze(py)}
    todo, seen = [], set()
    for mod in modules:
        top = (mod or "").split(".")[0]
        if not top or top.startswith("_") or top in seen:
            continue
        seen.add(top)
        real = PKG_ALIASES.get(top) or PKG_ALIASES.get(top.lower()) or top
        if _norm_dist(real) in freeze:
            # dist to hai — lekin dummy/placeholder ho sakta hai, attribute probe karo
            probed = _module_checked(py, top)
            if probed is None or probed:
                continue
        todo.append(real)
    return todo


def scan_imports(work_dir, max_files=250, max_size=400_000):
    """Project ke saare .py files ke top-level imports (stdlib aur local skip)."""
    mods = set()
    count = 0
    for root, dirs, files in os.walk(work_dir):
        dirs[:] = [d for d in dirs if d not in
                   ("venv", ".venv", "node_modules", "__pycache__", ".git", "site-packages", ".mypy_cache")]
        for name in files:
            if not name.endswith(".py"):
                continue
            count += 1
            if count > max_files:
                return sorted(mods)
            path = os.path.join(root, name)
            try:
                if os.path.getsize(path) > max_size:
                    continue
                with open(path, "r", errors="replace") as f:
                    tree = ast.parse(f.read(), filename=path)
            except Exception:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        mods.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module:
                        mods.add(node.module.split(".")[0])
    local = set()
    try:
        for entry in os.listdir(work_dir):
            p = os.path.join(work_dir, entry)
            if entry.endswith(".py"):
                local.add(entry[:-3])
            elif os.path.isdir(p) and os.path.isfile(os.path.join(p, "__init__.py")):
                local.add(entry)
    except OSError:
        pass
    return sorted(m for m in mods if m and m not in _STDLIB and m not in local and m != "__future__")


def fast_pip_install(pkgs, python_exe=None, upgrade=False):
    """BULK install — saare packages ek hi pip call me, quiet + binary wheels + cache.
    Heavy packages pehle `--only-binary=:all:` se try hote hain (build nahi = fast)."""
    py = python_exe or sys.executable
    specs = [s for s in dict.fromkeys(normalize_spec(p) for p in pkgs) if s]
    if not specs:
        return True, "nothing to install"
    heavy = any(_pkg_name(s).lower() in HEAVY_PKGS for s in specs)
    base = [py, "-m", "pip", "install", "--no-input", "--disable-pip-version-check",
            "--progress-bar", "off", "--timeout", "45", "--retries", "2",
            "--upgrade-strategy", "only-if-needed", "--prefer-binary", "-q"]
    if upgrade:
        base.append("--upgrade")
    attempts = []
    if heavy:
        attempts.append(base + ["--only-binary=:all:"] + specs)
    attempts.append(base + specs)
    attempts.append(base + ["--break-system-packages"] + specs)
    attempts.append(base + ["--user"] + specs)
    last = ""
    for cmd in attempts:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=DEP_INSTALL_TIMEOUT)
        except subprocess.TimeoutExpired:
            last = "pip install timed out"
            continue
        except Exception as e:
            return False, f"pip failed: {e}"
        out = ((res.stdout or "") + (res.stderr or "")).strip()
        if res.returncode == 0:
            _FREEZE_CACHE.pop(py, None)
            return True, out or "installed"
        last = out
        low = out.lower()
        if not any(k in low for k in ("externally-managed", "permission denied", "read-only",
                                      "no module named pip", "only-binary", "no matching distribution",
                                      "could not find a version")):
            break
    return False, last


def auto_install_deps(file_id, work_dir, py=None):
    """File ke imports khud padho aur missing packages khud install kar do (bulk)."""
    py = py or _venv_python(file_id) or sys.executable
    try:
        mods = scan_imports(work_dir)
    except Exception as e:
        return [f"import scan failed: {e}"]
    if not mods:
        return []
    dummies = []
    for mod in mods:
        dummies.extend(_wrong_dummy_dists(py, mod))
    dummies = list(dict.fromkeys(dummies))
    if dummies:
        _pip_uninstall(py, dummies)
    todo = _missing_packages(py, mods)
    if not todo:
        return ([f"wrong package hataya: {', '.join(dummies)}"] if dummies else [])
    ok, out = fast_pip_install(todo, py)
    if ok:
        note = f"AUTO-INSTALLED {len(todo)}: {', '.join(todo)}"
        if dummies:
            note += f" (galat package hataya: {', '.join(dummies)})"
        return [note]
    done, failed = [], []
    for spec in todo:
        single_ok, _ = fast_pip_install([spec], py)
        (done if single_ok else failed).append(spec)
    notes = []
    if done:
        notes.append(f"AUTO-INSTALLED: {', '.join(done)}")
    if failed:
        notes.append(f"auto-install failed: {', '.join(failed)}")
    return notes


def _pip_uninstall(py, dists):
    if not dists:
        return False
    try:
        subprocess.run([py, "-m", "pip", "uninstall", "-y"] + list(dists),
                       capture_output=True, text=True, timeout=180)
        _FREEZE_CACHE.pop(py, None)
        return True
    except Exception:
        return False


def _wrong_dummy_dists(py, mod_top):
    """`pip install telegram` ne dummy package daala ho to usse pakdo (hatane ke liye)."""
    real = PKG_ALIASES.get(mod_top) or PKG_ALIASES.get(mod_top.lower())
    if not real or _norm_dist(real) == _norm_dist(mod_top):
        return []
    freeze = {_norm_dist(d) for d in _pip_freeze(py)}
    return [mod_top] if _norm_dist(mod_top) in freeze else []


def repair_python_deps(file_id, log_text, py=None):
    """Crash log padh ke missing/galat package khud theek karo. Returns kya kiya."""
    py = py or _venv_python(file_id) or sys.executable
    mods = []
    for m in _MISS_RE.finditer(log_text or ""):
        mods.append(m.group(1).split(".")[0])
    for m in _IMP_RE.finditer(log_text or ""):
        mods.append(m.group(1).split(".")[0])
    mods = list(dict.fromkeys(mods))
    if not mods:
        return []
    actions = []
    dummies = []
    for mod in mods:
        dummies.extend(_wrong_dummy_dists(py, mod))
    dummies = list(dict.fromkeys(dummies))
    if dummies:
        _pip_uninstall(py, dummies)
        actions.append(f"wrong package hataya: {', '.join(dummies)}")
    todo = _missing_packages(py, mods)
    if todo:
        ok, out = fast_pip_install(todo, py)
        if ok:
            actions.append(f"installed: {', '.join(todo)}")
        else:
            actions.append(f"install failed: {', '.join(todo)}")
    # ✅ verify: install ke baad bhi import na chale to force reinstall
    broken = [m for m in mods if m in PROBE_ATTRS and not _module_ok(py, m)]
    if broken:
        retry = [PKG_ALIASES.get(m, m) for m in broken]
        _pip_uninstall(py, list(dict.fromkeys(retry + broken)))
        ok2, _ = fast_pip_install(list(dict.fromkeys(retry)), py, upgrade=True)
        actions.append(f"force reinstall: {', '.join(retry)}" if ok2
                       else f"force reinstall failed: {', '.join(retry)}")
    return actions


# ==========================================================================
# v4 — AI AUTO-FIX ENGINE  ("AutoFix & Run" button)
# ==========================================================================

AUTOFIX_TIMEOUT = int(os.environ.get("AUTOFIX_TIMEOUT", "40"))
AUTOFIX_MAX_CODE_CHARS = int(os.environ.get("AUTOFIX_MAX_CODE_CHARS", "40000"))
AUTOFIX_FREE_URL = "https://text.pollinations.ai/openai"
AUTOFIX_DEFAULT_MODEL = os.environ.get("AUTOFIX_MODEL", "openai-fast")
AUTOFIX_RATELIMIT_WAIT = int(os.environ.get("AUTOFIX_RATELIMIT_WAIT", "45"))
AUTOFIX_BUDGET = int(os.environ.get("AUTOFIX_BUDGET", "50"))


def _autofix_db_config():
    try:
        return ((get_setting("autofix_api_key") or "").strip(),
                (get_setting("autofix_base_url") or "").strip(),
                (get_setting("autofix_model") or "").strip())
    except Exception:
        return ("", "", "")


def _autofix_providers():
    """(url, key, model) list — pehle saved/env API keys, phir built-in free engine."""
    provs = []
    db_key, db_base, db_model = _autofix_db_config()
    if db_key:
        base = (db_base or "https://api.openai.com/v1").rstrip("/")
        provs.append((base + "/chat/completions", db_key, db_model or "gpt-4o-mini"))
    key = (os.environ.get("AUTOFIX_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    if key:
        base = (os.environ.get("AUTOFIX_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
                or "https://api.openai.com/v1").rstrip("/")
        provs.append((base + "/chat/completions", key,
                      os.environ.get("AUTOFIX_MODEL") or "gpt-4o-mini"))
    for env_key, url, model_env, model_def in (
        ("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "GROQ_MODEL", "llama-3.3-70b-versatile"),
        ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_MODEL", "openai/gpt-4o-mini"),
    ):
        k = (os.environ.get(env_key) or "").strip()
        if k:
            provs.append((url, k, os.environ.get(model_env) or model_def))
    # built-in free engine — koi key nahi chahiye
    provs.append((AUTOFIX_FREE_URL, "", AUTOFIX_DEFAULT_MODEL))
    return provs


def _post_chat(url, key, model, messages, timeout, deadline=None):
    payload = json.dumps({"model": model, "messages": messages, "temperature": 0.2}).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "RDX-Hosting-AutoFix/4.0"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if deadline is None:
        deadline = time.time() + timeout
    attempt = 0
    raw = ""
    while True:
        attempt += 1
        remaining = deadline - time.time()
        if attempt > 1 and remaining < 4:
            raise TimeoutError("autofix time budget khatam")
        req_timeout = max(6, min(timeout, int(max(remaining, 6))))
        # cache-buster — CDN pe cached purana error response avoid karne ke liye
        sep = "&" if "?" in url else "?"
        req_url = f"{url}{sep}_cb={int(time.time() * 1000)}{attempt}"
        req = urllib.request.Request(req_url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=req_timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
            break
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "replace")
            except Exception:
                pass
            low = body.lower()
            limited = (e.code in (402, 429) or "free_limit" in low
                       or "rate limit" in low or "retry after" in low)
            if limited and attempt <= 2:
                wait = 15
                m = re.search(r"retry after\s*(\d+)", low)
                if m:
                    wait = int(m.group(1)) + 1
                wait = max(3, min(wait, AUTOFIX_RATELIMIT_WAIT))
                rem = deadline - time.time()
                if rem < 8:
                    raise TimeoutError("rate-limited, time budget khatam")
                time.sleep(min(wait, rem - 4))
                continue
            if e.code == 400 and "invalid model" in low and attempt <= 4:
                # free endpoint ka alias resolver kabhi-kabhi flaky hota hai — retry
                time.sleep(1.5)
                continue
            raise RuntimeError(f"HTTP {e.code}: {body[:120]}")
        except Exception:
            if attempt == 1:
                time.sleep(2)
                continue
            raise
    data = json.loads(raw)
    choices = data.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    return (msg.get("content") or "").strip()


def _clean_ai_code(reply):
    text = (reply or "").strip()
    if not text:
        return ""
    if "```" in text:
        blocks = re.findall(r"```[A-Za-z0-9_+.-]*\s*\n(.*?)```", text, flags=re.S)
        if blocks:
            text = max(blocks, key=len).strip()
    return text


def _syntax_check_source(path, code):
    """Fixed code run karne se pehle syntax verify — galat code save nahi hota."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".py":
        try:
            ast.parse(code)
            return True, ""
        except SyntaxError as e:
            return False, f"Python syntax error line {e.lineno}: {e.msg}"
    if ext in (".js", ".mjs", ".cjs", ".ts", ".mts"):
        node = shutil.which("node")
        if not node:
            return True, ""
        tmp = path + ".syntaxcheck" + (".mjs" if ext in (".mjs", ".mts") else ".js")
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(code)
            res = subprocess.run([node, "--check", tmp], capture_output=True, text=True, timeout=30)
            if res.returncode != 0:
                return False, (res.stderr or res.stdout or "JS syntax error")[-300:]
            return True, ""
        except Exception:
            return True, ""
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    if ext == ".php":
        php = shutil.which("php")
        if not php:
            return True, ""
        tmp = path + ".syntaxcheck.php"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(code)
            res = subprocess.run([php, "-l", tmp], capture_output=True, text=True, timeout=30)
            if res.returncode != 0:
                return False, ((res.stdout or "") + (res.stderr or ""))[-300:]
            return True, ""
        except Exception:
            return True, ""
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    return True, ""


def _ai_fix_source(file_name, code, error_log):
    """Error log + source -> AI -> fixed full source. Returns (new_code|None, note)."""
    if not (code or "").strip():
        return None, "source file empty"
    err_tail = (error_log or "No error log available.")[-1600:]
    sys_prompt = (
        "You are an expert software engineer who fixes broken code. "
        "You get a source file and its runtime error log. "
        "Reply with ONLY the complete corrected file content — no explanation, no markdown fences. "
        "Keep every existing feature and the same behaviour, fix the error so it runs."
    )
    user_prompt = (
        f"File: {file_name}\n\n### ERROR LOG ###\n{err_tail}\n\n"
        f"### CURRENT FILE ###\n{code[:AUTOFIX_MAX_CODE_CHARS]}"
    )
    messages = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}]
    notes = []
    deadline = time.time() + AUTOFIX_BUDGET
    for url, key, model in _autofix_providers():
        host = urllib.parse.urlparse(url).netloc or url
        remaining = deadline - time.time()
        if remaining < 5:
            notes.append("time budget khatam")
            break
        try:
            reply = _post_chat(url, key, model, messages,
                               int(min(AUTOFIX_TIMEOUT, max(8, remaining))), deadline)
        except Exception as e:
            notes.append(f"{host}: {type(e).__name__}")
            continue
        fixed = _clean_ai_code(reply)
        if fixed and fixed != code and len(fixed) > 10:
            return fixed, f"AI ({host})"
        notes.append(f"{host}: empty reply")
    return None, "; ".join(notes[-3:]) or "AI engine busy"


def _rule_based_fix(entry, src, log_text):
    """No-AI fallback: traceback padh ke common Python errors khud theek karo.
    Returns (new_src|None, note)."""
    if os.path.splitext(entry)[1].lower() != ".py":
        return None, ""
    log = log_text or ""
    changed = False
    notes = []

    # 1) tabs → 4 spaces (TabError / mixed indentation)
    if "\t" in src and any(k in log for k in ("TabError", "IndentationError", "unexpected indent")):
        src = src.replace("\t", "    ")
        changed = True
        notes.append("tabs → 4 spaces")

    # 2) python2 print statements:  print "hi"  →  print("hi")
    src2 = re.sub(r"^(\s*)print\s+(?!\()(.+?)\s*$",
                  lambda m: f"{m.group(1)}print({m.group(2)})", src, flags=re.M)
    if src2 != src:
        src, changed = src2, True
        notes.append("print() fix")

    # 3) syntax/indent error on a specific line
    m = re.search(r'line (\d+)', log)
    if m and any(k in log for k in ("SyntaxError", "IndentationError", "TabError")):
        ln = int(m.group(1)) - 1
        lines = src.splitlines(keepends=True)
        if 0 <= ln < len(lines):
            raw = lines[ln]
            stripped = raw.strip()
            indent = raw[:len(raw) - len(raw.lstrip())]
            if stripped:
                if "expected ':'" in log and not stripped.endswith(":"):
                    lines[ln] = indent + stripped + ":\n"
                    src, changed = "".join(lines), True
                    notes.append("':' add kiya")
                elif "expected an indented block" in log:
                    prev = ""
                    for j in range(ln - 1, -1, -1):
                        if lines[j].strip():
                            prev = lines[j][:len(lines[j]) - len(lines[j].lstrip())]
                            break
                    lines[ln] = prev + "    " + stripped + "\n"
                    src, changed = "".join(lines), True
                    notes.append("indent block fix")
                elif "unexpected indent" in log:
                    prev = ""
                    for j in range(ln - 1, -1, -1):
                        if lines[j].strip():
                            prev = lines[j][:len(lines[j]) - len(lines[j].lstrip())]
                            break
                    lines[ln] = prev + stripped + "\n"
                    src, changed = "".join(lines), True
                    notes.append("indent fix")

    # 4) NameError — JS-style booleans ya typo
    m = re.search(r"NameError: name '([A-Za-z_][A-Za-z0-9_]*)' is not defined", log)
    if m:
        name = m.group(1)
        repl = {"true": "True", "false": "False", "null": "None",
                "nil": "None", "undefined": "None"}.get(name.lower())
        if repl:
            src2 = re.sub(rf"\b{re.escape(name)}\b", repl, src)
            if src2 != src:
                src, changed = src2, True
                notes.append(f"{name} → {repl}")
        else:
            cands = set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", src))
            best = difflib.get_close_matches(name, sorted(cands), n=1, cutoff=0.85)
            if best and best[0] != name:
                src2 = re.sub(rf"\b{re.escape(name)}\b", best[0], src)
                if src2 != src:
                    src, changed = src2, True
                    notes.append(f"{name} → {best[0]}")

    if changed:
        ok, err = _syntax_check_source(entry, src)
        if ok:
            return src, "rule-fix: " + ", ".join(notes)
        return None, "rule-fix syntax fail — " + err
    return None, ""


def _backup_source(entry):
    bak = entry + ".autofix.bak"
    try:
        if not os.path.exists(bak) and os.path.isfile(entry):
            shutil.copy2(entry, bak)
    except Exception:
        pass


def autofix_file(file_id, err_log=None):
    """AutoFix & Run: deps repair -> AI code fix -> syntax verify -> write -> run.
    Returns (ok, lines)."""
    row = get_file(file_id)
    if row is None:
        return False, ["❌ File not found."]
    entry = row["entry_file"] or ""
    if not (entry and os.path.isfile(entry)):
        cand = os.path.join(_file_dir(file_id), os.path.basename(row["file_name"] or ""))
        entry = cand if os.path.isfile(cand) else ""
    if not entry:
        return False, ["❌ Source file missing — dobara upload karo."]
    try:
        with open(entry, "r", encoding="utf-8", errors="replace") as fh:
            src = fh.read()
    except Exception as e:
        return False, [f"❌ Source read failed: {e}"]
    if not src.strip():
        return False, ["❌ Source file empty hai."]
    ext = os.path.splitext(entry)[1].lower()
    log_text = err_log if err_log is not None else read_hosted_logs(file_id, 4000)
    lines = []

    # 1) dependency repair (fast, no AI needed)
    if ext == ".py":
        try:
            dep_actions = repair_python_deps(file_id, log_text)
        except Exception:
            dep_actions = []
        if dep_actions:
            lines.append("📦 " + "; ".join(dep_actions[:3]))

    # 2) code fix — pehle fast rule-based, phir AI
    new_code, note = _rule_based_fix(entry, src, log_text)
    if not new_code:
        new_code, note = _ai_fix_source(os.path.basename(entry), src, log_text)
    if new_code:
        ok_syn, syn_err = _syntax_check_source(entry, new_code)
        if not ok_syn:
            retry_code, _ = _ai_fix_source(
                os.path.basename(entry), src,
                (log_text + f"\n\nPrevious attempt failed validation: {syn_err}").strip())
            if retry_code and _syntax_check_source(entry, retry_code)[0]:
                new_code = retry_code
            else:
                new_code = None
                note = f"syntax check failed: {syn_err}"
    if new_code:
        try:
            _backup_source(entry)
            with open(entry, "w", encoding="utf-8") as fh:
                fh.write(new_code)
            lines.append(f"🤖 Fix applied ({note}) → {os.path.basename(entry)}")
        except Exception as e:
            return False, [f"❌ Fixed code save nahi hua: {e}"]
        try:
            with open(_log_path(file_id), "ab") as fh:
                fh.write(f"\n[autofix] fix applied ({note})\n".encode())
        except Exception:
            pass
    else:
        lines.append(f"🤖 Code fix skip — {note or 'koi fixable error nahi mila'}")

    # 3) deps after fix + run
    try:
        work_dir = row["work_dir"] or _file_dir(file_id)
        if ext == ".py":
            for n in auto_install_deps(file_id, work_dir):
                lines.append("📦 " + n)
    except Exception:
        pass
    try:
        stop_hosted_process(file_id)
    except Exception:
        pass
    started, msg = start_hosted_process(file_id, entry)
    if started:
        lines.append("🟢 " + msg.replace("\n", " ")[:150])
        return True, lines
    lines.append("⚠️ " + (msg.split("\n")[0] or "run failed")[:220])
    return False, lines


def ensure_python_env(file_id, work_dir):
    exe = _venv_python(file_id)
    notes = []
    if exe is None:
        venv_dir = os.path.join(_file_dir(file_id), "venv")
        try:
            # --system-site-packages: host ke ready packages inherit -> install fast
            res = subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", venv_dir],
                                 capture_output=True, text=True, timeout=300)
            if res.returncode != 0:
                res = subprocess.run([sys.executable, "-m", "venv", venv_dir],
                                     capture_output=True, text=True, timeout=300)
            exe = _venv_python(file_id)
            if res.returncode != 0:
                notes.append("venv not available, using system python")
                exe = None
        except Exception as e:
            notes.append(f"venv not available ({e}), using system python")
            exe = None
    py = exe or _venv_python(file_id) or sys.executable
    req = os.path.join(work_dir, "requirements.txt")
    if os.path.isfile(req):
        ok, out = pip_install(["-r", "requirements.txt"], py)
        _FREEZE_CACHE.pop(py, None)
        notes.append("requirements.txt installed" if ok else f"requirements failed: {out[-300:]}")
    # ✅ AUTO-INSTALL: file ke `import` statements padh ke missing packages khud install
    notes.extend(auto_install_deps(file_id, work_dir, py))
    return py, notes

def ensure_node_deps(work_dir):
    pkg = os.path.join(work_dir, "package.json")
    if not os.path.isfile(pkg):
        return []
    npm = shutil.which("npm")
    if not npm:
        return ["package.json found but npm is not installed"]
    try:
        res = subprocess.run([npm, "install", "--no-audit", "--no-fund", "--loglevel=error"],
                             cwd=work_dir, capture_output=True, text=True, timeout=DEP_INSTALL_TIMEOUT)
    except subprocess.TimeoutExpired:
        return ["npm install timed out"]
    except Exception as e:
        return [f"npm install failed: {e}"]
    if res.returncode == 0:
        return ["npm dependencies installed"]
    return [f"npm install failed: {(((res.stderr or '') + (res.stdout or ''))[-250:])}"]

def _html_port(file_id):
    try:
        return 8100 + int(file_id) % 800
    except Exception:
        return 8100

def build_command(entry_path, file_id):
    ext = os.path.splitext(entry_path)[1].lower()
    cwd = os.path.dirname(entry_path)
    name = os.path.basename(entry_path)
    if ext == ".py":
        return [_venv_python(file_id) or sys.executable, "-u", name], cwd
    if ext in (".js", ".mjs", ".cjs"):
        node = shutil.which("node")
        if not node:
            raise ValueError("Node.js is not installed on this server")
        return [node, name], cwd
    if ext in (".ts", ".mts"):
        tsx = shutil.which("tsx")
        node = shutil.which("node")
        npx = shutil.which("npx")
        if tsx:
            return [tsx, name], cwd
        if node:
            return [node, "--experimental-strip-types", name], cwd
        if npx:
            return [npx, "--yes", "tsx", name], cwd
        raise ValueError("TypeScript runner (node/npx) is not installed")
    if ext == ".php":
        php = shutil.which("php")
        if not php:
            raise ValueError("PHP is not installed on this server")
        return [php, "-d", "display_errors=1", name], cwd
    if ext in (".sh", ".bash", ".zsh"):
        shell = shutil.which("zsh" if ext == ".zsh" else "bash") or shutil.which("sh")
        if not shell:
            raise ValueError("shell interpreter not found")
        return [shell, name], cwd
    if ext in (".pl", ".pm"):
        perl = shutil.which("perl")
        if not perl:
            raise ValueError("perl is not installed on this server")
        return [perl, name], cwd
    if ext == ".rb":
        ruby = shutil.which("ruby")
        if not ruby:
            raise ValueError("ruby is not installed on this server")
        return [ruby, name], cwd
    if ext == ".lua":
        lua = shutil.which("lua") or shutil.which("lua5.4") or shutil.which("luajit")
        if not lua:
            raise ValueError("lua is not installed on this server")
        return [lua, name], cwd
    if ext == ".go":
        go = shutil.which("go")
        if not go:
            raise ValueError("Go is not installed on this server")
        return [go, "run", name], cwd
    if ext == ".java":
        java = shutil.which("java")
        if not java:
            raise ValueError("Java is not installed on this server")
        return [java, name], cwd
    if ext in (".c", ".cpp", ".cc", ".cxx"):
        cc = shutil.which("gcc" if ext == ".c" else "g++")
        if not cc:
            raise ValueError("C/C++ compiler is not installed on this server")
        out_bin = os.path.join(cwd, "app_bin")
        comp = subprocess.run([cc, "-O2", "-o", out_bin, name], cwd=cwd,
                              capture_output=True, text=True, timeout=300)
        if comp.returncode != 0:
            raise ValueError(f"compile failed: {(((comp.stderr or '') + (comp.stdout or ''))[-300:])}")
        return [out_bin], cwd
    if ext == ".rs":
        rustc = shutil.which("rustc")
        if not rustc:
            raise ValueError("rustc is not installed on this server")
        out_bin = os.path.join(cwd, "app_bin")
        comp = subprocess.run([rustc, "-O", "-o", out_bin, name], cwd=cwd,
                              capture_output=True, text=True, timeout=300)
        if comp.returncode != 0:
            raise ValueError(f"compile failed: {(((comp.stderr or '') + (comp.stdout or ''))[-300:])}")
        return [out_bin], cwd
    if ext in (".html", ".htm"):
        return [_venv_python(file_id) or sys.executable, "-u", "-m", "http.server",
                str(_html_port(file_id)), "--bind", "0.0.0.0"], cwd
    shebang = _shebang_argv(entry_path)
    if shebang:
        return shebang, cwd
    try:
        os.chmod(entry_path, os.stat(entry_path).st_mode | 0o700)
        return [entry_path], cwd
    except Exception:
        raise ValueError(f"no runner for '{ext or 'no extension'}' (file is not executable)")

# ---- start / stop / monitor ---------------------------------------------
def _rotate_log(path):
    try:
        if os.path.exists(path) and os.path.getsize(path) > LOG_MAX_BYTES:
            shutil.move(path, path + ".old")
    except OSError:
        pass

def _watch_process(file_id, proc):
    code = proc.wait()
    with PROC_LOCK:
        if RUNNING_PROCESSES.get(file_id) is proc:
            RUNNING_PROCESSES.pop(file_id, None)
    try:
        mark_file_exit(file_id, code)
        set_file_status(file_id, "stopped" if code == 0 else "error")
    except Exception as e:
        logger.warning("watcher db update failed for %s: %s", file_id, e)

def start_hosted_process(file_id, entry_path):
    entry_path = os.path.abspath(entry_path)
    if not os.path.isfile(entry_path):
        return False, "❌ Entry file not found."
    with PROC_LOCK:
        existing = RUNNING_PROCESSES.get(file_id)
        if existing is not None and existing.poll() is None:
            return False, "⚠️ Already running."
    log_path = _log_path(file_id)
    ext = os.path.splitext(entry_path)[1].lower()
    for attempt in range(2):
        try:
            argv, cwd = build_command(entry_path, file_id)
        except ValueError as e:
            set_file_status(file_id, "error")
            return False, f"❌ {e}"
        _rotate_log(log_path)
        try:
            log_fh = open(log_path, "ab", buffering=0)
            log_fh.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} start: {' '.join(argv)} =====\n".encode())
        except Exception as e:
            return False, f"❌ Cannot open log: {e}"
        try:
            proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                    stdout=log_fh, stderr=subprocess.STDOUT,
                                    start_new_session=True)
        except Exception as e:
            set_file_status(file_id, "error")
            return False, f"❌ Failed to start: {e}"
        finally:
            try:
                log_fh.close()
            except Exception:
                pass
        time.sleep(1.6)
        if proc.poll() is None:
            with PROC_LOCK:
                RUNNING_PROCESSES[file_id] = proc
            set_file_entry(file_id, entry_path)
            set_file_status(file_id, "running")
            threading.Thread(target=_watch_process, args=(file_id, proc), daemon=True).start()
            return True, ("🟢 Started — missing packages khud install ho gaye the." if attempt
                          else "🟢 Started.")
        tail = read_hosted_logs(file_id, 1200)
        code = proc.returncode
        mark_file_exit(file_id, code)
        if code == 0:
            set_file_status(file_id, "stopped")
            return True, f"✅ Chal gaya aur finish ho gaya (exit 0).\n\n{tail}"
        # ✅ AUTO-REPAIR: traceback se missing/galat package pakdo, install karo, dobara chalao
        if attempt == 0 and ext == ".py":
            actions = repair_python_deps(file_id, tail)
            if actions:
                continue
        set_file_status(file_id, "error")
        return False, f"❌ Crashed right away (exit {code}).\n\n{tail}"
    set_file_status(file_id, "error")
    return False, "❌ Crashed right away (auto-install ke baad bhi)."

def stop_hosted_process(file_id):
    with PROC_LOCK:
        proc = RUNNING_PROCESSES.get(file_id)
    if proc is None or proc.poll() is not None:
        with PROC_LOCK:
            RUNNING_PROCESSES.pop(file_id, None)
        set_file_status(file_id, "stopped")
        return False, "⚠️ Not running."
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    with PROC_LOCK:
        if RUNNING_PROCESSES.get(file_id) is proc:
            RUNNING_PROCESSES.pop(file_id, None)
    set_file_status(file_id, "stopped")
    return True, "⏹️ Stopped."

def is_running(file_id):
    with PROC_LOCK:
        proc = RUNNING_PROCESSES.get(file_id)
    return bool(proc is not None and proc.poll() is None)

def read_hosted_logs(file_id, max_chars=3000):
    path = _log_path(file_id)
    if not os.path.exists(path):
        return "No logs yet."
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_chars * 4))
            data = f.read()
    except OSError as e:
        return f"Cannot read logs: {e}"
    text = data.decode("utf-8", errors="replace")
    return text[-max_chars:] if text.strip() else "No output yet."

def prepare_workspace(file_id, local_path):
    """archive extract + deps install + entry detect (blocking — thread me chalao)."""
    notes = []
    work_dir = _file_dir(file_id)
    entry = local_path
    if _is_archive(local_path):
        extract_dir = os.path.join(work_dir, "src")
        if os.path.isdir(extract_dir):
            shutil.rmtree(extract_dir, ignore_errors=True)
        kind = extract_archive(local_path, extract_dir)
        work_dir = _strip_single_root(extract_dir)
        notes.append(f"{kind} extracted")
        entry = detect_entry(work_dir)
        if entry is None:
            raise ValueError("project ke andar koi runnable file nahi mili")
    ext = os.path.splitext(entry)[1].lower()
    if ext == ".py":
        _, py_notes = ensure_python_env(file_id, work_dir)
        notes.extend(py_notes)
    elif ext in (".js", ".mjs", ".cjs", ".ts", ".mts"):
        notes.extend(ensure_node_deps(work_dir))
    elif ext == ".php" and os.path.isfile(os.path.join(work_dir, "composer.json")):
        composer = shutil.which("composer")
        if composer:
            try:
                res = subprocess.run([composer, "install", "--no-interaction", "--no-progress"],
                                     cwd=work_dir, capture_output=True, text=True, timeout=DEP_INSTALL_TIMEOUT)
                notes.append("composer dependencies installed" if res.returncode == 0
                             else f"composer failed: {(((res.stderr or '') + (res.stdout or ''))[-200:])}")
            except Exception as e:
                notes.append(f"composer failed: {e}")
    if ext != ".py" and os.path.isfile(os.path.join(work_dir, "requirements.txt")):
        _, py_notes = ensure_python_env(file_id, work_dir)
        notes.extend(py_notes)
    set_file_entry(file_id, entry)
    return work_dir, entry, notes

# ==========================================================================
# HANDLERS
# ==========================================================================

WELCOME_IMAGE = "https://files.catbox.moe/guymby.png"

DISCLAIMER_HI = """⚠️ VPS Hosting Disclaimer & Policy

हमारी VPS Hosting Service का उपयोग करने से पहले कृपया सभी नियम और शर्तों को ध्यान से पढ़ें।

1. No Refund Policy — एक बार VPS Hosting खरीदने के बाद कोई Refund नहीं दिया जाएगा।
2. Prohibited Content — Malware, Virus, Phishing, Scam, या किसी भी हानिकारक Code/Website को Host करना मना है।
3. Suspension Policy — गलत उपयोग पाए जाने पर बिना सूचना के Hosting Suspend/Terminate की जा सकती है।
4. User Responsibility — Hosted content की पूरी जिम्मेदारी User की है, वह Legal और Safe होना चाहिए।
5. Allowed Usage — Website, Bot, Application, Database Hosting और अन्य Legal Services।
6. Security & Abuse — Abuse, Unauthorized Access या अन्य Users को नुकसान पहुँचाना पूरी तरह प्रतिबंधित है।

धन्यवाद ❤️"""

DISCLAIMER_EN = """⚠️ VPS Hosting Disclaimer & Policy

Please read all terms and conditions carefully before using our VPS Hosting Service.

1. No Refund Policy — once VPS Hosting is purchased, no refund will be issued.
2. Prohibited Content — hosting malware, viruses, phishing, scam, or any harmful code/website is forbidden.
3. Suspension Policy — misuse may result in suspension/termination without notice.
4. User Responsibility — the user is fully responsible for all hosted content.
5. Allowed Usage — website, bot, application, database hosting and other legal services.
6. Security & Abuse — abuse, unauthorized access, or harm to other users is strictly prohibited.

Thank you ❤️"""

UPLOAD_PROMPT = (
    "╭━━━━━━━━━━━━━━━━━━━━╮\n"
    "   📤  𝐔𝐏𝐋𝐎𝐀𝐃 𝐀 𝐅𝐈𝐋𝐄\n"
    "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "📁  Send any code file — .py .js .ts .php .sh .go .java .c .cpp\n"
    "     ya poora ZIP project bhi chalega.\n\n"
    "⚡  Dependencies khud install hongi aur code auto-run hoga.\n"
    "🛡️  Admin approve karte hi file 𝐌𝐲 𝐅𝐢𝐥𝐞𝐬 me aa jayegi.\n"
    "🤖  Error aaye to ek tap me 𝐀𝐮𝐭𝐨𝐅𝐢𝐱 & 𝐑𝐮𝐧.\n\n"
    "👇  File bhejo — baaki hum sambhal lenge."
)

async def start_cmd(update, context):
    user = update.effective_user
    is_new = upsert_user(user.id, user.username or "", user.first_name or "")
    if is_banned(user.id):
        await reply_premium(update.message, "🚫 You have been banned from using this bot.")
        return
    if is_maintenance() and not is_admin(user.id):
        await reply_premium(update.message, "🛠️ Bot is under maintenance. Please check back later.")
        return
    if is_new:
        try:
            await context.bot.send_message(BACKUP_CHANNEL_ID,
                f"🆕 New user\n👤 {user.first_name}\n🆔 {user.id}\n🔗 @{user.username or 'none'}")
        except Exception:
            pass
    caption = (
        f"╭━━━━━━━━━━━━━━━━━━━━╮\n"
        f"   👋  𝐇𝐄𝐘, {user.first_name}\n"
        f"╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"🔥  𝐖𝐄𝐋𝐂𝐎𝐌𝐄 𝐓𝐎 𝐑𝐃𝐗 𝐇𝐎𝐒𝐓𝐈𝐍𝐆 𝐁𝐎𝐓\n\n"
        f"💎  Any code — Python · JS · PHP · Go · C++ · ZIP\n"
        f"⚡  One-tap Run · Stop · Restart · Logs\n"
        f"🤖  AI AutoFix — error aaye to ek tap me fix & run\n"
        f"🛡️  Admin-approved files · safe & clean\n\n"
        f"👇  Menu se shuru karo."
    )
    text, entities = render_premium(caption)
    kb = main_reply_menu(is_admin(user.id))
    try:
        sent = await context.bot.send_photo(chat_id=update.effective_chat.id, photo=WELCOME_IMAGE,
                                            caption=text, caption_entities=entities, reply_markup=kb)
    except Exception:
        sent = await context.bot.send_message(chat_id=update.effective_chat.id, text=text,
                                              entities=entities, reply_markup=kb)
    context.user_data["main_message_id"] = sent.message_id

async def upload_prompt_cmd(update, context):
    await reply_premium(update.message, UPLOAD_PROMPT)

async def profile_cmd(update, context):
    tg_user = update.effective_user
    user = get_user(tg_user.id)
    if user is None:
        upsert_user(tg_user.id, tg_user.username or "", tg_user.first_name or "")
        user = get_user(tg_user.id)
    premium_active = user["premium_until"] > int(time.time())
    premium_str = f"Active — expires in {human_time_left(user['premium_until'])}" if premium_active else "Not Active"
    file_count = count_user_hosted_files(user["user_id"])
    text = (
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        "   👤  𝐌𝐘 𝐏𝐑𝐎𝐅𝐈𝐋𝐄\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"👤  Name      : {tg_user.first_name}\n"
        f"🆔  User ID   : {user['user_id']}\n"
        f"💰  Premium   : {premium_str}\n"
        f"📁  My Files  : {file_count}\n\n"
        "👇  Premium plans dekhne ke liye button dabao."
    )
    rendered, entities = render_premium(text)
    await update.message.reply_text(rendered, entities=entities, reply_markup=profile_inline())

PLANS_TEXT = (
    "╭━━━━━━━━━━━━━━━━━━━━╮\n"
    "   👑  𝐏𝐑𝐄𝐌𝐈𝐔𝐌 𝐏𝐋𝐀𝐍𝐒\n"
    "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "💎  Unlimited files · No expiry · Priority hosting\n"
    "⚡  Fast setup · Premium support\n"
    "🔒  Secure payment · Admin verified\n\n"
    "👇  Apna plan choose karo."
)

async def plans_cmd(update, context):
    text, entities = render_premium(PLANS_TEXT)
    await update.message.reply_text(text, entities=entities, reply_markup=plans_inline())

async def show_plans_callback(update, context):
    query = update.callback_query
    await query.answer()
    text, entities = render_premium(PLANS_TEXT)
    await safe_edit_text(query, text, entities=entities, reply_markup=plans_inline())

async def back_main_callback(update, context):
    query = update.callback_query
    await query.answer()
    user = update.effective_user
    await safe_edit_text(query, "🏠 Main Menu")
    await context.bot.send_message(update.effective_chat.id, "👇 Use the menu below to continue.",
                                    reply_markup=main_reply_menu(is_admin(user.id)))

# ---- payment ----
AWAITING_SCREENSHOT = "awaiting_screenshot"
AWAITING_REDEEM_KEY = "awaiting_redeem_key"

async def buy_plan_callback(update, context):
    query = update.callback_query
    await query.answer()
    _, days, price = query.data.split(":")
    days, price = int(days), int(price)
    qr_file_id = get_setting("qr_file_id")
    context.user_data[AWAITING_SCREENSHOT] = {"days": days, "price": price}
    caption = (
        "📲 𝐒ᴄᴀɴ 𝐓ʜᴇ 𝐐𝐑 𝐂ᴏᴅᴇ\n"
        f"💰 𝐏𝐚𝐲 𝐄𝐱𝐚𝐜𝐭𝐥𝐲 ₹{price}\n\n"
        "📸 𝐏𝐚𝐲𝐦𝐞𝐧𝐭 𝐊𝐞 𝐁𝐚𝐚𝐝 𝐒𝐜𝐫𝐞𝐞𝐧𝐬𝐡𝐨𝐭 𝐒𝐞𝐧𝐝 𝐊𝐚𝐫𝐨\n\n"
        "⏳ 𝐀𝐝𝐦𝐢𝐧 𝐕𝐞𝐫𝐢𝐟𝐲 𝐊𝐚𝐫𝐞𝐠𝐚."
    )
    text, entities = render_premium(caption)
    if qr_file_id:
        await context.bot.send_photo(update.effective_chat.id, qr_file_id, caption=text, caption_entities=entities)
    else:
        await context.bot.send_message(update.effective_chat.id,
            "⚠️ Admin has not uploaded a QR code yet. Please use /redeem with a key, or contact support.\n\n" + text,
            entities=entities)

async def maybe_handle_screenshot(update, context):
    pending = context.user_data.get(AWAITING_SCREENSHOT)
    if not pending or not update.message.photo:
        return False
    user = update.effective_user
    file_id = update.message.photo[-1].file_id
    payment_id = create_payment(user.id, pending["days"], pending["price"], file_id)
    del context.user_data[AWAITING_SCREENSHOT]
    caption = (f"🧾 New Payment Screenshot\n\n👤 {user.first_name}\n🆔 {user.id}\n"
               f"📦 Plan: {pending['days']} Days\n💰 Amount: ₹{pending['price']}")
    for admin in list_admins():
        try:
            await context.bot.send_photo(admin["user_id"], file_id, caption=caption,
                                          reply_markup=payment_admin_inline(payment_id))
        except Exception:
            pass
    await reply_premium(update.message, "✅ Screenshot received. Pending admin verification.")
    return True

async def payment_approve_callback(update, context):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.answer("Admins only.", show_alert=True)
        return
    payment_id = int(query.data.split(":")[1])
    payment = get_payment(payment_id)
    if payment is None or payment["status"] != "pending":
        await safe_edit_caption(query, "⚠️ Already processed.")
        return
    set_payment_status(payment_id, "approved")
    grant_premium_days(payment["user_id"], payment["plan_days"])
    await safe_edit_caption(query, query.message.caption + "\n\n✅ APPROVED")
    try:
        await context.bot.send_message(payment["user_id"], f"✅ Your {payment['plan_days']}-day plan is active!")
    except Exception:
        pass

async def payment_reject_callback(update, context):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.answer("Admins only.", show_alert=True)
        return
    payment_id = int(query.data.split(":")[1])
    payment = get_payment(payment_id)
    if payment is None or payment["status"] != "pending":
        await safe_edit_caption(query, "⚠️ Already processed.")
        return
    set_payment_status(payment_id, "rejected")
    await safe_edit_caption(query, query.message.caption + "\n\n❌ REJECTED")
    try:
        await context.bot.send_message(payment["user_id"], "❌ Payment rejected — screenshot not verified.")
    except Exception:
        pass

async def redeem_cmd(update, context):
    if context.args:
        await _do_redeem(update, context, context.args[0])
        return
    context.user_data[AWAITING_REDEEM_KEY] = True
    await reply_premium(update.message, "🔑 Send the 12-digit redeem key now.")

async def maybe_handle_redeem_text(update, context):
    if not context.user_data.get(AWAITING_REDEEM_KEY):
        return False
    del context.user_data[AWAITING_REDEEM_KEY]
    await _do_redeem(update, context, update.message.text.strip())
    return True

async def _do_redeem(update, context, code):
    user = update.effective_user
    success, reason = redeem_key(code, user.id)
    if success:
        await reply_premium(update.message, "✅ Key redeemed! Premium activated.")
    elif reason == "used":
        await reply_premium(update.message, "❌ Key already used.")
    elif reason == "blocked":
        await reply_premium(update.message, "❌ Key blocked by admin.")
    else:
        await reply_premium(update.message, "❌ Invalid key.")

# ---- files ----
async def maybe_handle_file_upload(update, context):
    if not update.message.document:
        return False
    user = update.effective_user
    if is_banned(user.id):
        return True
    doc = update.message.document
    name = doc.file_name or "file"
    size = doc.file_size or 0
    if size > MAX_UPLOAD_BYTES:
        await update.message.reply_text(
            f"❌ File too big ({size // (1024*1024)} MB). Limit: {MAX_UPLOAD_BYTES // (1024*1024)} MB.")
        return True

    premium = is_premium(user.id)
    if not premium:
        u = get_user(user.id)
        if u and u["free_file_used"] and count_user_hosted_files(user.id) > 0:
            await update.message.reply_text("❌ Free users may host only 1 file. Buy premium.")
            return True
        expires_at = int(time.time()) + FREE_FILE_LIFETIME_HOURS * 3600
    else:
        expires_at = 0  # premium: no forced expiry

    file_row_id = add_file(user.id, name, doc.file_id, expires_at)
    if not premium:
        mark_free_file_used(user.id)

    if is_auto_approve(user.id):
        set_file_status(file_row_id, "approved")
        await update.message.reply_text("⚡ Auto-approve ON — file turant host ho rahi hai…")
        row = get_file(file_row_id)
        try:
            await _prepare_and_start(context, file_row_id, row)
        except Exception as e:
            set_file_status(file_row_id, "error")
            await update.message.reply_text(f"❌ Prepare failed: {e}")
            return True
        fresh = get_file(file_row_id)
        state = "🟢 running" if is_running(file_row_id) else f"status: {fresh['status']}"
        await update.message.reply_text(f"✅ Hosted — {state}\n📄 {os.path.basename(fresh['entry_file'] or name)}")
        return True

    kind = "ZIP / project" if _is_archive(name) else (os.path.splitext(name)[1].lstrip(".").upper() or "file")
    caption = (
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        "   🧾  𝐍𝐄𝐖  𝐅𝐈𝐋𝐄  𝐔𝐏𝐋𝐎𝐀𝐃\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"👤  User     : {user.first_name}\n"
        f"🆔  User ID  : {user.id}\n"
        f"📄  File     : {name}\n"
        f"🧩  Type     : {kind}\n"
        f"💎  Premium  : {'Yes' if premium else 'No'}\n"
        f"🆔  File ID  : #{file_row_id}\n\n"
        "👇  Approve karne ke baad hi user ki 𝐌𝐲 𝐅𝐢𝐥𝐞𝐬 me dikhegi."
    )
    for admin in list_admins():
        try:
            await context.bot.forward_message(admin["user_id"], update.effective_chat.id, update.message.message_id)
            await context.bot.send_message(admin["user_id"], caption,
                                           reply_markup=file_review_admin_inline(file_row_id))
        except Exception:
            pass
    await reply_premium(update.message,
        "✅ 𝐅𝐈𝐋𝐄  𝐑𝐄𝐂𝐄𝐈𝐕𝐄𝐃\n\n"
        f"📄  {name}\n"
        f"🆔  File ID: #{file_row_id}\n"
        "⏳  Admin approval ka wait hai.\n\n"
        "🛡️  Approve hone ke baad file 𝐌𝐲 𝐅𝐢𝐥𝐞𝐬 me dikhegi —\n"
        "     tab Run · Stop · Restart · Logs · AutoFix sab available honge.")
    return True


async def _prepare_and_start(context, file_id, file_row, on_note=None):
    """download -> extract/prepare -> start. Blocking parts thread me."""
    local_path = await download_hosted_file(context, file_row)
    _, entry, notes = await asyncio.to_thread(prepare_workspace, file_id, local_path)
    if on_note:
        await on_note(notes, entry)
    started, msg = await asyncio.to_thread(start_hosted_process, file_id, entry)
    return started, msg, notes, entry


async def file_approve_callback(update, context):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.answer("Admins only.", show_alert=True)
        return
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["status"] != "pending_review":
        await safe_edit_text(query, "⚠️ Already processed.")
        return
    set_file_status(file_id, "approved")
    base_text = (query.message.text or "🧾 File review")
    await safe_edit_text(query, base_text + "\n\n⏳ Preparing project (deps install ho rahe hain)…")
    try:
        started, start_msg, notes, entry = await _prepare_and_start(context, file_id, file_row)
    except Exception as e:
        started, start_msg, notes, entry = False, f"❌ {e}", [], ""
    entry_name = os.path.basename(entry) if entry else file_row["file_name"]
    notes_txt = ("\n" + "\n".join(f"• {n}" for n in notes[:6])) if notes else ""
    status_line = (f"✅ APPROVED — 🟢 RUNNING ({entry_name})" if started
                   else f"✅ APPROVED — {start_msg}")
    fresh_status = (get_file(file_id) or file_row)["status"]
    await safe_edit_text(query, f"{base_text}\n\n{status_line}{notes_txt}"[:3500],
                         reply_markup=file_manage_inline(file_id, fresh_status,
                                                         admin=True,
                                                         running=is_running(file_id)))
    try:
        await context.bot.send_message(
            file_row["user_id"],
            f"✅ Your file '{file_row['file_name']}' has been approved!\n"
            + (f"🟢 Running: {entry_name}" if started else f"⚠️ Could not start: {start_msg}")
            + "\n\n📁 File ab 𝐌𝐲 𝐅𝐢𝐥𝐞𝐬 me dikh rahi hai — Run / Stop / Logs / AutoFix wahan se.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("📁 Open My Files", callback_data="my_files", style="primary"),
                InlineKeyboardButton("📋 Logs", callback_data=f"file_logs:{file_id}", style="primary"),
            ]]))
    except Exception:
        pass


async def file_reject_callback(update, context):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.answer("Admins only.", show_alert=True)
        return
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["status"] != "pending_review":
        await safe_edit_text(query, "⚠️ Already processed.")
        return
    set_file_status(file_id, "rejected")
    await safe_edit_text(query, (query.message.text or "") + "\n\n❌ REJECTED")
    try:
        await context.bot.send_message(file_row["user_id"], f"❌ Your file '{file_row['file_name']}' was rejected.")
    except Exception:
        pass


MY_FILES_EMPTY = (
    "╭━━━━━━━━━━━━━━━━━━━━╮\n"
    "   📁  𝐌𝐘 𝐅𝐈𝐋𝐄𝐒\n"
    "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "📭  No files yet.\n\n"
    "ℹ️  Upload ke baad file tabhi yahan dikhti hai jab\n"
    "     admin approve kar de."
)


def _my_files_header(files):
    running = sum(1 for f in files if f["status"] == "running")
    return (
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        "   📁  𝐌𝐘 𝐅𝐈𝐋𝐄𝐒\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"📄  Total: {len(files)}   ·   🟢 Running: {running}\n\n"
        "👇  File select karo — Run / Stop / Restart / Logs / AutoFix / Download"
    )


async def my_files_cmd(update, context):
    user = update.effective_user
    # ✅ v4: sirf approved files — pending/rejected My Files me nahi aati
    files = list_visible_user_files(user.id)
    if not files:
        await reply_premium(update.message, MY_FILES_EMPTY)
        return
    await reply_premium(update.message, _my_files_header(files), reply_markup=my_files_inline(files))


async def my_files_back_callback(update, context):
    query = update.callback_query
    await query.answer()
    files = list_visible_user_files(update.effective_user.id)
    if not files:
        await safe_edit_text(query, MY_FILES_EMPTY)
        return
    await safe_edit_text(query, _my_files_header(files), reply_markup=my_files_inline(files))


async def noop_callback(update, context):
    await update.callback_query.answer()


def _file_card_text(file_row):
    icon, word = FILE_STATUS_META.get(file_row["status"], ("📄", str(file_row["status"])))
    entry = file_row["entry_file"] or ""
    uploaded = time.strftime("%d %b %Y · %I:%M %p", time.localtime(file_row["uploaded_at"] or 0))
    exp = file_row["expires_at"] or 0
    exp_txt = human_time_left(exp) if exp else "Never (Premium)"
    lines = [
        "╭━━━━━━━━━━━━━━━━━━━━╮",
        "   📄  𝐅𝐈𝐋𝐄  𝐃𝐄𝐓𝐀𝐈𝐋𝐒",
        "╰━━━━━━━━━━━━━━━━━━━━╯",
        "",
        f"📁  Name     : {file_row['file_name']}",
        f"🆔  File ID  : #{file_row['file_id']}",
        f"{icon}  Status   : {word}",
    ]
    if entry:
        lines.append(f"▶️  Entry    : {os.path.basename(entry)}")
    lines.append(f"📅  Uploaded : {uploaded}")
    lines.append(f"⏳  Expiry   : {exp_txt}")
    lines.append("")
    lines.append("🤖  Error aaye to 𝐀𝐮𝐭𝐨𝐅𝐢𝐱 & 𝐑𝐮𝐧 dabao — AI code theek karke chala dega.")
    return "\n".join(lines)


async def file_manage_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None:
        await query.answer("Not found.", show_alert=True)
        return
    is_own = file_row["user_id"] == update.effective_user.id
    is_adm = is_admin(update.effective_user.id)
    if not is_own and not is_adm:
        await query.answer("Not found.", show_alert=True)
        return
    await safe_edit_text(
        query, _file_card_text(file_row),
        reply_markup=file_manage_inline(file_id, file_row["status"], admin=is_adm,
                                        running=is_running(file_id)))


async def file_autofix_callback(update, context):
    query = update.callback_query
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or (file_row["user_id"] != update.effective_user.id
                            and not is_admin(update.effective_user.id)):
        await query.answer("Not found.", show_alert=True)
        return
    await query.answer("🤖 AutoFix started — 40-50s me ready…")
    await safe_edit_text(
        query,
        f"🤖  𝐀𝐮𝐭𝐨𝐅𝐢𝐱  &  𝐑𝐮𝐧\n\n📄  {html_lib.escape(file_row['file_name'])}\n\n"
        "⏳  Error log padh ke AI code theek kar raha hai…\n"
        "     (~40-50 seconds) Thoda ruko.",
        parse_mode="HTML")
    # source ensure — local file missing ho to download
    try:
        local = os.path.join(_file_dir(file_id), os.path.basename(file_row["file_name"] or ""))
        entry = file_row["entry_file"] or ""
        if not (entry and os.path.isfile(entry)) and not os.path.isfile(local):
            lp = await download_hosted_file(context, file_row)
            if not entry:
                await asyncio.to_thread(prepare_workspace, file_id, lp)
    except Exception as e:
        await safe_edit_text(query, f"❌ AutoFix failed: {html_lib.escape(str(e))}", parse_mode="HTML")
        return
    try:
        if file_row["status"] == "pending_review" and is_admin(update.effective_user.id):
            set_file_status(file_id, "approved")
        ok, lines = await asyncio.to_thread(autofix_file, file_id)
    except Exception as e:
        ok, lines = False, [f"❌ AutoFix error: {e}"]
    fresh = get_file(file_id) or file_row
    head = "✅  𝐀𝐮𝐭𝐨𝐅𝐢𝐱  𝐂𝐎𝐌𝐏𝐋𝐄𝐓𝐄" if ok else "⚠️  𝐀𝐮𝐭𝐨𝐅𝐢𝐱  𝐑𝐄𝐒𝐔𝐋𝐓"
    body = "\n".join("• " + l for l in lines[-8:])
    text = f"{head}\n\n📄  {html_lib.escape(fresh['file_name'])}\n{html_lib.escape(body)}"[:3800]
    try:
        await safe_edit_text(
            query, text, parse_mode="HTML",
            reply_markup=file_manage_inline(file_id, fresh["status"],
                                            admin=is_admin(update.effective_user.id),
                                            running=is_running(file_id)))
    except Exception:
        await query.message.reply_text(text, parse_mode="HTML")


async def file_download_callback(update, context):
    query = update.callback_query
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    await query.answer("📥 File bhej raha hoon…")
    local = ""
    entry = file_row["entry_file"] or ""
    if entry and os.path.isfile(entry):
        local = entry
    if not local:
        cand = os.path.join(_file_dir(file_id), os.path.basename(file_row["file_name"] or ""))
        if os.path.isfile(cand):
            local = cand
    if not local:
        try:
            local = await download_hosted_file(context, file_row)
        except Exception as e:
            await query.message.reply_text(f"❌ Download failed: {e}")
            return
    try:
        with open(local, "rb") as fh:
            await query.message.reply_document(
                document=fh, filename=os.path.basename(local),
                caption=f"📥  {file_row['file_name']}\n🆔  File ID: #{file_id}")
    except Exception as e:
        await query.message.reply_text(f"❌ Download failed: {e}")


async def _ensure_and_start(context, file_id, file_row):
    local_path = await download_hosted_file(context, file_row)
    entry = file_row["entry_file"] or ""
    if not entry or not os.path.exists(entry):
        _, entry, _notes = await asyncio.to_thread(prepare_workspace, file_id, local_path)
    return await asyncio.to_thread(start_hosted_process, file_id, entry)


async def file_run_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    if file_row["status"] not in ("approved", "stopped", "error", "running"):
        await query.answer("File not approved yet.", show_alert=True)
        return
    await query.answer("⏳ Starting…")
    try:
        started, msg = await _ensure_and_start(context, file_id, file_row)
    except Exception as e:
        started, msg = False, f"❌ {e}"
    if not started:
        set_file_status(file_id, "error")
    await safe_edit_text(
        query, f"📄 {file_row['file_name']}\n{msg}",
        reply_markup=file_manage_inline(file_id, get_file(file_id)["status"],
                                        admin=is_admin(update.effective_user.id),
                                        running=is_running(file_id)))


async def file_stop_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    _, msg = stop_hosted_process(file_id)
    await query.answer(msg, show_alert=True)
    await safe_edit_text(query, f"📄 {file_row['file_name']}\n⏹️ Status: stopped",
                         reply_markup=file_manage_inline(file_id, "stopped",
                                                         admin=is_admin(update.effective_user.id)))


async def file_restart_callback(update, context):
    query = update.callback_query
    await query.answer("⏳ Restarting…")
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    await asyncio.to_thread(stop_hosted_process, file_id)
    try:
        started, msg = await _ensure_and_start(context, file_id, file_row)
    except Exception as e:
        started, msg = False, f"❌ {e}"
    if not started:
        set_file_status(file_id, "error")
    await safe_edit_text(
        query, f"📄 {file_row['file_name']}\n{msg}",
        reply_markup=file_manage_inline(file_id, get_file(file_id)["status"],
                                        admin=is_admin(update.effective_user.id),
                                        running=is_running(file_id)))


async def file_logs_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    logs = read_hosted_logs(file_id, 3200)
    safe = html_lib.escape(logs[-3200:])
    await query.message.reply_text(f"📋 Logs — {html_lib.escape(file_row['file_name'])}\n\n<pre>{safe}</pre>",
                                   parse_mode="HTML")


AWAIT_PKG_NAME = "await_pkg_name"


async def file_pkg_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    context.user_data[AWAIT_PKG_NAME] = file_id
    entry = file_row["entry_file"] or file_row["file_name"]
    is_node = entry.lower().endswith((".js", ".mjs", ".cjs", ".ts", ".mts"))
    hint = "axios / express / telegraf" if is_node else "python-telegram-bot / requests / pandas"
    await query.message.reply_text(
        f"⚙️ Install Package\n\n📄 File: {file_row['file_name']}\n"
        f"📦 Manager: {'npm' if is_node else 'pip'}\n\n"
        f"Send package name — bulk bhi chalega:\n"
        f"`{hint}`\n"
        f"ya ek saath: `telegram, telebot, requests, pillow`\n\n"
        f"✅ Aliases auto-fix (telegram → python-telegram-bot)\n"
        f"✅ Pehle se installed ho to skip (fast)\n\n/cancel to abort.",
        parse_mode="Markdown")


async def file_delete_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    await asyncio.to_thread(stop_hosted_process, file_id)
    shutil.rmtree(_file_dir(file_id), ignore_errors=True)
    delete_file(file_id)
    if not is_premium(update.effective_user.id):
        reset_free_file_used(update.effective_user.id)
    await query.answer("🗑️ File deleted.", show_alert=True)
    files = list_visible_user_files(update.effective_user.id)
    if not files:
        await safe_edit_text(query, MY_FILES_EMPTY)
    else:
        await safe_edit_text(query, _my_files_header(files), reply_markup=my_files_inline(files))


# ---- contact ----
AWAITING_CONTACT = "awaiting_contact_message"
AWAITING_ADMIN_REPLY = "awaiting_admin_reply_to"

async def contact_cmd(update, context):
    context.user_data[AWAITING_CONTACT] = True
    await update.message.reply_text("📞 Send your message now — text, photo, video, or file.")

async def maybe_handle_contact_message(update, context):
    if not context.user_data.get(AWAITING_CONTACT):
        return False
    del context.user_data[AWAITING_CONTACT]
    user = update.effective_user
    header = f"📩 New Contact Message\n👤 {user.first_name}\n🆔 {user.id}\n🔗 @{user.username or 'none'}"
    for admin in list_admins():
        try:
            await context.bot.send_message(admin["user_id"], header)
            await context.bot.forward_message(admin["user_id"], update.effective_chat.id, update.message.message_id)
            await context.bot.send_message(admin["user_id"], "Tap below to reply.",
                                            reply_markup=contact_reply_inline(user.id))
        except Exception:
            pass
    await reply_premium(update.message, "✅ Message sent to support.")
    return True

async def contact_reply_callback(update, context):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.answer("Admins only.", show_alert=True)
        return
    target_user_id = int(query.data.split(":")[1])
    context.user_data[AWAITING_ADMIN_REPLY] = target_user_id
    await reply_premium(query.message, f"✍️ Send your reply for user {target_user_id} now.")

async def maybe_handle_admin_reply(update, context):
    target = context.user_data.get(AWAITING_ADMIN_REPLY)
    if not target or not is_admin(update.effective_user.id):
        return False
    del context.user_data[AWAITING_ADMIN_REPLY]
    try:
        if update.message.text:
            await send_premium(context.bot, target,
                               f"📩 Message from admin:\n\n{update.message.text}")
        else:
            await context.bot.copy_message(target, update.effective_chat.id, update.message.message_id)
        await reply_premium(update.message, "✅ Reply sent.")
    except Exception:
        await reply_premium(update.message, "❌ Could not deliver.")
    return True

# ---- admin ----
AWAIT_ADD_ADMIN = "await_add_admin"
AWAIT_PREMIUM_TARGET = "await_premium_target"
AWAIT_GEN_KEY = "await_gen_key"
AWAIT_BLOCK_KEY = "await_block_key"
AWAIT_QR = "await_qr"
AWAIT_HOW_TO_USE = "await_how_to_use"
AWAIT_BAN = "await_ban"
AWAIT_BYPASS = "await_bypass"
AWAIT_BROADCAST = "await_broadcast"

def _admin_only(update):
    return is_admin(update.effective_user.id)

async def admin_panel_cmd(update, context):
    if not _admin_only(update):
        return
    await reply_premium(update.message, "🛡️ Admin Panel", reply_markup=admin_reply_menu())

async def back_to_main_reply(update, context):
    await reply_premium(update.message, "🏠 Main Menu",
                         reply_markup=main_reply_menu(is_admin(update.effective_user.id)))

async def manage_admin_cmd(update, context):
    if not _admin_only(update):
        return
    admins = list_admins()
    text = "👑 Manage Admins\n\n" + "\n".join(f"• {a['user_id']}" for a in admins)
    await update.message.reply_text(text, reply_markup=manage_admin_inline(admins, OWNER_ID))

async def admin_add_callback(update, context):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        return
    context.user_data[AWAIT_ADD_ADMIN] = True
    await reply_premium(query.message, "Send the numeric user ID to add as admin.")

async def admin_remove_callback(update, context):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        return
    target = int(query.data.split(":")[1])
    if remove_admin(target):
        await query.answer("Removed.")
        admins = list_admins()
        text = "👑 Manage Admins\n\n" + "\n".join(f"• {a['user_id']}" for a in admins)
        await safe_edit_text(query, text, reply_markup=manage_admin_inline(admins, OWNER_ID))
    else:
        await query.answer("Cannot remove owner.", show_alert=True)

async def admin_panel_back_callback(update, context):
    query = update.callback_query
    await query.answer()
    await safe_edit_text(query, "🛡️ Admin Panel — use keyboard below.")

async def manage_premium_cmd(update, context):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_PREMIUM_TARGET] = True
    await reply_premium(update.message, "💎 Send: <user_id> <days>")

async def gen_key_cmd(update, context):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_GEN_KEY] = True
    await reply_premium(update.message, "🔑 Send: <days> <devices>")

async def block_key_cmd(update, context):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_BLOCK_KEY] = True
    await reply_premium(update.message, "🚫 Send the 12-digit key to block.")

async def change_qr_cmd(update, context):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_QR] = True
    await reply_premium(update.message, "🖼️ Send the new QR code image now.")

async def change_how_to_use_cmd(update, context):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_HOW_TO_USE] = True
    await reply_premium(update.message, "📖 Send the new How-to-Use content.")

async def how_to_use_cmd(update, context):
    text = get_setting("how_to_use_text")
    file_id = get_setting("how_to_use_file_id")
    if file_id:
        await update.message.reply_video(file_id, caption=text)
    else:
        await update.message.reply_text(text)

async def ban_cmd(update, context):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_BAN] = True
    await reply_premium(update.message, "⛔ Send user ID to ban (or 'unban <id>').")

async def status_cmd(update, context):
    if not _admin_only(update):
        return
    try:
        disk = shutil.disk_usage(HOSTED_FILES_DIR)
        disk_str = f"{disk.free // (1024**3)} GB free / {disk.total // (1024**3)} GB"
    except Exception:
        disk_str = "unknown"
    running = sum(1 for f in list_all_files(500) if is_running(f["file_id"]))
    text = (f"📊 Bot Status\n\n👥 Total Users: {count_users()}\n"
            f"👤 Active Today: {count_dau()} | 7d: {count_active_since(7)}\n"
            f"🆕 New Today: {count_new_today()}\n"
            f"📁 Total Files: {count_all_files()}\n🟢 Running: {running}\n"
            f"💎 Premium Users: {count_premium_users()}\n"
            f"🛠️ Maintenance: {'ON' if is_maintenance() else 'OFF'}\n"
            f"💾 Disk: {disk_str}\n"
            f"🧠 PTB: {_ptb_version_str()}")
    await update.message.reply_text(text)

async def maintenance_cmd(update, context):
    if not _admin_only(update):
        return
    await reply_premium(update.message, "🛠️ Maintenance Mode",
                         reply_markup=maintenance_inline(is_maintenance()))

async def maintenance_on_callback(update, context):
    query = update.callback_query
    await query.answer()
    set_setting("maintenance_mode", "1")
    await safe_edit_text(query, "🛠️ Maintenance Mode", reply_markup=maintenance_inline(True))

async def maintenance_off_callback(update, context):
    query = update.callback_query
    await query.answer()
    set_setting("maintenance_mode", "0")
    await safe_edit_text(query, "🛠️ Maintenance Mode", reply_markup=maintenance_inline(False))

async def bypass_approve_cmd(update, context):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_BYPASS] = True
    await update.message.reply_text(
        "⚡ Bypass / Auto-approve\n\nSend the user ID whose uploads should skip review.\n"
        "• `list` — sab dekho\n• `remove <id>` — off karo")

async def broadcast_cmd(update, context):
    if not is_admin(update.effective_user.id):
        return
    context.user_data[AWAIT_BROADCAST] = True
    await reply_premium(update.message, "📢 Send the content to broadcast now.")

async def maybe_handle_broadcast(update, context):
    if not context.user_data.get(AWAIT_BROADCAST):
        return False
    if not is_admin(update.effective_user.id):
        context.user_data.pop(AWAIT_BROADCAST, None)
        return False
    del context.user_data[AWAIT_BROADCAST]
    msg = update.message
    user_ids = all_user_ids()
    status_msg = await update.message.reply_text(f"📢 Broadcasting to {len(user_ids)} users…")
    sent, failed = 0, 0
    sem = asyncio.Semaphore(12)

    async def _one(uid):
        nonlocal sent, failed
        async with sem:
            try:
                if msg.text:
                    text, entities = render_premium(msg.text)
                    await context.bot.send_message(uid, text, entities=entities)
                elif msg.photo:
                    caption, entities = render_premium(msg.caption or "")
                    await context.bot.send_photo(uid, msg.photo[-1].file_id, caption=caption,
                                                 caption_entities=entities)
                elif msg.video:
                    caption, entities = render_premium(msg.caption or "")
                    await context.bot.send_video(uid, msg.video.file_id, caption=caption,
                                                 caption_entities=entities)
                else:
                    await context.bot.copy_message(uid, update.effective_chat.id, msg.message_id)
                sent += 1
            except Exception:
                failed += 1

    await asyncio.gather(*[_one(uid) for uid in user_ids])
    await status_msg.edit_text(f"📢 Broadcast complete.\n✅ Sent: {sent}\n❌ Failed: {failed}")
    return True


async def maybe_handle_admin_text(update, context):
    """Central dispatcher for all admin text states."""
    ud = context.user_data
    text = (update.message.text or "").strip() if update.message.text else None

    if ud.get(AWAIT_ADD_ADMIN):
        del ud[AWAIT_ADD_ADMIN]
        if text and text.isdigit():
            add_admin(int(text), update.effective_user.id)
            await reply_premium(update.message, f"✅ {text} added as admin.")
        else:
            await reply_premium(update.message, "❌ Invalid user ID.")
        return True

    if ud.get(AWAIT_PREMIUM_TARGET):
        del ud[AWAIT_PREMIUM_TARGET]
        parts = (text or "").split()
        if len(parts) == 2 and all(p.lstrip("-").isdigit() for p in parts):
            uid, days = int(parts[0]), int(parts[1])
            grant_premium_days(uid, days)
            await reply_premium(update.message, f"✅ Premium updated for {uid}.")
            try:
                await send_premium(context.bot, uid, f"💎 {days} days premium granted!\n"
                                                       f"Your files will never expire now.")
            except Exception:
                pass
        else:
            await reply_premium(update.message, "❌ Format: <user_id> <days>")
        return True

    if ud.get(AWAIT_GEN_KEY):
        del ud[AWAIT_GEN_KEY]
        parts = (text or "").split()
        if len(parts) == 2 and all(p.isdigit() for p in parts):
            days, devices = int(parts[0]), int(parts[1])
            code = generate_key(days, devices, update.effective_user.id)
            await reply_premium(update.message, f"🔑 Key generated: `{code}`", parse_mode="Markdown")
        else:
            await reply_premium(update.message, "❌ Format: <days> <devices>")
        return True

    if ud.get(AWAIT_BLOCK_KEY):
        del ud[AWAIT_BLOCK_KEY]
        key = block_key(text or "")
        if key is None:
            await reply_premium(update.message, "❌ Key not found.")
        else:
            await reply_premium(update.message, "🚫 Key blocked.")
        return True

    if ud.get(AWAIT_HOW_TO_USE):
        del ud[AWAIT_HOW_TO_USE]
        if update.message.video:
            set_setting("how_to_use_file_id", update.message.video.file_id)
            set_setting("how_to_use_text", update.message.caption or "")
        else:
            set_setting("how_to_use_text", text or "")
            set_setting("how_to_use_file_id", "")
        await reply_premium(update.message, "✅ How-to-Use updated.")
        return True

    if ud.get(AWAIT_BAN):
        del ud[AWAIT_BAN]
        parts = (text or "").split()
        if len(parts) == 2 and parts[0].lower() == "unban" and parts[1].isdigit():
            set_banned(int(parts[1]), False)
            await reply_premium(update.message, f"✅ {parts[1]} unbanned.")
        elif text and text.isdigit():
            set_banned(int(text), True)
            await reply_premium(update.message, f"✅ {text} banned.")
        else:
            await reply_premium(update.message, "❌ Send a user ID or 'unban <id>'.")
        return True

    if ud.get(AWAIT_BYPASS):
        del ud[AWAIT_BYPASS]
        parts = (text or "").split()
        if not parts:
            await reply_premium(update.message, "❌ Send a user ID, 'list', or 'remove <id>'.")
            return True
        if parts[0].lower() == "list":
            ids = list_auto_approve()
            await reply_premium(update.message,
                                "⚡ Auto-approve users:\n" + ("\n".join(f"• {i}" for i in ids) if ids else "none"))
            return True
        if parts[0].lower() in ("remove", "off", "del") and len(parts) > 1 and parts[1].isdigit():
            set_auto_approve(int(parts[1]), update.effective_user.id, False)
            await reply_premium(update.message, f"✅ Auto-approve OFF for {parts[1]}.")
            return True
        if parts[0].isdigit():
            set_auto_approve(int(parts[0]), update.effective_user.id, True)
            await reply_premium(update.message,
                                f"✅ {parts[0]} ke uploads ab bina review host honge (auto-run).")
            return True
        await reply_premium(update.message, "❌ Format: <user_id> | remove <user_id> | list")
        return True

    if ud.get(AWAIT_QR):
        if update.message.photo:
            del ud[AWAIT_QR]
            set_setting("qr_file_id", update.message.photo[-1].file_id)
            await reply_premium(update.message, "✅ QR code updated.")
            return True
        return False

    return False

async def maybe_handle_pkg_name(update, context):
    """Install Pkg flow — pip (venv) ya npm, timeout + fallbacks ke saath."""
    file_id = context.user_data.get(AWAIT_PKG_NAME)
    if not file_id:
        return False

    text = (update.message.text or "").strip()
    if text and text in MAIN_MENU_ROUTES:
        context.user_data.pop(AWAIT_PKG_NAME, None)
        return False
    context.user_data.pop(AWAIT_PKG_NAME, None)
    if not text or text == "/cancel":
        await reply_premium(update.message, "❌ Package install cancelled.")
        return True
    raw = text.replace("\n", ",").replace(" ", ",")
    specs = [s.strip() for s in raw.split(",") if s.strip()]
    if not specs or not all(all(c.isalnum() or c in "_-.[]=<>!~/:@+" for c in s) for s in specs):
        await reply_premium(update.message, "❌ Invalid package name.")
        return True

    file_row = get_file(file_id)
    if file_row is None:
        await reply_premium(update.message, "❌ File not found.")
        return True
    entry = file_row["entry_file"] or file_row["file_name"]
    is_node = entry.lower().endswith((".js", ".mjs", ".cjs", ".ts", ".mts"))
    work_dir = file_row["work_dir"] or _file_dir(file_id)
    if not is_node:
        # ✅ alias fix: telegram -> python-telegram-bot, telebot -> pyTelegramBotAPI, PIL -> Pillow
        specs = [s for s in dict.fromkeys(normalize_spec(s) for s in specs)]
    label = ", ".join(specs)

    status_msg = await update.message.reply_text(
        f"⏳ Installing {len(specs)} package(s): `{label[:200]}` …\n"
        f"Auto alias + binary wheels — usually fast.", parse_mode="Markdown")

    def _do_install():
        if is_node:
            npm = shutil.which("npm")
            if not npm:
                return -1, "npm is not installed on this server", []
            res = subprocess.run([npm, "install"] + specs + ["--no-audit", "--no-fund", "--loglevel=error"],
                                 cwd=work_dir, capture_output=True, text=True, timeout=DEP_INSTALL_TIMEOUT)
            return res.returncode, ((res.stdout or "") + (res.stderr or "")), []
        py = _venv_python(file_id) or sys.executable
        todo = _missing_packages(py, specs)
        if not todo:
            return 0, "already installed — skip (fast path)", []
        ok, out = fast_pip_install(todo, py)
        return (0 if ok else 1), out, todo

    try:
        returncode, output, _todo = await asyncio.wait_for(asyncio.to_thread(_do_install), timeout=660)
    except asyncio.TimeoutError:
        returncode, output, _todo = -1, "Install timed out.", []

    tail = html_lib.escape((output or "No output.").strip()[-1200:])
    if returncode == 0:
        body = f"✅ Installed: `{label}`\n\n<pre>{tail}</pre>"
    else:
        body = f"❌ Install failed: `{label}` (exit {returncode})\n\n<pre>{tail}</pre>"
    try:
        await status_msg.edit_text(body, parse_mode="HTML")
    except Exception:
        await update.message.reply_text(body[:3900], parse_mode="HTML")
    if returncode == 0 and (file_row["entry_file"] or ""):
        await update.message.reply_text("🔄 Install done. Bot restart ho raha hai taaki import chal jaye.",
                                        parse_mode="Markdown")
        await asyncio.to_thread(stop_hosted_process, file_id)
        started, msg = await asyncio.to_thread(start_hosted_process, file_id, file_row["entry_file"])
        await update.message.reply_text(("🟢 " if started else "⚠️ ") + msg)
    return True


# ---- disclaimer ----
async def disclaimer_cmd(update, context):
    await update.message.reply_text(DISCLAIMER_HI, reply_markup=disclaimer_inline())

async def disclaimer_translate_callback(update, context):
    query = update.callback_query
    await query.answer()
    await safe_edit_text(query, DISCLAIMER_EN, reply_markup=disclaimer_back_only())

# ==========================================================================
# ROUTERS
# ==========================================================================

MAIN_MENU_ROUTES = {
    "Upload a File": upload_prompt_cmd,
    "My Files": my_files_cmd,
    "Profile": profile_cmd,
    "Plans & Packages": plans_cmd,
    "Redeem Key": redeem_cmd,
    "How to Use": how_to_use_cmd,
    "Contact": contact_cmd,
    "Admin Panel": admin_panel_cmd,
}

ADMIN_MENU_ROUTES = {
    "Manage Admin": manage_admin_cmd,
    "Manage Premium": manage_premium_cmd,
    "Gen Key": gen_key_cmd,
    "Block Key": block_key_cmd,
    "Change QR": change_qr_cmd,
    "Change How-To-Use": change_how_to_use_cmd,
    "Ban / Unban": ban_cmd,
    "Status": status_cmd,
    "Maintenance": maintenance_cmd,
    "Bypass Approve": bypass_approve_cmd,
    "Broadcast": broadcast_cmd,
    "Back to Main Menu": back_to_main_reply,
}

async def _banned_guard(update) -> bool:
    if is_banned(update.effective_user.id):
        await update.message.reply_text("🚫 You are banned from using this bot.")
        return True
    return False


INPUT_STATE_KEYS = (
    "await_pkg_name", "awaiting_screenshot", "awaiting_redeem_key", "awaiting_contact_message",
    "awaiting_admin_reply_to", "await_add_admin", "await_premium_target", "await_gen_key",
    "await_block_key", "await_qr", "await_how_to_use", "await_ban", "await_bypass", "await_broadcast",
)


def clear_input_states(context):
    """Menu dabane par aadha-adhoora input state saaf — agli text galti se consume na ho."""
    for key in INPUT_STATE_KEYS:
        context.user_data.pop(key, None)


async def text_router(update, context):
    text = (update.message.text or "").strip()
    if await _banned_guard(update):
        return
    # menu first — pending state me galti se menu text install/ban na ban jaye
    if text in MAIN_MENU_ROUTES:
        clear_input_states(context)
        await MAIN_MENU_ROUTES[text](update, context)
        return
    if text in ADMIN_MENU_ROUTES and is_admin(update.effective_user.id):
        clear_input_states(context)
        await ADMIN_MENU_ROUTES[text](update, context)
        return
    if text == "Disclaimer":
        await disclaimer_cmd(update, context)
        return

    # state-based inputs
    if await maybe_handle_pkg_name(update, context):
        return
    if await maybe_handle_redeem_text(update, context):
        return
    if await maybe_handle_admin_text(update, context):
        return
    if await maybe_handle_admin_reply(update, context):
        return
    if await maybe_handle_broadcast(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return

    if is_maintenance() and not is_admin(update.effective_user.id):
        await reply_premium(update.message, "🛠️ Bot is under maintenance. Please check back later.")
        return
    await reply_premium(update.message, "Please use the menu buttons below. Send /start to reset.")


async def photo_router(update, context):
    if await _banned_guard(update):
        return
    if await maybe_handle_admin_text(update, context):
        return
    if await maybe_handle_admin_reply(update, context):
        return
    if await maybe_handle_screenshot(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return
    await reply_premium(update.message, "Please use the menu buttons below.")


async def document_router(update, context):
    if await _banned_guard(update):
        return
    if await maybe_handle_admin_reply(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return
    if await maybe_handle_file_upload(update, context):
        return


async def video_router(update, context):
    if await _banned_guard(update):
        return
    if await maybe_handle_admin_text(update, context):
        return
    if await maybe_handle_admin_reply(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return


# ---- extra commands -------------------------------------------------------
async def help_cmd(update, context):
    admin = is_admin(update.effective_user.id)
    text = (
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        "   🤖  𝐇𝐄𝐋𝐏  &  𝐂𝐎𝐌𝐌𝐀𝐍𝐃𝐒\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        "/start — main menu\n"
        "/upload — send your code file / zip\n"
        "/files — your approved files\n"
        "/plans — premium plans\n"
        "/redeem <key> — redeem a key\n"
        "/profile — your profile\n"
        "/status — bot status\n"
        "/panel — web admin panel (admin)\n"
        "/cancel — cancel current input\n\n"
        "💡 Upload → admin approve → 𝐌𝐲 𝐅𝐢𝐥𝐞𝐬 me file\n"
        "🤖 Error aaye to 𝐀𝐮𝐭𝐨𝐅𝐢𝐱 & 𝐑𝐮𝐧 dabao\n\n"
        "🧩 Python · JS · TS · PHP · SH · Go · Java · C/C++ · ZIP"
    )
    if admin:
        text += "\n\n👑 Admin: /admin, /broadcast, /ban, /key, /maint, /panelpass <new>, /aikey"
    await reply_premium(update.message, text)


async def cancel_cmd(update, context):
    for k in list(context.user_data.keys()):
        context.user_data.pop(k, None)
    await reply_premium(update.message, "✅ Cancelled. Kuch pending nahi hai ab.")


async def panel_cmd(update, context):
    if not is_admin(update.effective_user.id):
        await reply_premium(update.message, "Admins only.")
        return
    url = panel_url()
    pw = panel_password()
    await reply_premium(update.message,
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        "   🖥️  𝐖𝐄𝐁 𝐀𝐃𝐌𝐈𝐍 𝐏𝐀𝐍𝐄𝐋\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"🔗  URL       : {url}\n"
        f"🔑  Password  : {pw}\n\n"
        "⚡  Run · Stop · Restart · Logs · AI AutoFix · Download\n"
        "🛡️  Approve / Reject · Package install · Maintenance\n\n"
        "Password badalna ho: /panelpass <new>")


async def panelpass_cmd(update, context):
    if not is_admin(update.effective_user.id):
        await reply_premium(update.message, "Admins only.")
        return
    if not context.args or len(context.args[0]) < 6:
        await reply_premium(update.message, "Usage: /panelpass <new_password>  (min 6 chars)")
        return
    set_panel_password(context.args[0])
    await reply_premium(update.message, "✅ Panel password updated. Purane sessions logout ho gaye.")


async def aikey_cmd(update, context):
    if not is_admin(update.effective_user.id):
        await reply_premium(update.message, "Admins only.")
        return
    args = context.args or []
    if not args:
        key, base, model = _autofix_db_config()
        await reply_premium(update.message,
            "╭━━━━━━━━━━━━━━━━━━━━╮\n"
            "   🤖  𝐀𝐈  𝐀𝐮𝐭𝐨𝐅𝐢𝐱  𝐊𝐄𝐘\n"
            "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
            f"🔑  Key   : {'set ✅' if key else 'not set — built-in free engine'}\n"
            f"🔗  Base  : {base or 'https://api.openai.com/v1'}\n"
            f"🧠  Model : {model or 'gpt-4o-mini'}\n\n"
            "Set:  /aikey <api_key> [base_url] [model]\n"
            "Off:  /aikey off")
        return
    if args[0].lower() == "off":
        set_setting("autofix_api_key", "")
        set_setting("autofix_base_url", "")
        set_setting("autofix_model", "")
        await reply_premium(update.message, "✅ AI key removed — built-in free engine use hoga.")
        return
    key = args[0].strip()
    base = args[1].strip() if len(args) > 1 else "https://api.openai.com/v1"
    model = args[2].strip() if len(args) > 2 else "gpt-4o-mini"
    set_setting("autofix_api_key", key)
    set_setting("autofix_base_url", base)
    set_setting("autofix_model", model)
    await reply_premium(update.message,
        f"✅ AI key saved.\n🔗 {base}\n🧠 {model}\n\nAb AutoFix isi key se fast chalega.")

# ==========================================================================
# JOBS
# ==========================================================================

async def expire_free_files_job(context):
    """Only expire FREE users' files. Premium users never expire.

    ✅ FIX: is_premium() check — agar user premium hai to file ko
    'expires_at = 0' set karke skip kar do, koi 'free trial ended'
    message nahi bhejna.
    """
    for file_row in get_expired_running_files():
        # Premium user — never expire. Clean up flag so future scans skip.
        if is_premium(file_row["user_id"]):
            with get_conn() as conn:
                conn.execute("UPDATE files SET expires_at = 0 WHERE file_id = ?",
                             (file_row["file_id"],))
            continue

        # Free user — actually expire
        try:
            await asyncio.to_thread(stop_hosted_process, file_row["file_id"])
        except Exception as e:
            logger.warning("Failed to stop expired file %s: %s", file_row["file_id"], e)
        try:
            await send_premium(context.bot, file_row["user_id"],
                f"⏳ Your free trial for '{file_row['file_name']}' has ended.\n\n"
                f"Buy 💎 Premium for unlimited hosting.")
        except Exception:
            pass

async def hourly_backup_job(context):
    running = sum(1 for f in list_all_files(500) if is_running(f["file_id"]))
    try:
        await context.bot.send_message(BACKUP_CHANNEL_ID,
            f"🗄️ Hourly Backup\n\n👥 Users: {count_users()}\n"
            f"📁 Files: {count_all_files()} (running {running})\n"
            f"💎 Premium: {count_premium_users()}\n🕒 {time.strftime('%Y-%m-%d %H:%M:%S')}")
    except Exception as e:
        logger.warning("Backup stats failed: %s", e)
    try:
        with open(DB_PATH, "rb") as fh:
            await context.bot.send_document(BACKUP_CHANNEL_ID, document=fh,
                                            filename="bot_data_backup.db",
                                            caption="🗄️ DB backup")
    except Exception as e:
        logger.warning("Backup db failed: %s", e)

# ==========================================================================
# STARTUP HELPERS
# ==========================================================================

def _ptb_version_str():
    try:
        import importlib.metadata as _md
        return _md.version("python-telegram-bot")
    except Exception:
        return "unknown"


def _check_ptb_version():
    try:
        import importlib.metadata as _md
        installed = _md.version("python-telegram-bot")
    except Exception:
        return
    parts = installed.split(".")
    try:
        major, minor = int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return
    if (major, minor) < (22, 7):
        raise SystemExit(
            f"❌ Installed python-telegram-bot is v{installed}, need v22.7+\n"
            f"Run: pip install -U python-telegram-bot"
        )

def _reset_stale_running_files():
    with get_conn() as conn:
        conn.execute("UPDATE files SET status = 'stopped' WHERE status = 'running'")

# ==========================================================================
# WEB ADMIN PANEL (zero extra deps — stdlib http.server)
# ==========================================================================

PANEL_PORT = int(os.environ.get("PANEL_PORT") or os.environ.get("PORT") or 8080)
PANEL_SESSIONS = {}          # token -> expiry epoch
PANEL_LOCK = threading.RLock()
PANEL_BUSY = set()           # file_ids being prepared
SESSION_TTL = 12 * 3600


def panel_password():
    pw = get_setting("panel_password")
    if not pw:
        pw = secrets.token_urlsafe(12)
        set_setting("panel_password", pw)
    return pw


def set_panel_password(pw):
    set_setting("panel_password", pw)
    with PANEL_LOCK:
        PANEL_SESSIONS.clear()


def panel_url():
    base = os.environ.get("PANEL_URL") or os.environ.get("PUBLIC_URL")
    if base:
        return base.rstrip("/")
    host = os.environ.get("PANEL_HOST", "").strip()
    return f"http://{host or 'YOUR-VPS-IP'}:{PANEL_PORT}"


def _sessions_cleanup():
    now = time.time()
    with PANEL_LOCK:
        for tok in [t for t, exp in PANEL_SESSIONS.items() if exp < now]:
            PANEL_SESSIONS.pop(tok, None)


def _new_session():
    tok = secrets.token_urlsafe(24)
    with PANEL_LOCK:
        PANEL_SESSIONS[tok] = time.time() + SESSION_TTL
    return tok


def _panel_state():
    files = []
    for f in list_all_files(300):
        uid = f["user_id"]
        try:
            uname = get_user(uid)["first_name"] or str(uid)
        except Exception:
            uname = str(uid)
        entry = f["entry_file"] or ""
        files.append({
            "id": f["file_id"],
            "user_id": uid,
            "user": uname,
            "name": f["file_name"],
            "status": f["status"],
            "running": is_running(f["file_id"]),
            "entry": os.path.basename(entry) if entry else "",
            "exit_code": f["exit_code"],
            "premium": is_premium(uid),
            "uploaded": f["uploaded_at"],
            "expires": f["expires_at"],
        })
    payload = stats_snapshot()
    payload["server_time"] = int(time.time())
    payload["engine"] = "RDX Hosting Engine"
    return {"stats": payload, "files": files}


def _panel_install_pkg(file_id, pkg):
    row = get_file(file_id)
    if row is None:
        return False, "file not found"
    entry = row["entry_file"] or ""
    work_dir = row["work_dir"] or _file_dir(file_id)
    specs = [s for s in re.split(r"[,\s]+", (pkg or "").strip()) if s]
    if not specs:
        return False, "no package given"
    if entry.lower().endswith((".js", ".mjs", ".cjs", ".ts", ".mts")):
        npm = shutil.which("npm")
        if not npm:
            return False, "npm not installed"
        res = subprocess.run([npm, "install"] + specs + ["--no-audit", "--no-fund", "--loglevel=error"],
                             cwd=work_dir, capture_output=True, text=True, timeout=DEP_INSTALL_TIMEOUT)
        return res.returncode == 0, ((res.stdout or "") + (res.stderr or ""))[-800:]
    py = _venv_python(file_id) or sys.executable
    todo = _missing_packages(py, specs)
    if not todo:
        return True, "already installed (skipped)"
    ok, out = fast_pip_install(todo, py)
    return ok, (out or "")[-800:]


def _panel_run(file_id):
    """prepare + start in background so HTTP request fast rehta hai."""
    with PANEL_LOCK:
        if file_id in PANEL_BUSY:
            return
        PANEL_BUSY.add(file_id)
    try:
        row = get_file(file_id)
        if row is None:
            return
        local = os.path.join(_file_dir(file_id), os.path.basename(row["file_name"]))
        if not os.path.exists(local):
            with open(_log_path(file_id), "ab") as fh:
                fh.write(b"[panel] source file missing on disk, re-upload needed\n")
            set_file_status(file_id, "error")
            return
        entry = row["entry_file"] or ""
        if not entry or not os.path.exists(entry):
            try:
                _, entry, notes = prepare_workspace(file_id, local)
                with open(_log_path(file_id), "ab") as fh:
                    for n in notes:
                        fh.write(f"[setup] {n}\n".encode())
            except Exception as e:
                with open(_log_path(file_id), "ab") as fh:
                    fh.write(f"[setup] failed: {e}\n".encode())
                set_file_status(file_id, "error")
                return
        stop_hosted_process(file_id)
        if entry and entry.lower().endswith(".py"):
            try:
                for note in auto_install_deps(file_id, row["work_dir"] or _file_dir(file_id)):
                    with open(_log_path(file_id), "ab") as fh:
                        fh.write(f"[deps] {note}\n".encode())
            except Exception as e:
                with open(_log_path(file_id), "ab") as fh:
                    fh.write(f"[deps] scan failed: {e}\n".encode())
        ok, msg = start_hosted_process(file_id, entry)
        if not ok:
            with open(_log_path(file_id), "ab") as fh:
                fh.write((msg + "\n").encode())
    finally:
        with PANEL_LOCK:
            PANEL_BUSY.discard(file_id)


def _panel_delete(file_id):
    try:
        stop_hosted_process(file_id)
    except Exception:
        pass
    shutil.rmtree(_file_dir(file_id), ignore_errors=True)
    delete_file(file_id)


PANEL_LOGIN_HTML = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RDX Hosting · Admin Login</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{--bg:#05060d;--card:#0c1222;--line:rgba(120,140,200,.16);--txt:#eef2ff;--mut:#8090b5;--acc:#7c6cff;--acc2:#22d3ee}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;display:grid;place-items:center;background:var(--bg);color:var(--txt);
font-family:'Sora',system-ui,-apple-system,'Segoe UI',sans-serif;overflow:hidden}
body:before{content:"";position:fixed;inset:-20%;background:
radial-gradient(600px 400px at 20% 15%,rgba(124,108,255,.32),transparent 60%),
radial-gradient(700px 500px at 85% 85%,rgba(34,211,238,.22),transparent 60%),
radial-gradient(500px 400px at 70% 20%,rgba(236,72,153,.18),transparent 60%);
filter:blur(10px);animation:drift 16s ease-in-out infinite alternate;z-index:0}
@keyframes drift{to{transform:translate3d(0,-24px,0) scale(1.04)}}
.grid-bg{position:fixed;inset:0;z-index:0;background-image:linear-gradient(rgba(255,255,255,.03) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.03) 1px,transparent 1px);background-size:44px 44px;mask-image:radial-gradient(circle at 50% 40%,#000 20%,transparent 78%)}
.card{position:relative;z-index:1;width:min(400px,92vw);padding:30px 28px;border-radius:22px;background:linear-gradient(160deg,rgba(18,26,48,.88),rgba(10,14,28,.94));border:1px solid var(--line);box-shadow:0 30px 80px rgba(0,0,0,.6),inset 0 1px 0 rgba(255,255,255,.05);backdrop-filter:blur(18px)}
.logo{display:flex;align-items:center;gap:11px;margin-bottom:22px}
.mark{width:38px;height:38px;border-radius:11px;display:grid;place-items:center;font-weight:800;font-size:15px;background:linear-gradient(135deg,#7c6cff,#22d3ee);color:#05060d;box-shadow:0 8px 24px rgba(124,108,255,.45)}
.brand{font-weight:800;letter-spacing:.6px;font-size:15px}
.brand em{font-style:normal;color:var(--acc2)}
.sub{font-size:11px;color:var(--mut);letter-spacing:.18em;text-transform:uppercase;margin-top:2px;font-family:'JetBrains Mono',monospace}
h1{margin:0 0 6px;font-size:23px;font-weight:700;letter-spacing:-.02em}
p{margin:0 0 20px;color:var(--mut);font-size:13px;line-height:1.55}
label{display:block;font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--mut);margin:0 0 7px}
input{width:100%;padding:13px 15px;border-radius:12px;border:1px solid var(--line);background:rgba(7,10,20,.75);color:#fff;font-size:15px;outline:none;transition:.2s;font-family:inherit}
input:focus{border-color:rgba(124,108,255,.75);box-shadow:0 0 0 4px rgba(124,108,255,.15)}
button{width:100%;margin-top:16px;padding:13px;border:0;border-radius:12px;background:linear-gradient(135deg,#7c6cff,#3b82f6 55%,#22d3ee);color:#fff;font-weight:700;font-size:15px;cursor:pointer;font-family:inherit;box-shadow:0 12px 30px rgba(59,130,246,.35);transition:.2s}
button:hover{transform:translateY(-1px);filter:brightness(1.08)}
.err{display:none;margin-top:13px;padding:10px 12px;border-radius:10px;background:rgba(239,68,68,.12);border:1px solid rgba(239,68,68,.3);color:#fda4af;font-size:12.5px}
.foot{margin-top:22px;padding-top:16px;border-top:1px solid var(--line);font-size:11px;color:var(--mut);text-align:center;font-family:'JetBrains Mono',monospace}
</style></head><body>
<div class="grid-bg"></div>
<form class="card" method="post" action="/login">
<div class="logo"><div class="mark">R</div><div><div class="brand">RDX <em>HOSTING</em></div><div class="sub">Control Panel</div></div></div>
<h1>Welcome back</h1><p>Password enter karo aur apne hosted bots &amp; files control karo.</p>
<label for="pw">Panel password</label>
<input id="pw" type="password" name="password" placeholder="••••••••••" autofocus autocomplete="current-password">
<button type="submit">Login to Dashboard</button>
<div class="err" id="e">Galat password — dobara try karo.</div>
<div class="foot">RDX HOSTING ENGINE · v4.0</div></form>
<script>if(location.search.indexOf('bad=1')>-1){document.getElementById('e').style.display='block';}</script>
</body></html>"""


PANEL_HTML = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>RDX Hosting — Control Panel</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{--bg:#05060d;--line:rgba(120,140,200,.16);--line2:rgba(120,140,200,.28);--txt:#eef2ff;--mut:#8695b8;--ok:#34d399;--bad:#fb7185;--warn:#fbbf24;--acc:#7c6cff;--acc2:#22d3ee}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:var(--bg);color:var(--txt);font-family:'Sora',system-ui,-apple-system,'Segoe UI',sans-serif;font-size:14px;-webkit-font-smoothing:antialiased}
body:before{content:"";position:fixed;inset:-15%;z-index:-2;background:radial-gradient(620px 420px at 12% 4%,rgba(124,108,255,.20),transparent 62%),radial-gradient(700px 500px at 92% 22%,rgba(34,211,238,.13),transparent 60%),radial-gradient(600px 500px at 55% 110%,rgba(236,72,153,.12),transparent 62%);animation:drift 18s ease-in-out infinite alternate}
@keyframes drift{to{transform:translate3d(0,-18px,0)}}
body:after{content:"";position:fixed;inset:0;z-index:-1;background-image:linear-gradient(rgba(255,255,255,.025) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.025) 1px,transparent 1px);background-size:46px 46px;mask-image:radial-gradient(circle at 50% 0%,#000 0,transparent 72%)}
header.top{position:sticky;top:0;z-index:10;display:flex;align-items:center;gap:12px;padding:13px 22px;background:rgba(6,9,18,.78);backdrop-filter:blur(16px);border-bottom:1px solid var(--line);flex-wrap:wrap}
.mark{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;font-weight:800;font-size:14px;background:linear-gradient(135deg,#7c6cff,#22d3ee);color:#05060d;box-shadow:0 6px 20px rgba(124,108,255,.45)}
.brand{display:flex;align-items:center;gap:10px}
.brand b{font-weight:800;letter-spacing:.4px;font-size:15px}
.brand b em{font-style:normal;color:var(--acc2)}
.pro{font-size:9px;font-weight:800;letter-spacing:.14em;padding:3px 7px;border-radius:6px;background:linear-gradient(135deg,rgba(124,108,255,.25),rgba(34,211,238,.2));border:1px solid rgba(124,108,255,.45);color:#c7d2fe;margin-left:6px;vertical-align:2px}
.subline{font-size:11px;color:var(--mut);margin-top:3px;font-family:'JetBrains Mono',monospace}
.dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--ok);box-shadow:0 0 10px var(--ok);margin-right:5px;vertical-align:middle}
.sp{flex:1}
.clock{font-family:'JetBrains Mono',monospace;font-size:12px;color:var(--mut);padding:7px 11px;border:1px solid var(--line);border-radius:9px;background:rgba(10,15,28,.6)}
.btn{padding:9px 14px;border-radius:10px;border:1px solid var(--line2);background:rgba(16,24,44,.8);color:var(--txt);font-weight:600;font-size:12.5px;cursor:pointer;transition:.18s;font-family:inherit}
.btn:hover{border-color:rgba(124,108,255,.55);transform:translateY(-1px)}
.btn.on{background:linear-gradient(135deg,#7c6cff,#3b82f6);border-color:transparent;box-shadow:0 8px 22px rgba(80,110,255,.35)}
.btn.danger{color:#fda4af;border-color:rgba(251,113,133,.3);background:rgba(60,16,28,.55)}
main{max-width:1280px;margin:0 auto;padding:20px 22px 48px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(122px,1fr));gap:12px}
.stat{position:relative;overflow:hidden;padding:15px 16px;border-radius:16px;background:linear-gradient(160deg,rgba(16,24,46,.82),rgba(9,13,26,.86));border:1px solid var(--line);transition:.2s}
.stat:hover{transform:translateY(-2px);border-color:rgba(124,108,255,.38);box-shadow:0 14px 34px rgba(0,0,0,.35)}
.stat .k{font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--mut)}
.stat .v{font-size:25px;font-weight:800;letter-spacing:-.02em;margin-top:6px}
.stat:after{content:"";position:absolute;right:-20px;top:-20px;width:70px;height:70px;border-radius:50%;background:radial-gradient(circle,rgba(124,108,255,.22),transparent 70%)}
.board{margin-top:20px;border-radius:18px;border:1px solid var(--line);background:linear-gradient(170deg,rgba(12,18,35,.85),rgba(8,11,22,.9));overflow:hidden}
.boardhead{display:flex;gap:14px;align-items:flex-end;justify-content:space-between;padding:18px 20px 14px;flex-wrap:wrap}
.boardhead h2{margin:0;font-size:17px;font-weight:700;letter-spacing:-.01em}
.boardhead p{margin:4px 0 0;color:var(--mut);font-size:12px}
.tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.search input{padding:9px 13px;border-radius:10px;border:1px solid var(--line);background:rgba(7,10,20,.7);color:#fff;font-size:12.5px;outline:none;width:210px;font-family:inherit}
.search input:focus{border-color:rgba(124,108,255,.6)}
.chips{display:flex;gap:6px}
.chip{padding:7px 11px;border-radius:999px;font-size:11.5px;font-weight:600;border:1px solid var(--line);background:transparent;color:var(--mut);cursor:pointer;font-family:inherit}
.chip.on{color:#fff;border-color:transparent;background:linear-gradient(135deg,rgba(124,108,255,.9),rgba(59,130,246,.85))}
.tablewrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;min-width:780px}
th{text-align:left;font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--mut);font-weight:600;padding:10px 20px;background:rgba(8,12,24,.6);border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
td{padding:13px 20px;border-bottom:1px solid rgba(120,140,200,.09);vertical-align:middle}
tr:hover td{background:rgba(124,108,255,.05)}
.fname{font-weight:600;max-width:250px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fmeta{font-family:'JetBrains Mono',monospace;font-size:10.5px;color:var(--mut);margin-top:3px}
.owner{font-size:12.5px}
.otype{display:inline-block;font-family:'JetBrains Mono',monospace;font-size:10.5px;padding:3px 8px;border-radius:6px;background:rgba(124,108,255,.12);border:1px solid rgba(124,108,255,.22);color:#c7d2fe}
.pill{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;font-size:10.5px;font-weight:700;letter-spacing:.04em;border:1px solid;font-family:'JetBrains Mono',monospace}
.pill.run{color:#6ee7b7;border-color:rgba(52,211,153,.35);background:rgba(16,185,129,.12)}
.pill.stop{color:#cbd5e1;border-color:rgba(148,163,184,.3);background:rgba(148,163,184,.1)}
.pill.err{color:#fda4af;border-color:rgba(251,113,133,.35);background:rgba(244,63,94,.12)}
.pill.wait{color:#fcd34d;border-color:rgba(251,191,36,.35);background:rgba(245,158,11,.12)}
.acts{display:flex;gap:6px;flex-wrap:wrap}
.mini{display:inline-block;padding:6px 9px;border-radius:8px;font-size:11.5px;font-weight:600;border:1px solid var(--line);background:rgba(18,27,48,.85);color:var(--txt);cursor:pointer;font-family:inherit;transition:.15s;text-decoration:none}
.mini:hover{border-color:rgba(124,108,255,.5);transform:translateY(-1px)}
.mini.r{color:#6ee7b7;border-color:rgba(52,211,153,.3);background:rgba(16,185,129,.1)}
.mini.d{color:#fda4af;border-color:rgba(251,113,133,.3);background:rgba(244,63,94,.1)}
.mini.ai{color:#fff;border:0;background:linear-gradient(135deg,#7c6cff,#0ea5e9);box-shadow:0 6px 18px rgba(80,110,255,.28)}
.empty{padding:34px;text-align:center;color:var(--mut);font-size:13px}
.foot{padding:14px 20px;color:var(--mut);font-size:11px;font-family:'JetBrains Mono',monospace;border-top:1px solid var(--line)}
#log{position:fixed;inset:0;z-index:50;background:rgba(3,5,12,.8);backdrop-filter:blur(7px);display:none;place-items:center;padding:18px}
#log.on{display:grid}
.box{width:min(940px,96vw);border-radius:18px;border:1px solid var(--line2);overflow:hidden;background:#080d1a;box-shadow:0 30px 90px rgba(0,0,0,.6)}
.box header{position:static;background:rgba(12,18,35,.9);display:flex;align-items:center;gap:10px;padding:13px 16px;border-bottom:1px solid var(--line)}
.box header b{font-size:13px}
pre{margin:0;padding:16px;max-height:56vh;overflow:auto;font-family:'JetBrains Mono',monospace;font-size:11.5px;line-height:1.65;color:#c7d6f4;white-space:pre-wrap;word-break:break-word}
.modaltools{display:flex;gap:8px;padding:12px 16px;border-top:1px solid var(--line);flex-wrap:wrap;background:rgba(10,15,28,.8)}
.modaltools input{flex:1;min-width:170px;padding:10px 12px;border-radius:10px;border:1px solid var(--line);background:rgba(7,10,20,.8);color:#fff;font-size:12.5px;font-family:inherit}
#toast{position:fixed;left:50%;bottom:26px;transform:translate(-50%,20px);z-index:60;padding:11px 16px;border-radius:12px;background:rgba(14,22,42,.96);border:1px solid var(--line2);font-size:12.5px;opacity:0;pointer-events:none;transition:.25s;box-shadow:0 14px 40px rgba(0,0,0,.5)}
#toast.on{opacity:1;transform:translate(-50%,0)}
@media(max-width:820px){header.top{padding:11px 14px}main{padding:14px 14px 40px}.clock{display:none}.search input{width:150px}.boardhead{padding:14px}}
</style></head><body>
<header class="top">
 <div class="brand"><div class="mark">R</div><div><b>RDX <em>HOSTING</em><span class="pro">PRO</span></b>
 <div class="subline"><span class="dot" id="live"></span><span id="statusTxt">connecting…</span></div></div></div>
 <div class="sp"></div>
 <div class="clock" id="clock">—</div>
 <button class="btn" onclick="refresh()">Refresh</button>
 <button class="btn" id="maint" onclick="toggleMaint()">Maintenance</button>
 <button class="btn danger" onclick="logout()">Logout</button>
</header>
<main>
 <section class="stats" id="cards"></section>
 <section class="board">
  <div class="boardhead">
   <div><h2>Hosted Files</h2><p id="subtitle">Loading…</p></div>
   <div class="tools">
    <div class="search"><input id="q" placeholder="Search file / owner / id" oninput="render()"></div>
    <div class="chips" id="chips"></div>
   </div>
  </div>
  <div class="tablewrap"><table>
   <thead><tr><th>File</th><th>Owner</th><th>Type</th><th>Status</th><th>Actions</th></tr></thead>
   <tbody id="rows"><tr><td colspan="5" class="empty">Loading…</td></tr></tbody>
  </table></div>
  <div class="foot" id="foot">RDX HOSTING ENGINE · v4.0</div>
 </section>
</main>
<div id="log"><div class="box">
 <header><b id="logname">Logs</b><div class="sp"></div><button class="btn" onclick="closeLog()">Close</button></header>
 <pre id="logbody">loading…</pre>
 <div class="modaltools">
  <input id="pkg" placeholder="pip / npm package (e.g. requests, axios)">
  <button class="btn" onclick="installPkg()">Install Pkg</button>
  <button class="btn on" onclick="autofixCur()">AI AutoFix &amp; Run</button>
  <button class="btn" onclick="copyLog()">Copy</button>
 </div>
</div></div>
<div id="toast"></div>
<script>
let state={stats:{},files:[]},curId=null,filter='all';
const $=id=>document.getElementById(id);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path,opt){try{const r=await fetch(path,opt);if(r.status===401){location.href='/login';return null}return await r.json()}catch(e){toast('Connection error');return null}}
function toast(t){const el=$('toast');el.textContent=t;el.classList.add('on');clearTimeout(window._tt);window._tt=setTimeout(()=>el.classList.remove('on'),2600)}
function pill(f){
 if(f.running)return '<span class="pill run">● RUNNING</span>';
 const s=(f.status||'').toLowerCase();
 if(s==='error')return '<span class="pill err">● ERROR</span>';
 if(s==='pending_review')return '<span class="pill wait">● REVIEW</span>';
 if(s==='rejected')return '<span class="pill err">● REJECTED</span>';
 if(s==='approved')return '<span class="pill stop">● READY</span>';
 return '<span class="pill stop">● '+esc(s.toUpperCase())+'</span>'}
function setFilter(f){filter=f;render()}
function fmtUp(s){if(s<60)return s+'s';if(s<3600)return Math.floor(s/60)+'m';if(s<86400)return Math.floor(s/3600)+'h';return Math.floor(s/86400)+'d'}
function renderChips(){
 const defs=[['all','All'],['running','Running'],['review','Review'],['error','Error']];
 $('chips').innerHTML=defs.map(([k,l])=>`<button class="chip ${filter===k?'on':''}" onclick="setFilter('${k}')">${l}</button>`).join('');
}
function filtered(){
 const q=($('q').value||'').trim().toLowerCase();
 return state.files.filter(f=>{
  if(filter==='running'&&!f.running)return false;
  if(filter==='review'&&f.status!=='pending_review')return false;
  if(filter==='error'&&!['error','rejected'].includes((f.status||'').toLowerCase()))return false;
  if(!q)return true;
  return (f.name+' '+f.user+' '+f.id+' '+(f.entry||'')).toLowerCase().includes(q);
 });
}
function render(){
 renderChips();
 const s=state.stats||{};
 const cards=[['Users',s.users],['Premium',s.premium],['Active Today',s.dau],['Active 7d',s.dau7],['New Today',s.new_today],['Files',s.files_total],['Running',s.files_running],['Pending Pay',s.pending_payments],['Unused Keys',s.unused_keys]];
 $('cards').innerHTML=cards.map(([k,v])=>`<div class="stat"><div class="k">${k}</div><div class="v">${v==null?'—':v}</div></div>`).join('');
 $('maint').textContent='Maintenance: '+(s.maintenance?'ON':'OFF');
 $('maint').className='btn'+(s.maintenance?' on':'');
 const list=filtered();
 $('subtitle').textContent=list.length+' of '+state.files.length+' files · auto refresh every 5s';
 $('rows').innerHTML=list.length?list.map(f=>{
  const type=(f.entry&&f.entry.includes('.')?f.entry.split('.').pop():(f.name.split('.').pop()||'—')).toUpperCase();
  return `<tr>
   <td><div class="fname" title="${esc(f.name)}">${esc(f.name)}</div><div class="fmeta">#${f.id}${f.entry?' · '+esc(f.entry):''}${f.exit_code!=null?' · exit '+f.exit_code:''}</div></td>
   <td><div class="owner">${esc(f.user)}</div><div class="fmeta">${f.user_id} · ${f.premium?'premium':'free'}</div></td>
   <td><span class="otype">${esc(type)}</span></td>
   <td>${pill(f)}</td>
   <td><div class="acts">
     ${f.status==='pending_review'?`<button class="mini r" onclick="act('approve',${f.id})">Approve</button>`:''}
     ${f.running?`<button class="mini d" onclick="act('stop',${f.id})">Stop</button>`:`<button class="mini r" onclick="act('run',${f.id})">Run</button>`}
     <button class="mini" onclick="act('restart',${f.id})">Restart</button>
     <button class="mini" onclick="openLog(${f.id})">Logs</button>
     <button class="mini ai" onclick="autofix(${f.id})">AutoFix</button>
     <a class="mini" href="/api/download?id=${f.id}">Download</a>
     <button class="mini d" onclick="act('delete',${f.id})">Delete</button>
   </div></td></tr>`}).join(''):'<tr><td colspan="5" class="empty">No files match.</td></tr>';
}
async function refresh(){const st=await api('/api/state');if(!st)return;state=st;
 $('statusTxt').textContent='live · '+(st.stats&&st.stats.uptime!=null?fmtUp(st.stats.uptime)+' uptime':'online');
 $('clock').textContent=new Date().toLocaleString();
 render();}
async function act(action,id){const r=await api('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:action,id:id})});
 if(r&&r.message)toast(r.message);refresh();}
async function autofix(id){toast('AI AutoFix started — 40-50s…');const r=await api('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'autofix',id:id})});
 if(r&&r.message)toast(r.message);setTimeout(refresh,1500);}
async function toggleMaint(){const on=state.stats&&state.stats.maintenance;await act(on?'maint_off':'maint_on',0);}
function openLog(id){curId=id;const f=(state.files||[]).find(x=>x.id===id);
 $('logname').textContent='Logs — '+(f?f.name:'#'+id);
 $('log').classList.add('on');loadLog();}
async function loadLog(){if(!curId)return;const r=await api('/api/logs?id='+curId);
 $('logbody').textContent=(r&&r.log)?r.log:'No logs yet.';}
function closeLog(){$('log').classList.remove('on');curId=null;}
async function copyLog(){try{await navigator.clipboard.writeText($('logbody').textContent);toast('Copied')}catch(e){toast('Copy failed')}}
async function installPkg(){if(!curId)return;const pkg=$('pkg').value.trim();if(!pkg)return;
 const r=await api('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'install_pkg',id:curId,pkg:pkg})});
 toast(r&&r.message?r.message:'queued');}
async function autofixCur(){if(!curId)return;autofix(curId);setTimeout(loadLog,3000);setTimeout(loadLog,9000);}
async function logout(){await fetch('/logout',{method:'POST'});location.href='/login'}
refresh();setInterval(refresh,5000);setInterval(()=>{if(curId)loadLog()},5000);
</script></body></html>"""


class _PanelHandler(http.server.BaseHTTPRequestHandler):
    server_version = "RDXPanel/4.0"

    def log_message(self, *args):
        pass

    # ---------- helpers ----------
    def _send(self, body, code=200, ctype="text/html; charset=utf-8", extra_headers=None):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def _json(self, obj, code=200):
        self._send(json.dumps(obj), code, "application/json; charset=utf-8")

    def _cookies(self):
        raw = self.headers.get("Cookie", "")
        out = {}
        for part in raw.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                out[k.strip()] = v.strip()
        return out

    def _authed(self):
        key = self.headers.get("X-Panel-Key", "")
        if key and hmac.compare_digest(key, panel_password()):
            return True
        tok = self._cookies().get("rdxpanel", "")
        if not tok:
            return False
        _sessions_cleanup()
        with PANEL_LOCK:
            exp = PANEL_SESSIONS.get(tok)
        return bool(exp and exp > time.time())

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        return self.rfile.read(n).decode("utf-8", "replace") if n else ""

    # ---------- routes ----------
    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            if path == "/health":
                self._send("OK", 200, "text/plain; charset=utf-8")
                return
            if path == "/login":
                self._send(PANEL_LOGIN_HTML)
                return
            if path == "/":
                if not self._authed():
                    self._send("", 302, "text/plain", {"Location": "/login"})
                    return
                self._send(PANEL_HTML)
                return
            if path == "/api/state":
                if not self._authed():
                    self._json({"error": "auth"}, 401)
                    return
                self._json(_panel_state())
                return
            if path == "/api/logs":
                if not self._authed():
                    self._json({"error": "auth"}, 401)
                    return
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                try:
                    fid = int(qs.get("id", ["0"])[0])
                except ValueError:
                    fid = 0
                self._json({"id": fid, "log": read_hosted_logs(fid, 8000)})
                return
            if path == "/api/download":
                if not self._authed():
                    self._json({"error": "auth"}, 401)
                    return
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                try:
                    fid = int(qs.get("id", ["0"])[0])
                except ValueError:
                    fid = 0
                row = get_file(fid)
                if not row:
                    self._send("File not found", 404, "text/plain; charset=utf-8")
                    return
                fp = row["entry_file"] or ""
                if not (fp and os.path.isfile(fp)):
                    cand = os.path.join(_file_dir(fid), os.path.basename(row["file_name"] or ""))
                    fp = cand if os.path.isfile(cand) else ""
                if not fp:
                    self._send("File missing on disk", 404, "text/plain; charset=utf-8")
                    return
                try:
                    with open(fp, "rb") as fh:
                        data = fh.read()
                except Exception as e:
                    self._send(f"read error: {e}", 500, "text/plain; charset=utf-8")
                    return
                fname = os.path.basename(fp)
                self._send(data, 200, "application/octet-stream",
                           {"Content-Disposition": f'attachment; filename="{fname}"'})
                return
            self._send("Not found", 404, "text/plain; charset=utf-8")
        except Exception as e:
            logger.warning("panel GET error: %s", e)
            self._send("panel error", 500, "text/plain; charset=utf-8")

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        try:
            if path == "/login":
                form = urllib.parse.parse_qs(self._body())
                pw = (form.get("password", [""])[0] or "").strip()
                if pw and hmac.compare_digest(pw, panel_password()):
                    tok = _new_session()
                    self._send("", 302, "text/plain",
                               {"Location": "/", "Set-Cookie": f"rdxpanel={tok}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL}"})
                else:
                    self._send("", 302, "text/plain", {"Location": "/login?bad=1"})
                return
            if path == "/logout":
                tok = self._cookies().get("rdxpanel", "")
                with PANEL_LOCK:
                    PANEL_SESSIONS.pop(tok, None)
                self._send("", 302, "text/plain",
                           {"Location": "/login", "Set-Cookie": "rdxpanel=; Path=/; Max-Age=0"})
                return
            if not self._authed():
                self._json({"error": "auth"}, 401)
                return
            if path == "/api/password":
                data = json.loads(self._body() or "{}")
                new = (data.get("password") or "").strip()
                if len(new) < 6:
                    self._json({"ok": False, "message": "password min 6 chars"})
                    return
                set_panel_password(new)
                self._json({"ok": True, "message": "password updated"})
                return
            if path == "/api/action":
                data = json.loads(self._body() or "{}")
                action = data.get("action", "")
                try:
                    fid = int(data.get("id") or 0)
                except (TypeError, ValueError):
                    fid = 0
                self._json(self._do_action(action, fid, data))
                return
            self._send("Not found", 404, "text/plain; charset=utf-8")
        except Exception as e:
            logger.warning("panel POST error: %s", e)
            self._json({"ok": False, "message": f"error: {e}"}, 500)

    def _do_action(self, action, fid, data):
        row = get_file(fid) if fid else None
        if action == "maint_on":
            set_setting("maintenance_mode", "1")
            return {"ok": True, "message": "maintenance ON"}
        if action == "maint_off":
            set_setting("maintenance_mode", "0")
            return {"ok": True, "message": "maintenance OFF"}
        if action == "install_pkg":
            pkg = (data.get("pkg") or "").strip()
            if not row or not pkg:
                return {"ok": False, "message": "file/package missing"}
            if not all(c.isalnum() or c in "_-.[]=<>!~" for c in pkg):
                return {"ok": False, "message": "invalid package name"}

            def _job():
                ok, out = _panel_install_pkg(fid, pkg)
                with open(_log_path(fid), "ab") as fh:
                    fh.write(f"[pkg] {pkg}: {'ok' if ok else 'failed'}\n{out[-600:]}\n".encode())

            threading.Thread(target=_job, daemon=True).start()
            return {"ok": True, "message": f"installing {pkg}…"}
        if not row:
            return {"ok": False, "message": "file not found"}
        if action == "run":
            set_file_status(fid, "approved")
            threading.Thread(target=_panel_run, args=(fid,), daemon=True).start()
            return {"ok": True, "message": "starting…"}
        if action == "stop":
            ok, msg = stop_hosted_process(fid)
            return {"ok": ok, "message": msg}
        if action == "restart":
            threading.Thread(target=_panel_run, args=(fid,), daemon=True).start()
            return {"ok": True, "message": "restarting…"}
        if action == "delete":
            _panel_delete(fid)
            return {"ok": True, "message": "deleted"}
        if action == "autofix":
            # ✅ v4: AI AutoFix & Run — background me chalta hai (40-50s)
            def _af_job():
                try:
                    ok, lines = autofix_file(fid)
                    with open(_log_path(fid), "ab") as fh:
                        fh.write(("\n[panel autofix] " + (" | ".join(lines)) + "\n").encode())
                except Exception as e:
                    with open(_log_path(fid), "ab") as fh:
                        fh.write(f"\n[panel autofix] failed: {e}\n".encode())

            threading.Thread(target=_af_job, daemon=True).start()
            return {"ok": True, "message": "AI AutoFix started — 40-50s…"}
        if action in ("approve", "reject"):
            set_file_status(fid, "approved" if action == "approve" else "rejected")
            if action == "approve":
                threading.Thread(target=_panel_run, args=(fid,), daemon=True).start()
            return {"ok": True, "message": action + "d"}
        return {"ok": False, "message": "unknown action"}


class _PanelServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _start_panel():
    try:
        httpd = _PanelServer(("0.0.0.0", PANEL_PORT), _PanelHandler)
    except Exception as e:
        logger.error("Panel server failed on port %s: %s", PANEL_PORT, e)
        return None

    def _serve():
        logger.info("Web admin panel on port %s", PANEL_PORT)
        httpd.serve_forever()

    threading.Thread(target=_serve, daemon=True).start()
    return httpd

# ==========================================================================
# MAIN
# ==========================================================================

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

async def on_error(update, context):
    """Koi bhi handler crash ho to bot na mare — user ko clean reply, log me detail."""
    logger.exception("handler error: %s", context.error)
    try:
        if isinstance(update, Update) and update.effective_message:
            await update.effective_message.reply_text(
                "❌ Kuch gadbad ho gayi. /start dabao ya dobara try karo.")
    except Exception:
        pass


def _start_jobs(app):
    """job-queue extra missing ho to bhi expiry/backup chalte rahein."""
    if app.job_queue is not None:
        app.job_queue.run_repeating(expire_free_files_job, interval=300, first=60)
        app.job_queue.run_repeating(hourly_backup_job, interval=BACKUP_INTERVAL_SECONDS,
                                    first=BACKUP_INTERVAL_SECONDS)
        return

    logger.warning("job-queue extra missing — fallback timer use ho raha hai")
    shim = types.SimpleNamespace(bot=app.bot)

    async def _loop():
        await asyncio.sleep(60)
        last_backup = time.time()
        while True:
            try:
                await expire_free_files_job(shim)
            except Exception as e:
                logger.warning("expire job failed: %s", e)
            if time.time() - last_backup >= BACKUP_INTERVAL_SECONDS:
                last_backup = time.time()
                try:
                    await hourly_backup_job(shim)
                except Exception as e:
                    logger.warning("backup job failed: %s", e)
            await asyncio.sleep(300)

    app.create_task(_loop())


def _shutdown_all(*_args):
    for fid in list(RUNNING_PROCESSES.keys()):
        try:
            stop_hosted_process(fid)
        except Exception:
            pass


def main():
    _check_ptb_version()

    if not BOT_TOKEN:
        raise SystemExit("Set BOT_TOKEN environment variable before running.")

    init_db()
    _reset_stale_running_files()
    atexit.register(_shutdown_all)
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, lambda s, f: (_shutdown_all(), sys.exit(0)))
        except Exception:
            pass

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_error_handler(on_error)

    # commands
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler(["help", "commands"], help_cmd))
    app.add_handler(CommandHandler("cancel", cancel_cmd))
    app.add_handler(CommandHandler(["upload", "host"], upload_prompt_cmd))
    app.add_handler(CommandHandler(["files", "myfiles"], my_files_cmd))
    app.add_handler(CommandHandler(["plans", "buy"], plans_cmd))
    app.add_handler(CommandHandler("profile", profile_cmd))
    app.add_handler(CommandHandler("redeem", redeem_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler(["admin", "panel_admin"], admin_panel_cmd))
    app.add_handler(CommandHandler("panel", panel_cmd))
    app.add_handler(CommandHandler("panelpass", panelpass_cmd))
    app.add_handler(CommandHandler("aikey", aikey_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("key", gen_key_cmd))
    app.add_handler(CommandHandler("maint", maintenance_cmd))
    app.add_handler(CommandHandler("howto", how_to_use_cmd))
    app.add_handler(CommandHandler("disclaimer", disclaimer_cmd))

    # callbacks
    app.add_handler(CallbackQueryHandler(show_plans_callback, pattern=r"^show_plans$"))
    app.add_handler(CallbackQueryHandler(back_main_callback, pattern=r"^back_main$"))
    app.add_handler(CallbackQueryHandler(buy_plan_callback, pattern=r"^buy_plan:"))
    app.add_handler(CallbackQueryHandler(payment_approve_callback, pattern=r"^pay_approve:"))
    app.add_handler(CallbackQueryHandler(payment_reject_callback, pattern=r"^pay_reject:"))
    app.add_handler(CallbackQueryHandler(disclaimer_translate_callback, pattern=r"^disclaimer_en$"))
    app.add_handler(CallbackQueryHandler(file_approve_callback, pattern=r"^file_approve:"))
    app.add_handler(CallbackQueryHandler(file_reject_callback, pattern=r"^file_reject:"))
    app.add_handler(CallbackQueryHandler(file_manage_callback, pattern=r"^file_manage:"))
    app.add_handler(CallbackQueryHandler(my_files_back_callback, pattern=r"^my_files$"))
    app.add_handler(CallbackQueryHandler(file_run_callback, pattern=r"^file_run:"))
    app.add_handler(CallbackQueryHandler(file_stop_callback, pattern=r"^file_stop:"))
    app.add_handler(CallbackQueryHandler(file_restart_callback, pattern=r"^file_restart:"))
    app.add_handler(CallbackQueryHandler(file_logs_callback, pattern=r"^file_logs:"))
    app.add_handler(CallbackQueryHandler(file_pkg_callback, pattern=r"^file_pkg:"))
    app.add_handler(CallbackQueryHandler(file_download_callback, pattern=r"^file_download:"))
    app.add_handler(CallbackQueryHandler(file_autofix_callback, pattern=r"^file_autofix:"))
    app.add_handler(CallbackQueryHandler(file_delete_callback, pattern=r"^file_delete:"))
    app.add_handler(CallbackQueryHandler(noop_callback, pattern=r"^noop$"))
    app.add_handler(CallbackQueryHandler(contact_reply_callback, pattern=r"^contact_reply:"))
    app.add_handler(CallbackQueryHandler(admin_add_callback, pattern=r"^admin_add$"))
    app.add_handler(CallbackQueryHandler(admin_remove_callback, pattern=r"^admin_remove:"))
    app.add_handler(CallbackQueryHandler(admin_panel_back_callback, pattern=r"^admin_panel$"))
    app.add_handler(CallbackQueryHandler(maintenance_on_callback, pattern=r"^maint_on$"))
    app.add_handler(CallbackQueryHandler(maintenance_off_callback, pattern=r"^maint_off$"))

    # messages
    app.add_handler(MessageHandler(filters.PHOTO, photo_router))
    app.add_handler(MessageHandler(filters.VIDEO, video_router))
    app.add_handler(MessageHandler(filters.Document.ALL, document_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    _start_jobs(app)
    _start_panel()

    logger.info("✅ RDX Hosting Bot started. Panel: %s", panel_url())
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=False)


if __name__ == "__main__":
    main()
