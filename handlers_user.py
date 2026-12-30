import io

from aiogram import F, Router
from aiogram.filters import BaseFilter, Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import cards
import config
import job
import keys
import report
import storage

router = Router(name="user")
router.message.outer_middleware(job.busy_mw)

ASK_CHK = "ask_chk"
ASK_FUK = "ask_fuk"
MIDF = "┠───────────────────"

COLLECT: dict[int, list[str]] = {}

PUBLIC = {"start", "help", "cmds", "chk", "chl", "fuk", "kill", "redeem",
          "stop", "done", "build", "claim"}

KNOWN = PUBLIC | {
    "pool", "me", "stats", "keys", "ping", "id", "whoami", "daily", "ref",
    "refer", "seed", "fill", "harvest", "diag", "testkey", "reval", "revoke",
    "code", "codes", "addkey", "block", "health", "top", "bins",
}


def _cmd(t: str) -> str:
    return (t or "").split(maxsplit=1)[0].lstrip("/").split("@")[0].lower()


def _rest(m: Message) -> str:
    parts = (m.text or "").split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def _fmt(n: float) -> str:
    return str(int(n)) if float(n).is_integer() else f"{n:g}"


class IsAdmin(BaseFilter):
    async def __call__(self, m: Message) -> bool:
        return storage.is_admin(m.from_user.id)


class NotPublic(BaseFilter):
    async def __call__(self, m: Message) -> bool:
        return _cmd(m.text or "") not in PUBLIC


class NotCmd(BaseFilter):
    async def __call__(self, m: Message) -> bool:
        return not (m.text or "").startswith("/")


async def _need(m: Message, cost: float) -> bool:
    uid = m.from_user.id
    if storage.is_admin(uid):
        return True
    bal = storage.balance(uid)
    if bal >= cost:
        return True
    await m.answer(
        f"🪙 <b>Credits kam hain</b>\n{MIDF}\n"
        f"┠ balance: {_fmt(bal)}\n┠ chahiye: {_fmt(cost)}\n"
        f"┖ 🎟 /redeem CODE"
    )
    return False


@router.message(Command("start"))
async def h_start(m: Message):
    arg = _rest(m)
    if arg.startswith("ref_"):
        try:
            if await storage.ref(m.from_user.id, int(arg[4:])):
                await m.answer("🎁 Referral bonus add!")
        except Exception:
            pass
    await m.answer(
        f"👑 <b>{config.BOT_NAME}</b> {config.BUILD}\n{MIDF}\n"
        f"✅ /chk &lt;card&gt; — check\n"
        f"📥 /chk khaali → cards bhejo → /done — bulk max {config.MASS_MAX}\n"
        f"📄 .txt file bhi chalega\n"
        f"🔪 /fuk &lt;card&gt; — kill (1 card)\n"
        f"🎟 /redeem CODE\n"
        f"⛔ /stop\n"
        f"🪙 balance: {_fmt(storage.balance(m.from_user.id))}"
    )


@router.message(Command("help", "cmds"))
async def h_help(m: Message):
    txt = (
        f"{report.TOP}\n👑 @{m.from_user.username or m.from_user.id}\n{MIDF}\n"
        "📋 <b>Public</b>\n"
        "✅ /chk &lt;card&gt; · 1 credit\n"
        f"📥 /chk khaali → cards → /done · max {config.MASS_MAX} · 0.5/card\n"
        "📄 .txt / .csv file · bulk\n"
        "🔪 /fuk &lt;card&gt; · 3 credits (1 card)\n"
        "🎟 /redeem CODE · ⛔ /stop\n"
        f"🛠 /build {config.BUILD}"
    )
    if storage.is_admin(m.from_user.id):
        txt += (
            f"\n{MIDF}\n⚙️ <b>Admin</b> — /help full ke liye admin help\n"
            "🛰 /harvest · 🧹 /fill · 🩺 /diag · ❤️ /health · 🏦 /bins\n"
            "🔑 /testkey · ♻️ /reval · 🚫 /revoke · ➕ /addkey\n"
            "🎟 /code · 📜 /codes · ⛔ /block · 🏆 /top · 🎯 /pool"
        )
    await m.answer(txt)


@router.message(Command("build"))
async def h_build(m: Message):
    await m.answer(f"🛠 <code>{config.BUILD}</code>\n📅 {config.BUILD_TS}\n🔑 keys: {keys.count(2)}")


@router.message(Command("claim"))
async def h_claim(m: Message):
    if storage.is_admin(m.from_user.id):
        await m.answer("⚙️ pehle se admin ho")
        return
    ok = await storage.claim(m.from_user.id)
    await m.answer("👑 <b>Admin ban gaya</b>" if ok else "👎 admin maujood hai")


@router.message(Command("redeem"))
async def h_redeem(m: Message):
    c = _rest(m)
    if not c:
        await m.answer("🎟 Format: <code>/redeem CODE</code>")
        return
    ok, msg = await storage.redeem(m.from_user.id, c)
    await m.answer(("✅ " if ok else "❌ ") + msg
                   + (f"\n🪙 {_fmt(storage.balance(m.from_user.id))}" if ok else ""))


@router.message(Command("stop"))
async def h_stop(m: Message, state: FSMContext):
    COLLECT.pop(m.from_user.id, None)
    await state.clear()
    ok = await job.stop(m.from_user.id)
    await m.answer("⛔ stop + buffer clear" if ok else "🧹 buffer clear")


def _collect_add(uid: int, text: str) -> int:
    buf = COLLECT.setdefault(uid, [])
    room = config.MASS_MAX - len(buf)
    if room <= 0:
        return len(buf)
    for c in cards.parse_many(text, room):
        buf.append(c["s"])
    return len(buf)


@router.message(Command("done"))
async def h_done(m: Message, state: FSMContext):
    buf = COLLECT.pop(m.from_user.id, [])
    await state.clear()
    if not buf:
        await m.answer("📭 buffer khaali — pehle /chk karo")
        return
    await _chk_run(m, "\n".join(buf))


async def _chk_run(m: Message, raw: str):
    cs = cards.parse_many(raw, config.MASS_MAX)
    if not cs:
        await m.answer("❌ koi valid card nahi\nFormat: <code>num|mm|yy|cvv</code>")
        return
    if keys.count(2) == 0:
        await m.answer("🔑 pool khaali — admin /testkey ya /addkey kare, phir try karo")
        return
    n = len(cs)
    rate = config.COST_CHK_MASS if n > config.MASS_MIN else config.COST_CHK
    if not await _need(m, n * rate):
        return
    if not job.start_job(m, "chk", cs, rate):
        await m.answer("⏳ pehle wali job chal rahi hai — /stop karo")


@router.message(Command("chk", "chl"))
async def h_chk(m: Message, state: FSMContext):
    raw = _rest(m)
    if raw:
        await state.clear()
        await _chk_run(m, raw)
        return
    COLLECT[m.from_user.id] = []
    await state.set_state(ASK_CHK)
    await m.answer(f"📥 <b>Cards bhejo</b> — messages ya .txt file me\n"
                   f"Max {config.MASS_MAX} · /done par chalu · /stop par clear")


@router.message(StateFilter(ASK_CHK), F.document)
async def p_chk_doc(m: Message, state: FSMContext):
    await _doc(m)


@router.message(F.document)
async def h_doc(m: Message):
    await _doc(m)


async def _doc(m: Message):
    d = m.document
    if not (d.file_name or "").lower().endswith((".txt", ".csv")):
        await m.answer("📄 sirf .txt / .csv")
        return
    if d.file_size and d.file_size > config.FILE_MAX:
        await m.answer("📄 file bahut badi (max 3 MB)")
        return
    buf = io.BytesIO()
    try:
        await m.bot.download(d, destination=buf)
    except Exception as e:
        await m.answer(f"🛠 download fail: <code>{e}</code>")
        return
    text = buf.getvalue().decode("utf-8", "ignore")
    if COLLECT.get(m.from_user.id) is not None:
        n = _collect_add(m.from_user.id, text)
        await m.answer(f"📥 {n}/{config.MASS_MAX} · /done par chalu")
    else:
        await _chk_run(m, text)


async def _fuk_run(m: Message, raw: str):
    c = cards.parse(raw.strip().splitlines()[0])
    if not c:
        await m.answer("❌ galat format\n<code>num|mm|yy|cvv</code>")
        return
    if keys.count(2) == 0:
        await m.answer("🔑 pool khaali — admin /testkey ya /addkey kare, phir try karo")
        return
    if not await _need(m, config.COST_KILL):
        return
    if not job.start_job(m, "kill", [c], config.COST_KILL):
        await m.answer("⏳ pehle wali job chal rahi hai — /stop karo")


@router.message(Command("fuk", "kill"))
async def h_fuk(m: Message, state: FSMContext):
    raw = _rest(m)
    if not raw:
        await state.set_state(ASK_FUK)
        await m.answer(f"🔪 <b>Card bhejo</b> (sirf 1)\n<code>num|mm|yy|cvv</code>\n"
                       f"🪙 {_fmt(config.COST_KILL)} credits")
        return
    await state.clear()
    await _fuk_run(m, raw)


@router.message(StateFilter(ASK_CHK), NotCmd())
async def p_chk(m: Message, state: FSMContext):
    n = _collect_add(m.from_user.id, m.text or "")
    await m.answer(f"📥 {n}/{config.MASS_MAX} · /done par chalu, /stop par clear")


@router.message(StateFilter(ASK_FUK), NotCmd())
async def p_fuk(m: Message, state: FSMContext):
    await state.clear()
    await _fuk_run(m, m.text or "")


@router.message(F.text, NotPublic())
async def h_bad(m: Message):
    name = _cmd(m.text or "")
    if name in KNOWN:
        await m.answer(f"🔒 /{name} sirf admin ke liye\n📋 /help dekho")
    else:
        await m.answer(f"👎 Invalid command /{name}\n📋 /help dekho")