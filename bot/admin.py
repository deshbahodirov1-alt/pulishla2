import asyncio
import html
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
import database as db
import services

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
        [b(text="📺 Reklama qo’shish", callback_data="adm:addad"), b(text="📺 Reklamalar", callback_data="adm:ads")],
        [b(text="💸 Yechish so’rovlari", callback_data="adm:wd")],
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
        f"Jami balans: <b>{s['balance']}</b>\nKanallar: <b>{s['channels']}</b>")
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
        return await m.answer("Bu vazifa uchun necha so’m berilsin? (son yuboring)")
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
    await m.answer(f"✅ Vazifa kanali qo’shildi: <b>{html.escape(d['title'])}</b> (+{int(m.text)} so’m)",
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


# ---------- reklamalar ----------
class AddAd(StatesGroup):
    title = State()
    body = State()
    photo = State()
    link = State()
    reward = State()
    seconds = State()


def _skip(m: Message) -> bool:
    return (m.text or "").strip() == "/skip"


@router.callback_query(F.data == "adm:addad")
async def ad_start(cq: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(AddAd.title)
    await cq.message.answer("📺 Reklama <b>sarlavhasini</b> yuboring. Bekor qilish: /cancel")
    await cq.answer()


@router.message(AddAd.title)
async def ad_title(m: Message, state: FSMContext):
    if not m.text:
        return await m.answer("Matn yuboring.")
    await state.update_data(title=m.text[:80])
    await state.set_state(AddAd.body)
    await m.answer("Reklama <b>matnini</b> yuboring (yoki /skip).")


@router.message(AddAd.body)
async def ad_body(m: Message, state: FSMContext):
    await state.update_data(body=None if _skip(m) else (m.text or "")[:500])
    await state.set_state(AddAd.photo)
    await m.answer("<b>Rasm yoki video</b> yuboring (yoki /skip).\n\n🎬 Video: mp4, <b>20 MB gacha</b>, qisqa (5–20 soniya) bo’lsin.")


MAX_VIDEO = 20 * 1024 * 1024  # Telegram bot fayl yuklab olish chegarasi


@router.message(AddAd.photo)
async def ad_photo(m: Message, state: FSMContext):
    video = m.video or m.animation
    if m.photo:
        await state.update_data(photo_id=m.photo[-1].file_id, media_type="photo", dur=None)
    elif video:
        if (video.file_size or 0) > MAX_VIDEO:
            return await m.answer("❌ Video 20 MB dan katta. Uni siqib (qisqartirib) qayta yuboring.")
        await state.update_data(photo_id=video.file_id, media_type="video", dur=video.duration)
    elif _skip(m):
        await state.update_data(photo_id=None, media_type="photo", dur=None)
    else:
        return await m.answer("Rasm yoki video yuboring, yoki /skip.")
    await state.set_state(AddAd.link)
    await m.answer("<b>Havola</b> yuboring (https://... yoki t.me/...), yoki /skip.")


@router.message(AddAd.link)
async def ad_link(m: Message, state: FSMContext):
    link = None
    if not _skip(m):
        link = (m.text or "").strip()
        if link.startswith("t.me/"):
            link = "https://" + link
        if not link.startswith("http"):
            return await m.answer("Havola https:// bilan boshlanishi kerak yoki /skip.")
    await state.update_data(link=link)
    await state.set_state(AddAd.reward)
    await m.answer("Har bir ko’rish uchun necha <b>so’m</b> berilsin? (son)")


@router.message(AddAd.reward)
async def ad_reward(m: Message, state: FSMContext):
    if not (m.text or "").strip().isdigit():
        return await m.answer("Faqat son yuboring.")
    await state.update_data(reward=int(m.text))
    await state.set_state(AddAd.seconds)
    d = await state.get_data()
    hint = f" Video davomiyligi: {d['dur']} soniya." if d.get("dur") else ""
    await m.answer(f"Reklama necha <b>soniya</b> ko’rsatilsin? (5 dan 60 gacha).{hint}")


@router.message(AddAd.seconds)
async def ad_seconds(m: Message, state: FSMContext):
    if not (m.text or "").strip().isdigit():
        return await m.answer("Faqat son yuboring.")
    d = await state.get_data()
    sec = max(5, min(60, int(m.text)))
    aid = await db.add_ad(d["title"], d.get("body"), d.get("photo_id"), d.get("link"), d["reward"], sec,
                           d.get("media_type", "photo"))
    await state.clear()
    await m.answer(f"✅ Reklama #{aid} qo’shildi: <b>{html.escape(d['title'])}</b> "
                   f"(+{services.money(d['reward'])} so’m, {sec} soniya)", reply_markup=menu())


@router.callback_query(F.data == "adm:ads")
async def ads_list(cq: CallbackQuery):
    ads = await db.list_ads()
    if not ads:
        await cq.message.answer("Reklamalar yo’q.")
        return await cq.answer()
    lines, rows = [], []
    for a in ads:
        icon = "🎬" if a["media_type"] == "video" else ("🖼" if a["photo_id"] else "📝")
        lines.append(f"• {icon} #{a['id']} <b>{html.escape(a['title'])}</b> — +{services.money(a['reward'])} so’m, {a['seconds']} s")
        rows.append([InlineKeyboardButton(text=f"🗑 #{a['id']} {a['title'][:30]}", callback_data=f"adm:delad:{a['id']}")])
    await cq.message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await cq.answer()


@router.callback_query(F.data.startswith("adm:delad:"))
async def ad_delete(cq: CallbackQuery):
    await db.delete_ad(int(cq.data.split(":")[2]))
    await cq.answer("O’chirildi", show_alert=True)


# ---------- pul yechish so'rovlari ----------
@router.callback_query(F.data == "adm:wd")
async def wd_list(cq: CallbackQuery):
    rows = await db.pending_withdrawals()
    if not rows:
        await cq.message.answer("Kutilayotgan so’rovlar yo’q.")
    for w in rows:
        await cq.message.answer(services.withdraw_text(w), reply_markup=services.withdraw_kb(w["id"]))
    await cq.answer()


@router.callback_query(F.data.startswith("wd:"))
async def wd_process(cq: CallbackQuery, bot: Bot):
    _, act, wid = cq.data.split(":")
    ok = act == "ok"
    w = await db.process_withdrawal(int(wid), ok)
    if not w:
        return await cq.answer("Bu so’rov allaqachon ko’rib chiqilgan", show_alert=True)
    mark = "✅ To’langan" if ok else "❌ Rad etilgan (pul qaytarildi)"
    try:
        await cq.message.edit_text(cq.message.html_text + f"\n\n<b>{mark}</b>", reply_markup=None)
    except Exception:
        pass
    text = (f"✅ <b>{services.money(w['amount'])} so’m</b> kartangizga to’landi. Rahmat!" if ok else
            f"❌ {services.money(w['amount'])} so’mlik so’rovingiz rad etildi. Mablag’ balansingizga qaytarildi.")
    try:
        await bot.send_message(w["user_id"], text)
    except Exception:
        pass
    await cq.answer("Bajarildi")
