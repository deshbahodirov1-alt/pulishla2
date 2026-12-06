import random
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import config
import database as db
import services
from .auth import validate_init_data

WEBAPP_DIR = Path(__file__).resolve().parent.parent / "webapp"
rng = random.SystemRandom()


async def current_user(request: Request):
    data = validate_init_data(request.headers.get("X-Init-Data", ""), config.BOT_TOKEN)
    if not data:
        raise HTTPException(401, "Ilovani Telegram ichidan oching")
    row = await db.get_user(data["id"])
    if not row or not row["registered"]:
        raise HTTPException(403, "Avval botda /start bosib ro’yxatdan o’ting")
    return row


def create_app(bot, bot_username: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=WEBAPP_DIR), name="static")

    @app.get("/health")
    async def health():
        return {"ok": True}

    @app.get("/")
    async def index():
        return FileResponse(WEBAPP_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    # ---------- profil ----------
    @app.get("/api/me")
    async def me(u=Depends(current_user)):
        uid = u["id"]
        async with db.pool.acquire() as c:
            t = await c.fetchrow(f"""
                SELECT {db.TODAY} AS today,
                       EXTRACT(EPOCH FROM (date_trunc('day', {db.NOW_LOCAL}) + interval '1 day' - {db.NOW_LOCAL})) AS reset_in""")
            ads_today = await c.fetchval(
                "SELECT count(*) FROM ad_views WHERE user_id=$1 AND claimed AND day=$2", uid, t["today"])
            tasks = await c.fetch(
                "SELECT ch.id, ch.title, ch.link, ch.reward, (tc.user_id IS NOT NULL) AS done "
                "FROM channels ch LEFT JOIN task_claims tc ON tc.channel_id=ch.id AND tc.user_id=$1 "
                "WHERE ch.kind='task' ORDER BY ch.id", uid)
            friends = await c.fetch(
                "SELECT first_name, username FROM users WHERE referred_by=$1 AND referral_paid "
                "ORDER BY created_at DESC LIMIT 30", uid)
            friends_count = await c.fetchval(
                "SELECT count(*) FROM users WHERE referred_by=$1 AND referral_paid", uid)
        return {
            "user": {"id": uid, "name": u["first_name"], "balance": u["balance"]},
            "wheel": {"prizes": config.WHEEL_PRIZES,
                      "can_spin": u["last_spin"] is None or u["last_spin"] < t["today"],
                      "reset_in": int(t["reset_in"])},
            "tasks": [dict(x) for x in tasks],
            "ad": {"reward": config.AD_REWARD, "watched": ads_today, "limit": config.AD_DAILY_LIMIT,
                   "seconds": config.AD_MIN_SECONDS + 1, "adsgram_block_id": config.ADSGRAM_BLOCK_ID},
            "referral": {"link": f"https://t.me/{bot_username}?start=ref_{uid}", "bonus": config.REFERRAL_BONUS,
                         "count": friends_count, "earned": friends_count * config.REFERRAL_BONUS,
                         "friends": [dict(f) for f in friends]},
        }

    # ---------- g'ildirak ----------
    @app.post("/api/spin")
    async def spin(u=Depends(current_user)):
        uid = u["id"]
        if await services.missing_channels(bot, uid):
            raise HTTPException(403, "Majburiy kanallarga obuna bo’ling, so’ng botda /start bosing")
        idx = rng.choices(range(len(config.WHEEL_PRIZES)), weights=config.WHEEL_WEIGHTS)[0]
        amount = config.WHEEL_PRIZES[idx]
        async with db.pool.acquire() as c, c.transaction():
            ok = await c.fetchval(
                f"UPDATE users SET last_spin={db.TODAY} WHERE id=$1 AND (last_spin IS NULL OR last_spin<{db.TODAY}) "
                "RETURNING id", uid)
            if not ok:
                raise HTTPException(400, "Bugun g’ildirakni allaqachon aylantirdingiz")
            bal = await db.add_balance(c, uid, amount, "wheel")
        return {"index": idx, "amount": amount, "balance": bal}

    # ---------- kanal vazifasi ----------
    @app.post("/api/task/{cid}/claim")
    async def claim_task(cid: int, u=Depends(current_user)):
        ch = await db.get_channel(cid)
        if not ch or ch["kind"] != "task":
            raise HTTPException(404, "Vazifa topilmadi")
        if not await services.is_member(bot, ch["chat_id"], u["id"]):
            raise HTTPException(400, "Siz hali kanalga obuna bo’lmagansiz")
        async with db.pool.acquire() as c, c.transaction():
            ins = await c.fetchval("INSERT INTO task_claims(user_id, channel_id) VALUES($1,$2) "
                                   "ON CONFLICT DO NOTHING RETURNING user_id", u["id"], cid)
            if not ins:
                raise HTTPException(400, "Bu vazifa allaqachon bajarilgan")
            bal = await db.add_balance(c, u["id"], ch["reward"], f"task:{cid}")
        return {"amount": ch["reward"], "balance": bal}

    # ---------- reklama ----------
    @app.post("/api/ad/start")
    async def ad_start(u=Depends(current_user)):
        async with db.pool.acquire() as c:
            today = await c.fetchval(f"SELECT {db.TODAY}")
            done = await c.fetchval(
                "SELECT count(*) FROM ad_views WHERE user_id=$1 AND claimed AND day=$2", u["id"], today)
            if done >= config.AD_DAILY_LIMIT:
                raise HTTPException(400, "Bugungi reklama limiti tugadi")
            vid = await c.fetchval("INSERT INTO ad_views(user_id, day) VALUES($1,$2) RETURNING id", u["id"], today)
        return {"id": vid}

    @app.post("/api/ad/claim")
    async def ad_claim(id: int, u=Depends(current_user)):
        async with db.pool.acquire() as c, c.transaction():
            row = await c.fetchrow(
                "SELECT *, EXTRACT(EPOCH FROM (now()-started_at)) AS age FROM ad_views "
                "WHERE id=$1 AND user_id=$2 FOR UPDATE", id, u["id"])
            if not row or row["claimed"]:
                raise HTTPException(400, "Noto’g’ri so’rov")
            if row["age"] < config.AD_MIN_SECONDS:
                raise HTTPException(400, "Reklama hali tugamadi")
            done = await c.fetchval(
                "SELECT count(*) FROM ad_views WHERE user_id=$1 AND claimed AND day=$2", u["id"], row["day"])
            if done >= config.AD_DAILY_LIMIT:
                raise HTTPException(400, "Bugungi reklama limiti tugadi")
            await c.execute("UPDATE ad_views SET claimed=TRUE WHERE id=$1", id)
            bal = await db.add_balance(c, u["id"], config.AD_REWARD, "ad")
        return {"amount": config.AD_REWARD, "balance": bal}

    return app
