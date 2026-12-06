import logging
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
