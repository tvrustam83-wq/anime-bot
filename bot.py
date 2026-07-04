import telebot
from telebot import types
import sqlite3
import re

BOT_TOKEN = "8989477327:AAE-fUFGzOSlyJFzDYQoOxcAvLlUaqAUKR0"
bot = telebot.TeleBot(BOT_TOKEN)

ADMIN_STATES = {}

# --- BAZA BILAN ISHLASH ---

def init_db():
    conn = sqlite3.connect("anime_bot.db")
    cursor = conn.cursor()

    # Animelar jadvali
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS animes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT,
    video_id TEXT,
    description TEXT
    )
    """)

    # Kanallar jadvali
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS channels (
    channel_id TEXT PRIMARY KEY,
    channel_url TEXT,
    sub_limit INTEGER,
    current_subs INTEGER DEFAULT 0
    )
    """)

    # Sozlamalar jadvali
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
    )
    """)

    # Foydalanuvchilar jadvali
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY
    )
    """)

    # Bosilgan havolalar jadvali
    cursor.execute("DROP TABLE IF EXISTS external_clicks")
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS external_clicks (
    user_id INTEGER,
    channel_url TEXT,
    PRIMARY KEY (user_id, channel_url)
    )
    """)

    conn.commit()
    conn.close()

# Bazani ishga tushiramiz
init_db()

def get_admin_id():
    conn = sqlite3.connect("anime_bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM settings WHERE key = 'admin_id'")
    result = cursor.fetchone()
    conn.close()
    return int(result[0]) if result else None

def set_admin_id(user_id):
    conn = sqlite3.connect("anime_bot.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('admin_id', ?)", (str(user_id),))
    conn.commit()
    conn.close()

def add_user(user_id):
    conn = sqlite3.connect("anime_bot.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    conn.commit()
    conn.close()

def get_channels():
    conn = sqlite3.connect("anime_bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT channel_id, channel_url, sub_limit, current_subs FROM channels")
    channels = cursor.fetchall()
    conn.close()
    return channels

def get_anime_parts(code):
    conn = sqlite3.connect("anime_bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT video_id, description FROM animes WHERE code = ? ORDER BY id ASC", (code,))
    parts = cursor.fetchall()
    conn.close()
    return parts

def log_external_click(user_id, channel_url):
    conn = sqlite3.connect("anime_bot.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO external_clicks (user_id, channel_url) VALUES (?, ?)", (user_id, channel_url))
    conn.commit()
    conn.close()

def check_external_click(user_id, channel_url):
    conn = sqlite3.connect("anime_bot.db")
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM external_clicks WHERE user_id = ? AND channel_url = ?", (user_id, channel_url))
    res = cursor.fetchone()
    conn.close()
    return res is not None

# --- OBUNA TEKSHIRUV TIZIMI ---

def get_unsubscribed_channels(user_id):
    if user_id == get_admin_id():
        return []
    channels = get_channels()
    if not channels:
        return []
    unsub_channels = []
    for ch_id, ch_url, sub_limit, current_subs in channels:
        if "t.me" not in ch_url and not ch_id.startswith('-') and not ch_id.startswith('@'):
            if not check_external_click(user_id, ch_url):
                unsub_channels.append((ch_id, ch_url))
            continue

        try:
            target_id = int(ch_id) if (ch_id.replace('-','').isdigit()) else ch_id
            member = bot.get_chat_member(chat_id=target_id, user_id=user_id)    
            if member.status in ['left', 'kicked']:    
                unsub_channels.append((ch_id, ch_url))    
        except Exception:    
            if not check_external_click(user_id, ch_url):    
                unsub_channels.append((ch_id, ch_url))

    return unsub_channels

def check_sub(user_id):
    return len(get_unsubscribed_channels(user_id)) == 0

def get_sub_keyboard(user_id):
    keyboard = types.InlineKeyboardMarkup(row_width=1)
    channels = get_channels()
    unsub_channels = get_unsubscribed_channels(user_id)

    for idx, (ch_id, ch_url, _, _) in enumerate(channels):
        btn_text = "Obuna boʻling"
        is_unsub = any(item[1] == ch_url for item in unsub_channels)    
        if "t.me" not in ch_url and not is_unsub:    
            btn_text += " ✅"    
        keyboard.add(types.InlineKeyboardButton(text=btn_text, callback_data=f"go_to_{idx}"))

    check_btn = types.InlineKeyboardButton(text="🔄 Tekshirish", callback_data="check_subscription")
    premium_btn = types.InlineKeyboardButton(text="⭐ Premium variant", callback_data="buy_premium")
    keyboard.add(check_btn, premium_btn)
    return keyboard

@bot.message_handler(commands=['start'])
def start_cmd(message):
    user_id = message.from_user.id
    add_user(user_id)
    if get_admin_id() is None:
        set_admin_id(user_id)
        bot.send_message(message.chat.id, "Siz admin bo'ldingiz. Panel: /admin")
        return
    if not check_sub(user_id):
        bot.send_message(message.chat.id, "Botdan foydalanish uchun quyidagi havolalarga o'ting:", reply_markup=get_sub_keyboard(user_id))
    else:
        bot.send_message(message.chat.id, "Anime kodini yuboring:")

@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    user_id = call.from_user.id

    if call.data.startswith("go_to_"):
        idx = int(call.data.replace("go_to_", ""))
        channels = get_channels()
        if idx < len(channels):
            ch_url = channels[idx][1]
            log_external_click(user_id, ch_url)
            # Linkni tugma orqali emas, xabar orqali yuboramiz
            bot.send_message(call.message.chat.id, f"🔗 Havolaga o'ting va obuna bo'ling:\n{ch_url}\n\nKeyin '🔄 Tekshirish' tugmasini bosing.")
        return

    if call.data.startswith("del_ch_"):
        if user_id != get_admin_id(): return
        idx = int(call.data.replace("del_ch_", ""))
        channels = get_channels()
        if idx < len(channels):    
            target_ch_url = channels[idx][1]    
            conn = sqlite3.connect("anime_bot.db")    
            cursor = conn.cursor()    
            cursor.execute("DELETE FROM channels WHERE channel_url = ?", (target_ch_url,))    
            conn.commit()    
            conn.close()    
            bot.answer_callback_query(call.id, "🗑 O'chirildi!", show_alert=True)    
            updated_channels = get_channels()    
            if updated_channels:    
                keyboard = types.InlineKeyboardMarkup(row_width=1)    
                for i, (_, url, _, _) in enumerate(updated_channels):    
                    keyboard.add(types.InlineKeyboardButton(text=f"❌ {url}", callback_data=f"del_ch_{i}"))    
                bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=keyboard)    
            else:    
                bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text="Hech narsa qolmadi.")    
        return

    if call.data == "check_subscription":
        if check_sub(user_id):
            bot.send_message(call.message.chat.id, "Obuna tasdiqlandi. Kod yuborishingiz mumkin.")
        else:
            bot.answer_callback_query(call.id, "Hali hamma joyga a'zo bo'lmadingiz!", show_alert=True)
    elif call.data == "buy_premium":
        bot.send_message(call.message.chat.id, "Premium uchun: @Rustamjon_001")
        bot.answer_callback_query(call.id)
    elif call.data == "add_more_parts":
        if user_id != get_admin_id(): return
        if user_id in ADMIN_STATES:
            anime_code = ADMIN_STATES[user_id]["code"]
            msg = bot.send_message(call.message.chat.id, f"Kod: {anime_code}. Videoni yuboring:")
            bot.register_next_step_handler(msg, process_anime_video, anime_code)
    elif call.data == "finish_anime_upload":
        if user_id != get_admin_id(): return
        ADMIN_STATES.pop(user_id, None)
        bot.send_message(call.message.chat.id, "✅ Saqlandi!")

@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if message.from_user.id != get_admin_id(): return
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    keyboard.add("Anime qo'shish", "Anime o'chirish", "Kanal qo'shish", "Kanal o'chirish", "Xabar yuborish", "Statistika", "Chiqish")
    bot.send_message(message.chat.id, "Admin panel:", reply_markup=keyboard)

@bot.message_handler(func=lambda msg: True)
def handle_all_messages(message):
    user_id = message.from_user.id
    admin_id = get_admin_id()
    if user_id == admin_id and message.text in ["Chiqish", "Anime qo'shish", "Anime o'chirish", "Kanal qo'shish", "Kanal o'chirish", "Xabar yuborish", "Statistika"]:
        if message.text == "Chiqish": bot.send_message(message.chat.id, "Chiqildi.", reply_markup=types.ReplyKeyboardRemove())
        elif message.text == "Anime qo'shish": 
            msg = bot.send_message(message.chat.id, "Kod kiriting:")
            bot.register_next_step_handler(msg, process_anime_code)
        elif message.text == "Anime o'chirish": 
            msg = bot.send_message(message.chat.id, "Kod kiriting:")
            bot.register_next_step_handler(msg, process_delete_anime)
        elif message.text == "Kanal qo'shish": 
            msg = bot.send_message(message.chat.id, "Kanal linkini yuboring:")
            bot.register_next_step_handler(msg, process_auto_add_channel)
        elif message.text == "Kanal o'chirish":
            channels = get_channels()
            kb = types.InlineKeyboardMarkup()
            for i, (_, url, _, _) in enumerate(channels): kb.add(types.InlineKeyboardButton(text=f"❌ {url}", callback_data=f"del_ch_{i}"))
            bot.send_message(message.chat.id, "O'chirish:", reply_markup=kb)
        elif message.text == "Xabar yuborish": 
            msg = bot.send_message(message.chat.id, "Matn:")
            bot.register_next_step_handler(msg, process_broadcast)
        elif message.text == "Statistika": 
            conn = sqlite3.connect("anime_bot.db"); c = conn.cursor()
            c.execute("SELECT COUNT(*) FROM users"); u = c.fetchone()[0]
            bot.send_message(message.chat.id, f"📊 A'zolar: {u}")
            conn.close()
    else: search_anime(message)

def process_auto_add_channel(message):
    url = message.text.strip()
    # Avtomatik aniqlash
    match = re.search(r"(?:t\.me/|@)([a-zA-Z0-9_]+)", url)
    chat_id = url
    if match:
        try:
            chat = bot.get_chat(f"@{match.group(1)}")
            chat_id = str(chat.id)
            bot.send_message(message.chat.id, f"✅ Kanal topildi: {chat_id}")
        except: bot.send_message(message.chat.id, "Bot kanalda admin emas!")
    
    msg = bot.send_message(message.chat.id, "Limitni kiriting:")
    bot.register_next_step_handler(msg, process_save_channel, chat_id, url)

def process_save_channel(message, chat_id, url):
    try:
        limit = int(message.text.strip())
        conn = sqlite3.connect("anime_bot.db")
        c = conn.cursor()
        c.execute("INSERT OR REPLACE INTO channels (channel_id, channel_url, sub_limit) VALUES (?, ?, ?)", (chat_id, url, limit))
        conn.commit(); conn.close()
        bot.send_message(message.chat.id, "✅ Saqlandi.")
    except: bot.send_message(message.chat.id, "❌ Xatolik!")

def process_anime_code(message):
    code = message.text.strip()
    ADMIN_STATES[message.from_user.id] = {"code": code}
    msg = bot.send_message(message.chat.id, "Video yuboring:")
    bot.register_next_step_handler(msg, process_anime_video, code)

def process_anime_video(message, code):
    if not message.video: bot.send_message(message.chat.id, "Video yuboring!"); return
    msg = bot.send_message(message.chat.id, "Tavsif:")
    bot.register_next_step_handler(msg, process_anime_description, code, message.video.file_id)

def process_anime_description(message, code, vid_id):
    conn = sqlite3.connect("anime_bot.db")
    c = conn.cursor()
    c.execute("INSERT INTO animes (code, video_id, description) VALUES (?, ?, ?)", (code, vid_id, message.text))
    conn.commit(); conn.close()
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(text="➕ Yana", callback_data="add_more_parts"), types.InlineKeyboardButton(text="✅ Tugatish", callback_data="finish_anime_upload"))
    bot.send_message(message.chat.id, "✅ Saqlandi!", reply_markup=kb)

def process_delete_anime(message):
    conn = sqlite3.connect("anime_bot.db")
    c = conn.cursor()
    c.execute("DELETE FROM animes WHERE code = ?", (message.text.strip(),))
    conn.commit(); conn.close()
    bot.send_message(message.chat.id, "O'chirildi.")

def process_broadcast(message):
    conn = sqlite3.connect("anime_bot.db")
    c = conn.cursor()
    c.execute("SELECT user_id FROM users"); users = c.fetchall(); conn.close()
    for u in users:
        try: bot.copy_message(u[0], message.chat.id, message.message_id)
        except: continue
    bot.send_message(message.chat.id, "Yuborildi.")

def search_anime(message):
    parts = get_anime_parts(message.text.strip())
    if parts:
        for vid, desc in parts:
            try: bot.send_video(message.chat.id, vid, caption=desc)
            except: continue
    else: bot.send_message(message.chat.id, "Topilmadi.")

bot.infinity_polling()
