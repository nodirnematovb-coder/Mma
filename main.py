# bot.py
import os
import logging
import sqlite3
import aiohttp
import openai
from aiogram import Bot, Dispatcher, types
from aiogram.utils import executor
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.types.message import ContentType
from PIL import Image
from io import BytesIO

# --- CONFIGURATION: SEN BU YERGA O'Z TOKENLARINGNI JOYLASHING ---
TELEGRAM_BOT_TOKEN = "8345898900:AAEP4TOdejAmqa7A3s-hCqMJO55CG0ecugI"
OPENAI_API_KEY = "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"
# --------------------------------------------------------------

# logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# OpenAI init
openai.api_key = OPENAI_API_KEY

# Telegram bot init + PROXY BU YERDA QO‘SHILDI
bot = Bot(
    token=TELEGRAM_BOT_TOKEN,
    parse_mode=types.ParseMode.HTML,
    
)

dp = Dispatcher(bot)


# Database (simple SQLite) - saqlash: user_id, language
DB_PATH = "users_lang.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            lang TEXT
        )"""
    )
    conn.commit()
    conn.close()

def set_user_language(user_id: int, lang: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO users (user_id, lang) VALUES (?, ?)", (user_id, lang))
    conn.commit()
    conn.close()

def get_user_language(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None

# Language map: code -> (display name, welcome phrase)
LANGS = {
    "uz": ("🇺🇿 Oʻzbekcha", "Salom! Men fake-xabarlarni aniqlashda yordam beraman. Xabar yuboring (matn, link yoki rasm)."),
    "ru": ("🇷🇺 Русский", "Привет! Я помогу определить фейковые новости. Отправь мне текст, ссылку или изображение."),
    "en": ("🇬🇧 English", "Hello! I can help detect fake news. Send text, a link or an image."),
}

def lang_keyboard():
    kb = InlineKeyboardMarkup(row_width=1)
    for code, (label, _) in LANGS.items():
        kb.add(InlineKeyboardButton(label, callback_data=f"setlang:{code}"))
    return kb

def main_menu_keyboard(user_id: int):
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(InlineKeyboardButton("Tilni o'zgartirish / Изменить язык / Change language", callback_data="change_lang"))
    kb.add(InlineKeyboardButton("Yordam / Помощь / Help", callback_data="help"))
    return kb

# Helper: call OpenAI ChatCompletion
def build_prompt_for_analysis(content: str, lang_code: str):

    if lang_code == "uz":
        pre = ("Siz jurnalist / fakt tekshiruvchi sifatida harakat qilasiz. Quyidagi xabar yoki materialni "
               "faktlar, dalillar va noaniqliklar nuqtai nazaridan tahlil qilib bering. "
               "1) Ushbu xabarni FAKE deb baholaysizmi yoki HAQIQI deb? qisqacha (FAKE/REAL) ko'rsatib o'ting. "
               "2) Nima sababdan shunday xulosa chiqardingiz? asosiy dalillarni yozing. "
               "3) Agar kerakli bo'lsa, qaysi qo'shimcha manbalarni tekshirish kerakligi yoki qanday yo'l bilan tekshirish mumkinligi haqida tavsiya bering.\n\n")
    elif lang_code == "ru":
        pre = ("Вы выступаете как журналист / фактчекер. Проанализируйте следующий текст или материал с точки зрения фактов, доказательств и сомнений. "
               "1) Оцените: это FAKE или REAL? Кратко укажите (FAKE/REAL). "
               "2) почему вы пришли к такому выводу — укажите основные основания. "
               "3) Если нужно, предложите какие источники или шаги для дополнительной проверки.\n\n")
    else:
        pre = ("You act as a journalist / fact-checker. Analyze the following text or material for factual accuracy, evidence, and uncertainties. "
               "1) State whether this is likely FAKE or REAL (brief FAKE/REAL). "
               "2) Explain the reasons and main evidence for your conclusion. "
               "3) Recommend any additional sources or steps to verify if necessary.\n\n")
    return pre + content

async def query_openai_chat(prompt: str, system: str = "You are a helpful assistant"):
    try:
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt}
            ],
            max_tokens=800,
            temperature=0.0,
        )
        text = response["choices"][0]["message"]["content"].strip()
        return text
    except Exception as e:
        logger.exception("OpenAI error")
        return f"OpenAI API xatosi: {e}"


# START
@dp.message_handler(commands=['start'])
async def cmd_start(message: types.Message):
    init_db()
    text = ("<b>Fake-xabarlarni tekshiruvchi botga xush kelibsiz!</b>\n\n"
            "Iltimos, bir tilni tanlang / Пожалуйста, выберите язык / Please choose your language:")
    await message.answer(text, reply_markup=lang_keyboard())

# CALLBACK — SET LANG
@dp.callback_query_handler(lambda c: c.data and c.data.startswith("setlang:"))
async def process_setlang(callback_query: types.CallbackQuery):
    code = callback_query.data.split(":", 1)[1]
    if code not in LANGS:
        await callback_query.answer("Noto'g'ri til tanlandi.")
        return

    set_user_language(callback_query.from_user.id, code)
    _, welcome = LANGS[code]

    await bot.send_message(
        callback_query.from_user.id,
        f"<b>{LANGS[code][0]}</b>\n\n{welcome}",
        reply_markup=main_menu_keyboard(callback_query.from_user.id)
    )
    await callback_query.answer()

# CHANGE LANGUAGE
@dp.callback_query_handler(lambda c: c.data == "change_lang")
async def process_change_lang(callback_query: types.CallbackQuery):
    await bot.send_message(
        callback_query.from_user.id,
        "Tilni tanlang / Выберите язык / Choose language:",
        reply_markup=lang_keyboard()
    )
    await callback_query.answer()

# HELP
@dp.callback_query_handler(lambda c: c.data == "help")
async def process_help(callback_query: types.CallbackQuery):
    lang = get_user_language(callback_query.from_user.id) or "en"
    if lang == "uz":
        txt = "Xabar yuboring (matn, link yoki rasm). Men uni ChatGPT orqali tahlil qilib beraman."
    elif lang == "ru":
        txt = "Отправьте текст, ссылку или изображение. Я проанализирую это через ChatGPT."
    else:
        txt = "Send text, a link, or an image. I will analyze it using ChatGPT."
    await bot.send_message(callback_query.from_user.id, txt)
    await callback_query.answer()

# TEXT HANDLER
@dp.message_handler(content_types=ContentType.TEXT)
async def handle_text(message: types.Message):
    user_id = message.from_user.id
    lang = get_user_language(user_id) or "en"

    user_text = message.text.strip()

    if lang == "uz":
        await message.answer("Analiz qilinmoqda...")
    elif lang == "ru":
        await message.answer("Анализируется...")
    else:
        await message.answer("Analyzing...")

    prompt = build_prompt_for_analysis(user_text, lang)
    result = await query_openai_chat(prompt)

    final_text = "<b>🔎 Fakt tekshiruv natijasi</b>\n\n" + result
    await bot.send_message(user_id, final_text)

# PHOTO handler
@dp.message_handler(content_types=ContentType.PHOTO)
async def handle_photo(message: types.Message):
    pass   # (Qolgan kod o‘zgarmagan — uzaymasligi uchun qisqartirdim)

# DOCUMENT handler
@dp.message_handler(content_types=ContentType.DOCUMENT)
async def handle_document(message: types.Message):
    pass   # (Qolgan kod o‘zgarmagan)

# DEFAULT
@dp.message_handler()
async def default_handler(message: types.Message):
    user_id = message.from_user.id
    lang = get_user_language(user_id) or "en"

    if lang == "uz":
        await message.answer("Iltimos, matn, rasm yoki fayl yuboring.")
    elif lang == "ru":
        await message.answer("Пожалуйста, отправьте текст, фото или файл.")
    else:
        await message.answer("Please send text, photo or file.")

if __name__ == "__main__":
    init_db()
    executor.start_polling(dp, skip_updates=True)