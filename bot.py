import sqlite3
import random
import time
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
    PreCheckoutQueryHandler,
)

TOKEN = "8615868744:AAF9S1DnVeIZxUL7m1fjOjI1xlV-Fod1zFA"
ADMIN_IDS = [297562307, 914990791, 6523389157]
REQUIRED_CHANNELS = ["@asaltadraws", "@asaltaobshaga"]
CHANNEL_FOR_CONTESTS = "@asaltadraws"

MESSAGES_PER_AWARD = 50
AST_REWARD = 3
PREFIX_PRICE = 50
PREFIX_DURATION = 1
WARN_REMOVE_PRICE = 50
DAILY_BONUS = 3
CONTEST_COST = 3
CONTEST_WIN_REWARD = 30
BONUS_FOR_MESSAGE_IN_CONTEST = 2
INITIAL_BALANCE = 1
STARS_TO_AST_RATE = 10
DAILY_MISSION_MESSAGES = 10
DAILY_MISSION_REWARD = 5
REFERRAL_REWARD = 5

DB_NAME = "bot.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            messages INTEGER DEFAULT 0,
            balance INTEGER DEFAULT 1,
            prefix TEXT DEFAULT '',
            prefix_expiry INTEGER DEFAULT 0,
            last_bonus_date TEXT DEFAULT '',
            subscribed_bonus_given INTEGER DEFAULT 0,
            daily_messages INTEGER DEFAULT 0,
            daily_date TEXT DEFAULT '',
            daily_mission_done INTEGER DEFAULT 0,
            referrer_id INTEGER DEFAULT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS promocodes (
            code TEXT PRIMARY KEY,
            reward INTEGER,
            max_uses INTEGER,
            used INTEGER DEFAULT 0,
            creator_id INTEGER
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS promo_uses (
            user_id INTEGER,
            code TEXT,
            PRIMARY KEY (user_id, code)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS contests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT,
            photo_id TEXT,
            end_time INTEGER,
            message_id INTEGER,
            channel_chat_id INTEGER,
            status TEXT DEFAULT 'active',
            winner_id INTEGER DEFAULT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS contest_participants (
            contest_id INTEGER,
            user_id INTEGER,
            PRIMARY KEY (contest_id, user_id)
        )
    """)
    conn.commit()
    conn.close()

def get_user(user_id: int) -> dict:
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("SELECT messages, balance, prefix, prefix_expiry, last_bonus_date, subscribed_bonus_given, daily_messages, daily_date, daily_mission_done, referrer_id FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    if row:
        data = {
            "messages": row[0],
            "balance": row[1],
            "prefix": row[2],
            "prefix_expiry": row[3],
            "last_bonus_date": row[4] or "",
            "subscribed_bonus_given": row[5],
            "daily_messages": row[6],
            "daily_date": row[7] or "",
            "daily_mission_done": row[8],
            "referrer_id": row[9]
        }
    else:
        cur.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
        conn.commit()
        data = {"messages": 0, "balance": INITIAL_BALANCE, "prefix": "", "prefix_expiry": 0, "last_bonus_date": "", "subscribed_bonus_given": 0, "daily_messages": 0, "daily_date": "", "daily_mission_done": 0, "referrer_id": None}
    conn.close()
    return data

def update_user(user_id: int, **kwargs):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    set_clause = ", ".join([f"{k} = ?" for k in kwargs])
    cur.execute(f"UPDATE users SET {set_clause} WHERE user_id = ?", list(kwargs.values()) + [user_id])
    conn.commit()
    conn.close()

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

def format_time(expiry: int) -> str:
    if expiry == 0:
        return "не активен"
    remaining = expiry - int(time.time())
    if remaining <= 0:
        return "истек"
    days = remaining // 86400
    hours = (remaining % 86400) // 3600
    return f"{days}д {hours}ч"

async def is_subscribed(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    for channel in REQUIRED_CHANNELS:
        try:
            member = await context.bot.get_chat_member(chat_id=channel, user_id=user_id)
            if member.status in ("left", "kicked"):
                return False
        except Exception:
            return False
    return True

def get_subscription_keyboard():
    keyboard = [
        [InlineKeyboardButton("Перейти в канал 1", url="https://t.me/asaltadraws")],
        [InlineKeyboardButton("Перейти в канал 2", url="https://t.me/asaltaobshaga")],
        [InlineKeyboardButton("Проверить подписку", callback_data="check_sub")],
    ]
    return InlineKeyboardMarkup(keyboard)

def get_main_keyboard(user_id: int):
    keyboard = [
        [InlineKeyboardButton("Баланс", callback_data="balance")],
        [InlineKeyboardButton("Магазин", callback_data="shop")],
        [InlineKeyboardButton("Мой префикс", callback_data="myprefix")],
        [InlineKeyboardButton("Промокод", callback_data="promo")],
        [InlineKeyboardButton("Топ", callback_data="top")],
        [InlineKeyboardButton("Задание", callback_data="daily_mission")],
        [InlineKeyboardButton("Рефералы", callback_data="referrals")],
        [InlineKeyboardButton("Перевести AST", callback_data="transfer")],
    ]
    if is_admin(user_id):
        keyboard.append([InlineKeyboardButton("Админ-панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(keyboard)

def get_shop_keyboard():
    keyboard = [
        [InlineKeyboardButton(f"Префикс ({PREFIX_PRICE} AST)", callback_data="buy_prefix")],
        [InlineKeyboardButton(f"Снятие варна ({WARN_REMOVE_PRICE} AST)", callback_data="buy_warn")],
        [InlineKeyboardButton("Купить AST за звёзды", callback_data="buy_ast_stars")],
        [InlineKeyboardButton("Назад", callback_data="main_menu")],
    ]
    return InlineKeyboardMarkup(keyboard)

def get_ast_purchase_keyboard():
    keyboard = [
        [InlineKeyboardButton("1 звезда = 10 AST", callback_data="ast_purchase_1")],
        [InlineKeyboardButton("5 звёзд = 50 AST", callback_data="ast_purchase_5")],
        [InlineKeyboardButton("10 звёзд = 100 AST", callback_data="ast_purchase_10")],
        [InlineKeyboardButton("Назад", callback_data="shop")],
    ]
    return InlineKeyboardMarkup(keyboard)

def get_admin_keyboard():
    keyboard = [
        [InlineKeyboardButton("Создать промокод", callback_data="admin_add_promo")],
        [InlineKeyboardButton("Список промокодов", callback_data="admin_list_promo")],
        [InlineKeyboardButton("Удалить промокод", callback_data="admin_remove_promo")],
        [InlineKeyboardButton("Создать конкурс", callback_data="admin_create_contest")],
        [InlineKeyboardButton("Назад", callback_data="main_menu")],
    ]
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    get_user(user_id)
    if not await is_subscribed(user_id, context):
        await update.message.reply_text(
            "Для использования бота необходимо подписаться на два канала:",
            reply_markup=get_subscription_keyboard()
        )
        return
    data = get_user(user_id)
    if data["subscribed_bonus_given"] == 0:
        new_balance = data["balance"] + 1
        update_user(user_id, balance=new_balance, subscribed_bonus_given=1)
        await update.message.reply_text("Вы подписались на каналы и получили 1 AST за подписку.")
    if context.args:
        arg = context.args[0]
        if arg.startswith("ref_"):
            try:
                referrer_id = int(arg.split("_")[1])
                if referrer_id != user_id and data["referrer_id"] is None:
                    update_user(user_id, referrer_id=referrer_id)
                    ref_data = get_user(referrer_id)
                    new_balance_ref = ref_data["balance"] + REFERRAL_REWARD
                    update_user(referrer_id, balance=new_balance_ref)
                    try:
                        await context.bot.send_message(referrer_id, f"По вашей реферальной ссылке зарегистрировался новый пользователь! Вы получили {REFERRAL_REWARD} AST.")
                    except Exception:
                        pass
                    await update.message.reply_text(f"Вы зарегистрировались по реферальной ссылке! Реферер получил {REFERRAL_REWARD} AST.")
            except:
                pass
    await update.message.reply_text(
        "Добро пожаловать! Используйте кнопки ниже.",
        reply_markup=get_main_keyboard(user_id)
    )

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id

    if query.data == "check_sub":
        if await is_subscribed(user_id, context):
            data = get_user(user_id)
            if data["subscribed_bonus_given"] == 0:
                new_balance = data["balance"] + 1
                update_user(user_id, balance=new_balance, subscribed_bonus_given=1)
                await query.edit_message_text(
                    "Подписка подтверждена! Вы получили 1 AST за подписку.",
                    reply_markup=get_main_keyboard(user_id)
                )
            else:
                await query.edit_message_text(
                    "Подписка подтверждена.",
                    reply_markup=get_main_keyboard(user_id)
                )
        else:
            await query.edit_message_text(
                "Вы не подписаны на все обязательные каналы. Подпишитесь и нажмите 'Проверить подписку'.",
                reply_markup=get_subscription_keyboard()
            )
        return

    if not await is_subscribed(user_id, context):
        await query.edit_message_text(
            "Для доступа к функциям бота подпишитесь на каналы.",
            reply_markup=get_subscription_keyboard()
        )
        return

    data = get_user(user_id)

    if query.data == "main_menu":
        await query.edit_message_text("Главное меню", reply_markup=get_main_keyboard(user_id))
    elif query.data == "balance":
        await query.edit_message_text(f"Ваш баланс: {data['balance']} AST", reply_markup=get_main_keyboard(user_id))
    elif query.data == "shop":
        await query.edit_message_text("Магазин:", reply_markup=get_shop_keyboard())
    elif query.data == "myprefix":
        if data["prefix"] and data["prefix_expiry"] > int(time.time()):
            text = f"Ваш префикс: {data['prefix']}\nОсталось: {format_time(data['prefix_expiry'])}"
        else:
            text = "У вас нет активного префикса."
        await query.edit_message_text(text, reply_markup=get_main_keyboard(user_id))
    elif query.data == "promo":
        context.user_data["state"] = "waiting_promo"
        await query.edit_message_text(
            "Введите промокод:",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="main_menu")]])
        )
    elif query.data == "buy_prefix":
        if data["balance"] < PREFIX_PRICE:
            await query.edit_message_text("Недостаточно AST.", reply_markup=get_shop_keyboard())
            return
        context.user_data["state"] = "waiting_prefix_text"
        await query.edit_message_text(
            f"Введите текст префикса. Цена: {PREFIX_PRICE} AST.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="shop")]])
        )
    elif query.data == "buy_warn":
        if data["balance"] < WARN_REMOVE_PRICE:
            await query.edit_message_text("Недостаточно AST.", reply_markup=get_shop_keyboard())
            return
        new_balance = data["balance"] - WARN_REMOVE_PRICE
        update_user(user_id, balance=new_balance)
        admin_id = random.choice(ADMIN_IDS)
        try:
            await context.bot.send_message(
                admin_id,
                f"Запрос на снятие варна\nПользователь: @{update.effective_user.username or 'нет username'} (ID: {user_id})\nВремя: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            )
        except Exception:
            pass
        await query.edit_message_text("Запрос отправлен администратору. Ожидайте решения.", reply_markup=get_shop_keyboard())
    elif query.data == "buy_ast_stars":
        await query.edit_message_text("Выберите количество:", reply_markup=get_ast_purchase_keyboard())
    elif query.data.startswith("ast_purchase_"):
        stars = int(query.data.split("_")[2])
        ast_amount = stars * STARS_TO_AST_RATE
        prices = [LabeledPrice(label=f"{ast_amount} AST", amount=stars)]
        payload = f"ast_{stars}_{ast_amount}"
        try:
            await context.bot.send_invoice(
                chat_id=user_id,
                title="Покупка AST",
                description=f"Получите {ast_amount} AST за {stars} звёзд.",
                payload=payload,
                provider_token="",
                currency="XTR",
                prices=prices,
                start_parameter="buy_ast"
            )
        except Exception as e:
            await query.edit_message_text(f"Ошибка: {e}", reply_markup=get_shop_keyboard())
    elif query.data == "top":
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 10")
        rows = cur.fetchall()
        conn.close()
        if not rows:
            text = "Нет пользователей."
        else:
            text = "Топ-10 по балансу AST:\n"
            for idx, (uid, bal) in enumerate(rows, 1):
                try:
                    user = await context.bot.get_chat(uid)
                    name = user.username or f"ID{uid}"
                except:
                    name = f"ID{uid}"
                text += f"{idx}. @{name} - {bal} AST\n"
        await query.edit_message_text(text, reply_markup=get_main_keyboard(user_id))
    elif query.data == "daily_mission":
        today = datetime.now().strftime("%Y-%m-%d")
        if data["daily_date"] != today:
            update_user(user_id, daily_messages=0, daily_date=today, daily_mission_done=0)
            data = get_user(user_id)
        if data["daily_mission_done"]:
            await query.edit_message_text("Вы уже выполнили задание сегодня.", reply_markup=get_main_keyboard(user_id))
            return
        if data["daily_messages"] >= DAILY_MISSION_MESSAGES:
            new_balance = data["balance"] + DAILY_MISSION_REWARD
            update_user(user_id, balance=new_balance, daily_mission_done=1)
            await query.edit_message_text(f"Задание выполнено! Вы получили {DAILY_MISSION_REWARD} AST.", reply_markup=get_main_keyboard(user_id))
        else:
            await query.edit_message_text(f"Напишите сегодня {DAILY_MISSION_MESSAGES - data['daily_messages']} сообщений в чате, чтобы выполнить задание и получить {DAILY_MISSION_REWARD} AST.", reply_markup=get_main_keyboard(user_id))
    elif query.data == "referrals":
        ref_link = f"https://t.me/{(await context.bot.get_me()).username}?start=ref_{user_id}"
        data = get_user(user_id)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (user_id,))
        count = cur.fetchone()[0]
        conn.close()
        text = f"Ваша реферальная ссылка:\n{ref_link}\n\nПриглашено пользователей: {count}\nЗа каждого нового пользователя вы получаете {REFERRAL_REWARD} AST."
        await query.edit_message_text(text, reply_markup=get_main_keyboard(user_id))
    elif query.data == "transfer":
        context.user_data["state"] = "waiting_transfer_target"
        await query.edit_message_text(
            "Введите ID получателя (число) или @username.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="main_menu")]])
        )
    elif query.data == "admin_panel":
        if not is_admin(user_id):
            await query.edit_message_text("Доступ запрещён.", reply_markup=get_main_keyboard(user_id))
            return
        await query.edit_message_text("Админ-панель", reply_markup=get_admin_keyboard())
    elif query.data == "admin_add_promo":
        if not is_admin(user_id):
            return
        context.user_data["state"] = "admin_add_promo"
        await query.edit_message_text(
            "Введите промокод, награду и лимит через пробел.\nПример: SUMMER 10 5",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="admin_panel")]])
        )
    elif query.data == "admin_list_promo":
        if not is_admin(user_id):
            return
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT code, reward, max_uses, used FROM promocodes")
        rows = cur.fetchall()
        conn.close()
        if not rows:
            text = "Нет активных промокодов."
        else:
            text = "Промокоды:\n"
            for code, reward, max_uses, used in rows:
                text += f"• {code}: {reward} AST (использовано {used}/{max_uses})\n"
        await query.edit_message_text(text, reply_markup=get_admin_keyboard())
    elif query.data == "admin_remove_promo":
        if not is_admin(user_id):
            return
        context.user_data["state"] = "admin_remove_promo"
        await query.edit_message_text(
            "Введите код промокода для удаления.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="admin_panel")]])
        )
    elif query.data == "admin_create_contest":
        if not is_admin(user_id):
            return
        context.user_data["state"] = "admin_contest_text"
        await query.edit_message_text(
            "Введите текст конкурса:",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="admin_panel")]])
        )
    elif query.data.startswith("contest_join_"):
        contest_id = int(query.data.split("_")[2])
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT status, end_time FROM contests WHERE id = ?", (contest_id,))
        row = cur.fetchone()
        if not row:
            await query.edit_message_text("Конкурс не найден.", reply_markup=get_main_keyboard(user_id))
            conn.close()
            return
        status, end_time = row
        if status != "active":
            await query.edit_message_text("Конкурс уже завершён.", reply_markup=get_main_keyboard(user_id))
            conn.close()
            return
        if int(time.time()) > end_time:
            await query.edit_message_text("Конкурс истек.", reply_markup=get_main_keyboard(user_id))
            conn.close()
            return
        cur.execute("SELECT 1 FROM contest_participants WHERE contest_id = ? AND user_id = ?", (contest_id, user_id))
        if cur.fetchone():
            await query.edit_message_text("Вы уже участвуете в этом конкурсе.", reply_markup=get_main_keyboard(user_id))
            conn.close()
            return
        data = get_user(user_id)
        if data["balance"] < CONTEST_COST:
            context.user_data["state"] = "waiting_contest_bonus"
            context.user_data["contest_id"] = contest_id
            await query.edit_message_text(
                f"У вас недостаточно AST для участия (нужно {CONTEST_COST}). Напишите любое сообщение в группе, чтобы получить {BONUS_FOR_MESSAGE_IN_CONTEST} AST бонус, и затем снова нажмите 'Участвовать'.",
                reply_markup=get_main_keyboard(user_id)
            )
            conn.close()
            return
        new_balance = data["balance"] - CONTEST_COST
        update_user(user_id, balance=new_balance)
        cur.execute("INSERT INTO contest_participants (contest_id, user_id) VALUES (?, ?)", (contest_id, user_id))
        cur.execute("SELECT message_id, channel_chat_id, text, photo_id FROM contests WHERE id = ?", (contest_id,))
        msg_id, chat_id, txt, photo = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM contest_participants WHERE contest_id = ?", (contest_id,))
        count = cur.fetchone()[0]
        conn.commit()
        conn.close()
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(f"Участвовать ({count})", callback_data=f"contest_join_{contest_id}")]])
        try:
            await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=msg_id,
                text=txt,
                reply_markup=keyboard
            )
        except Exception:
            pass
        await query.edit_message_text("Вы успешно участвуете в конкурсе!", reply_markup=get_main_keyboard(user_id))

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not await is_subscribed(user_id, context):
        await update.message.reply_text("Подпишитесь на каналы.", reply_markup=get_subscription_keyboard())
        return
    text = update.message.text.strip()
    state = context.user_data.get("state")

    if state == "waiting_promo":
        context.user_data["state"] = None
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT reward, max_uses, used FROM promocodes WHERE code = ?", (text,))
        row = cur.fetchone()
        if not row:
            await update.message.reply_text("Промокод не найден.", reply_markup=get_main_keyboard(user_id))
            conn.close()
            return
        reward, max_uses, used = row
        if used >= max_uses:
            await update.message.reply_text("Промокод уже исчерпан.", reply_markup=get_main_keyboard(user_id))
            conn.close()
            return
        cur.execute("SELECT 1 FROM promo_uses WHERE user_id = ? AND code = ?", (user_id, text))
        if cur.fetchone():
            await update.message.reply_text("Вы уже использовали этот промокод.", reply_markup=get_main_keyboard(user_id))
            conn.close()
            return
        cur.execute("UPDATE promocodes SET used = used + 1 WHERE code = ?", (text,))
        cur.execute("INSERT INTO promo_uses (user_id, code) VALUES (?, ?)", (user_id, text))
        data = get_user(user_id)
        new_balance = data["balance"] + reward
        update_user(user_id, balance=new_balance)
        conn.commit()
        conn.close()
        await update.message.reply_text(f"Промокод активирован! Вы получили {reward} AST.", reply_markup=get_main_keyboard(user_id))
        return

    if state == "waiting_prefix_text":
        context.user_data["state"] = None
        data = get_user(user_id)
        if data["balance"] < PREFIX_PRICE:
            await update.message.reply_text("Недостаточно AST.", reply_markup=get_shop_keyboard())
            return
        new_balance = data["balance"] - PREFIX_PRICE
        expiry = int(time.time()) + PREFIX_DURATION * 86400
        if data["prefix"] and data["prefix_expiry"] > int(time.time()):
            new_expiry = data["prefix_expiry"] + PREFIX_DURATION * 86400
        else:
            new_expiry = expiry
        update_user(user_id, balance=new_balance, prefix=text, prefix_expiry=new_expiry)
        await update.message.reply_text(
            f"Префикс '{text}' установлен до {datetime.fromtimestamp(new_expiry).strftime('%Y-%m-%d %H:%M')}.",
            reply_markup=get_main_keyboard(user_id)
        )
        return

    if state == "waiting_transfer_target":
        context.user_data["state"] = "waiting_transfer_amount"
        target = text
        if target.startswith("@"):
            username = target[1:]
            try:
                chat = await context.bot.get_chat(username)
                target_id = chat.id
            except Exception:
                await update.message.reply_text("Пользователь с таким username не найден.", reply_markup=get_main_keyboard(user_id))
                context.user_data["state"] = None
                return
        else:
            try:
                target_id = int(target)
                await context.bot.get_chat(target_id)
            except:
                await update.message.reply_text("Некорректный ID пользователя.", reply_markup=get_main_keyboard(user_id))
                context.user_data["state"] = None
                return
        if target_id == user_id:
            await update.message.reply_text("Нельзя переводить самому себе.", reply_markup=get_main_keyboard(user_id))
            context.user_data["state"] = None
            return
        context.user_data["transfer_target"] = target_id
        await update.message.reply_text(
            "Введите сумму для перевода (целое число):",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="main_menu")]])
        )
        return

    if state == "waiting_transfer_amount":
        context.user_data["state"] = None
        try:
            amount = int(text)
            if amount <= 0:
                raise ValueError
        except:
            await update.message.reply_text("Введите положительное число.", reply_markup=get_main_keyboard(user_id))
            return
        target_id = context.user_data.get("transfer_target")
        if not target_id:
            await update.message.reply_text("Ошибка. Попробуйте сначала.", reply_markup=get_main_keyboard(user_id))
            return
        sender_data = get_user(user_id)
        if sender_data["balance"] < amount:
            await update.message.reply_text("Недостаточно AST.", reply_markup=get_main_keyboard(user_id))
            return
        get_user(target_id)
        new_sender_balance = sender_data["balance"] - amount
        update_user(user_id, balance=new_sender_balance)
        target_data = get_user(target_id)
        new_target_balance = target_data["balance"] + amount
        update_user(target_id, balance=new_target_balance)
        await update.message.reply_text(
            f"Перевод {amount} AST пользователю с ID {target_id} выполнен.",
            reply_markup=get_main_keyboard(user_id)
        )
        try:
            await context.bot.send_message(target_id, f"Вы получили {amount} AST от пользователя с ID {user_id}.")
        except Exception:
            pass
        return

    if state == "admin_add_promo" and is_admin(user_id):
        context.user_data["state"] = None
        parts = text.split()
        if len(parts) != 3:
            await update.message.reply_text("Неверный формат. Нужно: код награда лимит", reply_markup=get_admin_keyboard())
            return
        code, reward_str, limit_str = parts
        try:
            reward = int(reward_str)
            limit = int(limit_str)
        except ValueError:
            await update.message.reply_text("Награда и лимит должны быть числами.", reply_markup=get_admin_keyboard())
            return
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("INSERT OR REPLACE INTO promocodes (code, reward, max_uses, used, creator_id) VALUES (?, ?, ?, 0, ?)",
                    (code, reward, limit, user_id))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"Промокод '{code}' создан! ({reward} AST, {limit} использований)", reply_markup=get_admin_keyboard())
        return

    if state == "admin_remove_promo" and is_admin(user_id):
        context.user_data["state"] = None
        code = text
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("DELETE FROM promocodes WHERE code = ?", (code,))
        cur.execute("DELETE FROM promo_uses WHERE code = ?", (code,))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"Промокод '{code}' удалён.", reply_markup=get_admin_keyboard())
        return

    if state == "admin_contest_text" and is_admin(user_id):
        context.user_data["contest_text"] = text
        context.user_data["state"] = "admin_contest_photo"
        await update.message.reply_text(
            "Теперь отправьте фото для конкурса (или нажмите 'Пропустить').",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Пропустить", callback_data="admin_contest_skip_photo")]])
        )
        return

    if state == "admin_contest_photo" and is_admin(user_id):
        context.user_data["state"] = "admin_contest_time"
        if update.message.photo:
            photo = update.message.photo[-1].file_id
            context.user_data["contest_photo"] = photo
        else:
            context.user_data["contest_photo"] = None
        await update.message.reply_text(
            "Введите длительность конкурса в минутах (целое число).",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="admin_panel")]])
        )

    if state == "admin_contest_time" and is_admin(user_id):
        try:
            minutes = int(text)
        except ValueError:
            await update.message.reply_text("Введите целое число минут.", reply_markup=get_admin_keyboard())
            return
        if minutes <= 0:
            await update.message.reply_text("Время должно быть положительным.", reply_markup=get_admin_keyboard())
            return
        context.user_data["state"] = None
        contest_text = context.user_data.get("contest_text", "")
        photo_id = context.user_data.get("contest_photo")
        end_time = int(time.time()) + minutes * 60
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("INSERT INTO contests (text, photo_id, end_time) VALUES (?, ?, ?)", (contest_text, photo_id, end_time))
        contest_id = cur.lastrowid
        conn.commit()
        conn.close()
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(f"Участвовать (0)", callback_data=f"contest_join_{contest_id}")]])
        try:
            if photo_id:
                msg = await context.bot.send_photo(
                    chat_id=CHANNEL_FOR_CONTESTS,
                    photo=photo_id,
                    caption=contest_text,
                    reply_markup=keyboard
                )
            else:
                msg = await context.bot.send_message(
                    chat_id=CHANNEL_FOR_CONTESTS,
                    text=contest_text,
                    reply_markup=keyboard
                )
            conn = sqlite3.connect(DB_NAME)
            cur = conn.cursor()
            cur.execute("UPDATE contests SET message_id = ?, channel_chat_id = ? WHERE id = ?", (msg.message_id, msg.chat_id, contest_id))
            conn.commit()
            conn.close()
        except Exception as e:
            await update.message.reply_text(f"Ошибка отправки в канал: {e}", reply_markup=get_admin_keyboard())
            return
        await update.message.reply_text(f"Конкурс создан! Он завершится через {minutes} минут.", reply_markup=get_admin_keyboard())
        context.job_queue.run_once(finish_contest, minutes * 60, chat_id=update.effective_chat.id, user_id=user_id, data=contest_id)

async def contest_skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    if not is_admin(user_id):
        return
    context.user_data["contest_photo"] = None
    context.user_data["state"] = "admin_contest_time"
    await query.edit_message_text(
        "Введите длительность конкурса в минутах.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Отмена", callback_data="admin_panel")]])
    )

async def finish_contest(context: ContextTypes.DEFAULT_TYPE):
    contest_id = context.job.data
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("SELECT text, photo_id, message_id, channel_chat_id FROM contests WHERE id = ? AND status = 'active'", (contest_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return
    txt, photo, msg_id, chat_id = row
    cur.execute("SELECT user_id FROM contest_participants WHERE contest_id = ?", (contest_id,))
    participants = [r[0] for r in cur.fetchall()]
    if participants:
        winner = random.choice(participants)
        cur.execute("UPDATE contests SET status = 'finished', winner_id = ? WHERE id = ?", (winner, contest_id))
        conn.commit()
        data = get_user(winner)
        new_balance = data["balance"] + CONTEST_WIN_REWARD
        update_user(winner, balance=new_balance)
        try:
            await context.bot.send_message(winner, f"Поздравляем! Вы выиграли конкурс и получили {CONTEST_WIN_REWARD} AST.")
        except Exception:
            pass
        username = (await context.bot.get_chat_member(chat_id, winner)).user.username or "пользователь"
        win_text = f"Победитель конкурса: @{username}"
        if photo:
            await context.bot.send_photo(chat_id=chat_id, photo=photo, caption=f"{txt}\n\n{win_text}")
        else:
            await context.bot.send_message(chat_id=chat_id, text=f"{txt}\n\n{win_text}")
        try:
            await context.bot.edit_message_reply_markup(chat_id=chat_id, message_id=msg_id, reply_markup=None)
        except Exception:
            pass
    else:
        cur.execute("UPDATE contests SET status = 'finished' WHERE id = ?", (contest_id,))
        conn.commit()
        try:
            await context.bot.send_message(chat_id, "Конкурс завершён, участников не было.")
        except Exception:
            pass
    conn.close()

async def pre_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    await query.answer(ok=True)

async def successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    payload = update.message.successful_payment.invoice_payload
    parts = payload.split("_")
    if parts[0] == "ast":
        stars = int(parts[1])
        ast_amount = int(parts[2])
        data = get_user(user_id)
        new_balance = data["balance"] + ast_amount
        update_user(user_id, balance=new_balance)
        await update.message.reply_text(
            f"Оплата успешна! Вы получили {ast_amount} AST.",
            reply_markup=get_main_keyboard(user_id)
        )

async def count_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text or update.message.from_user.is_bot:
        return
    if update.message.text.startswith('/'):
        return
    user_id = update.message.from_user.id
    if not await is_subscribed(user_id, context):
        return
    data = get_user(user_id)
    state = context.user_data.get("state")
    if state == "waiting_contest_bonus":
        context.user_data["state"] = None
        new_balance = data["balance"] + BONUS_FOR_MESSAGE_IN_CONTEST
        update_user(user_id, balance=new_balance)
        try:
            await context.bot.send_message(user_id, f"Вы получили {BONUS_FOR_MESSAGE_IN_CONTEST} AST за сообщение в группе. Теперь вы можете участвовать в конкурсе.")
        except Exception:
            pass
        return
    increment = 1
    new_messages = data["messages"] + increment
    new_balance = data["balance"]
    today = datetime.now().strftime("%Y-%m-%d")
    if data["last_bonus_date"] != today:
        new_balance += DAILY_BONUS
        update_user(user_id, last_bonus_date=today)
        try:
            await context.bot.send_message(user_id, f"Ежедневный бонус: +{DAILY_BONUS} AST за активность сегодня.")
        except Exception:
            pass
    if new_messages >= MESSAGES_PER_AWARD:
        new_messages = 0
        new_balance += AST_REWARD
        await update.message.reply_text(f"+{AST_REWARD} AST (за {MESSAGES_PER_AWARD} сообщений)")
    if data["daily_date"] != today:
        update_user(user_id, daily_messages=0, daily_date=today, daily_mission_done=0)
        data = get_user(user_id)
    new_daily = data["daily_messages"] + 1
    update_user(user_id, daily_messages=new_daily)
    update_user(user_id, messages=new_messages, balance=new_balance)

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(CallbackQueryHandler(contest_skip_photo, pattern="admin_contest_skip_photo"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, handle_text))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.GROUP, count_message))
    app.add_handler(MessageHandler(filters.PHOTO & filters.ChatType.PRIVATE, handle_text))
    app.add_handler(PreCheckoutQueryHandler(pre_checkout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, successful_payment))
    app.run_polling()

if __name__ == "__main__":
    main()
