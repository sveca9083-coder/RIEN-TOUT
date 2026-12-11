
"""Telegram handlers for RIEN & TOUT."""

import logging
import re

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot import db

logger = logging.getLogger(__name__)

DB_KEY = "db"
REDIS_KEY = "redis"
SETTINGS_KEY = "settings"

STATUS_NEW = "new"
STATUS_NO_REPLY = "no_reply"
STATUS_REFUSED = "refused"
STATUS_UNDER_16 = "under_16"
STATUS_JOINED = "joined"
STATUS_LEFT = "left"
STATUS_NOT_WORKING = "not_working"

STATUS_NAMES = {
    STATUS_NEW: "🆕 Нові",
    STATUS_NO_REPLY: "⏳ Не відповідає",
    STATUS_REFUSED: "🚫 Відмова",
    STATUS_UNDER_16: "🔞 Немає 16",
    STATUS_JOINED: "✅ Приєдналася",
    STATUS_LEFT: "🚪 Вийшла",
    STATUS_NOT_WORKING: "⛔ Не робочі",
}

MENU_NEW = "🆕 Нові"
MENU_NO_REPLY = "⏳ Не відповідає"
MENU_REFUSED = "🚫 Відмова"
MENU_UNDER_16 = "🔞 Немає 16"
MENU_JOINED = "✅ Приєдналася"
MENU_LEFT = "🚪 Вийшла"
MENU_NOT_WORKING = "⛔ Не робочі"
MENU_SEARCH = "🔎 Пошук"
MENU_IMPORT = "📥 Імпорт"
MENU_STATS = "📊 Статистика"

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]{5,32}")
MAX_MESSAGE_LENGTH = 4000


# =========================================================
# SETTINGS / ACCESS
# =========================================================

def get_settings(context: ContextTypes.DEFAULT_TYPE):
    return context.application.bot_data.get(SETTINGS_KEY)


def get_admin_ids(context: ContextTypes.DEFAULT_TYPE) -> set[int]:
    settings = get_settings(context)

    if settings is None:
        return set()

    return set(settings.admin_ids)


async def require_admin(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    user = update.effective_user
    message = update.effective_message

    if user is None or message is None:
        return False

    if message.chat.type != "private":
        return False

    if user.id not in get_admin_ids(context):
        await message.reply_text(
            "⛔ У тебе немає доступу до адмін-панелі."
        )
        return False

    return True


async def require_callback_admin(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    query = update.callback_query

    if query is None:
        return False

    if query.message is None or query.message.chat.type != "private":
        await query.answer(
            "⛔ Ця дія доступна лише в особистому чаті.",
            show_alert=True,
        )
        return False

    if query.from_user.id not in get_admin_ids(context):
        await query.answer(
            "⛔ Немає доступу.",
            show_alert=True,
        )
        return False

    return True


# =========================================================
# KEYBOARDS
# =========================================================

def get_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [MENU_NEW, MENU_NO_REPLY],
            [MENU_REFUSED, MENU_UNDER_16],
            [MENU_JOINED, MENU_LEFT],
            [MENU_NOT_WORKING],
            [MENU_SEARCH, MENU_IMPORT],
            [MENU_STATS],
        ],
        resize_keyboard=True,
    )


def contact_keyboard(
    contact_id: int,
    status: str = STATUS_NEW,
) -> InlineKeyboardMarkup:
    if status == STATUS_NOT_WORKING:
        return InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "♻️ Повернути в нові",
                    callback_data=f"return_new:{contact_id}",
                )
            ]
        ])

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🔒 Взяти в роботу",
                callback_data=f"claim:{contact_id}",
            )
        ],
        [
            InlineKeyboardButton(
                "⏳ Не відповідає",
                callback_data=f"no_reply:{contact_id}",
            ),
            InlineKeyboardButton(
                "🚫 Відмова",
                callback_data=f"refused:{contact_id}",
            ),
        ],
        [
            InlineKeyboardButton(
                "🔞 Немає 16",
                callback_data=f"under16:{contact_id}",
            ),
            InlineKeyboardButton(
                "✅ Приєдналася",
                callback_data=f"joined:{contact_id}",
            ),
        ],
        [
            InlineKeyboardButton(
                "⛔ Не робочий",
                callback_data=f"not_working:{contact_id}",
            )
        ],
    ])


def statistics_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📅 Сьогодні",
                callback_data="stats:today",
            ),
            InlineKeyboardButton(
                "📆 Вчора",
                callback_data="stats:yesterday",
            ),
        ],
        [
            InlineKeyboardButton(
                "🗓 7 днів",
                callback_data="stats:week",
            ),
            InlineKeyboardButton(
                "📈 Увесь час",
                callback_data="stats:all",
            ),
        ],
    ])


# =========================================================
# START / COMMANDS
# =========================================================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not await require_admin(update, context):
        return

    user = update.effective_user
    message = update.effective_message
    pool = context.bot_data.get(DB_KEY)

    if user is None or message is None:
        return

    if pool is not None:
        try:
            await db.upsert_user(
                pool,
                user.id,
                user.username,
                user.first_name,
            )
        except Exception:
            logger.exception("Could not save admin information.")

    context.user_data.clear()

    await message.reply_text(
        "Привіт! Це адмін-панель 𝗥𝗜𝗘𝗡 & 𝗧𝗢𝗨𝗧.\n\n"
        "Обирай потрібний розділ:",
        reply_markup=get_menu_keyboard(),
    )


async def set_bot_commands(application: Application) -> None:
    await application.bot.set_my_commands([
        ("start", "Відкрити адмін-панель"),
    ])


# =========================================================
# CONTACT LISTS
# =========================================================

async def show_status(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    status: str,
) -> None:
    message = update.effective_message
    pool = context.bot_data.get(DB_KEY)

    if message is None:
        return

    if pool is None:
        await message.reply_text(
            "⚠️ База даних зараз недоступна."
        )
        return

    try:
        contacts = await db.get_contacts_by_status(
            pool,
            status,
            limit=30,
        )
    except Exception:
        logger.exception("Could not load contacts.")
        await message.reply_text(
            "❌ Не вдалося завантажити контакти."
        )
        return

    title = STATUS_NAMES.get(status, status)

    if not contacts:
        await message.reply_text(
            f"{title}\n\nПоки тут нікого немає."
        )
        return

    await message.reply_text(
        f"{title}\n\nЗнайдені контакти:"
    )

    for contact in contacts:
        username = contact["username"]
        text = f"👤 @{username}"

        if contact["age"] is not None:
            text += f"\n🎂 Вік: {contact['age']}"

        if contact["claimed_by"]:
            try:
                admin_name = await db.get_admin_display_name(
                    pool,
                    contact["claimed_by"],
                )
                text += f"\n🔒 Закріплено за: {admin_name}"
            except Exception:
                logger.exception("Could not load admin name.")

        await message.reply_text(
            text,
            reply_markup=contact_keyboard(
                contact["id"],
                contact["status"],
            ),
        )


# =========================================================
# MENU ROUTER
# =========================================================

async def menu_button(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not await require_admin(update, context):
        return

    message = update.effective_message

    if message is None or not message.text:
        return

    selected = message.text.strip()

    status_by_menu = {
        MENU_NEW: STATUS_NEW,
        MENU_NO_REPLY: STATUS_NO_REPLY,
        MENU_REFUSED: STATUS_REFUSED,
        MENU_UNDER_16: STATUS_UNDER_16,
        MENU_JOINED: STATUS_JOINED,
        MENU_LEFT: STATUS_LEFT,
        MENU_NOT_WORKING: STATUS_NOT_WORKING,
    }

    if selected in status_by_menu:
        await show_status(
            update,
            context,
            status_by_menu[selected],
        )

    elif selected == MENU_SEARCH:
        await search_start(update, context)

    elif selected == MENU_IMPORT:
        await import_start(update, context)

    elif selected == MENU_STATS:
        await statistics(update, context)


# =========================================================
# CONTACT CALLBACKS
# =========================================================

async def contact_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if not await require_callback_admin(update, context):
        return

    answered = False

    async def answer(
        text: str | None = None,
        show_alert: bool = False,
    ) -> None:
        nonlocal answered

        if answered:
            return

        answered = True
        await query.answer(
            text=text,
            show_alert=show_alert,
        )

    pool = context.bot_data.get(DB_KEY)

    if pool is None:
        await answer(
            "⚠️ База даних недоступна.",
            show_alert=True,
        )
        return

    try:
        action, raw_id = (query.data or "").split(":", 1)
        contact_id = int(raw_id)

        contact = await db.get_contact(pool, contact_id)

        if contact is None:
            await answer(
                "Контакт не знайдено.",
                show_alert=True,
            )
            return

        admin_id = query.from_user.id
        current_status = contact["status"]
        claimed_by = contact["claimed_by"]

        if action == "claim":
            if current_status == STATUS_NOT_WORKING:
                await answer(
                    "Цей контакт позначений як не робочий.",
                    show_alert=True,
                )
                return

            if claimed_by not in (None, admin_id):
                admin_name = await db.get_admin_display_name(
                    pool,
                    claimed_by,
                )
                await answer(
                    f"Контакт уже закріплений за {admin_name}.",
                    show_alert=True,
                )
                return

            success = await db.claim_contact(
                pool,
                contact_id,
                admin_id,
            )

            if success:
                await answer("🔒 Контакт закріплено за тобою.")
            else:
                await answer(
                    "Не вдалося закріпити контакт. "
                    "Можливо, його вже взяли.",
                    show_alert=True,
                )
            return

        if action == "return_new":
            if current_status != STATUS_NOT_WORKING:
                await answer("Контакт уже не в цій категорії.")
                return

            success = await db.return_to_new(
                pool,
                contact_id,
                admin_id,
            )

            if not success:
                await answer(
                    "Не вдалося повернути контакт.",
                    show_alert=True,
                )
                return

            await answer("Контакт повернуто в нові.")

            await query.edit_message_text(
                f"👤 @{contact['username']}\n\n"
                "📌 Статус: 🆕 Нові"
            )
            return

        if current_status == STATUS_NOT_WORKING:
            await answer(
                "Спочатку поверни контакт у категорію «Нові».",
                show_alert=True,
            )
            return

        if claimed_by not in (None, admin_id):
            admin_name = await db.get_admin_display_name(
                pool,
                claimed_by,
            )
            await answer(
                f"Контакт обробляє {admin_name}.",
                show_alert=True,
            )
            return

        if action == "under16":
            context.user_data["waiting_age"] = contact_id

            await answer()

            await query.message.reply_text(
                f"🔞 Введи вік користувача "
                f"@{contact['username']}.\n\n"
                "Надішли лише число, наприклад: 15"
            )
            return

        if action == "no_reply":
            success = await db.set_no_reply(
                pool,
                contact_id,
                admin_id,
            )

            if not success:
                await answer(
                    "Не вдалося оновити статус.",
                    show_alert=True,
                )
                return

            new_text = (
                f"👤 @{contact['username']}\n\n"
                "📌 Статус: ⏳ Не відповідає\n"
                "⏰ Таймер 48 годин запущено."
            )

        elif action == "refused":
            success = await db.update_status(
                pool,
                contact_id,
                STATUS_REFUSED,
                admin_id,
            )

            if not success:
                await answer(
                    "Не вдалося оновити статус.",
                    show_alert=True,
                )
                return

            if claimed_by == admin_id:
                await db.release_contact(
                    pool,
                    contact_id,
                    admin_id,
                )

            new_text = (
                f"👤 @{contact['username']}\n\n"
                "📌 Статус: 🚫 Відмова"
            )

        elif action == "joined":
            success = await db.update_status(
                pool,
                contact_id,
                STATUS_JOINED,
                admin_id,
            )

            if not success:
                await answer(
                    "Не вдалося оновити статус.",
                    show_alert=True,
                )
                return

            if claimed_by == admin_id:
                await db.release_contact(
                    pool,
                    contact_id,
                    admin_id,
                )

            new_text = (
                f"👤 @{contact['username']}\n\n"
                "📌 Статус: ✅ Приєдналася"
            )

        elif action == "not_working":
            success = await db.set_not_working(
                pool,
                contact_id,
                admin_id,
            )

            if not success:
                await answer(
                    "Не вдалося оновити статус.",
                    show_alert=True,
                )
                return

            if claimed_by == admin_id:
                await db.release_contact(
                    pool,
                    contact_id,
                    admin_id,
                )

            new_text = (
                f"👤 @{contact['username']}\n\n"
                "📌 Статус: ⛔ Не робочий"
            )

        else:
            await answer(
                "Невідома дія.",
                show_alert=True,
            )
            return

        await answer("Готово.")
        await query.edit_message_text(new_text)

    except Exception:
        logger.exception("Contact callback failed.")

        try:
            await answer(
                "❌ Сталася помилка. Спробуй ще раз.",
                show_alert=True,
            )
        except Exception:
            logger.exception("Could not answer contact callback.")


# =========================================================
# AGE INPUT
# =========================================================

async def handle_age_input(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    message = update.effective_message
    pool = context.bot_data.get(DB_KEY)
    contact_id = context.user_data.get("waiting_age")

    if message is None or contact_id is None:
        return False

    if pool is None:
        await message.reply_text(
            "⚠️ База даних недоступна."
        )
        return True

    if not message.text:
        await message.reply_text(
            "Надішли вік цифрами."
        )
        return True

    raw_age = message.text.strip()

    if not raw_age.isdigit():
        await message.reply_text(
            "❌ Введи лише цифри. Наприклад: 15"
        )
        return True

    age = int(raw_age)

    if age < 1 or age > 120:
        await message.reply_text(
            "❌ Вкажи коректний вік."
        )
        return True

    contact = await db.get_contact(pool, contact_id)

    if contact is None:
        context.user_data.pop("waiting_age", None)
        await message.reply_text(
            "❌ Контакт не знайдено."
        )
        return True

    if age < 16:
        status = STATUS_UNDER_16
        result = "🔞 Немає 16"
    else:
        status = STATUS_NO_REPLY
        result = (
            "⏳ Не відповідає\n"
            "⏰ Таймер 48 годин запущено."
        )

    user = update.effective_user

    if user is None:
        return True

    success = await db.set_age_and_status(
        pool,
        contact_id,
        age,
        status,
        user.id,
    )

    if not success:
        await message.reply_text(
            "❌ Не вдалося зберегти вік і статус."
        )
        return True

    context.user_data.pop("waiting_age", None)

    await message.reply_text(
        f"👤 @{contact['username']}\n\n"
        f"🎂 Вік: {age}\n"
        f"📌 Статус: {result}"
    )

    return True


# =========================================================
# SEARCH
# =========================================================

async def search_start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message

    if message is None:
        return

    context.user_data.pop("waiting_age", None)
    context.user_data["mode"] = "search"

    await message.reply_text(
        "🔎 Надішли username для пошуку.\n\n"
        "Наприклад: @username"
    )


async def search_user(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    pool = context.bot_data.get(DB_KEY)

    if message is None or not message.text:
        return

    if pool is None:
        await message.reply_text(
            "⚠️ База даних недоступна."
        )
        return

    username = message.text.strip().lstrip("@")

    if not USERNAME_PATTERN.fullmatch(username):
        await message.reply_text(
            "❌ Перевір username і спробуй ще раз."
        )
        return

    try:
        contact = await db.get_contact_by_username(
            pool,
            username,
        )
    except Exception:
        logger.exception("Contact search failed.")
        await message.reply_text(
            "❌ Не вдалося виконати пошук."
        )
        return

    context.user_data.pop("mode", None)

    if contact is None:
        await message.reply_text(
            f"🔎 @{username}\n\n"
            "❌ Користувача не знайдено."
        )
        return

    text = (
        "🔎 Знайдено контакт\n\n"
        f"👤 @{contact['username']}\n"
        f"📌 Статус: "
        f"{STATUS_NAMES.get(contact['status'], contact['status'])}"
    )

    if contact["age"] is not None:
        text += f"\n🎂 Вік: {contact['age']}"

    if contact["claimed_by"]:
        admin_name = await db.get_admin_display_name(
            pool,
            contact["claimed_by"],
        )
        text += f"\n🔒 Закріплено за: {admin_name}"

    if contact["notes"]:
        text += f"\n📝 {contact['notes']}"

    await message.reply_text(
        text,
        reply_markup=contact_keyboard(
            contact["id"],
            contact["status"],
        ),
    )


# =========================================================
# IMPORT
# =========================================================

async def import_start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message

    if message is None:
        return

    context.user_data.pop("waiting_age", None)
    context.user_data["mode"] = "import"

    await message.reply_text(
        "📥 Надішли username — кожен з нового рядка:\n\n"
        "@user1\n"
        "@user2\n"
        "@user3"
    )


async def import_users(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    pool = context.bot_data.get(DB_KEY)

    if message is None or not message.text:
        return

    if pool is None:
        await message.reply_text(
            "⚠️ База даних недоступна."
        )
        return

    usernames = []
    seen = set()
    invalid = 0

    for line in message.text.splitlines():
        username = line.strip().lstrip("@")

        if not username:
            continue

        if not USERNAME_PATTERN.fullmatch(username):
            invalid += 1
            continue

        normalized = username.lower()

        if normalized not in seen:
            seen.add(normalized)
            usernames.append(username)

    added = 0
    skipped = 0

    for username in usernames:
        try:
            existing = await db.get_contact_by_username(
                pool,
                username,
            )

            if existing is not None:
                skipped += 1
                continue

            contact = await db.add_contact(
                pool,
                username,
                added_by=update.effective_user.id,
                source="import",
            )

            if contact is not None:
                added += 1
            else:
                skipped += 1

        except Exception:
            logger.exception(
                "Could not import username %s.",
                username,
            )
            skipped += 1

    context.user_data.pop("mode", None)

    await message.reply_text(
        "📥 Імпорт завершено.\n\n"
        f"✅ Додано: {added}\n"
        f"⏭ Пропущено: {skipped}\n"
        f"⚠️ Некоректних username: {invalid}"
    )


# =========================================================
# STATISTICS
# =========================================================

def period_name(period: str) -> str:
    return {
        "today": "📅 Сьогодні",
        "yesterday": "📆 Вчора",
        "week": "🗓 За 7 днів",
        "all": "📈 За весь час",
    }.get(period, "📈 За весь час")


async def build_statistics_text(
    pool,
    period: str = "all",
) -> str:
    total = await db.count_contacts(pool)

    status_counts = {}

    for status in STATUS_NAMES:
        status_counts[status] = await db.count_by_status(
            pool,
            status,
        )

    admin_stats = await db.get_admin_statistics(
        pool,
        period=period,
    )

    lines = [
        "📊 Статистика 𝗥𝗜𝗘𝗡 & 𝗧𝗢𝗨𝗧",
        "",
        f"👥 Усього контактів: {total}",
        "",
    ]

    for status, name in STATUS_NAMES.items():
        lines.append(
            f"{name}: {status_counts[status]}"
        )

    lines.extend([
        "",
        f"👮 Звіт по адмінах — {period_name(period)}",
    ])

    if not admin_stats:
        lines.append(
            "\nЗа цей період дій адмінів немає."
        )
    else:
        for admin in admin_stats:
            if admin["username"]:
                name = f"@{admin['username']}"
            elif admin["first_name"]:
                name = admin["first_name"]
            else:
                name = f"ID {admin['admin_id']}"

            lines.extend([
                "",
                f"👤 {name}",
                f"├─ 📊 Оброблено: {admin['processed_count']}",
                f"├─ 🔒 Взято в роботу: {admin['claimed_count']}",
                f"├─ ⏳ Не відповідає: {admin['no_reply_count']}",
                f"├─ 🚫 Відмова: {admin['refused_count']}",
                f"├─ 🔞 Немає 16: {admin['under_16_count']}",
                f"├─ ⛔ Не робочі: {admin['not_working_count']}",
                f"└─ ✅ Приєдналися: {admin['joined_count']}",
            ])

    return "\n".join(lines)


async def statistics(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.effective_message
    pool = context.bot_data.get(DB_KEY)

    if message is None:
        return

    if pool is None:
        await message.reply_text(
            "⚠️ База даних недоступна."
        )
        return

    try:
        text = await build_statistics_text(pool, "all")

        await message.reply_text(
            text[:MAX_MESSAGE_LENGTH],
            reply_markup=statistics_keyboard(),
        )

    except Exception:
        logger.exception("Statistics generation failed.")
        await message.reply_text(
            "❌ Не вдалося отримати статистику."
        )


async def statistics_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query

    if query is None:
        return

    if not await require_callback_admin(update, context):
        return

    answered = False

    async def answer(
        text: str | None = None,
        show_alert: bool = False,
    ) -> None:
        nonlocal answered

        if answered:
            return

        answered = True

        await query.answer(
            text=text,
            show_alert=show_alert,
        )

    pool = context.bot_data.get(DB_KEY)

    if pool is None:
        await answer(
            "⚠️ База даних недоступна.",
            show_alert=True,
        )
        return

    try:
        _, period = (query.data or "").split(":", 1)
    except ValueError:
        await answer(
            "❌ Некоректний період.",
            show_alert=True,
        )
        return

    if period not in {"today", "yesterday", "week", "all"}:
        await answer(
            "❌ Невідомий період.",
            show_alert=True,
        )
        return

    try:
        text = await build_statistics_text(
            pool,
            period,
        )

        await answer()

        await query.edit_message_text(
            text[:MAX_MESSAGE_LENGTH],
            reply_markup=statistics_keyboard(),
        )

    except Exception:
        logger.exception("Statistics callback failed.")

        try:
            await answer(
                "❌ Не вдалося оновити статистику.",
                show_alert=True,
            )
        except Exception:
            logger.exception(
                "Could not answer statistics callback."
            )


# =========================================================
# TEXT ROUTER
# =========================================================

async def text_router(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not await require_admin(update, context):
        return

    if await handle_age_input(update, context):
        return

    mode = context.user_data.get("mode")

    if mode == "search":
        await search_user(update, context)

    elif mode == "import":
        await import_users(update, context)


# =========================================================
# GROUP JOIN / LEAVE + IRIS WELCOME
# =========================================================

def is_member_status(member) -> bool:
    """Check whether a Telegram chat member currently belongs to the group."""

    if member.status in {"member", "administrator", "creator"}:
        return True

    if member.status == "restricted":
        return bool(getattr(member, "is_member", False))

    return False


async def chat_member_update(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    member_update = update.chat_member

    if member_update is None:
        return

    settings = get_settings(context)

    if settings is None or settings.target_chat_id is None:
        return

    if member_update.chat.id != settings.target_chat_id:
        return

    user = member_update.new_chat_member.user

    if user is None or user.is_bot:
        return

    old_is_member = is_member_status(
        member_update.old_chat_member
    )
    new_is_member = is_member_status(
        member_update.new_chat_member
    )

    pool = context.bot_data.get(DB_KEY)

    # A user has joined the configured group.
    if new_is_member and not old_is_member:
        if pool is not None:
            try:
                contact = await db.get_contact_by_telegram_id(
                    pool,
                    user.id,
                )

                if contact is None and user.username:
                    contact = await db.get_contact_by_username(
                        pool,
                        user.username,
                    )

                if contact is None and user.username:
                    contact = await db.add_contact(
                        pool,
                        user.username,
                        source="chat_join",
                    )

                if contact is not None:
                    updated_contact = await db.update_telegram_user(
                        pool,
                        contact["id"],
                        telegram_id=user.id,
                        username=user.username,
                        first_name=user.first_name,
                    )

                    if updated_contact is not None:
                        await db.update_status(
                            pool,
                            contact["id"],
                            STATUS_JOINED,
                            admin_id=None,
                            note="Automatic group join detection",
                        )

                        if contact["claimed_by"] is not None:
                            await db.release_contact(
                                pool,
                                contact["id"],
                                contact["claimed_by"],
                            )

            except Exception:
                logger.exception(
                    "Could not save joined member %s.",
                    user.id,
                )

        # Welcome message is independent of database availability.
        welcome = settings.welcome_text

        try:
            await context.bot.send_message(
                chat_id=member_update.chat.id,
                text=welcome,
            )
        except TelegramError:
            logger.exception(
                "Could not send Iris welcome message."
            )

    # A user has left or been removed from the group.
    elif old_is_member and not new_is_member:
        if pool is None:
            return

        try:
            contact = await db.get_contact_by_telegram_id(
                pool,
                user.id,
            )

            if contact is None and user.username:
                contact = await db.get_contact_by_username(
                    pool,
                    user.username,
                )

            if contact is None:
                return

            updated_contact = await db.update_telegram_user(
                pool,
                contact["id"],
                telegram_id=user.id,
                username=user.username,
                first_name=user.first_name,
            )

            if updated_contact is None:
                return

            await db.update_status(
                pool,
                contact["id"],
                STATUS_LEFT,
                admin_id=None,
                note="Automatic group leave detection",
            )

            if contact["claimed_by"] is not None:
                await db.release_contact(
                    pool,
                    contact["id"],
                    contact["claimed_by"],
                )

        except Exception:
            logger.exception(
                "Could not process group leave for user %s.",
                user.id,
            )


# =========================================================
# 48-HOUR TIMER
# =========================================================

async def expiration_job(
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    pool = context.bot_data.get(DB_KEY)

    if pool is None:
        return

    try:
        count = await db.return_expired_no_reply(pool)

        if count:
            logger.info(
                "Returned %s expired contacts to the new queue.",
                count,
            )

    except Exception:
        logger.exception(
            "48-hour expiration job failed."
        )


# =========================================================
# ERROR HANDLER
# =========================================================

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    logger.error(
        "Unhandled Telegram bot exception.",
        exc_info=context.error,
    )


# =========================================================
# REGISTER HANDLERS
# =========================================================

def register_handlers(application: Application) -> None:
    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        ChatMemberHandler(
            chat_member_update,
            ChatMemberHandler.CHAT_MEMBER,
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            statistics_callback,
            pattern=r"^stats:(today|yesterday|week|all)$",
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            contact_callback,
            pattern=(
                r"^(claim|no_reply|refused|under16|joined|"
                r"not_working|return_new):\d+$"
            ),
        )
    )

    menu_pattern = (
        r"^(🆕 Нові|⏳ Не відповідає|🚫 Відмова|🔞 Немає 16|"
        r"✅ Приєдналася|🚪 Вийшла|⛔ Не робочі|🔎 Пошук|"
        r"📥 Імпорт|📊 Статистика)$"
    )

    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE & filters.Regex(menu_pattern),
            menu_button,
        )
    )

    application.add_handler(
        MessageHandler(
            filters.ChatType.PRIVATE
            & filters.TEXT
            & ~filters.COMMAND,
            text_router,
        )
    )

    if application.job_queue is not None:
        application.job_queue.run_repeating(
            expiration_job,
            interval=300,
            first=10,
        )
    else:
        logger.warning(
            "JobQueue is unavailable. "
            "The 48-hour expiration timer will not run."
        )
