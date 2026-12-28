# -*- coding: utf-8 -*-
# «Генератор номеров: Телефоны» — Telegram-бот + мини-приложение (aiogram 3)
import asyncio, json, os, random, re
from datetime import date
from pathlib import Path

from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardBuilder,
                           KeyboardButton, Message, ReplyKeyboardMarkup, WebAppInfo)
from aiogram.enums import ParseMode

BOT_TOKEN = os.environ.get("BOT_TOKEN", "ВСТАВЬ_СЮДА_ТОКЕН")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "")   # адрес https мини-приложения
PORT = int(os.environ.get("PORT", "8080"))
DB_FILE = Path("game_db.json")

SPIN_COST, DAILY_BONUS, START_COINS = 250, 300, 1500
CODES = [f"{n:03d}" for n in range(900, 1000)]
GOLD_CODES = {"900","909","916","925","926","937","962","911","921","985","987","999"}
CITY_CODES = ["495","499","812","383","343","861","843","863","381"]
GOLD_TRIPLE = {"777","999","888"}
OK_TRIPLE = {"111","222","333","444","555","666","000"}
RARITY = [(4000,"🟡 Легендарный"),(1500,"🟣 Эпический"),(600,"🔵 Редкий"),
          (250,"🟢 Необычный"),(0,"⚪ Обычный")]

def load_db():
    if DB_FILE.exists():
        return json.loads(DB_FILE.read_text(encoding="utf-8"))
    return {}

def save_db(db):
    DB_FILE.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")

def get_user(db, uid):
    return db.setdefault(str(uid), {"coins": START_COINS, "collection": [],
                                    "last_daily": "", "rolls": 0})

def fmt(code, rest):
    return f"+7 ({code}) {rest[:3]}-{rest[3:5]}-{rest[5:]}"

def longest_seq(s, step):
    best = cur = 1
    for i in range(1, len(s)):
        if ord(s[i]) - ord(s[i - 1]) == step:
            cur += 1; best = max(best, cur)
        else:
            cur = 1
    return best

def rarity_of(price):
    for t, name in RARITY:
        if price >= t:
            return name

def analyze(code, rest):
    tags, bonus = [], 0
    def add(p, t):
        nonlocal bonus; bonus += p; tags.append(t)
    max_run = cur = 1
    for i in range(1, len(rest)):
        if rest[i] == rest[i - 1]:
            cur += 1; max_run = max(max_run, cur)
        else:
            cur = 1
    if len(set(code + rest)) == 1: add(6000, "Все цифры одинаковые")
    elif max_run == 7: add(4000, "Семь одинаковых")
    elif max_run == 6: add(1500, "Шесть одинаковых")
    elif max_run == 5: add(600, "Пять одинаковых")
    elif max_run == 4: add(250, "Четыре одинаковых")
    if max_run == 3 and rest[-1] == rest[-2] == rest[-3]:
        t = rest[-3:]
        if t in GOLD_TRIPLE: add(250, f"Блатная тройка {t}")
        elif t in OK_TRIPLE: add(120, f"Круглая тройка {t}")
        else: add(80, f"Тройка {t}")
    if re.fullmatch(r"(\d)\1(\d)\2(\d)\3", rest): add(150, "Три пары")
    elif re.fullmatch(r"(\d)\1(\d)\2", rest[-4:]): add(60, "Две пары на конце")
    if rest[4] == rest[6]: add(40, "Зеркальный хвост")
    if rest == rest[::-1]: add(250, "Палиндром")
    if re.fullmatch(r"(\d)(\d)(\d)\1\2\3", rest[1:]): add(180, "Повтор 3+3")
    up, down = longest_seq(rest, 1), longest_seq(rest, -1)
    for name, ln in (("Возрастающая серия", up), ("Убывающая серия", down)):
        pts = {3: 60, 4: 120, 5: 300, 6: 700, 7: 1200}.get(ln, 0)
        if pts: add(pts, f"{name} из {ln} цифр")
    if rest.endswith("000"): add(150, "Круглый номер")
    elif rest.endswith("00"): add(40, "Полукруглый номер")
    if code in CITY_CODES: add(250, f"Городской код {code}")
    elif code in GOLD_CODES: add(150, f"Золотой код {code}")
    return 100 + bonus, tags

def roll_number():
    r = random.random()
    if r < 0.05: code = random.choice(CITY_CODES)
    elif r < 0.15: code = random.choice(list(GOLD_CODES))
    else: code = random.choice(CODES)
    return code, "".join(random.choices("0123456789", k=7))

def do_spin(user):
    if user["coins"] < SPIN_COST:
        return None
    user["coins"] -= SPIN_COST; user["rolls"] += 1
    code, rest = roll_number()
    price, tags = analyze(code, rest)
    item = {"num": code + rest, "fmt": fmt(code, rest), "code": code, "rest": rest,
            "price": price, "tags": tags, "rar": rarity_of(price)}
    user["collection"].append(item)
    return item

def spin_text(item, coins):
    lines = [f"<b>{item['fmt']}</b>", f"{item['rar']} · цена {item['price']} монет"]
    if item["tags"]:
        lines.append("Красота: " + ", ".join(item["tags"]))
    lines.append(f"Баланс: {coins} монет")
    kb = InlineKeyboardBuilder()
    kb.button(text="🔁 Крутить ещё", callback_data="spin")
    kb.button(text="📜 Коллекция", callback_data="coll")
    kb.adjust(2)
    return "\n".join(lines), kb.as_markup()

def collection_text(user):
    items = sorted(user["collection"], key=lambda x: -x["price"])[:15]
    total = sum(i["price"] for i in user["collection"])
    if not items:
        return f"Коллекция пуста. Крутите: /roll\nБаланс: {user['coins']} монет"
    lines = ["📜 <b>Топ коллекции:</b>"]
    lines += [f"• {i['fmt']} — {i['rar']}, {i['price']} монет" for i in items]
    lines.append(f"\nВсего номеров: {len(user['collection'])}, стоимость: {total} монет")
    return "\n".join(lines)

# ---------- веб-сервер мини-приложения ----------
async def index_handler(_):
    return web.FileResponse(Path(__file__).parent / "index.html")

async def run_web():
    app = web.Application()
    app.router.add_get("/", index_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()

# ---------- бот ----------
dp = Dispatcher()

def main_menu():
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="▶️ Открыть игру")]] if WEBAPP_URL else [],
        resize_keyboard=True)
    return kb

@dp.message(CommandStart())
async def start(m: Message):
    kb = InlineKeyboardBuilder()
    if WEBAPP_URL:
        kb.button(text="🎮 Играть в мини-приложении", web_app=WebAppInfo(url=WEBAPP_URL))
    kb.button(text="🎰 Крутить в чате", callback_data="spin")
    kb.adjust(1)
    await m.answer(
        "📞 <b>Генератор номеров: Телефоны</b>\n"
        "Крути случайные номера, лови блатные тройки 777 и 999, золотые коды, "
        "зеркала и палиндромы — собирай коллекцию и продавай.\n\n"
        f"Крутка стоит {SPIN_COST} монет. Стартовый капитал уже на счету.\n\n"
        "Команды: /roll — крутить, /collection — коллекция, /sell — продать, "
        "/daily — бонус, /top — топ, /profile — профиль",
        reply_markup=kb.as_markup())

@dp.message(F.text == "▶️ Открыть игру")
async def open_game(m: Message):
    await start(m)

async def spin_reply(bot, chat_id):
    db = load_db(); user = get_user(db, chat_id)
    item = do_spin(user)
    if item is None:
        await bot.send_message(chat_id, "Не хватает монет! Возьмите /daily или продайте номер: /sell <номер>",
                               parse_mode=ParseMode.HTML)
        return
    save_db(db)
    text, kb = spin_text(item, user["coins"])
    await bot.send_message(chat_id, text, reply_markup=kb, parse_mode=ParseMode.HTML)

@dp.message(Command("roll"))
async def roll_cmd(m: Message):
    await spin_reply(m.bot, m.from_user.id)

@dp.callback_query(F.data == "spin")
async def spin_cb(q: CallbackQuery):
    await q.answer()
    await spin_reply(q.bot, q.message.chat.id)

@dp.callback_query(F.data == "coll")
async def coll_cb(q: CallbackQuery):
    await q.answer()
    db = load_db()
    await q.message.answer(collection_text(get_user(db, q.message.chat.id)), parse_mode=ParseMode.HTML)

@dp.message(Command("collection"))
async def coll_cmd(m: Message):
    db = load_db()
    await m.answer(collection_text(get_user(db, m.from_user.id)), parse_mode=ParseMode.HTML)

@dp.message(Command("sell"))
async def sell_cmd(m: Message):
    arg = "".join(ch for ch in (m.text or "") if ch.isdigit())[2:]  # срезаем +7
    if not arg:
        await m.answer("Напишите: /sell 9167777777 (10 цифр номера)")
        return
    db = load_db(); user = get_user(db, m.from_user.id)
    for i, item in enumerate(user["collection"]):
        if item["num"] == arg:
            user["collection"].pop(i)
            user["coins"] += item["price"]
            save_db(db)
            await m.answer(f"Продано {item['fmt']} за {item['price']} монет. Баланс: {user['coins']}")
            return
    await m.answer("Такого номера нет в вашей коллекции.")

@dp.message(Command("daily"))
async def daily_cmd(m: Message):
    db = load_db(); user = get_user(db, m.from_user.id)
    today = date.today().isoformat()
    if user["last_daily"] == today:
        await m.answer("Бонус уже получен. Заходите завтра!")
        return
    user["coins"] += DAILY_BONUS; user["last_daily"] = today
    save_db(db)
    await m.answer(f"🎁 Ежедневный бонус: +{DAILY_BONUS} монет. Баланс: {user['coins']}")

@dp.message(Command("profile"))
async def profile_cmd(m: Message):
    db = load_db(); user = get_user(db, m.from_user.id)
    total = sum(i["price"] for i in user["collection"])
    await m.answer(f"👤 Профиль\nБаланс: {user['coins']} монет\nКруток: {user['rolls']}\n"
                   f"Коллекция: {len(user['collection'])} номеров на {total} монет")

@dp.message(Command("top"))
async def top_cmd(m: Message):
    db = load_db()
    rows = sorted(((sum(i["price"] for i in u["collection"]) + u["coins"], uid)
                   for uid, u in db.items()), reverse=True)[:10]
    lines = ["🏆 <b>Топ игроков:</b>"]
    lines += [f"{p}. игрок {uid} — {val} монет" for p, (val, uid) in enumerate(rows, 1)]
    await m.answer("\n".join(lines), parse_mode=ParseMode.HTML)

async def main():
    bot = Bot(BOT_TOKEN)
    await run_web()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
