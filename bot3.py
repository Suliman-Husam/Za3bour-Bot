import discord
from discord.ext import commands, tasks
from discord import app_commands
import random
import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, quote_plus, urlparse
import warnings
import json
import os
import secrets
import aiohttp
from dotenv import load_dotenv

import io
from PIL import Image, ImageDraw, ImageFont

# SQLite (standard library) - PostgreSQL removed
import sqlite3

load_dotenv(override=True, encoding='utf-8')

warnings.filterwarnings("ignore", category=DeprecationWarning)
from threading import Thread
import time
import requests

# ==========================================
# Web Gaming Portal Integration - REMOVED
# ==========================================

# ==========================================
# Auto-Role System (Buyer Hierarchy)
# ==========================================

BUYER_ROLE_IDS = {
    'buyer': 1518329610599661588,
    'trusted': 1518330052918509588,
    'pro': 1518330180517761095,
    'master': 1518330314814918668
}

def get_user_total_spending(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT details FROM logs_history 
            WHERE user_id=? AND action_type='PURCHASE'
        """, (user_id,))
        rows = cursor.fetchall()
        conn.close()
        
        total = 0
        for (details,) in rows:
            try:
                if 'BLZ' in details:
                    amount_str = details.split('BLZ')[0].split()[-1]
                    total += int(amount_str)
            except:
                pass
        return total
    except:
        return 0

async def check_and_update_buyer_role(member: discord.Member):
    if not await async_get_config_int('auto_role_enabled'):
        return
    
    try:
        total_spending = get_user_total_spending(member.id)
        trusted_threshold = await async_get_config_int('trusted_threshold')
        pro_threshold = await async_get_config_int('pro_threshold')
        master_threshold = await async_get_config_int('master_threshold')
        
        target_role_id = None
        if total_spending >= master_threshold:
            target_role_id = BUYER_ROLE_IDS['master']
        elif total_spending >= pro_threshold:
            target_role_id = BUYER_ROLE_IDS['pro']
        elif total_spending >= trusted_threshold:
            target_role_id = BUYER_ROLE_IDS['trusted']
        elif total_spending > 0:
            target_role_id = BUYER_ROLE_IDS['buyer']
        
        if target_role_id is None:
            return
        
        current_role_ids = [role.id for role in member.roles]
        if target_role_id in current_role_ids:
            return
        
        roles_to_remove = []
        for role_name, role_id in BUYER_ROLE_IDS.items():
            if role_id in current_role_ids:
                role = member.guild.get_role(role_id)
                if role:
                    roles_to_remove.append(role)
        
        target_role = member.guild.get_role(target_role_id)
        if target_role:
            if roles_to_remove:
                await member.remove_roles(*roles_to_remove, reason="Auto-role progression")
            await member.add_roles(target_role, reason="Auto-role progression")
            role_name = next(k for k, v in BUYER_ROLE_IDS.items() if v == target_role_id)
            try:
                await async_log_action(member.id, "AUTO_ROLE_UPDATE", f"Progressed to {role_name} role (Total spending: {total_spending} BLZ)")
            except:
                pass
    except Exception as e:
        print(f"[Auto-Role] Error updating role for {member.id}: {e}")

async def record_purchase(user_id, amount, item_name):
    try:
        await async_log_action(user_id, "PURCHASE", f"Purchased {item_name} for {amount} BLZ")
    except:
        pass

# ==========================================
# HTTP port + public URL resolution - REMOVED
# ==========================================

def ping_self():
    URL = "https://suliman33-bladex-bot.hf.space"
    time.sleep(30)
    while True:
        try:
            response = requests.get(URL)
            print(f"[Self-Ping] Status Code: {response.status_code}")
        except Exception as e:
            print(f"[Self-Ping] Error: {e}")
        time.sleep(600)

def keep_alive():
    t2 = Thread(target=ping_self)
    t2.daemon = True  # Allow exit without blocking
    t2.start()

keep_alive()

# ==========================================
# 1. الإعدادات الأساسية وقاعدة البيانات
# ==========================================

INTENTS = discord.Intents.default()
INTENTS.message_content = True
INTENTS.members = True
INTENTS.voice_states = True
INTENTS.guilds = True

class CustomBot(commands.Bot):
    async def setup_hook(self):
        connector = aiohttp.TCPConnector(
            ssl=False,
            enable_cleanup_closed=True,
            force_close=True
        )
        self.http.connector = connector

    async def on_ready(self):
        print(f'[Successfully Connected] Logged in as {self.user.name}')

BOT = CustomBot(command_prefix="!", intents=INTENTS)

# ==========================================
# Constants
# ==========================================
OWNER_USER_ID = 1236699128843599933
EPHEMERAL_CLEANUP_SECONDS = 40
INFO_BUTTON_CLEANUP_SECONDS = 60
ROLE_SHOP_ITEMS = {"smuggle_role", "kamikaze_role", "joker_role"}
COLOR_BROWN = discord.Color.from_rgb(139, 69, 19)
SMUGGLER_CHANNEL_ID = 1515452369121316895

# ==========================================
# SQLite Database Setup
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "economy_system.db")

def get_db_connection(timeout=30.0):
    """Return a SQLite connection with WAL mode and busy timeout."""
    conn = sqlite3.connect(DB_PATH, timeout=timeout, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA cache_size=10000")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn

# ==========================================
# Emojis (All Custom IDs verified)
# ==========================================
EMOJI_BAL = "<:bal:1515329348666789964>"
EMOJI_INV = "<:inv:1515329298448253139>"
EMOJI_CASE = "<:case:1515329271118430468>"
EMOJI_SHOP = "<:shop:1515329325849903255>"
EMOJI_TRADE = "<:trade:1515329146803195904>"
EMOJI_ESPRESSO = "<:espresso:1515329180131262625>"
EMOJI_FLASH = "<:flash:1515329215216484374>"
EMOJI_LB = "<:lb:1515329115174076608>"
EMOJI_COIN = "<:coin23Photoroom:1534905658766266379>"
EMOJI_LOTTERY = "<:lottery:1515378161901109381>"
EMOJI_GHOST = "<:ghost:1515378133967306823>"
EMOJI_INFO = "<:info:1515378100056100915>"
EMOJI_CLOCK = "⏳"
EMOJI_TARGET = "🎯"
EMOJI_FIRE = "🔥"
EMOJI_GIFT = "<:gift:1515886157399986297>"
EMOJI_LANG = "<:lang:1516290853658693732>"
EMOJI_SEND = "<:send:1515960860793765918>"
EMOJI_BROOM = "<:mdibroom:1538562042988986518>"
# New emojis for the new button and sub-buttons
EMOJI_BARSSOLID = "<:barssolid:1539237889026822264>"
EMOJI_LUCKY_ARROW = "<:octicongoal16:1539240358658052156>"
EMOJI_TIME_FREEZE = "<:mingcutesandglassfill:1539240356481077288>"
# New emoji for Use Items button
EMOJI_ITEMS_MENU = "<:screwdriverwrenchsolid:1539388113930035221>"
# New emoji for Daily Tasks button
EMOJI_CALENDAR = "<:clocksolid:1540323750673907713>"

ROLE_SMUGGLER_ID = 1515442831202717706
ROLE_KAMIKAZE_ID = 1515444835262140516
ROLE_JOKER_ID = 1515445676975067297
GHOST_TARGET_CHANNEL_ID = 1257909845382664212

# ==========================================
# Database Initialization (SQLite)
# ==========================================

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        balance INTEGER DEFAULT 1000,
        flashbang_count INTEGER DEFAULT 0,
        shield_count INTEGER DEFAULT 0,
        espresso_count INTEGER DEFAULT 0,
        ticket_count INTEGER DEFAULT 0,
        ghost_count INTEGER DEFAULT 0,
        siren_count INTEGER DEFAULT 0,
        mine_count INTEGER DEFAULT 0,
        kamikaze_uses INTEGER DEFAULT 0,
        joker_trolls INTEGER DEFAULT 0,
        shop_banned_until TEXT DEFAULT NULL,
        shop_ban_reason TEXT DEFAULT NULL,
        economy_banned_until TEXT DEFAULT NULL,
        economy_ban_reason TEXT DEFAULT NULL,
        lucky_arrow_count INTEGER DEFAULT 0,
        time_freeze_count INTEGER DEFAULT 0,
        advanced_shield_count INTEGER DEFAULT 0,
        espresso_pro_count INTEGER DEFAULT 0
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS active_effects (
        user_id INTEGER,
        guild_id INTEGER, 
        effect_type TEXT, 
        expire_time TEXT,
        extra_data TEXT,  -- Added for flash message ID and other metadata
        PRIMARY KEY (user_id, effect_type)
    )''')

    # Add extra_data column if not exists
    cursor.execute("PRAGMA table_info(active_effects)")
    cols = [row[1] for row in cursor.fetchall()]
    if 'extra_data' not in cols:
        cursor.execute("ALTER TABLE active_effects ADD COLUMN extra_data TEXT")

    cursor.execute('''CREATE TABLE IF NOT EXISTS joker_targets (
        user_id INTEGER PRIMARY KEY,
        guild_id INTEGER,
        trolled_name TEXT,
        expire_time TEXT
    )''')
    
    # SQLite AUTOINCREMENT
    cursor.execute('''CREATE TABLE IF NOT EXISTS steam_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_name TEXT,
        key_code TEXT UNIQUE,
        used INTEGER DEFAULT 0
    )''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS config (
        key TEXT PRIMARY KEY,
        value_str TEXT,
        value_int INTEGER
    )''')
    
    cursor.execute('''DROP TABLE IF EXISTS voice_tracking''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS voice_tracking (
        user_id INTEGER PRIMARY KEY,
        guild_id INTEGER,
        channel_id INTEGER,
        join_timestamp REAL,
        last_reward_timestamp REAL DEFAULT 0
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS blacklisted_channels (
        channel_id INTEGER PRIMARY KEY
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS logs_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action_type TEXT,
        details TEXT,
        timestamp TEXT
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS user_daily_limits (
        user_id INTEGER,
        item_type TEXT,
        purchased_today INTEGER DEFAULT 0,
        last_purchase_date TEXT,
        PRIMARY KEY (user_id, item_type)
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS user_balance_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        change_amount INTEGER,
        reason TEXT,
        timestamp TEXT
    )''')

    # Daily Tasks Table
    cursor.execute('''CREATE TABLE IF NOT EXISTS daily_tasks (
        user_id INTEGER PRIMARY KEY,
        task_id INTEGER NOT NULL,
        progress INTEGER DEFAULT 0,
        required INTEGER DEFAULT 0,
        reward_type TEXT NOT NULL,
        reward_value INTEGER NOT NULL,
        assigned_date TEXT NOT NULL,
        completed BOOLEAN DEFAULT 0,
        rewarded BOOLEAN DEFAULT 0
    )''')

    default_config = [
        ('price_flashbang', None, 2500),
        ('price_shield', None, 2000),
        ('price_espresso', None, 3500),
        ('price_ticket', None, 500),
        ('price_ghost', None, 650),
        ('price_case', None, 1500),
        ('price_smuggle_role', None, 1500),
        ('price_kamikaze_role', None, 700),
        ('price_joker_role', None, 950),
        ('price_lucky_arrow', None, 1500),
        ('price_time_freeze', None, 2500),
        ('price_advanced_shield', None, 5000),
        ('price_espresso_basic', None, 2000),
        ('price_espresso_pro', None, 5000),
        ('lang_default', None, 1), 
        ('dashboard_channel', None, 0),
        ('log_channel', None, 0),
        ('dashboard_embed_img', "https://shorturl.at/jxSRx", None),
        ('enable_admin_dashboard', None, 0),
        ('admin_dashboard_port', None, 8080),
        ('admin_dashboard_token', "", None),
        ('info_text_ar', "### 📋 دليل ونظام اقتصاد Blade X المتكامل:\n\n**📊 الحساب والرصيد الأساسي**\n- تحصل دائماً على **1000 BLZ** عند الانضمام.\n- يمكنك كسب العملات عبر التفاعل في الدردشة، نشر الوسائط، والتواجد الصوتي.\n\n**💹 نظام التسعيرات والمكسب**\n- قضاء ساعة كاملة في الصوت (مع آخر) = **200 BLZ**\n- إرفاق وسائط (صور/فيديو) = **50 BLZ**\n- رسالة نصية = **30 BLZ**\n- تفاعل (Reaction) = **10 BLZ**\n\n**🎁 شرح الأيتمات والأدوات**\n- 💥 **فلاش بانج (Flashbang):** يقوم بصمت صوتي ووقت آوت مؤقت للمستخدم المستهدف.\n- 🛡️ **درع (Shield):** يعترض ويحجب تأثيرات الفلاش لتجنب الصمت الصوتي.\n- ☕ **إسبريسو (Espresso):** يمنح مضاعف أرباح X2 لفترة محددة.\n- 🎟️ **تذكرة الحظ (Lucky Ticket):** تتيح فرصة للفوز بمبلغ عملات (مثلاً 1200 BLZ).\n- 👻 **الشبح (Ghost):** يرسل رسالة أمبد مجهولة المصدر إلى القناة العامة.\n- 📦 **صندوق الحظ (Lucky Box):** صندوق عشوائي يحتوي على احتمال الحصول على أيتمات نادرة، خصومات للـSmuggler، عملات نقدية، أو مفاجآت خاصة.\n\n**🤠 نظام العم شمشون (Uncle Samson)**\n- ميكانيك خاص داخل صندوق الحظ بنسبة ظهور تقريبية **15%**.\n- يطلب كلمة أو سؤال محرج من قائمة مكوّنة من 50 سؤالاً بالعربية والإنجليزية.\n- أوضاع العم: Angry (خصم 1000 BLZ), Normal (خصم 500 BLZ), Happy (لا توجد عقوبة).\n- يمكنك قبول أو إلغاء العقوبة حسب مزاج العم؛ عند الإجابة بشكل مقبول تحصل على مكافأة عشوائية من المتجر.\n\n**🎁 هدية عيد الميلاد (B-day Gift)**\n- زر خاص في لوحة التحكم لإرسال هدايا عيد الميلاد للأصدقاء.\n- يمكنك تحديد المستلم، المبلغ، ورسالة اختيارية.\n- الحد الأدنى للإرسال: **1500 BLZ** (1000 للمستلم + 500 رسوم).", None),
        ('info_text_en', "### 📋 Economy & Control Panel Manual:\n\n**Currency & Base Wallet System**\n- Every user receives **1000 BLZ** upon first entry.\n- Earn coins organically through chat activity, attaching media, and voice presence.\n\n**📊 Pricing & Earning System**\n- 1 full hour in voice (with others) = **200 BLZ**\n- Attaching media (videos/images) = **50 BLZ**\n- Message = **30 BLZ**\n- Reaction = **10 BLZ**\n\n**🎁 Items & Special Roles Guide**\n- 💥 **Flashbang:** Timeouts and voice-mutes a targeted member.\n- 🛡️ **Shield:** Intercepts and blocks incoming flashbang attacks to protect the holder.\n- ☕ **Espresso:** Grants an instant **X2** multiplier on earnings for a limited period.\n- 🎟️ **Lucky Ticket:** Chance to win a coin prize (e.g., **1200 BLZ**).\n- 👻 **Ghost:** Broadcasts an anonymous embed message to general chat.\n- 📦 **Lucky Box:** Random case with chances to award rare items, shop discounts, instant coin rewards, or special surprises.\n\n**🎭 Shop Roles**\n- 🕵️ **The Smuggler:** 20% discount on all purchases for 45 minutes.\n- 💣 **The Kamikaze:** 3 uses of self-destruct ability (causes chaos in the server).\n- 🦹 **The Joker:** Use the `/troll` command to select a target and change their nickname to an embarrassing name for 30 minutes.\n\n**🎁 B-day Gift**\n- Control-panel button to send birthday gifts to friends.\n- Specify recipient, amount, and an optional message.\n- Minimum sending amount is **1500 BLZ** (1000 to recipient + 500 tax).", None),
        ('lucky_common', None, 50),
        ('lucky_rare', None, 30),
        ('lucky_uncle', None, 15),
        ('lucky_legendary', None, 5),
        ('lottery_win_percent', None, 50),
        ('lottery_spin_gif', 'https://media.discordapp.net/attachments/1515015394853785662/1517930572599787540/win1200blz.gif', None),
        ('webgame_enabled', None, 0),
        ('webgame_port', None, 8000),
        ('webgame_session1_time', "15:00", None),
        ('webgame_session2_time', "21:00", None),
        ('webgame_session_duration', 60, None),
        ('auto_role_enabled', None, 0),
        ('role_buyer_id', 1518329610599661588, None),
        ('role_trusted_id', 1518330052918509588, None),
        ('role_pro_id', 1518330180517761095, None),
        ('role_master_id', 1518330314814918668, None),
        ('trusted_threshold', 5000, None),
        ('pro_threshold', 15000, None),
        ('master_threshold', 50000, None),
        ('daily_offer_item', "", None),
        ('daily_offer_discount', 0, None),
        ('daily_offer_expiry', "", None),
        ('joker_preset_names', '["😂 بطاطا", "🍟 شيبس", "🤡 مهرج", "🦆 بطة", "🐸 ضفدع", "Potato", "Clown", "Duck", "Frog", "Banana"]', None),
        ('joker_avatar_enabled', 0, None),
        ('daily_limit_flashbang', 5, None),
        ('daily_limit_shield', 3, None),
        ('daily_limit_espresso', 2, None),
        ('daily_limit_ticket', 5, None),
        ('daily_limit_ghost', 3, None),
        ('daily_limit_lucky_arrow', 2, None),
        ('daily_limit_time_freeze', 1, None),
        ('discount_item', "", None),
        ('discount_percent', 0, None),
        ('discount_start', "", None),
        ('use_items_image', "", None),
        # Earning rates
        ('message_reward', None, 30),
        ('voice_reward', None, 3),   # per minute
        ('interaction_reward', None, 10),
        ('media_reward', None, 50),
        ('image_reward', None, 50),
        ('video_reward', None, 80),
    ]
    for key, v_str, v_int in default_config:
        cursor.execute(
            "INSERT OR IGNORE INTO config (key, value_str, value_int) VALUES (?, ?, ?)",
            (key, v_str, v_int)
        )
        
    conn.commit()
    conn.close()

# Add missing columns if they don't exist
try:
    conn = get_db_connection()
    cursor = conn.cursor()
    # Check if columns exist using PRAGMA
    cursor.execute("PRAGMA table_info(users)")
    existing_cols = [row[1] for row in cursor.fetchall()]
    for col in ['lucky_arrow_count', 'time_freeze_count', 'advanced_shield_count', 'espresso_pro_count']:
        if col not in existing_cols:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0")
    conn.commit()
    conn.close()
except Exception as e:
    print(f"[DB Migration] Column check failed: {e}")

init_db()

# ==========================================
# ASYNC HELPERS FOR DATABASE OPERATIONS
# ==========================================

async def async_run_db_query(query_func, *args, **kwargs):
    """Generic helper to run a synchronous database function in a thread pool."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, query_func, *args, **kwargs)

async def async_get_price(item_key):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_price, item_key)

async def async_get_config_int(key_name):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_config_int, key_name)

async def async_get_config_str(key_name):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_config_str, key_name)

async def async_set_config_str(key_name, value):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, set_config_str, key_name, value)

async def async_set_config_int(key_name, value):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, set_config_int, key_name, value)

async def async_update_balance(user_id, amount, reason=""):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, update_balance, user_id, amount, reason)

async def async_is_shop_banned(user_id):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, is_shop_banned, user_id)

async def async_is_economy_banned(user_id):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, is_economy_banned, user_id)

async def async_build_advanced_inventory(user_id, guild_id=None, lang="en"):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, build_advanced_inventory, user_id, guild_id, lang)

async def async_get_balance_progress(user_id):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_balance_progress, user_id)

async def async_get_next_goal(user_id):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_next_goal, user_id)

async def async_get_balance_log(user_id, limit=5):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_balance_log, user_id, limit)

async def async_get_user_rank(user_id):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_user_rank, user_id)

async def async_check_daily_purchase_limit(user_id, item_type, quantity=1):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, check_daily_purchase_limit, user_id, item_type, quantity)

async def async_record_daily_purchase(user_id, item_type, quantity=1):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, record_daily_purchase, user_id, item_type, quantity)

async def async_get_daily_offer():
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_daily_offer)

async def async_get_current_discount():
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_current_discount)

async def async_get_daily_limit(item_type):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_daily_limit, item_type)

async def async_get_lang(guild_id=None):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_lang, guild_id)

async def async_log_action(user_id, action_type, details):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, log_action, user_id, action_type, details)

async def async_update_daily_offer():
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, update_daily_offer)

async def async_get_user_total_spending(user_id):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, get_user_total_spending, user_id)

# ==========================================
# 2. الترجمات والوظائف المساعدة
# ==========================================

LOCALIZATION = {
    "ar": {
        "no_money": f"❌ رصيدك غير كافٍ! تحتاج إلى {{}} BLZ {EMOJI_COIN}.",
        "buy_success": f"✅ تم شراء {{}} بنجاح! تم خصم {{}} BLZ {EMOJI_COIN}.",
        "case_win_common": f"📦 فتحت صندوقاً وربحت حزمة عملات شائعة بقيمة {{}} BLZ {EMOJI_COIN}!",
        "case_win_item": "📦 أسطوري/نادر! فتحت صندوقاً ووجدت بداخله: **{}**!",
        "case_win_steam": "🎉 الجائزة الكبرى الأسطورية! لقد ربحت مفتاح لعبة Steam حقيقي للعبة {}! تم إرساله لخاصك 🔑",
        "no_keys": f"📦 لقد ربحت الجائزة الكبرى ولكن نفذت مفاتيح Steam من المخزن! تم تعويضك بـ 5000 BLZ {EMOJI_COIN}.",
        "flash_shielded": "🛡️ حاول أحدهم إلقاء فلاش عليك، ولكن تم صد الهجوم بنجاح باستهلاك الدرع الخاص بك!",
        "flash_success": "💥 تم إلقاء فلاش بانج على {} بنجاح وكتمه لمدة دقيقتين!",
        "flash_self": "❌ لا يمكنك إلقاء فلاش على نفسك!",
        "no_item": "❌ أنت لا تملك هذا الأيتم في حقيبتك حالياً!",
        "espresso_active": "☕ شربت كوب إسبريسو! حصلت على رتبة Active Barista ومضاعف نقاط X2 لمدة 15 دقيقة.",
        "espresso_pro_active": "☕ شربت إسبريسو برو! حصلت على مضاعف X3 لمدة 20 دقيقة.",
        "bal_msg": f"💰 رصيدك الحالي هو: **{{}} BLZ {EMOJI_COIN}**",
        "inv_msg": "💼 **حقيبتك الحالية:**\n"
                    "- 💥 فلاش: {}\n- 🛡️ دروع حماية: {}\n- ☕ كوب إسبريسو: {}\n"
                    f"- 🎰 تذاكر اليانصيب: {{}}\n- 👻 الشبح الخفي: {{}}",
        "trade_modal_title": "طلب تداول الأيتمات",
        "user_name_label": "اسم المستلم / Target User",
        "item_name_label": "الأيتم المطلوب / Requested Item",
        "offer_label": "المقابل / Offer",
        "trade_invalid_user": "❌ لم يتم العثور على هذا العضو في السيرفر!",
        "trade_sent_dm": "✅ تم إرسال طلب التداول إلى الخاص الخاص بالعضو بنجاح!",
        "shop_banned": "❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {}",
        "lottery_win": "🎰 **[تذكرة الحظ]:** مبروك! فزت في السحب الفوري وتضاعفت تذكرتك إلى **850 BLZ** {EMOJI_COIN}!",
        "lottery_lose": "🎰 للأسف خسرت السحب الفوري وذهبت الـ 500 BLZ أدراج الرياح!",
        "rate_limited_generic": "⏳ رجاءً انتظر {} ثانية قبل إعادة استخدام هذه الميزة.",
        "trade_request_title": "🤝 طلب تداول جديد",
        "trade_request_description": "📩 **من:** {sender}\n**يريد منك:** {requested_item} x {requested_qty}\n**يعرض:** {offer}",
        "trade_accept": "✅ قبول",
        "trade_decline": "❌ رفض",
        "trade_scam": "🚨 بلاغ عن نصب",
        "trade_success": "✅ تمت الصفقة بنجاح!",
        "trade_fail": "❌ فشلت الصفقة: {}",
        "trade_expired": "⏳ انتهت صلاحية طلب التداول.",
        "scam_report_title": "🚨 بلاغ عن محاولة نصب",
        "scam_report_desc": "قام {user} بمحاولة نصب فاشلة على {target}.\nتم خصم 200 BLZ من المبلغ.",
        "scam_insufficient": "❌ رصيدك غير كافٍ لدفع رسوم البلاغ (200 BLZ).",
        "scam_already_reported": "❌ تم الإبلاغ عن هذه الصفقة مسبقاً.",
        "espresso_choice_prompt": "☕ اختر نوع الإسبريسو:",
        "espresso_choice_label": "Espresso",
        "espresso_pro_choice_label": "Espresso Pro",
        "espresso_used": "☕ تم استخدام {type}!",
        "espresso_pro_active": "☕ شربت إسبريسو برو! حصلت على مضاعف X3 لمدة 20 دقيقة.",
        "discount_label": "🔥 {item} ({discount}% OFF!) - {price} BLZ",
        "discount_original": "~~{price} BLZ~~",
        "daily_tasks_title": "🎯 المهام اليومية / Daily Tasks",
        "daily_task_progress": "التقدم / Progress: {}/{}",
        "daily_task_reward": "المكافأة / Reward: **{} {}**",
        "daily_task_time_left": "الوقت المتبقي / Time left: **{}**",
        "daily_task_completed": "✅ تم إكمال المهمة! / Task completed!",
        "daily_task_not_started": "لم تبدأ المهمة بعد. / Task not started yet.",
        "daily_task_completion_dm": "🎉 **أكملت مهمتك اليومية!**\n\nالمهمة: {}\nالمكافأة: {} {}\n\n🎉 **Daily Task Completed!**\n\nTask: {}\nReward: {} {}",
        "trade_accept_dm": "✅ **قبلت طلب التداول!**\nلقد وافقت على التداول مع <@{sender_id}>.\nتم تنفيذ الصفقة بنجاح.\n\n✅ **Trade accepted!**\nYou accepted the trade with <@{sender_id}>.\nThe trade was completed successfully.",
        "trade_decline_dm": "❌ **رفضت طلب التداول!**\nلقد رفضت التداول مع <@{sender_id}>.\n\n❌ **Trade declined!**\nYou declined the trade with <@{sender_id}>.",
        "trade_sender_accept_dm": "✅ **قبل <@{receiver_id}> طلب التداول!**\nتم تنفيذ الصفقة بنجاح.\n\n✅ **<@{receiver_id}> accepted your trade request!**\nThe trade was completed successfully.",
        "trade_sender_decline_dm": "❌ **رفض <@{receiver_id}> طلب التداول!**\n\n❌ **<@{receiver_id}> declined your trade request!**",
    },
    "en": {
        "no_money": f"❌ Insufficient balance! You need {{}} BLZ {EMOJI_COIN}.",
        "buy_success": f"✅ Successfully bought {{}}! Deducted {{}} BLZ {EMOJI_COIN}.",
        "case_win_common": f"📦 You opened a case and found a common cash pack containing {{}} BLZ {EMOJI_COIN}!",
        "case_win_item": "📦 Rare/Epic! You opened a case and found: **{}**!",
        "case_win_steam": "🎉 JACKPOT! You won a real Steam Game Key for {}! Check your DMs 🔑",
        "no_keys": f"📦 You won the jackpot but Steam keys are out of stock! Compensated with 5000 BLZ {EMOJI_COIN}.",
        "flash_shielded": "🛡️ Someone tried to flash you, but your Shield absorbed the hit successfully!",
        "flash_success": "💥 Successfully flashed {} for 2 minutes!",
        "flash_self": "❌ You cannot flashbang yourself!",
        "no_item": "❌ You don't own this item in your inventory!",
        "espresso_active": "☕ You drank an Espresso Shot! Granted Active Barista role & X2 Multiplier for 15 minutes.",
        "espresso_pro_active": "☕ You drank an Espresso Pro! Granted X3 Multiplier for 20 minutes.",
        "bal_msg": f"💰 Your current balance is: **{{}} BLZ {EMOJI_COIN}**",
        "inv_msg": "💼 **Your Inventory:**\n"
                    "- 💥 Flashbang: {}\n- 🛡️ Shield: {}\n- ☕ Espresso Shot: {}\n"
                    "- 🎰 Lucky Tickets: {}\n- 👻 Ghost Whisper: {}",
        "trade_modal_title": "Item Trade Request",
        "user_name_label": "Target Username",
        "item_name_label": "Requested Item",
        "offer_label": "Your Offer",
        "trade_invalid_user": "❌ Target user not found in this guild!",
        "trade_sent_dm": "✅ Trade request successfully dispatched to target user's DMs!",
        "shop_banned": "❌ You are temporarily banned from using the shop! Reason: {}",
        "lottery_win": "🎰 **[Lucky Ticket]:** Congratulations! You won the instant draw and received **850 BLZ** {EMOJI_COIN}!",
        "lottery_lose": "🎰 Unfortunately you lost the instant draw and the 500 BLZ is gone!",
        "rate_limited_generic": "⏳ Please wait {} seconds before using this feature again.",
        "trade_request_title": "🤝 New Trade Request",
        "trade_request_description": "📩 **From:** {sender}\n**They want from you:** {requested_item} x {requested_qty}\n**They offer:** {offer}",
        "trade_accept": "✅ Accept",
        "trade_decline": "❌ Decline",
        "trade_scam": "🚨 Report Scam",
        "trade_success": "✅ Trade completed successfully!",
        "trade_fail": "❌ Trade failed: {}",
        "trade_expired": "⏳ Trade request has expired.",
        "scam_report_title": "🚨 Scam Report",
        "scam_report_desc": "{user} attempted a scam on {target}.\n200 BLZ was deducted from the reporter.",
        "scam_insufficient": "❌ Your balance is insufficient to pay the report fee (200 BLZ).",
        "scam_already_reported": "❌ This trade has already been reported.",
        "espresso_choice_prompt": "☕ Choose Espresso type:",
        "espresso_choice_label": "Espresso",
        "espresso_pro_choice_label": "Espresso Pro",
        "espresso_used": "☕ Used {type}!",
        "espresso_pro_active": "☕ You drank an Espresso Pro! Granted X3 Multiplier for 20 minutes.",
        "discount_label": "🔥 {item} ({discount}% OFF!) - {price} BLZ",
        "discount_original": "~~{price} BLZ~~",
        "daily_tasks_title": "🎯 Daily Tasks / المهام اليومية",
        "daily_task_progress": "Progress / التقدم: {}/{}",
        "daily_task_reward": "Reward / المكافأة: **{} {}**",
        "daily_task_time_left": "Time left / الوقت المتبقي: **{}**",
        "daily_task_completed": "✅ Task completed! / تم إكمال المهمة!",
        "daily_task_not_started": "Task not started yet. / لم تبدأ المهمة بعد.",
        "daily_task_completion_dm": "🎉 **Daily Task Completed!**\n\nTask: {}\nReward: {} {}\n\n🎉 **أكملت مهمتك اليومية!**\n\nالمهمة: {}\nالمكافأة: {} {}",
        "trade_accept_dm": "✅ **Trade accepted!**\nYou accepted the trade with <@{sender_id}>.\nThe trade was completed successfully.\n\n✅ **قبلت طلب التداول!**\nلقد وافقت على التداول مع <@{sender_id}>.\nتم تنفيذ الصفقة بنجاح.",
        "trade_decline_dm": "❌ **Trade declined!**\nYou declined the trade with <@{sender_id}>.\n\n❌ **رفضت طلب التداول!**\nلقد رفضت التداول مع <@{sender_id}>.",
        "trade_sender_accept_dm": "✅ **<@{receiver_id}> accepted your trade request!**\nThe trade was completed successfully.\n\n✅ **قبل <@{receiver_id}> طلب التداول!**\nتم تنفيذ الصفقة بنجاح.",
        "trade_sender_decline_dm": "❌ **<@{receiver_id}> declined your trade request!**\n\n❌ **رفض <@{receiver_id}> طلب التداول!**",
    }
}

def get_lang(guild_id=None):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT value_int FROM config WHERE key='lang_default'")
        res = cursor.fetchone()
        conn.close()
        return "ar" if (res and res[0] == 1) else "en"
    except:
        return "en"

def get_price(item_key):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT value_int FROM config WHERE key=?", (f"price_{item_key}",))
        res = cursor.fetchone()
        conn.close()
        return res[0] if res else 1000
    except:
        return 1000

def get_config_int(key_name):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT value_int FROM config WHERE key=?", (key_name,))
        res = cursor.fetchone()
        conn.close()
        return res[0] if res else 0
    except:
        return 0

def get_config_str(key_name):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT value_str FROM config WHERE key=?", (key_name,))
        res = cursor.fetchone()
        conn.close()
        return res[0] if res else ""
    except:
        return ""

def set_config_str(key_name, value):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES (?, ?, NULL)",
            (key_name, value)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Config write error: {e}")

def set_config_int(key_name, value):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES (?, NULL, ?)",
            (key_name, value)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Config write error: {e}")

# ==========================================
# CRITICAL: Setup-Hub Panel Protection
# ==========================================
def set_hub_message_id(message_id):
    set_config_int("hub_message_id", int(message_id))

def get_hub_message_id():
    return get_config_int("hub_message_id")

def get_hub_channel_id():
    return get_config_int("hub_channel_id")

def set_hub_channel_id(channel_id):
    set_config_int("hub_channel_id", int(channel_id))

def is_protected_hub_message(channel_id, message_id):
    try:
        protected = get_hub_message_id()
        return bool(protected) and int(message_id) == int(protected)
    except Exception:
        return False

db_lock = asyncio.Lock()

PRICE_ITEM_ALIASES = {
    "flashbang": "flashbang", "flash": "flashbang",
    "shield": "shield",
    "espresso": "espresso",
    "ticket": "ticket", "lucky_ticket": "ticket",
    "ghost": "ghost", "ghost_whisper": "ghost",
    "case": "case", "lucky_box": "case",
    "smuggle_role": "smuggle_role", "smuggler": "smuggle_role", "the_smuggler": "smuggle_role",
    "kamikaze_role": "kamikaze_role", "kamikaze": "kamikaze_role", "the_kamikaze": "kamikaze_role",
    "joker_role": "joker_role", "joker": "joker_role", "the_joker": "joker_role",
    "lucky_arrow": "lucky_arrow", "arrow": "lucky_arrow",
    "time_freeze": "time_freeze", "freeze": "time_freeze",
    "advanced_shield": "advanced_shield", "adv_shield": "advanced_shield",
    "espresso_basic": "espresso_basic",
    "espresso_pro": "espresso_pro",
}

TRADE_ITEM_ALIASES = {
    "flashbang": "flashbang_count", "flash": "flashbang_count",
    "shield": "shield_count",
    "espresso": "espresso_count",
    "ticket": "ticket_count", "lucky_ticket": "ticket_count",
    "ghost": "ghost_count", "ghost_whisper": "ghost_count",
    "lucky_arrow": "lucky_arrow_count",
    "time_freeze": "time_freeze_count",
    "advanced_shield": "advanced_shield_count",
    "espresso_basic": "espresso_count",
    "espresso_pro": "espresso_pro_count",
}

ROLE_EFFECT_DISPLAY = {
    "smuggler": "🕵️ The Smuggler",
    "smugpler": "🕵️ The Smuggler",
    "joker": "🦹 The Joker",
}

def normalize_price_key(item_name: str):
    raw = item_name.lower().strip().replace("-", "_").replace(" ", "_")
    if raw in PRICE_ITEM_ALIASES:
        return PRICE_ITEM_ALIASES[raw]
    if not raw.endswith("_role"):
        role_variant = f"{raw}_role"
        if role_variant in PRICE_ITEM_ALIASES:
            return PRICE_ITEM_ALIASES[role_variant]
    return raw

def resolve_trade_column(item_name: str):
    raw = item_name.lower().strip().replace("-", "_").replace(" ", "_")
    if raw in TRADE_ITEM_ALIASES:
        return TRADE_ITEM_ALIASES[raw]
    for token, col in TRADE_ITEM_ALIASES.items():
        if token in raw:
            return col
    return None

# ==========================================
# Ephemeral message cache for cleanup button
# ==========================================
_user_ephemeral_messages = {}  # user_id -> list of message objects

# ==========================================
# (تم حذف _shop_tasks = {})
# ==========================================

async def safe_delete_message(message):
    """Safely delete a message, but never delete the protected hub."""
    if not message:
        return
    # Ensure it's a discord.Message (or has channel and id attributes)
    if not hasattr(message, 'channel') or not hasattr(message, 'id'):
        return
    # Check if this is the protected hub message
    if is_protected_hub_message(message.channel.id, message.id):
        # Do not delete the hub
        return
    try:
        await message.delete()
    except discord.NotFound:
        pass  # already deleted
    except discord.Forbidden:
        pass
    except discord.HTTPException:
        pass

async def schedule_delete(message, delay: float):
    """Schedule a message for deletion after a delay, safely."""
    if not message:
        return
    await asyncio.sleep(delay)
    await safe_delete_message(message)

async def schedule_ephemeral_cleanup(interaction, seconds=EPHEMERAL_CLEANUP_SECONDS, skip_if_shop=False, skip_if_info=False):
    """Store ephemeral message for cleanup and schedule auto-deletion after 'seconds'."""
    if skip_if_shop or skip_if_info:
        # Do not auto-delete these types
        return
    try:
        msg = await interaction.original_response()
        if msg:
            user_id = interaction.user.id
            if user_id not in _user_ephemeral_messages:
                _user_ephemeral_messages[user_id] = []
            _user_ephemeral_messages[user_id].append(msg)
    except:
        pass

    async def _delete_later():
        await asyncio.sleep(seconds)
        try:
            msg = await interaction.original_response()
            if msg:
                await safe_delete_message(msg)
                user_id = interaction.user.id
                if user_id in _user_ephemeral_messages and msg in _user_ephemeral_messages[user_id]:
                    _user_ephemeral_messages[user_id].remove(msg)
        except Exception:
            pass
    asyncio.create_task(_delete_later())

def clear_user_ephemeral(user_id):
    """Delete all ephemeral messages for a user and clear the list."""
    if user_id in _user_ephemeral_messages:
        for msg in _user_ephemeral_messages[user_id]:
            asyncio.create_task(safe_delete_message(msg))
        _user_ephemeral_messages[user_id].clear()

# ==========================================
# (تابع من الجزء 1)
# ==========================================

def build_inventory_message(user_id, guild_id=None, lang="en"):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT flashbang_count, shield_count, espresso_count, ticket_count, ghost_count, kamikaze_uses, lucky_arrow_count, time_freeze_count, advanced_shield_count, espresso_pro_count FROM users WHERE user_id=?",
        (user_id,),
    )
    res = cursor.fetchone()
    if res:
        f, s, e, t, g, kamikaze_uses, la, tf, adv_s, ep = res
    else:
        f, s, e, t, g, kamikaze_uses, la, tf, adv_s, ep = (0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    cursor.execute(
        "SELECT effect_type, expire_time FROM active_effects WHERE user_id=? AND effect_type IN ('smuggler', 'smugpler', 'joker', 'espresso')",
        (user_id,),
    )
    active_roles = cursor.fetchall()
    conn.close()

    lang_txt = LOCALIZATION.get(lang, LOCALIZATION["en"])
    lines = [lang_txt["inv_msg"].format(f, s, e, t, g)]
    if la > 0:
        lines.append(f"- {EMOJI_TARGET} Lucky Arrow: {la}")
    if tf > 0:
        lines.append(f"- {EMOJI_CLOCK} Time Freeze: {tf}")
    if adv_s > 0:
        lines.append(f"- 🛡️ Advanced Shield: {adv_s}")
    if ep > 0:
        lines.append(f"- ☕ Espresso Pro: {ep}")
    
    role_lines = []
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for effect_type, expire_time in active_roles:
        try:
            expire = datetime.strptime(expire_time, "%Y-%m-%d %H:%M:%S")
            if now < expire:
                label = ROLE_EFFECT_DISPLAY.get(effect_type, effect_type)
                role_lines.append(f"- {label} (expires {expire_time} UTC)")
        except Exception:
            pass
    if kamikaze_uses and kamikaze_uses > 0:
        role_lines.append(f"- 💣 The Kamikaze ({kamikaze_uses} use{'s' if kamikaze_uses != 1 else ''} left)")
    if role_lines:
        header = "**🎭 Active Shop Roles:**" if lang == "en" else "**🎭 الرتب النشطة من المتجر:**"
        lines.append(header)
        lines.extend(role_lines)
    return "\n".join(lines)

async def alert_steam_key_jackpot(winner: discord.User, game_name: str):
    log_channel_id = await async_get_config_int("log_channel")
    if not log_channel_id:
        return
    alert = (
        f"🚨 **STEAM KEY JACKPOT — RESTOCK NEEDED** 🚨\n"
        f"<@{OWNER_USER_ID}> A player just won a Steam Key!\n"
        f"**Game:** {game_name}\n"
        f"**Winner:** {winner.mention} (`{winner.id}`)"
    )
    await dispatch_log_msg(log_channel_id, text=alert)

async def schedule_smuggler_role_removal(member: discord.Member, guild_id: int, expire_at: datetime):
    delay = max(0, (expire_at - datetime.now(timezone.utc)).total_seconds())
    await asyncio.sleep(delay)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT expire_time FROM active_effects WHERE user_id=? AND effect_type IN ('smuggler', 'smugpler')",
        (member.id,),
    )
    row = cursor.fetchone()
    if row:
        try:
            stored_expire = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) >= stored_expire:
                role = member.guild.get_role(ROLE_SMUGGLER_ID)
                if role and role in member.roles:
                    try:
                        await member.remove_roles(role, reason="Smuggler role expired (45m)")
                    except Exception as exc:
                        print(f"[ERROR] Smuggler role removal failed: {exc}")
                cursor.execute(
                    "DELETE FROM active_effects WHERE user_id=? AND effect_type IN ('smuggler', 'smugpler')",
                    (member.id,),
                )
                conn.commit()
        except Exception as exc:
            print(f"[ERROR] Smuggler expiry task failed: {exc}")
    conn.close()

# ==========================================
# NEW: Enhanced balance update with history
# ==========================================
def update_balance(user_id, amount, reason=""):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        cursor.execute("UPDATE users SET balance = MAX(0, balance + ?) WHERE user_id = ?", (amount, user_id))
        if amount != 0:
            try:
                now_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
                cursor.execute(
                    "INSERT INTO user_balance_history (user_id, change_amount, reason, timestamp) VALUES (?, ?, ?, ?)",
                    (user_id, amount, reason if reason else "update", now_utc)
                )
            except Exception as e:
                print(f"[Balance History] Log error: {e}")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Database error in update_balance: {e}")

def log_action(user_id, action_type, details):
    try:
        asyncio.create_task(async_log_action(user_id, action_type, details))
    except RuntimeError:
        try:
            _write_log_to_db(user_id, action_type, details)
        except Exception as e:
            print(f"Fallback log failed: {e}")

async def async_log_action(user_id, action_type, details):
    for attempt in range(6):
        try:
            await asyncio.to_thread(_write_log_to_db, user_id, action_type, details)
            break
        except sqlite3.OperationalError:
            await asyncio.sleep(0.05 * (attempt + 1))
    else:
        print(f"Database error in log_action after retries: DB busy or locked for action {action_type}")

def _write_log_to_db(user_id, action_type, details):
    conn = get_db_connection()
    cursor = conn.cursor()
    now_utc = datetime.now(timezone.utc)
    try:
        now_cest = now_utc.astimezone(ZoneInfo("Europe/Berlin")).strftime('%Y-%m-%d %H:%M:%S %Z')
    except Exception:
        now_cest = now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')

    user_tag = f"<@{user_id}>"
    formatted_details = f"{user_tag} | {now_cest} | {details}"

    cursor.execute("INSERT INTO logs_history (user_id, action_type, details, timestamp) VALUES (?, ?, ?, ?)",
                   (user_id, action_type, formatted_details, now_cest))
    conn.commit()
    conn.close()

    # Enhanced logging: dispatch a rich embed to the log channel
    log_channel_id = get_config_int("log_channel")
    if log_channel_id:
        try:
            # Build rich embed with user info, action, details
            embed = discord.Embed(
                title=f"📝 **{action_type}**",
                color=discord.Color.blue(),
                timestamp=datetime.now(timezone.utc)
            )
            embed.set_footer(text=f"User ID: {user_id}")
            # Try to get user avatar (if available)
            member = BOT.get_user(user_id)
            if member:
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.add_field(name="👤 User", value=f"{member.mention} (`{member.name}#{member.discriminator}`)", inline=True)
                embed.add_field(name="🆔 ID", value=str(user_id), inline=True)
            else:
                embed.add_field(name="👤 User", value=f"<@{user_id}>", inline=True)
                embed.add_field(name="🆔 ID", value=str(user_id), inline=True)
            embed.add_field(name="📌 Action", value=action_type, inline=True)
            embed.add_field(name="📋 Details", value=details if len(details) <= 1000 else details[:997] + '...', inline=False)
            embed.add_field(name="🕒 Time (CEST)", value=now_cest, inline=True)
            asyncio.get_running_loop().create_task(dispatch_log_msg(log_channel_id, embed=embed))
        except RuntimeError:
            try:
                asyncio.run_coroutine_threadsafe(dispatch_log_msg(log_channel_id, embed=embed), BOT.loop)
            except:
                pass

async def dispatch_log_msg(channel_id, text=None, embed: discord.Embed=None):
    try:
        channel = BOT.get_channel(channel_id) or await BOT.fetch_channel(channel_id)
        if channel:
            if embed is not None:
                await channel.send(embed=embed)
            elif text is not None:
                await channel.send(text)
    except: pass

async def send_temporary_dm(user, embed=None, content=None, view=None, duration=40, file=None):
    """Send a temporary DM with optional file attachment (duration in seconds)."""
    try:
        if file:
            msg = await user.send(content=content, embed=embed, view=view, file=file)
        else:
            msg = await user.send(content=content, embed=embed, view=view)
        async def delayed_delete():
            await asyncio.sleep(duration) if duration else None
            try: await msg.delete()
            except: pass
        if duration:
            BOT.loop.create_task(delayed_delete())
        return msg
    except: return None

def is_shop_banned(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT shop_banned_until, shop_ban_reason FROM users WHERE user_id=?", (user_id,))
        res = cursor.fetchone()
        conn.close()
        
        if not res or not res[0]:
            return None
        
        try:
            ban_until = datetime.strptime(res[0], '%Y-%m-%d %H:%M:%S')
            if datetime.now(timezone.utc).replace(tzinfo=None) < ban_until:
                return res[1]
        except: pass
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET shop_banned_until = NULL, shop_ban_reason = NULL WHERE user_id=?", (user_id,))
        conn.commit()
        conn.close()
        return None
    except:
        return None

def is_economy_banned(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT economy_banned_until, economy_ban_reason FROM users WHERE user_id=?", (user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or not res[0]:
            return None
        try:
            ban_until = datetime.strptime(res[0], '%Y-%m-%d %H:%M:%S')
            if datetime.now(timezone.utc).replace(tzinfo=None) < ban_until:
                return res[1]
        except: pass
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET economy_banned_until = NULL, economy_ban_reason = NULL WHERE user_id=?", (user_id,))
        conn.commit()
        conn.close()
        return None
    except:
        return None

# ==========================================
# Birthday Gift Image
# ==========================================
async def create_birthday_gift_image(member, amount, message):
    # Use local image file instead of URL
    birthday_image_path = os.path.join(BASE_DIR, "Happy Birthday.png")
    if os.path.exists(birthday_image_path):
        return birthday_image_path
    # Fallback to URL if file not found
    return "https://cdn.discordapp.com/attachments/1515015394853785662/1515888443056590968/Beige_and_Grey_Modern_Minimalist_Student_ID_Card.png"

# ==========================================
# Uncle Shamshon Questions
# ==========================================
UNCLE_SHAMSHON_QUESTIONS = [
    {"ar": "ما هو أكثر شيء محرج حدث لك في المدرسة؟", "en": "What's the most embarrassing thing that happened to you in school?"},
    {"ar": "هل سبق لك أن ناديت شخصاً باسم خاطئ أمام الجميع؟ ماذا حدث؟", "en": "Have you ever called someone by the wrong name in front of everyone? What happened?"},
    {"ar": "ما هو أغرب حلم رأيته؟", "en": "What's the weirdest dream you've ever had?"},
    {"ar": "هل سبق لك أن تقيأت في مكان عام؟ أين؟", "en": "Have you ever thrown up in a public place? Where?"},
    {"ar": "ما هو أكثر شيء سخيف فعلته وأنت طفل؟", "en": "What's the silliest thing you did as a child?"},
    {"ar": "هل سبق لك أن نطقت كلمة خاطئة في خطاب رسمي؟ ما هي؟", "en": "Have you ever said the wrong word during a formal speech? What was it?"},
    {"ar": "ما هو أكثر شيء حرج في هاتفك الآن؟", "en": "What's the most embarrassing thing on your phone right now?"},
    {"ar": "هل سبق لك أن وقعت أمام شخص تحبه؟", "en": "Have you ever fallen in front of someone you like?"},
    {"ar": "ما هو أغنى كذبة قلتها لوالديك؟", "en": "What's the biggest lie you ever told your parents?"},
    {"ar": "هل سبق لك أن سرقت شيئاً صغيراً؟ ماذا؟", "en": "Have you ever stolen something small? What?"},
    {"ar": "ما هو أكثر شيء محرج في تاريخ البحث لديك؟", "en": "What's the most embarrassing thing in your browser history?"},
    {"ar": "هل سبق لك أن أرسلت رسالة للشخص الخطأ؟ ماذا كانت؟", "en": "Have you ever sent a message to the wrong person? What was it?"},
    {"ar": "ما هو أغرب عادة لديك؟", "en": "What's your weirdest habit?"},
    {"ar": "هل سبق لك أن نطقت باسم حبيبك السابق بالخطأ؟", "en": "Have you ever accidentally called your ex's name?"},
    {"ar": "ما هو أكثر شيء سخيف اشتريته؟", "en": "What's the silliest thing you've ever bought?"},
    {"ar": "هل سبق لك أن بكيت في فيلم؟ أي فيلم؟", "en": "Have you ever cried during a movie? Which movie?"},
    {"ar": "ما هو أكثر شيء محرج قاله لك شخص؟", "en": "What's the most embarrassing thing someone has said to you?"},
    {"ar": "هل سبق لك أن ناديت معلمك بأبي/أمي؟", "en": "Have you ever called your teacher mom/dad?"},
    {"ar": "ما هو أغلى شيء كسرته؟", "en": "What's the most expensive thing you've broken?"},
    {"ar": "هل سبق لك أن أكلت شيئاً من الأرض؟", "en": "Have you ever eaten food off the ground?"},
    {"ar": "ما هو أكثر شيء محرج في صورك القديمة؟", "en": "What's the most embarrassing thing in your old photos?"},
    {"ar": "هل سبق لك أن نسيت اسم شخص تعرفه جيداً؟", "en": "Have you ever forgotten the name of someone you know well?"},
    {"ar": "ما هو أغرب شيء فعلته وأنت نائم؟", "en": "What's the weirdest thing you've done while sleeping?"},
    {"ar": "هل سبق لك أن ارتديت ملابس من الداخل للخارج؟", "en": "Have you ever worn your underwear inside out?"},
    {"ar": "ما هو أكثر شيء سخيف قلته في مقابلة عمل؟", "en": "What's the silliest thing you've said in a job interview?"},
    {"ar": "هل سبق لك أن شربت من كوب شخص آخر دون علمه؟", "en": "Have you ever drunk from someone else's cup without them knowing?"},
    {"ar": "ما هو أغنى سر تخفيه عن أصدقائك؟", "en": "What's the biggest secret you're hiding from your friends?"},
    {"ar": "هل سبق لك أن أرسلت صورة للشخص الخطأ؟", "en": "Have you ever sent a photo to the wrong person?"},
    {"ar": "ما هو أكثر شيء محرج في حسابات التواصل الاجتماعي الخاصة بك؟", "en": "What's the most embarrassing thing on your social media?"},
    {"ar": "هل سبق لك أن نطقت باسم حيوانك الأليف في مكان عام؟", "en": "Have you ever called your pet's name in public?"},
    {"ar": "ما هو أغرب شيء فعلته لتنال إعجاب شخص؟", "en": "What's the weirdest thing you've done to impress someone?"},
    {"ar": "هل سبق لك أن تظاهرت بأنك مريض؟", "en": "Have you ever pretended to be sick?"},
    {"ar": "ما هو أكثر شيء سخيف فعلته في مطعم؟", "en": "What's the silliest thing you've done in a restaurant?"},
    {"ar": "هل سبق لك أن رقصت وحدك في غرفتك؟", "en": "Have you ever danced alone in your room?"},
    {"ar": "ما هو أغلى شيء خسرته؟", "en": "What's the most expensive thing you've lost?"},
    {"ar": "هل سبق لك أن قمت بشيء محرج في الحمام العام؟", "en": "Have you ever done something embarrassing in a public restroom?"},
    {"ar": "ما هو أكثر شيء محرج قاله لك طبيب؟", "en": "What's the most embarrassing thing a doctor has said to you?"},
    {"ar": "هل سبق لك أن ارتديت ملابس لا تناسب الموسم؟", "en": "Have you ever worn clothes that don't fit the season?"},
    {"ar": "ما هو أغرب شيء فعلته لتهرب من شيء؟", "en": "What's the weirdest thing you've done to avoid something?"},
    {"ar": "هل سبق لك أن أكلت طعاماً غير مطبوخ؟", "en": "Have you ever eaten raw food?"},
    {"ar": "ما هو أكثر شيء سخيف قلته لشخص تحبه؟", "en": "What's the silliest thing you've said to someone you like?"},
    {"ar": "هل سبق لك أن نسيت موعداً مهماً؟", "en": "Have you ever forgotten an important appointment?"},
    {"ar": "ما هو أغلى شيء سرقته؟", "en": "What's the most expensive thing you've stolen?"},
    {"ar": "هل سبق لك أن شتمت شخصاً بالخطأ؟", "en": "Have you ever insulted someone by mistake?"},
    {"ar": "ما هو أكثر شيء محرج في رسائلك الخاصة؟", "en": "What's the most embarrassing thing in your private messages?"},
    {"ar": "هل سبق لك أن فعلت شيئاً محرجاً أمام جيرانك؟", "en": "Have you ever done something embarrassing in front of your neighbors?"},
    {"ar": "ما هو أغنى شيء تخفيه عن عائلتك؟", "en": "What's the biggest secret you're hiding from your family?"},
    {"ar": "هل سبق لك أن قمت بشيء محرج في العمل؟", "en": "Have you ever done something embarrassing at work?"},
    {"ar": "ما هو أكثر شيء سخيف فعلته في المدرسة؟", "en": "What's the silliest thing you've done in school?"}
]

# ==========================================
# 3. الواجهات ونظام التداول والأدوات المحدثة
# ==========================================

# ==========================================
# NEW: Balance Progress, Goals, History Helpers
# ==========================================

def get_balance_progress(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
        user_res = cursor.fetchone()
        user_bal = user_res[0] if user_res else 1000
        
        cursor.execute("SELECT MAX(balance) FROM users")
        max_res = cursor.fetchone()
        max_bal = max_res[0] if max_res and max_res[0] else 1000
        conn.close()
        
        if max_bal <= 0:
            return "█░░░░░░░░░ 0%", 0, 0
        
        percent = int((user_bal / max_bal) * 100)
        if percent > 100:
            percent = 100
        
        filled = int(percent / 10)
        bar = "█" * filled + "░" * (10 - filled)
        return f"{bar} {percent}%", user_bal, max_bal
    except:
        return "█░░░░░░░░░ 0%", 0, 0

def get_next_goal(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
        res = cursor.fetchone()
        bal = res[0] if res else 1000
        conn.close()
        
        goals = [
            {"name": "Buyer Role", "threshold": 1, "description": "💼 Become a Buyer"},
            {"name": "Trusted Role", "threshold": 5000, "description": "🏅 Unlock Trusted Role"},
            {"name": "Pro Role", "threshold": 15000, "description": "⭐ Unlock Pro Role"},
            {"name": "Master Role", "threshold": 50000, "description": "👑 Unlock Master Role"},
            {"name": "Vault Access", "threshold": 30000, "description": "🗝️ Unlock Secret Chamber"},
            {"name": "Golden Council", "threshold": 75000, "description": "🏛️ Join Golden Council"},
        ]
        
        for goal in goals:
            if bal < goal["threshold"]:
                needed = goal["threshold"] - bal
                return f"{goal['description']}\nتحتاج: **{needed} BLZ**"
        
        return "🎉 أنت في القمة! لا توجد أهداف متبقية.\n🎉 You're at the top! No more goals."
    except:
        return ""

def get_balance_log(user_id, limit=5):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT change_amount, reason, timestamp FROM user_balance_history WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)
        )
        rows = cursor.fetchall()
        conn.close()
        
        if not rows:
            return "لا توجد سجلات حالياً.\nNo records yet."
        
        lines = []
        for amount, reason, ts in rows:
            sign = "+" if amount > 0 else ""
            emoji = "📈" if amount > 0 else "📉"
            short_reason = reason[:30] + "..." if len(reason) > 30 else reason
            lines.append(f"{emoji} `{sign}{amount}` BLZ | {short_reason}")
        
        return "\n".join(lines)
    except:
        return ""

# ==========================================
# NEW: Advanced Inventory Builder
# ==========================================

def get_expiring_warnings(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT effect_type, expire_time FROM active_effects WHERE user_id=?",
            (user_id,)
        )
        rows = cursor.fetchall()
        conn.close()
        
        warnings = []
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        for effect_type, expire_str in rows:
            try:
                expire = datetime.strptime(expire_str, '%Y-%m-%d %H:%M:%S')
                remaining = (expire - now).total_seconds()
                if 0 < remaining < 600:
                    minutes = int(remaining / 60)
                    warnings.append(f"⚠️ {effect_type} ينتهي خلال {minutes} دقيقة")
            except:
                pass
        return warnings
    except:
        return []

def build_advanced_inventory(user_id, guild_id=None, lang="en"):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT flashbang_count, shield_count, espresso_count, ticket_count, ghost_count, 
               kamikaze_uses, lucky_arrow_count, time_freeze_count, advanced_shield_count, 
               espresso_pro_count, balance
        FROM users WHERE user_id=?
    """, (user_id,))
    res = cursor.fetchone()
    if not res:
        conn.close()
        return discord.Embed(title="❌ المستخدم غير موجود", color=discord.Color.red()), None
    
    f, s, e, t, g, kamikaze, la, tf, adv_s, ep, balance = res
    
    cursor.execute(
        "SELECT effect_type, expire_time FROM active_effects WHERE user_id=? AND effect_type IN ('smuggler', 'smugpler', 'joker', 'espresso', 'espresso_pro')",
        (user_id,)
    )
    active_roles = cursor.fetchall()
    conn.close()
    
    embed = discord.Embed(
        title="💼**Inventory** 💼",
        color=discord.Color.blue()
    )
    embed.set_footer(text=f"💰 الرصيد: {balance} BLZ | Balance: {balance} BLZ")
    
    categories = {
        "⚔️ هجومية / Offensive": [],
        "🛡️ دفاعية / Defensive": [],
        "⚡ تعزيز / Boost": [],
        "🎭 اجتماعية / Social": [],
        "👑 رتب / Roles": []
    }
    
    if f > 0:
        categories["⚔️ هجومية / Offensive"].append(f"💥 Flashbang: {f}")
    if la > 0:
        categories["⚔️ هجومية / Offensive"].append(f"{EMOJI_TARGET} Lucky Arrow: {la}")
    if tf > 0:
        categories["⚔️ هجومية / Offensive"].append(f"{EMOJI_CLOCK} Time Freeze: {tf}")
    
    if s > 0:
        categories["🛡️ دفاعية / Defensive"].append(f"🛡️ Shield: {s}")
    if adv_s > 0:
        categories["🛡️ دفاعية / Defensive"].append(f"🛡️ Advanced Shield: {adv_s}")
    
    if e > 0:
        categories["⚡ تعزيز / Boost"].append(f"☕ Espresso: {e}")
    if ep > 0:
        categories["⚡ تعزيز / Boost"].append(f"☕ Espresso Pro: {ep}")
    
    if t > 0:
        categories["🎭 اجتماعية / Social"].append(f"🎰 Lucky Ticket: {t}")
    if g > 0:
        categories["🎭 اجتماعية / Social"].append(f"👻 Ghost: {g}")
    
    if kamikaze > 0:
        categories["👑 رتب / Roles"].append(f"💣 Kamikaze: {kamikaze} use{'s' if kamikaze != 1 else ''}")
    
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for effect_type, expire_time in active_roles:
        try:
            expire = datetime.strptime(expire_time, "%Y-%m-%d %H:%M:%S")
            if now < expire:
                label = ROLE_EFFECT_DISPLAY.get(effect_type, effect_type)
                time_left = int((expire - now).total_seconds() / 60)
                categories["👑 رتب / Roles"].append(f"{label} ({time_left} min left)")
        except:
            pass
    
    for category, items in categories.items():
        if items:
            embed.add_field(name=category, value="\n".join(items), inline=False)
    
    warnings = get_expiring_warnings(user_id)
    if warnings:
        embed.add_field(name="⚠️ تنبيهات / Warnings", value="\n".join(warnings), inline=False)
    
    if not any(categories.values()):
        embed.description = "📭 حقيبتك فارغة! / Your inventory is empty!"
    
    return embed

class InventoryActionView(discord.ui.View):
    def __init__(self, user_id, guild_id, lang):
        super().__init__(timeout=120)
        self.user_id = user_id
        self.guild_id = guild_id
        self.lang = lang
    
    def get_txt(self):
        return LOCALIZATION.get(self.lang, LOCALIZATION["en"])
    
    @discord.ui.button(emoji=EMOJI_FLASH, style=discord.ButtonStyle.danger, label="Flash")
    async def flash_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        # Check flash count (sync but small)
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT flashbang_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        lang_txt = self.get_txt()
        await interaction.response.send_modal(FlashbangModal(lang_txt))
    
    @discord.ui.button(emoji=EMOJI_ESPRESSO, style=discord.ButtonStyle.success, label="Espresso")
    async def espresso_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        
        # Check counts (sync)
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT espresso_count, espresso_pro_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        espresso_count, espresso_pro_count = res
        
        if espresso_count == 0 and espresso_pro_count == 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        
        if espresso_count > 0 and espresso_pro_count == 0:
            await self._use_espresso(interaction, "espresso")
        elif espresso_pro_count > 0 and espresso_count == 0:
            await self._use_espresso(interaction, "espresso_pro")
        else:
            view = EspressoChoiceView(self.user_id, self.guild_id, self.lang)
            embed = discord.Embed(
                title="☕ اختيار الإسبريسو / Espresso Choice",
                description=self.get_txt()["espresso_choice_prompt"],
                color=COLOR_BROWN
            )
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
    
    async def _use_espresso(self, interaction: discord.Interaction, espresso_type: str):
        await interaction.response.defer(ephemeral=True)
        lang_txt = self.get_txt()
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            if espresso_type == "espresso":
                cursor.execute("SELECT espresso_count FROM users WHERE user_id=?", (self.user_id,))
                res = cursor.fetchone()
                if not res or res[0] <= 0:
                    await interaction.followup.send(lang_txt["no_item"], ephemeral=True)
                    conn.close()
                    return
                cursor.execute("UPDATE users SET espresso_count = espresso_count - 1 WHERE user_id=?", (self.user_id,))
                expire = (datetime.now(timezone.utc) + timedelta(minutes=15)).strftime('%Y-%m-%d %H:%M:%S')
                effect_type = "espresso"
            else:
                cursor.execute("SELECT espresso_pro_count FROM users WHERE user_id=?", (self.user_id,))
                res = cursor.fetchone()
                if not res or res[0] <= 0:
                    await interaction.followup.send(lang_txt["no_item"], ephemeral=True)
                    conn.close()
                    return
                cursor.execute("UPDATE users SET espresso_pro_count = espresso_pro_count - 1 WHERE user_id=?", (self.user_id,))
                expire = (datetime.now(timezone.utc) + timedelta(minutes=20)).strftime('%Y-%m-%d %H:%M:%S')
                effect_type = "espresso_pro"
            
            cursor.execute(
                "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, ?, ?)",
                (self.user_id, self.guild_id, effect_type, expire)
            )
            conn.commit()
            conn.close()
            await async_log_action(self.user_id, "USE_ESPRESSO", f"Used {espresso_type}")
        
        try:
            guild = interaction.guild or BOT.get_guild(self.guild_id)
            if guild:
                role = discord.utils.get(guild.roles, name="Active Barista")
                if not role:
                    role = await guild.create_role(name="Active Barista", color=COLOR_BROWN)
                member = guild.get_member(self.user_id)
                if member:
                    await member.add_roles(role)
        except:
            pass
        
        if espresso_type == "espresso":
            await interaction.followup.send(lang_txt["espresso_active"], ephemeral=True)
        else:
            await interaction.followup.send(lang_txt["espresso_pro_active"], ephemeral=True)
    
    @discord.ui.button(emoji=EMOJI_LOTTERY, style=discord.ButtonStyle.primary, label="Ticket")
    async def ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT ticket_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        await use_ticket_logic(interaction)
    
    @discord.ui.button(emoji=EMOJI_GHOST, style=discord.ButtonStyle.secondary, label="Ghost")
    async def ghost_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT ghost_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        await interaction.response.send_modal(GhostModal())

class EspressoChoiceView(discord.ui.View):
    def __init__(self, user_id, guild_id, lang):
        super().__init__(timeout=60)
        self.user_id = user_id
        self.guild_id = guild_id
        self.lang = lang
        self.txt = LOCALIZATION[lang]
    
    @discord.ui.select(
        placeholder="☕ اختر النوع / Choose type",
        options=[
            discord.SelectOption(label="Espresso", value="espresso", emoji="☕"),
            discord.SelectOption(label="Espresso Pro", value="espresso_pro", emoji="☕"),
        ]
    )
    async def espresso_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        selected = select.values[0]
        await interaction.response.defer(ephemeral=True)
        lang_txt = self.txt
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            if selected == "espresso":
                cursor.execute("SELECT espresso_count FROM users WHERE user_id=?", (self.user_id,))
                res = cursor.fetchone()
                if not res or res[0] <= 0:
                    await interaction.followup.send(lang_txt["no_item"], ephemeral=True)
                    conn.close()
                    return
                cursor.execute("UPDATE users SET espresso_count = espresso_count - 1 WHERE user_id=?", (self.user_id,))
                expire = (datetime.now(timezone.utc) + timedelta(minutes=15)).strftime('%Y-%m-%d %H:%M:%S')
                effect_type = "espresso"
            else:
                cursor.execute("SELECT espresso_pro_count FROM users WHERE user_id=?", (self.user_id,))
                res = cursor.fetchone()
                if not res or res[0] <= 0:
                    await interaction.followup.send(lang_txt["no_item"], ephemeral=True)
                    conn.close()
                    return
                cursor.execute("UPDATE users SET espresso_pro_count = espresso_pro_count - 1 WHERE user_id=?", (self.user_id,))
                expire = (datetime.now(timezone.utc) + timedelta(minutes=20)).strftime('%Y-%m-%d %H:%M:%S')
                effect_type = "espresso_pro"
            cursor.execute(
                "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, ?, ?)",
                (self.user_id, self.guild_id, effect_type, expire)
            )
            conn.commit()
            conn.close()
            await async_log_action(self.user_id, "USE_ESPRESSO", f"Used {selected}")
        
        try:
            guild = interaction.guild or BOT.get_guild(self.guild_id)
            if guild:
                role = discord.utils.get(guild.roles, name="Active Barista")
                if not role:
                    role = await guild.create_role(name="Active Barista", color=COLOR_BROWN)
                member = guild.get_member(self.user_id)
                if member:
                    await member.add_roles(role)
        except:
            pass
        
        if selected == "espresso":
            await interaction.followup.send(lang_txt["espresso_active"], ephemeral=True)
        else:
            await interaction.followup.send(lang_txt["espresso_pro_active"], ephemeral=True)
        self.stop()

async def use_ticket_logic(interaction):
    if not check_cooldown(interaction.user.id, 'lottery', 10):
        await interaction.followup.send(
            LOCALIZATION[await async_get_lang(interaction.guild_id)]['rate_limited_generic'].format(10),
            ephemeral=True
        )
        return
    lang_txt = LOCALIZATION[await async_get_lang(interaction.guild_id)]
    win_percent = await async_get_config_int('lottery_win_percent') or 50
    if win_percent < 0 or win_percent > 100:
        win_percent = 50
    
    WIN_GIF = 'Lottery/win spin.gif'
    LOSE_GIF = 'Lottery/lose spin.gif'
    
    async with db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT ticket_count FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        if not res or res[0] <= 0:
            await interaction.followup.send(lang_txt.get('no_item', "❌ You don't own a ticket!"), ephemeral=True)
            conn.close()
            return
        cursor.execute("UPDATE users SET ticket_count = ticket_count - 1 WHERE user_id=?", (interaction.user.id,))
        win = (random.randint(1, 100) <= win_percent)
        if win:
            cursor.execute("UPDATE users SET balance = balance + 850 WHERE user_id=?", (interaction.user.id,))
        conn.commit()
        conn.close()
    
    # Send spin GIF
    first_embed = discord.Embed(
        title="🎰 Spinning the wheel...",
        description="Good luck! The result will appear in a few seconds.\nجاري السحب... ستظهر النتيجة خلال لحظات.",
        color=discord.Color.gold(),
    )
    file = discord.File(WIN_GIF if win else LOSE_GIF, filename="spin.gif")
    first_embed.set_image(url="attachment://spin.gif")
    spin_msg = await interaction.followup.send(embed=first_embed, file=file, ephemeral=True)
    
    # Wait 9 seconds for the spin
    await asyncio.sleep(9)
    
    # Send result
    if win:
        try: await async_log_action(interaction.user.id, "LOTTERY_WIN", f"فاز في السحب الفوري وحصل على 850 BLZ")
        except: pass
        result_embed = discord.Embed(
            title="🎉 JACKPOT! You won 850 BLZ!",
            description=lang_txt.get('lottery_win', "🎰 Congratulations! You won **850 BLZ**!"),
            color=discord.Color.green(),
        )
    else:
        try: await async_log_action(interaction.user.id, "LOTTERY_LOSE", f"خسر في السحب الفوري")
        except: pass
        result_embed = discord.Embed(
            title="💸 No luck this time",
            description=lang_txt.get('lottery_lose', "🎰 You didn't win this time. Better luck next spin!"),
            color=discord.Color.red(),
        )
    result_msg = await interaction.followup.send(embed=result_embed, ephemeral=True)
    
    # Delete spin GIF after result is sent
    await safe_delete_message(spin_msg)
    
    # Delete result after 5 seconds
    async def _delete_result():
        await asyncio.sleep(5)
        await safe_delete_message(result_msg)
    asyncio.create_task(_delete_result())

# ==========================================
# NEW: Lucky Arrow - Offensive Item
# ==========================================

async def use_lucky_arrow(interaction: discord.Interaction, target: discord.Member):
    user = interaction.user
    if target.id == user.id:
        # Check if interaction already responded
        if not interaction.response.is_done():
            await interaction.response.send_message("❌ لا يمكنك استهداف نفسك!", ephemeral=True)
        else:
            await interaction.followup.send("❌ لا يمكنك استهداف نفسك!", ephemeral=True)
        return
    
    if target.guild_permissions.administrator:
        if not interaction.response.is_done():
            await interaction.response.send_message("❌ لا يمكنك استهداف الإدارة!", ephemeral=True)
        else:
            await interaction.followup.send("❌ لا يمكنك استهداف الإدارة!", ephemeral=True)
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (target.id,))
    res = cursor.fetchone()
    target_bal = res[0] if res else 0
    if target_bal < 100:
        conn.close()
        if not interaction.response.is_done():
            await interaction.response.send_message(f"❌ {target.mention} لديه رصيد منخفض جداً ({target_bal} BLZ)! لا يمكن استهدافه.", ephemeral=True)
        else:
            await interaction.followup.send(f"❌ {target.mention} لديه رصيد منخفض جداً ({target_bal} BLZ)! لا يمكن استهدافه.", ephemeral=True)
        return
    
    cursor.execute("SELECT lucky_arrow_count FROM users WHERE user_id=?", (user.id,))
    res = cursor.fetchone()
    if not res or res[0] <= 0:
        conn.close()
        if not interaction.response.is_done():
            await interaction.response.send_message("❌ ليس لديك أسهم حظ!", ephemeral=True)
        else:
            await interaction.followup.send("❌ ليس لديك أسهم حظ!", ephemeral=True)
        return
    
    if not check_cooldown(user.id, 'lucky_arrow', 300):
        conn.close()
        if not interaction.response.is_done():
            await interaction.response.send_message("⏳ انتظر 5 دقائق بين كل استخدام!", ephemeral=True)
        else:
            await interaction.followup.send("⏳ انتظر 5 دقائق بين كل استخدام!", ephemeral=True)
        return
    
    cursor.execute("UPDATE users SET lucky_arrow_count = lucky_arrow_count - 1 WHERE user_id=?", (user.id,))
    
    steal_amount = random.randint(100, 500)
    if steal_amount > target_bal:
        steal_amount = max(50, target_bal // 2)
    
    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (steal_amount, target.id))
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (steal_amount, user.id))
    
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user.id,))
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target.id,))
    
    conn.commit()
    conn.close()
    
    await async_log_action(user.id, "LUCKY_ARROW", f"استخدم سهم حظ على {target.name} وسحب {steal_amount} BLZ")
    await async_log_action(target.id, "LUCKY_ARROW_VICTIM", f"تم استهدافه بسهم حظ من {user.name} وخصم {steal_amount} BLZ")
    
    await async_update_balance(user.id, 0, f"Arrow steal from {target.name}")
    
    # Send public message
    embed = discord.Embed(
        title=f"{EMOJI_TARGET} سهم الحظ!",
        description=f"{user.mention} استخدم سهم الحظ على {target.mention} وسحب **{steal_amount} BLZ**!",
        color=discord.Color.gold()
    )
    if not interaction.response.is_done():
        msg = await interaction.response.send_message(embed=embed)
    else:
        msg = await interaction.followup.send(embed=embed, ephemeral=False)
    
    # Schedule deletion of the public message after 5 seconds
    asyncio.create_task(schedule_delete(msg, 5))
    
    # Send DM to target with Embed
    dm_embed = discord.Embed(
        title="🎯 سهم الحظ!",
        color=discord.Color.gold()
    )
    dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
    dm_embed.add_field(name="👤 الفاعل", value=user.mention, inline=True)
    dm_embed.add_field(name="💰 المبلغ المسحوب", value=f"{steal_amount} BLZ", inline=True)
    dm_embed.set_footer(text=f"تم استهدافك بواسطة {user.name}")
    try:
        await target.send(embed=dm_embed)
    except:
        pass

@BOT.tree.command(name="arrow", description="استخدم سهم الحظ على عضو آخر")
@app_commands.describe(target="العضو المستهدف")
async def slash_arrow(interaction: discord.Interaction, target: discord.Member):
    await interaction.response.defer(ephemeral=False)
    await use_lucky_arrow(interaction, target)

@BOT.command(name="arrow")
@commands.guild_only()
async def text_arrow(ctx, target: discord.Member):
    # For text commands, we need to create a dummy interaction? Actually better to have separate logic.
    # We'll call the same logic but adapt for ctx.
    # Since this is not used often, we can implement directly.
    user = ctx.author
    if target.id == user.id:
        await ctx.send("❌ لا يمكنك استهداف نفسك!")
        return
    
    if target.guild_permissions.administrator:
        await ctx.send("❌ لا يمكنك استهداف الإدارة!")
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (target.id,))
    res = cursor.fetchone()
    target_bal = res[0] if res else 0
    if target_bal < 100:
        conn.close()
        await ctx.send(f"❌ {target.mention} لديه رصيد منخفض جداً ({target_bal} BLZ)! لا يمكن استهدافه.")
        return
    
    cursor.execute("SELECT lucky_arrow_count FROM users WHERE user_id=?", (user.id,))
    res = cursor.fetchone()
    if not res or res[0] <= 0:
        conn.close()
        await ctx.send("❌ ليس لديك أسهم حظ!")
        return
    
    if not check_cooldown(user.id, 'lucky_arrow', 300):
        conn.close()
        await ctx.send("⏳ انتظر 5 دقائق بين كل استخدام!")
        return
    
    cursor.execute("UPDATE users SET lucky_arrow_count = lucky_arrow_count - 1 WHERE user_id=?", (user.id,))
    
    steal_amount = random.randint(100, 500)
    if steal_amount > target_bal:
        steal_amount = max(50, target_bal // 2)
    
    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (steal_amount, target.id))
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (steal_amount, user.id))
    
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user.id,))
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target.id,))
    
    conn.commit()
    conn.close()
    
    await async_log_action(user.id, "LUCKY_ARROW", f"استخدم سهم حظ على {target.name} وسحب {steal_amount} BLZ")
    await async_log_action(target.id, "LUCKY_ARROW_VICTIM", f"تم استهدافه بسهم حظ من {user.name} وخصم {steal_amount} BLZ")
    
    await async_update_balance(user.id, 0, f"Arrow steal from {target.name}")
    
    embed = discord.Embed(
        title=f"{EMOJI_TARGET} سهم الحظ!",
        description=f"{user.mention} استخدم سهم الحظ على {target.mention} وسحب **{steal_amount} BLZ**!",
        color=discord.Color.gold()
    )
    msg = await ctx.send(embed=embed)
    asyncio.create_task(schedule_delete(msg, 5))
    # DM to target with Embed
    dm_embed = discord.Embed(
        title="🎯 سهم الحظ!",
        color=discord.Color.gold()
    )
    dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
    dm_embed.add_field(name="👤 الفاعل", value=user.mention, inline=True)
    dm_embed.add_field(name="💰 المبلغ المسحوب", value=f"{steal_amount} BLZ", inline=True)
    dm_embed.set_footer(text=f"تم استهدافك بواسطة {user.name}")
    try:
        await target.send(embed=dm_embed)
    except:
        pass

# ==========================================
# NEW: Time Freeze - Utility Item
# ==========================================

_time_freeze_cache = {}
_time_freeze_cache_time = {}

def is_time_frozen(user_id):
    now = time.time()
    if user_id in _time_freeze_cache:
        if now - _time_freeze_cache_time.get(user_id, 0) < 10:
            return _time_freeze_cache[user_id]
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT expire_time FROM active_effects WHERE user_id=? AND effect_type='frozen'",
            (user_id,)
        )
        res = cursor.fetchone()
        conn.close()
        frozen = False
        if res:
            try:
                expire = datetime.strptime(res[0], '%Y-%m-%d %H:%M:%S')
                if datetime.now(timezone.utc).replace(tzinfo=None) < expire:
                    frozen = True
            except:
                pass
        _time_freeze_cache[user_id] = frozen
        _time_freeze_cache_time[user_id] = now
        return frozen
    except:
        return False

async def apply_time_freeze(interaction: discord.Interaction, target: discord.Member):
    user = interaction.user
    if target.id == user.id:
        if not interaction.response.is_done():
            await interaction.response.send_message("❌ لا يمكنك تجميد نفسك!", ephemeral=True)
        else:
            await interaction.followup.send("❌ لا يمكنك تجميد نفسك!", ephemeral=True)
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT time_freeze_count FROM users WHERE user_id=?", (user.id,))
    res = cursor.fetchone()
    if not res or res[0] <= 0:
        conn.close()
        if not interaction.response.is_done():
            await interaction.response.send_message("❌ ليس لديك Time Freeze!", ephemeral=True)
        else:
            await interaction.followup.send("❌ ليس لديك Time Freeze!", ephemeral=True)
        return
    
    if is_time_frozen(target.id):
        conn.close()
        if not interaction.response.is_done():
            await interaction.response.send_message(f"❌ {target.mention} مجمد بالفعل!", ephemeral=True)
        else:
            await interaction.followup.send(f"❌ {target.mention} مجمد بالفعل!", ephemeral=True)
        return
    
    cursor.execute("UPDATE users SET time_freeze_count = time_freeze_count - 1 WHERE user_id=?", (user.id,))
    
    expire = (datetime.now(timezone.utc) + timedelta(minutes=15)).strftime('%Y-%m-%d %H:%M:%S')
    cursor.execute(
        "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'frozen', ?)",
        (target.id, interaction.guild.id, expire)
    )
    conn.commit()
    conn.close()
    
    _time_freeze_cache[target.id] = True
    _time_freeze_cache_time[target.id] = time.time()
    
    await async_log_action(user.id, "TIME_FREEZE", f"جمد {target.name} لمدة 15 دقيقة")
    
    embed = discord.Embed(
        title=f"{EMOJI_CLOCK} تم تجميد الوقت!",
        description=f"{user.mention} جمد {target.mention} لمدة 15 دقيقة! لن يكسب أي عملات خلال هذه الفترة.",
        color=discord.Color.purple()
    )
    if not interaction.response.is_done():
        msg = await interaction.response.send_message(embed=embed)
    else:
        msg = await interaction.followup.send(embed=embed, ephemeral=False)
    
    # Schedule deletion after 5 seconds if public
    asyncio.create_task(schedule_delete(msg, 5))
    
    # Send DM to target with Embed
    dm_embed = discord.Embed(
        title="⏳ تم تجميد الوقت!",
        color=discord.Color.purple()
    )
    dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
    dm_embed.add_field(name="👤 الفاعل", value=user.mention, inline=True)
    dm_embed.add_field(name="⏱️ المدة", value="15 دقيقة", inline=True)
    dm_embed.set_footer(text=f"تم تجميدك بواسطة {user.name}")
    try:
        await target.send(embed=dm_embed)
    except:
        pass

@BOT.tree.command(name="freeze", description="جمد عضو لمدة 15 دقيقة (يمنع كسب العملات)")
@app_commands.describe(target="العضو المستهدف")
async def slash_freeze(interaction: discord.Interaction, target: discord.Member):
    await interaction.response.defer(ephemeral=False)
    await apply_time_freeze(interaction, target)

@BOT.command(name="freeze")
@commands.guild_only()
async def text_freeze(ctx, target: discord.Member):
    # Similar adaptation for text command
    user = ctx.author
    if target.id == user.id:
        await ctx.send("❌ لا يمكنك تجميد نفسك!")
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT time_freeze_count FROM users WHERE user_id=?", (user.id,))
    res = cursor.fetchone()
    if not res or res[0] <= 0:
        conn.close()
        await ctx.send("❌ ليس لديك Time Freeze!")
        return
    
    if is_time_frozen(target.id):
        conn.close()
        await ctx.send(f"❌ {target.mention} مجمد بالفعل!")
        return
    
    cursor.execute("UPDATE users SET time_freeze_count = time_freeze_count - 1 WHERE user_id=?", (user.id,))
    
    expire = (datetime.now(timezone.utc) + timedelta(minutes=15)).strftime('%Y-%m-%d %H:%M:%S')
    cursor.execute(
        "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'frozen', ?)",
        (target.id, ctx.guild.id, expire)
    )
    conn.commit()
    conn.close()
    
    _time_freeze_cache[target.id] = True
    _time_freeze_cache_time[target.id] = time.time()
    
    await async_log_action(user.id, "TIME_FREEZE", f"جمد {target.name} لمدة 15 دقيقة")
    
    embed = discord.Embed(
        title=f"{EMOJI_CLOCK} تم تجميد الوقت!",
        description=f"{user.mention} جمد {target.mention} لمدة 15 دقيقة! لن يكسب أي عملات خلال هذه الفترة.",
        color=discord.Color.purple()
    )
    msg = await ctx.send(embed=embed)
    asyncio.create_task(schedule_delete(msg, 5))
    # DM to target
    dm_embed = discord.Embed(
        title="⏳ تم تجميد الوقت!",
        color=discord.Color.purple()
    )
    dm_embed.set_author(name=user.name, icon_url=user.display_avatar.url)
    dm_embed.add_field(name="👤 الفاعل", value=user.mention, inline=True)
    dm_embed.add_field(name="⏱️ المدة", value="15 دقيقة", inline=True)
    dm_embed.set_footer(text=f"تم تجميدك بواسطة {user.name}")
    try:
        await target.send(embed=dm_embed)
    except:
        pass

# ==========================================
# NEW: Gift Shield
# ==========================================

async def gift_shield(interaction: discord.Interaction, target: discord.Member, shield_type: str = "normal"):
    user = interaction.user
    if target.id == user.id:
        await interaction.response.send_message("❌ لا يمكنك إهداء نفسك!", ephemeral=True)
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if shield_type == "advanced":
        col = "advanced_shield_count"
        price = 5000
        display = "Advanced Shield"
    else:
        col = "shield_count"
        price = 2000
        display = "Shield"
    
    cursor.execute(f"SELECT {col} FROM users WHERE user_id=?", (user.id,))
    res = cursor.fetchone()
    if not res or res[0] <= 0:
        conn.close()
        await interaction.response.send_message(f"❌ ليس لديك {display} لإهدائها!", ephemeral=True)
        return
    
    if not check_cooldown(user.id, 'gift_shield', 600):
        conn.close()
        await interaction.response.send_message("⏳ انتظر 10 دقائق بين كل إهداء!", ephemeral=True)
        return
    
    cursor.execute(f"UPDATE users SET {col} = {col} - 1 WHERE user_id=?", (user.id,))
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target.id,))
    cursor.execute(f"UPDATE users SET {col} = {col} + 1 WHERE user_id=?", (target.id,))
    conn.commit()
    conn.close()
    
    await async_log_action(user.id, "GIFT_SHIELD", f"أهدى {display} إلى {target.name}")
    
    embed = discord.Embed(
        title=f"🎁 إهداء درع!",
        description=f"{user.mention} أهدى {display} إلى {target.mention}!",
        color=discord.Color.green()
    )
    await interaction.response.send_message(embed=embed)

@BOT.tree.command(name="gift-shield", description="أهدي درعاً لعضو آخر")
@app_commands.describe(target="العضو المستلم", shield_type="نوع الدرع (normal/advanced)")
async def slash_gift_shield(interaction: discord.Interaction, target: discord.Member, shield_type: str = "normal"):
    await interaction.response.defer(ephemeral=False)
    await gift_shield(interaction, target, shield_type)

@BOT.command(name="gift-shield")
@commands.guild_only()
async def text_gift_shield(ctx, target: discord.Member, shield_type: str = "normal"):
    await gift_shield(ctx, target, shield_type)

# ==========================================
# NEW: Buy Kamikaze Extra Use
# ==========================================

@BOT.tree.command(name="buy-kamikaze", description="شراء استخدام إضافي لرتبة المفجّر")
@app_commands.describe(quantity="عدد الاستخدامات (الحد الأقصى 3)")
async def slash_buy_kamikaze(interaction: discord.Interaction, quantity: int = 1):
    await interaction.response.defer(ephemeral=True)
    
    if quantity < 1 or quantity > 3:
        await interaction.followup.send("❌ الكمية يجب أن تكون بين 1 و 3!", ephemeral=True)
        return
    
    price = 2000 * quantity
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
    res = cursor.fetchone()
    bal = res[0] if res else 1000
    
    if bal < price:
        conn.close()
        await interaction.followup.send(f"❌ رصيدك غير كافٍ! تحتاج {price} BLZ.", ephemeral=True)
        return
    
    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (price, interaction.user.id))
    cursor.execute("UPDATE users SET kamikaze_uses = kamikaze_uses + ? WHERE user_id=?", (quantity, interaction.user.id))
    conn.commit()
    conn.close()
    
    role = interaction.guild.get_role(ROLE_KAMIKAZE_ID)
    if role:
        try:
            await interaction.user.add_roles(role)
        except:
            pass
    
    await async_log_action(interaction.user.id, "BUY_KAMIKAZE", f"اشترى {quantity} استخدام Kamikaze")
    await interaction.followup.send(f"✅ تم شراء {quantity} استخدام Kamikaze مقابل {price} BLZ!", ephemeral=True)

# ==========================================
# InfoExplanationView
# ==========================================

class InfoExplanationView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="العربية", style=discord.ButtonStyle.primary, emoji="🇸🇦")
    async def explanation_ar(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title=" # 📖 دليل ونظام اقتصاد السيرفر المتكامل",
            description=(
                "## **نظام العملات والحساب الرئيسي**\n"
                f"• تحصل تلقائياً على **1000 عملة** عند الانضمام {EMOJI_COIN}.\n"
                "• يُمكنك كسب العملات عبر التفاعل بالشات والميديا، والتواجد الصوتي الفعال.\n\n"
                "## **📊 نظام التسعيرات والكسب**\n"
                f"• قضاء ساعة كاملة بالسيرفر (مع شخص آخر) = **200 BLZ** {EMOJI_COIN}\n"
                f"• إرفاق وسائط (فيديوهات، صور) = **50 BLZ** {EMOJI_COIN}\n"
                f"• رسالة = **30 BLZ** {EMOJI_COIN}\n"
                f"• رياكشن = **10 BLZ** {EMOJI_COIN}\n\n"
                "## **شرح وظائف الأيتمات والأدوات بالأيقونات**\n"
                "• 💥 **الفلاش بانج (Flashbang):** كتم صوتي للضحية لمدة دقيقتين.\n"
                "• 🛡️ **الدرع (Shield):** يصد هجمات الفلاش.\n"
                "• 🛡️ **الدرع المتقدم (Advanced Shield):** يصد 3 هجمات فلاش.\n"
                "• ☕ **الإسبريسو (Espresso):** مضاعف X2 لمدة 15 دقيقة.\n"
                "• ☕ **الإسبريسو برو (Espresso Pro):** مضاعف X3 لمدة 20 دقيقة.\n"
                "• 🎰 **اليانصيب (Lottery):** تذكرة حظ مع سحب فوري.\n"
                "• 👻 **الشبح الخفي (Ghost):** رسالة مجهولة المصدر.\n"
                f"• {EMOJI_TARGET} **سهم الحظ (Lucky Arrow):** يسحب 100-500 BLZ من عضو عشوائي.\n"
                f"• {EMOJI_CLOCK} **تجميد الوقت (Time Freeze):** يمنع عضو من كسب العملات 15 دقيقة.\n\n"
                "## **🕵️ الرتب الخاصة والجديدة في المتجر**\n"
                "• **المهرب (Smuggler):** خصم 30% لمدة 45 دقيقة.\n"
                "• **المفجّر (Kamikaze):** تفجير الغرفة الصوتية.\n"
                "• **الجوكر (Joker):** تغيير أسماء الأعضاء لمدة 4 ساعات.\n\n"
                "## **🎭 العم شمشون (Uncle Samson)**\n"
                "• نظام خاص في صندوق الحظ بنسبة 15%.\n"
                "• يطرح سؤالاً محرجاً من 50 سؤالاً.\n"
                "• ثلاث حالات: غاضب (خصم 1000)، عادي (خصم 500)، سعيد (بدون خصم).\n\n"
                "## **📦 صندوق الحظ (Lucky Box)**\n"
                "• فرصة للفوز بعملات، أدوات، العم شمشون، أو مفتاح ستيم.\n\n"
                "## **🎁 هدية عيد الميلاد (B-day Gift)**\n"
                "• زر خاص في لوحة التحكم لإرسال هدايا للأصدقاء.\n"
                "• الحد الأدنى 1500 BLZ (1000 للمستلم + 500 رسوم)."
            ),
            color=discord.Color.green()
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        # Delete the language selection message
        try:
            await safe_delete_message(interaction.message)
        except:
            pass
        # Schedule deletion of this info embed after 3 minutes
        msg = await interaction.original_response()
        if msg:
            async def delete_info():
                await asyncio.sleep(180)  # 3 minutes
                await safe_delete_message(msg)
            asyncio.create_task(delete_info())

    @discord.ui.button(label="English", style=discord.ButtonStyle.secondary, emoji="🇺🇸")
    async def explanation_en(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="# 📖 Economy & Control Panel Manual",
            description=(
                "## **Currency & Base Wallet System**\n"
                f"• Every user receives **1000 credits** upon first entry {EMOJI_COIN}.\n"
                "• Earn coins through chat, media, and voice presence.\n\n"
                "## **📊 Pricing & Earning System**\n"
                f"• 1 full hour in voice (with others) = **200 BLZ** {EMOJI_COIN}\n"
                f"• Attaching media (videos/images) = **50 BLZ** {EMOJI_COIN}\n"
                f"• Message = **30 BLZ** {EMOJI_COIN}\n"
                f"• Reaction = **10 BLZ** {EMOJI_COIN}\n\n"
                "## **Items & Special Roles Guide**\n"
                "• 💥 **Flashbang:** Voice mutes target for 2 minutes.\n"
                "• 🛡️ **Shield:** Blocks one flashbang attack.\n"
                "• 🛡️ **Advanced Shield:** Blocks 3 flashbang attacks.\n"
                "• ☕ **Espresso:** X2 multiplier for 15 minutes.\n"
                "• ☕ **Espresso Pro:** X3 multiplier for 20 minutes.\n"
                "• 🎰 **Lucky Ticket:** Instant draw win/lose.\n"
                "• 👻 **Ghost:** Anonymous message.\n"
                f"• {EMOJI_TARGET} **Lucky Arrow:** Steals 100-500 BLZ from a random member.\n"
                f"• {EMOJI_CLOCK} **Time Freeze:** Prevents a member from earning BLZ for 15 minutes.\n\n"
                "## **🎭 Shop Roles**\n"
                "• 🕵️ **Smuggler:** 30% discount for 45 minutes.\n"
                "• 💣 **Kamikaze:** Explode voice channel.\n"
                "• 🦹 **Joker:** Change member nicknames for 4 hours.\n\n"
                "## **🎭 Uncle Samson System**\n"
                "• Special Lucky Box mechanic with 15% appearance rate.\n"
                "• Asks an embarrassing question from a list of 50.\n"
                "• 3 moods: Angry (1000 penalty), Normal (500), Happy (no penalty).\n\n"
                "## **📦 Lucky Box**\n"
                "• Win coins, items, Uncle Samson, or Steam keys.\n\n"
                "## **🎁 B-day Gift**\n"
                "• Send birthday gifts to friends.\n"
                "• Minimum 1500 BLZ (1000 recipient + 500 tax)."
            ),
            color=discord.Color.blue()
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        # Delete the language selection message
        try:
            await safe_delete_message(interaction.message)
        except:
            pass
        # Schedule deletion after 3 minutes
        msg = await interaction.original_response()
        if msg:
            async def delete_info():
                await asyncio.sleep(180)
                await safe_delete_message(msg)
            asyncio.create_task(delete_info())

# ==========================================
# Trade System (Original working version) - MODIFIED for public channel result
# ==========================================

_pending_trades = {}

class TradeModal(discord.ui.Modal):
    def __init__(self, lang_txt):
        super().__init__(title=lang_txt["trade_modal_title"])
        self.lang_txt = lang_txt
        self.username_input = discord.ui.TextInput(label=lang_txt["user_name_label"], required=True)
        self.requested_item_input = discord.ui.TextInput(label=lang_txt["item_name_label"], required=True)
        self.requested_qty_input = discord.ui.TextInput(label="الكمية / Quantity", default="1", max_length=3, required=True)
        self.offer_input = discord.ui.TextInput(label=lang_txt["offer_label"], style=discord.TextStyle.long, required=True)
        self.add_item(self.username_input)
        self.add_item(self.requested_item_input)
        self.add_item(self.requested_qty_input)
        self.add_item(self.offer_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            quantity = int(self.requested_qty_input.value.strip())
            if quantity < 1 or quantity > 99:
                raise ValueError
        except ValueError:
            await interaction.followup.send("❌ الكمية غير صحيحة (1-99).", ephemeral=True)
            await schedule_ephemeral_cleanup(interaction)
            return
        
        target_username = self.username_input.value.strip()
        requested_item = self.requested_item_input.value.strip()
        offer_text = self.offer_input.value.strip()
        
        target_member = discord.utils.find(
            lambda m: m.name.lower() == target_username.lower() or m.display_name.lower() == target_username.lower(),
            interaction.guild.members,
        )
        if not target_member:
            await interaction.followup.send(self.lang_txt["trade_invalid_user"], ephemeral=True)
            await schedule_ephemeral_cleanup(interaction)
            return
        
        if target_member.id == interaction.user.id:
            await interaction.followup.send("❌ لا يمكنك التداول مع نفسك!", ephemeral=True)
            await schedule_ephemeral_cleanup(interaction)
            return
        
        req_col = resolve_trade_column(requested_item)
        if not req_col:
            await interaction.followup.send("❌ الأيتم المطلوب غير صحيح! استخدم: flash, shield, espresso, ticket, ghost, lucky_arrow, time_freeze, advanced_shield, espresso_basic, espresso_pro", ephemeral=True)
            await schedule_ephemeral_cleanup(interaction)
            return
        
        offer_items = {}
        offer_currency = 0
        import re
        currency_match = re.match(r'^\s*(\d+)\s*BLZ\s*$', offer_text, re.IGNORECASE)
        if currency_match:
            offer_currency = int(currency_match.group(1))
            if offer_currency <= 0:
                await interaction.followup.send("❌ المبلغ يجب أن يكون موجباً!", ephemeral=True)
                await schedule_ephemeral_cleanup(interaction)
                return
        else:
            parts = [p.strip() for p in offer_text.split('+') if p.strip()]
            for part in parts:
                m = re.match(r'^\s*(\d+)\s*([a-zA-Z_ ]+)\s*$', part)
                if not m:
                    await interaction.followup.send(f"❌ صيغة العرض غير صحيحة: `{part}`. استخدم مثلاً: 500 BLZ أو 5 espresso أو 2 flash + 3 shield", ephemeral=True)
                    await schedule_ephemeral_cleanup(interaction)
                    return
                qty = int(m.group(1))
                item_name = m.group(2).strip().lower()
                col = resolve_trade_column(item_name)
                if not col:
                    await interaction.followup.send(f"❌ الأيتم `{item_name}` غير صحيح!", ephemeral=True)
                    await schedule_ephemeral_cleanup(interaction)
                    return
                if col in ['smuggle_role', 'kamikaze_role', 'joker_role']:
                    await interaction.followup.send("❌ لا يمكن تداول الرتب!", ephemeral=True)
                    await schedule_ephemeral_cleanup(interaction)
                    return
                offer_items[col] = offer_items.get(col, 0) + qty
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        sender_balance = res[0] if res else 1000
        
        for col, qty in offer_items.items():
            cursor.execute(f"SELECT {col} FROM users WHERE user_id=?", (interaction.user.id,))
            res = cursor.fetchone()
            if not res or res[0] < qty:
                conn.close()
                await interaction.followup.send(f"❌ ليس لديك كمية كافية من `{col}` (تحتاج {qty}, لديك {res[0] if res else 0})", ephemeral=True)
                await schedule_ephemeral_cleanup(interaction)
                return
        if offer_currency > sender_balance:
            conn.close()
            await interaction.followup.send(f"❌ رصيدك غير كافٍ! تحتاج {offer_currency} BLZ, لديك {sender_balance}", ephemeral=True)
            await schedule_ephemeral_cleanup(interaction)
            return
        
        cursor.execute(f"SELECT {req_col} FROM users WHERE user_id=?", (target_member.id,))
        res = cursor.fetchone()
        if not res or res[0] < quantity:
            conn.close()
            await interaction.followup.send(f"❌ {target_member.mention} لا يملك كمية كافية من `{requested_item}` (لديه {res[0] if res else 0})", ephemeral=True)
            await schedule_ephemeral_cleanup(interaction)
            return
        
        conn.close()
        
        trade_id = secrets.token_urlsafe(8)
        _pending_trades[trade_id] = {
            'sender_id': interaction.user.id,
            'receiver_id': target_member.id,
            'guild_id': interaction.guild.id,
            'channel_id': interaction.channel.id,  # store for result
            'requested_col': req_col,
            'requested_qty': quantity,
            'offer_items': offer_items,
            'offer_currency': offer_currency,
            'timestamp': datetime.now(timezone.utc),
            'reported': False,
        }
        
        lang = await async_get_lang(interaction.guild_id)
        txt = LOCALIZATION[lang]
        embed = discord.Embed(
            title=txt["trade_request_title"],
            description=txt["trade_request_description"].format(
                sender=interaction.user.mention,
                requested_item=requested_item,
                requested_qty=quantity,
                offer=offer_text
            ),
            color=discord.Color.blue()
        )
        embed.set_footer(text=f"Trade ID: {trade_id} | هذا الطلب مفتوح حتى يتم الرد")
        view = TradeResponseView(trade_id, lang)
        
        file = None
        try:
            file = discord.File("Trade/Trade Request.png", filename="trade_request.png")
            embed.set_image(url="attachment://trade_request.png")
        except:
            pass
        
        dm_sent = await send_temporary_dm(target_member, embed=embed, view=view, duration=None, file=file)
        if dm_sent:
            await async_log_action(interaction.user.id, "TRADE_REQUEST", f"طلب تداول: يريد {quantity}x {requested_item} من {target_member.name} ويعرض {offer_text}")
            await interaction.followup.send(txt["trade_sent_dm"], ephemeral=True)
        else:
            await interaction.followup.send("❌ فشل إرسال رسالة خاصة للعضو!", ephemeral=True)
            _pending_trades.pop(trade_id, None)
        
        await schedule_ephemeral_cleanup(interaction)
        # Auto-delete trade response after 5 seconds
        await asyncio.sleep(5)
        try:
            msg = await interaction.original_response()
            await safe_delete_message(msg)
        except:
            pass

class TradeResponseView(discord.ui.View):
    def __init__(self, trade_id, lang):
        super().__init__(timeout=None)
        self.trade_id = trade_id
        self.lang = lang
        self.txt = LOCALIZATION[lang]
    
    def get_trade_data(self):
        return _pending_trades.get(self.trade_id)
    
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        data = self.get_trade_data()
        if not data:
            await interaction.response.send_message(self.txt["trade_expired"], ephemeral=True)
            return False
        if interaction.user.id != data['receiver_id']:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="✅ قبول", style=discord.ButtonStyle.success, custom_id="trade_accept")
    async def accept_trade(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        data = self.get_trade_data()
        if not data:
            await interaction.followup.send(self.txt["trade_expired"], ephemeral=True)
            self.stop()
            return
        
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            for col, qty in data['offer_items'].items():
                cursor.execute(f"SELECT {col} FROM users WHERE user_id=?", (data['sender_id'],))
                res = cursor.fetchone()
                if not res or res[0] < qty:
                    await interaction.followup.send(f"❌ المرسل لم يعد يملك كمية كافية من {col} (لديه {res[0] if res else 0})", ephemeral=True)
                    conn.close()
                    self.stop()
                    _pending_trades.pop(self.trade_id, None)
                    return
            if data['offer_currency'] > 0:
                cursor.execute("SELECT balance FROM users WHERE user_id=?", (data['sender_id'],))
                res = cursor.fetchone()
                if not res or res[0] < data['offer_currency']:
                    await interaction.followup.send(f"❌ المرسل لم يعد يملك رصيداً كافياً (لديه {res[0] if res else 0})", ephemeral=True)
                    conn.close()
                    self.stop()
                    _pending_trades.pop(self.trade_id, None)
                    return
            cursor.execute(f"SELECT {data['requested_col']} FROM users WHERE user_id=?", (data['receiver_id'],))
            res = cursor.fetchone()
            if not res or res[0] < data['requested_qty']:
                await interaction.followup.send(f"❌ أنت لم تعد تملك كمية كافية من {data['requested_col']} (لديك {res[0] if res else 0})", ephemeral=True)
                conn.close()
                self.stop()
                _pending_trades.pop(self.trade_id, None)
                return
            
            for col, qty in data['offer_items'].items():
                cursor.execute(f"UPDATE users SET {col} = {col} - ? WHERE user_id=?", (qty, data['sender_id']))
                cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (data['receiver_id'],))
                cursor.execute(f"UPDATE users SET {col} = {col} + ? WHERE user_id=?", (qty, data['receiver_id']))
            if data['offer_currency'] > 0:
                cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (data['offer_currency'], data['sender_id']))
                cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (data['offer_currency'], data['receiver_id']))
            cursor.execute(f"UPDATE users SET {data['requested_col']} = {data['requested_col']} - ? WHERE user_id=?", (data['requested_qty'], data['receiver_id']))
            cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (data['sender_id'],))
            cursor.execute(f"UPDATE users SET {data['requested_col']} = {data['requested_col']} + ? WHERE user_id=?", (data['requested_qty'], data['sender_id']))
            
            conn.commit()
            conn.close()
        
        await async_log_action(data['sender_id'], "TRADE_ACCEPT", f"تم قبول التداول مع {data['receiver_id']}")
        await async_log_action(data['receiver_id'], "TRADE_ACCEPT_RECV", f"تم قبول التداول مع {data['sender_id']}")
        
        # Send DM to receiver (who accepted) - using bot.get_guild
        guild = BOT.get_guild(data['guild_id'])
        if guild is None:
            await interaction.followup.send("❌ Guild not found.", ephemeral=True)
            self.stop()
            _pending_trades.pop(self.trade_id, None)
            return
        
        receiver = interaction.user
        sender = guild.get_member(data['sender_id'])
        if sender is None:
            try:
                sender = await guild.fetch_member(data['sender_id'])
            except:
                sender = None
        
        if receiver:
            embed = discord.Embed(
                title="✅ Trade Completed!",
                description=self.txt["trade_accept_dm"].format(sender_id=data['sender_id']),
                color=discord.Color.green()
            )
            try:
                await receiver.send(embed=embed)
            except Exception as e:
                print(f"[Trade] Failed to send receiver DM: {e}")
        
        if sender:
            embed = discord.Embed(
                title="✅ Trade Completed!",
                description=self.txt["trade_sender_accept_dm"].format(receiver_id=interaction.user.id),
                color=discord.Color.green()
            )
            try:
                await sender.send(embed=embed)
            except Exception as e:
                print(f"[Trade] Failed to send sender DM: {e}")
        
        await interaction.followup.send("✅ تمت الصفقة بنجاح!", ephemeral=True)
        self.stop()
        _pending_trades.pop(self.trade_id, None)
        # Delete the accept response after 5 seconds
        await asyncio.sleep(5)
        try:
            msg = await interaction.original_response()
            await safe_delete_message(msg)
        except:
            pass

    @discord.ui.button(label="❌ رفض", style=discord.ButtonStyle.danger, custom_id="trade_decline")
    async def decline_trade(self, interaction: discord.Interaction, button: discord.ui.Button):
        data = self.get_trade_data()
        if data:
            await async_log_action(data['sender_id'], "TRADE_DECLINE", f"رفض {data['receiver_id']} التداول")
            await async_log_action(data['receiver_id'], "TRADE_DECLINE_RECV", f"رفض التداول مع {data['sender_id']}")
            
            # Send DM to receiver (who declined)
            try:
                receiver = interaction.user
                if receiver:
                    embed = discord.Embed(
                        title="❌ Trade Declined",
                        description=self.txt["trade_decline_dm"].format(sender_id=data['sender_id']),
                        color=discord.Color.red()
                    )
                    await receiver.send(embed=embed)
            except Exception as e:
                print(f"[Trade] Failed to send receiver DM: {e}")
            
            # Send DM to sender (who requested)
            guild = BOT.get_guild(data['guild_id'])
            if guild:
                sender = guild.get_member(data['sender_id'])
                if sender is None:
                    try:
                        sender = await guild.fetch_member(data['sender_id'])
                    except:
                        sender = None
                if sender:
                    embed = discord.Embed(
                        title="❌ Trade Declined",
                        description=self.txt["trade_sender_decline_dm"].format(receiver_id=interaction.user.id),
                        color=discord.Color.red()
                    )
                    try:
                        await sender.send(embed=embed)
                    except Exception as e:
                        print(f"[Trade] Failed to send sender DM: {e}")
            
            _pending_trades.pop(self.trade_id, None)
        await interaction.response.send_message("❌ لقد رفضت طلب التداول.", ephemeral=True)
        self.stop()
        # Delete after 5 seconds
        await asyncio.sleep(5)
        try:
            msg = await interaction.original_response()
            await safe_delete_message(msg)
        except:
            pass

    @discord.ui.button(label="🚨 بلاغ عن نصب", style=discord.ButtonStyle.danger, custom_id="trade_scam")
    async def report_scam(self, interaction: discord.Interaction, button: discord.ui.Button):
        data = self.get_trade_data()
        if not data:
            await interaction.response.send_message(self.txt["trade_expired"], ephemeral=True)
            return
        
        if data.get('reported', False):
            await interaction.response.send_message(self.txt["scam_already_reported"], ephemeral=True)
            return
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        balance = res[0] if res else 1000
        if balance < 200:
            await interaction.response.send_message(self.txt["scam_insufficient"], ephemeral=True)
            conn.close()
            return
        
        cursor.execute("UPDATE users SET balance = balance - 200 WHERE user_id=?", (interaction.user.id,))
        conn.commit()
        conn.close()
        
        data['reported'] = True
        _pending_trades[self.trade_id] = data
        await async_log_action(interaction.user.id, "TRADE_SCAM_REPORT", f"أبلغ عن تداول مع {data['sender_id']}")
        _pending_trades.pop(self.trade_id, None)
        
        channel = BOT.get_channel(1257909845382664212)
        if channel:
            lang = await async_get_lang(interaction.guild_id)
            txt = LOCALIZATION[lang]
            # Fix scam report: attacker is sender, victim is receiver (reporter)
            embed = discord.Embed(
                title=txt["scam_report_title"],
                description=txt["scam_report_desc"].format(
                    user=f"<@{data['sender_id']}>",  # attacker
                    target=interaction.user.mention   # victim (reporter)
                ),
                color=discord.Color.red()
            )
            try:
                file = discord.File("Trade/scam.png", filename="scam.png")
                embed.set_image(url="attachment://scam.png")
                await channel.send(embed=embed, file=file)
            except:
                await channel.send(embed=embed)
        
        await interaction.response.send_message("🚨 تم إرسال البلاغ! تم خصم 200 BLZ.", ephemeral=True)
        self.stop()
        # Delete after 5 seconds
        await asyncio.sleep(5)
        try:
            msg = await interaction.original_response()
            await safe_delete_message(msg)
        except:
            pass

# ==========================================
# (تابع من الجزء 1)
# ==========================================

# ==========================================
# Flashbang Modal (Updated with Advanced Shield support)
# ==========================================

class FlashbangModal(discord.ui.Modal):
    def __init__(self, lang_txt):
        super().__init__(title="💥 استخدام فلاش")
        self.lang_txt = lang_txt
        self.target_input = discord.ui.TextInput(label="اسم المستخدم الضحية (Username)", required=True)
        self.add_item(self.target_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.followup.send(f"❌ You are blocked from economy actions: {econ_ban}", ephemeral=True)
            return
        
        target_username = self.target_input.value.strip()
        target_member = None
        for m in interaction.guild.members:
            if m.name == target_username:
                target_member = m
                break
                
        if not target_member:
            await interaction.followup.send("❌ لم يتم العثور على العضو!", ephemeral=True)
            return
            
        if target_member.id == interaction.user.id:
            await interaction.followup.send(self.lang_txt["flash_self"], ephemeral=True)
            return

        async with db_lock:
            try:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("SELECT flashbang_count FROM users WHERE user_id=?", (interaction.user.id,))
                user_res = cursor.fetchone()
                
                if not user_res or user_res[0] <= 0:
                    await interaction.followup.send(self.lang_txt["no_item"], ephemeral=True)
                    await asyncio.sleep(15)
                    try:
                        await safe_delete_message(await interaction.original_response())
                    except Exception:
                        pass
                    conn.close()
                    return
                    
                cursor.execute("SELECT shield_count, advanced_shield_count FROM users WHERE user_id=?", (target_member.id,))
                target_res = cursor.fetchone()
                cursor.execute("UPDATE users SET flashbang_count = flashbang_count - 1 WHERE user_id=?", (interaction.user.id,))
                
                shield_used = False
                shield_type = None
                if target_res:
                    adv_shield = target_res[1] if len(target_res) > 1 else 0
                    if adv_shield > 0:
                        cursor.execute("UPDATE users SET advanced_shield_count = advanced_shield_count - 1 WHERE user_id=?", (target_member.id,))
                        shield_used = True
                        shield_type = "Advanced Shield"
                    elif target_res[0] > 0:
                        cursor.execute("UPDATE users SET shield_count = shield_count - 1 WHERE user_id=?", (target_member.id,))
                        shield_used = True
                        shield_type = "Shield"
                
                if shield_used:
                    conn.commit()
                    conn.close()
                    try:
                        await async_log_action(interaction.user.id, "FLASH_SHIELDED", f"فلاش على {target_member.name} تم صده بـ {shield_type}")
                    except: pass
                    # Send public message
                    await interaction.channel.send(f"{target_member.mention} 🛡️ تم صد الفلاش بواسطة {shield_type}!")
                    # Send DM to target
                    try:
                        await target_member.send(f"🛡️ تم صد الـ Flash بواسطة درعك! (من {interaction.user.name})")
                    except:
                        pass
                    # Delete ephemeral response after 5s
                    await asyncio.sleep(5)
                    try:
                        await safe_delete_message(await interaction.original_response())
                    except:
                        pass
                    return

                expire = (datetime.now(timezone.utc) + timedelta(minutes=2)).strftime('%Y-%m-%d %H:%M:%S')
                cursor.execute("INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'flashbang', ?)",
                               (target_member.id, interaction.guild.id, expire))
                conn.commit()
                conn.close()
            except Exception:
                await interaction.followup.send("❌ خطأ في قاعدة البيانات!", ephemeral=True)
                await asyncio.sleep(15)
                try:
                    await safe_delete_message(await interaction.original_response())
                except Exception:
                    pass
                return

        try:
            await async_log_action(interaction.user.id, "USE_FLASHBANG", f"فلاش {target_member.name}")
        except: pass
        
        # Send public message and store for later deletion
        try:
            if target_member.voice:
                await target_member.edit(mute=True)
            public_msg = await interaction.channel.send(self.lang_txt["flash_success"].format(target_member.mention))
            # Send DM to target with Embed
            dm_embed = discord.Embed(
                title="💥 تم استخدام Flash عليك!",
                color=discord.Color.red()
            )
            dm_embed.set_author(name=interaction.user.name, icon_url=interaction.user.display_avatar.url)
            dm_embed.add_field(name="👤 الفاعل", value=interaction.user.mention, inline=True)
            dm_embed.add_field(name="⏱️ المدة", value="دقيقتان", inline=True)
            dm_embed.set_footer(text=f"تم فلشك بواسطة {interaction.user.name}")
            try:
                await target_member.send(embed=dm_embed)
            except:
                pass
            # Store message ID in active_effects extra_data
            async with db_lock:
                conn = get_db_connection()
                cursor = conn.cursor()
                extra_data = json.dumps({"message_id": public_msg.id, "channel_id": public_msg.channel.id})
                cursor.execute(
                    "UPDATE active_effects SET extra_data = ? WHERE user_id = ? AND effect_type = 'flashbang'",
                    (extra_data, target_member.id)
                )
                conn.commit()
                conn.close()
        except Exception as e:
            print(f"[ERROR] Flashbang mute failed: {e}")
            public_msg = await interaction.channel.send(f"💥 {target_member.mention} تم فلشه!")
        
        # Delete ephemeral response after 5 seconds
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except:
            pass

# ==========================================
# Ghost Modal (Enhanced with channel, media, alias)
# ==========================================

class GhostModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="👻 همس الشبح الخفي")
        self.msg_input = discord.ui.TextInput(label="الرسالة المجهولة", style=discord.TextStyle.long, required=True)
        self.add_item(self.msg_input)
        self.channel_input = discord.ui.TextInput(label="ID القناة (اختياري)", required=False, placeholder="اترك فارغاً للقناة الافتراضية")
        self.add_item(self.channel_input)
        self.media_input = discord.ui.TextInput(label="رابط صورة/فيديو (اختياري)", required=False, placeholder="https://...")
        self.add_item(self.media_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT ghost_count FROM users WHERE user_id=?", (interaction.user.id,))
            res = cursor.fetchone()
            if not res or res[0] <= 0:
                await interaction.followup.send("❌ لا تملك أيتم الشبح!", ephemeral=True)
                await asyncio.sleep(15)
                try:
                    await safe_delete_message(await interaction.original_response())
                except Exception:
                    pass
                conn.close()
                return
            cursor.execute("UPDATE users SET ghost_count = ghost_count - 1 WHERE user_id=?", (interaction.user.id,))
            conn.commit()
            conn.close()

        # Log with details
        details = f"أرسل رسالة مجهولة: {self.msg_input.value}"
        if self.media_input.value:
            details += f" | الرابط: {self.media_input.value}"
        await async_log_action(interaction.user.id, "USE_GHOST", details)
        
        try:
            names_str = await async_get_config_str('joker_preset_names')
            names = json.loads(names_str) if names_str else ["Ghost", "Shadow", "Mystery"]
            alias = random.choice(names)
        except:
            alias = "Ghost"
        
        embed = discord.Embed(
            title=f"👻 {alias} يهمس...",
            description=f"```\n{self.msg_input.value}\n```",
            color=discord.Color.dark_gray()
        )
        
        # Fix: Only set image if it's a valid URL
        if self.media_input.value:
            url = self.media_input.value.strip()
            if url.startswith(('http://', 'https://')):
                embed.set_image(url=url)
            # else: ignore invalid URL to prevent HTTPException
        
        target_channel = None
        if self.channel_input.value:
            try:
                channel_id = int(self.channel_input.value.strip())
                target_channel = BOT.get_channel(channel_id)
            except:
                pass
        
        if not target_channel:
            target_channel = BOT.get_channel(1257909845382664212)
        
        if target_channel:
            msg = await target_channel.send(embed=embed)
            try:
                await msg.add_reaction("👍")
                await msg.add_reaction("😂")
                await msg.add_reaction("😱")
            except:
                pass
        else:
            await interaction.channel.send(embed=embed)
            
        await interaction.followup.send("✅ تم إرسال همستك الشبحية!", ephemeral=True)
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except Exception:
            pass

# ==========================================
# Birthday Gift Modal
# ==========================================

class BirthdayGiftModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="🎁 B-day Gift")
        self.username_input = discord.ui.TextInput(label="Username للمستلم", style=discord.TextStyle.short, required=True)
        self.amount_input = discord.ui.TextInput(label="Amount للمبلغ", style=discord.TextStyle.short, required=True)
        self.message_input = discord.ui.TextInput(label="Message لرسالة اختيارية", style=discord.TextStyle.long, required=False)
        self.add_item(self.username_input)
        self.add_item(self.amount_input)
        self.add_item(self.message_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            amount = int(self.amount_input.value)
            if amount <= 0:
                await interaction.followup.send("❌ المبلغ يجب أن يكون أكبر من صفر!", ephemeral=True)
                return
        except ValueError:
            await interaction.followup.send("❌ المبلغ غير صحيح!", ephemeral=True)
            return
        
        # 15% tax
        tax = int(amount * 0.15)
        total_cost = amount + tax
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        bal = res[0] if res else 1000
        
        if bal < total_cost:
            await interaction.followup.send(f"❌ تحتاج {total_cost} BLZ (المبلغ {amount} + ضريبة {tax})!", ephemeral=True)
            return
        
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (total_cost, interaction.user.id))
        conn.commit()
        conn.close()
        
        username = self.username_input.value.strip()
        target_member = None
        if username.startswith("<@") and username.endswith(">"):
            user_id = int(username.strip("<@!>"))
            target_member = interaction.guild.get_member(user_id)
        else:
            for member in interaction.guild.members:
                if member.name.lower() == username.lower() or (member.nick and member.nick.lower() == username.lower()):
                    target_member = member
                    break
        
        if not target_member:
            await interaction.followup.send("❌ لم يتم العثور على المستخدم!", ephemeral=True)
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (total_cost, interaction.user.id))
            conn.commit()
            conn.close()
            return
        
        # Receiver gets full amount
        recipient_amount = amount
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target_member.id,))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (recipient_amount, target_member.id))
        conn.commit()
        conn.close()
        
        # Use local image file for birthday - SINGLE message only
        birthday_image_path = os.path.join(BASE_DIR, "Happy Birthday.png")
        embed = discord.Embed(
            title="🎂 عيد ميلاد سعيد! 🎂",
            description=f"{interaction.user.mention} أرسل هدية بقيمة **{recipient_amount} BLZ** بمناسبة عيد ميلادك! 🎉",
            color=discord.Color.pink()
        )
        if self.message_input.value:
            embed.add_field(name="رسالة", value=self.message_input.value, inline=False)
        
        # Log details
        log_details = f"أرسل هدية: المبلغ {amount} BLZ، الضريبة {tax}، المستلم {target_member.name}، الرسالة: {self.message_input.value}"
        await async_log_action(interaction.user.id, "BDAY_GIFT", log_details)
        
        try:
            if os.path.exists(birthday_image_path):
                file = discord.File(birthday_image_path, filename="happy_birthday.png")
                embed.set_image(url="attachment://happy_birthday.png")
                await target_member.send(embed=embed, file=file)
            else:
                # Fallback to URL
                gift_image_url = await create_birthday_gift_image(target_member, amount, self.message_input.value)
                if gift_image_url and gift_image_url.startswith(('http://', 'https://')):
                    embed.set_image(url=gift_image_url)
                await target_member.send(embed=embed)
            
            await interaction.followup.send(f"✅ تم إرسال الهدية إلى {target_member.mention}!", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("✅ تم التحويل لكن المستلم لا يقبل DM!", ephemeral=True)
        # Auto-delete after 5 seconds
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except:
            pass

# ==========================================
# Uncle Shamshon Views and Modals
# ==========================================

class UncleShamshonAnswerView(discord.ui.View):
    def __init__(self, user_id, mood, question_ar, question_en, initial_msg):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.mood = mood
        self.question_ar = question_ar
        self.question_en = question_en
        self.initial_msg = initial_msg  # the message containing the question

    @discord.ui.button(label="💬 الرد / Answer", style=discord.ButtonStyle.primary)
    async def answer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Delete the question message
        await safe_delete_message(self.initial_msg)
        await async_log_action(self.user_id, "UNCLE_SHAMSHON_ANSWER", f"رد على سؤال العم شمشون")
        await interaction.response.send_modal(UncleShamshonAnswerModal(self.user_id, self.mood, self.question_ar, self.question_en))
        self.stop()

    @discord.ui.button(label="❌ إلغاء / Cancel", style=discord.ButtonStyle.danger)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Delete the question message
        await safe_delete_message(self.initial_msg)
        view = UncleShamshonCancelConfirmView(self.user_id, self.mood)
        embed = discord.Embed(
            title="⚠️ تأكيد الإلغاء / Cancel Confirmation",
            description="هل أنت متأكد من إلغاء التحدي؟",
            color=discord.Color.red()
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        self.stop()

class UncleShamshonCancelConfirmView(discord.ui.View):
    def __init__(self, user_id, mood):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.mood = mood

    @discord.ui.button(label="✅ نعم، أريد الإلغاء / Yes, Cancel", style=discord.ButtonStyle.danger)
    async def confirm_cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        if self.mood == "angry":
            penalty = 1000
        elif self.mood == "normal":
            penalty = 500
        else:
            penalty = 0
        
        if penalty > 0:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (penalty, self.user_id))
            conn.commit()
            conn.close()
            await interaction.followup.send(f"❌ تم الإلغاء وخصم {penalty} BLZ!", ephemeral=True)
            await async_log_action(self.user_id, "UNCLE_SHAMSHON_CANCEL", f"إلغاء - خصم {penalty}")
        else:
            await interaction.followup.send("✅ تم الإلغاء بدون خصم!", ephemeral=True)
        self.stop()
        # Delete after 5s
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except:
            pass

    @discord.ui.button(label="🔙 عودة / Back", style=discord.ButtonStyle.secondary)
    async def go_back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("❌ تم إلغاء الإلغاء.", ephemeral=True)
        self.stop()
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except:
            pass

class UncleShamshonAnswerModal(discord.ui.Modal):
    def __init__(self, user_id, mood, question_ar, question_en):
        super().__init__(title="🎭 العم شمشون يسألك")
        self.user_id = user_id
        self.mood = mood
        self.question_ar = question_ar
        self.question_en = question_en
        self.answer_input = discord.ui.TextInput(
            label="أجب على السؤال / Answer the question",
            style=discord.TextStyle.long,
            required=True,
            placeholder="اكتب إجابتك هنا..."
        )
        self.add_item(self.answer_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        await async_log_action(self.user_id, "UNCLE_SHAMSHON_SUBMIT", f"الإجابة: {self.answer_input.value}")
        
        embed = discord.Embed(
            title="🎭 العم شمشون يفكر...",
            description=f"إجابتك: {self.answer_input.value}\n\nالعم يقرر...",
            color=discord.Color.orange()
        )
        thinking_msg = await interaction.followup.send(embed=embed, ephemeral=True)
        await asyncio.sleep(2)
        
        if self.mood == "happy":
            decision = random.choices(["excellent", "acceptable"], weights=[90, 10])[0]
        elif self.mood == "normal":
            decision = random.choices(["excellent", "acceptable", "rejected"], weights=[60, 30, 10])[0]
        else:
            decision = random.choices(["excellent", "acceptable", "rejected"], weights=[40, 40, 20])[0]
        
        # Delete thinking message
        await safe_delete_message(thinking_msg)
        
        if decision == "excellent":
            won_item = random.choice(["flashbang_count", "shield_count", "espresso_count", "ticket_count", "ghost_count"])
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(f"UPDATE users SET {won_item} = {won_item} + 1 WHERE user_id=?", (self.user_id,))
            conn.commit()
            conn.close()
            result_msg = f"🎉 إجابة ممتازة! حصلت على **{won_item.replace('_count', '')}**!"
            await async_log_action(self.user_id, "UNCLE_SHAMSHON_EXCELLENT", f"إجابة ممتازة - حصل على {won_item}")
        elif decision == "acceptable":
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET balance = balance - 500 WHERE user_id=?", (self.user_id,))
            won_item = random.choice(["flashbang_count", "shield_count", "espresso_count", "ticket_count", "ghost_count"])
            cursor.execute(f"UPDATE users SET {won_item} = {won_item} + 1 WHERE user_id=?", (self.user_id,))
            conn.commit()
            conn.close()
            result_msg = f"😐 إجابة مقبولة! خصم 500 BLZ وحصلت على **{won_item.replace('_count', '')}**!"
            await async_log_action(self.user_id, "UNCLE_SHAMSHON_ACCEPTABLE", f"إجابة مقبولة - خصم 500")
        else:
            if self.mood == "happy":
                penalty = 0
            elif self.mood == "normal":
                penalty = 500
            else:
                penalty = 1000
            if penalty > 0:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (penalty, self.user_id))
                conn.commit()
                conn.close()
                result_msg = f"❌ إجابة مرفوضة! خصم {penalty} BLZ!"
            else:
                result_msg = f"😊 إجابة مرفوضة لكن العم سعيد! لا خصم!"
            await async_log_action(self.user_id, "UNCLE_SHAMSHON_REJECTED", f"إجابة مرفوضة - خصم {penalty}")
        
        result_embed = discord.Embed(
            title="🎭 قرار العم شمشون",
            description=result_msg,
            color=discord.Color.gold()
        )
        result_msg_obj = await interaction.followup.send(embed=result_embed, ephemeral=True)
        # Schedule deletion of final decision after 5s
        async def delete_result():
            await asyncio.sleep(5)
            await safe_delete_message(result_msg_obj)
        asyncio.create_task(delete_result())

# ==========================================
# Transfer Coins Modal
# ==========================================

class TransferCoinsModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="💸 إرسال العملات / Transfer Coins")
        self.username_input = discord.ui.TextInput(label="Username للمستلم", style=discord.TextStyle.short, required=True)
        self.amount_input = discord.ui.TextInput(label="Amount للمبلغ", style=discord.TextStyle.short, required=True)
        self.reason_input = discord.ui.TextInput(label="السبب / Reason (Required)", style=discord.TextStyle.long, required=True)
        self.add_item(self.username_input)
        self.add_item(self.amount_input)
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.followup.send(f"❌ محظور اقتصادياً: {econ_ban}", ephemeral=True)
            return
        
        try:
            amount = int(self.amount_input.value)
            if amount <= 0:
                await interaction.followup.send("❌ المبلغ يجب أن يكون موجباً!", ephemeral=True)
                return
        except ValueError:
            await interaction.followup.send("❌ المبلغ غير صحيح!", ephemeral=True)
            return
        
        tax = int(amount * 0.1)
        total_deduction = amount + tax
        
        recipient_username = self.username_input.value.strip()
        target_member = None
        for member in interaction.guild.members:
            if member.name.lower() == recipient_username.lower() or member.display_name.lower() == recipient_username.lower():
                target_member = member
                break
        
        if not target_member:
            await interaction.followup.send("❌ المستخدم غير موجود!", ephemeral=True)
            return
        if target_member.id == interaction.user.id:
            await interaction.followup.send("❌ لا يمكنك التحويل لنفسك!", ephemeral=True)
            return
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        sender_balance = res[0] if res else 1000
        
        if sender_balance < total_deduction:
            await interaction.followup.send(f"❌ تحتاج {total_deduction} BLZ (المبلغ {amount} + ضريبة {tax})!", ephemeral=True)
            return
        
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (total_deduction, interaction.user.id))
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target_member.id,))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, target_member.id))
        conn.commit()
        conn.close()
        
        # Send DM with transfer image
        embed = discord.Embed(
            title="💸 حوالة جديدة!",
            description=f"استلمت {amount} BLZ من {interaction.user.mention}",
            color=discord.Color.green()
        )
        embed.add_field(name="السبب", value=self.reason_input.value, inline=False)
        
        # Attach transfer image
        transfer_image_path = os.path.join(BASE_DIR, "Coins Transfer", "Coins Transfer.png")
        try:
            if os.path.exists(transfer_image_path):
                file = discord.File(transfer_image_path, filename="coins_transfer.png")
                embed.set_image(url="attachment://coins_transfer.png")
                await target_member.send(embed=embed, file=file)
            else:
                await target_member.send(embed=embed)
        except discord.Forbidden:
            await interaction.followup.send(f"✅ تم التحويل لكن المستلم لا يقبل DM!", ephemeral=True)
        
        await interaction.followup.send(f"✅ تم تحويل {amount} BLZ إلى {target_member.mention}!", ephemeral=True)
        await async_log_action(interaction.user.id, "TRANSFER_COINS", f"حول {amount} BLZ إلى {target_member.name}")
        # Auto-delete after 5 seconds
        await asyncio.sleep(5)
        try:
            await safe_delete_message(await interaction.original_response())
        except:
            pass

# ==========================================
# Shop System (Enhanced with Daily Offer, Limits, Confirm, Discount)
# ==========================================

# --- Daily Offer Helpers ---

def get_daily_offer():
    try:
        item = get_config_str('daily_offer_item')
        discount = get_config_int('daily_offer_discount')
        expiry = get_config_str('daily_offer_expiry')
        if item and discount > 0:
            now = datetime.now(timezone.utc).strftime('%Y-%m-%d')
            if expiry and expiry >= now:
                return item, discount
        return None, 0
    except:
        return None, 0

def update_daily_offer():
    try:
        items = ['flashbang', 'shield', 'espresso', 'ticket', 'ghost', 'lucky_arrow', 'time_freeze', 'advanced_shield']
        item = random.choice(items)
        discount = random.choice([15, 20, 25, 30, 35, 40, 50])
        set_config_str('daily_offer_item', item)
        set_config_int('daily_offer_discount', discount)
        now = datetime.now(timezone.utc)
        expiry = now.replace(hour=23, minute=59, second=59).strftime('%Y-%m-%d')
        set_config_str('daily_offer_expiry', expiry)
        print(f"[Daily Offer] New offer: {item} @ {discount}% off")
    except Exception as e:
        print(f"[Daily Offer] Error: {e}")

# --- NEW Discount System (3-day rotation) ---

def get_shop_items_list():
    return ['flashbang', 'shield', 'espresso_basic', 'espresso_pro', 'ticket', 'ghost', 'lucky_arrow', 'time_freeze', 'advanced_shield']

def generate_discount():
    if random.random() < 0.8:
        return random.randint(5, 20)
    else:
        return random.randint(21, 50)

def get_current_discount():
    discount_item = get_config_str('discount_item')
    discount_percent = get_config_int('discount_percent')
    discount_start_str = get_config_str('discount_start')
    
    if not discount_item or discount_percent == 0 or not discount_start_str:
        items = get_shop_items_list()
        item = random.choice(items)
        percent = generate_discount()
        now = datetime.now(timezone.utc).timestamp()
        set_config_str('discount_item', item)
        set_config_int('discount_percent', percent)
        set_config_str('discount_start', str(now))
        print(f"[Discount] New discount: {item} @ {percent}%")
        return item, percent
    
    try:
        start = float(discount_start_str)
        now = datetime.now(timezone.utc).timestamp()
        days_passed = (now - start) / (24 * 3600)
        if days_passed >= 3:
            items = get_shop_items_list()
            item = random.choice(items)
            percent = generate_discount()
            now_ts = datetime.now(timezone.utc).timestamp()
            set_config_str('discount_item', item)
            set_config_int('discount_percent', percent)
            set_config_str('discount_start', str(now_ts))
            print(f"[Discount] New discount generated: {item} @ {percent}%")
            return item, percent
        else:
            return discount_item, discount_percent
    except Exception as e:
        print(f"[Discount] Error checking discount: {e}")
        return discount_item, discount_percent

# --- Daily Limit Helpers ---

def get_daily_limit(item_type):
    return get_config_int(f'daily_limit_{item_type}') or 5

def check_daily_purchase_limit(user_id, item_type, quantity=1):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        cursor.execute(
            "SELECT purchased_today, last_purchase_date FROM user_daily_limits WHERE user_id=? AND item_type=?",
            (user_id, item_type)
        )
        res = cursor.fetchone()
        conn.close()
        
        if not res:
            return True, 0
        
        purchased, last_date = res
        if last_date != today:
            return True, 0
        
        limit = get_daily_limit(item_type)
        return (purchased + quantity) <= limit, purchased
    except:
        return True, 0

def record_daily_purchase(user_id, item_type, quantity=1):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        cursor.execute(
            "INSERT OR REPLACE INTO user_daily_limits (user_id, item_type, purchased_today, last_purchase_date) "
            "VALUES (?, ?, ?, ?)",
            (user_id, item_type, quantity, today)
        )
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"[Daily Limit] Record error: {e}")
        return False

# --- Confirm Purchase View ---

class ConfirmPurchaseView(discord.ui.View):
    def __init__(self, user_id, item, quantity, total_price, lang_txt):
        super().__init__(timeout=60)
        self.user_id = user_id
        self.item = item
        self.quantity = quantity
        self.total_price = total_price
        self.lang_txt = lang_txt
        self.confirmed = False

    @discord.ui.button(label="✅ تأكيد / Confirm", style=discord.ButtonStyle.success)
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا ليس لك!", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        self.confirmed = True
        self.stop()
        # Delete original confirmation message immediately
        try:
            await safe_delete_message(await interaction.original_response())
        except:
            pass
        await process_shop_purchase_execute(interaction, self.item, self.quantity, self.lang_txt)

    @discord.ui.button(label="❌ إلغاء / Cancel", style=discord.ButtonStyle.danger)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا ليس لك!", ephemeral=True)
            return
        await interaction.response.send_message("❌ تم إلغاء الشراء.", ephemeral=True)
        # Delete original confirmation message immediately
        try:
            await safe_delete_message(await interaction.original_response())
        except:
            pass
        self.stop()

async def process_shop_purchase_execute(interaction, item, quantity, lang_txt):
    discount_item, discount_percent = await async_get_current_discount()
    base_price = await async_get_price(item)
    if discount_item == item and discount_percent > 0:
        unit_price = int(base_price * (1 - discount_percent / 100))
    else:
        unit_price = base_price
    total_price = unit_price * quantity
    
    can_purchase, purchased = await async_check_daily_purchase_limit(interaction.user.id, item, quantity)
    if not can_purchase:
        await interaction.followup.send(f"❌ لقد تجاوزت الحد اليومي لـ {item}! (الحد: {await async_get_daily_limit(item)})", ephemeral=True)
        # Schedule deletion of result after 5 seconds
        async def delete_result():
            await asyncio.sleep(5)
            try:
                await safe_delete_message(await interaction.original_response())
            except:
                pass
        asyncio.create_task(delete_result())
        return
    
    async with db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        bal = res[0] if res else 1000
        
        if bal < total_price:
            await interaction.followup.send(lang_txt["no_money"].format(total_price), ephemeral=True)
            # Schedule deletion of result after 5 seconds
            async def delete_result():
                await asyncio.sleep(5)
                try:
                    await safe_delete_message(await interaction.original_response())
                except:
                    pass
            asyncio.create_task(delete_result())
            conn.close()
            return
        
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (total_price, interaction.user.id))
        msg = None
        
        if item == "smuggle_role":
            expire_dt = datetime.now(timezone.utc) + timedelta(minutes=45)
            expire = expire_dt.strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute(
                "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'smuggler', ?)",
                (interaction.user.id, interaction.guild.id, expire),
            )
            try:
                r = interaction.guild.get_role(ROLE_SMUGGLER_ID)
                if r:
                    await interaction.user.add_roles(r)
            except Exception:
                pass
            asyncio.create_task(schedule_smuggler_role_removal(interaction.user, interaction.guild.id, expire_dt))
            msg = "🕵️ تم شراء رتبة المهرب لمدة 45 دقيقة!"

        elif item == "kamikaze_role":
            cursor.execute("UPDATE users SET kamikaze_uses = kamikaze_uses + ? WHERE user_id=?", (quantity, interaction.user.id))
            try:
                r = interaction.guild.get_role(ROLE_KAMIKAZE_ID)
                if r:
                    await interaction.user.add_roles(r)
            except Exception:
                pass
            msg = "💣 تم شراء رتبة المفجّر!"

        elif item == "joker_role":
            expire = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime('%Y-%m-%d %H:%M:%S')
            cursor.execute(
                "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'joker', ?)",
                (interaction.user.id, interaction.guild.id, expire),
            )
            # Set attempts to 2 (was 3)
            cursor.execute("UPDATE users SET joker_trolls = 2 WHERE user_id=?", (interaction.user.id,))
            try:
                r = interaction.guild.get_role(ROLE_JOKER_ID)
                if r:
                    await interaction.user.add_roles(r)
            except Exception:
                pass
            msg = "🦹 تم شراء رتبة الجوكر لمدة 4 ساعات! (محاولتان)"

        elif item == "lucky_arrow":
            col_name = "lucky_arrow_count"
            cursor.execute(f"UPDATE users SET {col_name} = {col_name} + ? WHERE user_id=?", (quantity, interaction.user.id))
            msg = lang_txt["buy_success"].format(f"{quantity}x {EMOJI_TARGET} Lucky Arrow", total_price)

        elif item == "time_freeze":
            col_name = "time_freeze_count"
            cursor.execute(f"UPDATE users SET {col_name} = {col_name} + ? WHERE user_id=?", (quantity, interaction.user.id))
            msg = lang_txt["buy_success"].format(f"{quantity}x {EMOJI_CLOCK} Time Freeze", total_price)

        elif item == "advanced_shield":
            col_name = "advanced_shield_count"
            cursor.execute(f"UPDATE users SET {col_name} = {col_name} + ? WHERE user_id=?", (quantity, interaction.user.id))
            msg = lang_txt["buy_success"].format(f"{quantity}x 🛡️ Advanced Shield", total_price)

        elif item == "espresso_basic":
            col_name = "espresso_count"
            cursor.execute(f"UPDATE users SET {col_name} = {col_name} + ? WHERE user_id=?", (quantity, interaction.user.id))
            msg = lang_txt["buy_success"].format(f"{quantity}x ☕ Espresso Basic", total_price)

        elif item == "espresso_pro":
            col_name = "espresso_pro_count"
            cursor.execute(f"UPDATE users SET {col_name} = {col_name} + ? WHERE user_id=?", (quantity, interaction.user.id))
            msg = lang_txt["buy_success"].format(f"{quantity}x ☕ Espresso Pro", total_price)

        else:
            col_name = f"{item}_count"
            cursor.execute(f"UPDATE users SET {col_name} = {col_name} + ? WHERE user_id=?", (quantity, interaction.user.id))
            msg = lang_txt["buy_success"].format(f"{quantity}x {item}", total_price)
        
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        cursor.execute(
            "INSERT OR REPLACE INTO user_daily_limits (user_id, item_type, purchased_today, last_purchase_date) "
            "VALUES (?, ?, ?, ?)",
            (interaction.user.id, item, quantity, today)
        )
        
        conn.commit()
        conn.close()
    
    await async_log_action(interaction.user.id, "BUY_SHOP", f"اشترى {quantity}x {item} بمبلغ {total_price}")
    await record_purchase(interaction.user.id, total_price, item)
    await check_and_update_buyer_role(interaction.user)
    
    # Track shop purchase for daily tasks
    await update_daily_task_progress(interaction.user.id, "shop", 1)
    
    if msg:
        # Send result ephemeral and schedule deletion after 5 seconds
        result_msg = await interaction.followup.send(msg, ephemeral=True)
        async def delete_result():
            await asyncio.sleep(5)
            await safe_delete_message(result_msg)
        asyncio.create_task(delete_result())

# --- Shop Dropdown with Enhanced Info ---

class ShopQuantityModal(discord.ui.Modal):
    def __init__(self, item_key, unit_price, lang_txt, item_display=None):
        super().__init__(title="كمية الشراء / Purchase Quantity")
        self.item_key = item_key
        self.unit_price = unit_price
        self.lang_txt = lang_txt
        self.item_display = item_display or item_key
        self.qty_input = discord.ui.TextInput(label=f"Quantity (1-50) @ {unit_price} BLZ each", default="1", max_length=2, required=True)
        self.add_item(self.qty_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            quantity = int(self.qty_input.value.strip())
            if quantity < 1 or quantity > 50:
                raise ValueError
        except ValueError:
            await interaction.response.send_message("❌ الكمية غير صحيحة (1-50).", ephemeral=True)
            return
        
        can_purchase, purchased = await async_check_daily_purchase_limit(interaction.user.id, self.item_key, quantity)
        if not can_purchase:
            await interaction.response.send_message(
                f"❌ لقد تجاوزت الحد اليومي لـ {self.item_key}! (الحد: {await async_get_daily_limit(self.item_key)})",
                ephemeral=True
            )
            return
        
        total_price = self.unit_price * quantity
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        balance = res[0] if res else 1000
        conn.close()
        
        embed = discord.Embed(
            title="🛒 تأكيد الشراء / Confirm Purchase",
            description=f"**الأيتم / Item:** {self.item_display}\n**الكمية / Quantity:** {quantity}\n**السعر الإجمالي / Total:** {total_price} BLZ\n**رصيدك بعد الشراء:** {balance - total_price} BLZ",
            color=discord.Color.blue()
        )
        view = ConfirmPurchaseView(interaction.user.id, self.item_key, quantity, total_price, self.lang_txt)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

class ShopDropdown(discord.ui.Select):
    def __init__(self, lang_txt, price_cache=None):
        self.lang_txt = lang_txt
        self.price_cache = price_cache or {}
        options = []
        
        offer_item, offer_discount = get_daily_offer()
        discount_item, discount_percent = get_current_discount()
        
        shop_items = [
            ("flashbang", "💥 Flashbang", self.price_cache.get('flashbang', get_price('flashbang'))),
            ("shield", "🛡️ Shield", self.price_cache.get('shield', get_price('shield'))),
            ("espresso_basic", "☕ Espresso Basic", self.price_cache.get('espresso_basic', get_price('espresso_basic'))),
            ("espresso_pro", "☕ Espresso Pro", self.price_cache.get('espresso_pro', get_price('espresso_pro'))),
            ("ticket", "🎰 Lucky Ticket", self.price_cache.get('ticket', get_price('ticket'))),
            ("ghost", "👻 Ghost", self.price_cache.get('ghost', get_price('ghost'))),
            ("lucky_arrow", f"{EMOJI_TARGET} Lucky Arrow", self.price_cache.get('lucky_arrow', get_price('lucky_arrow'))),
            ("time_freeze", f"{EMOJI_CLOCK} Time Freeze", self.price_cache.get('time_freeze', get_price('time_freeze'))),
            ("advanced_shield", "🛡️ Advanced Shield", self.price_cache.get('advanced_shield', get_price('advanced_shield'))),
            ("smuggle_role", "🕵️ Smuggler Role [45m]", self.price_cache.get('smuggle_role', get_price('smuggle_role'))),
            ("kamikaze_role", "💣 Kamikaze Role [1 Use]", self.price_cache.get('kamikaze_role', get_price('kamikaze_role'))),
            ("joker_role", "🦹 Joker Role [2 Attempts]", self.price_cache.get('joker_role', get_price('joker_role'))),
        ]
        
        top_sold = get_top_sold_items()
        
        for item_key, display_name, price in shop_items:
            label = display_name
            emoji = None
            
            if "💥" in display_name:
                emoji = "💥"
            elif "🛡️" in display_name:
                emoji = "🛡️"
            elif "☕" in display_name:
                emoji = "☕"
            elif "🎰" in display_name:
                emoji = "🎰"
            elif "👻" in display_name:
                emoji = "👻"
            elif EMOJI_TARGET in display_name:
                emoji = EMOJI_TARGET
            elif EMOJI_CLOCK in display_name:
                emoji = EMOJI_CLOCK
            elif "🕵️" in display_name:
                emoji = "🕵️"
            elif "💣" in display_name:
                emoji = "💣"
            elif "🦹" in display_name:
                emoji = "🦹"
            
            final_price = price
            discount_label = ""
            if discount_item == item_key and discount_percent > 0:
                final_price = int(price * (1 - discount_percent / 100))
                discount_label = f"🔥 ({discount_percent}% OFF!)"
            if offer_item == item_key and offer_discount > 0:
                if discount_item != item_key or discount_percent == 0:
                    final_price = int(price * (1 - offer_discount / 100))
                    discount_label = f"🔥 ({offer_discount}% OFF!)"
            
            sold_label = f"{EMOJI_FIRE}" if item_key in top_sold else ""
            
            if discount_label:
                label = f"{sold_label} {display_name} {discount_label} - {final_price} BLZ"
            else:
                label = f"{sold_label} {display_name} - {final_price} BLZ"
            
            options.append(
                discord.SelectOption(
                    label=label[:100],
                    value=item_key,
                    emoji=emoji
                )
            )
        
        super().__init__(placeholder="اختر أيتم أو رتبة للشراء...", options=options[:25])

    async def callback(self, interaction: discord.Interaction):
        ban_reason = await async_is_shop_banned(interaction.user.id)
        if ban_reason:
            await interaction.response.send_message(self.lang_txt["shop_banned"].format(ban_reason), ephemeral=True)
            return
        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.response.send_message(f"❌ محظور اقتصادياً: {econ_ban}", ephemeral=True)
            return
        
        item = self.values[0]
        if item in ROLE_SHOP_ITEMS:
            price = await async_get_price(item)
            await interaction.response.defer(ephemeral=True)
            view = ConfirmPurchaseView(interaction.user.id, item, 1, price, self.lang_txt)
            embed = discord.Embed(
                title="🛒 تأكيد الشراء / Confirm Purchase",
                description=f"**الرتبة / Role:** {item}\n**السعر / Price:** {price} BLZ",
                color=discord.Color.blue()
            )
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        else:
            discount_item, discount_percent = await async_get_current_discount()
            base_price = await async_get_price(item)
            if discount_item == item and discount_percent > 0:
                unit_price = int(base_price * (1 - discount_percent / 100))
            else:
                unit_price = base_price
            await interaction.response.send_modal(ShopQuantityModal(item, unit_price, self.lang_txt))

def get_top_sold_items(limit=3):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        thirty_days_ago = (datetime.now(timezone.utc) - timedelta(days=30)).strftime('%Y-%m-%d')
        cursor.execute("""
            SELECT details, COUNT(*) as count
            FROM logs_history
            WHERE action_type='BUY_SHOP' AND timestamp >= ?
            GROUP BY details
            ORDER BY count DESC
            LIMIT ?
        """, (thirty_days_ago, limit))
        rows = cursor.fetchall()
        conn.close()
        top_items = []
        for details, count in rows:
            try:
                if "اشترى" in details:
                    parts = details.split("اشترى")
                    if len(parts) > 1:
                        item_part = parts[1].split("x")[0].strip()
                        if item_part:
                            top_items.append(item_part)
            except:
                pass
        return top_items[:limit]
    except:
        return []

# ==========================================
# Edit Panel Modal
# ==========================================

class EditPanelModal(discord.ui.Modal):
    def __init__(self, initial_ar, initial_en):
        super().__init__(title="Edit Hub Info & Items Description")
        self.ar = discord.ui.TextInput(label="Info Arabic", style=discord.TextStyle.long, required=False, default=initial_ar, max_length=4000)
        self.en = discord.ui.TextInput(label="Info English", style=discord.TextStyle.long, required=False, default=initial_en, max_length=4000)
        self.add_item(self.ar)
        self.add_item(self.en)

    async def on_submit(self, interaction: discord.Interaction):
        await async_set_config_str('info_text_ar', self.ar.value)
        await async_set_config_str('info_text_en', self.en.value)
        await interaction.response.send_message("✅ تم حفظ النص!", ephemeral=True)

class SingleLangInfoModal(discord.ui.Modal):
    def __init__(self, lang, initial):
        title = "Edit Info (AR)" if lang=='ar' else "Edit Info (EN)"
        super().__init__(title=title)
        self.lang = lang
        self.input = discord.ui.TextInput(label=f"Info ({'عربي' if lang=='ar' else 'English'})", style=discord.TextStyle.long, required=False, default=initial, max_length=4000)
        self.add_item(self.input)

    async def on_submit(self, interaction: discord.Interaction):
        if self.lang == 'ar':
            await async_set_config_str('info_text_ar', self.input.value)
        else:
            await async_set_config_str('info_text_en', self.input.value)
        await interaction.response.send_message("✅ تم حفظ التعديل!", ephemeral=True)

# ==========================================
# Control Panel View (Main Hub) - WITH NEW BUTTON FOR DAILY TASKS
# ==========================================

# ===== Balance Card Start =====

def create_balance_card(username, balance, discord_id, date_str):
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    TEMPLATE_PATH = os.path.join(BASE_DIR, "balance_template.png")
    FONT_REGULAR = os.path.join(BASE_DIR, "fonts", "Poppins-Regular.ttf")
    FONT_MEDIUM = os.path.join(BASE_DIR, "fonts", "Poppins-Medium.ttf")

    img = Image.open(TEMPLATE_PATH)
    draw = ImageDraw.Draw(img)

    try:
        font_username = ImageFont.truetype(FONT_REGULAR, 30)
    except Exception:
        font_username = ImageFont.load_default()
    try:
        font_balance = ImageFont.truetype(FONT_MEDIUM, 28)
    except Exception:
        font_balance = ImageFont.load_default()
    try:
        font_id = ImageFont.truetype(FONT_REGULAR, 49)
    except Exception:
        font_id = ImageFont.load_default()
    try:
        font_date = ImageFont.truetype(FONT_REGULAR, 27)
    except Exception:
        font_date = ImageFont.load_default()

    draw.text((684, 180), str(username), font=font_username, fill="#FFFFFF")
    draw.text((706, 284), str(balance), font=font_balance, fill="#FFFFFF")

    discord_id_str = str(discord_id)
    current_font_id = font_id
    bbox = draw.textbbox((0, 0), discord_id_str, font=current_font_id)
    text_width = bbox[2] - bbox[0]
    if text_width > 544:
        for size in range(48, 45, -1):
            try:
                current_font_id = ImageFont.truetype(FONT_REGULAR, size)
            except Exception:
                current_font_id = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), discord_id_str, font=current_font_id)
            text_width = bbox[2] - bbox[0]
            if text_width <= 544:
                break
    draw.text((57, 415), discord_id_str, font=current_font_id, fill="#FFFFFF")
    draw.text((78, 485), str(date_str), font=font_date, fill="#FFFFFF")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer

# ===== Balance Card End =====

class ControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def get_txt(self, interaction):
        lang = await async_get_lang(interaction.guild_id)
        return LOCALIZATION[lang]

    # ===== Row 0: [ القائمة ] [ المتجر ] [ الحقيبة ] [ المحفظة ] =====
    @discord.ui.button(emoji=EMOJI_ITEMS_MENU, style=discord.ButtonStyle.secondary, custom_id="cp_items_menu", row=0)
    async def items_menu_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Open sub-menu with 6 item buttons: Ghost, Flash, Espresso, Lucky Arrow, Time Freeze, Lucky Box"""
        clear_user_ephemeral(interaction.user.id)
        await interaction.response.defer(ephemeral=True)
        lang_txt = await self.get_txt(interaction)
        
        # Create a view with 6 item buttons (all secondary style)
        view = ItemsSubMenuView(interaction.user.id, interaction.guild_id, await async_get_lang(interaction.guild_id))
        
        embed = discord.Embed(
            title="🎯 استخدام الأيتمات / Use Items",
            description="اختر الأيتم الذي تريد استخدامه:",
            color=discord.Color.blue()
        )
        # Use local image if exists
        local_image = os.path.join(BASE_DIR, "use-items-image.png")
        if os.path.exists(local_image):
            file = discord.File(local_image, filename="use-items-image.png")
            embed.set_image(url="attachment://use-items-image.png")
            # Send with file
            msg = await interaction.followup.send(embed=embed, view=view, file=file, ephemeral=True)
        else:
            # Fallback to stored URL
            image_url = await async_get_config_str('use_items_image')
            if image_url and image_url.startswith(('http://', 'https://')):
                embed.set_image(url=image_url)
            msg = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        
        # Schedule deletion after 30 seconds
        async def delete_use_items():
            await asyncio.sleep(30)
            await safe_delete_message(msg)
        asyncio.create_task(delete_use_items())

    @discord.ui.button(emoji=EMOJI_SHOP, style=discord.ButtonStyle.secondary, custom_id="cp_shop", row=0)
    async def shop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        clear_user_ephemeral(interaction.user.id)
        await interaction.response.defer(ephemeral=True)
        # Pre-fetch all prices asynchronously to avoid blocking
        items = ['flashbang', 'shield', 'espresso_basic', 'espresso_pro', 'ticket', 'ghost', 'lucky_arrow', 'time_freeze', 'advanced_shield', 'smuggle_role', 'kamikaze_role', 'joker_role']
        price_cache = {}
        for item in items:
            price_cache[item] = await async_get_price(item)
        
        lang_txt = await self.get_txt(interaction)
        
        # Send shop message (no view initially)
        msg = await interaction.followup.send(f"🛒 **المتجر / Shop**\n{EMOJI_COIN} استخدم القائمة للشراء:", ephemeral=True)
        
        # Create dropdown
        dropdown = ShopDropdown(lang_txt, price_cache)
        view = discord.ui.View()
        view.add_item(dropdown)
        await msg.edit(view=view)
        
        # Schedule deletion after 120 seconds (2 minutes)
        asyncio.create_task(schedule_delete(msg, 120))

    @discord.ui.button(emoji=EMOJI_INV, style=discord.ButtonStyle.secondary, custom_id="cp_inv", row=0)
    async def inv_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        clear_user_ephemeral(interaction.user.id)
        await interaction.response.defer(ephemeral=True)
        lang = await async_get_lang(interaction.guild_id)
        embed = await async_build_advanced_inventory(interaction.user.id, interaction.guild_id, lang)
        view = InventoryActionView(interaction.user.id, interaction.guild_id, lang)
        msg = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        # Delete after 3 minutes
        async def delete_inv():
            await asyncio.sleep(180)
            await safe_delete_message(msg)
        asyncio.create_task(delete_inv())

    @discord.ui.button(emoji=EMOJI_BAL, style=discord.ButtonStyle.secondary, custom_id="cp_bal", row=0)
    async def bal_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        clear_user_ephemeral(interaction.user.id)
        await interaction.response.defer(ephemeral=True)
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        conn.close()
        bal = res[0] if res else 1000

        try:
            date_str = datetime.now(timezone.utc).strftime('%Y-%m-%d')
            buffer = create_balance_card(
                username=interaction.user.name,
                balance=bal,
                discord_id=interaction.user.id,
                date_str=date_str
            )
            file = discord.File(buffer, filename="balance_card.png")
            msg = await interaction.followup.send(file=file, ephemeral=True)
            # Delete after 30 seconds
            async def delete_bal():
                await asyncio.sleep(30)
                await safe_delete_message(msg)
            asyncio.create_task(delete_bal())
            return
        except Exception as e:
            print(f"[Balance Card] Failed: {e}")

        progress, user_bal, max_bal = await async_get_balance_progress(interaction.user.id)
        goal = await async_get_next_goal(interaction.user.id)
        history = await async_get_balance_log(interaction.user.id)

        embed = discord.Embed(
            title=f"💰 رصيدك / Your Balance",
            color=discord.Color.gold()
        )
        embed.add_field(name="📊 الرصيد", value=f"**{bal} BLZ** {EMOJI_COIN}", inline=False)
        embed.add_field(name="📈 التقدم", value=f"{progress}\nمن أعلى رصيد: {max_bal} BLZ", inline=False)
        embed.add_field(name="🎯 الهدف القادم", value=goal or "🚀 لا توجد أهداف!", inline=False)
        embed.add_field(name="📜 آخر الحركات", value=history, inline=False)
        embed.set_footer(text=f"🏆 المركز: #{await async_get_user_rank(interaction.user.id)}")

        msg = await interaction.followup.send(embed=embed, ephemeral=True)
        # Delete after 30 seconds
        async def delete_bal():
            await asyncio.sleep(30)
            await safe_delete_message(msg)
        asyncio.create_task(delete_bal())

    # ===== Row 1: [ اللوتري ] [ المقايضة ] [ تحويل العملات ] [ قائمة المتصدرين ] =====
    @discord.ui.button(emoji=EMOJI_LOTTERY, style=discord.ButtonStyle.secondary, custom_id="cp_use_ticket", row=1)
    async def use_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await use_ticket_logic(interaction)

    @discord.ui.button(emoji=EMOJI_TRADE, style=discord.ButtonStyle.secondary, custom_id="cp_trade", row=1)
    async def trade_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        lang_txt = await self.get_txt(interaction)
        await interaction.response.send_modal(TradeModal(lang_txt))

    @discord.ui.button(emoji=EMOJI_SEND, style=discord.ButtonStyle.secondary, custom_id="cp_transfer", row=1)
    async def transfer_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TransferCoinsModal())

    @discord.ui.button(emoji=EMOJI_LB, style=discord.ButtonStyle.secondary, custom_id="cp_lb", row=1)
    async def lb_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 10")
        top_users = cursor.fetchall()
        conn.close()
        embed = discord.Embed(title=f"🏆 TOP 10 WALLETS {EMOJI_COIN}", color=discord.Color.gold())
        for idx, (u_id, bal) in enumerate(top_users, 1):
            embed.add_field(name=f"#{idx}", value=f"<@{u_id}> - **{bal} BLZ**", inline=False)
        msg = await interaction.followup.send(embed=embed, ephemeral=True)
        # Delete after 30 seconds
        async def delete_leaderboard():
            await asyncio.sleep(30)
            await safe_delete_message(msg)
        asyncio.create_task(delete_leaderboard())

    # ===== Row 2: [ هدية عيد الميلاد ] [ المهام اليومية ] [ اللغة ] [ المعلومات ] =====
    @discord.ui.button(emoji=EMOJI_GIFT, style=discord.ButtonStyle.secondary, custom_id="cp_bday", row=2)
    async def bday_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(BirthdayGiftModal())

    @discord.ui.button(emoji=EMOJI_CALENDAR, style=discord.ButtonStyle.secondary, custom_id="cp_daily_tasks", row=2)
    async def daily_tasks_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Show daily task progress for the user."""
        await interaction.response.defer(ephemeral=True)
        lang = await async_get_lang(interaction.guild_id)
        txt = LOCALIZATION[lang]
        
        # Get or create daily task for user
        conn = get_db_connection()
        cursor = conn.cursor()
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        cursor.execute(
            "SELECT task_id, progress, required, reward_type, reward_value, assigned_date, completed, rewarded FROM daily_tasks WHERE user_id=?",
            (interaction.user.id,)
        )
        row = cursor.fetchone()
        conn.close()
        
        # Initialize variables with defaults to avoid UnboundLocalError
        task_id = None
        progress = 0
        required = 0
        reward_type = "blz"
        reward_value = 0
        assigned_date = today
        completed = 0
        rewarded = 0
        task_desc = ""
        
        # If no task or task is from a previous day, create a new one
        if not row or row[5] != today:
            # Create new task
            task_id = random.randint(1, 20)
            required, reward_type, reward_value = generate_task_requirements(task_id)
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR REPLACE INTO daily_tasks (user_id, task_id, progress, required, reward_type, reward_value, assigned_date, completed, rewarded) VALUES (?, ?, 0, ?, ?, ?, ?, 0, 0)",
                (interaction.user.id, task_id, required, reward_type, reward_value, today)
            )
            conn.commit()
            conn.close()
            progress = 0
            completed = 0
            rewarded = 0
            task_desc = get_task_description(task_id)
        else:
            task_id, progress, required, reward_type, reward_value, assigned_date, completed, rewarded = row
            task_desc = get_task_description(task_id)
            # If task is completed but not rewarded (should not happen normally)
            if completed and not rewarded:
                pass
        
        # Build embed with image
        embed = discord.Embed(
            title=txt["daily_tasks_title"],
            color=discord.Color.blue()
        )
        task_name = get_task_name(task_id)
        embed.add_field(name="📌 " + task_name, value=task_desc, inline=False)
        if completed:
            status = txt["daily_task_completed"]
        else:
            status = f"{progress}/{required}"
        embed.add_field(name="📊 " + txt["daily_task_progress"].format(progress, required), value=status, inline=False)
        if reward_type == "blz":
            embed.add_field(name="💰 " + txt["daily_task_reward"].format(reward_value, "BLZ"), value="", inline=False)
        else:
            embed.add_field(name="🎁 " + txt["daily_task_reward"].format(reward_value, reward_type), value="", inline=False)
        
        # Calculate time left
        now = datetime.now(timezone.utc)
        next_day = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        time_left = next_day - now
        hours, remainder = divmod(time_left.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        time_str = f"{hours}h {minutes}m {seconds}s"
        embed.add_field(name="⏳ " + txt["daily_task_time_left"].format(time_str), value="", inline=False)
        
        # Attach local image
        image_path = os.path.join(BASE_DIR, "Daily task.png")
        if os.path.exists(image_path):
            file = discord.File(image_path, filename="Daily task.png")
            embed.set_image(url="attachment://Daily task.png")
            msg = await interaction.followup.send(embed=embed, file=file, ephemeral=True)
        else:
            msg = await interaction.followup.send(embed=embed, ephemeral=True)
        
        # Schedule deletion after 30 seconds
        async def delete_daily_task_msg():
            await asyncio.sleep(30)
            await safe_delete_message(msg)
        asyncio.create_task(delete_daily_task_msg())

    @discord.ui.button(emoji=EMOJI_LANG, style=discord.ButtonStyle.secondary, custom_id="cp_toggle_lang", row=2)
    async def toggle_lang_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        current = await async_get_lang(interaction.guild_id)
        new = 'en' if current == 'ar' else 'ar'
        await async_set_config_int('lang_default', 1 if new == 'ar' else 0)
        await interaction.response.send_message(f"✅ تم تعيين اللغة إلى {'العربية' if new == 'ar' else 'English'}!", ephemeral=True)
        # We need to get the actual message to delete it after 5 seconds
        msg = await interaction.original_response()
        await asyncio.sleep(5)
        await safe_delete_message(msg)

    @discord.ui.button(emoji=EMOJI_INFO, style=discord.ButtonStyle.secondary, custom_id="cp_info_manual", row=2)
    async def info_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = InfoExplanationView()
        await interaction.response.send_message("🌐 اختر لغتك:", view=view, ephemeral=True)
        # Get the actual message object for deletion
        msg = await interaction.original_response()
        # Delete language selection message after 5 seconds if not used
        async def delete_lang_selection():
            await asyncio.sleep(5)
            await safe_delete_message(msg)
        asyncio.create_task(delete_lang_selection())

# ==========================================
# Daily Tasks Helper Functions
# ==========================================

def get_task_name(task_id):
    tasks = {
        1: "📝 أرسل 5 رسائل / Send 5 messages",
        2: "📝 أرسل 10 رسائل / Send 10 messages",
        3: "📝 أرسل 15 رسالة / Send 15 messages",
        4: "📝 أرسل 20 رسالة / Send 20 messages",
        5: "📝 أرسل 30 رسالة / Send 30 messages",
        6: "🖼️ أرسل 3 صور / Send 3 images",
        7: "🖼️ أرسل 5 صور / Send 5 images",
        8: "🖼️ أرسل 8 صور / Send 8 images",
        9: "🎬 أرسل 2 فيديوهات / Send 2 videos",
        10: "🎬 أرسل 4 فيديوهات / Send 4 videos",
        11: "❤️ أضف 10 تفاعلات / Add 10 reactions",
        12: "❤️ أضف 20 تفاعل / Add 20 reactions",
        13: "❤️ أضف 30 تفاعل / Add 30 reactions",
        14: "🎤 اقضِ 10 دقائق في الصوت / Spend 10 min in voice",
        15: "🎤 اقضِ 20 دقيقة في الصوت / Spend 20 min in voice",
        16: "🎤 اقضِ 30 دقيقة في الصوت / Spend 30 min in voice",
        17: "💥 استخدم أيتم / Use an item",
        18: "🛒 اشترِ من المتجر / Buy from shop",
        19: "🤝 نفذ مقايضة / Perform a trade",
        20: "📦 افتح صندوق الحظ / Open a Lucky Box"
    }
    return tasks.get(task_id, "مهمة / Task")

def get_task_description(task_id):
    descriptions = {
        1: "أرسل 5 رسائل في أي قناة.",
        2: "أرسل 10 رسائل في أي قناة.",
        3: "أرسل 15 رسالة في أي قناة.",
        4: "أرسل 20 رسالة في أي قناة.",
        5: "أرسل 30 رسالة في أي قناة.",
        6: "أرسل 3 صور أو ملفات.",
        7: "أرسل 5 صور أو ملفات.",
        8: "أرسل 8 صور أو ملفات.",
        9: "أرسل 2 فيديوهات.",
        10: "أرسل 4 فيديوهات.",
        11: "أضف 10 تفاعلات (Reactions) على رسائل الآخرين.",
        12: "أضف 20 تفاعل (Reactions) على رسائل الآخرين.",
        13: "أضف 30 تفاعل (Reactions) على رسائل الآخرين.",
        14: "اقضِ 10 دقائق في غرفة صوتية مع آخرين.",
        15: "اقضِ 20 دقيقة في غرفة صوتية مع آخرين.",
        16: "اقضِ 30 دقيقة في غرفة صوتية مع آخرين.",
        17: "استخدم أي أيتم من مخزونك (فلاش، درع، إسبريسو، تذكرة، شبح، سهم حظ، تجميد).",
        18: "قم بشراء أي أيتم من المتجر.",
        19: "نفذ عملية مقايضة ناجحة مع عضو آخر.",
        20: "افتح صندوق الحظ (Lucky Box) من لوحة التحكم."
    }
    return descriptions.get(task_id, "أكمل المهمة.")

def generate_task_requirements(task_id):
    # Returns (required, reward_type, reward_value)
    # 90% BLZ, 10% Ticket (1-3 tickets)
    if random.random() < 0.90:
        reward_type = "blz"
        if task_id in [1, 6, 9, 11, 14, 17, 18, 19, 20]:
            reward_value = random.randint(50, 150)
        elif task_id in [2, 7, 10, 12, 15]:
            reward_value = random.randint(150, 300)
        else:
            reward_value = random.randint(200, 500)
    else:
        # Ticket reward: 1, 2, or 3 tickets
        qty = random.choice([1, 2, 3])
        if qty == 1:
            reward_type = "ticket"
        elif qty == 2:
            reward_type = "ticket_x2"
        else:
            reward_type = "ticket_x3"
        reward_value = qty
    
    required_map = {
        1: 5, 2: 10, 3: 15, 4: 20, 5: 30,
        6: 3, 7: 5, 8: 8,
        9: 2, 10: 4,
        11: 10, 12: 20, 13: 30,
        14: 10, 15: 20, 16: 30,
        17: 1, 18: 1, 19: 1, 20: 1
    }
    required = required_map.get(task_id, 10)
    return required, reward_type, reward_value

async def update_daily_task_progress(user_id, task_type, increment=1):
    """Update progress for a user's daily task if it matches the task type."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        cursor.execute(
            "SELECT task_id, progress, required, completed, rewarded FROM daily_tasks WHERE user_id=? AND assigned_date=?",
            (user_id, today)
        )
        row = cursor.fetchone()
        if not row or row[3] == 1 or row[4] == 1:
            conn.close()
            return False
        
        task_id, progress, required, completed, rewarded = row
        # Check if this task matches the type
        task_type_map = {
            "message": [1,2,3,4,5],
            "media": [6,7,8],
            "video": [9,10],
            "reaction": [11,12,13],
            "voice": [14,15,16],
            "item": [17],
            "shop": [18],
            "trade": [19],
            "luckybox": [20]
        }
        if task_id not in task_type_map.get(task_type, []):
            conn.close()
            return False
        
        new_progress = min(progress + increment, required)
        cursor.execute(
            "UPDATE daily_tasks SET progress = ? WHERE user_id=? AND assigned_date=?",
            (new_progress, user_id, today)
        )
        conn.commit()
        
        # Check if completed
        if new_progress >= required:
            cursor.execute(
                "UPDATE daily_tasks SET completed = 1 WHERE user_id=? AND assigned_date=?",
                (user_id, today)
            )
            conn.commit()
            conn.close()
            await complete_daily_task(user_id)
            return True
        
        conn.close()
        return False
    except Exception as e:
        print(f"[Daily Tasks] Update error: {e}")
        return False

async def complete_daily_task(user_id):
    """Give reward for completed task and send DM."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        cursor.execute(
            "SELECT task_id, reward_type, reward_value, rewarded FROM daily_tasks WHERE user_id=? AND assigned_date=? AND completed=1",
            (user_id, today)
        )
        row = cursor.fetchone()
        if not row or row[3] == 1:
            conn.close()
            return
        
        task_id, reward_type, reward_value, rewarded = row
        if rewarded:
            conn.close()
            return
        
        # Give reward
        if reward_type == "blz":
            # Add BLZ
            async with db_lock:
                conn2 = get_db_connection()
                cursor2 = conn2.cursor()
                cursor2.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (reward_value, user_id))
                # Log balance change
                now_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
                cursor2.execute(
                    "INSERT INTO user_balance_history (user_id, change_amount, reason, timestamp) VALUES (?, ?, ?, ?)",
                    (user_id, reward_value, "Daily Task Reward", now_utc)
                )
                conn2.commit()
                conn2.close()
            await async_log_action(user_id, "DAILY_TASK_COMPLETE", f"Completed daily task {task_id} for {reward_value} BLZ")
        else:
            # Item reward
            item_map = {
                "ticket": "ticket_count",
                "ticket_x2": "ticket_count",
                "ticket_x3": "ticket_count"
            }
            col = item_map.get(reward_type, "ticket_count")
            qty = 1 if reward_type == "ticket" else (2 if reward_type == "ticket_x2" else 3)
            async with db_lock:
                conn2 = get_db_connection()
                cursor2 = conn2.cursor()
                cursor2.execute(f"UPDATE users SET {col} = {col} + ? WHERE user_id=?", (qty, user_id))
                conn2.commit()
                conn2.close()
            await async_log_action(user_id, "DAILY_TASK_COMPLETE", f"Completed daily task {task_id} for {qty}x {reward_type}")
        
        # Mark as rewarded
        cursor.execute(
            "UPDATE daily_tasks SET rewarded = 1 WHERE user_id=? AND assigned_date=?",
            (user_id, today)
        )
        conn.commit()
        conn.close()
        
        # Send DM
        try:
            user = await BOT.fetch_user(user_id)
            if user:
                task_name = get_task_name(task_id)
                lang = await async_get_lang(None)
                txt = LOCALIZATION[lang]
                if reward_type == "blz":
                    reward_display = f"{reward_value} BLZ"
                else:
                    qty = 1 if reward_type == "ticket" else (2 if reward_type == "ticket_x2" else 3)
                    reward_display = f"{qty}x {reward_type}"
                embed = discord.Embed(
                    title="🎉 " + txt["daily_task_completion_dm"].split("\n")[0],
                    description=txt["daily_task_completion_dm"].format(task_name, reward_display, "", task_name, reward_display, ""),
                    color=discord.Color.green()
                )
                await user.send(embed=embed)
        except Exception as e:
            print(f"[Daily Tasks] DM error: {e}")
    except Exception as e:
        print(f"[Daily Tasks] Completion error: {e}")

# ==========================================
# Items Sub-Menu View (6 buttons) - All secondary style
# ==========================================

class ItemsSubMenuView(discord.ui.View):
    def __init__(self, user_id, guild_id, lang):
        super().__init__(timeout=120)
        self.user_id = user_id
        self.guild_id = guild_id
        self.lang = lang
    
    def get_txt(self):
        return LOCALIZATION.get(self.lang, LOCALIZATION["en"])
    
    @discord.ui.button(emoji=EMOJI_GHOST, style=discord.ButtonStyle.secondary, label="Ghost", row=0)
    async def ghost_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        # Check if user has ghost
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT ghost_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        await interaction.response.send_modal(GhostModal())
    
    @discord.ui.button(emoji=EMOJI_FLASH, style=discord.ButtonStyle.secondary, label="Flash", row=0)
    async def flash_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        # Check if user has flash
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT flashbang_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        await interaction.response.send_modal(FlashbangModal(self.get_txt()))
    
    @discord.ui.button(emoji=EMOJI_ESPRESSO, style=discord.ButtonStyle.secondary, label="Espresso", row=0)
    async def espresso_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT espresso_count, espresso_pro_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res:
            await interaction.followup.send(self.get_txt()["no_item"], ephemeral=True)
            return
        espresso_count, espresso_pro_count = res
        if espresso_count == 0 and espresso_pro_count == 0:
            await interaction.followup.send(self.get_txt()["no_item"], ephemeral=True)
            return
        
        if espresso_count > 0 and espresso_pro_count == 0:
            await self._use_espresso(interaction, "espresso")
        elif espresso_pro_count > 0 and espresso_count == 0:
            await self._use_espresso(interaction, "espresso_pro")
        else:
            view = EspressoChoiceView(self.user_id, self.guild_id, self.lang)
            embed = discord.Embed(
                title="☕ اختيار الإسبريسو / Espresso Choice",
                description=self.get_txt()["espresso_choice_prompt"],
                color=COLOR_BROWN
            )
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
    
    async def _use_espresso(self, interaction: discord.Interaction, espresso_type: str):
        await interaction.response.defer(ephemeral=True)
        lang_txt = self.get_txt()
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            if espresso_type == "espresso":
                cursor.execute("SELECT espresso_count FROM users WHERE user_id=?", (self.user_id,))
                res = cursor.fetchone()
                if not res or res[0] <= 0:
                    await interaction.followup.send(lang_txt["no_item"], ephemeral=True)
                    conn.close()
                    return
                cursor.execute("UPDATE users SET espresso_count = espresso_count - 1 WHERE user_id=?", (self.user_id,))
                expire = (datetime.now(timezone.utc) + timedelta(minutes=15)).strftime('%Y-%m-%d %H:%M:%S')
                effect_type = "espresso"
            else:
                cursor.execute("SELECT espresso_pro_count FROM users WHERE user_id=?", (self.user_id,))
                res = cursor.fetchone()
                if not res or res[0] <= 0:
                    await interaction.followup.send(lang_txt["no_item"], ephemeral=True)
                    conn.close()
                    return
                cursor.execute("UPDATE users SET espresso_pro_count = espresso_pro_count - 1 WHERE user_id=?", (self.user_id,))
                expire = (datetime.now(timezone.utc) + timedelta(minutes=20)).strftime('%Y-%m-%d %H:%M:%S')
                effect_type = "espresso_pro"
            
            cursor.execute(
                "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, ?, ?)",
                (self.user_id, self.guild_id, effect_type, expire)
            )
            conn.commit()
            conn.close()
            await async_log_action(self.user_id, "USE_ESPRESSO", f"Used {espresso_type} from sub-menu")
        
        try:
            guild = interaction.guild or BOT.get_guild(self.guild_id)
            if guild:
                role = discord.utils.get(guild.roles, name="Active Barista")
                if not role:
                    role = await guild.create_role(name="Active Barista", color=COLOR_BROWN)
                member = guild.get_member(self.user_id)
                if member:
                    await member.add_roles(role)
        except:
            pass
        
        if espresso_type == "espresso":
            await interaction.followup.send(lang_txt["espresso_active"], ephemeral=True)
        else:
            await interaction.followup.send(lang_txt["espresso_pro_active"], ephemeral=True)
    
    @discord.ui.button(emoji=EMOJI_LUCKY_ARROW, style=discord.ButtonStyle.secondary, label="Lucky Arrow", row=1)
    async def lucky_arrow_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        # Check if user has lucky arrow
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT lucky_arrow_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        # Open a modal to ask for target
        await interaction.response.send_modal(LuckyArrowTargetModal(self.user_id, self.guild_id, self.lang))
        # Track item usage for daily tasks
        await update_daily_task_progress(self.user_id, "item", 1)
    
    @discord.ui.button(emoji=EMOJI_TIME_FREEZE, style=discord.ButtonStyle.secondary, label="Time Freeze", row=1)
    async def time_freeze_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        # Check if user has time freeze
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT time_freeze_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        # Open a modal to ask for target
        await interaction.response.send_modal(TimeFreezeTargetModal(self.user_id, self.guild_id, self.lang))
        # Track item usage for daily tasks
        await update_daily_task_progress(self.user_id, "item", 1)

    @discord.ui.button(emoji=EMOJI_CASE, style=discord.ButtonStyle.secondary, label="Lucky Box", row=1)
    async def lucky_box_sub_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        # Check cooldown
        if not check_cooldown(interaction.user.id, 'case', 2):
            await interaction.followup.send(self.get_txt()['rate_limited_generic'].format(2), ephemeral=True)
            return
        
        ban_reason = await async_is_shop_banned(interaction.user.id)
        if ban_reason:
            await interaction.followup.send(self.get_txt()["shop_banned"].format(ban_reason), ephemeral=True)
            return
        econ_ban = await async_is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.followup.send(f"❌ محظور اقتصادياً: {econ_ban}", ephemeral=True)
            return
        
        lang_txt = self.get_txt()
        price = await async_get_price("case")
        
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
            res = cursor.fetchone()
            bal = res[0] if res else 1000
            
            if bal < price:
                await interaction.followup.send(lang_txt["no_money"].format(price), ephemeral=True)
                conn.close()
                return
            
            cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (price, interaction.user.id))
            conn.commit()
            conn.close()
        
        # Track lucky box opening for daily tasks
        await update_daily_task_progress(interaction.user.id, "luckybox", 1)
        
        # Send "Opening" message
        opening_msg = await interaction.followup.send("🎲 جاري فتح الصندوق...", ephemeral=True)
        await asyncio.sleep(1.5)
        # Delete opening message
        await safe_delete_message(opening_msg)
        
        rand = random.randint(1, 100)
        c1 = await async_get_config_int("lucky_common")
        c2 = c1 + await async_get_config_int("lucky_rare")
        c3 = c2 + await async_get_config_int("lucky_uncle")
        msg = None
        
        if rand <= c1:
            cash_back = random.randint(600, 2000)
            async with db_lock:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (cash_back, interaction.user.id))
                conn.commit()
                conn.close()
            msg = lang_txt["case_win_common"].format(cash_back)
            await async_log_action(interaction.user.id, "LUCKY_BOX_WIN_COMMON", f"ربح {cash_back} BLZ")
        elif rand <= c2:
            won_item = random.choice(["flashbang_count", "shield_count", "espresso_count", "ticket_count", "ghost_count"])
            async with db_lock:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute(f"UPDATE users SET {won_item} = {won_item} + 1 WHERE user_id=?", (interaction.user.id,))
                conn.commit()
                conn.close()
            msg = lang_txt["case_win_item"].format(won_item.replace("_count", ""))
            await async_log_action(interaction.user.id, "LUCKY_BOX_WIN_RARE", f"ربح {won_item.replace('_count', '')}")
        elif rand <= c3:
            mood = random.choice(["angry", "normal", "happy"])
            choice_pair = random.choice(UNCLE_SHAMSHON_QUESTIONS)
            question_ar = choice_pair["ar"]
            question_en = choice_pair["en"]
            if mood == "angry":
                image_file = "Samson/Mad.png"
                title = "😡 العم شمشون غاضب!"
                description = f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n⚠️ العم شمشون في حالة عصبية!"
                color = discord.Color.red()
            elif mood == "normal":
                image_file = "Samson/Normal.png"
                title = "😐 العم شمشون في مزاج عادي"
                description = f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n🤔 العم شمشون بمزاج معكر."
                color = discord.Color.orange()
            else:
                image_file = "Samson/Happy.png"
                title = "😊 العم شمشون سعيد!"
                description = f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n🎉 العم شمشون في حالة سعيدة!"
                color = discord.Color.green()
            embed = discord.Embed(title=title, description=description, color=color)
            try:
                file = discord.File(image_file, filename=os.path.basename(image_file))
                embed.set_image(url=f"attachment://{os.path.basename(image_file)}")
                view = UncleShamshonAnswerView(interaction.user.id, mood, question_ar, question_en, None)
                # We'll store the message reference differently; we'll use the sent message
                msg_obj = await interaction.followup.send(embed=embed, view=view, file=file, ephemeral=True)
                # Update view with the message reference
                view.initial_msg = msg_obj
            except Exception as e:
                print(f"[ERROR] Samson image load failed: {e}")
                view = UncleShamshonAnswerView(interaction.user.id, mood, question_ar, question_en, None)
                msg_obj = await interaction.followup.send(embed=embed, view=view, ephemeral=True)
                view.initial_msg = msg_obj
            msg = None
            await async_log_action(interaction.user.id, "LUCKY_BOX_UNCLE_SHAMSHON", f"ظهر العم شمشون (الحالة: {mood})")
        else:
            async with db_lock:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("SELECT id, game_name, key_code FROM steam_keys WHERE used=0 LIMIT 1")
                key_res = cursor.fetchone()
                if key_res:
                    key_id, g_name, code = key_res
                    cursor.execute("UPDATE steam_keys SET used=1 WHERE id=?", (key_id,))
                    conn.commit()
                else:
                    cursor.execute("UPDATE users SET balance = balance + 5000 WHERE user_id=?", (interaction.user.id,))
                    conn.commit()
                conn.close()
            if key_res:
                key_id, g_name, code = key_res
                msg = lang_txt["case_win_steam"].format(g_name)
                embed_key = discord.Embed(title="🔑 جائزة ستيم", description=f"اللعبة: **{g_name}**\nالمفتاح: `{code}`", color=discord.Color.gold())
                await send_temporary_dm(interaction.user, embed=embed_key, duration=60)
                await alert_steam_key_jackpot(interaction.user, g_name)
                await async_log_action(interaction.user.id, "LUCKY_BOX_WIN_STEAM", f"ربح لعبة ستيم: {g_name}")
            else:
                msg = lang_txt["no_keys"]
                await async_log_action(interaction.user.id, "LUCKY_BOX_WIN_CASHBACK", "ربح 5000 BLZ بدلاً من لعبة ستيم")
        
        if msg:
            result_msg = await interaction.followup.send(msg, ephemeral=True)
            # Delete result after 5 seconds
            async def delete_result():
                await asyncio.sleep(5)
                await safe_delete_message(result_msg)
            asyncio.create_task(delete_result())

# ==========================================
# Target Modals for Lucky Arrow and Time Freeze
# ==========================================

class LuckyArrowTargetModal(discord.ui.Modal):
    def __init__(self, user_id, guild_id, lang):
        super().__init__(title="🎯 استهداف بسهم الحظ")
        self.user_id = user_id
        self.guild_id = guild_id
        self.lang = lang
        self.target_input = discord.ui.TextInput(label="اسم المستخدم المستهدف", required=True, placeholder="اكتب اسم المستخدم")
        self.add_item(self.target_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        target_name = self.target_input.value.strip()
        target_member = discord.utils.find(
            lambda m: m.name.lower() == target_name.lower() or m.display_name.lower() == target_name.lower(),
            interaction.guild.members
        )
        if not target_member:
            await interaction.followup.send("❌ لم يتم العثور على المستخدم!", ephemeral=True)
            return
        # Use the existing use_lucky_arrow function (which now handles is_done)
        await use_lucky_arrow(interaction, target_member)

class TimeFreezeTargetModal(discord.ui.Modal):
    def __init__(self, user_id, guild_id, lang):
        super().__init__(title="⏳ تجميد الوقت")
        self.user_id = user_id
        self.guild_id = guild_id
        self.lang = lang
        self.target_input = discord.ui.TextInput(label="اسم المستخدم المستهدف", required=True, placeholder="اكتب اسم المستخدم")
        self.add_item(self.target_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        target_name = self.target_input.value.strip()
        target_member = discord.utils.find(
            lambda m: m.name.lower() == target_name.lower() or m.display_name.lower() == target_name.lower(),
            interaction.guild.members
        )
        if not target_member:
            await interaction.followup.send("❌ لم يتم العثور على المستخدم!", ephemeral=True)
            return
        # Use the existing apply_time_freeze function (which now handles is_done)
        await apply_time_freeze(interaction, target_member)

# ==========================================
# (تابع من الجزء 3)
# ==========================================

def get_user_rank(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM users WHERE balance > (SELECT balance FROM users WHERE user_id=?)",
            (user_id,)
        )
        res = cursor.fetchone()
        conn.close()
        return res[0] + 1 if res else 0
    except:
        return 0

# ==========================================
# 5. محرك الكسب ونظام التكافؤ الصوتي
# ==========================================

COOLDOWNS = {}

def check_cooldown(user_id, action, seconds):
    now = datetime.now(timezone.utc)
    key = f"{user_id}_{action}"
    if key in COOLDOWNS and (now - COOLDOWNS[key]).total_seconds() < seconds:
        return False
    COOLDOWNS[key] = now
    return True

def has_espresso_multiplier(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT expire_time FROM active_effects WHERE user_id=? AND effect_type IN ('espresso', 'espresso_pro')", (user_id,))
        res = cursor.fetchone()
        conn.close()
        if res:
            try:
                expire = datetime.strptime(res[0], '%Y-%m-%d %H:%M:%S')
                if datetime.now(timezone.utc).replace(tzinfo=None) < expire:
                    return True
            except: pass
        return False
    except:
        return False

def get_espresso_multiplier(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT effect_type FROM active_effects WHERE user_id=? AND effect_type IN ('espresso', 'espresso_pro') AND expire_time > ?",
                       (user_id, datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')))
        res = cursor.fetchone()
        conn.close()
        if res:
            if res[0] == 'espresso_pro':
                return 3
            return 2
        return 1
    except:
        return 1

def is_channel_blacklisted(channel_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT channel_id FROM blacklisted_channels WHERE channel_id=?", (channel_id,))
        res = cursor.fetchone()
        conn.close()
        return True if res else False
    except:
        return False

def is_flashbanged(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT expire_time FROM active_effects WHERE user_id=? AND effect_type='flashbang'", (user_id,))
        res = cursor.fetchone()
        conn.close()
        if res:
            try:
                expire = datetime.strptime(res[0], '%Y-%m-%d %H:%M:%S')
                if datetime.now(timezone.utc).replace(tzinfo=None) < expire:
                    return True
            except: pass
        return False
    except:
        return False

@BOT.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    if is_channel_blacklisted(message.channel.id):
        await BOT.process_commands(message)
        return
    if await async_is_economy_banned(message.author.id):
        await BOT.process_commands(message)
        return
    
    if is_time_frozen(message.author.id):
        await safe_delete_message(message)
        try:
            await message.author.send("⏳ أنت مجمد حالياً! لا يمكنك كسب عملات.", delete_after=10)
        except:
            pass
        return
    
    if is_flashbanged(message.author.id):
        if is_protected_hub_message(message.channel.id, message.id):
            return
        try:
            await safe_delete_message(message)
            print(f"[FLASHBANG] Deleted message from flashbanged user {message.author.id}")
        except:
            pass
        return
    
    multiplier = get_espresso_multiplier(message.author.id)
    
    # Handle message rewards
    if message.attachments:
        # Check for image or video
        is_image = False
        is_video = False
        for att in message.attachments:
            if att.content_type:
                if att.content_type.startswith('image/'):
                    is_image = True
                elif att.content_type.startswith('video/'):
                    is_video = True
        if is_image:
            image_reward = await async_get_config_int('image_reward') or 50
            reward = image_reward * multiplier
            await async_update_balance(message.author.id, reward, "image attachment")
        elif is_video:
            video_reward = await async_get_config_int('video_reward') or 80
            reward = video_reward * multiplier
            await async_update_balance(message.author.id, reward, "video attachment")
        else:
            media_reward = await async_get_config_int('media_reward') or 50
            reward = media_reward * multiplier
            await async_update_balance(message.author.id, reward, "media attachment")
        # Track for daily tasks
        if is_image:
            await update_daily_task_progress(message.author.id, "media", 1)
        elif is_video:
            await update_daily_task_progress(message.author.id, "video", 1)
    elif check_cooldown(message.author.id, "chat", 5):
        message_reward = await async_get_config_int('message_reward') or 30
        reward = message_reward * multiplier
        await async_update_balance(message.author.id, reward, "message reward")
        # Daily task tracking for messages
        await update_daily_task_progress(message.author.id, "message", 1)
    
    await BOT.process_commands(message)

@BOT.event
async def on_reaction_add(reaction, user):
    if user.bot or not reaction.message.guild:
        return
    if is_channel_blacklisted(reaction.message.channel.id):
        return
    if await async_is_economy_banned(user.id):
        return
    if is_time_frozen(user.id):
        return
    if check_cooldown(user.id, "reaction", 3):
        interaction_reward = await async_get_config_int('interaction_reward') or 10
        multiplier = get_espresso_multiplier(user.id)
        reward = interaction_reward * multiplier
        await async_update_balance(user.id, reward, "reaction reward")
    # Daily task tracking for reactions
    await update_daily_task_progress(user.id, "reaction", 1)

@BOT.event
async def on_member_join(member):
    await async_update_balance(member.id, 1000, "welcome bonus")

@BOT.event
async def on_voice_state_update(member, before, after):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if after.channel and not before.channel:
        now = datetime.now(timezone.utc).timestamp()
        cursor.execute("INSERT OR REPLACE INTO voice_tracking (user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp) VALUES (?, ?, ?, ?, ?)",
                       (member.id, member.guild.id, after.channel.id, now, now))
        conn.commit()
    elif before.channel and (not after.channel or after.channel != before.channel):
        cursor.execute("DELETE FROM voice_tracking WHERE user_id=?", (member.id,))
        conn.commit()
    conn.close()

@BOT.event
async def on_member_update(before, after):
    if before.bot:
        return
    if before.timed_out_until is None and after.timed_out_until is not None:
        await async_update_balance(after.id, -100, "timeout penalty")
        return

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT trolled_name, expire_time FROM joker_targets WHERE user_id=?", (after.id,))
    res = cursor.fetchone()
    conn.close()
    
    if res:
        t_name, exp_str = res
        try:
            expire = datetime.strptime(exp_str, '%Y-%m-%d %H:%M:%S')
            if datetime.now(timezone.utc).replace(tzinfo=None) < expire:
                if after.display_name != t_name:
                    try:
                        await after.edit(nick=t_name, reason="Joker Target Lock Active")
                    except:
                        pass
        except:
            pass

# ==========================================
# 6. المهمات الدورية الخلفية
# ==========================================

@tasks.loop(seconds=10)
async def check_expired_effects():
    await BOT.wait_until_ready()
    await asyncio.sleep(0)  # Yield control
    now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    
    # Run DB query in thread
    def _fetch_expired():
        conn = get_db_connection()
        cursor = conn.cursor()
        # Handle 'PERMANENT' correctly - exclude it from expiration check
        cursor.execute("SELECT user_id, guild_id, effect_type, extra_data FROM active_effects WHERE expire_time <= ? AND expire_time != 'PERMANENT'", (now_str,))
        return cursor.fetchall()
    
    expired = await asyncio.to_thread(_fetch_expired)
    
    for user_id, guild_id, effect_type, extra_data in expired:
        guild = BOT.get_guild(guild_id)
        if guild:
            try:
                member = await guild.fetch_member(user_id)
                if effect_type == "flashbang":
                    try:
                        await member.edit(mute=False)
                        print(f"[FLASHBANG] Unmuted user {user_id}")
                    except Exception as e:
                        if member.voice and member.voice.channel:
                            try:
                                original_channel = member.voice.channel
                                await member.move_to(None, reason="Flashbang unmute fallback")
                                await asyncio.sleep(0.5)
                                await member.move_to(original_channel, reason="Flashbang unmute fallback")
                            except:
                                pass
                    # Delete public flash message if stored
                    if extra_data:
                        try:
                            data = json.loads(extra_data)
                            msg_id = data.get("message_id")
                            channel_id = data.get("channel_id")
                            if msg_id and channel_id:
                                channel = BOT.get_channel(channel_id)
                                if channel:
                                    try:
                                        msg = await channel.fetch_message(msg_id)
                                        await safe_delete_message(msg)
                                    except:
                                        pass
                        except:
                            pass
                elif effect_type == "espresso" or effect_type == "espresso_pro":
                    role = discord.utils.get(guild.roles, name="Active Barista")
                    if role:
                        await member.remove_roles(role)
                elif effect_type in ("smuggler", "smugpler"):
                    r = guild.get_role(ROLE_SMUGGLER_ID)
                    if r:
                        await member.remove_roles(r)
                elif effect_type == "joker":
                    r = guild.get_role(ROLE_JOKER_ID)
                    if r:
                        await member.remove_roles(r)
                elif effect_type == "frozen":
                    _time_freeze_cache[user_id] = False
                    _time_freeze_cache_time[user_id] = time.time()
                    try:
                        await member.send("⏳ انتهت صلاحية تجميد الوقت! يمكنك كسب العملات مجدداً.")
                    except:
                        pass
            except Exception as e:
                print(f"[ERROR] Expired effect for {user_id}: {e}")
        
        # Delete from DB
        def _delete_effect():
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM active_effects WHERE user_id=? AND effect_type=?", (user_id, effect_type))
            conn.commit()
            conn.close()
        await asyncio.to_thread(_delete_effect)
    
    # Expired trolls
    def _fetch_expired_trolls():
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, guild_id FROM joker_targets WHERE expire_time <= ?", (now_str,))
        return cursor.fetchall()
    
    expired_trolls = await asyncio.to_thread(_fetch_expired_trolls)
    for u_id, g_id in expired_trolls:
        g = BOT.get_guild(g_id)
        if g:
            try:
                m = await g.fetch_member(u_id)
                await m.edit(nick=None, reason="Joker Troll Expired")
            except:
                pass
        def _delete_troll():
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM joker_targets WHERE user_id=?", (u_id,))
            conn.commit()
            conn.close()
        await asyncio.to_thread(_delete_troll)

# ==========================================
# 7. محرك كسب العملات الصوتي
# ==========================================

@tasks.loop(minutes=1)
async def voice_rewards_engine():
    await BOT.wait_until_ready()
    
    def _fetch_tracked():
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp FROM voice_tracking")
        return cursor.fetchall()
    
    tracked_users = await asyncio.to_thread(_fetch_tracked)
    now = datetime.now(timezone.utc).timestamp()
    updates = []
    
    for user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp in tracked_users:
        guild = BOT.get_guild(guild_id)
        if not guild:
            continue
        member = guild.get_member(user_id)
        if not member or member.bot:
            updates.append(('delete', user_id))
            continue
        if not member.voice or not member.voice.channel:
            updates.append(('delete', user_id))
            continue
        
        if is_time_frozen(user_id):
            continue
        
        voice_channel = member.voice.channel
        active_members = [m for m in voice_channel.members if not m.bot and not m.voice.self_mute and not m.voice.self_deaf]
        if len(active_members) < 2:
            continue
        
        time_since_last_reward = now - last_reward_timestamp
        voice_reward = await async_get_config_int('voice_reward') or 3
        
        if time_since_last_reward >= 60:
            base_reward = voice_reward * get_espresso_multiplier(user_id)
            updates.append(('reward', user_id, base_reward, now))
            # Daily task tracking for voice
            await update_daily_task_progress(user_id, "voice", 1)
    
    # Apply updates
    def _apply_updates():
        conn = get_db_connection()
        cursor = conn.cursor()
        for update in updates:
            if update[0] == 'delete':
                cursor.execute("DELETE FROM voice_tracking WHERE user_id=?", (update[1],))
            elif update[0] == 'reward':
                user_id, amount, ts = update[1], update[2], update[3]
                cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
                cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
                cursor.execute("UPDATE voice_tracking SET last_reward_timestamp = ? WHERE user_id = ?", (ts, user_id))
        conn.commit()
        conn.close()
    
    if updates:
        await asyncio.to_thread(_apply_updates)

# ==========================================
# 8. الأوامر البرمجية الحصرية للرتب الجديدة
# ==========================================

@BOT.command(name="smuggle-buy")
async def smuggle_buy(ctx, *, item_name: str):
    # Restrict to Smuggler channel
    if ctx.channel.id != SMUGGLER_CHANNEL_ID:
        await ctx.send("❌ هذا الأمر متاح فقط في روم The Smuggler!", delete_after=10)
        return
    
    role = ctx.guild.get_role(ROLE_SMUGGLER_ID)
    if not role or role not in ctx.author.roles:
        await ctx.send("❌ هذا الأمر حصري لرتبة المهرب!", delete_after=10)
        return
    
    item = item_name.lower().strip()
    # Updated item list includes new items
    if item not in ["flashbang", "shield", "espresso", "ticket", "ghost", "espresso pro", "lucky arrow", "time freeze", "advanced shield"]:
        await ctx.send("❌ الأيتم غير صحيح! (flashbang / shield / espresso / ticket / ghost / espresso pro / lucky arrow / time freeze / advanced shield)")
        return
    
    # Map item names to price keys and column names
    item_map = {
        "flashbang": ("flashbang", "flashbang_count"),
        "shield": ("shield", "shield_count"),
        "espresso": ("espresso", "espresso_count"),
        "ticket": ("ticket", "ticket_count"),
        "ghost": ("ghost", "ghost_count"),
        "espresso pro": ("espresso_pro", "espresso_pro_count"),
        "lucky arrow": ("lucky_arrow", "lucky_arrow_count"),
        "time freeze": ("time_freeze", "time_freeze_count"),
        "advanced shield": ("advanced_shield", "advanced_shield_count"),
    }
    
    price_key, col_name = item_map[item]
    base_price = get_price(price_key)
    discounted_price = int(base_price * 0.70)
    
    async with db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (ctx.author.id,))
        res = cursor.fetchone()
        bal = res[0] if res else 1000
        
        if bal < discounted_price:
            await ctx.send(f"❌ تحتاج {discounted_price} BLZ")
            conn.close()
            return
        
        cursor.execute(f"UPDATE users SET balance = balance - ?, {col_name} = {col_name} + 1 WHERE user_id=?", (discounted_price, ctx.author.id))
        conn.commit()
        conn.close()
    
    await async_log_action(ctx.author.id, "SMUGGLE_BUY", f"اشترى {item} بـ {discounted_price}")
    await ctx.send(f"🕵️‍♂️ تم شراء {item} بـ {discounted_price} BLZ!")
    # Track shop purchase for daily tasks
    await update_daily_task_progress(ctx.author.id, "shop", 1)

@BOT.command(name="smuggle-sell")
async def smuggle_sell(ctx, *, item_name: str):
    # Restrict to Smuggler channel
    if ctx.channel.id != SMUGGLER_CHANNEL_ID:
        await ctx.send("❌ هذا الأمر متاح فقط في روم The Smuggler!", delete_after=10)
        return
    
    role = ctx.guild.get_role(ROLE_SMUGGLER_ID)
    if not role or role not in ctx.author.roles:
        await ctx.send("❌ هذا الأمر حصري لرتبة المهرب!", delete_after=10)
        return
    
    item = item_name.lower().strip()
    if item not in ["flashbang", "shield", "espresso", "ticket", "ghost", "espresso pro", "lucky arrow", "time freeze", "advanced shield"]:
        await ctx.send("❌ الأيتم غير صحيح!")
        return
    
    # Map item names to price keys and column names
    item_map = {
        "flashbang": ("flashbang", "flashbang_count"),
        "shield": ("shield", "shield_count"),
        "espresso": ("espresso", "espresso_count"),
        "ticket": ("ticket", "ticket_count"),
        "ghost": ("ghost", "ghost_count"),
        "espresso pro": ("espresso_pro", "espresso_pro_count"),
        "lucky arrow": ("lucky_arrow", "lucky_arrow_count"),
        "time freeze": ("time_freeze", "time_freeze_count"),
        "advanced shield": ("advanced_shield", "advanced_shield_count"),
    }
    
    price_key, col_name = item_map[item]
    base_price = get_price(price_key)
    sell_cash = int(base_price * 0.50)
    
    async with db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(f"SELECT {col_name} FROM users WHERE user_id=?", (ctx.author.id,))
        res = cursor.fetchone()
        if not res or res[0] <= 0:
            await ctx.send("❌ لا تملك هذا الأيتم!")
            conn.close()
            return
        cursor.execute(f"UPDATE users SET {col_name} = {col_name} - 1, balance = balance + ? WHERE user_id=?", (sell_cash, ctx.author.id))
        conn.commit()
        conn.close()
    
    await async_log_action(ctx.author.id, "SMUGGLE_SELL", f"باع {item} بـ {sell_cash}")
    await ctx.send(f"🕵️‍♂️ تم بيع {item} بـ {sell_cash} BLZ!")

@BOT.command(name="explode")  # keep prefix for backward compatibility, but we also have slash
async def explode_cmd(ctx):
    # This is the same implementation as slash_explode, but we keep both.
    await explode_logic(ctx.author, ctx.guild, ctx.send)

@BOT.tree.command(name="explode", description="تفجير الغرفة الصوتية (حصري لرتبة Bomber)")
async def slash_explode(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    await explode_logic(interaction.user, interaction.guild, interaction.followup.send)

async def explode_logic(user, guild, send_func):
    role = guild.get_role(ROLE_KAMIKAZE_ID)
    if not role or role not in user.roles:
        await send_func("❌ هذا الأمر حصري لرتبة المفجّر!")
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT kamikaze_uses FROM users WHERE user_id=?", (user.id,))
    res = cursor.fetchone()
    uses = res[0] if res else 0
    
    if uses <= 0:
        await send_func("❌ نفذت صلاحية التفجير!")
        conn.close()
        return
    
    if not user.voice or not user.voice.channel:
        await send_func("❌ يجب أن تكون في غرفة صوتية!")
        conn.close()
        return
    
    voice_channel = user.voice.channel
    members_to_kick = list(voice_channel.members)
    
    cursor.execute("UPDATE users SET kamikaze_uses = MAX(0, kamikaze_uses - 1) WHERE user_id=?", (user.id,))
    conn.commit()
    conn.close()
    
    await send_func("⚠️ سيتم التفجير خلال 5 ثواني...")
    await asyncio.sleep(5)
    await send_func(f"💥 **انفجار في الغرفة الصوتية {voice_channel.name}!**")
    
    for member in members_to_kick:
        try:
            await member.move_to(None, reason="Kamikaze Explosion!")
        except:
            pass
    
    await async_log_action(user.id, "KAMIKAZE_EXPLODE", f"فجر الغرفة {voice_channel.name}")
    # Remove role after successful use
    if role and role in user.roles:
        try:
            await user.remove_roles(role, reason="Kamikaze used")
        except:
            pass

def set_item_price(item_name: str, new_price: int):
    normalized = normalize_price_key(item_name)
    key = f"price_{normalized}"
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES (?, NULL, ?)", (key, new_price))
    conn.commit()
    conn.close()
    return normalized

async def perform_joker_troll(actor, member, new_funny_name: str, reply):
    role = actor.guild.get_role(ROLE_JOKER_ID)
    if not role or role not in actor.roles:
        await reply("❌ هذا الأمر حصري لرتبة الجوكر!")
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT joker_trolls FROM users WHERE user_id=?", (actor.id,))
    res = cursor.fetchone()
    trolls_left = res[0] if res else 0
    
    if trolls_left <= 0:
        await reply("❌ لقد استهلكت جميع المحاولات!")
        if role in actor.roles:
            try:
                await actor.remove_roles(role, reason="Joker uses exhausted")
                await reply(f"👤 {actor.mention} تم سحب رتبة الجوكر!")
            except:
                pass
        conn.close()
        return
    
    cursor.execute("SELECT shield_count, advanced_shield_count FROM users WHERE user_id=?", (member.id,))
    res_shield = cursor.fetchone()
    shield_count = res_shield[0] if res_shield else 0
    adv_shield = res_shield[1] if res_shield and len(res_shield) > 1 else 0
    if shield_count > 0 or adv_shield > 0:
        await reply(f"🛡️ {member.mention} محمي بدرع!")
        conn.close()
        return
    
    names_str = get_config_str('joker_preset_names')
    try:
        preset_names = json.loads(names_str) if names_str else ["😂 بطاطا", "🍟 شيبس", "🤡 مهرج", "Potato", "Clown"]
    except:
        preset_names = ["😂 بطاطا", "🍟 شيبس", "🤡 مهرج"]
    
    troll_nick = f"[الملك المشاغب] {new_funny_name}"[:32]
    expire = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime('%Y-%m-%d %H:%M:%S')
    try:
        await member.edit(nick=troll_nick, reason="Trolled by The Joker!")
        cursor.execute(
            "INSERT OR REPLACE INTO joker_targets (user_id, guild_id, trolled_name, expire_time) VALUES (?, ?, ?, ?)",
            (member.id, actor.guild.id, troll_nick, expire)
        )
        cursor.execute("UPDATE users SET joker_trolls = joker_trolls - 1 WHERE user_id=?", (actor.id,))
        conn.commit()
        trolls_left -= 1
        # Send public message
        public_msg = await reply(f"🤡 تم تغيير اسم {member.mention} إلى **{troll_nick}**! متبقي: {trolls_left} محاولات.")
        # Schedule deletion of public message after 5 seconds
        asyncio.create_task(schedule_delete(public_msg, 5))
        
        if trolls_left <= 0 and role in actor.roles:
            await actor.remove_roles(role, reason="Joker uses exhausted")
            await reply(f"👤 {actor.mention} تم سحب رتبة الجوكر!")
        await async_log_action(actor.id, "JOKER_TROLL", f"تغيير اسم {member.name} إلى {troll_nick}")
        # Send DM to target with Embed and countdown
        try:
            expiry_dt = datetime.strptime(expire, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
            timestamp = int(expiry_dt.timestamp())
            dm_embed = discord.Embed(
                title="🃏 تم استخدام Joker عليك!",
                color=discord.Color.purple()
            )
            dm_embed.set_author(name=actor.name, icon_url=actor.display_avatar.url)
            dm_embed.add_field(name="👤 الفاعل", value=actor.mention, inline=True)
            dm_embed.add_field(name="👤 اسمك الجديد", value=troll_nick, inline=True)
            dm_embed.add_field(name="⏳ ينتهي في", value=f"<t:{timestamp}:R>", inline=True)
            dm_embed.set_footer(text=f"تم استخدام Joker بواسطة {actor.name}")
            await member.send(embed=dm_embed)
        except:
            pass
    except Exception as e:
        await reply("❌ فشل تغيير الاسم!")
        print(f"[ERROR] Nickname edit failed: {e}")
    finally:
        conn.close()

@BOT.command(name="troll")
@commands.guild_only()
async def troll_cmd(ctx, member: discord.Member, *, new_funny_name: str):
    await perform_joker_troll(ctx.author, member, new_funny_name.strip(), ctx.send)

@BOT.tree.command(name="troll", description="تغيير اسم عضو (حصري لرتبة Joker)")
async def slash_troll_cmd(interaction: discord.Interaction, member: discord.Member, new_funny_name: str):
    await interaction.response.defer(ephemeral=True)
    await perform_joker_troll(interaction.user, member, new_funny_name.strip(), interaction.followup.send)

@BOT.command(name="inventory")
@commands.guild_only()
async def inventory_cmd(ctx):
    lang = await async_get_lang(ctx.guild.id)
    embed = await async_build_advanced_inventory(ctx.author.id, ctx.guild.id, lang)
    view = InventoryActionView(ctx.author.id, ctx.guild.id, lang)
    await ctx.send(embed=embed, view=view)

@BOT.command(name="trade")
@commands.guild_only()
async def trade_cmd(ctx, member: discord.Member, item_name: str, amount: int = 1):
    await ctx.send("❌ استخدم زر التداول في لوحة التحكم لإرسال طلب تداول متقدم.", delete_after=10)

# ==========================================
# 9. بقية الأوامر الإدارية والإعداد
# ==========================================

@BOT.tree.command(name="edit-panel", description="تغيير نص لوحة التحكم (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_panel(interaction: discord.Interaction):
    current_ar = await async_get_config_str('info_text_ar')
    current_en = await async_get_config_str('info_text_en')
    modal = EditPanelModal(current_ar, current_en)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-bday-image", description="تغيير صورة هدية عيد الميلاد (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_bday_image(interaction: discord.Interaction, image_url: str):
    await interaction.response.defer(ephemeral=True)
    await async_set_config_str('bday_gift_image', image_url)
    await interaction.followup.send("✅ تم تحديث الصورة!", ephemeral=True)

@BOT.tree.command(name="edit-info-ar", description="تعديل نص ال Info بالعربي (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_info_ar(interaction: discord.Interaction):
    current = await async_get_config_str('info_text_ar')
    modal = SingleLangInfoModal('ar', current)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-info-en", description="تعديل نص ال Info بالإنجليزي (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_info_en(interaction: discord.Interaction):
    current = await async_get_config_str('info_text_en')
    modal = SingleLangInfoModal('en', current)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-info-cp-ar", description="تعديل نص الـ Hub بالعربي (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_info_cp_ar(interaction: discord.Interaction):
    current = await async_get_config_str('info_text_ar')
    modal = SingleLangInfoModal('ar', current)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-info-cp-en", description="Edit Hub Info English (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_info_cp_en(interaction: discord.Interaction):
    current = await async_get_config_str('info_text_en')
    modal = SingleLangInfoModal('en', current)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-bday-message", description="تعديل نص رسالة B-day gift (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_bday_message(interaction: discord.Interaction, new_text: str):
    await interaction.response.defer(ephemeral=True)
    await async_set_config_str('bday_gift_message', new_text)
    await interaction.followup.send("✅ تم تحديث الرسالة!", ephemeral=True)

@BOT.tree.command(name="edit-lucky-box", description="تعديل نسب Lucky Box (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_lucky_box(interaction: discord.Interaction, common_percent: int, rare_percent: int, uncle_percent: int, legendary_percent: int):
    await interaction.response.defer(ephemeral=True)
    if common_percent + rare_percent + uncle_percent + legendary_percent != 100:
        await interaction.followup.send("❌ المجموع يجب أن يكون 100%!", ephemeral=True)
        return
    await async_set_config_int('lucky_common', common_percent)
    await async_set_config_int('lucky_rare', rare_percent)
    await async_set_config_int('lucky_uncle', uncle_percent)
    await async_set_config_int('lucky_legendary', legendary_percent)
    await interaction.followup.send(f"✅ تم تحديث النسب!", ephemeral=True)

@BOT.tree.command(name="admin-lottery-odds", description="تعديل نسب اليانصيب (Admin only)")
@app_commands.describe(win_percent="نسبة الفوز 0-100")
@commands.has_permissions(administrator=True)
async def admin_lottery_odds(interaction: discord.Interaction, win_percent: app_commands.Range[int, 0, 100]):
    await interaction.response.defer(ephemeral=True)
    await async_set_config_int('lottery_win_percent', int(win_percent))
    await interaction.followup.send(f"✅ تم ضبط نسبة الفوز إلى {win_percent}%!", ephemeral=True)

@BOT.tree.command(name="edit-earning-rates", description="تعديل مكسب الأعضاء (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_earning_rates(interaction: discord.Interaction, message_reward: int, voice_reward: int, interaction_reward: int, image_reward: int, video_reward: int):
    await interaction.response.defer(ephemeral=True)
    await async_set_config_int('message_reward', message_reward)
    await async_set_config_int('voice_reward', voice_reward)
    await async_set_config_int('interaction_reward', interaction_reward)
    await async_set_config_int('image_reward', image_reward)
    await async_set_config_int('video_reward', video_reward)
    await interaction.followup.send(f"✅ تم تحديث المكاسب!", ephemeral=True)

@BOT.tree.command(name="admin-set-daily-offer", description="تعيين عرض اليوم (Admin only)")
@app_commands.describe(item="اسم الأيتم", discount="نسبة الخصم 0-50")
@commands.has_permissions(administrator=True)
async def admin_set_daily_offer(interaction: discord.Interaction, item: str, discount: app_commands.Range[int, 0, 50]):
    await interaction.response.defer(ephemeral=True)
    valid_items = ['flashbang', 'shield', 'espresso', 'ticket', 'ghost', 'lucky_arrow', 'time_freeze', 'advanced_shield', 'espresso_basic', 'espresso_pro']
    if item.lower() not in valid_items:
        await interaction.followup.send(f"❌ أيتم غير صالح! الخيارات: {', '.join(valid_items)}", ephemeral=True)
        return
    await async_set_config_str('daily_offer_item', item.lower())
    await async_set_config_int('daily_offer_discount', discount)
    expiry = datetime.now(timezone.utc).replace(hour=23, minute=59, second=59).strftime('%Y-%m-%d')
    await async_set_config_str('daily_offer_expiry', expiry)
    await interaction.followup.send(f"✅ تم تعيين عرض اليوم: {item} بخصم {discount}%!", ephemeral=True)
    await async_log_action(interaction.user.id, "ADMIN_SET_DAILY_OFFER", f"عرض اليوم: {item} @ {discount}%")

@BOT.tree.command(name="admin-set-daily-limit", description="تعيين حد الشراء اليومي (Admin only)")
@app_commands.describe(item="اسم الأيتم", limit="الحد الأقصى للشراء يومياً")
@commands.has_permissions(administrator=True)
async def admin_set_daily_limit(interaction: discord.Interaction, item: str, limit: int):
    await interaction.response.defer(ephemeral=True)
    valid_items = ['flashbang', 'shield', 'espresso', 'ticket', 'ghost', 'lucky_arrow', 'time_freeze', 'advanced_shield', 'espresso_basic', 'espresso_pro']
    if item.lower() not in valid_items:
        await interaction.followup.send(f"❌ أيتم غير صالح!", ephemeral=True)
        return
    if limit < 1 or limit > 20:
        await interaction.followup.send("❌ الحد يجب أن يكون بين 1 و 20!", ephemeral=True)
        return
    await async_set_config_int(f'daily_limit_{item.lower()}', limit)
    await interaction.followup.send(f"✅ تم تعيين حد الشراء اليومي لـ {item} إلى {limit}!", ephemeral=True)
    await async_log_action(interaction.user.id, "ADMIN_SET_DAILY_LIMIT", f"حد {item}: {limit}")

@BOT.tree.command(name="admin-toggle-joker-avatar", description="تفعيل/تعطيل تغيير صورة البروفايل للجوكر (Admin only)")
@app_commands.describe(enabled="True لتفعيل، False لتعطيل")
@commands.has_permissions(administrator=True)
async def admin_toggle_joker_avatar(interaction: discord.Interaction, enabled: bool):
    await interaction.response.defer(ephemeral=True)
    await async_set_config_int('joker_avatar_enabled', 1 if enabled else 0)
    await interaction.followup.send(f"✅ تم {'تفعيل' if enabled else 'تعطيل'} تغيير صورة البروفايل للجوكر!", ephemeral=True)
    await async_log_action(interaction.user.id, "ADMIN_TOGGLE_JOKER_AVATAR", f"تفعيل: {enabled}")

@BOT.tree.command(name="admin-set-joker-names", description="تعيين قائمة الأسماء الجاهزة للجوكر (Admin only)")
@app_commands.describe(names="قائمة الأسماء بصيغة JSON")
@commands.has_permissions(administrator=True)
async def admin_set_joker_names(interaction: discord.Interaction, names: str):
    await interaction.response.defer(ephemeral=True)
    try:
        import json
        parsed = json.loads(names)
        if not isinstance(parsed, list) or len(parsed) < 2:
            await interaction.followup.send("❌ يجب أن تكون قائمة مكونة من نصين على الأقل!", ephemeral=True)
            return
        await async_set_config_str('joker_preset_names', json.dumps(parsed))
        await interaction.followup.send(f"✅ تم تعيين {len(parsed)} اسم جاهز!", ephemeral=True)
        await async_log_action(interaction.user.id, "ADMIN_SET_JOKER_NAMES", f"تعيين {len(parsed)} اسماً")
    except json.JSONDecodeError:
        await interaction.followup.send("❌ صيغة JSON غير صحيحة!", ephemeral=True)

# ==========================================
# Slash Command: /use-items-image
# ==========================================

@BOT.tree.command(name="use-items-image", description="عرض صورة قسم استخدام الأيتمات (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def use_items_image(interaction: discord.Interaction):
    """Display the use-items-image.png in an embed."""
    await interaction.response.defer(ephemeral=False)  # Public response
    local_image = os.path.join(BASE_DIR, "use-items-image.png")
    if os.path.exists(local_image):
        file = discord.File(local_image, filename="use-items-image.png")
        embed = discord.Embed(
            title="🎯 استخدام الأيتمات / Use Items",
            description="صورة القائمة الحالية:",
            color=discord.Color.blue()
        )
        embed.set_image(url="attachment://use-items-image.png")
        await interaction.followup.send(embed=embed, file=file)
    else:
        await interaction.followup.send("❌ الملف `use-items-image.png` غير موجود في مجلد المشروع!", ephemeral=True)

# --- Existing Admin Commands ---

@BOT.command(name="setup-hub")
@commands.has_permissions(administrator=True)
async def setup_hub(ctx):
    embed_url = get_config_str("dashboard_embed_img")
    info_ar = get_config_str('info_text_ar')
    info_en = get_config_str('info_text_en')
    description = ''
    if info_ar:
        description += info_ar + "\n\n"
    if info_en:
        description += info_en + "\n\n"
    if not description:
        description = "# 🛒 **متجر العملات | Coins Shop**\n*استخدم الأزرار أدناه للتفاعل:"
    
    embed = discord.Embed(description=description, color=discord.Color.from_str("#595959"))
    if embed_url:
        embed.set_image(url=embed_url)
    
    view = ControlPanelView()
    sent = await ctx.send(embed=embed, view=view)
    if sent is not None:
        try:
            set_hub_message_id(sent.id)
            set_hub_channel_id(ctx.channel.id)
        except Exception as exc:
            print(f"[Hub Protection] Failed to store hub message id: {exc}")

@BOT.command(name="cp.image.change")
@commands.has_permissions(administrator=True)
async def cp_image_change(ctx, url: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE config SET value_str=? WHERE key='dashboard_embed_img'", (url,))
    conn.commit()
    conn.close()
    await ctx.send("✅ تم تحديث صورة لوحة التحكم!")

@BOT.command(name="user-profile")
async def user_profile(ctx, member: discord.Member = None):
    member = member or ctx.author
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (member.id,))
    bal_res = cursor.fetchone()
    balance = bal_res[0] if bal_res else 1000
    cursor.execute("SELECT action_type, details, timestamp FROM logs_history WHERE user_id=? ORDER BY id DESC LIMIT 5", (member.id,))
    history_rows = cursor.fetchall()
    conn.close()
    embed = discord.Embed(title=f"👤 ملف {member.name}", color=discord.Color.orange())
    try:
        embed.set_author(name=f"طلب بواسطة {ctx.author.display_name}", icon_url=str(ctx.author.display_avatar.url))
    except:
        pass
    try:
        embed.set_thumbnail(url=member.display_avatar.url)
    except:
        pass
    embed.add_field(name="💰 الرصيد", value=f"{balance} BLZ", inline=True)
    history_text = ""
    for act, det, ts in history_rows:
        history_text += f"• `[{ts}]` ({act}): {det}\n"
    embed.add_field(name="📜 آخر العمليات", value=history_text if history_text else "لا يوجد سجل.", inline=False)
    await ctx.send(embed=embed)

@BOT.tree.command(name="user-profile", description="عرض الملف الاقتصادي")
async def slash_user_profile(interaction: discord.Interaction, member: discord.Member = None):
    member = member or interaction.user
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (member.id,))
    bal_res = cursor.fetchone()
    balance = bal_res[0] if bal_res else 1000
    cursor.execute("SELECT action_type, details, timestamp FROM logs_history WHERE user_id=? ORDER BY id DESC LIMIT 5", (member.id,))
    history_rows = cursor.fetchall()
    conn.close()
    embed = discord.Embed(title=f"👤 ملف {member.name}", color=discord.Color.orange())
    try:
        embed.set_author(name=f"طلب بواسطة {interaction.user.display_name}", icon_url=str(interaction.user.display_avatar.url))
    except:
        pass
    embed.add_field(name="💰 الرصيد", value=f"{balance} BLZ", inline=True)
    history_text = ""
    for act, det, ts in history_rows:
        history_text += f"• `[{ts}]` ({act}): {det}\n"
    embed.add_field(name="📜 آخر العمليات", value=history_text if history_text else "لا يوجد سجل.", inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)

@BOT.tree.command(name="profile", description="عرض الملف الاقتصادي")
async def slash_profile(interaction: discord.Interaction, member: discord.Member = None):
    await slash_user_profile(interaction, member)

@BOT.command(name="give-item")
@commands.has_permissions(administrator=True)
async def give_item(ctx, member: discord.Member, item_name: str, quantity: int):
    db_col = f"{item_name.lower()}_count" if "espresso" not in item_name.lower() else "espresso_count"
    if "flash" in item_name.lower():
        db_col = "flashbang_count"
    elif "shield" in item_name.lower():
        db_col = "shield_count"
    elif "lucky_arrow" in item_name.lower():
        db_col = "lucky_arrow_count"
    elif "time_freeze" in item_name.lower():
        db_col = "time_freeze_count"
    elif "advanced_shield" in item_name.lower():
        db_col = "advanced_shield_count"
    elif "espresso pro" in item_name.lower():
        db_col = "espresso_pro_count"
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (member.id,))
        cursor.execute(f"UPDATE users SET {db_col} = {db_col} + ? WHERE user_id=?", (quantity, member.id))
        conn.commit()
        await ctx.send(f"✅ تم منح {member.mention} {quantity} من {item_name}!")
    except:
        await ctx.send("❌ حدث خطأ!")
    finally:
        conn.close()

@BOT.command(name="take-item")
@commands.has_permissions(administrator=True)
async def take_item(ctx, member: discord.Member, item_name: str, quantity: int):
    db_col = f"{item_name.lower()}_count" if "espresso" not in item_name.lower() else "espresso_count"
    if "flash" in item_name.lower():
        db_col = "flashbang_count"
    elif "shield" in item_name.lower():
        db_col = "shield_count"
    elif "lucky_arrow" in item_name.lower():
        db_col = "lucky_arrow_count"
    elif "time_freeze" in item_name.lower():
        db_col = "time_freeze_count"
    elif "advanced_shield" in item_name.lower():
        db_col = "advanced_shield_count"
    elif "espresso pro" in item_name.lower():
        db_col = "espresso_pro_count"
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(f"UPDATE users SET {db_col} = MAX(0, {db_col} - ?) WHERE user_id=?", (quantity, member.id))
        conn.commit()
        await ctx.send(f"✅ تم سحب {quantity} من {item_name} من {member.mention}!")
    except:
        await ctx.send("❌ حدث خطأ!")
    finally:
        conn.close()

@BOT.command(name="clear-effects")
@commands.has_permissions(administrator=True)
async def clear_effects(ctx, member: discord.Member):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM active_effects WHERE user_id=?", (member.id,))
    cursor.execute("DELETE FROM joker_targets WHERE user_id=?", (member.id,))
    conn.commit()
    conn.close()
    try:
        if member.voice:
            await member.edit(mute=False)
        await member.timeout(None)
        await member.edit(nick=None)
    except:
        pass
    await ctx.send(f"✅ تم تطهير جميع التأثيرات من {member.mention}!")

@BOT.command(name="add-key")
@commands.has_permissions(administrator=True)
async def add_key(ctx, game_name: str, steam_key: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO steam_keys (game_name, key_code) VALUES (?, ?)", (game_name, steam_key))
        conn.commit()
        await ctx.send(f"🔑 تم إضافة مفتاح {game_name}!")
    except sqlite3.IntegrityError:
        await ctx.send("❌ هذا المفتاح مكرر!")
    finally:
        conn.close()

@BOT.command(name="stock-keys")
@commands.has_permissions(administrator=True)
async def stock_keys(ctx):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT game_name, COUNT(*) FROM steam_keys WHERE used=0 GROUP BY game_name")
    rows = cursor.fetchall()
    conn.close()
    embed = discord.Embed(title="🔑 مخزن المفاتيح", color=discord.Color.blue())
    if not rows:
        embed.description = "❌ المخزن فارغ!"
    else:
        for g_name, count in rows:
            embed.add_field(name=f"🎮 {g_name}", value=f"{count} مفتاح", inline=False)
    await ctx.send(embed=embed)

@BOT.command(name="set-dashboard-channel")
@commands.has_permissions(administrator=True)
async def set_dashboard_channel(ctx, channel: discord.TextChannel):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE config SET value_int=? WHERE key='dashboard_channel'", (channel.id,))
    conn.commit()
    conn.close()
    await ctx.send(f"✅ تم تعيين قناة لوحة التحكم: {channel.mention}")

@BOT.command(name="set-language")
@commands.has_permissions(administrator=True)
async def set_language(ctx, lang_code: str):
    lang_code = lang_code.lower().strip()
    if lang_code not in ["ar", "en"]:
        await ctx.send("❌ اللغة غير مدعومة! استخدم ar أو en.")
        return
    set_config_int('lang_default', 1 if lang_code == 'ar' else 0)
    await ctx.send(f"✅ تم تعيين اللغة إلى {lang_code}!")

@BOT.command(name="get-language")
async def get_language(ctx):
    current = get_lang()
    await ctx.send(f"✅ اللغة الحالية: {'العربية' if current == 'ar' else 'English'}.")

@BOT.command(name="ban-economy")
@commands.has_permissions(administrator=True)
async def ban_economy(ctx, member: discord.Member, duration_hours: int, *, reason: str = "Restricted"):
    if duration_hours <= 0:
        await ctx.send("❌ المدة يجب أن تكون أكبر من صفر!")
        return
    ban_until = (datetime.now(timezone.utc) + timedelta(hours=duration_hours)).strftime('%Y-%m-%d %H:%M:%S')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (member.id,))
    cursor.execute("UPDATE users SET economy_banned_until = ?, economy_ban_reason = ? WHERE user_id=?", (ban_until, reason, member.id))
    conn.commit()
    conn.close()
    await ctx.send(f"⛔ تم حظر {member.mention} اقتصادياً لمدة {duration_hours} ساعة.")

@BOT.command(name="unban-economy")
@commands.has_permissions(administrator=True)
async def unban_economy(ctx, member: discord.Member):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET economy_banned_until = NULL, economy_ban_reason = NULL WHERE user_id=?", (member.id,))
    conn.commit()
    conn.close()
    await ctx.send(f"✅ تم رفع الحظر عن {member.mention}.")

@BOT.command(name="blacklist-channel")
@commands.has_permissions(administrator=True)
async def blacklist_channel(ctx, channel: discord.TextChannel):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT OR IGNORE INTO blacklisted_channels (channel_id) VALUES (?)", (channel.id,))
        conn.commit()
        await ctx.send(f"⛔ تم حظر {channel.mention}!")
    except:
        cursor.execute("DELETE FROM blacklisted_channels WHERE channel_id=?", (channel.id,))
        conn.commit()
        await ctx.send(f"✅ تم إلغاء حظر {channel.mention}!")
    finally:
        conn.close()

@BOT.command(name="set-log-channel")
@commands.has_permissions(administrator=True)
async def set_log_channel(ctx, channel: discord.TextChannel):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE config SET value_int=? WHERE key='log_channel'", (channel.id,))
    conn.commit()
    conn.close()
    await ctx.send(f"📝 تم تعيين قناة السجلات: {channel.mention}")

@BOT.command(name="add-blz")
@commands.has_permissions(administrator=True)
async def add_blz(ctx, member: discord.Member, amount: int):
    await async_update_balance(member.id, amount, f"admin add")
    await ctx.send(f"✅ تم إضافة {amount} BLZ إلى {member.mention}.")

@BOT.command(name="set-price")
@commands.has_permissions(administrator=True)
async def set_price(ctx, item_name: str, new_price: int):
    normalized = set_item_price(item_name, new_price)
    await ctx.send(f"⚙️ تم تعديل سعر {normalized} إلى {new_price} BLZ!")

# ==========================================
# 10. أوامر السلاش الإدارية
# ==========================================

@BOT.tree.command(name="admin-set-price", description="تعديل أسعار الأيتمات")
@app_commands.checks.has_permissions(administrator=True)
async def slash_set_price(interaction: discord.Interaction, item_name: str, new_price: int):
    normalized = set_item_price(item_name, new_price)
    await interaction.response.send_message(f"⚙️ تم تعديل سعر {normalized} إلى {new_price} BLZ!", ephemeral=True)

@BOT.tree.command(name="admin-give-item", description="منح أيتمات لعضو")
@app_commands.checks.has_permissions(administrator=True)
async def slash_give_item(interaction: discord.Interaction, member: discord.Member, item_name: str, quantity: int):
    db_col = f"{item_name.lower().strip()}_count"
    if "flash" in item_name.lower():
        db_col = "flashbang_count"
    elif "shield" in item_name.lower():
        db_col = "shield_count"
    elif "espresso" in item_name.lower():
        db_col = "espresso_count"
    elif "ticket" in item_name.lower():
        db_col = "ticket_count"
    elif "ghost" in item_name.lower():
        db_col = "ghost_count"
    elif "lucky_arrow" in item_name.lower():
        db_col = "lucky_arrow_count"
    elif "time_freeze" in item_name.lower():
        db_col = "time_freeze_count"
    elif "advanced_shield" in item_name.lower():
        db_col = "advanced_shield_count"
    elif "espresso pro" in item_name.lower():
        db_col = "espresso_pro_count"
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (member.id,))
        cursor.execute(f"UPDATE users SET {db_col} = {db_col} + ? WHERE user_id=?", (quantity, member.id))
        conn.commit()
        await interaction.response.send_message(f"✅ تم منح {member.mention} {quantity} من {item_name}!", ephemeral=True)
    except:
        await interaction.response.send_message("❌ فشل المنح!", ephemeral=True)
    finally:
        conn.close()

@BOT.tree.command(name="admin-add-steam-key", description="إضافة مفتاح ستيم")
@app_commands.checks.has_permissions(administrator=True)
async def slash_add_key(interaction: discord.Interaction, game_name: str, steam_key: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO steam_keys (game_name, key_code) VALUES (?, ?)", (game_name, steam_key))
        conn.commit()
        await interaction.response.send_message(f"🔑 تم إضافة مفتاح {game_name}!", ephemeral=True)
    except sqlite3.IntegrityError:
        await interaction.response.send_message("❌ المفتاح مكرر!", ephemeral=True)
    finally:
        conn.close()

@BOT.tree.command(name="admin-control-panel-image", description="تغيير صورة لوحة التحكم")
@app_commands.checks.has_permissions(administrator=True)
async def slash_cp_image_change(interaction: discord.Interaction, image_url: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE config SET value_str=? WHERE key='dashboard_embed_img'", (image_url,))
    conn.commit()
    conn.close()
    await interaction.response.send_message("✅ تم تحديث الصورة!", ephemeral=True)

@BOT.tree.command(name="admin-wipe-user", description="مسح جميع بيانات عضو")
@app_commands.checks.has_permissions(administrator=True)
async def slash_wipe_user(interaction: discord.Interaction, member: discord.Member):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (member.id,))
        cursor.execute("""UPDATE users SET balance = 0, flashbang_count = 0, shield_count = 0, 
                          espresso_count = 0, ticket_count = 0, ghost_count = 0, kamikaze_uses = 0, 
                          joker_trolls = 0, lucky_arrow_count = 0, time_freeze_count = 0, 
                          advanced_shield_count = 0, espresso_pro_count = 0 
                          WHERE user_id = ?""", (member.id,))
        conn.commit()
        await interaction.response.send_message(f"✅ تم مسح بيانات {member.mention}!", ephemeral=True)
        await async_log_action(interaction.user.id, "ADMIN_WIPE_USER", f"مسح بيانات {member.name}")
    except Exception as e:
        await interaction.response.send_message(f"❌ خطأ: {e}", ephemeral=True)
    finally:
        conn.close()

@BOT.tree.command(name="admin-transfer-coins", description="تحويل عملات بين عضوين")
@app_commands.checks.has_permissions(administrator=True)
async def slash_transfer_coins(interaction: discord.Interaction, from_member: discord.Member, to_member: discord.Member, amount: int):
    if amount <= 0:
        await interaction.response.send_message("❌ المبلغ يجب أن يكون موجباً!", ephemeral=True)
        return
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (from_member.id,))
        res = cursor.fetchone()
        from_bal = res[0] if res else 0
        if from_bal < amount:
            await interaction.response.send_message(f"❌ رصيد {from_member.mention} غير كافٍ!", ephemeral=True)
            return
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, from_member.id))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, to_member.id))
        conn.commit()
        await interaction.response.send_message(f"✅ تم تحويل {amount} BLZ!", ephemeral=True)
        await async_log_action(interaction.user.id, "ADMIN_TRANSFER", f"حول {amount} BLZ من {from_member.name} إلى {to_member.name}")
    except Exception as e:
        await interaction.response.send_message(f"❌ خطأ: {e}", ephemeral=True)
    finally:
        conn.close()

@BOT.tree.command(name="admin-set-log-channel", description="تعيين قناة السجلات")
@app_commands.checks.has_permissions(administrator=True)
async def slash_set_log_channel(interaction: discord.Interaction, channel: discord.TextChannel):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE config SET value_int=? WHERE key='log_channel'", (channel.id,))
    conn.commit()
    conn.close()
    await interaction.response.send_message(f"📝 تم تعيين قناة السجلات: {channel.mention}", ephemeral=True)

@BOT.tree.command(name="auto-role-enable", description="تفعيل نظام الرتب التلقائية (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_auto_role_enable(interaction: discord.Interaction):
    await async_set_config_int('auto_role_enabled', 1)
    await interaction.response.send_message("✅ تم تفعيل نظام الرتب التلقائية!", ephemeral=True)

@BOT.tree.command(name="auto-role-disable", description="تعطيل نظام الرتب التلقائية (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_auto_role_disable(interaction: discord.Interaction):
    await async_set_config_int('auto_role_enabled', 0)
    await interaction.response.send_message("❌ تم تعطيل نظام الرتب التلقائية!", ephemeral=True)

@BOT.tree.command(name="auto-role-thresholds", description="تعيين حدود الإنفاق للرتب التلقائية (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_auto_role_thresholds(interaction: discord.Interaction, trusted: int = 5000, pro: int = 15000, master: int = 50000):
    await async_set_config_int('trusted_threshold', trusted)
    await async_set_config_int('pro_threshold', pro)
    await async_set_config_int('master_threshold', master)
    await interaction.response.send_message(f"✅ تم تحديث الحدود:\nTrusted: {trusted}\nPro: {pro}\nMaster: {master}", ephemeral=True)

@BOT.tree.command(name="auto-role-check", description="التحقق يدوياً من رتبة عضو (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_auto_role_check(interaction: discord.Interaction, member: discord.Member):
    await interaction.response.defer(ephemeral=True)
    try:
        total_spending = await async_get_user_total_spending(member.id)
        await check_and_update_buyer_role(member)
        await interaction.followup.send(f"✅ تم التحقق من {member.mention}\nالإنفاق الكلي: {total_spending} BLZ", ephemeral=True)
    except Exception as e:
        await interaction.followup.send(f"❌ خطأ: {e}", ephemeral=True)

@BOT.tree.command(name="admin-ban-shop", description="منع عضو من المتجر (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_ban_shop(interaction: discord.Interaction, member: discord.Member, duration_hours: int, reason: str):
    if duration_hours <= 0:
        await interaction.response.send_message("❌ المدة يجب أن تكون أكبر من صفر!", ephemeral=True)
        return
    ban_until = (datetime.now(timezone.utc) + timedelta(hours=duration_hours)).strftime('%Y-%m-%d %H:%M:%S')
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (member.id,))
        cursor.execute("UPDATE users SET shop_banned_until = ?, shop_ban_reason = ? WHERE user_id = ?", (ban_until, reason, member.id))
        conn.commit()
        await interaction.response.send_message(f"✅ تم منع {member.mention} من المتجر لمدة {duration_hours} ساعة!", ephemeral=True)
        await async_log_action(interaction.user.id, "ADMIN_SHOP_BAN", f"منع {member.name} من المتجر")
        try:
            embed = discord.Embed(title="⚠️ منع من المتجر", description=f"المدة: {duration_hours} ساعة\nالسبب: {reason}", color=discord.Color.red())
            await member.send(embed=embed)
        except:
            pass
    except Exception as e:
        await interaction.response.send_message(f"❌ خطأ: {e}", ephemeral=True)
    finally:
        conn.close()

@BOT.tree.command(name="admin-unban-shop", description="إلغاء منع عضو من المتجر (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_unban_shop(interaction: discord.Interaction, member: discord.Member):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE users SET shop_banned_until = NULL, shop_ban_reason = NULL WHERE user_id = ?", (member.id,))
        conn.commit()
        await interaction.response.send_message(f"✅ تم إلغاء منع {member.mention} من المتجر!", ephemeral=True)
    except Exception as e:
        await interaction.response.send_message(f"❌ خطأ: {e}", ephemeral=True)
    finally:
        conn.close()

# ==========================================
# 11. خادم HTTP والإدارة - REMOVED
# ==========================================

# ==========================================
# 12. تشغيل البوت النهائي + Auto-Recovery for !setup-hub
# ==========================================

@tasks.loop(seconds=3)  # Check every 3 seconds
async def check_hub_recovery():
    """Check if the hub message exists; if not, recreate it."""
    await BOT.wait_until_ready()
    channel_id = get_hub_channel_id()
    message_id = get_hub_message_id()
    if not channel_id or not message_id:
        return
    
    channel = BOT.get_channel(channel_id)
    if not channel:
        return
    
    try:
        msg = await channel.fetch_message(message_id)
        # Message exists, do nothing
        return
    except discord.NotFound:
        # Message was deleted, recreate it
        print("[Hub Recovery] Hub message not found. Recreating...")
        # Recreate the hub using the same logic as !setup-hub
        await recreate_hub(channel)
    except Exception as e:
        print(f"[Hub Recovery] Error checking hub: {e}")

async def recreate_hub(channel):
    """Recreate the !setup-hub message in the given channel."""
    embed_url = get_config_str("dashboard_embed_img")
    info_ar = get_config_str('info_text_ar')
    info_en = get_config_str('info_text_en')
    description = ''
    if info_ar:
        description += info_ar + "\n\n"
    if info_en:
        description += info_en + "\n\n"
    if not description:
        description = "# 🛒 **متجر العملات | Coins Shop**\n*استخدم الأزرار أدناه للتفاعل:"
    
    embed = discord.Embed(description=description, color=discord.Color.from_str("#595959"))
    if embed_url:
        embed.set_image(url=embed_url)
    
    view = ControlPanelView()
    sent = await channel.send(embed=embed, view=view)
    if sent is not None:
        try:
            set_hub_message_id(sent.id)
            set_hub_channel_id(channel.id)
        except Exception as exc:
            print(f"[Hub Recovery] Failed to store new hub message id: {exc}")

@BOT.event
async def on_ready():
    print(f"Logged in as: {BOT.user.name} (ID: {BOT.user.id})")
    print(f"[Database] Using SQLite at: {DB_PATH}")
    
    # Fix Permissions error - safely handle missing 'disconnect_members'
    for guild in BOT.guilds:
        role = guild.get_role(ROLE_KAMIKAZE_ID)
        if role:
            perms = role.permissions
            # Check if the bot can manage this role
            if perms.move_members:
                # Create new permissions with move_members removed if exists
                new_perms = discord.Permissions(perms.value)
                # Use the correct API for this version - set the flag directly
                new_perms.move_members = False
                if hasattr(discord.Permissions, 'disconnect_members'):
                    new_perms.disconnect_members = False
                try:
                    await role.edit(permissions=new_perms, reason="Remove move/disconnect permissions from Kamikaze role")
                    print(f"[Security] Removed move/disconnect from Kamikaze role in {guild.name}")
                except Exception as e:
                    print(f"[Security] Failed to edit Kamikaze role permissions: {e}")
    
    # Start background tasks
    voice_rewards_engine.start()
    check_expired_effects.start()
    check_hub_recovery.start()  # Auto-recovery for setup-hub (now every 3s)
    
    # Initialize daily offer and discount in background
    async def init_daily_offer():
        try:
            await async_update_daily_offer()
            await async_get_current_discount()  # force initialization
            print("[Startup] Daily offer and discount initialized.")
        except Exception as e:
            print(f"[Startup] Failed to init daily offer: {e}")
    asyncio.create_task(init_daily_offer())
    
    try:
        synced = await BOT.tree.sync()
        print(f"📡 Successfully Synced {len(synced)} Slash Commands.")
    except Exception as e:
        print(f"❌ Failed to sync commands: {e}")
    
    print("------ System Engines Active v8.4 (SQLite, Async Optimized, Smuggler Extended, New Items Menu, Auto-Recovery, Daily Tasks) ------")

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise ValueError("DISCORD_TOKEN environment variable is not set")

BOT.run(TOKEN, reconnect=True)