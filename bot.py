import os
import sqlite3
import telebot
from telebot import types

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 7220775941  # Bu yerga haqiqiy admin ID raqamingizni yozing
BOT_USERNAME = "K1noLand_bot"

if not TOKEN:
    raise ValueError("BOT_TOKEN topilmadi!")

bot = telebot.TeleBot(TOKEN)

db = sqlite3.connect("anime.db", check_same_thread=False)
cur = db.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS anime (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT UNIQUE
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS episodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anime_id INTEGER,
    episode_no INTEGER,
    file_id TEXT,
    UNIQUE(anime_id, episode_no)
)
""")
db.commit()

states = {}


@bot.message_handler(commands=["start"])
def start(message):
    parts = message.text.split()

    if len(parts) > 1 and parts[1].startswith("anime_"):
        try:
            anime_id = int(parts[1].replace("anime_", ""))
        except ValueError:
            bot.reply_to(message, "Anime havolasi noto‘g‘ri.")
            return

        show_episodes(message.chat.id, anime_id)
    else:
        bot.reply_to(
            message,
            "🎌 Salom! Anime nomini yozing."
        )


@bot.message_handler(commands=["add"])
def add(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "Bu buyruq faqat admin uchun.")
        return

    states[message.from_user.id] = {"step": "title"}
    bot.reply_to(message, "Anime nomini yozing:")


@bot.message_handler(commands=["cancel"])
def cancel(message):
    states.pop(message.from_user.id, None)
    bot.reply_to(message, "Bekor qilindi.")


@bot.message_handler(commands=["link"])
def link(message):
    if message.from_user.id != ADMIN_ID:
        return

    states[message.from_user.id] = {"step": "link"}
    bot.reply_to(message, "Anime nomini yozing:")


@bot.message_handler(
    func=lambda m: m.from_user.id in states,
    content_types=["text"]
)
def process_text(message):
    user_id = message.from_user.id
    state = states[user_id]
    text = message.text.strip()

    if state["step"] == "title":
        cur.execute(
            "INSERT OR IGNORE INTO anime (title) VALUES (?)",
            (text,)
        )
        db.commit()

        cur.execute("SELECT id FROM anime WHERE title = ?", (text,))
        anime_id = cur.fetchone()[0]

        states[user_id] = {
            "step": "episode",
            "anime_id": anime_id
        }
        bot.reply_to(message, "Qism raqamini yozing. Masalan: 1")

    elif state["step"] == "episode":
        if not text.isdigit() or int(text) < 1:
            bot.reply_to(message, "Qism raqamini to‘g‘ri yozing.")
            return

        state["episode_no"] = int(text)
        state["step"] = "video"
        bot.reply_to(message, "Endi video yuboring:")

    elif state["step"] == "link":
        cur.execute("SELECT id FROM anime WHERE title = ?", (text,))
        result = cur.fetchone()

        if not result:
            bot.reply_to(message, "Bu anime hali bazada yo‘q.")
            states.pop(user_id, None)
            return

        anime_id = result[0]
        url = f"https://t.me/{BOT_USERNAME}?start=anime_{anime_id}"

        keyboard = types.InlineKeyboardMarkup()
        keyboard.add(
            types.InlineKeyboardButton(
                "🎬 Tomosha qilish",
                url=url
            )
        )

        bot.reply_to(
            message,
            "Mana anime uchun havola:",
            reply_markup=keyboard
        )
        states.pop(user_id, None)


@bot.message_handler(content_types=["video"])
def save_video(message):
    user_id = message.from_user.id

    if user_id != ADMIN_ID:
        return

    state = states.get(user_id)

    if not state or state.get("step") != "video":
        bot.reply_to(message, "Avval /add buyrug‘ini yuboring.")
        return

    cur.execute("""
        INSERT OR REPLACE INTO episodes
        (anime_id, episode_no, file_id)
        VALUES (?, ?, ?)
    """, (
        state["anime_id"],
        state["episode_no"],
        message.video.file_id
    ))

    db.commit()
    states.pop(user_id, None)

    bot.reply_to(
        message,
        "✅ Anime qismi saqlandi!\n"
        "Yana qism qo‘shish uchun /add yuboring."
    )


def show_episodes(chat_id, anime_id):
    cur.execute("SELECT title FROM anime WHERE id = ?", (anime_id,))
    anime = cur.fetchone()

    if not anime:
        bot.send_message(chat_id, "Anime topilmadi.")
        return

    cur.execute("""
        SELECT episode_no FROM episodes
        WHERE anime_id = ?
        ORDER BY episode_no
    """, (anime_id,))

    episodes = cur.fetchall()

    if not episodes:
        bot.send_message(chat_id, "Hozircha qismlar yo‘q.")
        return

    keyboard = types.InlineKeyboardMarkup(row_width=3)

    for episode in episodes:
        number = episode[0]
        keyboard.add(
            types.InlineKeyboardButton(
                f"{number}-qism",
                callback_data=f"ep_{anime_id}_{number}"
            )
        )

    bot.send_message(
        chat_id,
        f"🎌 {anime[0]}\n\nKerakli qismni tanlang:",
        reply_markup=keyboard
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("ep_"))
def send_episode(call):
    try:
        _, anime_id, episode_no = call.data.split("_")
        anime_id = int(anime_id)
        episode_no = int(episode_no)
    except ValueError:
        bot.answer_callback_query(call.id, "Xatolik!")
        return

    cur.execute("""
        SELECT file_id FROM episodes
        WHERE anime_id = ? AND episode_no = ?
    """, (anime_id, episode_no))

    result = cur.fetchone()

    if result:
        bot.answer_callback_query(call.id)
        bot.send_video(call.message.chat.id, result[0])
    else:
        bot.answer_callback_query(
            call.id,
            "Bu qism topilmadi."
        )


@bot.message_handler(
    func=lambda m: bool(m.text) and not m.text.startswith("/")
)
def search_anime(message):
    title = message.text.strip()

    cur.execute("SELECT id FROM anime WHERE title = ?", (title,))
    result = cur.fetchone()

    if result:
        show_episodes(message.chat.id, result[0])
    else:
        bot.reply_to(message, "❌ Bunday anime topilmadi.")


bot.infinity_polling()
