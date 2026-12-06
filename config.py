import os
from dotenv import load_dotenv

load_dotenv()


def _ints(name, default):
    return [int(x) for x in os.getenv(name, default).replace(" ", "").split(",") if x]


BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = set(_ints("ADMIN_IDS", ""))
DATABASE_URL = os.getenv("DATABASE_URL", "")
PORT = int(os.getenv("PORT", "8080"))
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tashkent")

_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "")
WEBAPP_URL = (os.getenv("WEBAPP_URL") or (f"https://{_domain}" if _domain else "")).rstrip("/")

WHEEL_PRIZES = _ints("WHEEL_PRIZES", "100,500,200,1000,50,2000,150,5000")
WHEEL_WEIGHTS = _ints("WHEEL_WEIGHTS", "30,10,25,5,35,2,28,1")
if len(WHEEL_WEIGHTS) != len(WHEEL_PRIZES):
    WHEEL_WEIGHTS = [1] * len(WHEEL_PRIZES)

REFERRAL_BONUS = int(os.getenv("REFERRAL_BONUS", "1000"))
AD_REWARD = int(os.getenv("AD_REWARD", "100"))
AD_DAILY_LIMIT = int(os.getenv("AD_DAILY_LIMIT", "5"))
AD_MIN_SECONDS = int(os.getenv("AD_MIN_SECONDS", "12"))
ADSGRAM_BLOCK_ID = os.getenv("ADSGRAM_BLOCK_ID", "")
MIN_WITHDRAW = int(os.getenv("MIN_WITHDRAW", "25000"))
