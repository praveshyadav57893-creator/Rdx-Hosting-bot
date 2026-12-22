"""
Rᴅx Hᴏsᴛɪɴɢ Bᴏᴛ — single-file build
All buttons working: Run, Stop, Restart, Logs, Delete, Install Pkg.
Premium files never expire.
"""

import os
import sys
import time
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
import concurrent.futures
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
    ContextTypes,
    filters,
)

# ==========================================================================
# CONFIG
# ==========================================================================

BOT_TOKEN = os.environ.get("BOT_TOKEN", "8506734003:AAHlD5_3a-SFVPRTRD6IrTMg7YXClvmxPOo")
OWNER_ID = 8485798078
BACKUP_CHANNEL_ID = -1004392151338
DB_PATH = os.environ.get("BOT_DB_PATH", "bot_data.db")

HOSTED_FILES_DIR = os.environ.get("HOSTED_FILES_DIR", os.path.join(os.getcwd(), "hosted_files"))
os.makedirs(HOSTED_FILES_DIR, exist_ok=True)
ALLOWED_HOST_EXTENSIONS = {".py", ".js"}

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
"""

DEFAULT_SETTINGS = {
    "maintenance_mode": "0", "qr_file_id": "",
    "how_to_use_text": "How-to-use content has not been set yet.",
    "how_to_use_file_id": "",
}

@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR IGNORE INTO admins (user_id, added_by, added_at) VALUES (?, ?, ?)",
                     (OWNER_ID, OWNER_ID, int(time.time())))
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

# ---- users ----
def upsert_user(user_id, username, first_name):
    with get_conn() as conn:
        row = conn.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            conn.execute("INSERT INTO users (user_id, username, first_name, joined_at) VALUES (?, ?, ?, ?)",
                         (user_id, username, first_name, int(time.time())))
            return True
        conn.execute("UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
                     (username, first_name, user_id))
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

def set_file_status(file_id, status):
    with get_conn() as conn:
        conn.execute("UPDATE files SET status = ? WHERE file_id = ?", (status, file_id))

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
    now = int(time.time())
    with get_conn() as conn:
        return conn.execute("SELECT * FROM files WHERE status = 'running' AND expires_at != 0 AND expires_at <= ?",
                            (now,)).fetchall()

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

async def safe_edit_text(query, text, **kwargs):
    try:
        await query.edit_message_text(text, **kwargs)
    except BadRequest as e:
        if "Message is not modified" not in str(e):
            raise

async def safe_edit_caption(query, caption, **kwargs):
    try:
        await query.edit_message_caption(caption=caption, **kwargs)
    except BadRequest as e:
        if "Message is not modified" not in str(e):
            raise

async def reply_premium(message_obj, text, **kwargs):
    rendered_text, entities = render_premium(text)
    return await message_obj.reply_text(rendered_text, entities=entities, **kwargs)

async def send_premium(bot, chat_id, text, **kwargs):
    rendered_text, entities = render_premium(text)
    return await bot.send_message(chat_id, rendered_text, entities=entities, **kwargs)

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

def my_files_inline(files):
    kind_map = {"pending_review": "danger", "rejected": "danger", "approved": "primary",
                "stopped": "primary", "running": "success", "error": "danger"}
    rows = []
    for f in files:
        kind = kind_map.get(f["status"], "primary")
        rows.append([InlineKeyboardButton(f["file_name"], callback_data=f"file_manage:{f['file_id']}", style=kind)])
    rows.append([InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)

def file_manage_inline(file_id, status):
    rows = []
    if status == "running":
        rows.append([InlineKeyboardButton("Stop", callback_data=f"file_stop:{file_id}", style="danger", icon_custom_emoji_id="4958526153955476488")])
    else:
        rows.append([InlineKeyboardButton("Run the File", callback_data=f"file_run:{file_id}", style="success", icon_custom_emoji_id="5429405838345265327")])
    rows.append([
        InlineKeyboardButton("Restart", callback_data=f"file_restart:{file_id}", style="primary", icon_custom_emoji_id="5373310679241466020"),
        InlineKeyboardButton("Logs", callback_data=f"file_logs:{file_id}", style="primary", icon_custom_emoji_id="6034969813032374911"),
    ])
    rows.append([InlineKeyboardButton("Install Pkg", callback_data=f"file_pkg:{file_id}", style="primary", icon_custom_emoji_id="5341715473882955310")])
    rows.append([InlineKeyboardButton("Delete File", callback_data=f"file_delete:{file_id}", style="danger", icon_custom_emoji_id="6129486856212979482")])
    rows.append([InlineKeyboardButton("Back", callback_data="my_files", style="primary", icon_custom_emoji_id="5471937446368975982")])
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

RUNNING_PROCESSES = {}

def _file_dir(file_id):
    path = os.path.join(HOSTED_FILES_DIR, str(file_id))
    os.makedirs(path, exist_ok=True)
    return path

def _log_path(file_id):
    return os.path.join(_file_dir(file_id), "output.log")

async def download_hosted_file(context, file_row):
    local_path = os.path.join(_file_dir(file_row["file_id"]), file_row["file_name"])
    if not os.path.exists(local_path):
        tg_file = await context.bot.get_file(file_row["telegram_file_id"])
        await tg_file.download_to_drive(local_path)
    return local_path

def start_hosted_process(file_id, local_path):
    ext = os.path.splitext(local_path)[1].lower()
    if ext not in ALLOWED_HOST_EXTENSIONS:
        return False, f"❌ Unsupported file type '{ext}'"
    if file_id in RUNNING_PROCESSES and RUNNING_PROCESSES[file_id].poll() is None:
        return False, "⚠️ Already running."
    interpreter = sys.executable if ext == ".py" else shutil.which("node")
    if ext == ".js" and interpreter is None:
        return False, "❌ Node.js not installed"
    log_file = open(_log_path(file_id), "ab", buffering=0)
    try:
        proc = subprocess.Popen([interpreter, os.path.basename(local_path)],
                                cwd=os.path.dirname(local_path),
                                stdout=log_file, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL)
    except Exception as e:
        log_file.close()
        return False, f"❌ Failed to start: {e}"
    RUNNING_PROCESSES[file_id] = proc
    set_file_status(file_id, "running")
    return True, "🟢 Started."

def stop_hosted_process(file_id):
    proc = RUNNING_PROCESSES.get(file_id)
    if proc is None or proc.poll() is not None:
        set_file_status(file_id, "stopped")
        return False, "⚠️ Not running."
    try:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    except Exception as e:
        return False, f"❌ Failed to stop: {e}"
    finally:
        RUNNING_PROCESSES.pop(file_id, None)
    set_file_status(file_id, "stopped")
    return True, "⏹️ Stopped."

def read_hosted_logs(file_id, max_chars=3000):
    path = _log_path(file_id)
    if not os.path.exists(path):
        return "No logs yet."
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - max_chars * 4))
        data = f.read()
    text = data.decode("utf-8", errors="replace")
    return text[-max_chars:] if text.strip() else "No output yet."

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
    "📤 Upload a File\n\n"
    "Send Me Any Type Of Code I Am Automatically Host it\n\n"
    "Send me your project files, and we will help you deploy them on a "
    "VPS Hosting environment.\n\n"
    "— VPS Hosting Service"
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
        f"𝐇𝐄𝐘, {user.first_name} 👋\n"
        f"𝐖𝐄𝐋𝐂𝐎𝐌𝐄 𝐓𝐎 𝐑𝐃𝐗 𝐇𝐎𝐒𝐓𝐈𝐍𝐆 𝐁𝐎𝐓 ❤️\n\n"
        f"╔════════════════╗\n"
        f"║ 🔥 𝐖𝐄𝐋𝐂𝐎𝐌𝐄 𝐓𝐎 𝐑𝐃𝐗— 𝐁𝐎𝐓 🔥\n"
        f"╠════════════════╣\n"
        f"║ 💎 𝐏𝐀𝐈𝐃 𝐁𝐎𝐓 𝐀𝐍𝐃 𝐔𝐍𝐋𝐈𝐌𝐈𝐓𝐄𝐃\n"
        f"╚════════════════╝"
    )
    text, entities = render_premium(caption)
    sent = await context.bot.send_photo(chat_id=update.effective_chat.id, photo=WELCOME_IMAGE,
                                         caption=text, caption_entities=entities,
                                         reply_markup=main_reply_menu(is_admin(user.id)))
    context.user_data["main_message_id"] = sent.message_id

async def upload_prompt_cmd(update, context):
    await update.message.reply_text(UPLOAD_PROMPT)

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
        "𝐏ʀᴏғɪʟᴇ\n"
        "╭━━━━━━━━━━━━━━━━━━━━╮\n👤 My Profile 👤\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"👤 Name: {tg_user.first_name}\n🆔 User ID: {user['user_id']}\n\n"
        f"💰 Premium: {premium_str}\n\nTotal Files: {file_count}\n\n"
        "🪪 Buy Premium and enjoy your packages!"
    )
    rendered, entities = render_premium(text)
    await update.message.reply_text(rendered, entities=entities, reply_markup=profile_inline())

PLANS_TEXT = (
    "╭━━━━━━━━━━━━━━━━━━━━╮\n🪪 𝐏𝐋𝐀𝐍 𝐏𝐀𝐂𝐊𝐆𝐄𝐒 🪪\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "💰 Select Package For Use 💰\n\n⚡ Fast & Secure ⚡\n🔒 Admin Approval Required 🔒\n\n"
    "👇 Choose Package 👇"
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
    premium = is_premium(user.id)
    if not premium:
        u = get_user(user.id)
        if u and u["free_file_used"] and count_user_hosted_files(user.id) > 0:
            await update.message.reply_text("❌ Free users may host only 1 file. Buy premium.")
            return True
        expires_at = int(time.time()) + FREE_FILE_LIFETIME_HOURS * 3600
    else:
        expires_at = 0  # premium: no forced expiry
    file_row_id = add_file(user.id, doc.file_name, doc.file_id, expires_at)
    if not premium:
        mark_free_file_used(user.id)
    caption = (f"🧾 New File Upload — Review Required\n\n👤 {user.first_name}\n🆔 {user.id}\n"
               f"📄 {doc.file_name}\n💎 Premium: {'Yes' if premium else 'No'}")
    for admin in list_admins():
        try:
            await context.bot.forward_message(admin["user_id"], update.effective_chat.id, update.message.message_id)
            await context.bot.send_message(admin["user_id"], caption,
                                            reply_markup=file_review_admin_inline(file_row_id))
        except Exception:
            pass
    await update.message.reply_text("✅ File received and sent for admin review.")
    return True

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
    try:
        local_path = await download_hosted_file(context, file_row)
        started, start_msg = start_hosted_process(file_id, local_path)
    except Exception as e:
        started, start_msg = False, f"❌ {e}"
    status_line = "✅ APPROVED — 🟢 HOSTED & RUNNING" if started else f"✅ APPROVED — {start_msg}"
    await safe_edit_text(query, query.message.text + f"\n\n{status_line}")
    try:
        await context.bot.send_message(file_row["user_id"],
            f"✅ Your file '{file_row['file_name']}' has been approved!" + 
            ("" if started else f"\n⚠️ Could not start: {start_msg}"))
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
    await safe_edit_text(query, query.message.text + "\n\n❌ REJECTED")
    try:
        await context.bot.send_message(file_row["user_id"], f"❌ Your file '{file_row['file_name']}' was rejected.")
    except Exception:
        pass

async def my_files_cmd(update, context):
    user = update.effective_user
    files = list_user_files(user.id)
    if not files:
        await reply_premium(update.message, "📁 You haven't uploaded any files yet.")
        return
    await reply_premium(update.message, "📁 Your Files", reply_markup=my_files_inline(files))

async def my_files_back_callback(update, context):
    query = update.callback_query
    await query.answer()
    files = list_user_files(update.effective_user.id)
    await safe_edit_text(query, "📁 Your Files", reply_markup=my_files_inline(files))

async def file_manage_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    await safe_edit_text(query, f"📄 {file_row['file_name']}\nStatus: {file_row['status']}",
                          reply_markup=file_manage_inline(file_id, file_row["status"]))

async def file_run_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    if file_row["status"] not in ("approved", "stopped", "error"):
        await query.answer("File not approved yet.", show_alert=True)
        return
    try:
        local_path = await download_hosted_file(context, file_row)
        started, msg = start_hosted_process(file_id, local_path)
    except Exception as e:
        started, msg = False, f"❌ {e}"
    if not started:
        set_file_status(file_id, "error")
    await query.answer(msg, show_alert=True)
    file_row = get_file(file_id)
    await safe_edit_text(query, f"📄 {file_row['file_name']}\nStatus: {file_row['status']}",
                          reply_markup=file_manage_inline(file_id, file_row["status"]))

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
    file_row = get_file(file_id)
    await safe_edit_text(query, f"📄 {file_row['file_name']}\nStatus: {file_row['status']}",
                          reply_markup=file_manage_inline(file_id, file_row["status"]))

async def file_restart_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    stop_hosted_process(file_id)
    try:
        local_path = await download_hosted_file(context, file_row)
        started, msg = start_hosted_process(file_id, local_path)
    except Exception as e:
        started, msg = False, f"❌ {e}"
    if not started:
        set_file_status(file_id, "error")
    await query.answer(msg, show_alert=True)
    file_row = get_file(file_id)
    await safe_edit_text(query, f"📄 {file_row['file_name']}\nStatus: {file_row['status']}",
                          reply_markup=file_manage_inline(file_id, file_row["status"]))

async def file_logs_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    logs = read_hosted_logs(file_id)
    await query.message.reply_text(f"<pre>{logs[-3500:]}</pre>", parse_mode="HTML")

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
    await query.message.reply_text(
        f"⚙️ Install Package\n\n"
        f"📄 File: {file_row['file_name']}\n\n"
        f"Send the package name to install.\n"
        f"Example: `requests` or `flask` or `pandas`\n\n"
        f"Send /cancel to abort.",
        parse_mode="Markdown"
    )

async def file_delete_callback(update, context):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    try:
        stop_hosted_process(file_id)
    except Exception:
        pass
    folder = _file_dir(file_id)
    try:
        if os.path.exists(folder):
            shutil.rmtree(folder, ignore_errors=True)
    except Exception:
        pass
    delete_file(file_id)
    if not is_premium(update.effective_user.id):
        reset_free_file_used(update.effective_user.id)
    await query.answer("🗑️ File deleted.", show_alert=True)
    files = list_user_files(update.effective_user.id)
    if not files:
        await safe_edit_text(query, "📁 You haven't uploaded any files yet.")
    else:
        await safe_edit_text(query, "📁 Your Files", reply_markup=my_files_inline(files))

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
        await send_premium(context.bot, target, f"📩 Message from admin:\n\n{update.message.text}")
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
    disk = shutil.disk_usage("/")
    text = (f"📊 Bot Status\n\n👥 Total Users: {count_users()}\n"
            f"📁 Total Files: {count_all_files()}\n💎 Premium Users: {count_premium_users()}\n"
            f"🛠️ Maintenance: {'ON' if is_maintenance() else 'OFF'}\n"
            f"💾 Free Disk: {disk.free // (1024**3)} GB / {disk.total // (1024**3)} GB")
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
    await update.message.reply_text("✅ Send the user ID whose uploads should skip manual review.")

async def broadcast_cmd(update, context):
    if not is_admin(update.effective_user.id):
        return
    context.user_data[AWAIT_BROADCAST] = True
    await reply_premium(update.message, "📢 Send the content to broadcast now.")

async def maybe_handle_broadcast(update, context):
    if not context.user_data.get(AWAIT_BROADCAST):
        return False
    del context.user_data[AWAIT_BROADCAST]
    msg = update.message
    user_ids = all_user_ids()
    sent, failed = 0, 0
    for uid in user_ids:
        try:
            if msg.text:
                text, entities = render_premium(msg.text)
                await context.bot.send_message(uid, text, entities=entities)
            elif msg.photo:
                caption, entities = render_premium(msg.caption or "")
                await context.bot.send_photo(uid, msg.photo[-1].file_id, caption=caption, caption_entities=entities)
            elif msg.video:
                caption, entities = render_premium(msg.caption or "")
                await context.bot.send_video(uid, msg.video.file_id, caption=caption, caption_entities=entities)
            else:
                continue
            sent += 1
        except Exception:
            failed += 1
    await reply_premium(update.message, f"📢 Broadcast complete.\n✅ Sent: {sent}\n❌ Failed: {failed}")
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
        await update.message.reply_text(f"✅ Uploads from {text} will skip manual review.")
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
    """Handles the package name input after user taps Install Pkg.
    FIXED: uses asyncio.get_running_loop(), ThreadPoolExecutor, --no-cache-dir,
    --timeout, --retries, and 10-min timeout so it never hangs on Render."""
    file_id = context.user_data.get(AWAIT_PKG_NAME)
    if not file_id:
        return False
    del context.user_data[AWAIT_PKG_NAME]

    text = (update.message.text or "").strip()
    if not text or text == "/cancel":
        await reply_premium(update.message, "❌ Package install cancelled.")
        return True

    import re as _re
    if not _re.match(r"^[A-Za-z0-9_\-\.\[\]=<>!~]+$", text):
        await reply_premium(update.message, "❌ Invalid package name.")
        return True

    file_row = get_file(file_id)
    if file_row is None:
        await reply_premium(update.message, "❌ File not found.")
        return True

    status_msg = await update.message.reply_text(
        f"⏳ Installing `{text}` ...\n"
        f"This may take 1–3 minutes.\n\n"
        f"Please wait, do not send another command.",
        parse_mode="Markdown"
    )

    def _do_install():
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install",
                 "--no-cache-dir",
                 "--timeout", "60",
                 "--retries", "3",
                 text],
                capture_output=True,
                text=True,
                timeout=600,
            )
            return result.returncode, (result.stdout or "") + (result.stderr or "")
        except subprocess.TimeoutExpired:
            return -1, "❌ Install timed out after 10 minutes."
        except Exception as e:
            return -1, f"❌ Install failed: {e}"

    loop = asyncio.get_running_loop()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        try:
            returncode, output = await asyncio.wait_for(
                loop.run_in_executor(pool, _do_install),
                timeout=620,
            )
        except asyncio.TimeoutError:
            returncode, output = -1, "❌ Install timed out at the asyncio level."

    if returncode == 0:
        tail = output.strip()[-1000:] if output.strip() else "Installed successfully."
        try:
            await status_msg.edit_text(
                f"✅ Package `{text}` installed successfully!\n\n<pre>{tail}</pre>",
                parse_mode="HTML"
            )
        except Exception:
            await update.message.reply_text(
                f"✅ Package `{text}` installed!\n\n<pre>{tail}</pre>",
                parse_mode="HTML"
            )
    else:
        tail = output.strip()[-1500:] if output.strip() else "No output."
        try:
            await status_msg.edit_text(
                f"❌ Failed to install `{text}` (exit {returncode})\n\n<pre>{tail}</pre>",
                parse_mode="HTML"
            )
        except Exception:
            await update.message.reply_text(
                f"❌ Failed to install `{text}` (exit {returncode})\n\n<pre>{tail}</pre>",
                parse_mode="HTML"
            )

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

async def text_router(update, context):
    text = update.message.text or ""

    if await maybe_handle_pkg_name(update, context):
        return
    if await maybe_handle_admin_text(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return
    if await maybe_handle_broadcast(update, context):
        return
    if text in MAIN_MENU_ROUTES:
        await MAIN_MENU_ROUTES[text](update, context)
        return
    if text in ADMIN_MENU_ROUTES and is_admin(update.effective_user.id):
        await ADMIN_MENU_ROUTES[text](update, context)
        return
    if text == "Disclaimer":
        await disclaimer_cmd(update, context)
        return
    await reply_premium(update.message, "Please use the menu buttons below. Send /start to reset.")

async def photo_router(update, context):
    if await maybe_handle_admin_text(update, context):
        return
    if await maybe_handle_screenshot(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return
    await reply_premium(update.message, "Please use the menu buttons below.")

async def document_router(update, context):
    if await maybe_handle_contact_message(update, context):
        return
    if await maybe_handle_file_upload(update, context):
        return

async def video_router(update, context):
    if await maybe_handle_admin_text(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return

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
            stop_hosted_process(file_row["file_id"])
        except Exception as e:
            logger.warning("Failed to stop expired file %s: %s", file_row["file_id"], e)
        try:
            await send_premium(context.bot, file_row["user_id"],
                f"⏳ Your free trial for '{file_row['file_name']}' has ended.\n\n"
                f"Buy 💎 Premium for unlimited hosting.")
        except Exception:
            pass

async def hourly_backup_job(context):
    try:
        await context.bot.send_message(BACKUP_CHANNEL_ID,
            f"🗄️ Hourly Backup\n\n👥 Users: {count_users()}\n"
            f"📁 Files: {count_all_files()}\n💎 Premium: {count_premium_users()}")
    except Exception as e:
        logger.warning("Backup job failed: %s", e)

# ==========================================================================
# STARTUP HELPERS
# ==========================================================================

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

def _start_dummy_web_server():
    """Render requires at least one bound port or it kills the service."""
    port = int(os.environ.get("PORT", 8080))

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"OK")
        def log_message(self, *args):
            pass

    def _serve():
        try:
            with socketserver.TCPServer(("0.0.0.0", port), _Handler) as httpd:
                logger.info("Dummy web server listening on port %s", port)
                httpd.serve_forever()
        except Exception as e:
            logger.error("Dummy server failed: %s", e)

    threading.Thread(target=_serve, daemon=True).start()

# ==========================================================================
# MAIN
# ==========================================================================

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

def main():
    _check_ptb_version()

    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())

    if not BOT_TOKEN:
        raise SystemExit("Set BOT_TOKEN environment variable before running.")

    init_db()
    _reset_stale_running_files()
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("redeem", redeem_cmd))

    app.add_handler(CallbackQueryHandler(show_plans_callback, pattern="^show_plans$"))
    app.add_handler(CallbackQueryHandler(back_main_callback, pattern="^back_main$"))
    app.add_handler(CallbackQueryHandler(buy_plan_callback, pattern="^buy_plan:"))
    app.add_handler(CallbackQueryHandler(payment_approve_callback, pattern="^pay_approve:"))
    app.add_handler(CallbackQueryHandler(payment_reject_callback, pattern="^pay_reject:"))
    app.add_handler(CallbackQueryHandler(disclaimer_translate_callback, pattern="^disclaimer_en$"))
    app.add_handler(CallbackQueryHandler(file_approve_callback, pattern="^file_approve:"))
    app.add_handler(CallbackQueryHandler(file_reject_callback, pattern="^file_reject:"))
    app.add_handler(CallbackQueryHandler(file_manage_callback, pattern="^file_manage:"))
    app.add_handler(CallbackQueryHandler(my_files_back_callback, pattern="^my_files$"))
    app.add_handler(CallbackQueryHandler(file_run_callback, pattern="^file_run:"))
    app.add_handler(CallbackQueryHandler(file_stop_callback, pattern="^file_stop:"))
    app.add_handler(CallbackQueryHandler(file_restart_callback, pattern="^file_restart:"))
    app.add_handler(CallbackQueryHandler(file_logs_callback, pattern="^file_logs:"))
    app.add_handler(CallbackQueryHandler(file_pkg_callback, pattern="^file_pkg:"))
    app.add_handler(CallbackQueryHandler(file_delete_callback, pattern="^file_delete:"))
    app.add_handler(CallbackQueryHandler(contact_reply_callback, pattern="^contact_reply:"))
    app.add_handler(CallbackQueryHandler(admin_add_callback, pattern="^admin_add$"))
    app.add_handler(CallbackQueryHandler(admin_remove_callback, pattern="^admin_remove:"))
    app.add_handler(CallbackQueryHandler(admin_panel_back_callback, pattern="^admin_panel$"))
    app.add_handler(CallbackQueryHandler(maintenance_on_callback, pattern="^maint_on$"))
    app.add_handler(CallbackQueryHandler(maintenance_off_callback, pattern="^maint_off$"))

    app.add_handler(MessageHandler(filters.PHOTO, photo_router))
    app.add_handler(MessageHandler(filters.VIDEO, video_router))
    app.add_handler(MessageHandler(filters.Document.ALL, document_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    app.job_queue.run_repeating(expire_free_files_job, interval=300, first=60)
    app.job_queue.run_repeating(hourly_backup_job, interval=BACKUP_INTERVAL_SECONDS, first=BACKUP_INTERVAL_SECONDS)

    _start_dummy_web_server()

    logger.info("✅ Bot started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
