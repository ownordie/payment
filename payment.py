import asyncio
import re
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramBadRequest

API_TOKEN = "8344973425:AAHDMGnR74XcnRlzi0D8tB-G-V4o5_AXaz0"
ADMIN_ID = 8159967770  # Ваш ID

bot = Bot(token=API_TOKEN)
dp = Dispatcher()

# ======== Хранилища ========
applications = {}
archived_applications = {}
application_counter = 1
user_stats = {}
statuses = {}
admin_messages = {}
user_messages = {}

STEP_TEXTS = [
    "📌 Шаг 1/4: Введите юзер воркера (обязательно с @):",
    "📌 Шаг 2/4: Введите ссылки на NFT (через запятую, можно несколько):",
    "📌 Шаг 3/4: Отправьте скрины передачи NFT (можно несколько фото). После отправки всех фото нажмите ➡️ Далее.",
    "📌 Шаг 4/4: Введите адрес TON-кошелька:"
]

# ======== Меню и кнопки ========
def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Мой профиль", callback_data="profile")],
        [InlineKeyboardButton(text="💸 Мои выплаты", callback_data="my_payouts")],
        [InlineKeyboardButton(text="📤 Создать выплату", callback_data="create_payout")],
        [InlineKeyboardButton(text="➕ Добавить к существующей", callback_data="add_existing")],
        [InlineKeyboardButton(text="🔍 Просмотреть текущую заявку", callback_data="view_current")]
    ])

def back_button():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

def next_step_button():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➡️ Далее", callback_data="next_step")]
    ])

# ======== Вспомогательные функции ========
def is_valid_ton_address(address: str) -> bool:
    if address.startswith("EQ"):
        return re.fullmatch(r"EQ[A-Za-z0-9_-]{48,}", address) is not None
    if address.startswith("0:"):
        return re.fullmatch(r"0:[A-Fa-f0-9]{64}", address) is not None
    return False

def get_active_app(user_id: int):
    return next(
        (a for a in reversed(applications.get(user_id, []))
         if statuses.get(a["application_number"]) == "⏳ В ожидании"),
        None
    )

async def clear_user_messages(user_id: int):
    if user_messages.get(user_id):
        for msg_id in user_messages[user_id]:
            try:
                await bot.delete_message(chat_id=user_id, message_id=msg_id)
            except TelegramBadRequest:
                pass
        user_messages[user_id] = []

# ======== Старт ========
@dp.message(Command("start"))
async def start(message: types.Message):
    user_id = message.from_user.id
    if user_id not in user_stats:
        user_stats[user_id] = {"total": 0, "accepted": 0, "rejected": 0, "apps": []}
        applications[user_id] = []
    await message.answer("👋 Добро пожаловать! Выберите действие из меню:", reply_markup=main_menu())

# ======== Главное меню ========
@dp.callback_query(lambda c: c.data in {"profile", "my_payouts", "create_payout", "view_current", "back_main"})
async def menu_handler(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    data = callback.data

    if data == "profile":
        stats = user_stats.get(user_id, {"total": 0, "accepted": 0, "rejected": 0})
        text = (
            f"👤 Ваш профиль\n\n"
            f"📊 Всего заявок: {stats['total']}\n"
            f"✅ Одобрено: {stats['accepted']}\n"
            f"❌ Отклонено: {stats['rejected']}\n\n"
            f"💰 Ваш процент: 70%"
        )
        await callback.message.edit_text(text, reply_markup=back_button())

    elif data == "my_payouts":
        stats = user_stats.get(user_id, {"apps": []})
        if not stats["apps"]:
            text = "💸 У вас пока нет заявок."
        else:
            text = "💸 Ваши выплаты:\n\n"
            for app_num in stats["apps"]:
                status = statuses.get(app_num, "⏳ В ожидании")
                text += f"Заявка №{app_num} — {status}\n"
        await callback.message.edit_text(text, reply_markup=back_button())

    elif data == "create_payout":
        await start_create_payout(callback.message, user_id)

    elif data == "view_current":
        await view_current_application(callback.message, user_id)

    elif data == "back_main":
        await callback.message.edit_text("👋 Главное меню:", reply_markup=main_menu())

    await callback.answer()

# ======== Кнопка "Добавить к существующей" ========
@dp.callback_query(lambda c: c.data == "add_existing")
async def add_to_existing(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    active_app = get_active_app(user_id)
    if not active_app:
        await callback.message.answer("❌ У вас нет активной заявки для редактирования.", reply_markup=main_menu())
        await callback.answer()
        return

    await show_edit_menu(callback.message, user_id)
    await callback.answer()

# ======== Функция меню редактирования ========
async def show_edit_menu(message: types.Message, user_id: int):
    active_app = get_active_app(user_id)
    if not active_app: return

    data = active_app["data"]
    nft_links_text = data['nft_links'] if data['nft_links'] else "не заполнено"
    ton_address_text = data['ton_address'] if data['ton_address'] else "не заполнено"
    screens_text = f"{len(data['screens'])} фото" if data['screens'] else "не добавлены"

    summary_text = (
        f"📋 Редактирование заявки #{active_app['application_number']}:\n\n"
        f"👤 Воркeр: {data['worker']}\n"
        f"🔗 NFT ссылки: {nft_links_text}\n"
        f"💳 TON адрес: {ton_address_text}\n"
        f"📷 Скрины: {screens_text}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 Изменить воркера", callback_data="edit_field:worker")],
        [InlineKeyboardButton(text="🔗 Изменить ссылки NFT", callback_data="edit_field:nft_links")],
        [InlineKeyboardButton(text="💳 Изменить TON адрес", callback_data="edit_field:ton_address")],
        [InlineKeyboardButton(text="📷 Добавить скрины", callback_data="edit_field:screens")],
        [InlineKeyboardButton(text="📤 Отправить заявку админу", callback_data="send_admin")],
        [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="back_main")]
    ])
    await message.answer(summary_text, reply_markup=kb)

# ======== Выбор поля для редактирования ========
@dp.callback_query(lambda c: c.data.startswith("edit_field:"))
async def handle_edit_field(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    active_app = get_active_app(user_id)
    if not active_app:
        await callback.message.answer("❌ Нет активной заявки.")
        await callback.answer()
        return

    field = callback.data.split(":")[1]
    active_app["editing"] = True  # ставим флаг редактирования

    if field == "worker":
        active_app["step"] = 0
        await callback.message.answer("📌 Введите нового воркера (начинается с @):")
    elif field == "nft_links":
        active_app["step"] = 1
        await callback.message.answer("📌 Введите новые ссылки на NFT через запятую:")
    elif field == "screens":
        active_app["step"] = 2
        await callback.message.answer("📌 Отправьте новые скрины (можно несколько фото):")
    elif field == "ton_address":
        active_app["step"] = 3
        await callback.message.answer("📌 Введите новый TON-кошелёк:")

    await callback.answer()

# ======== Создание новой заявки ========
async def start_create_payout(message: types.Message, user_id: int):
    global application_counter
    active_app = get_active_app(user_id)
    if active_app:
        await message.answer("📤 У вас уже есть активная заявка. Используйте '➕ Добавить к существующей'.")
        return

    app = {
        "step": 0,
        "data": {"worker": "", "nft_links": "", "screens": [], "ton_address": ""},
        "application_number": application_counter
    }
    applications.setdefault(user_id, []).append(app)
    statuses[application_counter] = "⏳ В ожидании"
    user_stats[user_id]["total"] += 1
    user_stats[user_id]["apps"].append(application_counter)
    application_counter += 1

    await message.answer("📤 Начинаем создание новой заявки!")
    await send_step_message(message, user_id)

# ======== Шаги заявки ========
async def send_step_message(message: types.Message, user_id: int):
    app = get_active_app(user_id)
    if not app:
        return

    if app["step"] > 3:
        await show_summary(message, user_id)
        return

    step = app["step"]
    text = STEP_TEXTS[step]

    if step == 2:
        text += "\n📷 Можно отправлять несколько фото скринов."
        kb = next_step_button() if not app.get("editing") else None
        await message.answer(text, reply_markup=kb)
    else:
        await message.answer(text)

# ======== Обработка текста пользователя ========
@dp.message(lambda m: m.text)
async def handle_text(message: types.Message):
    user_id = message.from_user.id
    active_app = get_active_app(user_id)
    if not active_app: return

    step = active_app["step"]
    text = message.text.strip()

    if step == 0:
        if not text.startswith("@"):
            await message.answer("❌ Юзер воркера должен начинаться с @. Попробуйте снова.")
            return
        active_app["data"]["worker"] = text
    elif step == 1:
        links = [l.strip() for l in text.split(",") if l.strip()]
        if not links:
            await message.answer("❌ Нужно указать хотя бы одну ссылку.")
            return
        if active_app["data"]["nft_links"]:
            existing_links = [l.strip() for l in active_app["data"]["nft_links"].split(",")]
            active_app["data"]["nft_links"] = ", ".join(existing_links + links)
        else:
            active_app["data"]["nft_links"] = ", ".join(links)
        await message.answer(f"✅ Ссылки добавлены. Всего ссылок: {len(active_app['data']['nft_links'].split(','))}")
    elif step == 3:
        active_app["data"]["ton_address"] = text

    active_app["step"] += 1
    if active_app["step"] < len(STEP_TEXTS):
        await send_step_message(message, user_id)
    else:
        await show_summary(message, user_id)

# ======== Обработка фото пользователя ========
@dp.message(lambda m: m.photo)
async def handle_photo(message: types.Message):
    user_id = message.from_user.id
    active_app = get_active_app(user_id)
    if not active_app: return

    largest_photo = message.photo[-1].file_id
    if largest_photo in active_app["data"]["screens"]:
        await message.answer("❌ Это фото уже добавлено.")
        return

    active_app["data"]["screens"].append(largest_photo)
    total_photos = len(active_app["data"]["screens"])
    await message.answer(f"✅ Фото добавлено. Всего фото: {total_photos}")

    if active_app.get("editing"):
        await show_edit_menu(message, user_id)
        return

    if active_app["step"] == 2:
        active_app["step"] = 3
        await send_step_message(message, user_id)

# ======== Итоги заявки и очистка сообщений ========
async def show_summary(message: types.Message, user_id: int):
    active_app = get_active_app(user_id)
    if not active_app:
        await message.answer("❌ Ошибка, начните с /start")
        return

    data = active_app["data"]
    missing_fields = []
    if not data["worker"]: missing_fields.append("👤 Воркeр")
    if not data["nft_links"]: missing_fields.append("🔗 NFT ссылки")
    if not data["screens"]: missing_fields.append("📷 Скрины")
    if not data["ton_address"]: missing_fields.append("💳 TON адрес")

    nft_links = "\n".join(data['nft_links'].split(",")) if data['nft_links'] else "не заполнено"

    text = (
        f"📋 Ваша заявка #{active_app['application_number']}:\n\n"
        f"👤 Воркeр: {data['worker'] or 'не заполнено'}\n"
        f"🔗 NFT ссылки:\n{nft_links}\n"
        f"💳 TON адрес: {data['ton_address'] or 'не заполнено'}\n"
        f"📷 Скрины: {len(data['screens'])} фото\n\n"
    )

    if missing_fields:
        text += "❗ Следующие поля не заполнены:\n" + ", ".join(missing_fields)
    else:
        text += "✅ Все поля заполнены. Можете отправить заявку админу."

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Начать заново", callback_data="restart")],
        [InlineKeyboardButton(text="📤 Отправить заявку админу", callback_data="send_admin")],
        [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="back_main")]
    ])

    await clear_user_messages(user_id)
    msg = await message.answer(text, reply_markup=kb)
    user_messages.setdefault(user_id, []).append(msg.message_id)

# ======== Кнопка "Начать заново" ========
@dp.callback_query(lambda c: c.data == "restart")
async def restart_application(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    active_app = get_active_app(user_id)
    if not active_app:
        await callback.message.answer("❌ Начните с /start")
        await callback.answer()
        return

    active_app["step"] = 0
    active_app["data"] = {"worker": "", "nft_links": "", "screens": [], "ton_address": ""}
    active_app["editing"] = False

    await clear_user_messages(user_id)
    await callback.message.answer("🔄 Заявка сброшена. Начнем заново!")
    await send_step_message(callback.message, user_id)
    await callback.answer()

# ======== Кнопка "Отправить админу" ========
@dp.callback_query(lambda c: c.data == "send_admin")
async def send_to_admin(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    active_app = get_active_app(user_id)
    if not active_app:
        await callback.message.answer("❌ Начните с /start")
        await callback.answer()
        return

    data = active_app["data"]
    if not data["worker"] or not data["nft_links"] or not data["screens"] or not data["ton_address"]:
        await callback.message.answer("❌ Невозможно отправить, не все поля заполнены.")
        await callback.answer()
        return

    await send_updated_to_admin(user_id, active_app)
    await callback.message.answer("✅ Ваша заявка отправлена админу.", reply_markup=main_menu())
    await callback.answer()

# ======== Отправка админу ========
async def send_updated_to_admin(user_id: int, app: dict):
    data = app["data"]
    nft_links_text = "\n".join([l.strip() for l in data["nft_links"].split(",")])
    text = (
        f"📩 Заявка #{app['application_number']}:\n\n"
        f"👤 Воркeр: {data['worker']}\n"
        f"🔗 NFT ссылки:\n{nft_links_text}\n"
        f"💳 TON адрес: {data['ton_address']}\n"
        f"📷 Скрины: {len(data['screens'])} фото"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Принять", callback_data=f"accept:{user_id}:{app['application_number']}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject:{user_id}:{app['application_number']}")
    ]])

    old_msg_id = admin_messages.get(app["application_number"])
    if old_msg_id:
        try:
            await bot.delete_message(chat_id=ADMIN_ID, message_id=old_msg_id)
        except TelegramBadRequest:
            pass

    media = [types.InputMediaPhoto(media=f) for f in data["screens"]]
    if media:
        await bot.send_media_group(chat_id=ADMIN_ID, media=media)

    msg_text = await bot.send_message(chat_id=ADMIN_ID, text=text, reply_markup=kb)
    admin_messages[app["application_number"]] = msg_text.message_id

# ======== Админ кнопки ========
@dp.callback_query(lambda c: c.data.startswith(("accept:", "reject:")))
async def handle_admin(callback: types.CallbackQuery):
    action, user_id_str, app_num_str = callback.data.split(":")
    user_id = int(user_id_str)
    app_num = int(app_num_str)

    user_apps = applications.get(user_id, [])
    app = next((a for a in user_apps if a["application_number"] == app_num), None)
    if not app:
        await callback.message.answer("❌ Заявка уже обработана.")
        return

    if action == "accept":
        statuses[app_num] = "✅ Одобрена"
        user_stats[user_id]["accepted"] += 1
        image_url = "https://ru.files.fm/f/8dftde5kzu"
        caption = f"✅ Ваша заявка №{app_num} успешно одобрена! 💰 Ваш процент: 70%."
    else:
        statuses[app_num] = "❌ Отклонена"
        user_stats[user_id]["rejected"] += 1
        image_url = "https://ru.files.fm/f/bfgv8yekbx"
        caption = f"❌ Ваша заявка №{app_num} отклонена. Попробуйте снова!"

    await bot.send_photo(user_id, photo=image_url, caption=caption)

    user_apps.remove(app)
    archived_applications.setdefault(user_id, []).append(app)
    admin_messages.pop(app_num, None)

    await callback.message.edit_text(
        f"Заявка №{app_num} от {user_id} {'принята ✅' if action == 'accept' else 'отклонена ❌'}"
    )

# ======== Просмотр текущей заявки ========
async def view_current_application(message: types.Message, user_id: int):
    active_app = get_active_app(user_id)
    if not active_app:
        await message.answer("❌ У вас нет активной заявки.", reply_markup=main_menu())
        return
    await show_summary(message, user_id)

# ======== Запуск ========
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
