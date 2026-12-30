from aiogram import F, Router
from aiogram.types import CallbackQuery

import cards
import keys
import proxy
import report
import storage
import stripe_api

router = Router(name="cb")


@router.callback_query(F.data.startswith("re:"))
async def cb_recheck(q: CallbackQuery):
    c = cards.parse(q.data[3:])
    key = keys.rotate()
    if not c or not key:
        await q.answer("pool bhar raha hai", show_alert=True)
        return
    await q.answer("checking…")
    px = await proxy.pick()
    r = await stripe_api.check(c, key, px or None)
    await storage.bump(q.from_user.id, "chk", r["status"])
    await storage.flush()
    await q.message.answer(
        report.card_block("♻️ <b>RE-CHECK</b>", c["s"], q.from_user, px, r, key, 0))