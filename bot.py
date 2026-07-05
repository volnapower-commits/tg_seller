import asyncio
import json
import os
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# ─── НАСТРОЙКИ ───────────────────────────────────────────────────────────────
BOT_TOKEN = os.getenv("BOT_TOKEN", "8382883923:AAGGBObE5wxir5Ne4ygCiV7qpKTQ1vDSp7c")
ADMIN_ID = int(os.getenv("ADMIN_ID", "577259660"))
DATA_FILE = "data.json"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())


# ─── СОСТОЯНИЯ FSM ───────────────────────────────────────────────────────────
class AddCategory(StatesGroup):
    emoji = State()
    name = State()

class AddOffer(StatesGroup):
    category = State()
    shop = State()
    description = State()
    promo = State()
    url = State()
    photo = State()      # новое: фото оффера

class Broadcast(StatesGroup):
    text = State()
    photo = State()      # новое: фото рассылки

class SetWelcomePhoto(StatesGroup):
    photo = State()      # новое: фото приветствия


# ─── БАЗА ДАННЫХ (JSON-файл) ──────────────────────────────────────────────────
def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        default = {
            "categories": [
                {"id": 1, "emoji": "👗", "name": "Одежда", "offers": []},
                {"id": 2, "emoji": "📱", "name": "Техника", "offers": []},
                {"id": 3, "emoji": "📚", "name": "Курсы", "offers": []},
                {"id": 4, "emoji": "✈️", "name": "Путешествия", "offers": []},
                {"id": 5, "emoji": "🍕", "name": "Еда", "offers": []},
                {"id": 6, "emoji": "💰", "name": "Финансы", "offers": []},
            ],
            "subscribers": [],
            "welcome_photo": ""   # file_id фото приветствия
        }
        save_data(default)
        return default
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(data: dict):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def add_subscriber(user_id: int):
    data = load_data()
    if user_id not in data["subscribers"]:
        data["subscribers"].append(user_id)
        save_data(data)

def next_id(items: list) -> int:
    return max((i["id"] for i in items), default=0) + 1


# ─── ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ─────────────────────────────────────────────────
async def send_or_edit(message: Message, text: str, reply_markup, photo_id: str = ""):
    """Отправляет сообщение с фото или без, в зависимости от наличия photo_id."""
    if photo_id:
        await message.answer_photo(
            photo=photo_id,
            caption=text,
            reply_markup=reply_markup,
            parse_mode="HTML"
        )
    else:
        await message.answer(text, reply_markup=reply_markup, parse_mode="HTML")


# ─── КЛАВИАТУРЫ ──────────────────────────────────────────────────────────────
def kb_main_menu():
    data = load_data()
    buttons = []
    row = []
    for cat in data["categories"]:
        row.append(InlineKeyboardButton(
            text=f"{cat['emoji']} {cat['name']}",
            callback_data=f"cat_{cat['id']}"
        ))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def kb_offers(cat_id: int):
    data = load_data()
    cat = next((c for c in data["categories"] if c["id"] == cat_id), None)
    if not cat:
        return None
    buttons = []
    for offer in cat["offers"]:
        buttons.append([InlineKeyboardButton(
            text=f"🛒 {offer['shop']} — перейти к скидке",
            url=offer["url"]
        )])
    buttons.append([InlineKeyboardButton(text="◀ Назад к категориям", callback_data="home")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def kb_admin():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📂 Добавить категорию", callback_data="admin_add_cat")],
        [InlineKeyboardButton(text="🏷 Добавить предложение", callback_data="admin_add_offer")],
        [InlineKeyboardButton(text="🗑 Удалить категорию", callback_data="admin_del_cat")],
        [InlineKeyboardButton(text="🗑 Удалить предложение", callback_data="admin_del_offer")],
        [InlineKeyboardButton(text="🖼 Фото приветствия", callback_data="admin_welcome_photo")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton(text="📤 Рассылка всем", callback_data="admin_broadcast")],
    ])

def kb_cancel():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="admin_cancel")]
    ])

def kb_skip_cancel():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Пропустить фото", callback_data="skip_photo")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="admin_cancel")]
    ])

def kb_cat_list(prefix: str):
    data = load_data()
    buttons = [[InlineKeyboardButton(
        text=f"{c['emoji']} {c['name']}",
        callback_data=f"{prefix}_{c['id']}"
    )] for c in data["categories"]]
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="admin_cancel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def kb_offer_list(prefix: str):
    data = load_data()
    buttons = []
    for cat in data["categories"]:
        for offer in cat["offers"]:
            buttons.append([InlineKeyboardButton(
                text=f"{cat['emoji']} {offer['shop']} — {offer['description'][:25]}",
                callback_data=f"{prefix}_{cat['id']}_{offer['id']}"
            )])
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="admin_cancel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ─── ПОЛЬЗОВАТЕЛЬСКИЕ ХЕНДЛЕРЫ ───────────────────────────────────────────────
@dp.message(CommandStart())
async def cmd_start(message: Message):
    add_subscriber(message.from_user.id)
    data = load_data()
    welcome_text = (
        "👋 <b>Привет!</b> Я помогу найти лучшие скидки и промокоды.\n\n"
        "Выбери категорию, которая тебя интересует 👇"
    )
    welcome_photo = data.get("welcome_photo", "")
    if welcome_photo:
        await message.answer_photo(
            photo=welcome_photo,
            caption=welcome_text,
            reply_markup=kb_main_menu(),
            parse_mode="HTML"
        )
    else:
        await message.answer(welcome_text, reply_markup=kb_main_menu(), parse_mode="HTML")

@dp.callback_query(F.data == "home")
async def cb_home(callback: CallbackQuery):
    await callback.message.answer("👋 Выбери категорию 👇", reply_markup=kb_main_menu())
    await callback.message.delete()

@dp.callback_query(F.data.startswith("cat_"))
async def cb_category(callback: CallbackQuery):
    cat_id = int(callback.data.split("_")[1])
    data = load_data()
    cat = next((c for c in data["categories"] if c["id"] == cat_id), None)
    if not cat:
        await callback.answer("Категория не найдена")
        return

    if not cat["offers"]:
        await callback.message.answer(
            f"{cat['emoji']} <b>{cat['name']}</b>\n\n"
            "😔 Пока нет актуальных предложений. Следи за обновлениями!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀ Назад", callback_data="home")]
            ]),
            parse_mode="HTML"
        )
        await callback.message.delete()
        return

    # Показываем каждый оффер отдельным сообщением (с фото если есть)
    for i, offer in enumerate(cat["offers"]):
        text = f"🏪 <b>{offer['shop']}</b>\n📝 {offer['description']}\n"
        if offer.get("promo"):
            text += f"🏷 Промокод: <code>{offer['promo']}</code>\n"

        offer_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Перейти к скидке", url=offer["url"])]
        ])

        # Последнему офферу добавляем кнопку "Назад"
        if i == len(cat["offers"]) - 1:
            offer_kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🛒 Перейти к скидке", url=offer["url"])],
                [InlineKeyboardButton(text="◀ Назад к категориям", callback_data="home")]
            ])

        photo_id = offer.get("photo", "")
        if photo_id:
            await callback.message.answer_photo(
                photo=photo_id,
                caption=text,
                reply_markup=offer_kb,
                parse_mode="HTML"
            )
        else:
            await callback.message.answer(text, reply_markup=offer_kb, parse_mode="HTML")

    await callback.message.delete()


# ─── АДМИН ХЕНДЛЕРЫ ──────────────────────────────────────────────────────────
def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("👋 Привет! Выбери категорию 👇", reply_markup=kb_main_menu())
        return
    data = load_data()
    total_offers = sum(len(c["offers"]) for c in data["categories"])
    has_photo = "✅ есть" if data.get("welcome_photo") else "❌ нет"
    await message.answer(
        f"⚙️ <b>Панель управления</b>\n\n"
        f"👥 Подписчиков: {len(data['subscribers'])}\n"
        f"📂 Категорий: {len(data['categories'])}\n"
        f"🏷 Предложений: {total_offers}\n"
        f"🖼 Фото приветствия: {has_photo}\n\n"
        "Что хочешь сделать?",
        reply_markup=kb_admin(),
        parse_mode="HTML"
    )

@dp.callback_query(F.data == "admin_stats")
async def cb_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    data = load_data()
    total_offers = sum(len(c["offers"]) for c in data["categories"])
    text = f"📊 <b>Статистика</b>\n\n👥 Подписчиков: {len(data['subscribers'])}\n📂 Категорий: {len(data['categories'])}\n🏷 Предложений: {total_offers}\n\n"
    for cat in data["categories"]:
        text += f"{cat['emoji']} {cat['name']}: {len(cat['offers'])} офф.\n"
    await callback.message.answer(text, reply_markup=kb_admin(), parse_mode="HTML")
    await callback.message.delete()

# --- Фото приветствия ---
@dp.callback_query(F.data == "admin_welcome_photo")
async def cb_welcome_photo(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id): return
    await state.set_state(SetWelcomePhoto.photo)
    await callback.message.answer(
        "🖼 Отправь картинку для приветственного сообщения.\n\n"
        "Она будет показываться всем новым пользователям при /start.\n"
        "Чтобы убрать фото — напиши «удалить».",
        reply_markup=kb_cancel()
    )
    await callback.message.delete()

@dp.message(SetWelcomePhoto.photo)
async def set_welcome_photo(message: Message, state: FSMContext):
    data = load_data()
    if message.text and message.text.strip().lower() == "удалить":
        data["welcome_photo"] = ""
        save_data(data)
        await state.clear()
        await message.answer("🗑 Фото приветствия удалено.", reply_markup=kb_admin())
        return
    if not message.photo:
        await message.answer("❗ Отправь именно картинку (не файл), или напиши «удалить».", reply_markup=kb_cancel())
        return
    photo_id = message.photo[-1].file_id
    data["welcome_photo"] = photo_id
    save_data(data)
    await state.clear()
    await message.answer("✅ Фото приветствия обновлено! Теперь оно будет показываться при /start.", reply_markup=kb_admin())

# --- Добавить категорию ---
@dp.callback_query(F.data == "admin_add_cat")
async def cb_add_cat(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id): return
    await state.set_state(AddCategory.emoji)
    await callback.message.answer("Введи эмодзи для категории (например: 🎮):", reply_markup=kb_cancel())
    await callback.message.delete()

@dp.message(AddCategory.emoji)
async def add_cat_emoji(message: Message, state: FSMContext):
    await state.update_data(emoji=message.text.strip())
    await state.set_state(AddCategory.name)
    await message.answer("Теперь введи название категории:", reply_markup=kb_cancel())

@dp.message(AddCategory.name)
async def add_cat_name(message: Message, state: FSMContext):
    fsm_data = await state.get_data()
    data = load_data()
    new_cat = {"id": next_id(data["categories"]), "emoji": fsm_data["emoji"], "name": message.text.strip(), "offers": []}
    data["categories"].append(new_cat)
    save_data(data)
    await state.clear()
    await message.answer(f"✅ Категория {new_cat['emoji']} <b>{new_cat['name']}</b> добавлена!", reply_markup=kb_admin(), parse_mode="HTML")

# --- Удалить категорию ---
@dp.callback_query(F.data == "admin_del_cat")
async def cb_del_cat(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    await callback.message.answer("Выбери категорию для удаления:", reply_markup=kb_cat_list("delcat"))
    await callback.message.delete()

@dp.callback_query(F.data.startswith("delcat_"))
async def cb_del_cat_confirm(callback: CallbackQuery):
    cat_id = int(callback.data.split("_")[1])
    data = load_data()
    cat = next((c for c in data["categories"] if c["id"] == cat_id), None)
    if cat:
        data["categories"].remove(cat)
        save_data(data)
        await callback.message.answer(f"🗑 Категория «{cat['name']}» удалена.", reply_markup=kb_admin())
        await callback.message.delete()

# --- Добавить предложение ---
@dp.callback_query(F.data == "admin_add_offer")
async def cb_add_offer(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id): return
    await state.set_state(AddOffer.category)
    await callback.message.answer("Выбери категорию для предложения:", reply_markup=kb_cat_list("newoffercat"))
    await callback.message.delete()

@dp.callback_query(F.data.startswith("newoffercat_"), AddOffer.category)
async def add_offer_cat(callback: CallbackQuery, state: FSMContext):
    cat_id = int(callback.data.split("_")[1])
    await state.update_data(category=cat_id)
    await state.set_state(AddOffer.shop)
    await callback.message.answer("Введи название магазина или сервиса:", reply_markup=kb_cancel())
    await callback.message.delete()

@dp.message(AddOffer.shop)
async def add_offer_shop(message: Message, state: FSMContext):
    await state.update_data(shop=message.text.strip())
    await state.set_state(AddOffer.description)
    await message.answer("Введи описание скидки (например: Скидка 30% на летние коллекции):", reply_markup=kb_cancel())

@dp.message(AddOffer.description)
async def add_offer_desc(message: Message, state: FSMContext):
    await state.update_data(description=message.text.strip())
    await state.set_state(AddOffer.promo)
    await message.answer("Введи промокод (или напиши «нет» если его нет):", reply_markup=kb_cancel())

@dp.message(AddOffer.promo)
async def add_offer_promo(message: Message, state: FSMContext):
    promo = message.text.strip()
    await state.update_data(promo="" if promo.lower() == "нет" else promo)
    await state.set_state(AddOffer.url)
    await message.answer("Вставь партнёрскую ссылку из Admitad:", reply_markup=kb_cancel())

@dp.message(AddOffer.url)
async def add_offer_url(message: Message, state: FSMContext):
    await state.update_data(url=message.text.strip())
    await state.set_state(AddOffer.photo)
    await message.answer(
        "🖼 Отправь картинку для этого предложения.\n\nНапример, баннер магазина или фото товара.\nМожно пропустить.",
        reply_markup=kb_skip_cancel()
    )

@dp.message(AddOffer.photo)
async def add_offer_photo(message: Message, state: FSMContext):
    fsm_data = await state.get_data()
    photo_id = ""
    if message.photo:
        photo_id = message.photo[-1].file_id
    elif message.text and message.text.strip().lower() not in ["пропустить", "нет"]:
        await message.answer("❗ Отправь картинку или нажми «Пропустить фото».", reply_markup=kb_skip_cancel())
        return
    await _save_offer(message, state, fsm_data, photo_id)

@dp.callback_query(F.data == "skip_photo", AddOffer.photo)
async def skip_offer_photo(callback: CallbackQuery, state: FSMContext):
    fsm_data = await state.get_data()
    await callback.message.delete()
    await _save_offer(callback.message, state, fsm_data, "")

async def _save_offer(message: Message, state: FSMContext, fsm_data: dict, photo_id: str):
    data = load_data()
    cat = next((c for c in data["categories"] if c["id"] == fsm_data["category"]), None)
    if not cat:
        await message.answer("Ошибка: категория не найдена")
        await state.clear()
        return
    new_offer = {
        "id": next_id(cat["offers"]),
        "shop": fsm_data["shop"],
        "description": fsm_data["description"],
        "promo": fsm_data.get("promo", ""),
        "url": fsm_data["url"],
        "photo": photo_id
    }
    cat["offers"].append(new_offer)
    save_data(data)
    await state.clear()
    photo_status = "с фото ✅" if photo_id else "без фото"
    await message.answer(
        f"✅ Предложение добавлено в «{cat['emoji']} {cat['name']}» ({photo_status}):\n\n"
        f"🏪 {new_offer['shop']}\n📝 {new_offer['description']}",
        reply_markup=kb_admin(),
        parse_mode="HTML"
    )

# --- Удалить предложение ---
@dp.callback_query(F.data == "admin_del_offer")
async def cb_del_offer(callback: CallbackQuery):
    if not is_admin(callback.from_user.id): return
    await callback.message.answer("Выбери предложение для удаления:", reply_markup=kb_offer_list("deloffer"))
    await callback.message.delete()

@dp.callback_query(F.data.startswith("deloffer_"))
async def cb_del_offer_confirm(callback: CallbackQuery):
    parts = callback.data.split("_")
    cat_id, offer_id = int(parts[1]), int(parts[2])
    data = load_data()
    cat = next((c for c in data["categories"] if c["id"] == cat_id), None)
    if cat:
        offer = next((o for o in cat["offers"] if o["id"] == offer_id), None)
        if offer:
            cat["offers"].remove(offer)
            save_data(data)
            await callback.message.answer(f"🗑 Предложение «{offer['shop']}» удалено.", reply_markup=kb_admin())
            await callback.message.delete()

# --- Рассылка ---
@dp.callback_query(F.data == "admin_broadcast")
async def cb_broadcast(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id): return
    await state.set_state(Broadcast.text)
    await callback.message.answer(
        "📤 Введи текст рассылки.\n\nМожно использовать <b>жирный</b>, <i>курсив</i> и эмодзи.",
        reply_markup=kb_cancel(),
        parse_mode="HTML"
    )
    await callback.message.delete()

@dp.message(Broadcast.text)
async def broadcast_text(message: Message, state: FSMContext):
    await state.update_data(text=message.text or message.caption or "")
    await state.set_state(Broadcast.photo)
    await message.answer(
        "🖼 Теперь отправь картинку для рассылки (или пропусти — разошлём только текст).",
        reply_markup=kb_skip_cancel()
    )

@dp.message(Broadcast.photo)
async def broadcast_photo(message: Message, state: FSMContext):
    photo_id = ""
    if message.photo:
        photo_id = message.photo[-1].file_id
    elif message.text and message.text.strip().lower() not in ["пропустить", "нет"]:
        await message.answer("❗ Отправь картинку или нажми «Пропустить фото».", reply_markup=kb_skip_cancel())
        return
    await _do_broadcast(message, state, photo_id)

@dp.callback_query(F.data == "skip_photo", Broadcast.photo)
async def broadcast_skip_photo(callback: CallbackQuery, state: FSMContext):
    await callback.message.delete()
    await _do_broadcast(callback.message, state, "")

async def _do_broadcast(message: Message, state: FSMContext, photo_id: str):
    fsm_data = await state.get_data()
    await state.clear()
    text = f"🔔 <b>Новая скидка!</b>\n\n{fsm_data['text']}"
    data = load_data()
    subscribers = data["subscribers"]
    sent, failed = 0, 0
    for user_id in subscribers:
        try:
            if photo_id:
                await bot.send_photo(user_id, photo=photo_id, caption=text, parse_mode="HTML")
            else:
                await bot.send_message(user_id, text, parse_mode="HTML")
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    await message.answer(
        f"📤 Рассылка завершена!\n✅ Доставлено: {sent}\n❌ Не доставлено: {failed}",
        reply_markup=kb_admin()
    )

# --- Отмена ---
@dp.callback_query(F.data == "admin_cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("Действие отменено.", reply_markup=kb_admin())
    await callback.message.delete()


# ─── ЗАПУСК ───────────────────────────────────────────────────────────────────
async def main():
    print("✅ Бот запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
