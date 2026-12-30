import random
import time

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

import config
import harvest
import job
import keys
import proxy
import report
import storage
import stripe_api
from handlers_user import MIDF, IsAdmin, _fmt, _rest

router = Router(name="admin")
router.message.outer_middleware(job.busy_mw)


@router.message(Command("pool"), IsAdmin())
async def a_pool(m: Message):
    t1, t2 = keys.count(1), keys.count(2)
    await m.answer(
        f"{report.TOP}\n🎯 <b>POOL</b>\n{MIDF}\n"
        f"🟡 pending: {t1}\n🟢 live keys: {t2}\n📦 total: {t1 + t2}\n"
        f"🌐 proxy: {len(proxy.POOL)}\n🏦 bins: {len(storage.bins_list())}\n"
        f"🕒 {report.ts()}\n{report.END}"
    )


@router.message(Command("me", "stats"), IsAdmin())
async def a_me(m: Message):
    uid = m.from_user.id
    p = storage.get(uid)
    t0 = time.monotonic()
    w = await m.answer("⏳")
    ms = int((time.monotonic() - t0) * 1000)
    await storage.set_ping(uid, ms)
    await w.edit_text(
        f"{report.TOP}\n👑 @{m.from_user.username or uid}\n{MIDF}\n"
        f"🪙 {_fmt(storage.balance(uid))}\n"
        f"🧠 {p['total']} · 📊 {p['chk']}\n"
        f"✅ {p['live']} · ❌ {p['dead']} · ♻️ {p['blocked']}\n"
        f"🔪 {p['kill']} · 💀 {p['killed']}\n"
        f"👥 refs {p['refs']}\n⚙️ admin: YES\n🕒 {report.ts()}"
    )


@router.message(Command("keys"), IsAdmin())
async def a_keys(m: Message):
    await m.answer(f"🔑 pending {keys.count(1)} · live {keys.count(2)} · total {keys.count()}")


@router.message(Command("ping"), IsAdmin())
async def a_ping(m: Message):
    t0 = time.monotonic()
    w = await m.answer("🏓")
    ms = int((time.monotonic() - t0) * 1000)
    await storage.set_ping(m.from_user.id, ms)
    await w.edit_text(f"🏓 {ms} ms")


@router.message(Command("id"), IsAdmin())
async def a_id(m: Message):
    await m.answer(f"🆔 <code>{m.from_user.id}</code>")


@router.message(Command("whoami"), IsAdmin())
async def a_whoami(m: Message):
    u = m.from_user
    await m.answer(
        f"🆔 {u.id}\n👤 @{u.username or '-'}\n⚙️ admin: YES\n"
        f"👑 owner: {config.OWNER_NAME or '-'}\n🛠 build: {config.BUILD}\n"
        f"🔑 keys: {keys.count(2)}"
    )


@router.message(Command("daily"), IsAdmin())
async def a_daily(m: Message):
    if await storage.daily(m.from_user.id):
        await m.answer(f"🎁 +{_fmt(config.DAILY_CREDITS)}\n🪙 {_fmt(storage.balance(m.from_user.id))}")
    else:
        await m.answer("⏳ aaj le chuke ho")


@router.message(Command("ref", "refer"), IsAdmin())
async def a_ref(m: Message):
    me = m.from_user.id
    uname = config.BOT_USERNAME or (await m.bot.me()).username
    p = storage.get(me)
    await m.answer(
        f"{report.TOP}\n👥 <b>REFERRAL</b>\n{MIDF}\n"
        f"🔗 <code>https://t.me/{uname}?start=ref_{me}</code>\n"
        f"🎁 +{_fmt(config.REF_CREDITS)} per user\n📊 refs: {p['refs']}\n{report.END}"
    )


@router.message(Command("seed"), IsAdmin())
async def a_seed(m: Message):
    harvest.start()
    await m.answer("🌱 Pipeline <b>ON</b>")


@router.message(Command("fill"), IsAdmin())
async def a_fill(m: Message):
    w = await m.answer("🧹 <b>Wave chalu…</b>")
    f = await harvest.wave()
    await w.edit_text(
        f"{report.TOP}\n📦 <b>WAVE</b>\n{MIDF}\n"
        f"🔎 queued: {f}\n🧪 queue: {harvest.QUEUE.qsize()}\n"
        f"✅ {harvest.LAST['verified']} · ❌ {harvest.LAST['rejected']}\n"
        f"📊 live keys: {keys.count(2)}\n🕒 {report.ts()}\n{report.END}"
    )


@router.message(Command("harvest"), IsAdmin())
async def a_harvest(m: Message):
    src = "\n".join(f"┠ {u} → {s}" for u, s in list(harvest.LAST["src"].items())[-8:]) or "┠ -"
    await m.answer(
        f"{report.TOP}\n🛰 <b>HARVEST</b>\n{MIDF}\n"
        f"state: {'🟢 ON' if harvest.RUN else '🔴 OFF'}\nwave: {harvest.ROUND}\n"
        f"queue: {harvest.QUEUE.qsize()}\nfound: {harvest.LAST['found']}\n"
        f"verified: {harvest.LAST['verified']}\nrejected: {harvest.LAST['rejected']}\n"
        f"seen: {len(harvest.SEEN)}\n{MIDF}\n{src}\n🕒 {report.ts()}\n{report.END}"
    )


@router.message(Command("diag"), IsAdmin())
async def a_diag(m: Message):
    w = await m.answer("🩺 <b>Testing…</b>")
    urls = harvest._urls()
    random.shuffle(urls)
    out = []
    for u in urls[:14]:
        url, st, n = await harvest._scan(u)
        out.append(f"{'✅' if st == 200 else '❌'} {st} · +{n} · {url[:44]}")
    await w.edit_text("🩺 <b>DIAG</b>\n" + "\n".join(out))


@router.message(Command("testkey"), IsAdmin())
async def a_testkey(m: Message):
    k = _rest(m)
    if not k.startswith("sk_live_"):
        await m.answer("🔑 <code>/testkey sk_live_...</code>")
        return
    r = await stripe_api.auth(k, await proxy.pick() or None)
    if r.get("status") == 200:
        await keys.add(k, 2)
        await m.answer(f"✅ <b>VALID</b> → live pool\n📊 keys: {keys.count()}")
    else:
        await m.answer(f"❌ <b>INVALID</b> ({r.get('status')})")


@router.message(Command("reval"), IsAdmin())
async def a_reval(m: Message):
    k = _rest(m)
    if not k:
        await m.answer("♻️ <code>/reval sk_live_...</code>")
        return
    r = await stripe_api.auth(k, await proxy.pick() or None)
    if r.get("status") == 200:
        await keys.promote(k)
        await m.answer("✅ valid → live")
    else:
        await keys.remove(k)
        await m.answer("❌ invalid → hata diya")


@router.message(Command("revoke"), IsAdmin())
async def a_revoke(m: Message):
    k = _rest(m)
    ok = await keys.remove(k) if k else False
    await m.answer("🚫 hata diya" if ok else "👎 pool me nahi")


@router.message(Command("addkey"), IsAdmin())
async def a_addkey(m: Message):
    k = _rest(m)
    if not k.startswith("sk_live_"):
        await m.answer("➕ <code>/addkey sk_live_...</code>")
        return
    if k in harvest.SEEN:
        await m.answer("👎 already seen")
        return
    harvest.SEEN.add(k)
    harvest._push(k)
    await m.answer("📥 verify queue me — auto test hoke pool me jayegi")


@router.message(Command("code"), IsAdmin())
async def a_code(m: Message):
    parts = _rest(m).split()
    if len(parts) != 2:
        await m.answer("🎟 <code>/code 35 5m</code>  (s/m/h/d)")
        return
    try:
        cred = float(parts[0])
        n = int(parts[1][:-1])
        secs = n * {"s": 1, "m": 60, "h": 3600, "d": 86400}[parts[1][-1].lower()]
    except Exception:
        await m.answer("❌ galat number/unit")
        return
    if cred <= 0 or secs <= 0:
        await m.answer("❌ > 0 chahiye")
        return
    c = await storage.code_new(cred, secs, m.from_user.id)
    await m.answer(
        f"{report.TOP}\n🎟 <b>CODE</b>\n{MIDF}\n<code>{c}</code>\n"
        f"🪙 {_fmt(cred)}\n⏳ {parts[1]}\n👉 /redeem {c}\n🕒 {report.ts()}\n{report.END}"
    )


@router.message(Command("codes"), IsAdmin())
async def a_codes(m: Message):
    rows = storage.codes_active()
    if not rows:
        await m.answer("📜 koi active code nahi")
        return
    txt = "\n".join(f"┠ <code>{k}</code> · {_fmt(v['c'])} · {int(v['exp'] - time.time())}s"
                    for k, v in rows[:25])
    await m.answer(f"{report.TOP}\n📜 <b>CODES</b>\n{MIDF}\n{txt}\n{report.END}")


@router.message(Command("block"), IsAdmin())
async def a_block(m: Message):
    b = _rest(m)
    if not b.isdigit() or len(b) < 6:
        await m.answer("⛔ <code>/block 414709</code>")
        return
    ok = await storage.bin_block(b)
    await m.answer("⛔ bin block" if ok else "👎 already")


@router.message(Command("bins"), IsAdmin())
async def a_bins(m: Message):
    bl = storage.bins_list()
    if not bl:
        await m.answer("🏦 koi blocked bin nahi")
        return
    await m.answer(f"{report.TOP}\n🏦 <b>BLOCKED BINS</b>\n{MIDF}\n"
                   + "\n".join(f"┠ {b}" for b in bl[:40]) + f"\n{report.END}")


@router.message(Command("health"), IsAdmin())
async def a_health(m: Message):
    await m.answer(
        f"{report.TOP}\n❤️ <b>HEALTH</b>\n{MIDF}\n"
        f"build: {config.BUILD}\nproxy: {len(proxy.POOL)}\n"
        f"keys: pending {keys.count(1)} / live {keys.count(2)}\n"
        f"queue: {harvest.QUEUE.qsize()}\n"
        f"harvest: {'ON' if harvest.RUN else 'OFF'} w{harvest.ROUND}\n"
        f"bins: {len(storage.bins_list())}\n"
        f"users: {len(storage.DB['users'])}\n🕒 {report.ts()}\n{report.END}"
    )


@router.message(Command("top"), IsAdmin())
async def a_top(m: Message):
    rows = storage.top(10)
    if not rows:
        await m.answer("📊 data nahi")
        return
    txt = "\n".join(f"┠ {i+1}. <code>{k}</code> · live {v['live']} · chk {v['chk']}"
                    for i, (k, v) in enumerate(rows))
    await m.answer(f"{report.TOP}\n🏆 <b>TOP</b>\n{MIDF}\n{txt}\n{report.END}")