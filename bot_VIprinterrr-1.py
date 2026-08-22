import asyncio
import logging
import json
import os
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message, CallbackQuery
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

# --- КОНФИГ ---
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()  # Токен задаётся через секрет BOT_TOKEN
OPERATOR_CHAT_ID = 2049718168  # ID канала/оператора
CHANNEL_LINK = "https://t.me/VIprinterr"  # Ссылка на канал

# --- ХРАНИЛИЩЕ ДИАЛОГОВ ---
DIALOGS_FILE = "dialogs.json"

def load_dialogs():
    if os.path.exists(DIALOGS_FILE):
        with open(DIALOGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_dialogs(dialogs):
    with open(DIALOGS_FILE, "w", encoding="utf-8") as f:
        json.dump(dialogs, f, ensure_ascii=False, indent=2)

dialogs = load_dialogs()

# --- ИНИЦИАЛИЗАЦИЯ ---
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# --- ТОВАРЫ С САЙТА ---
PRODUCTS = {
    "svistok_v3": "Свисток «Гроза V3»",
    "spiral": "Спиральная виджет-игрушка",
}

# --- КЛАВИАТУРЫ ---
main_keyboard = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="🟢  Купить 3D-модель", callback_data="buy")],
    [InlineKeyboardButton(text="🔵  Перейти в канал", url=CHANNEL_LINK)],
    [InlineKeyboardButton(text="🟣  Информация", callback_data="info")]
])

operator_keyboard = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="🟠  Активные диалоги", callback_data="active_dialogs")],
    [InlineKeyboardButton(text="🟡  Статистика", callback_data="stats")]
])

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---
def get_dialog(user_id):
    user_id = str(user_id)
    if user_id not in dialogs:
        dialogs[user_id] = {
            "messages": [],
            "last_message": None,
            "created_at": datetime.now().isoformat(),
            "closed": False
        }
        save_dialogs(dialogs)
    return dialogs[user_id]

def add_message(user_id, text, from_user, username=None, user_fullname=None):
    user_id = str(user_id)
    dialog = get_dialog(user_id)
    dialog["messages"].append({
        "from": from_user,
        "text": text,
        "timestamp": datetime.now().isoformat(),
        "username": username,
        "user_fullname": user_fullname
    })
    dialog["last_message"] = text
    save_dialogs(dialogs)

def get_active_dialogs():
    active = []
    for user_id, data in dialogs.items():
        if data.get("messages") and not data.get("closed", False):
            last_msg = data["messages"][-1] if data["messages"] else None
            if last_msg and last_msg["from"] == "user":
                active.append({
                    "user_id": user_id,
                    "last_message": last_msg["text"][:50] + "...",
                    "timestamp": last_msg["timestamp"]
                })
    return sorted(active, key=lambda x: x["timestamp"], reverse=True)

# --- ОБРАБОТЧИКИ ---

# Команда /start
@dp.message(Command("start"))
async def cmd_start(message: Message):
    # Telegram передаёт параметр сайта как /start <payload>.
    # Например: https://t.me/VIprinterrr_bot?start=spiral
    args = message.text.split(maxsplit=1) if message.text else []
    payload = args[1].strip() if len(args) > 1 else ""
    product_name = PRODUCTS.get(payload)

    if product_name:
        user_id = message.from_user.id
        dialog = get_dialog(user_id)

        # Новый заказ начинается с чистого состояния диалога.
        dialog["closed"] = True
        save_dialogs(dialogs)

        await message.answer(
            f"🛍 <b>Вы хотите заказать прямо сейчас — {product_name}?</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="✅ Да, написать оператору",
                    callback_data=f"order_yes_{payload}"
                )],
                [InlineKeyboardButton(
                    text="⏳ Нет, позже",
                    callback_data=f"order_no_{payload}"
                )]
            ])
        )
        return

    welcome_text = (
        "👋 <b>Привет! Viprinter</b>\n\n"
        "Добро пожаловать в бота бренда <b>VI print</b>!\n"
        "Здесь ты можешь заказать 3D-модели на свой вкус или выбрать готовые варианты.\n\n"
        "Для связи с оператором нажми кнопку <b>«Купить 3D-модель»</b> и напиши сообщение.\n"
        "Мы ответим как можно быстрее! 😊"
    )
    await message.answer(welcome_text, reply_markup=main_keyboard)

# Заказ товара с сайта: «Да, написать оператору».
@dp.callback_query(F.data.startswith("order_yes_"))
async def order_yes_callback(callback: CallbackQuery):
    payload = callback.data[len("order_yes_"):]
    product_name = PRODUCTS.get(payload)

    if not product_name:
        await callback.answer("Товар не найден.", show_alert=True)
        return

    user_id = callback.from_user.id
    user_name = callback.from_user.full_name
    username = callback.from_user.username

    dialog = get_dialog(user_id)
    dialog["closed"] = False
    save_dialogs(dialogs)

    add_message(
        user_id,
        f"Хочу заказать товар: {product_name}",
        "user",
        username,
        user_name
    )

    await callback.message.answer(
        f"✅ <b>Отлично! Заказ выбран: {product_name}</b>\n\n"
        "Напишите оператору сообщение, если хотите уточнить детали. "
        "Оператор свяжется с вами.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔴 Закрыть диалог", callback_data="close_dialog")]
        ])
    )
    await callback.answer()

    try:
        await bot.send_message(
            chat_id=OPERATOR_CHAT_ID,
            text=(
                f"🛍 <b>Новый заказ с сайта!</b>\n"
                f"📦 Товар: <b>{product_name}</b>\n"
                f"👤 {user_name}\n"
                f"🆔 @{username or 'без username'}\n"
                f"ID: <code>{user_id}</code>\n"
                f"⏱ {datetime.now().strftime('%H:%M:%S')}"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="🟢 Ответить",
                    callback_data=f"reply_{user_id}"
                )],
                [InlineKeyboardButton(
                    text="🔵 Все диалоги",
                    callback_data="active_dialogs"
                )]
            ])
        )
    except Exception:
        logging.exception("Не удалось отправить оператору новый заказ")
        await callback.message.answer(
            "⚠️ Не удалось уведомить оператора. Попробуйте ещё раз позже."
        )

# Заказ товара с сайта: «Нет, позже».
@dp.callback_query(F.data.startswith("order_no_"))
async def order_no_callback(callback: CallbackQuery):
    payload = callback.data[len("order_no_"):]
    product_name = PRODUCTS.get(payload, "этот товар")

    user_id = callback.from_user.id
    dialog = get_dialog(user_id)
    dialog["closed"] = True
    save_dialogs(dialogs)

    await callback.message.answer(
        f"👍 Хорошо! Заказ <b>{product_name}</b> пока не оформляем. "
        "Когда будете готовы, просто нажмите кнопку заказа на сайте.",
        reply_markup=main_keyboard
    )
    await callback.answer()

# Кнопка "Купить 3D-модель"
@dp.callback_query(F.data == "buy")
async def buy_callback(callback: CallbackQuery):
    user_id = callback.from_user.id
    user_name = callback.from_user.full_name
    username = callback.from_user.username
    
    dialog = get_dialog(user_id)
    # Повторное нажатие «Купить 3D-модель» начинает новый диалог.
    if dialog.get("closed", False):
        dialog["closed"] = False
        save_dialogs(dialogs)
    
    await callback.message.answer(
        "✏️ <b>Напишите ваше сообщение оператору</b>\n"
        "Опишите модель, которую хотите заказать, и мы свяжемся с вами!\n\n"
        "💡 <i>Вы можете отправить текст, фото, файл или голосовое сообщение</i>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔴  Закрыть диалог", callback_data="close_dialog")]
        ])
    )
    await callback.answer()
    
    try:
        await bot.send_message(
            chat_id=OPERATOR_CHAT_ID,
            text=f"🆕 <b>Новый диалог!</b>\n"
                 f"👤 {user_name}\n"
                 f"🆔 @{username or 'без username'}\n"
                 f"ID: <code>{user_id}</code>\n"
                 f"⏱ {datetime.now().strftime('%H:%M:%S')}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🟢  Ответить", callback_data=f"reply_{user_id}")],
                [InlineKeyboardButton(text="🔵  Все диалоги", callback_data="active_dialogs")]
            ])
        )
    except Exception:
        logging.exception("Не удалось отправить уведомление о новом диалоге оператору")
        await callback.message.answer(
            "⚠️ Не удалось связаться с оператором. Попробуйте ещё раз позже.",
            reply_markup=main_keyboard
        )

# Закрытие диалога пользователем
@dp.callback_query(F.data == "close_dialog")
async def close_dialog_callback(callback: CallbackQuery):
    user_id = str(callback.from_user.id)
    if user_id in dialogs:
        dialogs[user_id]["closed"] = True
        save_dialogs(dialogs)
    
    await callback.message.answer(
        "🔒 <b>Диалог закрыт</b>\n"
        "Вы можете снова связаться с нами через кнопку «Купить 3D-модель».",
        reply_markup=main_keyboard
    )
    await callback.answer()

# Кнопка "Информация"
@dp.callback_query(F.data == "info")
async def info_callback(callback: CallbackQuery):
    info_text = (
        "🔹 <b>VI print — 3D-модели на заказ</b>\n\n"
        "✅ <b>Что мы делаем:</b>\n"
        "• Модели для игр и анимации\n"
        "• Прототипы для бизнеса\n"
        "• Персонализированные подарки\n"
        "• Архитектурные макеты\n\n"
        "💰 <b>Цены:</b>\n"
        "• От 150 ₽ за простую модель\n"
        "• Индивидуальный расчет под ваш проект\n\n"
        "⏱ <b>Сроки:</b>\n"
        "• От 1 дня\n\n"
        "📩 Для заказа нажмите <b>«Купить 3D-модель»</b>"
    )
    await callback.message.answer(info_text, reply_markup=main_keyboard)
    await callback.answer()

# --- ПЕРЕСЫЛКА СООБЩЕНИЙ ОТ ПОЛЬЗОВАТЕЛЯ К ОПЕРАТОРУ ---

@dp.message(F.text & ~F.text.startswith("/") & (F.from_user.id != OPERATOR_CHAT_ID))
async def handle_user_message(message: Message):
    user_id = message.from_user.id
    user_name = message.from_user.full_name
    username = message.from_user.username
    
    if str(user_id) in dialogs and dialogs[str(user_id)].get("closed", False):
        await message.answer(
            "🔒 Ваш диалог закрыт. Для нового заказа нажмите «Купить 3D-модель».",
            reply_markup=main_keyboard
        )
        return
    
    add_message(user_id, message.text, "user", username, user_name)
    
    forward_text = (
        f"💬 <b>Сообщение от пользователя</b>\n"
        f"👤 {user_name}\n"
        f"🆔 @{username or 'без username'}\n"
        f"ID: <code>{user_id}</code>\n"
        f"📝 {message.text}"
    )
    
    reply_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🟢  Ответить", callback_data=f"reply_{user_id}")],
        [InlineKeyboardButton(text="🔵  Все диалоги", callback_data="active_dialogs")]
    ])
    
    try:
        await bot.send_message(
            chat_id=OPERATOR_CHAT_ID,
            text=forward_text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_keyboard
        )
    except Exception:
        logging.exception("Не удалось переслать сообщение пользователя оператору")
        await message.answer(
            "⚠️ Не удалось отправить сообщение оператору. Попробуйте ещё раз.",
            reply_markup=main_keyboard
        )
        return
    
    await message.answer(
        "✅ <b>Ваше сообщение отправлено оператору!</b>\nОжидайте ответа.",
        reply_markup=main_keyboard
    )

# Обработка медиа
@dp.message(F.photo | F.document | F.voice | F.video)
async def handle_media_message(message: Message):
    user_id = message.from_user.id
    user_name = message.from_user.full_name
    username = message.from_user.username
    
    if str(user_id) in dialogs and dialogs[str(user_id)].get("closed", False):
        await message.answer("🔒 Диалог закрыт.", reply_markup=main_keyboard)
        return
    
    media_type = "📷 Фото" if message.photo else "📄 Файл" if message.document else "🎤 Голосовое" if message.voice else "🎥 Видео"
    caption = f"💬 <b>{media_type} от пользователя</b>\n👤 {user_name}\n🆔 @{username or 'без username'}\nID: <code>{user_id}</code>"
    
    reply_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🟢  Ответить", callback_data=f"reply_{user_id}")]
    ])
    
    if message.photo:
        await bot.send_photo(OPERATOR_CHAT_ID, message.photo[-1].file_id, caption=caption, reply_markup=reply_keyboard)
    elif message.document:
        await bot.send_document(OPERATOR_CHAT_ID, message.document.file_id, caption=caption, reply_markup=reply_keyboard)
    elif message.voice:
        await bot.send_voice(OPERATOR_CHAT_ID, message.voice.file_id, caption=caption, reply_markup=reply_keyboard)
    elif message.video:
        await bot.send_video(OPERATOR_CHAT_ID, message.video.file_id, caption=caption, reply_markup=reply_keyboard)
    
    await message.answer("✅ Сообщение отправлено оператору!", reply_markup=main_keyboard)

# --- ОБРАБОТКА ОТВЕТОВ ОПЕРАТОРА ---

user_states = {}

@dp.callback_query(F.data.startswith("reply_"))
async def reply_to_user(callback: CallbackQuery):
    if callback.from_user.id != OPERATOR_CHAT_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    user_id = int(callback.data.split("_")[1])
    try:
        user = await bot.get_chat(user_id)
        user_name = user.full_name or "Пользователь"
    except:
        user_name = "Неизвестный"
    
    dialog = get_dialog(user_id)
    history_text = f"📋 <b>История диалога с {user_name}</b> (ID: {user_id})\n\n"
    
    last_messages = dialog["messages"][-10:]
    for msg in last_messages:
        sender = "👤 Пользователь" if msg["from"] == "user" else "🛠 Оператор"
        time = msg["timestamp"][11:16] if "timestamp" in msg else ""
        history_text += f"{sender} ({time}): {msg['text'][:80]}\n"
    
    if not last_messages:
        history_text += "📭 Сообщений пока нет"
    
    await callback.message.answer(
        history_text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🟢  Написать ответ", callback_data=f"send_reply_{user_id}")],
            [InlineKeyboardButton(text="🔴  Закрыть диалог", callback_data=f"close_user_dialog_{user_id}")],
            [InlineKeyboardButton(text="🔵  Все диалоги", callback_data="active_dialogs")]
        ])
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("send_reply_"))
async def send_reply_to_user(callback: CallbackQuery):
    if callback.from_user.id != OPERATOR_CHAT_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    user_id = int(callback.data.split("_")[2])
    await callback.message.answer(
        f"✏️ <b>Напишите ответ пользователю</b> (ID: {user_id})",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔴  Отмена", callback_data="cancel_reply")]
        ])
    )
    await callback.answer()
    user_states[callback.from_user.id] = f"operator_reply_{user_id}"

@dp.callback_query(F.data == "cancel_reply")
async def cancel_reply(callback: CallbackQuery):
    user_states.pop(callback.from_user.id, None)
    await callback.message.answer("🔙 Отправка сообщения отменена.")
    await callback.answer()

@dp.message(F.text & ~F.text.startswith("/"))
async def handle_operator_reply(message: Message):
    user_id = message.from_user.id
    state = user_states.get(user_id)
    
    if state and state.startswith("operator_reply_"):
        target_user_id = int(state.split("_")[2])
        
        add_message(target_user_id, message.text, "operator")
        
        await bot.send_message(
            chat_id=target_user_id,
            text=f"📨 <b>Ответ оператора:</b>\n{message.text}",
            parse_mode=ParseMode.HTML
        )
        
        await message.answer("✅ Сообщение отправлено пользователю.")
        user_states.pop(user_id, None)
        return
    
    if user_id == OPERATOR_CHAT_ID:
        await message.answer("👋 Используйте кнопки", reply_markup=operator_keyboard)

@dp.callback_query(F.data.startswith("close_user_dialog_"))
async def close_user_dialog(callback: CallbackQuery):
    if callback.from_user.id != OPERATOR_CHAT_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    user_id = callback.data.split("_")[3]
    if user_id in dialogs:
        dialogs[user_id]["closed"] = True
        save_dialogs(dialogs)
    await callback.message.answer(f"🔒 Диалог с пользователем {user_id} закрыт.")
    await callback.answer()

# --- КОМАНДЫ ДЛЯ ОПЕРАТОРА ---

@dp.message(Command("operator"))
async def operator_command(message: Message):
    if message.from_user.id != OPERATOR_CHAT_ID:
        return
    await message.answer(
        "🛠 <b>Панель оператора</b>\n\n"
        "Выберите нужный раздел или используйте команды:\n"
        "/dialogs — активные диалоги\n"
        "/stats — статистика бота",
        reply_markup=operator_keyboard
    )

@dp.message(Command("dialogs"))
async def operator_dialogs_command(message: Message):
    if message.from_user.id != OPERATOR_CHAT_ID:
        return
    active = get_active_dialogs()
    if not active:
        await message.answer("📭 Нет активных диалогов.", reply_markup=operator_keyboard)
        return

    text = "📋 <b>Активные диалоги</b>\n\n"
    dialog_buttons = []
    for dialog in active[:20]:
        user_id = dialog["user_id"]
        try:
            user = await bot.get_chat(int(user_id))
            name = user.full_name or "Неизвестный"
        except Exception:
            name = "Неизвестный"
        text += (
            f"👤 {name} (ID: {user_id})\n"
            f"📝 {dialog['last_message']}\n"
            f"⏱ {dialog['timestamp'][11:16]}\n\n"
        )
        dialog_buttons.append([
            InlineKeyboardButton(
                text=f"🟢 Открыть диалог: {name[:24]}",
                callback_data=f"reply_{user_id}"
            )
        ])
    dialog_buttons.append([
        InlineKeyboardButton(text="🔙 В меню оператора", callback_data="operator_menu")
    ])
    await message.answer(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=dialog_buttons)
    )

@dp.message(Command("stats"))
async def operator_stats_command(message: Message):
    if message.from_user.id != OPERATOR_CHAT_ID:
        return
    total_users = len(dialogs)
    total_messages = sum(len(d["messages"]) for d in dialogs.values())
    active = len(get_active_dialogs())
    stats_text = (
        "📊 <b>Статистика</b>\n\n"
        f"👥 Всего пользователей: {total_users}\n"
        f"💬 Всего сообщений: {total_messages}\n"
        f"📨 Активных диалогов: {active}"
    )
    await message.answer(stats_text, parse_mode=ParseMode.HTML, reply_markup=operator_keyboard)

@dp.callback_query(F.data == "active_dialogs")
async def show_active_dialogs(callback: CallbackQuery):
    if callback.from_user.id != OPERATOR_CHAT_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    active = get_active_dialogs()
    if not active:
        await callback.message.answer("📭 Нет активных диалогов.")
        await callback.answer()
        return
    
    text = "📋 <b>Активные диалоги</b>\n\n"
    dialog_buttons = []
    for dialog in active[:20]:
        user_id = dialog["user_id"]
        try:
            user = await bot.get_chat(int(user_id))
            name = user.full_name or "Unknown"
        except:
            name = "Неизвестный"
        text += f"👤 {name} (ID: {user_id})\n📝 {dialog['last_message']}\n⏱ {dialog['timestamp'][11:16]}\n\n"
        dialog_buttons.append([
            InlineKeyboardButton(
                text=f"🟢 Открыть диалог: {name[:24]}",
                callback_data=f"reply_{user_id}"
            )
        ])
    dialog_buttons.append([
        InlineKeyboardButton(text="🔙 В меню оператора", callback_data="operator_menu")
    ])
    await callback.message.answer(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=dialog_buttons)
    )
    await callback.answer()

@dp.callback_query(F.data == "operator_menu")
async def operator_menu_callback(callback: CallbackQuery):
    if callback.from_user.id != OPERATOR_CHAT_ID:
        await callback.answer()
        return
    await callback.message.answer(
        "🛠 <b>Панель оператора</b>",
        reply_markup=operator_keyboard
    )
    await callback.answer()

@dp.callback_query(F.data == "stats")
async def show_stats(callback: CallbackQuery):
    if callback.from_user.id != OPERATOR_CHAT_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    total_users = len(dialogs)
    total_messages = sum(len(d["messages"]) for d in dialogs.values())
    active = len(get_active_dialogs())
    
    stats_text = (
        "📊 <b>Статистика</b>\n\n"
        f"👥 Всего пользователей: {total_users}\n"
        f"💬 Всего сообщений: {total_messages}\n"
        f"📨 Активных диалогов: {active}"
    )
    await callback.message.answer(stats_text, parse_mode=ParseMode.HTML)
    await callback.answer()

# --- ЗАПУСК ---
async def main():
    logging.basicConfig(level=logging.INFO)
    print("🤖 Бот VI Print запущен!")
    print(f"📢 Канал: {CHANNEL_LINK}")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())