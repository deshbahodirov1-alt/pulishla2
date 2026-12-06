import asyncio
import html
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
import database as db

router = Router()
router.message.filter(F.from_user.id.in_(config.ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(config.ADMIN_IDS))


class AddCh(StatesGroup):
    chat = State()
    reward = State()


class Bcast(StatesGroup):
    msg = State()


def menu():
    b = InlineKeyboardButton
    return InlineKeyboardMarkup(inline_keyboard=[
        [b(text="➕ Majburiy kanal", callback_data="adm:add:required"),
         b(text="➕ Vazifa kanali", callback_data="adm:add:task")],
        [b(text="📋 Kanallar", callback_data="adm:list"), b(text="📊 Statistika", callback_data="adm:stats")],
        [b(text="📣 Xabar yuborish", callback_data="adm:bcast")],
    ])


@router.message(Command("admin"))
async def admin_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🛠 <b>Admin panel</b>", reply_markup=menu())


@router.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Bekor qilindi.", reply_markup=menu())


@router.callback_query(F.data == "adm:stats")
async def stats(cq: CallbackQuery):
    s = await db.stats()
    await cq.message.answer(
        f"📊 <b>Statistika</b>\n\nFoydalanuvchilar: <b>{s['total']}</b>\n"
        f"Ro’yxatdan o’tgan: <b>{s['registered']}</b>\nBugun qo’shilgan: <b>{s['today']}</b>\n"
        f"Jami ballar: <b>{s['balance']}</b>\nKanallar: <b>{s['channels']}</b>")
    await cq.answer()


# ---------- kanallar ----------
@router.callback_query(F.data == "adm:list")
async def list_ch(cq: CallbackQuery):
    chans = await db.list_channels()
    if not chans:
        await cq.message.answer("Kanallar yo’q.")
        return await cq.answer()
    lines, rows = [], []
    for c in chans:
        kind = "majburiy" if c["kind"] == "required" else f"vazifa (+{c['reward']})"
        lines.append(f"• <b>{html.escape(c['title'] or str(c['chat_id']))}</b> — {kind}")
        rows.append([InlineKeyboardButton(text=f"🗑 {c['title']}", callback_data=f"adm:del:{c['id']}")])
    await cq.message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await cq.answer()


@router.callback_query(F.data.startswith("adm:del:"))
async def del_ch(cq: CallbackQuery):
    await db.delete_channel(int(cq.data.split(":")[2]))
    await cq.answer("O’chirildi", show_alert=True)


@router.callback_query(F.data.startswith("adm:add:"))
async def add_start(cq: CallbackQuery, state: FSMContext):
    await state.set_state(AddCh.chat)
    await state.update_data(kind=cq.data.split(":")[2])
    await cq.message.answer("Kanalni yuboring: <code>@username</code>, havola yoki ID (<code>-100...</code>), "
                            "yoki kanaldan biror postni forward qiling.\n\n"
                            "⚠️ Bot o’sha kanalda <b>admin</b> bo’lishi shart. Bekor qilish: /cancel")
    await cq.answer()


def parse_chat(m: Message):
    fo = getattr(m, "forward_origin", None)
    if fo is not None and getattr(fo, "chat", None):
        return fo.chat.id
    t = (m.text or "").strip()
    for p in ("https://t.me/", "http://t.me/", "t.me/"):
        t = t.replace(p, "")
    if not t or t.startswith("+"):
        return None
    if t.lstrip("-").isdigit():
        return int(t)
    return "@" + t.lstrip("@").split("/")[0]


@router.message(AddCh.chat)
async def add_chat(m: Message, state: FSMContext, bot: Bot):
    ref = parse_chat(m)
    if ref is None:
        return await m.answer("Tushunmadim. @username, ID yoki forward yuboring.")
    try:
        chat = await bot.get_chat(ref)
        me = await bot.get_chat_member(chat.id, bot.id)
        if me.status not in ("administrator", "creator"):
            return await m.answer("❌ Bot bu kanalda admin emas. Avval botni admin qiling, so’ng qayta yuboring.")
        link = f"https://t.me/{chat.username}" if chat.username else (
            chat.invite_link or await bot.export_chat_invite_link(chat.id))
    except Exception as e:
        return await m.answer(f"❌ Kanal topilmadi yoki bot admin emas: <code>{html.escape(str(e))}</code>")
    data = await state.get_data()
    await state.update_data(chat_id=chat.id, title=chat.title, link=link)
    if data["kind"] == "task":
        await state.set_state(AddCh.reward)
        return await m.answer("Bu vazifa uchun necha ball berilsin? (son yuboring)")
    await db.add_channel(chat.id, chat.title, link, "required")
    await state.clear()
    await m.answer(f"✅ Majburiy kanal qo’shildi: <b>{html.escape(chat.title)}</b>", reply_markup=menu())


@router.message(AddCh.reward)
async def add_reward(m: Message, state: FSMContext):
    if not (m.text or "").strip().isdigit():
        return await m.answer("Faqat son yuboring.")
    d = await state.get_data()
    await db.add_channel(d["chat_id"], d["title"], d["link"], "task", int(m.text))
    await state.clear()
    await m.answer(f"✅ Vazifa kanali qo’shildi: <b>{html.escape(d['title'])}</b> (+{int(m.text)} ball)",
                   reply_markup=menu())


# ---------- xabar yuborish ----------
@router.callback_query(F.data == "adm:bcast")
async def bcast_start(cq: CallbackQuery, state: FSMContext):
    await state.set_state(Bcast.msg)
    await cq.message.answer("Hamma foydalanuvchilarga yuboriladigan xabarni yuboring (matn, rasm, video...). "
                            "Bekor qilish: /cancel")
    await cq.answer()


@router.message(Bcast.msg)
async def bcast_send(m: Message, state: FSMContext, bot: Bot):
    await state.clear()
    ids = await db.registered_ids()
    await m.answer(f"📣 {len(ids)} ta foydalanuvchiga yuborilmoqda...")
    ok = fail = 0
    for uid in ids:
        try:
            await bot.copy_message(uid, m.chat.id, m.message_id)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await m.answer(f"✅ Yuborildi: {ok}\n❌ Xato: {fail}", reply_markup=menu())
