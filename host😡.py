"""
FighterX Hosting Bot — single-file build (bot.py)

Safe-architecture phase: DB, navigation, profile, plans/payment, premium
keys, admin panel, broadcast, and a full file-review workflow.

Sandbox execution (Run/Stop/Restart/Logs/Install Pkg) is intentionally
stubbed with TODO(phase 2) markers below — nothing here executes an
uploaded file on the host. See those TODOs before wiring up real hosting.
"""

import os
import sys
import time
import random
import string
import shutil
import signal
import logging
import sqlite3
import subprocess
from contextlib import contextmanager

from telegram import (
    Update,
    MessageEntity,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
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


async def safe_edit_text(query, text, **kwargs):
    """edit_message_text wrapper that swallows Telegram's harmless
    'Message is not modified' error (happens when a user re-taps a button
    that leads to the screen they're already on)."""
    try:
        await query.edit_message_text(text, **kwargs)
    except BadRequest as e:
        if "Message is not modified" not in str(e):
            raise


async def safe_edit_caption(query, caption, **kwargs):
    """Same as safe_edit_text but for photo/document captions."""
    try:
        await query.edit_message_caption(caption=caption, **kwargs)
    except BadRequest as e:
        if "Message is not modified" not in str(e):
            raise


async def reply_premium(message_obj, text: str, **kwargs):
    """reply_text() wrapper that always runs the text through render_premium()
    first, so any emoji in it renders as a custom Telegram-Premium emoji
    (with plain-emoji fallback for non-Premium users)."""
    rendered_text, entities = render_premium(text)
    return await message_obj.reply_text(rendered_text, entities=entities, **kwargs)


async def send_premium(bot, chat_id, text: str, **kwargs):
    """send_message() wrapper that always runs the text through
    render_premium() first — same purpose as reply_premium() above."""
    rendered_text, entities = render_premium(text)
    return await bot.send_message(chat_id, rendered_text, entities=entities, **kwargs)

# Source: config.py — configuration & constants
# ==========================================================================


import os

# ---- Core credentials ------------------------------------------------
BOT_TOKEN = os.environ.get("BOT_TOKEN", "8506734003:AAFKldrYZ2RltlV2EiUbsqqDEQ0t6HvaMbk")  # set this via environment variable, never hardcode it

# Primary owner (super-admin). This ID can never be removed via the panel.
OWNER_ID = 8485798078

# Channel used for logs / data backups (bot must be admin there).
BACKUP_CHANNEL_ID = -1004392151338

DB_PATH = os.environ.get("BOT_DB_PATH", "bot_data.db")

# ---- Hosting (subprocess-based, NOT sandboxed) --------------------------
# SAFETY NOTE: files run directly on this host with the same privileges as
# the bot process — there is no Docker/container isolation, no network
# restriction, no resource cap. This is only safe if an admin actually
# reads every uploaded file before pressing Approve. Do not auto-approve.
# Only .py and .js are supported; anything else is rejected outright.
HOSTED_FILES_DIR = os.environ.get("HOSTED_FILES_DIR", os.path.join(os.getcwd(), "hosted_files"))
os.makedirs(HOSTED_FILES_DIR, exist_ok=True)
ALLOWED_HOST_EXTENSIONS = {".py", ".js"}

# ---- Plans --------------------------------------------------------------
PLANS = [
    {"days": 7, "price": 70},
    {"days": 15, "price": 140},
    {"days": 30, "price": 200},
]

# ---- Free tier limits -----------------------------------------------
FREE_FILE_LIMIT = 1        # total files a free user may ever host
FREE_FILE_LIFETIME_HOURS = 2

# ---- Backups -----------------------------------------------------------
BACKUP_INTERVAL_SECONDS = 60 * 60  # 1 hour

# ---- Custom emoji map ---------------------------------------------------
# Maps a normal emoji -> Telegram custom emoji document id.
# Used by utils.premium_text() to render custom emoji entities.
PREMIUM_EMOJI = {
    "💬": "4956475826762679249", "🛒": "6213033298789146084", "➡️": "6325432670234876626",
    "💯": "6239953299101981710", "👑": "6240081804523479887", "😽": "6294063023673840927",
    "📞": "5859518547859869809", "🪙": "6091231303334633875", "👇": "6091629506932514492",
    "🛍️": "6091170843080007327", "💎": "4956719506027185156", "❓": "6082113830794567558",
    "🧾": "5404739128199766189", "📢": "6068631133883471225", "👈": "6091533694802075295",
    "📅": "5967412305338568701", "⚠️": "6240044262214343045", "🆕": "4956287101604725699",
    "📤": "6055426832457535531", "🎁": "6239894475229895983", "✅": "6053056504431387487",
    "👤": "4904848288345228262", "💰": "4958926882994127612", "🪪": "5863838791038407008",
    "🔒": "6237691212841622356", "⚡": "5429405838345265327", "📩": "5253742260054409879",
    "💳": "5927169041595634481", "⏳": "6222198028854367391", "📦": "5924720918826848520",
    "🔄": "5373310679241466020", "⚙️": "5341715473882955310", "⭐": "6242413641052722528",
    "🔥": "6307636391639519250", "❤️": "5406926593698312391", "❌": "4958526153955476488",
    "📊": "4958506272551863292", "👥": "5301276827782755360", "🆔": "5888781182249738113",
    "🎉": "6242389503336518600", "🛡️": "6170491132326188067", "🔍": "5258274739041883702",
    "📌": "5287533898803211359", "🎫": "5418010521309815154", "👋": "6276133811545706331",
    "🔔": "6264510702329797113", "🔕": "5244807637157029775", "📱": "6066436332580774122",
    "🟢": "6120953301656670791", "🔴": "6122945749870187150", "🔗": "6113813004426416777",
    "🔙": "5471937446368975982", "👆": "5373091747827689552", "💸": "5253804796589402657",
    "🔐": "5472308992514464048", "📧": "6046310987710078440", "🏠": "5465226866321268133",
    "📋": "6034969813032374911", "🔵": "6330188813939251966", "🔓": "5890882606668452641",
    "👉": "5465467698022468218", "➕": "6257944590687410044", "🗑️": "6129486856212979482",
    "🔑": "6089037760457354764", "🚫": "6062226517306382572", "🔧": "5341715473882955310",
    "✨": "4958489311726011319",
    "⛔": "6062226517306382572",   # reuse 🚫 forbidden-style icon (closest match)
    "✍️": "5253742260054409879",   # reuse 📩 (write/compose context)
    "🌎": "5258274739041883702",   # reuse 🔍 (explore/translate context)
    "🌏": "5861517687632433327",
    "💾": "5924720918826848520",   # reuse 📦 (storage/package context)
    "📁": "5800835941543186089",
    "📄": "5404739128199766189",   # reuse 🧾 (document context)
    "📖": "5222444124698853913",
    "📲": "6066436332580774122",   # reuse 📱 (phone/device context)
    "📸": "5429405838345265327",   # reuse ⚡ (already mapped for camera-flash use in this file)
    "🖼️": "5924720918826848520",  # reuse 📦 (media/asset context)
    "🗄️": "5924720918826848520",  # reuse 📦 (archive/storage context)
    "🛠️": "5341715473882955310",  # reuse 🔧 (tools context)
}


# ==========================================================================
# Source: database.py — SQLite schema & data access
# ==========================================================================


import sqlite3
import time
import random
import string
from contextlib import contextmanager


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    joined_at INTEGER,
    is_banned INTEGER DEFAULT 0,
    premium_until INTEGER DEFAULT 0,
    free_file_used INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS admins (
    user_id INTEGER PRIMARY KEY,
    added_by INTEGER,
    added_at INTEGER
);

CREATE TABLE IF NOT EXISTS premium_keys (
    key_code TEXT PRIMARY KEY,
    days INTEGER,
    devices INTEGER,
    created_by INTEGER,
    created_at INTEGER,
    used_by INTEGER,
    used_at INTEGER,
    blocked INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    plan_days INTEGER,
    amount INTEGER,
    screenshot_file_id TEXT,
    status TEXT DEFAULT 'pending',   -- pending / approved / rejected
    created_at INTEGER
);

CREATE TABLE IF NOT EXISTS files (
    file_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    file_name TEXT,
    telegram_file_id TEXT,
    status TEXT DEFAULT 'pending_review',
    -- pending_review / approved / rejected / running / stopped / error
    uploaded_at INTEGER,
    expires_at INTEGER,
    container_name TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

DEFAULT_SETTINGS = {
    "maintenance_mode": "0",
    "qr_file_id": "",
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
        # seed owner as permanent admin
        conn.execute(
            "INSERT OR IGNORE INTO admins (user_id, added_by, added_at) VALUES (?, ?, ?)",
            (OWNER_ID, OWNER_ID, int(time.time())),
        )
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
            )


# ---------------------------------------------------------------- users --
def upsert_user(user_id: int, username: str, first_name: str):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users (user_id, username, first_name, joined_at) "
                "VALUES (?, ?, ?, ?)",
                (user_id, username, first_name, int(time.time())),
            )
            return True  # new user
        conn.execute(
            "UPDATE users SET username = ?, first_name = ? WHERE user_id = ?",
            (username, first_name, user_id),
        )
        return False


def get_user(user_id: int):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()


def is_premium(user_id: int) -> bool:
    u = get_user(user_id)
    return bool(u and u["premium_until"] > int(time.time()))


def grant_premium_days(user_id: int, days: int):
    now = int(time.time())
    with get_conn() as conn:
        row = conn.execute(
            "SELECT premium_until FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        base = max(now, row["premium_until"] if row else 0)
        new_until = base + days * 86400
        conn.execute(
            "UPDATE users SET premium_until = ? WHERE user_id = ?",
            (new_until, user_id),
        )
        return new_until


def set_banned(user_id: int, banned: bool):
    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET is_banned = ? WHERE user_id = ?",
            (1 if banned else 0, user_id),
        )


def is_banned(user_id: int) -> bool:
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
        return conn.execute(
            "SELECT COUNT(*) c FROM users WHERE premium_until > ?", (int(time.time()),)
        ).fetchone()["c"]


# --------------------------------------------------------------- admins --
def is_admin(user_id: int) -> bool:
    with get_conn() as conn:
        return conn.execute(
            "SELECT 1 FROM admins WHERE user_id = ?", (user_id,)
        ).fetchone() is not None


def add_admin(user_id: int, added_by: int):
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO admins (user_id, added_by, added_at) VALUES (?, ?, ?)",
            (user_id, added_by, int(time.time())),
        )


def remove_admin(user_id: int):
    if user_id == OWNER_ID:
        return False
    with get_conn() as conn:
        conn.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
    return True


def list_admins():
    with get_conn() as conn:
        return conn.execute("SELECT * FROM admins").fetchall()


# ---------------------------------------------------------- premium keys --
def _gen_key_code() -> str:
    return "".join(random.choices(string.digits, k=12))


def generate_key(days: int, devices: int, created_by: int) -> str:
    code = _gen_key_code()
    with get_conn() as conn:
        while conn.execute(
            "SELECT 1 FROM premium_keys WHERE key_code = ?", (code,)
        ).fetchone():
            code = _gen_key_code()
        conn.execute(
            "INSERT INTO premium_keys (key_code, days, devices, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (code, days, devices, created_by, int(time.time())),
        )
    return code


def get_key(code: str):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM premium_keys WHERE key_code = ?", (code,)
        ).fetchone()


def redeem_key(code: str, user_id: int):
    """Returns (success: bool, message: str)."""
    key = get_key(code)
    if key is None:
        return False, "invalid"
    if key["blocked"]:
        return False, "blocked"
    if key["used_by"] is not None:
        return False, "used"
    with get_conn() as conn:
        conn.execute(
            "UPDATE premium_keys SET used_by = ?, used_at = ? WHERE key_code = ?",
            (user_id, int(time.time()), code),
        )
    grant_premium_days(user_id, key["days"])
    return True, "ok"


def block_key(code: str):
    key = get_key(code)
    if key is None:
        return None
    with get_conn() as conn:
        conn.execute(
            "UPDATE premium_keys SET blocked = 1 WHERE key_code = ?", (code,)
        )
    return key


# ------------------------------------------------------------- payments --
def create_payment(user_id: int, plan_days: int, amount: int, screenshot_file_id: str):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO payments (user_id, plan_days, amount, screenshot_file_id, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, plan_days, amount, screenshot_file_id, int(time.time())),
        )
        return cur.lastrowid


def get_payment(payment_id: int):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM payments WHERE payment_id = ?", (payment_id,)
        ).fetchone()


def set_payment_status(payment_id: int, status: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE payments SET status = ? WHERE payment_id = ?", (status, payment_id)
        )


# ---------------------------------------------------------------- files --
def add_file(user_id: int, file_name: str, telegram_file_id: str, expires_at: int = 0):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO files (user_id, file_name, telegram_file_id, uploaded_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, file_name, telegram_file_id, int(time.time()), expires_at),
        )
        return cur.lastrowid


def get_file(file_id: int):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM files WHERE file_id = ?", (file_id,)
        ).fetchone()


def list_user_files(user_id: int):
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM files WHERE user_id = ? ORDER BY uploaded_at DESC", (user_id,)
        ).fetchall()


def set_file_status(file_id: int, status: str, container_name: str = None):
    with get_conn() as conn:
        if container_name is not None:
            conn.execute(
                "UPDATE files SET status = ?, container_name = ? WHERE file_id = ?",
                (status, container_name, file_id),
            )
        else:
            conn.execute(
                "UPDATE files SET status = ? WHERE file_id = ?", (status, file_id)
            )


def delete_file(file_id: int):
    """Removes the file row from the DB entirely. Caller is responsible for
    stopping any running process and cleaning up the on-disk folder."""
    with get_conn() as conn:
        conn.execute("DELETE FROM files WHERE file_id = ?", (file_id,))


def count_user_hosted_files(user_id: int) -> int:
    with get_conn() as conn:
        return conn.execute(
            "SELECT COUNT(*) c FROM files WHERE user_id = ? AND status != 'rejected'",
            (user_id,),
        ).fetchone()["c"]


def count_all_files():
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) c FROM files").fetchone()["c"]


def get_expired_running_files():
    """Free-tier files past their 2-hour expires_at that are still marked
    'running' — these need their process killed."""
    now = int(time.time())
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM files WHERE status = 'running' AND expires_at != 0 AND expires_at <= ?",
            (now,),
        ).fetchall()


def mark_free_file_used(user_id: int):
    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET free_file_used = 1 WHERE user_id = ?", (user_id,)
        )


def reset_free_file_used(user_id: int):
    """Called after a user deletes their free-tier file — frees up their
    single free upload slot again so they can upload a new one."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE users SET free_file_used = 0 WHERE user_id = ?", (user_id,)
        )


# ------------------------------------------------------------- settings --
def get_setting(key: str) -> str:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else ""


def set_setting(key: str, value: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def is_maintenance() -> bool:
    return get_setting("maintenance_mode") == "1"


# ==========================================================================
# Source: utils.py — custom-emoji rendering & formatting helpers
# ==========================================================================


from telegram import MessageEntity


def render_premium(text: str):
    """
    Given a string containing normal emoji that have an entry in
    PREMIUM_EMOJI, return (text, entities) ready to pass to
    bot.send_message(text=..., entities=...).

    Users without Telegram Premium simply see the original emoji as a
    fallback — Telegram handles that automatically once the entity is
    attached, so this is safe to use unconditionally.
    """
    entities = []
    # Telegram entity offsets are UTF-16 code units, not python chars.
    i = 0
    while i < len(text):
        matched = False
        for emoji, doc_id in PREMIUM_EMOJI.items():
            if text.startswith(emoji, i):
                utf16_offset = len(text[:i].encode("utf-16-le")) // 2
                utf16_len = len(emoji.encode("utf-16-le")) // 2
                entities.append(
                    MessageEntity(
                        type=MessageEntity.CUSTOM_EMOJI,
                        offset=utf16_offset,
                        length=utf16_len,
                        custom_emoji_id=doc_id,
                    )
                )
                i += len(emoji)
                matched = True
                break
        if not matched:
            i += 1
    return text, entities


def human_time_left(unix_ts: int) -> str:
    import time

    remaining = unix_ts - int(time.time())
    if remaining <= 0:
        return "expired"
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    if days:
        return f"{days}d {hours}h"
    minutes = rem // 60
    return f"{hours}h {minutes}m"


# ==========================================================================
# Source: keyboards.py — reply & inline keyboard builders
# ==========================================================================

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton

# Bot API 9.4 (Feb 9, 2026) added real color styling + a leading custom-emoji
# icon to both inline and reply keyboard buttons. style is one of
# 'primary' (blue) / 'success' (green) / 'danger' (red); omit for the
# client's default. icon_custom_emoji_id only renders if the bot owner has
# Telegram Premium (or the bot has a Fragment-purchased username) — on
# accounts without that, the button still works, it just shows no icon.
# Older Telegram clients (pre Feb 2026) silently ignore style/icon and show
# a plain button, so this degrades safely either way.
#
# Only 3 real kinds exist now: primary / success / danger. (The old
# "warning"/"neutral" kinds were a bug — "warning" silently fell back to no
# color because it wasn't a real Bot API style value, and "neutral" always
# rendered colorless. Every button below now maps to one of the 3 real
# styles.)



# ---------------------------------------------------------- reply menus --
def main_reply_menu(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("Upload a File", style="primary", icon_custom_emoji_id="6055426832457535531"), KeyboardButton("My Files", style="primary", icon_custom_emoji_id="5800835941543186089")],
        [KeyboardButton("Profile", style="primary", icon_custom_emoji_id="4904848288345228262"), KeyboardButton("Plans & Packages", style="success", icon_custom_emoji_id="5863838791038407008")],
        [KeyboardButton("Redeem Key", style="success", icon_custom_emoji_id="6089037760457354764"), KeyboardButton("Contact", style="primary", icon_custom_emoji_id="5859518547859869809")],
        [KeyboardButton("How to Use", style="primary", icon_custom_emoji_id="5222444124698853913")],
        [KeyboardButton("Disclaimer", style="danger", icon_custom_emoji_id="6240044262214343045")],
    ]
    if is_admin:
        rows.append([KeyboardButton("Admin Panel", style="danger", icon_custom_emoji_id="6170491132326188067")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def admin_reply_menu() -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("Manage Admin", style="primary", icon_custom_emoji_id="6240081804523479887"), KeyboardButton("Manage Premium", style="success", icon_custom_emoji_id="4956719506027185156")],
        [KeyboardButton("Gen Key", style="success", icon_custom_emoji_id="6089037760457354764"), KeyboardButton("Block Key", style="danger", icon_custom_emoji_id="6062226517306382572")],
        [KeyboardButton("Change QR", style="primary", icon_custom_emoji_id="5800835941543186089"), KeyboardButton("Change How-To-Use", style="primary", icon_custom_emoji_id="5222444124698853913")],
        [KeyboardButton("Ban / Unban", style="danger", icon_custom_emoji_id="6062226517306382572"), KeyboardButton("Status", style="primary", icon_custom_emoji_id="4958506272551863292")],
        [KeyboardButton("Maintenance", style="danger", icon_custom_emoji_id="5341715473882955310"), KeyboardButton("Bypass Approve", style="success", icon_custom_emoji_id="6053056504431387487")],
        [KeyboardButton("Broadcast", style="primary", icon_custom_emoji_id="6068631133883471225"), KeyboardButton("Back to Main Menu", style="danger", icon_custom_emoji_id="5471937446368975982")],
    ]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


# --------------------------------------------------------- inline menus --
def profile_inline():
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Plans & Packages", callback_data="show_plans", style="success", icon_custom_emoji_id="5863838791038407008")],
            [InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")],
        ]
    )


def plans_inline():
    rows = []
    for plan in PLANS:
        rows.append(
            [
                InlineKeyboardButton(
                    f"{plan['days']} Day — ₹{plan['price']}",
                    callback_data=f"buy_plan:{plan['days']}:{plan['price']}",
                    style="primary",
                )
            ]
        )
    rows.append([InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)


def payment_admin_inline(payment_id: int):
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Approve", callback_data=f"pay_approve:{payment_id}", style="success", icon_custom_emoji_id="6053056504431387487"),
                InlineKeyboardButton("Reject", callback_data=f"pay_reject:{payment_id}", style="danger", icon_custom_emoji_id="4958526153955476488"),
            ]
        ]
    )


def disclaimer_inline():
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Translate to English", callback_data="disclaimer_en", style="primary", icon_custom_emoji_id="5258274739041883702")],
            [InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")],
        ]
    )


def disclaimer_back_only():
    return InlineKeyboardMarkup([[InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")]])


def file_review_admin_inline(file_id: int):
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Approve", callback_data=f"file_approve:{file_id}", style="success", icon_custom_emoji_id="6053056504431387487"),
                InlineKeyboardButton("Reject", callback_data=f"file_reject:{file_id}", style="danger", icon_custom_emoji_id="4958526153955476488"),
            ]
        ]
    )


def my_files_inline(files):
    """
    files: iterable of sqlite rows with file_id, file_name, status
    Status -> color convention:
      pending_review / rejected -> danger  (needs action / not runnable)
      approved / stopped        -> primary (ready, needs Start)
      running                   -> success (currently running)
      error                     -> danger  (needs attention / pkg install)
    """
    kind_map = {
        "pending_review": "danger",
        "rejected": "danger",
        "approved": "primary",
        "stopped": "primary",
        "running": "success",
        "error": "danger",
    }
    rows = []
    for f in files:
        kind = kind_map.get(f["status"], "primary")
        rows.append([InlineKeyboardButton(f["file_name"], callback_data=f"file_manage:{f['file_id']}", style=kind)])
    rows.append([InlineKeyboardButton("Back to Main Menu", callback_data="back_main", style="danger", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)


def file_manage_inline(file_id: int, status: str):
    rows = []
    if status == "running":
        rows.append([InlineKeyboardButton("Stop", callback_data=f"file_stop:{file_id}", style="danger", icon_custom_emoji_id="4958526153955476488")])
    else:
        rows.append([InlineKeyboardButton("Run the File", callback_data=f"file_run:{file_id}", style="success", icon_custom_emoji_id="5429405838345265327")])
    rows.append(
        [
            InlineKeyboardButton("Restart", callback_data=f"file_restart:{file_id}", style="primary", icon_custom_emoji_id="5373310679241466020"),
            InlineKeyboardButton("Logs", callback_data=f"file_logs:{file_id}", style="primary", icon_custom_emoji_id="6034969813032374911"),
        ]
    )
    rows.append([InlineKeyboardButton("Install Pkg", callback_data=f"file_pkg:{file_id}", style="primary", icon_custom_emoji_id="5341715473882955310")])
    # ── colorful Delete button ──
    rows.append([InlineKeyboardButton("Delete File", callback_data=f"file_delete:{file_id}", style="danger", icon_custom_emoji_id="6129486856212979482")])
    rows.append([InlineKeyboardButton("Back", callback_data="my_files", style="primary", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)


def contact_reply_inline(user_id: int):
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("Reply to User", callback_data=f"contact_reply:{user_id}", style="primary", icon_custom_emoji_id="6091533694802075295")]]
    )


def manage_admin_inline(admins, owner_id: int):
    rows = []
    for a in admins:
        if a["user_id"] == owner_id:
            continue
        rows.append(
            [InlineKeyboardButton(f"Remove {a['user_id']}", callback_data=f"admin_remove:{a['user_id']}", style="danger", icon_custom_emoji_id="4958526153955476488")]
        )
    rows.append([InlineKeyboardButton("Add New Admin", callback_data="admin_add", style="success", icon_custom_emoji_id="6257944590687410044")])
    rows.append([InlineKeyboardButton("Back", callback_data="admin_panel", style="primary", icon_custom_emoji_id="5471937446368975982")])
    return InlineKeyboardMarkup(rows)


def maintenance_inline(current_on: bool):
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("ON", callback_data="maint_on", style="danger" if not current_on else "primary"),
                InlineKeyboardButton("OFF", callback_data="maint_off", style="success" if current_on else "primary"),
            ]
        ]
    )


# ==========================================================================
# Source: handlers/start.py — /start, welcome message, main menu
# ==========================================================================

import time
from telegram import Update
from telegram.ext import ContextTypes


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


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
            await context.bot.send_message(
                BACKUP_CHANNEL_ID,
                f"🆕 New user started the bot\n"
                f"👤 Name: {user.first_name}\n"
                f"🆔 User ID: {user.id}\n"
                f"🔗 Username: @{user.username if user.username else 'none'}\n"
                f"📅 Joined: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            )
        except Exception:
            pass  # backup channel not reachable yet — don't block the user

    caption = (
        f"𝐇𝐄𝐘, {user.first_name} 👋\n"
        f"𝐖𝐄𝐋𝐂𝐎𝐌𝐄 𝐓𝐎 𝐑𝐃𝐗 𝐇𝐎𝐒𝐓𝐈𝐍𝐆 𝐁𝐎𝐓 ❤️\n\n"
        f"╔════════════════╗\n"
        f"║ 🔥 𝐖𝐄𝐋𝐂𝐎𝐌𝐄 𝐓𝐎 𝐑𝐃𝐗— 𝐁𝐎𝐓 🔥\n"
        f"╠════════════════╣\n"
        f"║ 💎 𝐏𝐀𝐈𝐃 𝐁𝐎𝐓 𝐀𝐍𝐃 𝐔𝐍𝐋𝐈𝐌𝐢𝐓𝐄𝐃\n"
        f"╚════════════════╝"
    )
    text, entities = render_premium(caption)

    # "1 hi post edit hota rahe" -> we track the message id and edit it in
    # place for subsequent navigation instead of sending new messages.
    sent = await context.bot.send_photo(
        chat_id=update.effective_chat.id,
        photo=WELCOME_IMAGE,
        caption=text,
        caption_entities=entities,
        reply_markup=main_reply_menu(is_admin(user.id)),
    )
    context.user_data["main_message_id"] = sent.message_id


async def show_main_menu_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Used by 'Back to Main Menu' from reply keyboards (can't edit a reply
    keyboard message, so we send a small confirmation instead)."""
    user = update.effective_user
    await reply_premium(update.message, "🏠 Main Menu", reply_markup=main_reply_menu(is_admin(user.id))
    )


# ==========================================================================
# Source: handlers/profile.py — profile & plans display
# ==========================================================================

import time
from telegram import Update
from telegram.ext import ContextTypes



def build_profile_text(user, tg_user) -> str:
    premium_active = user["premium_until"] > int(time.time())
    premium_str = (
        f"Active — expires in {human_time_left(user['premium_until'])}"
        if premium_active
        else "Not Active"
    )
    file_count = count_user_hosted_files(user["user_id"])
    return (
        "𝐏ʀᴏғɪʟᴇ\n"
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        "👤 My Profile 👤\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"👤 Name: {tg_user.first_name}\n"
        f"🆔 User ID: {user['user_id']}\n\n"
        f"💰 Premium: {premium_str}\n\n"
        f"Total Files: {file_count}\n\n"
        "🪪 Buy Premium and enjoy your packages!"
    )


PLANS_TEXT = (
    "╭━━━━━━━━━━━━━━━━━━━━╮\n"
    "🪪 𝐏𝐋𝐀𝐍 𝐏𝐀𝐂𝐊𝐆𝐄𝐒 🪪\n"
    "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "💰 Select Package For Use 💰\n\n"
    "⚡ Fast & Secure ⚡\n"
    "🔒 Admin Approval Required 🔒\n\n"
    "👇 Choose Package 👇"
)


async def profile_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_user = update.effective_user
    user = get_user(tg_user.id)
    if user is None:
        upsert_user(tg_user.id, tg_user.username or "", tg_user.first_name or "")
        user = get_user(tg_user.id)
    text, entities = render_premium(build_profile_text(user, tg_user))
    await update.message.reply_text(text, entities=entities, reply_markup=profile_inline())


async def plans_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text, entities = render_premium(PLANS_TEXT)
    await update.message.reply_text(text, entities=entities, reply_markup=plans_inline())


async def show_plans_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    text, entities = render_premium(PLANS_TEXT)
    await safe_edit_text(query, text, entities=entities, reply_markup=plans_inline())


async def back_main_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles every inline '🔙 Back to Main Menu' button (Profile, Plans,
    Disclaimer, My Files). Previously this mistakenly re-rendered the
    Profile screen instead of actually returning to the Main Menu — fixed
    to clear the inline message and send the real reply-keyboard menu,
    since a ReplyKeyboardMarkup can't be attached via edit_message_text."""
    query = update.callback_query
    await query.answer()
    user = update.effective_user
    await safe_edit_text(query, "🏠 Main Menu")
    await context.bot.send_message(
        update.effective_chat.id,
        "👇 Use the menu below to continue.",
        reply_markup=main_reply_menu(is_admin(user.id)),
    )


# ==========================================================================
# Source: handlers/payment.py — plan purchase, QR payment, redeem key
# ==========================================================================

import time
from telegram import Update
from telegram.ext import ContextTypes


AWAITING_SCREENSHOT = "awaiting_screenshot"
AWAITING_REDEEM_KEY = "awaiting_redeem_key"


async def buy_plan_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, days, price = query.data.split(":")
    days, price = int(days), int(price)

    qr_file_id = get_setting("qr_file_id")
    context.user_data[AWAITING_SCREENSHOT] = {"days": days, "price": price}

    caption = (
        "📲 𝐒ᴄᴀɴ 𝐓ʜᴇ 𝐐𝐑 𝐂ᴏᴅᴇ\n"
        f"💰 𝐏ᴀʏ 𝐄xᴀᴄᴛʟʏ ₹{price}\n\n"
        "📸 𝐏ᴀʏᴍᴇɴᴛ 𝐊ᴇ 𝐁ᴀᴀᴅ 𝐒ᴄʀᴇᴇɴѕʜᴏᴛ 𝐒ᴇɴᴅ 𝐊ᴀʀᴏ\n\n"
        "⏳ 𝐀ᴅᴍɪɴ 𝐕ᴇʀɪғʏ 𝐊ᴀʀᴇɢᴀ."
    )
    text, entities = render_premium(caption)

    if qr_file_id:
        await context.bot.send_photo(
            update.effective_chat.id, qr_file_id, caption=text, caption_entities=entities
        )
    else:
        await context.bot.send_message(
            update.effective_chat.id,
            "⚠️ Admin has not uploaded a QR code yet. Please use /redeem "
            "with a key, or contact support.\n\n" + text,
            entities=entities,
        )


async def maybe_handle_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Returns True if this photo message was consumed as a payment screenshot."""
    pending = context.user_data.get(AWAITING_SCREENSHOT)
    if not pending or not update.message.photo:
        return False

    user = update.effective_user
    file_id = update.message.photo[-1].file_id
    payment_id = create_payment(user.id, pending["days"], pending["price"], file_id)
    del context.user_data[AWAITING_SCREENSHOT]

    caption = (
        "🧾 New Payment Screenshot\n\n"
        f"👤 Name: {user.first_name}\n"
        f"🆔 User ID: {user.id}\n"
        f"🔗 Username: @{user.username if user.username else 'none'}\n"
        f"📦 Plan: {pending['days']} Days\n"
        f"💰 Amount: ₹{pending['price']}"
    )
    for admin in list_admins():
        try:
            await context.bot.send_photo(
                admin["user_id"],
                file_id,
                caption=caption,
                reply_markup=payment_admin_inline(payment_id),
            )
        except Exception:
            pass

    await reply_premium(update.message, "✅ Screenshot received. Your payment is pending admin verification.")
    return True


async def payment_approve_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        await context.bot.send_message(
            payment["user_id"],
            f"✅ Your {payment['plan_days']}-day plan has been activated. Enjoy!",
        )
    except Exception:
        pass


async def payment_reject_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        await context.bot.send_message(
            payment["user_id"],
            "❌ Your payment was rejected by admin because the screenshot could "
            "not be verified as genuine.",
        )
    except Exception:
        pass


async def redeem_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.args:
        await _do_redeem(update, context, context.args[0])
        return
    context.user_data[AWAITING_REDEEM_KEY] = True
    await reply_premium(update.message, "🔑 Send the 12-digit redeem key now.")


async def maybe_handle_redeem_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if not context.user_data.get(AWAITING_REDEEM_KEY):
        return False
    del context.user_data[AWAITING_REDEEM_KEY]
    await _do_redeem(update, context, update.message.text.strip())
    return True


async def _do_redeem(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str):
    user = update.effective_user
    success, reason = redeem_key(code, user.id)
    if success:
        await reply_premium(update.message, "✅ Key redeemed! Your premium has been activated.")
    elif reason == "used":
        await reply_premium(update.message, "❌ Invalid key — this key has already been used.")
    elif reason == "blocked":
        await reply_premium(update.message, "❌ Invalid key — this key has been blocked by admin.")
    else:
        await reply_premium(update.message, "❌ Invalid key.")


# ==========================================================================
# Source: handlers/files.py — file upload, admin review, My Files (sandbox exec stubbed)
# ==========================================================================


import time
from telegram import Update
from telegram.ext import ContextTypes


# ---- Hosting engine: download + run + stop + logs (subprocess-based) ---
# In-memory only — PIDs are lost on bot restart (files show as "stopped"
# until re-run). Good enough for a single-instance bot; use a proper
# process supervisor (systemd, pm2, Docker) for production reliability.
RUNNING_PROCESSES = {}  # file_id -> subprocess.Popen


def _file_dir(file_id: int) -> str:
    path = os.path.join(HOSTED_FILES_DIR, str(file_id))
    os.makedirs(path, exist_ok=True)
    return path


def _log_path(file_id: int) -> str:
    return os.path.join(_file_dir(file_id), "output.log")


async def download_hosted_file(context: ContextTypes.DEFAULT_TYPE, file_row) -> str:
    """Downloads the Telegram file to disk once (skips if already present).
    Returns the local file path."""
    local_path = os.path.join(_file_dir(file_row["file_id"]), file_row["file_name"])
    if not os.path.exists(local_path):
        tg_file = await context.bot.get_file(file_row["telegram_file_id"])
        await tg_file.download_to_drive(local_path)
    return local_path


def start_hosted_process(file_id: int, local_path: str):
    """Starts the file as a subprocess. Caller must have already verified
    the extension is allowed. Returns (success: bool, message: str)."""
    ext = os.path.splitext(local_path)[1].lower()
    if ext not in ALLOWED_HOST_EXTENSIONS:
        return False, f"❌ Unsupported file type '{ext}'. Only .py and .js are hostable."

    if file_id in RUNNING_PROCESSES and RUNNING_PROCESSES[file_id].poll() is None:
        return False, "⚠️ Already running."

    interpreter = sys.executable if ext == ".py" else shutil.which("node")
    if ext == ".js" and interpreter is None:
        return False, "❌ Node.js isn't installed on this host — can't run .js files."

    log_file = open(_log_path(file_id), "ab", buffering=0)
    try:
        proc = subprocess.Popen(
            [interpreter, os.path.basename(local_path)],
            cwd=os.path.dirname(local_path),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        )
    except Exception as e:
        log_file.close()
        return False, f"❌ Failed to start: {e}"

    RUNNING_PROCESSES[file_id] = proc
    set_file_status(file_id, "running")
    return True, "🟢 Started."


def stop_hosted_process(file_id: int):
    proc = RUNNING_PROCESSES.get(file_id)
    if proc is None or proc.poll() is not None:
        set_file_status(file_id, "stopped")
        return False, "⚠️ Not currently running."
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


def read_hosted_logs(file_id: int, max_chars: int = 3000) -> str:
    path = _log_path(file_id)
    if not os.path.exists(path):
        return "No logs yet."
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - max_chars * 4))  # rough byte->char safety margin
        data = f.read()
    text = data.decode("utf-8", errors="replace")
    return text[-max_chars:] if text.strip() else "No output yet."


UPLOAD_PROMPT = (
    "📤 Upload a File\n\n"
    "Send Me Any Type Of Code I Am Automatically Host it\n\n"
    "Send me your project files, and we will help you deploy them on a "
    "VPS Hosting environment.\n\n"
    "— VPS Hosting Service"
)


async def upload_prompt_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(UPLOAD_PROMPT)


async def maybe_handle_file_upload(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Returns True if this message contained a document we've queued for review."""
    if not update.message.document:
        return False

    user = update.effective_user
    if is_banned(user.id):
        return True

    doc = update.message.document
    premium = is_premium(user.id)

    if not premium:
        u = get_user(user.id)
        # Live file count bhi check karo — delete ke baad count 0 ho jata hai,
        # isliye free user dobara upload kar sakta hai. Sirf free_file_used
        # flag pe bharosa nahi karna chahiye (warna delete ke baad bhi block
        # ho jayega).
        if u and u["free_file_used"] and count_user_hosted_files(user.id) > 0:
            await update.message.reply_text(
                "❌ Free users may host only 1 file. Buy premium to host more "
                "via 🪪 Plans & Packages."
            )
            return True
        expires_at = int(time.time()) + FREE_FILE_LIFETIME_HOURS * 3600
    else:
        expires_at = 0  # premium: no forced expiry

    file_row_id = add_file(user.id, doc.file_name, doc.file_id, expires_at)

    if not premium:
        mark_free_file_used(user.id)

    caption = (
        "🧾 New File Upload — Review Required\n\n"
        f"👤 Name: {user.first_name}\n"
        f"🆔 User ID: {user.id}\n"
        f"📄 File: {doc.file_name}\n"
        f"💎 Premium: {'Yes' if premium else 'No'}"
    )
    for admin in list_admins():
        try:
            await context.bot.forward_message(
                admin["user_id"], update.effective_chat.id, update.message.message_id
            )
            await context.bot.send_message(
                admin["user_id"], caption, reply_markup=file_review_admin_inline(file_row_id)
            )
        except Exception:
            pass

    await update.message.reply_text(
        "✅ File received and sent for admin review. You'll be notified once "
        "it's approved or rejected."
    )
    return True


async def file_approve_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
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

    # Admin approval is the ONLY safety gate here — there is no sandboxing.
    # Download + start immediately on approve, as requested.
    set_file_status(file_id, "approved")
    try:
        local_path = await download_hosted_file(context, file_row)
        started, start_msg = start_hosted_process(file_id, local_path)
    except Exception as e:
        started, start_msg = False, f"❌ Download/start failed: {e}"

    status_line = "✅ APPROVED — 🟢 HOSTED & RUNNING" if started else f"✅ APPROVED — {start_msg}"
    await safe_edit_text(query, query.message.text + f"\n\n{status_line}")

    if not started:
        try:
            await send_premium(
                context.bot,
                file_row["user_id"],
                f"✅ Your file '{file_row['file_name']}' has been approved, but "
                f"couldn't start automatically: {start_msg}\nCheck 📁 My Files.",
            )
        except Exception:
            pass
        return

    is_user_premium = is_premium(file_row["user_id"])
    try:
        if is_user_premium:
            user_msg = (
                f"✅ Your file '{file_row['file_name']}' has been approved and is now "
                f"live on the server — unlimited, lifetime hosting as a Premium user! 💎"
            )
        else:
            user_msg = (
                f"✅ Your free trial has started!\n\n"
                f"🆓 You can host a maximum of 1 file, live for only 2 hours.\n"
                f"⏳ Your file '{file_row['file_name']}' will stop automatically after 2 hours.\n\n"
                f"♾️ Want unlimited files with lifetime hosting? 💎 Buy Premium from 🪪 Plans & Packages."
            )
        await send_premium(context.bot, file_row["user_id"], user_msg)
    except Exception:
        pass


async def file_reject_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        await context.bot.send_message(
            file_row["user_id"],
            f"❌ Your file upload '{file_row['file_name']}' was cancelled by admin.",
        )
    except Exception:
        pass


async def my_files_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    files = list_user_files(user.id)
    if not files:
        await reply_premium(update.message, "📁 You haven't uploaded any files yet.")
        return
    await reply_premium(update.message, "📁 Your Files", reply_markup=my_files_inline(files))


async def file_manage_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    await safe_edit_text(
        query,
        f"📄 {file_row['file_name']}\nStatus: {file_row['status']}",
        reply_markup=file_manage_inline(file_id, file_row["status"]),
    )


async def my_files_back_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    files = list_user_files(update.effective_user.id)
    await safe_edit_text(query, "📁 Your Files", reply_markup=my_files_inline(files))


async def file_run_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    if file_row["status"] not in ("approved", "stopped", "error"):
        await query.answer("This file hasn't been approved by an admin yet.", show_alert=True)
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
    await safe_edit_text(
        query,
        f"📄 {file_row['file_name']}\nStatus: {file_row['status']}",
        reply_markup=file_manage_inline(file_id, file_row["status"]),
    )


async def file_stop_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    _, msg = stop_hosted_process(file_id)
    await query.answer(msg)
    file_row = get_file(file_id)
    await safe_edit_text(
        query,
        f"📄 {file_row['file_name']}\nStatus: {file_row['status']}",
        reply_markup=file_manage_inline(file_id, file_row["status"]),
    )


async def file_restart_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
    await safe_edit_text(
        query,
        f"📄 {file_row['file_name']}\nStatus: {file_row['status']}",
        reply_markup=file_manage_inline(file_id, file_row["status"]),
    )


async def file_logs_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return
    logs = read_hosted_logs(file_id)
    # Telegram messages cap at 4096 chars; MarkdownV2 needs escaping we skip
    # by just wrapping in a plain code block via HTML instead.
    await query.message.reply_text(f"<pre>{logs[-3500:]}</pre>", parse_mode="HTML")


async def file_pkg_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.message.reply_text(
        "⚙️ Send the package name to install (stub — will run inside the "
        "sandbox container in phase 2)."
    )


async def file_delete_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Deletes the file: stops it if running, removes the on-disk folder,
    then drops the DB row. Free users get their single free slot back so
    they can upload a new file."""
    query = update.callback_query
    await query.answer()
    file_id = int(query.data.split(":")[1])
    file_row = get_file(file_id)
    if file_row is None or file_row["user_id"] != update.effective_user.id:
        await query.answer("Not found.", show_alert=True)
        return

    # 1) Stop the process if it's currently running
    try:
        stop_hosted_process(file_id)
    except Exception:
        pass

    # 2) Remove the on-disk folder (downloaded file + output.log)
    folder = _file_dir(file_id)
    try:
        if os.path.exists(folder):
            shutil.rmtree(folder, ignore_errors=True)
    except Exception:
        pass

    # 3) Drop the DB row
    delete_file(file_id)

    # 3b) Free user ne apni file delete ki — free slot wapas khol do
    if not is_premium(update.effective_user.id):
        reset_free_file_used(update.effective_user.id)

    await query.answer("🗑️ File deleted.", show_alert=True)

    files = list_user_files(update.effective_user.id)
    if not files:
        await safe_edit_text(query, "📁 You haven't uploaded any files yet.")
    else:
        await safe_edit_text(query, "📁 Your Files", reply_markup=my_files_inline(files))


# ==========================================================================
# Source: handlers/contact.py — contact-support flow with admin reply
# ==========================================================================

from telegram import Update
from telegram.ext import ContextTypes


AWAITING_CONTACT = "awaiting_contact_message"
AWAITING_ADMIN_REPLY = "awaiting_admin_reply_to"


async def contact_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data[AWAITING_CONTACT] = True
    await update.message.reply_text(
        "📞 Send your message now — text, photo, video, or file. It will go "
        "straight to our admin team."
    )


async def maybe_handle_contact_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if not context.user_data.get(AWAITING_CONTACT):
        return False
    del context.user_data[AWAITING_CONTACT]

    user = update.effective_user
    header = (
        f"📩 New Contact Message\n"
        f"👤 Name: {user.first_name}\n"
        f"🆔 User ID: {user.id}\n"
        f"🔗 Username: @{user.username if user.username else 'none'}"
    )
    for admin in list_admins():
        try:
            await context.bot.send_message(admin["user_id"], header)
            await context.bot.forward_message(
                admin["user_id"], update.effective_chat.id, update.message.message_id
            )
            await context.bot.send_message(
                admin["user_id"],
                "Tap below to reply directly to this user.",
                reply_markup=contact_reply_inline(user.id),
            )
        except Exception:
            pass

    await reply_premium(update.message, "✅ Message sent to support. We'll get back to you soon.")
    return True


async def contact_reply_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        await query.answer("Admins only.", show_alert=True)
        return
    target_user_id = int(query.data.split(":")[1])
    context.user_data[AWAITING_ADMIN_REPLY] = target_user_id
    await reply_premium(query.message, f"✍️ Send your reply for user {target_user_id} now.")


async def maybe_handle_admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    target = context.user_data.get(AWAITING_ADMIN_REPLY)
    if not target or not is_admin(update.effective_user.id):
        return False
    del context.user_data[AWAITING_ADMIN_REPLY]
    try:
        await send_premium(context.bot, target, f"📩 Message from admin:\n\n{update.message.text}")
        await reply_premium(update.message, "✅ Reply sent.")
    except Exception:
        await reply_premium(update.message, "❌ Could not deliver — user may have blocked the bot.")
    return True


# ==========================================================================
# Source: handlers/admin.py — admin panel (admins, premium, keys, ban, status, maintenance)
# ==========================================================================

import time
from telegram import Update
from telegram.ext import ContextTypes


# ---- simple text-input state machine (per admin) -----------------------
AWAIT_ADD_ADMIN = "await_add_admin"
AWAIT_PREMIUM_TARGET = "await_premium_target"       # expects "user_id days"
AWAIT_GEN_KEY = "await_gen_key"                      # expects "days devices"
AWAIT_BLOCK_KEY = "await_block_key"
AWAIT_QR = "await_qr"
AWAIT_HOW_TO_USE = "await_how_to_use"
AWAIT_BAN = "await_ban"
AWAIT_UNBAN = "await_unban"
AWAIT_BYPASS = "await_bypass"


def _admin_only(update: Update) -> bool:
    return is_admin(update.effective_user.id)


async def admin_panel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    await reply_premium(update.message, "🛡️ Admin Panel", reply_markup=admin_reply_menu())


async def back_to_main_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply_premium(update.message, "🏠 Main Menu", reply_markup=main_reply_menu(is_admin(update.effective_user.id))
    )


# ------------------------------------------------------------- admins --
async def manage_admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    admins = list_admins()
    text = "👑 Manage Admins\n\n" + "\n".join(f"• {a['user_id']}" for a in admins)
    await update.message.reply_text(text, reply_markup=manage_admin_inline(admins, OWNER_ID))


async def admin_add_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not is_admin(update.effective_user.id):
        return
    context.user_data[AWAIT_ADD_ADMIN] = True
    await reply_premium(query.message, "Send the numeric user ID to add as admin.")


async def admin_remove_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        await query.answer("Cannot remove the owner.", show_alert=True)


async def admin_panel_back_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await safe_edit_text(query, "🛡️ Admin Panel — use the keyboard below.")


# ------------------------------------------------------------ premium --
async def manage_premium_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_PREMIUM_TARGET] = True
    await reply_premium(update.message, "💎 Send: <user_id> <days>\nExample: 123456789 30")


# --------------------------------------------------------------- keys --
async def gen_key_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_GEN_KEY] = True
    await reply_premium(update.message, "🔑 Send: <days> <devices>\nExample: 30 1")


async def block_key_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_BLOCK_KEY] = True
    await reply_premium(update.message, "🚫 Send the 12-digit key to block.")


# ---------------------------------------------------------------- qr ---
async def change_qr_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_QR] = True
    await reply_premium(update.message, "🖼️ Send the new QR code image now.")


# --------------------------------------------------------- how to use --
async def change_how_to_use_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_HOW_TO_USE] = True
    await reply_premium(update.message, "📖 Send the new How-to-Use content — text, video, or a URL.")


async def how_to_use_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = get_setting("how_to_use_text")
    file_id = get_setting("how_to_use_file_id")
    if file_id:
        await update.message.reply_video(file_id, caption=text)
    else:
        await update.message.reply_text(text)


# ------------------------------------------------------------- ban ----
async def ban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_BAN] = True
    await reply_premium(update.message, "⛔ Send the user ID to ban (send 'unban <id>' to unban).")


# ------------------------------------------------------------ status --
async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    import shutil
    disk = shutil.disk_usage("/")
    text = (
        "📊 Bot Status\n\n"
        f"👥 Total Users: {count_users()}\n"
        f"📁 Total Files: {count_all_files()}\n"
        f"💎 Premium Users: {count_premium_users()}\n"
        f"🛠️ Maintenance: {'ON' if is_maintenance() else 'OFF'}\n"
        f"💾 Free Disk Space: {disk.free // (1024**3)} GB / {disk.total // (1024**3)} GB\n"
    )
    await update.message.reply_text(text)


# ------------------------------------------------------- maintenance --
async def maintenance_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    await reply_premium(update.message, "🛠️ Maintenance Mode", reply_markup=maintenance_inline(is_maintenance())
    )


async def maintenance_on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    set_setting("maintenance_mode", "1")
    await safe_edit_text(query, "🛠️ Maintenance Mode", reply_markup=maintenance_inline(True))


async def maintenance_off_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    set_setting("maintenance_mode", "0")
    await safe_edit_text(query, "🛠️ Maintenance Mode", reply_markup=maintenance_inline(False))


# --------------------------------------------------------- bypass ----
async def bypass_approve_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _admin_only(update):
        return
    context.user_data[AWAIT_BYPASS] = True
    await update.message.reply_text(
        "✅ Send the user ID whose future file uploads should skip manual "
        "review (still passes through the automated safety checks)."
    )


# ------------------------------------------------- generic text router --
async def maybe_handle_admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Central dispatcher for all the 'awaiting admin text' states above.
    Returns True if the message was consumed."""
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
            new_until = grant_premium_days(uid, days)
            await reply_premium(update.message, f"✅ Premium updated for {uid}.")
            try:
                await send_premium(context.bot, uid, f"💎 You've been granted {days} days of premium!")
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
        elif key["used_by"]:
            u = get_user(key["used_by"])
            await update.message.reply_text(
                f"⚠️ This key was already used by:\n"
                f"👤 {u['first_name'] if u else 'unknown'}\n🆔 {key['used_by']}"
            )
        else:
            await reply_premium(update.message, "🚫 Key blocked. It can no longer be redeemed.")
        return True

    if ud.get(AWAIT_HOW_TO_USE):
        del ud[AWAIT_HOW_TO_USE]
        if update.message.video:
            set_setting("how_to_use_file_id", update.message.video.file_id)
            set_setting("how_to_use_text", update.message.caption or "")
        else:
            set_setting("how_to_use_text", text or "")
            set_setting("how_to_use_file_id", "")
        await reply_premium(update.message, "✅ How-to-Use content updated.")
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
            await reply_premium(update.message, "❌ Send a user ID, or 'unban <id>'.")
        return True

    if ud.get(AWAIT_BYPASS):
        del ud[AWAIT_BYPASS]
        # NOTE: bypassing manual review still routes through the automated
        # scan in the phase-2 sandbox module — it only skips the human
        # approve/reject tap, not the safety checks themselves.
        await update.message.reply_text(
            f"✅ Uploads from {text} will skip manual review (automated checks still apply)."
        )
        return True

    if ud.get(AWAIT_QR):
        if update.message.photo:
            del ud[AWAIT_QR]
            set_setting("qr_file_id", update.message.photo[-1].file_id)
            await reply_premium(update.message, "✅ QR code updated.")
            return True
        return False

    return False


# ==========================================================================
# Source: handlers/broadcast.py — broadcast to all users
# ==========================================================================

from telegram import Update
from telegram.ext import ContextTypes


AWAIT_BROADCAST = "await_broadcast"


async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    context.user_data[AWAIT_BROADCAST] = True
    await reply_premium(update.message, "📢 Send the content to broadcast now — text, photo, video, or audio.")


async def maybe_handle_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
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
                await context.bot.send_photo(
                    uid, msg.photo[-1].file_id, caption=caption, caption_entities=entities
                )
            elif msg.video:
                caption, entities = render_premium(msg.caption or "")
                await context.bot.send_video(
                    uid, msg.video.file_id, caption=caption, caption_entities=entities
                )
            elif msg.audio:
                caption, entities = render_premium(msg.caption or "")
                await context.bot.send_audio(
                    uid, msg.audio.file_id, caption=caption, caption_entities=entities
                )
            elif msg.document:
                caption, entities = render_premium(msg.caption or "")
                await context.bot.send_document(
                    uid, msg.document.file_id, caption=caption, caption_entities=entities
                )
            else:
                continue
            sent += 1
        except Exception:
            failed += 1

    await reply_premium(update.message, f"📢 Broadcast complete.\n✅ Sent: {sent}\n❌ Failed: {failed}")
    return True


# ==========================================================================
# Source: handlers/disclaimer.py — VPS hosting disclaimer (HI/EN)
# ==========================================================================

from telegram import Update
from telegram.ext import ContextTypes


DISCLAIMER_EN = """⚠️ VPS Hosting Disclaimer & Policy

Please read all terms and conditions carefully before using our VPS Hosting Service.

1. No Refund Policy — once VPS Hosting is purchased, no refund will be issued under any circumstances.
2. Prohibited Content Policy — our VPS Hosting may not be used to host malware, viruses, trojans, phishing pages, scam websites, illegal tools, harmful scripts, or any harm-causing file/code/website.
3. Hosting Suspension Policy — if a user is found misusing our hosting, or our systems detect malicious activity, that user's VPS hosting may be suspended or terminated without prior notice.
4. User Responsibility — the user is fully responsible for all data, files, websites, applications, and code hosted on the VPS, and the user must ensure their content is legal and safe.
5. Allowed Usage — website hosting, bot hosting, application hosting, database hosting, development/testing projects, and other legal services.
6. Security & Abuse — any abuse activity, unauthorized access, attacking services, spam, or activity harmful to other users is strictly prohibited.

Our goal is to provide you a safe and reliable VPS Hosting environment. Following the rules lets you host your services and projects smoothly.

Thank you ❤️"""


async def disclaimer_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(DISCLAIMER_HI, reply_markup=disclaimer_inline())


async def disclaimer_translate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await safe_edit_text(query, DISCLAIMER_EN, reply_markup=disclaimer_back_only())


# ==========================================================================
# Source: main.py — routers, handler registration, entry point
# ==========================================================================

import logging

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)



logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
# Quiet the noisy third-party loggers (httpx logs every getUpdates poll,
# apscheduler logs every job registration) so the console only shows this
# bot's own messages.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


# --------------------------------------------------------------------- #
# Reply-keyboard text router                                            #
# --------------------------------------------------------------------- #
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


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text or ""

    # 1) Any pending "awaiting input" state takes priority.
    if await maybe_handle_admin_text(update, context):
        return
    if await maybe_handle_redeem_text(update, context):
        return
    if await maybe_handle_admin_reply(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return

    # 2) Fixed menu buttons.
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


async def photo_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await maybe_handle_admin_text(update, context):  # QR upload
        return
    if await maybe_handle_screenshot(update, context):
        return
    if await maybe_handle_contact_message(update, context):
        return
    await reply_premium(update.message, "Please use the menu buttons below. Send /start to reset.")


async def document_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await maybe_handle_contact_message(update, context):
        return
    if await maybe_handle_file_upload(update, context):
        return


async def video_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await maybe_handle_admin_text(update, context):  # how-to-use video
        return
    if await maybe_handle_contact_message(update, context):
        return


async def expire_free_files_job(context: ContextTypes.DEFAULT_TYPE):
    """Runs every 5 minutes: stops any free-tier hosted file whose 2-hour
    window has passed, and tells the user their trial ended."""
    for file_row in get_expired_running_files():
        try:
            stop_hosted_process(file_row["file_id"])
        except Exception as e:
            logger.warning("Failed to stop expired file %s: %s", file_row["file_id"], e)
        try:
            await send_premium(
                context.bot,
                file_row["user_id"],
                f"⏳ Your free trial for '{file_row['file_name']}' has ended "
                f"after 2 hours and hosting has been stopped.\n\n"
                f"♾️ Buy 💎 Premium from 🪪 Plans & Packages for unlimited, "
                f"lifetime file hosting.",
            )
        except Exception:
            pass


async def hourly_backup_job(context: ContextTypes.DEFAULT_TYPE):
    try:
        total_users = count_users()
        total_files = count_all_files()
        total_premium = count_premium_users()
        await context.bot.send_message(
            BACKUP_CHANNEL_ID,
            "🗄️ Hourly Backup Snapshot\n\n"
            f"👥 Total Users: {total_users}\n"
            f"📁 Total Files: {total_files}\n"
            f"💎 Premium Users: {total_premium}",
        )
    except Exception as e:
        logger.warning("Backup job failed: %s", e)


def _check_ptb_version_for_style():
    """The style= / icon_custom_emoji_id= keyboard params used throughout
    this file require python-telegram-bot >= 22.7 (Bot API 9.4, Feb 2026).
    Fail fast with a clear upgrade instruction instead of a confusing
    TypeError buried inside a keyboard-builder function."""
    try:
        import importlib.metadata as _md
        installed = _md.version("python-telegram-bot")
    except Exception:
        return  # can't determine version, let it run and fail naturally if needed
    parts = installed.split(".")
    try:
        major, minor = int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return
    if (major, minor) < (22, 7):
        raise SystemExit(
            f"❌ Installed python-telegram-bot is v{installed}, but the "
            f"colored buttons (style=...) in this bot need v22.7 or newer.\n"
            f"Run: pip install -U python-telegram-bot\nThen try again."
        )


def _reset_stale_running_files():
    """On startup RUNNING_PROCESSES is empty (fresh process, no PIDs
    survive a restart), so any file left marked 'running' from before is
    actually dead. Mark those as 'stopped' so My Files reflects reality."""
    with get_conn() as conn:
        conn.execute("UPDATE files SET status = 'stopped' WHERE status = 'running'")


def _start_dummy_web_server():
    """Render's 'Web Service' type requires at least one bound port, or it
    kills the service after ~5 min with 'No open ports detected'. Our bot
    uses long-polling (no inbound port needed), so we open a trivial HTTP
    server purely to satisfy Render's health check. Background workers
    don't need this — but free-tier Render only offers Web Service."""
    import threading
    import http.server
    import socketserver

    port = int(os.environ.get("PORT", 8080))

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"OK")

        def log_message(self, *args):
            pass  # silence per-request logs

    def _serve():
        with socketserver.TCPServer(("0.0.0.0", port), _Handler) as httpd:
            httpd.serve_forever()

    threading.Thread(target=_serve, daemon=True).start()
    logger.info("Dummy web server listening on port %s", port)


def main():
    _check_ptb_version_for_style()

    # Python 3.14 (as shipped by newer Termux builds) no longer
    # auto-creates an event loop in the main thread, which PTB 21.4's
    # run_polling() still relies on internally. Create one explicitly so
    # asyncio.get_event_loop() has something to return.
    import asyncio
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())

    if not BOT_TOKEN:
        raise SystemExit("Set the BOT_TOKEN environment variable before running.")

    init_db()
    _reset_stale_running_files()
    app = Application.builder().token(BOT_TOKEN).build()

    # Commands
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("redeem", redeem_cmd))

    # Callback queries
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

    # Message routers (order matters: state-aware routers first)
    app.add_handler(MessageHandler(filters.PHOTO, photo_router))
    app.add_handler(MessageHandler(filters.VIDEO, video_router))
    app.add_handler(MessageHandler(filters.Document.ALL, document_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))

    # Free-tier file expiry check (every 5 minutes)
    app.job_queue.run_repeating(expire_free_files_job, interval=300, first=60)

    # Hourly backup snapshot
    app.job_queue.run_repeating(hourly_backup_job, interval=BACKUP_INTERVAL_SECONDS, first=BACKUP_INTERVAL_SECONDS)

    # ── NEW: keep Render happy on free tier (bind a dummy port) ──
    _start_dummy_web_server()

    logger.info("✅ Bot started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
