import discord
from discord.ext import commands, tasks
from discord import app_commands
import sqlite3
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

load_dotenv()

warnings.filterwarnings("ignore", category=DeprecationWarning)
from threading import Thread
import time
import requests

# ==========================================
# Web Gaming Portal Integration
# ==========================================
try:
    from webgame_portal import gaming_scheduler, start_gaming_portal, stop_gaming_portal
    WEBGAME_AVAILABLE = True
except ImportError:
    WEBGAME_AVAILABLE = False
    gaming_scheduler = None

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
    if not get_config_int('auto_role_enabled'):
        return
    
    try:
        total_spending = get_user_total_spending(member.id)
        trusted_threshold = get_config_int('trusted_threshold')
        pro_threshold = get_config_int('pro_threshold')
        master_threshold = get_config_int('master_threshold')
        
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
                log_action(member.id, "AUTO_ROLE_UPDATE", f"Progressed to {role_name} role (Total spending: {total_spending} BLZ)")
            except:
                pass
    except Exception as e:
        print(f"[Auto-Role] Error updating role for {member.id}: {e}")

async def record_purchase(user_id, amount, item_name):
    try:
        log_action(user_id, "PURCHASE", f"Purchased {item_name} for {amount} BLZ")
    except:
        pass

# ==========================================
# HTTP port + public URL resolution
# ==========================================
def resolve_http_port():
    if os.environ.get("SPACE_HOST") or os.environ.get("SPACE_ID"):
        return 7860
    env_port = os.environ.get("PORT")
    if env_port and env_port.isdigit():
        return int(env_port)
    try:
        cfg = get_config_int("admin_dashboard_port")
        if cfg:
            return int(cfg)
    except Exception:
        pass
    return 7860

def get_dashboard_base_url():
    space_host = os.environ.get("SPACE_HOST")
    if space_host:
        return f"https://{space_host}"
    return f"http://localhost:{resolve_http_port()}"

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
# CRITICAL: Railway Volume Persistence Fix
# ==========================================
RAILWAY_DATA_PATH = "/app/data"
LOCAL_DB_FILENAME = "economy_system.db"
OWNER_USER_ID = 1236699128843599933
EPHEMERAL_CLEANUP_SECONDS = 20
INFO_BUTTON_CLEANUP_SECONDS = 60
ROLE_SHOP_ITEMS = {"smuggle_role", "kamikaze_role", "joker_role"}

def resolve_db_path():
    if os.path.isdir(RAILWAY_DATA_PATH):
        os.makedirs(RAILWAY_DATA_PATH, exist_ok=True)
        persistent = os.path.join(RAILWAY_DATA_PATH, LOCAL_DB_FILENAME)
        local_fallback = LOCAL_DB_FILENAME
        if not os.path.exists(persistent) and os.path.exists(local_fallback):
            import shutil
            shutil.copy2(local_fallback, persistent)
            print(f"[DB Migration] Copied ephemeral DB -> volume: {persistent}")
        print(f"[Railway Volume] Persistent database: {persistent}")
        return persistent
    print(f"[Local Development] Database: {LOCAL_DB_FILENAME}")
    return LOCAL_DB_FILENAME

DB_PATH = resolve_db_path()
DB_NAME = DB_PATH

admin_dashboard_thread = None
admin_dashboard_port_running = None
admin_dashboard_server = None
admin_dashboard_lock = threading.Lock()

def get_db_connection(timeout=30.0):
    conn = sqlite3.connect(DB_PATH, timeout=timeout, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn

def init_database():
    conn = get_db_connection()
    conn.execute("PRAGMA cache_size=10000")
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.close()

init_database()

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
EMOJI_COIN = "<:coin:1515333202787700930>"
EMOJI_LOTTERY = "<:lottery:1515378161901109381>"
EMOJI_GHOST = "<:ghost:1515378133967306823>"
EMOJI_INFO = "<:info:1515378100056100915>"
EMOJI_CLOCK = "⏳"
EMOJI_TARGET = "🎯"
EMOJI_FIRE = "🔥"
EMOJI_GIFT = "<:gift:1515886157399986297>"
EMOJI_LANG = "<:lang:1516290853658693732>"
EMOJI_SEND = "<:send:1515960860793765918>"

ROLE_SMUGGLER_ID = 1515442831202717706
ROLE_KAMIKAZE_ID = 1515444835262140516
ROLE_JOKER_ID = 1515445676975067297
GHOST_TARGET_CHANNEL_ID = 1257909845382664212

# ==========================================
# Database Initialization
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
        PRIMARY KEY (user_id, effect_type)
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS joker_targets (
        user_id INTEGER PRIMARY KEY,
        guild_id INTEGER,
        trolled_name TEXT,
        expire_time TEXT
    )''')
    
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

    # NEW TABLES FOR FEATURES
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
        ('info_text_en', "### 📋 Economy & Control Panel Manual:\n\n**Currency & Base Wallet System**\n- Every user receives **1000 BLZ** upon first entry.\n- Earn coins organically through chat activity, attaching media, and voice presence.\n\n**📊 Pricing & Earning System**\n- 1 full hour in voice (with others) = **200 BLZ**\n- Attaching media (videos/images) = **50 BLZ**\n- Message = **30 BLZ**\n- Reaction = **10 BLZ**\n\n**🎁 Items & Special Roles Guide**\n- 💥 **Flashbang:** Timeouts and voice-mutes a targeted member.\n- 🛡️ **Shield:** Intercepts and blocks incoming flashbang attacks to protect the holder.\n- ☕ **Espresso:** Grants an instant **X2** multiplier on earnings for a limited period.\n- 🎟️ **Lucky Ticket:** Chance to win a coin prize (e.g., **1200 BLZ**).\n- 👻 **Ghost:** Broadcasts an anonymous embed message to general chat.\n- 📦 **Lucky Box:** Random case with chances to award rare items, shop discounts, instant coin rewards, or special surprises.\n\n**🎮 Gaming Section**\n- Integrated web gaming portal with Blade X economy system.\n- Features Crash Game (multiplier-based betting) and 1v1 Duel System.\n- Available only during scheduled sessions: 15:00 and 21:00 UTC (60 minutes each).\n- Use the gaming button in the control panel to access the portal.\n\n**🤠 Uncle Samson System**\n- Special Lucky Box mechanic with ~**15%** appearance rate.\n- Asks an embarrassing question chosen from a list of 50 (Arabic & English).\n- Modes: Angry (1000 penalty), Normal (500 penalty), Happy (no penalty).\n- Answer acceptably to receive a random shop reward.\n\n**🎭 Shop Roles**\n- 🕵️ **The Smuggler:** 20% discount on all purchases for 45 minutes.\n- 💣 **The Kamikaze:** 3 uses of self-destruct ability (causes chaos in the server).\n- 🦹 **The Joker:** Use the `/troll` command to select a target and change their nickname to an embarrassing name for 30 minutes.\n\n**🎁 B-day Gift**\n- Control-panel button to send birthday gifts to friends.\n- Specify recipient, amount, and an optional message.\n- Minimum sending amount is **1500 BLZ** (1000 to recipient + 500 tax).", None),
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
        # New configs for features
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
    ]
    for key, v_str, v_int in default_config:
        cursor.execute("INSERT OR IGNORE INTO config (key, value_str, value_int) VALUES (?, ?, ?)", (key, v_str, v_int))
        
    conn.commit()
    conn.close()

# Add new columns if missing
try:
    conn = get_db_connection()
    cursor = conn.cursor()
    for col in ['lucky_arrow_count', 'time_freeze_count', 'advanced_shield_count', 'espresso_pro_count']:
        try:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0")
        except sqlite3.OperationalError:
            pass
    conn.commit()
    conn.close()
except Exception as e:
    print(f"[DB Migration] Some columns already exist: {e}")

init_db()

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
        "espresso_active": "☕ شربت كوب إسبريسو! حصلت على رتبة Active Barista ومضاعف نقاط X2 لمدة ساعتين.",
        "bal_msg": f"💰 رصيدك الحالي هو: **{{}} BLZ {EMOJI_COIN}**",
        "inv_msg": "💼 **حقيبتك الحالية:**\n"
                    "- 💥 فلاش: {}\n- 🛡️ دروع حماية: {}\n- ☕ كوب إسبريسو: {}\n"
                    f"- 🎰 تذاكر اليانصيب: {{}}\n- 👻 الشبح الخفي: {{}}",
        "trade_modal_title": "طلب تداول الأيتمات",
        "user_name_label": "اسم المستخدم المراد التداول معه",
        "item_name_label": "الأيتم: flash/shield/espresso/ticket/ghost",
        "trade_invalid_user": "❌ لم يتم العثور على هذا العضو في السيرفر!",
        "trade_sent_dm": "✅ تم إرسال طلب التداول إلى الخاص الخاص بالعضو بنجاح!",
        "shop_banned": "❌ أنت محظور مؤقتاً من استخدام المتجر! السبب: {}",
        "lottery_win": "🎰 **[تذكرة الحظ]:** مبروك! فزت في السحب الفوري وتضاعفت تذكرتك إلى **1200 BLZ** {EMOJI_COIN}!",
        "lottery_lose": "🎰 للأسف خسرت السحب الفوري وذهبت الـ 500 BLZ أدراج الرياح!",
        "rate_limited_generic": "⏳ رجاءً انتظر {} ثانية قبل إعادة استخدام هذه الميزة."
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
        "espresso_active": "☕ You drank an Espresso Shot! Granted Active Barista role & X2 Multiplier for 2 hours.",
        "bal_msg": f"💰 Your current balance is: **{{}} BLZ {EMOJI_COIN}**",
        "inv_msg": "💼 **Your Inventory:**\n"
                    "- 💥 Flashbang: {}\n- 🛡️ Shield: {}\n- ☕ Espresso Shot: {}\n"
                    "- 🎰 Lucky Tickets: {}\n- 👻 Ghost Whisper: {}",
        "trade_modal_title": "Item Trade Request",
        "user_name_label": "Target Username",
        "item_name_label": "Item: flash/shield/espresso/ticket/ghost",
        "trade_invalid_user": "❌ Target user not found in this guild!",
        "trade_sent_dm": "✅ Trade request successfully dispatched to target user's DMs!",
        "shop_banned": "❌ You are temporarily banned from using the shop! Reason: {}",
        "lottery_win": "🎰 **[Lucky Ticket]:** Congratulations! You won the instant draw and received **1200 BLZ** {EMOJI_COIN}!",
        "lottery_lose": "🎰 Unfortunately you lost the instant draw and the 500 BLZ is gone!",
        "rate_limited_generic": "⏳ Please wait {} seconds before using this feature again."
    }
}

def get_lang(guild_id=None):
    try:
        conn = get_db_connection()
        conn.execute("PRAGMA journal_mode=WAL")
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
        conn.execute("PRAGMA journal_mode=WAL")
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
        conn.execute("PRAGMA journal_mode=WAL")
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
        conn.execute("PRAGMA journal_mode=WAL")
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
        conn.execute("PRAGMA journal_mode=WAL")
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES (?, ?, NULL)", (key_name, value))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Config write error: {e}")

def set_config_int(key_name, value):
    try:
        conn = get_db_connection()
        conn.execute("PRAGMA journal_mode=WAL")
        cursor = conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES (?, NULL, ?)", (key_name, value))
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

async def schedule_ephemeral_cleanup(interaction, seconds=EPHEMERAL_CLEANUP_SECONDS):
    async def _delete_later():
        await asyncio.sleep(seconds)
        try:
            msg = await interaction.original_response()
            if msg and not is_protected_hub_message(msg.channel.id, msg.id):
                await msg.delete()
        except Exception:
            pass
    asyncio.create_task(_delete_later())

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
    log_channel_id = get_config_int("log_channel")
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
        conn.execute("PRAGMA journal_mode=WAL")
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        cursor.execute("UPDATE users SET balance = MAX(0, balance + ?) WHERE user_id = ?", (amount, user_id))
        # Log to history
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
    except sqlite3.OperationalError as e:
        print(f"Database error in update_balance: {e}")

def log_action(user_id, action_type, details):
    try:
        asyncio.create_task(_async_log_action(user_id, action_type, details))
    except RuntimeError:
        try:
            _write_log_to_db(user_id, action_type, details)
        except Exception as e:
            print(f"Fallback log failed: {e}")

async def _async_log_action(user_id, action_type, details):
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
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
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

    log_channel_id = get_config_int("log_channel")
    if log_channel_id:
        try:
            embed = discord.Embed(title=f"📝 [LOG - {action_type}]", color=discord.Color.dark_blue())
            embed.add_field(name="User", value=user_tag, inline=True)
            embed.add_field(name="Time (CEST)", value=now_cest, inline=True)
            embed.add_field(name="Details", value=details if len(details) <= 1000 else details[:997] + '...', inline=False)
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

async def send_temporary_dm(user, embed=None, content=None, view=None, duration=300):
    try:
        msg = await user.send(content=content, embed=embed, view=view)
        async def delayed_delete():
            await asyncio.sleep(duration)
            try: await msg.delete()
            except: pass
        BOT.loop.create_task(delayed_delete())
        return msg
    except: return None

def is_shop_banned(user_id):
    try:
        conn = get_db_connection()
        conn.execute("PRAGMA journal_mode=WAL")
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
        conn.execute("PRAGMA journal_mode=WAL")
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
        conn.execute("PRAGMA journal_mode=WAL")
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
        conn.execute("PRAGMA journal_mode=WAL")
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
    base_image_url = get_config_str("bday_gift_image")
    if not base_image_url:
        base_image_url = "https://cdn.discordapp.com/attachments/1515015394853785662/1515888443056590968/Beige_and_Grey_Modern_Minimalist_Student_ID_Card.png"
    return base_image_url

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
    """Calculate user's balance progress compared to richest user"""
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
    """Get user's next financial goal from config"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
        res = cursor.fetchone()
        bal = res[0] if res else 1000
        conn.close()
        
        # Read goals from config (stored as JSON or predefined)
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
    """Get last N balance changes for a user"""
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
            # Truncate reason
            short_reason = reason[:30] + "..." if len(reason) > 30 else reason
            lines.append(f"{emoji} `{sign}{amount}` BLZ | {short_reason}")
        
        return "\n".join(lines)
    except:
        return ""

# ==========================================
# NEW: Advanced Inventory Builder
# ==========================================

def get_expiring_warnings(user_id):
    """Check if user has effects expiring soon (within 10 minutes)"""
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
                if 0 < remaining < 600:  # Less than 10 minutes
                    minutes = int(remaining / 60)
                    warnings.append(f"⚠️ {effect_type} ينتهي خلال {minutes} دقيقة")
            except:
                pass
        return warnings
    except:
        return []

def build_advanced_inventory(user_id, guild_id=None, lang="en"):
    """Build an enhanced inventory embed with categories and quick-use buttons"""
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
    
    lang_txt = LOCALIZATION.get(lang, LOCALIZATION["en"])
    embed = discord.Embed(
        title=f"💼 {lang_txt['inv_msg'].split()[0] if lang == 'ar' else 'Inventory'} ({lang_txt['inv_msg'].split()[0] if lang == 'en' else ''})",
        color=discord.Color.blue()
    )
    embed.set_footer(text=f"💰 الرصيد: {balance} BLZ | {lang_txt['bal_msg'].format(balance) if lang == 'ar' else f'Balance: {balance} BLZ'}")
    
    # Categories
    categories = {
        "⚔️ هجومية / Offensive": [],
        "🛡️ دفاعية / Defensive": [],
        "⚡ تعزيز / Boost": [],
        "🎭 اجتماعية / Social": [],
        "👑 رتب / Roles": []
    }
    
    # Offensive
    if f > 0:
        categories["⚔️ هجومية / Offensive"].append(f"💥 Flashbang: {f}")
    if la > 0:
        categories["⚔️ هجومية / Offensive"].append(f"{EMOJI_TARGET} Lucky Arrow: {la}")
    if tf > 0:
        categories["⚔️ هجومية / Offensive"].append(f"{EMOJI_CLOCK} Time Freeze: {tf}")
    
    # Defensive
    if s > 0:
        categories["🛡️ دفاعية / Defensive"].append(f"🛡️ Shield: {s}")
    if adv_s > 0:
        categories["🛡️ دفاعية / Defensive"].append(f"🛡️ Advanced Shield: {adv_s}")
    
    # Boost
    if e > 0:
        categories["⚡ تعزيز / Boost"].append(f"☕ Espresso: {e}")
    if ep > 0:
        categories["⚡ تعزيز / Boost"].append(f"☕ Espresso Pro: {ep}")
    
    # Social
    if t > 0:
        categories["🎭 اجتماعية / Social"].append(f"🎰 Lucky Ticket: {t}")
    if g > 0:
        categories["🎭 اجتماعية / Social"].append(f"👻 Ghost: {g}")
    
    # Roles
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
    
    # Add to embed
    for category, items in categories.items():
        if items:
            embed.add_field(name=category, value="\n".join(items), inline=False)
    
    # Expiring warnings
    warnings = get_expiring_warnings(user_id)
    if warnings:
        embed.add_field(name="⚠️ تنبيهات / Warnings", value="\n".join(warnings), inline=False)
    
    if not any(categories.values()):
        embed.description = "📭 حقيبتك فارغة! / Your inventory is empty!"
    
    return embed

class InventoryActionView(discord.ui.View):
    """View with quick-use buttons for inventory items"""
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
        # Check if user has flash
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT flashbang_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        # Open flash modal
        lang_txt = self.get_txt()
        await interaction.response.send_modal(FlashbangModal(lang_txt))
    
    @discord.ui.button(emoji=EMOJI_ESPRESSO, style=discord.ButtonStyle.success, label="Espresso")
    async def espresso_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        # Check if user has espresso
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT espresso_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        # Use espresso
        await interaction.response.defer(ephemeral=True)
        lang_txt = self.get_txt()
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT espresso_count FROM users WHERE user_id=?", (self.user_id,))
            res = cursor.fetchone()
            if not res or res[0] <= 0:
                await interaction.followup.send(lang_txt["no_item"], ephemeral=True)
                conn.close()
                return
            cursor.execute("UPDATE users SET espresso_count = espresso_count - 1 WHERE user_id=?", (self.user_id,))
            expire = (datetime.now(timezone.utc) + timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S')
            cursor.execute(
                "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'espresso', ?)",
                (self.user_id, self.guild_id, expire)
            )
            conn.commit()
            conn.close()
            log_action(self.user_id, "USE_ESPRESSO", "Used Espresso from inventory")
        try:
            guild = interaction.guild or BOT.get_guild(self.guild_id)
            if guild:
                role = discord.utils.get(guild.roles, name="Active Barista")
                if not role:
                    role = await guild.create_role(name="Active Barista", color=discord.Color.brown())
                member = guild.get_member(self.user_id)
                if member:
                    await member.add_roles(role)
        except:
            pass
        await interaction.followup.send(lang_txt["espresso_active"], ephemeral=True)
    
    @discord.ui.button(emoji=EMOJI_LOTTERY, style=discord.ButtonStyle.primary, label="Ticket")
    async def ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا الزر ليس لك!", ephemeral=True)
            return
        # Check if user has ticket
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT ticket_count FROM users WHERE user_id=?", (self.user_id,))
        res = cursor.fetchone()
        conn.close()
        if not res or res[0] <= 0:
            await interaction.response.send_message(self.get_txt()["no_item"], ephemeral=True)
            return
        # Delegate to existing lottery logic
        await interaction.response.defer(ephemeral=True)
        # Reuse lottery logic from ControlPanelView
        try:
            # Create a fake interaction wrapper
            class FakeInteraction:
                def __init__(self, user, guild, response):
                    self.user = user
                    self.guild = guild
                    self.response = response
                    self.id = user.id
                async def send(self, *args, **kwargs):
                    pass
            # We'll just run the ticket logic directly
            from discord import Interaction
            # Create a proper interaction context
            # For simplicity, we call the existing logic via a helper
            await use_ticket_logic(interaction)
        except Exception as e:
            await interaction.followup.send(f"❌ حدث خطأ: {e}", ephemeral=True)
    
    @discord.ui.button(emoji=EMOJI_GHOST, style=discord.ButtonStyle.secondary, label="Ghost")
    async def ghost_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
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

# Helper for ticket logic
async def use_ticket_logic(interaction):
    # Rate limit
    if not check_cooldown(interaction.user.id, 'lottery', 10):
        await interaction.followup.send(
            LOCALIZATION[get_lang(interaction.guild_id)]['rate_limited_generic'].format(10),
            ephemeral=True
        )
        return
    lang_txt = LOCALIZATION[get_lang(interaction.guild_id)]
    win_percent = get_config_int('lottery_win_percent') or 50
    if win_percent < 0 or win_percent > 100:
        win_percent = 50
    WIN_GIF = 'https://media.discordapp.net/attachments/1515015394853785662/1517930572599787540/win1200blz.gif'
    LOSE_GIF = 'https://media.discordapp.net/attachments/1515015394853785662/1517930573023154318/Loseurticket.gif'
    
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
            cursor.execute("UPDATE users SET balance = balance + 1200 WHERE user_id=?", (interaction.user.id,))
        conn.commit()
        conn.close()
    
    first_embed = discord.Embed(
        title="🎰 Spinning the wheel...",
        description="Good luck! The result will appear in a few seconds.\nجاري السحب... ستظهر النتيجة خلال لحظات.",
        color=discord.Color.gold(),
    )
    first_embed.set_image(url=WIN_GIF if win else LOSE_GIF)
    await interaction.followup.send(embed=first_embed, ephemeral=True)
    await asyncio.sleep(8.5)
    
    if win:
        try: log_action(interaction.user.id, "LOTTERY_WIN", f"فاز في السحب الفوري وحصل على 1200 BLZ")
        except: pass
        result_embed = discord.Embed(
            title="🎉 JACKPOT! You won 1200 BLZ!",
            description=lang_txt.get('lottery_win', "🎰 Congratulations! You won **1200 BLZ**!"),
            color=discord.Color.green(),
        )
    else:
        try: log_action(interaction.user.id, "LOTTERY_LOSE", f"خسر في السحب الفوري")
        except: pass
        result_embed = discord.Embed(
            title="💸 No luck this time",
            description=lang_txt.get('lottery_lose', "🎰 You didn't win this time. Better luck next spin!"),
            color=discord.Color.red(),
        )
    result_msg = await interaction.followup.send(embed=result_embed, ephemeral=True)
    
    async def _delete_lottery_messages():
        await asyncio.sleep(15)
        try:
            spin_msg = await interaction.original_response()
            if spin_msg and not is_protected_hub_message(spin_msg.channel.id, spin_msg.id):
                await spin_msg.delete()
        except: pass
        try:
            if result_msg and not is_protected_hub_message(result_msg.channel.id, result_msg.id):
                await result_msg.delete()
        except: pass
    asyncio.create_task(_delete_lottery_messages())

# ==========================================
# NEW: Lucky Arrow - Offensive Item
# ==========================================

async def use_lucky_arrow(interaction: discord.Interaction, target: discord.Member):
    """Execute Lucky Arrow usage"""
    user = interaction.user
    if target.id == user.id:
        await interaction.response.send_message("❌ لا يمكنك استهداف نفسك!", ephemeral=True)
        return
    
    # Check if target is admin or has high role protection
    if target.guild_permissions.administrator:
        await interaction.response.send_message("❌ لا يمكنك استهداف الإدارة!", ephemeral=True)
        return
    
    # Check target balance (don't target poor users)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (target.id,))
    res = cursor.fetchone()
    target_bal = res[0] if res else 0
    if target_bal < 100:
        conn.close()
        await interaction.response.send_message(f"❌ {target.mention} لديه رصيد منخفض جداً ({target_bal} BLZ)! لا يمكن استهدافه.", ephemeral=True)
        return
    
    # Check user has arrows
    cursor.execute("SELECT lucky_arrow_count FROM users WHERE user_id=?", (user.id,))
    res = cursor.fetchone()
    if not res or res[0] <= 0:
        conn.close()
        await interaction.response.send_message("❌ ليس لديك أسهم حظ!", ephemeral=True)
        return
    
    # Cooldown check (5 minutes)
    if not check_cooldown(user.id, 'lucky_arrow', 300):
        conn.close()
        await interaction.response.send_message("⏳ انتظر 5 دقائق بين كل استخدام!", ephemeral=True)
        return
    
    # Deduct arrow
    cursor.execute("UPDATE users SET lucky_arrow_count = lucky_arrow_count - 1 WHERE user_id=?", (user.id,))
    
    # Calculate steal amount (100-500)
    steal_amount = random.randint(100, 500)
    if steal_amount > target_bal:
        steal_amount = max(50, target_bal // 2)
    
    # Transfer from target to user
    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (steal_amount, target.id))
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (steal_amount, user.id))
    
    # Log
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user.id,))
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target.id,))
    
    conn.commit()
    conn.close()
    
    log_action(user.id, "LUCKY_ARROW", f"استخدم سهم حظ على {target.name} وسحب {steal_amount} BLZ")
    log_action(target.id, "LUCKY_ARROW_VICTIM", f"تم استهدافه بسهم حظ من {user.name} وخصم {steal_amount} BLZ")
    
    # Record for balance history
    update_balance(user.id, 0, f"Arrow steal from {target.name}")  # Just for history tracking
    
    embed = discord.Embed(
        title=f"{EMOJI_TARGET} سهم الحظ!",
        description=f"{user.mention} استخدم سهم الحظ على {target.mention} وسحب **{steal_amount} BLZ**!",
        color=discord.Color.gold()
    )
    await interaction.response.send_message(embed=embed)

@BOT.tree.command(name="arrow", description="استخدم سهم الحظ على عضو آخر")
@app_commands.describe(target="العضو المستهدف")
async def slash_arrow(interaction: discord.Interaction, target: discord.Member):
    await interaction.response.defer(ephemeral=False)
    await use_lucky_arrow(interaction, target)

@BOT.command(name="arrow")
@commands.guild_only()
async def text_arrow(ctx, target: discord.Member):
    await use_lucky_arrow(ctx, target)

# ==========================================
# NEW: Time Freeze - Utility Item
# ==========================================

_time_freeze_cache = {}
_time_freeze_cache_time = {}

def is_time_frozen(user_id):
    """Check if user is time frozen (cached)"""
    # Check cache with 10 second TTL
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
    """Apply time freeze on target"""
    user = interaction.user
    if target.id == user.id:
        await interaction.response.send_message("❌ لا يمكنك تجميد نفسك!", ephemeral=True)
        return
    
    # Check if user has time freeze
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT time_freeze_count FROM users WHERE user_id=?", (user.id,))
    res = cursor.fetchone()
    if not res or res[0] <= 0:
        conn.close()
        await interaction.response.send_message("❌ ليس لديك Time Freeze!", ephemeral=True)
        return
    
    # Check if target already frozen
    if is_time_frozen(target.id):
        conn.close()
        await interaction.response.send_message(f"❌ {target.mention} مجمد بالفعل!", ephemeral=True)
        return
    
    # Deduct freeze
    cursor.execute("UPDATE users SET time_freeze_count = time_freeze_count - 1 WHERE user_id=?", (user.id,))
    
    # Add effect (15 minutes)
    expire = (datetime.now(timezone.utc) + timedelta(minutes=15)).strftime('%Y-%m-%d %H:%M:%S')
    cursor.execute(
        "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'frozen', ?)",
        (target.id, interaction.guild.id, expire)
    )
    conn.commit()
    conn.close()
    
    # Clear cache
    _time_freeze_cache[target.id] = True
    _time_freeze_cache_time[target.id] = time.time()
    
    log_action(user.id, "TIME_FREEZE", f"جمد {target.name} لمدة 15 دقيقة")
    
    embed = discord.Embed(
        title=f"{EMOJI_CLOCK} تم تجميد الوقت!",
        description=f"{user.mention} جمد {target.mention} لمدة 15 دقيقة! لن يكسب أي عملات خلال هذه الفترة.",
        color=discord.Color.purple()
    )
    await interaction.response.send_message(embed=embed)

@BOT.tree.command(name="freeze", description="جمد عضو لمدة 15 دقيقة (يمنع كسب العملات)")
@app_commands.describe(target="العضو المستهدف")
async def slash_freeze(interaction: discord.Interaction, target: discord.Member):
    await interaction.response.defer(ephemeral=False)
    await apply_time_freeze(interaction, target)

@BOT.command(name="freeze")
@commands.guild_only()
async def text_freeze(ctx, target: discord.Member):
    await apply_time_freeze(ctx, target)

# ==========================================
# NEW: Gift Shield
# ==========================================

async def gift_shield(interaction: discord.Interaction, target: discord.Member, shield_type: str = "normal"):
    """Gift a shield (normal or advanced) to another member"""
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
    
    # Cooldown for gifting (10 minutes)
    if not check_cooldown(user.id, 'gift_shield', 600):
        conn.close()
        await interaction.response.send_message("⏳ انتظر 10 دقائق بين كل إهداء!", ephemeral=True)
        return
    
    cursor.execute(f"UPDATE users SET {col} = {col} - 1 WHERE user_id=?", (user.id,))
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target.id,))
    cursor.execute(f"UPDATE users SET {col} = {col} + 1 WHERE user_id=?", (target.id,))
    conn.commit()
    conn.close()
    
    log_action(user.id, "GIFT_SHIELD", f"أهدى {display} إلى {target.name}")
    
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
    
    # Also ensure user has role
    role = interaction.guild.get_role(ROLE_KAMIKAZE_ID)
    if role:
        try:
            await interaction.user.add_roles(role)
        except:
            pass
    
    log_action(interaction.user.id, "BUY_KAMIKAZE", f"اشترى {quantity} استخدام Kamikaze")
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
                "• ☕ **الإسبريسو (Espresso):** مضاعف X2 لمدة ساعتين.\n"
                "• ☕ **الإسبريسو برو (Espresso Pro):** مضاعف X3 لمدة 30 دقيقة.\n"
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
                "• ☕ **Espresso:** X2 multiplier for 2 hours.\n"
                "• ☕ **Espresso Pro:** X3 multiplier for 30 minutes.\n"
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

# ==========================================
# Trade Views and Modals
# ==========================================

class TradeResponseView(discord.ui.View):
    def __init__(self, sender_id, receiver_id, db_column, item_display, quantity=1):
        super().__init__(timeout=300)
        self.sender_id = sender_id
        self.receiver_id = receiver_id
        self.db_column = db_column
        self.item_display = item_display
        self.quantity = quantity

    @discord.ui.button(label="✅ قبول / Accept", style=discord.ButtonStyle.success)
    async def accept_trade(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(f"SELECT {self.db_column} FROM users WHERE user_id=?", (self.sender_id,))
            res = cursor.fetchone()
            
            if not res or res[0] < self.quantity:
                await interaction.response.send_message(
                    f"❌ المرسل لم يعد يملك {self.quantity}x من هذا الأيتم! (لديه: {res[0] if res else 0})",
                    ephemeral=True,
                )
                conn.close()
                self.stop()
                return
                
            cursor.execute(f"UPDATE users SET {self.db_column} = {self.db_column} - ? WHERE user_id=?", (self.quantity, self.sender_id))
            cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (self.receiver_id,))
            cursor.execute(f"UPDATE users SET {self.db_column} = {self.db_column} + ? WHERE user_id=?", (self.quantity, self.receiver_id))
            conn.commit()
            conn.close()
            
        log_action(self.sender_id, "TRADE_SUCCESS", f"نقل {self.quantity}x {self.item_display} إلى {self.receiver_id}")
        await interaction.response.send_message(f"🤝 تم قبول طلب التداول! تم نقل **{self.quantity}x {self.item_display}** إليك!", ephemeral=True)
        self.stop()

    @discord.ui.button(label="❌ رفض / Decline", style=discord.ButtonStyle.danger)
    async def decline_trade(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("❌ لقد رفضت طلب التداول.", ephemeral=True)
        self.stop()

class TradeModal(discord.ui.Modal):
    def __init__(self, lang_txt):
        super().__init__(title=lang_txt["trade_modal_title"])
        self.lang_txt = lang_txt
        self.username_input = discord.ui.TextInput(label=lang_txt["user_name_label"], required=True)
        self.item_input = discord.ui.TextInput(label=lang_txt["item_name_label"], required=True)
        self.qty_input = discord.ui.TextInput(label="Quantity / الكمية", default="1", max_length=3, required=True)
        self.add_item(self.username_input)
        self.add_item(self.item_input)
        self.add_item(self.qty_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        try:
            quantity = int(self.qty_input.value.strip())
            if quantity < 1 or quantity > 99:
                raise ValueError
        except ValueError:
            await interaction.followup.send("❌ أدخل كمية صحيحة بين 1 و 99.", ephemeral=True)
            await schedule_ephemeral_cleanup(interaction)
            return
        await execute_trade_request(
            interaction,
            self.username_input.value.strip(),
            self.item_input.value.strip(),
            quantity,
            self.lang_txt,
        )

async def execute_trade_request(interaction, target_username, item_choice, quantity, lang_txt):
    target_member = discord.utils.find(
        lambda m: m.name.lower() == target_username.lower() or m.display_name.lower() == target_username.lower(),
        interaction.guild.members,
    )
    if not target_member:
        await interaction.followup.send(lang_txt["trade_invalid_user"], ephemeral=True)
        await schedule_ephemeral_cleanup(interaction)
        return

    db_col = resolve_trade_column(item_choice)
    if not db_col:
        await interaction.followup.send("❌ اسم الأيتم غير صحيح!", ephemeral=True)
        await schedule_ephemeral_cleanup(interaction)
        return

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"SELECT {db_col} FROM users WHERE user_id=?", (interaction.user.id,))
    res = cursor.fetchone()
    conn.close()

    owned = res[0] if res else 0
    if owned < quantity:
        await interaction.followup.send(
            f"❌ {lang_txt['no_item']} (لديك **{owned}**، تحتاج **{quantity}**.)",
            ephemeral=True,
        )
        await schedule_ephemeral_cleanup(interaction)
        return

    embed = discord.Embed(
        title="🤝 طلب تداول جديد / New Trade Request",
        description=(
            f"📩 وصلك طلب تداول من **{interaction.user.name}**\n"
            f"يرغب في إعطائك: **{quantity}x {item_choice}**\n\n"
            f"لديك 5 دقائق للموافقة أو الرفض."
        ),
        color=discord.Color.blue(),
    )
    view = TradeResponseView(interaction.user.id, target_member.id, db_col, item_choice, quantity)

    dm_sent = await send_temporary_dm(target_member, embed=embed, view=view, duration=300)
    if dm_sent:
        log_action(interaction.user.id, "TRADE_REQUEST", f"طلب تداول {quantity}x {item_choice} إلى {target_member.name}")
        await interaction.followup.send(lang_txt["trade_sent_dm"], ephemeral=True)
    else:
        await interaction.followup.send("❌ فشل إرسال رسالة خاصة لهذا العضو!", ephemeral=True)
    await schedule_ephemeral_cleanup(interaction)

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
        econ_ban = is_economy_banned(interaction.user.id)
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
                conn.execute("PRAGMA journal_mode=WAL")
                cursor = conn.cursor()
                cursor.execute("SELECT flashbang_count FROM users WHERE user_id=?", (interaction.user.id,))
                user_res = cursor.fetchone()
                
                if not user_res or user_res[0] <= 0:
                    await interaction.followup.send(self.lang_txt["no_item"], ephemeral=True)
                    await asyncio.sleep(15)
                    try:
                        await interaction.delete_original_response()
                    except Exception:
                        pass
                    conn.close()
                    return
                    
                # Check for shields (normal first, then advanced)
                cursor.execute("SELECT shield_count, advanced_shield_count FROM users WHERE user_id=?", (target_member.id,))
                target_res = cursor.fetchone()
                cursor.execute("UPDATE users SET flashbang_count = flashbang_count - 1 WHERE user_id=?", (interaction.user.id,))
                
                shield_used = False
                if target_res:
                    # Check advanced shield first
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
                        log_action(interaction.user.id, "FLASH_SHIELDED", f"فلاش على {target_member.name} تم صده بـ {shield_type}")
                    except: pass
                    await interaction.channel.send(f"{target_member.mention} 🛡️ تم صد الفلاش بواسطة {shield_type}!")
                    # Send DM to target about shield usage
                    try:
                        await target_member.send(f"🛡️ تم استخدام {shield_type} لصد هجمة فلاش من {interaction.user.name}!")
                    except:
                        pass
                    return

                expire = (datetime.now(timezone.utc) + timedelta(minutes=2)).strftime('%Y-%m-%d %H:%M:%S')
                cursor.execute("INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'flashbang', ?)",
                               (target_member.id, interaction.guild.id, expire))
                conn.commit()
                conn.close()
            except sqlite3.OperationalError:
                await interaction.followup.send("❌ خطأ في قاعدة البيانات!", ephemeral=True)
                await asyncio.sleep(15)
                try:
                    await interaction.delete_original_response()
                except Exception:
                    pass
                return

        try:
            log_action(interaction.user.id, "USE_FLASHBANG", f"فلاش {target_member.name}")
        except: pass
        
        try:
            if target_member.voice:
                await target_member.edit(mute=True)
            await interaction.channel.send(self.lang_txt["flash_success"].format(target_member.mention))
        except Exception as e:
            print(f"[ERROR] Flashbang mute failed: {e}")
            await interaction.channel.send(f"💥 {target_member.mention} تم فلشه!")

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
                    await interaction.delete_original_response()
                except Exception:
                    pass
                conn.close()
                return
            cursor.execute("UPDATE users SET ghost_count = ghost_count - 1 WHERE user_id=?", (interaction.user.id,))
            conn.commit()
            conn.close()

        log_action(interaction.user.id, "USE_GHOST", "أرسل رسالة مجهولة")
        
        # Get alias
        try:
            names_str = get_config_str('joker_preset_names')
            names = json.loads(names_str) if names_str else ["Ghost", "Shadow", "Mystery"]
            alias = random.choice(names)
        except:
            alias = "Ghost"
        
        embed = discord.Embed(
            title=f"👻 {alias} يهمس...",
            description=f"```\n{self.msg_input.value}\n```",
            color=discord.Color.dark_gray()
        )
        
        if self.media_input.value:
            embed.set_image(url=self.media_input.value)
        
        # Get target channel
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
            # Add anonymous reactions
            try:
                await msg.add_reaction("👍")
                await msg.add_reaction("😂")
                await msg.add_reaction("😱")
            except:
                pass
        else:
            await interaction.channel.send(embed=embed)
            
        await interaction.followup.send("✅ تم إرسال همستك الشبحية!", ephemeral=True)
        await asyncio.sleep(15)
        try:
            await interaction.delete_original_response()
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
            if amount < 1500:
                await interaction.followup.send("❌ الحد الأدنى 1500 BLZ!", ephemeral=True)
                return
        except ValueError:
            await interaction.followup.send("❌ المبلغ غير صحيح!", ephemeral=True)
            return
        
        total_cost = amount + 500
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        bal = res[0] if res else 1000
        
        if bal < total_cost:
            await interaction.followup.send(f"❌ تحتاج {total_cost} BLZ!", ephemeral=True)
            conn.close()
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
        
        recipient_amount = amount - 500
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target_member.id,))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (recipient_amount, target_member.id))
        conn.commit()
        conn.close()
        
        gift_image_url = await create_birthday_gift_image(target_member, amount, self.message_input.value)
        embed = discord.Embed(
            title="🎁 B-day Gift!",
            description=f"{interaction.user.mention} أرسل هدية بقيمة **{recipient_amount} BLZ**!",
            color=discord.Color.pink()
        )
        if gift_image_url:
            embed.set_image(url=gift_image_url)
        if self.message_input.value:
            embed.add_field(name="رسالة", value=self.message_input.value, inline=False)
        
        try:
            await target_member.send(embed=embed)
            await interaction.followup.send(f"✅ تم إرسال الهدية إلى {target_member.mention}!", ephemeral=True)
            log_action(interaction.user.id, "BDAY_GIFT", f"هدية {amount} BLZ إلى {target_member.name}")
        except discord.Forbidden:
            await interaction.followup.send("✅ تم التحويل لكن المستلم لا يقبل DM!", ephemeral=True)
        await schedule_ephemeral_cleanup(interaction)

# ==========================================
# Uncle Shamshon Views and Modals
# ==========================================

class UncleShamshonAnswerView(discord.ui.View):
    def __init__(self, user_id, mood, question_ar, question_en):
        super().__init__(timeout=180)
        self.user_id = user_id
        self.mood = mood
        self.question_ar = question_ar
        self.question_en = question_en

    @discord.ui.button(label="💬 الرد / Answer", style=discord.ButtonStyle.primary)
    async def answer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        log_action(self.user_id, "UNCLE_SHAMSHON_ANSWER", f"رد على سؤال العم شمشون")
        await interaction.response.send_modal(UncleShamshonAnswerModal(self.user_id, self.mood, self.question_ar, self.question_en))
        self.stop()

    @discord.ui.button(label="❌ إلغاء / Cancel", style=discord.ButtonStyle.danger)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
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
            log_action(self.user_id, "UNCLE_SHAMSHON_CANCEL", f"إلغاء - خصم {penalty}")
        else:
            await interaction.followup.send("✅ تم الإلغاء بدون خصم!", ephemeral=True)
        self.stop()

    @discord.ui.button(label="🔙 عودة / Back", style=discord.ButtonStyle.secondary)
    async def go_back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("❌ تم إلغاء الإلغاء.", ephemeral=True)
        self.stop()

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
        log_action(self.user_id, "UNCLE_SHAMSHON_SUBMIT", f"الإجابة: {self.answer_input.value}")
        
        embed = discord.Embed(
            title="🎭 العم شمشون يفكر...",
            description=f"إجابتك: {self.answer_input.value}\n\nالعم يقرر...",
            color=discord.Color.orange()
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        await asyncio.sleep(2)
        
        if self.mood == "happy":
            decision = random.choices(["excellent", "acceptable"], weights=[90, 10])[0]
        elif self.mood == "normal":
            decision = random.choices(["excellent", "acceptable", "rejected"], weights=[60, 30, 10])[0]
        else:
            decision = random.choices(["excellent", "acceptable", "rejected"], weights=[40, 40, 20])[0]
        
        if decision == "excellent":
            won_item = random.choice(["flashbang_count", "shield_count", "espresso_count", "ticket_count", "ghost_count"])
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(f"UPDATE users SET {won_item} = {won_item} + 1 WHERE user_id=?", (self.user_id,))
            conn.commit()
            conn.close()
            result_msg = f"🎉 إجابة ممتازة! حصلت على **{won_item.replace('_count', '')}**!"
            log_action(self.user_id, "UNCLE_SHAMSHON_EXCELLENT", f"إجابة ممتازة - حصل على {won_item}")
        elif decision == "acceptable":
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET balance = balance - 500 WHERE user_id=?", (self.user_id,))
            won_item = random.choice(["flashbang_count", "shield_count", "espresso_count", "ticket_count", "ghost_count"])
            cursor.execute(f"UPDATE users SET {won_item} = {won_item} + 1 WHERE user_id=?", (self.user_id,))
            conn.commit()
            conn.close()
            result_msg = f"😐 إجابة مقبولة! خصم 500 BLZ وحصلت على **{won_item.replace('_count', '')}**!"
            log_action(self.user_id, "UNCLE_SHAMSHON_ACCEPTABLE", f"إجابة مقبولة - خصم 500")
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
            log_action(self.user_id, "UNCLE_SHAMSHON_REJECTED", f"إجابة مرفوضة - خصم {penalty}")
        
        result_embed = discord.Embed(
            title="🎭 قرار العم شمشون",
            description=result_msg,
            color=discord.Color.gold()
        )
        await interaction.followup.send(embed=result_embed, ephemeral=True)
        await schedule_ephemeral_cleanup(interaction)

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
        econ_ban = is_economy_banned(interaction.user.id)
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
            await interaction.followup.send(f"❌ تحتاج {total_deduction} BLZ (المبلغ + ضريبة {tax})!", ephemeral=True)
            conn.close()
            return
        
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (total_deduction, interaction.user.id))
        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (target_member.id,))
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, target_member.id))
        conn.commit()
        conn.close()
        
        try:
            embed = discord.Embed(
                title="💸 حوالة جديدة!",
                description=f"استلمت {amount} BLZ من {interaction.user.mention}",
                color=discord.Color.green()
            )
            embed.add_field(name="السبب", value=self.reason_input.value, inline=False)
            await target_member.send(embed=embed)
            await interaction.followup.send(f"✅ تم تحويل {amount} BLZ إلى {target_member.mention}!", ephemeral=True)
            log_action(interaction.user.id, "TRANSFER_COINS", f"حول {amount} BLZ إلى {target_member.name}")
        except discord.Forbidden:
            await interaction.followup.send(f"✅ تم التحويل لكن المستلم لا يقبل DM!", ephemeral=True)
        await schedule_ephemeral_cleanup(interaction)

# ==========================================
# Shop System (Enhanced with Daily Offer, Limits, Confirm)
# ==========================================

# --- Daily Offer Helpers ---

def get_daily_offer():
    """Get current daily offer item and discount"""
    try:
        item = get_config_str('daily_offer_item')
        discount = get_config_int('daily_offer_discount')
        expiry = get_config_str('daily_offer_expiry')
        if item and discount > 0:
            # Check if expired
            now = datetime.now(timezone.utc).strftime('%Y-%m-%d')
            if expiry and expiry >= now:
                return item, discount
        return None, 0
    except:
        return None, 0

def update_daily_offer():
    """Auto-update daily offer - called daily"""
    try:
        # List of items that can be offered
        items = ['flashbang', 'shield', 'espresso', 'ticket', 'ghost', 'lucky_arrow', 'time_freeze', 'advanced_shield']
        item = random.choice(items)
        discount = random.choice([15, 20, 25, 30, 35, 40, 50])
        set_config_str('daily_offer_item', item)
        set_config_int('daily_offer_discount', discount)
        now = datetime.now(timezone.utc)
        # Expiry at end of day
        expiry = now.replace(hour=23, minute=59, second=59).strftime('%Y-%m-%d')
        set_config_str('daily_offer_expiry', expiry)
        print(f"[Daily Offer] New offer: {item} @ {discount}% off")
    except Exception as e:
        print(f"[Daily Offer] Error: {e}")

# --- Daily Limit Helpers ---

def get_daily_limit(item_type):
    """Get daily purchase limit for an item"""
    return get_config_int(f'daily_limit_{item_type}') or 5

def check_daily_purchase_limit(user_id, item_type, quantity=1):
    """Check if user has reached daily limit for an item"""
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
            return True, 0  # No limit set yet
        
        purchased, last_date = res
        if last_date != today:
            return True, 0  # Reset daily
        
        limit = get_daily_limit(item_type)
        return (purchased + quantity) <= limit, purchased
    except:
        return True, 0

def record_daily_purchase(user_id, item_type, quantity=1):
    """Record a daily purchase"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        cursor.execute(
            "INSERT INTO user_daily_limits (user_id, item_type, purchased_today, last_purchase_date) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(user_id, item_type) DO UPDATE SET "
            "purchased_today = purchased_today + ?, last_purchase_date = ?",
            (user_id, item_type, quantity, today, quantity, today)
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
        self.confirmed = True
        self.stop()
        # Execute purchase
        await process_shop_purchase_execute(interaction, self.item, self.quantity, self.lang_txt)

    @discord.ui.button(label="❌ إلغاء / Cancel", style=discord.ButtonStyle.danger)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ هذا ليس لك!", ephemeral=True)
            return
        await interaction.response.send_message("❌ تم إلغاء الشراء.", ephemeral=True)
        self.stop()

async def process_shop_purchase_execute(interaction, item, quantity, lang_txt):
    """Execute the actual purchase after confirmation"""
    unit_price = get_price(item)
    total_price = unit_price * quantity
    
    # Check daily limit
    can_purchase, purchased = check_daily_purchase_limit(interaction.user.id, item, quantity)
    if not can_purchase:
        await interaction.followup.send(f"❌ لقد تجاوزت الحد اليومي لـ {item}! (الحد: {get_daily_limit(item)})", ephemeral=True)
        return
    
    async with db_lock:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        bal = res[0] if res else 1000
        
        if bal < total_price:
            await interaction.followup.send(lang_txt["no_money"].format(total_price), ephemeral=True)
            conn.close()
            return
        
        cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (total_price, interaction.user.id))
        msg = None
        
        # Apply daily offer discount if applicable
        offer_item, offer_discount = get_daily_offer()
        if offer_item == item and offer_discount > 0:
            # Discount already applied in price calculation
            pass
        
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
            expire = (datetime.now(timezone.utc) + timedelta(hours=4)).strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute(
                "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'joker', ?)",
                (interaction.user.id, interaction.guild.id, expire),
            )
            cursor.execute("UPDATE users SET joker_trolls = 3 WHERE user_id=?", (interaction.user.id,))
            try:
                r = interaction.guild.get_role(ROLE_JOKER_ID)
                if r:
                    await interaction.user.add_roles(r)
            except Exception:
                pass
            msg = "🦹 تم شراء رتبة الجوكر لمدة 4 ساعات!"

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
        
        # Record daily purchase
        record_daily_purchase(interaction.user.id, item, quantity)
        
        conn.commit()
        conn.close()
    
    log_action(interaction.user.id, "BUY_SHOP", f"اشترى {quantity}x {item} بمبلغ {total_price}")
    await record_purchase(interaction.user.id, total_price, item)
    await check_and_update_buyer_role(interaction.user)
    
    if msg:
        await interaction.followup.send(msg, ephemeral=True)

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
        
        # Check daily limit first
        can_purchase, purchased = check_daily_purchase_limit(interaction.user.id, self.item_key, quantity)
        if not can_purchase:
            await interaction.response.send_message(
                f"❌ لقد تجاوزت الحد اليومي لـ {self.item_key}! (الحد: {get_daily_limit(self.item_key)})",
                ephemeral=True
            )
            return
        
        total_price = self.unit_price * quantity
        
        # Get user balance
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        balance = res[0] if res else 1000
        conn.close()
        
        # Show confirmation view
        embed = discord.Embed(
            title="🛒 تأكيد الشراء / Confirm Purchase",
            description=f"**الأيتم / Item:** {self.item_display}\n**الكمية / Quantity:** {quantity}\n**السعر الإجمالي / Total:** {total_price} BLZ\n**رصيدك بعد الشراء:** {balance - total_price} BLZ",
            color=discord.Color.blue()
        )
        view = ConfirmPurchaseView(interaction.user.id, self.item_key, quantity, total_price, self.lang_txt)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

class ShopDropdown(discord.ui.Select):
    def __init__(self, lang_txt):
        self.lang_txt = lang_txt
        options = []
        
        # Get daily offer
        offer_item, offer_discount = get_daily_offer()
        
        # Define shop items with display info
        shop_items = [
            ("flashbang", "💥 Flashbang", get_price('flashbang')),
            ("shield", "🛡️ Shield", get_price('shield')),
            ("espresso_basic", "☕ Espresso Basic", get_price('espresso_basic')),
            ("espresso_pro", "☕ Espresso Pro", get_price('espresso_pro')),
            ("ticket", "🎰 Lucky Ticket", get_price('ticket')),
            ("ghost", "👻 Ghost", get_price('ghost')),
            ("lucky_arrow", f"{EMOJI_TARGET} Lucky Arrow", get_price('lucky_arrow')),
            ("time_freeze", f"{EMOJI_CLOCK} Time Freeze", get_price('time_freeze')),
            ("advanced_shield", "🛡️ Advanced Shield", get_price('advanced_shield')),
            ("smuggle_role", "🕵️ Smuggler Role [45m]", get_price('smuggle_role')),
            ("kamikaze_role", "💣 Kamikaze Role [1 Use]", get_price('kamikaze_role')),
            ("joker_role", "🦹 Joker Role [4h]", get_price('joker_role')),
        ]
        
        # Get top sold items
        top_sold = get_top_sold_items()
        
        for item_key, display_name, price in shop_items:
            label = display_name
            emoji = None
            
            # Extract emoji from display name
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
            
            # Check if daily offer
            if item_key == offer_item:
                price = int(price * (1 - offer_discount / 100))
                label = f"🔥 {display_name} ({offer_discount}% OFF!)"
            
            # Check if top sold
            if item_key in top_sold:
                label = f"{EMOJI_FIRE} {label}"
            
            options.append(
                discord.SelectOption(
                    label=f"{label} - {price} BLZ",
                    value=item_key,
                    emoji=emoji
                )
            )
        
        super().__init__(placeholder="اختر أيتم أو رتبة للشراء...", options=options[:25])  # Max 25 options

    async def callback(self, interaction: discord.Interaction):
        ban_reason = is_shop_banned(interaction.user.id)
        if ban_reason:
            await interaction.response.send_message(self.lang_txt["shop_banned"].format(ban_reason), ephemeral=True)
            return
        econ_ban = is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.response.send_message(f"❌ محظور اقتصادياً: {econ_ban}", ephemeral=True)
            return
        
        item = self.values[0]
        if item in ROLE_SHOP_ITEMS:
            # For roles, show confirmation directly
            price = get_price(item)
            await interaction.response.defer(ephemeral=True)
            view = ConfirmPurchaseView(interaction.user.id, item, 1, price, self.lang_txt)
            embed = discord.Embed(
                title="🛒 تأكيد الشراء / Confirm Purchase",
                description=f"**الرتبة / Role:** {item}\n**السعر / Price:** {price} BLZ",
                color=discord.Color.blue()
            )
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        else:
            # For items, open quantity modal with price
            unit_price = get_price(item)
            await interaction.response.send_modal(ShopQuantityModal(item, unit_price, self.lang_txt))

def get_top_sold_items(limit=3):
    """Get top sold items from logs_history"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # Count purchases from last 30 days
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
            # Extract item name from details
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
        set_config_str('info_text_ar', self.ar.value)
        set_config_str('info_text_en', self.en.value)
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
            set_config_str('info_text_ar', self.input.value)
        else:
            set_config_str('info_text_en', self.input.value)
        await interaction.response.send_message("✅ تم حفظ التعديل!", ephemeral=True)

# ==========================================
# Control Panel View (Main Hub)
# ==========================================

class ControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    def get_txt(self, interaction):
        return LOCALIZATION[get_lang(interaction.guild_id)]

    @discord.ui.button(emoji=EMOJI_SHOP, style=discord.ButtonStyle.secondary, custom_id="cp_shop", row=0)
    async def shop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        lang_txt = self.get_txt(interaction)
        view = discord.ui.View()
        view.add_item(ShopDropdown(lang_txt))
        await interaction.response.send_message(f"🛒 **المتجر / Shop**\n{EMOJI_COIN} استخدم القائمة للشراء:", view=view, ephemeral=True)

    @discord.ui.button(emoji=EMOJI_CASE, style=discord.ButtonStyle.secondary, custom_id="cp_case", row=0)
    async def case_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        if not check_cooldown(interaction.user.id, 'case', 2):
            await interaction.followup.send(self.get_txt(interaction)['rate_limited_generic'].format(2), ephemeral=True)
            return
        
        ban_reason = is_shop_banned(interaction.user.id)
        if ban_reason:
            await interaction.followup.send(self.get_txt(interaction)["shop_banned"].format(ban_reason), ephemeral=True)
            return
        econ_ban = is_economy_banned(interaction.user.id)
        if econ_ban:
            await interaction.followup.send(f"❌ محظور اقتصادياً: {econ_ban}", ephemeral=True)
            return
        
        lang_txt = self.get_txt(interaction)
        price = get_price("case")
        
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
        
        await interaction.followup.send("🎲 جاري فتح الصندوق...", ephemeral=True)
        await asyncio.sleep(1.5)
        
        rand = random.randint(1, 100)
        c1 = get_config_int("lucky_common")
        c2 = c1 + get_config_int("lucky_rare")
        c3 = c2 + get_config_int("lucky_uncle")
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
            log_action(interaction.user.id, "LUCKY_BOX_WIN_COMMON", f"ربح {cash_back} BLZ")
        elif rand <= c2:
            won_item = random.choice(["flashbang_count", "shield_count", "espresso_count", "ticket_count", "ghost_count"])
            async with db_lock:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute(f"UPDATE users SET {won_item} = {won_item} + 1 WHERE user_id=?", (interaction.user.id,))
                conn.commit()
                conn.close()
            msg = lang_txt["case_win_item"].format(won_item.replace("_count", ""))
            log_action(interaction.user.id, "LUCKY_BOX_WIN_RARE", f"ربح {won_item.replace('_count', '')}")
        elif rand <= c3:
            mood = random.choice(["angry", "normal", "happy"])
            choice_pair = random.choice(UNCLE_SHAMSHON_QUESTIONS)
            question_ar = choice_pair["ar"]
            question_en = choice_pair["en"]
            if mood == "angry":
                image_url = "https://shorturl.at/BdNto"
                title = "😡 العم شمشون غاضب!"
                description = f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n⚠️ العم شمشون في حالة عصبية!"
                color = discord.Color.red()
            elif mood == "normal":
                image_url = "https://shorturl.at/aQR0w"
                title = "😐 العم شمشون في مزاج عادي"
                description = f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n🤔 العم شمشون بمزاج معكر."
                color = discord.Color.orange()
            else:
                image_url = "https://shorturl.at/D3LqN"
                title = "😊 العم شمشون سعيد!"
                description = f"**السؤال:** {question_ar}\n**Question:** {question_en}\n\n🎉 العم شمشون في حالة سعيدة!"
                color = discord.Color.green()
            embed = discord.Embed(title=title, description=description, color=color)
            view = UncleShamshonAnswerView(interaction.user.id, mood, question_ar, question_en)
            try:
                embed.set_image(url=image_url)
            except:
                pass
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
            msg = None
            log_action(interaction.user.id, "LUCKY_BOX_UNCLE_SHAMSHON", f"ظهر العم شمشون (الحالة: {mood})")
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
                await send_temporary_dm(interaction.user, embed=embed_key, duration=300)
                await alert_steam_key_jackpot(interaction.user, g_name)
                log_action(interaction.user.id, "LUCKY_BOX_WIN_STEAM", f"ربح لعبة ستيم: {g_name}")
            else:
                msg = lang_txt["no_keys"]
                log_action(interaction.user.id, "LUCKY_BOX_WIN_CASHBACK", "ربح 5000 BLZ بدلاً من لعبة ستيم")
        
        if msg:
            await interaction.followup.send(msg, ephemeral=True)

    @discord.ui.button(emoji=EMOJI_INV, style=discord.ButtonStyle.secondary, custom_id="cp_inv", row=0)
    async def inv_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        lang = get_lang(interaction.guild_id)
        embed = build_advanced_inventory(interaction.user.id, interaction.guild_id, lang)
        view = InventoryActionView(interaction.user.id, interaction.guild_id, lang)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @discord.ui.button(emoji=EMOJI_BAL, style=discord.ButtonStyle.secondary, custom_id="cp_bal", row=0)
    async def bal_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (interaction.user.id,))
        res = cursor.fetchone()
        conn.close()
        bal = res[0] if res else 1000
        
        progress, user_bal, max_bal = get_balance_progress(interaction.user.id)
        goal = get_next_goal(interaction.user.id)
        history = get_balance_log(interaction.user.id)
        
        embed = discord.Embed(
            title=f"💰 رصيدك / Your Balance",
            color=discord.Color.gold()
        )
        embed.add_field(name="📊 الرصيد", value=f"**{bal} BLZ** {EMOJI_COIN}", inline=False)
        embed.add_field(name="📈 التقدم", value=f"{progress}\nمن أعلى رصيد: {max_bal} BLZ", inline=False)
        embed.add_field(name="🎯 الهدف القادم", value=goal or "🚀 لا توجد أهداف!", inline=False)
        embed.add_field(name="📜 آخر الحركات", value=history, inline=False)
        embed.set_footer(text=f"🏆 المركز: #{get_user_rank(interaction.user.id)}")
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(emoji=EMOJI_FLASH, style=discord.ButtonStyle.secondary, custom_id="cp_use_flash", row=1)
    async def use_flash(self, interaction: discord.Interaction, button: discord.ui.Button):
        lang_txt = self.get_txt(interaction)
        await interaction.response.send_modal(FlashbangModal(lang_txt))

    @discord.ui.button(emoji=EMOJI_ESPRESSO, style=discord.ButtonStyle.secondary, custom_id="cp_use_espresso", row=1)
    async def use_espresso(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        lang_txt = self.get_txt(interaction)
        async with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT espresso_count FROM users WHERE user_id=?", (interaction.user.id,))
            res = cursor.fetchone()
            if not res or res[0] <= 0:
                await interaction.followup.send(lang_txt["no_item"], ephemeral=True)
                conn.close()
                return
            cursor.execute("UPDATE users SET espresso_count = espresso_count - 1 WHERE user_id=?", (interaction.user.id,))
            # Extend existing espresso if active
            cursor.execute("SELECT expire_time FROM active_effects WHERE user_id=? AND effect_type='espresso'", (interaction.user.id,))
            existing = cursor.fetchone()
            if existing:
                try:
                    current_expire = datetime.strptime(existing[0], '%Y-%m-%d %H:%M:%S')
                    if datetime.now(timezone.utc).replace(tzinfo=None) < current_expire:
                        # Extend by 2 hours
                        new_expire = (current_expire + timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S')
                        cursor.execute(
                            "UPDATE active_effects SET expire_time = ? WHERE user_id=? AND effect_type='espresso'",
                            (new_expire, interaction.user.id)
                        )
                        conn.commit()
                        conn.close()
                        log_action(interaction.user.id, "USE_ESPRESSO", "تم تمديد الإسبريسو")
                        await interaction.followup.send("☕ تم تمديد الإسبريسو لمدة ساعتين إضافيتين!", ephemeral=True)
                        return
                except:
                    pass
            # New espresso
            expire = (datetime.now(timezone.utc) + timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S')
            cursor.execute(
                "INSERT OR REPLACE INTO active_effects (user_id, guild_id, effect_type, expire_time) VALUES (?, ?, 'espresso', ?)",
                (interaction.user.id, interaction.guild.id, expire)
            )
            conn.commit()
            conn.close()
            log_action(interaction.user.id, "USE_ESPRESSO", "استخدم إسبريسو")
        try:
            role = discord.utils.get(interaction.guild.roles, name="Active Barista")
            if not role:
                role = await interaction.guild.create_role(name="Active Barista", color=discord.Color.brown())
            await interaction.user.add_roles(role)
        except:
            pass
        await interaction.followup.send(lang_txt["espresso_active"], ephemeral=True)

    @discord.ui.button(emoji=EMOJI_TRADE, style=discord.ButtonStyle.secondary, custom_id="cp_trade", row=1)
    async def trade_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        lang_txt = self.get_txt(interaction)
        await interaction.response.send_modal(TradeModal(lang_txt))

    @discord.ui.button(emoji=EMOJI_LB, style=discord.ButtonStyle.secondary, custom_id="cp_lb", row=1)
    async def lb_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 10")
        top_users = cursor.fetchall()
        conn.close()
        embed = discord.Embed(title=f"🏆 TOP 10 WALLETS {EMOJI_COIN}", color=discord.Color.gold())
        for idx, (u_id, bal) in enumerate(top_users, 1):
            embed.add_field(name=f"#{idx}", value=f"<@{u_id}> - **{bal} BLZ**", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(emoji=EMOJI_SEND, style=discord.ButtonStyle.secondary, custom_id="cp_transfer", row=2)
    async def transfer_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TransferCoinsModal())

    @discord.ui.button(emoji=EMOJI_LOTTERY, style=discord.ButtonStyle.secondary, custom_id="cp_use_ticket", row=2)
    async def use_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await use_ticket_logic(interaction)

    @discord.ui.button(emoji=EMOJI_GHOST, style=discord.ButtonStyle.secondary, custom_id="cp_use_ghost", row=2)
    async def use_ghost(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(GhostModal())

    @discord.ui.button(emoji=EMOJI_GIFT, style=discord.ButtonStyle.secondary, custom_id="cp_bday", row=2)
    async def bday_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(BirthdayGiftModal())

    @discord.ui.button(emoji=EMOJI_LANG, style=discord.ButtonStyle.secondary, custom_id="cp_toggle_lang", row=3)
    async def toggle_lang_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        current = get_lang(interaction.guild_id)
        new = 'en' if current == 'ar' else 'ar'
        set_config_int('lang_default', 1 if new == 'ar' else 0)
        await interaction.response.send_message(f"✅ تم تعيين اللغة إلى {'العربية' if new == 'ar' else 'English'}!", ephemeral=True)

    @discord.ui.button(emoji="🎮", style=discord.ButtonStyle.secondary, custom_id="cp_webgame", row=3)
    async def webgame_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            log_action(interaction.user.id, "WEBGAME_BTN_CLICK", "Clicked web gaming button")
        except: pass
        
        ADMIN_BYPASS_ROLE_ID = 1250468303130853480
        has_bypass_role = any(role.id == ADMIN_BYPASS_ROLE_ID for role in interaction.user.roles)
        is_admin = interaction.user.guild_permissions.administrator
        has_admin_access = has_bypass_role or is_admin
        
        base_url = get_dashboard_base_url()
        admin_flag = "1" if has_admin_access else "0"
        portal_url = f"{base_url}/portal?admin={admin_flag}"
        
        if has_admin_access:
            await interaction.response.send_message(
                f"🎮 **Web Gaming Portal (ADMIN BYPASS)**\n🔗 <{portal_url}>",
                ephemeral=True
            )
            return
        
        if not WEBGAME_AVAILABLE or not gaming_scheduler:
            await interaction.response.send_message("❌ Web gaming portal غير متاح.", ephemeral=True)
            return
        
        is_active = gaming_scheduler.is_portal_active()
        if is_active:
            await interaction.response.send_message(
                f"🎮 **Web Gaming Portal مفتوح!**\n🔗 <{portal_url}>",
                ephemeral=True
            )
        else:
            next_start, next_end = gaming_scheduler.get_next_session_time()
            await interaction.response.send_message(
                f"🎮 **Web Gaming Portal مغلق**\n⏰ الجلسة القادمة: {next_start.strftime('%Y-%m-%d %H:%M')}",
                ephemeral=True
            )

    @discord.ui.button(emoji=EMOJI_INFO, style=discord.ButtonStyle.secondary, custom_id="cp_info_manual", row=3)
    async def info_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        view = InfoExplanationView()
        await interaction.response.send_message("🌐 اختر لغتك:", view=view, ephemeral=True)

def get_user_rank(user_id):
    """Get user's rank by balance"""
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
        conn.execute("PRAGMA journal_mode=WAL")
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
    """Get espresso multiplier (2 for normal, 3 for pro)"""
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
        conn.execute("PRAGMA journal_mode=WAL")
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
        conn.execute("PRAGMA journal_mode=WAL")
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
    if is_economy_banned(message.author.id):
        await BOT.process_commands(message)
        return
    
    # Check time freeze
    if is_time_frozen(message.author.id):
        await message.delete()
        try:
            await message.author.send("⏳ أنت مجمد حالياً! لا يمكنك كسب عملات.", delete_after=10)
        except:
            pass
        return
    
    if is_flashbanged(message.author.id):
        if is_protected_hub_message(message.channel.id, message.id):
            return
        try:
            await message.delete()
            print(f"[FLASHBANG] Deleted message from flashbanged user {message.author.id}")
        except:
            pass
        return
    
    multiplier = get_espresso_multiplier(message.author.id)
    
    if message.attachments:
        reward = 50 * multiplier
        update_balance(message.author.id, reward, f"media attachment")
    elif check_cooldown(message.author.id, "chat", 5):
        reward = 30 * multiplier
        update_balance(message.author.id, reward, "message reward")
    
    await BOT.process_commands(message)

@BOT.event
async def on_reaction_add(reaction, user):
    if user.bot or not reaction.message.guild:
        return
    if is_channel_blacklisted(reaction.message.channel.id):
        return
    if is_economy_banned(user.id):
        return
    if is_time_frozen(user.id):
        return
    if check_cooldown(user.id, "reaction", 3):
        multiplier = get_espresso_multiplier(user.id)
        reward = 10 * multiplier
        update_balance(user.id, reward, "reaction reward")

@BOT.event
async def on_member_join(member):
    update_balance(member.id, 1000, "welcome bonus")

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
        update_balance(after.id, -100, "timeout penalty")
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
    now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT user_id, guild_id, effect_type FROM active_effects WHERE expire_time <= ? AND expire_time != 'PERMANENT'", (now_str,))
    expired = cursor.fetchall()
    for user_id, guild_id, effect_type in expired:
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
                    # Clear cache
                    _time_freeze_cache[user_id] = False
                    _time_freeze_cache_time[user_id] = time.time()
                    try:
                        await member.send("⏳ انتهت صلاحية تجميد الوقت! يمكنك كسب العملات مجدداً.")
                    except:
                        pass
            except Exception as e:
                print(f"[ERROR] Expired effect for {user_id}: {e}")
        cursor.execute("DELETE FROM active_effects WHERE user_id=? AND effect_type=?", (user_id, effect_type))
    
    cursor.execute("SELECT user_id, guild_id FROM joker_targets WHERE expire_time <= ?", (now_str,))
    expired_trolls = cursor.fetchall()
    for u_id, g_id in expired_trolls:
        g = BOT.get_guild(g_id)
        if g:
            try:
                m = await g.fetch_member(u_id)
                await m.edit(nick=None, reason="Joker Troll Expired")
            except:
                pass
        cursor.execute("DELETE FROM joker_targets WHERE user_id=?", (u_id,))
    
    conn.commit()
    conn.close()

# ==========================================
# 7. محرك كسب العملات الصوتي
# ==========================================

@tasks.loop(minutes=1)
async def voice_rewards_engine():
    await BOT.wait_until_ready()
    conn = get_db_connection()
    cursor = conn.cursor()
    
    now = datetime.now(timezone.utc).timestamp()
    cursor.execute("SELECT user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp FROM voice_tracking")
    tracked_users = cursor.fetchall()
    
    for user_id, guild_id, channel_id, join_timestamp, last_reward_timestamp in tracked_users:
        guild = BOT.get_guild(guild_id)
        if not guild:
            continue
        member = guild.get_member(user_id)
        if not member or member.bot:
            cursor.execute("DELETE FROM voice_tracking WHERE user_id=?", (user_id,))
            continue
        if not member.voice or not member.voice.channel:
            cursor.execute("DELETE FROM voice_tracking WHERE user_id=?", (user_id,))
            continue
        
        # Check time freeze
        if is_time_frozen(user_id):
            continue
        
        voice_channel = member.voice.channel
        active_members = [m for m in voice_channel.members if not m.bot and not m.voice.self_mute and not m.voice.self_deaf]
        if len(active_members) < 2:
            continue
        
        time_since_last_reward = now - last_reward_timestamp
        voice_reward = get_config_int("voice_reward") or 3
        
        if time_since_last_reward >= 60:
            base_reward = voice_reward * get_espresso_multiplier(user_id)
            cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
            cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (base_reward, user_id))
            cursor.execute("UPDATE voice_tracking SET last_reward_timestamp = ? WHERE user_id = ?", (now, user_id))
            conn.commit()
    
    conn.close()

# ==========================================
# 8. الأوامر البرمجية الحصرية للرتب الجديدة
# ==========================================

@BOT.command(name="smuggle-buy")
async def smuggle_buy(ctx, item_name: str):
    role = ctx.guild.get_role(ROLE_SMUGGLER_ID)
    if not role or role not in ctx.author.roles:
        await ctx.send("❌ هذا الأمر حصري لرتبة المهرب!", delete_after=10)
        return
    
    item = item_name.lower().strip()
    if item not in ["flashbang", "shield", "espresso", "ticket", "ghost"]:
        await ctx.send("❌ الأيتم غير صحيح! (flashbang / shield / espresso / ticket / ghost)")
        return
    
    base_price = get_price(item)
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
        
        col_name = f"{item}_count"
        cursor.execute(f"UPDATE users SET balance = balance - ?, {col_name} = {col_name} + 1 WHERE user_id=?", (discounted_price, ctx.author.id))
        conn.commit()
        conn.close()
    
    log_action(ctx.author.id, "SMUGGLE_BUY", f"اشترى {item} بـ {discounted_price}")
    await ctx.send(f"🕵️‍♂️ تم شراء {item} بـ {discounted_price} BLZ!")

@BOT.command(name="smuggle-sell")
async def smuggle_sell(ctx, item_name: str):
    role = ctx.guild.get_role(ROLE_SMUGGLER_ID)
    if not role or role not in ctx.author.roles:
        await ctx.send("❌ هذا الأمر حصري لرتبة المهرب!", delete_after=10)
        return
    
    item = item_name.lower().strip()
    if item not in ["flashbang", "shield", "espresso", "ticket", "ghost"]:
        await ctx.send("❌ الأيتم غير صحيح!")
        return
    
    col_name = f"{item}_count"
    base_price = get_price(item)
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
    
    log_action(ctx.author.id, "SMUGGLE_SELL", f"باع {item} بـ {sell_cash}")
    await ctx.send(f"🕵️‍♂️ تم بيع {item} بـ {sell_cash} BLZ!")

@BOT.command(name="explode")
async def explode_cmd(ctx):
    role = ctx.guild.get_role(ROLE_KAMIKAZE_ID)
    if not role or role not in ctx.author.roles:
        await ctx.send("❌ هذا الأمر حصري لرتبة المفجّر!")
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT kamikaze_uses FROM users WHERE user_id=?", (ctx.author.id,))
    res = cursor.fetchone()
    uses = res[0] if res else 0
    
    if uses <= 0:
        await ctx.send("❌ نفذت صلاحية التفجير!")
        conn.close()
        return
    
    if not ctx.author.voice or not ctx.author.voice.channel:
        await ctx.send("❌ يجب أن تكون في غرفة صوتية!")
        conn.close()
        return
    
    voice_channel = ctx.author.voice.channel
    members_to_kick = list(voice_channel.members)
    
    cursor.execute("UPDATE users SET kamikaze_uses = MAX(0, kamikaze_uses - 1) WHERE user_id=?", (ctx.author.id,))
    conn.commit()
    conn.close()
    
    # Warning message
    await ctx.send("⚠️ سيتم التفجير خلال 5 ثواني...")
    await asyncio.sleep(5)
    await ctx.send(f"💥 **انفجار في الغرفة الصوتية {voice_channel.name}!**")
    
    for member in members_to_kick:
        try:
            await member.move_to(None, reason="Kamikaze Explosion!")
        except:
            pass
    
    log_action(ctx.author.id, "KAMIKAZE_EXPLODE", f"فجر الغرفة {voice_channel.name}")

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
    
    # Use preset names if available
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
        await reply(f"🤡 تم تغيير اسم {member.mention} إلى **{troll_nick}**! متبقي: {trolls_left} محاولات.")
        if trolls_left <= 0 and role in actor.roles:
            await actor.remove_roles(role, reason="Joker uses exhausted")
            await reply(f"👤 {actor.mention} تم سحب رتبة الجوكر!")
        log_action(actor.id, "JOKER_TROLL", f"تغيير اسم {member.name} إلى {troll_nick}")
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
    lang = get_lang(ctx.guild.id)
    embed = build_advanced_inventory(ctx.author.id, ctx.guild.id, lang)
    view = InventoryActionView(ctx.author.id, ctx.guild.id, lang)
    await ctx.send(embed=embed, view=view)

@BOT.command(name="trade")
@commands.guild_only()
async def trade_cmd(ctx, member: discord.Member, item_name: str, amount: int = 1):
    lang_txt = LOCALIZATION[get_lang(ctx.guild.id)]
    if amount < 1 or amount > 99:
        await ctx.send("❌ الكمية بين 1 و 99.")
        return
    if member.id == ctx.author.id:
        await ctx.send("❌ لا يمكنك التداول مع نفسك!")
        return
    
    db_col = resolve_trade_column(item_name)
    if not db_col:
        await ctx.send("❌ اسم الأيتم غير صحيح!")
        return
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"SELECT {db_col} FROM users WHERE user_id=?", (ctx.author.id,))
    res = cursor.fetchone()
    conn.close()
    owned = res[0] if res else 0
    if owned < amount:
        await ctx.send(f"❌ لا تملك كمية كافية! (لديك {owned})")
        return
    
    embed = discord.Embed(
        title="🤝 طلب تداول",
        description=f"📩 {ctx.author.name} يريد إعطائك {amount}x {item_name}",
        color=discord.Color.blue()
    )
    view = TradeResponseView(ctx.author.id, member.id, db_col, item_name, amount)
    dm_sent = await send_temporary_dm(member, embed=embed, view=view, duration=300)
    if dm_sent:
        log_action(ctx.author.id, "TRADE_REQUEST", f"طلب تداول {amount}x {item_name} إلى {member.name}")
        await ctx.send(lang_txt["trade_sent_dm"])
    else:
        await ctx.send("❌ فشل إرسال الرسالة الخاصة!")

# ==========================================
# 9. بقية الأوامر الإدارية والإعداد
# ==========================================

@BOT.tree.command(name="edit-panel", description="تغيير نص لوحة التحكم (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_panel(interaction: discord.Interaction):
    current_ar = get_config_str('info_text_ar')
    current_en = get_config_str('info_text_en')
    modal = EditPanelModal(current_ar, current_en)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-bday-image", description="تغيير صورة هدية عيد الميلاد (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_bday_image(interaction: discord.Interaction, image_url: str):
    await interaction.response.defer(ephemeral=True)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('bday_gift_image', ?, NULL)", (image_url,))
    conn.commit()
    conn.close()
    await interaction.followup.send("✅ تم تحديث الصورة!", ephemeral=True)

@BOT.tree.command(name="edit-info-ar", description="تعديل نص ال Info بالعربي (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_info_ar(interaction: discord.Interaction):
    current = get_config_str('info_text_ar')
    modal = SingleLangInfoModal('ar', current)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-info-en", description="تعديل نص ال Info بالإنجليزي (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_info_en(interaction: discord.Interaction):
    current = get_config_str('info_text_en')
    modal = SingleLangInfoModal('en', current)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-info-cp-ar", description="تعديل نص الـ Hub بالعربي (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_info_cp_ar(interaction: discord.Interaction):
    current = get_config_str('info_text_ar')
    modal = SingleLangInfoModal('ar', current)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-info-cp-en", description="Edit Hub Info English (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_info_cp_en(interaction: discord.Interaction):
    current = get_config_str('info_text_en')
    modal = SingleLangInfoModal('en', current)
    await interaction.response.send_modal(modal)

@BOT.tree.command(name="edit-bday-message", description="تعديل نص رسالة B-day gift (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_bday_message(interaction: discord.Interaction, new_text: str):
    await interaction.response.defer(ephemeral=True)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('bday_gift_message', ?, NULL)", (new_text,))
    conn.commit()
    conn.close()
    await interaction.followup.send("✅ تم تحديث الرسالة!", ephemeral=True)

@BOT.tree.command(name="edit-lucky-box", description="تعديل نسب Lucky Box (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_lucky_box(interaction: discord.Interaction, common_percent: int, rare_percent: int, uncle_percent: int, legendary_percent: int):
    await interaction.response.defer(ephemeral=True)
    if common_percent + rare_percent + uncle_percent + legendary_percent != 100:
        await interaction.followup.send("❌ المجموع يجب أن يكون 100%!", ephemeral=True)
        return
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('lucky_common', NULL, ?)", (common_percent,))
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('lucky_rare', NULL, ?)", (rare_percent,))
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('lucky_uncle', NULL, ?)", (uncle_percent,))
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('lucky_legendary', NULL, ?)", (legendary_percent,))
    conn.commit()
    conn.close()
    await interaction.followup.send(f"✅ تم تحديث النسب!", ephemeral=True)

@BOT.tree.command(name="admin-lottery-odds", description="تعديل نسب اليانصيب (Admin only)")
@app_commands.describe(win_percent="نسبة الفوز 0-100")
@commands.has_permissions(administrator=True)
async def admin_lottery_odds(interaction: discord.Interaction, win_percent: app_commands.Range[int, 0, 100]):
    await interaction.response.defer(ephemeral=True)
    set_config_int('lottery_win_percent', int(win_percent))
    await interaction.followup.send(f"✅ تم ضبط نسبة الفوز إلى {win_percent}%!", ephemeral=True)

@BOT.tree.command(name="edit-earning-rates", description="تعديل مكسب الأعضاء (Admin only)")
@commands.has_permissions(administrator=True)
async def edit_earning_rates(interaction: discord.Interaction, message_reward: int, voice_reward: int, interaction_reward: int):
    await interaction.response.defer(ephemeral=True)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('message_reward', NULL, ?)", (message_reward,))
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('voice_reward', NULL, ?)", (voice_reward,))
    cursor.execute("INSERT OR REPLACE INTO config (key, value_str, value_int) VALUES ('interaction_reward', NULL, ?)", (interaction_reward,))
    conn.commit()
    conn.close()
    await interaction.followup.send(f"✅ تم تحديث المكاسب!", ephemeral=True)

# --- NEW ADMIN COMMANDS FOR FEATURES ---

@BOT.tree.command(name="admin-set-daily-offer", description="تعيين عرض اليوم (Admin only)")
@app_commands.describe(item="اسم الأيتم", discount="نسبة الخصم 0-50")
@commands.has_permissions(administrator=True)
async def admin_set_daily_offer(interaction: discord.Interaction, item: str, discount: app_commands.Range[int, 0, 50]):
    await interaction.response.defer(ephemeral=True)
    valid_items = ['flashbang', 'shield', 'espresso', 'ticket', 'ghost', 'lucky_arrow', 'time_freeze', 'advanced_shield', 'espresso_basic', 'espresso_pro']
    if item.lower() not in valid_items:
        await interaction.followup.send(f"❌ أيتم غير صالح! الخيارات: {', '.join(valid_items)}", ephemeral=True)
        return
    set_config_str('daily_offer_item', item.lower())
    set_config_int('daily_offer_discount', discount)
    expiry = datetime.now(timezone.utc).replace(hour=23, minute=59, second=59).strftime('%Y-%m-%d')
    set_config_str('daily_offer_expiry', expiry)
    await interaction.followup.send(f"✅ تم تعيين عرض اليوم: {item} بخصم {discount}%!", ephemeral=True)
    log_action(interaction.user.id, "ADMIN_SET_DAILY_OFFER", f"عرض اليوم: {item} @ {discount}%")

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
    set_config_int(f'daily_limit_{item.lower()}', limit)
    await interaction.followup.send(f"✅ تم تعيين حد الشراء اليومي لـ {item} إلى {limit}!", ephemeral=True)
    log_action(interaction.user.id, "ADMIN_SET_DAILY_LIMIT", f"حد {item}: {limit}")

@BOT.tree.command(name="admin-toggle-joker-avatar", description="تفعيل/تعطيل تغيير صورة البروفايل للجوكر (Admin only)")
@app_commands.describe(enabled="True لتفعيل، False لتعطيل")
@commands.has_permissions(administrator=True)
async def admin_toggle_joker_avatar(interaction: discord.Interaction, enabled: bool):
    await interaction.response.defer(ephemeral=True)
    set_config_int('joker_avatar_enabled', 1 if enabled else 0)
    await interaction.followup.send(f"✅ تم {'تفعيل' if enabled else 'تعطيل'} تغيير صورة البروفايل للجوكر!", ephemeral=True)
    log_action(interaction.user.id, "ADMIN_TOGGLE_JOKER_AVATAR", f"تفعيل: {enabled}")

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
        set_config_str('joker_preset_names', json.dumps(parsed))
        await interaction.followup.send(f"✅ تم تعيين {len(parsed)} اسم جاهز!", ephemeral=True)
        log_action(interaction.user.id, "ADMIN_SET_JOKER_NAMES", f"تعيين {len(parsed)} اسماً")
    except json.JSONDecodeError:
        await interaction.followup.send("❌ صيغة JSON غير صحيحة!", ephemeral=True)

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

@BOT.command(name="enable-dashboard")
@commands.has_permissions(administrator=True)
async def enable_dashboard(ctx):
    set_config_int('enable_admin_dashboard', 1)
    port = resolve_http_port()
    set_config_int('admin_dashboard_port', port)
    existing_token = get_config_str('admin_dashboard_token')
    if not existing_token:
        auto_token = secrets.token_urlsafe(24)
        set_config_str('admin_dashboard_token', auto_token)
    else:
        auto_token = existing_token
    try:
        start_admin_dashboard(port=port)
        base_url = get_dashboard_base_url()
        await ctx.send(f"✅ تم تفعيل لوحة التحكم!\n🔗 {base_url}/?token={auto_token}")
    except Exception as e:
        await ctx.send(f"❌ خطأ: {e}")

@BOT.command(name="disable-dashboard")
@commands.has_permissions(administrator=True)
async def disable_dashboard(ctx):
    set_config_int('enable_admin_dashboard', 0)
    await ctx.send("✅ تم تعطيل لوحة التحكم.")

@BOT.command(name="set-dashboard-token")
@commands.has_permissions(administrator=True)
async def set_dashboard_token(ctx, *, token: str):
    if not token or not token.strip():
        await ctx.send("❌ استخدم: !set-dashboard-token <token>")
        return
    set_config_str('admin_dashboard_token', token.strip())
    await ctx.send("✅ تم تعيين الرمز!")

@BOT.tree.command(name="set-dashboard-token", description="تعيين رمز لوحة التحكم (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_set_dashboard_token(interaction: discord.Interaction, token: str):
    if not token or not token.strip():
        await interaction.response.send_message("❌ لا يمكن أن يكون الرمز فارغاً!", ephemeral=True)
        return
    set_config_str('admin_dashboard_token', token.strip())
    await interaction.response.send_message("✅ تم تعيين الرمز!", ephemeral=True)

@BOT.command(name="set-dashboard-port")
@commands.has_permissions(administrator=True)
async def set_dashboard_port(ctx, port: int):
    if port < 1 or port > 65535:
        await ctx.send("❌ المنفذ غير صالح!")
        return
    set_config_int('admin_dashboard_port', port)
    env_port = os.environ.get('PORT')
    if env_port:
        await ctx.send(f"⚠️ البيئة تستخدم PORT={env_port}، سيتم تجاهل الإعداد.")
    else:
        try:
            intended = restart_admin_dashboard()
            await ctx.send(f"✅ تم تعيين المنفذ إلى {intended}!")
        except Exception as e:
            await ctx.send(f"⚠️ فشل إعادة التشغيل: {e}")

@BOT.tree.command(name="set-dashboard-port", description="تعيين منفذ لوحة التحكم (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_set_dashboard_port(interaction: discord.Interaction, port: int):
    if port < 1 or port > 65535:
        await interaction.response.send_message("❌ المنفذ غير صالح!", ephemeral=True)
        return
    set_config_int('admin_dashboard_port', port)
    env_port = os.environ.get('PORT')
    if env_port:
        await interaction.response.send_message(f"⚠️ البيئة تستخدم PORT={env_port}!", ephemeral=True)
    else:
        try:
            intended = restart_admin_dashboard()
            await interaction.response.send_message(f"✅ تم تعيين المنفذ إلى {intended}!", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"⚠️ فشل إعادة التشغيل: {e}", ephemeral=True)

@BOT.command(name="dashboard")
@commands.has_permissions(administrator=True)
async def dashboard(ctx):
    base_url = get_dashboard_base_url()
    token = get_config_str('admin_dashboard_token')
    if not token:
        await ctx.send("❌ لم يتم تعيين رمز! استخدم !enable-dashboard")
        return
    await ctx.send(f"🔗 {base_url}/?token={token}")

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
        cursor.execute("INSERT INTO blacklisted_channels (channel_id) VALUES (?)", (channel.id,))
        conn.commit()
        await ctx.send(f"⛔ تم حظر {channel.mention}!")
    except sqlite3.IntegrityError:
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
    update_balance(member.id, amount, f"admin add")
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
        log_action(interaction.user.id, "ADMIN_WIPE_USER", f"مسح بيانات {member.name}")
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
        log_action(interaction.user.id, "ADMIN_TRANSFER", f"حول {amount} BLZ من {from_member.name} إلى {to_member.name}")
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

@BOT.tree.command(name="webgame-time", description="ضبط مواعيد بوابة الألعاب (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_webgame_time(interaction: discord.Interaction, session1_time: str = None, session2_time: str = None, duration_minutes: int = 60):
    await interaction.response.defer(ephemeral=True)
    try:
        if session1_time:
            datetime.strptime(session1_time, '%H:%M')
            set_config_str('webgame_session1_time', session1_time)
        if session2_time:
            datetime.strptime(session2_time, '%H:%M')
            set_config_str('webgame_session2_time', session2_time)
        if duration_minutes > 0:
            set_config_int('webgame_session_duration', duration_minutes)
        await interaction.followup.send("✅ تم تحديث مواعيد بوابة الألعاب!", ephemeral=True)
    except ValueError:
        await interaction.followup.send("❌ صيغة الوقت غير صحيحة! استخدم HH:MM", ephemeral=True)

@BOT.tree.command(name="auto-role-enable", description="تفعيل نظام الرتب التلقائية (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_auto_role_enable(interaction: discord.Interaction):
    set_config_int('auto_role_enabled', 1)
    await interaction.response.send_message("✅ تم تفعيل نظام الرتب التلقائية!", ephemeral=True)

@BOT.tree.command(name="auto-role-disable", description="تعطيل نظام الرتب التلقائية (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_auto_role_disable(interaction: discord.Interaction):
    set_config_int('auto_role_enabled', 0)
    await interaction.response.send_message("❌ تم تعطيل نظام الرتب التلقائية!", ephemeral=True)

@BOT.tree.command(name="auto-role-thresholds", description="تعيين حدود الإنفاق للرتب التلقائية (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_auto_role_thresholds(interaction: discord.Interaction, trusted: int = 5000, pro: int = 15000, master: int = 50000):
    set_config_int('trusted_threshold', trusted)
    set_config_int('pro_threshold', pro)
    set_config_int('master_threshold', master)
    await interaction.response.send_message(f"✅ تم تحديث الحدود:\nTrusted: {trusted}\nPro: {pro}\nMaster: {master}", ephemeral=True)

@BOT.tree.command(name="auto-role-check", description="التحقق يدوياً من رتبة عضو (Admin only)")
@app_commands.checks.has_permissions(administrator=True)
async def slash_auto_role_check(interaction: discord.Interaction, member: discord.Member):
    await interaction.response.defer(ephemeral=True)
    try:
        total_spending = get_user_total_spending(member.id)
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
        log_action(interaction.user.id, "ADMIN_SHOP_BAN", f"منع {member.name} من المتجر")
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
# 11. خادم HTTP والإدارة
# ==========================================

def resolve_user_to_id(q):
    import re
    if not q:
        return None
    q = str(q)
    q = re.sub(r'[\x00-\x1f\x7f\u200b\u200e\u200f\u202a-\u202e]', '', q)
    q = q.strip()
    if q.endswith('#'):
        q = q[:-1].strip()
    if q.isdigit():
        try:
            return int(q)
        except:
            pass
    m = re.search(r'(\d{17,20})', q)
    if m:
        try:
            return int(m.group(1))
        except:
            pass
    if '#' in q:
        name, disc = q.rsplit('#', 1)
        if disc.isdigit():
            for u in BOT.users:
                try:
                    if u.name == name and u.discriminator == disc:
                        return u.id
                except:
                    continue
            for g in BOT.guilds:
                for mm in g.members:
                    try:
                        if mm.name == name and mm.discriminator == disc:
                            return mm.id
                    except:
                        continue
        else:
            q = q.replace('#', '')
    for u in BOT.users:
        try:
            if u.name.lower() == q.lower():
                return u.id
        except:
            continue
    for g in BOT.guilds:
        for mm in g.members:
            try:
                if mm.name.lower() == q.lower() or mm.display_name.lower() == q.lower():
                    return mm.id
            except:
                continue
    return None

def start_admin_dashboard(port=8080):
    class AdminHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)

            if path in ('/', '/health'):
                self.send_response(200)
                self.send_header('Content-type', 'text/plain; charset=utf-8')
                self.end_headers()
                self.wfile.write(b"Blade X Bot is Alive and Running!")
                return

            if path == '/favicon.ico':
                self.send_response(204)
                self.end_headers()
                return

            if path == '/portal':
                try:
                    from webgame_portal import GAMING_CONFIG
                    lang = query.get('lang', ['en'])[0]
                    admin_override = query.get('admin', ['0'])[0] == '1'
                    schedule_open = bool(WEBGAME_AVAILABLE and gaming_scheduler and gaming_scheduler.is_portal_active())
                    allow_access = admin_override or schedule_open
                    self.send_response(200)
                    self.send_header('Content-type', 'text/html; charset=utf-8')
                    self.end_headers()
                    from webgame_portal import GamingPortalHandler
                    if allow_access:
                        html = GamingPortalHandler.get_portal_page_static(lang)
                    else:
                        next_start, next_end = gaming_scheduler.get_next_session_time()
                        html = GamingPortalHandler.get_closed_page_static(next_start, next_end)
                    self.wfile.write(html.encode('utf-8'))
                except Exception as portal_err:
                    print(f"[Portal Route Error] {portal_err}")
                    self.send_response(503)
                    self.send_header('Content-type', 'text/html; charset=utf-8')
                    self.end_headers()
                    self.wfile.write(b"<html><body><h1>Gaming Portal Temporarily Unavailable</h1></body></html>")
                return

            token = query.get('token', [''])[0]
            expected_token = get_config_str('admin_dashboard_token')
            enabled = get_config_int('enable_admin_dashboard') == 1

            if (not enabled) or (not expected_token):
                self.send_response(403)
                self.send_header('Content-type', 'text/html; charset=utf-8')
                self.end_headers()
                hint = "Run !enable-dashboard in Discord"
                self.wfile.write(f"<html><body><h1>Dashboard Not Enabled</h1><p>{hint}</p></body></html>".encode())
                return

            if token != expected_token:
                self.send_response(403)
                self.send_header('Content-type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(b"<html><body><h1>403 Forbidden</h1><p>Invalid token</p></body></html>")
                return

            action = query.get('action', [''])[0]
            action_message = ""

            try:
                if action == 'set-lang':
                    lang = query.get('lang', [''])[0]
                    if lang in ('ar', 'en'):
                        set_config_int('lang_default', 1 if lang == 'ar' else 0)
                        action_message = f"Language set to {lang}."
                elif action == 'enable-dashboard':
                    set_config_int('enable_admin_dashboard', 1)
                    action_message = "Dashboard enabled."
                elif action == 'disable-dashboard':
                    set_config_int('enable_admin_dashboard', 0)
                    action_message = "Dashboard disabled."
                elif action == 'set-port':
                    port_value = query.get('port', [''])[0]
                    try:
                        port_num = int(port_value)
                        if 1 <= port_num <= 65535:
                            set_config_int('admin_dashboard_port', port_num)
                            action_message = f"Port set to {port_num}."
                    except:
                        pass
                elif action == 'set-token':
                    token_value = query.get('new_token', [''])[0]
                    if token_value:
                        set_config_str('admin_dashboard_token', token_value)
                        action_message = "Token updated."
                elif action == 'view-profile':
                    q = query.get('user', [''])[0]
                    uid = resolve_user_to_id(q)
                    if uid:
                        # Build profile HTML (simplified)
                        action_message = f"Profile loaded for {uid}."
                    else:
                        action_message = "User not found."
                elif action == 'wipe-user':
                    q = query.get('user_id', [''])[0]
                    uid = resolve_user_to_id(q)
                    if uid:
                        try:
                            conn = get_db_connection(timeout=10.0)
                            cursor = conn.cursor()
                            cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
                            cursor.execute("UPDATE users SET balance = 0, flashbang_count = 0, shield_count = 0, espresso_count = 0, ticket_count = 0, ghost_count = 0, kamikaze_uses = 0, joker_trolls = 0, lucky_arrow_count = 0, time_freeze_count = 0, advanced_shield_count = 0, espresso_pro_count = 0 WHERE user_id = ?", (uid,))
                            conn.commit()
                            conn.close()
                            action_message = f"Wiped user {uid}."
                        except:
                            action_message = "Failed to wipe user."
                    else:
                        action_message = "User not found."
                elif action == 'ban-shop':
                    user_id_raw = query.get('user_id', [''])[0]
                    hours = int(query.get('hours', ['0'])[0]) if query.get('hours') else 0
                    reason = query.get('reason', ['Manual shop ban'])[0]
                    uid = resolve_user_to_id(user_id_raw)
                    if uid and hours > 0:
                        ban_until = (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime('%Y-%m-%d %H:%M:%S')
                        conn = get_db_connection(timeout=10.0)
                        cursor = conn.cursor()
                        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (int(uid),))
                        cursor.execute("UPDATE users SET shop_banned_until = ?, shop_ban_reason = ? WHERE user_id=?", (ban_until, reason, int(uid)))
                        conn.commit()
                        conn.close()
                        action_message = f"Shop banned {uid} for {hours}h."
                elif action == 'unban-shop':
                    user_id_raw = query.get('user_id', [''])[0]
                    uid = resolve_user_to_id(user_id_raw)
                    if uid:
                        conn = get_db_connection(timeout=10.0)
                        cursor = conn.cursor()
                        cursor.execute("UPDATE users SET shop_banned_until = NULL, shop_ban_reason = NULL WHERE user_id=?", (int(uid),))
                        conn.commit()
                        conn.close()
                        action_message = f"Shop unbanned {uid}."
                elif action == 'ban-economy':
                    user_id_raw = query.get('user_id', [''])[0]
                    hours = int(query.get('hours', ['0'])[0]) if query.get('hours') else 0
                    reason = query.get('reason', ['Manual economy ban'])[0]
                    uid = resolve_user_to_id(user_id_raw)
                    if uid and hours > 0:
                        ban_until = (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime('%Y-%m-%d %H:%M:%S')
                        conn = get_db_connection(timeout=10.0)
                        cursor = conn.cursor()
                        cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (int(uid),))
                        cursor.execute("UPDATE users SET economy_banned_until = ?, economy_ban_reason = ? WHERE user_id=?", (ban_until, reason, int(uid)))
                        conn.commit()
                        conn.close()
                        action_message = f"Economy banned {uid} for {hours}h."
                elif action == 'unban-economy':
                    user_id_raw = query.get('user_id', [''])[0]
                    uid = resolve_user_to_id(user_id_raw)
                    if uid:
                        conn = get_db_connection(timeout=10.0)
                        cursor = conn.cursor()
                        cursor.execute("UPDATE users SET economy_banned_until = NULL, economy_ban_reason = NULL WHERE user_id=?", (int(uid),))
                        conn.commit()
                        conn.close()
                        action_message = f"Economy unbanned {uid}."
            except Exception as e:
                action_message = f"Error: {e}"

            try:
                conn = get_db_connection(timeout=10.0)
                cursor = conn.cursor()
                cursor.execute("SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 20")
                top = cursor.fetchall()
                cursor.execute("SELECT timestamp, action_type, details FROM logs_history ORDER BY id DESC LIMIT 30")
                logs = cursor.fetchall()
                cursor.execute("SELECT user_id, effect_type, expire_time FROM active_effects ORDER BY expire_time DESC LIMIT 20")
                active_effects = cursor.fetchall()
                cursor.execute("SELECT user_id, shop_banned_until, shop_ban_reason FROM users WHERE shop_banned_until IS NOT NULL")
                shop_bans = cursor.fetchall()
                cursor.execute("SELECT user_id, economy_banned_until, economy_ban_reason FROM users WHERE economy_banned_until IS NOT NULL")
                economy_bans = cursor.fetchall()
                conn.close()
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"Error reading DB: {e}".encode())
                return

            html = f"""
            <!doctype html>
            <html><head><title>Blade X Admin Dashboard</title>
            <style>
              body {{ background:#353535; color:#fff; font-family:Arial; padding:20px; }}
              .container {{ max-width:1200px; margin:auto; }}
              .panel {{ background:#595959; padding:16px; border-radius:10px; margin-bottom:16px; }}
              table {{ width:100%; border-collapse:collapse; }}
              th, td {{ padding:8px; text-align:left; border-bottom:1px solid rgba(255,255,255,0.1); }}
              .btn {{ background:#333; color:#fff; padding:8px 12px; border-radius:6px; border:0; cursor:pointer; }}
            </style>
            </head><body>
            <div class="container">
              <h1>Blade X Dashboard</h1>
              <div class="panel"><strong>{action_message}</strong></div>
              <div class="panel">
                <h3>Top Wallets</h3>
                <table>
                  <tr><th>Rank</th><th>User</th><th>Balance</th></tr>
            """
            for idx, (uid, bal) in enumerate(top, 1):
                u = BOT.get_user(uid)
                uname = f"{u.name}#{u.discriminator}" if u else str(uid)
                html += f"<tr><td>{idx}</td><td>{uname}</td><td>{bal}</td></tr>"
            html += """
                </table>
              </div>
              <div class="panel">
                <h3>Recent Logs</h3>
                <div style="max-height:300px; overflow:auto;">
            """
            for ts, atype, det in logs[:10]:
                html += f"<div><strong>{ts}</strong> [{atype}] - {det}</div>"
            html += """
                </div>
              </div>
              <div class="panel">
                <h3>Active Effects</h3>
            """
            for user_id, effect_type, expire_time in active_effects:
                u = BOT.get_user(user_id)
                uname = f"{u.name}#{u.discriminator}" if u else str(user_id)
                html += f"<div>{uname} - {effect_type} until {expire_time}</div>"
            html += """
              </div>
              <div class="panel">
                <h3>Bans</h3>
                <h4>Shop Bans</h4>
            """
            for user_id, ban_until, reason in shop_bans:
                u = BOT.get_user(user_id)
                uname = f"{u.name}#{u.discriminator}" if u else str(user_id)
                html += f"<div>{uname} until {ban_until} ({reason})</div>"
            html += """
                <h4>Economy Bans</h4>
            """
            for user_id, ban_until, reason in economy_bans:
                u = BOT.get_user(user_id)
                uname = f"{u.name}#{u.discriminator}" if u else str(user_id)
                html += f"<div>{uname} until {ban_until} ({reason})</div>"
            html += """
              </div>
            </div>
            </body></html>
            """
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(html.encode('utf-8'))

    def run_server():
        class ReuseAddrHTTPServer(HTTPServer):
            allow_reuse_address = True
        server_address = ('0.0.0.0', port)
        httpd = ReuseAddrHTTPServer(server_address, AdminHandler)
        global admin_dashboard_server
        admin_dashboard_server = httpd
        print(f"[Dashboard] >>> HTTP server listening on 0.0.0.0:{port} <<<")
        try:
            httpd.serve_forever()
        except Exception as exc:
            print(f"[Dashboard] HTTP server stopped: {exc}")
        finally:
            print(f"[Dashboard] serve_forever() exited for port {port}")

    global admin_dashboard_thread, admin_dashboard_port_running, admin_dashboard_server
    with admin_dashboard_lock:
        if admin_dashboard_thread and admin_dashboard_thread.is_alive():
            if admin_dashboard_port_running == port:
                return
            print(f"[Dashboard] Port change detected ({admin_dashboard_port_running} -> {port}). Restarting...")
            _shutdown_admin_dashboard()
        thread = threading.Thread(target=run_server, daemon=True)
        thread.start()
        admin_dashboard_thread = thread
        admin_dashboard_port_running = port
        print(f"[Dashboard] Consolidated HTTP server thread launched for 0.0.0.0:{port}")

def _shutdown_admin_dashboard():
    global admin_dashboard_thread, admin_dashboard_port_running, admin_dashboard_server
    srv = admin_dashboard_server
    if srv is not None:
        try:
            srv.shutdown()
            srv.server_close()
        except Exception as e:
            print(f"[Dashboard] Error during shutdown: {e}")
    admin_dashboard_server = None
    admin_dashboard_thread = None
    admin_dashboard_port_running = None
    time.sleep(0.5)

def restart_admin_dashboard():
    new_port = resolve_http_port()
    print(f"[Dashboard] restart_admin_dashboard() -> resolved port {new_port}")
    def _bg_restart():
        try:
            start_admin_dashboard(port=new_port)
        except Exception as e:
            print(f"[Dashboard] background restart failed: {e}")
    threading.Thread(target=_bg_restart, daemon=True).start()
    return new_port

@BOT.event
async def on_ready():
    print(f"Logged in as: {BOT.user.name} (ID: {BOT.user.id})")
    print(f"[Database] Active path: {DB_PATH}")
    
    voice_rewards_engine.start()
    check_expired_effects.start()
    
    # Update daily offer at startup
    update_daily_offer()
    
    try:
        synced = await BOT.tree.sync()
        print(f"📡 Successfully Synced {len(synced)} Slash Commands.")
    except Exception as e:
        print(f"❌ Failed to sync commands: {e}")
    
    print("------ System Engines Active v7.0 ------")
    
    resolved_port = resolve_http_port()
    try:
        start_admin_dashboard(port=resolved_port)
        print(f"[Dashboard] ✓ Unified HTTP server on 0.0.0.0:{resolved_port}")
    except Exception as e:
        print(f"[Dashboard] ✗ Failed to start HTTP server: {e}")

# ==========================================
# تشغيل البوت النهائي
# ==========================================

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise ValueError("DISCORD_TOKEN environment variable is not set")

BOT.run(TOKEN, reconnect=True)