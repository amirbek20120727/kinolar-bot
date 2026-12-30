
import os
import sqlite3
import telebot

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 7220775941  # Keyin o'z Telegram ID raqamingizga almashtirasiz

if not TOKEN:
    raise ValueError("BOT_TOKEN topilmadi!")

bot = telebot.TeleBot(TOKEN)

db = sqlite3.connect("movies.db", check_same_thread=False)
cur = db.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS movies (
    title TEXT PRIMARY KEY,
    file_id TEXT NOT NULL
)
""")
db.commit()

waiting_for_title = set()
waiting_for_video = {}

@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(message, "🎌 Salom! Anime nomini yozing.")

@bot.message_handler(commands=["add"])
def add(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "Bu buyruq faqat admin uchun.")
        return

    waiting_for_title.add(message.chat.id)
    bot.reply_to(message, "Anime nomini yozing:")

@bot.message_handler(
    func=lambda m: m.chat.id in waiting_for_title and bool(m.text)
)
def get_title(message):
    title = message.text.strip().lower()
    waiting_for_title.discard(message.chat.id)
    waiting_for_video[message.chat.id] = title
    bot.reply_to(message, "Endi anime videosini yuboring:")

@bot.message_handler(content_types=["video"])
def save_video(message):
    if message.from_user.id != ADMIN_ID:
        return

    title = waiting_for_video.get(message.chat.id)

    if not title:
        bot.reply_to(message, "Avval /add buyrug'ini yuboring.")
        return

    cur.execute(
        "INSERT OR REPLACE INTO movies VALUES (?, ?)",
        (title, message.video.file_id)
    )
    db.commit()

    waiting_for_video.pop(message.chat.id, None)
    bot.reply_to(message, "✅ Anime saqlandi!")

@bot.message_handler(
    func=lambda m: bool(m.text) and not m.text.startswith("/")
)
def search_movie(message):
    title = message.text.strip().lower()

    cur.execute(
        "SELECT file_id FROM movies WHERE title = ?",
        (title,)
    )
    result = cur.fetchone()

    if result:
        bot.send_video(message.chat.id, result[0])
    else:
        bot.reply_to(message, "❌ Bunday anime topilmadi.")

bot.infinity_polling()

