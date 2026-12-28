# -*- coding: utf-8 -*-
# Генератор номеров: Телефоны — Telegram-бот (aiogram 3) + мини-приложение
import asyncio, json, os, random, re
from datetime import date, timedelta
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiohttp import web

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEBAPP_URL = os.environ.get("WEBAPP_URL", "")
DB_FILE = Path("game_db.json")

SPIN_COST = 250
DAILY_BONUS = 300
START_COINS = 1500

CODES = [f"{n:03d}" for n in range(900, 1000)]
GOLD_CODES = {"900","909","916","925","926","937","962","911","921","985","987","999"}
CITY_CODES = ["495","499","812","383","343","861","843","863","381"]
GOLD_TRIPLE = {"777":250,"999":250,"888":250}
OK_TRIPLE = {t:120 for t in ("111","222","333","444","555","666","000")}
RARITY = [(4000,"Легендарный"),(1500,"Эпический"),(600,"Редкий"),(250,"Необычный"),(0,"Обычный")]

def load_db():
    if DB_FILE.exists():
        return json.loads(DB_FILE.read_text(encoding="utf-8"))
    return {}

def save_db(db):
    DB_FILE.write_text(json.dumps(db, ensure_ascii=False, indent=1), encoding="utf-8")

def get_user(db, uid):
    return db.setdefault(str(uid), {"coins":START_COINS, "inv":[], "rolls":0, "sold":0,
                                    "daily":"", "streak":0, "bet":""})

def fmt_num(it):
    return f"+7 ({it['code']}) {it['rest'][:3]}-{it['rest'][3:5]}-{it['rest'][5:]}"

def rarity_of(price):
    for t, name in RARITY:
        if price >= t:
            return name

def longest_seq(s, step):
    best = cur = 1
    for i in range(1, len(s)):
        if ord(s[i]) - ord(s[i-1]) == step:
            cur += 1; best = max(best, cur)
        else:
            cur = 1
    return best

def analyze(code, rest):
    tags, bonus = [], 0
    def add(p, t):
        nonlocal bonus; bonus += p; tags.append(t)
    max_run = cur = 1
    for i in range(1, len(rest)):
        if rest[i] == rest[i-1]:
            cur += 1; max_run = max(max_run, cur)
        else:
            cur = 1
    if set(code + rest) == {rest[0]}: add(6000, "Все цифры номера одинаковые")
    elif max_run == 7: add(4000, "Семь одинаковых цифр")
    elif max_run == 6: add(1500, "Шесть одинаковых цифр")
    elif max_run == 5: add(600, "Пять одинаковых цифр")
    elif max_run == 4: add(250, "Четыре одинаковые цифры")
    if max_run == 3:
        t = rest[4:]
        if t[0] == t[1] == t[2]:
            if t in GOLD_TRIPLE: add(GOLD_TRIPLE[t], f"Блатная тройка {t}")
            elif t in OK_TRIPLE: add(OK_TRIPLE[t], f"Круглая тройка {t}")
            else: add(80, f"Тройка {t}")
    if re.fullmatch(r"(\d)\1(\d)\2(\d)\3", rest): add(150, "Три пары")
    elif re.fullmatch(r"(\d)\1(\d)\2", rest[3:]): add(60, "Две пары на конце")
    if rest[4] == rest[6]: add(40, "Зеркальные цифры")
    if rest == rest[::-1]: add(250, "Палиндром")
    if re.fullmatch(r"(\d)(\d)(\d)\1\2\3", rest[1:]): add(180, "Повтор 3+3")
    up, down = longest_seq(rest, 1), longest_seq(rest, -1)
    seqp = {3:60, 4:120, 5:300, 6:700, 7:1200}
    if seqp.get(up): add(seqp[up], f"Возрастающая серия из {up}")
    if seqp.get(down): add(seqp[down], f"Убывающая серия из {down}")
    if rest.endswith("000"): add(150, "Круглый номер")
    elif rest.endswith("00"): add(40, "Полукруглый номер")
    if code in CITY_CODES: add(250, f"Городской код {code}")
    elif code in GOLD_CODES: add(150, f"Золотой код {code}")
    return 100 + bonus, tags

def roll_number(user):
    r = random.random()
    if user.get("bet"):
        code = user["bet"]
    elif r < 0.03:
        code = random.choice(CITY_CODES)
    elif r < 0.10:
        code = random.choice(sorted(GOLD_CODES))
    else:
        code = random.choice(CODES)
    rest = "".join(random.choices("0123456789", k=7))
    if random.random() < 0.10:
        rest = rest[:4] + random.choice("0123456789") * 3
    price, tags = analyze(code, rest)
    return {"num": code + rest, "code": code, "rest": rest,
            "price": price, "tags": tags, "rar": rarity_of(price), "fav": False}

def do_spin(user):
    cost = SPIN_COST * (2 if user.get("bet") else 1)
    if user["coins"] < cost:
        return None
    user["coins"] -= cost
    user["rolls"] += 1
    it = roll_number(user)
    user["inv"].append(it)
    return it

def item_text(it):
    lines = [f"<b>{fmt_num(it)}</b>", f"{it['rar']} · цена {it['price']} монет"]
    if it["tags"]:
        lines.append("Красота: " + ", ".join(it["tags"]))
    return "\n".join(lines)

def spin_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text=f"🔁 Крутить ещё ({SPIN_COST})", callback_data="spin")
    kb.button(text="🎒 Инвентарь", callback_data="inv")
    kb.adjust(2)
    return kb.as_markup()

dp = Dispatcher()

@dp.message(CommandStart())
async def start(m: Message):
    kb = InlineKeyboardBuilder()
    if WEBAPP_URL:
        kb.button(text="🎮 Играть в мини-приложении", web_app=WebAppInfo(url=WEBAPP_URL))
    kb.button(text=f"🎰 Крутить ({SPIN_COST})", callback_data="spin")
    kb.adjust(1)
    await m.answer("📞 <b>Генератор номеров: Телефоны</b>\n"
                   "Крути случайные русские номера +7, лови блатные тройки 777 и 999, "
                   "золотые коды и зеркала. Каждая прокрутка автоматически кладёт номер в инвентарь.\n\n"
                   "Команды: /roll — крутить, /inv — инвентарь, /sell — продать, "
                   "/daily — бонус, /profile — профиль, /top — топ", reply_markup=kb.as_markup())

async def send_spin(bot, chat_id, uid):
    db = load_db(); user = get_user(db, uid)
    it = do_spin(user)
    if it is None:
        await bot.send_message(chat_id, "Не хватает монет! Возьми /daily или продай номера: /sell")
        return
    save_db(db)
    await bot.send_message(chat_id, item_text(it) + f"\nБаланс: {user['coins']} монет",
                           reply_markup=spin_kb(), parse_mode="HTML")

@dp.message(Command("roll"))
async def roll_cmd(m: Message):
    await send_spin(m.bot, m.chat.id, m.from_user.id)

@dp.callback_query(F.data == "spin")
async def spin_cb(q: CallbackQuery):
    await q.answer()
    await send_spin(q.bot, q.message.chat.id, q.from_user.id)

@dp.callback_query(F.data == "inv")
async def inv_cb(q: CallbackQuery):
    await q.answer()
    db = load_db(); user = get_user(db, q.from_user.id)
    await q.message.answer(inv_text(user), parse_mode="HTML")

@dp.message(Command("inv"))
async def inv_cmd(m: Message):
    db = load_db(); user = get_user(db, m.from_user.id)
    await m.answer(inv_text(user), parse_mode="HTML")

def inv_text(user):
    if not user["inv"]:
        return f"Инвентарь пуст. Крути: /roll\nБаланс: {user['coins']} монет"
    items = sorted(user["inv"], key=lambda i: -i["price"])[:15]
    total = sum(i["price"] for i in user["inv"])
    lines = [f"🎒 <b>Инвентарь</b> — {len(user['inv'])} номеров на {total} монет:"]
    for i in items:
        star = "★ " if i.get("fav") else ""
        lines.append(f"• {star}{fmt_num(i)} — {i['rar']}, {i['price']} монет")
    return "\n".join(lines)

@dp.message(Command("sell"))
async def sell_cmd(m: Message):
    arg = "".join(ch for ch in (m.text or "") if ch.isdigit())
    if len(arg) != 10:
        await m.answer("Напиши номер: /sell 9167777777 — 10 цифр без +7")
        return
    db = load_db(); user = get_user(db, m.from_user.id)
    for i, it in enumerate(user["inv"]):
        if it["num"] == arg:
            user["inv"].pop(i)
            user["coins"] += it["price"]; user["sold"] += 1
            save_db(db)
            await m.answer(f"Продан {fmt_num(it)} за {it['price']} монет. Баланс: {user['coins']}")
            return
    await m.answer("Такого номера нет в инвентаре.")

@dp.message(Command("daily"))
async def daily_cmd(m: Message):
    db = load_db(); user = get_user(db, m.from_user.id)
    today = date.today().isoformat()
    if user["daily"] == today:
        await m.answer("Бонус уже получен. Заходи завтра!")
        return
    y = (date.today() - timedelta(days=1)).isoformat()
    user["streak"] = user["streak"] + 1 if user["daily"] == y else 1
    user["daily"] = today
    rew = DAILY_BONUS + 100 * min(user["streak"], 10)
    user["coins"] += rew
    save_db(db)
    await m.answer(f"🎁 Ежедневный бонус: +{rew} монет (стрик {user['streak']}). Баланс: {user['coins']}")

@dp.message(Command("profile"))
async def profile_cmd(m: Message):
    db = load_db(); user = get_user(db, m.from_user.id)
    total = sum(i["price"] for i in user["inv"])
    await m.answer(f"👤 Профиль\nБаланс: {user['coins']} монет\nПрокруток: {user['rolls']}\n"
                   f"Продано: {user['sold']}\nИнвентарь: {len(user['inv'])} номеров на {total} монет")

@dp.message(Command("top"))
async def top_cmd(m: Message):
    db = load_db(); rows = []
    for uid, u in db.items():
        rows.append((u["coins"] + sum(i["price"] for i in u["inv"]), uid))
    rows.sort(reverse=True)
    lines = ["🏆 <b>Топ игроков:</b>"]
    for p, (val, uid) in enumerate(rows[:10], 1):
        lines.append(f"{p}. игрок {uid} — {val} монет")
    await m.answer("\n".join(lines), parse_mode="HTML")

# --- Веб-сервер мини-приложения ---
async def serve_index(request):
    return web.FileResponse(Path(__file__).parent / "index.html")

async def start_webapp():
    if not WEBAPP_URL:
        return
    app = web.Application()
    app.router.add_get("/", serve_index)
    runner = web.AppRunner(app); await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8080); await site.start()
    print("Мини-приложение: http://0.0.0.0:8080 (наружу через HTTPS/ngrok)")

async def main():
    bot = Bot(BOT_TOKEN)
    if WEBAPP_URL:
        await start_webapp()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
