import asyncio
import sqlite3
import random
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
import logging
import os

# Настройка
TOKEN = os.getenv('BOT_TOKEN')
bot = Bot(token=TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
logging.basicConfig(level=logging.INFO)

# База данных
conn = sqlite3.connect('dating.db')
cursor = conn.cursor()
cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        telegram_username TEXT,
        student_card TEXT UNIQUE,
        is_verified BOOLEAN DEFAULT 0,
        name TEXT,
        gender TEXT,
        search_gender TEXT,
        study_group TEXT,
        bio TEXT,
        photo_id TEXT,
        registered BOOLEAN DEFAULT 0
    )
''')
cursor.execute('''
    CREATE TABLE IF NOT EXISTS likes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_user INTEGER,
        to_user INTEGER,
        liked BOOLEAN,
        seen BOOLEAN DEFAULT 0,
        UNIQUE(from_user, to_user)
    )
''')
cursor.execute('''
    CREATE TABLE IF NOT EXISTS matches (
        user1 INTEGER,
        user2 INTEGER,
        PRIMARY KEY (user1, user2)
    )
''')
conn.commit()


class Register(StatesGroup):
    student_card = State()
    name = State()
    gender = State()
    search_gender = State()
    study_group = State()
    bio = State()
    photo = State()


def verify_student_card(card_number):
    """Проверяет номер зачётки: 6 цифр, первые 2 цифры от 20 до 26"""
    if not card_number.isdigit():
        return False, "Номер зачётки должен содержать только цифры!"

    if len(card_number) != 6:
        return False, "Номер зачётки должен состоять из 6 цифр!"

    # Берём первые 2 цифры = год поступления
    entry_year = int(card_number[:2])

    # Проверяем, что год поступления от 2020 до 2026
    if entry_year < 20 or entry_year > 26:
        return False, f"Год поступления должен быть от 2020 до 2026! (первые 2 цифры от 20 до 26)"

    return True, "Верификация пройдена"


def main_menu():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 АНКЕТЫ")],
            [KeyboardButton(text="💑 МЭТЧИ"), KeyboardButton(text="👤 ПРОФИЛЬ")],
            [KeyboardButton(text="🔄 ЗАПОЛНИТЬ АНКЕТУ ЗАНОВО")]
        ],
        resize_keyboard=True,
        input_field_placeholder="Выбери действие 👇"
    )
    return keyboard


@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    username = message.from_user.username

    cursor.execute("SELECT is_verified, registered FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()

    if result and result[0] and result[1]:
        await message.answer(
            f"✨ С возвращением, {message.from_user.first_name}! ✨\n\nВыбери действие 👇",
            reply_markup=main_menu()
        )
    elif result and result[0] and not result[1]:
        await message.answer("✅ Верификация пройдена!\n\n👇 Как тебя зовут?")
        await state.set_state(Register.name)
    else:
        await message.answer(
            "🎓 Добро пожаловать в StudentLove! 🎓\n\n"
            "🔒 Введи номер зачётки (6 цифр)\n"
            "Первые 2 цифры - год поступления (20-26)\n\n"
            "✏️ Пример: 201234"
        )
        await state.set_state(Register.student_card)


@dp.message(Register.student_card)
async def check_student_card(message: types.Message, state: FSMContext):
    card_number = message.text.strip()
    user_id = message.from_user.id
    username = message.from_user.username

    is_valid, result = verify_student_card(card_number)
    if not is_valid:
        await message.answer(f"❌ {result}\n\n👇 Попробуй снова:")
        return

    cursor.execute("SELECT user_id FROM users WHERE student_card = ?", (card_number,))
    existing = cursor.fetchone()
    if existing and existing[0] != user_id:
        await message.answer("❌ Этот номер зачётки уже зарегистрирован!\n\n👇 Введи свой номер:")
        return

    await state.update_data(student_card=card_number)
    cursor.execute('''
        INSERT OR REPLACE INTO users (user_id, telegram_username, student_card, is_verified, registered)
        VALUES (?, ?, ?, 1, 0)
    ''', (user_id, username, card_number))
    conn.commit()

    await message.answer("✅ Студенческий билет подтверждён!\n\n👇 Как тебя зовут?")
    await state.set_state(Register.name)


@dp.message(Register.name)
async def reg_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="👨 Парень"), KeyboardButton(text="👩 Девушка")]],
        resize_keyboard=True
    )
    await message.answer("👇 Твой пол:", reply_markup=kb)
    await state.set_state(Register.gender)


@dp.message(Register.gender)
async def reg_gender(message: types.Message, state: FSMContext):
    gender_map = {"👨 Парень": "Мужской", "👩 Девушка": "Женский"}
    if message.text not in gender_map:
        await message.answer("❌ Выбери из кнопок!")
        return
    await state.update_data(gender=gender_map[message.text])

    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👨 Парней")],
            [KeyboardButton(text="👩 Девушек")],
            [KeyboardButton(text="🔄 Без разницы")]
        ],
        resize_keyboard=True
    )
    await message.answer("👇 Кого хочешь искать?", reply_markup=kb)
    await state.set_state(Register.search_gender)


@dp.message(Register.search_gender)
async def reg_search_gender(message: types.Message, state: FSMContext):
    search_map = {"👨 Парней": "Мужской", "👩 Девушек": "Женский", "🔄 Без разницы": "Любой"}
    if message.text not in search_map:
        await message.answer("❌ Выбери из кнопок!")
        return
    await state.update_data(search_gender=search_map[message.text])

    await message.answer("📚 В какой группе учишься?\n\nПример: 22-УСБ, 21-ИС, 20-ПИН")
    await state.set_state(Register.study_group)


@dp.message(Register.study_group)
async def reg_group(message: types.Message, state: FSMContext):
    await state.update_data(study_group=message.text.upper())
    await message.answer("📝 Расскажи о себе\n\nЧем увлекаешься? (до 200 символов)")
    await state.set_state(Register.bio)


@dp.message(Register.bio)
async def reg_bio(message: types.Message, state: FSMContext):
    await state.update_data(bio=message.text[:200])
    await message.answer("📸 Отправь своё фото")
    await state.set_state(Register.photo)


@dp.message(Register.photo, F.photo)
async def reg_photo(message: types.Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    data = await state.get_data()
    user_id = message.from_user.id
    username = message.from_user.username

    cursor.execute('''
        UPDATE users 
        SET telegram_username = ?, name = ?, gender = ?, search_gender = ?, 
            study_group = ?, bio = ?, photo_id = ?, registered = 1
        WHERE user_id = ?
    ''', (username, data['name'], data['gender'], data['search_gender'],
          data['study_group'], data['bio'], photo_id, user_id))
    conn.commit()

    await message.answer(
        f"✅ Анкета создана!\n\n"
        f"👤 {data['name']}\n"
        f"📚 Группа: {data['study_group']}\n"
        f"🎯 Ищет: {data['search_gender']}\n\n"
        f"👇 Выбери действие",
        reply_markup=main_menu()
    )
    await state.clear()


# ========== ПРОСМОТР АНКЕТ (РАНДОМ) ==========
@dp.message(F.text == "🔍 АНКЕТЫ")
async def view_profiles(message: types.Message):
    user_id = message.from_user.id

    cursor.execute("SELECT registered, is_verified, search_gender FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    if not user or not user[1]:
        await message.answer("❌ Сначала пройди верификацию через /start")
        return

    if not user[0]:
        await message.answer("❌ Сначала заполни анкету через /start")
        return

    search_gender = user[2]

    if search_gender == "Любой":
        gender_filter = ""
    else:
        gender_filter = f"AND gender = '{search_gender}'"

    cursor.execute(f'''
        SELECT user_id, name, study_group, bio, photo_id, gender FROM users 
        WHERE user_id != ? AND registered = 1 AND is_verified = 1
        AND user_id NOT IN (SELECT to_user FROM likes WHERE from_user = ?)
        {gender_filter}
    ''', (user_id, user_id))
    profiles = cursor.fetchall()

    if not profiles:
        await message.answer("😔 Новых анкет пока нет!\n\nЗагляни позже 👥")
        return

    # РАНДОМНЫЙ ПОКАЗ
    random.shuffle(profiles)

    await show_profile(message.chat.id, profiles[0], 0, profiles, user_id)


async def show_profile(chat_id, profile, index, profiles, user_id=None):
    profile_user_id, name, study_group, bio, photo_id, gender = profile
    gender_icon = "👨" if gender == "Мужской" else "👩"

    caption = f"{gender_icon} {name}\n📚 {study_group}\n📖 {bio[:100]}"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❤️", callback_data=f"like_{profile_user_id}_{index}"),
         InlineKeyboardButton(text="❌", callback_data=f"skip_{index}")]
    ])

    if photo_id:
        await bot.send_photo(chat_id, photo_id, caption=caption, reply_markup=keyboard)
    else:
        await bot.send_message(chat_id, caption, reply_markup=keyboard)


# ========== ЛАЙКИ С УВЕДОМЛЕНИЯМИ ==========
@dp.callback_query(lambda c: c.data.startswith('like_'))
async def process_like(callback: types.CallbackQuery):
    _, to_user, index = callback.data.split('_')
    from_user = callback.from_user.id
    to_user = int(to_user)

    # Убираем кнопки
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except:
        pass

    cursor.execute("INSERT OR IGNORE INTO likes (from_user, to_user, liked) VALUES (?, ?, 1)", (from_user, to_user))
    conn.commit()

    # Обезличенное уведомление
    cursor.execute("SELECT seen FROM likes WHERE from_user = ? AND to_user = ?", (from_user, to_user))
    like_data = cursor.fetchone()

    if like_data and not like_data[0]:
        await bot.send_message(
            to_user,
            "💕 Кто-то лайкнул твою анкету!\n\n"
            "Смотри анкеты, может быть это взаимно? 💘"
        )
        cursor.execute("UPDATE likes SET seen = 1 WHERE from_user = ? AND to_user = ?", (from_user, to_user))
        conn.commit()

    # Проверка мэтча
    cursor.execute("SELECT * FROM likes WHERE from_user = ? AND to_user = ? AND liked = 1", (to_user, from_user))
    if cursor.fetchone():
        cursor.execute("INSERT OR IGNORE INTO matches (user1, user2) VALUES (?, ?)",
                       (min(from_user, to_user), max(from_user, to_user)))
        conn.commit()

        cursor.execute("SELECT name, telegram_username FROM users WHERE user_id = ?", (to_user,))
        match_data = cursor.fetchone()
        match_name = match_data[0]
        match_username = match_data[1]

        cursor.execute("SELECT name FROM users WHERE user_id = ?", (from_user,))
        from_user_name = cursor.fetchone()[0]

        if match_username:
            await bot.send_message(from_user, f"💘 Мэтч с {match_name}!\n\n📱 @{match_username}")
            await bot.send_message(to_user, f"💘 Мэтч с {from_user_name}!\n\n📱 @{callback.from_user.username}")
        else:
            await bot.send_message(from_user, f"💘 Мэтч с {match_name}!")
            await bot.send_message(to_user, f"💘 Мэтч с {from_user_name}!")

    await callback.answer("❤️ Лайк отправлен!", show_alert=False)

    # Следующая анкета
    cursor.execute("SELECT search_gender FROM users WHERE user_id = ?", (from_user,))
    search_gender = cursor.fetchone()[0]

    if search_gender == "Любой":
        gender_filter = ""
    else:
        gender_filter = f"AND gender = '{search_gender}'"

    cursor.execute(f'''
        SELECT user_id, name, study_group, bio, photo_id, gender FROM users 
        WHERE user_id != ? AND registered = 1 AND is_verified = 1
        AND user_id NOT IN (SELECT to_user FROM likes WHERE from_user = ?)
        {gender_filter}
    ''', (from_user, from_user))
    profiles = cursor.fetchall()

    if profiles:
        random.shuffle(profiles)
        await show_profile(callback.message.chat.id, profiles[0], 0, profiles, from_user)
    else:
        await callback.message.answer("🎉 Ты всё посмотрел! Зайди позже 🚀")


@dp.callback_query(lambda c: c.data.startswith('skip_'))
async def process_skip(callback: types.CallbackQuery):
    from_user = callback.from_user.id

    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except:
        pass

    await callback.answer("❌ Пропущено", show_alert=False)

    cursor.execute("SELECT search_gender FROM users WHERE user_id = ?", (from_user,))
    search_gender = cursor.fetchone()[0]

    if search_gender == "Любой":
        gender_filter = ""
    else:
        gender_filter = f"AND gender = '{search_gender}'"

    cursor.execute(f'''
        SELECT user_id, name, study_group, bio, photo_id, gender FROM users 
        WHERE user_id != ? AND registered = 1 AND is_verified = 1
        AND user_id NOT IN (SELECT to_user FROM likes WHERE from_user = ?)
        {gender_filter}
    ''', (from_user, from_user))
    profiles = cursor.fetchall()

    if profiles:
        random.shuffle(profiles)
        await show_profile(callback.message.chat.id, profiles[0], 0, profiles, from_user)
    else:
        await callback.message.answer("🎉 Анкеты закончились!")


# ========== МОИ МЭТЧИ ==========
@dp.message(F.text == "💑 МЭТЧИ")
async def my_matches(message: types.Message):
    user_id = message.from_user.id

    cursor.execute("SELECT registered, is_verified FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    if not user or not user[1] or not user[0]:
        await message.answer("❌ Сначала создай анкету через /start")
        return

    cursor.execute('''
        SELECT user2 FROM matches WHERE user1 = ?
        UNION
        SELECT user1 FROM matches WHERE user2 = ?
    ''', (user_id, user_id))
    matches = cursor.fetchall()

    if not matches:
        await message.answer("💔 Пока нет мэтчей!\n\n🔍 Смотри анкеты и ставь лайки!")
        return

    text = "💑 Твои мэтчи:\n\n"
    for match in matches:
        cursor.execute("SELECT name, study_group, telegram_username FROM users WHERE user_id = ?", (match[0],))
        user = cursor.fetchone()
        if user:
            username_display = f" @{user[2]}" if user[2] else ""
            text += f"👤 {user[0]} | 📚 {user[1]}{username_display}\n"

    await message.answer(text)


# ========== МОЙ ПРОФИЛЬ ==========
@dp.message(F.text == "👤 ПРОФИЛЬ")
async def my_profile(message: types.Message):
    user_id = message.from_user.id
    cursor.execute('''
        SELECT name, gender, search_gender, study_group, bio, photo_id, telegram_username 
        FROM users WHERE user_id = ? AND registered = 1
    ''', (user_id,))
    user = cursor.fetchone()

    if not user:
        await message.answer("❌ Анкета не найдена!\n\nНапиши /start")
        return

    name, gender, search_gender, study_group, bio, photo_id, username = user
    gender_icon = "👨" if gender == "Мужской" else "👩"

    text = f"{gender_icon} {name}\n📚 {study_group}\n🎯 Ищет: {search_gender}\n📖 {bio}\n📱 @{username if username else 'не указан'}"

    if photo_id:
        await bot.send_photo(message.chat.id, photo_id, caption=text)
    else:
        await message.answer(text)


# ========== ЗАПОЛНИТЬ АНКЕТУ ЗАНОВО ==========
@dp.message(F.text == "🔄 ЗАПОЛНИТЬ АНКЕТУ ЗАНОВО")
async def reset_profile(message: types.Message, state: FSMContext):
    user_id = message.from_user.id

    cursor.execute('''
        UPDATE users 
        SET name = NULL, gender = NULL, search_gender = NULL, 
            study_group = NULL, bio = NULL, photo_id = NULL, registered = 0
        WHERE user_id = ?
    ''', (user_id,))

    cursor.execute("DELETE FROM likes WHERE from_user = ? OR to_user = ?", (user_id, user_id))
    cursor.execute("DELETE FROM matches WHERE user1 = ? OR user2 = ?", (user_id, user_id))
    conn.commit()

    await message.answer("🔄 Старая анкета удалена!\n\n👇 Как тебя зовут?")
    await state.set_state(Register.name)


# ========== ЗАПУСК ==========
async def main():
    print("✅ Бот StudentLove успешно запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())