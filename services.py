import html
import logging

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import database as db

log = logging.getLogger(__name__)
OK_STATUSES = {"member", "administrator", "creator"}


async def is_member(bot, chat_id, user_id) -> bool:
    try:
        m = await bot.get_chat_member(chat_id, user_id)
    except Exception as e:  # bot kanalda admin emas yoki kanal o'chirilgan
        log.warning("get_chat_member(%s, %s) xato: %s", chat_id, user_id, e)
        return False
    return m.status in OK_STATUSES or (m.status == "restricted" and getattr(m, "is_member", False))


async def missing_channels(bot, user_id):
    """Foydalanuvchi obuna bo'lmagan majburiy kanallar ro'yxati."""
    missing = []
    for ch in await db.list_channels("required"):
        if not await is_member(bot, ch["chat_id"], user_id):
            missing.append(ch)
    return missing


def money(n) -> str:
    return f"{int(n):,}".replace(",", " ")


def withdraw_text(w) -> str:
    un = f"@{w['username']}" if w["username"] else "-"
    return (f"💸 <b>Pul yechish so’rovi #{w['id']}</b>\n\n"
            f"👤 {html.escape(w['first_name'] or '-')} ({html.escape(un)})\n"
            f"🆔 <code>{w['user_id']}</code>\n📱 {html.escape(w['phone'] or '-')}\n"
            f"💰 <b>{money(w['amount'])} so’m</b>\n💳 <code>{w['card']}</code>\n"
            f"✍️ {html.escape(w['holder'] or '-')}")


def withdraw_kb(wid):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ To’landi", callback_data=f"wd:ok:{wid}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"wd:no:{wid}")]])
