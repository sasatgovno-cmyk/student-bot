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

TOKEN = os.getenv('BOT_TOKEN')
bot = Bot(token=TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
logging.basicConfig(level=logging.INFO)

conn = sqlite3.connect('dating.db', check_same_thread=False)
cursor = conn.cursor()

# ========== СОЗДАНИЕ ТАБЛИЦ И МИГРАЦИИ ==========

# Таблица пользователей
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

# Миграция: добавляем колонку complaints
try:
    cursor.execute("ALTER TABLE users ADD COLUMN complaints INTEGER DEFAULT 0")
    conn.commit()
    print("✅ Добавлена колонка complaints в users")
except:
    print("⚠️ Колонка complaints уже существует")

# Таблица лайков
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

# Миграция: добавляем колонку viewed в likes
try:
    cursor.execute("ALTER TABLE likes ADD COLUMN viewed BOOLEAN DEFAULT 0")
    conn.commit()
    print("✅ Добавлена колонка viewed в likes")
except:
    print("⚠️ Колонка viewed уже существует")

# Таблица мэтчей
cursor.execute('''
    CREATE TABLE IF NOT EXISTS matches (
        user1 INTEGER,
        user2 INTEGER,
        PRIMARY KEY (user1, user2)
    )
''')

# Таблица пропусков
cursor.execute('''
    CREATE TABLE IF NOT EXISTS skips (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_user INTEGER,
        to_user INTEGER,
        UNIQUE(from_user, to_user)
    )
''')

# Таблица жалоб
cursor.execute('''
    CREATE TABLE IF NOT EXISTS complaints_table (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_user INTEGER,
        to_user INTEGER,
        reason TEXT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(from_user, to_user)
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
    if not card_number.isdigit():
        return False, "Только цифры!"
    if len(card_number) != 6:
        return False, "6 цифр!"
    entry_year = int(card_number[:2])
    if entry_year < 20 or entry_year > 26:
        return False, "Год поступления от 2020 до 2026 (первые 2 цифры 20-26)"
    return True, "✅"


def main_menu():
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 АНКЕТЫ")],
            [KeyboardButton(text="💑 МЭТЧИ"), KeyboardButton(text="👤 ПРОФИЛЬ")],
            [KeyboardButton(text="🔄 ЗАПОЛНИТЬ АНКЕТУ ЗАНОВО")]
        ],
        resize_keyboard=True
    )
    return keyboard


@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    username = message.from_user.username
    cursor.execute("SELECT is_verified, registered FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    if result and result[0] and result[1]:
        await message.answer(f"✨ С возвращением! ✨", reply_markup=main_menu())
    elif result and result[0] and not result[1]:
        await message.answer("✅ Верификация пройдена!\n👇 Как тебя зовут?")
        await state.set_state(Register.name)
    else:
        await message.answer("🎓 Введи номер зачётки (6 цифр, первые 2 цифры 20-26)\nПример: 221234")
        await state.set_state(Register.student_card)


@dp.message(Register.student_card)
async def check_student_card(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введи текст с 6 цифрами")
        return
    card_number = message.text.strip()
    user_id = message.from_user.id
    username = message.from_user.username
    is_valid, result = verify_student_card(card_number)
    if not is_valid:
        await message.answer(f"❌ {result}\nПопробуй снова:")
        return
    cursor.execute("SELECT user_id FROM users WHERE student_card = ?", (card_number,))
    if cursor.fetchone():
        await message.answer("❌ Эта зачётка уже зарегистрирована")
        return
    await state.update_data(student_card=card_number)
    cursor.execute(
        'INSERT OR REPLACE INTO users (user_id, telegram_username, student_card, is_verified, registered) VALUES (?, ?, ?, 1, 0)',
        (user_id, username, card_number))
    conn.commit()
    await message.answer("✅ Зачётка подтверждена!\n👇 Как тебя зовут?")
    await state.set_state(Register.name)


@dp.message(Register.name)
async def reg_name(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введи имя")
        return
    await state.update_data(name=message.text)
    kb = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="👨 Парень"), KeyboardButton(text="👩 Девушка")]],
                             resize_keyboard=True)
    await message.answer("👇 Твой пол:", reply_markup=kb)
    await state.set_state(Register.gender)


@dp.message(Register.gender)
async def reg_gender(message: types.Message, state: FSMContext):
    gender_map = {"👨 Парень": "Мужской", "👩 Девушка": "Женский"}
    if message.text not in gender_map:
        await message.answer("❌ Выбери из кнопок")
        return
    await state.update_data(gender=gender_map[message.text])
    kb = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="👨 Парней")], [KeyboardButton(text="👩 Девушек")],
                                       [KeyboardButton(text="🔄 Без разницы")]], resize_keyboard=True)
    await message.answer("👇 Кого ищешь?", reply_markup=kb)
    await state.set_state(Register.search_gender)


@dp.message(Register.search_gender)
async def reg_search_gender(message: types.Message, state: FSMContext):
    search_map = {"👨 Парней": "Мужской", "👩 Девушек": "Женский", "🔄 Без разницы": "Любой"}
    if message.text not in search_map:
        await message.answer("❌ Выбери из кнопок")
        return
    await state.update_data(search_gender=search_map[message.text])
    await message.answer("📚 Группа? (Пример: 22-УСБ)")
    await state.set_state(Register.study_group)


@dp.message(Register.study_group)
async def reg_group(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введи группу")
        return
    await state.update_data(study_group=message.text.upper())
    await message.answer("📝 Расскажи о себе (до 200 символов)")
    await state.set_state(Register.bio)


@dp.message(Register.bio)
async def reg_bio(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("❌ Введи описание")
        return
    await state.update_data(bio=message.text[:200])
    await message.answer("📸 Отправь фото")
    await state.set_state(Register.photo)


@dp.message(Register.photo, F.photo)
async def reg_photo(message: types.Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    data = await state.get_data()
    user_id = message.from_user.id
    username = message.from_user.username
    cursor.execute(
        'UPDATE users SET telegram_username=?, name=?, gender=?, search_gender=?, study_group=?, bio=?, photo_id=?, registered=1 WHERE user_id=?',
        (username, data['name'], data['gender'], data['search_gender'], data['study_group'], data['bio'], photo_id,
         user_id))
    conn.commit()
    await message.answer(
        f"✅ Анкета создана!\n👤 {data['name']}\n📚 {data['study_group']}\n🎯 Ищет: {data['search_gender']}",
        reply_markup=main_menu())
    await state.clear()


# ========== ПРОСМОТР АНКЕТ (СНАЧАЛА ТЕ, КТО ЛАЙКНУЛ) ==========
@dp.message(F.text == "🔍 АНКЕТЫ")
async def view_profiles(message: types.Message):
    user_id = message.from_user.id
    cursor.execute("SELECT registered, is_verified, search_gender FROM users WHERE user_id=?", (user_id,))
    user = cursor.fetchone()
    if not user or not user[1] or not user[0]:
        await message.answer("❌ Сначала создай анкету через /start")
        return
    search_gender = user[2]
    gender_filter = "" if search_gender == "Любой" else f"AND u.gender = '{search_gender}'"

    # СНАЧАЛА ПОЛУЧАЕМ ТЕХ, КТО ЛАЙКНУЛ ТЕБЯ (НО ТЫ ЕЩЁ НЕ ЛАЙКНУЛ ИХ И НЕ ПРОПУСТИЛ)
    cursor.execute(f'''
        SELECT u.user_id, u.name, u.study_group, u.bio, u.photo_id, u.gender, u.complaints 
        FROM users u
        INNER JOIN likes l ON l.from_user = u.user_id
        WHERE l.to_user = ? AND u.registered=1 AND u.is_verified=1 AND IFNULL(u.complaints,0) < 10
        AND u.user_id NOT IN (SELECT to_user FROM likes WHERE from_user=?)
        AND u.user_id NOT IN (SELECT to_user FROM skips WHERE from_user=?)
        AND l.viewed = 0
        {gender_filter}
    ''', (user_id, user_id, user_id))
    liked_you_profiles = cursor.fetchall()

    # Отмечаем их как просмотренные
    for profile in liked_you_profiles:
        cursor.execute("UPDATE likes SET viewed = 1 WHERE from_user = ? AND to_user = ?", (profile[0], user_id))
    conn.commit()

    if liked_you_profiles:
        random.shuffle(liked_you_profiles)
        await show_profile(message.chat.id, liked_you_profiles[0], 0, liked_you_profiles, user_id, from_liked=True)
        return

    # Если нет тех, кто лайкнул, показываем обычные анкеты
    cursor.execute(f'''
        SELECT user_id, name, study_group, bio, photo_id, gender, complaints FROM users 
        WHERE user_id != ? AND registered=1 AND is_verified=1 AND IFNULL(complaints,0) < 10
        AND user_id NOT IN (SELECT to_user FROM likes WHERE from_user=?)
        AND user_id NOT IN (SELECT to_user FROM skips WHERE from_user=?)
        {gender_filter.replace('u.', '')}
    ''', (user_id, user_id, user_id))
    profiles = cursor.fetchall()

    if not profiles:
        await message.answer("😔 Новых анкет пока нет!")
        return
    random.shuffle(profiles)
    await show_profile(message.chat.id, profiles[0], 0, profiles, user_id, from_liked=False)


async def show_profile(chat_id, profile, index, profiles, user_id=None, from_liked=False):
    puid, name, study_group, bio, photo_id, gender, complaints = profile
    gender_icon = "👨" if gender == "Мужской" else "👩"

    if from_liked:
        caption = f"💕 ЭТОТ ПОЛЬЗОВАТЕЛЬ ЛАЙКНУЛ ТЕБЯ! 💕\n\n{gender_icon} {name}\n📚 {study_group}\n📖 {bio[:100]}"
    else:
        caption = f"{gender_icon} {name}\n📚 {study_group}\n📖 {bio[:100]}"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="❤️", callback_data=f"like_{puid}_{index}"),
            InlineKeyboardButton(text="❌", callback_data=f"skip_{puid}_{index}"),
            InlineKeyboardButton(text="🚨", callback_data=f"complaint_{puid}_{index}")
        ]
    ])
    if photo_id:
        await bot.send_photo(chat_id, photo_id, caption=caption, reply_markup=keyboard)
    else:
        await bot.send_message(chat_id, caption, reply_markup=keyboard)


# ========== ЛАЙК ==========
@dp.callback_query(lambda c: c.data.startswith('like_'))
async def process_like(callback: types.CallbackQuery):
    _, to_user, index = callback.data.split('_')
    from_user = callback.from_user.id
    to_user = int(to_user)
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except:
        pass

    cursor.execute("SELECT * FROM likes WHERE from_user=? AND to_user=?", (from_user, to_user))
    existing = cursor.fetchone()

    if not existing:
        cursor.execute("INSERT INTO likes (from_user, to_user, liked) VALUES (?, ?, 1)", (from_user, to_user))
        conn.commit()

        # УВЕДОМЛЕНИЕ ТОМУ, КОГО ЛАЙКНУЛИ
        await bot.send_message(
            to_user,
            "💕 Кто-то лайкнул твою анкету!\n\nНажми 🔍 АНКЕТЫ, чтобы посмотреть, кто это! 💘"
        )

    # Проверяем взаимность
    cursor.execute("SELECT * FROM likes WHERE from_user=? AND to_user=? AND liked=1", (to_user, from_user))
    if cursor.fetchone():
        cursor.execute("INSERT OR IGNORE INTO matches (user1, user2) VALUES (?, ?)",
                       (min(from_user, to_user), max(from_user, to_user)))
        conn.commit()
        cursor.execute("SELECT name, telegram_username FROM users WHERE user_id=?", (to_user,))
        match_data = cursor.fetchone()
        if match_data:
            match_name, match_username = match_data
            cursor.execute("SELECT name FROM users WHERE user_id=?", (from_user,))
            from_user_name = cursor.fetchone()[0]
            if match_username:
                await bot.send_message(from_user, f"💘 Мэтч с {match_name}!\n📱 @{match_username}")
                await bot.send_message(to_user, f"💘 Мэтч с {from_user_name}!\n📱 @{callback.from_user.username}")
            else:
                await bot.send_message(from_user, f"💘 Мэтч с {match_name}!")
                await bot.send_message(to_user, f"💘 Мэтч с {from_user_name}!")

    await callback.answer("❤️ Лайк!", show_alert=False)
    await load_next_profile(callback, from_user)


# ========== ПРОПУСК ==========
@dp.callback_query(lambda c: c.data.startswith('skip_'))
async def process_skip(callback: types.CallbackQuery):
    _, to_user, index = callback.data.split('_')
    from_user = callback.from_user.id
    to_user = int(to_user)
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except:
        pass
    cursor.execute("INSERT OR IGNORE INTO skips (from_user, to_user) VALUES (?, ?)", (from_user, to_user))
    conn.commit()
    await callback.answer("❌ Пропущено", show_alert=False)
    await load_next_profile(callback, from_user)


# ========== ЖАЛОБА ==========
@dp.callback_query(lambda c: c.data.startswith('complaint_'))
async def process_complaint(callback: types.CallbackQuery):
    _, to_user, index = callback.data.split('_')
    from_user = callback.from_user.id
    to_user = int(to_user)
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except:
        pass
    cursor.execute("INSERT OR IGNORE INTO complaints_table (from_user, to_user, reason) VALUES (?, ?, ?)",
                   (from_user, to_user, "неприемлемый контент"))
    cursor.execute("UPDATE users SET complaints = IFNULL(complaints,0) + 1 WHERE user_id = ?", (to_user,))
    conn.commit()
    cursor.execute("SELECT complaints FROM users WHERE user_id = ?", (to_user,))
    complaints_count = cursor.fetchone()
    if complaints_count and complaints_count[0] >= 10:
        cursor.execute(
            "UPDATE users SET registered = 0, name = NULL, bio = NULL, photo_id = NULL, study_group = NULL, complaints = 0 WHERE user_id = ?",
            (to_user,))
        conn.commit()
        await bot.send_message(to_user,
                               "🚨 Твоя анкета скрыта из-за большого количества жалоб. Чтобы восстановить, нажми /start и заполни анкету заново.")
    await callback.answer("🚨 Жалоба отправлена", show_alert=False)
    await load_next_profile(callback, from_user)


async def load_next_profile(callback, from_user):
    cursor.execute("SELECT search_gender FROM users WHERE user_id=?", (from_user,))
    result = cursor.fetchone()
    if not result:
        return
    search_gender = result[0]
    gender_filter = "" if search_gender == "Любой" else f"AND u.gender = '{search_gender}'"

    # Сначала проверяем, есть ли ещё анкеты от тех, кто лайкнул
    cursor.execute(f'''
        SELECT u.user_id, u.name, u.study_group, u.bio, u.photo_id, u.gender, u.complaints 
        FROM users u
        INNER JOIN likes l ON l.from_user = u.user_id
        WHERE l.to_user = ? AND u.registered=1 AND u.is_verified=1 AND IFNULL(u.complaints,0) < 10
        AND u.user_id NOT IN (SELECT to_user FROM likes WHERE from_user=?)
        AND u.user_id NOT IN (SELECT to_user FROM skips WHERE from_user=?)
        AND l.viewed = 0
        {gender_filter}
    ''', (from_user, from_user, from_user))
    liked_you_profiles = cursor.fetchall()

    for profile in liked_you_profiles:
        cursor.execute("UPDATE likes SET viewed = 1 WHERE from_user = ? AND to_user = ?", (profile[0], from_user))
    conn.commit()

    if liked_you_profiles:
        random.shuffle(liked_you_profiles)
        await show_profile(callback.message.chat.id, liked_you_profiles[0], 0, liked_you_profiles, from_user,
                           from_liked=True)
        return

    # Если нет, показываем обычные
    cursor.execute(f'''
        SELECT user_id, name, study_group, bio, photo_id, gender, complaints FROM users 
        WHERE user_id != ? AND registered=1 AND is_verified=1 AND IFNULL(complaints,0) < 10
        AND user_id NOT IN (SELECT to_user FROM likes WHERE from_user=?)
        AND user_id NOT IN (SELECT to_user FROM skips WHERE from_user=?)
        {gender_filter.replace('u.', '')}
    ''', (from_user, from_user, from_user))
    profiles = cursor.fetchall()

    if profiles:
        random.shuffle(profiles)
        await show_profile(callback.message.chat.id, profiles[0], 0, profiles, from_user, from_liked=False)
    else:
        await callback.message.answer("🎉 Анкеты закончились!")


# ========== МОИ МЭТЧИ ==========
@dp.message(F.text == "💑 МЭТЧИ")
async def my_matches(message: types.Message):
    user_id = message.from_user.id
    cursor.execute("SELECT registered, is_verified FROM users WHERE user_id=?", (user_id,))
    user = cursor.fetchone()
    if not user or not user[1] or not user[0]:
        await message.answer("❌ Сначала создай анкету через /start")
        return
    cursor.execute('SELECT user2 FROM matches WHERE user1=? UNION SELECT user1 FROM matches WHERE user2=?',
                   (user_id, user_id))
    matches = cursor.fetchall()
    if not matches:
        await message.answer("💔 Пока нет мэтчей!")
        return
    text = "💑 Твои мэтчи:\n\n"
    for match in matches:
        cursor.execute("SELECT name, study_group, telegram_username FROM users WHERE user_id=?", (match[0],))
        u = cursor.fetchone()
        if u:
            text += f"👤 {u[0]} | 📚 {u[1]} @{u[2] if u[2] else 'без юзернейма'}\n"
    await message.answer(text)


# ========== ПРОФИЛЬ ==========
@dp.message(F.text == "👤 ПРОФИЛЬ")
async def my_profile(message: types.Message):
    user_id = message.from_user.id
    cursor.execute(
        'SELECT name, gender, search_gender, study_group, bio, photo_id, telegram_username FROM users WHERE user_id=? AND registered=1',
        (user_id,))
    user = cursor.fetchone()
    if not user:
        await message.answer("❌ Анкета не найдена!\nНапиши /start")
        return
    name, gender, search_gender, study_group, bio, photo_id, username = user
    gender_icon = "👨" if gender == "Мужской" else "👩"
    text = f"{gender_icon} {name}\n📚 {study_group}\n🎯 Ищет: {search_gender}\n📖 {bio}\n📱 @{username or 'не указан'}"
    if photo_id:
        await bot.send_photo(message.chat.id, photo_id, caption=text)
    else:
        await message.answer(text)


# ========== ПЕРЕЗАПОЛНЕНИЕ ==========
@dp.message(F.text == "🔄 ЗАПОЛНИТЬ АНКЕТУ ЗАНОВО")
async def reset_profile(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    cursor.execute(
        'UPDATE users SET name=NULL, gender=NULL, search_gender=NULL, study_group=NULL, bio=NULL, photo_id=NULL, registered=0, complaints=0 WHERE user_id=?',
        (user_id,))
    cursor.execute("DELETE FROM likes WHERE from_user=? OR to_user=?", (user_id, user_id))
    cursor.execute("DELETE FROM matches WHERE user1=? OR user2=?", (user_id, user_id))
    cursor.execute("DELETE FROM skips WHERE from_user=? OR to_user=?", (user_id, user_id))
    conn.commit()
    await message.answer("🔄 Анкета удалена!\n👇 Как тебя зовут?")
    await state.set_state(Register.name)


async def main():
    print("✅ Бот StudentLove запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())