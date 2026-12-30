import os


def _b(k: str, d: bool = False) -> bool:
    v = os.getenv(k)
    if v is None:
        return d
    return v.strip().lower() in ("1", "true", "yes", "on")


def _i(k: str, d: int) -> int:
    try:
        return int(os.getenv(k, str(d)) or d)
    except Exception:
        return d


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = _i("ADMIN_ID", 0)
OWNER_NAME = (os.getenv("OWNER_NAME", "") or "").strip().lstrip("@")
BOT_NAME = os.getenv("BOT_NAME", "Stripe Killer").strip()
BOT_USERNAME = (os.getenv("BOT_USERNAME", "") or "").strip().lstrip("@")
MCP_TOKEN = os.getenv("MCP_TOKEN", "").strip()

SEED_KEYS = os.getenv("SEED_KEYS", "").strip()
STRICT_PROXY = _b("STRICT_PROXY", False)
DATA_DIR = os.getenv("DATA_DIR", "data")
PORT = _i("PORT", 8080)
PING_URL = os.getenv("PING_URL", "").strip()

HARVEST_WAVE = _i("HARVEST_WAVE", 15)
HARVEST_WORKERS = _i("HARVEST_WORKERS", 16)
HARVEST_PAGES = _i("HARVEST_PAGES", 10)
REVALIDATE = _i("REVALIDATE", 420)
ANTISLEEP = _i("ANTISLEEP", 170)

CHK_PARALLEL = _i("CHK_PARALLEL", 50)
KILL_KEYS = _i("KILL_KEYS", 5)
KILL_ROUNDS = _i("KILL_ROUNDS", 6)

BUILD = "v11.0-ultimate"
BUILD_TS = "2026-12-30"

COST_CHK = 1.0
COST_CHK_MASS = 0.5
COST_KILL = 3.0
DAILY_CREDITS = 50.0
REF_CREDITS = 10.0
WEEKLY_CREDITS = 25.0
CRED_TTL = 7 * 86400
MASS_MIN = 10
MASS_MAX = 5000
KEY_CAP = 5000
SEEN_CAP = 80000
FILE_MAX = 3 * 1024 * 1024
BIN_TTL = 86400