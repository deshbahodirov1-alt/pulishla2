import asyncpg
import config

pool: asyncpg.Pool | None = None

NOW_LOCAL = f"(now() AT TIME ZONE '{config.TIMEZONE}')"
TODAY = f"{NOW_LOCAL}::date"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id BIGINT PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    phone TEXT,
    balance BIGINT NOT NULL DEFAULT 0,
    referred_by BIGINT,
    registered BOOLEAN NOT NULL DEFAULT FALSE,
    referral_paid BOOLEAN NOT NULL DEFAULT FALSE,
    last_spin DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS users_ref_idx ON users(referred_by);

CREATE TABLE IF NOT EXISTS channels (
    id SERIAL PRIMARY KEY,
    chat_id BIGINT UNIQUE NOT NULL,
    title TEXT,
    link TEXT,
    kind TEXT NOT NULL DEFAULT 'required',  -- required | task
    reward INT NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS task_claims (
    user_id BIGINT NOT NULL,
    channel_id INT NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    claimed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, channel_id)
);

CREATE TABLE IF NOT EXISTS ad_views (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    day DATE NOT NULL,
    claimed BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS ad_views_user_day ON ad_views(user_id, day);

CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    amount BIGINT NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ads (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    body TEXT,
    photo_id TEXT,
    link TEXT,
    reward INT NOT NULL DEFAULT 100,
    seconds INT NOT NULL DEFAULT 10,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE ad_views ADD COLUMN IF NOT EXISTS ad_id INT;
ALTER TABLE ad_views ADD COLUMN IF NOT EXISTS reward INT;
ALTER TABLE ad_views ADD COLUMN IF NOT EXISTS min_seconds INT;
ALTER TABLE ads ADD COLUMN IF NOT EXISTS media_type TEXT NOT NULL DEFAULT 'photo';

CREATE TABLE IF NOT EXISTS withdrawals (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    amount BIGINT NOT NULL,
    card TEXT NOT NULL,
    holder TEXT,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending | paid | rejected
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS withdrawals_user ON withdrawals(user_id, status);
"""


async def init():
    global pool
    pool = await asyncpg.create_pool(config.DATABASE_URL, min_size=1, max_size=10)
    async with pool.acquire() as c:
        await c.execute(SCHEMA)


async def close():
    if pool:
        await pool.close()


# ---------- users ----------
async def upsert_user(u, ref=None) -> bool:
    """Yangi foydalanuvchi bo'lsa True qaytaradi."""
    async with pool.acquire() as c:
        if await c.fetchval("SELECT 1 FROM users WHERE id=$1", u.id):
            await c.execute("UPDATE users SET username=$2, first_name=$3 WHERE id=$1",
                            u.id, u.username, u.first_name)
            return False
        if ref and (ref == u.id or not await c.fetchval("SELECT 1 FROM users WHERE id=$1", ref)):
            ref = None
        await c.execute("INSERT INTO users(id, username, first_name, referred_by) VALUES($1,$2,$3,$4)",
                        u.id, u.username, u.first_name, ref)
        return True


async def get_user(uid):
    async with pool.acquire() as c:
        return await c.fetchrow("SELECT * FROM users WHERE id=$1", uid)


async def set_phone(uid, phone):
    async with pool.acquire() as c:
        await c.execute("UPDATE users SET phone=$2 WHERE id=$1", uid, phone)


async def add_balance(c, uid, amount, reason):
    bal = await c.fetchval("UPDATE users SET balance=balance+$2 WHERE id=$1 RETURNING balance", uid, amount)
    await c.execute("INSERT INTO transactions(user_id, amount, reason) VALUES($1,$2,$3)", uid, amount, reason)
    return bal


async def complete_registration(uid):
    """Ro'yxatdan o'tishni yakunlaydi. Taklif qilgan odam bonus olishi kerak bo'lsa, uning ID sini qaytaradi."""
    async with pool.acquire() as c, c.transaction():
        await c.execute("UPDATE users SET registered=TRUE WHERE id=$1", uid)
        ref = await c.fetchval(
            "UPDATE users SET referral_paid=TRUE WHERE id=$1 AND referral_paid=FALSE "
            "RETURNING referred_by", uid)
        if ref:
            await add_balance(c, ref, config.REFERRAL_BONUS, "referral")
        return ref


# ---------- channels ----------
async def add_channel(chat_id, title, link, kind, reward=0):
    async with pool.acquire() as c:
        return await c.fetchval(
            "INSERT INTO channels(chat_id,title,link,kind,reward) VALUES($1,$2,$3,$4,$5) "
            "ON CONFLICT (chat_id) DO UPDATE SET title=$2, link=$3, kind=$4, reward=$5 RETURNING id",
            chat_id, title, link, kind, reward)


async def list_channels(kind=None):
    async with pool.acquire() as c:
        if kind:
            return await c.fetch("SELECT * FROM channels WHERE kind=$1 ORDER BY id", kind)
        return await c.fetch("SELECT * FROM channels ORDER BY id")


async def get_channel(cid):
    async with pool.acquire() as c:
        return await c.fetchrow("SELECT * FROM channels WHERE id=$1", cid)


async def delete_channel(cid):
    async with pool.acquire() as c:
        await c.execute("DELETE FROM channels WHERE id=$1", cid)


# ---------- admin ----------
async def stats():
    async with pool.acquire() as c:
        return await c.fetchrow(f"""
            SELECT count(*) AS total,
                   count(*) FILTER (WHERE registered) AS registered,
                   count(*) FILTER (WHERE created_at::date = now()::date) AS today,
                   coalesce(sum(balance),0) AS balance,
                   (SELECT count(*) FROM channels) AS channels
            FROM users""")


async def registered_ids():
    async with pool.acquire() as c:
        return [r["id"] for r in await c.fetch("SELECT id FROM users WHERE registered")]


# ---------- reklamalar ----------
async def add_ad(title, body, photo_id, link, reward, seconds, media_type="photo"):
    async with pool.acquire() as c:
        return await c.fetchval(
            "INSERT INTO ads(title,body,photo_id,link,reward,seconds,media_type) VALUES($1,$2,$3,$4,$5,$6,$7) RETURNING id",
            title, body, photo_id, link, reward, seconds, media_type)


async def list_ads():
    async with pool.acquire() as c:
        return await c.fetch("SELECT * FROM ads ORDER BY id")


async def get_ad(aid):
    async with pool.acquire() as c:
        return await c.fetchrow("SELECT * FROM ads WHERE id=$1", aid)


async def delete_ad(aid):
    async with pool.acquire() as c:
        await c.execute("DELETE FROM ads WHERE id=$1", aid)


async def pick_ad(c, uid, today):
    """Foydalanuvchi bugun hali ko'rmagan tasodifiy faol reklama."""
    return await c.fetchrow(
        "SELECT * FROM ads WHERE active AND id NOT IN ("
        "SELECT ad_id FROM ad_views WHERE user_id=$1 AND claimed AND day=$2 AND ad_id IS NOT NULL) "
        "ORDER BY random() LIMIT 1", uid, today)


# ---------- pul yechish ----------
_WD_SQL = ("SELECT w.*, u.first_name, u.username, u.phone FROM withdrawals w "
           "JOIN users u ON u.id=w.user_id ")


async def withdrawal_info(wid):
    async with pool.acquire() as c:
        return await c.fetchrow(_WD_SQL + "WHERE w.id=$1", wid)


async def pending_withdrawals():
    async with pool.acquire() as c:
        return await c.fetch(_WD_SQL + "WHERE w.status='pending' ORDER BY w.id")


async def process_withdrawal(wid, ok: bool):
    """So'rovni to'langan/rad etilgan qiladi. Rad etilsa pul qaytariladi. Allaqachon ko'rilgan bo'lsa None."""
    async with pool.acquire() as c, c.transaction():
        w = await c.fetchrow("SELECT * FROM withdrawals WHERE id=$1 FOR UPDATE", wid)
        if not w or w["status"] != "pending":
            return None
        await c.execute("UPDATE withdrawals SET status=$2, processed_at=now() WHERE id=$1",
                        wid, "paid" if ok else "rejected")
        if not ok:
            await add_balance(c, w["user_id"], w["amount"], "withdraw_refund")
        return w
