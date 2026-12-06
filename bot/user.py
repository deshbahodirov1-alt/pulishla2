import html
import logging
from aiogram import Bot, F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

import config
import database as db
import services
from . import keyboards as kb

router = Router()
log = logging.getLogger(__name__)


async def proceed(msg: Message, bot: Bot, uid: int):
    """Obunani tekshiradi: yetishmasa kanallarni ko'rsatadi, bo'lmasa mini ilovani yuboradi."""
    missing = await services.missing_channels(bot, uid)
    if missing:
        await msg.answer("📢 Davom etish uchun quyidagi kanallarga obuna bo’ling, so’ng "
                         "<b>Obunani tekshirish</b> tugmasini bosing:", reply_markup=kb.sub_kb(missing))
        return
    ref = await db.complete_registration(uid)
    if ref:
        try:
            await bot.send_message(ref, f"🎉 Siz taklif qilgan do’st ro’yxatdan o’tdi! "
                                        f"Hisobingizga <b>+{services.money(config.REFERRAL_BONUS)}</b> so’m qo’shildi.")
        except Exception:
            pass
    markup = kb.app_kb()
    if markup:
        await msg.answer("✅ Tayyor! Mini ilovani ochib, omad g’ildiragini aylantiring va vazifalarni bajaring 👇",
                         reply_markup=markup)
    else:
        await msg.answer("✅ Tayyor! Mini ilova manzili hali sozlanmagan (WEBAPP_URL). Admin bilan bog’laning.")


@router.message(CommandStart())
async def cmd_start(m: Message, command: CommandObject, bot: Bot):
    ref = None
    if command.args and command.args.startswith("ref_") and command.args[4:].isdigit():
        ref = int(command.args[4:])
    await db.upsert_user(m.from_user, ref)
    user = await db.get_user(m.from_user.id)
    name = html.escape(m.from_user.first_name or "do’st")
    await m.answer(f"👋 Assalomu alaykum, <b>{name}</b>!\n\nBu yerda har kuni omad g’ildiragini aylantirib "
                   f"va vazifalarni bajarib pul ishlashingiz mumkin.")
    if not user["phone"]:
        await m.answer("Davom etish uchun pastdagi tugma orqali telefon raqamingizni yuboring 👇",
                       reply_markup=kb.contact_kb())
        return
    await proceed(m, bot, m.from_user.id)


@router.message(F.contact)
async def got_contact(m: Message, bot: Bot):
    if m.contact.user_id != m.from_user.id:
        await m.answer("Iltimos, faqat o’zingizning raqamingizni tugma orqali yuboring.")
        return
    await db.upsert_user(m.from_user)
    phone = m.contact.phone_number
    await db.set_phone(m.from_user.id, phone if phone.startswith("+") else "+" + phone)
    await m.answer("✅ Raqamingiz qabul qilindi.", reply_markup=ReplyKeyboardRemove())
    await proceed(m, bot, m.from_user.id)


@router.callback_query(F.data == "check_sub")
async def check_sub(cq: CallbackQuery, bot: Bot):
    missing = await services.missing_channels(bot, cq.from_user.id)
    if missing:
        await cq.answer("❌ Hali barcha kanallarga obuna bo’lmadingiz", show_alert=True)
        return
    await cq.answer("✅ Rahmat!")
    try:
        await cq.message.delete()
    except Exception:
        pass
    await proceed(cq.message, bot, cq.from_user.id)


@router.message(F.chat.type == "private")
async def fallback(m: Message, bot: Bot):
    user = await db.get_user(m.from_user.id)
    if not user or not user["phone"]:
        await m.answer("Boshlash uchun /start bosing.")
        return
    await proceed(m, bot, m.from_user.id)
